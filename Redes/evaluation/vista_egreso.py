"""Exit blocks of the view "Lo que pasó": causes of elimination by program and time to graduate (egreso) by program.

* ``bloque_causales_programa``  eliminations of undergraduate episodes from ``PERIODO_CAUSAL_DESDE`` to ``PERIODO_TOTALES_HASTA``
  grouped as in P117. Rows are programs (faculties under "Toda la UCN"), every one with its exact total; each row lists the six
  causes of the P117 list with their exact count (no size-based «otros» row). ``anios`` repeats the rows for every calendar year with
  the unit of the yearly totals: one elimination per person and year (``una_por_persona_anio``).
* ``bloque_tiempo``  counts and shares of the episodes of the trajectory (same population as the funnel of ``trayectoria``, T3 k = 0)
  that graduated within the nominal duration, +1 and +2 years, inside the 7 years (14 semesters) from entry. A band that does not fit
  in the horizon for a program is left out and named in ``fuera_horizonte``. Every program with at least one episode is published;
  the episodes without a nominal duration are declared in ``sin_duracion``.
"""
from __future__ import annotations

from typing import Any, Dict, List, Optional

import pandas as pd

from evaluation.vista_historica import (GRUPOS_CAUSAL, HORIZONTE_SEM, PERIODO_CAUSAL_DESDE, PERIODO_TOTALES_HASTA, con_clase, grupo_causal)

REGLA_DURACION = ("Duración nominal = mayor semestre de la malla de cada generación; se cuentan los egresos dentro de los 7 años desde "
                  "el ingreso. «A tiempo» = egreso dentro de la duración; «+1» y «+2» = hasta 2 y 4 semestres más; los tramos que no caben "
                  "dentro de los 7 años quedan fuera del horizonte.")
SEDES = {1: "Antofagasta", 2: "Coquimbo"}                       # neural_core.programa.sede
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
    d = causas.loc[(causas["periodo"] >= PERIODO_CAUSAL_DESDE) & (causas["periodo"] <= PERIODO_TOTALES_HASTA)]
    persona = d["persona_key"] if "persona_key" in d else d["episodio_id"]
    d = d.assign(anio=d["periodo"].str[:4].astype(int), _persona=persona.to_numpy())
    d = d.sort_values("periodo", kind="stable").drop_duplicates(["_persona", "anio"], keep="last")
    return d.drop(columns="_persona")


def _filas_causales(d: pd.DataFrame, por: str) -> List[Dict[str, Any]]:
    clave = "facultad" if por == "facultad" else "cod_programa"
    out = []
    for k, g in d.groupby(clave, sort=True, dropna=False):
        nombres = g["programa"].dropna()
        nombre = str(k) if por == "facultad" or nombres.empty else str(nombres.iloc[0])
        out.append({"cod_programa": None if por == "facultad" else str(k), "programa": nombre, "total": int(len(g)),
                    "causales": _causales(_conteos(g))})
    return out


def bloque_causales_programa(causas: pd.DataFrame, por: str = "programa", anual: Optional[pd.DataFrame] = None) -> Optional[Dict[str, Any]]:
    """``{desde, hasta, nivel, filas: [{cod_programa, programa, total, causales}], anios: [{anio, total, filas}]}``; ``por="facultad"``
    makes each row a faculty.

    ``causas``: ``episodio_id, periodo, cod_programa, programa, facultad, cod_causal`` (one row per elimination). ``filas`` count one
    elimination per episode (inherited); ``anios`` count one per person and year, taken from ``anual`` (the part of
    ``una_por_persona_anio`` of the whole undergraduate frame that belongs to this filter; computed from ``causas`` when not given)."""
    d = una_por_episodio(causas)                                                   # one elimination per episode
    if d.empty:
        return None
    anual = una_por_persona_anio(causas) if anual is None else anual
    anios = [{"anio": int(a), "total": int(len(g)), "filas": _filas_causales(g, por)} for a, g in anual.groupby("anio", sort=True)]
    return {"desde": PERIODO_CAUSAL_DESDE, "hasta": PERIODO_TOTALES_HASTA, "nivel": por, "filas": _filas_causales(d, por), "anios": anios}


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
