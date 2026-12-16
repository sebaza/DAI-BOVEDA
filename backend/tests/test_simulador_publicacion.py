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


def test_main_rechaza_origen_igual_a_destino(monkeypatch, capsys):
    import publicar_warehouse_simulador as mod
    from publicar_warehouse_simulador import main

    monkeypatch.setattr(mod, "revisar_codigo", lambda *a, **k: [])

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
def test_publicar_rechaza_si_falta_una_ruta_publicada_sin_permiso(destino):
    from publicar_warehouse_simulador import publicar

    dos = _una() + [("/simulador/otra", "", b"{}")]
    assert publicar(destino, ESQUEMA, dos, dry_run=False) == 0
    assert publicar(destino, ESQUEMA, _una(), dry_run=False) == 1
    assert _conteos(destino) == (2, 1)
    assert publicar(destino, ESQUEMA, _una(), dry_run=False, permitir_incompletos=True) == 0


@_necesita_dev
def test_publicar_falla_identidad_no_toca_destino(destino):
    from publicar_warehouse_simulador import publicar

    assert publicar(destino, ESQUEMA, _una(), dry_run=False) == 0
    assert publicar(destino, ESQUEMA, [(RUTA, "", b'{"rut":"1"}')], dry_run=False) == 1
    assert _conteos(destino) == (1, 1)


# --------------------------------------------------------------------------- #
# Guards (no database)
# --------------------------------------------------------------------------- #
class _Resultado:
    def __init__(self, valor):
        self.valor = valor

    def scalar(self):
        return self.valor

    def scalars(self):
        return self

    def all(self):
        return list(self.valor)


class _FalsaConexion:
    def __init__(self, version, rutas):
        self.version, self.rutas, self.sentencias = version, rutas, []

    def execute(self, stmt, params=None):
        sql = str(stmt)
        self.sentencias.append(sql)
        if "version_datos" in sql:
            return _Resultado(self.version)
        if sql.lstrip().startswith("SELECT ruta"):
            return _Resultado(self.rutas)
        return _Resultado(None)   # to_regclass: the reference table does not exist


class _FalsoMotor:
    def __init__(self, version, rutas):
        self.con, self.cerrado = _FalsaConexion(version, rutas), False

    def begin(self):
        from contextlib import contextmanager

        @contextmanager
        def cm():
            yield self.con
        return cm()

    def dispose(self):
        self.cerrado = True


def _cuerpos(version):
    doc = json.dumps({"version_datos": version}).encode()
    return [(RUTA, "", b'{"disponible":true}'), (RUTA_QUANTUM, "", doc), (RUTA_ASISTENTE, "", doc)]


def _con_motor(monkeypatch, version, rutas, respuestas, **kw):
    import publicar_warehouse_simulador as mod

    motor = _FalsoMotor(version, rutas)
    monkeypatch.setattr(mod, "create_engine", lambda *a, **k: motor)
    salida = []
    codigo = mod.publicar("postgresql+psycopg://u:p@h/x", "percepcion", respuestas, dry_run=False, salida=salida.append, **kw)
    return codigo, motor, salida


def _hubo_borrado(motor):
    return any("DELETE" in s or "INSERT" in s for s in motor.con.sentencias)


def test_rechaza_version_datos_mas_antigua_sin_borrar(monkeypatch):
    codigo, motor, salida = _con_motor(monkeypatch, "q202612150000", [RUTA, RUTA_QUANTUM, RUTA_ASISTENTE], _cuerpos("q202601010000"))
    assert codigo == 1 and motor.cerrado and not _hubo_borrado(motor)
    texto = "\n".join(salida)
    assert "Write failed" not in texto and "Nothing was published" in texto and "older" in texto


def test_rechaza_si_falta_una_ruta_publicada_sin_borrar(monkeypatch):
    codigo, motor, salida = _con_motor(monkeypatch, "q202601010000", [RUTA, RUTA_QUANTUM, "/simulador/vieja"], _cuerpos("q202601010000"))
    assert codigo == 1 and not _hubo_borrado(motor) and any("/simulador/vieja" in s for s in salida)


