"""Teaching margin of DAI Quantum (D142, stage 2): the two cost levers, the cost per realization and the margin of a run (synthetic amounts only).

Synthetic cost document: A and B (Ingenieria) have their own amounts, C (Ciencias) has none and borrows the UCN rate. Both own programs have a fee of
1.2 M per student, so the UCN rate is 1.2 M too; the income of every program is 3.472 M per student (0.4 x 3.1 M + 0.6 x 3.72 M)."""
from __future__ import annotations

import csv
import dataclasses
import io
import json
from types import SimpleNamespace

import numpy as np
import pytest

from app.services.simulador.quantum import costos as modulo_costos
from app.services.simulador.quantum import datos, finanzas as modulo_finanzas, nucleo, serializacion
from app.services.simulador.quantum.identidad import huella
from app.services.simulador.quantum.palancas import CONTABLES, CONTABLES_COSTO, ErrorPalanca, Escenario
from tests.test_quantum_api import _h, LECTOR, api, estado, repo_esc, con_finanzas, guardar, esc as cuerpo, palanca as palanca_api  # noqa: F401
from tests.test_quantum_barrido import completa, por_grupo, solicitud
from tests.test_quantum_nucleo import esc, insumos, palanca

HON = 1.2e6
INGRESO = 3.472e6


@pytest.fixture(autouse=True)
def _caches():
    nucleo.limpiar_caches()
    yield
    nucleo.limpiar_caches()


def entrada(cod, facultad, planta=0.0, honorarios=0.0, otros=0.0, n_base=0, fuente="programa", investigacion=None) -> dict:
    d = {"cod_programa": cod, "facultad": facultad, "planta": planta, "honorarios": honorarios, "otros": otros, "n_base": n_base, "fuente": fuente}
    if investigacion is not None:
        d["investigacion"] = investigacion
    return d


BUCKETS = {"comunes": {"planta": 50e6, "honorarios": 10e6, "otros": 5e6, "investigacion": 20e6},
           "sin_repartir": {"planta": 1e6, "honorarios": 2e6, "otros": 3e6, "investigacion": 0.5e6},
           "fuera_del_modelo": {"planta": 7e6, "honorarios": 0.0, "otros": -1e6, "investigacion": 1e6}}
META = {"version_datos": "c1", "anio_base": 2024, "anio_costos": 2023, "moneda": "pesos", "totales": {}, "buckets": BUCKETS}
DOCS = [entrada("A", "Ingenieria", planta=400e6, honorarios=120e6, otros=80e6, investigacion=100e6, n_base=100),
        entrada("B", "Ingenieria", planta=200e6, honorarios=60e6, otros=20e6, investigacion=40e6, n_base=50),
        entrada("C", "Ciencias", fuente="sin_datos", investigacion=0.0)]
# UCN pool (A + B, 150 students): planta 4 M, otros 666 666.67, fee 1.2 M, research 933 333.33 per student.


def con_costos(meta=None, docs=None):
    ins = insumos()
    return dataclasses.replace(ins, costos=modulo_costos.alinear(docs or DOCS, {**META, **(meta or {})}, ins.paquete.motor))


def sin_buckets():
    ins = insumos()
    return dataclasses.replace(ins, costos=modulo_costos.alinear(DOCS, {k: v for k, v in META.items() if k != "buckets"}, ins.paquete.motor))


def comp(m, nombre):
    return next(c for c in m.componentes if c.componente == nombre)


def esperados(bandas):
    return np.array([b.esperado for b in bandas])


CARRERA_A = {"tipo": "carreras", "valores": ["A"]}


# ------------------------------------------------------------------------------------------------------ pure layer
def test_no_asignado_adds_the_three_components_of_every_bucket_and_never_the_research():
    c = con_costos().costos
    assert c.no_asignado == {"comunes": 65e6, "sin_repartir": 6e6, "fuera_del_modelo": 6e6}
    assert c.anio_costos == 2023 and c.anio_base == 2024


def test_a_document_without_buckets_has_nothing_unassigned():
    assert sin_buckets().costos.no_asignado == {}


def test_without_percentages_the_cost_is_exactly_what_it_was():
    c = con_costos().costos
    m = np.array([[100.0, 50.0, 10.0], [120.0, 40.0, 20.0]])
    sin = modulo_costos.componentes(c, m, m)
    con = modulo_costos.componentes(c, m, m, planta_pct=None, honorarios_pct=None)
    assert all(np.array_equal(sin[k], con[k]) for k in sin)
    assert np.array_equal(modulo_costos.investigacion(c, m), modulo_costos.investigacion(c, m, None))


