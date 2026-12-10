"""DAI Quantum radiography (``services/simulador/quantum/radiografia.py``): how the cohort engine operates in a view scope, with the real rates of the
data version, base against scenario, at the last projected year of the horizon. Pure numpy over ``DatosMotor`` / ``Ajustes``; the service wiring is
tested in ``test_quantum_servicio.py`` and ``test_quantum_api.py``."""
from __future__ import annotations

import numpy as np
import pytest

from app.services.simulador.quantum import radiografia
from app.services.simulador.quantum.motor import Ajustes, DatosMotor, proyectar, semestres_del_horizonte, sortear_tasas
from app.services.simulador.quantum.palancas import Alcance, Aplicacion, Escenario, Palanca, resolver

P, J = 3, 6
BASE = np.array([100.0, 50.0, 50.0])
DESENLACES = ["egreso", "cambio_programa", "eliminacion", "dejo_ucn"]
INMEDIATA = Aplicacion(modo="inmediata")


def medias_base(escala: float = 1.0) -> np.ndarray:
    m = np.zeros((P, J, 5))
    for j in range(J):
        m[:, j, 0] = 0.0 if j < 3 else 0.10  # egreso
        m[:, j, 1] = 0.02 * (1 + np.arange(P))  # cambio_programa: differs per program
        m[:, j, 2] = 0.06 if j < 2 else 0.03  # eliminacion
        m[:, j, 3] = 0.05 if j < 2 else 0.02  # dejo_ucn
    m[..., 4] = 1.0 - m[..., :4].sum(-1)
    return m


def hacer_datos(*, riesgo: bool = True, j_max=(6, 6, 4), fuente=("propia", "propia", "facultad")) -> DatosMotor:
    medias = medias_base()
    destinos = np.zeros((P, P + 1))
    destinos[:, -1] = 1.0
    n_riesgo = np.array([[500.0, 400.0, 300.0, 200.0, 100.0, 50.0], [400.0, 300.0, 200.0, 100.0, 50.0, 8.0], [40.0, 30.0, 20.0, 9.0, 0.0, 0.0]])
    extra = dict(n_riesgo=n_riesgo, j_max=np.array(j_max), fuente=tuple(fuente)) if riesgo else {}
    return DatosMotor(
        programas=("P0", "P1", "P2"), facultad=("Ing", "Ing", "Cie"), sede=("Coquimbo", "Antofagasta", "Coquimbo"),
        duracion_nominal=np.array([6.0, 6.0, 4.0]), alfa=medias * 200.0, stock=np.full((P, J), 20.0), destinos=destinos,
        rezago=np.ones((P, 1)), prop_titulo=np.ones(P), corte="202610", **extra)


def palanca(tipo, valor, unidad, alcance=None) -> Palanca:
    return Palanca(tipo=tipo, alcance=alcance or Alcance(tipo="ucn"), valor=valor, unidad=unidad, aplicacion=INMEDIATA)


def escenario(palancas=(), horizonte=5, realizaciones=40) -> Escenario:
    return Escenario(nombre="prueba", alcance_vista=Alcance(tipo="ucn"), horizonte_anios=horizonte, palancas=list(palancas), semilla=7,
                     realizaciones=realizaciones)


def correr(datos=None, palancas=(), idx=None, realizaciones=40, horizonte=5, saturadas=()):
    datos = datos or hacer_datos()
    esc = escenario(palancas, horizonte, realizaciones)
    base, _ = resolver(esc.model_copy(update={"palancas": []}), datos, {}, BASE)
    ajustes, _ = resolver(esc, datos, {}, BASE)
    tasas = sortear_tasas(datos, realizaciones, esc.semilla)
    idx = np.arange(P) if idx is None else np.asarray(idx)
    return radiografia.calcular(datos, base, ajustes, idx, esc, tasas, saturadas=set(saturadas)), datos


