"""Mart of the vacancy simulator: migration 041 and the rows of ``neural_mart.simulador_vacantes`` (aggregates only)."""
import json
from pathlib import Path

import pytest

from pipelines.marts import simulador_vacantes as MS
from pipelines.migrate import validate_sql

SQL = Path(__file__).resolve().parents[2] / "sql" / "core" / "041_simulador_vacantes.sql"


def documento():
    return {"version": 1, "pool": "2026", "tramo": 5, "anio_ingreso_simulado": 2027, "aviso_validacion": False,
            "supuestos": ["Se supone que los postulantes de 2027 se parecerán a los de 2026."],
            "programas": [{"cod_programa": "8616", "nombre": "ICI", "facultad": "Ingeniería", "tramos": []},
                          {"cod_programa": "8101", "nombre": "Derecho", "facultad": "Derecho", "tramos": []}]}


def test_migration_041_passes_the_schema_guard_and_holds_no_person_column():
    texto = SQL.read_text(encoding="utf-8")
    validate_sql(texto, "041_simulador_vacantes.sql")
    assert "neural_mart.simulador_vacantes" in texto and "IF NOT EXISTS" in texto
    low = texto.lower()
    assert "persona_key" not in low and "episodio_id" not in low and "rut" not in low.split()


def test_rows_are_one_per_program_plus_the_meta_row():
    filas = MS.filas(documento())
    assert [f[0] for f in filas] == ["meta", "8101", "8616"]
    meta = json.loads(filas[0][2])
    assert meta["aviso_validacion"] is False and meta["supuestos"][0].startswith("Se supone") and "programas" not in meta
    assert filas[1][1] == "Derecho" and json.loads(filas[1][2])["cod_programa"] == "8101"


class FakeConn:
    def __init__(self):
        self.sql = []
        self.rows = []

    def transaction(self):
        import contextlib

        return contextlib.nullcontext()

    def cursor(self):
        conn = self

        class Cur:
            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def execute(self, sql, *a):
                conn.sql.append(sql)

            def executemany(self, sql, rows):
                conn.sql.append(sql)
                conn.rows.extend(rows)

        return Cur()


def test_write_replaces_the_table_in_one_transaction_and_refuses_other_schemas():
    c = FakeConn()
    assert MS.escribir(c, documento()) == {"simulador_vacantes": 3}
    assert c.sql[0].startswith("DELETE FROM neural_mart.simulador_vacantes") and len(c.rows) == 3
    with pytest.raises(ValueError):
        MS.escribir(FakeConn(), documento(), mart_schema="public")
