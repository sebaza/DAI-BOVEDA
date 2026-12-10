"""DAI Quantum levers (``services/simulador/quantum/palancas.py``): scenario schema, validation and the translation of levers into engine
``Ajustes``. Calendar under test: cut 202610; horizon H gives S = 2H + 1 semesters (202620, 202710, 202720, ..., (2026 + H)20) and A = H + 1
years (2026 ... 2026 + H); ``ingresos[a]`` enters before the (2026 + a)10 step and ``mult[s]`` is the semester ``s``."""
from __future__ import annotations

import numpy as np
import pytest

from app.services.simulador.quantum.motor import Ajustes, DatosMotor
from app.services.simulador.quantum.palancas import Alcance, Aplicacion, ErrorPalanca, Escenario, Palanca, resolver, validar

P, J = 3, 12
BASE = np.array([100.0, 50.0, 80.0])
INMEDIATA = Aplicacion(modo="inmediata")


def medias_base() -> np.ndarray:
    m = np.zeros((P, J, 5))
    for j in range(J):
        m[:, j, 0] = 0.0 if j < 3 else 0.08  # egreso
        m[:, j, 1] = 0.03  # cambio_programa
        m[:, j, 2] = 0.06 if j < 2 else 0.03  # eliminacion
        m[:, j, 3] = 0.05 if j < 2 else 0.02  # dejo_ucn
    m[..., 4] = 1.0 - m[..., :4].sum(-1)
    return m


def hacer_datos(medias: np.ndarray | None = None) -> DatosMotor:
    medias = medias_base() if medias is None else medias
    destinos = np.zeros((P, P + 1))
    destinos[:, -1] = 1.0
    return DatosMotor(
        programas=("P0", "P1", "P2"), facultad=("Ingenieria", "Ingenieria", "Ciencias"), sede=("Coquimbo", "Antofagasta", "Coquimbo"),
        duracion_nominal=np.array([10.0, 8.0, 10.0]), alfa=medias * 80.0, stock=np.full((P, J), 20.0), destinos=destinos,
        rezago=np.ones((P, 1)), prop_titulo=np.ones(P), corte="202610")


def palanca(tipo, valor, unidad, alcance=None, aplicacion=INMEDIATA) -> Palanca:
    return Palanca(tipo=tipo, alcance=alcance or Alcance(tipo="ucn"), valor=valor, unidad=unidad, aplicacion=aplicacion)


def escenario(palancas, horizonte=5, vista=None, realizaciones=500) -> Escenario:
    return Escenario(nombre="prueba", alcance_vista=vista or Alcance(tipo="ucn"), horizonte_anios=horizonte, palancas=palancas, semilla=1,
                     realizaciones=realizaciones)


TRAMOS = {
    "P0": [{"delta": 0, "n": 100.0, "vacantes_sin_llenar": 0.0}, {"delta": 5, "n": 104.0, "vacantes_sin_llenar": 2.0},
           {"delta": 10, "n": 109.0, "vacantes_sin_llenar": 3.0}],
    "P1": [{"delta": 0, "n": 50.0, "vacantes_sin_llenar": 0.0}, {"delta": 10, "n": 58.0, "vacantes_sin_llenar": 1.0}],
}


def ci_salida(m: np.ndarray, mult: np.ndarray) -> float:
    """Cumulative incidence of eliminacion + dejo_ucn of a fresh cohort over slots 1 and 2, with competing risks and the engine's rescaling."""
    vivo, acum = 1.0, 0.0
    for j in (0, 1):
        ev = m[j, :4] * mult[j, :4]
        if ev.sum() > 1.0:
            ev = ev / ev.sum()
        acum += vivo * (ev[2] + ev[3])
        vivo *= 1.0 - ev.sum()
    return acum


def test_group_lever_applies_same_value_to_each_program():
    datos = hacer_datos()
    lever = palanca("matricula_nueva", 10.0, "porcentaje", Alcance(tipo="facultad", valores=["Ingenieria"]))
    ajustes, avisos = resolver(escenario([lever]), datos, {}, BASE)
    assert ajustes.ingresos.shape == (6, P)
    assert np.allclose(ajustes.ingresos[1:, 0], 110.0) and np.allclose(ajustes.ingresos[1:, 1], 55.0)
    assert np.allclose(ajustes.ingresos[:, 2], 80.0)
    assert np.allclose(ajustes.ingresos[0], BASE)
    assert ajustes.mult.shape == (11, P, J, 5) and np.all(ajustes.mult == 1.0)
    assert avisos == []


