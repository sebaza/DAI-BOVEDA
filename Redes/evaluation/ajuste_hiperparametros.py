"""Hyper-parameter and class-weight tuning of the kept models under the selection rule D114 (design 2026-11-24, "Weights and
hyperparameters").

``python -m evaluation.ajuste_hiperparametros --tarea t1|t2|t3|t5 [--k K] [--modelo M]`` evaluates, for ONE kept model (or the new T2 base
``cb_c_nuevas_ramos_basicos``), a grid FIXED IN ADVANCE:

* CatBoost: depth {4, 6, 8} x learning rate {0.03, 0.05, 0.08} x l2 {3, 5, 10}; early stopping exactly as the kept model is fitted today
  (same eval set = the VALIDATION set, ``use_best_model``; test / posterior are never used to stop or to choose);
* GRU (T3 ``nn_gru``, T5 ``gru_*``): hidden {32, 48, 64} x dropout {0.1, 0.2, 0.3}, everything else as the kept model;
* logistic (``lr_acad``, ``dt_lr_adm``): the C grid that the model's own code already uses (the kept C is the one that code picks on valid).

The kept configuration is itself one grid point and must reproduce the kept model's saved validation predictions (the max abs difference
is reported). Every configuration tried is recorded with its validation and test numbers (no silent multiple testing).

Class weights (CatBoost and the T5 GRU only): one extra variant of the KEPT configuration with balanced weights (CatBoost
``auto_class_weights="Balanced"``; GRU ``pos_weight = neg / pos`` of train), then a calibration fitted on TRAIN predictions only. Platt
(sigmoid on the logit) rather than isotonic: balanced weights shift the log-odds by about ``log(neg / pos)``, which two parameters undo
exactly and monotonically, whereas an isotonic step function fitted on the in-sample (over-confident) train predictions of a boosted
model or a network would trust their ranking too much. The variant is REJECTED unless its validation ECE is not worse than the kept
model's (projections need calibrated probabilities); it is listed either way.

Decision (D114): among the grid points (and the weighted variant if it passed its gate) the best VALIDATION AP (T3: C-index at 12) is
compared with the kept configuration through the existing paired bootstrap; it replaces the kept one only if the interval excludes 0 in
its favour (T3: and the IBS is not worse); a tie keeps the kept configuration (simpler / already published). Test, posterior and the
"sin P58" rows only confirm.

T2 amendment (2026-11-24): for T2 the selection (best candidate and the paired bootstrap of the decision) is made on the validation rows
WITHOUT P58 (``fam_n_p58_prev == 0`` and ``tipo_n_p58_prev == 0``, NaN = 0); the full validation, test and posterior only confirm. Confirmation
rule (design decision 6, every task): a validation win is rejected if test or posterior shows a significant loss (interval below 0) on the
primary metric (AP; T3 C-index at 12, posterior at 10). ``decision.regla_decisora`` names the rule that decided.

Outputs: ``artefactos/<salida>.json`` (aggregates, no rows) and ``artefactos/preds/<salida>.npz`` (predictions of the winner, the
re-fitted kept configuration and the best candidate). ``--salida`` must be a NEW name (``ajuste_*`` or ``smoke_ajuste_*``); the files of
the kept models are never touched. ``--muestra N`` trains on 1/N of the TRAIN persons (smoke runs; valid / test / posterior stay whole).
"""
from __future__ import annotations

import argparse
import itertools
import json
import sys
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

import numpy as np
import pandas as pd

from . import metrics as M
from . import metrics_t2 as M2
from . import metrics_t45 as M45

SEMILLAS = (0, 1, 2)
DEPTH, LR_CB, L2 = (4, 6, 8), (0.03, 0.05, 0.08), (3.0, 5.0, 10.0)
HIDDEN, DROPOUT = (32, 48, 64), (0.1, 0.2, 0.3)
LLAVES_METRICAS = ("ap", "roc_auc", "brier", "ece")
MIN_FILAS_LIMPIAS, MIN_EVENTOS_LIMPIOS = 100, 10          # as the other D114 runners' P58 check
PREFIJOS_SALIDA = ("ajuste_", "smoke_ajuste_")
# (tarea, modelo) -> default k, family, whether class weights apply
MODELOS: Dict[Tuple[str, str], Dict[str, Any]] = {
    ("t1", "cb_acad"): {"k": (1,), "familia": "cb", "pesos": True},
    ("t1", "cb_ben_pit"): {"k": (1,), "familia": "cb", "pesos": True},
    ("t1", "lr_acad"): {"k": (2,), "familia": "lr", "pesos": False},
    ("t2", "cb_c_nuevas_ramos_basicos_tipo_ramo"): {"k": (0,), "familia": "cb", "pesos": True},      # default T2 model
    ("t2", "cb_c_nuevas_ramos_basicos"): {"k": (0,), "familia": "cb", "pesos": True},
    ("t3", "dt_lr_adm"): {"k": (0,), "familia": "lr", "pesos": False},
    ("t3", "nn_gru"): {"k": (2, 4), "familia": "gru", "pesos": False},     # competing-risk likelihood: no single positive class
    ("t5", "gru_adm"): {"k": (2, 4), "familia": "gru", "pesos": True},
    ("t5", "gru_agg"): {"k": (4, 2), "familia": "gru", "pesos": True},
    # D126 (T5 only; the T1 / T2 / T3 paths are not touched): every T5 family of the benchmark, at both cuts, on the academic target
    ("t5", "gru_umb"): {"k": (2, 4), "familia": "gru", "pesos": True},
    ("t5", "cb_adm"): {"k": (2, 4), "familia": "cb", "pesos": True},
    ("t5", "cb_agg"): {"k": (2, 4), "familia": "cb", "pesos": True},
    ("t5", "cb_umb"): {"k": (2, 4), "familia": "cb", "pesos": True},
    ("t5", "lr_adm"): {"k": (2, 4), "familia": "lr", "pesos": False},
    ("t5", "lr_agg"): {"k": (2, 4), "familia": "lr", "pesos": False},
    ("t5", "lr_umb"): {"k": (2, 4), "familia": "lr", "pesos": False},
}
GRUPO_T5 = {"gru_adm": "adm", "gru_agg": "adm+agg", "gru_umb": "adm+agg+umbral", "cb_adm": "adm", "cb_agg": "adm+agg",
            "cb_umb": "adm+agg+umbral", "lr_adm": "adm", "lr_agg": "adm+agg", "lr_umb": "adm+agg+umbral"}
GRUPO_T3_NN = "adm+agg"


