"""Tests of the DAI Simulador publisher to the warehouse (scripts/publicar_warehouse_simulador.py)."""
import json
import os
import sys
from pathlib import Path
from urllib.parse import quote

import pytest
from sqlalchemy import create_engine, text

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))

RUTA = "/simulador/vacantes"
RUTA_QUANTUM = "/simulador/quantum/paquete"
RUTA_ASISTENTE = "/simulador/quantum/asistente/contexto"
_DEV = ("DEV_HOST", "DEV_PORT", "DEV_DB", "DEV_USER", "DEV_PASSWORD")
_necesita_dev = pytest.mark.skipif(not all(os.environ.get(k) for k in _DEV), reason="DEV_* environment variables not set")
ESQUEMA = "simulador_pub_test"


def _url_dev() -> str:
    env = os.environ
    return (f"postgresql+psycopg://{quote(env['DEV_USER'], safe='')}:{quote(env['DEV_PASSWORD'], safe='')}"
            f"@{env['DEV_HOST']}:{env['DEV_PORT']}/{env['DEV_DB']}")


@pytest.fixture()
def destino():
    """Throwaway schema on the local dev database; always dropped, even if the test fails."""
    url = _url_dev()
    eng = create_engine(url, future=True)
    with eng.begin() as con:
        con.execute(text(f"DROP SCHEMA IF EXISTS {ESQUEMA} CASCADE"))
        con.execute(text(f"CREATE SCHEMA {ESQUEMA}"))
    try:
        yield url
    finally:
        with eng.begin() as con:
            con.execute(text(f"DROP SCHEMA IF EXISTS {ESQUEMA} CASCADE"))
        eng.dispose()


def _una() -> list[tuple[str, str, bytes]]:
    return [(RUTA, "", '{"disponible":true,"programas":[{"cod_programa":"8616","nota":"ñ"}]}'.encode("utf-8"))]


def _conteos(url: str) -> tuple[int, int]:
    eng = create_engine(url, future=True)
    try:
        with eng.connect() as con:
            r = con.execute(text(f"SELECT count(*) FROM {ESQUEMA}.simulador_respuesta")).scalar_one()
            p = con.execute(text(f"SELECT count(*) FROM {ESQUEMA}.simulador_publicacion")).scalar_one()
        return r, p
    finally:
        eng.dispose()


# --------------------------------------------------------------------------- #
# Without a database
# --------------------------------------------------------------------------- #
def test_ddl_define_las_dos_tablas_con_marcador_de_esquema():
    from publicar_warehouse_simulador import DDL, _sentencias

    assert DDL.name == "011_simulador_publicacion_warehouse.sql"
    sentencias = _sentencias("percepcion")
    assert len(sentencias) == 2
    assert "percepcion.simulador_respuesta" in sentencias[0] and "PRIMARY KEY (ruta, consulta)" in sentencias[0]
    assert "percepcion.simulador_publicacion" in sentencias[1]
    assert "__ESQUEMA__" not in "".join(sentencias)
    assert all("IF NOT EXISTS" in s for s in sentencias)


def test_publicar_rechaza_identidad_antes_de_tocar_el_destino():
    from publicar_warehouse_simulador import publicar

    salida = []
    mala = [(RUTA, "", b'{"programas":[{"rut":"1"}]}')]
    # unreachable destination: the identity gate must answer first
    assert publicar("postgresql+psycopg://u:p@127.0.0.1:1/x", "percepcion", mala, dry_run=False, salida=salida.append) == 1
    texto = "\n".join(salida)
    assert "Identity keys found" in texto and "programas[0].rut" in texto and "Write failed" not in texto
    assert "u:p" not in texto and "127.0.0.1" not in texto


@pytest.mark.parametrize("esquema", ["percepcion\n", "Percepcion", "1a", "a-b", "", "a b"])
def test_publicar_rechaza_esquema_invalido(esquema):
    from publicar_warehouse_simulador import publicar

    salida = []
    assert publicar(None, esquema, [], dry_run=True, salida=salida.append) == 1
    assert "Invalid schema name" in salida[0]


def test_publicar_claves_duplicadas_aborta():
    from publicar_warehouse_simulador import publicar

    salida = []
    assert publicar("postgresql+psycopg://u:p@127.0.0.1:1/x", "percepcion", _una() + _una(), dry_run=False,
                    salida=salida.append) == 1
    assert "Duplicate" in "\n".join(salida) and "Write failed" not in "\n".join(salida)


def test_dry_run_sin_destino_ok():
    from publicar_warehouse_simulador import publicar

    salida = []
    assert publicar(None, "percepcion", _una(), dry_run=True, salida=salida.append) == 0
    assert any(s.startswith("Responses: 1") for s in salida)