def test_shape_order_and_year_of_reference():
    r, datos = correr(horizonte=3)
    assert r.anio_referencia == 2029
    assert r.desenlaces == DESENLACES
    assert [f.semestre for f in r.filas] == list(range(1, J + 1))
    for f in r.filas:
        assert len(f.tasas_base) == len(f.tasas_escenario) == len(f.salidas_base) == len(f.salidas_escenario) == 4
        assert sum(f.tasas_base) <= 1.0 + 1e-12 and sum(f.tasas_escenario) <= 1.0 + 1e-12
    assert r.rango == "solo_incertidumbre_tasas"
    assert r.tamano_cohorte_base == 100.0


def test_base_equals_scenario_without_levers_and_cohort_is_conserved():
    r, _ = correr()
    for f in r.filas:
        assert f.tasas_base == pytest.approx(f.tasas_escenario)
        assert f.siguen_base == pytest.approx(f.siguen_escenario)
        assert f.salidas_base == pytest.approx(f.salidas_escenario)
    assert r.filas[0].siguen_base == pytest.approx(100.0)
    # every person leaves in some semester or is still enrolled after the last one
    salidas = sum(sum(f.salidas_base) for f in r.filas)
    assert salidas + r.restan_base == pytest.approx(100.0)
    assert r.restan_base > 0
    # and the same holds when the semester count is rebuilt from the rates
    vivo = 100.0
    for f in r.filas:
        assert f.siguen_base == pytest.approx(vivo)
        vivo = f.siguen_base - sum(f.salidas_base)
    assert vivo == pytest.approx(r.restan_base)


def test_group_rates_are_weighted_by_the_base_entrants_share():
    datos = hacer_datos()
    r, _ = correr(datos)
    medias = np.asarray(datos.alfa) / np.asarray(datos.alfa).sum(-1, keepdims=True)
    peso = BASE / BASE.sum()
    esperado = np.einsum("n,nk->k", peso, medias[:, 0, :4])
    assert r.filas[0].tasas_base == pytest.approx(esperado.tolist())
    # weighting follows the entrants and ignores the stock: a huge stock in P2 changes nothing
    datos2 = DatosMotor(**{**datos.__dict__, "stock": np.array([[1.0] * J, [1.0] * J, [10000.0] * J])})
    r2, _ = correr(datos2)
    assert r2.filas[0].tasas_base == pytest.approx(r.filas[0].tasas_base)


def test_programs_without_base_entrants_are_left_out_and_empty_scope_gives_none():
    datos = hacer_datos()
    esc = escenario()
    base_cero = np.array([100.0, 0.0, 50.0])
    base, _ = resolver(esc, datos, {}, base_cero)
    tasas = sortear_tasas(datos, esc.realizaciones, esc.semilla)
    r = radiografia.calcular(datos, base, base, np.arange(P), esc, tasas)
    peso = base_cero / base_cero.sum()
    medias = np.asarray(datos.alfa) / np.asarray(datos.alfa).sum(-1, keepdims=True)
    assert r.carreras == 2
    assert r.filas[0].tasas_base == pytest.approx(np.einsum("n,nk->k", peso, medias[:, 0, :4]).tolist())
    assert radiografia.calcular(datos, base, base, np.array([1]), esc, tasas) is None


def test_expected_cohort_path_equals_the_engine_exits_of_one_entering_cohort():
    datos = DatosMotor(**{**hacer_datos().__dict__, "stock": np.zeros((P, J))})
    esc = escenario(horizonte=5, realizaciones=0)
    s = semestres_del_horizonte(5)
    ing_motor = np.zeros((6, P))
    ing_motor[1, 0] = 100.0  # one cohort of 100 in program P0 (AAAA10 of the first projected year)
    motor_aj = Ajustes(ingresos=ing_motor, mult=np.ones((s, P, J, 5)))
    proy = proyectar(datos, motor_aj, s, 0, 1, semestral="esperanza")
    ing_ref = np.zeros((6, P))
    ing_ref[-1, 0] = 100.0
    aj = Ajustes(ingresos=ing_ref, mult=np.ones((s, P, J, 5)))
    r = radiografia.calcular(datos, aj, aj, np.array([0]), esc, np.empty((0, P, J, 5)))
    for j, f in enumerate(r.filas, start=1):
        for k, nombre in enumerate(DESENLACES):
            motor_k = proy.semestral[{"egreso": "egresos"}.get(nombre, nombre)][0][j, 0]  # the cohort enters in semester index 1 and is in slot j in semester index j
            assert f.salidas_base[k] == pytest.approx(motor_k), (j, nombre)


