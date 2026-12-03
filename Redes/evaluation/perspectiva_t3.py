"""Yearly outlook of the CURRENT students from the competing-risk curves of the kept T3 models (graduation ``F1``, exit ``F2``, still at risk ``S``).

The models give, for each student at the cut ``k`` of their cohort, the cumulative incidence of graduating (``F1``) and of leaving (``F2``,
elimination included: T3 does not separate it) at every regular semester after the cut, ``u = 1 .. 20 - k`` (``u = slot - k``; slot 1 is the
admission semester). The students shown here are current at the close (``corte``), so what already happened up to the close is known: the
probabilities are CONDITIONED on being at risk at the close, ``(F(u) - F(u0)) / S(u0)`` with ``u0`` the semesters from the cut to the close.
At the end of calendar year ``Y`` (period ``Y20``, the second semester) each student is graduated, gone or still studying with probabilities
that add up to 1. Nothing is predicted beyond slot 20: a year whose end is later is ``NaN``, never extrapolated.
"""
from __future__ import annotations

from typing import Dict, Iterable, Mapping, Sequence

import numpy as np

from evaluation import recalibracion_t3 as RT
from pipelines.snapshots import rules as R

EPS = 1e-6                      # floor of the survival at the close: a student with no risk left cannot divide by zero


def _al(F: np.ndarray, u: np.ndarray, relleno: float) -> np.ndarray:
    """Value of the curve after ``u`` semesters (``u = 0``: ``relleno``, nothing has happened yet); ``u`` is clipped into ``[0, U]``."""
    n, U = F.shape
    ancho = np.concatenate([np.full((n, 1), relleno), F], axis=1)
    return ancho[np.arange(n), np.clip(np.asarray(u, dtype="int64"), 0, U)]


def condicionado(causas: Mapping[str, np.ndarray], u0: np.ndarray, u: np.ndarray):
    """``(graduated, left, still)`` per student after ``u`` semesters from the cut, given at risk after ``u0`` (``u0 <= u``).
    The three add up to 1; with ``u <= u0`` nothing has happened (``0, 0, 1``)."""
    u0, u = np.asarray(u0, dtype="int64"), np.asarray(u, dtype="int64")
    u = np.maximum(u, u0)
    den = np.maximum(_al(causas["S"], u0, 1.0), EPS)
    g = np.clip((_al(causas["F1"], u, 0.0) - _al(causas["F1"], u0, 0.0)) / den, 0.0, 1.0)
    l = np.clip((_al(causas["F2"], u, 0.0) - _al(causas["F2"], u0, 0.0)) / den, 0.0, 1.0)
    exceso = g + l
    escala = np.where(exceso > 1.0, 1.0 / np.where(exceso > 0, exceso, 1.0), 1.0)
    g, l = g * escala, l * escala
    return g, l, np.clip(1.0 - g - l, 0.0, 1.0)


def semestres_al_cierre(periodos_admision: Sequence[str], k: int, corte: str) -> np.ndarray:
    """``u0`` per student: semesters from the cut ``k`` up to the close (``slot(corte) - k``)."""
    return np.array([(R.slot_de_periodo(corte, a) or 0) - int(k) for a in periodos_admision], dtype="int64")


def por_anio(causas: Mapping[str, np.ndarray], periodos_admision: Sequence[str], k: int, corte: str,
             anios: Iterable[int]) -> Dict[int, Dict[str, np.ndarray]]:
    """Per calendar year ``Y`` of ``anios`` (end = period ``Y20``): ``egresados``, ``salidas`` and ``siguen`` per student, conditional on being
    at risk at ``corte``. ``NaN`` where the end of the year is after the last semester the model predicts (``u > 20 - k``) or is not after
    the close."""
    U = int(np.asarray(causas["F1"]).shape[1])
    u0 = semestres_al_cierre(periodos_admision, k, corte)
    out: Dict[int, Dict[str, np.ndarray]] = {}
    for anio in anios:
        u = np.array([(R.slot_de_periodo(f"{anio}20", a) or 0) - int(k) for a in periodos_admision], dtype="int64")
        g, l, r = condicionado(causas, u0, u)
        fuera = (u > U) | (u <= u0)
        out[int(anio)] = {nombre: np.where(fuera, np.nan, v) for nombre, v in (("egresados", g), ("salidas", l), ("siguen", r))}
    return out


def aplicar_ajuste(causas: Mapping[str, np.ndarray], a_egreso: float = 0.0, a_salida: float = 0.0) -> Dict[str, np.ndarray]:
    """The curves after the level shift of the 2024 regulation (``ajuste_reglamento``): the per-semester hazards of the input curves are shifted
    by variant V1 of ``recalibracion_t3`` (one logit shift per cause against survival) and the cumulative incidences are rebuilt from them, so
    ``F1 + F2 + S = 1`` still holds. A cause that was not adopted keeps ``a = 0``."""
    return RT.recalibrar_cifs({c: np.asarray(causas[c], dtype="float64") for c in ("F1", "F2", "S")},
                              {"variante": "V1", "a": np.array([[a_egreso], [a_salida]], dtype="float64"), "b": np.ones(2)})