def test_scope_by_sede_and_carreras_and_unknown_code():
    datos = hacer_datos()
    por_sede = palanca("matricula_nueva", 5.0, "absoluto", Alcance(tipo="sede", valores=["Coquimbo"]))
    ajustes, _ = resolver(escenario([por_sede]), datos, {}, BASE)
    assert np.allclose(ajustes.ingresos[1:, 0], 105.0) and np.allclose(ajustes.ingresos[1:, 2], 85.0) and np.allclose(ajustes.ingresos[:, 1], 50.0)
    desconocida = palanca("matricula_nueva", 5.0, "absoluto", Alcance(tipo="carreras", valores=["NOEXISTE"]))
    with pytest.raises(ErrorPalanca):
        validar(escenario([desconocida]), datos, {})


def test_vacancies_and_new_intake_same_program_year_rejected():
    datos = hacer_datos()
    esc = escenario([palanca("vacantes", 10, "personas", Alcance(tipo="carreras", valores=["P0"])),
                     palanca("matricula_nueva", 5.0, "porcentaje", Alcance(tipo="facultad", valores=["Ingenieria"]))])
    with pytest.raises(ErrorPalanca) as error:
        validar(esc, datos, TRAMOS)
    assert error.value.campo == "palancas"
    assert error.value.mensaje
    # different years do not collide
    esc_ok = escenario([palanca("vacantes", 10, "personas", Alcance(tipo="carreras", valores=["P0"]), Aplicacion(modo="desde", desde=2027)),
                        palanca("matricula_nueva", 5.0, "porcentaje", Alcance(tipo="carreras", valores=["P1"]))])
    validar(esc_ok, datos, TRAMOS)


def test_vacancies_only_existing_d131_steps():
    datos = hacer_datos()
    alcance = Alcance(tipo="carreras", valores=["P0"])
    with pytest.raises(ErrorPalanca):
        validar(escenario([palanca("vacantes", 7, "personas", alcance)]), datos, TRAMOS)
    validar(escenario([palanca("vacantes", 10, "personas", alcance)]), datos, TRAMOS)
    ajustes, _ = resolver(escenario([palanca("vacantes", 10, "personas", alcance)]), datos, TRAMOS, BASE)
    # change = delta - vacantes_sin_llenar = 10 - 3
    assert np.allclose(ajustes.ingresos[1:, 0], 107.0)
    assert np.allclose(ajustes.ingresos[:, 1:], BASE[1:])


def test_vacancies_unavailable_without_d131_steps():
    datos = hacer_datos()
    with pytest.raises(ErrorPalanca):
        validar(escenario([palanca("vacantes", 10, "personas", Alcance(tipo="carreras", valores=["P2"]))]), datos, TRAMOS)
    with pytest.raises(ErrorPalanca) as error:  # no program of the scope has a step of 7
        validar(escenario([palanca("vacantes", 7, "personas", Alcance(tipo="ucn"))]), datos, TRAMOS)
    assert "Ninguna carrera del alcance tiene un tramo de vacantes con variación 7." in error.value.mensaje


def test_vacancies_on_broad_scope_skip_programs_without_the_step():
    """UCN +5: P0 has the step, P1 only has 0 and 10 and P2 has none: only P0 moves; P1 and P2 (with base intake) are skipped and notified."""
    datos = hacer_datos()
    alcance = Alcance(tipo="ucn")
    esc = escenario([palanca("vacantes", 5, "personas", alcance)])
    validar(esc, datos, TRAMOS)
    ajustes, avisos = resolver(esc, datos, TRAMOS, BASE)
    assert np.allclose(ajustes.ingresos[1:, 0], 103.0) and np.allclose(ajustes.ingresos[:, 1:], BASE[1:])
    # these steps carry no D131 curve (D138): the extras keep the program's rates and the run says so
    assert avisos == ["vacantes_omitida:P1", "vacantes_omitida:P2", "vacantes_sin_trayectoria"]
    sin_ingresos = np.array([100.0, 50.0, 0.0])  # closed programs are skipped silently
    _, avisos = resolver(esc, datos, TRAMOS, sin_ingresos)
    assert avisos == ["vacantes_omitida:P1", "vacantes_sin_trayectoria"]
    # +10 reaches P0 and P1; P2 (with intake) is the only one notified
    _, avisos = resolver(escenario([palanca("vacantes", 10, "personas", alcance)]), datos, TRAMOS, BASE)
    assert avisos == ["vacantes_omitida:P2", "vacantes_sin_trayectoria"]


