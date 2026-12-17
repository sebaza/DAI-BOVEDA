"""Financial health of the whole UCN (D151) and the AFD / FBD levers: the identities of the formula, the independence of the view scope, the
absence of data and the JSON package round trip (synthetic amounts only)."""
from __future__ import annotations

import copy
import dataclasses
import json

import numpy as np
import pytest

from app.services.simulador.quantum import nucleo, serializacion, sugerencias
from app.services.simulador.quantum.finanzas import SIN_INSTITUCIONAL
from app.services.simulador.quantum.palancas import CONTABLES, CONTABLES_INSTITUCION, ErrorPalanca
from tests.test_quantum_margen import con_costos
from tests.test_quantum_nucleo import esc, insumos, palanca
from tests.test_quantum_barrido import solicitud as solicitud_barrido


@pytest.fixture(autouse=True)
def _caches():
    nucleo.limpiar_caches()
    yield
    nucleo.limpiar_caches()


def fila(anio, pre=9.0e9, post=1.0e9, afd=2.0e9, fbd=0.5e9, otros=0.3e9, costos=11.0e9, honorarios=1.0e9) -> dict:
    return {"anio": anio, "aranceles_pregrado": pre, "aranceles_postgrado": post, "afd": afd, "fbd": fbd, "otros_ingresos": otros,
            "ingresos": pre + post + afd + fbd + otros, "costos": costos, "honorarios": honorarios}


INST = [fila(2023, pre=8.0e9, costos=10.0e9), fila(2024, pre=9.0e9, afd=2.2e9, costos=11.0e9), fila(2025, pre=9.6e9, afd=2.4e9, fbd=0.6e9, costos=12.0e9)]


def mundo(inst=INST, oficial=None):
    """Cost world of the margin tests plus the institutional totals; ``oficial`` is ``meta.oficial_ucn`` of the package."""
    ins = con_costos(meta={"institucional": {"anios": copy.deepcopy(inst)}} if inst is not None else {})
    if oficial is not None:
        ins = dataclasses.replace(ins, paquete=dataclasses.replace(ins.paquete, meta={**ins.paquete.meta, "oficial_ucn": oficial}))
    return ins


def pct(tipo, valor, alcance=None, aplicacion=None):
    p = palanca(tipo, valor, "porcentaje", alcance)
    if aplicacion:
        p["aplicacion"] = aplicacion
    return p


def serie(lado, campo):
    return np.array(getattr(lado, campo))


def correr(ins, palancas=None, **kw):
    return nucleo.ejecutar(ins, esc(palancas, **kw))


# ------------------------------------------------------------------------------------------------------ data
def test_alinear_reads_the_institutional_totals_ascending_and_ignores_malformed_ones():
    c = mundo().costos
    assert [f["anio"] for f in c.institucional] == [2023, 2024, 2025] and c.institucional[2]["afd"] == 2.4e9
    desordenado = mundo(inst=list(reversed(INST))).costos
    assert [f["anio"] for f in desordenado.institucional] == [2023, 2024, 2025]
    assert mundo(inst=None).costos.institucional is None
    for malo in ([], [{"anio": 2024}], [{**fila(2024), "afd": float("nan")}], [{**fila(2024), "afd": "x"}], [fila(2024), fila(2024)], "no es una lista"):
        assert mundo(inst=malo).costos.institucional is None, malo


def test_without_institutional_totals_there_is_no_health_and_the_rest_is_identical():
    sin, con = correr(mundo(inst=None), [pct("arancel", 5, None)]), correr(mundo(oficial=None), [pct("arancel", 5, None)])
    assert sin.salud is None and con.salud is not None
    a, b = sin.model_dump(mode="json"), con.model_dump(mode="json")
    b.pop("salud"), a.pop("salud")
    for campo in ("resultado", "resultado_por_referencia"):
        assert all(c.pop(campo) is None for c in a["contribuciones"]) and all(c.pop(campo) is not None for c in b["contribuciones"])
    b["supuestos"] = [s for s in b["supuestos"] if s not in nucleo.SUPUESTO_SALUD]
    assert a == b


def test_health_needs_finance_and_costs():
    assert correr(insumos()).salud is None  # finance, no costs
    sin_fin = dataclasses.replace(mundo(), fin=None)
    assert correr(sin_fin).salud is None


