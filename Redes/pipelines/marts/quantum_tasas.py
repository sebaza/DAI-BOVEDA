"""Rows of ``neural_mart.quantum_tasas`` (migration 042) from ``artefactos/quantum_tasas.json`` (aggregates only, INSERT-only versions)."""
from __future__ import annotations

import hashlib
import json
from typing import Any, Dict, Iterable, List, Mapping, Tuple

import numpy as np

UCN = "Toda la UCN"
CLAVE_META = "meta"
CLAVE_BACKTEST = "backtest"
CLAVE_HISTORIA = "historia"
CLAVES_DE_PERSONA = frozenset({"persona_key", "episodio_id", "rut", "nombre_persona"})


def _por_defecto(v: Any) -> Any:
    if isinstance(v, np.integer):
        return int(v)
    if isinstance(v, np.floating):
        return float(v)
    if isinstance(v, np.ndarray):
        return v.tolist()
    raise TypeError(f"{type(v).__name__} is not JSON serializable")


def a_json(v: Any, canonico: bool = False) -> str:
    """JSON text of ``v`` (NaN refused). ``canonico`` gives the sorted, compact form the hash is computed on."""
    if canonico:
        return json.dumps(v, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(",", ":"), default=_por_defecto)
    return json.dumps(v, ensure_ascii=False, allow_nan=False, default=_por_defecto)


def huella(programas: Any) -> str:
    """sha256 of the canonical JSON of ``programas`` (key order and whitespace do not matter)."""
    return hashlib.sha256(a_json(programas, canonico=True).encode("utf-8")).hexdigest()


def claves_de_persona(valor: Any) -> List[str]:
    """Names of the person-level keys found anywhere in ``valor`` (empty when the document is aggregates only)."""
    halladas: List[str] = []
    if isinstance(valor, Mapping):
        for k, v in valor.items():
            if str(k) in CLAVES_DE_PERSONA:
                halladas.append(str(k))
            halladas += claves_de_persona(v)
    elif isinstance(valor, (list, tuple)):
        for v in valor:
            halladas += claves_de_persona(v)
    return halladas


def filas(doc: Mapping[str, Any]) -> List[Tuple[str, str, str, str]]:
    """``(version_datos, cod_programa, facultad, contenido_json)``: ``meta`` and ``backtest`` first, then the ``historia`` row when the document
    has it (D139, yearly aggregate), then one row per program (sorted by code)."""
    version = str(doc["meta"]["version_datos"])
    out = [(version, CLAVE_META, UCN, a_json(doc["meta"])), (version, CLAVE_BACKTEST, UCN, a_json(doc["backtest"]))]
    if doc.get("historia") is not None:
        out.append((version, CLAVE_HISTORIA, UCN, a_json(doc["historia"])))
    for p in sorted(doc.get("programas", []), key=lambda p: str(p["cod_programa"])):
        out.append((version, str(p["cod_programa"]), str(p["facultad"]), a_json(p)))
    return out


def escribir(conn, doc: Mapping[str, Any], mart_schema: str = "neural_mart") -> Dict[str, int]:
    """INSERT the rows of one version in ONE transaction. Never deletes or updates: an existing ``version_datos`` is refused (ValueError)."""
    from ..migrate import ALLOWED_SCHEMAS

    if mart_schema not in ALLOWED_SCHEMAS:
        raise ValueError(f"schema {mart_schema!r} is not one of {ALLOWED_SCHEMAS}")
    prohibidas = sorted(set(claves_de_persona(doc)))
    if prohibidas:
        raise ValueError(f"the document holds person-level keys: {', '.join(prohibidas)}")
    rows = filas(doc)
    version = rows[0][0]
    with conn.transaction():
        with conn.cursor() as cur:
            cur.execute(f"SELECT 1 FROM {mart_schema}.quantum_tasas WHERE version_datos = %s LIMIT 1", (version,))
            if cur.fetchone() is not None:
                raise ValueError(f"version_datos {version!r} already exists in {mart_schema}.quantum_tasas")
            cur.executemany(
                f"INSERT INTO {mart_schema}.quantum_tasas (version_datos, cod_programa, facultad, contenido) VALUES (%s, %s, %s, %s::jsonb)", rows)
    return {"quantum_tasas": len(rows)}


