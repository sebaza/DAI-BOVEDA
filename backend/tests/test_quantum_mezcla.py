"""D138: the people who enter through extra vacancies follow the trajectory D131 predicts for them (``quantum/mezcla.py``, applied by ``palancas.resolver``).

Calendar of the engine tests: cut 202610, horizon H gives ``S = 2H + 1`` semesters; the cohort entering in year ``2026 + a`` has its slot 1 at
semester ``e = 2a - 1`` and is at slot ``j`` (0-based) in semester ``e + j``. The mixture of a cohort of ``N_b`` base entrants and ``Delta`` extras is
``S(u) = (N_b S_q(u) + Delta S_d(u)) / (N_b + Delta)`` after ``u`` semesters, with ``S_q`` the engine's survival and ``S_d`` the D131 curve.
"""
from __future__ import annotations

import json

import numpy as np
import pytest

from app.services.simulador.quantum import identidad, mezcla, nucleo, serializacion
from app.services.simulador.quantum.motor import VERSION_MOTOR, _medias, proyectar
from app.services.simulador.quantum.nucleo import Insumos
from app.services.simulador.quantum.palancas import Alcance, Escenario, resolver
from tests.test_quantum_api import backtest_falso, hacer_paquete
from tests.test_quantum_palancas import BASE, J, P, escenario, hacer_datos, medias_base, palanca

TOL = 1e-9


def tramo(delta: int, siguen=(0.9, 0.8, 0.7), n: float = 10.0, sin_llenar: float = 0.0, egreso=0.3, compacto: bool = False) -> dict:
    """A D131 step: ``siguen`` is the share still enrolled at the end of 2027, 2028, ...; of the people who left ``egreso`` is the share that
    graduated. Quantities are signed (a removal step has negative expected changes), nested as the mart stores them unless ``compacto``."""
    signo = 1.0 if delta > 0 else -1.0
    filas = []
    for k, s in enumerate(siguen):
        fila = {"anio": 2027 + k, "siguen": signo * n * s, "egresados": signo * n * egreso * (1.0 - s), "salidas": signo * n * (1.0 - egreso) * (1.0 - s)}
        filas.append(fila if compacto else {"anio": fila["anio"], **{c: {"esperado": fila[c], "var_muestreo": 0.1} for c in ("siguen", "egresados", "salidas")}})
    return {"delta": delta, "n": n, "vacantes_sin_llenar": sin_llenar, "anios": filas}


def datos_planos(tasa: float = 0.1, egreso: float = 0.02):
    """A program whose every slot has the same rates, so the two semesters of a year have the same hazard."""
    medias = np.zeros((P, J, 5))
    medias[..., 0] = egreso
    medias[..., 2] = tasa / 2.0
    medias[..., 3] = tasa / 2.0 - egreso
    medias[..., 4] = 1.0 - medias[..., :4].sum(-1)
    return hacer_datos(medias), medias


def vacantes_p0(*pasos: dict) -> dict:
    return {"P0": [{"delta": 0, "n": 100.0, "vacantes_sin_llenar": 0.0}, *pasos]}


def supervivencia(medias: np.ndarray, mult: np.ndarray, p: int, entrada: int, u: int) -> np.ndarray:
    """Expected survival of the cohort entering at semester ``entrada`` after 0 .. ``u`` semesters, from the final multipliers."""
    vivo = [1.0]
    for j in range(u):
        ev = medias[p, j, :4] * mult[entrada + j, p, j, :4]
        if ev.sum() > 1.0:
            ev = ev / ev.sum()
        vivo.append(vivo[-1] * (1.0 - ev.sum()))
    return np.array(vivo)


def sd_semestral(siguen) -> np.ndarray:
    """D131 survival after 0, 1, 2, ... semesters: the years' values at even u and the geometric mean of the neighbours at odd u."""
    anual = np.r_[1.0, np.asarray(siguen, dtype=float)]
    out = [1.0]
    for k in range(1, len(anual)):
        out += [float(np.sqrt(anual[k - 1] * anual[k])), float(anual[k])]
    return np.array(out)