def test_vacancies_broad_scope_conflict_only_counts_affected_programs():
    datos = hacer_datos()
    # P2 has no vacancy steps: a new-intake lever on it does not collide with a UCN vacancy lever
    esc = escenario([palanca("vacantes", 10, "personas"), palanca("matricula_nueva", 5.0, "porcentaje", Alcance(tipo="carreras", valores=["P2"]))])
    validar(esc, datos, TRAMOS)
    esc = escenario([palanca("vacantes", 10, "personas"), palanca("matricula_nueva", 5.0, "porcentaje", Alcance(tipo="carreras", valores=["P1"]))])
    with pytest.raises(ErrorPalanca):
        validar(esc, datos, TRAMOS)


def test_vacancies_floor_entrants_at_zero():
    datos = hacer_datos()
    tramos = {"P0": [{"delta": -500, "n": 0.0, "vacantes_sin_llenar": 0.0}]}
    ajustes, _ = resolver(escenario([palanca("vacantes", -500, "personas", Alcance(tipo="carreras", valores=["P0"]))]), datos, tramos, BASE)
    assert np.all(ajustes.ingresos[1:, 0] == 0.0)


def test_retention_lever_hits_target_pp():
    datos = hacer_datos()
    ajustes, avisos = resolver(escenario([palanca("retencion_primer_anio", 3.0, "pp")]), datos, {}, BASE)
    m = medias_base()
    for p in range(P):
        base = 1.0 - ci_salida(m[p], np.ones((J, 5)))
        # fresh cohort of 2027: slot 1 in 202710 (s = 1), slot 2 in 202720 (s = 2)
        mult = np.stack([ajustes.mult[1, p, 0], ajustes.mult[2, p, 1]])
        nuevo = 1.0 - ci_salida(m[p], mult)
        assert abs((nuevo - base) - 0.03) < 1e-4
    assert "saturada:P0" not in avisos
    # semester 202620 belongs to 2026 and is never touched
    assert np.all(ajustes.mult[0] == 1.0)


def test_retention_lever_does_not_touch_transfers():
    datos = hacer_datos()
    ajustes, _ = resolver(escenario([palanca("retencion_primer_anio", 3.0, "pp")]), datos, {}, BASE)
    assert np.all(ajustes.mult[..., 1] == 1.0)  # cambio_programa
    assert np.all(ajustes.mult[..., 0] == 1.0)  # egreso
    assert np.all(ajustes.mult[:, :, 2:, :] == 1.0)  # only slots 1 and 2
    assert np.all(ajustes.mult[1:, :, :2, 2] < 1.0) and np.all(ajustes.mult[1:, :, :2, 3] < 1.0)
    assert np.allclose(ajustes.mult[1:, :, :2, 2], ajustes.mult[1:, :, :2, 3])


def test_retention_lever_saturates_instead_of_exceeding_one():
    medias = medias_base()
    medias[0, :2] = [0.0, 0.10, 0.50, 0.30, 0.10]  # very leaky first year: retention is 12 %
    datos = hacer_datos(medias)
    ajustes, avisos = resolver(escenario([palanca("retencion_primer_anio", -20.0, "pp")]), datos, {}, BASE)
    assert "saturada:P0" in avisos
    tasas = medias[0, :2, :4] * ajustes.mult[1, 0, :2, :4]
    assert np.all(tasas.sum(-1) <= 1.0 + 1e-9)
    # the opposite direction: more retention than possible (base 90 % + 20 pp) is bounded by f = 0
    firme = medias_base()
    firme[0, :2, 2:4] = [0.03, 0.02]
    firme[0, :2, 4] = 1.0 - firme[0, :2, :4].sum(-1)
    ajustes, avisos = resolver(escenario([palanca("retencion_primer_anio", 20.0, "pp")]), hacer_datos(firme), {}, BASE)
    assert "saturada:P0" in avisos and "saturada:P1" not in avisos
    assert np.all(ajustes.mult[1:, 0, :2, 2:4] == 0.0)


