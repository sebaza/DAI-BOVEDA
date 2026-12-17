"""DAI Quantum cohort engine (``services/simulador/quantum/motor.py``): pure numpy, no I/O.

Stock semantics: ``stock[p, j - 1]`` is the number of people at risk in slot ``j`` at the start of the semester after the cut. One step is one
semester: each slot's events are drawn with that slot's probabilities (``EVENTOS`` order), survivors move to ``j + 1`` and the last slot keeps its
survivors. Index 0 of every output is the deterministic expectation; indices ``1..R`` are seeded Monte Carlo realizations.
"""
from __future__ import annotations

import os
import time

import numpy as np
import pytest

from app.services.simulador.quantum import motor
from app.services.simulador.quantum.motor import EVENTOS, Ajustes, DatosMotor, agregar, proyectar, semestres_del_horizonte

SERIES = ("matricula_activa", "ingresos", "traslados_entrantes", "egresos", "titulados", "cambio_programa", "eliminacion", "dejo_ucn")
COHORTES = ("cohortes_activos", "cohortes_egresos", "cohortes_titulados")
FLUJOS_SEM = ("ingresos", "traslados_entrantes", "egresos", "cambio_programa", "eliminacion", "dejo_ucn")


def hacer_datos(stock, alfa, destinos=None, rezago=None, prop_titulo=None, corte="202610"):
    stock = np.asarray(stock, dtype=float)
    p, j = stock.shape
    alfa = np.broadcast_to(np.asarray(alfa, dtype=float), (p, j, 5)).copy()
    if destinos is None:
        destinos = np.zeros((p, p + 1))
        destinos[:, -1] = 1.0
    if rezago is None:
        rezago = np.zeros((p, 1))
        rezago[:, 0] = 1.0
    if prop_titulo is None:
        prop_titulo = np.zeros(p)
    return DatosMotor(
        programas=tuple(f"P{i}" for i in range(p)), facultad=tuple("F" for _ in range(p)), sede=tuple("S" for _ in range(p)),
        duracion_nominal=np.full(p, 10.0), alfa=alfa, stock=stock, destinos=np.asarray(destinos, dtype=float),
        rezago=np.asarray(rezago, dtype=float), prop_titulo=np.asarray(prop_titulo, dtype=float), corte=corte)


def hacer_ajustes(datos, semestres, ingresos=None, mult=None):
    p, j = datos.stock.shape
    a = semestres // 2 + 1
    if ingresos is None:
        ingresos = np.zeros((a, p))
    if mult is None:
        mult = np.ones((semestres, p, j, 5))
    return Ajustes(ingresos=np.asarray(ingresos, dtype=float), mult=np.asarray(mult, dtype=float))


def sistema_aleatorio(semilla=7, p=4, j=5, semestres=6):
    """A small system with entrants, transfers in and out of scope, graduation and varied rates."""
    rng = np.random.default_rng(semilla)
    medias = rng.dirichlet([1.0, 0.5, 0.7, 0.8, 12.0], size=(p, j))
    alfa = medias * rng.uniform(20, 200, size=(p, j, 1))
    destinos = rng.dirichlet(np.ones(p + 1), size=p)
    rezago = rng.dirichlet(np.ones(3), size=p)
    datos = hacer_datos(rng.integers(0, 60, size=(p, j)), alfa, destinos=destinos, rezago=rezago, prop_titulo=rng.uniform(0.5, 1.0, p))
    a = semestres // 2 + 1
    ingresos = rng.uniform(5, 40, size=(a, p))
    mult = rng.uniform(0.5, 1.5, size=(semestres, p, j, 5))
    return datos, hacer_ajustes(datos, semestres, ingresos=ingresos, mult=mult)


def test_events_order_and_version():
    assert EVENTOS == ("egreso", "cambio_programa", "eliminacion", "dejo_ucn", "sigue")
    assert motor.VERSION_MOTOR == "1.10.0"


@pytest.mark.parametrize("horizonte", [1, 3, 5, 10, 15])
def test_every_projected_year_holds_both_semesters(horizonte):
    """A horizon of H years runs 2H + 1 semesters from 202620: the cut year keeps only 202620 and every projected year 2027 .. 2026 + H holds
    its AAAA10 and its AAAA20 (spec: a year's flows add up its two semesters)."""
    semestres = semestres_del_horizonte(horizonte)
    assert semestres == 2 * horizonte + 1
    datos = hacer_datos([[50, 30]], np.array([0.1, 0.05, 0.05, 0.05, 0.75]) * 500)
    proy = proyectar(datos, hacer_ajustes(datos, semestres), semestres=semestres, realizaciones=0, semilla=1)
    assert proy.anios == list(range(2026, 2027 + horizonte))
    assert proy.periodos[0] == "202620" and proy.periodos[-2:] == [f"{2026 + horizonte}10", f"{2026 + horizonte}20"]
    por_anio = {}
    for periodo in proy.periodos:
        por_anio.setdefault(int(periodo[:4]), []).append(periodo)
    assert por_anio[2026] == ["202620"] and all(por_anio[a] == [f"{a}10", f"{a}20"] for a in proy.anios[1:])