# --------------------------------------------------------------------------- #
# The multiplier
# --------------------------------------------------------------------------- #
def test_engine_version_is_1_5_0():
    assert VERSION_MOTOR == "1.10.0"


def test_zero_change_leaves_every_multiplier_untouched():
    """Delta = 0 (the step's unfilled vacancies equal its change): the arrays are those of a run without the lever."""
    datos = hacer_datos()
    pasos = vacantes_p0(tramo(5, sin_llenar=5.0))
    con, _ = resolver(escenario([palanca("vacantes", 5, "personas", Alcance(tipo="carreras", valores=["P0"]))]), datos, pasos, BASE)
    sin, _ = resolver(escenario([]), datos, pasos, BASE)
    assert np.array_equal(con.mult, sin.mult) and np.array_equal(con.ingresos, sin.ingresos)


def test_curve_equal_to_the_engines_is_bit_identical():
    datos, medias = datos_planos()
    s_q = (1.0 - 0.1) ** np.arange(0, 11)  # constant hazard 0.1 per semester
    egreso = 0.02 / 0.1  # engine's share of egress among the exits
    paso = tramo(5, siguen=s_q[2::2][:4], egreso=egreso, sin_llenar=1.0)
    pasos = vacantes_p0(paso)
    con, avisos = resolver(escenario([palanca("vacantes", 5, "personas", Alcance(tipo="carreras", valores=["P0"]))]), datos, pasos, BASE)
    sin, _ = resolver(escenario([]), datos, pasos, BASE)
    assert np.array_equal(con.mult, sin.mult)
    assert con.ingresos[1, 0] == pytest.approx(100.0 + 4.0) and not any(a.startswith("saturada") for a in avisos)


def test_expected_cohort_path_reproduces_the_mixture_at_every_semester():
    datos = hacer_datos()
    medias = _medias(np.asarray(datos.alfa))
    siguen = (0.85, 0.7, 0.6, 0.55, 0.5)
    pasos = vacantes_p0(tramo(5, siguen=siguen, sin_llenar=2.0, n=8.0))
    esc = escenario([palanca("vacantes", 5, "personas", Alcance(tipo="carreras", valores=["P0"]))])
    con, avisos = resolver(esc, datos, pasos, BASE)
    sin, _ = resolver(escenario([]), datos, pasos, BASE)
    delta, nb = 5.0 - 2.0, 100.0
    sd = sd_semestral(siguen)
    for a in (1, 2, 3):  # the 2027 curve is reused by every later cohort
        e = 2 * a - 1
        u_max = 11 - e  # semesters left in the horizon
        s_q = supervivencia(medias, sin.mult, 0, e, u_max)
        s_f = supervivencia(medias, con.mult, 0, e, u_max)
        esperado = (nb * s_q + delta * sd[:u_max + 1]) / (nb + delta)
        assert np.max(np.abs(s_f - esperado)) < TOL, (a, s_f, esperado)
    assert "vacantes_sin_trayectoria" not in avisos


def test_engine_cohort_stock_matches_the_mixture():
    """End to end: the cohort entering in 2027 holds (N_b + Delta) S(u) people after u = 3, 5 and 7 semesters (stock at 2028, 2029 and 2030)."""
    datos = hacer_datos()
    medias = _medias(np.asarray(datos.alfa))
    siguen = (0.85, 0.7, 0.6, 0.55, 0.5)
    pasos = vacantes_p0(tramo(5, siguen=siguen, sin_llenar=2.0))
    esc = escenario([palanca("vacantes", 5, "personas", Alcance(tipo="carreras", valores=["P0"]))])
    con, _ = resolver(esc, datos, pasos, BASE)
    sin, _ = resolver(escenario([]), datos, pasos, BASE)
    proy = proyectar(datos, con, 11, 0, 1)
    c = proy.cohortes_anios.index(2027)
    s_q, sd = supervivencia(medias, sin.mult, 0, 1, 8), sd_semestral(siguen)
    s_stock = supervivencia(medias, sin.mult, 0, 0, 9)  # the cut stock of slot 1 (20 people) belongs to the 2027 cohort row, one semester earlier
    for u, anio in ((3, 2028), (5, 2029), (7, 2030)):
        esperado = 100.0 * s_q[u] + 3.0 * sd[u] + 20.0 * s_stock[u + 1]
        assert proy.cohortes_activos[c, proy.anios.index(anio), 0] == pytest.approx(esperado, abs=1e-8)


