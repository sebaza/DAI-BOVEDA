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
from app.services.simulador.quantum import datos, escenarios, nucleo, servicio, validacion
from app.services.simulador.quantum.datos import Paquete
from app.services.simulador.quantum.escenarios import EscenariosEnMemoria
from app.services.simulador.quantum.motor import Ajustes, DatosMotor, agregar, proyectar, semestres_del_horizonte, sortear_tasas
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
    monkeypatch.setattr(datos, "cargar_finanzas", lambda conn, motor: None)
    monkeypatch.setattr(datos, "cargar_costos", lambda conn, motor: None)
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
    """Wraps the engine as the service calls it: number of calls and the largest number of runs in flight at once. The deterministic reference run
    with intake growth (D149, zero realizations) is not counted as a call, but it does count as a run in flight."""
    original = nucleo.proyectar
    cuenta = {"llamadas": 0, "activas": 0, "max_activas": 0}
    candado = threading.Lock()

    def envuelta(*args, **kwargs):
        with candado:
            cuenta["llamadas"] += 0 if args[3] == 0 else 1
            cuenta["activas"] += 1
            cuenta["max_activas"] = max(cuenta["max_activas"], cuenta["activas"])
        try:
            time.sleep(demora)
            return original(*args, **kwargs)
        finally:
            with candado:
                cuenta["activas"] -= 1

    monkeypatch.setattr(nucleo, "proyectar", envuelta)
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
    b, s = agregar(proyectar(motor, aj_b, 11, 60, 3), idx), agregar(proyectar(motor, aj_e, 11, 60, 3), idx)
    for nombre in SERIES:
        for servida, ref in ((r.base, b), (r.escenario, s)):
            bandas = getattr(servida, nombre)
            assert [x.esperado for x in bandas] == ref[nombre][0].tolist(), nombre
            p5, p50, p95 = np.percentile(ref[nombre][1:], [5, 50, 95], axis=0)
            assert [x.p5 for x in bandas] == p5.tolist() and [x.p50 for x in bandas] == p50.tolist() and [x.p95 for x in bandas] == p95.tolist()
        assert [x.esperado for x in getattr(r.diferencia, nombre)] == (s[nombre][0] - b[nombre][0]).tolist(), nombre


def test_the_only_projected_year_adds_up_its_two_semesters(entorno):
    """H = 1: 2027 holds 202710 and 202720, so each served flow of 2027 is the sum of the events of both semesters; the annual stock (survivors
    of each AAAA10 step) is bitwise the one of the former two-semester run, in the expectation and in every band."""
    estado, _ = entorno
    e = esc(horizonte=1, realizaciones=30, semilla=5, valor=None)
    r = servicio.ejecutar(e, None, USUARIO, object())
    motor = estado["paquete"].motor
    aj, _ = resolver(e, motor, {}, estado["paquete"].ingresos_base)
    assert aj.mult.shape[0] == semestres_del_horizonte(1) == 3
    proy = proyectar(motor, aj, 3, 30, 5, semestral="esperanza")
    assert proy.periodos == ["202620", "202710", "202720"] and r.periodos_por_anio == [["202620"], ["202710", "202720"]]
    for nombre in ("ingresos", "egresos", "eliminacion", "dejo_ucn"):  # UCN scope: transfers are internal and net to zero
        por_semestre = proy.semestral[nombre][0].sum(-1)
        assert getattr(r.base, nombre)[1].esperado == pytest.approx(por_semestre[1] + por_semestre[2]), nombre
        assert getattr(r.base, nombre)[0].esperado == pytest.approx(por_semestre[0]), nombre
    viejo = agregar(proyectar(motor, Ajustes(ingresos=aj.ingresos, mult=aj.mult[:2]), 2, 30, 5), range(len(motor.programas)))
    p5, p50, p95 = np.percentile(viejo["matricula_activa"][1:], [5, 50, 95], axis=0)
    assert [b.esperado for b in r.base.matricula_activa] == viejo["matricula_activa"][0].tolist()
    assert [(b.p5, b.p50, b.p95) for b in r.base.matricula_activa] == list(zip(p5.tolist(), p50.tolist(), p95.tolist()))


