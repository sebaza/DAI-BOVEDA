"""Rows of ``neural_mart.quantum_costos`` (migration 044) from the cost document (aggregates only, INSERT-only versions)."""
from __future__ import annotations

import math
from typing import Any, Dict, List, Mapping, Tuple

from .quantum_tasas import UCN, a_json, claves_de_persona

CLAVE_META = "meta"


def filas(doc: Mapping[str, Any]) -> List[Tuple[str, str, str, str]]:
    """``(version_datos, cod_programa, facultad, contenido_json)``: ``meta`` first, then one row per program (sorted by code)."""
    version = str(doc["meta"]["version_datos"])
    out = [(version, CLAVE_META, UCN, a_json(doc["meta"]))]
    for p in sorted(doc.get("programas", []), key=lambda p: str(p["cod_programa"])):
        out.append((version, str(p["cod_programa"]), str(p["facultad"]), a_json(p)))
    return out


def _comprobar_esquema(mart_schema: str) -> None:
    from ..migrate import ALLOWED_SCHEMAS

    if mart_schema not in ALLOWED_SCHEMAS:
        raise ValueError(f"schema {mart_schema!r} is not one of {ALLOWED_SCHEMAS}")


def escribir(conn, doc: Mapping[str, Any], mart_schema: str = "neural_mart") -> Dict[str, int]:
    """INSERT the rows of one version in ONE transaction. Never deletes or updates: an existing ``version_datos`` is refused (ValueError)."""
    _comprobar_esquema(mart_schema)
    prohibidas = sorted(set(claves_de_persona(doc)))
    if prohibidas:
        raise ValueError(f"the document holds person-level keys: {', '.join(prohibidas)}")
    rows = filas(doc)
    version = rows[0][0]
    with conn.transaction():
        with conn.cursor() as cur:
            cur.execute(f"SELECT 1 FROM {mart_schema}.quantum_costos WHERE version_datos = %s LIMIT 1", (version,))
            if cur.fetchone() is not None:
                raise ValueError(f"version_datos {version!r} already exists in {mart_schema}.quantum_costos")
            cur.executemany(
                f"INSERT INTO {mart_schema}.quantum_costos (version_datos, cod_programa, facultad, contenido) VALUES (%s, %s, %s, %s::jsonb)", rows)
    return {"quantum_costos": len(rows)}


def existe(conn, doc: Mapping[str, Any], mart_schema: str = "neural_mart") -> bool:
    """Whether the ``version_datos`` of ``doc`` is already in the table."""
    _comprobar_esquema(mart_schema)
    with conn.cursor() as cur:
        cur.execute(f"SELECT 1 FROM {mart_schema}.quantum_costos WHERE version_datos = %s LIMIT 1", (str(doc["meta"]["version_datos"]),))
        return cur.fetchone() is not None


CAMPOS_INSTITUCIONAL = {"anio", "aranceles_pregrado", "aranceles_postgrado", "afd", "fbd", "otros_ingresos", "ingresos", "costos", "honorarios"}


def sql_ultima_version(mart_schema: str = "neural_mart") -> str:
    """The one read-only SELECT of the latest version (by its ``meta`` row), ordered like the backend does."""
    _comprobar_esquema(mart_schema)
    return f"SELECT version_datos FROM {mart_schema}.quantum_costos WHERE cod_programa = 'meta' ORDER BY creado DESC, version_datos DESC LIMIT 1"


def ultima_version(conn, mart_schema: str = "neural_mart") -> str:
    """``version_datos`` of the latest ``meta`` row; ``ValueError`` when the table holds none."""
    with conn.cursor() as cur:
        cur.execute(sql_ultima_version(mart_schema))
        fila = cur.fetchone()
    if not fila:
        raise ValueError(f"{mart_schema}.quantum_costos has no version")
    return str(fila[0] if not isinstance(fila, Mapping) else fila["version_datos"])


def reemplazar_institucional(conn, version_datos: str, institucional: List[Mapping[str, Any]], mart_schema: str = "neural_mart") -> Dict[str, int]:
    """Adds or replaces ONLY the ``institucional`` key (D151: totals of the whole university by year) inside the ``meta`` row of an EXISTING
    ``version_datos``, in one transaction: the rest of the row and the programs are not touched (``contenido || {...}`` replaces just that top-level
    key). Idempotent. ``ValueError`` for a version without ``meta`` row, a schema outside the allow-list, an empty or malformed list (every row
    needs exactly the nine fields, finite numbers) or person-level keys."""
    _comprobar_esquema(mart_schema)
    prohibidas = sorted(set(claves_de_persona(list(institucional))))
    if prohibidas:
        raise ValueError(f"the institutional totals hold person-level keys: {', '.join(prohibidas)}")
    valido = bool(institucional) and all(
        set(f) == CAMPOS_INSTITUCIONAL and all(isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) for v in f.values())
        for f in institucional)
    if not valido:
        raise ValueError(f"institucional must be a non-empty list of rows with exactly {sorted(CAMPOS_INSTITUCIONAL)} (finite numbers)")
    with conn.transaction():
        with conn.cursor() as cur:
            cur.execute(f"SELECT 1 FROM {mart_schema}.quantum_costos WHERE version_datos = %s AND cod_programa = %s LIMIT 1", (str(version_datos), CLAVE_META))
            if cur.fetchone() is None:
                raise ValueError(f"version_datos {version_datos!r} does not exist in {mart_schema}.quantum_costos")
            cur.execute(f"UPDATE {mart_schema}.quantum_costos SET contenido = contenido || %s::jsonb WHERE version_datos = %s AND cod_programa = %s",
                        (a_json({"institucional": {"anios": [dict(f) for f in institucional]}}), str(version_datos), CLAVE_META))
    return {"quantum_costos_institucional": len(institucional)}
