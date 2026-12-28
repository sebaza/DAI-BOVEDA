"""DAI Quantum D141: the ``titulacion`` lever (share of egresses that get a title) and the exit type ``afecta`` of the retention and later-exit
levers (``ambas`` | ``eliminacion`` | ``abandono``)."""
from __future__ import annotations

from dataclasses import replace

import numpy as np
import pytest

from app.services.simulador.quantum import nucleo
from app.services.simulador.quantum.motor import VERSION_MOTOR, Ajustes, proyectar
from app.services.simulador.quantum.palancas import Alcance, Aplicacion, ErrorPalanca, Escenario, Palanca, resolver, validar
from app.services.simulador.quantum.schemas import SolicitudBarrido
from tests.test_quantum_api import hacer_paquete
from tests.test_quantum_nucleo import esc, insumos, palanca as palanca_dict
from tests.test_quantum_palancas import BASE, INMEDIATA, J, P, ci_salida, escenario, hacer_datos, medias_base, palanca


@pytest.fixture(autouse=True)
def _caches():
    nucleo.limpiar_caches()
    yield
    nucleo.limpiar_caches()


def con_afecta(tipo, valor, unidad, afecta, alcance=None) -> Palanca:
    return Palanca(tipo=tipo, alcance=alcance or Alcance(tipo="ucn"), valor=valor, unidad=unidad, aplicacion=INMEDIATA, afecta=afecta)


def datos_con_titulo(prop=0.5):
    return replace(hacer_datos(), prop_titulo=np.full(P, prop))


def test_engine_version_is_1_7_0():
    assert VERSION_MOTOR == "1.10.0"


# --------------------------------------------------------------------------- #
# B. Exit type
# --------------------------------------------------------------------------- #
def test_afecta_defaults_to_ambas_and_is_left_out_of_the_dump():
    assert palanca("salida_posterior", -10.0, "porcentaje").afecta == "ambas"
    assert "afecta" not in palanca("salida_posterior", -10.0, "porcentaje").model_dump(mode="json")
    assert con_afecta("salida_posterior", -10.0, "porcentaje", "abandono").model_dump(mode="json")["afecta"] == "abandono"


def test_ambas_is_the_same_as_today():
    datos = hacer_datos()
    a, avisos_a = resolver(escenario([palanca("salida_posterior", -25.0, "porcentaje")]), datos, {}, BASE)
    b, avisos_b = resolver(escenario([con_afecta("salida_posterior", -25.0, "porcentaje", "ambas")]), datos, {}, BASE)
    assert np.array_equal(a.mult, b.mult) and avisos_a == avisos_b
    assert np.allclose(a.mult[1:, :, 2:, 2:4], 0.75)


@pytest.mark.parametrize("afecta,tocada,intacta", [("eliminacion", 2, 3), ("abandono", 3, 2)])
def test_later_exit_lever_moves_only_the_chosen_exit(afecta, tocada, intacta):
    ajustes, _ = resolver(escenario([con_afecta("salida_posterior", -25.0, "porcentaje", afecta)]), hacer_datos(), {}, BASE)
    assert np.allclose(ajustes.mult[1:, :, 2:, tocada], 0.75)
    assert np.all(ajustes.mult[..., intacta] == 1.0) and np.all(ajustes.mult[..., [0, 1]] == 1.0) and np.all(ajustes.mult[:, :, :2] == 1.0)


@pytest.mark.parametrize("afecta,tocada,intacta", [("eliminacion", 2, 3), ("abandono", 3, 2)])
def test_retention_target_is_reached_on_the_chosen_exit_only(afecta, tocada, intacta):
    ajustes, avisos = resolver(escenario([con_afecta("retencion_primer_anio", 2.0, "pp", afecta)]), hacer_datos(), {}, BASE)
    m = medias_base()
    assert np.all(ajustes.mult[..., intacta] == 1.0) and np.all(ajustes.mult[..., [0, 1]] == 1.0)
    assert np.all(ajustes.mult[1:, :, :2, tocada] < 1.0) and np.all(ajustes.mult[:, :, 2:] == 1.0)
    for p in range(P):
        base = 1.0 - ci_salida(m[p], np.ones((J, 5)))
        mult = np.stack([ajustes.mult[1, p, 0], ajustes.mult[2, p, 1]])
        assert abs((1.0 - ci_salida(m[p], mult) - base) - 0.02) < 1e-4
    assert not [a for a in avisos if a.startswith("saturada")]


