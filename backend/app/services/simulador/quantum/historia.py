"""Historical references and observed range of the effect levers (D139). DB-free: numpy only, so it runs in the browser (Pyodide) too.

The input is the ``historia`` row of the data version (``Redes/evaluation/quantum_tasas.historia``): per program and faculty, the yearly raw measures
and the same measures pooled over the engine window (``agrupada``). The engine never uses the yearly level (its own rates are shrunk toward the
faculty); it uses the DEVIATION of each year from the pooled measure, on its own base:

* ``retencion_primer_anio`` and ``egreso_oportuno``: yearly minus pooled, in percentage points.
* ``salida_posterior``: yearly over pooled minus one, in percent (the unit of the lever).

A year with fewer than ``MIN_N`` people does not count. A program with fewer than ``MIN_ANIOS`` valid years uses its faculty's deviations. The
pandemic years (``ANIOS_PANDEMIA``) stay in the band but are left out of the references (``mejor`` / ``peor`` / ``reciente``), which exist only for
``retencion_primer_anio`` and ``salida_posterior``.
"""
from __future__ import annotations

from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np

MIN_N = 30
MIN_ANIOS = 3
ULTIMOS_ANIOS = 3
ANIOS_PANDEMIA = (2020, 2021)
REFERENCIAS = ("mejor", "peor", "reciente")
CON_REFERENCIA = ("retencion_primer_anio", "salida_posterior")
CON_HISTORIA = ("retencion_primer_anio", "salida_posterior", "egreso_oportuno")
_CAMPO = {"retencion_primer_anio": "retencion", "egreso_oportuno": "egreso_oportuno"}


def _serie(entidad: Optional[Mapping[str, Any]], tipo: str) -> List[Dict[str, Any]]:
    """Deviation of every valid year of a program or faculty entry: ``[{"anio", "valor", "pandemia"}]`` ordered by year."""
    if not entidad:
        return []
    agrupada = entidad.get("agrupada") or {}
    filas: List[Dict[str, Any]] = []
    if tipo == "salida_posterior":
        ref = agrupada.get("salida_posterior")
        if not ref:
            return []
        for f in entidad.get("salida") or []:
            if f.get("tasa") is None or int(f.get("n_riesgo") or 0) < MIN_N:
                continue
            filas.append({"anio": int(f["anio"]), "valor": (float(f["tasa"]) / float(ref) - 1.0) * 100.0})
    else:
        campo = _CAMPO[tipo]
        ref = agrupada.get(campo)
        if ref is None:
            return []
        for f in entidad.get("cohortes") or []:
            if f.get(campo) is None or int(f.get("n") or 0) < MIN_N:
                continue
            filas.append({"anio": int(f["anio"]), "valor": (float(f[campo]) - float(ref)) * 100.0})
    return [{**f, "pandemia": f["anio"] in ANIOS_PANDEMIA} for f in sorted(filas, key=lambda f: f["anio"])]


def desviaciones(historia: Optional[Mapping[str, Any]], cod: str, facultad: str, tipo: str) -> List[Dict[str, Any]]:
    """Deviations by year of program ``cod`` for lever ``tipo`` (units of the lever: pp or %), its faculty's when it has fewer than ``MIN_ANIOS``
    valid years (or is not in the history). Empty without history."""
    if not historia:
        return []
    propia = _serie((historia.get("programas") or {}).get(str(cod)), tipo)
    if len(propia) >= MIN_ANIOS:
        return propia
    de_facultad = _serie((historia.get("facultades") or {}).get(str(facultad)), tipo)
    return de_facultad or propia


def referencia(serie: Sequence[Mapping[str, Any]], tipo: str, cual: str) -> Optional[float]:
    """The reference ``cual`` of a deviation series, without the pandemic years; ``None`` when no other year is left. ``mejor`` is the highest
    retention deviation and the lowest later-exit one; ``peor`` the opposite; ``reciente`` the mean of the last ``ULTIMOS_ANIOS`` years."""
    validos = [f for f in serie if not f["pandemia"]]
    if not validos:
        return None
    valores = [float(f["valor"]) for f in validos]
    if cual == "reciente":
        return float(np.mean(valores[-ULTIMOS_ANIOS:]))
    arriba = (cual == "mejor") == (tipo == "retencion_primer_anio")
    return max(valores) if arriba else min(valores)


