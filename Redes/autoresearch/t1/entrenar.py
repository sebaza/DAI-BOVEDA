"""THE ONLY FILE THE AGENT EDITS. Contract: ``ajustar_y_predecir(train, X_valid, sem_train, sem_valid, semilla)``."""
from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score
from catboost import CatBoostClassifier, Pool
from sklearn.ensemble import ExtraTreesClassifier, RandomForestClassifier

from models import data as D

DESCRIPCION = 'sin cohorte_anio, logistica + catboost + bosque aleatorio'
NUM = [c for c in D.PRE_NUM + D.ACAD_NUM + D.NUEVAS_NUM if c != 'cohorte_anio']
CAT = list(D.PRE_CAT)


def _interna(train):
    """Inner time split: the last cohort of ``train`` tunes, the earlier ones fit."""
    es_val = (train["cohorte_anio"] == train["cohorte_anio"].max()).to_numpy()
    return train.loc[~es_val], train.loc[es_val]


def _logit(p):
    p = np.clip(p, 1e-6, 1 - 1e-6)
    return np.log(p / (1 - p))


def _lr(train, X, semilla):
    tr, va = _interna(train)
    prep = D.Preprocesador(NUM, CAT).fit(tr)
    Xt, Xv, ganador = prep.transform(tr), prep.transform(va), None
    for c in (0.001, 0.003, 0.01, 0.03, 0.1, 0.3):
        m = LogisticRegression(C=c, max_iter=3000, random_state=semilla).fit(Xt, tr["y"], sample_weight=None)
        ap = average_precision_score(va["y"], m.predict_proba(Xv)[:, 1])
        if ganador is None or ap > ganador[0]:
            ganador = (ap, c)
    prep = D.Preprocesador(NUM, CAT).fit(train)
    m = LogisticRegression(C=ganador[1], max_iter=3000, random_state=semilla)
    return m.fit(prep.transform(train), train["y"], sample_weight=None).predict_proba(prep.transform(X))[:, 1]


def _cb(train, X, semilla):
    """Early stopping on the inner split, then a refit on every training row with that number of trees."""
    prep = D.Preprocesador(NUM, CAT)
    tr, va = _interna(train)
    base = dict(learning_rate=0.05, depth=6, l2_leaf_reg=5.0, loss_function="Logloss", thread_count=8, verbose=False,
                allow_writing_files=False, one_hot_max_size=255)
    T = prep.transform_catboost
    arboles, pred = [], []
    for s in range(3):
        m = CatBoostClassifier(iterations=2000, early_stopping_rounds=100, random_seed=semilla + s, **base)
        m.fit(Pool(T(tr), tr["y"], cat_features=CAT, weight=None), eval_set=Pool(T(va), va["y"], cat_features=CAT))
        arboles.append(m.get_best_iteration() + 1)
    n = int(np.median(arboles))
    for s in range(3):
        m = CatBoostClassifier(iterations=n, random_seed=semilla + s, **base)
        m.fit(Pool(T(train), train["y"], cat_features=CAT, weight=None))
        pred.append(m.predict_proba(Pool(T(X), cat_features=CAT))[:, 1])
    return np.mean(pred, axis=0)


def _et(train, X, semilla):
    prep = D.Preprocesador(NUM, CAT).fit(train)
    m = RandomForestClassifier(n_estimators=1000, min_samples_leaf=2, max_features=0.2, n_jobs=-1, random_state=semilla)
    return m.fit(prep.transform(train), train["y"], sample_weight=None).predict_proba(prep.transform(X))[:, 1]


def ajustar_y_predecir(train, X_valid, sem_train, sem_valid, semilla):
    z = 0.3333 * _logit(_lr(train, X_valid, semilla)) + 0.3333 * _logit(_cb(train, X_valid, semilla)) + 0.3333 * _logit(_et(train, X_valid, semilla))
    return 1 / (1 + np.exp(-z))
