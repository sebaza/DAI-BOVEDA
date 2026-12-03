"""DAI Quantum service layer (``services/simulador/quantum/servicio.py``): projection and result caches, shared parameter draws, the
process-wide lock, cancelled runs and the end-to-end latency of ``servicio.ejecutar`` (spec §6.1: < 2 s for UCN with 500 realizations).

The mart loaders, the backtest and the D131 reader are replaced at the seams the service uses; audit goes to the in-memory repository.
"""
from __future__ import annotations

import os
import threading
import time

import numpy as np
import pytest

from app.schemas import AuthUser
from app.services.simulador import repository as sim_repo
from app.services.simulador.quantum import datos, escenarios, servicio, validacion
from app.services.simulador.quantum.datos import Paquete
from app.services.simulador.quantum.escenarios import EscenariosEnMemoria
from app.services.simulador.quantum.motor import Ajustes, DatosMotor, agregar, proyectar, sortear_tasas
from app.services.simulador.quantum.palancas import Escenario, resolver

USUARIO = AuthUser(email="lector@ucn.cl", name="Lector", auth_mode="google")
SERIES = ("matricula_activa", "ingresos", "traslados_entrantes", "egresos", "titulados", "cambio_programa", "eliminacion", "dejo_ucn")


def paquete_ucn(p: int = 80, j: int = 20, semilla: int = 0) -> Paquete:
    """UCN-sized package (same shape as ``sistema_ucn`` of the engine tests): ~35,000 people at risk, 80 programs, 20 slots."""
    rng = np.random.default_rng(semilla)
    stock = np.round(rng.uniform(0.3, 1.7, (p, 1)) * np.linspace(40, 2, j))
    medias = rng.dirichlet([0.6, 0.3, 0.5, 0.8, 14.0], size=(p, j))
    alfa = medias * rng.uniform(30, 400, size=(p, j, 1))
    destinos = np.zeros((p, p + 1))
    for i in range(p):
        destinos[i, rng.choice(p, 3, replace=False)] = rng.dirichlet(np.ones(3)) * 0.6
        destinos[i, -1] = 1.0 - destinos[i, :p].sum()
    motor = DatosMotor(
        programas=tuple(f"P{i:02d}" for i in range(p)), facultad=tuple(f"F{i % 8}" for i in range(p)), sede=tuple("S" for _ in range(p)),
        duracion_nominal=np.full(p, 10.0), alfa=alfa, stock=stock, destinos=destinos, rezago=rng.dirichlet(np.ones(8), size=p),
        prop_titulo=rng.uniform(0.8, 1.0, p), corte="202610")
    return Paquete(meta={"corte": "202610"}, motor=motor, catalogo=[], ingresos_base=np.round(rng.uniform(20, 120, p)), serie={}, oficial={},
                   interrupcion={}, backtest={"origenes": []})


@pytest.fixture()
def entorno(monkeypatch):
    estado = {"paquete": paquete_ucn(), "backtest": {"origenes": []}}
    repo = EscenariosEnMemoria()
    escenarios.configure(repo)
    monkeypatch.setattr(datos, "version_vigente", lambda conn: "v1")
    monkeypatch.setattr(datos, "cargar", lambda conn, version: estado["paquete"])
    monkeypatch.setattr(validacion, "cargar_backtest", lambda version, paquete, *a, **k: estado["backtest"])
    monkeypatch.setattr(sim_repo, "simulador_vacantes", lambda conn: None)
    servicio.limpiar_caches()
    yield estado, repo
    servicio.limpiar_caches()
    escenarios.reset()


def esc(horizonte=5, realizaciones=60, semilla=3, valor=3.0, vista=None, nombre="Prueba") -> Escenario:
    palancas = [] if valor is None else [{"tipo": "retencion_primer_anio", "alcance": {"tipo": "ucn"}, "valor": valor, "unidad": "pp",
                                          "aplicacion": {"modo": "inmediata"}}]
    return Escenario.model_validate({"nombre": nombre, "alcance_vista": vista or {"tipo": "ucn"}, "horizonte_anios": horizonte,
                                     "palancas": palancas, "semilla": semilla, "realizaciones": realizaciones})


