"""Post-hoc recalibration of the kept T3 models (EXPERIMENT; nothing is adopted, see docs/10_benchmark_t3.md).

The kept models give, per episode, the cause-specific discrete hazards of the semesters after the cut. This module shifts their
multinomial log-odds against survival, ``log(h_c / h_0) -> a_c[band] + b_c * log(h_c / h_0)``, fits the shift by maximum likelihood on
the person-period rows of the VALIDATION split (censoring as in training: an episode contributes the semesters ``1..u``, class 0
until the last one, whose class is its cause) and rebuilds the cumulative incidences. The base model is never refitted.

Pre-registered variants (at most these):
  V1 one intercept per cause (2 parameters);
  V2 one intercept per cause and slot band (6): up to the NOMINAL duration slot of the program, the next 2 slots, beyond;
  V3 intercept and slope per cause (4).
Selection by cross-fitting inside validation (halves by program: validation holds a single cohort), IBS with a paired episode
bootstrap; confirmation on test and posterior. ``python -m evaluation.recalibracion_t3`` writes aggregates to
``artefactos/recalibracion_t3.json``.
"""
from __future__ import annotations

import argparse
import json
import math
import time
from pathlib import Path
from typing import Callable, Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np
from scipy.optimize import minimize
from scipy.special import logsumexp

from evaluation import metrics_t3 as M3
from models.t3_data import JMAX, cif_desde_riesgos

VARIANTES = ("V1", "V2", "V3")
ORDEN_COMPLEJIDAD = ("V1", "V3", "V2")           # by number of parameters: 2, 4, 6
N_BANDAS = {"V1": 1, "V2": 3, "V3": 1}
EPS = 1e-12
SEMILLA_BOOT = 7                                  # the seed of the benchmark bootstrap
IBS_HASTA_SELECCION = 12
CONFIRMACION = {"test": {"horizontes": (10, 12, 14), "ibs_hasta": 12}, "posterior": {"horizontes": (8, 10), "ibs_hasta": 8}}
SLOTS_CALIBRACION = (8, 10, 12, 14, 16, 20)
MIN_ELEGIBLES = 200                               # a horizon enters the predicted-vs-observed table with at least this many followed episodes
MIN_EN_RIESGO = 50                                # observed incidence of the D128 table is shown while at least this many are at risk
COTA_A, COTA_B = 12.0, 6.0


# ---------------------------------------------------------------------------------------------
# hazards <-> cumulative incidences
# ---------------------------------------------------------------------------------------------
def riesgos_desde_cifs(cifs: Mapping[str, np.ndarray]) -> Tuple[np.ndarray, np.ndarray]:
    """Cause-specific hazards ``h_c(u) = (F_c(u) - F_c(u-1)) / S(u-1)`` (0 where nobody is left at risk)."""
    f1, f2 = np.asarray(cifs["F1"], dtype="float64"), np.asarray(cifs["F2"], dtype="float64")
    s = np.asarray(cifs["S"], dtype="float64") if "S" in cifs else 1.0 - f1 - f2
    s_ant = np.concatenate([np.ones((len(f1), 1)), s[:, :-1]], axis=1)
    d1 = np.diff(f1, axis=1, prepend=0.0)
    d2 = np.diff(f2, axis=1, prepend=0.0)
    vivo = s_ant > 1e-12
    h1 = np.where(vivo, d1 / np.where(vivo, s_ant, 1.0), 0.0)
    h2 = np.where(vivo, d2 / np.where(vivo, s_ant, 1.0), 0.0)
    h1, h2 = np.clip(h1, 0.0, 1.0), np.clip(h2, 0.0, 1.0)
    tot = h1 + h2
    exceso = tot > 1.0
    h1 = np.where(exceso, h1 / np.where(exceso, tot, 1.0), h1)
    h2 = np.where(exceso, h2 / np.where(exceso, tot, 1.0), h2)
    return h1, h2


