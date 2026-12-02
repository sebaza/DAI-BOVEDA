"""Admission-vacancy simulator («DAI Simulador», part 1): what changes if a program opens or closes vacancies by steps of 5.

``python -m evaluation.simulador_vacantes`` writes ``artefactos/simulador_vacantes.json`` (gitignored, AGGREGATES ONLY: no applicant row, rank, key
or score is ever written). The exporter ``tools/exportar_resumen_modelos.py`` loads it into ``neural_mart.simulador_vacantes`` (migration 041).

Approach (design 02-12-2026, §3, §6 and §6.1):

* The pool of extra students of a program is its 2026 applicants (regular routes ``LS`` / ``LE``) who did not enrol in it, by ``ponderado``
  descending. Fewer vacancies remove the regular 2026 enrollees with the lowest ``ponderado``. Special routes never change.
* The kept T3 ``k = 0`` model (``dt_lr_adm``; only admission data) scores each person; D130 is applied where it was adopted. The waiting list is called
  until the vacancies are full: each applicant takes the acceptance rate of the program (``tasa_aceptacion``) of the vacancies, in order (``pesos_de_llenado``).
* Ranges are the D129 ones (``error_historico``): shift half-widths add linearly, sampling in quadrature.

No model is trained or changed. Only data up to the close of 202610 is read.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np
import pandas as pd

from pipelines.snapshots import features as F
from pipelines.snapshots import rules as R

RAIZ = Path(__file__).resolve().parents[1]
ANIO_POOL = "2026"
TRAMO = 5
MAX_TRAMOS = 6
VIAS_REGULARES = ("LS", "LE")
MM_COLS = list(F.MM_COLS)                                   # mm_leng, mm_mat, ... mm_ponderado: the score columns the T3 k = 0 model reads
COLS_PROGRAMA = ["duracion_nominal", "creditos_malla_total", "malla_conocida", "trayectoria_plan_comun", "especialidad_conocida_al_corte", "sede"]
COLS_APLICANTE_CAT = ["tipo_colegio", "depend_colegio", "region_colegio", F.PRUEBA_COL]


def periodo_pool(anio: str = ANIO_POOL) -> str:
    """The admission period of the process of ``anio`` (first semester): 2026 -> 202610."""
    return f"{anio}10"


# ------------------------------------------------------------------------------------------------------ scores
def ponderado_escalado(x: pd.Series) -> pd.Series:
    """The weighted score on its base scale (the source mixes 557.00, 5570 and 55700 inside one year; same rule as ``features.normalizar_min_max``).
    A value <= 0 is missing (``NaN``)."""
    x = pd.to_numeric(x, errors="coerce")
    x = x.where(x > 0)
    digitos = np.floor(np.log10(x.where(x >= 1000))).add(1).fillna(3).clip(lower=3)
    return x / np.power(10.0, digitos - 3)


# ------------------------------------------------------------------------------------------------------ Task 1: pool and model rows
def mejores_filas(via: pd.DataFrame, anio: str = ANIO_POOL) -> pd.DataFrame:
    """The best-scoring regular-route row of every (program, person) of the process of ``anio`` (``ponderado`` rescaled; rows without a score are
    dropped). An applicant with several rows for a program (several routes) counts once. Columns of ``via`` plus ``cod_programa``."""
    v = via.loc[(via["year_admision"].astype(str) == periodo_pool(anio)) & via["cod_admision"].isin(VIAS_REGULARES)].copy()
    v["ponderado"] = ponderado_escalado(v["ponderado"])
    v = v.loc[v["ponderado"].notna()]
    v["cod_programa"] = v["cod_carrera"].astype(str)
    v = v.sort_values(["cod_programa", "persona_key", "ponderado", "postulacion_via_id"], ascending=[True, True, False, True])
    return v.drop_duplicates(["cod_programa", "persona_key"], keep="first")


def pool_postulantes(via: pd.DataFrame, matriculas: pd.DataFrame, anio: str = ANIO_POOL) -> pd.DataFrame:
    """One row per (``cod_programa``, ``persona_key``) of the regular-route applicants of ``anio`` who did NOT enrol in that program, ordered by
    ``ponderado`` descending (``rango`` 1 = best). An applicant with several rows for a program counts once with their best score.

    ``via``: ``postulacion_via`` rows. ``matriculas``: enrolment episodes of the year (``persona_key``, ``cod_programa``, ``periodo_admision``;
    any route). ``otra_carrera_ucn`` marks who is enrolled in ANOTHER UCN program that year: they stay in the pool (flagged). ``postulacion_via_id`` is
    the row that gave the score (used to build the model rows; it never leaves Redes)."""
    periodo = periodo_pool(anio)
    v = mejores_filas(via, anio)
    m = matriculas.loc[matriculas["periodo_admision"].astype(str) == periodo, ["persona_key", "cod_programa"]].copy()
    m["cod_programa"] = m["cod_programa"].astype(str)
    mismo = set(zip(m["cod_programa"], m["persona_key"]))
    otras = m.groupby("persona_key")["cod_programa"].agg(set).to_dict()
    clave = list(zip(v["cod_programa"], v["persona_key"]))
    v = v.loc[[c not in mismo for c in clave]].copy()
    v["otra_carrera_ucn"] = [bool(otras.get(p, set()) - {c}) for c, p in zip(v["cod_programa"], v["persona_key"])]
    v = v.sort_values(["cod_programa", "ponderado", "persona_key"], ascending=[True, False, True]).reset_index(drop=True)
    v["rango"] = v.groupby("cod_programa").cumcount() + 1
    return v[["cod_programa", "persona_key", "ponderado", "rango", "otra_carrera_ucn", "tipo_colegio", "postulacion_via_id"]]


def retirables(matriculas: pd.DataFrame, anio: str = ANIO_POOL) -> pd.DataFrame:
    """Regular-route enrollees of ``anio`` per program, the first to be removed first (``orden`` 1 = lowest ``ponderado``; an enrollee without a
    score goes last). Columns: ``cod_programa``, ``episodio_id``, ``persona_key``, ``ponderado``, ``orden``."""
    periodo = periodo_pool(anio)
    m = matriculas.loc[(matriculas["periodo_admision"].astype(str) == periodo) & matriculas["cod_admision"].isin(VIAS_REGULARES)].copy()
    m["cod_programa"] = m["cod_programa"].astype(str)
    m["ponderado"] = ponderado_escalado(m["ponderado"])
    m = m.sort_values(["cod_programa", "ponderado", "episodio_id"], ascending=[True, True, True], na_position="last").reset_index(drop=True)
    m["orden"] = m.groupby("cod_programa").cumcount() + 1
    return m[["cod_programa", "episodio_id", "persona_key", "ponderado", "orden"] + (["tipo_colegio"] if "tipo_colegio" in m else [])]


def _moda(s: pd.Series):
    s = s.dropna()
    if s.empty:
        return np.nan
    return s.mode().sort_values().iloc[0]


def hechos_programa(snap_k0: pd.DataFrame, anio: str = ANIO_POOL) -> pd.DataFrame:
    """Program-level inputs of the T3 ``k = 0`` model: the most frequent value of each among the ``anio`` rows of ``snap_k0`` (index ``cod_programa``)."""
    s = snap_k0.loc[snap_k0["periodo_admision"].astype(str) == periodo_pool(anio)]
    g = s.groupby(s["cod_programa"].astype(str))
    return pd.DataFrame({c: g[c].agg(_moda) for c in COLS_PROGRAMA if c in s})


def filas_modelo(pool: pd.DataFrame, via: pd.DataFrame, snap_k0: pd.DataFrame, anio: str = ANIO_POOL,
                 cod_admision_fijo: Optional[str] = "LS") -> pd.DataFrame:
    """Rows in the shape the ``dt_lr_adm`` model reads (``t3_data.ADM_NUM`` / ``ADM_CAT``) for the applicants of ``pool``.

    The applicant columns come from the ``postulacion_via`` row that gave the score, scaled as the snapshot scales them
    (``features.normalizar_min_max``: min-max by test and year over ALL the applicant rows of the year, so enrollees and applicants share the scale).
    The program columns are the most frequent ones of the ``anio`` ``k = 0`` snapshot rows of that program; a program without such rows is dropped.
    ``cod_admision`` is ``cod_admision_fijo`` (``LS``, the regular route an extra student would enter by) or, with ``None``, the route of the row
    (used only to compare with the snapshot); ``via_clase`` is the most frequent one of that route in the snapshot."""
    v = F.normalizar_min_max(via.loc[via["year_admision"].astype(str).str.slice(0, 4) == str(anio)])
    v = v.set_index("postulacion_via_id")
    e = pool[["cod_programa", "persona_key", "postulacion_via_id"]].copy()
    e["cod_programa"] = e["cod_programa"].astype(str)
    fila = v.reindex(e["postulacion_via_id"].to_numpy())
    out = e.reset_index(drop=True)
    out["preferencia"] = pd.to_numeric(fila["preferencia"], errors="coerce").to_numpy()
    out["con_postulacion"] = True
    for c in MM_COLS:                                       # the snapshot stores ``real`` and is read back as its shortest decimal text: score on those values
        out[c] = fila[c].to_numpy(dtype="float64").astype("float32").astype(str).astype("float64")
    out[F.PRUEBA_COL] = fila[F.PRUEBA_COL].to_numpy()
    out["tipo_colegio"] = [R.codigo_colegio(x) for x in fila["tipo_colegio"]]
    out["depend_colegio"] = [R.codigo_dependencia(x) for x in fila["depend_colegio"]]
    out["region_colegio"] = [(s or "").strip() or None if isinstance(s, str) else None for s in fila["region_colegio"]]
    out["cod_admision"] = fila["cod_admision"].to_numpy() if cod_admision_fijo is None else cod_admision_fijo
    clase = snap_k0.groupby(snap_k0["cod_admision"].astype(str))["via_clase"].agg(_moda)
    out["via_clase"] = out["cod_admision"].astype(str).map(clase)
    hp = hechos_programa(snap_k0, anio)
    out = out.loc[out["cod_programa"].isin(hp.index)].reset_index(drop=True)
    for c in hp.columns:
        out[c] = out["cod_programa"].map(hp[c]).to_numpy()
    for c in ("malla_conocida", "trayectoria_plan_comun", "especialidad_conocida_al_corte"):
        out[c] = out[c].astype(bool)
    return out


# ------------------------------------------------------------------------------------------------------ database loading
Q_VIA = """
SELECT postulacion_via_id, year_admision, persona_key, cod_carrera, cod_admision, preferencia, matricula,
       puntaje_leng, puntaje_mat, puntaje_ciencias, puntaje_historia, puntaje_nem, puntaje_ranking, notas_em,
       ponderado, tipo_colegio, depend_colegio, region_colegio
