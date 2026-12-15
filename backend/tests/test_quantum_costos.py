"""Direct teaching cost in the campus block of a Quantum run (synthetic amounts only): alignment of the cost document, the formula, the loader,
the fingerprint and the JSON package (costs never leave through the default package)."""
from __future__ import annotations

import dataclasses
import json

import numpy as np
import pytest

from app.services.simulador.quantum import costos as modulo_costos
from app.services.simulador.quantum import datos, nucleo, serializacion
from app.services.simulador.quantum.datos import armar_motor
from app.services.simulador.quantum.identidad import huella
from app.services.simulador.quantum.nucleo import Insumos
from tests.test_quantum_api import _programa, backtest_falso, hacer_finanzas, hacer_paquete
from tests.test_quantum_finanzas import ConexionFalsa
from tests.test_quantum_nucleo import esc, insumos, palanca


@pytest.fixture(autouse=True)
def _caches():
    nucleo.limpiar_caches()
    datos.cargar_costos.cache_clear()
    yield
    nucleo.limpiar_caches()
    datos.cargar_costos.cache_clear()


def entrada(cod, facultad, planta=0.0, honorarios=0.0, otros=0.0, n_base=0, fuente="programa") -> dict:
    return {"cod_programa": cod, "facultad": facultad, "planta": planta, "honorarios": honorarios, "otros": otros, "n_base": n_base, "fuente": fuente}


META = {"version_datos": "c1", "anio_base": 2024, "anio_costos": 2024, "moneda": "pesos", "totales": {}, "buckets": {}, "programas_sin_datos": [],
        "cobertura": {}, "supuestos": []}


def motor_cinco():
    """A, B, D in Ingenieria; C in Ciencias; E in Ciencias with no entry in the document."""
    progs = [_programa("A", "Ingenieria", "Coquimbo"), _programa("B", "Ingenieria", "Coquimbo"), _programa("C", "Ciencias", "Antofagasta"),
             _programa("D", "Ingenieria", "Coquimbo"), _programa("E", "Ciencias", "Antofagasta")]
    return armar_motor(progs, "202610")


DOCS = [entrada("A", "Ingenieria", planta=1000.0, otros=200.0, honorarios=600.0, n_base=100),   # own: fee 6
        entrada("B", "Ingenieria", planta=500.0, otros=-50.0, honorarios=450.0, n_base=50),     # own: fee 9, negative otros kept
        entrada("C", "Ciencias", fuente="sin_datos"),                                           # unknown, no Ciencias data
        entrada("D", "Ingenieria", planta=100.0, otros=20.0, n_base=0)]                         # own fixed amounts, no students in the base year
# Ingenieria pool (A + B, 150 base students): planta 1500 -> 10, otros 150 -> 1, honorarios 1050 -> 7 per student; it is also the UCN pool.


def costos_cinco(meta=None):
    return modulo_costos.alinear(DOCS, {**META, **(meta or {})}, motor_cinco())


# ------------------------------------------------------------------------------------------------------ pure alignment and formula
def test_own_programs_keep_their_amounts_and_negative_otros_is_not_clamped():
    c = costos_cinco()
    assert c.programas == ("A", "B", "C", "D", "E") and c.version == "c1" and c.anio_base == 2024
    assert c.planta.tolist() == [1000.0, 500.0, 0.0, 100.0, 0.0]
    assert c.otros.tolist() == [200.0, -50.0, 0.0, 20.0, 0.0]
    assert c.honorarios_por_est[:2] == pytest.approx([6.0, 9.0])


def test_programs_without_data_borrow_the_rates_of_the_pool_and_the_listing_follows():
    c = costos_cinco()
    # C (sin_datos) and E (absent) in Ciencias, which has no data: UCN pool = Ingenieria pool. D has n_base 0: only the fee is borrowed.
    assert c.honorarios_por_est[[2, 3, 4]] == pytest.approx([7.0, 7.0, 7.0])
    assert c.planta_por_est.tolist() == pytest.approx([0.0, 0.0, 10.0, 0.0, 10.0])
    assert c.otros_por_est.tolist() == pytest.approx([0.0, 0.0, 1.0, 0.0, 1.0])
    assert c.sin_datos == ("C", "D", "E")