def test_intake_levers_change_the_scenario_cohort_not_the_rates():
    r, _ = correr(palancas=[palanca("matricula_nueva", 20.0, "porcentaje")])
    assert r.tamano_cohorte_base == pytest.approx(100.0)
    assert r.tamano_cohorte_escenario == pytest.approx(120.0)
    assert r.filas[0].siguen_escenario == pytest.approx(120.0)
    assert r.filas[0].tasas_escenario == pytest.approx(r.filas[0].tasas_base)
    assert r.palancas_ingreso == ["matricula_nueva"]
    assert all(f.palancas == [] for f in r.filas)
    # the scenario cohort of each program scales with its own entrants: only P0 grows
    r2, _ = correr(palancas=[palanca("matricula_nueva", 50.0, "porcentaje", Alcance(tipo="carreras", valores=["P0"]))])
    assert r2.tamano_cohorte_escenario == pytest.approx(125.0)  # P0 holds half of the base entrants and grows 50 %


def test_rate_levers_mark_their_semesters_and_change_only_them():
    r, _ = correr(palancas=[palanca("retencion_primer_anio", 5.0, "pp")])
    for f in r.filas:
        if f.semestre in (1, 2):
            assert f.palancas == ["retencion_primer_anio"]
            assert f.tasas_escenario[2] + f.tasas_escenario[3] < f.tasas_base[2] + f.tasas_base[3]
        else:
            assert f.palancas == []
            assert f.tasas_escenario == pytest.approx(f.tasas_base)
    assert r.totales.salen_ucn.escenario < r.totales.salen_ucn.base
    assert r.totales.semestres_matriculados.escenario > r.totales.semestres_matriculados.base

    r2, _ = correr(palancas=[palanca("salida_posterior", -20.0, "porcentaje")])
    assert [f.semestre for f in r2.filas if f.palancas] == [3, 4, 5, 6]
    assert all(f.palancas == ["salida_posterior"] for f in r2.filas if f.semestre >= 3)

    r3, _ = correr(palancas=[palanca("egreso_oportuno", 10.0, "pp")])
    marcados = [f.semestre for f in r3.filas if "egreso_oportuno" in f.palancas]
    assert marcados and min(marcados) >= 3  # duration 6 and 4: from j = nominal - 1 = 3
    assert r3.totales.egresan.escenario > r3.totales.egresan.base


def test_lever_outside_the_view_scope_or_with_zero_value_does_not_mark_semesters():
    r, _ = correr(palancas=[palanca("retencion_primer_anio", 5.0, "pp", Alcance(tipo="carreras", valores=["P2"]))], idx=[0, 1])
    assert all(f.palancas == [] for f in r.filas)
    r0, _ = correr(palancas=[palanca("retencion_primer_anio", 0.0, "pp")])
    assert all(f.palancas == [] for f in r0.filas)


def test_saturated_flag_follows_the_levers_notice_of_programs_in_scope():
    r, _ = correr(palancas=[palanca("retencion_primer_anio", 5.0, "pp")], saturadas={"P0"})
    assert [f.semestre for f in r.filas if f.saturada] == [1, 2]
    assert "palanca_saturada" in r.avisos
    r2, _ = correr(palancas=[palanca("retencion_primer_anio", 5.0, "pp")], saturadas={"P0"}, idx=[1, 2])
    assert not any(f.saturada for f in r2.filas)
    r3, _ = correr()
    assert not any(f.saturada for f in r3.filas) and "palanca_saturada" not in r3.avisos