def test_percentages_scale_planta_research_and_fee_but_not_otros():
    c = con_costos().costos
    m = np.array([[100.0, 50.0, 10.0], [120.0, 40.0, 20.0]])
    p, h = np.full((2, 3), 10.0), np.full((2, 3), -50.0)
    base, esc_ = modulo_costos.componentes(c, m, m), modulo_costos.componentes(c, m, m, p, h)
    assert np.allclose(esc_["planta"], 1.1 * base["planta"]) and np.allclose(esc_["honorarios"], 0.5 * base["honorarios"])
    assert np.array_equal(esc_["otros"], base["otros"])
    assert np.allclose(modulo_costos.investigacion(c, m, p), 1.1 * modulo_costos.investigacion(c, m))
    assert np.allclose(modulo_costos.costo(c, m, m, p, h), esc_["planta"] + esc_["otros"] + esc_["honorarios"])
    # hand computed, program A, year 0: planta 400 M x 1.1 + otros 80 M + fee 1.2 M x 100 x 0.5
    assert modulo_costos.costo(c, m, m, p, h)[0, 0] == pytest.approx(440e6 + 80e6 + 60e6)


def test_realization_arrays_broadcast_to_realizations_years_programs():
    c = con_costos().costos
    rng = np.random.default_rng(1)
    m = rng.uniform(10, 100, (4, 2, 3))  # (R + 1, A, P)
    b = rng.uniform(10, 100, (4, 2, 3))
    p, h = np.full((2, 3), 5.0), np.full((2, 3), -10.0)
    r = modulo_costos.componentes(c, m, b, p, h)
    assert all(r[k].shape == (4, 2, 3) for k in ("planta", "otros", "honorarios"))
    for i in range(4):  # each realization is the (A, P) computation on its own rows: the borrowed rates follow ITS base run
        uno = modulo_costos.componentes(c, m[i], b[i], p, h)
        assert all(np.allclose(r[k][i], uno[k]) for k in uno)
    assert modulo_costos.investigacion(c, b, p).shape == (4, 2, 3)


# ------------------------------------------------------------------------------------------------------ levers
def test_the_cost_levers_are_accounting_levers():
    assert CONTABLES_COSTO == ("planta_academica", "honorarios_hora")
    assert set(CONTABLES_COSTO) < set(CONTABLES) and {"arancel", "cobertura_gratuidad", "becas_propias"} < set(CONTABLES)


MOTOR = SimpleNamespace(programas=("A", "B"), facultad=("F1", "F2"), sede=("S1", "S1"), corte="202610")


def escenario(palancas, horizonte=3) -> Escenario:
    return Escenario.model_validate({"nombre": "t", "alcance_vista": {"tipo": "ucn"}, "horizonte_anios": horizonte, "palancas": palancas,
                                     "semilla": 1, "realizaciones": 10})


def test_the_cost_adjustments_follow_scope_timing_and_leave_the_cut_year_alone():
    e = escenario([{**palanca("planta_academica", 10.0, "porcentaje", {"tipo": "facultad", "valores": ["F1"]}),
                    "aplicacion": {"modo": "gradual", "desde": 2027, "hasta": 2028}},
                   {**palanca("honorarios_hora", -20.0, "porcentaje", {"tipo": "sede", "valores": ["S1"]}), "aplicacion": {"modo": "desde", "desde": 2028}}])
    aj = modulo_costos.resolver_costos(e, MOTOR)
    assert aj.planta_pct[:, 0].tolist() == [0.0, 5.0, 10.0, 10.0] and aj.planta_pct[:, 1].tolist() == [0.0] * 4
    assert aj.honorarios_pct[:, 0].tolist() == [0.0, 0.0, -20.0, -20.0] and aj.honorarios_pct[:, 1].tolist() == [0.0, 0.0, -20.0, -20.0]


def test_the_cost_adjustments_ignore_the_other_levers_and_the_other_adjustments_ignore_these():
    e = escenario([palanca("matricula_nueva", 10.0, "porcentaje"), palanca("arancel", 5.0, "porcentaje")])
    assert not modulo_costos.resolver_costos(e, MOTOR).planta_pct.any()
    e = escenario([palanca("planta_academica", 10.0, "porcentaje")])
    aj = modulo_finanzas.resolver_finanzas(e, MOTOR)
    assert aj.es_neutro() and aj.arancel_pct.shape == (4, 2)