def test_cumulative_flows_add_up_every_semester_of_the_projected_years(entorno):
    """H = 10: every projected year lists its two semesters, so the served 2027 .. 2036 totals are the sum of the 20 semesters 202710 .. 203620
    (only the cut year 2026 keeps one semester)."""
    estado, _ = entorno
    e = esc(horizonte=10, realizaciones=20, semilla=2, valor=3.0)
    r = servicio.ejecutar(e, None, USUARIO, object())
    assert r.periodos_por_anio[0] == ["202620"]
    assert all(p == [f"{a}10", f"{a}20"] for a, p in zip(r.anios[1:], r.periodos_por_anio[1:]))
    motor, base = estado["paquete"].motor, estado["paquete"].ingresos_base
    aj_e, _ = resolver(e, motor, {}, base)
    aj_b, _ = resolver(e.model_copy(update={"palancas": []}), motor, {}, base)
    sem_b = proyectar(motor, aj_b, 21, 0, 2, semestral="esperanza").semestral
    sem_e = proyectar(motor, aj_e, 21, 0, 2, semestral="esperanza").semestral
    assert sum(b.esperado for b in r.base.egresos[1:]) == pytest.approx(sem_b["egresos"][0, 1:].sum())
    for nombre in ("egresos", "eliminacion", "dejo_ucn"):  # flows that the UCN scope does not net (transfers are internal)
        assert r.acumulado[nombre] == pytest.approx((sem_e[nombre][0, 1:] - sem_b[nombre][0, 1:]).sum()), nombre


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
    """Spec §6.1 on the request path (base + scenario, aggregation, bands, audit): the spec case, a UCN-like package of 61 programs (the
    programs of the current data version), 10 years (21 semesters) and 500 realizations."""
    estado, _ = entorno
    estado["paquete"] = paquete_ucn(p=61)
    servicio.ejecutar(esc(horizonte=1, realizaciones=20, semilla=99), None, USUARIO, object())  # warm-up (thread pool)
    frio = float("inf")
    for _ in range(3):  # best of three cold runs: the machine running the suite adds noise
        servicio.limpiar_caches()
        inicio = time.perf_counter()
        servicio.ejecutar(esc(horizonte=10, realizaciones=500, semilla=1), None, USUARIO, object())
        frio = min(frio, time.perf_counter() - inicio)
    inicio = time.perf_counter()
    servicio.ejecutar(esc(horizonte=10, realizaciones=500, semilla=1, valor=4.0), None, USUARIO, object())
    edicion = time.perf_counter() - inicio
    inicio = time.perf_counter()
    servicio.ejecutar(esc(horizonte=10, realizaciones=500, semilla=1, valor=4.0), None, USUARIO, object())
    repetida = time.perf_counter() - inicio
    print(f"\nservicio.ejecutar UCN-like 61 programs, H=10, R=500: cold {frio:.3f} s, lever edit {edicion:.3f} s, repeated {repetida:.3f} s")
    assert frio < 2.0 and edicion < 2.0 and repetida < 0.2


# ------------------------------------------------------------------------------------------------------ radiography (D135)
def test_radiography_is_part_of_the_run_and_does_not_change_the_enrollment_numbers(entorno, monkeypatch):
    """Same seed, same inputs: every served number but the new block is identical with and without it."""
    e = esc(horizonte=5, realizaciones=60, semilla=3, valor=3.0)
    con = servicio.ejecutar(e, None, USUARIO, object())
    assert con.radiografia is not None and con.version_motor == "1.10.0"
    assert con.radiografia.anio_referencia == con.anios[-1] == 2031
    servicio.limpiar_caches()
    monkeypatch.setattr(nucleo.radiografia, "calcular", lambda *a, **k: None)
    sin = servicio.ejecutar(e, None, USUARIO, object())
    assert sin.radiografia is None
    assert con.model_dump(exclude={"radiografia"}) == sin.model_dump(exclude={"radiografia"})


def test_radiography_uses_the_run_draws_the_view_scope_and_is_cached_and_audited(entorno, monkeypatch):
    estado, repo = entorno
    e = esc(horizonte=3, realizaciones=40, semilla=5, valor=4.0, vista={"tipo": "facultad", "valores": ["F1"]})
    r = servicio.ejecutar(e, None, USUARIO, object())
    motor = estado["paquete"].motor
    idx = np.array([i for i, f in enumerate(motor.facultad) if f == "F1"])
    aj_e, _ = resolver(e, motor, {}, estado["paquete"].ingresos_base)
    aj_b, _ = resolver(e.model_copy(update={"palancas": []}), motor, {}, estado["paquete"].ingresos_base)
    de_nuevo = nucleo.radiografia.calcular(motor, aj_b, aj_e, idx, e, sortear_tasas(motor, 40, 5))
    assert r.radiografia == de_nuevo and r.radiografia.carreras == len(idx)
    assert r.radiografia.duracion_nominal is None
    again = servicio.ejecutar(e, None, USUARIO, object())
    assert again.radiografia == r.radiografia and len(repo.auditoria) == 2


def test_radiography_survives_a_cold_draws_cache(entorno):
    """The parameter draws are cached for the engine run; a hit of the projection cache with evicted draws still gets the same band."""
    e = esc(horizonte=3, realizaciones=30, semilla=8, valor=2.0)
    primero = servicio.ejecutar(e, None, USUARIO, object())
    servicio._TASAS.limpiar()
    servicio._RESULTADOS.limpiar()
    segundo = servicio.ejecutar(e, None, USUARIO, object())
    assert segundo.radiografia == primero.radiografia