def test_main_exige_origen_y_destino(monkeypatch, capsys):
    from publicar_warehouse_simulador import main

    for var in ("SIMULADOR_DATABASE_URL", "NEURAL_DATABASE_URL", "SIMULADOR_WH_DATABASE_URL"):
        monkeypatch.delenv(var, raising=False)
    assert main([]) == 2
    assert "Missing origin" in capsys.readouterr().err
    monkeypatch.delenv("SIMULADOR_WH_DATABASE_URL", raising=False)
    assert main(["--origen", "postgresql+psycopg://u:p@localhost/x"]) == 2
    err = capsys.readouterr().err
    assert "Missing destination" in err and "p@" not in err


def test_main_rechaza_origen_igual_a_destino(capsys):
    from publicar_warehouse_simulador import main

    url = "postgresql+psycopg://u:p@localhost:5432/x"
    assert main(["--origen", url, "--destino", url]) == 2
    err = capsys.readouterr().err
    assert "same" in err and "u:p" not in err


def test_main_rechaza_esquema_con_salto_de_linea(capsys):
    from publicar_warehouse_simulador import main

    assert main(["--origen", "postgresql+psycopg://u:p@localhost/x", "--dry-run", "--esquema", "percepcion\n"]) == 2
    assert "Invalid schema name" in capsys.readouterr().err


def test_recolectar_usa_las_rutas_vacantes_paquete_y_contexto_del_asistente_sin_servidor(monkeypatch):
    """The collector asks the real router in process and stores each body byte for byte (conn and access gates overridden)."""
    import publicar_warehouse_simulador as mod
    from app.main import app
    from app.services.neural import db as neural_db
    from app.services.simulador import repository as repo
    from app.services.simulador.quantum import servicio

    doc = {"meta": {"generado_en": "2026-01-01"}, "programas": []}
    monkeypatch.setattr(repo, "simulador_vacantes", lambda conn: doc)
    monkeypatch.setattr(servicio, "paquete_json", lambda conn, *, con_costos=False: (b'{"formato":1,"paquete":{"$o":"Paquete"}}', '"x"'))
    monkeypatch.setattr(servicio, "contexto_asistente", lambda conn, *, con_costos=False: {"formato": 1, "version_datos": "v1"})
    monkeypatch.setattr(neural_db, "crear_engine", lambda url: create_engine("sqlite://"))
    salida = []
    cuerpos = mod.recolectar("postgresql+psycopg://u:p@localhost/x", salida=salida.append)
    assert [(r, q) for r, q, _ in cuerpos] == [(RUTA, ""), (RUTA_QUANTUM, ""), (RUTA_ASISTENTE, "")]
    assert json.loads(cuerpos[2][2]) == {"formato": 1, "version_datos": "v1"}
    assert json.loads(cuerpos[0][2])["disponible"] is True
    assert cuerpos[1][2] == b'{"formato":1,"paquete":{"$o":"Paquete"}}'
    assert "Costs per program: not included" in salida
    assert app.dependency_overrides == {}


def test_recolectar_con_costos_los_pide_en_las_dos_rutas_y_aborta_si_no_hay(monkeypatch):
    """`--con-costos` reaches the package and the assistant document, keeps their stored keys, and never publishes silently without costs."""
    import publicar_warehouse_simulador as mod
    from app.main import app
    from app.services.neural import db as neural_db
    from app.services.simulador import repository as repo
    from app.services.simulador.quantum import servicio

    pedidos, hay = [], {"costos": True}

    def paquete(conn, *, con_costos=False):
        pedidos.append(("paquete", con_costos))
        return json.dumps({"formato": 1, **({"costos": {"x": 1}} if con_costos and hay["costos"] else {})}).encode(), '"x"'

    def contexto(conn, *, con_costos=False):
        pedidos.append(("contexto", con_costos))
        return {"formato": 1, "version_datos": "v1"}

    monkeypatch.setattr(repo, "simulador_vacantes", lambda conn: {"meta": {"generado_en": "2026-01-01"}, "programas": []})
    monkeypatch.setattr(servicio, "paquete_json", paquete)
    monkeypatch.setattr(servicio, "contexto_asistente", contexto)
    monkeypatch.setattr(neural_db, "crear_engine", lambda url: create_engine("sqlite://"))
    salida = []
    cuerpos = mod.recolectar("postgresql+psycopg://u:p@localhost/x", salida=salida.append, con_costos=True)
    assert pedidos == [("paquete", True), ("contexto", True)]
    assert [(r, q) for r, q, _ in cuerpos] == [(RUTA, ""), (RUTA_QUANTUM, ""), (RUTA_ASISTENTE, "")]
    assert any(s.startswith("Costs per program: INCLUDED") for s in salida)
    hay["costos"] = False
    with pytest.raises(mod.PublicacionError, match="no cost document"):
        mod.recolectar("postgresql+psycopg://u:p@localhost/x", salida=salida.append, con_costos=True)
    assert app.dependency_overrides == {}