def test_faculty_rates_are_weighted_by_students_and_beat_the_ucn_ones():
    docs = DOCS + [entrada("F", "Ciencias", planta=3000.0, otros=100.0, honorarios=1000.0, n_base=100)]
    progs = [_programa("A", "Ingenieria", "Coquimbo"), _programa("C", "Ciencias", "Antofagasta"), _programa("F", "Ciencias", "Antofagasta"),
             _programa("E", "Ciencias", "Antofagasta")]
    c = modulo_costos.alinear(docs, META, armar_motor(progs, "202610"))
    i = c.programas.index
    for cod in ("C", "E"):  # Ciencias: only F has data: 3000/100, 100/100, 1000/100 (not the UCN pool)
        assert (c.planta_por_est[i(cod)], c.otros_por_est[i(cod)], c.honorarios_por_est[i(cod)]) == pytest.approx((30.0, 1.0, 10.0))
    assert c.sin_datos == ("C", "E")


def test_two_own_programs_of_a_faculty_pool_by_students_not_by_average_of_rates():
    docs = [entrada("A", "Ingenieria", honorarios=600.0, n_base=100), entrada("B", "Ingenieria", honorarios=450.0, n_base=50), entrada("E", "Ingenieria", fuente="sin_datos")]
    progs = [_programa("A", "Ingenieria", "Coquimbo"), _programa("B", "Ingenieria", "Coquimbo"), _programa("E", "Ingenieria", "Coquimbo")]
    c = modulo_costos.alinear(docs, META, armar_motor(progs, "202610"))
    assert c.honorarios_por_est[2] == pytest.approx(7.0)  # 1050/150, not (6 + 9) / 2


def test_cost_formula_with_hand_computed_numbers():
    c = costos_cinco()
    base = np.array([[100.0, 50.0, 10.0, 20.0, 30.0]] * 2)
    mat = np.array([[100.0, 50.0, 10.0, 20.0, 30.0], [120.0, 40.0, 0.0, 20.0, 10.0]])
    esperado = np.array([[1800.0, 900.0, 180.0, 260.0, 540.0],    # A 1200 + 6*100; B 450 + 9*50; C 11*10 + 7*10; D 120 + 7*20; E 11*30 + 7*30
                         [1920.0, 810.0, 110.0, 260.0, 400.0]])   # fixed parts of C and E stay on the BASE enrolment
    assert modulo_costos.costo(c, mat, base) == pytest.approx(esperado)
    assert modulo_costos.costo(c, base) == pytest.approx(esperado[[0, 0]])  # base run: the default base enrolment is its own
    parts = modulo_costos.componentes(c, mat, base)
    assert parts["planta"][1] == pytest.approx([1000.0, 500.0, 100.0, 100.0, 300.0])
    assert parts["otros"][1] == pytest.approx([200.0, -50.0, 10.0, 20.0, 30.0])
    assert parts["honorarios"][1] == pytest.approx([720.0, 360.0, 0.0, 140.0, 70.0])


def test_fixed_parts_do_not_follow_the_scenario_enrollment():
    c = costos_cinco()
    base = np.full((1, 5), 100.0)
    ceros = modulo_costos.costo(c, np.zeros((1, 5)), base)
    assert ceros[0] == pytest.approx(c.planta + c.otros + (c.planta_por_est + c.otros_por_est) * 100.0)
    delta = modulo_costos.costo(c, np.full((1, 5), 200.0), base) - modulo_costos.costo(c, np.full((1, 5), 100.0), base)
    assert delta[0] == pytest.approx(c.honorarios_por_est * 100.0)


def test_nobody_with_data_gives_none():
    assert modulo_costos.alinear([entrada("A", "Ingenieria", fuente="sin_datos"), entrada("B", "Ingenieria", planta=5.0, n_base=0)], META, motor_cinco()) is None
    assert modulo_costos.alinear([], META, motor_cinco()) is None


# ------------------------------------------------------------------------------------------------------ campus block
def costos_de_prueba(paquete):
    docs = [entrada("A", "Ingenieria", planta=1000.0, otros=200.0, honorarios=600.0, n_base=100),
            entrada("B", "Ingenieria", planta=500.0, otros=-50.0, honorarios=450.0, n_base=50), entrada("C", "Ciencias", fuente="sin_datos")]
    return modulo_costos.alinear(docs, META, paquete.motor)