def test_one_more_semester_keeps_the_annual_stock_and_completes_the_last_year():
    """Running the AAAA20 of the last year changes nothing before it (same draws, every realization): the annual stock (survivors of each
    AAAA10 step) and the flows of earlier years stay bitwise; the last year's flows gain exactly that semester's events."""
    datos, ajustes = sistema_aleatorio(semestres=7)
    corto = Ajustes(ingresos=ajustes.ingresos, mult=ajustes.mult[:6])
    a = proyectar(datos, corto, semestres=6, realizaciones=40, semilla=9, semestral=True)
    b = proyectar(datos, ajustes, semestres=7, realizaciones=40, semilla=9, semestral=True)
    assert a.anios == b.anios and b.periodos[-1] == "202920"
    assert np.array_equal(a.matricula_activa, b.matricula_activa)
    for nombre in ("egresos", "cambio_programa", "eliminacion", "dejo_ucn", "traslados_entrantes", "ingresos"):
        x, y = getattr(a, nombre), getattr(b, nombre)
        assert np.array_equal(x[:, :-1], y[:, :-1]), nombre
        assert np.allclose(y[:, -1], x[:, -1] + b.semestral[nombre][:, -1]), nombre
    assert np.all(b.egresos[0, -1] > a.egresos[0, -1])


def por_arista(proy, n_programas):
    """One-hot ``(E, P)`` origin matrix and ``(E, P)`` in-scope destination matrix of ``proy.aristas``."""
    origen = np.zeros((len(proy.aristas), n_programas))
    destino = np.zeros((len(proy.aristas), n_programas))
    origen[np.arange(len(proy.aristas)), proy.aristas[:, 0]] = 1.0
    dentro = proy.aristas[:, 1] < n_programas
    destino[np.flatnonzero(dentro), proy.aristas[dentro, 1]] = 1.0
    return origen, destino


def test_expectation_matches_hand_computed_two_slot_example():
    # p1 = [.1, 0, 0, .2, .7] (j = 1), p2 = [.5, 0, 0, .1, .4] (j = 2, also the tail); stock [100, 0]; no entrants; out-of-scope destinations.
    alfa = np.array([[[0.1, 0, 0, 0.2, 0.7], [0.5, 0, 0, 0.1, 0.4]]]) * 1000
    datos = hacer_datos([[100, 0]], alfa)
    proy = proyectar(datos, hacer_ajustes(datos, 2), semestres=2, realizaciones=0, semilla=1, semestral=True)
    sem = proy.semestral
    assert proy.periodos == ["202620", "202710"]
    assert np.allclose([sem["egresos"][0, 0, 0], sem["dejo_ucn"][0, 0, 0], sem["stock"][0, 1, 0]], [10.0, 20.0, 70.0])
    assert np.allclose([sem["egresos"][0, 1, 0], sem["dejo_ucn"][0, 1, 0], sem["stock"][0, 2, 0]], [35.0, 7.0, 28.0])
    assert np.allclose(sem["eliminacion"][0], 0.0) and np.allclose(sem["cambio_programa"][0], 0.0)
    # Annual view: 2026 = initial stock and the flows of 202620; 2027 = stock after the step of 202710 and its flows.
    assert proy.anios == [2026, 2027]
    assert np.allclose(proy.matricula_activa[0, :, 0], [100.0, 28.0])
    assert np.allclose(proy.egresos[0, :, 0], [10.0, 35.0])
    assert np.allclose(proy.dejo_ucn[0, :, 0], [20.0, 7.0])


def test_calendar_and_annual_stock_follow_the_semester_steps():
    datos, ajustes = sistema_aleatorio(semestres=6)
    proy = proyectar(datos, ajustes, semestres=6, realizaciones=5, semilla=3, semestral=True)
    assert proy.anios == [2026, 2027, 2028, 2029]
    assert proy.periodos == ["202620", "202710", "202720", "202810", "202820", "202910"]
    stock = proy.semestral["stock"]
    assert stock.shape == (6, 7, 4)
    assert np.allclose(proy.matricula_activa[:, 0], np.broadcast_to(datos.stock.sum(1), (6, 4)))
    for a in (1, 2, 3):  # after the step of semester a10 (index 2a - 1) = stock carried into index 2a
        assert np.allclose(proy.matricula_activa[:, a], stock[:, 2 * a])
    for nombre in FLUJOS_SEM:
        sem = proy.semestral[nombre]
        assert np.allclose(getattr(proy, nombre)[:, 0], sem[:, 0])
        for a in (1, 2):
            assert np.allclose(getattr(proy, nombre)[:, a], sem[:, 2 * a - 1] + sem[:, 2 * a])
        assert np.allclose(getattr(proy, nombre)[:, 3], sem[:, 5])


