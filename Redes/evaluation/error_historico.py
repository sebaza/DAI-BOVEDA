"""Ranges of the projection that carry the HISTORICAL error of the kept models, measured in percentage points (aggregates only; no model is trained).

The old range was the normal interval of a sum of independent Bernoulli variables: it assumes the probabilities are exact, so it only
holds the sampling noise. Measured on past out-of-time cohorts the observed totals fell inside it 4/10 (T1), 1/24 (T3) and 2/8 (T5) times.

Method (fixed in advance, not tuned to the coverage; it replaces a first logit-offset version that was discarded, see docs/10_benchmark_t3.md §14):

1. For a CELL (population, quantity, conditioning point ``u0`` and lead ``u``) and a historical cohort of ``n`` students, the cohort error is
   ``e = (observed - expected) / n``, in points of the cohort. The scale is ``r = sqrt(mean(e^2))`` over the ``m`` usable cohorts, measured around 0
   (a systematic bias widens the range). No offsets, no continuity correction: a cell where almost nobody has the outcome has a tiny error.
2. The shift half-width of a cell with ``n`` students is ``t * r * n`` (``t`` the two-sided 95 % Student quantile with ``m`` degrees of freedom),
   symmetric; the sampling half-width is ``1.96 sqrt(sum p (1 - p))``. They combine in quadrature, clipped to ``[0, n]``. The central value
   is never shifted.
3. A group whose students belong to several cells adds the shift half-widths of its cells linearly (same direction of error), each with its OWN
   scale; sampling parts add in quadrature. A block that adds populations follows the same rule.
4. A program adds a between-program scale ``r_g`` (method of moments on the program errors beyond their cohort error and beyond what binomial
   sampling explains, floored at 0, programs with ``n >= MIN_PROGRAMA``) and uses ``sqrt(r^2 + r_g^2)``; a faculty or the whole university uses ``r``.
5. A T3 lead with fewer than ``MIN_COHORTES`` followed cohorts takes the scale of the NEAREST observed lead (the largest ``u`` below it with
   enough cohorts, same ``k``, quantity and ``u0``; else the nearest ``u0`` with data) and is flagged ``extrapolado``. Nothing at all: no range
   (``None``, "sin rango validado"), never invented.

With 2 to 6 cohorts the scale is approximate, and the leads of one cohort overlap (they are not independent): the range is a measured order of
magnitude, not an exact 95 % guarantee.
"""
from __future__ import annotations

from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np
from scipy.stats import t as t_student

Z95 = 1.96
MIN_PROGRAMA = 30               # programs below this size do not enter the between-program scale
MIN_ELEGIBLES = 30              # a T3 cell needs this many students at risk and followed up for a cohort to count
MIN_COHORTES = 2                # fewer usable cohorts than this: use the nearest observed lead
COHORTES_T3 = (2018, 2019, 2020)          # 2018 is the validation cohort (it chose the early stopping), 2019-2020 the test ones
COHORTES_T5 = {2: (2021, 2022), 4: (2020, 2021)}      # window before 202420 and not the pandemic moratorium
COHORTES_T1_PIT = (2024, 2025)
COHORTES_T1_ACAD = (2020, 2021, 2022, 2023)
CANTIDADES_T3 = ("egreso", "salida", "siguen")


# ------------------------------------------------------------------------------------------------------ scale
def t_cuantil(m: int) -> float:
    return float(t_student.ppf(0.975, max(int(m), 1)))


def error_cohorte(p: np.ndarray, y: np.ndarray) -> float:
    """``(observed - expected) / n`` of one cohort or group, in points (a proportion of its students)."""
    p = np.asarray(p, dtype="float64")
    return float((np.asarray(y, dtype="float64").sum() - p.sum()) / max(p.size, 1))


def varianza_entre_grupos(e_grupo: np.ndarray, e_cohorte: np.ndarray, muestreo: np.ndarray) -> float:
    """Method of moments: mean squared error of the groups beyond their cohort's, minus the mean sampling variance of a group error
    (``sum p (1 - p) / n_group^2``), floored at 0."""
    eg, ec, v = (np.asarray(x, dtype="float64") for x in (e_grupo, e_cohorte, muestreo))
    if eg.size == 0:
        return 0.0
    return float(max(0.0, np.mean((eg - ec) ** 2) - np.mean(v)))