def test_two_cost_levers_adding_beyond_the_range_are_refused():
    e = escenario([palanca("planta_academica", 15.0, "porcentaje"), palanca("planta_academica", 10.0, "porcentaje", {"tipo": "carreras", "valores": ["A"]})])
    with pytest.raises(ErrorPalanca):
        modulo_costos.resolver_costos(e, MOTOR)
    e = escenario([palanca("honorarios_hora", 30.0, "porcentaje"), palanca("honorarios_hora", 30.0, "porcentaje")])
    with pytest.raises(ErrorPalanca, match="honorarios_hora"):
        modulo_costos.resolver_costos(e, MOTOR)
    with pytest.raises(ErrorPalanca, match="honorarios_hora"):
        nucleo.ejecutar(con_costos(), esc([palanca("honorarios_hora", 30.0, "porcentaje")] * 2))


@pytest.mark.parametrize("tipo,valor", [("planta_academica", 21.0), ("planta_academica", -21.0), ("honorarios_hora", 51.0), ("honorarios_hora", -51.0)])
def test_the_value_of_a_cost_lever_has_a_range(tipo, valor):
    with pytest.raises(ErrorPalanca):
        nucleo.ejecutar(con_costos(), esc([palanca(tipo, valor, "porcentaje")]))
    with pytest.raises(ErrorPalanca):
        nucleo.ejecutar(con_costos(), esc([palanca(tipo, 1.0, "pp")]))


def test_a_cost_lever_is_refused_on_single_programs_but_not_on_a_sede_or_a_faculty():
    with pytest.raises(ErrorPalanca, match="varias carreras"):
        nucleo.ejecutar(con_costos(), esc([palanca("planta_academica", 5.0, "porcentaje", CARRERA_A)]))
    for alcance in ({"tipo": "facultad", "valores": ["Ingenieria"]}, {"tipo": "sede", "valores": ["Coquimbo"]}):
        nucleo.ejecutar(con_costos(), esc([palanca("honorarios_hora", 5.0, "porcentaje", alcance)]))


def test_a_cost_lever_needs_costs_and_finance():
    e = esc([palanca("planta_academica", 5.0, "porcentaje")])
    with pytest.raises(ErrorPalanca, match="No hay datos de costos cargados."):
        nucleo.ejecutar(insumos(), e)
    sin_fin = dataclasses.replace(con_costos(), fin=None)
    with pytest.raises(ErrorPalanca, match="No hay datos de ingresos cargados"):
        nucleo.ejecutar(sin_fin, e)
    with pytest.raises(ErrorPalanca, match="No hay datos de costos cargados."):
        modulo_finanzas.validar_finanzas(e, MOTOR, insumos().fin)
    modulo_finanzas.validar_finanzas(esc([palanca("arancel", 5.0, "porcentaje")]), MOTOR, insumos().fin)  # the old levers need no costs
    modulo_finanzas.validar_finanzas(e, insumos().paquete.motor, insumos().fin, con_costos().costos)


def test_the_sweep_still_refuses_the_cost_levers():
    with pytest.raises(ErrorPalanca, match="regla contable"):
        nucleo.barrido(con_costos(), solicitud("planta_academica", 5.0, "porcentaje"))


def test_a_cost_lever_does_not_touch_the_stock_nor_the_revenue():
    ins = con_costos()
    r = nucleo.ejecutar(ins, esc([palanca("planta_academica", 10.0, "porcentaje"), palanca("honorarios_hora", -30.0, "porcentaje")]))
    assert all(b.esperado == 0.0 for b in r.diferencia.matricula_activa) and all(b.esperado == 0.0 for b in r.finanzas.ingreso_diferencia)
    assert "contable_sin_efecto_matricula" in r.avisos


# ------------------------------------------------------------------------------------------------------ formula and levers on a run
def test_cost_and_margin_of_a_program_follow_the_formula():
    r = nucleo.ejecutar(con_costos(), esc(vista=CARRERA_A))
    m = r.finanzas.margen
    assert (m.version_costos, m.anio_costos) == ("c1", 2023)
    assert m.nota == "Costo directo de 2023 repartido según los ramos que toma cada carrera. No incluye rectoría ni vicerrectorías."
    for a, b in enumerate(r.base.matricula_activa):
        mat = b.esperado
        costo = 400e6 + 80e6 + HON * mat
        assert m.costo_base[a].esperado == pytest.approx(costo) and m.costo_escenario[a].esperado == pytest.approx(costo)
        assert r.finanzas.ingreso_base[a].esperado == pytest.approx(INGRESO * mat)
        assert m.margen_base[a].esperado == pytest.approx(INGRESO * mat - costo)
        assert m.margen_diferencia[a].esperado == pytest.approx(0.0, abs=1e-6)
        assert m.investigacion_base[a] == pytest.approx(100e6) == pytest.approx(m.investigacion_escenario[a])