def test_conservation_every_semester_and_program():
    datos, ajustes = sistema_aleatorio(semestres=8)
    proy = proyectar(datos, ajustes, semestres=8, realizaciones=30, semilla=11, semestral=True)
    s = proy.semestral
    lhs = s["stock"][:, 1:]
    rhs = (s["stock"][:, :-1] + s["ingresos"] + s["traslados_entrantes"] - s["egresos"] - s["cambio_programa"] - s["eliminacion"]
           - s["dejo_ucn"])
    assert np.allclose(lhs, rhs, atol=1e-9)
    assert np.array_equal(lhs[1:], rhs[1:])  # realizations move integers: exact


def test_transfers_net_zero_at_ucn():
    datos, ajustes = sistema_aleatorio(semestres=8)
    proy = proyectar(datos, ajustes, semestres=8, realizaciones=30, semilla=5, semestral=True)
    p = len(datos.programas)
    flujo = proy.flujo_traslados
    assert flujo.dtype == np.float64 and flujo.shape == (31, 5, len(proy.aristas))
    origen, destino = por_arista(proy, p)
    assert np.allclose(flujo[0] @ origen, proy.cambio_programa[0], rtol=0, atol=1e-9)
    assert np.allclose(flujo[0] @ destino, proy.traslados_entrantes[0], rtol=0, atol=1e-9)
    assert np.array_equal(flujo[1:] @ origen, proy.cambio_programa[1:])
    assert np.array_equal(flujo[1:] @ destino, proy.traslados_entrantes[1:])
    assert (flujo @ destino).sum() > 0
    # At UCN level the internal transfers cancel: the stock only moves with entrants, graduations, exits and out-of-scope transfers.
    s = proy.semestral
    total = s["stock"].sum(-1)
    fuera = s["cambio_programa"].sum(-1) - s["traslados_entrantes"].sum(-1)
    assert np.all(fuera >= -1e-9)
    esperado = total[:, :-1] + (s["ingresos"] - s["egresos"] - s["eliminacion"] - s["dejo_ucn"]).sum(-1) - fuera
    assert np.allclose(total[:, 1:], esperado, atol=1e-9)
    ucn = agregar(proy, range(p))
    fuera_anual = flujo[..., proy.aristas[:, 1] == p].sum(-1)
    assert np.allclose(ucn["traslados_entrantes"][0], 0.0, rtol=0, atol=1e-9)
    assert np.allclose(ucn["cambio_programa"][0], fuera_anual[0], rtol=0, atol=1e-9)
    assert np.array_equal(ucn["traslados_entrantes"][1:], np.zeros_like(ucn["traslados_entrantes"][1:]))
    assert np.array_equal(ucn["cambio_programa"][1:], fuera_anual[1:])


def test_transfer_to_out_of_scope_program_is_not_reentered():
    alfa = np.array([0.0, 0.2, 0.0, 0.0, 0.8]) * 500
    destinos = np.array([[0.0, 0.0, 1.0], [0.0, 0.0, 1.0]])
    datos = hacer_datos([[100, 50], [80, 0]], alfa, destinos=destinos)
    proy = proyectar(datos, hacer_ajustes(datos, 4), semestres=4, realizaciones=20, semilla=2, semestral=True)
    assert np.all(proy.traslados_entrantes == 0)
    assert proy.cambio_programa[0].sum() > 0 and proy.cambio_programa[1:].sum() > 0
    assert proy.aristas.tolist() == [[0, 2], [1, 2]]
    assert np.allclose(proy.flujo_traslados, proy.cambio_programa, rtol=0, atol=1e-9)
    assert np.allclose(proy.semestral["stock"][0, :, :].sum(-1), 230 * 0.8 ** np.arange(5))


