"""Exit blocks of the view "Lo que pasó": causes of elimination by program and time to graduate (egreso) by program.

* ``bloque_causales_programa``  ACADEMIC eliminations of undergraduate persons from ``PERIODO_CAUSAL_DESDE`` to ``PERIODO_TOTALES_HASTA``
  grouped as in P117: a person counts once, in the year (and program) of their FIRST academic elimination ever
  (``primera_academica``). Rows are programs (faculties under "Toda la UCN"), every one with its exact total; each row lists the
  academic causes (they add up to its total) and, in ``aparte``, the administrative closures (no inscribe asignaturas, egresado sin
  titularse) and ``otras`` of the persons who are not in that year's academic total (``cierres_por_anio``). ``anios`` repeats the
  rows for every calendar year.
* ``bloque_tiempo``  counts and shares of the episodes of the trajectory (same population as the funnel of ``trayectoria``, T3 k = 0)
  that graduated within the nominal duration, +1 and +2 years, inside the 7 years (14 semesters) from entry. A band that does not fit
  in the horizon for a program is left out and named in ``fuera_horizonte``. Every program with at least one episode is published;
  the episodes without a nominal duration are declared in ``sin_duracion``.
* ``bloque_atraso``  the FULL distribution of the years of delay (0, 1, 2, ... up to the end of the follow-up) of every cohort,
  right-censored: a year of delay counts an episode only when its follow-up covers that whole year, so a cohort that is still being
  followed is never counted as "not graduated" for a year it has not lived yet. ``oportuna`` is the timely graduation: within the nominal
  duration plus one year (``PLAZO_OPORTUNA_SEM`` semesters).
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd

from evaluation.vista_historica import (GRUPOS_ACADEMICOS, GRUPOS_ADMINISTRATIVOS, GRUPOS_CAUSAL, HORIZONTE_SEM, PERIODO_ANUAL_HASTA,
                                        PERIODO_CAUSAL_DESDE, PERIODO_TOTALES_HASTA, anio_parcial, causales_de, con_clase, grupo_causal,
                                        periodos_cerrados_anio)

REGLA_DURACION = ("Duración nominal = mayor semestre de la malla de cada generación; se cuentan los egresos dentro de los 7 años desde "
                  "el ingreso. «A tiempo» = egreso dentro de la duración; «+1» y «+2» = hasta 2 y 4 semestres más; los tramos que no caben "
                  "dentro de los 7 años quedan fuera del horizonte.")
SEDES = {1: "Antofagasta", 2: "Coquimbo"}                       # neural_core.programa.sede
PLAZO_OPORTUNA_SEM = 2                                          # timely graduation = nominal duration + 1 year = 2 more semesters
REGLA_ATRASO = ("Años de atraso = años completos después de la duración nominal de la malla (0: dentro de la duración; 1: hasta 2 semestres "
                "más; 2: hasta 4 más; y así hasta donde llega el seguimiento). Cada año de atraso cuenta solo a los ingresos con seguimiento "
                "completo hasta el final de ese año; los que aún no lo cumplen no se cuentan como «no egresados». Los semestres son "
                "regulares desde el ingreso (una interrupción también cuenta). Titulación oportuna: duración nominal más 1 año.")
TRAMOS = (("a_tiempo", 0), ("mas_1", 2), ("mas_2", 4))        # band name and semesters added to the nominal duration (cumulative limit)


def _conteos(g: pd.DataFrame) -> Dict[str, int]:
    grupos = g["cod_causal"].map(grupo_causal).value_counts()
    return {k: int(grupos.get(k, 0)) for k in GRUPOS_CAUSAL}


def _causales(conteos: Dict[str, int]) -> List[Dict[str, Any]]:
    return [{"grupo": k, "etiqueta": GRUPOS_CAUSAL[k][0], "n": n} for k, n in conteos.items()]


def una_por_episodio(causas: pd.DataFrame) -> pd.DataFrame:
    """The eliminations of the window ``PERIODO_CAUSAL_DESDE`` .. ``PERIODO_TOTALES_HASTA``, one per episode (the last one). Every
    cause table of the view starts from this frame so two blocks about the same topic can never differ by a window or a duplicate."""
    d = causas.loc[(causas["periodo"] >= PERIODO_CAUSAL_DESDE) & (causas["periodo"] <= PERIODO_TOTALES_HASTA)]
    return d.sort_values("periodo").drop_duplicates("episodio_id", keep="last")


def una_por_persona_anio(causas: pd.DataFrame) -> pd.DataFrame:
    """The eliminations of the window ``PERIODO_CAUSAL_DESDE`` .. ``PERIODO_TOTALES_HASTA``, one per ``(person, calendar year)``: the
    last one of the year, with its ``anio``. A person eliminated twice in one year (two episodes or two programs) counts once. Compute
    it ONCE over the whole undergraduate frame and filter afterwards, so the rows of the programs add up to their faculty and the
    faculties to the UCN. The person is ``persona_key`` (frames only, never published); without it the episode stands in."""
    d = causas.loc[(causas["periodo"] >= PERIODO_CAUSAL_DESDE) & (causas["periodo"] <= PERIODO_ANUAL_HASTA)]
    persona = d["persona_key"] if "persona_key" in d else d["episodio_id"]
    d = d.assign(anio=d["periodo"].str[:4].astype(int), _persona=persona.to_numpy())
    d = d.sort_values("periodo", kind="stable").drop_duplicates(["_persona", "anio"], keep="last")
    return d.drop(columns="_persona")


def _persona(d: pd.DataFrame) -> pd.Series:
    """The person of every row (``persona_key``; the episode stands in for it when absent). Frames only, never published."""
    return d["persona_key"] if "persona_key" in d else d["episodio_id"]


def primera_academica(historia: pd.DataFrame) -> pd.DataFrame:
    """The FIRST academic elimination (groups ``GRUPOS_ACADEMICOS``) of every person over their WHOLE history, with its ``anio`` and
    ``grupo``: one row per person, in the program where it happened. ``historia``: every ``E`` state of the undergraduate episodes
    (``episodio_id``, ``periodo``, ``cod_programa``, ``programa``, ``facultad``, ``cod_causal`` and ``persona_key``), NOT cut at the
    published window: someone eliminated academically in 2012 is not a 2023 elimination. Within one period the smaller causal code
    wins, so the choice never depends on row order. The caller keeps the years of the published window."""
    d = historia.assign(grupo=historia["cod_causal"].map(grupo_causal))
    d = d.loc[d["grupo"].isin(GRUPOS_ACADEMICOS)]
    d = d.assign(persona_key=_persona(d).to_numpy(), anio=d["periodo"].str[:4].astype(int))
    d = d.sort_values(["periodo", "cod_causal"], kind="stable").drop_duplicates("persona_key", keep="first")
    return d.reset_index(drop=True)


def cierres_por_anio(historia: pd.DataFrame, primeras: pd.DataFrame) -> pd.DataFrame:
    """The administrative closures (``GRUPOS_ADMINISTRATIVOS``) and the ``otras`` causes of the published window, one row per
    ``(person, year, tipo)`` (``tipo`` is ``administrativo`` or ``otras``; the last event of the year decides the ``grupo``), WITHOUT
    the persons who are in the academic numerator of that year (``primeras``): a figure apart, never a rate. Computed once over the whole
    undergraduate frame and filtered afterwards, so programs add up to their faculty and faculties to the UCN."""
    d = historia.loc[(historia["periodo"] >= PERIODO_CAUSAL_DESDE) & (historia["periodo"] <= PERIODO_ANUAL_HASTA)]
    d = d.assign(grupo=d["cod_causal"].map(grupo_causal))
    d = d.loc[d["grupo"].isin(GRUPOS_ADMINISTRATIVOS + ("otras",))]
    d = d.assign(persona_key=_persona(d).to_numpy(), anio=d["periodo"].str[:4].astype(int),
                 tipo=np.where(d["grupo"].isin(GRUPOS_ADMINISTRATIVOS), "administrativo", "otras"))
    if len(primeras):
        en_numerador = set(zip(primeras["persona_key"], primeras["anio"]))
        d = d.loc[[(p, a) not in en_numerador for p, a in zip(d["persona_key"], d["anio"])]]
    d = d.sort_values("periodo", kind="stable").drop_duplicates(["persona_key", "anio", "tipo"], keep="last")
    return d.reset_index(drop=True)


APARTE = GRUPOS_ADMINISTRATIVOS + ("otras",)


def _filas_causales(academicas: pd.DataFrame, cierres: pd.DataFrame, por: str) -> List[Dict[str, Any]]:
    clave = "facultad" if por == "facultad" else "cod_programa"
    claves = sorted({k for d in (academicas, cierres) if len(d) for k in d[clave].dropna().unique()})
    out = []
    for k in claves:
        a, c = academicas.loc[academicas[clave] == k] if len(academicas) else academicas, cierres.loc[cierres[clave] == k] if len(cierres) else cierres
        nombres = pd.concat([a["programa"], c["programa"]]).dropna() if "programa" in a and "programa" in c else pd.Series([], dtype=object)
        nombre = str(k) if por == "facultad" or nombres.empty else str(nombres.iloc[0])
        out.append({"cod_programa": None if por == "facultad" else str(k), "programa": nombre, "total": int(len(a)),
                    "causales": causales_de(a["grupo"], GRUPOS_ACADEMICOS), "aparte": causales_de(c["grupo"], APARTE)})
    return out


def bloque_causales_programa(primeras: pd.DataFrame, cierres: pd.DataFrame, por: str = "programa") -> Optional[Dict[str, Any]]:
    """``{desde, hasta, nivel, filas: [{cod_programa, programa, total, causales, aparte}], anios: [{anio, total, filas}]}``; ``por="facultad"``
    makes each row a faculty. ``None`` when the filter has no academic elimination in the window.

    ``primeras``: ``primera_academica`` of this filter (``anio``, ``grupo``, ``cod_programa``, ``programa``, ``facultad``); only the years of
    the window ``PERIODO_CAUSAL_DESDE`` .. ``PERIODO_ANUAL_HASTA`` count (the last year, 2026, is partial: its ``anios`` entry carries
    ``parcial`` and ``periodos_cerrados`` and is left out of the whole-period ``filas``). ``cierres``: ``cierres_por_anio`` of the filter. In every row
    ``causales`` are the academic groups (they add up to ``total``) and ``aparte`` the administrative closures and ``otras`` of the persons
    who are not in that year's academic total; ``filas`` adds the years of the window (a person apart may repeat in different years)."""
    desde, hasta = int(PERIODO_CAUSAL_DESDE[:4]), int(PERIODO_ANUAL_HASTA[:4])
    d = primeras.loc[(primeras["periodo"] >= PERIODO_CAUSAL_DESDE) & (primeras["periodo"] <= PERIODO_ANUAL_HASTA)] if len(primeras) else primeras
    if d.empty:
        return None
    c = cierres.loc[(cierres["anio"] >= desde) & (cierres["anio"] <= hasta)] if len(cierres) else cierres
    anios = [{"anio": int(a), "total": int(len(g)), "parcial": anio_parcial(int(a)), "periodos_cerrados": periodos_cerrados_anio(int(a)),
              "filas": _filas_causales(g, c.loc[c["anio"] == a] if len(c) else c, por)}
             for a, g in d.groupby("anio", sort=True)]
    # the whole-period rows (``filas``) cover the FULL years only: a partial year is never added into a period total
    completos = d.loc[~d["anio"].map(anio_parcial)]
    cc = c.loc[~c["anio"].map(anio_parcial)] if len(c) else c
    return {"desde": PERIODO_CAUSAL_DESDE, "hasta": PERIODO_TOTALES_HASTA, "nivel": por, "filas": _filas_causales(completos, cc, por), "anios": anios}