def test_later_exit_lever_scales_exits_from_third_slot():
    datos = hacer_datos()
    ajustes, avisos = resolver(escenario([palanca("salida_posterior", -25.0, "porcentaje")]), datos, {}, BASE)
    assert np.allclose(ajustes.mult[1:, :, 2:, 2:4], 0.75)
    assert np.all(ajustes.mult[1:, :, :2] == 1.0) and np.all(ajustes.mult[..., [0, 1]] == 1.0) and np.all(ajustes.mult[0] == 1.0)
    assert "supuesto_efecto" in avisos


def test_timely_graduation_lever_hits_target_pp():
    datos = hacer_datos()
    ajustes, avisos = resolver(escenario([palanca("egreso_oportuno", 4.0, "pp")]), datos, {}, BASE)
    m = medias_base()
    p, dn = 1, 8  # P1: nominal duration of 8 semesters, slots j >= 7 are scaled
    mult = ajustes.mult[1, p]  # constant within the projected years
    assert np.all(mult[:, [1, 2, 3, 4]] == 1.0)
    assert np.all(mult[: dn - 2, 0] == 1.0)

    def acumulado(mm):
        vivo, acum = 1.0, 0.0
        for k in range(dn + 2):
            jj = min(k, J - 1)
            ev = m[p, jj, :4] * mm[jj, :4]
            acum += vivo * ev[0]
            vivo *= 1.0 - ev.sum()
        return acum

    assert abs(acumulado(mult) - acumulado(np.ones((J, 5))) - 0.04) < 1e-4
    assert "saturada:P1" not in avisos


def test_gradual_ramp_is_linear_between_years():
    datos = hacer_datos()
    esc = escenario([palanca("matricula_nueva", 30.0, "porcentaje", aplicacion=Aplicacion(modo="gradual", desde=2027, hasta=2029))])
    ajustes, _ = resolver(esc, datos, {}, BASE)
    razon = ajustes.ingresos[1:, 0] / BASE[0] - 1.0  # years 2027 ... 2031
    assert np.allclose(razon, [0.30 / 3, 0.30 * 2 / 3, 0.30, 0.30, 0.30])
    # rate levers: ramp applies to both semesters of each year
    esc = escenario([palanca("salida_posterior", 30.0, "porcentaje", aplicacion=Aplicacion(modo="gradual", desde=2028, hasta=2029))])
    ajustes, _ = resolver(esc, datos, {}, BASE)
    factor = ajustes.mult[:, 0, 4, 2]
    assert np.allclose(factor, [1, 1, 1, 1.15, 1.15, 1.30, 1.30, 1.30, 1.30, 1.30, 1.30])


def test_desde_mode_starts_in_the_given_year():
    datos = hacer_datos()
    esc = escenario([palanca("matricula_nueva", 10.0, "porcentaje", aplicacion=Aplicacion(modo="desde", desde=2029))])
    ajustes, _ = resolver(esc, datos, {}, BASE)
    assert np.allclose(ajustes.ingresos[1:, 0], [100, 100, 110, 110, 110])


@pytest.mark.parametrize("horizonte", [1, 3, 5, 10, 15])
def test_rate_lever_in_the_last_year_covers_both_of_its_semesters(horizonte):
    """``mult`` has one row per projected semester, 2H + 1 (202620 .. (2026 + H)20); a rate lever from the last year moves exactly its two
    semesters and never the cut semester."""
    ultimo = 2026 + horizonte
    esc = escenario([palanca("salida_posterior", 20.0, "porcentaje", aplicacion=Aplicacion(modo="desde", desde=ultimo))], horizonte=horizonte)
    ajustes, _ = resolver(esc, hacer_datos(), {}, BASE)
    assert ajustes.mult.shape == (2 * horizonte + 1, P, J, 5) and ajustes.ingresos.shape == (horizonte + 1, P)
    factor = ajustes.mult[:, 0, 4, 2]
    assert np.allclose(factor[-2:], 1.20) and np.allclose(factor[:-2], 1.0)