# ------------------------------------------------------------------------------------------------------ identities
def test_if_the_model_ran_at_the_enrolment_and_mix_of_the_reference_year_it_equals_the_planilla():
    previo = correr(mundo(inst=None))
    ib0, mb0 = previo.finanzas.ingreso_base[0].esperado, previo.base.matricula_activa[0].esperado
    inst = [fila(2024, pre=7.0e9), fila(2025, pre=ib0, afd=1.7e9, fbd=0.4e9, post=0.8e9, otros=0.1e9, costos=12.3e9)]
    r = correr(mundo(inst=inst, oficial=[{"anio": 2025, "matricula_oficial": mb0}, {"anio": 2024, "matricula_oficial": mb0 * 1.1}]))
    ref = next(x for x in r.salud.referencias if x.anio == 2025)
    assert ref.matricula == pytest.approx(mb0)
    assert ref.base.arancel[0] == pytest.approx(ib0, rel=1e-9)
    assert ref.base.ingresos[0] == pytest.approx(ib0 + 0.8e9 + 0.1e9 + 1.7e9 + 0.4e9, rel=1e-9)
    assert ref.base.costos[0] == pytest.approx(12.3e9, rel=1e-9)
    assert ref.base.resultado[0] == pytest.approx(ref.base.ingresos[0] - 12.3e9)
    assert ref.postgrado_otros == pytest.approx(0.9e9)


def test_without_levers_base_and_scenario_are_the_same_and_the_references_are_the_last_two_with_an_enrolment_figure():
    r = correr(mundo())
    assert [x.anio for x in r.salud.referencias] == [2024, 2025]  # serie sums: 2023 has a figure too, but only the last two count
    for ref in r.salud.referencias:
        assert ref.base == ref.escenario
    assert [f.anio for f in r.salud.historia] == [2023, 2024, 2025]
    assert r.salud.historia[1].resultado == pytest.approx(INST[1]["ingresos"] - INST[1]["costos"])
    solo_una = correr(mundo(oficial=[{"anio": 2025, "matricula_oficial": 3000.0}]))  # official figure replaces the series one for that year only
    assert [x.matricula for x in solo_una.salud.referencias] == [3006.0, 3000.0]


def test_a_year_without_any_enrolment_figure_is_not_a_reference():
    inst = [fila(2019), fila(2025)]  # the series start in 2022
    assert [x.anio for x in correr(mundo(inst=inst)).salud.referencias] == [2025]
    assert correr(mundo(inst=[fila(2019)])).salud is None


def test_afd_from_a_year_moves_only_income_and_result_by_that_share_of_the_amount():
    anios = {"modo": "desde", "desde": 2028}
    r = correr(mundo(), [pct("afd", 10, aplicacion=anios)], horizonte=3)
    assert r.anios == [2026, 2027, 2028, 2029]
    for ref in r.salud.referencias:
        afd_r = next(f for f in INST if f["anio"] == ref.anio)["afd"]
        d = lambda campo: serie(ref.escenario, campo) - serie(ref.base, campo)
        assert d("afd") == pytest.approx([0, 0, 0.1 * afd_r, 0.1 * afd_r])
        assert d("ingresos") == pytest.approx(d("afd")) and d("resultado") == pytest.approx(d("afd")) and d("estado") == pytest.approx(d("afd"))
        assert not d("costos").any() and not d("arancel").any() and not d("fbd").any()
        assert serie(ref.base, "afd") == pytest.approx([afd_r] * 4)
        assert (serie(ref.escenario, "resultado_p95") - serie(ref.escenario, "resultado_p5") == pytest.approx(
            serie(ref.base, "resultado_p95") - serie(ref.base, "resultado_p5")))  # the range covers only the enrolment: AFD does not widen it


def test_fbd_moves_only_the_fbd():
    r = correr(mundo(), [pct("fbd", -20)])
    ref = r.salud.referencias[-1]
    assert (serie(ref.escenario, "fbd") - serie(ref.base, "fbd"))[1:] == pytest.approx([-0.2 * INST[2]["fbd"]] * 3)
    assert not (serie(ref.escenario, "afd") - serie(ref.base, "afd")).any()


def test_an_arancel_lever_moves_the_tuition_by_the_same_proportion_as_the_model():
    r = correr(mundo(), [pct("arancel", 10)])
    f = r.finanzas
    razon = np.array([e.esperado / b.esperado for b, e in zip(f.ingreso_base, f.ingreso_escenario)])
    assert (razon[1:] != 1).all()
    for ref in r.salud.referencias:
        assert serie(ref.escenario, "arancel") / serie(ref.base, "arancel") == pytest.approx(razon)
        assert not (serie(ref.escenario, "costos") - serie(ref.base, "costos")).any()


