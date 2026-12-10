"""Isolated temporal audit. Run from Redes with DEV_* and a fresh --output path.

No model is promoted. T1 refits both recipes on identical partitions. T2 fits one
logit intercept on the same semester of the prior year only; training-era and
validation-era scores serve only as historical references. T5 is a label audit.
"""
import argparse
import hashlib
import json
from pathlib import Path
from time import monotonic

import numpy as np
import pandas as pd
from scipy.optimize import brentq
from scipy.special import expit, logit

from evaluation.metrics import metricas
from models import data as D
from models.seguimiento import ARTEFACTOS
from pipelines.common.db import dev_connection
from pipelines.snapshots.rules import TRAIN_DESDE_OFICIAL


def align(frame, ids):
    source, expected = pd.Index(frame.intento_id), pd.Index(ids)
    if not source.is_unique or not expected.is_unique or len(source) != len(expected):
        raise ValueError("prediction ID coverage mismatch")
    pos = source.get_indexer(expected)
    if (pos < 0).any():
        raise ValueError("prediction ID coverage mismatch")
    return frame.iloc[pos].reset_index(drop=True)


def seasonal_predictions(periods, y, p):
    periods, y, p = np.asarray(periods, dtype=int), np.asarray(y), np.asarray(p, dtype=float)
    if not (len(p) == len(y) == len(periods) and np.isin(y, [0, 1]).all()
            and np.isin(periods % 100, [10, 20]).all() and np.isfinite(p).all()
            and ((p >= 0) & (p <= 1)).all()):
        raise ValueError("invalid period, label or probability")
    adjusted, offsets = np.full(len(p), np.nan), {}
    logits = logit(np.clip(p, 1e-12, 1 - 1e-12))
    for target in sorted(set(periods)):
        source = periods == target - 100
        if not source.any() or np.unique(y[source]).size != 2:
            continue
        intercept = brentq(lambda b: expit(logits[source] + b).mean() - y[source].mean(), -80, 80)
        adjusted[periods == target] = expit(logits[periods == target] + intercept)
        offsets[int(target)] = float(intercept)
    return adjusted, offsets


def scores(y, p):
    y, p = np.asarray(y), np.asarray(p)
    metrics = metricas(y, p)
    if np.unique(y).size == 1:
        metrics.update(ap=None, roc_auc=None, recall_10=None, precision_10=None)
    return {**metrics, "n": len(y), "events": int(y.sum(dtype=np.int64)),
            "expected_over_observed": float(p.sum() / y.sum()) if y.sum() else None}


def read(conn, sql):
    with conn.cursor() as cur:
        cur.execute(sql)
        return pd.DataFrame(cur.fetchall(), columns=[d.name for d in cur.description])


def mature_before(frame, target):
    """A label is usable only if its full outcome window closed before the first target cutoff."""
    horizon = pd.to_numeric(frame.periodo_horizonte, errors="raise")
    cutoff = pd.to_numeric(target.periodo_corte, errors="raise")
    if horizon.isna().any() or cutoff.isna().any() or cutoff.empty:
        raise ValueError("cannot prove label maturity: missing calendar boundary")
    eligible = horizon < cutoff.min()
    if not eligible.any():
        raise ValueError("no labels mature strictly before next cutoff")
    return frame.loc[eligible]


def t1(conn, embargo=False):
    from evaluation.run_beneficios_cargas_t1 import ajustar_modelos
    num, cat = D.GRUPOS["pre_entry+academico"]
    cols = list(dict.fromkeys([*num, *cat, "split", "continua", "estado_muestra",
                               "persona_key", "episodio_id", "k", "periodo_corte", "periodo_horizonte"]))
    snap = read(conn, "SELECT " + ",".join(cols) + " FROM neural_mart.snapshot_t1 WHERE k=2 ORDER BY episodio_id")
    rows = D.seleccionar_modelado(snap, k=2, train_desde=TRAIN_DESDE_OFICIAL)
    train, valid, test = (rows[rows.split == s] for s in D.SPLITS)
    if not train.cohorte_anio.max() < valid.cohorte_anio.min() <= valid.cohorte_anio.max() < test.cohorte_anio.min():
        raise ValueError("T1 cohorts overlap or are out of order")
    later = snap[(snap.cohorte_anio > test.cohorte_anio.max()) & (snap.estado_muestra == "observada") & snap.continua.notna()].copy()
    later["y"] = (~later.continua.astype(bool)).astype(int)
    chronology = {}
    if embargo:
        # Calculate from the original folds; never move a boundary to rescue training rows.
        folds = [train, valid, test, later]
        retained = []
        for label, frame, target in zip(("train", "valid", "test"), folds, folds[1:]):
            kept = mature_before(frame, target)
            latest = int(pd.to_numeric(kept.periodo_horizonte).max())
            earliest = int(pd.to_numeric(target.periodo_corte).min())
            if latest >= earliest:
                raise ValueError("label maturity check failed")
            chronology[label] = {"original_n": len(frame), "retained_n": len(kept),
                                 "last_label_horizon": latest, "next_first_cut": earliest}
            retained.append(kept)
        train, valid, test = retained
    report = {"n_train": len(train), "train_cohorts": sorted(map(int, train.cohorte_anio.unique())),
              "maturity_boundaries": chronology}
    for name, features in (("incumbent", num), ("without_cohort_year", [x for x in num if x != "cohorte_anio"])):
        fit = ajustar_modelos(train, valid, features, cat, (), familias=("lr",))
        r = report[name] = {"C": float(fit["info_lr"]["C"])}
        for label, df in (("valid", valid), ("test", test), ("test_unseen_people", test[~test.persona_key.isin(train.persona_key)]),
                          ("later_observed", later)):
            if not df.empty:
                p = fit["lr"].predict_proba(fit["prep"].transform(df))[:, 1]
                r[label] = scores(df.y, p)
                r[label]["by_cohort"] = {str(c): scores(df.y[df.cohorte_anio == c], p[df.cohorte_anio == c])
                                         for c in sorted(df.cohorte_anio.unique())}
    return report


