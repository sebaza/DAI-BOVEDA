"""D114 selection of the T5 model with the rule-proximity group (D126), on the academic target.

Same rule as the rest of the repository: VALID decides with the paired AP difference (bootstrap grouped by person, 1,000 resamples), TEST only
confirms (a significant loss against the model it replaces, or against the previous family retrained on the new label, rejects it) and a
tie goes to the simpler model (logistic < CatBoost < network, then the smaller input group). The incumbent is the model kept by D125
(``lr_agg``): a candidate is a winner only if its valid difference over the incumbent has an interval above zero; among the winners the best
valid AP is taken and then moved to a simpler winner whenever ``best - simpler`` has no interval above zero.

``python -m evaluation.seleccion_t5_d126 [--boot 1000]`` reads ``artefactos/preds/t45_k{k}_{valid,test}.npz`` and the labels of
``neural_mart.snapshot_t45``; it writes aggregates only to ``artefactos/seleccion_t5_d126.json``.
"""
from __future__ import annotations

import argparse
import json
import sys
from typing import Callable, Dict, List, Optional, Sequence

import numpy as np
import pandas as pd

from evaluation import metrics_t45 as M45
from models import seguimiento as S
from models import t45_data as TD

KS = (2, 4)
INCUMBENTE = "lr_agg"
FAMILIAS = ("lr", "cb", "gru")
GRUPOS = ("adm", "agg", "umb")
CANDIDATOS = tuple(f"{f}_{g}" for f in FAMILIAS for g in GRUPOS)
ANTERIOR = {2: "gru_adm", 4: "gru_agg"}          # the family kept before D125, retrained on the new label (confirmation reference)


def complejidad(nombre: str):
    """Simplicity order of ``<family>_<group>``: the family first (logistic < CatBoost < network), then the group (adm < agg < umb)."""
    fam, grupo = nombre.split("_", 1)
    return (FAMILIAS.index(fam), GRUPOS.index(grupo))


def gana(delta: Optional[Dict[str, float]]) -> bool:
    return delta is not None and delta["lo"] > 0


def perdida_significativa(delta: Optional[Dict[str, float]]) -> bool:
    return delta is not None and delta["hi"] < 0


def decidir(ap_valid: Dict[str, float], delta_valid: Callable[[str, str], Optional[Dict[str, float]]], incumbente: str = INCUMBENTE) -> Dict:
    """Winner of the validation step. ``delta_valid(a, b)`` is the paired valid AP difference ``a - b`` with its interval."""
    ganadores = [c for c in ap_valid if c != incumbente and gana(delta_valid(c, incumbente))]
    if not ganadores:
        return {"ganadores": [], "mejor_valid": None, "elegido": incumbente}
    mejor = max(ganadores, key=lambda c: ap_valid[c])
    actual = mejor
    for s in sorted((g for g in ganadores if complejidad(g) < complejidad(mejor)), key=complejidad):
        if complejidad(s) < complejidad(actual) and not gana(delta_valid(actual, s)):
            actual = s
    return {"ganadores": sorted(ganadores), "mejor_valid": mejor, "elegido": actual}


def _cargar(k: int, split: str, ids: np.ndarray, nombres: Sequence[str]) -> Dict[str, np.ndarray]:
    z = np.load(S.ARTEFACTOS / "preds" / f"t45_k{k}_{split}.npz")
    pos = pd.Index(z["episodio_id"]).get_indexer(ids)
    if (pos < 0).any():
        raise RuntimeError("saved predictions do not cover the rows: rerun run_t45")
    return {n: z[f"T5__{n}"][pos].astype("float64") for n in nombres if f"T5__{n}" in z.files}


def evaluar(parts: Dict[str, pd.DataFrame], k: int, n_boot: int) -> Dict:
    col = TD.TARGETS["T5"][0]
    out: Dict = {}
    datos = {}
    for s in ("valid", "test"):
        d = parts[s]
        datos[s] = (d[col].to_numpy(), _cargar(k, s, d["episodio_id"].to_numpy(), CANDIDATOS), M45.remuestreos(d["persona_key"].to_numpy(), n_boot, seed=7))
    yv, pv, iv = datos["valid"]
    yt, pt, it = datos["test"]
    disponibles = [c for c in CANDIDATOS if c in pv]
    cache: Dict = {}

    def delta(a: str, b: str, split: str = "valid"):
        if (a, b, split) not in cache:
            y, p, idx = datos[split]
            cache[(a, b, split)] = M45.bootstrap_agrupado(y, {a: p[a], b: p[b]}, idx, [(a, b)])[f"{a}__vs__{b}"]["ap"]
        return cache[(a, b, split)]

    ap_valid = {c: float(M45.bootstrap_agrupado(yv, {c: pv[c]}, iv[:1])[c]["ap"]["punto"]) for c in disponibles}
    paso = decidir(ap_valid, delta)
    elegido = paso["elegido"]
    ref = ANTERIOR[k]
    conf = {"vs_incumbente": {s: delta(elegido, INCUMBENTE, s) for s in ("valid", "test")} if elegido != INCUMBENTE else None,
            "vs_familia_anterior_reentrenada": {s: delta(elegido, ref, s) for s in ("valid", "test")} if elegido != ref else None}
    rechaza = [n for n, v in (conf["vs_incumbente"] or {}).items() if n == "test" and perdida_significativa(v)] + \
              [n for n, v in (conf["vs_familia_anterior_reentrenada"] or {}).items() if n == "test" and perdida_significativa(v)]
    final = INCUMBENTE if rechaza else elegido
    mejor_clasico = max((c for c in disponibles if c.startswith(("lr_", "cb_"))), key=lambda c: ap_valid[c])
    mejor_red = max((c for c in disponibles if c.startswith("gru_")), key=lambda c: ap_valid[c])
    out = {"ap_valid": ap_valid, "incumbente": INCUMBENTE, "paso_valid": paso,
           "delta_valid_vs_incumbente": {c: delta(c, INCUMBENTE) for c in disponibles if c != INCUMBENTE},
           "delta_test_vs_incumbente": {c: delta(c, INCUMBENTE, "test") for c in disponibles if c != INCUMBENTE},
           "mejor_clasico_valid": mejor_clasico, "mejor_red_valid": mejor_red,
           "red_menos_clasico_valid": delta(mejor_red, mejor_clasico), "confirmacion": conf, "rechazado_por_confirmacion": rechaza,
           "conservado": final, "n": {s: int(len(parts[s])) for s in ("valid", "test")},
           "eventos": {"valid": int(yv.sum()), "test": int(yt.sum())}}
    return out


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="D114 selection of the T5 model (D126).")
    ap.add_argument("--boot", type=int, default=1000)
    a = ap.parse_args(argv)
    try:
        from pipelines.common.db import dev_connection

        with dev_connection() as conn:
            snap, _ = TD.cargar(conn)
        res = {}
        for k in KS:
            res[f"k{k}"] = evaluar(TD.particion(snap, k), k, a.boot)
            r = res[f"k{k}"]
            print(f"k={k}: ganadores {r['paso_valid']['ganadores']} -> elegido {r['paso_valid']['elegido']}; conservado {r['conservado']}", flush=True)
        (S.ARTEFACTOS / "seleccion_t5_d126.json").write_text(json.dumps(res, indent=1, default=float), encoding="utf-8")
    except Exception as exc:
        import traceback
        traceback.print_exc()
        print(f"ERROR: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