def test_an_intake_lever_moves_only_the_fee():
    r = nucleo.ejecutar(con_costos(), esc([palanca("matricula_nueva", 20.0, "porcentaje")]))
    m = r.finanzas.margen
    assert any(d.esperado > 0 for d in r.diferencia.matricula_activa)
    for nombre in ("planta", "otros"):
        assert comp(m, nombre).escenario == pytest.approx(comp(m, nombre).base)
    assert m.investigacion_escenario == pytest.approx(m.investigacion_base)
    for a, d in enumerate(r.diferencia.matricula_activa):
        assert comp(m, "honorarios").escenario[a] - comp(m, "honorarios").base[a] == pytest.approx(HON * d.esperado)
        assert m.costo_diferencia[a].esperado == pytest.approx(HON * d.esperado)
        # expected margin change = income change - cost change
        assert m.margen_diferencia[a].esperado == pytest.approx(r.finanzas.ingreso_diferencia[a].esperado - m.costo_diferencia[a].esperado)
        assert m.margen_diferencia[a].esperado == pytest.approx((INGRESO - HON) * d.esperado)


def test_planta_plus_ten_percent_moves_planta_and_research_only():
    r = nucleo.ejecutar(con_costos(), esc([palanca("planta_academica", 10.0, "porcentaje")]))
    m = r.finanzas.margen
    pb, pe = comp(m, "planta"), comp(m, "planta")
    assert pe.escenario[0] == pytest.approx(pb.base[0])  # the cut year is never touched
    for a in range(1, len(r.anios)):
        assert pe.escenario[a] == pytest.approx(1.1 * pb.base[a])
        assert m.investigacion_escenario[a] == pytest.approx(1.1 * m.investigacion_base[a])
        assert m.margen_diferencia[a].esperado == pytest.approx(-0.1 * pb.base[a])
    for nombre in ("honorarios", "otros"):
        assert comp(m, nombre).escenario == pytest.approx(comp(m, nombre).base)
    assert m.investigacion_escenario[0] == pytest.approx(m.investigacion_base[0])


def test_fee_plus_ten_percent_moves_only_the_fee():
    r = nucleo.ejecutar(con_costos(), esc([palanca("honorarios_hora", 10.0, "porcentaje")]))
    m = r.finanzas.margen
    hb = comp(m, "honorarios")
    assert hb.escenario[0] == pytest.approx(hb.base[0])
    for a in range(1, len(r.anios)):
        assert hb.escenario[a] == pytest.approx(1.1 * hb.base[a])
        assert m.costo_diferencia[a].esperado == pytest.approx(0.1 * hb.base[a])
    for nombre in ("planta", "otros"):
        assert comp(m, nombre).escenario == pytest.approx(comp(m, nombre).base)
    assert m.investigacion_escenario == pytest.approx(m.investigacion_base)


def test_cost_levers_follow_their_timing():
    ins = con_costos()
    y0 = int(str(ins.paquete.motor.corte)[:4])
    lever = palanca("planta_academica", 20.0, "porcentaje")
    gradual = {**lever, "aplicacion": {"modo": "gradual", "desde": y0 + 1, "hasta": y0 + 2}}
    r = nucleo.ejecutar(ins, esc([gradual]))
    m = r.finanzas.margen
    pb = comp(m, "planta")
    factores = [pe / b for pe, b in zip(pb.escenario, pb.base)]
    assert factores == pytest.approx([1.0, 1.1, 1.2, 1.2])
    r = nucleo.ejecutar(ins, esc([{**lever, "aplicacion": {"modo": "desde", "desde": y0 + 3}}]))
    pb = comp(r.finanzas.margen, "planta")
    assert [pe / b for pe, b in zip(pb.escenario, pb.base)] == pytest.approx([1.0, 1.0, 1.0, 1.2])