def test_a_planta_lever_moves_only_the_cost_and_by_the_same_amount_as_the_direct_cost():
    r = correr(mundo(), [pct("planta_academica", 10)])
    dif = np.array([b.esperado for b in r.finanzas.margen.costo_diferencia])
    assert dif[1:].min() > 0
    for ref in r.salud.referencias:
        assert serie(ref.escenario, "costos") - serie(ref.base, "costos") == pytest.approx(dif)
        assert not (serie(ref.escenario, "ingresos") - serie(ref.base, "ingresos")).any()


def test_the_fee_follows_the_enrolment_of_the_scenario_and_the_rest_of_the_cost_does_not():
    r = correr(mundo(), [pct("matricula_nueva", 20)])
    dif = np.array([b.esperado for b in r.finanzas.margen.costo_diferencia])
    assert dif[1:].min() > 0  # more students, more fee
    for ref in r.salud.referencias:
        assert serie(ref.escenario, "costos") - serie(ref.base, "costos") == pytest.approx(dif)
        assert (serie(ref.escenario, "arancel") > serie(ref.base, "arancel"))[1:].all()
        assert (serie(ref.escenario, "afd") == serie(ref.base, "afd")).all()


def test_the_range_is_the_widened_enrolment_band_times_the_tuition():
    r = correr(mundo(), [pct("matricula_nueva", 20)])
    m = r.escenario.matricula_activa
    for ref in r.salud.referencias:
        e = ref.escenario
        for y in range(1, len(r.anios)):
            arancel = e.arancel[y]
            assert e.resultado_p5[y] == pytest.approx(e.resultado[y] - arancel * (1 - m[y].p5 / m[y].esperado))
            assert e.resultado_p95[y] == pytest.approx(e.resultado[y] + arancel * (m[y].p95 / m[y].esperado - 1))
            assert e.resultado_p5[y] < e.resultado[y] < e.resultado_p95[y]
    assert "solo el error de la matrícula" in r.salud.nota


def test_a_lever_scoped_to_one_faculty_changes_the_ucn_result_even_when_the_view_is_another_faculty():
    lever = pct("arancel", 10, {"tipo": "facultad", "valores": ["Ciencias"]})
    otra_vista = correr(mundo(), [lever], vista={"tipo": "facultad", "valores": ["Ingenieria"]})
    ucn = correr(mundo(), [lever])
    ref = otra_vista.salud.referencias[-1]
    assert (serie(ref.escenario, "resultado") - serie(ref.base, "resultado"))[1:].min() > 0
    assert otra_vista.salud.model_dump() == ucn.salud.model_dump()  # the view scope never changes it


def test_cut_year_is_never_touched_by_a_lever():
    ref = correr(mundo(), [pct("afd", 10), pct("planta_academica", 10)]).salud.referencias[0]
    assert ref.escenario.resultado[0] == pytest.approx(ref.base.resultado[0])


def test_a_degenerate_reference_is_skipped_and_without_any_there_is_no_health():
    assert correr(mundo(inst=[fila(2024, pre=0.0), fila(2025)])).salud.referencias[0].anio == 2025
    assert correr(mundo(inst=[fila(2024, pre=0.0), fila(2025, pre=0.0)])).salud is None


# ------------------------------------------------------------------------------------------------------ the levers
def test_afd_and_fbd_are_accounting_levers_with_their_own_range_and_scope():
    assert set(CONTABLES_INSTITUCION) == {"afd", "fbd"} and set(CONTABLES_INSTITUCION) <= set(CONTABLES)
    for tipo in ("afd", "fbd"):
        assert correr(mundo(), [pct(tipo, 50)]).salud is not None
        for malo in (51, -51):
            with pytest.raises(ErrorPalanca, match="entre -50 y 50"):
                correr(mundo(), [pct(tipo, malo)])
        with pytest.raises(ErrorPalanca, match="porcentaje"):
            correr(mundo(), [palanca(tipo, 5, "pp")])
        for alcance in ({"tipo": "facultad", "valores": ["Ciencias"]}, {"tipo": "sede", "valores": ["Coquimbo"]}, {"tipo": "carreras", "valores": ["A"]}):
            with pytest.raises(ErrorPalanca, match="toda la UCN"):
                correr(mundo(), [pct(tipo, 5, alcance)])
    with pytest.raises(ErrorPalanca, match="La suma"):
        correr(mundo(), [pct("afd", 30), pct("afd", 30)])