def _pct_acumulado(egr: int, n: int) -> Optional[float]:
    """Cumulative share of the episodes that graduated; ``None`` for an empty group."""
    return egr / n if n else None


def bloque_tiempo(d: pd.DataFrame) -> Optional[Dict[str, Any]]:
    """``{regla_duracion, horizonte_sem, n, egresados, sin_duracion: {n, egresados}, filas}``; ``None`` when there are no episodes.

    ``d``: the episodes of the trajectory (``cod_programa``, ``programa``, ``duracion_nominal_sem``, ``tiempo`` and ``clase``, or the
    columns that ``clasificar`` needs). A row per program: ``n`` episodes with duration, ``egresados`` (class ``egresado``, inside the
    horizon) split in the bands ``a_tiempo`` (up to the duration), ``mas_1`` (up to +2 semesters), ``mas_2`` (up to +4) and ``despues``
    (the rest). A band is shown only when ``max(duration of the row) + extra <= HORIZONTE_SEM``; otherwise its count and share are
    ``None`` and its name goes in ``fuera_horizonte`` (and the episodes of that band fall in ``despues``). ``pct_*`` are cumulative
    shares of ``n``. The duration is the one of the episode's own curriculum; the row shows the most frequent one of the program."""
    if d.empty:
        return None
    d = con_clase(d)
    egr = d["clase"] == "egresado"
    con = d["duracion_nominal_sem"].notna()
    filas = []
    for k, g in d.loc[con].groupby("cod_programa", sort=True):
        n = int(len(g))
        dur, t = g["duracion_nominal_sem"], g["tiempo"]
        e = g["clase"] == "egresado"
        fila: Dict[str, Any] = {"cod_programa": str(k), "programa": str(g["programa"].iloc[0]), "n": n,
                                "duracion_nominal_sem": int(dur.mode().min()), "egresados": int(e.sum()),
                                "sede": SEDES.get(int(g["sede"].iloc[0])) if "sede" in g and pd.notna(g["sede"].iloc[0]) else None}
        mostrados, fuera, acumulado, previo = 0, [], 0, dur * 0
        for nombre, extra in TRAMOS:
            limite = dur + extra
            cuenta = int((e & (t > previo) & (t <= limite)).sum())
            previo = limite
            if float(dur.max()) + extra <= HORIZONTE_SEM:
                acumulado += cuenta
                mostrados += cuenta
                fila[nombre], fila["pct_" + nombre] = cuenta, _pct_acumulado(acumulado, n)
            else:
                fila[nombre], fila["pct_" + nombre] = None, None
                fuera.append(nombre)
        fila["despues"] = fila["egresados"] - mostrados
        fila["fuera_horizonte"] = fuera
        filas.append(fila)
    return {"regla_duracion": REGLA_DURACION, "horizonte_sem": HORIZONTE_SEM, "n": int(len(d)), "egresados": int(egr.sum()),
            "sin_duracion": {"n": int((~con).sum()), "egresados": int((egr & ~con).sum())}, "filas": filas}


