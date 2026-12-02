"""Mart ``neural_mart.quantum_tasas`` (migration 042): rows, INSERT-only write, no person keys, stable hash."""
import contextlib
import json
from pathlib import Path

import pytest

from pipelines.marts import quantum_tasas as MQ
from pipelines.migrate import validate_sql

SQL = Path(__file__).resolve().parents[2] / "sql" / "core" / "042_quantum_tasas.sql"


def documento(version="q202612021200", programas=None):
    programas = programas if programas is not None else [
        {"cod_programa": "8616", "nombre": "ICI · Antofagasta", "facultad": "Ingeniería", "tasas": {"j_max": 2}},
        {"cod_programa": "8101", "nombre": "Derecho", "facultad": "Derecho", "tasas": {"j_max": 1}}]
    return {"meta": {"version_datos": version, "corte": "202610", "huella": MQ.huella(programas), "supuestos": ["Un supuesto."]},
            "programas": programas, "backtest": {"origenes": [{"origen": "202010", "programas": {}}]}}


class FakeConn:
    def __init__(self, existentes=()):
        self.sql, self.rows, self.params, self.existentes = [], [], [], set(existentes)
        self.en_transaccion = 0

    @contextlib.contextmanager
    def transaction(self):
        self.en_transaccion += 1
        yield

    def cursor(self):
        conn = self

        class Cur:
            ultimo = None

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def execute(self, sql, params=None):
                conn.sql.append(sql)
                conn.params.append(params)
                self.ultimo = params

            def fetchone(self):
                return (1,) if self.ultimo and self.ultimo[0] in conn.existentes else None

            def executemany(self, sql, rows):
                conn.sql.append(sql)
                conn.rows.extend(rows)

        return Cur()


def test_migration_042_passes_the_guard_and_holds_no_person_column():
    texto = SQL.read_text(encoding="utf-8")
    validate_sql(texto, "042_quantum_tasas.sql")
    assert "neural_mart.quantum_tasas" in texto and "IF NOT EXISTS" in texto and "PRIMARY KEY (version_datos, cod_programa)" in texto
    low = texto.lower()
    assert "persona_key" not in low and "episodio_id" not in low and "delete" not in low and "drop" not in low


def test_rows_include_meta_and_backtest_keys():
    filas = MQ.filas(documento())
    assert [f[1] for f in filas] == ["meta", "backtest", "8101", "8616"]
    assert {f[0] for f in filas} == {"q202612021200"}
    assert json.loads(filas[0][3])["corte"] == "202610"
    assert json.loads(filas[1][3])["origenes"][0]["origen"] == "202010"
    assert filas[2][2] == "Derecho" and json.loads(filas[3][3])["cod_programa"] == "8616"


def test_write_inserts_everything_in_one_transaction():
    c = FakeConn()
    assert MQ.escribir(c, documento()) == {"quantum_tasas": 4}
    assert c.en_transaccion == 1 and len(c.rows) == 4
    assert c.sql[-1].lstrip().startswith("INSERT INTO neural_mart.quantum_tasas")


def test_write_never_deletes_previous_versions():
    c = FakeConn(existentes=["q202612011200"])
    MQ.escribir(c, documento("q202612021200"))
    assert not any(w in s.upper() for s in c.sql for w in ("DELETE", "UPDATE", "TRUNCATE", "DROP"))
    assert {r[0] for r in c.rows} == {"q202612021200"}


def test_write_refuses_existing_version():
    c = FakeConn(existentes=["q202612021200"])
    with pytest.raises(ValueError, match="q202612021200"):
        MQ.escribir(c, documento("q202612021200"))
    assert c.rows == []


def test_write_rejects_schema_outside_allowlist():
    c = FakeConn()
    with pytest.raises(ValueError):
        MQ.escribir(c, documento(), mart_schema="public")
    assert c.sql == [] and c.en_transaccion == 0


def test_document_has_no_person_level_keys():
    assert MQ.claves_de_persona(documento()) == []
    sucio = documento(programas=[{"cod_programa": "1", "facultad": "F", "nombre": "N", "serie": [{"persona_key": "x"}],
                                  "extra": {"anidado": [{"episodio_id": 3}]}, "rut": 1}])
    assert sorted(MQ.claves_de_persona(sucio)) == ["episodio_id", "persona_key", "rut"]
    with pytest.raises(ValueError, match="persona_key"):
        MQ.escribir(FakeConn(), sucio)


def test_hash_is_stable_for_same_content():
    a = [{"cod_programa": "1", "x": 1.5, "y": [1, 2]}, {"cod_programa": "2", "z": {"b": 1, "a": 2}}]
    b = [{"y": [1, 2], "cod_programa": "1", "x": 1.5}, {"z": {"a": 2, "b": 1}, "cod_programa": "2"}]
    assert MQ.huella(a) == MQ.huella(b) and len(MQ.huella(a)) == 64
    assert MQ.huella(a) != MQ.huella(a[:1])


def test_numpy_values_serialize():
    import numpy as np

    d = documento(programas=[{"cod_programa": "1", "facultad": "F", "n": np.int64(3), "p": np.float64(0.5), "a": np.array([1, 2])}])
    assert json.loads(MQ.filas(d)[2][3]) == {"cod_programa": "1", "facultad": "F", "n": 3, "p": 0.5, "a": [1, 2]}


def test_existe_reports_a_written_version():
    c = FakeConn(existentes=["q202612021200"])
    assert MQ.existe(c, documento("q202612021200")) is True
    assert MQ.existe(c, documento("q202612031200")) is False


def test_version_datos_is_q_plus_utc_minute():
    from datetime import datetime, timezone

    from evaluation.quantum_documento import version_datos

    assert version_datos(datetime(2026, 12, 2, 9, 5, tzinfo=timezone.utc)) == "q202612020905"


def test_official_enrollment_only_for_programs_with_their_own_figure():
    from evaluation.quantum_documento import oficial_de, oficial_ucn

    sies = {"indicadores": {"matricula_pregrado": {
        "Toda la UCN": {"2016": {"denominador": 10407, "nivel": "ucn"}},
        "8453": {"2015": {"denominador": 17, "nivel": "programa"}, "2017": {"denominador": 23, "nivel": "programa"},
                 "2016": {"denominador": 19, "nivel": "programa"}},
        "Ingeniería": {"2016": {"denominador": 500, "nivel": "facultad"}}}}}
    assert oficial_de(sies, "8453") == [{"anio": 2016, "matricula_oficial": 19}, {"anio": 2017, "matricula_oficial": 23}]
    assert oficial_de(sies, "Ingeniería") == [] and oficial_de(sies, "9999") == [] and oficial_de(None, "8453") == []
    assert oficial_ucn(sies) == {2016: 10407}