def _grupos(programa: np.ndarray, minimo: int = MIN_PROGRAMA):
    prog = np.asarray(programa).astype(str)
    for nombre in np.unique(prog):
        m = prog == nombre
        if int(m.sum()) >= minimo:
            yield nombre, m


def escala_de_registros(registros: Sequence[Mapping[str, Any]]) -> Optional[Dict[str, Any]]:
    """Scales of a cell from its historical records (one per cohort: ``cohorte``, ``p`` probabilities, ``y`` 0/1 outcomes, ``programa``):
    ``r`` (points), ``r_g`` (between programs, points), ``m`` (cohorts) and the cohorts they come from. ``None`` without records."""
    if not registros:
        return None
    errores, eg, ec, v = [], [], [], []
    for r in registros:
        p, y = np.asarray(r["p"], dtype="float64"), np.asarray(r["y"])
        e = error_cohorte(p, y)
        errores.append(e)
        for _, m in _grupos(r["programa"]):
            eg.append(error_cohorte(p[m], y[m]))
            ec.append(e)
            v.append(float((p[m] * (1.0 - p[m])).sum()) / int(m.sum()) ** 2)
    return {"r": float(np.sqrt(np.mean(np.square(errores)))), "m": len(errores),
            "r_g": float(np.sqrt(varianza_entre_grupos(np.array(eg), np.array(ec), np.array(v)))) if eg else 0.0,
            "cohortes": sorted(int(r["cohorte"]) for r in registros), "extrapolado": False}


# ------------------------------------------------------------------------------------------------------ range
def componente(p: np.ndarray, esc: Optional[Mapping[str, Any]], programa: bool = False) -> Dict[str, Any]:
    """The pieces of one cell's range: expected count, shift half-width (``lo_d`` = ``hi_d`` = ``t r n``) and sampling half-width (``samp``).
    ``esc`` ``None``: no validated scale, the range is left out (``sin_rango``)."""
    p = np.asarray(p, dtype="float64")
    e, n = float(p.sum()), int(p.size)
    if esc is None:
        return {"e": e, "n": n, "sin_rango": True}
    r = float(np.hypot(esc["r"], esc.get("r_g", 0.0))) if programa else float(esc["r"])
    medio = t_cuantil(esc["m"]) * r * n
    return {"e": e, "n": n, "lo_d": medio, "hi_d": medio, "samp": Z95 * float(np.sqrt((p * (1.0 - p)).sum())), "m": int(esc["m"]),
            "extrapolado": bool(esc.get("extrapolado", False))}


def combinar(componentes: Sequence[Mapping[str, Any]]) -> Optional[Dict[str, Any]]:
    """Total of one or more cells: shift half-widths add linearly, sampling in quadrature, then both combine in quadrature around the point
    estimate, clipped to ``[0, n]``. A cell without a scale leaves ``lo`` / ``hi`` as ``None``."""
    if not componentes:
        return None
    e, n = sum(c["e"] for c in componentes), sum(c["n"] for c in componentes)
    if any(c.get("sin_rango") for c in componentes):
        return {"esperados": e, "lo": None, "hi": None, "generaciones": None, "rango_extrapolado": False}
    muestreo = float(np.sqrt(sum(c["samp"] ** 2 for c in componentes)))
    lo = e - float(np.hypot(sum(c["lo_d"] for c in componentes), muestreo))
    hi = e + float(np.hypot(sum(c["hi_d"] for c in componentes), muestreo))
    return {"esperados": e, "lo": float(np.clip(lo, 0.0, n)), "hi": float(np.clip(hi, 0.0, n)),
            "generaciones": min(c["m"] for c in componentes), "rango_extrapolado": any(c["extrapolado"] for c in componentes)}