def test_untouched_cells_stay_at_one():
    """Only the cells that hold an entering cohort of a program with the lever are touched: nothing before the cohort, no other program."""
    datos = hacer_datos()
    pasos = vacantes_p0(tramo(5, sin_llenar=1.0))
    con, _ = resolver(escenario([palanca("vacantes", 5, "personas", Alcance(tipo="carreras", valores=["P0"]))]), datos, pasos, BASE)
    assert np.all(con.mult[:, 1:] == 1.0)
    for s in range(con.mult.shape[0]):
        for j in range(J):
            entrada = s - j
            if entrada < 1 or entrada % 2 == 0:  # no cohort enters in AAAA20 or before the first projected year
                assert np.all(con.mult[s, 0, j] == 1.0), (s, j)
    assert np.any(con.mult[1:, 0] != 1.0)


def test_no_multiplier_past_the_d131_horizon():
    datos = hacer_datos()
    pasos = vacantes_p0(tramo(5, siguen=(0.9, 0.8), sin_llenar=1.0))  # two years = four semesters
    con, _ = resolver(escenario([palanca("vacantes", 5, "personas", Alcance(tipo="carreras", valores=["P0"]))]), datos, pasos, BASE)
    for s in range(con.mult.shape[0]):
        for j in range(4, J):
            assert np.all(con.mult[s, 0, j] == 1.0), (s, j)
    assert np.any(con.mult[1, 0, :4] != 1.0)  # inside the horizon it does act


def test_later_cohorts_reuse_the_2027_curve():
    datos, _ = datos_planos()
    pasos = vacantes_p0(tramo(5, siguen=(0.7, 0.5, 0.4), sin_llenar=1.0))
    con, _ = resolver(escenario([palanca("vacantes", 5, "personas", Alcance(tipo="carreras", valores=["P0"]))]), datos, pasos, BASE)
    for j in range(6):
        assert np.allclose(con.mult[1 + j, 0, j], con.mult[3 + j, 0, j], rtol=0, atol=1e-12)


def test_negative_step_leaves_the_better_trajectory():
    """Removing people who leave faster than the rest raises the survival of the cohort that stays; the formula is the same with Delta < 0."""
    datos = hacer_datos()
    medias = _medias(np.asarray(datos.alfa))
    siguen = (0.5, 0.35, 0.3)  # the removed people (lowest scores) mostly leave
    pasos = vacantes_p0(tramo(-5, siguen=siguen, n=5.0))
    con, avisos = resolver(escenario([palanca("vacantes", -5, "personas", Alcance(tipo="carreras", valores=["P0"]))]), datos, pasos, BASE)
    sin, _ = resolver(escenario([]), datos, pasos, BASE)
    s_q, s_f = supervivencia(medias, sin.mult, 0, 1, 6), supervivencia(medias, con.mult, 0, 1, 6)
    esperado = (100.0 * s_q - 5.0 * sd_semestral(siguen)) / 95.0
    assert np.max(np.abs(s_f - esperado)) < TOL
    assert np.all(s_f[1:] > s_q[1:]) and con.ingresos[1, 0] == pytest.approx(95.0)
    assert not any(a.startswith("saturada") for a in avisos)


def test_composes_with_the_other_rate_levers_applied_first():
    """The mixture is applied last: ``S_q`` already includes the retention lever and the result still is the mixture of that survival."""
    datos = hacer_datos()
    medias = _medias(np.asarray(datos.alfa))
    siguen = (0.8, 0.65, 0.55)
    pasos = vacantes_p0(tramo(5, siguen=siguen, sin_llenar=1.0))
    alcance = Alcance(tipo="carreras", valores=["P0"])
    ret = palanca("retencion_primer_anio", 5, "pp", alcance)
    con, _ = resolver(escenario([ret, palanca("vacantes", 5, "personas", alcance)]), datos, pasos, BASE)
    solo_ret, _ = resolver(escenario([ret]), datos, pasos, BASE)
    s_q, s_f = supervivencia(medias, solo_ret.mult, 0, 1, 6), supervivencia(medias, con.mult, 0, 1, 6)
    esperado = (100.0 * s_q + 4.0 * sd_semestral(siguen)) / 104.0
    assert np.max(np.abs(s_f - esperado)) < TOL
    assert not np.array_equal(con.mult, solo_ret.mult)