def insumos_con_costos(con_finanzas=True, costos=None):
    ins = insumos(con_finanzas=con_finanzas)
    if costos is None:
        costos = costos_de_prueba(ins.paquete)
    return dataclasses.replace(ins, costos=costos)


def test_campus_programs_carry_the_formula_for_base_and_scenario():
    ins = insumos_con_costos()
    r = nucleo.ejecutar(ins, esc([palanca("matricula_nueva", 10.0, "porcentaje", {"tipo": "carreras", "valores": ["A"]})]))
    c = ins.costos
    for u in r.campus.unidades:
        for ca in u.carreras:
            i = c.programas.index(ca.codigo)
            fijo = lambda mb: c.planta[i] + c.otros[i] + (c.planta_por_est[i] + c.otros_por_est[i]) * mb
            assert ca.costo_base == pytest.approx([fijo(mb) + c.honorarios_por_est[i] * mb for mb in ca.matricula_base])
            assert ca.costo_escenario == pytest.approx([fijo(mb) + c.honorarios_por_est[i] * m for mb, m in zip(ca.matricula_base, ca.matricula_escenario)])
    a = next(ca for u in r.campus.unidades for ca in u.carreras if ca.codigo == "A")
    assert a.costo_base[1] == pytest.approx(1200 + 6 * a.matricula_base[1])
    assert a.costo_escenario != pytest.approx(a.costo_base)


def test_fixed_part_is_the_same_in_every_year_of_the_scenario():
    r = nucleo.ejecutar(insumos_con_costos(), esc([palanca("matricula_nueva", 30.0, "porcentaje")]))
    a, c = (next(ca for u in r.campus.unidades for ca in u.carreras if ca.codigo == k) for k in ("A", "C"))
    assert [cb - 6.0 * m for cb, m in zip(a.costo_escenario, a.matricula_escenario)] == pytest.approx([1200.0] * len(r.anios))
    assert a.matricula_escenario != pytest.approx(a.matricula_base)
    # C borrows planta 10 + otros 1 per BASE student and a fee of 7 per student of each run: a lever moves only the fee
    assert c.matricula_escenario != pytest.approx(c.matricula_base)
    assert [ce - 7.0 * m for ce, m in zip(c.costo_escenario, c.matricula_escenario)] == pytest.approx([11.0 * m for m in c.matricula_base])
    assert [cb - 7.0 * m for cb, m in zip(c.costo_base, c.matricula_base)] == pytest.approx([11.0 * m for m in c.matricula_base])


def test_units_sum_their_programs():
    r = nucleo.ejecutar(insumos_con_costos(), esc([palanca("arancel", 5.0, "porcentaje")]))
    for u in r.campus.unidades:
        for campo in ("costo_base", "costo_escenario"):
            assert getattr(u, campo) == pytest.approx(np.sum([getattr(c, campo) for c in u.carreras], axis=0))


def test_same_faculty_name_in_two_campuses_stays_split_with_its_own_cost():
    p = hacer_paquete()
    progs = [_programa("A", "Ingenieria", "Coquimbo"), _programa("B", "Juridicas", "Coquimbo", 250), _programa("C", "Juridicas", "Antofagasta", 200)]
    p = dataclasses.replace(p, motor=armar_motor(progs, "202610"))
    docs = [entrada("A", "Ingenieria", planta=100.0, honorarios=60.0, n_base=10), entrada("B", "Juridicas", planta=10.0, honorarios=20.0, n_base=10),
            entrada("C", "Juridicas", planta=1.0, honorarios=40.0, n_base=10)]
    ins = Insumos(version_datos="v1", paquete=p, vacantes={}, fin=hacer_finanzas(p), bt=backtest_falso(),
                  costos=modulo_costos.alinear(docs, META, p.motor))
    r = nucleo.ejecutar(ins, esc())
    u = {(x.sede, x.facultad): x for x in r.campus.unidades}
    assert set(u) == {("Coquimbo", "Ingenieria"), ("Coquimbo", "Juridicas"), ("Antofagasta", "Juridicas")}
    b, c = u[("Coquimbo", "Juridicas")], u[("Antofagasta", "Juridicas")]
    assert b.costo_base[0] == pytest.approx(10 + 2.0 * b.matricula_base[0])
    assert c.costo_base[0] == pytest.approx(1 + 4.0 * c.matricula_base[0])