# ---------------------------------------------------------------------------------------------------- grids and kept configurations
def rejilla_catboost() -> List[Dict[str, Any]]:
    return [{"depth": d, "learning_rate": lr, "l2_leaf_reg": l2} for d, lr, l2 in itertools.product(DEPTH, LR_CB, L2)]


def rejilla_gru() -> List[Dict[str, Any]]:
    return [{"hidden": h, "dropout": d} for h, d in itertools.product(HIDDEN, DROPOUT)]


def rejilla_lr(tarea: str) -> List[Dict[str, Any]]:
    """The C grid of the model's own code (T1: ``models.logistica.GRID_C``; T3 discrete-time logistic: ``models.t3_discreto.GRID_C``)."""
    if tarea == "t3":
        from models import t3_discreto

        return [{"C": c} for c in t3_discreto.GRID_C]
    from models import logistica

    return [{"C": c} for c in logistica.GRID_C]


def rejilla_de(familia: str, tarea: str) -> List[Dict[str, Any]]:
    return {"cb": rejilla_catboost, "gru": rejilla_gru}[familia]() if familia != "lr" else rejilla_lr(tarea)


def base_catboost(tarea: str) -> Dict[str, Any]:
    """The fixed CatBoost parameters of the kept model's code (everything but the three tuned ones)."""
    if tarea == "t2":
        from .run_t2 import CB_PARAMS

        return dict(CB_PARAMS)
    from models.catboost_modelo import PARAMS

    return dict(PARAMS)


def config_conservada(familia: str, tarea: str) -> Dict[str, Any]:
    """Configuration of the kept model, READ from the code that fits it (never retyped here)."""
    if familia == "cb":
        b = base_catboost(tarea)
        return {"depth": b["depth"], "learning_rate": b["learning_rate"], "l2_leaf_reg": float(b["l2_leaf_reg"])}
    import inspect

    if familia == "gru" and tarea == "t5":
        from models import gru

        return {"hidden": gru.HIDDEN, "dropout": inspect.signature(gru.RedGRU.__init__).parameters["dropout"].default}
    if familia == "gru" and tarea == "t3":
        from models import t3_redes

        return {"hidden": t3_redes.GRU_HIDDEN, "dropout": inspect.signature(t3_redes.RedRiesgos.__init__).parameters["dropout"].default}
    raise ValueError(f"the kept configuration of {familia}/{tarea} is chosen by its own code (logistic C), not read from constants")


def id_config(cfg: Dict[str, Any]) -> str:
    return "|".join(f"{k}={v}" for k, v in cfg.items())


def id_ponderada(cfg: Dict[str, Any]) -> str:
    return id_config(cfg) + "|pesos=balanced"


def complejidad(cfg: Dict[str, Any]) -> Tuple:
    """Simplicity order used for ties among candidates: smaller trees / networks / stronger regularisation first."""
    if "depth" in cfg:
        return (cfg["depth"], cfg["learning_rate"], -cfg["l2_leaf_reg"])
    if "hidden" in cfg:
        return (cfg["hidden"], cfg["dropout"] * -1)
    return (cfg["C"],)


# ---------------------------------------------------------------------------------------------------- class weights and calibration
def compuerta_pesos(ece_pesado: float, ece_conservado: float) -> bool:
    """The weighted + calibrated variant passes only if its validation ECE is NOT worse than the kept model's (NaN never passes)."""
    return bool(ece_pesado == ece_pesado and ece_conservado == ece_conservado and ece_pesado <= ece_conservado)


def peso_positivo(y: np.ndarray) -> float:
    y = np.asarray(y)
    pos = float((y == 1).sum())
    neg = float((y == 0).sum())
    if pos == 0 or neg == 0:
        raise ValueError("the positive-class weight needs both classes in train")
    return neg / pos


class CalibradorPlatt:
    """Sigmoid calibration ``p -> sigmoid(a * logit(p) + b)`` fitted on the rows it is given (monotone: the ranking is untouched)."""

    EPS = 1e-6

    def _logit(self, p) -> np.ndarray:
        p = np.clip(np.asarray(p, dtype="float64"), self.EPS, 1 - self.EPS)
        return np.log(p / (1 - p)).reshape(-1, 1)

    def fit(self, p, y) -> "CalibradorPlatt":
        from sklearn.linear_model import LogisticRegression

        self.lr = LogisticRegression(C=1e6, solver="lbfgs", max_iter=1000).fit(self._logit(p), np.asarray(y).astype(int))
        return self

    def transform(self, p) -> np.ndarray:
        return self.lr.predict_proba(self._logit(p))[:, 1]


def calibrar_en_train(p_train, y_train, evals: Dict[str, np.ndarray], calibrador=None) -> Dict[str, np.ndarray]:
    """Fit the calibrator on the TRAIN predictions and labels only, then map every evaluation split through it."""
    cal = (calibrador or CalibradorPlatt)().fit(p_train, y_train)
    return {s: cal.transform(p) for s, p in evals.items()}


# ---------------------------------------------------------------------------------------------------- evaluators (task-specific metrics / bootstrap)
def mascara_limpia_t2(d: pd.DataFrame) -> Optional[np.ndarray]:
    """T2 clean rows (selection amendment of 2026-11-24): no failure-less period (P58) in the family record NOR in the course-type record;
    NaN counts as 0. Uses the columns present (the older base has no ``tipo_n_p58_prev``); ``None`` if none is present."""
    cols = [c for c in ("fam_n_p58_prev", "tipo_n_p58_prev") if c in d.columns]
    if not cols:
        return None
    return np.all([d[c].fillna(0).to_numpy() == 0 for c in cols], axis=0)


def _sin_nan(d: Dict[str, float]) -> Dict[str, float]:
    return {k: (float(v) if v == v else None) for k, v in d.items()}


