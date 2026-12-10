"""Rows of ``neural_mart.quantum_finanzas`` (migration 043) from the revenue document (aggregates only, INSERT-only versions)."""
from __future__ import annotations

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
            cur.execute(f"SELECT 1 FROM {mart_schema}.quantum_finanzas WHERE version_datos = %s LIMIT 1", (version,))
            if cur.fetchone() is not None:
                raise ValueError(f"version_datos {version!r} already exists in {mart_schema}.quantum_finanzas")
            cur.executemany(
                f"INSERT INTO {mart_schema}.quantum_finanzas (version_datos, cod_programa, facultad, contenido) VALUES (%s, %s, %s, %s::jsonb)", rows)
    return {"quantum_finanzas": len(rows)}


def existe(conn, doc: Mapping[str, Any], mart_schema: str = "neural_mart") -> bool:
    """Whether the ``version_datos`` of ``doc`` is already in the table."""
    _comprobar_esquema(mart_schema)
    with conn.cursor() as cur:
        cur.execute(f"SELECT 1 FROM {mart_schema}.quantum_finanzas WHERE version_datos = %s LIMIT 1", (str(doc["meta"]["version_datos"]),))
        return cur.fetchone() is not None
