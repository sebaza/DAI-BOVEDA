"""Freezes the T1 data of the pilot: ``python -m autoresearch.t1.congelar --k 2``.

* Reads the localhost dev database in a read-only session (the only module of the pilot that needs it).
* Keeps observed rows of the requested ``k`` and cohorts 2015-2021. Cohorts 2022 onwards are reserved for the single
  confirmation described in ``programa.md`` and never reach the file.
* Replaces ``persona_key`` and ``episodio_id`` by arbitrary integer codes (``grupo``, ``fila``) assigned in shuffled order, so
  the codes do not follow the order of the keys, and drops every forbidden column that is not needed
  (``periodo_horizonte`` stays: the label embargo of the folds needs it).
* Writes two parquet files and a manifest with aggregates and the sha256 of each file; prints aggregates only.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Dict, List, Tuple

import numpy as np
import pandas as pd

from models import data as D

RAIZ = Path(__file__).resolve().parents[2]                              # Redes/
SALIDA_POR_DEFECTO = RAIZ / "artefactos" / "autoresearch_t1"
NOMBRE_DATOS = "congelado.parquet"
NOMBRE_SEM = "congelado_semestres.parquet"
NOMBRE_MANIFIESTO = "manifiesto.json"
NOMBRE_LIBRO = "resultados.tsv"
COHORTE_MIN, COHORTE_MAX = 2015, 2021
SEMILLA_CODIGOS = 20261218
CLAVES = ["episodio_id", "k"]
IDENTIFICADORES = ["fila", "grupo", "y", "k", "cohorte_anio", "periodo_admision", "periodo_corte", "periodo_horizonte"]


def columnas_candidatas() -> List[str]:
    """Every feature column any official group may use (kept group, benefits are left out on purpose)."""
    num, cat = D.GRUPOS["pre_entry+academico"]
    todas = [*num, *cat, *D.RAMOS_NUM, *D.TIPO_NUM, *D.NUEVAS_NUM]
    return [c for c in dict.fromkeys(todas) if c not in IDENTIFICADORES]


def _unir_uno_a_uno(snap: pd.DataFrame, lado: pd.DataFrame, columnas: List[str], nombre: str) -> pd.DataFrame:
    if lado.duplicated(CLAVES).any():
        raise ValueError(f"la tabla lateral {nombre} no es uno a uno por (episodio_id, k)")
    antes = len(snap)
    out = snap.merge(lado[[*CLAVES, *columnas]], on=CLAVES, how="left", validate="one_to_one")
    if len(out) != antes:
        raise ValueError(f"la union con {nombre} cambio el numero de filas")
    return out


def preparar_congelado(snap: pd.DataFrame, sem: pd.DataFrame, ramos: pd.DataFrame, tipo: pd.DataFrame, k: int,
                       semilla: int = SEMILLA_CODIGOS) -> Tuple[pd.DataFrame, pd.DataFrame, Dict]:
    """Pure part of the freeze: ``(frame, semestres, resumen)``; no I/O."""
    m = ((snap["estado_muestra"] == "observada") & (snap["k"] == k) & snap["cohorte_anio"].between(COHORTE_MIN, COHORTE_MAX)
         & snap["continua"].notna())
    s = snap.loc[m].copy()
    assert s["cohorte_anio"].max() <= COHORTE_MAX, "cohorts >= 2022 are reserved and must never reach the freeze"
    if s.empty:
        raise ValueError("no hay filas observadas para el k pedido")
    if s["episodio_id"].duplicated().any():
        raise ValueError("episodio_id repetido dentro de un mismo k")
    sin_lateral = {nombre: int((~s["episodio_id"].isin(lado.loc[lado["k"] == k, "episodio_id"])).sum())
                   for nombre, lado in (("ramos_basicos", ramos), ("tipo_ramo", tipo))}
    s = _unir_uno_a_uno(s, ramos, list(D.RAMOS_NUM), "snapshot_ramos_basicos_t1")
    s = _unir_uno_a_uno(s, tipo, list(D.TIPO_NUM), "snapshot_tipo_ramo_t1")
    s["y"] = (~s["continua"].astype(bool)).astype("int8")

    rng = np.random.default_rng(semilla)
    llaves = pd.unique(s["persona_key"])
    s["grupo"] = s["persona_key"].map(dict(zip(llaves, rng.permutation(len(llaves))))).astype("int64")
    s["fila"] = rng.permutation(len(s)).astype("int64")
    ids_fila = dict(zip(s["episodio_id"], s["fila"]))

    faltan = [c for c in [*IDENTIFICADORES[2:], *columnas_candidatas()] if c not in s.columns]
    if faltan:
        raise ValueError(f"faltan columnas en el snapshot: {faltan}")
    frame = s[[*IDENTIFICADORES, *columnas_candidatas()]].sort_values("fila").reset_index(drop=True)

    t = sem.loc[sem["episodio_id"].isin(ids_fila) & (sem["j"] <= k)].copy()
    t["fila"] = t["episodio_id"].map(ids_fila).astype("int64")
    t = t.drop(columns=["episodio_id"]).sort_values(["fila", "j"]).reset_index(drop=True)
    if len(t) != k * len(frame) or t.duplicated(["fila", "j"]).any():
        raise ValueError("la tabla de semestres no tiene exactamente k filas por episodio congelado")

    prohibidas = (D.FORBIDDEN - {"periodo_horizonte"}) & (set(frame.columns) | set(t.columns))
    assert not prohibidas, f"forbidden columns in the freeze: {sorted(prohibidas)}"
    assert frame["cohorte_anio"].max() <= COHORTE_MAX
    por = frame.groupby("cohorte_anio")["y"].agg(["size", "sum"])
    resumen = {"k": int(k), "n": int(len(frame)), "n_por_cohorte": {str(a): int(v) for a, v in por["size"].items()},
               "eventos_por_cohorte": {str(a): int(v) for a, v in por["sum"].items()},
               "filas_sin_lateral": sin_lateral, "columnas": list(frame.columns), "columnas_semestre": list(t.columns)}
    return frame, t, resumen


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def escribir_congelado(frame: pd.DataFrame, sem: pd.DataFrame, resumen: Dict, datos: Path, salida: Path,
                       rehacer: bool = False) -> Dict:
    """Writes parquet files and manifest under ``datos``; ``salida`` holds the ledger that a redo must not outlive."""
    datos, salida = Path(datos), Path(salida)
    if (datos / NOMBRE_MANIFIESTO).exists():
        if not rehacer:
            raise FileExistsError("ya existe un congelado; use --rehacer solo si aun no hay experimentos evaluados")
        libro = salida / NOMBRE_LIBRO
        if libro.exists() and len([ln for ln in libro.read_text(encoding="utf-8").splitlines() if ln.strip()]) > 1:
            raise PermissionError("hay experimentos evaluados en el libro: el congelado ya no se puede rehacer")
    datos.mkdir(parents=True, exist_ok=True)
    frame.to_parquet(datos / NOMBRE_DATOS, index=False, engine="pyarrow")
    sem.to_parquet(datos / NOMBRE_SEM, index=False, engine="pyarrow")
    manifiesto = {**resumen, "sha256": {NOMBRE_DATOS: _sha256(datos / NOMBRE_DATOS), NOMBRE_SEM: _sha256(datos / NOMBRE_SEM)}}
    (datos / NOMBRE_MANIFIESTO).write_text(json.dumps(manifiesto, indent=2, sort_keys=True), encoding="utf-8")
    return manifiesto


def congelar(k: int, datos: Path = SALIDA_POR_DEFECTO / "datos", salida: Path = SALIDA_POR_DEFECTO,
             rehacer: bool = False) -> Dict:
    """Reads the dev database (read only) and freezes the data. Needs the ``DEV_*`` variables."""
    from models.data import cargar_desde_db
    from pipelines.common.db import dev_connection

    if (Path(datos) / NOMBRE_MANIFIESTO).exists() and not rehacer:
        raise FileExistsError("ya existe un congelado; use --rehacer solo si aun no hay experimentos evaluados")
    from models import vars_nuevas_data as VD

    conn = dev_connection()
    try:
        conn.read_only = True
        snap, sem = cargar_desde_db(conn)
        ramos = VD._leer(conn, "SELECT * FROM neural_mart.snapshot_ramos_basicos_t1 ORDER BY 1, 2")
        tipo = VD._leer(conn, "SELECT * FROM neural_mart.snapshot_tipo_ramo_t1 ORDER BY 1, 2")
    finally:
        conn.close()
    frame, t, resumen = preparar_congelado(snap, sem, ramos, tipo, k)
    return escribir_congelado(frame, t, resumen, datos, salida, rehacer)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--k", type=int, default=2)
    ap.add_argument("--rehacer", action="store_true")
    args = ap.parse_args(argv)
    man = congelar(args.k, rehacer=args.rehacer)
    print(f"congelado k={man['k']} n={man['n']}")
    print(f"  filas sin datos en tablas laterales: {man['filas_sin_lateral']}")
    for a in sorted(man["n_por_cohorte"]):
        print(f"  cohorte {a}: n={man['n_por_cohorte'][a]} eventos={man['eventos_por_cohorte'][a]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
