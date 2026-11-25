"""Build the side tables of the course-type group signals (migration 038; ``features_tipo_ramo``).

``python -m pipelines.snapshots.tipo_ramo`` (localhost dev DB only; needs migration 038 and built ``snapshot_t1``, ``snapshot_t2``,
``snapshot_t3`` and ``snapshot_t6``) reads ``neural_core`` / ``neural_stg`` and the cuts of the official snapshots and replaces
``neural_mart.snapshot_tipo_ramo_t1`` / ``snapshot_tipo_ramo`` (T3, T4, T5) / ``_t6`` / ``_t2`` and the summary in ONE transaction. It never
reads or writes the 037 tables and never touches the official snapshots. Units: T1 uses the attempts of its own episode (as
``snapshot_t1``); T3-T6 use the attempts re-keyed onto the T3 units (Plan Comun linking, as ``ramos_basicos``). Output: counts and
coverage shares only, never a row of a person. Run it again after every rebuild of those snapshots.

``construir_mapa`` is the single source of the (program, course) -> group table; ``evaluation.vista_historica`` reads it too.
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
from . import features_tipo_ramo as TR
from . import t1 as T1
from . import t3 as T3
from .ramos_basicos import Q_CORTES_T1, Q_CORTES_T3, Q_CORTES_T6, Q_DEPTOS_CONTEOS, Q_FILAS_T2, Q_TITULOS_CONTEOS

Q_NOMBRES_DEPTO = "SELECT cod_depto, nom_depto, count(*) AS n FROM {stg}.ban_historia_notas WHERE cod_depto IS NOT NULL GROUP BY 1, 2"
Q_AREAS = "SELECT cod_programa, area_conocimiento::text AS area_conocimiento FROM {core}.programa"
Q_INSCRIPCIONES = "SELECT cod_carrera AS cod_programa, codigo_asignatura, count(*) AS n FROM {core}.intento_asignatura GROUP BY 1, 2"
Q_INTENTOS_TR = """
SELECT intento_id, episodio_id, periodo, cod_carrera, codigo_asignatura, es_intento_evaluado, aprobado_curricular, nota_numerica, nota_es_heredada
FROM {core}.intento_asignatura WHERE episodio_id IS NOT NULL
"""
GRUPOS_COBERTURA = TR.NOMBRES


def cobertura(v: pd.DataFrame, nombre: str, por_k: bool = True) -> Dict[str, str]:
    """Rows and share of rows with at least one evaluated attempt of each group, per cut (aggregates only)."""
    res: Dict[str, str] = {}
    grupos = v.groupby("k") if por_k else [("todo", v)]
    for k, g in grupos:
        clave = f"{nombre}_k{k}" if por_k else f"{nombre}_{k}"
        res[f"{clave}_filas"] = str(len(g))
        for p in GRUPOS_COBERTURA:
            res[f"{clave}_con_{p}"] = f"{float((g[f'{p}_n_eval'] > 0).mean()):.4f}"
    return res


def _intentos(conn, schemas: Dict[str, str]) -> pd.DataFrame:
    it = T1._read(conn, Q_INTENTOS_TR, schemas)
    it["nota_numerica"] = pd.to_numeric(it["nota_numerica"]).astype("float64")
    it["episodio_id"] = it["episodio_id"].astype("int64")
    it["cod_carrera"] = it["cod_carrera"].astype(str)
    return it


def construir_mapa(conn, schemas: Dict[str, str]) -> Dict[str, object]:
    """``{tabla, nombres, participacion}``: ``tabla`` = ``cod_programa``, ``codigo_asignatura``, ``grupo`` for every (program, course)
    pair that has at least one attempt; ``nombres`` = ``cod_depto -> plain-Spanish name``; ``deptos`` = ``codigo_asignatura``,
    ``cod_depto``. Static metadata over the whole history (see the module docstring of ``features_tipo_ramo``)."""
    deptos = RB.departamento_por_curso(T1._read(conn, Q_DEPTOS_CONTEOS, schemas))
    familia = RB.familia_por_curso(deptos, T1._read(conn, Q_TITULOS_CONTEOS, schemas))
    insc = T1._read(conn, Q_INSCRIPCIONES, schemas)
    insc["n"] = insc["n"].astype("int64")
    insc["cod_programa"] = insc["cod_programa"].astype(str)
    matri = insc.merge(deptos, on="codigo_asignatura", how="left").groupby(["cod_programa", "cod_depto"], dropna=False, as_index=False)["n"].sum()
    part = TR.participacion(matri)
    areas = T1._read(conn, Q_AREAS, schemas)
    areas = dict(zip(areas["cod_programa"].astype(str), areas["area_conocimiento"]))
    tabla = TR.grupos_por_programa_curso(deptos, part, areas, familia, cursos_por_programa=insc[["cod_programa", "codigo_asignatura"]])
    nombres = TR.nombres_departamentos(T1._read(conn, Q_NOMBRES_DEPTO, schemas))
    return {"tabla": tabla, "nombres": nombres, "participacion": part, "deptos": deptos, "inscripciones": insc}


def construir(conn, schemas: Dict[str, str], out: Callable[[str], None] = print):
    """``{t1, t3, t6, t2, ...}`` DataFrames ready to copy."""
    t0 = time.monotonic()
    mapa = construir_mapa(conn, schemas)
    tabla = mapa["tabla"]
    out(f"pares (programa, curso) por grupo: {tabla['grupo'].value_counts().to_dict()}")

    # T1: the attempts of the episode itself
    it = _intentos(conn, schemas)
    c1 = T1._read(conn, Q_CORTES_T1, schemas)
    v1 = TR.senales_corte(c1, it, tabla)
    out(f"T1: {len(v1):,} filas ({time.monotonic() - t0:.0f} s)")

    # T2: one row per attempt of snapshot_t2, the record of the attempt's episode
    f2 = T1._read(conn, Q_FILAS_T2, schemas)
    f2["periodo"] = f2["periodo"].astype(str)
    f2 = f2.merge(it[["intento_id", "cod_carrera"]], on="intento_id", how="left", validate="one_to_one")
    if f2["cod_carrera"].isna().any():
        raise RuntimeError("snapshot_t2 has attempts without a program")
    v2 = TR.senales_t2(f2, it, tabla)
    out(f"T2: {len(v2):,} filas ({time.monotonic() - t0:.0f} s)")
    del f2

    # T3 / T4 / T5 and T6: the attempts re-keyed onto the T3 units; the program of each attempt is its own (``cod_carrera``)
    ep, es, it3, via, tit, malla, prog_cat, latest = T3.cargar(conn, schemas)
    del via, malla, prog_cat, latest, it
    u = F3.unidades_t3(ep, es, tit, it3)
    adm = u.pop[["episodio_id", "periodo_admision"]].drop_duplicates("episodio_id")
    prog = _intentos_programa(conn, schemas)
    intentos3 = u.intentos.merge(prog, on="intento_id", how="inner", validate="many_to_one")
    c3 = T1._read(conn, Q_CORTES_T3, schemas).merge(adm, on="episodio_id", how="left")
    v3 = TR.senales_corte(c3, intentos3, tabla)
    out(f"T3/T4/T5: {len(v3):,} filas ({time.monotonic() - t0:.0f} s)")
    c6 = T1._read(conn, Q_CORTES_T6, schemas).merge(adm, on="episodio_id", how="left")
    v6 = TR.senales_corte(c6, intentos3, tabla).drop(columns="k")
    out(f"T6: {len(v6):,} filas ({time.monotonic() - t0:.0f} s)")
    if v6["episodio_id"].duplicated().any():
        raise RuntimeError("snapshot_t6 has repeated episodes")
    insc = mapa["inscripciones"].merge(tabla, on=["cod_programa", "codigo_asignatura"], how="left")
    por_grupo = insc.groupby("grupo")["n"].sum()
    return {"t1": v1, "t3": v3, "t6": v6, "t2": v2, "inscripciones_por_grupo": {g: int(n) for g, n in por_grupo.items()},
            "pares_por_grupo": {g: int(n) for g, n in tabla["grupo"].value_counts().items()}}


def _intentos_programa(conn, schemas: Dict[str, str]) -> pd.DataFrame:
    """``intento_id``, ``cod_carrera`` of every attempt with an episode (the program of the attempt)."""
    p = T1._read(conn, "SELECT intento_id, cod_carrera FROM {core}.intento_asignatura WHERE episodio_id IS NOT NULL", schemas)
    p["cod_carrera"] = p["cod_carrera"].astype(str)
    return p


def build(conn, out: Callable[[str], None] = print):
    schemas = {"core": "neural_core", "mart": "neural_mart", "meta": "neural_meta", "stg": "neural_stg"}
    for schema in schemas.values():
        if schema not in ALLOWED_SCHEMAS:
            raise RuntimeError(f"schema {schema!r} is not one of {ALLOWED_SCHEMAS}")
    t0 = time.monotonic()
    r = construir(conn, schemas, out)
    corte = ["episodio_id", "k", *TR.COLS_CORTE]
    digest = hashlib.sha256(pd.util.hash_pandas_object(
        r["t3"][["episodio_id", "k", "prof_n_eval", "bas_n_rep", "gen_prom"]].astype(str), index=False).to_numpy().tobytes()).hexdigest()
    resumen = {**cobertura(r["t1"], "t1"), **cobertura(r["t3"], "t3"), **cobertura(r["t6"].assign(k=0), "t6", por_k=False)}
    t2 = r["t2"]
    resumen["t2_filas"] = str(len(t2))
    for p in TR.NOMBRES:
        resumen[f"t2_filas_{p}"] = str(int(t2[f"tipo_{p}"].sum()))
    total = sum(r["inscripciones_por_grupo"].values()) or 1
    for g, n in sorted(r["inscripciones_por_grupo"].items()):
        resumen[f"inscripciones_{g}"] = str(n)
        resumen[f"participacion_{g}"] = f"{n / total:.4f}"
    for g, n in sorted(r["pares_por_grupo"].items()):
        resumen[f"pares_programa_curso_{g}"] = str(n)
    mart = schemas["mart"]
    tablas = {"t1": "snapshot_tipo_ramo_t1", "t3": "snapshot_tipo_ramo", "t6": "snapshot_tipo_ramo_t6", "t2": "snapshot_tipo_ramo_t2"}
    with conn.transaction():
        with conn.cursor() as cur:
            cur.execute(f"TRUNCATE {', '.join(f'{mart}.{t}' for t in tablas.values())}, {mart}.snapshot_tipo_ramo_resumen")
        T1._copy(conn, f"{mart}.{tablas['t1']}", corte, r["t1"])
        T1._copy(conn, f"{mart}.{tablas['t3']}", corte, r["t3"])
        T1._copy(conn, f"{mart}.{tablas['t6']}", ["episodio_id", *TR.COLS_CORTE], r["t6"])
        T1._copy(conn, f"{mart}.{tablas['t2']}", ["intento_id", *TR.COLS_T2], t2)
        rows = [("hash_datos", digest, "sha256 of (episode, k, prof_n_eval, bas_n_rep, gen_prom) of the T3 table")]
        rows += [(k, v, None) for k, v in resumen.items()]
        with conn.cursor() as cur:
            cur.executemany(f"INSERT INTO {mart}.snapshot_tipo_ramo_resumen (clave, valor, nota) VALUES (%s, %s, %s)", rows)
    for k, v in resumen.items():
        out(f"  {k}: {v}")
    out(f"hash: {digest}; total {time.monotonic() - t0:.0f} s (una transaccion)")
    return r


def main(argv: Optional[List[str]] = None) -> int:
    argparse.ArgumentParser(description="Build the side tables of the course-type group signals.").parse_args(argv)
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