def test_borrowed_fixed_amounts_stay_at_the_base_enrolment_under_an_intake_lever():
    ins = con_costos()
    vista = {"tipo": "carreras", "valores": ["C"]}
    r = nucleo.ejecutar(ins, esc([palanca("matricula_nueva", 30.0, "porcentaje", {"tipo": "carreras", "valores": ["C"]})], vista=vista))
    m = r.finanzas.margen
    assert any(d.esperado > 0 for d in r.diferencia.matricula_activa)
    for a, b in enumerate(r.base.matricula_activa):
        assert comp(m, "planta").base[a] == pytest.approx(4e6 * b.esperado)
        assert comp(m, "planta").escenario[a] == pytest.approx(comp(m, "planta").base[a])
        assert comp(m, "otros").escenario[a] == pytest.approx(100e6 / 150 * b.esperado)
        assert comp(m, "honorarios").escenario[a] == pytest.approx(HON * r.escenario.matricula_activa[a].esperado)


def test_the_margin_is_computed_per_realization_never_from_percentiles():
    ins = con_costos()
    c = ins.costos
    solo_honorarios = dataclasses.replace(c, planta=c.planta * 0, otros=c.otros * 0, planta_por_est=c.planta_por_est * 0, otros_por_est=c.otros_por_est * 0,
                                          investigacion=None, investigacion_por_est=None)
    r = nucleo.ejecutar(dataclasses.replace(ins, costos=solo_honorarios), esc(vista=CARRERA_A, realizaciones=40))
    m = r.finanzas.margen
    k = 1.0 - HON / INGRESO  # cost and income are both proportional to the stock of each realization
    assert m.investigacion_base is None and m.investigacion_escenario is None
    for a in range(1, len(r.anios)):
        ing, mb, cb = r.finanzas.ingreso_base[a], m.margen_base[a], m.costo_base[a]
        assert ing.p95 > ing.p5  # the bands have width
        for campo in ("esperado", "p5", "p50", "p95"):
            assert getattr(mb, campo) == pytest.approx(k * getattr(ing, campo))
            assert getattr(cb, campo) == pytest.approx((1 - k) * getattr(ing, campo))
        assert mb.p5 != pytest.approx(ing.p5 - cb.p95)  # subtracting percentiles would give a wider, wrong band


def test_the_unit_rows_add_up_to_the_scope_and_mirror_the_revenue_rows():
    r = nucleo.ejecutar(con_costos(), esc([palanca("matricula_nueva", 20.0, "porcentaje"), palanca("planta_academica", 5.0, "porcentaje")]))
    f, m = r.finanzas, r.finanzas.margen
    assert [(u.tipo, u.codigo, u.nombre, u.facultad) for u in m.unidades] == [(u.tipo, u.codigo, u.nombre, u.facultad) for u in f.unidades]
    carreras = [u for u in m.unidades if u.tipo == "carrera"]
    for campo in ("costo_base", "costo_escenario", "margen_base", "margen_escenario", "investigacion_base", "investigacion_escenario"):
        assert sum(getattr(u, campo) for u in carreras) == pytest.approx({
            "costo_base": m.costo_base[-1].esperado, "costo_escenario": m.costo_escenario[-1].esperado, "margen_base": m.margen_base[-1].esperado,
            "margen_escenario": m.margen_escenario[-1].esperado, "investigacion_base": m.investigacion_base[-1],
            "investigacion_escenario": m.investigacion_escenario[-1]}[campo])
        for fac in {u.facultad for u in carreras}:
            fila = next(u for u in m.unidades if u.tipo == "facultad" and u.codigo == fac)
            assert getattr(fila, campo) == pytest.approx(sum(getattr(u, campo) for u in carreras if u.facultad == fac))
    for u, ing in zip(m.unidades, f.unidades):
        assert u.margen_base == pytest.approx(ing.base - u.costo_base) and u.margen_escenario == pytest.approx(ing.escenario - u.costo_escenario)


def test_programs_that_borrow_a_rate_are_listed_with_their_weight():
    r = nucleo.ejecutar(con_costos(), esc())
    m = r.finanzas.margen
    c = next(u for u in m.unidades if u.tipo == "carrera" and u.codigo == "C")
    assert m.carreras_sin_datos == ["C"]
    assert m.peso_costos_ajenos == pytest.approx(c.costo_base / m.costo_base[-1].esperado) and 0 < m.peso_costos_ajenos < 1
    solo_a = nucleo.ejecutar(con_costos(), esc(vista=CARRERA_A)).finanzas.margen
    assert solo_a.carreras_sin_datos == [] and solo_a.peso_costos_ajenos is None


def test_the_unassigned_costs_only_travel_with_the_whole_ucn_view():
    ins = con_costos()
    assert nucleo.ejecutar(ins, esc()).finanzas.margen.no_asignado == {"comunes": 65e6, "sin_repartir": 6e6, "fuera_del_modelo": 6e6}
    assert nucleo.ejecutar(ins, esc(vista={"tipo": "facultad", "valores": ["Ingenieria"]})).finanzas.margen.no_asignado is None
    assert nucleo.ejecutar(sin_buckets(), esc()).finanzas.margen.no_asignado is None


