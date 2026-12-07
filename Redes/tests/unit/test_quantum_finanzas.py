"""Quantum revenue layer, Redes side: the program x year aggregate of ``banner.reportes_deudas`` and its mart rows."""
import re
from datetime import datetime, timezone

import pytest

from evaluation import quantum_finanzas as QF
from pipelines.extract.sources import is_forbidden_column

AHORA = datetime(2026, 12, 7, 9, 5, tzinfo=timezone.utc)
INGRESO = ("gratuidad", "cae", "fscu", "becas_externas", "otros_beneficios", "saldo")
NO_PERCIBIDO = ("gratuidad_ucn", "rebaja_gratuidad", "becas_internas", "posicionamiento", "decil")


def fila(cod, anio, con, n, *, n_cae=0, n_fscu=0, **montos):
    """One SQL row: ``montos`` are per-student amounts (the row holds their sums); ``arancel`` is the sum of every payer."""
    sumas = {k: float(montos.get(k, 0)) * n for k in INGRESO + NO_PERCIBIDO}
    return {"codcarrera": cod, "year": str(anio), "con_gratuidad": con, "n": n, **sumas,
            "arancel": sum(sumas.values()), "n_cae": n_cae, "n_fscu": n_fscu}


def doc(filas, fac=None, quantum=None):
    fac = fac if fac is not None else {"A": "F1", "B": "F1", "C": "F2"}
    return QF.armar_documento(filas, fac, quantum if quantum is not None else sorted(fac), AHORA)


def prog(d, cod):
    return next(p for p in d["programas"] if p["cod_programa"] == cod)


def anio(d, cod, a=2024):
    return next(x for x in prog(d, cod)["anios"] if x["anio"] == a)


def test_sql_never_selects_identity_columns():
    sql = QF.sql_agregado()
    antes_from = sql.lower().split("from", 1)[0]
    for ident in re.findall(r"[a-z_]+", sql.lower()):
        assert not is_forbidden_column(ident), ident
    for prohibida in ("rut", "nombres", "primer_apellido", "segundo_apellido"):
        assert prohibida not in antes_from


def test_sql_suppresses_small_cells():
    sql = QF.sql_agregado().lower()
    assert "having count(*) >= 5" in sql
    assert "group by" in sql and "codcarrera" in sql and "con_gratuidad" in sql
    assert "total_beneficios" in sql and "total_deuda_aranceles" in sql


def test_means_are_sums_over_n():
    d = doc([fila("A", 2024, True, 10, gratuidad=800, gratuidad_ucn=200, saldo=0, cae=0)])
    con = anio(d, "A")["con_gratuidad"]
    assert con["gratuidad"] == pytest.approx(800) and con["gratuidad_ucn"] == pytest.approx(200)
    assert anio(d, "A")["arancel_con"] == pytest.approx(1000)
    assert anio(d, "A")["fuente_con"] == "programa" and anio(d, "A")["n"] == 10


def test_identity_holds_per_group():
    filas = [fila("A", 2024, True, 10, gratuidad=800, gratuidad_ucn=200),
             fila("A", 2024, False, 7, cae=300, fscu=100, saldo=500, becas_internas=50, otros_beneficios=20),
             fila("B", 2024, False, 6, saldo=900, decil=30)]
    d = doc(filas)
    for p in d["programas"]:
        for a in p["anios"]:
            assert a["arancel_con"] == pytest.approx(sum(a["con_gratuidad"].values()), abs=1)
            assert a["arancel_sin"] == pytest.approx(sum(a["sin_gratuidad"].values()), abs=1)


def test_missing_group_falls_back_to_faculty_then_ucn():
    filas = [fila("A", 2024, True, 10, gratuidad=800, gratuidad_ucn=200),
             fila("B", 2024, False, 10, saldo=600, cae=400),
             fila("C", 2024, True, 5, gratuidad=700, gratuidad_ucn=100)]
    d = doc(filas)
    a = anio(d, "A")
    assert a["fuente_con"] == "programa" and a["fuente_sin"] == "facultad"      # F1 has a "sin" cell (B)
    c = anio(d, "C")
    assert c["fuente_con"] == "programa" and c["fuente_sin"] == "ucn"           # F2 has none: the UCN mean
    assert c["sin_gratuidad"]["saldo"] == pytest.approx(600)