def test_version_igual_o_nueva_y_destino_vacio_pasan(monkeypatch):
    rutas = [RUTA, RUTA_QUANTUM, RUTA_ASISTENTE]
    for version, publicadas in (("q202601010000", rutas), ("q202501010000", rutas), (None, [])):
        codigo, motor, _ = _con_motor(monkeypatch, version, publicadas, _cuerpos("q202601010000"))
        assert codigo == 0 and _hubo_borrado(motor)


def test_formato_de_version_desconocido_no_se_compara(monkeypatch):
    codigo, motor, _ = _con_motor(monkeypatch, "v9", [RUTA], _cuerpos("v1"))
    assert codigo == 0 and _hubo_borrado(motor)


def test_permitir_incompletos_salta_las_guardas_de_la_transaccion(monkeypatch):
    codigo, motor, _ = _con_motor(monkeypatch, "q202612150000", ["/simulador/vieja"], _cuerpos("q202601010000"), permitir_incompletos=True)
    assert codigo == 0 and _hubo_borrado(motor)


def test_rechaza_respuesta_no_disponible_incluso_en_dry_run():
    from publicar_warehouse_simulador import publicar

    salida = []
    malas = [(RUTA, "", b'{"disponible":false,"programas":[]}')]
    assert publicar(None, "percepcion", malas, dry_run=True, salida=salida.append) == 1
    assert any(RUTA in s and "Nothing was published" in s for s in salida)
    assert publicar(None, "percepcion", malas, dry_run=True, salida=lambda *_: None, permitir_incompletos=True) == 0


def _parchar_main(monkeypatch, problemas, llamadas):
    import publicar_warehouse_simulador as mod

    monkeypatch.setattr(mod, "revisar_codigo", lambda raiz, rutas, **k: (llamadas.append(("git", tuple(rutas), k)) or problemas))
    monkeypatch.setattr(mod, "recolectar", lambda origen, **k: (llamadas.append(("recolectar",)) or _una()))
    monkeypatch.setattr(mod, "publicar", lambda *a, **k: (llamadas.append(("publicar", k)) or 0))
    monkeypatch.setattr(mod, "_misma_instancia", lambda *a: False)
    monkeypatch.setattr(mod, "create_engine", lambda *a, **k: type("E", (), {"dispose": lambda s: None})())
    return mod


_ARGS = ["--origen", "postgresql+psycopg://u:p@localhost/x", "--destino", "postgresql+psycopg://u:p@otro/x"]


def test_main_real_con_codigo_desactualizado_no_recolecta(monkeypatch, capsys):
    llamadas = []
    mod = _parchar_main(monkeypatch, ["behind by 2"], llamadas)
    assert mod.main(_ARGS) == 1
    err = capsys.readouterr().err
    assert "behind by 2" in err and "Nothing was published." in err
    assert [x[0] for x in llamadas] == ["git"]
    assert llamadas[0][1] == ("backend/app", "backend/sql", "scripts")
    assert llamadas[0][2] == {"identicas": ("backend/app/services/simulador/quantum",)}


def test_main_dry_run_avisa_y_sigue(monkeypatch, capsys):
    llamadas = []
    mod = _parchar_main(monkeypatch, ["behind by 2"], llamadas)
    assert mod.main(["--origen", "postgresql+psycopg://u:p@localhost/x", "--dry-run"]) == 0
    assert "behind by 2" in capsys.readouterr().err
    assert [x[0] for x in llamadas] == ["git", "recolectar", "publicar"]


def test_main_con_flag_continua_y_pasa_permitir_incompletos(monkeypatch, capsys):
    llamadas = []
    mod = _parchar_main(monkeypatch, ["behind by 2"], llamadas)
    assert mod.main([*_ARGS, "--permitir-codigo-distinto", "--permitir-datos-incompletos"]) == 0
    assert "behind by 2" in capsys.readouterr().err
    assert llamadas[-1] == ("publicar", {"permitir_incompletos": True})