def test_totals_add_up_the_semesters():
    r, _ = correr(palancas=[palanca("retencion_primer_anio", 5.0, "pp")])
    for lado in ("base", "escenario"):
        sufijo = {"base": "salidas_base", "escenario": "salidas_escenario"}[lado]
        sig = {"base": "siguen_base", "escenario": "siguen_escenario"}[lado]
        assert getattr(r.totales.semestres_matriculados, lado) == pytest.approx(sum(getattr(f, sig) for f in r.filas))
        assert getattr(r.totales.egresan, lado) == pytest.approx(sum(getattr(f, sufijo)[0] for f in r.filas))
        assert getattr(r.totales.cambian_programa, lado) == pytest.approx(sum(getattr(f, sufijo)[1] for f in r.filas))
        assert getattr(r.totales.salen_ucn, lado) == pytest.approx(sum(getattr(f, sufijo)[2] + getattr(f, sufijo)[3] for f in r.filas))


def test_uncertainty_band_comes_from_the_run_draws_and_is_deterministic():
    r, datos = correr(palancas=[palanca("retencion_primer_anio", 5.0, "pp")], realizaciones=200)
    assert r.filas[0].siguen_p5 == pytest.approx(r.filas[0].siguen_escenario) and r.filas[0].siguen_p95 == pytest.approx(r.filas[0].siguen_escenario)
    anchos = [f.siguen_p95 - f.siguen_p5 for f in r.filas]
    assert all(a >= 0 for a in anchos) and anchos[3] > 0
    for f in r.filas:
        assert f.siguen_p5 <= f.siguen_p95
        assert f.siguen_p5 - 1.0 <= f.siguen_escenario <= f.siguen_p95 + 1.0
    otra, _ = correr(palancas=[palanca("retencion_primer_anio", 5.0, "pp")], realizaciones=200)
    assert [f.siguen_p5 for f in otra.filas] == [f.siguen_p5 for f in r.filas]


def test_disclosure_n_risk_small_cells_and_faculty_rates():
    r, datos = correr()
    # J = max j_max over the scope (6); n_riesgo summed over the programs (the tail slot holds the pooled count)
    assert [f.n_riesgo for f in r.filas] == [940, 730, 520, 309, 150, 58]
    assert [f.pocos_casos for f in r.filas] == [False] * 6
    assert r.carreras == 3 and r.carreras_facultad == 1
    assert "tasas_de_facultad" in r.avisos and "cambio_programa_sale_de_la_vista" in r.avisos
    # a scope whose programs end early: slots past j_max of every program report 0 at risk and are flagged
    chica, _ = correr(idx=[2])
    assert [f.semestre for f in chica.filas] == [1, 2, 3, 4]
    assert [f.n_riesgo for f in chica.filas] == [40, 30, 20, 9]
    assert [f.pocos_casos for f in chica.filas] == [False, False, False, True] and "pocos_casos" in chica.avisos


def test_without_risk_counts_the_field_is_null_not_invented():
    r, _ = correr(hacer_datos(riesgo=False))
    assert [f.semestre for f in r.filas] == list(range(1, J + 1))
    assert all(f.n_riesgo is None and not f.pocos_casos for f in r.filas) and r.carreras_facultad == 0


def test_nominal_duration_only_for_a_single_program():
    r, _ = correr(idx=[0])
    assert r.duracion_nominal == 6.0
    r2, _ = correr(idx=[0, 1])
    assert r2.duracion_nominal is None


def test_payload_carries_no_per_person_or_per_program_fields():
    r, _ = correr()
    campos = set(r.model_dump())
    assert not {"alfa", "stock", "programas", "personas"} & campos
    assert set(r.filas[0].model_dump()) == {"semestre", "n_riesgo", "pocos_casos", "palancas", "saturada", "tasas_base", "tasas_escenario", "siguen_base",
                                            "siguen_escenario", "siguen_p5", "siguen_p95", "salidas_base", "salidas_escenario"}


# ------------------------------------------------------------------------------------------------------ revenue radiography (D135)
from app.services.simulador.quantum.finanzas import PAGADORES, PAGADORES_INGRESO, PAGADORES_NO_PERCIBIDO  # noqa: E402

K = len(PAGADORES)
K_ING = len(PAGADORES_INGRESO)