def test_group_absolute_intake_is_bounded_per_program_by_half_its_base():
    """An absolute intake lever adds the value to EACH program of the group; it is bounded by +-50 % of each program's base entrants."""
    datos = hacer_datos()
    lever = lambda v, alcance=None: palanca("matricula_nueva", v, "absoluto", alcance)
    validar(escenario([lever(25.0)]), datos, {}, BASE)  # UCN: half of the smallest base (P1: 50)
    validar(escenario([lever(-25.0)]), datos, {}, BASE)
    for valor in (25.5, -26.0):
        with pytest.raises(ErrorPalanca) as error:
            validar(escenario([lever(valor)]), datos, {}, BASE)
        assert error.value.campo == "palancas" and "«matricula_nueva»" in error.value.mensaje and "P1" in error.value.mensaje
    validar(escenario([lever(50.0, Alcance(tipo="carreras", valores=["P0"]))]), datos, {}, BASE)  # its own base: 100
    with pytest.raises(ErrorPalanca):
        resolver(escenario([lever(51.0, Alcance(tipo="carreras", valores=["P0"]))]), datos, {}, BASE)
    ajustes, _ = resolver(escenario([lever(-25.0)]), datos, {}, BASE)
    assert np.allclose(ajustes.ingresos[1:], [75.0, 25.0, 55.0])


def test_absolute_intake_skips_programs_without_intake():
    """A program with no base entrants gets no absolute change (its bound is 0); a scope where no program has intake is rejected."""
    datos = hacer_datos()
    base = np.array([100.0, 0.0, 80.0])
    ajustes, _ = resolver(escenario([palanca("matricula_nueva", 10.0, "absoluto")]), datos, {}, base)
    assert np.allclose(ajustes.ingresos[1:], [110.0, 0.0, 90.0])
    with pytest.raises(ErrorPalanca) as error:
        validar(escenario([palanca("matricula_nueva", 1.0, "absoluto", Alcance(tipo="carreras", valores=["P1"]))]), datos, {}, base)
    assert "ingresos" in error.value.mensaje


def test_realizations_cap_depends_on_scope():
    datos = hacer_datos()
    with pytest.raises(ErrorPalanca) as error:
        validar(escenario([], realizaciones=1001), datos, {})
    assert error.value.campo == "realizaciones"
    validar(escenario([], realizaciones=1000), datos, {})
    carrera = Alcance(tipo="carreras", valores=["P0"])
    validar(escenario([], vista=carrera, realizaciones=2000), datos, {})
    with pytest.raises(ErrorPalanca):
        validar(escenario([], vista=carrera, realizaciones=2001), datos, {})
    with pytest.raises(ErrorPalanca):
        validar(escenario([], realizaciones=0), datos, {})


def test_effect_levers_add_assumption_warning():
    datos = hacer_datos()
    for lever in (palanca("retencion_primer_anio", 1.0, "pp"), palanca("salida_posterior", 1.0, "porcentaje"), palanca("egreso_oportuno", 1.0, "pp")):
        _, avisos = resolver(escenario([lever, lever]), datos, {}, BASE)
        assert avisos.count("supuesto_efecto") == 1
    _, avisos = resolver(escenario([palanca("matricula_nueva", 1.0, "porcentaje")]), datos, {}, BASE)
    assert "supuesto_efecto" not in avisos


def test_saturation_codes_are_deduplicated_and_sorted():
    medias = medias_base()
    medias[2, :2] = [0.0, 0.10, 0.50, 0.30, 0.10]
    medias[0, :2] = [0.0, 0.10, 0.50, 0.30, 0.10]
    lever = palanca("retencion_primer_anio", -20.0, "pp")
    _, avisos = resolver(escenario([lever, lever]), hacer_datos(medias), {}, BASE)
    assert avisos == sorted(set(avisos)) and avisos.count("saturada:P0") == 1 and "saturada:P2" in avisos


@pytest.mark.parametrize("tipo, valor, unidad", [
    ("matricula_nueva", 51.0, "porcentaje"), ("matricula_nueva", -51.0, "porcentaje"), ("salida_posterior", 50.5, "porcentaje"),
    ("retencion_primer_anio", 20.5, "pp"), ("egreso_oportuno", -21.0, "pp"), ("retencion_primer_anio", float("nan"), "pp"),
    ("matricula_nueva", float("inf"), "absoluto"),
])
def test_values_out_of_range_rejected(tipo, valor, unidad):
    with pytest.raises(ErrorPalanca):
        validar(escenario([palanca(tipo, valor, unidad)]), hacer_datos(), {})