def test_egress_share_of_the_extras_moves_the_split():
    """Same survival, different share of egress among the exits of the extras: the survival is the same and the egress hazard differs."""
    datos = hacer_datos()
    medias = _medias(np.asarray(datos.alfa))
    alcance = Alcance(tipo="carreras", valores=["P0"])
    esc = escenario([palanca("vacantes", 5, "personas", alcance)])
    todo_egreso, _ = resolver(esc, datos, vacantes_p0(tramo(5, siguen=(0.8, 0.6), egreso=1.0)), BASE)
    sin_egreso, _ = resolver(esc, datos, vacantes_p0(tramo(5, siguen=(0.8, 0.6), egreso=0.0)), BASE)
    assert np.max(np.abs(supervivencia(medias, todo_egreso.mult, 0, 1, 4) - supervivencia(medias, sin_egreso.mult, 0, 1, 4))) < TOL
    assert todo_egreso.mult[4, 0, 3, 0] > sin_egreso.mult[4, 0, 3, 0]  # slot 4: the first one with egress


def test_target_hazard_outside_the_unit_interval_is_clipped_and_noticed():
    """Removing half the cohort, all of whom leave in the first semester, while the base loses 14 % cannot be met: the hazard is clipped and ``saturada:`` says so."""
    datos = hacer_datos()
    pasos = vacantes_p0(tramo(-50, siguen=(0.0, 0.0), n=50.0))
    con, avisos = resolver(escenario([palanca("vacantes", -50, "personas", Alcance(tipo="carreras", valores=["P0"]))]), datos, pasos, BASE)
    assert "saturada:P0" in avisos
    assert np.all(np.isfinite(con.mult)) and np.all(con.mult >= 0.0)


def test_step_without_people_has_no_curve_and_no_effect():
    datos = hacer_datos()
    paso = tramo(5, n=0.0, sin_llenar=0.0)
    con, avisos = resolver(escenario([palanca("vacantes", 5, "personas", Alcance(tipo="carreras", valores=["P0"]))]), datos, vacantes_p0(paso), BASE)
    assert np.all(con.mult == 1.0) and "vacantes_sin_trayectoria" in avisos


def test_snapshot_without_curve_runs_without_the_mixture_and_says_so():
    datos = hacer_datos()
    pasos = vacantes_p0({"delta": 5.0, "vacantes_sin_llenar": 2.0})  # a snapshot saved before D138
    con, avisos = resolver(escenario([palanca("vacantes", 5, "personas", Alcance(tipo="carreras", valores=["P0"]))]), datos, pasos, BASE)
    assert np.all(con.mult == 1.0) and con.ingresos[1, 0] == pytest.approx(103.0)
    assert avisos == ["vacantes_sin_trayectoria"]


def test_compact_curve_equals_the_nested_one():
    datos = hacer_datos()
    alcance = Alcance(tipo="carreras", valores=["P0"])
    esc = escenario([palanca("vacantes", 5, "personas", alcance)])
    anidado, _ = resolver(esc, datos, vacantes_p0(tramo(5, sin_llenar=1.0)), BASE)
    compacto, _ = resolver(esc, datos, vacantes_p0(tramo(5, sin_llenar=1.0, compacto=True)), BASE)
    assert np.array_equal(anidado.mult, compacto.mult)