def test_research_is_none_when_the_document_does_not_say():
    ins = insumos()
    docs = [{k: v for k, v in d.items() if k != "investigacion"} for d in DOCS]
    ins = dataclasses.replace(ins, costos=modulo_costos.alinear(docs, META, ins.paquete.motor))
    m = nucleo.ejecutar(ins, esc()).finanzas.margen
    assert m.investigacion_base is None and m.investigacion_escenario is None
    assert all(u.investigacion_base is None and u.investigacion_escenario is None for u in m.unidades)


# ------------------------------------------------------------------------------------------------------ without costs
def test_without_costs_there_is_no_margin_and_everything_else_is_the_same():
    palancas = [palanca("matricula_nueva", 10.0, "porcentaje"), palanca("arancel", 5.0, "porcentaje")]
    sin = nucleo.ejecutar(insumos(), esc(palancas))
    con = nucleo.ejecutar(con_costos(), esc(palancas))
    assert sin.finanzas.margen is None and con.finanzas.margen is not None
    a, b = sin.model_dump(), con.model_dump()
    assert b["finanzas"].pop("margen") is not None and a["finanzas"].pop("margen") is None
    # the campus block carries the same cost document (D143): its cost fields are the only other difference
    assert a["campus"].pop("costos") is None and b["campus"].pop("costos") is not None
    # the per-variable contributions (D150) carry the margin change only with costs
    assert all(c.pop("margen") is None for c in a["contribuciones"]) and all(c.pop("margen") is not None for c in b["contribuciones"])
    for doc, con_dato in ((a, False), (b, True)):
        for fila in [x for u in doc["campus"]["unidades"] for x in (u, *u["carreras"])]:
            assert all((fila.pop(k) is not None) == con_dato for k in ("costo_base", "costo_escenario"))
            fila.pop("investigacion_base"), fila.pop("investigacion_escenario")
    assert a == b
    assert nucleo.ejecutar(insumos(con_finanzas=False), esc()).finanzas is None


def test_the_fingerprint_follows_the_cost_version():
    e = esc()
    assert huella(e, "v1", "", "f1") != huella(e, "v1", "", "f1", "c1")
    assert nucleo.ejecutar(con_costos(), e) is not nucleo.ejecutar(con_costos({"version_datos": "c2"}), e)


# ------------------------------------------------------------------------------------------------------ package
def test_the_default_package_carries_no_costs_and_runs_the_same_without_them():
    ins = con_costos()
    doc = serializacion.insumos_a_json(ins)
    texto = json.dumps(doc, allow_nan=False).lower()
    assert "costos" not in doc and "costo" not in texto and "400000000" not in texto and "no_asignado" not in texto
    assert texto == json.dumps(serializacion.insumos_a_json(insumos()), allow_nan=False).lower()  # byte-identical to a package without costs
    del_json = serializacion.insumos_de_json(json.loads(json.dumps(doc)))
    assert del_json.costos is None
    r = nucleo.ejecutar(del_json, esc([palanca("matricula_nueva", 10.0, "porcentaje")]))
    assert r.finanzas.margen is None
    assert r.model_dump() == nucleo.ejecutar(insumos(), esc([palanca("matricula_nueva", 10.0, "porcentaje")])).model_dump()
    with pytest.raises(ErrorPalanca, match="No hay datos de costos cargados."):
        nucleo.ejecutar(del_json, esc([palanca("planta_academica", 5.0, "porcentaje")]))


def test_a_package_with_costs_round_trips_to_an_identical_run():
    ins = con_costos()
    doc = serializacion.insumos_a_json(ins, con_costos=True)
    assert "costos" in doc
    de_vuelta = serializacion.insumos_de_json(json.loads(json.dumps(doc, allow_nan=False)))
    assert de_vuelta.costos.no_asignado == ins.costos.no_asignado and de_vuelta.costos.version == "c1" and de_vuelta.costos.anio_costos == 2023
    e = esc([palanca("matricula_nueva", 10.0, "porcentaje"), palanca("planta_academica", 5.0, "porcentaje"),
             palanca("honorarios_hora", -10.0, "porcentaje", {"tipo": "facultad", "valores": ["Ingenieria"]})])
    nucleo.limpiar_caches()
    a = nucleo.ejecutar(ins, e).model_dump()
    nucleo.limpiar_caches()
    b = nucleo.ejecutar(de_vuelta, e).model_dump()
    assert a == b and b["finanzas"]["margen"]["no_asignado"] == ins.costos.no_asignado