def _con_facultad(historia: Mapping[str, Any], cod: str, facultad: str, tipo: str, cual: str) -> Optional[float]:
    """Reference of a program; when its own series has no usable year, its faculty's."""
    v = referencia(desviaciones(historia, cod, facultad, tipo), tipo, cual)
    if v is None:
        v = referencia(_serie((historia.get("facultades") or {}).get(str(facultad)), tipo), tipo, cual)
    return v


def valores_por_programa(historia: Optional[Mapping[str, Any]], motor, tipo: str, cual: str) -> Tuple[np.ndarray, List[str]]:
    """``(value per program of the engine, codes without a usable history)`` of reference ``cual`` for lever ``tipo``; a program without any
    usable year gets 0 (no change)."""
    valores = np.zeros(len(motor.programas))
    sin: List[str] = []
    for i, (cod, fac) in enumerate(zip(motor.programas, motor.facultad)):
        v = _con_facultad(historia or {}, cod, fac, tipo, cual)
        if v is None:
            sin.append(cod)
        else:
            valores[i] = v
    return valores, sin


def _pesos(ingresos_base: np.ndarray, idx: np.ndarray) -> np.ndarray:
    w = np.asarray(ingresos_base, dtype=float)[idx]
    return w if w.sum() > 0 else np.ones(len(idx))


def _media(valores: Sequence[float], pesos: Sequence[float]) -> float:
    """Weighted mean; the plain mean when every weight is 0 (programs without base entrants)."""
    return float(np.average(valores, weights=pesos)) if sum(pesos) > 0 else float(np.mean(valores))


def franja(historia: Optional[Mapping[str, Any]], motor, ingresos_base: np.ndarray, idx: np.ndarray, tipo: str) -> Optional[Dict[str, Any]]:
    """Observed range of lever ``tipo`` in the programs ``idx``: the entrant-weighted mean, per year, of the deviations of the programs that have
    that year. ``{"minimo", "maximo", "desde", "hasta", "anios": [{"anio", "valor", "pandemia"}], "poco_firme", "referencias"}`` (min and max over
    every year, pandemic included; ``referencias`` = the entrant-weighted mean of the programs' ``mejor`` / ``peor`` / ``reciente``, ``None`` for
    ``egreso_oportuno``); ``None`` without usable history in the scope."""
    if not historia or tipo not in CON_HISTORIA:
        return None
    idx = np.asarray(idx, dtype=np.int64)
    w = _pesos(ingresos_base, idx)
    por_anio: Dict[int, List[Tuple[float, float]]] = {}
    for peso, i in zip(w, idx):
        for f in desviaciones(historia, motor.programas[i], motor.facultad[i], tipo):
            por_anio.setdefault(int(f["anio"]), []).append((float(peso), float(f["valor"])))
    if not por_anio:
        return None
    anios = [{"anio": a, "valor": _media([v for _, v in x], [p for p, _ in x]),
              "pandemia": a in ANIOS_PANDEMIA} for a, x in sorted(por_anio.items())]
    valores = [f["valor"] for f in anios]
    referencias = None
    if tipo in CON_REFERENCIA:
        medias: Dict[str, float] = {}
        for cual in REFERENCIAS:
            pares = [(float(p), v) for p, i in zip(w, idx) if (v := _con_facultad(historia, motor.programas[i], motor.facultad[i], tipo, cual)) is not None]
            if not pares:
                medias = {}
                break
            medias[cual] = _media([v for _, v in pares], [p for p, _ in pares])
        referencias = medias or None
    return {"minimo": min(valores), "maximo": max(valores), "desde": anios[0]["anio"], "hasta": anios[-1]["anio"], "anios": anios,
            "poco_firme": tipo == "egreso_oportuno", "referencias": referencias}
