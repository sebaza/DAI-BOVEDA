"""DAI Simulador API (module ``simulador``, part 1: admission vacancies).

Access goes through the in-memory adapter, as ``test_auth_gates.py`` does. The reader of the mart is replaced by a fake for the endpoint tests; the
opt-in test at the end (needs the DEV_* variables of the localhost database) reads a throwaway schema built from migration 041.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from urllib.parse import quote

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import ProgrammingError

from app.config import get_settings
from app.main import app
from app.schemas import AuthUser
from app.services import accesos
from app.services import auth as auth_service
from app.services.accesos import InMemoryAccessRepository
from app.services.neural import db as neural_db
from app.services.neural.db import get_neural_conn
from app.services.simulador import repository as repo
from app.services.simulador import schemas

SIMULADOR = "simulador@ucn.cl"
SOLO_NEURAL = "neural@ucn.cl"
AJENO = "cualquiera@ucn.cl"


def cantidad(esperado=1.0, var=0.5, semi=0.3, **kw):
    return {"esperado": esperado, "var_muestreo": var, "semiancho": semi, "sin_rango": semi is None, "rango_extrapolado": False, **kw}


def tramo(delta=5, **kw):
    return {"delta": delta, "n": 4.2, "n_traslado": 0.8, "vacantes_sin_llenar": 0.8, "extrapolado": False,
            "anios": [{"anio": 2027, "siguen": cantidad(), "egresados": cantidad(0.0, 0.0, 0.1), "salidas": cantidad(0.1, 0.1, None)}],
            "perfil": None, **kw}


def documento(**extra):
    return {"meta": {"version": 1, "pool": "2026", "tramo": 5, "anio_ingreso_simulado": 2027, "aviso_validacion": True,
                     "supuestos": ["Se supone que los postulantes de 2027 se parecerán a los de 2026."]},
            "programas": [{"cod_programa": "8616", "nombre": "INGENIERÍA CIVIL INDUSTRIAL · Coquimbo", "facultad": "Escuela de Ingeniería",
                           "duracion_nominal_sem": 10, "base_matriculados": 115, "base_ponderado_medio": 802.5, "nota": None,
                           "tramos": [tramo(-5), tramo(5, perfil={"ponderado_medio": 701.0, "tipo_colegio": {"H1": 0.6, "T1": 0.4}})], **extra}]}


def _conexion_falsa():
    yield object()


@pytest.fixture()
def api(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "boveda_database_url", "postgresql+psycopg://configurada-solo-en-test")
    r = InMemoryAccessRepository()
    r.add_module("simulador", "DAI Simulador")
    r.add_module("neural", "DAI Neural")
    r.grant_access("simulador", SIMULADOR, "lector", by="test")
    r.grant_access("neural", SOLO_NEURAL, "lector", by="test")
    accesos.configure(r)
    app.dependency_overrides[get_neural_conn] = _conexion_falsa
    with TestClient(app) as client:
        yield client
    app.dependency_overrides.clear()
    accesos.reset()


def _h(email: str) -> dict:
    user = AuthUser(email=email, name=email, auth_mode="google")
    return {"Authorization": f"Bearer {auth_service.build_login_response(user, message='', next_step='').session_token}"}


def pedir(api, email=SIMULADOR):
    return api.get("/simulador/vacantes", headers=_h(email))


# --------------------------------------------------------------------------- #
# Access: module only, never the Neural confidentiality acceptance
# --------------------------------------------------------------------------- #
def test_requires_a_session(api):
    assert api.get("/simulador/vacantes").status_code == 401


@pytest.mark.parametrize("email", [AJENO, SOLO_NEURAL])
def test_requires_access_to_the_module(api, email):
    assert pedir(api, email).status_code == 403


def test_reader_role_is_enough_and_no_confidentiality_acceptance_is_asked(api, monkeypatch):
    monkeypatch.setattr(repo, "simulador_vacantes", lambda conn: documento())
    r = pedir(api)
    assert r.status_code == 200 and r.json()["disponible"] is True


def test_a_global_admin_opens_the_module_only_when_it_is_active(api, monkeypatch):
    monkeypatch.setattr(repo, "simulador_vacantes", lambda conn: documento())
    accesos.get_repository().add_admin("admin@ucn.cl")
    assert pedir(api, "admin@ucn.cl").status_code == 200
    accesos.get_repository().set_module_active("simulador", False)
    assert pedir(api, "admin@ucn.cl").status_code == 403


# --------------------------------------------------------------------------- #
# Response: an allow-list
# --------------------------------------------------------------------------- #
def test_the_document_passes_through_field_by_field(api, monkeypatch):
    monkeypatch.setattr(repo, "simulador_vacantes", lambda conn: documento())
    j = pedir(api).json()
    assert j["version"] == 1 and j["pool"] == "2026" and j["tramo"] == 5 and j["anio_ingreso_simulado"] == 2027
    assert j["aviso_validacion"] is True and j["supuestos"][0].startswith("Se supone")
    p = j["programas"][0]
    assert p["cod_programa"] == "8616" and p["duracion_nominal_sem"] == 10 and p["base_matriculados"] == 115 and p["nota"] is None
    assert [t["delta"] for t in p["tramos"]] == [-5, 5] and p["tramos"][1]["perfil"]["tipo_colegio"] == {"H1": 0.6, "T1": 0.4}
    a = p["tramos"][0]["anios"][0]
    assert a["salidas"]["semiancho"] is None and a["salidas"]["sin_rango"] is True and a["siguen"]["semiancho"] == 0.3
    assert p["tramos"][1]["vacantes_sin_llenar"] == 0.8 and p["tramos"][1]["n"] == 4.2 and p["tramos"][1]["n_traslado"] == 0.8     # fractions are kept


def test_unknown_fields_are_never_served(api, monkeypatch):
    doc = documento(persona_key="x", episodio_id=9)
    doc["programas"][0]["tramos"][0]["rut"] = "1-9"
    doc["programas"][0]["tramos"][0]["anios"][0]["siguen"]["puntaje"] = 650
    doc["meta"]["clave"] = "secreto"
    monkeypatch.setattr(repo, "simulador_vacantes", lambda conn: doc)
    texto = pedir(api).text
    for prohibido in ("persona_key", "episodio_id", "rut", "puntaje", "clave", "secreto"):
        assert prohibido not in texto, prohibido


def test_a_warning_flag_is_false_unless_the_document_says_so(api, monkeypatch):
    doc = documento()
    del doc["meta"]["aviso_validacion"]
    monkeypatch.setattr(repo, "simulador_vacantes", lambda conn: doc)
    assert pedir(api).json()["aviso_validacion"] is False


def test_a_mart_that_was_not_exported_says_so_instead_of_failing(api, monkeypatch):
    monkeypatch.setattr(repo, "simulador_vacantes", lambda conn: None)
    j = pedir(api).json()
    assert j["disponible"] is False and j["programas"] == [] and any("exportado" in n for n in j["notas"])


def test_missing_tables_answer_503_with_a_fixed_message(api, monkeypatch):
    def falla(conn):
        raise ProgrammingError("SELECT secreto FROM tabla", {}, Exception("detalle interno"))

    monkeypatch.setattr(repo, "simulador_vacantes", falla)
    r = pedir(api)
    assert r.status_code == 503 and "aún no están construidos" in r.json()["detail"] and "secreto" not in r.text


def test_module_without_database_url_answers_503_and_the_app_boots(api, monkeypatch):
    app.dependency_overrides.clear()
    monkeypatch.setenv("NEURAL_DATABASE_URL", "")
    neural_db.reset()
    r = pedir(api)
    assert r.status_code == 503 and "no está configurado" in r.json()["detail"]
    assert api.get("/health").status_code == 200


def test_the_schema_model_keeps_only_declared_fields():
    modelo = schemas.SimuladorVacantes.model_validate({"disponible": True, "programas": [], "campo_interno": 1})
    assert "campo_interno" not in modelo.model_dump()


# --------------------------------------------------------------------------- #
# The reader of the mart (opt-in: localhost dev database, throwaway schema)
# --------------------------------------------------------------------------- #
_DEV = ("DEV_HOST", "DEV_PORT", "DEV_DB", "DEV_USER", "DEV_PASSWORD")
REDES = Path(__file__).resolve().parents[2] / "Redes"
T = "simulador_test"


@pytest.mark.skipif(not all(os.environ.get(k) for k in _DEV) or not (REDES / "sql").exists(), reason="DEV_* environment variables not set")
def test_the_reader_returns_meta_and_programs_from_the_mart_table(api, monkeypatch):
    import psycopg

    env = os.environ
    ddl = (REDES / "sql" / "core" / "041_simulador_vacantes.sql").read_text(encoding="utf-8").replace("neural_mart.", f"{T}.")
    doc = documento()
    with psycopg.connect(host=env["DEV_HOST"], port=env["DEV_PORT"], dbname=env["DEV_DB"], user=env["DEV_USER"], password=env["DEV_PASSWORD"],
                         autocommit=True) as c:
        c.execute(f"DROP SCHEMA IF EXISTS {T} CASCADE")
        c.execute(f"CREATE SCHEMA {T}")
        try:
            c.execute(ddl)
            c.execute(f"INSERT INTO {T}.simulador_vacantes VALUES ('meta', 'Toda la UCN', %s::jsonb)", (json.dumps(doc["meta"]),))
            c.execute(f"INSERT INTO {T}.simulador_vacantes VALUES ('8616', 'Escuela de Ingeniería', %s::jsonb)", (json.dumps(doc["programas"][0]),))
            opciones = quote(f"-c search_path={T}", safe="")
            monkeypatch.setenv("NEURAL_DATABASE_URL", f"postgresql+psycopg://{quote(env['DEV_USER'], safe='')}:{quote(env['DEV_PASSWORD'], safe='')}"
                                                       f"@{env['DEV_HOST']}:{env['DEV_PORT']}/{env['DEV_DB']}?options={opciones}")
            neural_db.reset()
            app.dependency_overrides.clear()
            j = pedir(api).json()
            assert j["disponible"] is True and [p["cod_programa"] for p in j["programas"]] == ["8616"] and j["aviso_validacion"] is True
            assert j["programas"][0]["tramos"][1]["delta"] == 5
        finally:
            neural_db.reset()
            c.execute(f"DROP SCHEMA IF EXISTS {T} CASCADE")


# --------------------------------------------------------------------------- #
# Migration 009: registers the module and grants nobody
# --------------------------------------------------------------------------- #
def test_migration_009_registers_the_module_idempotently_and_grants_nobody():
    texto = (Path(__file__).resolve().parents[1] / "sql" / "009_simulador_modulo.sql").read_text(encoding="utf-8")
    sql = "\n".join(linea for linea in texto.splitlines() if not linea.strip().startswith("--")).lower()
    assert "insert into boveda.modulos" in sql and "'simulador'" in sql and "'dai simulador'" in sql
    assert "on conflict (id) do nothing" in sql
    assert "accesos_modulo" not in sql and "administradores" not in sql and "grant " not in sql
