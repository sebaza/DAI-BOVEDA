"""Direct teaching cost layer of DAI Quantum: annual cost per program, split into planta, otros and honorarios.

Pure numpy, no I/O, no database imports (it also runs in the browser, Pyodide). The mart document (``quantum_costos``, written by
``Redes/evaluation/quantum_costos.py``) holds, per program, the ``planta``, ``honorarios`` and ``otros`` amounts of the cost year and the students
of the base year (``n_base``). The cost of program ``p`` in year ``a`` is::

    costo[p, a] = planta[p] + otros[p]                                  # own fixed amounts: they do not follow enrolment
                + (planta_por_est[p] + otros_por_est[p]) * base[p, a]    # fixed amounts borrowed from a faculty/UCN rate: follow the BASE run only
                + honorarios_por_est[p] * matricula[p, a]                # fee: follows the enrolment of each run

``base`` is the enrolment of the base run, so a lever never moves a fixed part; ``matricula`` is that of the run being costed.

* A program with ``fuente == "programa"`` and ``n_base > 0`` has its own amounts; its fee is ``honorarios / n_base``.
* A program with ``fuente == "programa"`` and ``n_base == 0`` keeps its own planta and otros and borrows only the fee.
* A program ``sin_datos`` or absent: its zero amounts mean UNKNOWN, not free, so it borrows all three rates (``sum(.) / sum(n_base)``) of the
  programs with data of its faculty, else of the whole UCN. ``otros`` may be negative and is never clamped.

``investigacion`` is the part of ``planta`` the source marks as research: an "of which", already inside ``planta`` and never added again. It follows the
rules of ``planta`` (own amount, else a rate per BASE student). Older documents lack it, and that means UNKNOWN, not 0: if any program with data has
no ``investigacion``, the whole document has none (``None``).

``alinear`` returns ``None`` when no program has data at all. Amounts are annual pesos of the cost year, with no inflation adjustment. Costs are
internal: they never travel in the published package by default.

D142, stage 2: the two cost levers (``planta_academica``, ``honorarios_hora``) are percentages by year and program (``AjustesCostos``, ``(A, P)``, row 0
the cut year, always 0). ``planta_pct`` scales ``planta`` AND ``investigacion`` (research is a part of planta), ``honorarios_pct`` scales the fee, and
``otros`` never moves. The functions of this module take ``(A, P)`` arrays or ``(R + 1, A, P)`` ones (one row per realization, row 0 the expectation):
with the latter, ``matricula_base`` is the base run of the SAME realization.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Mapping, Sequence, Tuple

import numpy as np

from .finanzas import _CAMPO_COSTO, acumular
from .palancas import Escenario

_COMPONENTES = ("planta", "otros", "honorarios")
_TASAS = (*_COMPONENTES, "investigacion")


@dataclass(frozen=True, eq=False)
class Costos:
    """The cost document of one data version aligned to the engine's programs (row ``i`` is ``DatosMotor.programas[i]``), all arrays ``(P,)``.

    ``planta`` / ``otros``: own fixed annual amounts (0 for a program that borrows them); ``planta_por_est`` / ``otros_por_est``: borrowed fixed
    rate per BASE student; ``honorarios_por_est``: fee per enrolled student (own or borrowed); ``sin_datos``: the codes (engine order) that
    borrow a per-student rate."""

    version: str
    anio_base: int
    programas: Tuple[str, ...]
    planta: np.ndarray
    otros: np.ndarray
    planta_por_est: np.ndarray
    otros_por_est: np.ndarray
    honorarios_por_est: np.ndarray
    sin_datos: Tuple[str, ...] = ()
    # Research inside ``planta`` (own amount, borrowed rate per base student); both ``None`` when the document does not say.
    investigacion: np.ndarray | None = None
    investigacion_por_est: np.ndarray | None = None
    # Direct cost the document keeps outside the programs, by bucket (``comunes``, ``sin_repartir``, ``fuera_del_modelo``): planta + honorarios + otros of
    # each, never adding ``investigacion`` (already inside planta). Empty when the document has no buckets.
    no_asignado: Dict[str, float] = field(default_factory=dict)
    # Year the amounts are in (``meta.anio_costos``); ``None`` in documents that do not say (then ``anio_base`` is the year to show).
    anio_costos: int | None = None
    # D151: totals of the whole university by year (``meta.institucional.anios``, ascending): ``anio``, ``aranceles_pregrado``, ``aranceles_postgrado``,
    # ``afd``, ``fbd``, ``otros_ingresos``, ``ingresos``, ``costos``, ``honorarios``. ``None`` when the document does not carry them (older versions): the
    # financial health of the UCN and the AFD / FBD levers are then not offered.
    institucional: Tuple[Dict[str, float], ...] | None = None


@dataclass
class AjustesCostos:
    """The two cost levers by projected year and program, both ``(A, P)``: ``planta_pct`` (% of planta and of its research) and ``honorarios_pct`` (%
    of the fee). Row 0 is the cut year, which no lever touches."""

    planta_pct: np.ndarray
    honorarios_pct: np.ndarray


def resolver_costos(esc: Escenario, datos) -> AjustesCostos:
    """The cost levers of ``esc`` as adjustments, with the same scope, timing and summing rules (and range error) as the revenue levers
    (``finanzas.acumular``); the other levers are ignored. ``esc`` is assumed validated."""
    return AjustesCostos(**acumular(esc, datos, _CAMPO_COSTO))


def _tasas(entradas: Sequence[Mapping[str, Any]]) -> np.ndarray | None:
    """``[planta, otros, honorarios, investigacion]`` per student of a group (sum over sum of base students); ``None`` without students."""
    alumnos = sum(float(e.get("n_base") or 0.0) for e in entradas)
    if alumnos <= 0:
        return None
    return np.array([sum(float(e.get(c) or 0.0) for e in entradas) / alumnos for c in _TASAS])


def _no_asignado(meta: Mapping[str, Any]) -> Dict[str, float]:
    """Direct cost of each bucket of the document (planta + honorarios + otros; ``investigacion`` is already inside planta); ``{}`` without buckets."""
    return {str(b): float(sum(float((v or {}).get(c) or 0.0) for c in _COMPONENTES)) for b, v in (meta.get("buckets") or {}).items()}


CAMPOS_INSTITUCIONAL = ("aranceles_pregrado", "aranceles_postgrado", "afd", "fbd", "otros_ingresos", "ingresos", "costos", "honorarios")


def _institucional(meta: Mapping[str, Any]) -> Tuple[Dict[str, float], ...] | None:
    """The institutional totals of ``meta`` as ascending rows of finite floats (``anio`` an int); ``None`` when absent or malformed in any way."""
    anios = (meta.get("institucional") or {}).get("anios") if isinstance(meta.get("institucional"), Mapping) else None
    if not isinstance(anios, (list, tuple)) or not anios:
        return None
    filas: Dict[int, Dict[str, float]] = {}
    for f in anios:
        if not isinstance(f, Mapping):
            return None
        try:
            anio = int(f["anio"])
            valores = {c: float(f[c]) for c in CAMPOS_INSTITUCIONAL}
        except (KeyError, TypeError, ValueError):
            return None
        if isinstance(f["anio"], bool) or not all(np.isfinite(v) for v in valores.values()) or anio in filas:
            return None
        filas[anio] = {"anio": anio, **valores}
    return tuple(filas[a] for a in sorted(filas))


def alinear(docs: Sequence[Mapping[str, Any]], meta: Mapping[str, Any], datos) -> Costos | None:
    """Aligns the program documents to ``datos.programas`` (rules in the module docstring); ``None`` when no program has data of its own."""
    entradas: Dict[str, Mapping[str, Any]] = {str(d["cod_programa"]): d for d in docs}
    facultad_de = dict(zip(datos.programas, datos.facultad))

    def propia(e: Mapping[str, Any]) -> bool:
        return e.get("fuente") == "programa" and float(e.get("n_base") or 0.0) > 0

    con_datos = {c: e for c, e in entradas.items() if propia(e)}
    ucn = _tasas(list(con_datos.values()))
    if ucn is None:
        return None
    por_facultad: Dict[str, List[Mapping[str, Any]]] = {}
    for c, e in con_datos.items():
        por_facultad.setdefault(str(e.get("facultad") or facultad_de.get(c) or ""), []).append(e)

    p = len(datos.programas)
    planta, otros, t_planta, t_otros, t_hon, inv, t_inv = (np.zeros(p) for _ in range(7))
    con_inv = all(e.get("investigacion") is not None for e in entradas.values() if e.get("fuente") == "programa")
    sin_datos: List[str] = []
    for i, cod in enumerate(datos.programas):
        e = entradas.get(cod)
        if e is not None and propia(e):
            planta[i], otros[i] = float(e.get("planta") or 0.0), float(e.get("otros") or 0.0)
            t_hon[i] = float(e.get("honorarios") or 0.0) / float(e["n_base"])
            inv[i] = float(e.get("investigacion") or 0.0)
            continue
        sin_datos.append(cod)
        facultad = str((e or {}).get("facultad") or facultad_de.get(cod) or "")
        tasas = _tasas(por_facultad.get(facultad, []))
        tasas = ucn if tasas is None else tasas
        t_hon[i] = tasas[2]
        if e is not None and e.get("fuente") == "programa":  # n_base == 0: own fixed amounts are real, only the fee is borrowed
            planta[i], otros[i], inv[i] = (float(e.get(c) or 0.0) for c in ("planta", "otros", "investigacion"))
        else:
            t_planta[i], t_otros[i], t_inv[i] = tasas[0], tasas[1], tasas[3]
    return Costos(version=str(meta["version_datos"]), anio_base=int(meta["anio_base"]), programas=tuple(datos.programas), planta=planta, otros=otros,
                  planta_por_est=t_planta, otros_por_est=t_otros, honorarios_por_est=t_hon, sin_datos=tuple(sin_datos),
                  investigacion=inv if con_inv else None, investigacion_por_est=t_inv if con_inv else None, no_asignado=_no_asignado(meta),
                  anio_costos=None if meta.get("anio_costos") is None else int(meta["anio_costos"]), institucional=_institucional(meta))


def _factor(pct: np.ndarray | None) -> np.ndarray | float:
    return 1.0 if pct is None else 1.0 + np.asarray(pct, dtype=float) / 100.0


def componentes(costos: Costos, matricula: np.ndarray, matricula_base: np.ndarray | None = None, planta_pct: np.ndarray | None = None,
                honorarios_pct: np.ndarray | None = None) -> Dict[str, np.ndarray]:
    """``planta``, ``otros`` and ``honorarios`` by year and program, all ``(A, P)`` (or ``(R + 1, A, P)`` when the enrolments are): ``matricula`` is
    the enrolment of the run being costed, ``matricula_base`` that of the base run (default: the same; with realizations, that of the SAME one). The
    fee is the only part that follows ``matricula``. ``planta_pct`` / ``honorarios_pct`` (``(A, P)``, default ``None``: no lever) scale the whole
    planta (own and borrowed) and the fee; ``otros`` never moves."""
    m = np.asarray(matricula, dtype=float)
    b = m if matricula_base is None else np.asarray(matricula_base, dtype=float)
    return {"planta": (costos.planta[None, :] + costos.planta_por_est[None, :] * b) * _factor(planta_pct),
            "otros": costos.otros[None, :] + costos.otros_por_est[None, :] * b,
            "honorarios": costos.honorarios_por_est[None, :] * m * _factor(honorarios_pct)}


def costo(costos: Costos, matricula: np.ndarray, matricula_base: np.ndarray | None = None, planta_pct: np.ndarray | None = None,
          honorarios_pct: np.ndarray | None = None) -> np.ndarray:
    """Total cost by year and program (annual pesos): the sum of ``componentes`` (same shapes and arguments)."""
    c = componentes(costos, matricula, matricula_base, planta_pct, honorarios_pct)
    return c["planta"] + c["otros"] + c["honorarios"]


def investigacion(costos: Costos, matricula_base: np.ndarray, planta_pct: np.ndarray | None = None) -> np.ndarray | None:
    """Research inside ``planta`` by year and program, the same in every run unless ``planta_pct`` (a part of planta, it moves with it); ``None``
    when the document does not say."""
    if costos.investigacion is None or costos.investigacion_por_est is None:
        return None
    return (costos.investigacion[None, :] + costos.investigacion_por_est[None, :] * np.asarray(matricula_base, dtype=float)) * _factor(planta_pct)


def sin_datos_con_matricula(costos: Costos, *matriculas: np.ndarray) -> List[str]:
    """The codes of ``costos.sin_datos`` that have projected students (> 0) in some year of any of the ``(A, P)`` arrays."""
    con = np.zeros(len(costos.programas), dtype=bool)
    for m in matriculas:
        con |= (np.asarray(m, dtype=float) > 0).any(0)
    return [c for c in costos.sin_datos if con[costos.programas.index(c)]]
