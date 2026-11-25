"""Static checks on migration 038 (side tables of the course-type group signals)."""
import re
from pathlib import Path

from pipelines.migrate import validate_sql
from pipelines.snapshots import features_tipo_ramo as TR

SQL = Path(__file__).resolve().parents[2] / "sql" / "core" / "038_tipo_ramo.sql"
TABLAS_CORTE = ("snapshot_tipo_ramo_t1", "snapshot_tipo_ramo", "snapshot_tipo_ramo_t6")


def _bloque(texto: str, tabla: str) -> str:
    return texto.split(f"neural_mart.{tabla} (")[1].split(");")[0]


def _columnas(bloque: str):
    return re.findall(r"^\s{4}(\w+)\s+(?:bigint|smallint|double precision)", bloque, flags=re.M)


def test_migration_038_passes_the_schema_guard_and_only_creates_tables():
    texto = SQL.read_text(encoding="utf-8")
    stmts = validate_sql(texto, SQL.name)
    assert len(stmts) == 5
    assert all(s.lower().startswith("create table if not exists neural_mart.snapshot_tipo_ramo") for s in stmts)


def test_it_is_a_new_migration_after_037_and_leaves_the_037_tables_alone():
    texto = SQL.read_text(encoding="utf-8")
    assert "snapshot_ramos_basicos" not in texto
    assert not re.search(r"\b(alter|drop|truncate|insert|update|delete)\b", texto, flags=re.I)


def test_every_signal_has_exactly_one_column_in_each_table():
    texto = SQL.read_text(encoding="utf-8")
    for tabla in TABLAS_CORTE:
        cols = _columnas(_bloque(texto, tabla))
        claves = ["episodio_id"] if tabla.endswith("_t6") else ["episodio_id", "k"]
        assert cols == [*claves, *TR.COLS_CORTE], tabla
    assert _columnas(_bloque(texto, "snapshot_tipo_ramo_t2")) == ["intento_id", *TR.COLS_T2]


def test_checks_on_counts_rates_and_indicators():
    texto = SQL.read_text(encoding="utf-8")
    b = _bloque(texto, "snapshot_tipo_ramo_t1")
    for p in ("prof", "bas", "gen", "otr"):
        assert re.search(rf"{p}_n_eval\s+double precision CHECK \({p}_n_eval >= 0\)", b)
        assert re.search(rf"{p}_n_rep\s+double precision CHECK \({p}_n_rep >= 0\)", b)
        assert re.search(rf"{p}_tasa_rep\s+double precision CHECK \({p}_tasa_rep BETWEEN 0 AND 1\)", b)
        assert re.search(rf"{p}_sin_intentos\s+double precision CHECK \({p}_sin_intentos IN \(0, 1\)\)", b)
    assert "PRIMARY KEY (episodio_id, k)" in b
    t2 = _bloque(texto, "snapshot_tipo_ramo_t2")
    for p in ("prof", "bas", "gen", "otr"):
        assert re.search(rf"tipo_{p}\s+double precision CHECK \(tipo_{p} IN \(0, 1\)\)", t2)
    assert re.search(r"tipo_tasa_rep_prev\s+double precision CHECK \(tipo_tasa_rep_prev BETWEEN 0 AND 1\)", t2)
    assert "PRIMARY KEY (intento_id)" in t2


def test_the_summary_table_and_idempotence():
    texto = SQL.read_text(encoding="utf-8")
    assert "neural_mart.snapshot_tipo_ramo_resumen" in texto
    assert texto.lower().count("create table if not exists") == 5


def test_no_person_identifier_in_the_side_tables():
    texto = SQL.read_text(encoding="utf-8").lower()
    assert "persona_key" not in texto.replace("no persona_key", "") and "rut" not in re.findall(r"\b\w+\b", texto)


def test_every_column_line_ends_with_a_comma_before_the_primary_key():
    texto = SQL.read_text(encoding="utf-8")
    for tabla in (*TABLAS_CORTE, "snapshot_tipo_ramo_t2"):
        lineas = [ln for ln in _bloque(texto, tabla).splitlines() if ln.strip()]
        assert lineas[-1].strip().startswith("PRIMARY KEY")
        assert all(ln.rstrip().endswith(",") for ln in lineas[:-1]), tabla