def test_scope_nets_internal_transfers():
    alfa = np.array([0.05, 0.2, 0.05, 0.05, 0.65]) * 1000
    destinos = np.array([[0.0, 0.5, 0.25, 0.25], [0.0, 0.0, 0.0, 1.0], [1.0, 0.0, 0.0, 0.0]])
    datos = hacer_datos([[100, 40], [60, 20], [30, 10]], alfa, destinos=destinos)
    proy = proyectar(datos, hacer_ajustes(datos, 4), semestres=4, realizaciones=10, semilla=9)
    assert proy.aristas.tolist() == [[0, 1], [0, 2], [0, 3], [1, 3], [2, 0]]
    alcance = agregar(proy, [0, 1])
    interno = proy.flujo_traslados[..., 0]  # the only edge with origin and destination in {0, 1}
    assert np.all(interno[0] > 0)
    assert np.allclose(alcance["cambio_programa"], proy.cambio_programa[..., [0, 1]].sum(-1) - interno, rtol=0, atol=1e-9)
    assert np.allclose(alcance["traslados_entrantes"], proy.traslados_entrantes[..., [0, 1]].sum(-1) - interno, rtol=0, atol=1e-9)
    for nombre in ("matricula_activa", "egresos", "titulados", "eliminacion", "dejo_ucn", "ingresos"):
        assert np.allclose(alcance[nombre], getattr(proy, nombre)[..., [0, 1]].sum(-1))
    solo = agregar(proy, [2])
    assert np.allclose(solo["cambio_programa"], proy.cambio_programa[..., 2], rtol=0, atol=1e-9)
    assert np.allclose(solo["traslados_entrantes"], proy.traslados_entrantes[..., 2], rtol=0, atol=1e-9)
    assert set(alcance) == set(SERIES) | set(COHORTES)
    for nombre in COHORTES:
        assert np.allclose(alcance[nombre], getattr(proy, nombre)[..., [0, 1]].sum(-1))


def test_graduation_does_not_reduce_stock_again():
    alfa = np.array([0.3, 0.0, 0.05, 0.05, 0.6]) * 500
    rezago = np.array([[0.2, 0.5, 0.3]])
    sin_titulo = hacer_datos([[50, 50, 50]], alfa, rezago=rezago, prop_titulo=[0.0])
    con_titulo = hacer_datos([[50, 50, 50]], alfa, rezago=rezago, prop_titulo=[1.0])
    a, b = (proyectar(d, hacer_ajustes(d, 6, ingresos=np.full((4, 1), 30.0)), semestres=6, realizaciones=20, semilla=4)
            for d in (sin_titulo, con_titulo))
    assert np.all(a.titulados == 0)
    assert b.titulados[0].sum() > 0 and np.all(b.titulados[1:].sum((1, 2)) > 0)
    for nombre in ("matricula_activa", "egresos", "eliminacion", "dejo_ucn", "cambio_programa"):
        assert np.array_equal(getattr(a, nombre), getattr(b, nombre))
    assert np.all(b.titulados.sum(1) <= b.egresos.sum(1) + 1e-9)


def test_titles_follow_the_lag_and_land_in_the_calendar_year_of_the_title():
    alfa = np.array([0.5, 0.0, 0.0, 0.0, 0.5]) * 1000
    datos = hacer_datos([[100]], alfa, rezago=[[0.0, 1.0]], prop_titulo=[0.8])
    proy = proyectar(datos, hacer_ajustes(datos, 4), semestres=4, realizaciones=0, semilla=1)
    # Egresses 50 (202620), 25 (202710), 12.5 (202720), 6.25 (202810); titles one semester later, 80 % of them; past the horizon is dropped.
    assert np.allclose(proy.egresos[0, :, 0], [50.0, 37.5, 6.25])
    assert np.allclose(proy.titulados[0, :, 0], [0.0, 60.0, 10.0])


def test_no_negative_quantities_with_extreme_multipliers():
    datos, _ = sistema_aleatorio(semestres=6)
    mult = np.ones((6,) + datos.alfa.shape)
    mult[..., 2:4] = 10.0
    proy = proyectar(datos, hacer_ajustes(datos, 6, ingresos=np.full((4, 4), 20.0), mult=mult), semestres=6, realizaciones=40, semilla=8,
                     semestral=True)
    assert proy.saturada.dtype == bool and proy.saturada.shape == (4,)
    assert proy.saturada.all()
    for nombre in SERIES:
        assert np.all(getattr(proy, nombre) >= 0), nombre
    assert np.all(proy.flujo_traslados >= 0)
    assert np.all(proy.semestral["stock"] >= 0)
    for nombre in COHORTES:
        assert np.all(getattr(proy, nombre) >= 0), nombre


def test_multipliers_scale_events_and_free_mass_goes_to_sigue():
    alfa = np.array([0.1, 0.0, 0.1, 0.2, 0.6]) * 1000
    datos = hacer_datos([[100]], alfa)
    mult = np.ones((1, 1, 1, 5))
    mult[..., 3] = 0.5
    mult[..., 4] = 123.0  # the sigue column is ignored and recomputed
    proy = proyectar(datos, hacer_ajustes(datos, 1, mult=mult), semestres=1, realizaciones=0, semilla=1, semestral=True)
    assert np.allclose(proy.dejo_ucn[0, 0, 0], 10.0)
    assert np.allclose(proy.eliminacion[0, 0, 0], 10.0)
    assert np.allclose(proy.semestral["stock"][0, 1, 0], 70.0)
    assert not proy.saturada.any()


