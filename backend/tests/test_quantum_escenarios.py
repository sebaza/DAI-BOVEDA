"""Quantum Core: saved scenarios and execution audit (in-memory adapter; opt-in Postgres test)."""
from __future__ import annotations

import os
import re
import uuid
from pathlib import Path

import pytest

from app.services.simulador.quantum import escenarios as esc, identidad
from app.services.simulador.quantum.escenarios import (
    AuditoriaFallida,
    EscenariosEnMemoria,
    NoAutorizado,
    NoEncontrado,
    huella,
)
from app.services.simulador.quantum.motor import VERSION_MOTOR
from app.services.simulador.quantum.palancas import Alcance, Escenario

AUTOR = "Autor@UCN.cl"
OTRO = "otro@ucn.cl"
ADMIN = "admin@ucn.cl"
SQL = Path(__file__).resolve().parents[1] / "sql" / "010_simulador_escenarios.sql"


def escenario(nombre="Base", semilla=7, **kw) -> Escenario:
    return Escenario(nombre=nombre, alcance_vista=Alcance(tipo="ucn"), horizonte_anios=5,
                     semilla=semilla, **kw)


@pytest.fixture()
def repo():
    return EscenariosEnMemoria()


def test_only_author_or_admin_edits_and_archives(repo):
    g = repo.crear(escenario(), AUTOR, "v1", VERSION_MOTOR)
    with pytest.raises(NoAutorizado):
        repo.actualizar(g.id, escenario("Otro"), OTRO, False)
    with pytest.raises(NoAutorizado):
        repo.archivar(g.id, OTRO, False)
    # author (case-insensitive e-mail) and admin may
    assert repo.actualizar(g.id, escenario("Nuevo"), AUTOR.lower(), False).nombre == "Nuevo"
    assert repo.actualizar(g.id, escenario("Admin"), ADMIN, True).escenario.nombre == "Admin"
    repo.archivar(g.id, OTRO.upper(), True)
    assert repo.obtener(g.id, AUTOR, False).archivado is True
    with pytest.raises(NoEncontrado):
        repo.actualizar(uuid.uuid4(), escenario(), AUTOR, False)
    with pytest.raises(NoEncontrado):
        repo.archivar(uuid.uuid4(), AUTOR, False)


def test_archived_hidden_from_other_users(repo):
    g = repo.crear(escenario(), AUTOR, "v1", VERSION_MOTOR)
    visible = repo.crear(escenario("Visible"), AUTOR, "v1", VERSION_MOTOR)
    repo.archivar(g.id, AUTOR, False)
    assert {x.id for x in repo.listar(OTRO, False)} == {visible.id}
    assert repo.obtener(g.id, OTRO, False) is None
    assert {x.id for x in repo.listar(AUTOR, False)} == {g.id, visible.id}
    assert {x.id for x in repo.listar(ADMIN, True)} == {g.id, visible.id}
    assert repo.obtener(g.id, ADMIN, True) is not None
    with pytest.raises(NoEncontrado):  # an invisible scenario does not exist for the caller
        repo.actualizar(g.id, escenario(), OTRO, False)
    with pytest.raises(NoEncontrado):
        repo.archivar(g.id, OTRO, False)
    # non-archived scenarios are visible to everyone
    assert repo.obtener(visible.id, OTRO, False).autor_correo == AUTOR.lower()


def test_duplicate_keeps_origin_and_new_author(repo):
    origen = repo.crear(escenario("Plan"), AUTOR, "v1", VERSION_MOTOR, descripcion="desc")
    copia = repo.crear(escenario("Plan (copia)"), OTRO, "v2", VERSION_MOTOR, origen_id=origen.id)
    assert copia.origen_id == origen.id and copia.id != origen.id
    assert copia.autor_correo == OTRO and copia.version_datos == "v2"
    assert copia.nombre == "Plan (copia)" and copia.archivado is False
    assert origen.origen_id is None and origen.descripcion == "desc"
    assert origen.autor_correo == AUTOR.lower() and origen.version_motor == VERSION_MOTOR