def test_retention_target_that_the_chosen_exit_cannot_reach_saturates_with_a_notice():
    ajustes, avisos = resolver(escenario([con_afecta("retencion_primer_anio", 20.0, "pp", "eliminacion")]), hacer_datos(), {}, BASE)
    assert {"saturada:P0", "saturada:P1", "saturada:P2"} <= set(avisos)
    assert np.all(ajustes.mult[1:, :, :2, 2] == 0.0) and np.all(ajustes.mult[..., 3] == 1.0)


@pytest.mark.parametrize("tipo,valor,unidad", [("matricula_nueva", 5.0, "porcentaje"), ("egreso_oportuno", 2.0, "pp"), ("titulacion", 2.0, "pp"),
                                               ("vacantes", 5.0, "personas"), ("arancel", 5.0, "porcentaje")])
def test_afecta_is_rejected_outside_the_two_exit_levers(tipo, valor, unidad):
    lever = con_afecta(tipo, valor, unidad, "eliminacion")
    with pytest.raises(ErrorPalanca, match="afecta|salida") as exc:
        validar(escenario([lever]), hacer_datos(), {}, BASE)
    assert exc.value.campo == "palancas"


def test_reference_together_with_a_single_exit_is_rejected_even_with_history():
    lever = Palanca(tipo="retencion_primer_anio", alcance=Alcance(tipo="ucn"), valor=0.0, unidad="pp", aplicacion=INMEDIATA,
                    referencia="mejor", afecta="abandono")
    with pytest.raises(ErrorPalanca, match="referencia"):
        validar(escenario([lever]), hacer_datos(), {}, BASE, historia={"programas": {}})


# --------------------------------------------------------------------------- #
# A. Titulacion lever
# --------------------------------------------------------------------------- #
def test_titulacion_lever_is_a_pp_lever_within_20_points():
    datos = datos_con_titulo()
    validar(escenario([palanca("titulacion", 20.0, "pp")]), datos, {}, BASE)
    validar(escenario([palanca("titulacion", -20.0, "pp")]), datos, {}, BASE)
    for valor, unidad in ((20.5, "pp"), (-21.0, "pp"), (5.0, "porcentaje"), (float("nan"), "pp")):
        with pytest.raises(ErrorPalanca):
            validar(escenario([palanca("titulacion", valor, unidad)]), datos, {}, BASE)


def test_titulacion_changes_only_the_title_adjustment():
    ajustes, avisos = resolver(escenario([palanca("titulacion", 10.0, "pp", Alcance(tipo="carreras", valores=["P0"]))]), datos_con_titulo(), {}, BASE)
    assert np.all(ajustes.mult == 1.0)  # no event is touched: enrollment, egresses and revenue stay as they are
    assert ajustes.titulacion is not None and ajustes.titulacion.shape == (11, P)
    assert np.all(ajustes.titulacion[0] == 0.0)  # the cut year's semester never moves
    assert np.allclose(ajustes.titulacion[1:, 0], 10.0) and np.all(ajustes.titulacion[:, 1:] == 0.0)
    assert not [a for a in avisos if a.startswith("saturada")]


def test_scenarios_without_titulacion_carry_no_title_adjustment():
    ajustes, _ = resolver(escenario([palanca("retencion_primer_anio", 2.0, "pp")]), hacer_datos(), {}, BASE)
    assert ajustes.titulacion is None


