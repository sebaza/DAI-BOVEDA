"""Build the side tables of the basic-science family signals (migration 037; ``features_ramos_basicos``).

``python -m pipelines.snapshots.ramos_basicos`` (localhost dev DB only; needs migration 037 and built ``snapshot_t1``, ``snapshot_t2``,
``snapshot_t3`` and ``snapshot_t6``) reads ``neural_core`` / ``neural_stg`` and the cuts of the official snapshots and replaces
``neural_mart.snapshot_ramos_basicos_t1`` / ``snapshot_ramos_basicos`` (T3, T4, T5) / ``_t6`` / ``_t2`` and the summary in ONE transaction.
The official snapshots are not touched. Units: T1 uses the attempts of its own episode (as ``snapshot_t1``); T3-T6 use the attempts
re-keyed onto the T3 units (Plan Comun linking, as ``variables_nuevas``). Output: counts and coverage shares only, never a row of a person.
Run it again after every rebuild of those snapshots.
"""
from __future__ import annotations

import argparse
import hashlib
import sys
import time
from typing import Callable, Dict, List, Optional

import pandas as pd

from ..migrate import ALLOWED_SCHEMAS
from . import features_ramos_basicos as RB
from . import features_t3 as F3
from . import t1 as T1
from . import t3 as T3

Q_DEPTOS_CONTEOS = """
SELECT materia || '-' || curso AS codigo_asignatura, cod_depto, count(*) AS n
FROM {stg}.ban_historia_notas WHERE cod_depto IS NOT NULL GROUP BY 1, 2
"""
Q_TITULOS_CONTEOS = """
SELECT materia || '-' || curso AS codigo_asignatura, titulo, count(*) AS n
FROM {stg}.ban_historia_notas WHERE cod_depto IN ('DCCB', 'SSED') AND titulo IS NOT NULL GROUP BY 1, 2
"""
Q_INTENTOS_RB = """
SELECT intento_id, episodio_id, periodo, codigo_asignatura, es_intento_evaluado, aprobado_curricular, nota_numerica, nota_es_heredada
FROM {core}.intento_asignatura WHERE episodio_id IS NOT NULL
"""
Q_CORTES_T1 = "SELECT episodio_id, k, periodo_admision FROM {mart}.snapshot_t1"
Q_CORTES_T3 = "SELECT episodio_id, k FROM {mart}.snapshot_t3"
Q_CORTES_T6 = "SELECT episodio_id, semestres_a_egreso AS k FROM {mart}.snapshot_t6"
Q_FILAS_T2 = "SELECT intento_id, episodio_id, periodo, codigo_asignatura FROM {mart}.snapshot_t2"
FAMILIAS_COBERTURA = ("mat", "fis", "qui")


def cobertura(v: pd.DataFrame, nombre: str, por_k: bool = True) -> Dict[str, str]:
    """Rows and share of rows with at least one evaluated attempt of each family, per cut (aggregates only)."""
    res: Dict[str, str] = {}
    grupos = v.groupby("k") if por_k else [("todo", v)]
    for k, g in grupos:
        clave = f"{nombre}_k{k}" if por_k else f"{nombre}_{k}"
        res[f"{clave}_filas"] = str(len(g))
        for f in FAMILIAS_COBERTURA:
            res[f"{clave}_con_{f}"] = f"{float((g[f'{f}_n_eval'] > 0).mean()):.4f}"
    return res


def _intentos(conn, schemas: Dict[str, str]) -> pd.DataFrame:
    it = T1._read(conn, Q_INTENTOS_RB, schemas)
    it["nota_numerica"] = pd.to_numeric(it["nota_numerica"]).astype("float64")
    it["episodio_id"] = it["episodio_id"].astype("int64")
    return it