def test_saved_scenario_keeps_its_d131_snapshot(repo):
    snap = {"A": [{"delta": 5.0, "vacantes_sin_llenar": 1.0}]}
    g = repo.crear(escenario(), AUTOR, "v1", VERSION_MOTOR, vacantes_d131=snap)
    assert repo.obtener(g.id, OTRO, False).vacantes_d131 == {"A": [esc.TramoD131(delta=5.0, vacantes_sin_llenar=1.0)]}
    otro = {"B": [{"delta": -5.0, "vacantes_sin_llenar": 0.0}]}
    assert repo.actualizar(g.id, escenario("Nuevo"), AUTOR, False, vacantes_d131=otro).vacantes_d131["B"][0].delta == -5.0
    assert repo.crear(escenario(), AUTOR, "v1", VERSION_MOTOR).vacantes_d131 is None  # legacy: no snapshot


def test_audit_failure_raises(repo):
    repo.auditar(OTRO, "h" * 64, "v1", None)
    assert repo.auditoria[-1][:3] == (OTRO, "h" * 64, "v1")
    repo.fallar_auditoria = True
    with pytest.raises(AuditoriaFallida):
        repo.auditar(OTRO, "h" * 64, "v1", None)


def test_in_memory_audit_lowercases_the_email_like_postgres(repo):
    repo.auditar("Mixto@UCN.cl", "h" * 64, "v1", None)
    assert repo.auditoria[-1][0] == "mixto@ucn.cl"


def test_fingerprint_changes_with_any_parameter_or_version(monkeypatch):
    base = huella(escenario(), "v1")
    assert re.fullmatch(r"[0-9a-f]{64}", base)
    assert huella(escenario(), "v1") == base
    assert huella(escenario(), "v2") != base
    assert huella(escenario(semilla=8), "v1") != base
    assert huella(escenario(nombre="Otro"), "v1") != base
    assert huella(escenario(realizaciones=600), "v1") != base
    assert huella(escenario(), "v1") != huella(escenario().model_copy(update={"horizonte_anios": 3}), "v1")
    assert huella(escenario(), "v1", d131="otro") != base  # the D131 inputs used are part of the fingerprint
    assert huella(escenario(), "v1", d131="otro") == huella(escenario(), "v1", d131="otro")
    monkeypatch.setattr(identidad, "VERSION_MOTOR", "9.9.9")  # the fingerprint now lives in ``identidad``
    assert huella(escenario(), "v1") != base


def test_deny_all_default_when_url_is_empty(monkeypatch):
    from app.config import get_settings

    monkeypatch.setattr(get_settings(), "boveda_database_url", "")
    esc.reset()
    try:
        r = esc.get_repository()
        with pytest.raises(AuditoriaFallida):
            r.auditar(OTRO, "h", "v1", None)
        with pytest.raises(esc.RepositorioNoDisponible):
            r.listar(OTRO, False)
    finally:
        esc.reset()


def test_configure_and_reset(repo):
    esc.configure(repo)
    try:
        assert esc.get_repository() is repo
    finally:
        esc.reset()
    assert esc.get_repository() is not repo


def test_migration_grants_no_delete():
    texto = SQL.read_text(encoding="utf-8")
    sql = "\n".join(l for l in texto.splitlines() if not l.strip().startswith("--"))
    grants = [l for l in sql.splitlines() if "grant" in l.lower()]
    assert any("simulador_escenario" in g for g in grants) and any("simulador_ejecucion" in g for g in grants)
    assert not any("delete" in g.lower() for g in grants)
    assert "if not exists" in sql.lower()


# --------------------------------------------------------------------------- #
# Opt-in: PostgreSQL adapter on a throwaway schema built from 010
# --------------------------------------------------------------------------- #
_DEV = ("DEV_HOST", "DEV_PORT", "DEV_DB", "DEV_USER", "DEV_PASSWORD")
T = "escenarios_test"