def test_two_vacancy_levers_on_one_cohort_add_their_extras():
    datos = hacer_datos()
    medias = _medias(np.asarray(datos.alfa))
    alcance = Alcance(tipo="carreras", valores=["P0"])
    pasos = vacantes_p0(tramo(5, siguen=(0.8, 0.6), sin_llenar=1.0), tramo(10, siguen=(0.5, 0.3), sin_llenar=2.0))
    con, _ = resolver(escenario([palanca("vacantes", 5, "personas", alcance), palanca("vacantes", 10, "personas", alcance)]), datos, pasos, BASE)
    sin, _ = resolver(escenario([]), datos, pasos, BASE)
    s_q, s_f = supervivencia(medias, sin.mult, 0, 1, 4), supervivencia(medias, con.mult, 0, 1, 4)
    # +10 brings the people of the +5 and +10 slices (10 each here): its curve is their n-weighted mean (0.65, 0.45)
    esperado = (100.0 * s_q + 4.0 * sd_semestral((0.8, 0.6))[:5] + 8.0 * sd_semestral((0.65, 0.45))[:5]) / 112.0
    assert np.max(np.abs(s_f - esperado)) < TOL


def test_curve_of_a_larger_step_adds_the_slices_up_to_it():
    """D131 steps are 5-vacancy slices: the extras of +10 are the people of the +5 and the +10 slices, never those of a removal step."""
    pasos = [tramo(-5, siguen=(0.95, 0.9), n=5.0), tramo(5, siguen=(0.8, 0.6), n=5.0), tramo(10, siguen=(0.5, 0.3), n=3.0),
             tramo(15, siguen=(0.1, 0.1), n=1.0)]
    diez = mezcla.acumulado(pasos, 10)
    assert diez["n"] == pytest.approx(8.0)
    assert np.allclose(mezcla.curva_de_tramo(diez).siguen, [(5 * 0.8 + 3 * 0.5) / 8, (5 * 0.6 + 3 * 0.3) / 8])
    assert np.allclose(mezcla.curva_de_tramo(mezcla.acumulado(pasos, 5)).siguen, [0.8, 0.6])
    assert np.allclose(mezcla.curva_de_tramo(mezcla.acumulado(pasos, -5)).siguen, [0.95, 0.9])
    assert mezcla.acumulado(pasos, 20) is None and mezcla.acumulado(None, 5) is None


def test_snapshot_row_already_holds_the_cumulative_curve():
    """A saved scenario stores the cumulative curve of its step: replaying it never adds the lower slices a second time."""
    pasos = [tramo(5, siguen=(0.8, 0.6), n=5.0), tramo(10, siguen=(0.5, 0.3), n=3.0)]
    fila = {"delta": 10.0, "vacantes_sin_llenar": 2.0, **mezcla.acumulado(pasos, 10)}
    otra = {"delta": 5.0, "vacantes_sin_llenar": 0.0, **mezcla.acumulado(pasos, 5)}
    de_snapshot = mezcla.curva_de_tramo(mezcla.acumulado([otra, fila], 10))
    assert np.allclose(de_snapshot.siguen, mezcla.curva_de_tramo(mezcla.acumulado(pasos, 10)).siguen)
    assert identidad.TramoD131.model_validate(fila).model_dump()["acumulado"] is True


# --------------------------------------------------------------------------- #
# Curves
# --------------------------------------------------------------------------- #
def test_curve_of_a_step_reads_both_shapes_and_rejects_empty_ones():
    for t in (tramo(5), tramo(5, compacto=True), tramo(-5), tramo(-5, compacto=True)):
        c = mezcla.curva_de_tramo(t)
        assert c is not None and np.allclose(c.siguen, [0.9, 0.8, 0.7])
    assert mezcla.curva_de_tramo({"delta": 5, "n": 10.0}) is None
    assert mezcla.curva_de_tramo({"delta": 5, "n": 0.0, "anios": tramo(5)["anios"]}) is None
    assert mezcla.curva_de_tramo({"delta": 5, "n": float("nan"), "anios": tramo(5)["anios"]}) is None


def test_curve_stops_at_the_first_missing_year():
    t = tramo(5, siguen=(0.9, 0.8, 0.7))
    t["anios"] = [t["anios"][0], t["anios"][2]]  # 2027, 2029
    assert len(mezcla.curva_de_tramo(t).siguen) == 1