class EvalBinario:
    """T1 / T5 (and the base of T2): AP, AUC, Brier, ECE; paired bootstrap by person (``metrics_t45``)."""

    SEMILLA = {"valid": 7, "test": 9, "posterior": 11}
    titular = "ap"                                          # headline metric of the decision

    def __init__(self, y: Dict[str, np.ndarray], grupos: Dict[str, np.ndarray], limpio: Dict[str, np.ndarray]):
        self.y, self.grupos, self._limpio = y, grupos, limpio

    def puntuales(self, split: str, p: np.ndarray) -> Dict[str, float]:
        m = M.metricas(np.asarray(self.y[split]), np.asarray(p, dtype="float64"))
        return _sin_nan({k: m[k] for k in LLAVES_METRICAS})

    def valor(self, m: Dict[str, float]) -> float:
        return m["ap"]

    def titular_de(self, split: str) -> str:
        return "ap"

    def mascara_seleccion(self, split: str) -> Optional[np.ndarray]:
        """Rows on which the D114 selection / decision is made (``None`` = the whole split). Only T2 overrides it."""
        return None

    def puntuales_seleccion(self, split: str, p: np.ndarray) -> Dict[str, float]:
        return self.puntuales(split, p)

    def limpio(self, split: str) -> Optional[np.ndarray]:
        """Rows that do not cross a period without recorded failures (P58) and whether there are enough of them to say anything."""
        mask = self._limpio.get(split)
        if mask is None:
            return None
        mask = np.asarray(mask, dtype=bool)
        return mask if (mask.sum() >= MIN_FILAS_LIMPIAS and np.asarray(self.y[split])[mask].sum() >= MIN_EVENTOS_LIMPIOS) else None

    def comparar(self, split: str, p_cand, p_kept, n_boot: int, mascara: Optional[np.ndarray] = None) -> Dict[str, Dict[str, float]]:
        y, g = np.asarray(self.y[split]), np.asarray(self.grupos[split])
        pc, pk = np.asarray(p_cand, dtype="float64"), np.asarray(p_kept, dtype="float64")
        if mascara is not None:
            y, g, pc, pk = y[mascara], g[mascara], pc[mascara], pk[mascara]
        idx = M45.remuestreos(g, n_boot, seed=13 if mascara is not None else self.SEMILLA.get(split, 7))
        r = M45.bootstrap_agrupado(y, {"candidato": pc, "conservado": pk}, idx, [("candidato", "conservado")])
        d = r["candidato__vs__conservado"]
        return {k: d[k] for k in LLAVES_METRICAS}

    def gana(self, delta: Dict[str, Dict[str, float]]) -> bool:
        from .ablacion_variables import decidir_ap

        return decidir_ap(delta["ap"])


class EvalT2(EvalBinario):
    """T2: weighted metrics and the cluster bootstrap by (student, period) of ``metrics_t2``."""

    def __init__(self, y, grupos_persona, periodo, limpio):
        super().__init__(y, grupos_persona, limpio)
        self.periodo = periodo

    def mascara_seleccion(self, split: str) -> Optional[np.ndarray]:
        return self.limpio(split) if split == "valid" else None

    def puntuales_seleccion(self, split: str, p: np.ndarray) -> Dict[str, float]:
        m = self.mascara_seleccion(split)
        if m is None:
            return self.puntuales(split, p)
        g = M2.reconstruir_grupos(np.asarray(self.grupos[split])[m], np.asarray(self.periodo[split])[m])
        r = M2.puntuales(np.asarray(self.y[split])[m], np.asarray(p, dtype="float64")[m], g)
        return _sin_nan({k: r[k] for k in LLAVES_METRICAS})

    def puntuales(self, split: str, p: np.ndarray) -> Dict[str, float]:
        g = M2.reconstruir_grupos(self.grupos[split], self.periodo[split])
        m = M2.puntuales(np.asarray(self.y[split]), np.asarray(p, dtype="float64"), g)
        return _sin_nan({k: m[k] for k in LLAVES_METRICAS})

    def comparar(self, split, p_cand, p_kept, n_boot, mascara=None):
        y, per, pers = np.asarray(self.y[split]), np.asarray(self.periodo[split]), np.asarray(self.grupos[split])
        pc, pk = np.asarray(p_cand, dtype="float64"), np.asarray(p_kept, dtype="float64")
        if mascara is not None:
            y, per, pers, pc, pk = y[mascara], per[mascara], pers[mascara], pc[mascara], pk[mascara]
        g = M2.reconstruir_grupos(pers, per)
        r = M2.bootstrap(y, {"candidato": pc, "conservado": pk}, g, n_boot=n_boot, seed=13 if mascara is not None else 7,
                         pares=[("candidato", "conservado")])
        d = r["__delta__candidato__conservado"]
        return {k: d[k] for k in LLAVES_METRICAS}


class EvalT3:
    """T3: C-index at 12 (and the other horizons) and IBS of the cumulative incidence of egress; bootstrap by episode."""

    titular = "c_12"

    def __init__(self, tablas: Dict[str, pd.DataFrame], k: int):
        self.tablas, self.k = tablas, k
        self.slots = np.arange(k + 1, 20 + 1)

    def _evaluador(self, split: str, scores: Dict[str, np.ndarray], idx: Optional[np.ndarray] = None, torch_backend: bool = False):
        from . import metrics_t3 as M3
        from .run_t3 import HORIZONTES, IBS_HASTA

        d = self.tablas[split]
        ix = np.arange(len(d)) if idx is None else idx
        kw = {}
        if torch_backend:
            import torch

            if torch.cuda.is_available():
                kw = {"backend": "torch", "device": "cuda"}
        return M3.Evaluador(d["tiempo"].to_numpy()[ix], d["causa"].to_numpy()[ix], d["seguimiento_max"].to_numpy()[ix], self.slots,
                            {m: np.asarray(p)[ix] for m, p in scores.items()}, HORIZONTES[split], IBS_HASTA[split], **kw)

    def puntuales(self, split: str, p: np.ndarray) -> Dict[str, float]:
        ev = self._evaluador(split, {"m": p})
        r = ev.metricas(np.arange(ev.n))["m"]
        return _sin_nan({k: v for k, v in r.items() if k.startswith("c_") or k == "ibs"})

    def valor(self, m: Dict[str, float]) -> float:
        return m["c_12"]

    def titular_de(self, split: str) -> str:
        return "c_10" if split == "posterior" else "c_12"       # the posterior split only has horizons 8 and 10

    def mascara_seleccion(self, split: str) -> Optional[np.ndarray]:
        return None

    def puntuales_seleccion(self, split: str, p: np.ndarray) -> Dict[str, float]:
        return self.puntuales(split, p)

    def limpio(self, split: str) -> Optional[np.ndarray]:
        d = self.tablas[split]
        if "n_sem_sin_reprobacion" not in d.columns:
            return None
        mask = d["n_sem_sin_reprobacion"].to_numpy() == 0
        return mask if mask.sum() >= MIN_FILAS_LIMPIAS else None

    def comparar(self, split, p_cand, p_kept, n_boot, mascara=None):
        idx = None if mascara is None else np.flatnonzero(mascara)
        ev = self._evaluador(split, {"candidato": p_cand, "conservado": p_kept}, idx, torch_backend=True)
        r = ev.bootstrap(n_boot=n_boot, seed=13 if mascara is not None else 7, pares=[("candidato", "conservado")])
        d = r["__delta__candidato__conservado"]
        return {k: v for k, v in d.items() if k.startswith("c_") or k == "ibs"}

    def gana(self, delta: Dict[str, Dict[str, float]]) -> bool:
        from .ablacion_variables import decidir_t3

        return decidir_t3(delta.get("c_12"), delta.get("ibs"))