def montos(escala: float = 1.0) -> np.ndarray:
    """Annual CLP per student by payer, one row per program, distinct so a mix-up of programs or payers shows."""
    m = np.zeros((P, K))
    for i in range(P):
        for k in range(K):
            m[i, k] = (1 + i) * 100_000.0 * (1 + k) * escala
    return m


def correr_ingresos(palancas=(), idx=None, m_base=None, m_esc=None, facultad=(), datos=None, realizaciones=40):
    datos = datos or hacer_datos()
    esc = escenario(palancas, 5, realizaciones)
    base, _ = resolver(esc.model_copy(update={"palancas": []}), datos, {}, BASE)
    ajustes, _ = resolver(esc, datos, {}, BASE)
    tasas = sortear_tasas(datos, realizaciones, esc.semilla)
    idx = np.arange(P) if idx is None else np.asarray(idx)
    m_base = montos() if m_base is None else m_base
    return radiografia.calcular(datos, base, ajustes, idx, esc, tasas, montos_base=m_base, montos_escenario=m_base if m_esc is None else m_esc,
                                programas_con_montos_ajenos=set(facultad))


def test_revenue_is_none_without_finance_data_and_enrollment_numbers_do_not_change():
    sin, _ = correr()
    con = correr_ingresos()
    assert sin.ingresos is None and con.ingresos is not None
    assert con.model_dump(exclude={"ingresos"}) == sin.model_dump(exclude={"ingresos"})


def test_revenue_shape_units_and_order_of_payers():
    r = correr_ingresos().ingresos
    assert r.unidad == "M$ de 2024, facturado" and r.pagadores_ingreso == list(PAGADORES_INGRESO)
    assert r.pagadores_no_percibido == list(PAGADORES_NO_PERCIBIDO)
    assert [f.semestre for f in r.filas] == list(range(1, J + 1))
    for f in r.filas:
        assert len(f.ingreso_base) == len(f.ingreso_escenario) == K_ING
        assert len(f.no_percibido_base) == len(f.no_percibido_escenario) == len(PAGADORES_NO_PERCIBIDO)
        assert f.ingreso_p5 <= f.ingreso_p95
    assert "monto_constante_por_semestre" in r.avisos and "cambio_programa_sale_de_la_vista" in r.avisos
    assert "montos_de_facultad" not in r.avisos


def test_revenue_adds_up_to_enrolled_semesters_times_the_billed_arancel_over_two():
    r = correr_ingresos(idx=[0]).ingresos
    rg = correr(idx=[0])[0]
    arancel = montos()[0].sum() / 2 / 1e6
    for f, g in zip(r.filas, rg.filas):
        assert sum(f.ingreso_base) + sum(f.no_percibido_base) == pytest.approx(g.siguen_base * arancel)
        assert sum(f.ingreso_escenario) + sum(f.no_percibido_escenario) == pytest.approx(g.siguen_escenario * arancel)
    # several programs: each one runs with its own path and amounts
    todos = correr_ingresos().ingresos
    esperado = sum(f_total for f_total in (sum(f.ingreso_base) + sum(f.no_percibido_base) for f in todos.filas))
    assert todos.totales.ingreso_total.base + todos.totales.no_percibido_total.base == pytest.approx(esperado)


def test_without_levers_base_equals_scenario():
    r = correr_ingresos().ingresos
    for f in r.filas:
        assert f.ingreso_base == pytest.approx(f.ingreso_escenario) and f.no_percibido_base == pytest.approx(f.no_percibido_escenario)
    assert r.totales.ingreso_total.base == pytest.approx(r.totales.ingreso_total.escenario)
    assert r.totales.ingreso_por_semestre_matriculado.base == pytest.approx(r.totales.ingreso_por_semestre_matriculado.escenario)


def test_an_enrollment_lever_raises_revenue_only_through_the_people_who_continue():
    base = correr_ingresos().ingresos
    r = correr_ingresos([palanca("retencion_primer_anio", 5.0, "pp")])
    ing, rg = r.ingresos, r
    assert ing.totales.ingreso_total.escenario > base.totales.ingreso_total.escenario
    # amounts are the same in both runs, so revenue per enrolled semester does not move
    assert ing.totales.ingreso_por_semestre_matriculado.escenario == pytest.approx(ing.totales.ingreso_por_semestre_matriculado.base, rel=0.05)
    for f, g in zip(ing.filas, rg.filas):
        if g.siguen_escenario == pytest.approx(g.siguen_base):
            assert f.ingreso_escenario == pytest.approx(f.ingreso_base)