@pytest.mark.skipif(not all(os.environ.get(k) for k in _DEV), reason="DEV_* environment variables not set")
def test_postgres_adapter_roundtrip_on_throwaway_schema():
    from urllib.parse import quote

    import psycopg

    env = os.environ
    ddl = re.sub(r"\bboveda\b", T, SQL.read_text(encoding="utf-8"))  # every reference to the schema, not only "boveda."
    assert not re.search(r"\bboveda\b", ddl) and "boveda_app" in ddl  # the real schema is never touched; the role name stays
    with psycopg.connect(host=env["DEV_HOST"], port=env["DEV_PORT"], dbname=env["DEV_DB"], user=env["DEV_USER"],
                         password=env["DEV_PASSWORD"], autocommit=True) as c:
        c.execute(f"DROP SCHEMA IF EXISTS {T} CASCADE")
        c.execute(f"CREATE SCHEMA {T}")
        repo = None
        try:
            c.execute(ddl)
            c.execute(ddl)  # idempotent
            url = (f"postgresql+psycopg://{quote(env['DEV_USER'], safe='')}:{quote(env['DEV_PASSWORD'], safe='')}"
                   f"@{env['DEV_HOST']}:{env['DEV_PORT']}/{env['DEV_DB']}")
            repo = esc.EscenariosPostgres.from_url(url, esquema=T)
            g = repo.crear(escenario("Plan"), AUTOR, "v1", VERSION_MOTOR, descripcion="d",
                           vacantes_d131={"A": [{"delta": 5.0, "vacantes_sin_llenar": 1.5}]})
            assert g.autor_correo == AUTOR.lower() and g.escenario == escenario("Plan") and g.descripcion == "d"
            assert g.vacantes_d131 == {"A": [esc.TramoD131(delta=5.0, vacantes_sin_llenar=1.5)]}
            assert repo.crear(escenario("Sin"), AUTOR, "v1", VERSION_MOTOR).vacantes_d131 is None
            assert repo.obtener(g.id, OTRO, False).id == g.id
            copia = repo.crear(escenario("Plan (copia)"), OTRO, "v2", VERSION_MOTOR, origen_id=g.id)
            assert copia.origen_id == g.id
            with pytest.raises(NoAutorizado):
                repo.actualizar(g.id, escenario("x"), OTRO, False)
            nuevo = repo.actualizar(g.id, escenario("Plan 2", semilla=9), AUTOR, False, vacantes_d131={})
            assert nuevo.nombre == "Plan 2" and nuevo.escenario.semilla == 9 and nuevo.modificado >= g.modificado
            assert nuevo.vacantes_d131 == {}
            repo.archivar(g.id, AUTOR, False)
            assert repo.obtener(g.id, OTRO, False) is None
            visibles = {x.nombre: x for x in repo.listar(OTRO, False)}
            assert set(visibles) == {"Plan (copia)", "Sin"} and visibles["Plan (copia)"].id == copia.id
            assert all(x.vacantes_d131 is None for x in visibles.values())  # rows without the key read back as legacy
            assert {x.id for x in repo.listar(ADMIN, True)} == {g.id} | {x.id for x in visibles.values()}
            with pytest.raises(NoEncontrado):
                repo.archivar(uuid.uuid4(), AUTOR, False)
            repo.auditar(OTRO, "a" * 64, "v1", g.id)
            repo.auditar(OTRO, "b" * 64, "v1", None)
            assert c.execute(f"SELECT count(*) FROM {T}.simulador_ejecucion").fetchone()[0] == 2
            c.execute(f"DROP TABLE {T}.simulador_ejecucion")
            with pytest.raises(AuditoriaFallida):  # any database error: fail closed
                repo.auditar(OTRO, "c" * 64, "v1", None)
        finally:
            if repo is not None:
                repo.dispose()
            c.execute(f"DROP SCHEMA IF EXISTS {T} CASCADE")