# ---------------------------------------------------------------------------------------------------- orchestration (task independent)
@dataclass
class Problema:
    """One model to tune. ``ajustar(cfg, ponderado=False, con_train=False)`` returns ``{split: predictions}`` (+ ``"train"``) for the splits
    of ``splits``; ``guardada`` are the saved predictions of the kept model aligned to the rows of each split (empty if unavailable)."""
    tarea: str
    k: int
    modelo: str
    familia: str
    rejilla: List[Dict[str, Any]]
    conservada: Dict[str, Any]
    evaluador: Any
    ajustar: Callable[..., Dict[str, np.ndarray]]
    splits: Tuple[str, ...]
    y_train: Optional[np.ndarray]
    guardada: Dict[str, np.ndarray]
    ids: Dict[str, np.ndarray]
    soporta_pesos: bool
    reproduccion_comparable: bool
    meta: Dict[str, Any] = field(default_factory=dict)


def veredicto_prueba(delta: Dict[str, float]) -> str:
    """What the test split says about a replacement decided on valid (same wording as the other D114 runners)."""
    return "confirma" if delta["lo"] > 0 else "contradice" if delta["hi"] < 0 else "no contradice (IC incluye el cero)"


def splits_que_rechazan(confirmacion: Dict[str, Any], ev) -> List[str]:
    """Confirmation rule (design decision 6): a validation win is rejected if test or posterior shows a significant LOSS (interval
    entirely below 0) on the primary metric of the task. Other entries of ``confirmacion`` (full validation, sin P58) never count."""
    return [s for s in ("test", "posterior") if s in confirmacion and confirmacion[s][ev.titular_de(s)]["hi"] < 0]


def _mejor(candidatos: List[Dict]) -> Dict:
    return sorted(candidatos, key=lambda c: (-round(c["valor"], 6), c["ponderada"], complejidad(c["config"])))[0]


def ejecutar(p: Problema, n_boot: int, log: Callable[[str], None]) -> Dict:
    from .run_t2 import ram_pico_mb

    t_ini = time.perf_counter()
    ev = p.evaluador
    filas: List[Dict] = []
    kept: Optional[Dict] = None
    mejor: Optional[Dict] = None
    puntos_conservada = [c for c in p.rejilla if c == p.conservada]
    if len(puntos_conservada) != 1:
        raise ValueError(f"the kept configuration {p.conservada} must be exactly one grid point")
    for cfg in p.rejilla:
        t0 = time.perf_counter()
        preds = p.ajustar(cfg, False, False)
        m = {s: ev.puntuales(s, preds[s]) for s in p.splits}
        es_kept = cfg == p.conservada
        filas.append({"id": id_config(cfg), "config": cfg, "conservada": es_kept, "ponderada": False,
                      "segundos": time.perf_counter() - t0, **m})
        sel = ev.puntuales_seleccion("valid", preds["valid"]) if ev.mascara_seleccion("valid") is not None else m["valid"]
        if sel is not m["valid"]:
            filas[-1]["valid_seleccion"] = sel
        cand = {"config": cfg, "ponderada": False, "valor": ev.valor(sel), "preds": {s: preds[s] for s in p.splits}, "metricas": m}
        if es_kept:
            kept = cand
        elif mejor is None or _mejor([cand, mejor]) is cand:
            mejor = cand
        log(f"{p.tarea} k={p.k} {p.modelo} {id_config(cfg)}: valid {ev.valor(m['valid']):.4f} ({filas[-1]['segundos']:.0f} s)")
    assert kept is not None
    ece_conservada = kept["metricas"]["valid"].get("ece", float("nan"))

    # reproduction of the kept model (saved validation / test predictions)
    rep: Dict[str, Any] = {"comparable": bool(p.reproduccion_comparable)}
    for s in p.splits:
        g = p.guardada.get(s)
        rep[f"{s}_max_abs"] = None if g is None else float(np.nanmax(np.abs(np.asarray(kept["preds"][s], dtype="float64") - np.asarray(g, dtype="float64"))))

    # class weights + calibration fitted on TRAIN only
    pesos: Dict[str, Any] = {"aplica": False, "motivo": "no_aplica_a_esta_familia"}
    candidatos = [mejor] if mejor is not None else []
    if p.soporta_pesos:
        t0 = time.perf_counter()
        w = p.ajustar(p.conservada, True, True)
        cal = calibrar_en_train(w["train"], p.y_train, {s: w[s] for s in p.splits}, calibrador=CalibradorPlatt)
        mw_raw = {s: ev.puntuales(s, w[s]) for s in p.splits}
        mw = {s: ev.puntuales(s, cal[s]) for s in p.splits}
        nan = float("nan")
        acepta = compuerta_pesos(nan if mw["valid"]["ece"] is None else mw["valid"]["ece"], nan if ece_conservada is None else ece_conservada)
        pesos = {"aplica": True, "calibracion": "platt", "calibracion_ajustada_en": "train",
                 "ece_valid_sin_calibrar": mw_raw["valid"]["ece"], "ece_valid_calibrada": mw["valid"]["ece"],
                 "ece_valid_conservada": ece_conservada, "ap_valid_sin_calibrar": mw_raw["valid"]["ap"],
                 "ap_valid_calibrada": mw["valid"]["ap"], "aceptada": acepta, "peso_positivo": peso_positivo(p.y_train),
                 "segundos": time.perf_counter() - t0}
        filas.append({"id": id_ponderada(p.conservada), "config": {**p.conservada, "pesos": "balanced", "calibracion": "platt"},
                      "conservada": False, "ponderada": True, "aceptada_por_la_compuerta": acepta,
                      "segundos": pesos["segundos"], **mw, "sin_calibrar": mw_raw})
        log(f"{p.tarea} k={p.k} {p.modelo} pesos balanceados + Platt: ECE valid {mw['valid']['ece']:.4f} vs conservada {ece_conservada:.4f} "
            f"-> {'aceptada' if acepta else 'rechazada'}")
        if acepta:
            sel_w = ev.puntuales_seleccion("valid", cal["valid"]) if ev.mascara_seleccion("valid") is not None else mw["valid"]
            candidatos.append({"config": p.conservada, "ponderada": True, "valor": ev.valor(sel_w),
                               "preds": {s: cal[s] for s in p.splits}, "metricas": mw})
    # decision D114
    if not candidatos:
        raise ValueError("no candidate configuration to compare with the kept one")
    best = _mejor(candidatos)
    id_best = id_ponderada(best["config"]) if best["ponderada"] else id_config(best["config"])
    sel_mask = ev.mascara_seleccion("valid")
    delta_valid = ev.comparar("valid", best["preds"]["valid"], kept["preds"]["valid"], n_boot, sel_mask)
    gana_valid = bool(ev.gana(delta_valid))
    confirmacion: Dict[str, Any] = {}
    if sel_mask is not None:                                   # T2: the decision was on the clean subset; the full split only confirms
        confirmacion["valid_completa"] = ev.comparar("valid", best["preds"]["valid"], kept["preds"]["valid"], n_boot)
    for s in p.splits:
        if s != "valid":
            confirmacion[s] = ev.comparar(s, best["preds"][s], kept["preds"][s], n_boot)
    limpio = ev.limpio("valid") if sel_mask is None else None
    if limpio is not None:
        confirmacion["valid_sin_p58"] = {"n": int(limpio.sum()), **ev.comparar("valid", best["preds"]["valid"], kept["preds"]["valid"], n_boot, limpio)}
    rechazan = splits_que_rechazan(confirmacion, ev) if gana_valid else []
    gana = gana_valid and not rechazan
    ganador = best if gana else kept
    params = ({**best["config"], "pesos": "balanced", "calibracion": "platt"} if best["ponderada"] else dict(best["config"])) if gana else dict(p.conservada)
    regla = ("confirmacion_rechaza" if rechazan else ("d114_valid_sin_p58" if sel_mask is not None else "d114_valid")) if gana_valid else "d114_no_gana"
    decision = {"decision": "reemplaza" if gana else "se_conserva", "modelo": id_best if gana else id_config(p.conservada),
                "mejor_candidato": id_best, "mejor_candidato_ap_o_c12_valid": best["valor"],
                "conservada_ap_o_c12_valid": kept["valor"], "valid": delta_valid, "confirmacion": confirmacion,
                "parametros_ganadora": params, "candidato_gana_en_valid": gana_valid, "rechazada_por_confirmacion": rechazan,
                "regla_decisora": regla, "seleccion_n_filas": None if sel_mask is None else int(sel_mask.sum()),
                "prueba_test": veredicto_prueba(confirmacion["test"][ev.titular_de("test")]) if gana_valid and "test" in confirmacion else None}
    log(f"{p.tarea} k={p.k} {p.modelo}: D114 {decision['decision']} -> {decision['modelo']}")
    out = {"tarea": p.tarea, "k": p.k, "modelo": p.modelo, "familia": p.familia, "n_boot": n_boot,
           "conservada": {"id": id_config(p.conservada), "config": p.conservada, **{s: kept["metricas"][s] for s in p.splits}},
           "configuraciones": filas, "reproduccion": rep, "pesos": pesos, "decision": decision, "meta": p.meta,
           "segundos_totales": time.perf_counter() - t_ini, "ram_pico_mb": ram_pico_mb(),
           "_preds": {"ids": p.ids, "ganador": ganador["preds"], "conservada": kept["preds"], "mejor": best["preds"]}}
    return out