def test_faculty_fallback_is_n_weighted():
    filas = [fila("B", 2024, False, 10, saldo=600, cae=400),
             fila("C", 2024, False, 30, saldo=1000),
             fila("A", 2024, True, 10, gratuidad=800, gratuidad_ucn=200)]
    d = doc(filas, fac={"A": "F1", "B": "F1", "C": "F1"})
    sin = anio(d, "A")["sin_gratuidad"]
    assert anio(d, "A")["fuente_sin"] == "facultad"
    assert sin["saldo"] == pytest.approx((600 * 10 + 1000 * 30) / 40)
    assert sin["cae"] == pytest.approx(400 * 10 / 40)


def test_ucn_fallback_when_faculty_has_no_cells():
    filas = [fila("A", 2024, False, 10, saldo=600), fila("A", 2024, True, 10, gratuidad=800, gratuidad_ucn=200)]
    d = doc(filas, fac={"A": "F1", "C": "F2"})
    c = anio(d, "C")
    assert c["fuente_con"] == "ucn" and c["fuente_sin"] == "ucn"
    assert c["sin_gratuidad"]["saldo"] == pytest.approx(600) and c["con_gratuidad"]["gratuidad"] == pytest.approx(800)


def test_program_without_rows_is_included_with_fallback():
    filas = [fila("A", 2024, True, 10, gratuidad=800, gratuidad_ucn=200),
             fila("A", 2024, False, 30, saldo=900),
             fila("B", 2024, True, 20, gratuidad=800, gratuidad_ucn=200)]
    d = doc(filas, fac={"A": "F1", "B": "F1", "NUEVA": "F1"}, quantum=["A", "B", "NUEVA"])
    nueva = anio(d, "NUEVA")
    assert nueva["n"] == 0
    assert nueva["prop_gratuidad"] == pytest.approx(30 / 60)
    assert nueva["fuente_con"] == "facultad" and nueva["fuente_sin"] == "facultad"
    assert prog(d, "NUEVA")["facultad"] == "F1"


def test_program_share_uses_its_own_counts_and_credits():
    filas = [fila("A", 2024, True, 10, gratuidad=800, gratuidad_ucn=200, n_cae=0),
             fila("A", 2024, False, 30, saldo=900, cae=100, n_cae=20, n_fscu=10)]
    a = anio(doc(filas), "A")
    assert a["prop_gratuidad"] == pytest.approx(0.25)
    assert a["prop_cae"] == pytest.approx(20 / 40) and a["prop_fscu"] == pytest.approx(10 / 40)
    assert a["n_con"] == 10 and a["n_sin"] == 30


def test_meta_lists_payers_in_fixed_order():
    d = doc([fila("A", 2024, True, 10, gratuidad=800, gratuidad_ucn=200)])
    assert d["meta"]["pagadores_ingreso"] == list(INGRESO)
    assert d["meta"]["pagadores_no_percibido"] == list(NO_PERCIBIDO)
    assert list(anio(d, "A")["con_gratuidad"]) == list(INGRESO + NO_PERCIBIDO)
    assert d["meta"]["anio_base"] == 2024
    assert d["meta"]["version_datos"] == "q202612070905"
    assert len(d["meta"]["supuestos"]) == 2 and "P-A" in d["meta"]["supuestos"][0] and "P-B" in d["meta"]["supuestos"][1]


def test_meta_totals_are_source_sums_per_year():
    filas = [fila("A", 2023, True, 10, gratuidad=800, gratuidad_ucn=200), fila("A", 2024, True, 10, gratuidad=800, gratuidad_ucn=200),
             fila("ZZ", 2024, False, 5, saldo=100)]
    t = doc(filas)["meta"]["totales"]
    assert set(t) == {"2023", "2024"}
    assert t["2024"]["n"] == 15 and t["2024"]["gratuidad"] == pytest.approx(8000) and t["2024"]["saldo"] == pytest.approx(500)
    assert t["2024"]["arancel"] == pytest.approx(10000 + 500)


