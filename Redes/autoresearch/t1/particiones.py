"""Rolling-origin folds of the pilot: validation cohorts 2018-2021, label-embargoed training windows.

For a validation cohort ``V``: ``valid`` = rows of cohort ``V``; ``train`` = cohorts 2015..V-1 whose label horizon
(``periodo_horizonte``) is not later than the first validation cut (only labels already known when the first validation row
is cut), minus every row whose person (``grupo``) also appears in ``valid``.
"""
from __future__ import annotations

from typing import List, NamedTuple

import numpy as np
import pandas as pd

COHORTES_VALIDACION = (2018, 2019, 2020, 2021)
COHORTE_ENTRENAMIENTO_DESDE = 2015


class Fold(NamedTuple):
    valor: int
    idx_train: np.ndarray          # positional indices into the frozen frame
    idx_valid: np.ndarray


def construir_folds(frame: pd.DataFrame) -> List[Fold]:
    folds = []
    for v in COHORTES_VALIDACION:
        es_valid = (frame["cohorte_anio"] == v).to_numpy()
        if not es_valid.any():
            raise ValueError(f"el fold {v} no tiene filas de validacion")
        corte = frame.loc[es_valid, "periodo_corte"].min()
        es_train = ((frame["cohorte_anio"] >= COHORTE_ENTRENAMIENTO_DESDE) & (frame["cohorte_anio"] < v)
                    & (frame["periodo_horizonte"] <= corte)).to_numpy()
        es_train &= ~frame["grupo"].isin(frame.loc[es_valid, "grupo"]).to_numpy()
        if not es_train.any():
            raise ValueError(f"el fold {v} no tiene filas de entrenamiento")
        for nombre, m in (("entrenamiento", es_train), ("validacion", es_valid)):
            if frame.loc[m, "y"].nunique() < 2:
                raise ValueError(f"el fold {v} tiene una sola clase en {nombre}")
        folds.append(Fold(v, np.flatnonzero(es_train), np.flatnonzero(es_valid)))
    return folds