def contar_proyecciones(monkeypatch, demora: float = 0.0):
    """Wraps the engine as the service calls it: number of calls and the largest number of runs in flight at once."""
    original = servicio.proyectar
    cuenta = {"llamadas": 0, "activas": 0, "max_activas": 0}
    candado = threading.Lock()

    def envuelta(*args, **kwargs):
        with candado:
            cuenta["llamadas"] += 1
            cuenta["activas"] += 1
            cuenta["max_activas"] = max(cuenta["max_activas"], cuenta["activas"])
        try:
            time.sleep(demora)
            return original(*args, **kwargs)
        finally:
            with candado:
                cuenta["activas"] -= 1

    monkeypatch.setattr(servicio, "proyectar", envuelta)
    return cuenta


def test_shared_parameter_draws_are_the_engine_draws():
    """Drawing the Dirichlet parameters once and passing them to both runs gives bitwise the same projection as drawing them inside."""
    p = paquete_ucn(p=12, j=8)
    n, slots = p.motor.stock.shape
    ajustes = Ajustes(ingresos=np.tile(p.ingresos_base, (4, 1)), mult=np.ones((6, n, slots, 5)))
    propia = proyectar(p.motor, ajustes, 6, 70, 11)
    compartida = proyectar(p.motor, ajustes, 6, 70, 11, tasas=sortear_tasas(p.motor, 70, 11))
    for nombre in SERIES + ("flujo_traslados", "cohortes_activos"):
        assert np.array_equal(getattr(propia, nombre), getattr(compartida, nombre)), nombre
    with pytest.raises(ValueError):
        proyectar(p.motor, ajustes, 6, 70, 11, tasas=sortear_tasas(p.motor, 69, 11))


def test_served_numbers_equal_two_independent_engine_runs(entorno):
    """Seed identity: caches and shared draws do not change a single served number (no widening: the backtest is empty)."""
    estado, _ = entorno
    e = esc(horizonte=5, realizaciones=60, semilla=3, valor=3.0)
    r = servicio.ejecutar(e, None, USUARIO, object())
    motor = estado["paquete"].motor
    aj_e, _ = resolver(e, motor, {}, estado["paquete"].ingresos_base)
    aj_b, _ = resolver(e.model_copy(update={"palancas": []}), motor, {}, estado["paquete"].ingresos_base)
    idx = range(len(motor.programas))
    b, s = agregar(proyectar(motor, aj_b, 10, 60, 3), idx), agregar(proyectar(motor, aj_e, 10, 60, 3), idx)
    for nombre in SERIES:
        for servida, ref in ((r.base, b), (r.escenario, s)):
            bandas = getattr(servida, nombre)
            assert [x.esperado for x in bandas] == ref[nombre][0].tolist(), nombre
            p5, p50, p95 = np.percentile(ref[nombre][1:], [5, 50, 95], axis=0)
            assert [x.p5 for x in bandas] == p5.tolist() and [x.p50 for x in bandas] == p50.tolist() and [x.p95 for x in bandas] == p95.tolist()
        assert [x.esperado for x in getattr(r.diferencia, nombre)] == (s[nombre][0] - b[nombre][0]).tolist(), nombre


def test_repeated_run_is_served_from_cache_and_audited_every_time(entorno, monkeypatch):
    _, repo = entorno
    cuenta = contar_proyecciones(monkeypatch)
    primera = servicio.ejecutar(esc(), None, USUARIO, object())
    assert cuenta["llamadas"] == 2  # base + scenario, cold
    segunda = servicio.ejecutar(esc(), None, USUARIO, object())
    assert cuenta["llamadas"] == 2 and segunda == primera and len(repo.auditoria) == 2 and repo.auditoria[0][1] == repo.auditoria[1][1]
    servicio.ejecutar(esc(valor=4.0), None, USUARIO, object())
    assert cuenta["llamadas"] == 3  # lever edit: the base projection is reused
    servicio.ejecutar(esc(valor=4.0, vista={"tipo": "facultad", "valores": ["F1"]}), None, USUARIO, object())
    assert cuenta["llamadas"] == 3  # another view scope of the same projections: aggregation only
    servicio.ejecutar(esc(valor=None, nombre="Sin palancas"), None, USUARIO, object())
    assert cuenta["llamadas"] == 3 and len(repo.auditoria) == 5