def _logits(h1: np.ndarray, h2: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    h0 = np.maximum(1.0 - h1 - h2, EPS)
    return np.log(np.maximum(h1, EPS)) - np.log(h0), np.log(np.maximum(h2, EPS)) - np.log(h0)


# ---------------------------------------------------------------------------------------------
# parameters and their application
# ---------------------------------------------------------------------------------------------
def identidad(variante: str) -> Dict:
    """The no-op parameters of a variant (``a = 0``, ``b = 1``)."""
    return {"variante": variante, "a": np.zeros((2, N_BANDAS[variante])), "b": np.ones(2)}


def bandas(slot_abs: np.ndarray, nominal: np.ndarray) -> np.ndarray:
    """Band of V2: 0 up to the nominal-duration slot, 1 for the next two slots, 2 beyond (arrays broadcast)."""
    slot_abs, nominal = np.asarray(slot_abs), np.asarray(nominal)
    return np.where(slot_abs <= nominal, 0, np.where(slot_abs <= nominal + 2, 1, 2)).astype("int64")


def _z(l: np.ndarray, a: np.ndarray, b: float, banda: np.ndarray) -> np.ndarray:
    return a[np.minimum(banda, len(a) - 1)] + b * l                     # a single-band variant ignores the band


def aplicar_riesgos(h1: np.ndarray, h2: np.ndarray, params: Mapping, banda: Optional[np.ndarray] = None) -> Tuple[np.ndarray, np.ndarray]:
    """Hazards after the shift: softmax of ``(0, z_1, z_2)`` with ``z_c = a_c[band] + b_c * log(h_c / h_0)``."""
    banda = np.zeros(np.shape(h1), dtype="int64") if banda is None else np.asarray(banda)
    l1, l2 = _logits(h1, h2)
    a, b = np.asarray(params["a"]), np.asarray(params["b"])
    z1, z2 = _z(l1, a[0], b[0], banda), _z(l2, a[1], b[1], banda)
    lse = logsumexp(np.stack([np.zeros_like(z1), z1, z2]), axis=0)
    return np.exp(z1 - lse), np.exp(z2 - lse)


def recalibrar_cifs(cifs: Mapping[str, np.ndarray], params: Mapping, banda: Optional[np.ndarray] = None) -> Dict[str, np.ndarray]:
    """``F1``, ``F2``, ``S`` rebuilt from the shifted hazards of the input curves."""
    h1, h2 = riesgos_desde_cifs(cifs)
    n1, n2 = aplicar_riesgos(h1, h2, params, banda)
    return cif_desde_riesgos(n1, n2)


# ---------------------------------------------------------------------------------------------
# maximum likelihood
# ---------------------------------------------------------------------------------------------
def _filas_persona_periodo(h1, h2, u, causa, banda):
    """Person-period rows: episode ``i`` contributes the semesters ``1..u_i``; class 0 until the last, whose class is its cause."""
    u = np.asarray(u, dtype="int64")
    n, U = h1.shape
    if (u < 1).any() or (u > U).any():
        raise ValueError(f"observed semesters must lie in 1..{U}")
    fila = np.repeat(np.arange(n), u)
    inicio = np.repeat(np.cumsum(u) - u, u)
    s = np.arange(len(fila)) - inicio                                   # 0-based semester column
    y = np.zeros(len(fila), dtype="int64")
    y[np.cumsum(u) - 1] = np.asarray(causa, dtype="int64")
    l1, l2 = _logits(h1, h2)
    return l1[fila, s], l2[fila, s], y, banda[fila, s]


def ajustar(h1: np.ndarray, h2: np.ndarray, u: np.ndarray, causa: np.ndarray, variante: str,
            banda: Optional[np.ndarray] = None) -> Dict:
    """Maximum-likelihood parameters of ``variante`` on the person-period rows of the given episodes (deterministic, L-BFGS-B
    from the identity; the log-likelihood is concave in the parameters). Shifts are bounded to +-12 (slopes to +-6) only so that
    a band with no event of a cause stays finite."""
    if variante not in VARIANTES:
        raise ValueError(f"unknown variant {variante!r}")
    banda = np.zeros(np.shape(h1), dtype="int64") if banda is None else np.asarray(banda)
    l1, l2, y, bd = _filas_persona_periodo(np.asarray(h1, "float64"), np.asarray(h2, "float64"), u, causa, banda)
    B = N_BANDAS[variante]
    if B == 1:
        bd = np.zeros_like(bd)                                          # single-band variants ignore the band
    libre_b = variante == "V3"
    m = len(y)
    ls = (l1, l2)
    es = (y == 1, y == 2)

    def desempaquetar(theta):
        a = theta[:2 * B].reshape(2, B)
        b = theta[2 * B:] if libre_b else np.ones(2)
        return a, b

    def f(theta):
        a, b = desempaquetar(theta)
        z = [a[c][bd] + b[c] * ls[c] for c in range(2)]
        lse = logsumexp(np.stack([np.zeros(m), z[0], z[1]]), axis=0)
        nll = -(np.where(es[0], z[0], 0.0) + np.where(es[1], z[1], 0.0) - lse).sum() / m
        g = np.zeros_like(theta)
        for c in range(2):
            r = (es[c].astype("float64") - np.exp(z[c] - lse)) / m                     # d loglik / d z_c per row
            g[c * B:(c + 1) * B] = -np.bincount(bd, weights=r, minlength=B)
            if libre_b:
                g[2 * B + c] = -(r * ls[c]).sum()
        return nll, g

    theta0 = np.concatenate([np.zeros(2 * B), np.ones(2)]) if libre_b else np.zeros(2 * B)
    cotas = [(-COTA_A, COTA_A)] * (2 * B) + ([(-COTA_B, COTA_B)] * 2 if libre_b else [])
    r = minimize(f, theta0, jac=True, method="L-BFGS-B", bounds=cotas,
                 options={"maxiter": 2000, "maxfun": 4000, "ftol": 1e-15, "gtol": 1e-10})
    a, b = desempaquetar(r.x)
    return {"variante": variante, "a": a.copy(), "b": np.asarray(b, dtype="float64").copy()}


# ---------------------------------------------------------------------------------------------
# cross-fitting, per-episode scores, paired bootstrap, selection
# ---------------------------------------------------------------------------------------------
def mitades_por_programa(programa: Sequence) -> np.ndarray:
    """0/1 half of each episode: whole programs, assigned from the largest down to the half with fewer episodes (deterministic)."""
    prog = np.asarray(programa).astype(str)
    nombres, cuentas = np.unique(prog, return_counts=True)
    orden = sorted(range(len(nombres)), key=lambda i: (-cuentas[i], nombres[i]))
    tam, asign = [0, 0], {}
    for i in orden:
        h = 0 if tam[0] <= tam[1] else 1
        asign[nombres[i]] = h
        tam[h] += cuentas[i]
    return np.array([asign[p] for p in prog], dtype="int64")


def error_por_episodio(tiempo, causa, seguimiento, F, grid, causa_objetivo: int = 1) -> np.ndarray:
    """Per-episode Brier averaged over the integer ``grid`` (columns of ``F``), NaN for episodes not followed up to the END of
    the grid. The mean over the eligible episodes is the integrated Brier score (``metrics_t3.ibs`` for cause 1)."""
    t, c, seg = np.asarray(tiempo), np.asarray(causa), np.asarray(seguimiento)
    grid = np.asarray(grid)
    ok = seg >= grid.max()
    y = ((c[:, None] == causa_objetivo) & (t[:, None] <= grid[None, :])).astype("float64")
    e = np.mean((np.asarray(F, dtype="float64") - y) ** 2, axis=1)
    return np.where(ok, e, np.nan)


def error_en_horizonte(tiempo, causa, seguimiento, f_tau, tau: int, causa_objetivo: int = 1) -> np.ndarray:
    """Per-episode squared error of the cumulative incidence at ``tau``, NaN for episodes not followed up to ``tau``."""
    t, c, seg = np.asarray(tiempo), np.asarray(causa), np.asarray(seguimiento)
    y = ((c == causa_objetivo) & (t <= tau)).astype("float64")
    return np.where(seg >= tau, (np.asarray(f_tau, dtype="float64") - y) ** 2, np.nan)


def _remuestreos(n: int, n_boot: int, seed: int):
    rng = np.random.default_rng(seed)
    for _ in range(n_boot):
        yield rng.integers(0, n, n)


def ic_delta(e_a: np.ndarray, e_b: np.ndarray, n_boot: int = 1000, seed: int = SEMILLA_BOOT) -> Tuple[float, float, float]:
    """``(point, lo, hi)`` of ``mean(e_a) - mean(e_b)`` over the eligible (non-NaN) episodes; 95 % percentile interval of the paired
    episode bootstrap (same resample for both)."""
    e_a, e_b = np.asarray(e_a, dtype="float64"), np.asarray(e_b, dtype="float64")
    ok = ~np.isnan(e_a)
    if not ok.any():
        return float("nan"), float("nan"), float("nan")
    d = np.where(ok, e_a - e_b, 0.0)
    punto = float(d.sum() / ok.sum())
    draws = []
    for idx in _remuestreos(len(d), n_boot, seed):
        m = ok[idx].sum()
        draws.append(d[idx].sum() / m if m else np.nan)
    draws = np.array(draws)
    draws = draws[~np.isnan(draws)]
    if len(draws) == 0:
        return punto, float("nan"), float("nan")
    return punto, float(np.percentile(draws, 2.5)), float(np.percentile(draws, 97.5))


def ic_nivel(e: np.ndarray, n_boot: int = 1000, seed: int = SEMILLA_BOOT) -> Tuple[float, float, float]:
    """``(point, lo, hi)`` of ``mean(e)`` over the eligible episodes (same resamples as ``ic_delta``)."""
    return ic_delta(e, np.zeros_like(np.asarray(e, dtype="float64")), n_boot, seed)


def elegir(delta: Callable[[str, str], Tuple[float, float, float]]) -> str:
    """Variant chosen by graduation IBS: a variant must beat V0 AND the incumbent (the simpler variant already chosen) with its
    95 % interval excluding 0 in its favour; ties go to the simpler variant (order V1 < V3 < V2 by parameters).
    ``delta(a, b)`` is ``(point, lo, hi)`` of ``IBS_a - IBS_b``."""
    mejor = "V0"
    for v in ORDEN_COMPLEJIDAD:
        if not delta(v, "V0")[2] < 0:
            continue
        if mejor != "V0" and not delta(v, mejor)[2] < 0:
            continue
        mejor = v
    return mejor


def adoptable(delta_ibs_egreso: Mapping[str, Tuple[float, float, float]]) -> bool:
    """A variant is «adoptable» only if no confirmation split shows a significant LOSS (interval above 0) in graduation IBS."""
    return not any(lo > 0 for (_, lo, _) in delta_ibs_egreso.values())


def incidencia_observada(tiempo, causa, grid, min_en_riesgo: int = MIN_EN_RIESGO) -> Dict[str, np.ndarray]:
    """Pooled nonparametric ``F1``, ``F2`` on the integer ``grid`` (discrete-time hazards = Aalen-Johansen), NaN where fewer than
    ``min_en_riesgo`` episodes are still at risk (nobody is observed there, the curve would only stall)."""
    t, c = np.asarray(tiempo), np.asarray(causa)
    grid = np.asarray(grid)
    f1 = np.zeros(len(grid))
    f2 = np.zeros(len(grid))
    en_riesgo = np.zeros(len(grid), dtype="int64")
    s, a1, a2 = 1.0, 0.0, 0.0
    for i, u in enumerate(grid):
        n = int((t >= u).sum())
        en_riesgo[i] = n
        if n > 0:
            d1 = float(((t == u) & (c == 1)).sum())
            d2 = float(((t == u) & (c == 2)).sum())
            a1 += s * d1 / n
            a2 += s * d2 / n
            s *= 1.0 - (d1 + d2) / n
        f1[i], f2[i] = a1, a2
    sin = en_riesgo < min_en_riesgo
    return {"F1": np.where(sin, np.nan, f1), "F2": np.where(sin, np.nan, f2), "en_riesgo": en_riesgo}


# ---------------------------------------------------------------------------------------------
# analysis of one cut
# ---------------------------------------------------------------------------------------------
def _num(x) -> Optional[float]:
    x = float(x)
    return None if math.isnan(x) or math.isinf(x) else x


def _ic(t: Tuple[float, float, float]) -> Dict[str, Optional[float]]:
    return {"punto": _num(t[0]), "lo": _num(t[1]), "hi": _num(t[2])}


def _banda_split(d, k: int) -> np.ndarray:
    slots = np.arange(k + 1, JMAX + 1)
    return bandas(slots[None, :], d["duracion_nominal"].to_numpy("float64")[:, None])


def _aplicar_todas(cifs, params: Mapping[str, Dict], banda) -> Dict[str, Dict[str, np.ndarray]]:
    out = {"V0": {c: np.asarray(cifs[c], dtype="float64") for c in ("F1", "F2", "S")}}
    for v in VARIANTES:
        out[v] = recalibrar_cifs(cifs, params[v], banda if v == "V2" else None)
    return out


def _params_json(p: Mapping) -> Dict:
    return {"variante": p["variante"], "a": [[float(x) for x in fila] for fila in p["a"]], "b": [float(x) for x in p["b"]]}


def seleccionar(k: int, va, cifs_va, n_boot: int) -> Dict:
    """Fit the three variants on validation, cross-fit them (halves by program, both ways), score the out-of-fold curves."""
    h1, h2 = riesgos_desde_cifs(cifs_va)
    u = va["tiempo"].to_numpy("int64") - k
    causa = va["causa"].to_numpy("int64")
    banda = _banda_split(va, k)
    completos = {v: ajustar(h1, h2, u, causa, v, banda) for v in VARIANTES}
    mitad = mitades_por_programa(va["cod_programa"].to_numpy())
    oof = {v: {c: np.zeros_like(np.asarray(cifs_va[c], dtype="float64")) for c in ("F1", "F2", "S")} for v in VARIANTES}
    for m in (0, 1):
        ent, sal = mitad == m, mitad != m
        for v in VARIANTES:
            p = ajustar(h1[ent], h2[ent], u[ent], causa[ent], v, banda[ent])
            rec = recalibrar_cifs({c: np.asarray(cifs_va[c], dtype="float64")[sal] for c in ("F1", "F2", "S")}, p,
                                  banda[sal] if v == "V2" else None)
            for c in rec:
                oof[v][c][sal] = rec[c]
    grid = np.arange(k + 1, IBS_HASTA_SELECCION + 1)
    cols = slice(0, len(grid))
    F = {"V0": {c: np.asarray(cifs_va[c], dtype="float64") for c in ("F1", "F2", "S")}, **oof}
    tiempo, c_, seg = va["tiempo"].to_numpy(), va["causa"].to_numpy(), va["seguimiento_max"].to_numpy()
    e1 = {v: error_por_episodio(tiempo, c_, seg, F[v]["F1"][:, cols], grid, 1) for v in F}
    e2 = {v: error_por_episodio(tiempo, c_, seg, F[v]["F2"][:, cols], grid, 2) for v in F}
    cache: Dict[Tuple[str, str], Tuple[float, float, float]] = {}

    def delta(a, b):
        if (a, b) not in cache:
            cache[(a, b)] = ic_delta(e1[a], e1[b], n_boot, SEMILLA_BOOT)
        return cache[(a, b)]

    elegida = elegir(delta)
    return {
        "parametros_ajuste_completo": {v: _params_json(p) for v, p in completos.items()},
        "n_parametros": {"V1": 2, "V2": 6, "V3": 4},
        "mitades_episodios": [int((mitad == 0).sum()), int((mitad == 1).sum())],
        "elegibles": int((~np.isnan(e1["V0"])).sum()),
        "ibs_egreso_fuera_de_muestra": {v: _ic(ic_nivel(e1[v], n_boot)) for v in F},
        "ibs_salida_fuera_de_muestra": {v: _ic(ic_nivel(e2[v], n_boot)) for v in F},
        "delta_ibs_egreso_vs_V0": {v: _ic(delta(v, "V0")) for v in VARIANTES},
        "delta_ibs_salida_vs_V0": {v: _ic(ic_delta(e2[v], e2["V0"], n_boot, SEMILLA_BOOT)) for v in VARIANTES},
        "comparaciones_pareadas_ibs_egreso": {f"{a}_vs_{b}": _ic(delta(a, b)) for a, b in
                                              (("V1", "V0"), ("V3", "V0"), ("V2", "V0"), ("V3", "V1"), ("V2", "V1"), ("V2", "V3"))},
        "elegida": elegida,
        "_params": completos,
    }


def _evaluador(d, k: int, F1_por_variante: Mapping[str, np.ndarray], horizontes, ibs_hasta, device):
    slots = np.arange(k + 1, JMAX + 1)
    return M3.Evaluador(d["tiempo"], d["causa"], d["seguimiento_max"], slots, F1_por_variante, horizontes, ibs_hasta,
                        backend="torch" if device else "numpy", device=device)


def confirmar(k: int, split: str, d, cifs, params: Mapping[str, Dict], n_boot: int, device: Optional[str], log=print) -> Dict:
    """Metrics of V0 and the three variants (deltas paired against V0) on one confirmation split, with the benchmark's horizons."""
    cfg = CONFIRMACION[split]
    por_v = _aplicar_todas(cifs, params, _banda_split(d, k))
    ev = _evaluador(d, k, {v: por_v[v]["F1"] for v in por_v}, cfg["horizontes"], cfg["ibs_hasta"], device)
    t0 = time.perf_counter()
    bt = ev.bootstrap(n_boot=n_boot, seed=SEMILLA_BOOT, pares=[(v, "V0") for v in VARIANTES])
    log(f"k={k} {split}: bootstrap {n_boot} remuestreos, {time.perf_counter() - t0:.0f} s")
    slots = np.arange(k + 1, JMAX + 1)
    grid = np.arange(k + 1, cfg["ibs_hasta"] + 1)
    cols = slice(0, len(grid))
    t, c, seg = d["tiempo"].to_numpy(), d["causa"].to_numpy(), d["seguimiento_max"].to_numpy()
    e1 = {v: error_por_episodio(t, c, seg, por_v[v]["F1"][:, cols], grid, 1) for v in por_v}
    e2 = {v: error_por_episodio(t, c, seg, por_v[v]["F2"][:, cols], grid, 2) for v in por_v}
    claves = [f"{m}_{h}" for h in cfg["horizontes"] for m in ("c", "auc", "brier")] + ["ibs"]
    out: Dict = {"n": int(len(d)), "elegibles": {str(h): int((seg >= h).sum()) for h in cfg["horizontes"]},
                 "n_remuestreos": n_boot, "ibs_hasta": cfg["ibs_hasta"], "horizontes": list(cfg["horizontes"])}
    out["egreso"] = {v: {m: bt[v][m] for m in claves} for v in por_v}
    out["egreso_delta_vs_V0"] = {v: {m: bt[f"__delta__{v}__V0"][m] for m in claves} for v in VARIANTES}
    out["salida"] = {"ibs": {v: _ic(ic_nivel(e2[v], n_boot)) for v in por_v}, "ibs_delta_vs_V0": {}, "brier": {}, "brier_delta_vs_V0": {}}
    for v in VARIANTES:
        out["salida"]["ibs_delta_vs_V0"][v] = _ic(ic_delta(e2[v], e2["V0"], n_boot, SEMILLA_BOOT))
    for h in cfg["horizontes"]:
        eh = {v: error_en_horizonte(t, c, seg, por_v[v]["F2"][:, h - k - 1], h, 2) for v in por_v}
        out["salida"]["brier"][str(h)] = {v: _ic(ic_nivel(eh[v], n_boot)) for v in por_v}
        out["salida"]["brier_delta_vs_V0"][str(h)] = {v: _ic(ic_delta(eh[v], eh["V0"], n_boot, SEMILLA_BOOT)) for v in VARIANTES}
    out["calibracion"] = calibracion_vs_aj(k, d, por_v)
    out["_por_variante"] = por_v
    return out


def calibracion_vs_aj(k: int, d, por_v: Mapping[str, Mapping[str, np.ndarray]]) -> List[Dict]:
    """Mean predicted cumulative incidence (each variant) against Aalen-Johansen, among the episodes followed up to each slot."""
    t, c, seg = d["tiempo"].to_numpy(), d["causa"].to_numpy(), d["seguimiento_max"].to_numpy()
    filas = []
    for s in SLOTS_CALIBRACION:
        if s <= k or s > JMAX:
            continue
        el = seg >= s
        if el.sum() < MIN_ELEGIBLES:
            continue
        aj = M3.aalen_johansen(t[el], c[el], np.array([s]))
        filas.append({"slot": s, "n": int(el.sum()), "aj_egreso": float(aj["F1"][0]), "aj_salida": float(aj["F2"][0]),
                      "pred_egreso": {v: float(por_v[v]["F1"][el, s - k - 1].mean()) for v in por_v},
                      "pred_salida": {v: float(por_v[v]["F2"][el, s - k - 1].mean()) for v in por_v}})
    return filas


def tabla_d128(k: int, partes: Mapping, cifs: Mapping, params: Mapping[str, Dict]) -> Dict:
    """The predicted-vs-observed table of the D128 check (cohorts 2016-2022 at cut ``k``; groups 2018-19, 2019 alone and program
    8616), before (V0) and after each variant. Observed = pooled nonparametric incidence while >= MIN_EN_RIESGO are at risk."""
    import pandas as pd

    ss = [s for s in ("train", "valid", "test", "posterior") if s in partes and s in cifs]
    d = pd.concat([partes[s] for s in ss], ignore_index=True)
    por_v_split = {s: _aplicar_todas(cifs[s], params, _banda_split(partes[s], k)) for s in ss}
    por_v = {v: {c: np.concatenate([por_v_split[s][v][c] for s in ss]) for c in ("F1", "F2")} for v in ("V0", *VARIANTES)}
    sel = d["cohorte_anio"].between(2016, 2022).to_numpy()
    d, por_v = d.loc[sel].reset_index(drop=True), {v: {c: x[sel] for c, x in por_v[v].items()} for v in por_v}
    U = JMAX - k
    grupos = {"2018-19": d["cohorte_anio"].isin([2018, 2019]).to_numpy(),
              "2019 (test, fuera de muestra)": (d["cohorte_anio"] == 2019).to_numpy(),
              "2018 (validacion, dentro de muestra)": (d["cohorte_anio"] == 2018).to_numpy(),
              "8616": (d["cod_programa"].astype(str) == "8616").to_numpy()}
    out = {}
    for nombre, m in grupos.items():
        if not m.any():
            continue
        x = d.loc[m]
        obs = incidencia_observada((x["tiempo"] - k).to_numpy(), x["causa"].to_numpy(), np.arange(1, U + 1))
        filas = []
        for u in (2, 4, 6, 8, 10, 12, 14, U):
            if u > U:
                continue
            filas.append({"slot": u + k, "en_riesgo": int(obs["en_riesgo"][u - 1]), "obs_egreso": _num(obs["F1"][u - 1]),
                          "obs_salida": _num(obs["F2"][u - 1]),
                          "pred_egreso": {v: float(por_v[v]["F1"][m, u - 1].mean()) for v in por_v},
                          "pred_salida": {v: float(por_v[v]["F2"][m, u - 1].mean()) for v in por_v}})
        out[nombre] = {"n": int(m.sum()), "cortes": filas}
    return out


def analizar_k(k: int, partes: Mapping, cifs: Mapping, n_boot: int = 1000, n_boot_post: int = 300,
               device: Optional[str] = None, log=print) -> Dict:
    """Selection on validation, confirmation on test and posterior, D128 table. ``partes[split]`` are the episode rows (columns
    ``tiempo, causa, seguimiento_max, duracion_nominal, cod_programa, cohorte_anio``) and ``cifs[split]`` the curves of the kept
    model (``F1, F2, S`` of shape ``[n, JMAX - k]``)."""
    sel = seleccionar(k, partes["valid"], cifs["valid"], n_boot)
    params = sel.pop("_params")
    elegida = sel["elegida"]
    out: Dict = {"k": k, "seleccion": sel, "confirmacion": {}}
    deltas_egreso: Dict[str, Dict[str, Tuple[float, float, float]]] = {}
    for split in ("test", "posterior"):
        if split not in partes:
            continue
        conf = confirmar(k, split, partes[split], cifs[split], params, n_boot if split == "test" else n_boot_post, device, log)
        conf.pop("_por_variante")
        out["confirmacion"][split] = conf
        for v in VARIANTES:
            e = conf["egreso_delta_vs_V0"][v]["ibs"]
            deltas_egreso.setdefault(v, {})[split] = (e["punto"], e["lo"], e["hi"])
    out["adoptable"] = {v: bool(adoptable(deltas_egreso[v])) for v in deltas_egreso}
    out["adoptable_elegida"] = bool(elegida != "V0" and out["adoptable"].get(elegida, False))
    out["d128"] = tabla_d128(k, partes, cifs, params) if "train" in cifs else {}
    out["parametros"] = {v: _params_json(p) for v, p in params.items()}
    return out


# ---------------------------------------------------------------------------------------------
# command line
# ---------------------------------------------------------------------------------------------
def _limpio(x):
    if isinstance(x, dict):
        return {str(k): _limpio(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [_limpio(v) for v in x]
    if isinstance(x, (np.floating, float)):
        return _num(x)
    if isinstance(x, np.integer):
        return int(x)
    return x


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Post-hoc recalibration experiment of the kept T3 models.")
    ap.add_argument("--artefactos", default=None)
    ap.add_argument("--boot", type=int, default=1000)
    ap.add_argument("--boot-posterior", type=int, default=300)
    ap.add_argument("--ks", nargs="*", type=int, default=[0, 2, 4])
    ap.add_argument("--salida", default=None)
    ap.add_argument("--cpu", action="store_true", help="numpy evaluator instead of the GPU one")
    args = ap.parse_args(argv)
    from evaluation import modelos_conservados as MC
    from models import seguimiento as S
    from models import t3_data as TD3
    from pipelines.common.db import dev_connection

    art = Path(args.artefactos or S.ARTEFACTOS)
    salida = Path(args.salida) if args.salida else art / "recalibracion_t3.json"
    nombres = {k: n for (t, k, n) in MC.CLAVES if t == "t3"}
    device = None
    if not args.cpu:
        import torch

        device = "cuda" if torch.cuda.is_available() else None
    t0 = time.perf_counter()
    res: Dict = {"experimento": "recalibracion_posthoc_t3", "adoptado": False, "variantes": list(VARIANTES),
                 "bandas_V2": "hasta el semestre de la duracion nominal del programa; los 2 siguientes; despues",
                 "particion_de_la_validacion": "mitades por programa (la validacion tiene una sola cohorte, 2018)",
                 "n_remuestreos": {"seleccion": args.boot, "test": args.boot, "posterior": args.boot_posterior},
                 "semilla": SEMILLA_BOOT, "reproduccion": {}, "por_k": {}}
    with dev_connection() as conn:
        snap, sem = MC.snapshot_t3(conn)
        for k in args.ks:
            nombre = nombres[k]
            modelo = MC.cargar_o_ajustar(conn, "t3", k, nombre, art)           # raises ReproduccionFallida if it does not reproduce
            partes = TD3.particion(snap, k)
            cifs = {s: modelo.predecir_causas(partes[s], sem) for s in partes}
            res["reproduccion"][str(k)] = {"modelo": nombre, "test_max_dp": MC.verificar(modelo, conn, art),
                                           **_verificar_otras(partes, cifs, k, nombre, art)}
            print(f"k={k} {nombre}: reproduce {res['reproduccion'][str(k)]}", flush=True)
            res["por_k"][str(k)] = {"modelo": nombre, **analizar_k(k, partes, cifs, args.boot, args.boot_posterior, device,
                                                                  log=lambda m: print(m, flush=True))}
    res["segundos"] = round(time.perf_counter() - t0, 1)
    salida.parent.mkdir(parents=True, exist_ok=True)
    salida.write_text(json.dumps(_limpio(res), ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"escrito {salida} en {res['segundos']} s", flush=True)
    return 0


def _verificar_otras(partes, cifs, k: int, nombre: str, art: Path) -> Dict[str, float]:
    """Max |dF1| of valid and posterior against the saved predictions (aligned by episode id); test is checked by the gate."""
    out = {}
    for s in ("valid", "posterior"):
        ruta = art / "preds" / f"t3_k{k}_{s}.npz"
        if not ruta.exists():
            continue
        z = np.load(ruta)
        import pandas as pd

        pos = pd.Index(z["episodio_id"]).get_indexer(partes[s]["episodio_id"].to_numpy())
        if (pos < 0).any() or len(set(pos.tolist())) != len(z["episodio_id"]):
            raise RuntimeError(f"k={k} {s}: the rows are not those of the saved predictions")
        out[f"{s}_max_dp"] = float(np.max(np.abs(cifs[s]["F1"] - z[nombre][pos])))
        if out[f"{s}_max_dp"] > 1e-4:
            raise RuntimeError(f"k={k} {nombre} {s}: does not reproduce the saved predictions ({out[f'{s}_max_dp']:.3g})")
    return out


if __name__ == "__main__":
    raise SystemExit(main())
