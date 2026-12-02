"""Point-in-time rule-proximity features of T4 / T5 (D126): how close a student is to the academic-elimination rule that is in
force for him or her at the cut. Pure pandas, nothing touches a database.

The rules and their sources are the ones already in the repository (``rules_variables``; DAI answers P117 and P118):

* old regulation (Art. 50 Ciclo Basico, Art. 52 Ciclo Profesional; periods before 202520): 50-C five distinct courses failed in the 2nd
  opportunity in the Ciclo Basico, 52-A three in the Ciclo Profesional, 50-B / 52-B one course failed in the 3rd opportunity, 52-C
  progress under 50 % in two consecutive periods;
* new regulation (Art. 46; from 202520): 46-A six distinct courses failed in the 2nd opportunity over the career, 46-B two distinct
  courses failed in the 3rd opportunity. 52-C stops being an independent cause (P117) and the meaning of letter C of Art. 46 is still
  open (P128), so under the new regulation there is NO documented progress requirement: ``um_dist_avance`` and ``um_bajo_avance`` stay
  missing and only the raw progress share of the last semester is given.

Columns (``UMBRAL_COLS``; all use attempts of the slots ``<= k`` only):

* ``um_pend_1ra`` courses whose last decided result is a failed 1st opportunity (their next attempt is the 2nd);
  ``um_pend_2da`` courses whose last decided result is a failed 2nd opportunity (the edge of the 3rd);
* ``um_rep2_total`` / ``um_rep3_cursos`` distinct courses failed in the 2nd / in the 3rd or later opportunity (the Art. 46 counts of
  ``features_variables.conteos_reglamento``); ``um_max_fallas_curso`` failures recorded in the worst single course;
* ``um_fallas_ult_sem`` failures in the last regular semester with attempts;
* ``um_avance_ult`` approved / evaluated credits of the last regular semester with evaluated credits, ``um_consec_avance_lt50`` the
  trailing run of semesters (counted back from the cut) under ``AVANCE_MINIMO``, ``um_dist_avance`` periods still needed to meet 52-C
  and ``um_bajo_avance`` 1 when the last semester is under the minimum (both: old regulation only);
* ``um_distancia`` failures still needed to reach the elimination threshold of the regulation in force at the cut: the same quantity as
  ``evaluation.vista_proyeccion.distancia_umbral`` for letters a and b of Art. 46 (the projection adds letter c, 4th opportunity, since D130; this frozen
  feature keeps its values) (a pending course failed once needs 1 more failure, any other course needs 2; a course
  failed twice needs 1 for the 3rd opportunity), with the thresholds of the regulation of the student (old: by cycle);
* ``um_reglamento_nuevo`` 1 when the cut belongs to the new regulation (constant 0 in every training / valid / test cut: it is stored
  for audit and is not a model input);
* P58 (201920 and 202010 have no recorded failures, so every count is a lower bound there): ``um_p58`` 1 when the student had attempts
  in one of those regular semesters inside slots ``1..k`` (companion of every cumulative count), ``um_ult_p58`` 1 when the last regular
  semester with attempts is one of them (companion of ``um_fallas_ult_sem`` and of the progress columns). One shared indicator per
  window replaces one copy per count: the copies would be identical.
"""
from __future__ import annotations

from typing import List, Optional

import numpy as np
import pandas as pd

from . import features as F
from . import features_variables as FV
from . import rules as R
from . import rules_t3 as R3
from . import rules_variables as RV

