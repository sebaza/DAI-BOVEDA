"""THE ONLY FILE THE AGENT EDITS. Baseline: an adaptation of the kept T1 models (``lr_acad`` for k=2, ``cb_acad`` for k=1).

Contract (fixed): ``ajustar_y_predecir(train, X_valid, sem_train, sem_valid, semilla)`` returns probabilities of
``no_continua`` aligned with the rows of ``X_valid``. ``train`` has the label ``y`` and the integer person code ``grupo``;
``X_valid`` has neither. ``sem_*`` are the per-semester tables (``fila``, ``j``, ...) of each frame.
"""
from __future__ import annotations

import numpy as np
from sklearn.linear_model import LogisticRegression

from models import catboost_modelo as CB
from models import data as D
from models import logistica as LG

DESCRIPCION = "linea base: lr_acad (k=2) / cb_acad (k=1) sobre pre_entry+academico"
GRUPO = "pre_entry+academico"
C_POR_DEFECTO = 0.01


def _division_interna(train):
    """Inner time split: the last cohort present in ``train`` is the inner validation."""
    ultima = train["cohorte_anio"].max()
    es_val = (train["cohorte_anio"] == ultima).to_numpy()
    interno_tr, interno_va = train.loc[~es_val], train.loc[es_val]
    ok = len(interno_tr) > 0 and interno_tr["y"].nunique() == 2 and interno_va["y"].nunique() == 2
    return interno_tr, interno_va, ok


def _logistica(train, X_valid, semilla):
    num, cat = D.GRUPOS[GRUPO]
    D.assert_sin_fuga(list(num) + list(cat))
    interno_tr, interno_va, ok = _division_interna(train)
    c = C_POR_DEFECTO
    if ok:
        prep = D.Preprocesador(num, cat).fit(interno_tr)
        _, info = LG.ajustar(prep.transform(interno_tr), interno_tr["y"].to_numpy(), prep.transform(interno_va),
                             interno_va["y"].to_numpy(), pesos=(None,), seed=semilla)
        c = info["C"]
    prep = D.Preprocesador(num, cat).fit(train)
    modelo = LogisticRegression(C=c, max_iter=3000, solver="lbfgs", random_state=semilla)
    modelo.fit(prep.transform(train), train["y"].to_numpy())
    return modelo.predict_proba(prep.transform(X_valid))[:, 1]


def _catboost(train, X_valid, semilla):
    num, cat = D.GRUPOS[GRUPO]
    D.assert_sin_fuga(list(num) + list(cat))
    interno_tr, interno_va, ok = _division_interna(train)
    if not ok:
        raise ValueError("catboost necesita dos clases en la division interna")
    prep = D.Preprocesador(num, cat).fit(interno_tr)
    Xtr, Xva, Xv = (prep.transform_catboost(d) for d in (interno_tr, interno_va, X_valid))
    pred = []
    for s in range(3):
        modelo, _ = CB.ajustar(Xtr, interno_tr["y"].to_numpy(), Xva, interno_va["y"].to_numpy(), cat, seed=semilla + s)
        pred.append(CB.predecir(modelo, Xv, cat))
    return np.mean(pred, axis=0)


def ajustar_y_predecir(train, X_valid, sem_train, sem_valid, semilla):
    if int(train["k"].iloc[0]) == 1:
        return _catboost(train, X_valid, semilla)
    return _logistica(train, X_valid, semilla)