def test_cache_follows_the_loaded_package(entorno, monkeypatch):
    """A cached projection or result is reused only for the very package object it was computed from (a version is immutable once loaded)."""
    estado, _ = entorno
    cuenta = contar_proyecciones(monkeypatch)
    antes = servicio.ejecutar(esc(), None, USUARIO, object())
    estado["paquete"] = paquete_ucn(semilla=1)
    despues = servicio.ejecutar(esc(), None, USUARIO, object())
    assert cuenta["llamadas"] == 4 and despues.base.matricula_activa[0].esperado != antes.base.matricula_activa[0].esperado


def test_engine_runs_are_serialized_process_wide(entorno, monkeypatch):
    cuenta = contar_proyecciones(monkeypatch, demora=0.05)
    errores = []

    def correr(semilla):
        try:
            servicio.ejecutar(esc(semilla=semilla, realizaciones=20), None, USUARIO, object())
        except Exception as exc:  # noqa: BLE001 - surfaced by the assertion below
            errores.append(exc)

    hilos = [threading.Thread(target=correr, args=(s,)) for s in (1, 2, 3)]
    for h in hilos:
        h.start()
    for h in hilos:
        h.join()
    assert not errores and cuenta["llamadas"] == 6 and cuenta["max_activas"] == 1


def test_cancelled_run_is_neither_computed_nor_audited(entorno, monkeypatch):
    _, repo = entorno
    cuenta = contar_proyecciones(monkeypatch)
    with pytest.raises(servicio.EjecucionCancelada):
        servicio.ejecutar(esc(), None, USUARIO, object(), cancelada=lambda: True)
    assert cuenta["llamadas"] == 0 and repo.auditoria == []
    servicio.ejecutar(esc(), None, USUARIO, object(), cancelada=lambda: False)
    assert cuenta["llamadas"] == 2 and len(repo.auditoria) == 1


@pytest.mark.skipif(os.environ.get("QUANTUM_SKIP_PERF") == "1", reason="performance test disabled with QUANTUM_SKIP_PERF=1")
def test_ucn_run_through_the_service_under_two_seconds(entorno):
    """Spec §6.1 measured on the request path (base + scenario, aggregation, bands, audit), UCN-sized package, 15 years, 500 realizations."""
    servicio.ejecutar(esc(horizonte=1, realizaciones=20, semilla=99), None, USUARIO, object())  # warm-up (thread pool)
    frio = float("inf")
    for _ in range(3):  # best of three cold runs: the machine running the suite adds noise
        servicio.limpiar_caches()
        inicio = time.perf_counter()
        servicio.ejecutar(esc(horizonte=15, realizaciones=500, semilla=1), None, USUARIO, object())
        frio = min(frio, time.perf_counter() - inicio)
    inicio = time.perf_counter()
    servicio.ejecutar(esc(horizonte=15, realizaciones=500, semilla=1, valor=4.0), None, USUARIO, object())
    edicion = time.perf_counter() - inicio
    inicio = time.perf_counter()
    servicio.ejecutar(esc(horizonte=15, realizaciones=500, semilla=1, valor=4.0), None, USUARIO, object())
    repetida = time.perf_counter() - inicio
    print(f"\nservicio.ejecutar UCN 80 programs, H=15, R=500: cold {frio:.3f} s, lever edit {edicion:.3f} s, repeated {repetida:.3f} s")
    assert frio < 2.0 and edicion < 2.0 and repetida < 0.2