COLS_CONTEOS = ["um_pend_1ra", "um_pend_2da", "um_rep2_total", "um_rep3_cursos", "um_max_fallas_curso", "um_fallas_ult_sem"]
COLS_AVANCE = ["um_avance_ult", "um_consec_avance_lt50", "um_dist_avance", "um_bajo_avance"]
COLS_P58 = ["um_p58", "um_ult_p58"]
UMBRAL_COLS: List[str] = [*COLS_CONTEOS, *COLS_AVANCE, "um_distancia", "um_reglamento_nuevo", *COLS_P58]
# integer / flag columns never have a missing value; the others stay NaN when they are not defined
UMBRAL_ENTERAS = [*COLS_CONTEOS, "um_consec_avance_lt50"]
UMBRAL_BOOL = ["um_reglamento_nuevo", *COLS_P58]
# model inputs (D126): everything but the audit column
UMBRAL_MODELO: List[str] = [c for c in UMBRAL_COLS if c != "um_reglamento_nuevo"]
# attempt-detail columns the builder needs beyond the T3 ones (``Q_INTENTOS_X`` / ``Q_MALLA_X`` of ``snapshot t45``)
COLS_INTENTOS_X = ["intento_id", "oportunidad", "titulo", "cod_carrera", "catalogo"]
COLS_MALLA_X = ["cod_programa", "catalogo", "codigo_asignatura", "semestre", "semestre_texto", "creditos", "formacion", "nombre_asignatura"]


def distancia_al_umbral(rep2: np.ndarray, rep3: np.ndarray, pend1: np.ndarray, pend2: np.ndarray, umbral2: np.ndarray,
                        umbral3: np.ndarray, pend1_2da: Optional[np.ndarray] = None) -> np.ndarray:
    """``distancia = max(0, min(d2, d3))``: the letters a and b of ``evaluation.vista_proyeccion.distancia_umbral`` (which also has letter c since D130) with the thresholds as arguments.

    ``d2``: the missing 2nd-opportunity failures (a pending course failed once needs 1, any other course 2); ``d3``: the missing courses
    failed in the 3rd opportunity (a course failed twice needs 1, one failed once 2, any other 3). A NaN threshold (cycle unknown) leaves
    that part undefined and the distance is the other one. ``pend1_2da`` (default ``pend1``) are the pending courses that count for the
    2nd-opportunity part when that rule is counted by cycle (the old regulation); the 3rd-opportunity part always uses ``pend1``."""
    rep2, rep3, pend1, pend2 = (np.asarray(v, dtype="float64") for v in (rep2, rep3, pend1, pend2))
    pend1_2da = pend1 if pend1_2da is None else np.asarray(pend1_2da, dtype="float64")
    f2 = np.maximum(0.0, np.asarray(umbral2, dtype="float64") - rep2)
    a = np.minimum(f2, pend1_2da)
    d2 = a + 2.0 * (f2 - a)
    f3 = np.maximum(0.0, np.asarray(umbral3, dtype="float64") - rep3)
    x = np.minimum(f3, pend2)
    y = np.minimum(f3 - x, pend1)
    d3 = x + 2.0 * y + 3.0 * (f3 - x - y)
    both = np.stack([d2, d3])
    out = np.where(np.isnan(both).all(axis=0), np.nan, np.nanmin(np.where(np.isnan(both), np.inf, both), axis=0))
    return np.where(np.isnan(out), np.nan, np.maximum(0.0, out))


def _preparar_intentos(intentos: pd.DataFrame, pop: pd.DataFrame, atributos: pd.DataFrame, kmax: int) -> pd.DataFrame:
    """Attempts of the units with their slot ``j <= kmax``, the failure flags of ``features_variables.marcar_fallas`` (the P58 periods
    never produce a failure), the cycle of the course and whether the period is a regular one."""
    base = pd.Series(F.base_ordinales(pop["periodo_admision"]).to_numpy(), index=pop["episodio_id"].to_numpy())
    a = intentos.loc[intentos["episodio_id"].isin(base.index)].copy()
    a["episodio_id"] = a["episodio_id"].astype("int64")
    a["periodo"] = a["periodo"].astype(str)
    a["j"] = F.slot_vectorizado(a["periodo"], a["episodio_id"].map(base))
    a = a.loc[a["j"].notna() & (a["j"] <= kmax)].copy()
    a["j"] = a["j"].astype("int64")
    FV.marcar_fallas(a)
    a["codigo"] = a["codigo_asignatura"]
    a["cred"] = pd.to_numeric(a["creditos"], errors="coerce").fillna(pd.to_numeric(a["creditos_reconocidos"], errors="coerce")).fillna(0.0)
    a["regular"] = F.es_regular(a["periodo"]).to_numpy()
    a["p58"] = a["periodo"].isin(R3.PERIODOS_SIN_REPROBACION) & a["regular"]
    attr = atributos.rename(columns={"cod_programa": "cod_carrera", "codigo_asignatura": "codigo"})[["cod_carrera", "catalogo", "codigo", "ciclo"]]
    a = a.merge(attr.drop_duplicates(["cod_carrera", "catalogo", "codigo"]), on=["cod_carrera", "catalogo", "codigo"], how="left")
    return a[["episodio_id", "j", "codigo", "opo", "ev_ok", "aprob", "fail", "cred", "ciclo", "regular", "p58"]]