def test_compact_snapshot_keeps_the_curve():
    compacto = mezcla.compactar(tramo(5))
    assert set(compacto) == {"n", "anios"} and all(set(f) == {"anio", "siguen", "egresados", "salidas"} for f in compacto["anios"])
    assert mezcla.compactar({"delta": 5, "n": 1.0}) is None


# --------------------------------------------------------------------------- #
# Run, snapshot, package
# --------------------------------------------------------------------------- #
def _insumos(pasos_a: list, con_finanzas: bool = False) -> Insumos:
    return Insumos(version_datos="v1", paquete=hacer_paquete(), vacantes={"A": pasos_a}, fin=None, bt=backtest_falso())


def _esc(valor=5.0, palancas=None):
    e = {"nombre": "Prueba", "alcance_vista": {"tipo": "ucn", "valores": []}, "horizonte_anios": 3,
         "palancas": palancas or [{"tipo": "vacantes", "alcance": {"tipo": "carreras", "valores": ["A"]}, "valor": valor, "unidad": "personas",
                                   "aplicacion": {"modo": "inmediata"}}], "semilla": 5, "realizaciones": 30}
    return Escenario.model_validate(e)


def _sin_ruido(r) -> dict:
    return r.model_dump(mode="json", exclude={"avisos", "supuestos", "huella_d131"})


@pytest.fixture(autouse=True)
def _caches():
    nucleo.limpiar_caches()
    yield
    nucleo.limpiar_caches()


def test_run_with_zero_change_is_identical_with_or_without_curves():
    """Delta = 0: the whole result (every series, cohort, flow and the radiography) equals the run of a step that carries no curve."""
    con = nucleo.ejecutar(_insumos([tramo(5, sin_llenar=5.0)]), _esc())
    sin = nucleo.ejecutar(_insumos([{"delta": 5, "n": 10.0, "vacantes_sin_llenar": 5.0}]), _esc())
    assert _sin_ruido(con) == _sin_ruido(sin)


def test_run_with_curve_equal_to_the_engines_matches_the_run_without_it():
    """With a step whose curve equals the program's own, the run is the one of the step without curve (same seed, bit for bit)."""
    ins = _insumos([tramo(5, sin_llenar=1.0)])
    medias = _medias(np.asarray(ins.paquete.motor.alfa))
    # slots 1-3 (j = 0, 1, 2) share the rates of the fixture: survival of two semesters is (1 - h)^2 and the year pairs repeat it
    h = float(medias[0, 0, :4].sum())
    s = (1.0 - h) ** np.arange(0, 7)
    egreso = float(medias[0, 0, 0] / h)
    ins_igual = _insumos([tramo(5, siguen=s[2::2], sin_llenar=1.0, egreso=egreso)])
    sin = nucleo.ejecutar(_insumos([{"delta": 5, "n": 10.0, "vacantes_sin_llenar": 1.0}]), _esc())
    con = nucleo.ejecutar(ins_igual, _esc())
    # slot j = 3 is the tail (not touched) and the horizon of the fixture's curve is 6 semesters, so only slots 0-2 can change
    assert _sin_ruido(con) == _sin_ruido(sin)
    assert nucleo.ejecutar(ins, _esc()).escenario.matricula_activa != sin.escenario.matricula_activa


def test_run_moves_the_cohort_when_d131_says_so():
    malos = nucleo.ejecutar(_insumos([tramo(5, siguen=(0.5, 0.3, 0.2), sin_llenar=1.0)]), _esc())
    buenos = nucleo.ejecutar(_insumos([tramo(5, siguen=(0.95, 0.9, 0.85), sin_llenar=1.0)]), _esc())
    ultimo = len(malos.anios) - 1
    assert malos.escenario.matricula_activa[ultimo].esperado < buenos.escenario.matricula_activa[ultimo].esperado
    assert malos.escenario.ingresos[1].esperado == pytest.approx(buenos.escenario.ingresos[1].esperado)  # same number of entrants