# ------------------------------------------------------------------------------------------------------ scales of every population
class Escalas:
    """Scales of the projected populations.

    ``fijas``: ``{(tarea, k, cantidad): [records]}`` for T1 and T5 (one scale per population). ``t3``: ``{k: [cohort curves]}`` with
    ``cohorte``, ``causas`` (``F1``, ``F2``, ``S``), ``tiempo``, ``causa``, ``seguimiento``, ``programa``; its scale is built per CELL
    ``(k, cantidad, u0, u)``: the students still at risk ``u0`` semesters after the cut, graduated / left / still studying ``u`` semesters after
    it, conditioned as ``evaluation.perspectiva_t3.condicionado`` conditions the projection, and only among those followed up to that slot."""

    def __init__(self, t3: Optional[Mapping[int, Sequence[Mapping[str, Any]]]] = None,
                 fijas: Optional[Mapping[Tuple[str, int, str], Sequence[Mapping[str, Any]]]] = None):
        self._t3 = dict(t3 or {})
        self._fijas = dict(fijas or {})
        self._celdas: Dict[Tuple[int, str, int, int], Optional[Dict[str, Any]]] = {}
        self._fijo: Dict[Tuple[str, int, str], Optional[Dict[str, Any]]] = {}
        self._usadas: Dict[Tuple[int, str, int, int], Dict[str, Any]] = {}
        self._usadas_fijas: Dict[Tuple[str, int, str], Dict[str, Any]] = {}

    def _tope(self, k: int) -> int:
        return max((int(np.asarray(h["causas"]["F1"]).shape[1]) for h in self._t3.get(int(k), [])), default=0)

    # -- T3 cells
    def registros_t3(self, k: int, cantidad: str, u0: int, u: int) -> List[Dict[str, Any]]:
        """Historical records of one cell: ``p`` the conditional probability of ``cantidad``, ``y`` what happened."""
        from evaluation import perspectiva_t3 as PT

        out = []
        for h in self._t3.get(int(k), []):
            tiempo, causa, seg = np.asarray(h["tiempo"]), np.asarray(h["causa"]), np.asarray(h["seguimiento"])
            el = (tiempo > k + u0) & (seg >= k + u)               # at risk after u0 semesters and really followed up to the slot
            if int(el.sum()) < MIN_ELEGIBLES:
                continue
            causas = {c: np.asarray(h["causas"][c])[el] for c in ("F1", "F2", "S")}
            g, l, r = PT.condicionado(causas, np.full(int(el.sum()), u0), np.full(int(el.sum()), u))
            hecho = tiempo[el] <= k + u
            y1, y2 = hecho & (causa[el] == 1), hecho & (causa[el] == 2)
            p, y = {"egreso": (g, y1), "salida": (l, y2), "siguen": (r, ~(y1 | y2))}[cantidad]
            out.append({"cohorte": int(h["cohorte"]), "p": p, "y": y.astype(int), "programa": np.asarray(h["programa"])[el]})
        return out

    def _celda(self, k: int, cantidad: str, u0: int, u: int) -> Optional[Dict[str, Any]]:
        clave = (int(k), cantidad, int(u0), int(u))
        if clave not in self._celdas:
            regs = self.registros_t3(*clave)
            self._celdas[clave] = escala_de_registros(regs) if len(regs) >= MIN_COHORTES else None
        return self._celdas[clave]

    def t3(self, k: int, cantidad: str, u0: int, u: int) -> Optional[Dict[str, Any]]:
        """Scale of a cell. With fewer than ``MIN_COHORTES`` followed cohorts: the NEAREST observed lead (the largest ``u`` below it with
        enough cohorts; else the nearest ``u0`` with data), flagged ``extrapolado``. ``None`` when nothing was observed."""
        if u <= u0:
            return None
        cel = self._celda(k, cantidad, u0, u)
        if cel is not None:
            return cel
        tope = self._tope(k)
        for otro in sorted(range(0, tope), key=lambda x: (abs(x - u0), x)):
            for x in range(min(u, tope), otro, -1):
                cel = self._celda(k, cantidad, otro, x)
                if cel is not None:
                    return {**cel, "extrapolado": True}
        return None

    def componentes(self, p, tarea: str, k: int, cantidad: str, u0, u, programa: bool = False) -> List[Dict[str, Any]]:
        """Range pieces of a group of students with probabilities ``p``: one per cell for T3 (each student in its own ``(u0, u)`` cell with its
        own scale), one for T1 and T5. A cell without a scale comes back as ``sin_rango``."""
        p = np.asarray(p, dtype="float64")
        if tarea != "t3":
            clave = (tarea, int(k), cantidad)
            if clave not in self._fijo:
                self._fijo[clave] = escala_de_registros(self._fijas.get(clave, []))
            if self._fijo[clave] is not None:
                self._usadas_fijas[clave] = self._fijo[clave]
            return [componente(p, self._fijo[clave], programa)]
        if u0 is None or u is None:
            return [componente(p, None, programa)]
        a, b = np.asarray(u0, dtype="float64"), np.asarray(u, dtype="float64")
        valido = np.isfinite(a) & np.isfinite(b) & (b > a)
        out = []
        for par in sorted({(int(x), int(y)) for x, y in zip(a[valido], b[valido])}):
            m = valido & (a == par[0]) & (b == par[1])
            esc = self.t3(k, cantidad, par[0], par[1])
            if esc is not None:
                self._usadas[(int(k), cantidad, par[0], par[1])] = esc
            out.append(componente(p[m], esc, programa))
        return out or [componente(p, None, programa)]

    def resumen(self) -> Dict[str, Any]:
        """The scales that were actually used, with the cohorts they come from (published in the document); ``r`` and ``r_g`` in points of n."""
        def uno(c):
            return {"r": round(float(c["r"]), 5), "r_g": round(float(c["r_g"]), 5), "m": int(c["m"]), "cohortes": list(c["cohortes"]),
                    "extrapolado": bool(c["extrapolado"])}

        return {"unidad": "puntos (proporción de los estudiantes)",
                "t3": [{"k": k, "cantidad": q, "u0": a, "u": b, **uno(c)} for (k, q, a, b), c in sorted(self._usadas.items())],
                "fijas": [{"tarea": t, "k": k, "cantidad": q, **uno(c)} for (t, k, q), c in sorted(self._usadas_fijas.items())]}