def test_el_paquete_quantum_pasa_la_revision_de_identidad_y_el_publicador_lo_acepta():
    """The package carries program codes and aggregate counts: no identity key (the gate itself is untouched)."""
    from publicar_warehouse_simulador import publicar
    from app.services.simulador.quantum import serializacion
    from tests.test_quantum_nucleo import insumos

    ins = insumos()
    ins.paquete.catalogo[:] = [{k: v for k, v in c.items() if k not in ("rut", "alfa")} for c in ins.paquete.catalogo]  # canaries of the API fixture
    cuerpo = json.dumps(serializacion.insumos_a_json(ins), allow_nan=False, separators=(",", ":")).encode("utf-8")
    salida = []
    assert publicar(None, "percepcion", [(RUTA_QUANTUM, "", cuerpo)], dry_run=True, salida=salida.append) == 0
    assert any(s.startswith("Responses: 1") for s in salida)


def _paquete_y_documento(version_paquete="q1", version_documento="q1"):
    from app.services.simulador.quantum import serializacion, sugerencias
    from tests.test_quantum_nucleo import insumos
    import dataclasses

    ins = insumos()
    ins.paquete.catalogo[:] = [{k: v for k, v in c.items() if k not in ("rut", "alfa")} for c in ins.paquete.catalogo]
    paquete = {**serializacion.insumos_a_json(dataclasses.replace(ins, version_datos=version_paquete))}
    documento = sugerencias.documento_contexto(dataclasses.replace(ins, version_datos=version_documento), None)
    codificar = lambda d: json.dumps(d, allow_nan=False, separators=(",", ":"), ensure_ascii=False).encode("utf-8")  # noqa: E731
    return [(RUTA_QUANTUM, "", codificar(paquete)), (RUTA_ASISTENTE, "", codificar(documento))]


def test_el_documento_del_asistente_pasa_la_revision_de_identidad_y_se_publica_con_el_paquete():
    """The identity gate is not touched: the assistant document carries instructions and a schema, no identity key."""
    from publicar_warehouse_simulador import RUTAS, publicar

    assert RUTAS == (RUTA, RUTA_QUANTUM, RUTA_ASISTENTE)
    salida = []
    assert publicar(None, "percepcion", _paquete_y_documento(), dry_run=True, salida=salida.append) == 0
    assert any(s.startswith("Responses: 2") for s in salida) and not any("Identity" in s for s in salida)


def test_aborta_si_el_documento_y_el_paquete_tienen_distinta_version_de_datos():
    from publicar_warehouse_simulador import publicar

    salida = []
    assert publicar(None, "percepcion", _paquete_y_documento("q1", "q2"), dry_run=True, salida=salida.append) == 1
    assert any("same version_datos" in s and "Nothing was published" in s for s in salida) and not any(s.startswith("Responses:") for s in salida)


def test_aborta_antes_de_tocar_el_destino_si_las_versiones_difieren(monkeypatch):
    import publicar_warehouse_simulador as mod

    monkeypatch.setattr(mod, "create_engine", lambda *a, **k: (_ for _ in ()).throw(AssertionError("the destination must not be touched")))
    assert mod.publicar("postgresql+psycopg://u:p@localhost/x", "percepcion", _paquete_y_documento("q1", "q2"), dry_run=False, salida=lambda *_: None) == 1


# --------------------------------------------------------------------------- #
# Writer (opt-in: needs the DEV_* variables of the localhost dev database)
# --------------------------------------------------------------------------- #
@_necesita_dev
def test_publicar_crea_tablas_y_filas(destino):
    from publicar_warehouse_simulador import publicar

    assert publicar(destino, ESQUEMA, _una(), dry_run=False) == 0
    assert _conteos(destino) == (1, 1)
    eng = create_engine(destino, future=True)
    try:
        with eng.connect() as con:
            fila = con.execute(text(f"SELECT respuestas, bytes FROM {ESQUEMA}.simulador_publicacion")).one()
            cont = con.execute(text(f"SELECT contenido FROM {ESQUEMA}.simulador_respuesta WHERE ruta = :r AND consulta = ''"),
                               {"r": RUTA}).scalar_one()
    finally:
        eng.dispose()
    assert tuple(fila) == (1, len(_una()[0][2]))
    assert cont["programas"][0]["nota"] == "ñ"
    assert publicar(destino, ESQUEMA, _una(), dry_run=False) == 0   # replaces, never accumulates
    assert _conteos(destino) == (1, 1)


@_necesita_dev
def test_publicar_falla_identidad_no_toca_destino(destino):
    from publicar_warehouse_simulador import publicar

    assert publicar(destino, ESQUEMA, _una(), dry_run=False) == 0
    assert publicar(destino, ESQUEMA, [(RUTA, "", b'{"rut":"1"}')], dry_run=False) == 1
    assert _conteos(destino) == (1, 1)
