"""Level shifts of the kept models for the 2024 regulation (D130), judged by a rule fixed before looking.

``python -m evaluation.ajuste_reglamento --artefactos artefactos`` writes ``artefactos/ajuste_reglamento_2024.json`` (aggregates only; gitignored).

The 2024 regulation (Decreto 64/2024) took effect in 202420; 202420 and 202510 are the transition (``rules_variables.TRANSICION_REGLAMENTO``)
and enter no fit. For every cell (task, ``k``, cause) of a KEPT model the shift is estimated on what was decided in ``ESTIMACION`` (202520) and
judged on what was decided in ``COMPROBACION`` (202610), without retraining anything:

* a shift ``a`` of the logit of the saved probability (T1, T4, T5, T6), or one shift per cause on the per-semester hazards (T3, variant V1 of
  ``recalibracion_t3``, so egress + exit + still-at-risk stays 1);
* it is ADOPTED only if the Brier score in the check period drops AND the 95 % interval of the paired person bootstrap (1,000 resamples,
  seed 7) of ``brier_despues - brier_antes`` lies entirely below 0 AND the check period holds at least ``MIN_EVENTOS_COMPROBACION`` events.
  Observed / expected is reported and never decides. No separate check period: not adopted. If adopted, the published shift is re-estimated on
  both periods.

"Decided in" is the semester where the label window of the row closes (T1: the horizon period; T4 / T5: slot ``k + 2``; T3: the calendar
period of each person-semester). The row is never placed by the date of its own event, which would select rows by their outcome.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np
import pandas as pd
from scipy.optimize import brentq
from scipy.special import expit, logit

from evaluation import recalibracion_t3 as RT3
from models.t3_data import JMAX
from pipelines.snapshots import rules as R
from pipelines.snapshots import rules_variables as RV

RAIZ = Path(__file__).resolve().parents[1]
ESTIMACION, COMPROBACION = "202520", "202610"
MIN_EVENTOS_COMPROBACION = 20
COTA = 6.0
N_BOOT, SEMILLA = 1000, 7
EPS = 1e-12
VERSION = 1
SUPUESTO = ("El mismo ajuste se aplica a todos los horizontes; se estimó con uno o dos semestres del reglamento nuevo.")
# Cells whose task has no KEPT model (no fitted object and no predictions after the 2023 cohort exist without retraining): never scored.
CELDAS_SIN_MODELO: Tuple[Tuple[str, int, Optional[str], str], ...] = (
    ("t4", 2, None, "sin_modelo_conservado"), ("t4", 4, None, "sin_modelo_conservado"), ("t6", 0, None, "sin_modelo_conservado"))
NOTA_SIN_MODELO = ("la tarea no tiene modelo conservado: sus predicciones guardadas llegan hasta la cohorte 2023 y puntuar 2025-2026 exigiría "
                   "reentrenar; sin comprobación no se adopta")


# ------------------------------------------------------------------------------------------------------ the shift
def aplicar_desplazamiento(p: np.ndarray, a: float) -> np.ndarray:
    """``sigmoid(logit(p) + a)`` (``p`` is kept inside ``[EPS, 1 - EPS]`` so the logit is finite)."""
    p = np.clip(np.asarray(p, dtype="float64"), EPS, 1.0 - EPS)
    return expit(logit(p) + a)


def desplazamiento_logit(p: np.ndarray, y: np.ndarray, cota: float = COTA) -> float:
    """Maximum-likelihood ``a`` of ``sigmoid(logit(p) + a)`` against ``y``, bounded to ``[-cota, cota]``. The score
    ``sum(y - sigmoid(logit(p) + a))`` is decreasing in ``a``, so the root is unique; with no event (or only events) the bound is returned,
    and with no rows there is nothing to fit (0)."""
    p = np.asarray(p, dtype="float64")
    y = np.asarray(y).astype("float64")
    if len(p) == 0:
        return 0.0
    z = logit(np.clip(p, EPS, 1.0 - EPS))

    def score(a: float) -> float:
        return float((y - expit(z + a)).sum())

    if score(-cota) <= 0:
        return -float(cota)
    if score(cota) >= 0:
        return float(cota)
    return float(brentq(score, -cota, cota, xtol=1e-10))


# ------------------------------------------------------------------------------------------------------ judging
def _brier(p: np.ndarray, y: np.ndarray) -> float:
    return float(np.mean((p - y) ** 2)) if len(p) else float("nan")


def _eo(p: np.ndarray, y: np.ndarray) -> Optional[float]:
    eventos = float(np.sum(y))
    return float(np.sum(p) / eventos) if eventos > 0 else None


def _redondear(x: Optional[float], d: int = 6) -> Optional[float]:
    return None if x is None or not np.isfinite(x) else round(float(x), d)


def ic_pareado_persona(delta_fila: np.ndarray, persona: np.ndarray, n_boot: int = N_BOOT, seed: int = SEMILLA) -> Tuple[float, float, float]:
    """``(delta, lo, hi)``: the mean of the per-row score difference and the 2.5 / 97.5 percentiles of its bootstrap, resampling PERSONS (all
    the rows of a person move together) with replacement. Deterministic for a seed."""
    d = np.asarray(delta_fila, dtype="float64")
    _, inv = np.unique(np.asarray(persona).astype(str), return_inverse=True)
    m = int(inv.max()) + 1 if len(inv) else 0
    suma = np.bincount(inv, weights=d, minlength=m)
    cuenta = np.bincount(inv, minlength=m).astype("float64")
    punto = float(d.mean()) if len(d) else float("nan")
    if m == 0:
        return punto, float("nan"), float("nan")
    rng = np.random.default_rng(seed)
    out = np.empty(n_boot)
    for ini in range(0, n_boot, 100):                                   # chunks keep the memory flat for large groups
        fin = min(ini + 100, n_boot)
        w = rng.multinomial(m, np.full(m, 1.0 / m), size=fin - ini).astype("float64")
        out[ini:fin] = (w @ suma) / (w @ cuenta)
    return punto, float(np.percentile(out, 2.5)), float(np.percentile(out, 97.5))


def juzgar(p_cmp: np.ndarray, y_cmp: np.ndarray, persona_cmp: np.ndarray, a: float, n_boot: int = N_BOOT, seed: int = SEMILLA,
           p_despues: Optional[np.ndarray] = None) -> Dict[str, Any]:
    """The fixed adoption rule on the check period. ``p_despues`` replaces the logit shift when the shift is not a plain logit shift (T3)."""
    p = np.asarray(p_cmp, dtype="float64")
    y = np.asarray(y_cmp).astype("float64")
    q = aplicar_desplazamiento(p, a) if p_despues is None else np.asarray(p_despues, dtype="float64")
    n, eventos = int(len(p)), int(round(float(y.sum())))
    antes, despues = _brier(p, y), _brier(q, y)
    if n:
        delta, lo, hi = ic_pareado_persona((q - y) ** 2 - (p - y) ** 2, persona_cmp, n_boot, seed)
    else:
        delta = lo = hi = float("nan")
    if eventos < MIN_EVENTOS_COMPROBACION:
        adoptado, motivo = False, "pocos_eventos"
    elif despues < antes and hi < 0:
        adoptado, motivo = True, "adoptado"
    else:
        adoptado, motivo = False, "no_mejora"
    return {"n": n, "eventos": eventos, "brier_antes": _redondear(antes), "brier_despues": _redondear(despues),
            "ic_delta": [_redondear(delta, 8), _redondear(lo, 8), _redondear(hi, 8)], "eo_antes": _redondear(_eo(p, y)),
            "eo_despues": _redondear(_eo(q, y)), "adoptado": bool(adoptado), "motivo": motivo}


# ------------------------------------------------------------------------------------------------------ cells
def _vacia(tarea: str, k: int, causa: Optional[str], modelo: str, motivo: str, n_est: int = 0, eventos_est: int = 0, n: int = 0,
           eventos: int = 0, **extra: Any) -> Dict[str, Any]:
    return {"tarea": tarea, "k": int(k), "causa": causa, "modelo": modelo, "a": None, "n_est": int(n_est), "eventos_est": int(eventos_est),
            "n": int(n), "eventos": int(eventos), "brier_antes": None, "brier_despues": None, "ic_delta": None, "eo_antes": None,
            "eo_despues": None, "adoptado": False, "motivo": motivo, **extra}


def celda_binaria(d: pd.DataFrame, tarea: str, k: int, causa: Optional[str], modelo: str) -> Dict[str, Any]:
    """One cell with a saved probability ``p`` and a 0/1 outcome ``y`` per row (``persona``, ``decidido`` = period where the row was decided).
    Shift fitted on ``ESTIMACION`` and judged on ``COMPROBACION``; a cell with rows in only one of the two periods is
    ``sin_periodo_comprobacion`` and keeps ``a = None``."""
    est = d.loc[d["decidido"] == ESTIMACION]
    cmp_ = d.loc[d["decidido"] == COMPROBACION]
    n_est, ev_est = int(len(est)), int(est["y"].sum())
    if not len(est) or not len(cmp_):
        return _vacia(tarea, k, causa, modelo, "sin_periodo_comprobacion", n_est, ev_est, len(cmp_), int(cmp_["y"].sum()))
    a = desplazamiento_logit(est["p"].to_numpy(), est["y"].to_numpy())
    r = juzgar(cmp_["p"].to_numpy(), cmp_["y"].to_numpy(), cmp_["persona"].to_numpy(), a)
    out = {"tarea": tarea, "k": int(k), "causa": causa, "modelo": modelo, "a": _redondear(a), "n_est": n_est, "eventos_est": ev_est, **r}
    if r["adoptado"]:
        both = pd.concat([est, cmp_])
        out["a_publicado"] = _redondear(desplazamiento_logit(both["p"].to_numpy(), both["y"].to_numpy()))
    return out


# ------------------------------------------------------------------------------------------------------ T3 (per-semester hazards)
def riesgos_desplazados(h1: np.ndarray, h2: np.ndarray, a: Tuple[float, float]) -> Tuple[np.ndarray, np.ndarray]:
    """Per-semester hazards after the V1 shift ``(a_egreso, a_salida)`` (a softmax against survival: the three outcomes still add up to 1)."""
    params = {"a": np.array([[a[0]], [a[1]]], dtype="float64"), "b": np.ones(2)}
    return RT3.aplicar_riesgos(np.asarray(h1, dtype="float64"), np.asarray(h2, dtype="float64"), params)


def ajuste_t3(h1: np.ndarray, h2: np.ndarray, clase: np.ndarray) -> Tuple[float, float]:
    """``(a_egreso, a_salida)`` of V1 (``recalibracion_t3.ajustar``) on person-semesters: one hazard pair and one class (0 alive, 1 egress,
    2 exit) per row. Clipped to ``+-COTA`` like the binary shift, so a cause with no event stays finite and the two kinds of cell share a bound."""
    h1, h2 = np.asarray(h1, dtype="float64"), np.asarray(h2, dtype="float64")
    m = len(h1)
    if m == 0:
        return 0.0, 0.0
    p = RT3.ajustar(h1[:, None], h2[:, None], np.ones(m, dtype="int64"), np.asarray(clase, dtype="int64"), "V1")
    return float(np.clip(p["a"][0, 0], -COTA, COTA)), float(np.clip(p["a"][1, 0], -COTA, COTA))


def semestre_en_periodo(d: pd.DataFrame, periodo: str, jmax: int = JMAX) -> pd.DataFrame:
    """The one person-semester of every episode of ``d`` (``periodo_admision``, ``k``, ``tiempo``, ``causa``) that falls in the calendar ``periodo``:
    the slot ``j`` of that period (1 = admission semester), ``u = j - k`` semesters after the cut. A row exists only while the person is at risk
    (``1 <= u <= tiempo - k``) and inside the horizon of the model (``u <= jmax - k``). ``clase`` is 0 (still at risk afterwards), 1 (egress) or 2
    (exit) in that semester. The original index is kept in ``fila``."""
    j = np.array([R.slot_de_periodo(periodo, str(a)) or 0 for a in d["periodo_admision"]], dtype="int64")
    k = d["k"].to_numpy("int64")
    tiempo = d["tiempo"].to_numpy("int64")
    u = j - k
    ok = (j >= 1) & (u >= 1) & (u <= jmax - k) & (j <= tiempo)
    out = d.loc[ok].copy()
    out["fila"] = np.flatnonzero(ok)
    out["u"] = u[ok]
    out["clase"] = np.where(tiempo[ok] == j[ok], d["causa"].to_numpy("int64")[ok], 0)
    return out


def _filas_t3(snapshot: pd.DataFrame, k: int) -> pd.DataFrame:
    """Rows of cut ``k`` outside the training cohorts (they are out-of-sample for the kept network or logistic model)."""
    d = snapshot.loc[(snapshot["k"] == k) & snapshot["split"].isin(["valid", "test", "posterior"])].copy()
    d["causa"] = d["causa"].astype("int64")
    return d.reset_index(drop=True)


def celdas_t3(d: pd.DataFrame, h1: np.ndarray, h2: np.ndarray, k: int, modelo: str) -> List[Dict[str, Any]]:
    """The two cells (egress, exit) of one ``k``. ``d`` = rows of ``_filas_t3``; ``h1`` / ``h2`` = their per-semester hazards ``[n, U]``."""
    est, cmp_ = semestre_en_periodo(d, ESTIMACION), semestre_en_periodo(d, COMPROBACION)

    def hz(s: pd.DataFrame) -> Tuple[np.ndarray, np.ndarray]:
        pos, cols = s["fila"].to_numpy(), s["u"].to_numpy() - 1
        return h1[pos, cols], h2[pos, cols]

    hest, hcmp = hz(est), hz(cmp_)
    nombres = (("egreso", 1), ("salida", 2))
    if not len(est) or not len(cmp_):
        return [_vacia("t3", k, c, modelo, "sin_periodo_comprobacion", len(est), int((est["clase"] == i).sum()), len(cmp_),
                       int((cmp_["clase"] == i).sum())) for c, i in nombres]
    a = ajuste_t3(hest[0], hest[1], est["clase"].to_numpy())
    despues = riesgos_desplazados(hcmp[0], hcmp[1], a)
    personas = cmp_["persona_key"].to_numpy()
    publicado: Optional[Tuple[float, float]] = None
    out = []
    for (c, i) in nombres:
        y = (cmp_["clase"].to_numpy() == i).astype(float)
        r = juzgar(hcmp[i - 1], y, personas, a[i - 1], p_despues=despues[i - 1])
        cel = {"tarea": "t3", "k": int(k), "causa": c, "modelo": modelo, "a": _redondear(a[i - 1]), "n_est": int(len(est)),
               "eventos_est": int((est["clase"] == i).sum()), **r}
        if r["adoptado"]:
            if publicado is None:
                junto = pd.concat([est, cmp_])
                h = (np.concatenate([hest[0], hcmp[0]]), np.concatenate([hest[1], hcmp[1]]))
                publicado = ajuste_t3(h[0], h[1], junto["clase"].to_numpy())
            cel["a_publicado"] = _redondear(publicado[i - 1])
        out.append(cel)
    return out


# ------------------------------------------------------------------------------------------------------ scoring the kept models
def _decidido_t1(snap: pd.DataFrame) -> pd.Series:
    return snap["periodo_horizonte"].astype(str)


def datos_t1(conn, artefactos: Path, k: int, nombre: str) -> pd.DataFrame:
    """Rows of the T1 snapshot at cut ``k`` decided in the two periods (observed outcome), scored by the kept model (probability of NOT continuing)."""
    from evaluation import modelos_conservados as MC

    snap = MC.snapshot_t1(conn)
    m = (snap["k"] == k) & _decidido_t1(snap).isin([ESTIMACION, COMPROBACION]) & (snap["estado_muestra"] == "observada") & snap["continua"].notna()
    filas = snap.loc[m].reset_index(drop=True)
    modelo = MC.cargar_o_ajustar(conn, "t1", k, nombre, artefactos)
    entrada = MC._t1_pit(conn, snap, k, filas=filas) if nombre == "cb_ben_pit" else filas
    p = np.asarray(modelo.predecir(entrada), dtype="float64")
    return pd.DataFrame({"p": p, "y": (~filas["continua"].astype(bool)).astype(int).to_numpy(), "persona": filas["persona_key"].to_numpy(),
                         "decidido": _decidido_t1(filas).to_numpy()})


def datos_t5(conn, artefactos: Path, k: int, nombre: str = "lr_umb") -> pd.DataFrame:
    """Rows of the T5 snapshot at cut ``k`` whose label window (slots ``k + 1`` and ``k + 2``) closes in one of the two periods, scored by the
    kept model; ``y`` = academic elimination in the window (the label of the model, ``grupos_todos.etiqueta_t45``)."""
    from evaluation import grupos_todos as GT
    from evaluation import modelos_conservados as MC

    snap, sem = MC.snapshot_t5(conn)
    d = snap.loc[(snap["k"] == k) & snap["resultado"].isin(["continua", "egreso", "transicion", "eliminacion", "otra_salida"])].copy()
    cortes = [R.corte_periodo(str(a), k) for a in d["periodo_admision"]]
    d["decidido"] = [R.horizonte_periodo(c, 2) if c else None for c in cortes]
    d = d.loc[d["decidido"].isin([ESTIMACION, COMPROBACION])].reset_index(drop=True)
    for c in ("eliminacion_academica", "eliminacion_efectiva"):
        d[c] = d[c].astype("boolean").fillna(False)
    modelo = MC.cargar_o_ajustar(conn, "t5", k, nombre, artefactos)
    p = np.asarray(modelo.predecir(d, sem), dtype="float64")
    return pd.DataFrame({"p": p, "y": GT.etiqueta_t45(d, "T5"), "persona": d["persona_key"].to_numpy(), "decidido": d["decidido"].to_numpy()})


def celdas_t3_kept(conn, artefactos: Path, k: int, nombre: str) -> List[Dict[str, Any]]:
    from evaluation import modelos_conservados as MC

    snap, sem = MC.snapshot_t3(conn)
    d = _filas_t3(snap, k)                                              # a row with no semester in either period simply produces no person-semester
    modelo = MC.cargar_o_ajustar(conn, "t3", k, nombre, artefactos)
    c = modelo.predecir_causas(d, sem)
    h1, h2 = RT3.riesgos_desde_cifs({x: np.asarray(c[x], dtype="float64") for x in ("F1", "F2", "S")})
    return celdas_t3(d, h1, h2, k, nombre)


# ------------------------------------------------------------------------------------------------------ document
def construir(conn, artefactos: Path, log=print) -> Dict[str, Any]:
    """The whole document. Each kept model is verified against its saved predictions by ``cargar_o_ajustar`` (nothing is retrained)."""
    from evaluation import modelos_conservados as MC

    artefactos = Path(artefactos)
    celdas: List[Dict[str, Any]] = []
    for (tarea, k, nombre) in MC.CLAVES:
        if tarea == "t1" and (k, nombre) in ((1, "cb_ben_pit"), (2, "lr_acad")):
            celdas.append(celda_binaria(datos_t1(conn, artefactos, k, nombre), "t1", k, None, nombre))
        elif tarea == "t3":
            celdas.extend(celdas_t3_kept(conn, artefactos, k, nombre))
        elif tarea == "t5":
            celdas.append(celda_binaria(datos_t5(conn, artefactos, k, nombre), "t5", k, None, nombre))
        else:
            continue
        for c in celdas[-(2 if tarea == "t3" else 1):]:
            log(resumen_celda(c))
    for (tarea, k, causa, motivo) in CELDAS_SIN_MODELO:
        c = _vacia(tarea, k, causa, "sin_modelo_conservado", "sin_periodo_comprobacion", nota=NOTA_SIN_MODELO)
        celdas.append(c)
        log(resumen_celda(c))
    return {"version": VERSION, "estimacion": ESTIMACION, "comprobacion": COMPROBACION, "transicion": list(RV.TRANSICION_REGLAMENTO),
            "celdas": celdas, "supuesto": SUPUESTO}


def resumen_celda(c: Mapping[str, Any]) -> str:
    def f(x, d=4):
        return "-" if x is None else f"{x:.{d}f}"

    ic = c["ic_delta"]
    return (f"{c['tarea']} k={c['k']} {c['causa'] or '-':7} {c['modelo']:22} est n={c['n_est']} ev={c['eventos_est']} a={f(c['a'], 3)} | "
            f"chk n={c['n']} ev={c['eventos']} brier {f(c['brier_antes'], 5)}->{f(c['brier_despues'], 5)} "
            f"IC[{f(ic[1], 5) if ic else '-'}, {f(ic[2], 5) if ic else '-'}] E/O {f(c['eo_antes'], 2)}->{f(c['eo_despues'], 2)} "
            f"{'ADOPTADO' if c['adoptado'] else 'no'} ({c['motivo']})")


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--artefactos", type=Path, default=RAIZ / "artefactos")
    args = parser.parse_args(argv)
    try:
        from pipelines.common.db import dev_connection

        with dev_connection() as conn:
            doc = construir(conn, args.artefactos)
        destino = args.artefactos / "ajuste_reglamento_2024.json"
        tmp = destino.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(doc, ensure_ascii=False, allow_nan=False, indent=1), encoding="utf-8")
        tmp.replace(destino)
        print(f"escrito {destino}: {sum(1 for c in doc['celdas'] if c['adoptado'])} de {len(doc['celdas'])} celdas adoptadas")
    except Exception as exc:  # no secrets in these messages
        print(f"ERROR: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
