"""Child process of the evaluator: runs the candidate on the pickled fold inputs and writes the predictions.

``python -m autoresearch.t1.corredor --entrada DIR --candidato entrenar.py --salida DIR``. The inputs never hold the validation
labels (the evaluator keeps them); the candidate file is imported by path and called once per fold.
"""
from __future__ import annotations

import argparse
import importlib.util
import pickle
import sys
from pathlib import Path

import numpy as np


def cargar_candidato(ruta: Path):
    spec = importlib.util.spec_from_file_location("candidato_entrenar", str(ruta))
    modulo = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(modulo)
    return modulo


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--entrada", required=True)
    ap.add_argument("--candidato", required=True)
    ap.add_argument("--salida", required=True)
    args = ap.parse_args(argv)
    entrada, salida = Path(args.entrada), Path(args.salida)
    modulo = cargar_candidato(Path(args.candidato))
    for ruta in sorted(entrada.glob("fold_*.pkl"), key=lambda p: int(p.stem.split("_")[1])):
        with open(ruta, "rb") as fh:
            e = pickle.load(fh)
        p = modulo.ajustar_y_predecir(e["train"], e["X_valid"], e["sem_train"], e["sem_valid"], e["semilla"])
        np.save(salida / ruta.name.replace("fold_", "pred_").replace(".pkl", ".npy"), np.asarray(p, dtype="float64"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