def test_saturated_row_is_rescaled_proportionally():
    alfa = np.array([0.2, 0.0, 0.1, 0.1, 0.6]) * 1000
    datos = hacer_datos([[100]], alfa)
    mult = np.full((1, 1, 1, 5), 5.0)  # events 1.0, 0, 0.5, 0.5 -> sum 2 -> rescaled to .5, 0, .25, .25, sigue 0
    proy = proyectar(datos, hacer_ajustes(datos, 1, mult=mult), semestres=1, realizaciones=0, semilla=1, semestral=True)
    assert np.allclose([proy.egresos[0, 0, 0], proy.eliminacion[0, 0, 0], proy.dejo_ucn[0, 0, 0]], [50.0, 25.0, 25.0])
    assert np.allclose(proy.semestral["stock"][0, 1, 0], 0.0)
    assert proy.saturada.tolist() == [True]


def test_same_seed_same_result_bitwise():
    datos, ajustes = sistema_aleatorio(semestres=6)
    a = proyectar(datos, ajustes, semestres=6, realizaciones=70, semilla=123)
    b = proyectar(datos, ajustes, semestres=6, realizaciones=70, semilla=123)
    c = proyectar(datos, ajustes, semestres=6, realizaciones=70, semilla=124)
    for nombre in SERIES + COHORTES + ("flujo_traslados", "aristas", "saturada"):
        assert np.array_equal(getattr(a, nombre), getattr(b, nombre)), nombre
    assert a.cohortes_anios == b.cohortes_anios
    assert not np.array_equal(a.matricula_activa[1:], c.matricula_activa[1:])
    assert np.array_equal(a.matricula_activa[0], c.matricula_activa[0])


def test_parameter_draws_are_common_random_numbers(monkeypatch):
    datos, ajustes = sistema_aleatorio(semestres=6)
    otros = Ajustes(ingresos=ajustes.ingresos * 1.7, mult=ajustes.mult * 0.8)
    sorteos = []
    original = motor._sortear_parametros

    def espia(*args, **kwargs):
        sorteos.append(original(*args, **kwargs))
        return sorteos[-1]

    monkeypatch.setattr(motor, "_sortear_parametros", espia)
    proyectar(datos, ajustes, semestres=6, realizaciones=40, semilla=77)
    proyectar(datos, otros, semestres=6, realizaciones=40, semilla=77)
    assert len(sorteos) == 2 and sorteos[0].shape == (40,) + datos.alfa.shape
    assert np.array_equal(sorteos[0], sorteos[1])
    assert np.allclose(sorteos[0].sum(-1), 1.0)


def test_scenarios_differing_late_share_every_earlier_draw():
    datos, ajustes = sistema_aleatorio(semestres=6)
    ingresos = ajustes.ingresos.copy()
    ingresos[-1] *= 2.0  # only the 2029 cohort changes; it enters in 202910, the last semester
    tarde = Ajustes(ingresos=ingresos, mult=ajustes.mult)
    a = proyectar(datos, ajustes, semestres=6, realizaciones=50, semilla=31)
    b = proyectar(datos, tarde, semestres=6, realizaciones=50, semilla=31)
    for nombre in SERIES:
        assert np.array_equal(getattr(a, nombre)[:, :3], getattr(b, nombre)[:, :3]), nombre
    assert not np.array_equal(a.matricula_activa[:, 3], b.matricula_activa[:, 3])


def test_new_cohort_enters_only_in_first_semester_of_year():
    alfa = np.array([0.0, 0.0, 0.0, 0.1, 0.9]) * 1000
    datos = hacer_datos([[0, 0, 0]], alfa)
    ingresos = np.array([[999.0], [40.0], [50.5], [60.0]])  # 2026 is unused: that cohort is already in the stock
    proy = proyectar(datos, hacer_ajustes(datos, 6, ingresos=ingresos), semestres=6, realizaciones=30, semilla=6, semestral=True)
    sem = proy.semestral["ingresos"]
    es_10 = np.array([p.endswith("10") for p in proy.periodos])
    assert np.all(sem[:, ~es_10] == 0)
    assert np.allclose(sem[0, es_10, 0], [40.0, 50.5, 60.0])
    assert np.allclose(proy.ingresos[0, :, 0], [0.0, 40.0, 50.5, 60.0])
    assert np.allclose(proy.matricula_activa[0, 0, 0], 0.0)
    mc = proy.ingresos[1:, 2, 0]
    assert np.array_equal(mc, np.round(mc)) and set(np.unique(mc)) <= {50.0, 51.0}  # fractional entrants rounded stochastically
    assert np.allclose(proy.matricula_activa[0, 1, 0], 40.0 * 0.9)