def _trayectoria_avance(m: pd.DataFrame, cut: pd.DataFrame) -> pd.DataFrame:
    """Per cut: progress share of the last semester with evaluated credits and the trailing run (back from slot ``k``) of semesters
    under ``AVANCE_MINIMO`` (the 52-C counting of ``features_variables``: approved over evaluated credits of the semester)."""
    ev = m.loc[m["ev_ok"] & (m["cred"] > 0)]
    g = ev.assign(cred_apr=ev["cred"].where(ev["aprob"], 0.0)).groupby(["cid", "j"])[["cred", "cred_apr"]].sum().reset_index()
    g["parte"] = g["cred_apr"] / g["cred"]
    ultimo = g.sort_values(["cid", "j"]).drop_duplicates("cid", keep="last").set_index("cid")["parte"]
    bajos = g.loc[g["parte"] < RV.AVANCE_MINIMO, ["cid", "j"]]
    k = int(cut["k"].iloc[0])
    idx = pd.MultiIndex.from_frame(bajos)
    vivo = np.ones(len(cut), dtype=bool)
    racha = np.zeros(len(cut), dtype="int64")
    cid = cut["cid"].to_numpy()
    for s in range(k):
        vivo &= pd.MultiIndex.from_arrays([cid, np.full(len(cid), k - s)]).isin(idx)
        racha += vivo
    return pd.DataFrame({"um_avance_ult": ultimo.reindex(cut["cid"]).to_numpy(), "um_consec_avance_lt50": racha}, index=cut["cid"].to_numpy())