def test_the_levers_need_finance_costs_and_the_institutional_totals_with_a_clear_message():
    assert SIN_INSTITUCIONAL == "No hay datos de aportes del Estado cargados."
    with pytest.raises(ErrorPalanca, match=SIN_INSTITUCIONAL):
        correr(mundo(inst=None), [pct("afd", 5)])
    with pytest.raises(ErrorPalanca, match="costos"):
        correr(insumos(), [pct("fbd", 5)])
    with pytest.raises(ErrorPalanca, match="ingresos"):
        correr(dataclasses.replace(mundo(), fin=None), [pct("afd", 5)])


def test_the_levers_are_rejected_when_no_planilla_year_has_enrolment_instead_of_doing_nothing():
    ins = mundo(inst=[fila(2012)])
    assert correr(ins).salud is None
    with pytest.raises(ErrorPalanca, match=SIN_INSTITUCIONAL):
        correr(ins, [pct("afd", 10)])


def test_the_engine_ignores_them_the_sweep_rejects_them_and_the_enrolment_does_not_move():
    sin, con = correr(mundo()), correr(mundo(), [pct("afd", 10), pct("fbd", 10)])
    assert con.base.matricula_activa == sin.base.matricula_activa and con.escenario.matricula_activa == con.base.matricula_activa
    assert "contable_sin_efecto_matricula" in con.avisos
    for tipo in ("afd", "fbd"):
        with pytest.raises(ErrorPalanca, match="regla contable"):
            nucleo.barrido(mundo(), solicitud_barrido(tipo, 5.0, "porcentaje"))


def test_the_descriptor_offers_them_only_with_the_totals_and_for_the_whole_ucn():
    tipos = lambda ins, tipo="ucn", valor="": {p.tipo for p in nucleo.base(ins, tipo, valor).palancas}
    assert {"afd", "fbd"} <= tipos(mundo())
    assert not {"afd", "fbd"} & tipos(mundo(inst=None))
    assert not {"afd", "fbd"} & tipos(insumos())
    assert not {"afd", "fbd"} & tipos(mundo(), "facultad", "Ingenieria") and not {"afd", "fbd"} & tipos(mundo(), "carreras", "A")
    d = next(p for p in nucleo.base(mundo(), "ucn", "").palancas if p.tipo == "afd")
    assert (d.unidades, d.minimo, d.maximo) == (["porcentaje"], -50.0, 50.0)


def test_the_text_assistant_offers_them_only_where_the_core_does():
    assert {"afd", "fbd"} <= set(sugerencias.QUE_HACE) and "toda la UCN" in sugerencias.QUE_HACE["afd"] and "toda la UCN" in sugerencias.QUE_HACE["fbd"]
    tipos = lambda ins: {v["tipo"] for v in sugerencias._variables(ins, nucleo.Alcance(tipo="ucn", valores=[]), None)}
    assert {"afd", "fbd"} <= tipos(mundo()) and not {"afd", "fbd"} & tipos(mundo(inst=None)) and not {"afd", "fbd"} & tipos(insumos())
    en_facultad = sugerencias._variables(mundo(), nucleo.Alcance(tipo="facultad", valores=["Ingenieria"]), None)
    assert not {"afd", "fbd"} & {v["tipo"] for v in en_facultad}
    publicado = sugerencias.documento_contexto(mundo())  # published without costs: nothing about them
    assert "afd" not in publicado["esquema"]["properties"]["sugerencias"]["items"]["properties"]["tipo"]["enum"]
    assert "afd" in sugerencias.documento_contexto(mundo(), con_costos=True)["esquema"]["properties"]["sugerencias"]["items"]["properties"]["tipo"]["enum"]