def test_costs_do_not_need_finance_data():
    r = nucleo.ejecutar(insumos_con_costos(con_finanzas=False), esc())
    assert r.finanzas is None
    assert all(u.ingreso_base is None and u.costo_base is not None for u in r.campus.unidades)


def test_info_lists_only_programs_without_data_that_have_students():
    ins = insumos_con_costos()
    r = nucleo.ejecutar(ins, esc())
    assert r.campus.costos.version_costos == "c1" and r.campus.costos.anio_base == 2024
    assert r.campus.costos.carreras_sin_datos == ["C"]
    # a program without data and without any projected student is not worth a notice
    mat = np.array([[5.0, 5.0, 0.0, 0.0, 0.0], [5.0, 5.0, 0.0, 3.0, 0.0]])
    assert modulo_costos.sin_datos_con_matricula(costos_cinco(), mat, mat * 0) == ["D"]
    assert modulo_costos.sin_datos_con_matricula(costos_cinco(), mat * 0) == []


def test_without_costs_the_result_equals_todays_except_the_new_fields():
    sin = nucleo.ejecutar(insumos(), esc([palanca("arancel", 5.0, "porcentaje")]))
    assert sin.campus.costos is None
    assert all(u.costo_base is None and u.costo_escenario is None and all(c.costo_base is None for c in u.carreras) for u in sin.campus.unidades)
    con = nucleo.ejecutar(insumos_con_costos(), esc([palanca("arancel", 5.0, "porcentaje")]))

    def limpio(x):
        if isinstance(x, dict):
            return {k: limpio(v) for k, v in x.items() if k not in ("costo_base", "costo_escenario", "costos", "margen")}
        return [limpio(v) for v in x] if isinstance(x, list) else x

    assert limpio(con.model_dump()) == limpio(sin.model_dump())


# ------------------------------------------------------------------------------------------------------ research: "of which" planta
INVESTIGACION = {"A": 300.0, "B": 0.0, "D": 40.0}


def docs_con_investigacion(docs=DOCS) -> list:
    """The same document with the research part of planta of every program that has data (the ``sin_datos`` ones keep an unknown)."""
    return [{**d, "investigacion": INVESTIGACION[d["cod_programa"]]} if d["fuente"] == "programa" else d for d in docs]


def test_research_is_part_of_planta_and_the_total_cost_is_the_same_with_and_without_it():
    sin, con = costos_cinco(), modulo_costos.alinear(docs_con_investigacion(), META, motor_cinco())
    base = np.array([[100.0, 50.0, 10.0, 20.0, 30.0]] * 2)
    mat = base * np.array([[1.0], [0.5]])
    assert np.array_equal(modulo_costos.costo(con, mat, base), modulo_costos.costo(sin, mat, base))
    # A, B and D have their own; C and E borrow (300 + 0) / 150 = 2 per BASE student, so no lever moves it
    assert modulo_costos.investigacion(con, base) == pytest.approx(np.array([[300.0, 0.0, 20.0, 40.0, 60.0]] * 2))


def test_research_missing_in_one_program_with_data_is_unknown_for_the_whole_document():
    docs = docs_con_investigacion()
    for roto in ([DOCS[0], *docs[1:]], [docs[0], {**docs[1], "investigacion": None}, *docs[2:]], [*docs[:3], DOCS[3]]):
        c = modulo_costos.alinear(roto, META, motor_cinco())
        assert c.investigacion is None and c.investigacion_por_est is None and modulo_costos.investigacion(c, np.ones((1, 5))) is None


def test_campus_carries_research_only_when_it_is_known():
    ins = insumos()
    docs = docs_con_investigacion([d for d in DOCS if d["cod_programa"] != "D"])
    r = nucleo.ejecutar(dataclasses.replace(ins, costos=modulo_costos.alinear(docs, META, ins.paquete.motor)), esc([palanca("matricula_nueva", 30.0, "porcentaje")]))
    carreras = {c.codigo: c for u in r.campus.unidades for c in u.carreras}
    assert carreras["A"].investigacion_base == pytest.approx([300.0] * len(r.anios)) and carreras["B"].investigacion_base == [0.0] * len(r.anios)
    assert carreras["C"].investigacion_base == pytest.approx([2.0 * m for m in carreras["C"].matricula_base])
    for u in r.campus.unidades:
        for x in (u, *u.carreras):
            assert x.investigacion_escenario == pytest.approx(x.investigacion_base)
        assert u.investigacion_base == pytest.approx(np.sum([c.investigacion_base for c in u.carreras], axis=0))
    viejo = nucleo.ejecutar(insumos_con_costos(), esc())
    assert all(x.investigacion_base is None and x.investigacion_escenario is None for u in viejo.campus.unidades for x in (u, *u.carreras))


