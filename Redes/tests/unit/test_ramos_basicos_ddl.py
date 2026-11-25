"""Static checks on migration 037 (side tables of the basic-science family signals)."""
import re
from pathlib import Path

from pipelines.migrate import validate_sql
from pipelines.snapshots import features_ramos_basicos as RB

SQL = Path(__file__).resolve().parents[2] / "sql" / "core" / "037_ramos_basicos.sql"
TABLAS_CORTE = ("snapshot_ramos_basicos_t1", "snapshot_ramos_basicos", "snapshot_ramos_basicos_t6")


def _bloque(texto: str, tabla: str) -> str:
    return texto.split(f"neural_mart.{tabla} (")[1].split(");")[0]


def _columnas(bloque: str):
    return re.findall(r"^\s{4}(\w+)\s+(?:bigint|smallint|double precision)", bloque, flags=re.M)


def test_migration_037_passes_the_schema_guard_and_only_creates_tables():
    texto = SQL.read_text(encoding="utf-8")
    stmts = validate_sql(texto, SQL.name)
    assert len(stmts) == 5
    assert all(s.lower().startswith("create table if not exists neural_mart.snapshot_ramos_basicos") for s in stmts)


def test_every_signal_has_exactly_one_column_in_each_table():
    texto = SQL.read_text(encoding="utf-8")
    for tabla in TABLAS_CORTE:
        cols = _columnas(_bloque(texto, tabla))
        claves = ["episodio_id"] if tabla.endswith("_t6") else ["episodio_id", "k"]
        assert cols == [*claves, *RB.COLS_CORTE], tabla
    assert _columnas(_bloque(texto, "snapshot_ramos_basicos_t2")) == ["intento_id", *RB.COLS_T2]


def test_checks_on_counts_rates_and_indicators():
    texto = SQL.read_text(encoding="utf-8")
    b = _bloque(texto, "snapshot_ramos_basicos_t1")
    for f in ("mat", "fis", "qui"):
        assert re.search(rf"{f}_n_eval\s+double precision CHECK \({f}_n_eval >= 0\)", b)
        assert re.search(rf"{f}_tasa_rep\s+double precision CHECK \({f}_tasa_rep BETWEEN 0 AND 1\)", b)
        assert re.search(rf"{f}_sin_intentos\s+double precision CHECK \({f}_sin_intentos IN \(0, 1\)\)", b)
    assert "PRIMARY KEY (episodio_id, k)" in b


def test_no_person_identifier_in_the_side_tables():
    texto = SQL.read_text(encoding="utf-8").lower()
    assert "persona_key" not in texto.replace("no persona_key", "") and "rut" not in re.findall(r"\b\w+\b", texto)