def test_conciliar_reconstructs_program_cells_and_flags_the_gap():
    filas = [fila("A", 2024, True, 10, gratuidad=800, gratuidad_ucn=200), fila("ZZ", 2024, False, 5, saldo=100)]
    r = QF.conciliar(doc(filas, fac={"A": "F1"}))
    assert r[2024]["reconstruido"]["gratuidad"] == pytest.approx(8000)
    assert r[2024]["reconstruido"]["n"] == 10 and r[2024]["fuente"]["n"] == 15
    assert r[2024]["reconstruido"]["arancel"] == pytest.approx(10000) and r[2024]["fuente"]["arancel"] == pytest.approx(10500)


def test_document_has_no_person_level_keys():
    from pipelines.marts.quantum_tasas import claves_de_persona

    assert claves_de_persona(doc([fila("A", 2024, True, 10, gratuidad=800, gratuidad_ucn=200)])) == []


# ------------------------------------------------------------------------------------------------------ mart (task 2)
import contextlib
import json
from pathlib import Path

from pipelines.marts import quantum_finanzas as MF
from pipelines.migrate import validate_sql

SQL_043 = Path(__file__).resolve().parents[2] / "sql" / "core" / "043_quantum_finanzas.sql"


class FakeConn:
    def __init__(self, existentes=()):
        self.sql, self.rows, self.existentes, self.en_transaccion = [], [], set(existentes), 0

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
                self.ultimo = params

            def fetchone(self):
                return (1,) if self.ultimo and self.ultimo[0] in conn.existentes else None

            def executemany(self, sql, rows):
                conn.sql.append(sql)
                conn.rows.extend(rows)

        return Cur()


def doc_mart():
    return doc([fila("B", 2024, True, 10, gratuidad=800, gratuidad_ucn=200), fila("A", 2024, False, 8, saldo=900, cae=100, n_cae=8)])


def test_ddl_043_passes_validate_sql():
    texto = SQL_043.read_text(encoding="utf-8")
    validate_sql(texto, "043_quantum_finanzas.sql")
    assert "neural_mart.quantum_finanzas" in texto and "IF NOT EXISTS" in texto and "PRIMARY KEY (version_datos, cod_programa)" in texto
    assert "contenido     jsonb       NOT NULL" in texto
    low = texto.lower()
    assert "persona_key" not in low and not re.search(r"rut", low) and "delete" not in low and "drop" not in low


def test_filas_meta_first_then_sorted_programs():
    filas = MF.filas(doc_mart())
    assert [f[1] for f in filas] == ["meta", "A", "B", "C"]
    assert {f[0] for f in filas} == {"q202612070905"}
    assert json.loads(filas[0][3])["anio_base"] == 2024 and filas[0][2] == "Toda la UCN"
    assert filas[1][2] == "F1" and json.loads(filas[3][3])["cod_programa"] == "C"


def test_escribir_inserts_in_one_transaction():
    c = FakeConn()
    assert MF.escribir(c, doc_mart()) == {"quantum_finanzas": 4}
    assert c.en_transaccion == 1 and len(c.rows) == 4
    assert c.sql[-1].lstrip().startswith("INSERT INTO neural_mart.quantum_finanzas")
    assert not any(w in s.upper() for s in c.sql for w in ("DELETE", "UPDATE", "TRUNCATE", "DROP"))


def test_escribir_refuses_existing_version():
    c = FakeConn(existentes=["q202612070905"])
    with pytest.raises(ValueError, match="q202612070905"):
        MF.escribir(c, doc_mart())
    assert c.rows == []


def test_escribir_refuses_person_keys():
    sucio = doc_mart()
    sucio["programas"][0]["anios"][0]["detalle"] = [{"persona_key": "x"}]
    with pytest.raises(ValueError, match="persona_key"):
        MF.escribir(FakeConn(), sucio)


def test_escribir_rejects_schema_outside_allowlist():
    c = FakeConn()
    with pytest.raises(ValueError):
        MF.escribir(c, doc_mart(), mart_schema="public")
    assert c.sql == [] and c.en_transaccion == 0


def test_existe_reports_a_written_version():
    c = FakeConn(existentes=["q202612070905"])
    assert MF.existe(c, doc_mart()) is True
    assert MF.existe(FakeConn(), doc_mart()) is False