def existe(conn, doc: Mapping[str, Any], mart_schema: str = "neural_mart") -> bool:
    """Whether the ``version_datos`` of ``doc`` is already in the table (the exporter skips it instead of failing)."""
    from ..migrate import ALLOWED_SCHEMAS

    if mart_schema not in ALLOWED_SCHEMAS:
        raise ValueError(f"schema {mart_schema!r} is not one of {ALLOWED_SCHEMAS}")
    with conn.cursor() as cur:
        cur.execute(f"SELECT 1 FROM {mart_schema}.quantum_tasas WHERE version_datos = %s LIMIT 1", (str(doc["meta"]["version_datos"]),))
        return cur.fetchone() is not None


def reemplazar_historia(conn, version_datos: str, historia: Mapping[str, Any], mart_schema: str = "neural_mart") -> Dict[str, int]:
    """Adds or replaces ONLY the ``historia`` row (D139) of an EXISTING ``version_datos``, in one transaction, without touching its rates (the
    table is INSERT-only for rates and programs; this row is an aggregate that can be recomputed). Idempotent: running it twice leaves one row.
    ``ValueError`` for a version that is not in the table, a schema outside the allow-list or a document with person-level keys."""
    from ..migrate import ALLOWED_SCHEMAS

    if mart_schema not in ALLOWED_SCHEMAS:
        raise ValueError(f"schema {mart_schema!r} is not one of {ALLOWED_SCHEMAS}")
    prohibidas = sorted(set(claves_de_persona(historia)))
    if prohibidas:
        raise ValueError(f"the history holds person-level keys: {', '.join(prohibidas)}")
    fila = (str(version_datos), CLAVE_HISTORIA, UCN, a_json(historia))
    with conn.transaction():
        with conn.cursor() as cur:
            cur.execute(f"SELECT 1 FROM {mart_schema}.quantum_tasas WHERE version_datos = %s LIMIT 1", (str(version_datos),))
            if cur.fetchone() is None:
                raise ValueError(f"version_datos {version_datos!r} does not exist in {mart_schema}.quantum_tasas")
            cur.executemany(
                f"INSERT INTO {mart_schema}.quantum_tasas (version_datos, cod_programa, facultad, contenido) VALUES (%s, %s, %s, %s::jsonb) "
                "ON CONFLICT (version_datos, cod_programa) DO UPDATE SET contenido = EXCLUDED.contenido, facultad = EXCLUDED.facultad", [fila])
    return {"quantum_tasas_historia": 1}


def reemplazar_oficial_ucn(conn, version_datos: str, oficial_ucn: List[Mapping[str, Any]], mart_schema: str = "neural_mart") -> Dict[str, int]:
    """Adds or replaces ONLY the ``oficial_ucn`` key (D149: official UCN-wide enrollment by year) inside the ``meta`` row of an EXISTING
    ``version_datos``, in one transaction: the rest of the row, the rates and the programs are not touched (``contenido || {...}`` replaces just that
    top-level key). Idempotent. ``ValueError`` for a version without ``meta`` row, a schema outside the allow-list, an empty or malformed list or
    person-level keys."""
    from ..migrate import ALLOWED_SCHEMAS

    if mart_schema not in ALLOWED_SCHEMAS:
        raise ValueError(f"schema {mart_schema!r} is not one of {ALLOWED_SCHEMAS}")
    prohibidas = sorted(set(claves_de_persona(oficial_ucn)))
    if prohibidas:
        raise ValueError(f"the official figures hold person-level keys: {', '.join(prohibidas)}")
    if not oficial_ucn or any(set(f) != {"anio", "matricula_oficial"} for f in oficial_ucn):
        raise ValueError("oficial_ucn must be a non-empty list of {anio, matricula_oficial}")
    with conn.transaction():
        with conn.cursor() as cur:
            cur.execute(f"SELECT 1 FROM {mart_schema}.quantum_tasas WHERE version_datos = %s AND cod_programa = %s LIMIT 1",
                        (str(version_datos), CLAVE_META))
            if cur.fetchone() is None:
                raise ValueError(f"version_datos {version_datos!r} does not exist in {mart_schema}.quantum_tasas")
            cur.execute(f"UPDATE {mart_schema}.quantum_tasas SET contenido = contenido || %s::jsonb WHERE version_datos = %s AND cod_programa = %s",
                        (a_json({"oficial_ucn": list(oficial_ucn)}), str(version_datos), CLAVE_META))
    return {"quantum_tasas_oficial_ucn": len(oficial_ucn)}
