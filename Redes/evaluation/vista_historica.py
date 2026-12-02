"""Aggregates of the executive view "Lo que pasó" (what already happened) from the saved test predictions. No model is retrained.

``python -m evaluation.vista_historica`` writes ``artefactos/vista_historica.json`` (gitignored, AGGREGATES ONLY: no row, key or
name of a person). The exporter ``tools/exportar_resumen_modelos.py`` loads it into ``neural_mart.vista_historica`` (migration 029).
Fourteen blocks, each for "Toda la UCN" and for every faculty (by name). The first four:

* ``trayectoria``  the funnel of a generation at a fixed horizon of ``HORIZONTE_SEM`` = 14 semesters (7 years): the episodes of the
  cohorts whose EVERY episode has 14 closed semesters of follow-up (T3 snapshot, k = 0) are classified, in this order, as
  ``egresado``, ``matriculado`` (still enrolled), ``cambio_programa`` (a transfer of ``neural_mart.programa_traslados``, the same
  definition as the "Traslados" tab), ``dejo_ucn``, ``eliminado`` (the last state is ``E`` with an ACADEMIC cause, D125; a last ``E`` closed for an administrative reason is
  ``dejo_ucn``) or ``sin_informacion``; the parts add up to
  ``n``. Descriptive: no model.
* ``semestres``  semester of permanence (1-14) in which those same episodes leave: change of program, leave the UCN or eliminated.
  Descriptive: no model.
* ``siguieron``  T1 at k = 1 on the test cohorts with the kept model (``cb_acad``): who continued one year later, how many the
  model expected (``n - sum(p)``) and the same by faculty.
* ``eliminados`` undergraduate eliminations per calendar year and PERSON (``por_anio``: a person eliminated twice in a year counts
  once, in the last one; with their causes, the Banner enrollment of the year as denominator and, under "Toda la UCN", the
  reconciliation with SIES; ``totales`` repeats the same counts), up to 202520 (the last full year) plus 2026 with its 1st semester only
  (``parcial``, ``periodos_cerrados``: counts, never a rate), plus the
  model check, T5 at k = 2: elimination in the two semesters after the 2nd one, by year (cohort + 1 = year of the first
  semester of the window). Observed in every year with data, expected (kept model ``lr_umb``, D126) only in the test years. Plus the
  causal of every elimination of undergraduate episodes since 2016, grouped as in P117.
* ``alcance``    T1 at k = 1 on test: capture curve (share of the students who did not continue that a given share of
  supported students, ordered by predicted risk, would have reached) and the figure for the 10 % of highest risk.

Eight more blocks (modules ``vista_permanencia``, ``vista_ramos``, ``vista_egreso``; same publication rule):

* ``perfil_ingreso``, ``primer_semestre``  who continued by entry profile (route, school type, admission score quintile) and by the
  failures of the first semester (T1 k = 1, associations, not causes).
* ``ramos_reprobados``, ``ramos_esperado``, ``cuellos_botella``, ``semestre_malla``  most failed courses of the last five complete
  years (202110-202520), courses and departments failing more than the kept T2 model expected (test and posterior windows),
  courses that hold back the most students through the prerequisite graph, and failure by curriculum semester. Aggregated
  attempts only: no section, NRC or teacher is ever read.
* ``causales_programa``, ``tiempo_egreso``  elimination causes by program (faculty under "Toda la UCN") and time to graduate.

* ``senales``, ``esperar_semestre``  "Cómo decide el modelo" (module ``vista_modelo``, "Toda la UCN" only): the five families of inputs
  that weigh the most in each kept model (permutation importance) and how many of every 10 who leave are reached one cut earlier
  versus one cut later. Associations of the model, not causes.

Program filter (plan 2026-11-18, Task 8): every block above is also computed for every program, keyed by its program code (the mart
row key is a free text, so no migration is needed); ``programas`` lists ``{codigo, nombre, facultad}`` and ``filtros`` keeps "Toda la
UCN" and the faculties only. The two blocks that describe the MODEL, not a population (``senales``, ``esperar_semestre``), keep
their "Toda la UCN" values and carry ``aplica_a_poblacion: false``. Every block carries ``modelo`` (see
``evaluation.vista_modelo_visible``): ``None`` for what was only observed, the model object for what a kept model produced.

Publication rule: every count and rate is published for any group size (the user's decision of 18-11-2026 lifts the under-10 rule
for aggregates in this module); a block is left out only when its group is empty, and a rate over an empty group is ``None``.
Every row that carries a percentage also carries its ``n``. No row, key or name of a person is ever written.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional

import numpy as np
import pandas as pd

from evaluation import facultades as FA
from evaluation import vista_modelo_visible as MVIS
from evaluation.grupos_facultad import alinear, poner_facultad, sin_nan
from pipelines.snapshots import rules_causal as RC

RAIZ = Path(__file__).resolve().parents[1]
UCN = "Toda la UCN"
HORIZONTE_SEM = 14                    # 7 years from entry: the same horizon for every program (decision 1 of the design)
CLASES = ("egresado", "matriculado", "cambio_programa", "dejo_ucn", "eliminado", "sin_informacion")
SALIDAS = ("cambio_programa", "dejo_ucn", "eliminado")
MODELO_T1, MODELO_T5 = "cb_acad", "lr_umb"          # T5 kept model after D126 (academic target + rule-proximity group): logistic regression, D114
MODELO_T2 = "cb_c_nuevas_ramos_basicos_tipo_ramo"
ANIO_REGLAMENTO = 2025                # new academic regulation from 202520 (P117 / P118)
PERIODO_TOTALES_HASTA = "202520"       # last closed period of the LAST FULL year (2025): headline year, whole-period totals, next-year checks
CORTE_SEGUIMIENTO = "202610"           # last closed period of the T3 follow-up (cohort 2026 has its first semester); 202620 is in progress
PERIODO_ANUAL_HASTA = CORTE_SEGUIMIENTO  # last period read by the yearly blocks: they end in 2026 with its 1st semester only (a partial year)
ANIO_COMPLETO_HASTA = int(PERIODO_TOTALES_HASTA[:4])
ANIO_PARCIAL = int(PERIODO_ANUAL_HASTA[:4])
ETIQUETA_ANIO_PARCIAL = "solo 1.er semestre"
PERIODO_CAUSAL_DESDE = "201610"       # the causal text is informed in 97.9 % or more of the eliminations from 2016
PASOS_CURVA = 20                      # capture curve: one point every 5 % of supported students
FRACCION_APOYO = 0.10
CLASES_T5 = ("continua", "egreso", "transicion", "eliminacion", "otra_salida")

# Grouping of ``neural_core.evento_estado.cod_causal``: ONE definition for the whole module (``pipelines.snapshots.rules_causal``, read
# from the causal text of ``ban_estados_academicos``: 0x = Art. 50, 2x = Art. 52, 5x = Art. 46 from 202520, 84 / 5Z = "Egres.Elim.").
GRUPOS_CAUSAL = {g: (etiqueta, tuple(sorted(c for c, gg in RC.TABLA_CAUSAL.items() if gg == g))) for g, etiqueta in RC.GRUPOS_CAUSAL.items()}
# The yearly elimination series counts ACADEMIC eliminations only: a person is counted once, in the year of the FIRST academic elimination of
# their whole history. Administrative closures (no inscribe asignaturas, egresado sin titularse) are published apart, never as a rate, and
# ``otras`` is neither (its own line outside the academic rate).
GRUPOS_ACADEMICOS = RC.GRUPOS_ACADEMICOS            # cuarta, tercera, segunda, avance and varias (combined academic causes)
GRUPOS_ADMINISTRATIVOS = RC.GRUPOS_ADMINISTRATIVOS
SEMESTRES_REGULARES = ("10", "20")                  # the enrollment of a year is the one of its regular semesters
grupo_causal = RC.grupo_causal                       # a missing or unknown code is ``otras``; ``00`` ("Apto") is ``RC.APTO``, not an elimination


def periodos_cerrados_anio(anio: int) -> List[str]:
    """Regular periods of ``anio`` read by the yearly blocks (closed up to ``PERIODO_ANUAL_HASTA``): both semesters of a full year, only
    ``YYYY10`` of the partial one. Never a period after the cut."""
    return [f"{anio}{sem}" for sem in SEMESTRES_REGULARES if f"{anio}{sem}" <= PERIODO_ANUAL_HASTA]


def anio_parcial(anio: int) -> bool:
    """True when ``anio`` is after the last full year (only part of its regular semesters is closed): it is never a year-over-year base, a rate or a trend point."""
    return int(anio) > ANIO_COMPLETO_HASTA


def sin_apto(causas: pd.DataFrame) -> pd.DataFrame:
    """The ``E`` states without the code ``00`` ("Apto"), which is not an elimination."""
    return causas.loc[causas["cod_causal"].map(grupo_causal) != RC.APTO]


# ----------------------------------------------------------------------------------------------------- helpers
def _pct(a: float, b: float) -> Optional[float]:
    """Share ``a / b``; ``None`` when the group is empty (``b == 0``)."""
    return None if not b else float(a) / float(b)


# ------------------------------------------------------------------------------- block 1: trajectory and semesters
def _col_bool(d: pd.DataFrame, nombre: str) -> pd.Series:
    return d[nombre].fillna(False).astype(bool) if nombre in d else pd.Series(False, index=d.index)


def clasificar(t3: pd.DataFrame, horizonte: int = HORIZONTE_SEM) -> pd.Series:
    """Class (``CLASES``) of every episode at the horizon, applying these rules in order: (1) egress (``causa == 1``) within
    ``HORIZONTE_SEM``: ``egresado``; (2) definitive exit (``causa == 2``) within it: ``cambio_programa`` if there is a transfer, else
    ``eliminado`` if the last state is ``E`` with an academic cause (``eliminado`` column, see ``con_eliminado_academico``), else ``dejo_ucn``
    (a transfer goes first: whoever is still in the UCN did not leave it; an exit closed by an administrative ``E`` is a departure);
    (3) an event after the horizon, or censored at or after it: ``matriculado``; (4) anything else: ``sin_informacion``.
    ``t3``: ``tiempo``, ``causa`` and, when present, ``cambio_programa`` and ``eliminado``. ``horizonte`` replaces ``HORIZONTE_SEM``
    to ask the same question at an earlier point in time (``habitual_a_la_fecha``)."""
    tiempo = t3["tiempo"].astype("float64")
    causa = t3["causa"].astype("float64")
    dentro = tiempo <= horizonte
    salida = (causa == 2) & dentro
    cambio, elim = _col_bool(t3, "cambio_programa"), _col_bool(t3, "eliminado")
    clase = pd.Series("sin_informacion", index=t3.index, dtype=object)
    clase[(tiempo > horizonte) | ((causa == 0) & (tiempo >= horizonte))] = "matriculado"
    clase[salida & ~cambio] = "dejo_ucn"
    clase[salida & ~cambio & elim] = "eliminado"
    clase[salida & cambio] = "cambio_programa"
    clase[(causa == 1) & dentro] = "egresado"
    return clase


def con_eliminado_academico(t3: pd.DataFrame) -> pd.DataFrame:
    """Sets ``eliminado`` of the episodes of ``Q_T3``: the last state is ``E`` AND its cause is ACADEMIC (``rules_causal``). A last ``E``
    with an administrative cause (no inscribe asignaturas, egresado sin titularse) or an ``otras`` / missing cause is not an elimination:
    ``clasificar`` then reads that exit as ``dejo_ucn`` (an egress, ``causa == 1``, stays ``egresado``). Without the cause column the
    frame is returned as it came (``eliminado`` already meaning academic)."""
    if "ultimo_e" not in t3:
        return t3.assign(eliminado=t3["eliminado"].astype(bool)) if "eliminado" in t3 else t3
    academica = t3["ultimo_causal"].map(RC.es_academica).astype(bool) if "ultimo_causal" in t3 else False
    return t3.assign(eliminado=t3["ultimo_e"].astype(bool) & academica)


def cohortes_elegibles(t3: pd.DataFrame) -> List[int]:
    """Cohort years whose EVERY episode has at least ``HORIZONTE_SEM`` closed semesters of follow-up, so ``n`` is the whole entry of
    the cohort (no episode-by-episode filter)."""
    if t3.empty:
        return []
    minimo = t3.groupby("cohorte_anio")["seguimiento_max"].min()
    return [int(c) for c in minimo.index[minimo >= HORIZONTE_SEM]]


def con_clase(d: pd.DataFrame) -> pd.DataFrame:
    return d if "clase" in d else d.assign(clase=clasificar(d))


def bloque_trayectoria(d: pd.DataFrame) -> Optional[Dict[str, Any]]:
    """``{horizonte_sem, cohortes: [min, max], n, embudo, primer_anio}``; ``None`` when nobody is left. The six parts of ``embudo`` add
    up to ``n``; ``primer_anio`` counts the exits of the first two semesters (inside the ``embudo`` exits). The funnel is nested so a
    later stage can add ``por_cohorte`` without changing this shape."""
    n = int(len(d))
    if n == 0:
        return None
    d = con_clase(d)
    c = d["clase"].value_counts()
    cuenta = {k: int(c.get(k, 0)) for k in CLASES}
    pri = d.loc[d["clase"].isin(SALIDAS) & (d["tiempo"] <= 2), "clase"].value_counts()
    uno = {k: int(pri.get(k, 0)) for k in SALIDAS}
    primer = {"dejaron": sum(uno.values()), "cambio_programa": uno["cambio_programa"], "dejaron_ucn": uno["dejo_ucn"],
              "eliminados": uno["eliminado"]}
    if "matriculado_siguiente" in d:
        # same rule as the retention line: whoever is not enrolled the year after entry. ``dejaron`` is that complement; the three
        # exits are the definitive exits that T3 registered by semester 2 (a subset: T3 does not see who just stops enrolling).
        no = ~d["matriculado_siguiente"].fillna(False).astype(bool)
        con = no & (d["causa"] == 2) & (d["tiempo"] <= 2)
        primer = {**primer, "dejaron": int(no.sum()), "no_siguieron": int(no.sum()), "con_salida_registrada": int(con.sum()),
                  "sin_salida_registrada": int(no.sum() - con.sum())}
    return {"horizonte_sem": HORIZONTE_SEM, "cohortes": [int(d["cohorte_anio"].min()), int(d["cohorte_anio"].max())], "n": n,
            "embudo": {"egresados": cuenta["egresado"], "matriculados": cuenta["matriculado"], "cambio_programa": cuenta["cambio_programa"],
                       "dejaron_ucn": cuenta["dejo_ucn"], "eliminados": cuenta["eliminado"], "sin_informacion": cuenta["sin_informacion"]},
            "primer_anio": primer}


RESULTADO_CERRADA = ("egresados", "matriculados", "cambio_programa", "dejaron_ucn", "eliminados", "sin_informacion")
RESULTADO_EN_CURSO = ("egresados", "cambio_programa", "dejaron_ucn", "eliminados",
                      "matriculado_en_plazo", "matriculado_sobre_plazo", "sin_matricula_actual")
_CLASE_A_RESULTADO = {"egresado": "egresados", "matriculado": "matriculados", "cambio_programa": "cambio_programa",
                      "dejo_ucn": "dejaron_ucn", "eliminado": "eliminados", "sin_informacion": "sin_informacion"}
MIN_SEM_SEGUNDO_ANIO = 2              # semesters a cohort needs to have its second year observed
N_POCOS_CASOS = 10


def con_estado_plazo(t3: pd.DataFrame, corte: str = CORTE_SEGUIMIENTO) -> pd.DataFrame:
    """Adds ``sobre_plazo`` to ``t3``: the episode has lived MORE than its nominal duration plus ``PLAZO_TITULACION_SEM`` (2) regular semesters
    since entry at ``corte`` (the N+1 rule). The semesters are counted as the dispersion indicator counts them
    (``vista_proyeccion.marcar_dispersion``: the admission semester is the 1st and a semester without enrolment still counts as elapsed);
    an episode without a nominal duration takes the most frequent one of its program, computed over the WHOLE frame so every filter agrees,
    and one that still has none (or a period that is not ``YYYYSS``) is not evaluable: never ``sobre_plazo``. Frames without
    ``periodo_admision`` are returned as they came."""
    if "periodo_admision" not in t3:
        return t3
    from evaluation import vista_oficial as VO
    from evaluation import vista_proyeccion as VP

    adm = t3[["episodio_id", "periodo_admision"]].reset_index(drop=True) if "episodio_id" in t3 else         pd.DataFrame({"episodio_id": range(len(t3)), "periodo_admision": t3["periodo_admision"].to_numpy()})
    dur = pd.to_numeric(t3["duracion_nominal_sem"], errors="coerce") if "duracion_nominal_sem" in t3 else pd.Series(np.nan, index=t3.index)
    if "cod_programa" in t3 and dur.notna().any():
        base = pd.DataFrame({"cod_programa": t3["cod_programa"].astype(str).to_numpy(), "duracion_nominal_sem": dur.to_numpy()})
        dur = pd.Series(VP.completar_duracion(base, VP.duracion_modal(base))["duracion_nominal_sem"].to_numpy(), index=t3.index)
    adm["duracion_nominal_sem"] = dur.to_numpy()
    marca = VP.marcar_dispersion(adm, corte, margen=VO.PLAZO_TITULACION_SEM)
    return t3.assign(sobre_plazo=marca["dispersion"].to_numpy())


def clasificar_en_curso(t3: pd.DataFrame) -> pd.Series:
    """Class of every episode of a cohort that is still being followed: same egress / exit / change / elimination rules as
    ``clasificar`` but without the horizon limit (everything observed so far). Any other episode is still pending and is split by its
    state at the cut (a censored episode is NOT "enrolled": the data simply stop): ``matriculado_en_plazo`` (enrolled in ``CORTE_SEGUIMIENTO``,
    within nominal duration + ``PLAZO_TITULACION_SEM`` regular semesters since entry), ``matriculado_sobre_plazo`` (enrolled, beyond that)
    and ``sin_matricula_actual`` (not enrolled: an interruption or an absence not yet counted as an exit). The three add up to what the
    old ``sin_cierre`` held. ``matriculado_actual`` (Banner enrolment state, never "Matrícula en trámite", in the cut period) is required
    when some episode is pending; ``sobre_plazo`` comes from ``con_estado_plazo`` (missing means within)."""
    causa = t3["causa"].astype("float64")
    cambio, elim = _col_bool(t3, "cambio_programa"), _col_bool(t3, "eliminado")
    salida = causa == 2
    pendiente = ~causa.isin([1.0, 2.0])
    if pendiente.any() and "matriculado_actual" not in t3:
        raise ValueError("clasificar_en_curso needs the column matriculado_actual to split the pending episodes")
    matriculado, sobre = _col_bool(t3, "matriculado_actual"), _col_bool(t3, "sobre_plazo")
    clase = pd.Series("sin_matricula_actual", index=t3.index, dtype=object)
    clase[pendiente & matriculado] = "matriculado_en_plazo"
    clase[pendiente & matriculado & sobre] = "matriculado_sobre_plazo"
    clase[salida] = "dejo_ucn"
    clase[salida & elim] = "eliminado"
    clase[salida & cambio] = "cambio_programa"
    clase[causa == 1] = "egresado"
    return clase


PERIODOS_SIN_REPROBACION = ("201920", "202010")   # P58: failures were not recorded in these periods (same rule as the T2 benchmark)
SEMESTRES_PRIMER_ANIO = 2                         # regular semesters (suffix 10 / 20) that make the first year


def ventana_primer_anio(periodo_admision: Any) -> List[str]:
    """The first ``SEMESTRES_PRIMER_ANIO`` regular periods (suffix 10 / 20) from ``periodo_admision`` on: a YYYY10 admission gives
    ``[YYYY10, YYYY20]``, a YYYY20 admission ``[YYYY20, (YYYY+1)10]``; any other suffix (summer / winter) starts at the next regular period.
    ``[]`` when the period is not ``YYYYSS``."""
    p = str(periodo_admision)
    if len(p) != 6 or not p.isdigit() or p[4:] not in ("10", "15", "20", "25"):
        return []
    sem = 2 * int(p[:4]) + (0 if int(p[4:]) <= 10 else 1)                          # index of the first regular semester (10 even, 20 odd)
    return [f"{i // 2}{'10' if i % 2 == 0 else '20'}" for i in range(sem, sem + SEMESTRES_PRIMER_ANIO)]


def _semestres_contados(g: pd.DataFrame, corte: str, solo_primero: bool = False):
    """``({episodio_id: [periodos]}, pandemia)``: the first-year regular semesters of each episode up to ``corte`` minus
    ``PERIODOS_SIN_REPROBACION``; ``pandemia`` is True when some episode lost a semester of its window to that exclusion.
    ``solo_primero`` keeps only the FIRST semester of the window (nothing when that one is a P58 period or not closed yet): the
    like-for-like base of a cohort whose first year is still incomplete."""
    contados, pandemia = {}, False
    for eid, adm in zip(g["episodio_id"], g["periodo_admision"]):
        ventana = ventana_primer_anio(adm)
        validos = [p for p in (ventana[:1] if solo_primero else ventana) if p <= corte]
        cuenta = [p for p in validos if p not in PERIODOS_SIN_REPROBACION]
        pandemia = pandemia or len(cuenta) < len(validos)
        contados[eid] = cuenta
    return contados, pandemia


def _ventanas_contadas(contados: Mapping[Any, List[str]]) -> pd.DataFrame:
    return pd.DataFrame([(e, p) for e, ps in contados.items() for p in ps], columns=["episodio_id", "periodo"])


FAMILIAS_BASICAS = ("mat", "fis", "qui")                                          # same keys as ``features_ramos_basicos.NOMBRES``


def _ramos_basicos_primer_anio(g: pd.DataFrame, familias: Optional[pd.DataFrame], corte: str, solo_primero: bool = False) -> Optional[Dict[str, Any]]:
    """``{mat, fis, qui}`` each ``{reprobados, evaluados}`` (``None`` with no evaluated attempt of the family) over the SAME window as
    ``_reprobacion_primer_anio`` (first two regular semesters up to ``corte``, P58 periods dropped; per course enrolment, not per student),
    from ``familias`` (``episodio_id``, ``periodo``, ``fam``, ``intentos``, ``reprobados``). ``None`` when the inputs are missing or no
    semester of the cohort can be counted yet. A family count is a subset of the overall first-year count. ``solo_primero`` restricts it
    to the first semester of the window (see ``_semestres_contados``)."""
    if familias is None or not {"episodio_id", "periodo_admision"} <= set(g.columns):
        return None
    contados, _ = _semestres_contados(g, corte, solo_primero)
    if not any(contados.values()):
        return None
    a = familias.merge(_ventanas_contadas(contados), on=["episodio_id", "periodo"], how="inner")
    out: Dict[str, Any] = {}
    for f in FAMILIAS_BASICAS:
        x = a.loc[a["fam"] == f]
        evaluados = int(x["intentos"].sum())
        out[f] = {"reprobados": int(x["reprobados"].sum()), "evaluados": evaluados} if evaluados > 0 else None
    return out


GRUPOS_TIPO = ("profesional", "basicas", "general", "otras")                     # same keys as ``features_tipo_ramo.GRUPOS``
MIN_EVALUADOS_DEPTO = 10                  # a department with fewer evaluated attempts in a group is folded into "Otros departamentos"
OTROS_DEPARTAMENTOS = "Otros departamentos"


def _departamentos_primer_anio(a: pd.DataFrame, nombres: Mapping[str, str]) -> List[Dict[str, Any]]:
    """``{grupo, cod_depto, nombre, reprobados, evaluados}`` per (group, department) of the windowed attempts ``a`` (``grupo``,
    ``cod_depto``, ``intentos``, ``reprobados``): groups in ``GRUPOS_TIPO`` order, departments by evaluated attempts (descending, ties by
    code); the departments under ``MIN_EVALUADOS_DEPTO`` evaluated attempts add up to ONE ``Otros departamentos`` line (``cod_depto``
    ``None``) that closes the group. The lines of a group add up to the group total."""
    filas: List[Dict[str, Any]] = []
    sumas = a.assign(cod_depto=a["cod_depto"].fillna("?").astype(str)).groupby(["grupo", "cod_depto"], as_index=False)[["intentos", "reprobados"]].sum()
    for gr in GRUPOS_TIPO:
        x = sumas.loc[(sumas["grupo"] == gr) & (sumas["intentos"] > 0)].sort_values(["intentos", "cod_depto"], ascending=[False, True], kind="stable")
        grandes, chicas = x.loc[x["intentos"] >= MIN_EVALUADOS_DEPTO], x.loc[x["intentos"] < MIN_EVALUADOS_DEPTO]
        for cod, ev, rep in zip(grandes["cod_depto"], grandes["intentos"], grandes["reprobados"]):
            filas.append({"grupo": gr, "cod_depto": cod, "nombre": nombres.get(cod, cod), "reprobados": int(rep), "evaluados": int(ev)})
        if len(chicas):
            filas.append({"grupo": gr, "cod_depto": None, "nombre": OTROS_DEPARTAMENTOS, "reprobados": int(chicas["reprobados"].sum()),
                          "evaluados": int(chicas["intentos"].sum())})
    return filas


def _ramos_por_tipo_primer_anio(g: pd.DataFrame, tipos: Optional[pd.DataFrame], corte: str,
                                nombres: Optional[Mapping[str, str]], solo_primero: bool = False) -> Optional[Dict[str, Any]]:
    """``{profesional, basicas, general, otras, departamentos}`` over the SAME first-year window as ``_reprobacion_primer_anio`` (first
    two regular semesters up to ``corte``, P58 periods dropped; per course enrolment, not per student) from ``tipos`` (``episodio_id``,
    ``periodo``, ``grupo``, ``cod_depto``, ``intentos``, ``reprobados``). Each group is ``{reprobados, evaluados}`` or ``None`` without an
    evaluated attempt; ``departamentos`` is ``_departamentos_primer_anio``. ``None`` when the input is missing or no semester of the cohort
    can be counted yet. A group count is a subset of the overall first-year count. ``solo_primero`` restricts it to the first semester of
    the window and leaves ``departamentos`` empty."""
    if tipos is None or not {"episodio_id", "periodo_admision"} <= set(g.columns):
        return None
    contados, _ = _semestres_contados(g, corte, solo_primero)
    if not any(contados.values()):
        return None
    a = tipos.merge(_ventanas_contadas(contados), on=["episodio_id", "periodo"], how="inner")
    out: Dict[str, Any] = {}
    for gr in GRUPOS_TIPO:
        x = a.loc[a["grupo"] == gr]
        evaluados = int(x["intentos"].sum())
        out[gr] = {"reprobados": int(x["reprobados"].sum()), "evaluados": evaluados} if evaluados > 0 else None
    out["departamentos"] = [] if solo_primero else _departamentos_primer_anio(a, nombres or {})
    return out


def _reprobacion_primer_anio(g: pd.DataFrame, primer_anio: Optional[pd.DataFrame], corte: str, solo_primero: bool = False):
    """``(value, motivo)`` of the first-year course failure of the episodes of ``g`` (one cohort of one filter). ``value`` is
    ``{reprobados, evaluados, semestres_contados}`` over the evaluated attempts of the first two regular semesters of each episode
    (``ventana_primer_anio``) up to ``corte``, minus ``PERIODOS_SIN_REPROBACION``; it counts ATTEMPTS (course enrolments), not students.
    ``semestres_contados`` is the smallest number of counted semesters among the episodes that have at least one (1 or 2).
    ``None`` with ``motivo`` ``pandemia`` (every possible semester is a P58 period), ``sin_observar`` (no regular semester up to
    ``corte``) or ``sin_notas`` (counted semesters but no evaluated attempt); a value with ``motivo`` ``pandemia_parcial`` when a
    semester of some episode's window was dropped as a P58 period; ``(None, None)`` when the inputs are missing. ``hasta`` is the last
    period counted (it names the observed period of a first year that is still incomplete). ``solo_primero`` counts only the first
    semester of each window (``reprobacion_primer_semestre``, the usual of an incomplete first year)."""
    if primer_anio is None or not {"episodio_id", "periodo_admision"} <= set(g.columns):
        return None, None
    contados, pandemia = _semestres_contados(g, corte, solo_primero)
    ventanas = _ventanas_contadas(contados)
    con_semestre = [len(ps) for ps in contados.values() if ps]
    if not con_semestre:
        return None, ("pandemia" if pandemia else "sin_observar")
    a = primer_anio.merge(ventanas, on=["episodio_id", "periodo"], how="inner")
    evaluados = int(a["intentos"].sum())
    if evaluados == 0:
        return None, "sin_notas"
    valor = {"reprobados": int(a["reprobados"].sum()), "evaluados": evaluados, "semestres_contados": int(min(con_semestre)),
             "hasta": max(p for ps in contados.values() for p in ps)}
    return valor, ("pandemia_parcial" if pandemia else None)          # some semester of the window is a P58 period


HABITUAL_CLAVES = (("egresados", "egresado"), ("cambio_programa", "cambio_programa"), ("dejaron_ucn", "dejo_ucn"), ("eliminados", "eliminado"))
MIN_CERRADAS = 3                       # closed generations needed to call something "usual" (same rule as the front end)


def habitual_a_la_fecha(d: pd.DataFrame, elegibles: Iterable[int], cohorte: int, semestres: int) -> Dict[str, Any]:
    """The usual of a cohort still being followed, measured at the SAME number of semesters since entry: for every closed cohort of
    ``elegibles`` except ``cohorte`` (with entries), the share of its entries that had egressed / changed program / left the UCN /
    been eliminated within ``semestres`` (``clasificar`` with that horizon, so the rule is the funnel's); the usual is the median of
    those shares. ``{semestres, n_cerradas, egresados, cambio_programa, dejaron_ucn, eliminados}``; each figure is ``None`` with fewer
    than ``MIN_CERRADAS`` closed cohorts. Aggregates only."""
    cerradas = {int(e) for e in elegibles}
    cerr = [g for c, g in d.groupby("cohorte_anio", sort=True) if int(c) in cerradas and int(c) != int(cohorte) and len(g) > 0]
    out: Dict[str, Any] = {"semestres": int(semestres), "n_cerradas": len(cerr)}
    clases = [clasificar(g, int(semestres)) for g in cerr]
    for clave, clase in HABITUAL_CLAVES:
        out[clave] = float(np.median([float((c == clase).mean()) for c in clases])) if len(cerr) >= MIN_CERRADAS else None
    return out


def bloque_generaciones(d: pd.DataFrame, elegibles: Iterable[int], corte: str,
                        primer_anio: Optional[pd.DataFrame] = None, oficial: Optional[Mapping[str, Any]] = None,
                        filtro: Optional[str] = None, primer_anio_familias: Optional[pd.DataFrame] = None,
                        primer_anio_tipos: Optional[pd.DataFrame] = None,
                        nombres_deptos: Optional[Mapping[str, str]] = None) -> Optional[Dict[str, Any]]:
    """``{horizonte_sem, corte, filas}``: one row per entry cohort of ``d`` (ascending), ``None`` when ``d`` is empty. A cohort of
    ``elegibles`` is ``cerrada`` and its ``resultado`` uses ``clasificar`` (the same rule as the funnel, so the closed rows add up to
    ``bloque_trayectoria``); any other is ``en_curso`` and its ``resultado`` uses ``clasificar_en_curso``. Either way ``resultado`` adds
    up to ``n``. ``siguieron_2do_anio`` is the first-year retention of the cohort (``matriculado_siguiente``), ``None`` when the column
    is missing or the second year is not observed yet. ``reprobacion_primer_anio`` is the OBSERVED course failure of the first year of the
    cohort (``{reprobados, evaluados, semestres_contados}``, per attempt = course enrolment, not per student; see
    ``_reprobacion_primer_anio``), computed from ``primer_anio`` (``episodio_id``, ``periodo``, ``intentos``, ``reprobados``: evaluated
    attempts aggregated by episode and period) for the SAME episodes of the row; ``None`` when it cannot be observed, and then
    ``reprobacion_primer_anio_motivo`` says why (``pandemia``, ``sin_observar``, ``sin_notas``). ``retencion_oficial`` is the SIES
    first-year retention of the cohort for ``filtro`` (``{numerador, denominador}``), read exactly as ``retencion_por_cohorte`` reads
    it, ``None`` when ``oficial`` or ``filtro`` is missing or SIES has no figure. ``ramos_basicos_primer_anio`` splits that same first-year
    window by basic-science family (``{mat, fis, qui}``, see ``_ramos_basicos_primer_anio``) from ``primer_anio_familias``; ``None`` without
    that frame. ``ramos_por_tipo_primer_anio`` splits the same window by course type relative to the program (``profesional``, ``basicas``,
    ``general``, ``otras``) and lists the departments of each type (see ``_ramos_por_tipo_primer_anio``) from ``primer_anio_tipos`` and the
    names ``nombres_deptos``; ``None`` without that frame. Aggregates only; no model expectation for any cohort."""
    if d.empty:
        return None
    cifras = _cifras_retencion_oficial(oficial, filtro) if filtro is not None else {}
    elegibles = {int(c) for c in elegibles}
    d = con_clase(d)
    filas = []
    for cohorte, g in d.groupby("cohorte_anio", sort=True):
        cohorte = int(cohorte)
        cerrada = cohorte in elegibles
        claves, clase = (RESULTADO_CERRADA, g["clase"]) if cerrada else (RESULTADO_EN_CURSO, clasificar_en_curso(g))
        resultado = {k: 0 for k in claves}
        for c, n in clase.value_counts().items():
            resultado[_CLASE_A_RESULTADO.get(c, c)] += int(n)
        observados = int(g["seguimiento_max"].min())
        siguieron = None
        if "matriculado_siguiente" in g and observados >= MIN_SEM_SEGUNDO_ANIO:
            siguieron = {"numerador": int(g["matriculado_siguiente"].fillna(False).astype(bool).sum()), "denominador": int(len(g))}
        reprobacion, motivo = _reprobacion_primer_anio(g, primer_anio, corte)
        primer_semestre, _ = _reprobacion_primer_anio(g, primer_anio, corte, solo_primero=True)
        filas.append({"cohorte": cohorte, "n": int(len(g)), "pocos_casos": bool(len(g) < N_POCOS_CASOS),
                      "estado": "cerrada" if cerrada else "en_curso", "semestres_observados": min(observados, HORIZONTE_SEM),
                      "resultado": resultado, "siguieron_2do_anio": siguieron, "retencion_oficial": _cifra_retencion(cifras.get(str(cohorte))),
                      "reprobacion_primer_anio": reprobacion, "reprobacion_primer_anio_motivo": motivo,
                      "ramos_basicos_primer_anio": _ramos_basicos_primer_anio(g, primer_anio_familias, corte),
                      "ramos_por_tipo_primer_anio": _ramos_por_tipo_primer_anio(g, primer_anio_tipos, corte, nombres_deptos),
                      "reprobacion_primer_semestre": primer_semestre,
                      "ramos_basicos_primer_semestre": _ramos_basicos_primer_anio(g, primer_anio_familias, corte, solo_primero=True),
                      "ramos_por_tipo_primer_semestre": _ramos_por_tipo_primer_anio(g, primer_anio_tipos, corte, nombres_deptos, solo_primero=True),
                      "habitual_a_la_fecha": None if cerrada else habitual_a_la_fecha(d, elegibles, cohorte, min(observados, HORIZONTE_SEM))})
    return {"horizonte_sem": HORIZONTE_SEM, "corte": str(corte), "filas": filas}


def bloque_semestres(d: pd.DataFrame) -> Optional[Dict[str, Any]]:
    """The exits of the funnel by semester (1 to ``HORIZONTE_SEM``): ``cambio_programa``, ``dejan_ucn`` and ``eliminados``; ``dejan`` is
    the legacy "change + leave". ``bajas`` = C + D + X; ``bajas_primer_anio`` is the exits of semesters 1-2. Every count is exact
    whatever the size of the group; ``None`` only when there is nobody."""
    n = int(len(d))
    if n == 0:
        return None
    d = con_clase(d)
    sal = d.loc[d["clase"].isin(SALIDAS) & d["tiempo"].between(1, HORIZONTE_SEM)]
    filas: List[Dict[str, Any]] = []
    for s in range(1, HORIZONTE_SEM + 1):
        en = sal.loc[sal["tiempo"] == s, "clase"]
        cambio, dejan_ucn, elim = (int((en == k).sum()) for k in SALIDAS)
        dejan = cambio + dejan_ucn
        filas.append({"semestre": s, "dejan": dejan, "cambio_programa": cambio, "dejan_ucn": dejan_ucn, "eliminados": elim,
                      "pct_dejan": _pct(dejan, n), "pct_cambio_programa": _pct(cambio, n), "pct_dejan_ucn": _pct(dejan_ucn, n),
                      "pct_eliminados": _pct(elim, n)})
    total = int(len(sal))
    primero = int((sal["tiempo"] <= 2).sum())
    return {"n": n, "medida": "salida_registrada", "bajas": total, "bajas_primer_anio": primero, "pct_bajas_primer_anio": _pct(primero, total),
            "pct_bajas": _pct(total, n), "filas": filas}


# ------------------------------------------------------------------------------------------ block 2: siguieron
def bloque_siguieron(y: np.ndarray, p: np.ndarray) -> Optional[Dict[str, Any]]:
    """``y`` = 1 when the student did not continue, ``p`` = predicted risk of not continuing."""
    n, eventos = int(len(y)), int(np.sum(y))
    if n == 0:
        return None
    siguieron = n - eventos
    esperados = float(n - np.sum(p))
    return {"n": n, "siguieron": siguieron, "esperados": round(esperados, 1), "pct_siguieron": siguieron / n,
            "pct_esperado": esperados / n, "diferencia": round(siguieron - esperados, 1)}


def puntos_facultad(d: pd.DataFrame, y: np.ndarray, p: np.ndarray) -> List[Dict[str, Any]]:
    """Occurred versus expected "continued" share per faculty (every faculty with students), largest first."""
    out = []
    for fac, idx in d.groupby("facultad", sort=True).indices.items():
        b = bloque_siguieron(y[idx], p[idx])
        if b is not None and fac != FA_SIN:
            out.append({"facultad": fac, "n": b["n"], "pct_siguieron": b["pct_siguieron"], "pct_esperado": b["pct_esperado"]})
    return sorted(out, key=lambda f: (-f["n"], f["facultad"]))


FA_SIN = "Sin facultad"


# ----------------------------------------------------------------------------------------- block 3: eliminated
def bloque_anios(d: pd.DataFrame) -> List[Dict[str, Any]]:
    """Per year (cohort + 1): observed elimination rate, expected rate (test years only) and whether the year is partial.

    ``d`` has ``cohorte_anio``, ``resultado`` (``censurado`` rows are kept to flag a partial year), ``p`` (NaN outside test)."""
    filas = []
    d = d.assign(anio=d["cohorte_anio"].astype(int) + 1)
    for anio, g in d.groupby("anio", sort=True):
        obs = g.loc[g["resultado"].isin(CLASES_T5)]
        n = int(len(obs))
        # D125: only the ACADEMIC eliminations are eliminations (an administrative closure is an exit); frames without the column keep the outcome
        elim = int(((obs["resultado"] == "eliminacion") & obs["eliminacion_academica"].astype(bool)).sum()) if "eliminacion_academica" in obs             else int((obs["resultado"] == "eliminacion").sum())
        if n == 0:
            continue
        fila: Dict[str, Any] = {"anio": int(anio), "n": n, "eliminados": elim, "tasa": elim / n,
                                "parcial": bool((g["resultado"] == "censurado").any()),
                                "esperados": None, "tasa_esperada": None}
        if obs["p"].notna().all():
            esp = float(obs["p"].sum())
            fila["esperados"], fila["tasa_esperada"] = round(esp, 1), esp / n
        filas.append(fila)
    return filas


def bloque_causales(cod_causal: pd.Series) -> Optional[Dict[str, Any]]:
    """Causes of the eliminations of one group: every cause of ``GRUPOS_CAUSAL`` with its exact count and share (``otras`` is a
    cause of the P117 list, not a size bucket). ``None`` when the group has no elimination."""
    total = int(len(cod_causal))
    if total == 0:
        return None
    grupos = cod_causal.map(grupo_causal).value_counts()
    filas = [{"grupo": g, "etiqueta": etiqueta, "n": int(grupos.get(g, 0)), "pct": _pct(int(grupos.get(g, 0)), total)}
             for g, (etiqueta, _) in GRUPOS_CAUSAL.items()]
    return {"total": total, "filas": filas}


def bloque_totales(causas: pd.DataFrame) -> List[Dict[str, Any]]:
    """Distinct PERSONS with an ``E`` state per calendar year (all cohorts) up to ``PERIODO_ANUAL_HASTA`` (the last year is partial), every
    year with at least one; the episode stands in for the person when the frame has no ``persona_key``."""
    llave = "persona_key" if "persona_key" in causas else "episodio_id"
    if causas.empty or llave not in causas:
        return []
    d = causas.loc[causas["periodo"] <= PERIODO_ANUAL_HASTA]
    cuenta = d.assign(anio=d["periodo"].str[:4].astype(int)).groupby("anio")[llave].nunique()
    return [{"anio": int(a), "eliminados": int(n)} for a, n in cuenta.items()]


def _causales_anio(cod_causal: pd.Series) -> List[Dict[str, Any]]:
    grupos = cod_causal.map(grupo_causal).value_counts()
    return [{"grupo": g, "etiqueta": etiqueta, "n": int(grupos.get(g, 0))} for g, (etiqueta, _) in GRUPOS_CAUSAL.items()]


def causales_de(grupos: Iterable[str], claves: Iterable[str]) -> List[Dict[str, Any]]:
    """``[{grupo, etiqueta, n}]`` of ``claves`` (in that order) counting each cause group of ``grupos`` (a column of group names)."""
    cuenta = pd.Series(list(grupos), dtype=object).value_counts()
    return [{"grupo": g, "etiqueta": GRUPOS_CAUSAL[g][0], "n": int(cuenta.get(g, 0))} for g in claves]


def personas_por_anio(matricula: Optional[pd.DataFrame]) -> Dict[int, set]:
    """``{year: set of persons}`` enrolled in any program of the frame (any regular semester). In-memory only: it feeds ``volvieron``."""
    if matricula is None or not len(matricula) or "persona_key" not in matricula:
        return {}
    return {int(a): set(g["persona_key"]) for a, g in matricula.groupby("anio")}


def _cifra_oficial(oficial: Optional[Mapping[str, Any]], indicador: str, filtro: str, periodo: str) -> Optional[Dict[str, Any]]:
    try:
        return oficial["indicadores"][indicador][filtro][periodo]
    except (KeyError, TypeError):
        return None


def bloque_eliminados_anio(primeras: pd.DataFrame, matricula: Optional[pd.DataFrame], oficial: Optional[Mapping[str, Any]], filtro: str,
                           cierres: Optional[pd.DataFrame] = None,
                           matriculados_global: Optional[Mapping[int, Any]] = None) -> List[Dict[str, Any]]:
    """``[{anio, eliminados, matriculados, pct, fuente_matriculados, causales, volvieron, administrativos, administrativos_causales, otras,
    cuadre}]`` of one filter: ACADEMIC eliminations by calendar year.

    * ``eliminados`` (numerator): distinct persons whose FIRST academic elimination ever (``vista_egreso.primera_academica``; ``primeras``
      is its part of this filter inside the published window) falls in the year. ``causales`` are the academic groups only and add up to it.
    * ``matriculados`` (denominator): distinct persons with an enrollment state in any regular semester (10 or 20) of the year in the
      programs of the filter (``matricula``: ``anio``, ``persona_key``, ``cod_programa`` and, when present, ``sem``), united with the
      numerator persons, so the numerator is always a subset. With ``DENOMINADOR_ELIMINADOS == "sies"`` the SIES enrollment of the filter
      is used instead (Banner when SIES has no figure for it).
    * ``volvieron``: of the numerator, the persons enrolled in the next year in ANY program (``matriculados_global``: year -> persons);
      ``None`` when the next year is not fully observed (after ``PERIODO_TOTALES_HASTA``) or without that frame.
    * ``parcial`` / ``periodos_cerrados`` / ``sin_tasa``: the year after ``PERIODO_TOTALES_HASTA`` (2026) only has its 1st semester closed: it
      publishes its counts with ``pct`` ``None``, no ``cuadre`` and no ``volvieron``, and says so (``sin_tasa == "anio_parcial"``).
    * ``administrativos`` / ``administrativos_causales`` / ``otras``: distinct persons with an administrative closure (or an ``otras``
      cause) in the year who are not in the academic numerator of that year (``cierres``: ``vista_egreso.cierres_por_anio`` of this
      filter). Apart figures, never a rate and never inside ``causales``.
    * ``cuadre`` is only under "Toda la UCN" and only when the denominator is Banner: the SIES enrollment (person-program, 1st semester)
      against Banner, naming what differs (``doble_programa``, ``solo_segundo_semestre``, ``eliminados_sin_matricula``)."""
    from evaluation import vista_oficial as VO

    anios = set(int(a) for a in primeras["anio"].unique()) if len(primeras) else set()
    hay_sem = matricula is not None and len(matricula) and "sem" in matricula
    mat = matricula if matricula is not None and len(matricula) else None
    por_persona: Dict[int, set] = {}
    primer_sem: Dict[int, set] = {}
    segundo_sem: Dict[int, set] = {}
    filas_primer_sem: Dict[int, int] = {}
    if mat is not None:
        for a, g in mat.groupby("anio"):
            por_persona[int(a)] = set(g["persona_key"])
            en1 = g.loc[g["sem"] == "10"] if hay_sem else g
            primer_sem[int(a)] = set(en1["persona_key"])
            segundo_sem[int(a)] = set(g.loc[g["sem"] == "20", "persona_key"]) if hay_sem else set()
            filas_primer_sem[int(a)] = int(len(en1.drop_duplicates(["cod_programa", "persona_key"])))
    hasta = ANIO_COMPLETO_HASTA                       # the next-year checks (``volvieron``) need the next year to be a full one
    anios = {a for a in anios | set(por_persona) if int(PERIODO_CAUSAL_DESDE[:4]) <= a <= ANIO_PARCIAL}
    filas = []
    for anio in sorted(anios):
        g = primeras.loc[primeras["anio"] == anio] if len(primeras) else primeras
        numerador = set(g["persona_key"]) if len(g) else set()
        n = len(numerador)
        enrolados = por_persona.get(anio, set())
        den, fuente = (len(enrolados | numerador), "banner") if anio in por_persona else (None, None)
        if VO.DENOMINADOR_ELIMINADOS == "sies":
            sies = _cifra_oficial(oficial, "matricula_pregrado", filtro, str(anio))
            if sies and sies.get("denominador"):
                den, fuente = int(sies["denominador"]), "sies"
        parcial = anio_parcial(anio)
        cuadre = None
        if filtro == UCN and fuente == "banner" and not parcial:               # SIES has no figure for a year that is not closed
            solo_segundo = len(segundo_sem.get(anio, set()) - primer_sem.get(anio, set()))
            sin_matricula = len(numerador - enrolados)
            dif = [{"concepto": "doble_programa", "n": filas_primer_sem.get(anio, 0) - len(primer_sem.get(anio, set()))},
                   {"concepto": "solo_segundo_semestre", "n": -solo_segundo},
                   {"concepto": "eliminados_sin_matricula", "n": -sin_matricula}]
            ofi = _cifra_oficial(oficial, "matricula_pregrado", filtro, str(anio))
            cuadre = VO.cuadre("matricula_pregrado", str(anio), ofi, {"numerador": None, "denominador": den}, dif if ofi else [],
                               ofi.get("nivel") if ofi else None)
        volvieron = None
        if matriculados_global is not None and anio + 1 <= hasta:
            siguiente = matriculados_global.get(anio + 1, set())
            volvieron = len(numerador & set(siguiente))
        c = cierres.loc[cierres["anio"] == anio] if cierres is not None and len(cierres) else None
        admin = c.loc[c["tipo"] == "administrativo"] if c is not None else None
        otras = c.loc[c["tipo"] == "otras"] if c is not None else None
        # A partial year (2026: its 1st semester only) publishes its counts but never a rate: persons eliminated in one semester over the
        # enrolment of one semester is not comparable with a full year, so it can never be drawn as a point of the yearly series.
        filas.append({"anio": anio, "eliminados": n, "matriculados": den, "pct": None if parcial else (_pct(n, den) if den else None),
                      "parcial": parcial, "periodos_cerrados": periodos_cerrados_anio(anio), "sin_tasa": "anio_parcial" if parcial else None,
                      "fuente_matriculados": fuente,
                      "causales": causales_de(g["grupo"] if n else [], GRUPOS_ACADEMICOS), "volvieron": volvieron,
                      "administrativos": int(len(admin)) if admin is not None else 0,
                      "administrativos_causales": causales_de(admin["grupo"] if admin is not None else [], GRUPOS_ADMINISTRATIVOS),
                      "otras": int(len(otras)) if otras is not None else 0, "cuadre": cuadre})
    return filas


def bloque_eliminados(anios: List[Dict[str, Any]], causales: Optional[Dict[str, Any]], totales: Optional[List[Dict[str, Any]]] = None,
                      por_anio: Optional[List[Dict[str, Any]]] = None) -> Optional[Dict[str, Any]]:
    """``por_anio`` (person and year, see ``bloque_eliminados_anio``) also defines ``totales`` when that is not given, so the inherited
    list and the new one can never differ; ``anio_resumen`` and ``clave`` are the last FULL year (2025), never the partial last one."""
    por_anio = por_anio or []
    totales = totales if totales is not None else [{"anio": a["anio"], "eliminados": a["eliminados"], "parcial": a.get("parcial", False)} for a in por_anio]
    if not anios and causales is None and not totales and not por_anio:
        return None
    resumen = [a["anio"] for a in por_anio if a["anio"] <= ANIO_COMPLETO_HASTA]
    completos = [t for t in totales if not anio_parcial(t["anio"])]            # the headline is the last FULL year, never the partial one
    return {"totales": totales, "anios": anios, "anio_reglamento": ANIO_REGLAMENTO,
            "clave": {"anio": completos[-1]["anio"], "eliminados": completos[-1]["eliminados"]} if completos else None, "causales": causales, "por_anio": por_anio,
            "anio_resumen": max(resumen) if resumen else None}


# ------------------------------------------------------------------------------------------- block 4: reach
def curva_alcance(y: np.ndarray, p: np.ndarray, pasos: int = PASOS_CURVA, fraccion: float = FRACCION_APOYO) -> Optional[Dict[str, Any]]:
    """Capture curve of the risk ranking: share of the events reached when the ``q`` highest-risk students are supported."""
    n, eventos = int(len(y)), int(np.sum(y))
    if n == 0 or eventos == 0:
        return None
    orden = np.argsort(-np.asarray(p, dtype="float64"), kind="mergesort")
    acumulado = np.cumsum(np.asarray(y)[orden])

    def alcanzados(fr: float) -> int:
        m = int(math.ceil(fr * n - 1e-9))
        return 0 if m <= 0 else int(acumulado[min(m, n) - 1])

    m = int(math.ceil(fraccion * n - 1e-9))
    alc = alcanzados(fraccion)
    puntos = [{"apoyados": i / pasos, "alcanzados": alcanzados(i / pasos) / eventos} for i in range(pasos + 1)]
    return {"n": n, "eventos": eventos, "fraccion_apoyo": fraccion, "apoyados": m, "alcanzados": alc,
            "pct_alcanzado": alc / eventos, "de_cada_10": round(10.0 * alc / eventos, 1), "al_azar_de_cada_10": round(10.0 * fraccion, 1),
            "curva": puntos}


# --------------------------------------------------------------------------------------------------- assembly
def construir_filtros(nombres: List[str]) -> List[str]:
    return [UCN] + sorted(n for n in set(nombres) if n and n != FA_SIN)


def trozos(d: pd.DataFrame, codigos: Iterable[str] = ()) -> Dict[str, pd.DataFrame]:
    """``{filtro: sub-frame}`` for "Toda la UCN", every faculty and every program of ``codigos`` that has rows in ``d``. One group-by per
    level (never one mask per filter): the 55 programs cost one pass over the frame, not 55."""
    out = {UCN: d}
    if "facultad" in d:
        for fac, idx in d.groupby(d["facultad"].to_numpy(), sort=False).indices.items():
            if fac != FA_SIN:
                out[str(fac)] = d.iloc[idx]
    codigos = frozenset(codigos)
    if codigos and "cod_programa" in d:
        cod = d["cod_programa"].astype(str).to_numpy()
        for c, idx in d.groupby(np.where(d["cod_programa"].isna().to_numpy(), "", cod), sort=False).indices.items():
            if c in codigos:
                out[str(c)] = d.iloc[idx]
    return out


def codigos_presentes(*frames: Optional[pd.DataFrame]) -> set:
    """Program codes (as text) found in the frames that have a ``cod_programa`` column."""
    return {str(c) for d in frames if d is not None and "cod_programa" in d for c in d["cod_programa"].dropna().unique()}


def lista_programas(programas: Optional[pd.DataFrame], presentes: Iterable[str], facultades: Iterable[str]) -> List[Dict[str, str]]:
    """The program filters: ``{codigo, nombre, facultad}`` of every program of the dictionary (``programas``: index ``cod_programa``,
    ``nombre_programa``, ``facultad_nombre`` and, when present, ``sede``) that has data and whose faculty is itself a filter. The name
    carries the campus («DERECHO · Coquimbo») because several programs share a name in different campuses. Ordered by faculty, then name."""
    if programas is None:
        return []
    from evaluation.facultades import nombre_con_sede
    facultades = set(facultades)
    por_codigo = {str(c): c for c in programas.index}
    out = []
    for cod in sorted(set(presentes)):
        if cod in por_codigo and programas.at[por_codigo[cod], "facultad_nombre"] in facultades:
            out.append({"codigo": cod, "nombre": nombre_con_sede(programas.at[por_codigo[cod], "nombre_programa"],
                                                              programas.at[por_codigo[cod], "sede"] if "sede" in programas.columns else None),
                        "facultad": str(programas.at[por_codigo[cod], "facultad_nombre"])})
    return sorted(out, key=lambda p: (p["facultad"], p["nombre"], p["codigo"]))


def por_filtro(d: pd.DataFrame, nombres: List[str], f, codigos: Iterable[str] = (), con_filtro: bool = False) -> Dict[str, Any]:
    """``{filtro: f(sub-frame)}`` (``f(sub-frame, filtro)`` with ``con_filtro``) for "Toda la UCN", every faculty and every program of ``codigos``; ``None`` results are dropped."""
    codigos = list(codigos)
    t = trozos(d, codigos)
    out = {}
    for filtro in construir_filtros(nombres) + codigos:
        if filtro not in t:
            continue
        r = f(t[filtro], filtro) if con_filtro else f(t[filtro])
        if r is not None:
            out[filtro] = r
    return out


def construir_documento(t3: pd.DataFrame, t1: pd.DataFrame, y1: np.ndarray, p1: np.ndarray, t5: pd.DataFrame,
                        causas: pd.DataFrame, *, ramos: Optional[pd.DataFrame] = None, esperado: Optional[pd.DataFrame] = None,
                        prerreq: Optional[pd.DataFrame] = None, matricula: Optional[pd.DataFrame] = None,
                        oficial: Optional[Mapping[str, Any]] = None,
                        senales: Optional[Mapping[str, Any]] = None,
                        esperar_semestre: Optional[Mapping[str, Any]] = None,
                        programas: Optional[pd.DataFrame] = None,
                        corte: Optional[str] = None,
                        primer_anio: Optional[pd.DataFrame] = None,
                        primer_anio_familias: Optional[pd.DataFrame] = None,
                        primer_anio_tipos: Optional[pd.DataFrame] = None,
                        nombres_deptos: Optional[Mapping[str, str]] = None) -> Dict[str, Any]:
    """All blocks from the prepared frames (each with a ``facultad`` column).

    ``t3`` is every T3 k = 0 episode (``Q_T3`` columns: ``cohorte_anio``, ``seguimiento_max``, ``tiempo``, ``causa``, ``eliminado``,
    ``cambio_programa``, and for the time to graduate ``cod_programa``, ``programa``, ``duracion_nominal_sem``); only the episodes of
    the cohorts of ``cohortes_elegibles`` enter ``trayectoria``, ``semestres`` and ``tiempo_egreso``, so the three share one population.
    ``t1`` rows align with ``y1`` / ``p1``; ``t5`` has ``cohorte_anio``, ``resultado`` and ``p``; ``causas`` is the whole history of ``E`` states (``cod_causal``, ``periodo``, ``persona_key``).
    Optional inputs of the course blocks (each with ``facultad``): ``ramos`` (aggregated attempts), ``esperado`` (failures
    versus expected by window), ``prerreq`` (prerequisite edges). ``matricula`` (``anio``, ``sem``, ``cod_programa``, ``persona_key``,
    ``facultad``: Banner enrollment in the regular semesters) is the denominator of the academic eliminations of every year; ``oficial`` is the
    document of ``vista_oficial.cargar_oficial`` (or ``None``) for the SIES reconciliation line.
    ``senales`` and ``esperar_semestre`` are the finished blocks of ``vista_modelo``; they are stored under "Toda la UCN" only.
    ``programas`` (index ``cod_programa``, ``nombre_programa``, ``facultad_nombre``) turns on the program filters: every frame needs
    ``cod_programa`` for its program blocks. ``corte`` is the last closed period read (default ``CORTE_SEGUIMIENTO``); it is
    published in ``generaciones``, which covers every entry cohort of ``t3`` (not only the eligible ones). ``primer_anio`` (``Q_PRIMER_ANIO``:
    ``episodio_id``, ``periodo``, ``intentos``, ``reprobados``) turns on the first-year course failure of each cohort; ``t3`` then needs
    ``episodio_id`` and ``periodo_admision``. ``primer_anio_familias`` (``episodio_id``, ``periodo``, ``fam``, ``intentos``,
    ``reprobados``; ``fam`` in mat / fis / qui) adds ``ramos_basicos_primer_anio`` to every ``generaciones`` row. ``primer_anio_tipos``
    (``episodio_id``, ``periodo``, ``grupo``, ``cod_depto``, ``intentos``, ``reprobados``) with ``nombres_deptos`` (``cod_depto`` -> name)
    adds ``ramos_por_tipo_primer_anio``."""
    from evaluation import vista_egreso as VE, vista_permanencia as VP, vista_ramos as VR

    extra = [x["facultad"] for x in (ramos, esperado) if x is not None]
    nombres = list(pd.concat([t3["facultad"], t1["facultad"], t5["facultad"], causas["facultad"], *extra]).dropna().unique())
    t1 = t1.assign(y=y1, p=p1)
    t1q = VP.agregar_quintiles(t1)
    lista = lista_programas(programas, codigos_presentes(t3, t1, t5, causas, ramos, esperado), construir_filtros(nombres))
    cods = [p["codigo"] for p in lista]
    todos = construir_filtros(nombres) + cods
    pf = lambda d, f: por_filtro(d, nombres, f, cods)                              # noqa: E731
    sin = lambda d, f: pf(d, f) if d is not None else {}                           # noqa: E731
    catalogo = prerreq if prerreq is not None else pd.DataFrame(columns=["codigo_requisito", "codigo_asignatura"])
    deps = VR.dependientes(catalogo)
    t3 = con_estado_plazo(t3, corte or CORTE_SEGUIMIENTO).assign(clase=clasificar(t3))
    elegibles = cohortes_elegibles(t3)
    t3e = t3.loc[t3["cohorte_anio"].isin(elegibles)]                              # ONE population for the funnel, the semesters and the time
    causas_ok = {"episodio_id", "periodo", "cod_programa"} <= set(causas.columns)
    base_causas = VE.una_por_episodio(causas) if causas_ok else causas            # window and one per episode: the inherited whole-period causes
    # ACADEMIC eliminations only: the first academic elimination ever of each person and the administrative closures apart, both computed ONCE
    # over the whole undergraduate frame and filtered afterwards, so programs add up to their faculty and faculties to the UCN
    primeras = VE.primera_academica(causas) if causas_ok else causas
    cierres = VE.cierres_por_anio(causas, primeras) if causas_ok else causas
    tray = pf(t3e, bloque_trayectoria)
    frames_t3 = trozos(t3e, cods)
    for filtro, bloque in tray.items():                                            # the reconciliation line of each funnel
        bloque["cuadre"] = cuadres_trayectoria(frames_t3[filtro], bloque, oficial, filtro)
    documento = {
        "version": 1, "modelo_t1": MODELO_T1, "modelo_t5": MODELO_T5,
        "filtros": construir_filtros(nombres), "programas": lista,
        "horizonte_sem": HORIZONTE_SEM,
        "trayectoria": tray,
        "semestres": pf(t3e, bloque_semestres),
        "generaciones": por_filtro(t3, nombres, lambda x, f: bloque_generaciones(x, elegibles, corte or CORTE_SEGUIMIENTO, primer_anio, oficial, f,
                                                                           primer_anio_familias, primer_anio_tipos, nombres_deptos),
                                   cods, con_filtro=True),
        "siguieron": _siguieron(t1, t3, oficial, nombres, cods),
        "por_facultad": puntos_facultad(t1.reset_index(drop=True), t1["y"].to_numpy(), t1["p"].to_numpy()),
        "eliminados": _eliminados(t5, base_causas, primeras, cierres, matricula, oficial, todos, cods),
        "alcance": pf(t1, lambda d: curva_alcance(d["y"].to_numpy(), d["p"].to_numpy())),
        "cohortes": {
            "semestres": _rango(t3e["cohorte_anio"]), "siguieron": _rango(t1["cohorte_anio"]),
            "eliminados": _anios_totales(causas), "alcance": _rango(t1["cohorte_anio"]),
            "test_t5": _rango(t5.loc[t5["p"].notna(), "cohorte_anio"] + 1)},
    }
    documento["cohortes"]["perfil_ingreso"] = documento["cohortes"]["primer_semestre"] = documento["cohortes"]["siguieron"]
    documento["cohortes"]["trayectoria"] = documento["cohortes"]["tiempo_egreso"] = documento["cohortes"]["semestres"]
    documento["oficial"] = _resumen_oficial(oficial)
    documento.update({
        "perfil_ingreso": pf(t1q, VP.bloque_perfil) if "via_clase" in t1 else {},
        "primer_semestre": pf(t1, VP.bloque_primer_semestre) if "reprobados" in t1 else {},
        "ramos_reprobados": sin(ramos, VR.bloque_reprobados),
        "ramos_esperado": sin(esperado, VR.bloque_esperado),
        "cuellos_botella": sin(ramos, lambda d: VR.bloque_cuellos(d, catalogo, deps=deps)),
        "semestre_malla": sin(ramos, VR.bloque_semestre_malla),
        "causales_programa": _causales_programa(primeras, cierres, todos, cods, VE) if causas_ok else {},
        "tiempo_egreso": pf(t3e, VE.bloque_tiempo) if "duracion_nominal_sem" in t3e else {},
        "senales": {UCN: {**senales, "aplica_a_poblacion": False}} if senales else {},
        "esperar_semestre": {UCN: {**esperar_semestre, "aplica_a_poblacion": False}} if esperar_semestre else {},
    })
    if "duracion_nominal_sem" in t3:                                               # the delay distribution of EVERY cohort, right-censored
        for filtro, atraso in pf(t3, VE.bloque_atraso).items():
            if filtro in documento["tiempo_egreso"]:
                documento["tiempo_egreso"][filtro]["atraso"] = atraso
    _poner_modelos(documento)
    return documento


# ------------------------------------------------------------------------------------------- reconciliation with SIES
def _oficial_periodos(oficial: Optional[Mapping[str, Any]], indicador: str, filtro: str, periodos: Iterable[int]):
    """``(figure, level)`` of the official indicator for ``filtro`` summed over ``periodos``; ``(None, None)`` when SIES has no figure for
    the filter or lacks one of the periods (a partial sum would be a different figure)."""
    periodos = list(periodos)
    try:
        cifras = oficial["indicadores"][indicador][filtro]
        filas = [cifras[str(p)] for p in periodos]
    except (KeyError, TypeError):
        return None, None
    if not filas:
        return None, None
    num = den = None
    for f in filas:
        if f.get("numerador") is not None:
            num = (num or 0) + f["numerador"]
        if f.get("denominador") is not None:
            den = (den or 0) + f["denominador"]
    return {"numerador": num, "denominador": den}, filas[0].get("nivel")


def _nivel_sin_cifra(indicador: str) -> Optional[str]:
    """"ucn" when the indicator only exists for the whole UCN (the page then says so), else ``None``."""
    from evaluation import vista_oficial as VO

    return "ucn" if VO.NIVEL.get(indicador) == "ucn" else None


def _anios_de(rango: List[int]) -> range:
    return range(int(rango[0]), int(rango[1]) + 1)


def _atribuidos(oficial: Optional[Mapping[str, Any]], filtro: str, nivel: Optional[str]) -> Optional[set]:
    """Programs whose SIES group is inside the official figure of a FACULTY filter (``None`` for the UCN, a program or no figure: all of
    its entries are attributed)."""
    if nivel != "facultad":
        return None
    try:
        return {str(c) for c in oficial["atribucion"][filtro]}
    except (KeyError, TypeError):
        return set()


def _excluidos(oficial: Optional[Mapping[str, Any]], indicador: str) -> set:
    """Mapped programs whose SIES group has no row at all in the indicator (SIES leaves them out of it)."""
    try:
        return {str(c) for c in oficial["excluidos"][indicador]}
    except (KeyError, TypeError):
        return set()


def _partir(d: pd.DataFrame, atribuidos: Optional[set], excluidos: Optional[set] = None):
    """``(rows inside the official figure, named rows)``. Negative named rows (Neural counts these entries, SIES does not):
    ``programa_fuera_del_indicador`` (programs SIES leaves out of the indicator) and then ``programas_sin_cifra_oficial`` (programs of a
    faculty that are not in its SIES figure); ``reingreso_otra_carrera`` is then counted over the rows left, so nothing is counted twice.
    Only for a FACULTY filter: for the whole UCN the exclusion makes the line worse (SIES counts the people who came through the
    "Plan Común" in the program they moved to, which ``reingreso_otra_carrera`` already names), so it stays with the reentries alone."""
    if atribuidos is None or "cod_programa" not in d:                      # the UCN and the programs keep every entry (see the ledger ruling)
        return d, []
    cod = d["cod_programa"].astype(str)
    fuera = cod.isin(excluidos) if excluidos else pd.Series(False, index=d.index)
    filas = [{"concepto": "programa_fuera_del_indicador", "n": -int(fuera.sum())}] if excluidos else []
    sin = ~cod.isin(atribuidos) & ~fuera
    filas.append({"concepto": "programas_sin_cifra_oficial", "n": -int(sin.sum())})
    return d.loc[~fuera & ~sin], filas


def _reingresos(d: pd.DataFrame) -> List[Dict[str, Any]]:
    """The named part of the gap with SIES that comes from people who entered another program earlier: Neural counts each entry to a
    program, SIES counts the person once, in the program of origin. Negative: it is in the Neural count and not in the SIES one.
    Empty when the frame has no ``reingreso`` column (nothing is invented)."""
    if "reingreso" not in d:
        return []
    return [{"concepto": "reingreso_otra_carrera", "n": -int(d["reingreso"].fillna(False).astype(bool).sum())}]


def _cifras_retencion_oficial(oficial: Optional[Mapping[str, Any]], filtro: str) -> Mapping[str, Any]:
    """``{cohort: figure}`` of the SIES first-year retention of ``filtro`` (empty when ``oficial`` has none)."""
    try:
        return oficial["indicadores"]["retencion_1er_anio"][filtro]
    except (KeyError, TypeError):
        return {}


def _cifra_retencion(o: Optional[Mapping[str, Any]]) -> Optional[Dict[str, Any]]:
    """``{numerador, denominador}`` of one SIES figure, ``None`` without it."""
    return {"numerador": o["numerador"], "denominador": o["denominador"]} if o else None


def retencion_por_cohorte(d: pd.DataFrame, oficial: Optional[Mapping[str, Any]], filtro: str, con_oficial: bool,
                          anios: Optional[Iterable[int]] = None) -> List[Dict[str, Any]]:
    """The first-year retention of ``d`` split by entry cohort: ``[{cohorte, oficial, neural}]`` ordered by cohort, so the chart can draw
    every cohort and the rows add up exactly to the cuadre. ``oficial`` is the SIES figure of that cohort (``None`` when the cuadre has
    no official figure). ``anios`` is the cohort range of the cuadre: with an official figure, every cohort of the range that SIES has
    gets a row even when ``d`` has no entry of it (``neural`` 0/0), so the official rows add up to the figure; a cohort with neither
    entries nor a figure gets no row. Empty without ``matriculado_siguiente`` (the Neural count would be another definition)."""
    if "matriculado_siguiente" not in d:
        return []
    cifras = _cifras_retencion_oficial(oficial, filtro)
    grupos = {int(c): g for c, g in d.groupby("cohorte_anio", sort=True)}
    cohortes = set(grupos)
    if con_oficial:
        cohortes |= {int(a) for a in (anios if anios is not None else []) if str(int(a)) in cifras}
    filas = []
    for c in sorted(cohortes):
        o = cifras.get(str(c)) if con_oficial else None
        g = grupos.get(c)
        filas.append({"cohorte": c,
                      "oficial": _cifra_retencion(o),
                      "neural": {"numerador": int(g["matriculado_siguiente"].sum()), "denominador": int(len(g))} if g is not None
                      else {"numerador": 0, "denominador": 0}})
    return filas


def cuadres_trayectoria(d: pd.DataFrame, b: Mapping[str, Any], oficial: Optional[Mapping[str, Any]], filtro: str) -> List[Dict[str, Any]]:
    """The reconciliation lines of the funnel of one filter (``d`` its episodes, ``b`` its ``bloque_trayectoria``): first-year
    retention and on-time graduation, each against SIES over the same cohorts. (The first-year enrollment is not reconciled: the SIES
    figure includes programs of less than 3 years, which is not the cohort of the retention; see the findings file.)

    * ``retencion_1er_anio``: SIES retains whoever is enrolled at the census of the year after entry (in any program), so Neural counts
      the entries whose person has an enrollment (Banner state of class ``matricula`` without ``J``, any undergraduate program) in the
      1st semester of cohort + 1 (``matriculado_siguiente``); without that flag, ``n`` minus the first-year exits that left the UCN
      or were eliminated.
    * ``titulacion_oportuna``: graduated within the nominal duration plus ``PLAZO_TITULACION_SEM`` semesters, among the episodes with
      a nominal duration and follow-up that covers that deadline. Without a deadline there is no Neural figure and the line says the
      definitions differ."""
    from evaluation import vista_oficial as VO

    periodo = f"cohortes {b['cohortes'][0]} a {b['cohortes'][1]}"
    anios = _anios_de(b["cohortes"])
    pa, n = b["primer_anio"], b["n"]
    ofi, niv = _oficial_periodos(oficial, "retencion_1er_anio", filtro, anios)
    dentro, sin_cifra = _partir(d, _atribuidos(oficial, filtro, niv), _excluidos(oficial, "retencion_1er_anio"))
    retenidos = int(d["matriculado_siguiente"].sum()) if "matriculado_siguiente" in d else n - (pa["dejaron_ucn"] + pa["eliminados"])
    out = [VO.cuadre("retencion_1er_anio", periodo, ofi, {"numerador": retenidos, "denominador": n},
                     sin_cifra + _reingresos(dentro) if ofi else [], niv or _nivel_sin_cifra("retencion_1er_anio"))]
    out[0]["por_cohorte"] = retencion_por_cohorte(d, oficial, filtro, out[0]["oficial"] is not None, anios)
    if {"duracion_nominal_sem", "tiempo_titulacion", "seguimiento_max"} <= set(d.columns):
        ofi, niv = _oficial_periodos(oficial, "titulacion_oportuna", filtro, anios)
        con = d.loc[d["duracion_nominal_sem"].notna()]
        plazo = VO.PLAZO_TITULACION_SEM
        if plazo is None:
            neural, dif = {"numerador": None, "denominador": int(len(con))}, [{"concepto": "definicion_distinta", "n": 0}]
        else:
            obs = con.loc[con["seguimiento_max"] >= con["duracion_nominal_sem"] + plazo]
            ok = obs["tiempo_titulacion"].notna() & (obs["tiempo_titulacion"] <= obs["duracion_nominal_sem"] + plazo)
            neural, dif = {"numerador": int(ok.sum()), "denominador": int(len(obs))}, []
        if plazo is not None:
            dentro, sin_cifra = _partir(obs, _atribuidos(oficial, filtro, niv), _excluidos(oficial, "titulacion_oportuna"))
            dif = sin_cifra + _reingresos(dentro)
        out.append(VO.cuadre("titulacion_oportuna", periodo, ofi, neural, dif if ofi else [], niv or _nivel_sin_cifra("titulacion_oportuna")))
    return out


def _siguieron(t1: pd.DataFrame, t3: pd.DataFrame, oficial: Optional[Mapping[str, Any]], nombres: List[str], codigos: List[str]) -> Dict[str, Any]:
    """Block "siguieron" of every filter plus ``sin_facultad`` (the students of "Sin facultad": only "Toda la UCN" has them) and the
    ``cuadre`` list: first-year retention of the test cohorts against SIES, where the students who left in the 1st semester (they never
    finished it, so they are not in ``n``) explain the gap between the two cohorts."""
    from evaluation import vista_oficial as VO

    bloques = por_filtro(t1, nombres, lambda d: bloque_siguieron(d["y"].to_numpy(), d["p"].to_numpy()), codigos)
    if not bloques:
        return bloques
    rango = _rango(t1["cohorte_anio"])
    periodo = f"cohortes {rango[0]} a {rango[1]}"
    entradas = t3.loc[t3["cohorte_anio"].between(rango[0], rango[1])]
    por_filtro_t3 = trozos(entradas, codigos)
    for filtro, b in bloques.items():
        b["sin_facultad"] = int((t1["facultad"] == FA_SIN).sum()) if filtro == UCN else 0
        e = por_filtro_t3[filtro] if filtro in por_filtro_t3 else entradas.iloc[0:0]
        ofi, niv = _oficial_periodos(oficial, "retencion_1er_anio", filtro, _anios_de(rango))
        dentro, sin_cifra = _partir(e, _atribuidos(oficial, filtro, niv), _excluidos(oficial, "retencion_1er_anio"))
        retenidos = int(e["matriculado_siguiente"].sum()) if "matriculado_siguiente" in e else b["siguieron"]
        neural = {"numerador": retenidos, "denominador": int(len(e))} if "matriculado_siguiente" in e else {"numerador": b["siguieron"], "denominador": b["n"]}
        b["cuadre"] = [VO.cuadre("retencion_1er_anio", periodo, ofi, neural, sin_cifra + _reingresos(dentro) if ofi else [],
                                 niv or _nivel_sin_cifra("retencion_1er_anio"))]
        b["cuadre"][0]["por_cohorte"] = retencion_por_cohorte(e, oficial, filtro, b["cuadre"][0]["oficial"] is not None, _anios_de(rango))
        salieron = int(((e["causa"] == 2) & (e["tiempo"] == 1) & ~_col_bool(e, "cambio_programa")).sum()) if len(e) else 0
        b["puente"] = {"entradas": int(len(e)), "salieron_primer_semestre": salieron, "sin_t1_otro": int(len(e)) - salieron - b["n"],
                       "base_modelo": b["n"]}
    return bloques


def _resumen_oficial(oficial: Optional[Mapping[str, Any]]) -> Optional[Dict[str, Any]]:
    """What the document keeps of ``oficial_sies.json``: where it comes from and the rules, not the figures (they travel in the lines)."""
    if not oficial:
        return None
    resumen = {k: oficial[k] for k in ("generado", "fuente", "niveles", "plazo_titulacion_sem", "sin_mapeo") if k in oficial}
    return resumen or None


# ------------------------------------------------------------------------------------------------ sum check
def _cuadre_roto(c: Any) -> bool:
    if not isinstance(c, Mapping) or not c.get("oficial"):
        return False
    dif = c.get("diferencia") or []
    if any(f.get("concepto") == "definicion_distinta" for f in dif):
        return False
    o, ne = c["oficial"].get("denominador"), (c.get("neural") or {}).get("denominador")
    return o is not None and ne is not None and sum(f.get("n", 0) for f in dif) != o - ne


def _por_cohorte_roto(c: Any) -> bool:
    """The per-cohort rows of a retention cuadre must add up exactly to its figures (Neural always, SIES when the cuadre has one)."""
    filas = c.get("por_cohorte") if isinstance(c, Mapping) else None
    if not filas:
        return False
    for lado in ("neural", "oficial"):
        if lado == "oficial" and not c.get("oficial"):
            continue
        partes = [f.get(lado) for f in filas]
        if any(p is None for p in partes):
            return True
        for k in ("numerador", "denominador"):
            if sum(p[k] or 0 for p in partes) != c[lado][k]:
                return True
    return False


def verificar_conciliacion(doc: Mapping[str, Any]) -> List[str]:
    """One message (without values) for every rule that fails in some filter; empty when everything on screen adds up:
    the funnel adds up to ``n``; the semesters add up to ``bajas``; ``trayectoria``, ``semestres`` and ``tiempo_egreso`` share one
    ``n``; the bridge ``siguieron.puente`` adds up (entries - left in the 1st semester - other = the model base); the causes of every year add up to its eliminations and match ``causales_programa``; ``por_facultad`` plus ``sin_facultad``
    add up to ``n``; ``n_total - n == sin_ramos``; and every reconciliation line closes (``sum(diferencia)`` is the gap of denominators)."""
    out: List[str] = []

    def falla(regla: str, bloque: str, filtro: str) -> None:
        out.append(f"{regla} ({bloque}, {filtro})")

    for f, t in (doc.get("trayectoria") or {}).items():
        if sum(t["embudo"].values()) != t["n"]:
            falla("el embudo no suma n", "trayectoria", f)
        s, e = (doc.get("semestres") or {}).get(f), (doc.get("tiempo_egreso") or {}).get(f)
        if s is None or s["n"] != t["n"]:
            falla("trayectoria y semestres no comparten n", "semestres", f)
        if e is not None and (e["n"] != t["n"] or sum(x["n"] for x in e["filas"]) + e["sin_duracion"]["n"] != e["n"]):
            falla("trayectoria y tiempo de egreso no comparten n", "tiempo_egreso", f)
        for c in t.get("cuadre") or []:
            if _cuadre_roto(c):
                falla("el cuadre no cierra", "trayectoria", f)
            if _por_cohorte_roto(c):
                falla("las cohortes no suman el cuadre", "trayectoria", f)
        pa = t["primer_anio"]
        if "no_siguieron" in pa:
            ret = next((c for c in t.get("cuadre") or [] if c.get("indicador") == "retencion_1er_anio"), None)
            if pa["con_salida_registrada"] + pa["sin_salida_registrada"] != pa["no_siguieron"] or pa["dejaron"] != pa["no_siguieron"]                     or (ret is not None and ret["neural"]["numerador"] != t["n"] - pa["no_siguieron"]):
                falla("el primer año no es el complemento de la retención", "trayectoria", f)
    if "generaciones" in doc:
        gens, tray = doc.get("generaciones") or {}, doc.get("trayectoria") or {}
        for f in sorted(set(gens) | set(tray)):
            filas = (gens.get(f) or {}).get("filas") or []
            if any(sum(x["resultado"].values()) != x["n"] for x in filas):
                falla("una generación no suma su n", "generaciones", f)
            embudo = (tray.get(f) or {}).get("embudo") or {}
            cerradas = [x["resultado"] for x in filas if x["estado"] == "cerrada"]
            if {k: sum(r.get(k, 0) for r in cerradas) for k in RESULTADO_CERRADA} != {k: embudo.get(k, 0) for k in RESULTADO_CERRADA}:
                falla("las generaciones cerradas no suman el embudo", "generaciones", f)
    for f, s in (doc.get("semestres") or {}).items():
        if sum(x["cambio_programa"] + x["dejan_ucn"] + x["eliminados"] for x in s["filas"]) != s["bajas"]:
            falla("los semestres no suman las bajas", "semestres", f)
    for f, el in (doc.get("eliminados") or {}).items():
        for a in el.get("por_anio") or []:
            if sum(c["n"] for c in a["causales"]) != a["eliminados"]:
                falla("las causales del año no suman los eliminados", "eliminados", f)
            if sum(c["n"] for c in a.get("administrativos_causales") or []) != a.get("administrativos", 0):
                falla("los cierres administrativos del año no suman su total", "eliminados", f)
            if a.get("fuente_matriculados") == "banner" and a.get("matriculados") is not None and a["eliminados"] > a["matriculados"]:
                falla("los eliminados superan a los matriculados del año", "eliminados", f)
            if a.get("volvieron") is not None and a["volvieron"] > a["eliminados"]:
                falla("los que volvieron superan a los eliminados del año", "eliminados", f)
            if _cuadre_roto(a.get("cuadre")):
                falla("el cuadre no cierra", "eliminados", f)
        anios = {a["anio"]: a["eliminados"] for a in el.get("por_anio") or []}
        for a in ((doc.get("causales_programa") or {}).get(f) or {}).get("anios") or []:
            if anios.get(a["anio"]) != a["total"] or sum(x["total"] for x in a["filas"]) != a["total"]:
                falla("las causales por programa no igualan al año", "causales_programa", f)
            if any(sum(c["n"] for c in x["causales"]) != x["total"] for x in a["filas"]):
                falla("las causales de un programa no suman su total", "causales_programa", f)
            fila_anio = next((r for r in el.get("por_anio") or [] if r["anio"] == a["anio"]), None)
            aparte = {g: sum(c["n"] for x in a["filas"] for c in x.get("aparte", []) if c["grupo"] == g) for g in ("no_inscribe", "egresado", "otras")}
            if fila_anio is not None and (aparte["no_inscribe"] + aparte["egresado"] != fila_anio.get("administrativos", 0)
                                          or aparte["otras"] != fila_anio.get("otras", 0)):
                falla("las causas aparte por programa no igualan al año", "causales_programa", f)
    for f, s in (doc.get("siguieron") or {}).items():
        for c in s.get("cuadre") or []:
            if _cuadre_roto(c):
                falla("el cuadre no cierra", "siguieron", f)
            if _por_cohorte_roto(c):
                falla("las cohortes no suman el cuadre", "siguieron", f)
    for f, s in (doc.get("siguieron") or {}).items():
        pu = s.get("puente")
        if pu is not None and (pu["entradas"] - pu["salieron_primer_semestre"] - pu["sin_t1_otro"] != pu["base_modelo"] or pu["base_modelo"] != s["n"]):
            falla("el puente entre los ingresos y la base del modelo no suma", "siguieron", f)
    u = (doc.get("siguieron") or {}).get(UCN)
    if u is not None and u.get("sin_facultad") is not None and sum(x["n"] for x in doc.get("por_facultad") or []) + u["sin_facultad"] != u["n"]:
        falla("las facultades y «sin facultad» no suman n", "siguieron", UCN)
    for f, p in (doc.get("primer_semestre") or {}).items():
        if p.get("n_total") is not None and p["n_total"] - p["n"] != p.get("sin_ramos"):
            falla("los estudiantes sin ramos no cierran", "primer_semestre", f)
    return out


# ------------------------------------------------------------------------------------------ the model behind each block
BLOQUES_OBSERVADOS = ("trayectoria", "semestres", "ramos_reprobados", "cuellos_botella", "semestre_malla", "causales_programa", "tiempo_egreso")
BLOQUES_T1 = ("siguieron", "alcance", "perfil_ingreso", "primer_semestre")


def _anios(r: Optional[List[int]]) -> str:
    return "" if not r else (str(r[0]) if r[0] == r[1] else f"{r[0]}-{r[1]}")


def _anios_ventanas() -> str:
    from evaluation import vista_ramos as VR

    def texto(v):
        a, b = v[0][:4], v[1][:4]
        return a if a == b else f"{a}-{b}"
    return "; ".join(f"{'Prueba' if n == 'prueba' else 'Posterior'}: {texto(v)}" for n, v in VR.VENTANAS_ESPERADO.items())


def _poner_modelos(doc: Dict[str, Any]) -> None:
    """Adds ``modelo`` to every block (``None`` = observed only) and ``modelos`` to the two that use several; ``doc["modelos"]`` maps
    each block to its model (``por_facultad`` is a list: it has no room for the field), so one reader of the meta finds them all."""
    from evaluation import vista_modelo as VM

    c = doc["cohortes"]
    t1 = MVIS.modelo_visible("t1", 1, MODELO_T1, f"Prueba: cohortes {_anios(c.get('siguieron'))}".strip(": "), "esperado")
    t5 = MVIS.modelo_visible("t5", 2, MODELO_T5, f"Prueba: años {_anios(c.get('test_t5'))}".strip(": "), "esperado")
    t2 = MVIS.modelo_visible("t2", 0, MODELO_T2, _anios_ventanas(), "esperado", corte=MVIS.CORTE_ANTES_DEL_PERIODO)
    unico = {**{b: t1 for b in BLOQUES_T1}, "eliminados": t5, "ramos_esperado": t2}
    for b in BLOQUES_OBSERVADOS:
        MVIS.etiquetar(doc[b])
    for b, m in unico.items():
        MVIS.etiquetar(doc[b], m)
    senales = [MVIS.modelo_visible(t["tarea"], t["k"], t["modelo"], f"Prueba: muestra de {t['n_muestra']} casos", "esperado")
               for t in ((doc["senales"].get(UCN) or {}).get("tareas") or [])]
    pares = {(p["tarea"], p["k_antes"], p["k_despues"]): p for p in VM.PARES_ESPERAR}
    esperar = []
    for x in ((doc["esperar_semestre"].get(UCN) or {}).get("comparaciones") or []):
        p = pares[(x["tarea"], x["k_antes"], x["k_despues"])]
        esperar += [MVIS.modelo_visible(x["tarea"], k, p[col].split("__")[-1], "Prueba: cohortes de prueba de cada corte", "esperado")
                    for k, col in ((x["k_antes"], "col_antes"), (x["k_despues"], "col_despues"))]
    MVIS.etiquetar(doc["senales"], None, MVIS.distintos(senales))
    MVIS.etiquetar(doc["esperar_semestre"], None, MVIS.distintos(esperar))
    doc["modelos"] = {**{b: None for b in BLOQUES_OBSERVADOS}, **unico, "por_facultad": t1,
                      "senales": MVIS.distintos(senales), "esperar_semestre": MVIS.distintos(esperar)}


def _eliminados(t5: pd.DataFrame, base_causas: pd.DataFrame, primeras: pd.DataFrame, cierres: pd.DataFrame, matricula: Optional[pd.DataFrame],
                oficial: Optional[Mapping[str, Any]], filtros: List[str], codigos: List[str]) -> Dict[str, Any]:
    """Block "eliminados" of every filter: the model check by year (T5), the causes (one per episode, inherited) and the yearly figures
    (ACADEMIC eliminations: first academic elimination of each person, with the Banner enrollment of the year and the closures apart)."""
    a, b, c = trozos(t5, codigos), trozos(base_causas, codigos), trozos(primeras, codigos)
    cs = trozos(cierres, codigos) if "anio" in cierres else {}
    m = trozos(matricula, codigos) if matricula is not None else {}
    global_mat = personas_por_anio(matricula)
    vacio = primeras.iloc[0:0] if "anio" in primeras else pd.DataFrame({"anio": [], "persona_key": [], "grupo": []})
    out = {}
    for f in filtros:
        por_anio = (bloque_eliminados_anio(c.get(f, vacio), m.get(f), oficial, f, cs.get(f), global_mat if matricula is not None else None)
                    if "anio" in primeras else [])
        bloque = bloque_eliminados(bloque_anios(a[f]) if f in a else [],
                                   bloque_causales(b[f]["cod_causal"]) if f in b else None,
                                   None if "anio" in primeras else (bloque_totales(c[f]) if f in c else []), por_anio)
        if bloque is not None:
            out[f] = bloque
    return out


def _causales_programa(primeras: pd.DataFrame, cierres: pd.DataFrame, filtros: List[str], codigos: List[str], VE) -> Dict[str, Any]:
    """Rows are faculties under "Toda la UCN", programs under a faculty and the program itself under a program. Academic causes only; the
    administrative closures and ``otras`` of each row are its ``aparte``."""
    if "programa" not in primeras:
        primeras = primeras.assign(programa=primeras["cod_programa"])
    if "programa" not in cierres:
        cierres = cierres.assign(programa=cierres["cod_programa"])
    t = trozos(primeras, codigos)
    ta = trozos(cierres, codigos)
    out = {}
    for filtro in filtros:
        if filtro not in t:
            continue
        sub = ta.get(filtro, cierres.iloc[0:0])
        b = (VE.bloque_causales_programa(t[filtro], sub, por="facultad") if filtro == UCN
             else VE.bloque_causales_programa(t[filtro], sub))
        if b is not None:
            out[filtro] = b
    return out


def _anios_totales(causas: pd.DataFrame) -> Optional[List[int]]:
    a = [x["anio"] for x in bloque_totales(causas.loc[causas["periodo"] >= PERIODO_CAUSAL_DESDE] if "periodo" in causas else causas)]       # the history is not cut at the window: cut it here
    return [min(a), max(a)] if a else None


def _rango(s: pd.Series) -> Optional[List[int]]:
    return None if s.empty else [int(s.min()), int(s.max())]


# --------------------------------------------------------------------------------------------------- database
Q_T3 = """
WITH ult AS (SELECT DISTINCT ON (episodio_id) episodio_id, cod_estado, cod_causal FROM neural_core.evento_estado
             WHERE episodio_id IS NOT NULL AND NOT es_correccion_sistema AND periodo <= %s ORDER BY episodio_id, orden_canonico DESC)
SELECT s.episodio_id, s.cod_programa, p.nombre_programa AS programa, p.sede AS sede, s.cohorte_anio, s.periodo_admision, s.tiempo, s.causa, s.seguimiento_max,
       s.duracion_nominal AS duracion_nominal_sem, s.tiempo_titulacion, COALESCE(u.cod_estado = 'E', false) AS ultimo_e, u.cod_causal AS ultimo_causal,
       EXISTS (SELECT 1 FROM neural_mart.programa_traslados t
               WHERE t.origen_episodio_id IN (s.episodio_id, s.episodio_especialidad_id)
                 AND t.cuenta_abandono) AS cambio_programa,          -- the Plan Comun -> specialty choice is not a change (T4 rule)
       EXISTS (SELECT 1 FROM neural_core.episodio_programa e2 JOIN neural_core.programa p2 ON p2.cod_programa = e2.cod_programa
               WHERE e2.persona_key = s.persona_key AND p2.id_nivel = 1 AND e2.episodio_id <> s.episodio_id
                 AND e2.periodo_admision < s.periodo_admision) AS reingreso,
       EXISTS (SELECT 1 FROM neural_core.evento_estado e JOIN neural_meta.dic_estado de ON de.cod_estado = e.cod_estado
                 AND de.clase_estado = 'matricula' AND de.cod_estado <> 'J'
               JOIN neural_core.episodio_programa ep3 ON ep3.episodio_id = e.episodio_id
               JOIN neural_core.programa p3 ON p3.cod_programa = ep3.cod_programa
               WHERE ep3.persona_key = s.persona_key AND substr(e.periodo, 5, 2) = '10' AND substr(e.periodo, 1, 4)::int = s.cohorte_anio + 1
                 AND NOT e.es_correccion_sistema AND p3.id_nivel = 1 AND ep3.cod_admision NOT IN ('IN', 'PE', 'IE')) AS matriculado_siguiente,
       -- enrolled in the cut period (the parameter is CORTE_SEGUIMIENTO): the same enrollment as Q_MATRICULA (state of class matricula, never J "en trámite")
       EXISTS (SELECT 1 FROM neural_core.evento_estado em JOIN neural_meta.dic_estado dm ON dm.cod_estado = em.cod_estado
                 AND dm.clase_estado = 'matricula' AND dm.cod_estado <> 'J'
               WHERE em.episodio_id = s.episodio_id AND em.periodo = %s AND NOT em.es_correccion_sistema) AS matriculado_actual
FROM neural_mart.snapshot_t3 s LEFT JOIN ult u USING (episodio_id) LEFT JOIN neural_core.programa p ON p.cod_programa = s.cod_programa
WHERE s.k = 0
"""
# Banner enrollment at the same cut as the yearly eliminations: state of class ``matricula`` in the 1st semester (period YYYY10), same filters
# as ``Q_CAUSAS`` (undergraduate, same admission exclusions, no system correction). One row per (year, program, person). The state ``J``
# ("Matrícula en Trámite", a pending enrollment) is NOT an enrollment: with it the count is 15-19 % above SIES every year (2025: 13,380
# persons against 11,645), without it within 1-2 % (11,598 persons, 11,612 person-programs).
# enrollment of a calendar year = an enrollment state in ANY regular semester (10 or 20) of it; ``sem`` lets the SIES line (1st semester) be named
Q_MATRICULA = """
SELECT DISTINCT substr(e.periodo, 1, 4)::int AS anio, substr(e.periodo, 5, 2) AS sem, ep.cod_programa, ep.persona_key
FROM neural_core.evento_estado e
JOIN neural_meta.dic_estado de ON de.cod_estado = e.cod_estado AND de.clase_estado = 'matricula' AND de.cod_estado <> 'J'
JOIN neural_core.episodio_programa ep ON ep.episodio_id = e.episodio_id
JOIN neural_core.programa p ON p.cod_programa = ep.cod_programa
WHERE substr(e.periodo, 5, 2) IN ('10', '20') AND substr(e.periodo, 1, 4)::int BETWEEN %s AND %s AND e.periodo <= %s
  AND NOT e.es_correccion_sistema AND p.id_nivel = 1 AND ep.cod_admision NOT IN ('IN', 'PE', 'IE')
"""
# ``reingreso``: the person already entered another undergraduate program of the UCN earlier. SIES counts a person once per cohort (in the
# program of origin) while Neural counts every entry to a program, so this is a named part of the gap between both cohorts.
Q_T1 = ("SELECT s.episodio_id, s.cod_programa, s.cohorte_anio, s.continua, s.via_clase, s.tipo_colegio, s.pct_ponderado, s.reprobados, "
        "EXISTS (SELECT 1 FROM neural_core.episodio_programa e2 JOIN neural_core.programa p2 ON p2.cod_programa = e2.cod_programa "
        "WHERE e2.persona_key = s.persona_key AND p2.id_nivel = 1 AND e2.episodio_id <> s.episodio_id "
        "AND e2.periodo_admision < s.periodo_admision) AS reingreso "
        "FROM neural_mart.snapshot_t1 s "
        "WHERE s.k = 1 AND s.split = 'test' AND s.estado_muestra = 'observada' AND s.continua IS NOT NULL")
Q_T5 = "SELECT episodio_id, cod_programa, cohorte_anio, split, resultado, eliminacion_academica FROM neural_mart.snapshot_t45 WHERE k = 2"
# EVERY ``E`` state of the undergraduate episodes, with no lower bound: the yearly series counts the FIRST academic elimination of a person
# over their whole history, so the window of the view (``PERIODO_CAUSAL_DESDE`` .. ``PERIODO_TOTALES_HASTA``) is applied afterwards
Q_CAUSAS = """
SELECT DISTINCT e.episodio_id, ep.persona_key, e.periodo, e.cod_programa, p.nombre_programa AS programa, e.cod_causal
FROM neural_core.evento_estado e
JOIN neural_core.episodio_programa ep ON ep.episodio_id = e.episodio_id
JOIN neural_core.programa p ON p.cod_programa = ep.cod_programa
WHERE e.cod_estado = 'E' AND NOT e.es_correccion_sistema AND e.periodo <= %s
  AND p.id_nivel = 1 AND ep.cod_admision NOT IN ('IN', 'PE', 'IE')
"""
# aggregated evaluated attempts of the last five complete years by student program x course x curriculum semester of the
# student's own catalog; no NRC, section or teacher column is selected (P58 periods are not a failure count)
Q_RAMOS = """
SELECT i.cod_carrera AS cod_programa, i.codigo_asignatura AS codigo, m.semestre, count(*) AS intentos,
       count(*) FILTER (WHERE NOT i.aprobado_curricular) AS reprobados
FROM neural_core.intento_asignatura i
LEFT JOIN neural_core.asignatura_malla m ON m.cod_programa = i.cod_carrera AND m.catalogo = i.catalogo
     AND m.codigo_asignatura = i.codigo_asignatura
WHERE i.es_intento_evaluado AND i.periodo BETWEEN %s AND %s AND i.periodo NOT IN ('201920', '202010')
GROUP BY 1, 2, 3
"""
# evaluated attempts per T3 episode and regular period up to the cut (aggregates: the per-episode rows never leave the process); the window of
# the first year and the P58 exclusion are applied in ``_reprobacion_primer_anio``
Q_PRIMER_ANIO = """
SELECT i.episodio_id, i.periodo, count(*) AS intentos, count(*) FILTER (WHERE NOT i.aprobado_curricular) AS reprobados
FROM neural_core.intento_asignatura i
JOIN neural_mart.snapshot_t3 s ON s.episodio_id = i.episodio_id AND s.k = 0
WHERE i.es_intento_evaluado AND i.periodo <= %s AND substr(i.periodo, 5, 2) IN ('10', '20') AND i.periodo >= s.periodo_admision
GROUP BY 1, 2
"""
# the same attempts of the first-year frame, kept per course so the family of each one is read from the shared mapping
# (``features_ramos_basicos``); only the courses of the three families are selected
Q_PRIMER_ANIO_CURSOS = """
SELECT i.episodio_id, i.periodo, i.codigo_asignatura, count(*) AS intentos, count(*) FILTER (WHERE NOT i.aprobado_curricular) AS reprobados
FROM neural_core.intento_asignatura i
JOIN neural_mart.snapshot_t3 s ON s.episodio_id = i.episodio_id AND s.k = 0
WHERE i.es_intento_evaluado AND i.periodo <= %s AND substr(i.periodo, 5, 2) IN ('10', '20') AND i.periodo >= s.periodo_admision
  AND i.codigo_asignatura = ANY(%s)
GROUP BY 1, 2, 3
"""
# the same attempts, per course and with the program of the attempt, to classify each one by course type (``features_tipo_ramo``)
Q_PRIMER_ANIO_TIPOS = """
SELECT i.episodio_id, i.periodo, i.cod_carrera, i.codigo_asignatura, count(*) AS intentos, count(*) FILTER (WHERE NOT i.aprobado_curricular) AS reprobados
FROM neural_core.intento_asignatura i
JOIN neural_mart.snapshot_t3 s ON s.episodio_id = i.episodio_id AND s.k = 0
WHERE i.es_intento_evaluado AND i.periodo <= %s AND substr(i.periodo, 5, 2) IN ('10', '20') AND i.periodo >= s.periodo_admision
GROUP BY 1, 2, 3, 4
"""
Q_NOMBRES = """
SELECT DISTINCT ON (codigo_asignatura) codigo_asignatura AS codigo, nombre_asignatura AS nombre, depto, depto_desc
FROM neural_core.asignatura_malla ORDER BY codigo_asignatura, catalogo DESC
"""
Q_PRERREQ = ("SELECT cod_programa, catalogo, codigo_requisito, codigo_asignatura FROM neural_core.prerrequisito "
             "WHERE codigo_requisito IS NOT NULL")
Q_T2 = ("SELECT intento_id, cod_programa, codigo_asignatura, periodo, y FROM neural_mart.snapshot_t2 "
        "WHERE split IN ('test', 'posterior') AND periodo BETWEEN %s AND %s")


def _leer(conn, sql: str, params=None) -> pd.DataFrame:
    with conn.cursor() as cur:
        cur.execute(sql, params)
        d = pd.DataFrame(cur.fetchall(), columns=[c.name for c in cur.description])
    if "cod_programa" in d:
        d["cod_programa"] = d["cod_programa"].astype(object)
    return d


def preparar_t1(snap: pd.DataFrame, preds: Mapping[str, np.ndarray], programas: pd.DataFrame):
    d = snap.reset_index(drop=True)
    d = d.iloc[alinear(preds["episodio_test"], d)].reset_index(drop=True)
    d = poner_facultad(d, programas)
    y = (~d["continua"].astype(bool)).astype("int8").to_numpy()
    return d, y, preds[f"test__{MODELO_T1}"].astype("float64")


def preparar_t5(snap: pd.DataFrame, preds: Mapping[str, np.ndarray], programas: pd.DataFrame) -> pd.DataFrame:
    d = poner_facultad(snap.reset_index(drop=True), programas)
    d["p"] = np.nan
    test = d.index[(d["split"] == "test") & d["resultado"].isin(CLASES_T5)].to_numpy()
    sub = d.loc[test].reset_index(drop=True)
    pos = alinear(preds["episodio_id"], sub)
    d.loc[test[pos], "p"] = preds[f"T5__{MODELO_T5}"].astype("float64")
    return d


def construir(conn, artefactos: Path) -> Dict[str, Any]:
    programas = FA.cargar_programas(conn)
    t3 = poner_facultad(_leer(conn, Q_T3, (CORTE_SEGUIMIENTO, CORTE_SEGUIMIENTO)), programas)
    t3 = con_eliminado_academico(t3)
    t3["cambio_programa"] = t3["cambio_programa"].astype(bool)
    t3["reingreso"] = t3["reingreso"].astype(bool)
    t3["matriculado_siguiente"] = t3["matriculado_siguiente"].astype(bool)
    t3["matriculado_actual"] = t3["matriculado_actual"].astype(bool)
    z1 = np.load(artefactos / "preds" / "t1_k1.npz")
    t1, y1, p1 = preparar_t1(_leer(conn, Q_T1), {n: z1[n] for n in z1.files}, programas)
    z5 = np.load(artefactos / "preds" / "t45_k2_test.npz")
    t5 = preparar_t5(_leer(conn, Q_T5), {n: z5[n] for n in z5.files}, programas)
    causas = poner_facultad(sin_apto(_leer(conn, Q_CAUSAS, (PERIODO_ANUAL_HASTA,))), programas)
    matricula = poner_facultad(_leer(conn, Q_MATRICULA, (int(PERIODO_CAUSAL_DESDE[:4]), ANIO_PARCIAL, PERIODO_ANUAL_HASTA)), programas)
    from evaluation import vista_modelo as VM
    from evaluation import vista_oficial as VO

    primer_anio = _leer(conn, Q_PRIMER_ANIO, (CORTE_SEGUIMIENTO,))
    primer_anio_familias = _primer_anio_familias(conn)
    primer_anio_tipos, nombres_deptos = _primer_anio_tipos(conn)
    doc = construir_documento(t3, t1, y1, p1, t5, causas, **_entradas_nuevas(conn, artefactos, programas), programas=programas,
                              primer_anio=primer_anio, primer_anio_familias=primer_anio_familias,
                              primer_anio_tipos=primer_anio_tipos, nombres_deptos=nombres_deptos,
                              matricula=matricula, oficial=VO.cargar_oficial(artefactos),
                              senales=VM.calcular_senales(conn, artefactos, log=lambda m: print(m, flush=True)),
                              esperar_semestre=VM.calcular_esperar(conn, artefactos))
    doc["periodo_causales_desde"] = PERIODO_CAUSAL_DESDE
    return doc


def _primer_anio_familias(conn) -> pd.DataFrame:
    """First-year evaluated attempts per (episode, period, family) for ``bloque_generaciones``; the family of a course comes from the
    mapping of ``pipelines.snapshots.features_ramos_basicos`` (read from the grade history, as the model signals do)."""
    from pipelines.snapshots import features_ramos_basicos as RB
    from pipelines.snapshots.ramos_basicos import Q_DEPTOS_CONTEOS, Q_TITULOS_CONTEOS

    familia = RB.familia_por_curso(RB.departamento_por_curso(_leer(conn, Q_DEPTOS_CONTEOS.format(stg="neural_stg"))),
                                   _leer(conn, Q_TITULOS_CONTEOS.format(stg="neural_stg")))
    cursos = _leer(conn, Q_PRIMER_ANIO_CURSOS, (CORTE_SEGUIMIENTO, list(familia.index)))
    cursos["fam"] = cursos["codigo_asignatura"].map(familia)
    return cursos.groupby(["episodio_id", "periodo", "fam"], as_index=False)[["intentos", "reprobados"]].sum()


def agregar_primer_anio_tipos(cursos: pd.DataFrame, tabla: pd.DataFrame, deptos: pd.DataFrame) -> pd.DataFrame:
    """Per-course first-year attempts (``episodio_id``, ``periodo``, ``cod_carrera``, ``codigo_asignatura``, ``intentos``, ``reprobados``)
    -> ``episodio_id``, ``periodo``, ``grupo``, ``cod_depto``, ``intentos``, ``reprobados``: the group of each attempt comes from the
    (program, course) table of ``features_tipo_ramo`` and its department from ``deptos`` (``codigo_asignatura``, ``cod_depto``); the
    excluded courses (convalidations, no department) and the pairs outside the table are dropped."""
    from pipelines.snapshots import features_tipo_ramo as TR

    c = cursos.assign(grupo=TR.grupo_de_intentos(cursos, tabla))
    c = c.loc[c["grupo"].isin(TR.GRUPOS)]
    c = c.merge(deptos.drop_duplicates("codigo_asignatura")[["codigo_asignatura", "cod_depto"]], on="codigo_asignatura", how="left")
    return c.groupby(["episodio_id", "periodo", "grupo", "cod_depto"], as_index=False, dropna=False)[["intentos", "reprobados"]].sum()


def _primer_anio_tipos(conn):
    """``(first-year attempts per (episode, period, group, department), {cod_depto: name})`` from the course-type map of
    ``pipelines.snapshots.tipo_ramo`` (the same source as the model signals)."""
    from pipelines.snapshots import tipo_ramo as TRB

    mapa = TRB.construir_mapa(conn, {"core": "neural_core", "mart": "neural_mart", "meta": "neural_meta", "stg": "neural_stg"})
    cursos = _leer(conn, Q_PRIMER_ANIO_TIPOS, (CORTE_SEGUIMIENTO,))
    cursos["cod_carrera"] = cursos["cod_carrera"].astype(str)
    return agregar_primer_anio_tipos(cursos, mapa["tabla"], mapa["deptos"]), mapa["nombres"]


def _entradas_nuevas(conn, artefactos: Path, programas: pd.DataFrame) -> Dict[str, pd.DataFrame]:
    """Frames of the course blocks: aggregated attempts, failures versus expected and prerequisites."""
    from evaluation import vista_ramos as VR

    nombres = _leer(conn, Q_NOMBRES)
    ramos = _leer(conn, Q_RAMOS, (VR.VENTANA_DESDE, VR.VENTANA_HASTA)).merge(nombres, on="codigo", how="left")
    ramos["nombre"] = ramos["nombre"].fillna(ramos["codigo"])
    preds = {}
    for ventana, archivo in (("prueba", "t2_test.npz"), ("posterior", "t2_posterior.npz")):
        z = np.load(artefactos / "preds" / archivo)
        preds[ventana] = {"intento_id": z["intento_id"], MODELO_T2: z[MODELO_T2]}
    desde = min(v[0] for v in VR.VENTANAS_ESPERADO.values())
    hasta = max(v[1] for v in VR.VENTANAS_ESPERADO.values())
    esperado = VR.preparar_esperado(_leer(conn, Q_T2, (desde, hasta)), preds, MODELO_T2, nombres)
    return {"ramos": poner_facultad(ramos, programas), "esperado": poner_facultad(esperado, programas),
            "prerreq": _leer(conn, Q_PRERREQ)}


def resumen(doc: Mapping[str, Any]) -> str:
    lineas = [f"{b}: {len(doc[b])} filtros" for b in ("semestres", "siguieron", "eliminados", "alcance")]
    return ", ".join(lineas) + "".join("\n" + linea for linea in _titulares(doc))


def _titulares(doc: Mapping[str, Any]) -> List[str]:
    """One line per new block with its "Toda la UCN" headline (the first figure a reader meets)."""
    def uno(bloque: str):
        return (doc.get(bloque) or {}).get(UCN)

    out: List[str] = []
    b = uno("trayectoria")
    out.append("trayectoria: " + (f"cohortes {b['cohortes'][0]}-{b['cohortes'][1]}, n={b['n']}, " + ", ".join(f"{k}={v}" for k, v in b["embudo"].items())
                                  if b else "sin datos"))
    b = uno("perfil_ingreso")
    out.append("perfil_ingreso: " + (f"n={b['n']}, " + "; ".join(f"{x['dimension']}: {len(x['filas'])} grupos" for x in b["dimensiones"]) if b else "sin datos"))
    b = uno("primer_semestre")
    out.append("primer_semestre: " + ("; ".join(f"{f['reprobaciones']} reprob.: {f['pct_siguieron']:.0%} siguieron" if f["pct_siguieron"] is not None
                                              else f"{f['reprobaciones']} reprob.: n={f['n']}" for f in b["filas"]) if b else "sin datos"))
    b = uno("ramos_reprobados")
    out.append("ramos_reprobados: " + (f"{b['desde']}-{b['hasta']}, mayor tasa (desde {b.get('minimo_intentos')} inscripciones) "
                                       + (f"{b['por_tasa'][0]['nombre']} ({b['por_tasa'][0]['tasa']:.0%})" if b["por_tasa"] else "ninguno") + ", "
                                       f"mayor volumen {b['por_volumen'][0]['nombre']} ({b['por_volumen'][0]['reprobados']})" if b else "sin datos"))
    b = uno("ramos_esperado")
    out.append("ramos_esperado: " + ("; ".join(f"{v}: {w['ramos'][0]['nombre']} {w['ramos'][0]['diferencia']:+.0f} ({w['ramos'][0]['lo']:.0f} a {w['ramos'][0]['hi']:.0f})"
                                              for v, w in b["ventanas"].items() if w["ramos"]) if b else "sin datos"))
    b = uno("cuellos_botella")
    out.append("cuellos_botella: " + (f"{b['filas'][0]['nombre']} impacto {b['filas'][0]['impacto']} ({b['filas'][0]['reprobados']} x {b['filas'][0]['dependientes']})" if b else "sin datos"))
    b = uno("semestre_malla")
    out.append("semestre_malla: " + (", ".join(f"S{f['semestre']} {f['tasa']:.0%}" if f["tasa"] is not None else f"S{f['semestre']} sin tasa" for f in b["filas"]) if b else "sin datos"))
    b = uno("causales_programa")
    out.append("causales_programa: " + (f"{len(b['filas'])} facultades, total {sum(f['total'] for f in b['filas'])}" if b else "sin datos"))
    b = uno("tiempo_egreso")
    out.append("tiempo_egreso: " + (f"{len(b['filas'])} programas, n={b['n']}, egresados={b['egresados']}, sin duración={b['sin_duracion']['n']}" if b else "sin datos"))
    return out + _titulares_modelo(doc)


def _titulares_modelo(doc: Mapping[str, Any]) -> List[str]:
    out: List[str] = []
    b = (doc.get("senales") or {}).get(UCN)
    for t in (b["tareas"] if b else []):
        out.append(f"senales {t['tarea']} k={t['k']} {t['modelo']} (n={t['n_muestra']}): "
                   + "; ".join(f"{s['etiqueta']} {s['peso_pct']:.0f}%" for s in t["senales"]))
    b = (doc.get("esperar_semestre") or {}).get(UCN)
    if b:
        out.append("esperar_semestre: " + "; ".join(f"{c['tarea']} k{c['k_antes']}->k{c['k_despues']}: {c['de_cada_10_antes']} -> {c['de_cada_10_despues']} de cada 10"
                                                   for c in b["comparaciones"]))
    return out


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--artefactos", type=Path, default=RAIZ / "artefactos")
    args = parser.parse_args(argv)
    try:
        from pipelines.common.db import dev_connection

        with dev_connection() as conn:
            doc = construir(conn, args.artefactos)
        problemas = verificar_conciliacion(doc)
        if problemas:                                                                  # nothing is written when something does not add up
            print("ERROR: la conciliación falla:\n" + "\n".join(problemas), file=sys.stderr)
            return 1
        (args.artefactos / "vista_historica.json").write_text(
            json.dumps(sin_nan(doc), ensure_ascii=False, allow_nan=False, indent=1, default=int), encoding="utf-8")
        print(resumen(doc))
    except Exception as exc:  # no secrets in these messages
        print(f"ERROR: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