# ------------------------------------------------------------------------------------------------------ why it changes
def test_contributions_carry_the_ucn_result_change_at_every_reference_and_the_last_one_is_resultado():
    r = correr(mundo(), [pct("afd", 10)])
    c = r.contribuciones[0]
    assert len(c.resultado_por_referencia) == len(r.salud.referencias) == 2 and c.resultado_por_referencia[-1] == c.resultado
    for serie_ref, ref in zip(c.resultado_por_referencia, r.salud.referencias):
        assert serie_ref == pytest.approx(serie(ref.escenario, "resultado") - serie(ref.base, "resultado"))
    assert c.resultado_por_referencia[0] != pytest.approx(c.resultado)  # the AFD of each planilla year is different
    assert correr(mundo(inst=None), [pct("arancel", 5)]).contribuciones[0].resultado_por_referencia is None


def test_contributions_carry_the_ucn_result_change_of_each_type_with_the_last_reference():
    r = correr(mundo(), [pct("afd", 10), pct("fbd", 20), pct("arancel", 5)])
    por_tipo = {c.tipo: c for c in r.contribuciones}
    ref = r.salud.referencias[-1]
    assert por_tipo["afd"].resultado == pytest.approx([0] + [0.1 * INST[2]["afd"]] * 3)
    assert por_tipo["fbd"].resultado == pytest.approx([0] + [0.2 * INST[2]["fbd"]] * 3)
    assert por_tipo["arancel"].resultado[0] == 0 and min(por_tipo["arancel"].resultado[1:]) > 0
    solo = correr(mundo(), [pct("arancel", 5)])  # one type: the contribution is the whole change of the result
    assert solo.contribuciones[0].resultado == pytest.approx(serie(solo.salud.referencias[-1].escenario, "resultado") - serie(solo.salud.referencias[-1].base, "resultado"))
    assert ref.anio == 2025


def test_contributions_of_a_stock_lever_include_the_fee_and_the_tuition():
    r = correr(mundo(), [pct("matricula_nueva", 20), pct("afd", 5)])
    por_tipo = {c.tipo: c for c in r.contribuciones}
    ref = r.salud.referencias[-1]
    assert por_tipo["matricula_nueva"].resultado[-1] != 0 and por_tipo["afd"].resultado[-1] == pytest.approx(0.05 * INST[2]["afd"])
    total = serie(ref.escenario, "resultado") - serie(ref.base, "resultado")
    assert total[-1] == pytest.approx(por_tipo["matricula_nueva"].resultado[-1] + por_tipo["afd"].resultado[-1], rel=0.05)


# ------------------------------------------------------------------------------------------------------ outputs and package
def test_json_export_includes_health_and_the_csv_does_not():
    ins, e = mundo(), esc([pct("afd", 10)])
    r = nucleo.ejecutar(ins, e)
    doc = json.loads(nucleo.exportar_json(e, r))
    assert doc["resultado"]["salud"]["referencias"][0]["escenario"]["afd"] and any("planilla" in s for s in doc["resultado"]["supuestos"])
    assert "salud" not in nucleo.exportar_csv(e, r) and "afd" not in nucleo.exportar_csv(e, r)


def test_the_package_with_costs_round_trips_through_json_and_the_default_package_has_no_health():
    ins, e = mundo(), esc([pct("afd", 10), pct("planta_academica", 5)])
    antes = nucleo.ejecutar(ins, e)
    doc = serializacion.insumos_a_json(ins, con_costos=True)
    texto = json.dumps(doc, allow_nan=False)
    nucleo.limpiar_caches()
    despues = nucleo.ejecutar(serializacion.insumos_de_json(json.loads(texto)), e)
    assert antes.salud is not None and despues.model_dump() == antes.model_dump()
    assert isinstance(serializacion.insumos_de_json(json.loads(texto)).costos.institucional, tuple)
    por_defecto = json.dumps(serializacion.insumos_a_json(ins), allow_nan=False)
    assert "institucional" not in por_defecto and "aranceles_postgrado" not in por_defecto
    assert nucleo.ejecutar(serializacion.insumos_de_json(json.loads(por_defecto)), esc()).salud is None


def test_an_old_package_without_the_field_loads_and_works_as_before():
    doc = json.loads(json.dumps(serializacion.insumos_a_json(mundo(), con_costos=True)))
    doc["costos"]["campos"].pop("institucional")
    ins = serializacion.insumos_de_json(doc)
    assert ins.costos.institucional is None
    r = nucleo.ejecutar(ins, esc([pct("arancel", 5)]))
    assert r.salud is None and r.finanzas.margen is not None
    with pytest.raises(ErrorPalanca, match=SIN_INSTITUCIONAL):
        nucleo.ejecutar(ins, esc([pct("afd", 5)]))