# ---------------------------------------------------------------------------------------------------- fitting primitives
def ajustar_catboost(base: Dict[str, Any], cfg: Dict[str, Any], ponderado: bool, semilla: int, Xtr, ytr, Xva, yva, cat: Sequence[str]):
    """One CatBoost with the kept model's parameters but the three tuned ones; early stopping on the VALIDATION set (use_best_model)."""
    from catboost import CatBoostClassifier, Pool

    params = {**base, "depth": cfg["depth"], "learning_rate": cfg["learning_rate"], "l2_leaf_reg": cfg["l2_leaf_reg"]}
    if ponderado:
        params["auto_class_weights"] = "Balanced"
    m = CatBoostClassifier(random_seed=semilla, **params)
    m.fit(Pool(Xtr, ytr, cat_features=list(cat)), eval_set=Pool(Xva, yva, cat_features=list(cat)), use_best_model=True)
    return m


def _pred_cb(m, X, cat) -> np.ndarray:
    from catboost import Pool

    return m.predict_proba(Pool(X, cat_features=list(cat)))[:, 1]


def _ajustador_cb(tarea: str, semillas: Sequence[int], Xtr, ytr, Xva, yva, cat, Xeval: Dict[str, Any]) -> Callable:
    base = base_catboost(tarea)

    def ajustar(cfg, ponderado=False, con_train=False):
        modelos = [ajustar_catboost(base, cfg, ponderado, s, Xtr, ytr, Xva, yva, cat) for s in semillas]
        out = {sp: np.mean([_pred_cb(m, X, cat) for m in modelos], axis=0) for sp, X in Xeval.items()}
        if con_train:
            out["train"] = np.mean([_pred_cb(m, Xtr, cat) for m in modelos], axis=0)
        return out
    return ajustar


def _dispositivo():
    import torch

    return torch.device("cuda" if torch.cuda.is_available() else "cpu")


def alinear(ids_filas: np.ndarray, ids_guardados: np.ndarray, valores: np.ndarray) -> Optional[np.ndarray]:
    """Saved predictions reordered to the rows (by id, never by position); ``None`` if some row has no saved prediction."""
    pos = pd.Index(ids_guardados).get_indexer(ids_filas)
    if (pos < 0).any():
        return None
    return np.asarray(valores, dtype="float64")[pos]


def _guardada(ruta, col_id: str, clave: str, ids_filas: np.ndarray, mascara: Optional[np.ndarray] = None) -> Optional[np.ndarray]:
    try:
        z = np.load(ruta)
        ids_g, v = z[col_id], z[clave]
        if mascara is not None:
            ids_g, v = ids_g[mascara(z)], v[mascara(z)]
    except (OSError, KeyError):
        return None
    return alinear(ids_filas, ids_g, v)