def _features_k(cut: pd.DataFrame, a: pd.DataFrame) -> pd.DataFrame:
    """Rule-proximity features of the cuts of ONE ``k`` (``cut``: ``cid``, ``episodio_id``, ``k``, ``reglamento``)."""
    m = cut[["cid", "episodio_id", "k"]].merge(a, on="episodio_id")
    m = m.loc[m["j"] <= m["k"]]
    idx = pd.Index(cut["cid"].to_numpy(), name="cid")
    out = pd.DataFrame(index=idx)

    rep2, rep3 = FV.mascara_rep2(m), FV.mascara_rep3(m)
    cuentas = FV.conteos_reglamento(m)
    out["um_rep2_total"], out["um_rep3_cursos"] = cuentas["reg_rep2_total"], cuentas["reg_rep3_cursos"]
    ciclo_cb, ciclo_cp = m["ciclo"] == "CB", m["ciclo"] == "CP"
    rep2_cb = FV._distintos(m, rep2 & ciclo_cb, "x")
    rep2_cp = FV._distintos(m, rep2 & ciclo_cp, "x")
    decidido = m.loc[m["aprob"] | m["fail"]].sort_values(["cid", "codigo", "j", "opo"])
    pend = decidido.drop_duplicates(["cid", "codigo"], keep="last")
    pend = pend.loc[pend["fail"]]
    p1, p2 = pend.loc[pend["opo"] <= 1], pend.loc[pend["opo"] == 2]
    out["um_pend_1ra"], out["um_pend_2da"] = p1.groupby("cid").size(), p2.groupby("cid").size()
    out["um_max_fallas_curso"] = m.loc[m["fail"]].groupby(["cid", "codigo"]).size().groupby("cid").max()
    pend1_cb, pend1_cp = p1.loc[p1["ciclo"] == "CB"].groupby("cid").size(), p1.loc[p1["ciclo"] == "CP"].groupby("cid").size()

    # last regular semester with attempts: its failures and whether it is a P58 period
    reg = m.loc[m["regular"]]
    ult = reg.groupby("cid")["j"].max()
    en_ult = reg.loc[reg["j"] == reg["cid"].map(ult)]
    out["um_fallas_ult_sem"] = en_ult.loc[en_ult["fail"]].groupby("cid").size()
    out["um_ult_p58"] = en_ult.groupby("cid")["p58"].any()
    out["um_p58"] = m.loc[m["p58"]].groupby("cid").size() > 0

    # cycle of the student at the cut (the last semester with attempts that carry a cycle): decides the old 2nd-opportunity threshold
    con_ciclo = m.loc[m["ciclo"].notna()]
    por_slot = con_ciclo.assign(_cb=(con_ciclo["ciclo"] == "CB").astype("float64")).groupby(["cid", "j"])["_cb"].mean()
    ult_slot = por_slot.reset_index().sort_values(["cid", "j"]).drop_duplicates("cid", keep="last").set_index("cid")["_cb"]
    es_cb = (ult_slot > 0.5).reindex(idx)
    cb_conocido = ult_slot.reindex(idx).notna().to_numpy()

    for c in ["um_pend_1ra", "um_pend_2da", "um_rep2_total", "um_rep3_cursos", "um_max_fallas_curso", "um_fallas_ult_sem"]:
        out[c] = out[c].reindex(idx).fillna(0).astype("int64")
    for c in ("um_ult_p58", "um_p58"):
        out[c] = out[c].reindex(idx).astype("boolean").fillna(False).astype(bool)

    nuevo = (cut.set_index("cid")["reglamento"] == "nuevo").reindex(idx).to_numpy()
    r2, r3 = out["um_rep2_total"].to_numpy(), out["um_rep3_cursos"].to_numpy()
    p1n, p2n = out["um_pend_1ra"].to_numpy(), out["um_pend_2da"].to_numpy()
    # new regulation: Art. 46 (6 failures in the 2nd opportunity over the career, 2 distinct courses in the 3rd)
    d_nuevo = distancia_al_umbral(r2, r3, p1n, p2n, np.full(len(idx), RV.UMBRAL_2DA_NUEVO), np.full(len(idx), RV.UMBRAL_3RA_NUEVO))
    # old regulation: 50-C / 52-A by the cycle of the student (5 / 3), 50-B / 52-B one course failed in the 3rd opportunity
    cb_es = es_cb.astype("boolean").fillna(False).to_numpy(dtype=bool)
    r2_ciclo = np.where(cb_es, rep2_cb.reindex(idx).fillna(0).to_numpy(), rep2_cp.reindex(idx).fillna(0).to_numpy())
    p1_ciclo = np.where(cb_es, pend1_cb.reindex(idx).fillna(0).to_numpy(), pend1_cp.reindex(idx).fillna(0).to_numpy())
    u2 = np.where(~cb_conocido, np.nan, np.where(cb_es, float(RV.UMBRAL_2DA_CB_ANTIGUO), float(RV.UMBRAL_2DA_CP_ANTIGUO)))
    d_antiguo = distancia_al_umbral(r2_ciclo, r3, p1n, p2n, u2, np.full(len(idx), RV.UMBRAL_3RA_ANTIGUO), pend1_2da=p1_ciclo)
    out["um_distancia"] = np.where(nuevo, d_nuevo, d_antiguo)

    av = _trayectoria_avance(m, cut)
    out["um_avance_ult"] = av["um_avance_ult"].reindex(idx).to_numpy()
    out["um_consec_avance_lt50"] = av["um_consec_avance_lt50"].reindex(idx).astype("int64").to_numpy()
    out["um_dist_avance"] = np.where(nuevo, np.nan, np.maximum(0, RV.PERIODOS_AVANCE_ANTIGUO - out["um_consec_avance_lt50"].to_numpy()).astype("float64"))
    sin_dato = np.isnan(out["um_avance_ult"].to_numpy(dtype="float64"))
    out["um_bajo_avance"] = np.where(nuevo | sin_dato, np.nan, (out["um_avance_ult"].to_numpy(dtype="float64") < RV.AVANCE_MINIMO).astype("float64"))
    out["um_reglamento_nuevo"] = nuevo
    return out