def test_realizations_are_integer_and_center_on_the_expectation():
    datos, ajustes = sistema_aleatorio(semestres=6)
    datos = hacer_datos(datos.stock * 20, datos.alfa * 1e5, destinos=datos.destinos, rezago=datos.rezago, prop_titulo=datos.prop_titulo)
    ajustes = Ajustes(ingresos=ajustes.ingresos * 20, mult=ajustes.mult)
    proy = proyectar(datos, ajustes, semestres=6, realizaciones=300, semilla=13)
    for nombre in ("matricula_activa", "ingresos", "egresos", "cambio_programa", "eliminacion", "dejo_ucn", "traslados_entrantes"):
        mc = getattr(proy, nombre)[1:]
        assert np.array_equal(mc, np.round(mc)), nombre
    det, media = proy.matricula_activa[0].sum(-1), proy.matricula_activa[1:].sum(-1).mean(0)
    assert np.allclose(media, det, rtol=0.01)


def test_parameter_uncertainty_widens_the_range():
    alfa = np.array([0.05, 0.0, 0.05, 0.1, 0.8])
    estrecha = hacer_datos([[300, 200, 100]], alfa * 1e5)
    ancha = hacer_datos([[300, 200, 100]], alfa * 20)
    rangos = []
    for d in (estrecha, ancha):
        proy = proyectar(d, hacer_ajustes(d, 6), semestres=6, realizaciones=300, semilla=21)
        rangos.append(np.ptp(np.percentile(proy.matricula_activa[1:, -1, 0], [5, 95])))
    assert rangos[1] > 1.5 * rangos[0]


def test_cohort_matrix_maps_slots_to_entry_years():
    # At-risk semantics: slot j's first semester (slot 1) was the cut period minus (j - 2) semesters; an AAAA20 slot-1 period counts as AAAA+1.
    # j=1 -> 202620 -> 2027, j=2 -> 202610 -> 2026, j=3 -> 202520 -> 2026, j=4 -> 202510 -> 2025.
    alfa = np.array([0.0, 0.0, 0.0, 0.0, 1.0]) * 1000
    datos = hacer_datos([[1, 2, 4, 8]], alfa)
    proy = proyectar(datos, hacer_ajustes(datos, 2, ingresos=np.array([[0.0], [5.0]])), semestres=2, realizaciones=3, semilla=1)
    # 2028 is the cohort of transferees moved in 202710 (they arrive in 202720); none here.
    assert proy.cohortes_anios == [2025, 2026, 2027, 2028]
    assert proy.cohortes_activos.shape == (4, 2, 1)
    assert np.allclose(proy.cohortes_activos[:, 0, 0], [8.0, 6.0, 1.0, 0.0])
    assert np.allclose(proy.cohortes_activos[:, 1, 0], [8.0, 6.0, 6.0, 0.0])  # the 2027 cohort enters in 202710
    assert np.allclose(proy.cohortes_activos.sum(0), proy.matricula_activa[0])


def test_transferees_join_the_cohort_of_their_arrival_semester_like_the_cut_stock():
    alfa = np.array([[[0.0, 0.1, 0.0, 0.0, 0.9]] * 2, [[0.0, 0.0, 0.0, 0.0, 1.0]] * 2]) * 1000
    destinos = np.array([[0.0, 1.0, 0.0], [0.0, 0.0, 1.0]])
    datos = hacer_datos([[0, 100], [0, 0]], alfa, destinos=destinos)
    proy = proyectar(datos, hacer_ajustes(datos, 2), semestres=2, realizaciones=0, semilla=1)
    # 202620: 10 leave program 0 and arrive at 202710 -> cohort 2027; 202710: 9 more arrive at 202720 -> cohort 2028 (AAAA20 -> AAAA+1).
    assert proy.cohortes_anios == [2026, 2027, 2028]
    assert np.allclose(proy.cohortes_activos[:, 0], [[100.0, 0.0], [0.0, 0.0], [0.0, 0.0]])
    assert np.allclose(proy.cohortes_activos[:, 1], [[81.0, 0.0], [0.0, 10.0], [0.0, 9.0]])
    assert np.allclose(proy.matricula_activa[0, 1], [81.0, 19.0])
    assert np.allclose(proy.traslados_entrantes[0, :, 1], [10.0, 9.0])