FROM neural_core.postulacion_via WHERE year_admision <= %s
"""
Q_MATRICULAS = """
SELECT persona_key, cod_programa, periodo_admision, episodio_id, cod_admision
FROM neural_core.episodio_programa WHERE periodo_admision = %s
"""
COLS_PUNTAJE = ["puntaje_leng", "puntaje_mat", "puntaje_ciencias", "puntaje_historia", "puntaje_nem", "puntaje_ranking", "notas_em", "ponderado"]
CORTE_LECTURA = "202610"                                    # last closed process; 202620 is never read


def _leer(conn, sql: str, params=None) -> pd.DataFrame:
    with conn.cursor() as cur:
        cur.execute(sql, params)
        return pd.DataFrame(cur.fetchall(), columns=[c.name for c in cur.description])


def cargar_via(conn, hasta: str = CORTE_LECTURA) -> pd.DataFrame:
    """Every applicant row of ``postulacion_via`` up to the process ``hasta`` (202620 is never read), scores as floats. Stays in Redes."""
    via = _leer(conn, Q_VIA, (hasta,))
    for c in COLS_PUNTAJE:
        via[c] = pd.to_numeric(via[c]).astype("float64")
    return via


def cargar_matriculas(conn, via: pd.DataFrame, anio: str = ANIO_POOL) -> pd.DataFrame:
    """Enrolment episodes of the process of ``anio`` (any route) with the score of the row that matches their route (for ``retirables``)."""
    periodo = periodo_pool(anio)
    m = _leer(conn, Q_MATRICULAS, (periodo,))
    v = via.loc[via["year_admision"].astype(str) == periodo, ["persona_key", "cod_carrera", "cod_admision", "ponderado", "tipo_colegio"]].copy()
    v["ponderado"] = ponderado_escalado(v["ponderado"])
    v = v.sort_values("ponderado", ascending=False, na_position="last").drop_duplicates(["persona_key", "cod_carrera", "cod_admision"])
    return m.merge(v.rename(columns={"cod_carrera": "cod_programa"}), on=["persona_key", "cod_programa", "cod_admision"], how="left")


# ------------------------------------------------------------------------------------------------------ Task 1: parity with the snapshot
MODELO_T3 = ("t3", 0, "dt_lr_adm")


def _iguales(a: pd.Series, b: pd.Series) -> np.ndarray:
    """Element-wise equality of two columns: numbers within 1e-9, text exactly, two missing values are equal."""
    na_a, na_b = a.isna().to_numpy(), b.isna().to_numpy()
    try:
        x, y = a.astype("float64").to_numpy(), b.astype("float64").to_numpy()
        igual = np.isclose(x, y, rtol=0.0, atol=1e-9)
    except (TypeError, ValueError):
        igual = a.astype(str).to_numpy() == b.astype(str).to_numpy()
    return np.where(na_a | na_b, na_a & na_b, igual)


def verificar_paridad(conn, artefactos: Path, anio: str = ANIO_POOL, via: Optional[pd.DataFrame] = None) -> Dict[str, Any]:
    """Do the model rows built from ``postulacion_via`` equal the ``snapshot_t3`` ``k = 0`` rows of the regular-route enrollees of ``anio``?

    Returns the share of rows with identical inputs (``ADM_NUM`` + ``ADM_CAT``), the columns that differ (with how many rows) and the max absolute
    difference of ``predecir_causas`` (``F1`` / ``F2`` / ``S``) over the identical rows. Aggregates only."""
    from evaluation import modelos_conservados as MC
    from models import t3_data as TD3

    via = cargar_via(conn) if via is None else via
    snap, _ = MC.snapshot_t3(conn)
    k0 = snap.loc[snap["k"] == 0]
    s0 = k0.loc[(k0["periodo_admision"].astype(str) == periodo_pool(anio)) & k0["cod_admision"].isin(VIAS_REGULARES)].reset_index(drop=True)
    pool = s0[["episodio_id", "cod_programa", "persona_key"]].merge(
        mejores_filas(via, anio)[["cod_programa", "persona_key", "postulacion_via_id"]], on=["cod_programa", "persona_key"], how="inner")
    propias = filas_modelo(pool, via, k0, anio, cod_admision_fijo=None)
    propias = propias.merge(pool[["persona_key", "cod_programa", "episodio_id"]], on=["persona_key", "cod_programa"])
    snapshot = s0.set_index("episodio_id").loc[propias["episodio_id"]].reset_index()
    columnas = list(TD3.ADM_NUM) + list(TD3.ADM_CAT)
    ok = np.ones(len(propias), dtype=bool)
    por_columna: Dict[str, int] = {}
    for c in columnas:
        eq = _iguales(propias[c], snapshot[c])
        if (~eq).any():
            por_columna[c] = int((~eq).sum())
        ok &= eq
    modelo = MC.cargar_o_ajustar(conn, *MODELO_T3, Path(artefactos))
    delta = None
    if ok.any():
        a = modelo.predecir_causas(propias.loc[ok].reset_index(drop=True), None)
        b = modelo.predecir_causas(snapshot.loc[ok].reset_index(drop=True), None)
        delta = max(float(np.max(np.abs(a[c] - b[c]))) for c in ("F1", "F2", "S"))
    return {"n_matriculados_regulares": int(len(s0)), "n_comparados": int(len(propias)), "n_sin_fila_postulacion": int(len(s0) - len(propias)),
            "n_identicos": int(ok.sum()), "pct_identicos": float(ok.mean()) if len(propias) else 0.0,
            "pct_sobre_matriculados": float(ok.sum() / max(len(s0), 1)), "columnas_distintas": por_columna, "max_dif_prediccion": delta}


# ------------------------------------------------------------------------------------------------------ Task 2: acceptance rate of the waiting list
# Rule of 02-12-2026 (spec §6.1). It replaces the first version, which measured the enrolment rate by depth bands counted from the TOP of the called
# region: that region is occupied by applicants who were selected and declined (``LS`` ``N``), so the rate was 1-2 % and +10 vacancies gave +0.06
# students. The waiting list is called until the vacancies are full, so what matters is how many of the called accept.
ANIOS_TASA = ("2023", "2024", "2025", "2026")
MIN_FILAS = 30                              # ``LE`` rows a level needs to supply its own acceptance rate
SIN_FACULTAD = "Sin facultad"


def _regiones_le(via: pd.DataFrame, anios: Sequence[str]) -> pd.DataFrame:
    """Per program and year, the called waiting-list region: the ``LE`` rows whose ``ponderado`` is at least that of the lowest ``LE`` enrollee of that
    program and year. Columns ``anio``, ``cod_programa``, ``filas`` (rows of the region) and ``matriculados`` (``LE`` enrollees in it). A program-year with
    no ``LE`` enrollee has no region. Counts only."""
    periodos = [periodo_pool(a) for a in anios]
    v = via.loc[via["year_admision"].astype(str).isin(periodos) & (via["cod_admision"] == "LE")].copy()
    v["ponderado"] = ponderado_escalado(v["ponderado"])
    v = v.loc[v["ponderado"].notna()]
    v["cod_programa"] = v["cod_carrera"].astype(str)
    v["anio"] = v["year_admision"].astype(str).str.slice(0, 4)
    v["matriculado"] = v["matricula"] == "Y"
    minimo = v.loc[v["matriculado"]].groupby(["anio", "cod_programa"])["ponderado"].min().rename("minimo_le")
    v = v.join(minimo, on=["anio", "cod_programa"])
    v = v.loc[v["minimo_le"].notna() & (v["ponderado"] >= v["minimo_le"])]
    return v.groupby(["anio", "cod_programa"]).agg(filas=("matriculado", "size"), matriculados=("matriculado", "sum")).reset_index()


def tasa_aceptacion(via: pd.DataFrame, programas: pd.DataFrame, anios: Sequence[str] = ANIOS_TASA) -> pd.DataFrame:
    """Share of the called waiting-list applicants who enrol, pooled over ``anios``: ``LE`` enrollees / ``LE`` rows in the region of each program and year
    (see ``_regiones_le``). ``nivel`` is ``programa`` / ``facultad`` / ``ucn`` and ``clave`` the program code, the faculty name or ``UCN``; columns
    ``filas``, ``matriculados``, ``tasa``. A program with no ``LE`` enrollee in any year has no row of its own. ``programas``: index ``cod_programa`` with
    ``facultad_nombre``. Counts only; nothing of a person is kept."""
    r = _regiones_le(via, anios)
    r["facultad"] = r["cod_programa"].map(programas["facultad_nombre"]).fillna(SIN_FACULTAD) if "facultad_nombre" in programas else SIN_FACULTAD
    partes = []
    for nivel, col in (("programa", "cod_programa"), ("facultad", "facultad")):
        c = r.groupby(col).agg(filas=("filas", "sum"), matriculados=("matriculados", "sum")).reset_index().rename(columns={col: "clave"})
        partes.append(c.assign(nivel=nivel))
    partes.append(pd.DataFrame({"nivel": ["ucn"], "clave": ["UCN"], "filas": [int(r["filas"].sum())], "matriculados": [int(r["matriculados"].sum())]}))
    t = pd.concat(partes, ignore_index=True)
    t["filas"] = t["filas"].astype("int64")
    t["matriculados"] = t["matriculados"].astype("int64")
    t["tasa"] = np.where(t["filas"] > 0, t["matriculados"] / t["filas"].clip(lower=1), np.nan)
    return t[["nivel", "clave", "filas", "matriculados", "tasa"]].sort_values(["nivel", "clave"]).reset_index(drop=True)


def aceptacion_para(tasas: pd.DataFrame, cod_programa: str, facultad: str) -> Tuple[float, str]:
    """``(rate, level)`` for a program: its own rate when it has at least ``MIN_FILAS`` rows; otherwise its faculty's; otherwise the UCN's."""
    for nivel, clave in (("programa", str(cod_programa)), ("facultad", str(facultad)), ("ucn", "UCN")):
        d = tasas.loc[(tasas["nivel"] == nivel) & (tasas["clave"] == clave)]
        if len(d) and int(d["filas"].iloc[0]) >= (MIN_FILAS if nivel != "ucn" else 1) and float(d["tasa"].iloc[0]) > 0:
            return float(d["tasa"].iloc[0]), nivel
    raise ValueError(f"no acceptance rate available for program {cod_programa}")


def region_le_maxima(via: pd.DataFrame, anios: Sequence[str] = ANIOS_TASA) -> pd.Series:
    """Rows of the largest called ``LE`` region of each program over ``anios`` (index ``cod_programa``)."""
    r = _regiones_le(via, anios)
    return r.groupby("cod_programa")["filas"].max().astype("int64")


def pesos_de_llenado(n: int, tasa: float, tramo: int = None, max_tramos: int = None) -> np.ndarray:
    """Weights of ``n`` applicants (best first) in each step, ``[max_tramos, n]``. Each applicant takes the weight ``tasa`` of the vacancies, in order,
    so applicant ``i`` occupies the stretch ``(i * tasa, (i + 1) * tasa]`` of the cumulative weight; step ``j`` is the slice ``(tramo (j - 1), tramo j]``
    and an applicant who straddles two steps contributes the fraction that falls in each. If the pool runs out the last steps are short or empty."""
    tramo = TRAMO if tramo is None else tramo
    max_tramos = MAX_TRAMOS if max_tramos is None else max_tramos
    ini = np.arange(n, dtype="float64") * tasa
    fin = ini + tasa
    j = np.arange(max_tramos, dtype="float64")[:, None]
    return np.clip(np.minimum(fin[None, :], tramo * (j + 1)) - np.maximum(ini[None, :], tramo * j), 0.0, None)



# ------------------------------------------------------------------------------------------------------ Task 3: steps per program
ANIO_INGRESO = 2027                         # the simulated admission: the cohort enters in 202710 (applicants of 2026 stand in for it)
MIN_PERFIL = 10                             # the profile of a group of fewer than 10 people is never published
SEMESTRES_EXTRA = 4                         # nominal duration + 2 years
U_MAX = 20                                  # last semester T3 ``k = 0`` predicts
CANTIDAD = {"egresados": ("F1", "egreso"), "salidas": ("F2", "salida"), "siguen": ("S", "siguen")}
SUPUESTOS = [
    "Se supone que los postulantes de 2027 se parecerán a los de 2026.",
    "Los estudiantes adicionales son los siguientes postulantes de 2026 que no se matricularon en la carrera, ordenados por puntaje ponderado, considerando que solo una parte de los llamados acepta.",
    "La proporción de llamados que acepta se mide en las listas de espera de 2023 a 2026, por carrera (con la de su facultad o la de la UCN si la carrera tiene pocos casos).",
    "El modelo de trayectorias se entrenó con estudiantes que se matricularon; para quienes no lo hicieron es una aproximación.",
    "Las carreras se tratan como independientes: no se considera el efecto en otras carreras ni la capacidad de la carrera.",
]


class Personas:
    """The people of one side of a program (``positivos``: applicants who would be called; ``negativos``: enrollees who would leave), in the order in
    which they enter a step. ``pesos`` is ``[steps, n]`` (weight of each person in each step: a fraction of an applicant for the acceptance rate, 1 for
    an enrollee), ``extrapolado`` and ``sin_llenar`` are per step. Arrays aligned by person: ``otra`` (already enrolled in another UCN program),
    ``ponderado``, ``colegio`` (school-type code) and ``causas`` (``F1`` / ``F2`` / ``S``, ``[n, 20]``)."""

    def __init__(self, pesos, extrapolado, sin_llenar, otra, ponderado, colegio, causas):
        self.pesos = np.atleast_2d(np.asarray(pesos, dtype="float64"))                                 # [steps, n]: weight of each person in each step
        self.extrapolado = np.asarray(extrapolado, dtype=bool)                                          # [steps]
        self.sin_llenar = np.asarray(sin_llenar, dtype="float64")                                       # [steps]: vacancies of the step nobody is left to fill
        self.otra = np.asarray(otra, dtype=bool)
        self.ponderado, self.colegio = np.asarray(ponderado, dtype="float64"), np.asarray(colegio, dtype=object)
        self.causas = {c: np.asarray(causas[c], dtype="float64") for c in ("F1", "F2", "S")}

    def __len__(self) -> int:
        return int(self.pesos.shape[1])

    @classmethod
    def por_bloques(cls, peso, extrapolado, otra, ponderado, colegio, causas) -> "Personas":
        """Blocks of ``TRAMO`` people in order, each with its own weight (the enrollees who would leave: weight 1). Step ``j`` holds people
        ``TRAMO (j - 1) .. TRAMO j``; only complete steps exist, at most ``MAX_TRAMOS``."""
        peso, extrapolado = np.asarray(peso, dtype="float64"), np.asarray(extrapolado, dtype=bool)
        n = len(peso)
        pasos = min(n // TRAMO, MAX_TRAMOS)
        W = np.zeros((pasos, n))
        for j in range(pasos):
            W[j, TRAMO * j:TRAMO * (j + 1)] = peso[TRAMO * j:TRAMO * (j + 1)]
        ext = [bool(extrapolado[TRAMO * j:TRAMO * (j + 1)].any()) for j in range(pasos)]
        return cls(W, ext, np.zeros(pasos), otra, ponderado, colegio, causas)

    @classmethod
    def de_llenado(cls, causas, tasa, ponderado, colegio, otra, region_max) -> "Personas":
        """The applicants of a program (best first) filling the vacancies at the acceptance rate ``tasa`` (``pesos_de_llenado``). A step is
        ``extrapolado`` when its last applicant stands beyond ``region_max`` (rows of the largest called ``LE`` region of the program). Steps with no
        weight are dropped by ``tramos_programa``."""
        n = len(ponderado)
        W = pesos_de_llenado(n, tasa)
        ext = []
        for j in range(W.shape[0]):
            usados = np.flatnonzero(W[j] > 1e-12)
            ext.append(bool(len(usados) and int(usados[-1]) + 1 > region_max))
        return cls(W, ext, TRAMO - W.sum(axis=1), otra, ponderado, colegio, causas)


def u_de_anio(anio: int) -> int:
    """Semesters after entry at the end of the calendar year ``anio`` for a cohort that enters in the first semester of ``ANIO_INGRESO``."""
    return 2 * (int(anio) - ANIO_INGRESO) + 2


def anios_simulados(duracion_nominal) -> List[Tuple[int, int]]:
    """``[(calendar year, u)]`` from ``ANIO_INGRESO`` while ``u <= min(nominal + 4 semesters, 20)``: nothing beyond the grid of the model or beyond the
    nominal duration plus two years is ever given a value."""
    tope = min(int(duracion_nominal) + SEMESTRES_EXTRA, U_MAX)
    out, anio = [], ANIO_INGRESO
    while u_de_anio(anio) <= tope:
        out.append((anio, u_de_anio(anio)))
        anio += 1
    return out


def ajustar_causas(causas: Mapping[str, np.ndarray], ajustes: Mapping[Tuple[str, int, Optional[str]], float]) -> Dict[str, np.ndarray]:
    """T3 ``k = 0`` curves after the ADOPTED regulation shifts of D130 (``vista_proyeccion.cargar_ajustes``); the curves keep ``F1 + F2 + S = 1``.
    Without an adopted cell they come back unchanged."""
    from evaluation import perspectiva_t3 as PT

    a_egreso, a_salida = ajustes.get(("t3", 0, "egreso")), ajustes.get(("t3", 0, "salida"))
    if a_egreso is None and a_salida is None:
        return {c: np.asarray(causas[c], dtype="float64") for c in ("F1", "F2", "S")}
    return PT.aplicar_ajuste(causas, a_egreso or 0.0, a_salida or 0.0)


def _cantidad(q: np.ndarray, suma_pesos: float, signo: int, escalas, cantidad: str, u: int) -> Dict[str, Any]:
    """One quantity of one step and year: expected change (signed), Bernoulli sampling variance and the D129 shift half-width at program scope."""
    from evaluation import error_historico as EH

    esc = escalas.t3(0, cantidad, 0, u) if escalas is not None else None
    out: Dict[str, Any] = {"esperado": signo * float(q.sum()), "var_muestreo": float((q * (1.0 - q)).sum())}
    if esc is None:
        return {**out, "semiancho": None, "sin_rango": True, "rango_extrapolado": False}
    r = float(np.hypot(esc["r"], esc.get("r_g", 0.0)))
    return {**out, "semiancho": EH.t_cuantil(esc["m"]) * r * float(suma_pesos), "sin_rango": False,
            "rango_extrapolado": bool(esc.get("extrapolado", False))}


def etiqueta_colegio(tipo_colegio) -> str:
    """Readable school type for the profile: the name after the code («H1-Humanista Científico Diurno» -> «Humanista científico diurno»); the code alone
    when there is no name; «Sin dato» when empty."""
    texto = tipo_colegio.strip() if isinstance(tipo_colegio, str) else ""
    if not texto:
        return "Sin dato"
    nombre = texto.split("-", 1)[1].strip() if "-" in texto else ""
    return (nombre[:1].upper() + nombre[1:].lower()) if nombre else texto


def _perfil(p: Personas, pasos: int) -> Optional[Dict[str, Any]]:
    """Cumulative profile of the people of the first ``pasos`` steps, weighted by how much of each person is in them: mean score and school-type shares;
    ``None`` below ``MIN_PERFIL`` effective people."""
    w = p.pesos[:pasos].sum(axis=0)
    if float(w.sum()) < MIN_PERFIL - 1e-9:
        return None
    ok = np.isfinite(p.ponderado) & (w > 0)
    codigos = pd.Series(p.colegio).fillna("sin_dato").astype(str)
    cuenta = pd.Series(w).groupby(codigos.to_numpy()).sum().sort_index() / float(w.sum())
    return {"ponderado_medio": round(float((w[ok] * p.ponderado[ok]).sum() / w[ok].sum()), 3) if ok.any() else None,
            "tipo_colegio": {k: round(float(v), 4) for k, v in cuenta.items() if v > 0}}


def _tramos_de_un_lado(p: Optional[Personas], signo: int, anios: Sequence[Tuple[int, int]], escalas) -> List[Dict[str, Any]]:
    if p is None:
        return []
    out = []
    for j in range(p.pesos.shape[0]):
        w = p.pesos[j]
        efectivo = float(w.sum())
        if efectivo <= 1e-12:
            continue                                                                                    # nobody left to fill this step
        por_anio = []
        for anio, u in anios:
            fila: Dict[str, Any] = {"anio": anio}
            for nombre, (curva, cantidad) in CANTIDAD.items():
                fila[nombre] = _cantidad(w * p.causas[curva][:, u - 1], efectivo, signo, escalas, cantidad, u)
            por_anio.append(fila)
        out.append({"delta": signo * TRAMO * (j + 1), "n": efectivo, "n_traslado": float(w[p.otra].sum()), "extrapolado": bool(p.extrapolado[j]),
                    "vacantes_sin_llenar": max(float(p.sin_llenar[j]), 0.0), "anios": por_anio, "perfil": _perfil(p, j + 1)})
    return out


def tramos_programa(duracion_nominal, positivos: Optional[Personas], negativos: Optional[Personas], escalas) -> List[Dict[str, Any]]:
    """The steps of one program: the removal steps (``-5`` .. ``-30``, each an INCREMENT of 5 people) and then the addition steps (``+5`` .. ``+30``).

    A removal step needs its 5 enrollees. An addition step is the slice of cumulative weight ``(5 (j - 1), 5 j]`` of the applicants (see
    ``pesos_de_llenado``); ``n`` is its effective number of people and ``vacantes_sin_llenar`` what the pool could not fill; a step with no weight is
    dropped. At most ``MAX_TRAMOS`` per side. For every calendar year of ``anios_simulados`` and quantity (``egresados`` / ``salidas`` / ``siguen``):
    ``esperado`` = ``±sum(w p)``, ``var_muestreo`` = ``sum(q (1 - q))`` with ``q = w p``, and ``semiancho`` = the D129 shift half-width
    ``t(m) r_prog sum(w)`` (``None`` and ``sin_rango`` where D129 has no scale). ``escalas``: ``error_historico.Escalas``."""
    anios = anios_simulados(duracion_nominal)
    return _tramos_de_un_lado(negativos, -1, anios, escalas) + _tramos_de_un_lado(positivos, 1, anios, escalas)


# ------------------------------------------------------------------------------------------------------ Task 3: document
def _poblacion_t3_k0() -> Dict[str, Any]:
    from evaluation import vista_proyeccion as VP

    return next(dict(p) for p in VP.POBLACIONES if p["tarea"] == "t3" and int(p["k"]) == 0)
def _personas_positivas(grupo: pd.DataFrame, causas: Mapping[str, np.ndarray], tasa: float, region_max: int) -> Personas:
    """Applicants of one program in pool order (best first), as many as the six steps can take at the acceptance rate ``tasa`` (one more, for the one
    who straddles the last step). ``grupo`` keeps the index of the pool frame, which is the row of ``causas``. ``region_max``: rows of the largest
    called ``LE`` region of the program."""
    g = grupo.sort_values("rango").head(int(np.ceil(MAX_TRAMOS * TRAMO / tasa)) + 1)
    pos = g.index.to_numpy()
    colegio = [etiqueta_colegio(x) for x in g["tipo_colegio"]]
    return Personas.de_llenado({c: causas[c][pos] for c in ("F1", "F2", "S")}, tasa, g["ponderado"].to_numpy(), colegio,
                               g["otra_carrera_ucn"].to_numpy(), region_max=region_max)




def construir_con_diagnostico(conn, artefactos: Path, aviso_validacion: bool = False) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """The document ``simulador_vacantes`` and a diagnostic (tables of rates, programs by level, counts) for the report; nothing of a person in either."""
    from evaluation import error_historico as EH
    from evaluation import facultades as FA
    from evaluation import modelos_conservados as MC
    from evaluation import vista_proyeccion as VP

    artefactos = Path(artefactos)
    programas = FA.cargar_programas(conn)
    via = cargar_via(conn)
    matriculas = cargar_matriculas(conn, via)
    snap, _ = MC.snapshot_t3(conn)
    k0 = snap.loc[snap["k"] == 0]
    ajustes = VP.cargar_ajustes(artefactos / VP.ARCHIVO_AJUSTE)
    escalas = EH.cargar_historia(conn, artefactos)
    modelo = MC.cargar_o_ajustar(conn, *MODELO_T3, artefactos)
    tasas = tasa_aceptacion(via, programas)
    region_max = region_le_maxima(via)

    # applicants: scored with the kept model on rows built from postulacion_via, D130 applied
    pool = pool_postulantes(via, matriculas)
    filas = filas_modelo(pool, via, k0)
    pool = filas[["cod_programa", "persona_key"]].merge(pool, on=["cod_programa", "persona_key"], how="left").reset_index(drop=True)
    causas_pool = ajustar_causas(modelo.predecir_causas(filas, None), ajustes)
    # enrollees (who would leave): their own 2026 k = 0 predictions, from the same population the projection scores
    salida = VP._salida_modelo(conn, _poblacion_t3_k0(), artefactos, None)
    causas_ret = ajustar_causas({c: salida["salida"][i] for i, c in enumerate(("F1", "F2", "S"))}, ajustes)
    ret = retirables(matriculas)
    pos_ep = pd.Index(salida["base"]["episodio_id"].astype("int64")).get_indexer(ret["episodio_id"].astype("int64"))
    sin_prediccion = int((pos_ep < 0).sum())
    ret = ret.assign(fila_modelo=pos_ep).loc[pos_ep >= 0].reset_index(drop=True)
    hechos = hechos_programa(k0)
    niveles: Dict[str, str] = {}
    out: List[Dict[str, Any]] = []
    sin_duracion = 0
    for cod in sorted(set(pool["cod_programa"]) | set(ret["cod_programa"])):
        if cod not in hechos.index or pd.isna(hechos.loc[cod, "duracion_nominal"]):
            sin_duracion += 1
            continue
        fac = str(programas.loc[cod, "facultad_nombre"]) if cod in programas.index else SIN_FACULTAD
        nombre = FA.nombre_con_sede(programas.loc[cod, "nombre_programa"], programas.loc[cod, "sede"]) if cod in programas.index else cod
        g = pool.loc[pool["cod_programa"] == cod]
        base = ret.loc[ret["cod_programa"] == cod]
        positivos = None
        if len(g):
            tasa, niveles[cod] = aceptacion_para(tasas, cod, fac)
            positivos = _personas_positivas(g, causas_pool, tasa, int(region_max.get(cod, 0)))
        negativos = None
        if len(base) >= TRAMO:
            r = base.head(MAX_TRAMOS * TRAMO)
            ii = r["fila_modelo"].to_numpy()
            colegio = [etiqueta_colegio(x) for x in r["tipo_colegio"]] if "tipo_colegio" in r else ["Sin dato"] * len(r)
            negativos = Personas.por_bloques(np.ones(len(r)), np.zeros(len(r), dtype=bool), np.zeros(len(r), dtype=bool), r["ponderado"].to_numpy(), colegio,
                                 {c: causas_ret[c][ii] for c in ("F1", "F2", "S")})
        out.append({"cod_programa": cod, "nombre": nombre, "facultad": fac, "duracion_nominal_sem": int(hechos.loc[cod, "duracion_nominal"]),
                    "base_matriculados": int(len(base)),
                    "base_ponderado_medio": round(float(base["ponderado"].mean()), 3) if base["ponderado"].notna().any() else None,
                    "nota": "sin_postulantes" if positivos is None else None,
                    "tramos": tramos_programa(hechos.loc[cod, "duracion_nominal"], positivos, negativos, escalas)})
    doc = {"version": 1, "pool": ANIO_POOL, "tramo": TRAMO, "anio_ingreso_simulado": ANIO_INGRESO, "aviso_validacion": bool(aviso_validacion),
           "programas": out, "supuestos": list(SUPUESTOS)}
    por_nivel = {n: int(sum(1 for v in niveles.values() if v == n)) for n in ("programa", "facultad", "ucn")}
    diag = {"tasas_ucn": tasas.loc[tasas["nivel"] == "ucn", ["filas", "matriculados", "tasa"]].to_dict("records"),
            "programas_por_nivel_de_tasa": por_nivel, "programas_con_tasa_propia": int(((tasas["nivel"] == "programa") & (tasas["filas"] >= MIN_FILAS)).sum()),
            "retirables_sin_prediccion": sin_prediccion, "programas_sin_duracion_o_hechos": sin_duracion, "programas_en_documento": len(out),
            "ajustes_d130": {f"{t}/k{k}/{c}": a for (t, k, c), a in sorted(ajustes.items(), key=str)}}
    return doc, diag


def construir(conn, artefactos: Path, aviso_validacion: bool = False) -> Dict[str, Any]:
    """Build the document and write ``artefactos/simulador_vacantes.json`` (only when all of it was built)."""
    from evaluation.grupos_facultad import sin_nan

    doc, _ = construir_con_diagnostico(conn, artefactos, aviso_validacion)
    destino = Path(artefactos) / "simulador_vacantes.json"
    tmp = destino.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(sin_nan(doc), ensure_ascii=False, allow_nan=False, separators=(",", ":"), default=int), encoding="utf-8")
    os.replace(tmp, destino)
    return doc


def suma_ucn(doc: Mapping[str, Any], delta: int) -> Dict[int, Dict[str, float]]:
    """UCN sum of the expected change of the step ``delta`` over every program, by year (``siguen`` / ``egresados`` / ``salidas``), with and without the
    share of applicants who were already enrolled in another UCN program (they do not add to the university)."""
    out: Dict[int, Dict[str, float]] = {}
    for p in doc["programas"]:
        for t in p["tramos"]:
            if t["delta"] != delta:
                continue
            k = 1.0 - t["n_traslado"] / t["n"]
            for a in t["anios"]:
                d = out.setdefault(a["anio"], {})
                for c in ("siguen", "egresados", "salidas"):
                    d[c] = d.get(c, 0.0) + a[c]["esperado"]
                    d[f"{c}_sin_traslados"] = d.get(f"{c}_sin_traslados", 0.0) + a[c]["esperado"] * k
    return out


def resumen(doc: Mapping[str, Any]) -> str:
    n_pos = sum(1 for p in doc["programas"] if any(t["delta"] > 0 for t in p["tramos"]))
    n_neg = sum(1 for p in doc["programas"] if any(t["delta"] < 0 for t in p["tramos"]))
    lineas = [f"programas {len(doc['programas'])}: con pasos positivos {n_pos}, con pasos negativos {n_neg}; aviso_validacion={doc['aviso_validacion']}"]
    s = suma_ucn(doc, 5)
    for anio in sorted(s):
        lineas.append(f"UCN +5 {anio}: siguen {s[anio]['siguen']:+.2f} (sin traslados {s[anio]['siguen_sin_traslados']:+.2f}), "
                      f"egresados {s[anio]['egresados']:+.2f}, salidas {s[anio]['salidas']:+.2f}")
    return "\n".join(lineas)


# ------------------------------------------------------------------------------------------------------ Task 4: validation on marginal admits
COHORTES_VALIDACION = (2018, 2019, 2020)
HORIZONTES = (8, 12, 16)
MIN_VALIDACION = 30                         # people (followed up to the horizon) a program needs to be evaluated
FRACCION_MARGINAL = 0.10
CODIGO_CAUSA = {"egreso": 1, "salida": 2}
TOTAL = "TOTAL"


def marginales_por_puntaje(d: pd.DataFrame, fraccion: float = FRACCION_MARGINAL) -> np.ndarray:
    """Boolean mask of the ``fraccion`` of each (program, cohort) group with the lowest ``mm_ponderado`` (at least one person per group; a person without a
    score is never marked). ``d``: ``programa``, ``cohorte``, ``mm_ponderado``."""
    marca = np.zeros(len(d), dtype=bool)
    pos = pd.Series(np.arange(len(d)))
    for _, g in d.reset_index(drop=True).groupby(["programa", "cohorte"], sort=False):
        v = g["mm_ponderado"].dropna().sort_values(kind="mergesort")
        k = int(np.ceil(len(v) * fraccion - 1e-9))
        marca[pos.loc[v.index[:k]].to_numpy()] = True
    return marca


def celdas_validacion(d: pd.DataFrame, causas: Mapping[str, np.ndarray], escalas, horizontes: Sequence[int] = HORIZONTES,
                      minimo: int = MIN_VALIDACION) -> List[Dict[str, Any]]:
    """Expected against observed graduates (``egreso``) and exits (``salida``) of a group of past enrollees at ``k = 0``, per program and for the whole
    group (``TOTAL``), at every horizon ``u`` of ``horizontes``, with the D129 range (program scope for a program, university scope for the total).

    ``d``: ``programa``, ``tiempo``, ``causa``, ``seguimiento`` (the last semester with real follow-up); ``causas``: the model curves of the rows of ``d``.
    Only people really followed up to ``u`` count (no censored person is read as having stayed). A cell needs ``minimo`` such people. A cell with no
    D129 scale has ``lo`` / ``hi`` ``None`` and ``dentro`` ``None`` (not evaluated)."""
    from evaluation import error_historico as EH

    d = d.reset_index(drop=True)
    unidades = [(str(p), (d["programa"].astype(str) == str(p)).to_numpy()) for p in sorted(d["programa"].astype(str).unique())] + [(TOTAL, np.ones(len(d), dtype=bool))]
    out: List[Dict[str, Any]] = []
    for nombre, m in unidades:
        for u in horizontes:
            el = m & (d["seguimiento"].to_numpy() >= u)
            n = int(el.sum())
            if n < minimo:
                continue
            hecho = d["tiempo"].to_numpy()[el] <= u
            for cantidad, curva in (("egreso", "F1"), ("salida", "F2")):
                p = np.asarray(causas[curva])[el, u - 1]
                y = int((hecho & (d["causa"].to_numpy()[el] == CODIGO_CAUSA[cantidad])).sum())
                r = EH.combinar([EH.componente(p, escalas.t3(0, cantidad, 0, u), programa=nombre != TOTAL)])
                lo, hi = r["lo"], r["hi"]
                out.append({"programa": nombre, "u": int(u), "cantidad": cantidad, "n": n, "esperado": float(p.sum()), "observado": y,
                            "sesgo_puntos": float((y - p.sum()) / n), "lo": None if lo is None else float(lo), "hi": None if hi is None else float(hi),
                            "dentro": None if lo is None else bool(lo <= y <= hi)})
    return out


def aviso_desde_celdas(celdas: Sequence[Mapping[str, Any]]) -> Dict[str, Any]:
    """The warning of the page: the observed value is outside the D129 range in MORE THAN HALF of the evaluated program cells (a program, a horizon and a
    quantity make a cell; the total of a group and the cells without a scale are not counted). Nothing evaluated: no warning (and ``pct_fuera`` is ``None``)."""
    evaluadas = [c for c in celdas if c["programa"] != TOTAL and c["dentro"] is not None]
    fuera = sum(1 for c in evaluadas if not c["dentro"])
    return {"celdas_evaluadas": len(evaluadas), "celdas_fuera": int(fuera), "pct_fuera": (fuera / len(evaluadas)) if evaluadas else None,
            "aviso": bool(evaluadas) and fuera > len(evaluadas) / 2}


def _tabla_conjunto(d: pd.DataFrame, c: Mapping[str, np.ndarray], mascara: np.ndarray, escalas, descripcion: str) -> Dict[str, Any]:
    celdas = celdas_validacion(d.loc[mascara], {k: np.asarray(v)[mascara] for k, v in c.items()}, escalas)
    return {"descripcion": descripcion, "n": int(mascara.sum()), "celdas": celdas, "resumen": aviso_desde_celdas(celdas)}


def validar_marginales(conn, artefactos: Path, escalas=None) -> Dict[str, Any]:
    """Did T3 ``k = 0`` get the people most like the extra students right in the past? Cohorts 2018-2020 (``COHORTES_VALIDACION``), two groups: the waiting-list
    enrollees (``LE``) and the 10 % of regular enrollees with the lowest ``ponderado`` of each program and cohort. Writes
    ``artefactos/simulador_vacantes_validacion.json`` (aggregates only) and returns it; ``aviso_validacion`` is true when, for the ``LE`` group, the observed
    value falls outside the D129 range in more than half of the evaluated program cells. The model is the kept one (verified, nothing is retrained) and
    the curves are NOT shifted by D130: the history is from before the 2024 regulation."""
    from evaluation import error_historico as EH
    from evaluation import modelos_conservados as MC
    from evaluation.grupos_facultad import sin_nan
    from models import t3_data as TD3

    artefactos = Path(artefactos)
    escalas = EH.cargar_historia(conn, artefactos) if escalas is None else escalas
    modelo = MC.cargar_o_ajustar(conn, *MODELO_T3, artefactos)
    snap, sem = MC.snapshot_t3(conn)
    partes = TD3.particion(snap, 0)
    d = pd.concat([partes["valid"], partes["test"]], ignore_index=True)
    d = d.loc[d["cohorte_anio"].isin(COHORTES_VALIDACION)].reset_index(drop=True)
    c = modelo.predecir_causas(d, sem)
    base = pd.DataFrame({"programa": d["cod_programa"].astype(str), "cohorte": d["cohorte_anio"], "mm_ponderado": d["mm_ponderado"],
                         "tiempo": d["tiempo"], "causa": d["causa"], "seguimiento": d["seguimiento_max"]})
    regular = d["cod_admision"].isin(VIAS_REGULARES).to_numpy()
    marginal = np.zeros(len(d), dtype=bool)
    marginal[np.flatnonzero(regular)] = marginales_por_puntaje(base.loc[regular].reset_index(drop=True))
    le = _tabla_conjunto(base, c, (d["cod_admision"] == "LE").to_numpy(), escalas, "Matriculados por lista de espera (LE)")
    bajo = _tabla_conjunto(base, c, marginal, escalas, "10 % de menor puntaje ponderado entre los matriculados regulares de cada carrera y cohorte")
    doc = {"version": 1, "cohortes": list(COHORTES_VALIDACION), "horizontes": list(HORIZONTES), "minimo": MIN_VALIDACION,
           "conjuntos": {"le": le, "menor_10": bajo}, "aviso_validacion": bool(le["resumen"]["aviso"])}
    destino = artefactos / "simulador_vacantes_validacion.json"
    tmp = destino.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(sin_nan(doc), ensure_ascii=False, allow_nan=False, indent=1, default=int), encoding="utf-8")
    os.replace(tmp, destino)
    return doc


# ------------------------------------------------------------------------------------------------------ command line
def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--artefactos", type=Path, default=RAIZ / "artefactos")
    parser.add_argument("--paridad", action="store_true", help="only compare the model rows with snapshot_t3 and print the result")
    parser.add_argument("--sin-validacion", action="store_true", help="skip the validation on marginal admits (the warning stays false)")
    args = parser.parse_args(argv)
    try:
        from pipelines.common.db import dev_connection

        with dev_connection() as conn:
            if args.paridad:
                print(json.dumps(verificar_paridad(conn, args.artefactos), indent=1))
                return 0
            aviso = False
            if not args.sin_validacion:
                val = validar_marginales(conn, args.artefactos)
                aviso = bool(val["aviso_validacion"])
                print(f"validacion: LE {val['conjuntos']['le']['resumen']}; menor 10 % {val['conjuntos']['menor_10']['resumen']}")
            doc = construir(conn, args.artefactos, aviso)
        print(resumen(doc))
    except Exception as exc:  # no secrets in these messages
        print(f"ERROR: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