def intentos_por_unidad(intentos: pd.DataFrame, intentos_x: pd.DataFrame, vinculos: pd.DataFrame) -> pd.DataFrame:
    """Attempts with the detail columns (``intentos_x`` by ``intento_id``) re-keyed onto the T3 units: a linked specialty episode is not
    a unit, its attempts belong to its Plan Comun episode (``features_t3.unidades_t3`` does the same for the attempts it receives)."""
    it = intentos.merge(intentos_x[COLS_INTENTOS_X], on="intento_id", how="left", validate="one_to_one")
    mapa = dict(zip(vinculos["episodio_esp"].astype(int), vinculos["episodio_id"].astype(int)))
    it["episodio_id"] = it["episodio_id"].map(mapa).fillna(it["episodio_id"]).astype(intentos["episodio_id"].dtype)
    it["oportunidad"] = pd.to_numeric(it["oportunidad"], errors="coerce").astype("float64")
    return it


def construir_umbral(cortes: pd.DataFrame, pop: pd.DataFrame, intentos: pd.DataFrame, malla: pd.DataFrame,
                     kmax: Optional[int] = None) -> pd.DataFrame:
    """The rule-proximity columns of every cut: ``episodio_id``, ``k`` and ``UMBRAL_COLS`` (same row order as ``cortes``).

    ``cortes``: ``episodio_id``, ``k`` (>= 1), ``periodo_admision``; ``pop``: ``episodio_id``, ``periodo_admision`` (the T3 units);
    ``intentos`` re-keyed onto the units with ``periodo``, ``codigo_asignatura``, ``oportunidad``, ``cod_carrera``, ``catalogo``,
    ``es_intento_evaluado``, ``aprobado_curricular``, ``creditos`` and ``creditos_reconocidos``; ``malla`` with ``semestre_texto``
    (the cycle of every course, ``CB`` / ``CP``)."""
    c = cortes[["episodio_id", "k", "periodo_admision"]].reset_index(drop=True).copy()
    if (c["k"] < 1).any():
        raise ValueError("the rule-proximity features need k >= 1")
    c["cid"] = np.arange(len(c))
    c["reglamento"] = [RV.reglamento_vigente(R.corte_periodo(p, int(k))) for p, k in zip(c["periodo_admision"], c["k"])]
    kmax = int(kmax if kmax is not None else c["k"].max())
    attrs = FV.atributos_malla(malla)
    a = _preparar_intentos(intentos, pop, attrs, kmax)
    partes = [_features_k(c.loc[c["k"] == k], a) for k in sorted(c["k"].unique())]
    f = pd.concat(partes).reindex(c["cid"].to_numpy()).reset_index(drop=True)
    out = pd.concat([c[["episodio_id", "k"]].reset_index(drop=True), f[UMBRAL_COLS]], axis=1)
    out["episodio_id"], out["k"] = out["episodio_id"].astype("int64"), out["k"].astype("int64")
    for col in UMBRAL_BOOL:
        out[col] = out[col].astype(bool)
    return out


def sin_detalle(cortes: pd.DataFrame) -> pd.DataFrame:
    """Placeholder columns when the attempt detail is not available (unit-test worlds only; the official builder always passes it):
    every value is missing and the flags are false, never a made-up zero count."""
    out = cortes[["episodio_id", "k"]].reset_index(drop=True).copy()
    for col in UMBRAL_COLS:
        out[col] = False if col in UMBRAL_BOOL else np.nan
    return out