# ------------------------------------------------------------------------------------------------------ validation
def _cubre(y: float, comp: Mapping[str, Any]) -> bool:
    r = combinar([comp])
    return r["lo"] is not None and r["lo"] <= y <= r["hi"]


def validar_registros(registros: Sequence[Mapping[str, Any]], min_otras: int = 1) -> Dict[str, Any]:
    """Leave-one-cohort-out: each record is scored with the scales of the OTHER records. ``antes`` counts the observed totals inside the old
    Bernoulli range, ``despues`` inside the new one; the same per program (``n >= MIN_PROGRAMA``). Widths are medians of ``(hi - lo) / n``
    (``ancho_puntos_mediano``) and of ``(hi - lo) / expected`` (``ancho_relativo_mediano``). A record is scored only when at least
    ``min_otras`` other records exist."""
    tot = {"n": 0, "antes": 0, "despues": 0}
    prog = {"n": 0, "antes": 0, "despues": 0}
    w = {"total": ([], []), "programa": ([], [])}
    for i, r in enumerate(registros):
        otros = [x for j, x in enumerate(registros) if j != i]
        esc = escala_de_registros(otros) if len(otros) >= min_otras else None
        if esc is None:
            continue
        p, y = np.asarray(r["p"], dtype="float64"), np.asarray(r["y"])
        unidades = [("total", np.ones(p.size, dtype=bool), False)] + [("programa", m, True) for _, m in _grupos(r["programa"])]
        for tipo, m, es_prog in unidades:
            comp_antes = componente(p[m], {"r": 0.0, "r_g": 0.0, "m": 1})
            comp = componente(p[m], esc, es_prog)
            acum = tot if tipo == "total" else prog
            acum["n"] += 1
            acum["antes"] += int(_cubre(float(y[m].sum()), comp_antes))
            acum["despues"] += int(_cubre(float(y[m].sum()), comp))
            c = combinar([comp])
            w[tipo][0].append((c["hi"] - c["lo"]) / comp["n"])
            if comp["e"] > 0:
                w[tipo][1].append((c["hi"] - c["lo"]) / comp["e"])
    for acum, tipo in ((tot, "total"), (prog, "programa")):
        acum["ancho_puntos_mediano"] = float(np.median(w[tipo][0])) if w[tipo][0] else None
        acum["ancho_relativo_mediano"] = float(np.median(w[tipo][1])) if w[tipo][1] else None
    return {"total": tot, "programa": prog}


