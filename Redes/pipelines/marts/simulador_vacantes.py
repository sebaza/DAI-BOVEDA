"""Rows of ``neural_mart.simulador_vacantes`` (migration 041) from ``artefactos/simulador_vacantes.json`` (aggregates only)."""
from __future__ import annotations

import json
from typing import Any, Dict, List, Mapping, Tuple

UCN = "Toda la UCN"
META = ("version", "pool", "tramo", "anio_ingreso_simulado", "aviso_validacion", "supuestos")
CLAVE_META = "meta"


def filas(doc: Mapping[str, Any]) -> List[Tuple[str, str, str]]:
    """``(cod_programa, facultad, contenido_json)`` rows: one per program (sorted by code) plus ``meta`` under "Toda la UCN"."""
    out: List[Tuple[str, str, str]] = [(CLAVE_META, UCN, _json({k: doc.get(k) for k in META}))]
    for p in sorted(doc.get("programas", []), key=lambda p: str(p["cod_programa"])):
        out.append((str(p["cod_programa"]), str(p["facultad"]), _json(p)))
    return out


def _json(v: Any) -> str:
    return json.dumps(v, ensure_ascii=False, allow_nan=False)


def escribir(conn, doc: Mapping[str, Any], mart_schema: str = "neural_mart") -> Dict[str, int]:
    """Replace the content of ``simulador_vacantes`` in ONE transaction (a failure leaves the previous content)."""
    from ..migrate import ALLOWED_SCHEMAS

    if mart_schema not in ALLOWED_SCHEMAS:
        raise ValueError(f"schema {mart_schema!r} is not one of {ALLOWED_SCHEMAS}")
    rows = filas(doc)
    with conn.transaction():
        with conn.cursor() as cur:
            cur.execute(f"DELETE FROM {mart_schema}.simulador_vacantes")
            cur.executemany(
                f"INSERT INTO {mart_schema}.simulador_vacantes (cod_programa, facultad, contenido) VALUES (%s, %s, %s::jsonb)", rows)
    return {"simulador_vacantes": len(rows)}