def bloque_atraso(d: pd.DataFrame) -> Optional[Dict[str, Any]]:
    """``{regla, plazo_oportuna_sem, n, sin_duracion, cohortes, filas, oportuna}``; ``None`` when there are no episodes.

    ``d``: the episodes of EVERY cohort (``duracion_nominal_sem``, ``tiempo``, ``causa`` (1 = egress), ``seguimiento_max`` and, for the
    cohort range, ``cohorte_anio``). Year of delay ``j`` is the band ``(duracion + 2 (j - 1), duracion + 2 j]`` semesters since entry
    (``j = 0``: up to the duration). A row per ``j`` while at least one episode has its follow-up covering the end of the band
    (``seguimiento_max >= duracion + 2 j``): ``observados`` (episodes with that follow-up), ``egresados`` (graduated inside the band, among
    them), ``hasta_aqui`` (graduated up to the end of the band) and their shares, ``sin_seguimiento`` (episodes with a duration that do
    not live that year yet: neither graduated nor "not graduated") and the ``cohortes`` range of the observed. ``oportuna``: the row of
    ``j = 1`` seen as the timely graduation (within the duration plus ``PLAZO_OPORTUNA_SEM``), ``None`` when no episode covers it.
    Aggregates only."""
    if d.empty:
        return None
    con = d["duracion_nominal_sem"].notna()
    g = d.loc[con]
    out: Dict[str, Any] = {"regla": REGLA_ATRASO, "plazo_oportuna_sem": PLAZO_OPORTUNA_SEM, "n": int(len(g)),
                           "sin_duracion": int((~con).sum()), "cohortes": None, "filas": [], "oportuna": None}
    if g.empty:
        return out
    dur = g["duracion_nominal_sem"].to_numpy("float64")
    t = g["tiempo"].to_numpy("float64")
    seg = g["seguimiento_max"].to_numpy("float64")
    egr = g["causa"].to_numpy("float64") == 1
    coh = g["cohorte_anio"].to_numpy("int64") if "cohorte_anio" in g else None
    if coh is not None:
        out["cohortes"] = [int(coh.min()), int(coh.max())]
    n = len(g)
    for j in range(0, int(np.floor((seg - dur).max() / 2)) + 1):
        fin = dur + 2 * j
        obs = seg >= fin
        if not obs.any():
            break
        banda = egr & (t <= fin) & (t > fin - 2 if j > 0 else True)
        hasta = egr & (t <= fin)
        no, e, h = int(obs.sum()), int((obs & banda).sum()), int((obs & hasta).sum())
        out["filas"].append({"anios": j, "observados": no, "egresados": e, "hasta_aqui": h, "pct": _pct_acumulado(e, no),
                             "pct_acumulado": _pct_acumulado(h, no), "sin_seguimiento": int(n - no),
                             "cohortes": [int(coh[obs].min()), int(coh[obs].max())] if coh is not None else None})
    uno = next((f for f in out["filas"] if f["anios"] == PLAZO_OPORTUNA_SEM // 2), None)
    if uno is not None:
        out["oportuna"] = {"plazo_sem": PLAZO_OPORTUNA_SEM, "observados": uno["observados"], "egresados": uno["hasta_aqui"],
                           "pct": uno["pct_acumulado"]}
    return out
