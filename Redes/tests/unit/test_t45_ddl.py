"""Static checks on migration 017 (no database)."""
import re
from pathlib import Path

from pipelines.migrate import validate_sql

DDL = Path(__file__).resolve().parents[2] / "sql" / "core" / "017_snapshot_t45.sql"
TIPOS = r"(?:text|integer|bigint|numeric|boolean|real|smallint)"


def test_migration_017_passes_the_schema_guard_and_only_creates():
    statements = validate_sql(DDL.read_text(encoding="utf-8"), DDL.name)
    assert statements and all(s.upper().startswith("CREATE") for s in statements)


def test_snapshot_t45_ddl_has_no_personal_columns_and_keeps_sex_for_fairness_only():
    text = DDL.read_text(encoding="utf-8")
    cols = set(re.findall(rf"^\s+(\w+)\s+{TIPOS}\b", text, re.M))
    assert "sexo_equidad" in cols and "sexo" not in cols
    for bad in ("rut", "nombre", "correo", "email", "telefono", "nacimiento"):
        assert bad not in cols
    assert {"episodio_id", "k", "resultado", "seguimiento_max", "split"} <= cols


def test_ddl_columns_equal_the_builder_columns_and_the_outcomes_are_the_rule_ones():
    from pipelines.snapshots import features_t45 as F45
    from pipelines.snapshots import rules_t45 as R45

    text = DDL.read_text(encoding="utf-8")
    tabla = text.split("snapshot_t45_semestre")[0]
    cols = set(re.findall(rf"^\s+(\w+)\s+{TIPOS}\b", tabla, re.M))
    from tests.unit.ddl_etapa_a import columnas_020

    cols |= columnas_020("snapshot_t45")                                                  # + 020 (P47, P72, P75)
    cols |= {"eliminacion_academica"}                                                     # + 039 (D125), checked below
    from pipelines.snapshots import features_umbral as FU

    cols |= set(FU.UMBRAL_COLS)                                                           # + 040 (D126), checked below
    assert cols == set(F45.SNAPSHOT_COLS_T45)
    check = re.search(r"resultado\s+text\s+NOT NULL CHECK \(resultado IN \(([^)]*)\)", text, re.S).group(1)
    assert set(re.findall(r"'(\w+)'", check)) == set(R45.RESULTADOS)


def test_migration_039_adds_only_the_academic_label_column():
    ddl = DDL.parent / "039_t45_eliminacion_academica.sql"
    statements = validate_sql(ddl.read_text(encoding="utf-8"), ddl.name)
    assert len(statements) == 1 and statements[0].upper().startswith("ALTER TABLE NEURAL_MART.SNAPSHOT_T45 ADD COLUMN IF NOT EXISTS ELIMINACION_ACADEMICA BOOLEAN")


def test_migration_040_adds_exactly_the_rule_proximity_columns_and_nothing_else():
    from pipelines.snapshots import features_umbral as FU

    ddl = DDL.parent / "040_t45_umbral.sql"
    statements = validate_sql(ddl.read_text(encoding="utf-8"), ddl.name)
    assert len(statements) == 1 and statements[0].upper().startswith("ALTER TABLE NEURAL_MART.SNAPSHOT_T45")
    anadidas = re.findall(r"ADD COLUMN IF NOT EXISTS (\w+)", ddl.read_text(encoding="utf-8"))
    assert anadidas == FU.UMBRAL_COLS
    tipos = dict(re.findall(r"ADD COLUMN IF NOT EXISTS (\w+) ([a-z ]+?)(?: NOT NULL DEFAULT false)?[,;]", ddl.read_text(encoding="utf-8")))
    assert {c for c, t in tipos.items() if t == "boolean"} == set(FU.UMBRAL_BOOL)
    assert {c for c, t in tipos.items() if t == "integer"} == set(FU.UMBRAL_ENTERAS)
