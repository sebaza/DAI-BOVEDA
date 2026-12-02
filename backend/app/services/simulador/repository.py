"""Read-only SQL of the DAI Simulador API (aggregate mart ``simulador_vacantes``, migration 041 of Redes). Parameterized only.

The table name is unqualified on purpose: the connection URL sets ``search_path`` (``neural_mart`` first), which also lets the tests point the same code
at a throwaway schema.
"""
from __future__ import annotations

from sqlalchemy import text
from sqlalchemy.engine import Connection

META = "meta"


def simulador_vacantes(conn: Connection) -> dict | None:
    """``{"meta": {...}, "programas": [...]}`` as stored, programs sorted by code; ``None`` when the mart holds no ``meta`` row (not exported yet)."""
    filas = conn.execute(text("SELECT cod_programa, contenido FROM simulador_vacantes ORDER BY cod_programa")).mappings().all()
    meta = next((f["contenido"] for f in filas if f["cod_programa"] == META), None)
    if not isinstance(meta, dict):
        return None
    return {"meta": meta, "programas": [f["contenido"] for f in filas if f["cod_programa"] != META and isinstance(f["contenido"], dict)]}