def test_run_declares_the_assumption_and_the_notice_for_old_snapshots():
    r = nucleo.ejecutar(_insumos([tramo(5, sin_llenar=1.0)]), _esc())
    assert nucleo.SUPUESTO_TRAYECTORIA_VACANTES in r.supuestos and "vacantes_sin_trayectoria" not in r.avisos
    assert "ninguna carrera llega a 30 personas" in nucleo.SUPUESTO_TRAYECTORIA_VACANTES
    viejo = nucleo.ejecutar(_insumos([tramo(5, sin_llenar=1.0)]), _esc(), vacantes_d131={"A": [{"delta": 5.0, "vacantes_sin_llenar": 1.0}]})
    assert "vacantes_sin_trayectoria" in viejo.avisos
    sin_palanca = nucleo.ejecutar(_insumos([tramo(5)]), _esc(palancas=[{"tipo": "retencion_primer_anio", "alcance": {"tipo": "ucn", "valores": []},
                                                                      "valor": 2.0, "unidad": "pp", "aplicacion": {"modo": "inmediata"}}]))
    assert nucleo.SUPUESTO_TRAYECTORIA_VACANTES not in sin_palanca.supuestos


def test_radiography_does_not_carry_the_mixture():
    """The radiography reads one multiplier per ``j`` of the reference year: the mixture belongs to a cohort, so it is left out of it."""
    con = nucleo.ejecutar(_insumos([tramo(5, siguen=(0.5, 0.3, 0.2), sin_llenar=1.0)]), _esc())
    sin = nucleo.ejecutar(_insumos([{"delta": 5, "n": 10.0, "vacantes_sin_llenar": 1.0}]), _esc())
    assert con.radiografia.model_dump() == sin.radiografia.model_dump()


def test_snapshot_stores_the_compact_curve_and_a_replay_is_identical():
    ins = _insumos([tramo(5, sin_llenar=1.0)])
    esc = _esc()
    motor = ins.paquete.motor
    instantanea = nucleo._instantanea(esc, ins.vacantes, motor)
    fila = instantanea["A"][0]
    assert fila["delta"] == 5.0 and fila["vacantes_sin_llenar"] == 1.0 and fila["n"] == 10.0 and len(fila["anios"]) == 3
    assert [t.model_dump() for t in [identidad.TramoD131.model_validate(fila)]][0] == fila  # the stored shape validates and dumps back as is
    antes = nucleo.ejecutar(ins, esc)
    nucleo.limpiar_caches()
    de_snapshot = nucleo.ejecutar(Insumos(version_datos="v1", paquete=ins.paquete, vacantes={}, fin=None, bt=ins.bt), esc, vacantes_d131=instantanea)
    assert de_snapshot.model_dump(mode="json") == antes.model_dump(mode="json")
    assert identidad.huella_d131(instantanea) != identidad.huella_d131({"A": [{"delta": 5.0, "vacantes_sin_llenar": 1.0}]})


def test_old_snapshot_rows_keep_their_two_keys():
    assert identidad.TramoD131(delta=5.0, vacantes_sin_llenar=1.0).model_dump() == {"delta": 5.0, "vacantes_sin_llenar": 1.0}


def test_package_round_trip_with_curves_is_exact():
    ins = _insumos([tramo(5, siguen=(0.85, 0.7, 0.6), sin_llenar=1.5), tramo(-5, siguen=(0.5, 0.4, 0.3))])
    doc = json.loads(json.dumps(serializacion.insumos_a_json(ins), allow_nan=False))
    vuelta = serializacion.insumos_de_json(doc)
    assert vuelta.vacantes == ins.vacantes
    nucleo.limpiar_caches()
    antes = nucleo.ejecutar(ins, _esc())
    nucleo.limpiar_caches()
    despues = nucleo.ejecutar(vuelta, _esc())
    assert despues.model_dump(mode="json") == antes.model_dump(mode="json")


def test_package_rejects_another_layout_or_engine_version():
    doc = serializacion.insumos_a_json(_insumos([tramo(5)]))
    assert doc["version_motor"] == "1.10.0"
    with pytest.raises(serializacion.PaqueteIncompatible):
        serializacion.insumos_de_json({**doc, "version_motor": "1.4.0"})
    with pytest.raises(serializacion.PaqueteIncompatible):
        serializacion.insumos_de_json({**doc, "formato": serializacion.FORMATO + 1})