def test_cohort_outputs_by_program_add_up_and_can_be_scoped():
    datos, ajustes = sistema_aleatorio(semestres=8)
    proy = proyectar(datos, ajustes, semestres=8, realizaciones=4, semilla=3)
    c, a, p = len(proy.cohortes_anios), len(proy.anios), len(datos.programas)
    assert not hasattr(proy, "cohortes")
    for nombre, serie in (("cohortes_activos", "matricula_activa"), ("cohortes_egresos", "egresos"), ("cohortes_titulados", "titulados")):
        cohorte = getattr(proy, nombre)
        assert cohorte.shape == (c, a, p) and np.all(cohorte >= 0)
        assert np.allclose(cohorte.sum(0), getattr(proy, serie)[0], rtol=0, atol=1e-9), nombre
        alcance = agregar(proy, [1, 3])[nombre]
        assert alcance.shape == (c, a)
        assert np.allclose(alcance, cohorte[..., [1, 3]].sum(-1))
    assert proy.cohortes_egresos.sum() > 0 and proy.cohortes_titulados.sum() > 0


def test_titles_by_cohort_follow_the_egresses_of_that_cohort():
    alfa = np.array([0.5, 0.0, 0.0, 0.0, 0.5]) * 1000
    datos = hacer_datos([[0, 100]], alfa, rezago=[[0.0, 1.0]], prop_titulo=[0.8])
    proy = proyectar(datos, hacer_ajustes(datos, 4, ingresos=np.array([[0.0], [40.0], [0.0]])), semestres=4, realizaciones=0, semilla=1)
    # Cohort 2026 (slot 2): egresses 50 (2026), 25 + 12.5 (2027), 6.25 (2028). Cohort 2027 (40 in 202710): 20 (2027), 10 (2027), 5 (2028).
    k26, k27 = proy.cohortes_anios.index(2026), proy.cohortes_anios.index(2027)
    assert np.allclose(proy.cohortes_egresos[k26, :, 0], [50.0, 37.5, 6.25])
    assert np.allclose(proy.cohortes_egresos[k27, :, 0], [0.0, 30.0, 5.0])
    # Titles one semester later at 80 %: cohort 2026 -> 2027: 40 + 20, 2028: 10; cohort 2027 -> 2027: 16, 2028: 8.
    assert np.allclose(proy.cohortes_titulados[k26, :, 0], [0.0, 60.0, 10.0])
    assert np.allclose(proy.cohortes_titulados[k27, :, 0], [0.0, 16.0, 8.0])


def test_edges_are_the_non_zero_destinations():
    destinos = np.array([[0.0, 0.7, 0.0, 0.3], [0.2, 0.0, 0.0, 0.8], [0.0, 0.0, 0.0, 0.0]])
    datos = hacer_datos([[10, 10], [10, 10], [10, 10]], np.array([0.0, 0.3, 0.0, 0.0, 0.7]) * 100, destinos=destinos)
    proy = proyectar(datos, hacer_ajustes(datos, 2), semestres=2, realizaciones=5, semilla=1)
    # A row with no destination sends every transfer out of scope (column P = 3).
    assert proy.aristas.tolist() == [[0, 1], [0, 3], [1, 0], [1, 3], [2, 3]]
    assert np.issubdtype(proy.aristas.dtype, np.integer)
    assert proy.flujo_traslados.shape == (6, 2, 5)


def test_thread_count_does_not_change_results(monkeypatch):
    datos, ajustes = sistema_aleatorio(semestres=6)
    monkeypatch.setenv("QUANTUM_HILOS", "1")
    uno = proyectar(datos, ajustes, semestres=6, realizaciones=70, semilla=5)
    monkeypatch.setenv("QUANTUM_HILOS", "4")
    cuatro = proyectar(datos, ajustes, semestres=6, realizaciones=70, semilla=5)
    assert motor._hilos() == 4
    monkeypatch.setenv("QUANTUM_HILOS", "no-es-numero")
    assert motor._hilos() == max(1, min(8, os.cpu_count() or 1))
    monkeypatch.delenv("QUANTUM_HILOS")
    assert motor._hilos() == max(1, min(8, os.cpu_count() or 1))
    for nombre in SERIES + ("flujo_traslados",):
        assert np.array_equal(getattr(uno, nombre), getattr(cuatro, nombre)), nombre


def test_whole_float_counts_are_accepted_and_others_rejected():
    datos, ajustes = sistema_aleatorio(semestres=4)
    entero = proyectar(datos, ajustes, semestres=4, realizaciones=3, semilla=2)
    flotante = proyectar(datos, ajustes, semestres=4.0, realizaciones=3.0, semilla=2)
    assert flotante.periodos == entero.periodos
    assert np.array_equal(flotante.matricula_activa, entero.matricula_activa)
    for semestres, realizaciones, semilla in ((4.5, 3, 2), (4, 2.5, 2), ("4", 3, 2), (4, None, 2), (4, 3, 2.5), (4, 3, -1)):
        with pytest.raises(ValueError):
            proyectar(datos, ajustes, semestres=semestres, realizaciones=realizaciones, semilla=semilla)