# ---------------------------------------------------------------------------------------------------- problems (need the DB)
def _problema_t1(conn, k: int, modelo: str, muestra: Optional[int], semillas: Sequence[int]) -> Problema:
    from models import data as D
    from models import logistica, seguimiento as S

    from . import modelos_conservados as MC
    from .run_nuevas_t1 import submuestra_train

    d = MC._t1(conn, k)
    tr, va, te = submuestra_train(d["train"], muestra), d["valid"], d["test"]
    fam = MODELOS[("t1", modelo)]["familia"]
    num, cat = D.GRUPOS_BENEFICIOS["pre_entry+academico+beneficios"] if modelo == "cb_ben_pit" else D.GRUPOS["pre_entry+academico"]
    prep = D.Preprocesador(num, cat).fit(tr)
    pr = S.ARTEFACTOS / "preds"
    if modelo == "cb_ben_pit":
        ev = MC._t1_pit(conn, d["snap"], k)
        e_valid, e_test = ev[ev["anio_corte"] == 2024].reset_index(drop=True), ev[ev["anio_corte"] == 2025].reset_index(drop=True)
        z = np.load(pr / "t1_nuevas_pit_k1.npz")           # one file holds both cut years: align inside the year of each split
        guard = {}
        for s, e, anio in (("valid", e_valid, 2024), ("test", e_test, 2025)):
            m = z["anio_corte"] == anio
            guard[s] = alinear(e["episodio_id"].to_numpy(), z["episodio"][m], z["pit__cb_ben_pit"][m])
    else:
        e_valid, e_test = va, te
        guard = {s: _guardada(pr / f"t1_nuevas_k{k}.npz", f"episodio_{s}", f"{s}__{modelo}", e["episodio_id"].to_numpy())
                 for s, e in (("valid", e_valid), ("test", e_test))}
    E = {"valid": e_valid, "test": e_test}
    y = {s: e["y"].to_numpy() for s, e in E.items()}
    ytr, yva = tr["y"].to_numpy(), va["y"].to_numpy()
    limpio = {s: (e["n_sem_sin_reprob"].fillna(0).to_numpy() == 0) for s, e in E.items() if "n_sem_sin_reprob" in e.columns}
    evaluador = EvalBinario(y, {s: e["persona_key"].to_numpy() for s, e in E.items()}, limpio)
    meta = {"n": {"train": int(len(tr)), "valid": int(len(e_valid)), "test": int(len(e_test))}, "muestra": muestra, "semillas": list(semillas)}
    ids = {s: e["episodio_id"].to_numpy() for s, e in E.items()}
    comparable = (muestra is None) and len(semillas) == len(SEMILLAS)
    if fam == "cb":
        Ctr, Cva = prep.transform_catboost(tr), prep.transform_catboost(va)
        ajustar = _ajustador_cb("t1", semillas, Ctr, ytr, Cva, yva, cat, {s: prep.transform_catboost(e) for s, e in E.items()})
        return Problema("t1", k, modelo, "cb", rejilla_catboost(), config_conservada("cb", "t1"), evaluador, ajustar, ("valid", "test"), ytr,
                        {s: g for s, g in guard.items() if g is not None}, ids, True, comparable, meta)
    # logistic: the grid is the model's own C grid, fitted once (cheap); the kept C is the one its code picks on valid
    Xtr, Xva = prep.transform(tr), prep.transform(va)
    XE = {s: prep.transform(e) for s, e in E.items()}
    cache, ap_valid, t0 = {}, {}, time.perf_counter()
    for cfg in rejilla_lr("t1"):
        m, inf = logistica.ajustar(Xtr, ytr, Xva, yva, grid_c=(cfg["C"],), pesos=(None,))
        cache[cfg["C"]] = {s: m.predict_proba(X)[:, 1] for s, X in XE.items()}
        ap_valid[cfg["C"]] = inf["ap_valid"]
    kept_c = None
    for c, ap in ap_valid.items():                        # strict > : ties keep the smaller C, as models.logistica.ajustar
        if kept_c is None or ap > ap_valid[kept_c]:
            kept_c = c
    meta["segundos_rejilla_lr"] = time.perf_counter() - t0
    return Problema("t1", k, modelo, "lr", rejilla_lr("t1"), {"C": kept_c}, evaluador, lambda cfg, pond=False, tr_=False: cache[cfg["C"]],
                    ("valid", "test"), ytr, {s: g for s, g in guard.items() if g is not None}, ids, False, muestra is None, meta)


def _problema_t2(conn, k: int, modelo: str, muestra: Optional[int], semillas: Sequence[int]) -> Problema:
    from models import seguimiento as S, t2_data as TD
    from models import vars_nuevas_data as VD

    from .run_nuevas_t2 import submuestra_train, unir_ramos, unir_tipo

    tipo = modelo.endswith("_tipo_ramo")
    conjunto, prefijo_preds = (("c_nuevas+ramos_basicos+tipo_ramo", "t2_ramos_basicos_tipo_ramo") if tipo
                               else ("c_nuevas+ramos_basicos", "t2_ramos_basicos"))
    df = TD.cargar(conn)
    df = unir_ramos(df, VD._leer(conn, "SELECT * FROM neural_mart.snapshot_ramos_basicos_t2 ORDER BY 1"))
    if tipo:
        df = unir_tipo(df, VD._leer(conn, "SELECT * FROM neural_mart.snapshot_tipo_ramo_t2 ORDER BY 1"))
    parts = submuestra_train(TD.particion(df), muestra)
    del df
    num, cat = TD.CONJUNTOS[conjunto][0], TD.CONJUNTOS["c"][1]
    TD.verificar_sin_fuga(num, cat)
    tr, va = parts["train"], parts["valid"]
    prep = TD.PreprocesadorT2(num, cat).fit(tr)
    splits = ("valid", "test", "posterior")
    Ctr, Cva = prep.transform_catboost(tr), prep.transform_catboost(va)
    CE = {s: (Cva if s == "valid" else prep.transform_catboost(parts[s])) for s in splits}
    ytr, yva = tr["y"].to_numpy(), va["y"].to_numpy()
    y = {s: parts[s]["y"].to_numpy() for s in splits}
    m_limpia = mascara_limpia_t2(parts["valid"])             # amendment: T2 selects on the validation rows without P58 in either record
    limpio = {} if m_limpia is None else {"valid": m_limpia}
    evaluador = EvalT2(y, {s: parts[s]["persona_key"].to_numpy() for s in splits}, {s: parts[s]["periodo"].astype(str).to_numpy() for s in splits}, limpio)
    pr = S.ARTEFACTOS / "preds"
    guard = {s: _guardada(pr / f"{prefijo_preds}_{s}.npz", "intento_id", modelo, parts[s]["intento_id"].to_numpy()) for s in splits}
    ajustar = _ajustador_cb("t2", semillas, Ctr, ytr, Cva, yva, cat, CE)
    meta = {"n": {s: int(len(parts[s])) for s in ("train", *splits)}, "muestra": muestra, "semillas": list(semillas), "conjunto": conjunto,
            "n_valid_limpias": None if m_limpia is None else int(m_limpia.sum())}
    return Problema("t2", k, modelo, "cb", rejilla_catboost(), config_conservada("cb", "t2"), evaluador, ajustar, splits, ytr,
                    {s: g for s, g in guard.items() if g is not None}, {s: parts[s]["intento_id"].to_numpy() for s in splits}, True,
                    (muestra is None) and len(semillas) == len(SEMILLAS), meta)