def t2(conn):
    from evaluation.grupos_todos import MODELO_T2
    from evaluation.modelos_conservados import NOMBRE_T2
    if MODELO_T2 != NOMBRE_T2:
        raise ValueError("archive key differs from the kept model registry")
    frames, files = [], {}
    for split in ("valid", "test", "posterior"):
        path = ARTEFACTOS / "preds" / f"t2_ramos_basicos_tipo_ramo_{split}.npz"
        files[path.name] = hashlib.sha256(path.read_bytes()).hexdigest()
        df = read(conn, f"SELECT intento_id,periodo,y FROM neural_mart.snapshot_t2 WHERE split='{split}'")
        with np.load(path, allow_pickle=False) as z:
            df = align(df, z["intento_id"])
            df["p"] = z[MODELO_T2].astype(float)
        frames.append(df.assign(split=split))
    data = pd.concat(frames, ignore_index=True)
    if not data.intento_id.is_unique:
        raise ValueError("T2 repeated attempt across partitions")
    data["periodo"] = data.periodo.astype(int)
    data["adjusted"], offsets = seasonal_predictions(data.periodo, data.y, data.p)
    results = {}
    for period, df in data[data.split != "valid"].groupby("periodo"):
        if len(df.split.unique()) != 1 or period <= data.loc[data.split == "valid", "periodo"].max():
            raise ValueError("T2 evaluation period overlaps model selection")
        ok = df.adjusted.notna()
        results[str(period)] = {"split": df.split.iloc[0], "reference": int(period - 100),
                                "n_reference": int((data.periodo == period - 100).sum()), "coverage": float(ok.mean()),
                                "logit_offset": offsets.get(period), "uncalibrated": scores(df.y, df.p),
                                "seasonal": scores(df.y[ok], df.adjusted[ok]) if ok.any() else None}
    return {"model": MODELO_T2, "archives_sha256": files, "by_period": results}


def t5(conn):
    from models.t45_data import CLASES
    with conn.cursor() as cur:
        cur.execute("""SELECT k,split,cohorte_anio, COUNT(*) AS n,
                       COUNT(*) FILTER(WHERE resultado='eliminacion') AS all_eliminations,
                       COUNT(*) FILTER(WHERE resultado='eliminacion' AND eliminacion_academica) AS academic_events,
                       COUNT(*) FILTER(WHERE horizonte_e_dudoso) AS doubtful_horizon,
                       COUNT(*) FILTER(WHERE resultado='eliminacion' AND eliminacion_academica IS NULL) AS missing_academic_flag
                       FROM neural_mart.snapshot_t45 WHERE resultado = ANY(%s) AND k IN(2,4)
                       GROUP BY k,split,cohorte_anio ORDER BY k,split,cohorte_anio""", (list(CLASES),))
        fields = [col.name for col in cur.description]
        rows = [dict(zip(fields, row)) for row in cur.fetchall() if row[3] >= 10]
    for row in rows:
        for key in fields[4:]:
            if 0 < row[key] < 10:
                row[key] = "<10"
    return {"interpretation": "Observed flags are not independent ground truth; zero or uncertain cohorts require source reconciliation.",
            "by_cohort": rows}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True, help="New aggregate JSON file; never overwritten.")
    parser.add_argument("--task", required=True, choices=("t1", "t1-embargo", "t2", "t5"))
    args = parser.parse_args()
    if args.output.exists():
        parser.error("output already exists; choose a fresh path")
    start = monotonic()
    with dev_connection() as conn:
        conn.read_only = True
        with conn.cursor() as cur:
            cur.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")
        result = {"task": args.task, "result": {"t1": t1, "t1-embargo": lambda c: t1(c, embargo=True), "t2": t2, "t5": t5}[args.task](conn)}
    result.update(elapsed_seconds=round(monotonic() - start, 2), promoted=False)
    payload = json.dumps(result, indent=2, allow_nan=False)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf-8") as f:
        f.write(payload + "\n")


if __name__ == "__main__":
    main()
