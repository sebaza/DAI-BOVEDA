"""Projection document of the tab "Lo que viene": what the kept models and the regulation say about the CURRENT students.

``python -m evaluation.vista_proyeccion`` writes ``artefactos/vista_proyeccion.json`` (gitignored, AGGREGATES ONLY: no row, key or
name of a person). The exporter ``tools/exportar_resumen_modelos.py`` loads it into ``neural_mart.vista_proyeccion`` (migration 032).

Only data up to the close of ``CORTE_ACTUAL`` (202610) is read; 202620 is in progress and is never read. No model is trained: the
kept models are rebuilt with the validated configuration and must reproduce their saved test predictions
(``modelos_conservados.cargar_o_ajustar``); a model that does not reproduce aborts the run and nothing is written.

Four blocks, each for "Toda la UCN", for every faculty and for every program (``vista_historica.por_filtro``; a program is keyed by its
program code and listed in ``programas`` with its name and faculty; ``filtros`` keeps "Toda la UCN" and the faculties):

Horizon: every model block answers about 2027 from data up to ``CORTE_ACTUAL``.

* ``continuidad``  V-1: expected current students still studying in 2027. Cohort 2026 by T1 (k = 1 asks exactly about enrolment one year after
  its cut, ``1 - p(no continua)``); every other cohort by T3 (not graduated and not left by the end of 202620, ``siguen_2026``). Each
  ``por_cohorte`` entry keeps the ``modelo`` of its own task.
* ``eliminacion``  V-2, T5 (``orientativo``: the model did not see the 2025 regulation and the ``E`` states are under-recorded since
  202420, P75): expected eliminations in the two semesters after the cut (``k + 1``, ``k + 2``). The cut of both populations is 202520, so the
  horizon is 202610-202620: T5 never reaches 2027. Part of that horizon has already happened (202610): ``observados_hasta_hoy`` is
  reported APART and never added to ``esperados``.
* ``egreso``       V-3, T3, among the students CURRENT at the close (the curves are conditioned on being at risk at 202610, see
  ``evaluation.perspectiva_t3``): ``horizonte_2027`` (graduated, left, still studying at the end of 2027, whole block) and ``perspectiva``
  (per cohort, year by year from 2026 on, each with its range; a cohort stops at the last year its model predicts). Exits include elimination
  (T3 does not separate it). The nominal-duration milestones stay (``nominal``, ``nominal_mas_2``), conditioned the same way.
* ``umbral``       V-4, descriptive: current students at 0, 1 or 2 "reprobaciones" of the Art. 46 threshold in force since 202520 (letters a, b
                   and c: a course failed in the 3rd opportunity and pending puts the student at 1 by letter c), the nearest letter and, apart
                   (it overlaps the categories), the Art. 45 alert of the last closed semester.
                   Its block also carries ``dispersion``: the current students whose time since entry exceeds the nominal duration of the
                   program plus two years (``MARGEN_DISPERSION_SEM`` regular semesters). A count of what is, not a model.

Populations (``POBLACIONES``): the snapshot rows of the cohort and ``k`` of each model whose cut is closed (<= 202610) and whose
person is a current student at the close of their cut (T1, T5) and, for T3, also at the close of 202610; never selected by the snapshot
label (it may carry 202620 data). Cohorts before 2024 have no T3 cut that is still ahead (their current students are past ``k = 4``): they
have no entry and no outlook. Each
entry of ``por_cohorte`` carries its ``corte`` and ``horizonte`` so the reader knows exactly what is projected. Inside one block
nobody is counted twice (checked). The same person may appear in two blocks: they answer different questions.

Ranges (``evaluation.error_historico``): the expected value is the sum of the model probabilities and is never shifted. The range around it
adds, to the Bernoulli sampling noise of that sum, the error the SAME model had on past out-of-time cohorts (a scale ``r`` in percentage points
of the students measured on 2 to 6 cohorts, a between-program scale for a program, and a Student ``t`` for the few cohorts). It is an approximate range built
from few generations, not an exact 95 % guarantee, and it is ``None`` ("sin rango validado") where no cohort can back it. Each stat carries
``generaciones`` (the cohorts behind its scale) and ``rango_extrapolado`` (a T3 lead beyond the follow-up of the history takes the widest
scale observed for that quantity). The scales are written in ``error_historico`` with the cohorts they come from. ``rango`` (below) is only
the sampling part and is not what is published.

Model behind each block (``evaluation.vista_modelo_visible``): every entry of ``por_cohorte`` carries ``modelo`` (task, kept model, k,
cut, ``tipo = "proyeccion"``); a block carries ``modelo = None`` and ``modelos`` (its distinct models); ``umbral`` only counts what was
observed and carries ``modelo = None``.

Publication rule: every block, ``por_cohorte`` entry and Art. 46 category is published for any group size (the user's decision
of 18-11-2026 lifts the under-10 rule for aggregates in this module), so the expected value of a group of one is that person's
probability, always with its range. A block is left out only when its group is empty. Observed eliminations appear only as a
block total. No row, key, id or name of a person is ever written.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Set, Tuple

import numpy as np
import pandas as pd

from evaluation import ajuste_reglamento as AR
from evaluation import error_historico as EH
from evaluation import facultades as FA
from evaluation import modelos_conservados as MC
from evaluation import perspectiva_t3 as PT
from evaluation import vista_modelo_visible as MVIS
from evaluation.grupos_facultad import poner_facultad, sin_nan
from evaluation.vista_historica import UCN, codigos_presentes, construir_filtros, lista_programas, por_filtro
from pipelines.marts.rules import base_ordinal
from pipelines.snapshots import features as F
from pipelines.snapshots import features_t3 as F3
from pipelines.snapshots import features_variables as FV
from pipelines.snapshots import rules as R
from pipelines.snapshots import rules_causal as RC
from pipelines.snapshots import rules_variables as RV

RAIZ = Path(__file__).resolve().parents[1]
CORTE_ACTUAL = "202610"                 # last closed period; 202620 is in progress and is never read
COHORTE_PROYECTADA_DESDE = 2024
Z95 = 1.96
POBLACIONES: Tuple[Dict[str, Any], ...] = (
    {"bloque": "continuidad", "tarea": "t1", "k": 1, "modelo": "cb_ben_pit", "cohorte": 2026},
    {"bloque": "continuidad", "tarea": "t3", "k": 2, "modelo": "nn_gru", "cohorte": 2025},
    {"bloque": "continuidad", "tarea": "t3", "k": 4, "modelo": "nn_gru", "cohorte": 2024},
    {"bloque": "eliminacion", "tarea": "t5", "k": 2, "modelo": "lr_umb", "cohorte": 2025},
    {"bloque": "eliminacion", "tarea": "t5", "k": 4, "modelo": "lr_umb", "cohorte": 2024},
    {"bloque": "egreso", "tarea": "t3", "k": 0, "modelo": "dt_lr_adm", "cohorte": 2026},
    {"bloque": "egreso", "tarea": "t3", "k": 2, "modelo": "nn_gru", "cohorte": 2025},
    {"bloque": "egreso", "tarea": "t3", "k": 4, "modelo": "nn_gru", "cohorte": 2024})
BLOQUES = ("continuidad", "eliminacion", "egreso", "umbral")
GRUPO = ["cohorte", "k", "modelo", "corte", "horizonte"]
ANIO_META = 2027                        # horizon of every projection block: the end of 2027 (period 202720) from data up to CORTE_ACTUAL
ANIOS = tuple(range(2026, 2037))        # calendar years of the yearly outlook (end = ``AAAA20``); each cohort stops where its model stops
ESTADISTICAS_ANUALES = ("egresados", "salidas", "siguen")
CATEGORIAS_UMBRAL = ("en_umbral", "a_1", "a_2", "lejos")
MARGEN_DISPERSION_SEM = 4               # "dispersion": more than the nominal duration + 2 years (4 regular semesters) since entry


# ------------------------------------------------------------------------------------------------------ range
def rango(p: np.ndarray) -> Tuple[float, float, float]:
    """The SAMPLING part only: ``(sum p, sum p - 1.96 sd, sum p + 1.96 sd)`` with ``sd = sqrt(sum p (1 - p))``, clipped to ``[0, n]``. It assumes
    the probabilities are exact, so it does NOT carry the calibration error of the model; the published ranges use ``error_historico``."""
    p = np.asarray(p, dtype="float64")
    n = int(p.size)
    suma = float(p.sum())
    sd = float(np.sqrt((p * (1.0 - p)).sum()))
    return suma, float(np.clip(suma - Z95 * sd, 0.0, n)), float(np.clip(suma + Z95 * sd, 0.0, n))


CANTIDAD_ANUAL = {"egresados": "egreso", "salidas": "salida", "siguen": "siguen"}


def _estadistico(d: pd.DataFrame, escalas: Optional[Any], programa: bool, cantidad: Any, ucol: Any = None, pcol: str = "p",
                 tarea: str = "t3") -> Dict[str, Any]:
    """``esperados`` (sum of ``d[pcol]``) with its range from the historical error of the model(s) behind the rows. The rows split by
    (task, cohort, ``k``) and each part into the cells of its students (``escalas.componentes``: every cell has its OWN scale); the pieces combine as
    ``error_historico.combinar`` says (shift linearly, sampling in quadrature). ``cantidad`` / ``ucol`` may be a mapping by task. ``programa`` is the program scope (adds the
    between-program scale). No scale (``escalas`` ``None`` or no cohort behind it): ``lo`` / ``hi`` are ``None``."""
    claves = [c for c in ("tarea", "cohorte", "k") if c in d]
    partes = [g for _, g in d.groupby(claves, sort=False, dropna=False)] if claves else [d]
    comps = []
    for g in partes:
        t = str(g["tarea"].iloc[0]) if "tarea" in g else tarea
        q = cantidad[t] if isinstance(cantidad, Mapping) else cantidad
        uc = ucol.get(t) if isinstance(ucol, Mapping) else ucol
        p = g[pcol].to_numpy(dtype="float64")
        if escalas is None:
            comps.append(EH.componente(p, None, programa))
        else:
            comps.extend(escalas.componentes(p, t, int(g["k"].iloc[0]) if "k" in g else 0, q, g["u0"].to_numpy() if "u0" in g else None,
                                             g[uc].to_numpy() if uc and uc in g else None, programa))
    r = EH.combinar(comps)
    nulo = r["lo"] is None
    return {"esperados": round(r["esperados"], 1), "lo": None if nulo else round(r["lo"], 1), "hi": None if nulo else round(r["hi"], 1),
            "generaciones": r["generaciones"], "rango_extrapolado": bool(r["rango_extrapolado"])}


# ------------------------------------------------------------------------------------------------------ blocks
def _sin_repetidos(d: pd.DataFrame) -> None:
    if not d["episodio_id"].is_unique:
        raise ValueError("an episode would be counted twice in the same block")


def _grupos(d: pd.DataFrame) -> List[Tuple[Dict[str, Any], pd.DataFrame]]:
    """Sub-frames per (cohort, k, model, cut, horizon), newest cohort first. ``horizonte_desde`` rides along when present."""
    claves = GRUPO + [c for c in ("horizonte_desde", "tarea") if c in d]
    out = []
    for valores, sub in d.groupby(claves, sort=False, dropna=False):
        out.append((dict(zip(claves, valores)), sub))
    return sorted(out, key=lambda g: (-int(g[0]["cohorte"]), int(g[0]["k"]), str(g[0]["corte"])))


def _modelo_de_cohorte(tarea: str, clave: Mapping[str, Any]) -> Dict[str, Any]:
    """The model object of one cohort entry: what scored these students and at which cut."""
    return MVIS.modelo_visible(tarea, int(clave["k"]), str(clave["modelo"]),
                               f"Estudiantes vigentes al cierre de {CORTE_ACTUAL}, cohorte {clave['cohorte']}", "proyeccion")


def _entradas(d: pd.DataFrame, resumir, tarea: str) -> List[Dict[str, Any]]:
    """``por_cohorte`` rows: one per (cohort, k, model, cut, horizon), whatever its size, each with the ``modelo`` object of its task
    (the ``tarea`` column of the rows when there is one: a block may mix tasks, e.g. continuity by T1 and by T3)."""
    out = []
    for clave, sub in _grupos(d):
        c = {k: _python(v) for k, v in clave.items()}
        tarea_fila = c.pop("tarea", tarea)
        c["modelo"] = _modelo_de_cohorte(tarea_fila, c)
        out.append({**c, "n": int(len(sub)), **resumir(sub)})
    return out


def _modelos(entradas: List[Dict[str, Any]]) -> Dict[str, Any]:
    """A block with cohorts has no single model: ``modelo = None`` and the distinct models of its cohorts in ``modelos``."""
    return {"modelo": None, "modelos": MVIS.distintos(e["modelo"] for e in entradas)}


def _python(v: Any) -> Any:
    return v.item() if isinstance(v, np.generic) else v


def _bloque_simple(d: pd.DataFrame, resumir, tarea: str, total) -> Optional[Dict[str, Any]]:
    """``resumir(sub)`` is the stat of one cohort entry and ``total(d)`` the one of the whole block."""
    _sin_repetidos(d)
    n = int(len(d))
    if n == 0:
        return None
    entradas = _entradas(d, resumir, tarea)
    return {"n": n, **total(d), "por_cohorte": entradas, **_modelos(entradas)}


CANTIDAD_CONTINUIDAD = {"t1": "continua", "t3": "siguen"}
U_CONTINUIDAD = {"t3": f"u_{ANIOS[0]}"}                 # T3 continuity is "still at risk at the end of 2026"


def _resumen_continuidad(sub: pd.DataFrame, escalas: Optional[Any] = None, programa: bool = False) -> Dict[str, Any]:
    out = _estadistico(sub, escalas, programa, CANTIDAD_CONTINUIDAD, U_CONTINUIDAD, tarea="t1")
    if "sin_hist" in sub and sub["sin_hist"].notna().any():          # only the benefit model has this input
        out["sin_historial_beneficios"] = int(sub["sin_hist"].fillna(0).sum())
    return out


def bloque_continuidad(d: pd.DataFrame, escalas: Optional[Any] = None, programa: bool = False) -> Optional[Dict[str, Any]]:
    """V-1. ``d.p`` is the probability of CONTINUING (``1 - p(no continua)`` of T1); ``esperados`` is how many are expected to.
    ``d.sin_hist`` (benefit model only) marks the rows without load history at their cut: their count goes in each entry.
    ``escalas`` (``error_historico.Escalas``) gives the range; ``programa`` is the program scope."""
    return _bloque_simple(d, lambda sub: _resumen_continuidad(sub, escalas, programa), "t1",
                          lambda x: _estadistico(x, escalas, programa, CANTIDAD_CONTINUIDAD, U_CONTINUIDAD, tarea="t1"))


def bloque_eliminacion(d: pd.DataFrame, escalas: Optional[Any] = None, programa: bool = False) -> Optional[Dict[str, Any]]:
    """V-2. ``d.p`` is the probability of elimination in the horizon; ``d.obs`` marks who was already eliminated in the part of the
    horizon that has happened (reported apart, once, for the whole block)."""
    def stat(x):
        return _estadistico(x, escalas, programa, "eliminacion", tarea="t5")

    b = _bloque_simple(d, stat, "t5", stat)
    if b is None:
        return None
    observados = int(d["obs"].astype(bool).sum()) if "obs" in d else 0
    b.update({"observados_hasta_hoy": observados, "periodo_observado": CORTE_ACTUAL, "orientativo": True})
    return b


HITOS_EGRESO = ("nominal", "nominal_mas_2")
REGLA_EGRESO = ("Egresados esperados, entre los estudiantes vigentes al cierre de 2026-1, hasta el final de la duración nominal del programa y "
                "hasta dos semestres después (incidencia acumulada del modelo T3 conservado de cada cohorte, condicionada a seguir en la "
                "carrera al cierre de 2026-1). Cada cifra indica el período calendario al que corresponde; la suma de todas las cohortes "
                "mezcla períodos distintos. El avance año a año de cada cohorte y el horizonte 2027 salen de las mismas curvas.")


def _por_hito(d: pd.DataFrame, escalas: Optional[Any] = None, programa: bool = False) -> Dict[str, Optional[Dict[str, Any]]]:
    """Per milestone: the expected over the rows whose milestone is still ahead (``p`` not NaN) and its calendar period, for any
    number of rows ahead (a single row gives its own probability with its range). ``None`` only when no row is ahead."""
    out: Dict[str, Optional[Dict[str, Any]]] = {}
    for h in HITOS_EGRESO:
        v = d.loc[d[f"p_{h}"].notna()]
        out[h] = ({**_estadistico(v, escalas, programa, "egreso", f"u_{h}", f"p_{h}"), "desde": str(v[f"per_{h}"].min()),
                   "hasta": str(v[f"per_{h}"].max())} if len(v) else None)
    return out


def _estadisticas_del_anio(v: pd.DataFrame, anio: int, escalas: Optional[Any] = None, programa: bool = False) -> Dict[str, Dict[str, Any]]:
    """Graduated / left / still studying at the end of ``anio`` over the rows ``v``, each with its range. ``siguen`` is ``1 - graduated - left``
    per student, so the three expected counts add up to the number of students (their ranges are separate: each quantity has its own scale)."""
    return {m: _estadistico(v, escalas, programa, CANTIDAD_ANUAL[m], f"u_{anio}", f"{m}_{anio}") for m in ESTADISTICAS_ANUALES}


def _anios_en(d: pd.DataFrame) -> List[int]:
    return [a for a in ANIOS if f"egresados_{a}" in d]


def perspectiva_anual(d: pd.DataFrame, escalas: Optional[Any] = None, programa: bool = False) -> List[Dict[str, Any]]:
    """Per cohort (newest first), year by year from 2026 on: the expected graduated, left (elimination included) and still studying at the end of
    each calendar year among the cohort's current students, each with its range. A cohort stops at the last year every one of its students has a
    model prediction for (``ultimo_anio``); nothing is extrapolated. ``modelo`` is the T3 model that scored the cohort."""
    out: List[Dict[str, Any]] = []
    for cohorte, sub in sorted(d.groupby("cohorte", sort=False), key=lambda g: -int(g[0])):
        anios = []
        for a in _anios_en(sub):
            if sub[f"egresados_{a}"].isna().any():
                break
            anios.append({"anio": a, "periodo": f"{a}20", **_estadisticas_del_anio(sub, a, escalas, programa)})
        if not anios:
            continue
        fila = sub.iloc[0]
        clave = {"cohorte": int(cohorte), "k": int(fila["k"]), "modelo": str(fila["modelo"])}
        out.append({"cohorte": int(cohorte), "n": int(len(sub)), "k": clave["k"], "corte": CORTE_ACTUAL, "ultimo_anio": anios[-1]["anio"],
                    "modelo": _modelo_de_cohorte("t3", clave), "anios": anios})
    return out


def horizonte_2027(d: pd.DataFrame, escalas: Optional[Any] = None, programa: bool = False) -> Optional[Dict[str, Any]]:
    """The whole block at the end of 2027 (period 202720): expected graduated, left and still studying over the students with a prediction up to there."""
    col = f"egresados_{ANIO_META}"
    if col not in d:
        return None
    v = d.loc[d[col].notna()]
    return {"periodo": f"{ANIO_META}20", "n": int(len(v)), **_estadisticas_del_anio(v, ANIO_META, escalas, programa)} if len(v) else None


def bloque_egreso(d: pd.DataFrame, escalas: Optional[Any] = None, programa: bool = False) -> Optional[Dict[str, Any]]:
    """V-3. ``d.p_nominal`` / ``d.p_nominal_mas_2`` are the cumulative probabilities of graduating from the close up to the end of the
    nominal duration of the program and two semesters later; ``d.per_*`` the calendar period (``AAAA10`` / ``AAAA20``) of each.
    A milestone that already happened (period up to the close, ``p`` NaN) is left out of its figure and counted apart
    (``ya_pasado_*``); ``d.trunc`` marks rows whose milestone went past the horizon of the model (``horizonte_truncado``).
    With the yearly columns of the T3 rows (``egresados_AAAA`` / ``salidas_AAAA`` / ``siguen_AAAA``) the block also carries ``perspectiva`` (per
    cohort, year by year) and ``horizonte_2027`` (the whole block at the end of 2027)."""
    _sin_repetidos(d)
    n = int(len(d))
    if n == 0:
        return None
    aparte = {f"ya_pasado_{h}": int(d[f"p_{h}"].isna().sum()) for h in HITOS_EGRESO}
    truncados = int(d["trunc"].astype(bool).sum()) if "trunc" in d else 0
    entradas = _entradas(d, lambda sub: _por_hito(sub, escalas, programa), "t3")
    out = {"n": n, "regla": REGLA_EGRESO, **_por_hito(d, escalas, programa), **aparte, "horizonte_truncado": truncados,
           "por_cohorte": entradas, **_modelos(entradas)}
    if _anios_en(d):
        out["horizonte_2027"] = horizonte_2027(d, escalas, programa)
        out["perspectiva"] = perspectiva_anual(d, escalas, programa)
    return out


def hito_egreso(cif: np.ndarray, periodos_admision: Sequence[str], duracion: np.ndarray, k: int,
                extra: int, causas: Optional[Mapping[str, np.ndarray]] = None) -> Tuple[np.ndarray, List[Optional[str]], np.ndarray]:
    """Cumulative incidence and calendar period at the end of slot ``duracion + extra`` (``u = slot - k`` semesters after the cut).

    A milestone that already happened (``u < 1`` or its period is not after ``CORTE_ACTUAL``) gets ``p = NaN`` and no period: it is
    not a projection. ``u`` above the horizon of the model is clipped to it and flagged in the third value. With ``causas`` (the T3 curves
    ``F1`` / ``F2`` / ``S``) the probability is conditioned on being at risk at ``CORTE_ACTUAL``: the figure is about the CURRENT students."""
    U = cif.shape[1]
    slot = np.asarray(duracion, dtype="int64") + extra
    u = slot - int(k)
    periodos = [R.ordinal_a_periodo(base_ordinal(a) + int(x) - 1) for a, x in zip(periodos_admision, slot)]
    pasado = (u < 1) | np.array([per <= CORTE_ACTUAL for per in periodos], dtype=bool)
    if causas is None:
        p = np.clip(cif[np.arange(len(cif)), np.clip(u, 1, U) - 1], 0.0, 1.0)
    else:
        p = PT.condicionado(causas, PT.semestres_al_cierre(periodos_admision, k, CORTE_ACTUAL), np.clip(u, 1, U))[0]
    return np.where(pasado, np.nan, p), [None if x else per for per, x in zip(periodos, pasado)], (u > U) & ~pasado


# ------------------------------------------------------------------------------------------------------ threshold (V-4)
def umbral_actual(intentos: pd.DataFrame, actuales: pd.DataFrame) -> pd.DataFrame:
    """Art. 46 position of every current student, with the counting of ``features_variables`` (``reg_rep2_total``: distinct courses
    failed in the 2nd opportunity over the career; ``reg_rep3_cursos``: distinct courses failed in the 3rd or later) and the
    failures still needed to reach the threshold (``distancia_umbral``). Only attempts up to ``CORTE_ACTUAL`` count.
    The periods without recorded failures (P58) never produce one, so the counts are lower bounds."""
    return distancia_umbral(contar_umbral(intentos, actuales))


COLUMNAS_CUENTAS = ["reg_rep2_total", "reg_rep3_cursos", "pend_1ra", "pend_2da", "pend_3ra"]
LETRAS_UMBRAL = ("a", "b", "c")


def contar_umbral(intentos: pd.DataFrame, actuales: pd.DataFrame) -> pd.DataFrame:
    """Per current student (the heavy step, cacheable): ``reg_rep2_total`` and ``reg_rep3_cursos`` (Art. 46 counts of
    ``features_variables``), and the pending courses that decide how far each letter is: ``pend_1ra`` (the last decided result
    of the course is a failed 1st opportunity: its next attempt is a 2nd), ``pend_2da`` (a failed 2nd opportunity: the next one
    is a 3rd, the ``reg_cursos_riesgo_3ra`` logic) and ``pend_3ra`` (a failed 3rd opportunity: its next attempt is a 4th, and failing it
    is letter c of Art. 46). A course failed in the 3rd opportunity and approved afterwards is not pending. ``alerta_art45``: the Art. 45
    alert in the last closed semester (``CORTE_ACTUAL``): two or more courses failed in the 2nd opportunity in it, or the first
    course ever failed in the 3rd opportunity failed in it (an earlier 3rd-opportunity failure rules that out). Only attempts up
    to ``CORTE_ACTUAL`` are read."""
    a = intentos.loc[intentos["periodo"].astype(str).le(CORTE_ACTUAL) & intentos["episodio_id"].isin(actuales["episodio_id"])].copy()
    a["periodo"] = a["periodo"].astype(str)
    FV.marcar_fallas(a)
    a["codigo"] = a["codigo_asignatura"]
    cuentas = FV.conteos_reglamento(a, "episodio_id")
    decidido = a.loc[a["aprob"] | a["fail"]].sort_values(["episodio_id", "codigo", "periodo", "opo"])
    ultimo = decidido.drop_duplicates(["episodio_id", "codigo"], keep="last")
    pend = ultimo.loc[ultimo["fail"]]
    cuentas["pend_1ra"] = pend.loc[pend["opo"] <= 1].groupby("episodio_id").size()
    cuentas["pend_2da"] = pend.loc[pend["opo"] == 2].groupby("episodio_id").size()
    cuentas["pend_3ra"] = pend.loc[pend["opo"] == 3].groupby("episodio_id").size()
    cuentas["alerta_art45"] = _alerta_art45(a)
    out = actuales.drop(columns=[c for c in [*COLUMNAS_CUENTAS, "alerta_art45"] if c in actuales]).merge(
        cuentas[[*COLUMNAS_CUENTAS, "alerta_art45"]], left_on="episodio_id", right_index=True, how="left")
    for c in COLUMNAS_CUENTAS:
        out[c] = out[c].fillna(0).astype("int64")
    out["alerta_art45"] = out["alerta_art45"].eq(True)
    columnas = ["episodio_id", *[c for c in ("facultad", "cod_programa") if c in out], *COLUMNAS_CUENTAS, "alerta_art45"]
    return out[columnas].reset_index(drop=True)


def _alerta_art45(a: pd.DataFrame) -> pd.Series:
    """Per ``episodio_id``: the Art. 45 alert of the semester ``CORTE_ACTUAL`` (see ``contar_umbral``). ``a``: marked attempts up to the close."""
    f = a.loc[a["fail"]]
    en_corte = f["periodo"] == CORTE_ACTUAL
    dos_segundas = f.loc[en_corte & (f["opo"] == 2)].groupby("episodio_id")["codigo"].nunique().ge(2)
    terceras = f.loc[f["opo"] == 3]
    primera_tercera = terceras.groupby("episodio_id")["periodo"].min().eq(CORTE_ACTUAL)
    ids = primera_tercera.index.union(dos_segundas.index)
    return dos_segundas.reindex(ids, fill_value=False) | primera_tercera.reindex(ids, fill_value=False)


def distancia_umbral(c: pd.DataFrame) -> pd.DataFrame:
    """Failures still needed to reach the Art. 46 threshold, ``distancia = max(0, min(d2, d3, d4))``:

    * ``d2`` (letter a): the smallest sum of per-course needs that adds the missing failures in the 2nd opportunity
      (``UMBRAL_2DA_NUEVO - reg_rep2_total``): a pending course failed once needs 1, any other course needs 2.
    * ``d3`` (letter b): the same for the missing courses failed in the 3rd opportunity (``UMBRAL_3RA_NUEVO - reg_rep3_cursos``): a pending
      course failed twice needs 1, one failed once needs 2, any other course needs 3.
    * ``d4`` (letter c, fail ANY course in its 4th opportunity): 1 with a course whose last decided result is a failed 3rd opportunity
      (``pend_3ra``), 2 with one failed twice, 3 with one failed once, 4 otherwise.
    Enough other courses are assumed to exist. ``letra_cercana`` is the letter with the smallest distance (``a``, ``b``, ``c``; a tie goes
    to the first letter)."""
    f2 = np.maximum(0, RV.UMBRAL_2DA_NUEVO - c["reg_rep2_total"].to_numpy())
    a = np.minimum(f2, c["pend_1ra"].to_numpy())
    d2 = a + 2 * (f2 - a)
    f3 = np.maximum(0, RV.UMBRAL_3RA_NUEVO - c["reg_rep3_cursos"].to_numpy())
    x = np.minimum(f3, c["pend_2da"].to_numpy())
    y = np.minimum(f3 - x, c["pend_1ra"].to_numpy())
    d3 = x + 2 * y + 3 * (f3 - x - y)
    p3 = c["pend_3ra"].to_numpy() if "pend_3ra" in c else np.zeros(len(c), dtype="int64")
    d4 = np.where(p3 > 0, 1, np.where(c["pend_2da"].to_numpy() > 0, 2, np.where(c["pend_1ra"].to_numpy() > 0, 3, 4)))
    out = c.copy()
    todas = np.vstack([d2, d3, d4]) if len(c) else np.zeros((3, 0), dtype="int64")
    out["distancia"] = np.maximum(0, todas.min(axis=0)).astype("int64")
    out["letra_cercana"] = np.array(LETRAS_UMBRAL)[todas.argmin(axis=0)] if len(c) else np.array([], dtype=str)
    return out.reset_index(drop=True)


def bloque_umbral(u: pd.DataFrame) -> Optional[Dict[str, Any]]:
    """Exclusive categories by ``distancia`` (failures still needed): 0 en el umbral, 1, 2 and 3 or more (``lejos``). The four
    categories are always present with their exact count (0 when empty). With ``alerta_art45`` / ``letra_cercana`` columns it also reports
    the Art. 45 alert count (overlapping the categories) and the nearest letter of Art. 46 (a, b, c) over all the students. ``None`` only
    when there is nobody."""
    n = int(len(u))
    if n == 0:
        return None
    d = u["distancia"].to_numpy()
    out = {"n": n, "en_umbral": int((d <= 0).sum()), "a_1": int((d == 1).sum()), "a_2": int((d == 2).sum()), "lejos": int((d >= 3).sum()),
           "nota_p58": True, "modelo": None}
    if "alerta_art45" in u:                         # the Art. 45 alert overlaps the categories above: a separate count of the same students
        out["alerta_art45"] = int(u["alerta_art45"].fillna(False).astype(bool).sum())
    if "letra_cercana" in u:                        # which letter of Art. 46 is the nearest, over ALL the students (ties go to the first letter)
        cuenta = u["letra_cercana"].value_counts()
        out["letra_cercana"] = {x: int(cuenta.get(x, 0)) for x in LETRAS_UMBRAL}
    if "dispersion" in u:                           # same students, same filters: a second descriptive count beside the threshold
        out["dispersion"] = int(u["dispersion"].fillna(False).astype(bool).sum())
        out["dispersion_sin_duracion"] = int(u["sin_duracion"].fillna(False).astype(bool).sum()) if "sin_duracion" in u else 0
    return out


def marcar_dispersion(adm: pd.DataFrame, corte: str = CORTE_ACTUAL, margen: int = MARGEN_DISPERSION_SEM) -> pd.DataFrame:
    """Per current student: ``semestres_desde_ingreso`` (regular semesters elapsed since admission up to ``corte``, the admission semester
    being the 1st: the same slot counting as the T3 follow-up, so a semester without enrolment still counts as time elapsed) and
    ``dispersion`` (that count exceeds ``duracion_nominal_sem + margen``: more than the nominal duration plus two years).
    ``sin_duracion`` marks the units without a nominal duration (not evaluable, never counted). ``adm``: ``episodio_id``,
    ``periodo_admision``, ``duracion_nominal_sem``. A descriptive indicator, not a model."""
    corte_ord = base_ordinal(corte)
    k = adm["periodo_admision"].map(lambda p: corte_ord - base_ordinal(str(p)) + 1 if base_ordinal(str(p)) is not None else np.nan).astype("float64")
    dur = pd.to_numeric(adm["duracion_nominal_sem"], errors="coerce").astype("float64")
    sin = dur.isna() | k.isna()
    out = adm[["episodio_id"]].copy()
    out["semestres_desde_ingreso"] = k.astype("Int64")
    out["dispersion"] = (~sin & (k > dur + margen)).to_numpy()
    out["sin_duracion"] = sin.to_numpy()
    return out.reset_index(drop=True)


# ------------------------------------------------------------------------------------------------------ current students
def seleccionar_actuales(pop: pd.DataFrame, estados: pd.DataFrame, intentos: pd.DataFrame, titulados: Any,
                         corte: str = CORTE_ACTUAL) -> pd.DataFrame:
    """Undergraduate units with enrolment (state of enrolment, re-entry or cycle change) or attempts in the period ``corte`` and no
    exit, graduation, degree or elimination at its close (``corte`` is ``CORTE_ACTUAL`` for the V-4 set, or the cut of a population).

    The last state up to the close (period, then canonical order) decides: any ``salida`` (an elimination or a voluntary exit) or
    ``egreso_titulacion`` ends the student, a later re-entry brings them back. States and attempts after ``corte`` are
    ignored, so the later periods neither enrol nor end anybody. ``titulados``: ids of the units with a degree, or a mapping
    ``id -> period of the degree`` (only those up to ``corte`` count)."""
    e = estados.loc[~estados["es_correccion_sistema"].astype(bool) & estados["periodo"].astype(str).le(corte)].copy()
    e["clase"] = F.clase_estado(e["cod_estado"])
    matriculados = set(e.loc[(e["periodo"].astype(str) == corte) & e["clase"].isin(F.MATRICULA), "episodio_id"].astype("int64"))
    con_intentos = set(intentos.loc[intentos["periodo"].astype(str) == corte, "episodio_id"].astype("int64"))
    ultimo = e.sort_values(["episodio_id", "periodo", "orden_canonico"]).drop_duplicates("episodio_id", keep="last")
    con_titulo = ({int(i) for i, per in titulados.items() if str(per) <= corte} if isinstance(titulados, Mapping)
                  else {int(x) for x in titulados})
    terminados = set(ultimo.loc[ultimo["clase"].isin(["salida", "egreso_titulacion"]), "episodio_id"].astype("int64")) | con_titulo
    vigentes = (matriculados | con_intentos) - terminados
    a = pop.loc[pop["episodio_id"].astype("int64").isin(vigentes), ["episodio_id", "persona_key", "cod_programa", "periodo_admision"]].copy()
    a["cohorte"] = a["periodo_admision"].str.slice(0, 4).astype(int)
    return a.drop(columns="periodo_admision").sort_values("episodio_id").reset_index(drop=True)


# ------------------------------------------------------------------------------------------------------ adjustments (D130)
ARCHIVO_AJUSTE = "ajuste_reglamento_2024.json"


def _leer_ajuste(ruta: Path) -> Optional[Dict[str, Any]]:
    ruta = Path(ruta)
    return json.loads(ruta.read_text(encoding="utf-8")) if ruta.exists() else None


def cargar_ajustes(ruta: Path) -> Dict[Tuple[str, int, Optional[str]], float]:
    """``(task, k, cause) -> shift`` of the ADOPTED cells of ``ajuste_reglamento_2024.json`` (the shift re-estimated on both periods,
    ``a_publicado``); an empty dict when the file does not exist: the page then shows exactly what the models say."""
    doc = _leer_ajuste(ruta)
    if doc is None:
        return {}
    return {(c["tarea"], int(c["k"]), c.get("causa")): float(c["a_publicado"]) for c in doc.get("celdas", []) if c.get("adoptado")}


def descripcion_ajuste(doc: Optional[Mapping[str, Any]]) -> Optional[Dict[str, Any]]:
    """The disclosure block of the document: which cells were adopted, how many were evaluated and the assumption of the long horizons."""
    if doc is None:
        return None
    celdas = doc.get("celdas", [])
    return {"celdas_adoptadas": [{"tarea": c["tarea"], "k": int(c["k"]), "causa": c.get("causa")} for c in celdas if c.get("adoptado")],
            "celdas_evaluadas": len(celdas), "supuesto": doc.get("supuesto", "")}


# ------------------------------------------------------------------------------------------------------ document
def descripcion_error(escalas: Optional[Any]) -> Dict[str, Any]:
    """What the page needs to explain the ranges: the method, the scope of each scale and the scales used with the cohorts they come from."""
    return {"version": 1, "metodo": "error_historico",
            "unidad": "puntos de los estudiantes (error observado menos esperado, dividido por n)",
            "alcance": {"universidad_y_facultad": "r (error entre generaciones)", "programa": "sqrt(r^2 + r_g^2) (suma la variación entre programas)"},
            "cohortes": {"t1": list(EH.COHORTES_T1_PIT) + list(EH.COHORTES_T1_ACAD), "t3": list(EH.COHORTES_T3),
                         "t5": {str(k): list(v) for k, v in EH.COHORTES_T5.items()}},
            "escalas": escalas.resumen() if escalas is not None else None}


def n_sin_proyeccion(actuales: pd.DataFrame, poblaciones: Mapping[str, pd.DataFrame]) -> Optional[int]:
    """Current students whose person is in no model population (in-memory person key; nothing of it is published)."""
    en_alguna: Set[Any] = set()
    for d in poblaciones.values():
        en_alguna |= set(d["persona_key"])
    return int((~actuales["persona_key"].isin(en_alguna)).sum())


def construir_documento(actuales: pd.DataFrame, intentos: Optional[pd.DataFrame], poblaciones: Mapping[str, pd.DataFrame],
                        cuentas: Optional[pd.DataFrame] = None, programas: Optional[pd.DataFrame] = None,
                        dispersion: Optional[pd.DataFrame] = None, escalas: Optional[Any] = None,
                        ajuste: Optional[Mapping[str, Any]] = None) -> Dict[str, Any]:
    """The whole document. ``actuales`` (with ``facultad``, ``persona_key``) and ``intentos`` feed V-4; ``poblaciones`` maps
    ``continuidad`` / ``eliminacion`` / ``egreso`` to the scored rows (with ``facultad``, ``persona_key`` and the block's columns).
    ``programas`` (index ``cod_programa``, ``nombre_programa``, ``facultad_nombre``) turns on the program filters; every frame then
    needs ``cod_programa``. ``dispersion`` (``marcar_dispersion``: ``episodio_id``, ``dispersion``, ``sin_duracion``) adds the dispersion
    count to the ``umbral`` block of every filter. ``escalas`` (``error_historico.Escalas``) gives the range of every projection stat; without
    it the ranges are ``None``. A program filter adds the between-program scale; a faculty and the whole university do not. ``ajuste``
    (``descripcion_ajuste``) is the disclosure of the level shifts of the 2024 regulation; the block is written only when it is given (the
    shifts themselves are already in the probabilities of ``poblaciones``)."""
    nombres = list(pd.concat([actuales["facultad"], *[d["facultad"] for d in poblaciones.values()]]).dropna().unique())
    u = distancia_umbral(cuentas) if cuentas is not None else umbral_actual(intentos, actuales)
    if dispersion is not None:
        u = u.drop(columns=["dispersion", "sin_duracion"], errors="ignore").merge(
            dispersion[["episodio_id", "dispersion", "sin_duracion"]], on="episodio_id", how="left")
    lista = lista_programas(programas, codigos_presentes(actuales, u, *poblaciones.values()), construir_filtros(nombres))
    cods = [p["codigo"] for p in lista]
    programas_ = set(cods)
    documento = {
        "version": 1, "corte": CORTE_ACTUAL, "filtros": construir_filtros(nombres), "programas": lista,
        "poblaciones": [dict(p) for p in POBLACIONES],
        "sin_proyeccion": {"n": n_sin_proyeccion(actuales, poblaciones)},
        "continuidad": por_filtro(poblaciones["continuidad"], nombres, lambda d, f: bloque_continuidad(d, escalas, f in programas_), cods, True),
        "eliminacion": por_filtro(poblaciones["eliminacion"], nombres, lambda d, f: bloque_eliminacion(d, escalas, f in programas_), cods, True),
        "egreso": por_filtro(poblaciones["egreso"], nombres, lambda d, f: bloque_egreso(d, escalas, f in programas_), cods, True),
        "umbral": por_filtro(u, nombres, bloque_umbral, cods)}
    documento["error_historico"] = descripcion_error(escalas)
    if ajuste is not None:
        documento["ajuste_reglamento"] = dict(ajuste)
    documento["modelos"] = {**{b: (documento[b].get(UCN) or {}).get("modelos", []) for b in ("continuidad", "eliminacion", "egreso")},
                            "umbral": None}
    return documento


# ------------------------------------------------------------------------------------------------------ loading (database)
Q_EPISODIOS = """
SELECT e.episodio_id, e.persona_key, e.cod_programa, e.periodo_admision, e.cod_admision, e.catalogo_inicial, p.id_nivel
FROM neural_core.episodio_programa e
LEFT JOIN neural_core.programa p ON p.cod_programa = e.cod_programa
WHERE e.periodo_admision <= %s
"""
Q_ESTADOS = """
SELECT persona_key, episodio_id, periodo, orden_canonico, cod_estado, cod_programa, catalogo, es_correccion_sistema
FROM neural_core.evento_estado WHERE periodo <= %s
"""
Q_INTENTOS = """
SELECT episodio_id, periodo, codigo_asignatura, oportunidad, es_intento_evaluado, aprobado_curricular
FROM neural_core.intento_asignatura WHERE episodio_id IS NOT NULL AND periodo <= %s
"""
Q_TITULACION = "SELECT persona_key, episodio_id, fecha_titulacion FROM neural_core.titulacion"
Q_ELIMINADOS = """
SELECT episodio_id, periodo, cod_causal FROM neural_core.evento_estado
WHERE cod_estado = 'E' AND NOT es_correccion_sistema AND periodo > %s AND periodo <= %s AND episodio_id = ANY(%s)
"""


def _leer(conn, sql: str, params=None) -> pd.DataFrame:
    with conn.cursor() as cur:
        cur.execute(sql, params)
        return pd.DataFrame(cur.fetchall(), columns=[c.name for c in cur.description])


CORTES_POBLACION = ("202410", "202420", "202510", "202520", CORTE_ACTUAL)      # cut periods a population can have


def _cargar_unidades(conn) -> Tuple[pd.DataFrame, pd.DataFrame, Dict[str, Set[Any]]]:
    """``(actuales, intentos, personas_por_corte)``: the current students at ``CORTE_ACTUAL`` and their attempts, both on the units of T3 (a linked specialty is merged
    with its Plan Comun episode, as in the snapshots) and read only up to ``CORTE_ACTUAL``. ``actuales``: ``episodio_id``,
    ``persona_key``, ``cod_programa``, ``cohorte`` (the faculty is attached by ``construir``). ``personas_por_corte``: for every
    cut period of ``CORTES_POBLACION``, the persons current at the close of that period (same rule, states up to it only)."""
    from pipelines.marts.rules import periodo_de_fecha

    ep = _leer(conn, Q_EPISODIOS, (CORTE_ACTUAL,))
    ep["id_nivel"] = pd.to_numeric(ep["id_nivel"]).astype("Int64")
    es = _leer(conn, Q_ESTADOS, (CORTE_ACTUAL,))
    es["episodio_id"] = es["episodio_id"].astype("Int64")
    it = _leer(conn, Q_INTENTOS, (CORTE_ACTUAL,))
    it["oportunidad"] = pd.to_numeric(it["oportunidad"]).astype("float64")
    tit = _leer(conn, Q_TITULACION)
    tit["periodo"] = tit["fecha_titulacion"].map(periodo_de_fecha)
    tit = tit.loc[tit["periodo"].notna() & (tit["periodo"] <= CORTE_ACTUAL), ["persona_key", "episodio_id", "periodo"]]
    u = F3.unidades_t3(ep, es, tit, it, cohorte_min=0)
    eg = u.egreso.dropna(subset=["episodio_id"])
    titulados = eg.groupby(eg["episodio_id"].astype("int64"))["periodo"].min().to_dict()
    actuales = seleccionar_actuales(u.pop, u.estados, u.intentos, titulados)
    por_corte = {c: set(seleccionar_actuales(u.pop, u.estados, u.intentos, titulados, c)["persona_key"]) for c in CORTES_POBLACION}
    intentos = u.intentos.loc[u.intentos["episodio_id"].isin(actuales["episodio_id"])]
    return actuales, intentos.reset_index(drop=True), por_corte


def _corte(periodo_admision: str, k: int) -> Optional[str]:
    """Period of the cut: the end of the ``k``-th semester since admission (``k = 0``: the admission semester)."""
    return periodo_admision if k < 1 else R.corte_periodo(periodo_admision, k)


def _filas_de_poblacion(conn, pob: Mapping[str, Any], personas: Optional[Mapping[str, Set[Any]]] = None) -> Tuple[pd.DataFrame, Optional[pd.DataFrame]]:
    """Rows of one population and the semester rows the networks need. Selected by cohort, ``k`` and cut (``<= CORTE_ACTUAL``) and,
    when ``personas`` (``cut -> persons current at the close of that cut``) is given, by being a current student at the close of
    the row's OWN cut: what the model predicts happens after the cut, so who leaves later is exactly what it must still count.
    NEVER by the label of the snapshot (censored / event): labels resolved with later data must not decide who is projected."""
    k, cohorte = int(pob["k"]), int(pob["cohorte"])
    sem = None
    if pob["tarea"] == "t1":
        snap = MC.snapshot_t1(conn)
        cortes = snap["periodo_corte"]
        m = (snap["k"] == k) & (snap["cohorte_anio"] == cohorte) & (cortes <= CORTE_ACTUAL)
    else:
        snap, sem = MC.snapshot_t3(conn) if pob["tarea"] == "t3" else MC.snapshot_t5(conn)
        cortes = pd.Series([_corte(a, k) for a in snap["periodo_admision"]], index=snap.index)
        m = (snap["k"] == k) & (snap["cohorte_anio"] == cohorte) & cortes.notna() & (cortes <= CORTE_ACTUAL)
    if personas is not None:
        vigente = pd.Series(False, index=snap.index)
        for c in cortes[m].dropna().unique():
            vigente |= (cortes == c) & snap["persona_key"].isin(personas.get(c, set()))
        m &= vigente
        if pob["tarea"] == "t3":                        # the yearly outlook is about who is still current at the close: the curves are conditioned on it
            m &= snap["persona_key"].isin(personas.get(CORTE_ACTUAL, set()))
    return snap.loc[m].reset_index(drop=True), sem


def _eliminados_observados(conn, filas: pd.DataFrame, cortes: pd.Series) -> np.ndarray:
    """True for the units with an ACADEMIC ``E`` state (cause code, ``rules_causal``; D125) in the part of the T5 horizon that has happened
    (after the cut, up to the close)."""
    ids = set(filas["episodio_id"].astype("int64"))
    if "episodio_especialidad_id" in filas:
        ids |= set(filas["episodio_especialidad_id"].dropna().astype("int64"))
    e = _leer(conn, Q_ELIMINADOS, (str(cortes.min()), CORTE_ACTUAL, sorted(ids)))
    e = e.loc[e["cod_causal"].map(RC.es_academica).astype(bool)]
    por_id: Dict[int, List[str]] = {}
    for i, per in zip(e["episodio_id"], e["periodo"]):
        por_id.setdefault(int(i), []).append(per)
    obs = []
    for i, esp, corte in zip(filas["episodio_id"], filas.get("episodio_especialidad_id", pd.Series([None] * len(filas))), cortes):
        periodos = por_id.get(int(i), []) + (por_id.get(int(esp), []) if pd.notna(esp) else [])
        obs.append(any(p > corte for p in periodos))
    return np.array(obs, dtype=bool)


VERSION_CACHE = 4


def _hash_frame(d: Optional[pd.DataFrame]) -> str:
    """Content hash of a frame (column names and every value, in order)."""
    import hashlib

    if d is None:
        return "sin_datos"
    h = hashlib.sha256()
    h.update("|".join(map(str, d.columns)).encode())
    h.update(pd.util.hash_pandas_object(d, index=False).to_numpy().tobytes())
    return h.hexdigest()


def _hash_archivo(ruta: Path) -> str:
    import hashlib

    return hashlib.sha256(Path(ruta).read_bytes()).hexdigest() if Path(ruta).exists() else "sin_archivo"


def _prediccion_en_cache(modelo, pob: Mapping[str, Any], entrada: pd.DataFrame, sem: Optional[pd.DataFrame], artefactos: Path) -> np.ndarray:
    """Output of the (already verified) model on the exact rows to score, cached under ``artefactos/proyeccion_cache`` (per-episode
    outputs never leave ``artefactos``, which is gitignored). The key is the content hash of the scored feature frame (benefit columns
    included), of the semester rows the network consumes, of the model file and of the saved-prediction file it was verified against,
    plus ``VERSION_CACHE``: any change of an input is a miss. The caller always runs the reproduction check before this."""
    import hashlib

    k = int(pob["k"])
    if sem is not None:
        sem = sem.loc[sem["episodio_id"].isin(entrada["episodio_id"])].sort_values(["episodio_id", "j"])
    clave = hashlib.sha256("|".join([
        str(VERSION_CACHE), CORTE_ACTUAL, str(sorted(pob.items())), "causas" if pob["tarea"] == "t3" else "", _hash_frame(entrada), _hash_frame(sem),
        _hash_archivo(MC.ruta_modelo(artefactos, pob["tarea"], k, pob["modelo"])),
        _hash_archivo(MC.archivo_predicciones(pob["tarea"], k, pob["modelo"], artefactos))]).encode()).hexdigest()[:24]
    carpeta = Path(artefactos) / "proyeccion_cache"
    ruta = carpeta / f"{pob['tarea']}_k{k}_{pob['modelo']}_{pob['cohorte']}_{clave}.npy"
    if ruta.exists():
        return np.load(ruta)
    if pob["tarea"] == "t3":                            # the three curves F1 (egress), F2 (exit), S (at risk): [3, n, U]
        c = modelo.predecir_causas(entrada, sem)
        salida = np.stack([np.asarray(c[x], dtype="float64") for x in ("F1", "F2", "S")])
    else:
        salida = np.asarray(modelo.predecir(entrada) if pob["tarea"] == "t1" else modelo.predecir(entrada, sem), dtype="float64")
    carpeta.mkdir(parents=True, exist_ok=True)
    tmp = ruta.with_suffix(".tmp.npy")
    np.save(tmp, salida)
    os.replace(tmp, ruta)
    return salida


def _salida_modelo(conn, pob: Mapping[str, Any], artefactos: Path, personas: Optional[Mapping[str, Set[Any]]] = None) -> Dict[str, Any]:
    """Base columns of one population and what its kept model returned. The reproduction check runs EVERY time (also when the
    prediction comes from the cache): if the model does not reproduce its saved test predictions, ``ReproduccionFallida`` aborts."""
    k = int(pob["k"])
    filas, sem = _filas_de_poblacion(conn, pob, personas)
    modelo = MC.cargar_o_ajustar(conn, pob["tarea"], k, pob["modelo"], artefactos)
    entrada = filas
    if pob["tarea"] == "t1" and pob["modelo"] == "cb_ben_pit":
        entrada = MC._t1_pit(conn, MC.snapshot_t1(conn), k, filas=filas)
    cols = [c for c in ("episodio_id", "persona_key", "cod_programa", "periodo_admision", "duracion_nominal", "periodo_corte",
                        "periodo_horizonte") if c in filas]
    base = filas[cols].reset_index(drop=True)
    if "ben_sin_dato" in entrada and pob["modelo"] == "cb_ben_pit":
        base["ben_sin_dato"] = entrada["ben_sin_dato"].to_numpy()
    out: Dict[str, Any] = {"base": base, "salida": _prediccion_en_cache(modelo, pob, entrada, sem, artefactos)}
    if pob["tarea"] == "t5":
        cortes = pd.Series([_corte(a, k) for a in filas["periodo_admision"]])
        out["obs"] = _eliminados_observados(conn, filas, cortes)
    return out


def aplicar_ajuste_binario(p: np.ndarray, a: float) -> np.ndarray:
    """A saved probability after the level shift of the 2024 regulation (``ajuste_reglamento.aplicar_desplazamiento``)."""
    return AR.aplicar_desplazamiento(p, a)


def _a_filas(pob: Mapping[str, Any], s: Mapping[str, Any], ajustes: Optional[Mapping[Tuple[str, int, Optional[str]], float]] = None) -> pd.DataFrame:
    """Rows of one population with the columns of its block (see ``construir_documento``) from the model output. ``ajustes`` (``cargar_ajustes``:
    ``(task, k, cause) -> shift`` of the ADOPTED cells only) shifts the level of this population's cell; the saved predictions never change."""
    k, b = int(pob["k"]), s["base"]
    ajustes = ajustes or {}
    salida = s["salida"]
    if pob["tarea"] in ("t1", "t5") and (pob["tarea"], k, None) in ajustes:
        salida = aplicar_ajuste_binario(salida, ajustes[(pob["tarea"], k, None)])
    if pob["tarea"] == "t1":
        meta = {"corte": b["periodo_corte"].to_numpy(), "horizonte": b["periodo_horizonte"].to_numpy()}
        extra: Dict[str, Any] = {"p": 1.0 - salida,                             # probability of CONTINUING
                                 "sin_hist": b["ben_sin_dato"].to_numpy(dtype="float64") if "ben_sin_dato" in b else np.nan}
    elif pob["tarea"] == "t5":
        cortes = pd.Series([_corte(a, k) for a in b["periodo_admision"]])
        meta = {"corte": cortes.to_numpy(), "horizonte": [R.horizonte_periodo(c, 2) for c in cortes],
                "horizonte_desde": [R.horizonte_periodo(c, 1) for c in cortes]}
        extra = {"p": salida, "obs": s["obs"]}
    else:
        causas = {"F1": salida[0], "F2": salida[1], "S": salida[2]}
        a_egreso, a_salida = ajustes.get(("t3", k, "egreso")), ajustes.get(("t3", k, "salida"))
        if a_egreso is not None or a_salida is not None:                        # a cause that was not adopted keeps a = 0
            causas = PT.aplicar_ajuste(causas, a_egreso or 0.0, a_salida or 0.0)
        anual = PT.por_anio(causas, list(b["periodo_admision"]), k, CORTE_ACTUAL, ANIOS)
        columnas = {f"{m}_{a}": v for a, por in anual.items() for m, v in por.items()}
        adm = list(b["periodo_admision"])
        columnas["u0"] = PT.semestres_al_cierre(adm, k, CORTE_ACTUAL)               # semesters from the cut to the close (the conditioning point)
        columnas.update({f"u_{a}": np.array([(R.slot_de_periodo(f"{a}20", x) or 0) - k for x in adm], dtype="int64") for a in ANIOS})
        cortes = [_corte(a, k) for a in b["periodo_admision"]]
        if pob["bloque"] == "continuidad":              # still at risk at the start of 2027: not graduated and not left by the end of 202620
            meta = {"corte": cortes, "horizonte": f"{ANIOS[0]}20"}
            extra = {"p": anual[ANIOS[0]]["siguen"], "sin_hist": np.nan, **columnas}
        else:
            meta, extra = {"corte": cortes, "horizonte": "nominal_mas_2"}, {}
            for h, mas in zip(HITOS_EGRESO, (0, 2)):
                p, per, trunc = hito_egreso(causas["F1"], b["periodo_admision"], b["duracion_nominal"].to_numpy(), k, mas, causas)
                extra[f"p_{h}"], extra[f"per_{h}"] = p, per
                extra[f"u_{h}"] = b["duracion_nominal"].to_numpy(dtype="float64") + mas - k
                extra["trunc"] = trunc | extra.get("trunc", False)
            extra.update(columnas)
    return pd.DataFrame({"episodio_id": b["episodio_id"].astype("int64").to_numpy(), "persona_key": b["persona_key"].to_numpy(),
                         "cod_programa": b["cod_programa"].to_numpy(), "cohorte": int(pob["cohorte"]), "k": k,
                         "modelo": pob["modelo"], "tarea": pob["tarea"], **meta, **extra})


def _puntuar(conn, pob: Mapping[str, Any], artefactos: Path, personas: Optional[Mapping[str, Set[Any]]] = None,
             ajustes: Optional[Mapping[Tuple[str, int, Optional[str]], float]] = None) -> pd.DataFrame:
    return _a_filas(pob, _salida_modelo(conn, pob, artefactos, personas), ajustes)


Q_HUELLA_UNIDADES = """
SELECT
 (SELECT coalesce(sum(hashtextextended(concat_ws('|', intento_id, episodio_id, periodo, codigo_asignatura, oportunidad,
          es_intento_evaluado, aprobado_curricular), 0)::numeric), 0)
  FROM neural_core.intento_asignatura WHERE episodio_id IS NOT NULL AND periodo <= %(c)s),
 (SELECT coalesce(sum(hashtextextended(concat_ws('|', persona_key, episodio_id, periodo, orden_canonico, cod_estado,
          es_correccion_sistema), 0)::numeric), 0)
  FROM neural_core.evento_estado WHERE periodo <= %(c)s),
 (SELECT coalesce(sum(hashtextextended(concat_ws('|', e.episodio_id, e.persona_key, e.cod_programa, e.periodo_admision,
          e.cod_admision, e.catalogo_inicial, p.id_nivel), 0)::numeric), 0)
  FROM neural_core.episodio_programa e LEFT JOIN neural_core.programa p ON p.cod_programa = e.cod_programa
  WHERE e.periodo_admision <= %(c)s),
 (SELECT coalesce(sum(hashtextextended(concat_ws('|', persona_key, episodio_id, fecha_titulacion), 0)::numeric), 0)
  FROM neural_core.titulacion)
"""


def _cuentas_actuales(conn, artefactos: Path) -> Tuple[pd.DataFrame, pd.DataFrame, Dict[str, Set[Any]]]:
    """``(actuales, cuentas, personas_por_corte)`` of the current students, cached under ``artefactos/proyeccion_cache``. The key is a content hash of
    the source rows (attempts, states, episodes with their level, degrees; order-independent sums of row hashes) up to the close
    and ``VERSION_CACHE``. ``cuentas`` is the output of ``contar_umbral``; the faculty is attached afterwards."""
    import hashlib

    with conn.cursor() as cur:
        cur.execute(Q_HUELLA_UNIDADES, {"c": CORTE_ACTUAL})
        huella = "|".join(str(x) for x in cur.fetchone())
    clave = hashlib.sha256(f"{VERSION_CACHE}|{CORTE_ACTUAL}|{huella}".encode()).hexdigest()[:24]
    ruta = Path(artefactos) / "proyeccion_cache" / f"actuales_{clave}.pkl"
    if ruta.exists():
        return pd.read_pickle(ruta)
    actuales, intentos, por_corte = _cargar_unidades(conn)
    res = (actuales, contar_umbral(intentos, actuales), por_corte)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    tmp = ruta.with_suffix(".tmp")
    pd.to_pickle(res, tmp)
    os.replace(tmp, ruta)
    return res


Q_DURACIONES = "SELECT episodio_id, cod_programa, duracion_nominal AS duracion_nominal_sem FROM neural_mart.snapshot_t3 WHERE k = 0"
Q_INGRESOS = "SELECT episodio_id, periodo_admision FROM neural_core.episodio_programa WHERE periodo_admision <= %s"


def duracion_modal(snap: pd.DataFrame) -> pd.Series:
    """Most frequent nominal duration of every program in the T3 snapshot (the smaller one on a tie, as ``vista_egreso.bloque_tiempo``)."""
    s = snap.dropna(subset=["duracion_nominal_sem"])
    return s.groupby(s["cod_programa"].astype(str))["duracion_nominal_sem"].agg(lambda x: x.mode().min())


def completar_duracion(d: pd.DataFrame, moda: pd.Series) -> pd.DataFrame:
    """A unit without a duration of its own (the T3 snapshot starts at the 2015 cohort, so an older student has no row) takes the most frequent one of
    its program; a program with none keeps ``NaN`` (not evaluable)."""
    out = d.copy()
    out["duracion_nominal_sem"] = out["duracion_nominal_sem"].fillna(out["cod_programa"].astype(str).map(moda))
    return out


def _ingresos_con_duracion(conn, actuales: pd.DataFrame) -> pd.DataFrame:
    """``episodio_id``, ``cod_programa``, ``periodo_admision`` and ``duracion_nominal_sem`` (semesters; the one of the T3 trajectory, else the most frequent of
    the program) of the current students. Read-only; nothing of it is published."""
    snap = _leer(conn, Q_DURACIONES)
    snap["episodio_id"] = snap["episodio_id"].astype("int64")
    ing = _leer(conn, Q_INGRESOS, (CORTE_ACTUAL,))
    ing["episodio_id"] = ing["episodio_id"].astype("int64")
    d = actuales[["episodio_id", "cod_programa"]].astype({"episodio_id": "int64"}).merge(ing.drop_duplicates("episodio_id"), on="episodio_id", how="left")
    d = d.merge(snap.drop_duplicates("episodio_id")[["episodio_id", "duracion_nominal_sem"]], on="episodio_id", how="left")
    return completar_duracion(d, duracion_modal(snap))


def construir(conn, artefactos: Path) -> Dict[str, Any]:
    """Current students first, then every population (selected by cohort, ``k`` and cut among them) scored by its kept model
    (aborting if one does not reproduce); writes the document only when all of it was built."""
    artefactos = Path(artefactos)
    programas = FA.cargar_programas(conn)
    actuales, cuentas, personas = _cuentas_actuales(conn, artefactos)
    actuales = poner_facultad(actuales.drop(columns="facultad", errors="ignore"), programas)
    cuentas = cuentas.drop(columns=["facultad", "cod_programa"], errors="ignore").merge(
        actuales[["episodio_id", "facultad", "cod_programa"]], on="episodio_id", how="left")
    ajuste_doc = _leer_ajuste(artefactos / ARCHIVO_AJUSTE)
    ajustes = cargar_ajustes(artefactos / ARCHIVO_AJUSTE)
    por_bloque: Dict[str, List[pd.DataFrame]] = {b: [] for b in ("continuidad", "eliminacion", "egreso")}
    previa = None
    salidas: Dict[Tuple[str, int, str, int], Dict[str, Any]] = {}
    for pob in sorted(POBLACIONES, key=lambda p: ("t1", "t3", "t5").index(p["tarea"])):
        if previa is not None and pob["tarea"] != previa:
            MC.limpiar_cache()                                  # one task's snapshot at a time
        previa = pob["tarea"]
        clave = (pob["tarea"], int(pob["k"]), pob["modelo"], int(pob["cohorte"]))
        if clave not in salidas:                                # a T3 population feeds two blocks (continuity and egress): scored once
            salidas[clave] = _salida_modelo(conn, pob, artefactos, personas)
        por_bloque[pob["bloque"]].append(poner_facultad(_a_filas(pob, salidas[clave], ajustes), programas))
    poblaciones = {b: pd.concat(v, ignore_index=True) for b, v in por_bloque.items()}
    escalas = EH.cargar_historia(conn, artefactos)              # the kept models are verified again here; nothing is retrained
    doc = construir_documento(actuales, None, poblaciones, cuentas, programas, marcar_dispersion(_ingresos_con_duracion(conn, actuales)),
                              escalas, descripcion_ajuste(ajuste_doc))
    destino = artefactos / "vista_proyeccion.json"
    tmp = destino.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(sin_nan(doc), ensure_ascii=False, allow_nan=False, indent=1, default=int), encoding="utf-8")
    os.replace(tmp, destino)                                    # nothing is written unless the whole document was built
    return doc