def test_an_arancel_lever_changes_amounts_not_the_people_who_continue():
    r = correr_ingresos(m_esc=montos(1.1))
    ing = r.ingresos
    assert [f.siguen_base for f in r.filas] == pytest.approx([f.siguen_escenario for f in r.filas])
    assert ing.totales.ingreso_total.escenario == pytest.approx(ing.totales.ingreso_total.base * 1.1)
    assert ing.totales.no_percibido_total.escenario == pytest.approx(ing.totales.no_percibido_total.base * 1.1)


def test_by_payer_totals_match_the_semester_rows_and_per_enrolled_semester_is_the_ratio():
    r = correr_ingresos(m_esc=montos(1.2)).ingresos
    tot = r.totales
    for k, pag in enumerate(PAGADORES_INGRESO):
        assert tot.por_pagador[pag].escenario == pytest.approx(sum(f.ingreso_escenario[k] for f in r.filas))
        assert tot.por_pagador[pag].base == pytest.approx(sum(f.ingreso_base[k] for f in r.filas))
    assert sum(v.escenario for v in tot.por_pagador.values()) == pytest.approx(tot.ingreso_total.escenario)
    sem = correr_ingresos(m_esc=montos(1.2))
    assert tot.ingreso_por_semestre_matriculado.base == pytest.approx(tot.ingreso_total.base / sem.totales.semestres_matriculados.base)
    assert tot.ingreso_por_semestre_matriculado.escenario == pytest.approx(tot.ingreso_total.escenario / sem.totales.semestres_matriculados.escenario)


def test_revenue_band_is_deterministic_and_collapses_with_one_draw():
    a, b = correr_ingresos().ingresos, correr_ingresos().ingresos
    assert a == b
    assert any(f.ingreso_p95 > f.ingreso_p5 for f in a.filas)
    sin = correr_ingresos(realizaciones=1).ingresos
    for f in sin.filas:
        assert f.ingreso_p5 == pytest.approx(f.ingreso_p95)


def test_faculty_amounts_notice_only_when_a_program_of_the_scope_uses_them():
    assert "montos_de_facultad" in correr_ingresos(facultad=["P1"]).ingresos.avisos
    assert "montos_de_facultad" not in correr_ingresos(facultad=["P2"], idx=[0]).ingresos.avisos


def test_revenue_payload_has_no_per_program_fields():
    r = correr_ingresos().ingresos
    assert set(r.model_dump()) == {"unidad", "pagadores_ingreso", "pagadores_no_percibido", "filas", "totales", "avisos"}
    assert set(r.filas[0].model_dump()) == {"semestre", "ingreso_base", "ingreso_escenario", "no_percibido_base", "no_percibido_escenario",
                                            "ingreso_p5", "ingreso_p95", "ingreso_escenario_total"}


def test_real_size_is_the_sum_of_base_entrants_of_the_scope_in_the_reference_year():
    datos = hacer_datos()
    esc = escenario(horizonte=3)
    base, _ = resolver(esc.model_copy(update={"palancas": []}), datos, {}, BASE)
    entran = np.asarray(base.ingresos, dtype=float)[-1]
    r, _ = correr(horizonte=3)
    assert r.ingresos_reales_base == pytest.approx(float(entran.sum()))
    # scaling the normalized cohort by real / normalized gives the real entrants
    assert r.tamano_cohorte_base * (r.ingresos_reales_base / r.tamano_cohorte_base) == pytest.approx(float(entran.sum()))
    # a sub-scope counts only its own programs
    r1, _ = correr(horizonte=3, idx=[1, 2])
    assert r1.ingresos_reales_base == pytest.approx(float(entran[[1, 2]].sum()))
    assert r1.tamano_cohorte_base == pytest.approx(100.0)