def _problema_t3(conn, k: int, modelo: str, muestra: Optional[int], semillas: Sequence[int]) -> Problema:
    from models import data as D
    from models import seguimiento as S, t3_data as TD

    from .ablacion_variables import submuestra_train

    snap, sem = TD.cargar(conn)
    parts = submuestra_train(TD.particion(snap, k), muestra)
    tr, va = parts["train"], parts["valid"]
    splits = tuple(s for s in ("valid", "test", "posterior") if len(parts[s]))
    pr = S.ARTEFACTOS / "preds"
    guard = {s: _guardada(pr / f"t3_k{k}_{s}.npz", "episodio_id", modelo, parts[s]["episodio_id"].to_numpy()) for s in splits}
    evaluador = EvalT3({s: parts[s] for s in splits}, k)
    ids = {s: parts[s]["episodio_id"].to_numpy() for s in splits}
    meta = {"n": {s: int(len(parts[s])) for s in ("train", *splits)}, "muestra": muestra, "semillas": list(semillas)}
    comparable = (muestra is None) and len(semillas) == len(SEMILLAS)
    guard = {s: g for s, g in guard.items() if g is not None}
    if modelo == "dt_lr_adm":
        from models import t3_discreto as DT

        num, cat = TD.GRUPOS["adm"]
        TD.verificar_sin_fuga(num, cat)
        prep = D.Preprocesador(num, cat).fit(tr)
        cache, ll, t0 = {}, {}, time.perf_counter()
        for cfg in rejilla_lr("t3"):
            m, inf = DT.logistica_ajustar(prep, tr, va, k, grid_c=(cfg["C"],))
            cache[cfg["C"]] = {s: DT.logistica_cif(m, prep, parts[s], k) for s in splits}
            ll[cfg["C"]] = inf["logloss_valid"]
        kept_c = None
        for c, v in ll.items():                         # strict < : as models.t3_discreto.logistica_ajustar
            if kept_c is None or v < ll[kept_c]:
                kept_c = c
        meta["segundos_rejilla_lr"] = time.perf_counter() - t0
        return Problema("t3", k, modelo, "lr", rejilla_lr("t3"), {"C": kept_c}, evaluador, lambda cfg, pond=False, tr_=False: cache[cfg["C"]],
                        splits, None, guard, ids, False, muestra is None, meta)
    from models import t3_redes as NR

    num, cat = TD.GRUPOS[GRUPO_T3_NN]
    TD.verificar_sin_fuga(num, cat)
    prep = D.Preprocesador(num, cat).fit(tr)
    seq = {s: TD.construir_secuencias_t3(parts[s], sem, k) for s in ("train", *splits)}

    def conj(d, s):
        return NR.ConjuntoT3(prep.transform_num(d), prep.transform_cat_codes(d), d["u"].to_numpy(), d["causa"].to_numpy(), seq[s])

    ctr, cva = conj(tr, "train"), conj(va, "valid")
    cjs = {s: (cva if s == "valid" else conj(parts[s], s)) for s in splits}
    dev, U = _dispositivo(), TD.JMAX - k

    def ajustar(cfg, ponderado=False, con_train=False):
        acc = {s: [] for s in splits}
        for sd in semillas:
            r = NR.entrenar(ctr, cva, prep.cardinalidades(), U, sd, dev, gru_hidden=cfg["hidden"], dropout=cfg["dropout"])
            for s in splits:
                acc[s].append(NR.predecir_cif(r["model"], cjs[s], dev))
            del r
        return {s: np.mean(v, axis=0) for s, v in acc.items()}
    return Problema("t3", k, modelo, "gru", rejilla_gru(), config_conservada("gru", "t3"), evaluador, ajustar, splits, None, guard, ids,
                    False, comparable, meta)