# ------------------------------------------------------------------------------------------------------ history (database + saved predictions)
def _al(ids, d, col: str):
    import pandas as pd

    pos = pd.Index(d[col]).get_indexer(ids)
    if (pos < 0).any():
        raise ValueError("saved predictions do not match the snapshot rows")
    return d.iloc[pos].reset_index(drop=True)


def registros_t1(conn, artefactos) -> List[Dict[str, Any]]:
    """T1 k = 1, probability of CONTINUING against what happened: ``cb_ben_pit`` for the cohorts 2024-2025 and, for 2020-2023, ``cb_acad``
    (the same CatBoost family without the benefit inputs; the only k = 1 out-of-time history older than the benefit data)."""
    from pathlib import Path

    from evaluation import modelos_conservados as MC

    preds = Path(artefactos) / "preds"
    snap = MC.snapshot_t1(conn)
    s1 = snap[(snap["k"] == 1) & (snap["estado_muestra"] == "observada") & snap["continua"].notna()]
    out: List[Dict[str, Any]] = []

    def agregar(ids, p_no_continua, cohortes):
        d = _al(ids, s1, "episodio_id")
        p = 1.0 - np.asarray(p_no_continua, dtype="float64")
        for c in cohortes:
            m = (d["cohorte_anio"] == c).to_numpy()
            if m.any():
                out.append({"cohorte": int(c), "p": p[m], "y": d["continua"].astype(bool).astype(int).to_numpy()[m],
                            "programa": d["cod_programa"].astype(str).to_numpy()[m]})

    z = np.load(preds / "t1_nuevas_pit_k1.npz")
    ids = z["episodio"]
    ok = np.isin(ids, s1["episodio_id"].to_numpy())
    agregar(ids[ok], z["pit__cb_ben_pit"][ok], COHORTES_T1_PIT)
    z = np.load(preds / "t1_nuevas_k1.npz")
    for s in ("valid", "test"):
        ids = z[f"episodio_{s}"]
        ok = np.isin(ids, s1["episodio_id"].to_numpy())
        agregar(ids[ok], z[f"{s}__cb_acad"][ok], COHORTES_T1_ACAD)
    return out


def registros_t5(conn, artefactos, k: int) -> List[Dict[str, Any]]:
    """T5 (academic elimination, ``lr_umb``) at ``k``: only the cohorts of ``COHORTES_T5`` (label window before 202420, not the pandemic
    moratorium). Every one must have ``horizonte_e_dudoso`` false."""
    from pathlib import Path

    from evaluation import grupos_todos as GT
    from evaluation import modelos_conservados as MC

    snap = MC.snapshot_t5(conn)[0]
    snap = snap[snap["resultado"].isin(["continua", "egreso", "transicion", "eliminacion", "otra_salida"])].copy()
    for b in ("eliminacion_academica", "eliminacion_efectiva"):
        snap[b] = snap[b].astype("boolean").fillna(False)
    out = []
    for s in ("valid", "test"):
        z = np.load(Path(artefactos) / "preds" / f"t45_k{k}_{s}.npz")
        d = _al(z["episodio_id"], snap[(snap["k"] == k) & (snap["split"] == s)], "episodio_id")
        y, p = GT.etiqueta_t45(d, "T5"), z["T5__lr_umb"].astype("float64")
        for c in COHORTES_T5[k]:
            m = (d["cohorte_anio"] == c).to_numpy()
            if not m.any():
                continue
            if d.loc[m, "horizonte_e_dudoso"].astype(bool).any():
                raise ValueError(f"T5 k={k} cohort {c} has an uncertain horizon: it cannot be a usable cohort")
            out.append({"cohorte": int(c), "p": p[m], "y": y[m], "programa": d["cod_programa"].astype(str).to_numpy()[m]})
    return out