def test_zero_realizations_returns_only_the_expectation():
    datos, ajustes = sistema_aleatorio(semestres=4)
    proy = proyectar(datos, ajustes, semestres=4, realizaciones=0, semilla=1)
    assert proy.matricula_activa.shape == (1, 3, 4)
    assert proy.flujo_traslados.shape == (1, 3, len(proy.aristas))
    assert proy.semestral is None


@pytest.mark.parametrize("cambio", ["stock", "alfa", "destinos", "ingresos", "mult", "corte", "semestres", "negativo"])
def test_invalid_inputs_are_rejected(cambio):
    datos, ajustes = sistema_aleatorio(semestres=4)
    semestres = 4
    if cambio == "stock":
        datos = DatosMotor(**{**datos.__dict__, "stock": np.zeros((3, 5))})
    elif cambio == "alfa":
        datos = DatosMotor(**{**datos.__dict__, "alfa": datos.alfa[..., :4]})
    elif cambio == "destinos":
        datos = DatosMotor(**{**datos.__dict__, "destinos": datos.destinos[:, :-1]})
    elif cambio == "ingresos":
        ajustes = Ajustes(ingresos=ajustes.ingresos[:-1], mult=ajustes.mult)
    elif cambio == "mult":
        ajustes = Ajustes(ingresos=ajustes.ingresos, mult=ajustes.mult[:-1])
    elif cambio == "corte":
        datos = DatosMotor(**{**datos.__dict__, "corte": "202620"})
    elif cambio == "semestres":
        semestres = 0
    elif cambio == "negativo":
        ajustes = Ajustes(ingresos=-ajustes.ingresos, mult=ajustes.mult)
    with pytest.raises(ValueError):
        proyectar(datos, ajustes, semestres=semestres, realizaciones=2, semilla=1)


def sistema_ucn(semilla=0, p=80, j=20, semestres=30):
    """UCN-sized system: ~35,000 people at risk spread over 80 programs and 20 slots, sparse transfer destinations."""
    rng = np.random.default_rng(semilla)
    stock = np.round(rng.uniform(0.3, 1.7, (p, 1)) * np.linspace(40, 2, j))
    medias = rng.dirichlet([0.6, 0.3, 0.5, 0.8, 14.0], size=(p, j))
    alfa = medias * rng.uniform(30, 400, size=(p, j, 1))
    destinos = np.zeros((p, p + 1))
    for i in range(p):
        destinos[i, rng.choice(p, 3, replace=False)] = rng.dirichlet(np.ones(3)) * 0.6
        destinos[i, -1] = 1.0 - destinos[i, :p].sum()
    datos = hacer_datos(stock, alfa, destinos=destinos, rezago=rng.dirichlet(np.ones(8), size=p), prop_titulo=rng.uniform(0.6, 1.0, p))
    ingresos = np.broadcast_to(rng.uniform(20, 120, p), (semestres // 2 + 1, p)).copy()
    return datos, hacer_ajustes(datos, semestres, ingresos=ingresos)


@pytest.mark.skipif(os.environ.get("QUANTUM_SKIP_PERF") == "1", reason="performance test disabled with QUANTUM_SKIP_PERF=1")
def test_ucn_500_realizations_under_two_seconds():
    """One engine run, stricter than the spec case: 80 programs and 15 years (31 semesters), 500 realizations."""
    datos, ajustes = sistema_ucn(semestres=semestres_del_horizonte(15))
    corto = hacer_ajustes(datos, 2, ingresos=ajustes.ingresos[:2])
    proyectar(datos, corto, semestres=2, realizaciones=40, semilla=1)  # warm-up (thread pool, caches)
    inicio = time.perf_counter()
    proy = proyectar(datos, ajustes, semestres=31, realizaciones=500, semilla=1)
    duracion = time.perf_counter() - inicio
    print(f"\nUCN 80 programs x 20 slots x 31 semesters x 500 realizations: {duracion:.3f} s")
    assert proy.matricula_activa.shape == (501, 16, 80)
    assert duracion < 2.0


def test_semestral_expectation_only_keeps_the_monte_carlo_draws():
    """``semestral="esperanza"`` keeps only the expectation row of the per-semester detail; nothing else changes."""
    datos, ajustes = sistema_aleatorio(semestres=6)
    completo = proyectar(datos, ajustes, semestres=6, realizaciones=40, semilla=3, semestral=True)
    solo = proyectar(datos, ajustes, semestres=6, realizaciones=40, semilla=3, semestral="esperanza")
    assert solo.semestral["stock"].shape == (1, 7, datos.stock.shape[0])
    for nombre, valor in solo.semestral.items():
        assert np.array_equal(valor[0], completo.semestral[nombre][0]), nombre
    for nombre in SERIES + ("flujo_traslados",):
        assert np.array_equal(getattr(solo, nombre), getattr(completo, nombre)), nombre