# ------------------------------------------------------------------------------------------------------ sweep
@pytest.mark.parametrize("agrupar,grupos", [("carrera", {"A": ["A"], "B": ["B"], "C": ["C"]}), ("facultad", {"Ingenieria": ["A", "B"], "Ciencias": ["C"]})])
def test_the_sweep_margin_is_the_difference_of_two_full_runs(agrupar, grupos):
    ins = con_costos()
    r = nucleo.barrido(ins, solicitud("matricula_nueva", 20.0, "porcentaje", agrupar))
    filas = por_grupo(r)
    for grupo, programas in grupos.items():
        j = completa(ins, "matricula_nueva", 20.0, "porcentaje", programas)
        assert filas[grupo].delta_margen == pytest.approx(j.finanzas.margen.margen_diferencia[-1].esperado, rel=1e-12, abs=1e-6)
        assert filas[grupo].delta_margen == pytest.approx(filas[grupo].delta_ingreso - j.finanzas.margen.costo_diferencia[-1].esperado, rel=1e-12)
        assert filas[grupo].delta_margen != pytest.approx(filas[grupo].delta_ingreso)


def test_the_sweep_margin_is_null_without_costs_or_finance():
    assert all(f.delta_margen is None and f.delta_ingreso is not None for f in nucleo.barrido(insumos(), solicitud()).filas)
    assert all(f.delta_margen is None for f in nucleo.barrido(insumos(con_finanzas=False), solicitud()).filas)


# ------------------------------------------------------------------------------------------------------ descriptor
def tipos(ins, tipo="ucn", valor=""):
    b = nucleo.base(ins, tipo, valor)
    return {p.tipo for p in b.palancas}, b


def test_the_descriptor_offers_the_cost_levers_only_with_finance_and_costs():
    t, b = tipos(con_costos())
    assert set(CONTABLES) - {"afd", "fbd"} <= t and not {"afd", "fbd"} & t and b.costos_disponible is True  # the State levers need the institutional totals (D151)
    t = {p.tipo: p for p in nucleo.base(con_costos(), "ucn", "").palancas}
    assert (t["planta_academica"].unidades, t["planta_academica"].minimo, t["planta_academica"].maximo) == (["porcentaje"], -20.0, 20.0)
    assert (t["honorarios_hora"].unidades, t["honorarios_hora"].minimo, t["honorarios_hora"].maximo) == (["porcentaje"], -50.0, 50.0)
    t, b = tipos(insumos())
    assert not set(CONTABLES_COSTO) & t and {"arancel", "cobertura_gratuidad", "becas_propias"} <= t and b.costos_disponible is False
    t, b = tipos(dataclasses.replace(con_costos(), fin=None))
    assert not set(CONTABLES) & t and b.costos_disponible is False
    t, b = tipos(con_costos(), "facultad", "Ingenieria")
    assert set(CONTABLES_COSTO) <= t


def test_the_descriptor_does_not_offer_the_cost_levers_on_single_programs():
    t, b = tipos(con_costos(), "carreras", "A,B")
    assert not set(CONTABLES_COSTO) & t and {"arancel", "cobertura_gratuidad", "becas_propias"} <= t and b.costos_disponible is True


# ------------------------------------------------------------------------------------------------------ csv
def filas_csv(r):
    lineas = [l for l in nucleo.exportar_csv(esc(), r).splitlines() if not l.startswith("#")]
    return list(csv.DictReader(io.StringIO("\n".join(lineas))))


def test_the_csv_adds_cost_margin_and_research_rows_only_with_a_margin():
    ins = con_costos()
    r = nucleo.ejecutar(ins, esc([palanca("honorarios_hora", 10.0, "porcentaje")]))
    filas = filas_csv(r)
    m = r.finanzas.margen
    for indicador, bandas in (("costo_directo", m.costo_base), ("margen_docencia", m.margen_base)):
        propias = [f for f in filas if f["indicador"] == indicador]
        assert [int(f["anio"]) for f in propias] == list(r.anios)
        assert [float(f["base_esperado"]) for f in propias] == pytest.approx([b.esperado for b in bandas])
        assert all(f["base_p5"] != "" and f["rango"] == "solo_monte_carlo" and f["periodos"] == f"{f['anio']}10" for f in propias)
    inv = [f for f in filas if f["indicador"] == "investigacion"]
    assert [float(f["base_esperado"]) for f in inv] == pytest.approx(m.investigacion_base) and all(f["base_p5"] == "" for f in inv)
    sin = filas_csv(nucleo.ejecutar(insumos(), esc()))
    assert not {"costo_directo", "margen_docencia", "investigacion"} & {f["indicador"] for f in sin}