def _problema_t5(conn, k: int, modelo: str, muestra: Optional[int], semillas: Sequence[int]) -> Problema:
    from models import data as D
    from models import gru as G
    from models import logistica
    from models import seguimiento as S, t45_data as TD

    from .ablacion_variables import submuestra_train

    snap, sem = TD.cargar(conn)
    parts = submuestra_train(TD.particion(snap, k), muestra)
    col = TD.TARGETS["T5"][0]
    tr, va, te = parts["train"], parts["valid"], parts["test"]
    grupo = GRUPO_T5[modelo]
    fam = MODELOS[("t5", modelo)]["familia"]
    num, cat = TD.GRUPOS[grupo]
    TD.verificar_sin_fuga(num, cat)
    prep = D.Preprocesador(num, cat).fit(tr)
    ytr = tr[col].to_numpy()
    splits = ("valid", "test")
    y = {s: parts[s][col].to_numpy() for s in splits}
    limpio = {s: parts[s]["n_sem_sin_reprobacion"].to_numpy() == 0 for s in splits if "n_sem_sin_reprobacion" in parts[s].columns}
    evaluador = EvalBinario(y, {s: parts[s]["persona_key"].to_numpy() for s in splits}, limpio)
    pr = S.ARTEFACTOS / "preds"
    guard = {s: _guardada(pr / f"t45_k{k}_{s}.npz", "episodio_id", f"T5__{modelo}", parts[s]["episodio_id"].to_numpy()) for s in splits}
    ids = {s: parts[s]["episodio_id"].to_numpy() for s in splits}
    comparable = (muestra is None) and len(semillas) == len(SEMILLAS)
    meta = {"n": {"train": int(len(tr)), "valid": int(len(va)), "test": int(len(te))}, "muestra": muestra, "semillas": list(semillas),
            "grupo": grupo}
    gd = {s: g for s, g in guard.items() if g is not None}
    if fam == "cb":
        ajustar = _ajustador_cb("t5", semillas, prep.transform_catboost(tr), ytr, prep.transform_catboost(va), y["valid"], cat,
                                {s: prep.transform_catboost(parts[s]) for s in splits})
        return Problema("t5", k, modelo, "cb", rejilla_catboost(), config_conservada("cb", "t5"), evaluador, ajustar, splits, ytr, gd, ids,
                        True, comparable, meta)
    if fam == "lr":      # the grid is the model's own C grid, fitted once; the kept C is the one its code picks on valid
        Xtr, Xva = prep.transform(tr), prep.transform(va)
        XE = {s: prep.transform(parts[s]) for s in splits}
        cache, ap_valid = {}, {}
        for cfg in rejilla_lr("t5"):
            m, inf = logistica.ajustar(Xtr, ytr, Xva, y["valid"], grid_c=(cfg["C"],), pesos=(None,))
            cache[cfg["C"]] = {s: m.predict_proba(X)[:, 1] for s, X in XE.items()}
            ap_valid[cfg["C"]] = inf["ap_valid"]
        kept_c = None
        for c, ap in ap_valid.items():      # strict > : ties keep the smaller C, as models.logistica.ajustar
            if kept_c is None or ap > ap_valid[kept_c]:
                kept_c = c
        return Problema("t5", k, modelo, "lr", rejilla_lr("t5"), {"C": kept_c}, evaluador, lambda cfg, pond=False, tr_=False: cache[cfg["C"]],
                        splits, ytr, gd, ids, False, comparable, meta)
    con_umb = grupo == TD.GRUPO_UMBRAL

    def conj(d):
        return G.Conjunto(TD.construir_secuencias_t45(d, sem, k, con_umbral=con_umb), prep.transform_num(d), prep.transform_cat_codes(d), d[col].to_numpy())

    ctr, cva, cte = conj(tr), conj(va), conj(te)
    cjs = {"valid": cva, "test": cte}
    dev = _dispositivo()

    def ajustar(cfg, ponderado=False, con_train=False):
        acc = {s: [] for s in (*splits, "train")}
        for sd in semillas:
            r = G.entrenar(ctr, cva, prep.cardinalidades(), seed=sd, device=dev, hidden=cfg["hidden"], dropout=cfg["dropout"],
                           pos_weight=peso_positivo(ytr) if ponderado else None)
            for s in splits:
                acc[s].append(G.predecir(r["model"], cjs[s], dev))
            if con_train:
                acc["train"].append(G.predecir(r["model"], ctr, dev))
            del r
        return {s: np.mean(v, axis=0) for s, v in acc.items() if v}
    meta["dispositivo"] = str(dev)
    return Problema("t5", k, modelo, "gru", rejilla_gru(), config_conservada("gru", "t5"), evaluador, ajustar, splits, ytr, gd, ids, True,
                    comparable, meta)


_PROBLEMAS = {"t1": _problema_t1, "t2": _problema_t2, "t3": _problema_t3, "t5": _problema_t5}


def cargar_problema(conn, tarea: str, k: int, modelo: str, muestra: Optional[int], semillas: Sequence[int]) -> Problema:
    return _PROBLEMAS[tarea](conn, k, modelo, muestra, semillas)


# ---------------------------------------------------------------------------------------------------- output and CLI
def validar_salida(salida: str) -> str:
    """Only NEW tuning names are accepted, so a run can never overwrite the files of the kept models or of earlier benchmarks."""
    if not salida.startswith(PREFIJOS_SALIDA) or any(c in salida for c in "/\\.") or not salida.replace("_", "").isalnum():
        raise ValueError(f"--salida must be a new name starting with one of {PREFIJOS_SALIDA}, got {salida!r}")
    return salida


def guardar_preds(salida: str, res: Dict) -> None:
    from models import seguimiento as S

    p = res.pop("_preds")
    (S.ARTEFACTOS / "preds").mkdir(parents=True, exist_ok=True)
    arrs: Dict[str, np.ndarray] = {}
    for s, ids in p["ids"].items():
        arrs[f"ids__{s}"] = np.asarray(ids)
        for rol in ("ganador", "conservada", "mejor"):
            arrs[f"{rol}__{s}"] = np.asarray(p[rol][s], dtype="float32")
    np.savez_compressed(S.ARTEFACTOS / "preds" / f"{salida}.npz", **arrs)


def parsear(argv: Optional[List[str]] = None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(description="Hyper-parameter / class-weight tuning of a kept model under D114.")
    ap.add_argument("--tarea", choices=("t1", "t2", "t3", "t5"), required=True)
    ap.add_argument("--k", type=int, default=None)
    ap.add_argument("--modelo", default=None)
    ap.add_argument("--muestra", type=int, default=None, help="train on a random 1/N of the TRAIN persons (smoke test)")
    ap.add_argument("--seeds", type=int, default=3)
    ap.add_argument("--boot", type=int, default=1000)
    ap.add_argument("--salida", default=None, help="new output name (default ajuste_<tarea>_k<k>_<modelo>)")
    a = ap.parse_args(argv)
    disponibles = [m for (t, m) in MODELOS if t == a.tarea]
    if a.modelo is None:
        a.modelo = disponibles[0]
    if a.modelo not in disponibles:
        ap.error(f"--modelo for {a.tarea} must be one of {disponibles}")
    ks = MODELOS[(a.tarea, a.modelo)]["k"]
    if a.k is None:
        a.k = ks[0]
    if a.k not in ks:
        ap.error(f"--k for {a.tarea} {a.modelo} must be one of {ks}")
    if not 1 <= a.seeds <= len(SEMILLAS):
        ap.error(f"--seeds must be between 1 and {len(SEMILLAS)}")
    a.salida = a.salida or f"ajuste_{a.tarea}_k{a.k}_{a.modelo}"
    try:
        validar_salida(a.salida)
    except ValueError as exc:
        ap.error(str(exc))
    return a


def main(argv: Optional[List[str]] = None) -> int:
    args = parsear(argv)
    log = lambda m: print(m, flush=True)   # noqa: E731
    try:
        from models import seguimiento as S
        from pipelines.common.db import dev_connection

        with dev_connection() as conn:
            prob = cargar_problema(conn, args.tarea, args.k, args.modelo, args.muestra, SEMILLAS[: args.seeds])
        log(f"cargado {args.tarea} k={args.k} {args.modelo}: n={prob.meta.get('n')}")
        res = ejecutar(prob, args.boot, log)
        res["version_codigo"] = S.version_codigo()
        guardar_preds(args.salida, res)
        S.ARTEFACTOS.mkdir(exist_ok=True)
        (S.ARTEFACTOS / f"{args.salida}.json").write_text(json.dumps(res, indent=1, default=float), encoding="utf-8")
        print(f"escrito artefactos/{args.salida}.json ({res['segundos_totales']:.0f} s, RAM pico {res['ram_pico_mb']} MB)")
    except Exception as exc:
        import traceback
        traceback.print_exc()
        print(f"ERROR: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