def historia_t3(conn, artefactos, k: int) -> List[Dict[str, Any]]:
    """Curves ``F1`` / ``F2`` / ``S`` of the kept T3 model of ``k`` on the cohorts of ``COHORTES_T3`` (validation 2018, test 2019-2020) with what
    happened. The kept model is verified against its saved predictions (``cargar_o_ajustar``) and nothing is retrained."""
    from pathlib import Path

    from evaluation import modelos_conservados as MC
    from models import t3_data as TD3

    nombre = next(n for (t, kk, n) in MC.CLAVES if t == "t3" and kk == k)
    modelo = MC.cargar_o_ajustar(conn, "t3", k, nombre, Path(artefactos))
    snap, sem = MC.snapshot_t3(conn)
    partes = TD3.particion(snap, k)
    out = []
    for s in ("valid", "test"):
        d = partes[s]
        if not len(d):
            continue
        c = modelo.predecir_causas(d, sem)
        for coh in COHORTES_T3:
            m = (d["cohorte_anio"] == coh).to_numpy()
            if m.any():
                out.append({"cohorte": int(coh), "k": int(k), "causas": {x: np.asarray(c[x])[m] for x in ("F1", "F2", "S")},
                            "tiempo": d["tiempo"].to_numpy()[m], "causa": d["causa"].to_numpy()[m],
                            "seguimiento": d["seguimiento_max"].to_numpy()[m], "programa": d["cod_programa"].astype(str).to_numpy()[m]})
    return out


def cargar_historia(conn, artefactos) -> Escalas:
    """The ``Escalas`` of every projected population from the saved out-of-time history (aggregates; nothing is published per person)."""
    fijas: Dict[Tuple[str, int, str], List[Dict[str, Any]]] = {("t1", 1, "continua"): registros_t1(conn, artefactos)}
    for k in COHORTES_T5:
        fijas[("t5", k, "eliminacion")] = registros_t5(conn, artefactos, k)
    return Escalas(t3={k: historia_t3(conn, artefactos, k) for k in (0, 2, 4)}, fijas=fijas)


def validacion(escalas: Escalas, u0: int = 1) -> Dict[str, Any]:
    """Leave-one-cohort-out tables: T1, T5 and every T3 cell ``(k, cantidad, u0, u)`` with its cohorts, before (Bernoulli) and after."""
    out: Dict[str, Any] = {"t1": validar_registros(escalas._fijas[("t1", 1, "continua")]), "t5": {}, "t3": {}}
    for (tarea, k, q), regs in escalas._fijas.items():
        if tarea == "t5":
            out["t5"][str(k)] = validar_registros(regs)
    medidas = ("ancho_puntos_mediano", "ancho_relativo_mediano")
    for k in escalas._t3:
        for q in CANTIDADES_T3:
            por_lead = {}
            suma = {t: {"n": 0, "antes": 0, "despues": 0} for t in ("total", "programa")}
            anchos = {(t, m): [] for t in suma for m in medidas}
            for u in range(u0 + 1, escalas._tope(k) + 1):
                regs = escalas.registros_t3(k, q, u0, u)
                if len(regs) < 3:                                   # leave-one-out needs at least two OTHER cohorts
                    continue
                v = validar_registros(regs, min_otras=2)
                por_lead[str(u)] = {"cohortes": [r["cohorte"] for r in regs], **v}
                for tipo in suma:
                    for c in ("n", "antes", "despues"):
                        suma[tipo][c] += v[tipo][c]
                    for m in medidas:
                        if v[tipo][m] is not None:
                            anchos[(tipo, m)].append(v[tipo][m])
            for tipo in suma:
                for m in medidas:
                    suma[tipo][m] = float(np.median(anchos[(tipo, m)])) if anchos[(tipo, m)] else None
            out["t3"].setdefault(str(k), {})[q] = {**suma, "por_lead": por_lead}
    return out


def main(argv: Optional[List[str]] = None) -> int:
    import argparse
    import json
    import sys
    from pathlib import Path

    parser = argparse.ArgumentParser(description="Leave-one-cohort-out coverage of the projection ranges (aggregates only).")
    parser.add_argument("--artefactos", type=Path, default=Path(__file__).resolve().parents[1] / "artefactos")
    args = parser.parse_args(argv)
    try:
        from pipelines.common.db import dev_connection

        with dev_connection() as conn:
            esc = cargar_historia(conn, args.artefactos)
        doc = validacion(esc)
        destino = args.artefactos / "error_historico.json"
        destino.write_text(json.dumps(doc, ensure_ascii=False, indent=1, default=float), encoding="utf-8")
        print(f"escrito {destino}")
    except Exception as exc:
        print(f"ERROR: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