def test_titulacion_follows_the_year_of_the_egress_with_its_timing():
    lever = Palanca(tipo="titulacion", alcance=Alcance(tipo="ucn"), valor=10.0, unidad="pp", aplicacion=Aplicacion(modo="desde", desde=2029))
    ajustes, _ = resolver(escenario([lever], horizonte=5), datos_con_titulo(), {}, BASE)
    anio = np.array([2026 + (s + 1) // 2 for s in range(11)])
    assert np.allclose(ajustes.titulacion[anio >= 2029, 0], 10.0) and np.all(ajustes.titulacion[anio < 2029] == 0.0)


def test_overlapping_titulacion_levers_add_up_and_clip_with_a_notice():
    datos = datos_con_titulo(0.9)
    dos = [palanca("titulacion", 4.0, "pp", Alcance(tipo="carreras", valores=["P0"])), palanca("titulacion", 3.0, "pp")]
    ajustes, avisos = resolver(escenario(dos), datos, {}, BASE)
    assert np.allclose(ajustes.titulacion[1:, 0], 7.0) and np.allclose(ajustes.titulacion[1:, 1], 3.0)
    assert not [a for a in avisos if a.startswith("saturada")]
    # 0.9 + 0.11 > 1 on P0 only: the share is clipped at 100 % and the program is reported
    mas = dos + [palanca("titulacion", 4.0, "pp", Alcance(tipo="carreras", valores=["P0"]))]
    _, avisos = resolver(escenario(mas), datos, {}, BASE)
    assert "saturada:P0" in avisos and "saturada:P1" not in avisos
    _, avisos = resolver(escenario([palanca("titulacion", -20.0, "pp", Alcance(tipo="carreras", valores=["P2"]))]), datos_con_titulo(0.1), {}, BASE)
    assert "saturada:P2" in avisos


def test_engine_titles_use_the_adjusted_share_of_the_egress_year():
    datos = datos_con_titulo(0.5)
    sem = 11
    ingresos = np.tile(BASE, (6, 1))
    neutro = proyectar(datos, Ajustes(ingresos=ingresos, mult=np.ones((sem, P, J, 5))), sem, 0, 1)
    titulacion = np.zeros((sem, P))
    titulacion[:, 0] = 10.0
    sube = proyectar(datos, Ajustes(ingresos=ingresos, mult=np.ones((sem, P, J, 5)), titulacion=titulacion), sem, 0, 1)
    assert np.array_equal(neutro.egresos, sube.egresos) and np.array_equal(neutro.matricula_activa, sube.matricula_activa)
    assert np.allclose(sube.titulados[0, :, 0], neutro.titulados[0, :, 0] * 0.6 / 0.5) and np.array_equal(sube.titulados[0, :, 1:], neutro.titulados[0, :, 1:])
    assert np.allclose(sube.cohortes_titulados[:, :, 0], neutro.cohortes_titulados[:, :, 0] * 0.6 / 0.5)
    zeros = proyectar(datos, Ajustes(ingresos=ingresos, mult=np.ones((sem, P, J, 5)), titulacion=np.zeros((sem, P))), sem, 0, 1)
    assert np.array_equal(zeros.titulados, neutro.titulados)  # bit-identical with a zero adjustment


def test_engine_rejects_a_title_adjustment_of_the_wrong_shape():
    datos = datos_con_titulo(0.5)
    with pytest.raises(ValueError, match="titulacion"):
        proyectar(datos, Ajustes(ingresos=np.tile(BASE, (6, 1)), mult=np.ones((11, P, J, 5)), titulacion=np.zeros((3, P))), 11, 0, 1)


# --------------------------------------------------------------------------- #
# Core: run, descriptor, sweep
# --------------------------------------------------------------------------- #
def test_titulacion_run_moves_only_titles():
    ins = insumos()
    base = nucleo.ejecutar(ins, esc([]))
    r = nucleo.ejecutar(ins, esc([palanca_dict("titulacion", 5.0, "pp")]))
    for serie in ("matricula_activa", "ingresos", "egresos", "eliminacion", "dejo_ucn", "cambio_programa"):
        assert [b.esperado for b in getattr(r.escenario, serie)] == [b.esperado for b in getattr(base.escenario, serie)]
    assert r.acumulado["titulados"] > 0 and r.acumulado["egresos"] == 0
    assert r.finanzas.ingreso_diferencia[-1].esperado == 0
    assert r.radiografia.model_dump() == base.radiografia.model_dump()


def test_titulacion_is_left_out_with_a_notice_when_titles_are_not_measurable_in_the_view():
    """The lever is dropped for that view only: every other figure is the one of the scenario without it, instead of rejecting the scenario."""
    ins = replace(insumos(), paquete=hacer_paquete(prop_titulo=0.5))
    otra, titulacion = palanca_dict("retencion_primer_anio", 2.0, "pp"), palanca_dict("titulacion", 5.0, "pp")
    con, sin = nucleo.ejecutar(ins, esc([otra, titulacion])), nucleo.ejecutar(ins, esc([otra]))
    assert "titulacion_omitida" in con.avisos and "titulacion_omitida" not in sin.avisos
    assert con.titulacion_medible is False and con.escenario.titulados is None and "titulados" not in con.acumulado
    fuera = {"avisos"}
    assert con.model_dump(exclude=fuera) == sin.model_dump(exclude=fuera)
    assert [a for a in con.avisos if a != "titulacion_omitida"] == sin.avisos
    assert [c.tipo for c in con.contribuciones] == ["retencion_primer_anio"]


def test_titulacion_alone_in_a_view_without_measurable_titles_gives_the_base():
    ins = replace(insumos(), paquete=hacer_paquete(prop_titulo=0.5))
    r = nucleo.ejecutar(ins, esc([palanca_dict("titulacion", 5.0, "pp")]))
    assert "titulacion_omitida" in r.avisos and r.escenario == r.base and r.contribuciones is None


def test_titulacion_for_the_ucn_still_acts_where_titles_are_measurable():
    """Only the view decides: the same scenario runs in a program without measurable titles (left out) and in the whole UCN (applied)."""
    paquete = hacer_paquete()
    prop = np.asarray(paquete.motor.prop_titulo, dtype=float).copy()
    prop[0] = 0.3
    ins = replace(insumos(), paquete=replace(paquete, motor=replace(paquete.motor, prop_titulo=prop)))
    codigos = list(paquete.motor.programas)
    lever = [palanca_dict("titulacion", 5.0, "pp")]
    ver = lambda i: nucleo.ejecutar(ins, esc(lever, {"tipo": "carreras", "valores": [codigos[i]]}))
    assert "titulacion_omitida" in ver(0).avisos
    assert "titulacion_omitida" not in ver(1).avisos and ver(1).acumulado["titulados"] > 0


def test_descriptor_of_the_new_lever_and_of_the_exit_share():
    ins = insumos()
    d = {p.tipo: p for p in nucleo.base(ins, "ucn", "").palancas}
    assert d["titulacion"].unidades == ["pp"] and (d["titulacion"].minimo, d["titulacion"].maximo) == (-20.0, 20.0)
    assert d["titulacion"].base == pytest.approx(90.0) and d["titulacion"].historico is None and d["titulacion"].medible is True
    assert d["titulacion"].parte_eliminacion is None
    for tipo in ("retencion_primer_anio", "salida_posterior"):
        assert 0.0 < d[tipo].parte_eliminacion < 1.0
    for tipo in ("matricula_nueva", "egreso_oportuno", "titulacion"):
        assert d[tipo].parte_eliminacion is None
    assert d["retencion_primer_anio"].supuesto_efecto is True
    sin = {p.tipo: p for p in nucleo.base(replace(ins, paquete=hacer_paquete(prop_titulo=0.5)), "ucn", "").palancas}
    assert sin["titulacion"].medible is False


def solicitud(tipo, valor, unidad, **extra) -> SolicitudBarrido:
    return SolicitudBarrido.model_validate({"alcance_vista": {"tipo": "ucn", "valores": []}, "horizonte_anios": 3, "agrupar_por": "carrera",
                                            "palanca": {"tipo": tipo, "valor": valor, "unidad": unidad, "aplicacion": {"modo": "inmediata"}, **extra},
                                            "realizaciones": 30, "semilla": 5})


def test_sweep_fills_delta_titulados_for_the_titulacion_template():
    ins = insumos()
    r = nucleo.barrido(ins, solicitud("titulacion", 5.0, "pp"))
    for fila in r.filas:
        completa = nucleo.ejecutar(ins, esc([palanca_dict("titulacion", 5.0, "pp", {"tipo": "carreras", "valores": [fila.grupo]})]))
        assert fila.delta_titulados == pytest.approx(completa.acumulado["titulados"], rel=1e-12, abs=1e-12) and fila.delta_titulados > 0
        assert fila.delta_matricula == 0 and fila.delta_egresos == 0
    assert all(f.delta_titulados is None for f in nucleo.barrido(ins, solicitud("matricula_nueva", 10.0, "porcentaje")).filas)


def test_sweep_titulacion_is_rejected_when_not_measurable():
    ins = replace(insumos(), paquete=hacer_paquete(prop_titulo=0.5))
    with pytest.raises(ErrorPalanca, match="titul"):
        nucleo.barrido(ins, solicitud("titulacion", 5.0, "pp"))


@pytest.mark.parametrize("tipo,valor,unidad", [("retencion_primer_anio", 20.0, "pp"), ("salida_posterior", -20.0, "porcentaje")])
def test_sweep_template_accepts_afecta_and_matches_a_full_run(tipo, valor, unidad):
    ins = insumos()
    r = nucleo.barrido(ins, solicitud(tipo, valor, unidad, afecta="eliminacion"))
    ambas = nucleo.barrido(ins, solicitud(tipo, valor, unidad))
    assert [f.delta_matricula for f in r.filas] != [f.delta_matricula for f in ambas.filas]
    for fila in r.filas:
        lever = palanca_dict(tipo, valor, unidad, {"tipo": "carreras", "valores": [fila.grupo]}) | {"afecta": "eliminacion"}
        completa = nucleo.ejecutar(ins, esc([lever]))
        assert fila.delta_matricula == pytest.approx(completa.diferencia.matricula_activa[-1].esperado, rel=1e-12, abs=1e-12)


def test_ambas_keeps_the_fingerprint_of_a_scenario_without_the_field():
    from app.services.simulador.quantum.identidad import huella
    sin = esc([palanca_dict("salida_posterior", -10.0, "porcentaje")])
    con = esc([palanca_dict("salida_posterior", -10.0, "porcentaje") | {"afecta": "ambas"}])
    otra = esc([palanca_dict("salida_posterior", -10.0, "porcentaje") | {"afecta": "abandono"}])
    assert huella(sin, "v1") == huella(con, "v1") != huella(otra, "v1")