def test_research_round_trips_and_stays_out_of_the_default_package():
    ins = insumos()
    ins = dataclasses.replace(ins, costos=modulo_costos.alinear(docs_con_investigacion(), META, ins.paquete.motor))
    assert "investigacion" not in json.dumps(serializacion.insumos_a_json(ins)).lower()
    vuelta = serializacion.insumos_de_json(json.loads(json.dumps(serializacion.insumos_a_json(ins, con_costos=True), allow_nan=False)))
    for campo in ("investigacion", "investigacion_por_est"):
        assert np.array_equal(getattr(vuelta.costos, campo), getattr(ins.costos, campo))


# ------------------------------------------------------------------------------------------------------ fingerprint and cache
def test_fingerprint_is_unchanged_without_costs_and_changes_with_their_version():
    e = esc()
    base = huella(e, "v1", "d", None)
    assert huella(e, "v1", "d", None, None) == base
    assert huella(e, "v1", "d", None, "c1") != base and huella(e, "v1", "d", None, "c1") != huella(e, "v1", "d", None, "c2")


def test_a_new_cost_version_is_not_served_from_the_result_cache():
    ins = insumos_con_costos()
    e = esc()
    a = nucleo.ejecutar(ins, e)
    mas = dataclasses.replace(ins.costos, version="c2", planta=ins.costos.planta + 1.0)
    b = nucleo.ejecutar(dataclasses.replace(ins, costos=mas), e)
    assert b.campus.costos.version_costos == "c2"
    assert b.campus.unidades[0].costo_base[0] == pytest.approx(a.campus.unidades[0].costo_base[0] + len(a.campus.unidades[0].carreras))
    sin = nucleo.ejecutar(dataclasses.replace(ins, costos=None), e)
    assert sin.campus.costos is None


# ------------------------------------------------------------------------------------------------------ loader
def filas_costos(version="c1"):
    meta = {**META, "version_datos": version}
    filas = [{"version_datos": version, "cod_programa": "meta", "facultad": "Toda la UCN", "contenido": json.dumps(meta)}]
    return filas + [{"version_datos": version, "cod_programa": d["cod_programa"], "facultad": d["facultad"], "contenido": json.dumps(d)} for d in DOCS]


def test_missing_table_gives_none_without_failing_the_transaction():
    c = ConexionFalsa(existe=False)
    assert datos.version_costos(c) is None and datos.cargar_costos(c, motor_cinco()) is None
    assert all("to_regclass" in s for s in c.sql)


def test_a_version_where_nobody_has_data_gives_none():
    c = ConexionFalsa(filas=[f for f in filas_costos("c9") if f["cod_programa"] in ("meta", "C")])
    assert datos.cargar_costos(c, motor_cinco()) is None


def test_empty_table_gives_none():
    assert datos.cargar_costos(ConexionFalsa(existe=True, filas=[]), motor_cinco()) is None


def test_loader_reads_the_latest_version_aligned_and_cached():
    c = ConexionFalsa(filas=filas_costos("c1"))
    m = motor_cinco()
    k = datos.cargar_costos(c, m)
    assert k.version == "c1" and k.programas == m.programas and k.planta[0] == 1000.0
    lecturas = sum("FROM quantum_costos WHERE version_datos" in s for s in c.sql)
    assert datos.cargar_costos(c, m) is k
    assert sum("FROM quantum_costos WHERE version_datos" in s for s in c.sql) == lecturas
    c.filas += filas_costos("c2")
    assert datos.cargar_costos(c, m).version == "c2"