@pytest.mark.parametrize("tipo, unidad", [
    ("matricula_nueva", "pp"), ("vacantes", "absoluto"), ("retencion_primer_anio", "porcentaje"), ("salida_posterior", "pp"),
    ("egreso_oportuno", "personas"),
])
def test_wrong_unit_rejected(tipo, unidad):
    with pytest.raises(ErrorPalanca):
        validar(escenario([palanca(tipo, 1.0, unidad)]), hacer_datos(), TRAMOS)


@pytest.mark.parametrize("aplicacion", [
    Aplicacion(modo="desde"), Aplicacion(modo="desde", desde=2026), Aplicacion(modo="desde", desde=2032),
    Aplicacion(modo="gradual", desde=2027), Aplicacion(modo="gradual", hasta=2029),
    Aplicacion(modo="gradual", desde=2029, hasta=2028), Aplicacion(modo="gradual", desde=2027, hasta=2032),
])
def test_invalid_timing_rejected(aplicacion):
    with pytest.raises(ErrorPalanca):
        validar(escenario([palanca("matricula_nueva", 1.0, "porcentaje", aplicacion=aplicacion)]), hacer_datos(), {})


def test_scope_with_unknown_values_rejected():
    datos = hacer_datos()
    with pytest.raises(ErrorPalanca):
        validar(escenario([], vista=Alcance(tipo="carreras", valores=["XX"])), datos, {})
    with pytest.raises(ErrorPalanca):
        validar(escenario([palanca("matricula_nueva", 1.0, "porcentaje", Alcance(tipo="sede", valores=["Mars"]))]), datos, {})
    with pytest.raises(ErrorPalanca):
        validar(escenario([palanca("matricula_nueva", 1.0, "porcentaje", Alcance(tipo="facultad"))]), datos, {})


def test_resolved_adjustments_run_in_the_engine():
    from app.services.simulador.quantum.motor import proyectar

    datos = hacer_datos()
    esc = escenario([palanca("retencion_primer_anio", 3.0, "pp"), palanca("matricula_nueva", 10.0, "porcentaje")], horizonte=3)
    ajustes, _ = resolver(esc, datos, {}, BASE)
    assert isinstance(ajustes, Ajustes)
    proy = proyectar(datos, ajustes, 7, 5, 1)
    assert proy.matricula_activa.shape == (6, 4, P)


def test_timely_graduation_lever_works_when_duration_exceeds_slots():
    medias = medias_base()
    datos = hacer_datos(medias)
    datos = DatosMotor(**{**datos.__dict__, "duracion_nominal": np.array([J + 4.0, 8.0, 10.0])})  # P0: duracion > J + 1
    ajustes, avisos = resolver(escenario([palanca("egreso_oportuno", 3.0, "pp", Alcance(tipo="carreras", valores=["P0"]))]), datos, {}, BASE)
    mult = ajustes.mult[1, 0]
    assert mult[J - 1, 0] > 1.0 and np.all(mult[: J - 1] == 1.0)  # only the tail slot carries the lever

    def acumulado(mm):
        vivo, acum = 1.0, 0.0
        for k in range(J + 4 + 2):  # slots 1 ... duracion + 2, tail row beyond J
            jj = min(k, J - 1)
            ev = medias[0, jj, :4] * mm[jj, :4]
            acum += vivo * ev[0]
            vivo *= 1.0 - ev.sum()
        return acum

    assert abs(acumulado(mult) - acumulado(np.ones((J, 5))) - 0.03) < 1e-4
    assert "saturada:P0" not in avisos


def test_target_met_exactly_with_factor_above_cap_is_not_saturated():
    medias = medias_base()
    medias[0, 1] = [0.0, 0.10, 0.50, 0.30, 0.10]  # slot 2 caps the factor at 1.125; slot 1 can go higher
    ajustes, avisos = resolver(escenario([palanca("retencion_primer_anio", -9.0, "pp", Alcance(tipo="carreras", valores=["P0"]))]),
                               hacer_datos(medias), {}, BASE)
    assert ajustes.mult[1, 0, 0, 2] > 1.125 + 1e-6 and abs(ajustes.mult[1, 0, 1, 2] - 1.125) < 1e-9
    base = 1.0 - ci_salida(medias[0], np.ones((J, 5)))
    nuevo = 1.0 - ci_salida(medias[0], np.stack([ajustes.mult[1, 0, 0], ajustes.mult[2, 0, 1]]))
    assert abs((nuevo - base) + 0.09) < 1e-4
    assert "saturada:P0" not in avisos