# ------------------------------------------------------------------------------------------------------ API
@pytest.fixture()
def con_costos_api(con_finanzas):
    p = con_finanzas["paquetes"]["v1"]
    con_finanzas["costos"] = modulo_costos.alinear(DOCS, META, p.motor)
    return con_finanzas


def test_a_cost_lever_cannot_be_saved_nor_edited_when_it_could_not_run(api, con_finanzas):
    cuerpo_costo = cuerpo([palanca_api("planta_academica", 5.0, "porcentaje")])
    r = guardar(api, cuerpo_costo)
    assert r.status_code == 422 and "No hay datos de costos cargados." in r.json()["detail"]["mensaje"]
    assert api.post("/simulador/quantum/ejecutar", json=cuerpo_costo, headers=_h(LECTOR)).status_code == 422
    guardado = guardar(api, cuerpo()).json()
    r = api.put(f"/simulador/quantum/escenarios/{guardado['id']}", json=cuerpo_costo, headers=_h(LECTOR))
    assert r.status_code == 422 and "No hay datos de costos cargados." in r.json()["detail"]["mensaje"]


def test_a_cost_lever_without_finance_is_refused_when_saving(api, estado):
    estado["costos"] = modulo_costos.alinear(DOCS, META, estado["paquetes"]["v1"].motor)
    r = guardar(api, cuerpo([palanca_api("honorarios_hora", 5.0, "porcentaje")]))
    assert r.status_code == 422 and "No hay datos de ingresos cargados" in r.json()["detail"]["mensaje"]


def test_a_cost_lever_with_costs_is_saved_edited_and_run(api, con_costos_api):
    pal = palanca_api("planta_academica", 5.0, "porcentaje")
    r = guardar(api, cuerpo([pal]))
    assert r.status_code in (200, 201), r.text
    uid = r.json()["id"]
    assert api.put(f"/simulador/quantum/escenarios/{uid}", json=cuerpo([palanca_api("honorarios_hora", 5.0, "porcentaje")]),
                   headers=_h(LECTOR)).status_code == 200
    j = api.post("/simulador/quantum/ejecutar", json=cuerpo([pal]), headers=_h(LECTOR)).json()
    assert j["finanzas"]["margen"]["version_costos"] == "c1" and j["finanzas"]["margen"]["no_asignado"] is not None
    escenario = api.get(f"/simulador/quantum/escenarios/{uid}/ejecutar", headers=_h(LECTOR))
    assert escenario.status_code == 200 and escenario.json()["finanzas"]["margen"] is not None


def test_a_cost_lever_on_programs_is_a_422_on_every_route(api, con_costos_api):
    carreras = palanca_api("planta_academica", 5.0, "porcentaje", {"tipo": "carreras", "valores": ["A"]})
    for r in (guardar(api, cuerpo([carreras])), api.post("/simulador/quantum/ejecutar", json=cuerpo([carreras]), headers=_h(LECTOR))):
        assert r.status_code == 422 and "varias carreras" in r.json()["detail"]["mensaje"]


def test_the_default_package_route_never_carries_the_costs(api, con_finanzas):
    antes = api.get("/simulador/quantum/paquete", headers=_h(LECTOR))
    con_finanzas["costos"] = modulo_costos.alinear(DOCS, META, con_finanzas["paquetes"]["v1"].motor)
    from app.services.simulador.quantum import servicio
    servicio.limpiar_caches()
    r = api.get("/simulador/quantum/paquete", headers=_h(LECTOR))
    assert r.status_code == 200 and "costos" not in r.json() and b"costo" not in r.content.lower() and r.content == antes.content


def test_the_sweep_route_carries_the_margin_field(api, con_costos_api):
    cuerpo_barrido = {"alcance_vista": {"tipo": "ucn", "valores": []}, "horizonte_anios": 3, "agrupar_por": "carrera", "realizaciones": 20, "semilla": 5,
                      "palanca": palanca_api("matricula_nueva", 10.0, "porcentaje")}
    r = api.post("/simulador/quantum/barrido", json=cuerpo_barrido, headers=_h(LECTOR))
    assert r.status_code == 200 and all(f["delta_margen"] is not None for f in r.json()["filas"])