# ------------------------------------------------------------------------------------------------------ JSON package and privacy
def test_default_package_has_no_costs_and_is_identical_to_todays():
    ins = insumos_con_costos()
    texto = json.dumps(serializacion.insumos_a_json(ins), allow_nan=False)
    assert "costos" not in texto and "Costos" not in texto
    sin_costos = dataclasses.replace(ins, costos=None)
    assert serializacion.insumos_a_json(ins) == serializacion.insumos_a_json(sin_costos)
    assert set(serializacion.insumos_a_json(ins)) == {"formato", "version_motor", "version_datos", "paquete", "vacantes", "finanzas", "backtest"}
    assert serializacion.insumos_de_json(json.loads(texto)).costos is None


def test_round_trip_with_explicit_costs_and_without():
    ins = insumos_con_costos()
    doc = json.loads(json.dumps(serializacion.insumos_a_json(ins, con_costos=True), allow_nan=False))
    vuelta = serializacion.insumos_de_json(doc)
    assert vuelta.costos.version == "c1" and vuelta.costos.programas == ins.costos.programas and vuelta.costos.sin_datos == ins.costos.sin_datos
    for campo in ("planta", "otros", "planta_por_est", "otros_por_est", "honorarios_por_est"):
        assert np.array_equal(getattr(vuelta.costos, campo), getattr(ins.costos, campo))
    e = esc([palanca("arancel", 5.0, "porcentaje")])
    assert nucleo.ejecutar(vuelta, e).model_dump() == nucleo.ejecutar(ins, e).model_dump()
    sin = dataclasses.replace(ins, costos=None)
    assert serializacion.insumos_a_json(sin, con_costos=True) == serializacion.insumos_a_json(sin)
    assert serializacion.insumos_de_json(json.loads(json.dumps(serializacion.insumos_a_json(sin)))).costos is None


# ---- D142 cost levers in the campus block
def suma_campus(r, campo, anio):
    return sum(getattr(u, campo)[anio] for u in r.campus.unidades)


def test_campus_and_finance_give_the_same_cost_margin_and_research_with_every_cost_lever():
    ins = insumos_con_costos(costos=modulo_costos.alinear(docs_con_investigacion(), META, hacer_paquete().motor))
    pal = [palanca("matricula_nueva", 10.0, "porcentaje"), palanca("planta_academica", 10.0, "porcentaje"), palanca("honorarios_hora", -20.0, "porcentaje")]
    r = nucleo.ejecutar(ins, esc(pal))
    m = r.finanzas.margen
    for i in range(len(r.anios)):
        for corrida in ("base", "escenario"):
            costo = suma_campus(r, f"costo_{corrida}", i)
            assert costo == pytest.approx(getattr(m, f"costo_{corrida}")[i].esperado)
            assert suma_campus(r, f"ingreso_{corrida}", i) - costo == pytest.approx(getattr(m, f"margen_{corrida}")[i].esperado)
            assert suma_campus(r, f"investigacion_{corrida}", i) == pytest.approx(getattr(m, f"investigacion_{corrida}")[i])


def test_cost_levers_move_only_the_scenario_and_research_follows_planta():
    ins = insumos_con_costos(costos=modulo_costos.alinear(docs_con_investigacion(), META, hacer_paquete().motor))
    sin, con = nucleo.ejecutar(ins, esc()), nucleo.ejecutar(ins, esc([palanca("planta_academica", 10.0, "porcentaje")]))
    for campo in ("costo_base", "investigacion_base", "matricula_escenario", "ingreso_escenario"):
        assert [getattr(u, campo) for u in con.campus.unidades] == [getattr(u, campo) for u in sin.campus.unidades]
    for u in con.campus.unidades:
        assert u.investigacion_escenario[-1] == pytest.approx(1.1 * u.investigacion_base[-1])
        assert u.investigacion_escenario[0] == pytest.approx(u.investigacion_base[0])  # the cut year never moves
    assert suma_campus(con, "costo_escenario", -1) > suma_campus(con, "costo_base", -1)


def test_info_tells_the_year_of_the_amounts_like_the_finance_margin():
    for meta, anio in ((META, 2024), ({**META, "anio_costos": 2025}, 2025)):
        ins = insumos_con_costos(costos=modulo_costos.alinear(DOCS, meta, hacer_paquete().motor))
        r = nucleo.ejecutar(ins, esc())
        assert r.campus.costos.anio_costos == r.finanzas.margen.anio_costos == anio