def construir(conn, schemas: Dict[str, str], out: Callable[[str], None] = print):
    """``{t1, t3, t6, t2}`` DataFrames ready to copy."""
    t0 = time.monotonic()
    deptos = RB.departamento_por_curso(T1._read(conn, Q_DEPTOS_CONTEOS, schemas))
    familia = RB.familia_por_curso(deptos, T1._read(conn, Q_TITULOS_CONTEOS, schemas))
    out(f"cursos por familia: {familia.value_counts().to_dict()}")

    # T1: the attempts of the episode itself
    it = _intentos(conn, schemas)
    c1 = T1._read(conn, Q_CORTES_T1, schemas)
    v1 = RB.senales_corte(c1, it, familia)
    out(f"T1: {len(v1):,} filas ({time.monotonic() - t0:.0f} s)")

    # T2: one row per attempt of snapshot_t2, the record of the attempt's episode
    f2 = T1._read(conn, Q_FILAS_T2, schemas)
    f2["periodo"] = f2["periodo"].astype(str)
    v2 = RB.senales_t2(f2, it, familia)
    out(f"T2: {len(v2):,} filas ({time.monotonic() - t0:.0f} s)")
    del it, f2

    # T3 / T4 / T5 and T6: the attempts re-keyed onto the T3 units (same input as variables_nuevas)
    ep, es, it3, via, tit, malla, prog_cat, latest = T3.cargar(conn, schemas)
    del via, malla, prog_cat, latest
    u = F3.unidades_t3(ep, es, tit, it3)
    adm = u.pop[["episodio_id", "periodo_admision"]].drop_duplicates("episodio_id")
    c3 = T1._read(conn, Q_CORTES_T3, schemas).merge(adm, on="episodio_id", how="left")
    v3 = RB.senales_corte(c3, u.intentos, familia)
    out(f"T3/T4/T5: {len(v3):,} filas ({time.monotonic() - t0:.0f} s)")
    c6 = T1._read(conn, Q_CORTES_T6, schemas).merge(adm, on="episodio_id", how="left")
    v6 = RB.senales_corte(c6, u.intentos, familia).drop(columns="k")
    out(f"T6: {len(v6):,} filas ({time.monotonic() - t0:.0f} s)")
    if v6["episodio_id"].duplicated().any():
        raise RuntimeError("snapshot_t6 has repeated episodes")
    return {"t1": v1, "t3": v3, "t6": v6, "t2": v2, "n_cursos": {f: int((familia == f).sum()) for f in FAMILIAS_COBERTURA}}


def build(conn, out: Callable[[str], None] = print):
    schemas = {"core": "neural_core", "mart": "neural_mart", "meta": "neural_meta", "stg": "neural_stg"}
    for schema in schemas.values():
        if schema not in ALLOWED_SCHEMAS:
            raise RuntimeError(f"schema {schema!r} is not one of {ALLOWED_SCHEMAS}")
    t0 = time.monotonic()
    r = construir(conn, schemas, out)
    corte = ["episodio_id", "k", *RB.COLS_CORTE]
    digest = hashlib.sha256(pd.util.hash_pandas_object(
        r["t3"][["episodio_id", "k", "mat_n_eval", "fis_n_rep", "qui_prom"]].astype(str), index=False).to_numpy().tobytes()).hexdigest()
    resumen = {**cobertura(r["t1"], "t1"), **cobertura(r["t3"], "t3"), **cobertura(r["t6"].assign(k=0), "t6", por_k=False)}
    t2 = r["t2"]
    resumen["t2_filas"] = str(len(t2))
    for f in FAMILIAS_COBERTURA:
        resumen[f"t2_filas_{f}"] = str(int(t2[f"fam_{f}"].sum()))
        resumen[f"cursos_{f}"] = str(r["n_cursos"][f])
    mart = schemas["mart"]
    tablas = {"t1": "snapshot_ramos_basicos_t1", "t3": "snapshot_ramos_basicos", "t6": "snapshot_ramos_basicos_t6",
              "t2": "snapshot_ramos_basicos_t2"}
    with conn.transaction():
        with conn.cursor() as cur:
            cur.execute(f"TRUNCATE {', '.join(f'{mart}.{t}' for t in tablas.values())}, {mart}.snapshot_ramos_basicos_resumen")
        T1._copy(conn, f"{mart}.{tablas['t1']}", corte, r["t1"])
        T1._copy(conn, f"{mart}.{tablas['t3']}", corte, r["t3"])
        T1._copy(conn, f"{mart}.{tablas['t6']}", ["episodio_id", *RB.COLS_CORTE], r["t6"])
        T1._copy(conn, f"{mart}.{tablas['t2']}", ["intento_id", *RB.COLS_T2], t2)
        rows = [("hash_datos", digest, "sha256 of (episode, k, mat_n_eval, fis_n_rep, qui_prom) of the T3 table")]
        rows += [(k, v, None) for k, v in resumen.items()]
        with conn.cursor() as cur:
            cur.executemany(f"INSERT INTO {mart}.snapshot_ramos_basicos_resumen (clave, valor, nota) VALUES (%s, %s, %s)", rows)
    for k, v in resumen.items():
        out(f"  {k}: {v}")
    out(f"hash: {digest}; total {time.monotonic() - t0:.0f} s (una transaccion)")
    return r


def main(argv: Optional[List[str]] = None) -> int:
    argparse.ArgumentParser(description="Build the side tables of the basic-science family signals.").parse_args(argv)
    try:
        from ..common.db import dev_connection

        with dev_connection() as conn:
            build(conn)
    except Exception as exc:  # no secrets in these messages
        print(f"ERROR: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
