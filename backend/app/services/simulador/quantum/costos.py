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
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Mapping, Sequence, Tuple

import numpy as np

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


def _tasas(entradas: Sequence[Mapping[str, Any]]) -> np.ndarray | None:
    """``[planta, otros, honorarios, investigacion]`` per student of a group (sum over sum of base students); ``None`` without students."""
    alumnos = sum(float(e.get("n_base") or 0.0) for e in entradas)
    if alumnos <= 0:
        return None
    return np.array([sum(float(e.get(c) or 0.0) for e in entradas) / alumnos for c in _TASAS])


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
                  investigacion=inv if con_inv else None, investigacion_por_est=t_inv if con_inv else None)


def componentes(costos: Costos, matricula: np.ndarray, matricula_base: np.ndarray | None = None) -> Dict[str, np.ndarray]:
    """``planta``, ``otros`` and ``honorarios`` by year and program, all ``(A, P)``: ``matricula`` is the enrolment of the run being costed,
    ``matricula_base`` that of the base run (default: the same). The fee is the only part that follows ``matricula``."""
    m = np.asarray(matricula, dtype=float)
    b = m if matricula_base is None else np.asarray(matricula_base, dtype=float)
    return {"planta": costos.planta[None, :] + costos.planta_por_est[None, :] * b,
            "otros": costos.otros[None, :] + costos.otros_por_est[None, :] * b,
            "honorarios": costos.honorarios_por_est[None, :] * m}


def costo(costos: Costos, matricula: np.ndarray, matricula_base: np.ndarray | None = None) -> np.ndarray:
    """Total cost by year and program ``(A, P)`` (annual pesos): the sum of ``componentes``."""
    c = componentes(costos, matricula, matricula_base)
    return c["planta"] + c["otros"] + c["honorarios"]


def investigacion(costos: Costos, matricula_base: np.ndarray) -> np.ndarray | None:
    """Research inside ``planta`` by year and program ``(A, P)``, the same in every run; ``None`` when the document does not say."""
    if costos.investigacion is None or costos.investigacion_por_est is None:
        return None
    return costos.investigacion[None, :] + costos.investigacion_por_est[None, :] * np.asarray(matricula_base, dtype=float)


def sin_datos_con_matricula(costos: Costos, *matriculas: np.ndarray) -> List[str]:
    """The codes of ``costos.sin_datos`` that have projected students (> 0) in some year of any of the ``(A, P)`` arrays."""
    con = np.zeros(len(costos.programas), dtype=bool)
    for m in matriculas:
        con |= (np.asarray(m, dtype=float) > 0).any(0)
    return [c for c in costos.sin_datos if con[costos.programas.index(c)]]