# ------------------------------------------------------------------------------------------------------ command line
def resumen(doc: Mapping[str, Any]) -> str:
    """The "Toda la UCN" headline of every block (the first figures a reader meets)."""
    def uno(bloque: str):
        return (doc.get(bloque) or {}).get(UCN)

    def rng(b):
        return f"{b['esperados']:.0f} ({b['lo']:.0f} a {b['hi']:.0f})" if b["lo"] is not None else f"{b['esperados']:.0f} (sin rango validado)"

    lineas = [f"corte {doc['corte']}; sin_proyeccion n={doc['sin_proyeccion']['n']}"]
    b = uno("continuidad")
    lineas.append("continuidad: " + (f"n={b['n']}, seguirían {rng(b)}; por cohorte: "
                                     + "; ".join(f"{c['cohorte']} k={c['k']} {c['modelo']} n={c['n']} corte {c['corte']} horizonte {c['horizonte']}"
                                                 for c in b["por_cohorte"]) if b else "sin datos"))
    b = uno("eliminacion")
    lineas.append("eliminacion: " + (f"n={b['n']}, esperados {rng(b)}, observados_hasta_hoy={b['observados_hasta_hoy']} ({b['periodo_observado']}); por cohorte: "
                                     + "; ".join(f"{c['cohorte']} k={c['k']} n={c['n']} {c['esperados']}" for c in b["por_cohorte"]) if b else "sin datos"))
    b = uno("egreso")
    lineas.append("egreso: " + (f"n={b['n']}; " + "; ".join(f"{h} {rng(b[h])} {b[h]['desde']}-{b[h]['hasta']}" for h in HITOS_EGRESO if b[h]) if b else "sin datos"))
    h = (b or {}).get("horizonte_2027")
    if h:
        lineas.append(f"horizonte {h['periodo']} (n={h['n']}): egresados {rng(h['egresados'])}, salidas {rng(h['salidas'])}, siguen {rng(h['siguen'])}")
        for e in b["perspectiva"]:
            lineas.append(f"  cohorte {e['cohorte']} n={e['n']} k={e['k']} hasta {e['ultimo_anio']}: " + "; ".join(
                f"{a['anio']} egr {a['egresados']['esperados']:.0f} sal {a['salidas']['esperados']:.0f} sig {a['siguen']['esperados']:.0f}" for a in e["anios"][:3]))
    b = uno("umbral")
    lineas.append("umbral: " + (f"n={b['n']}, en_umbral={b['en_umbral']}, a_1={b['a_1']}, a_2={b['a_2']}, lejos={b['lejos']}"
                                + (f", dispersion={b['dispersion']} (sin duracion {b['dispersion_sin_duracion']})" if "dispersion" in b else "")
                                if b else "sin datos"))
    return "\n".join(lineas)


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--artefactos", type=Path, default=RAIZ / "artefactos")
    args = parser.parse_args(argv)
    try:
        from pipelines.common.db import dev_connection

        with dev_connection() as conn:
            doc = construir(conn, args.artefactos)
        print(resumen(doc))
    except Exception as exc:  # no secrets in these messages
        print(f"ERROR: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
