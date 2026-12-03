"""Projection ranges that carry the model's historical error in percentage points: scale per cell, between-program scale, combination."""
import numpy as np
import pytest
from scipy.stats import t as t_student

from evaluation import error_historico as EH

P = np.linspace(0.05, 0.9, 200)


def test_cohort_error_is_observed_minus_expected_in_points():
    assert EH.error_cohorte(np.full(100, 0.3), np.array([1] * 40 + [0] * 60)) == pytest.approx(0.10)


def test_scale_is_measured_around_zero_not_around_the_mean():
    regs = [{"cohorte": c, "p": np.full(1000, 0.3), "y": (np.arange(1000) < 400).astype(int), "programa": np.zeros(1000)} for c in (1, 2, 3)]
    esc = EH.escala_de_registros(regs)                         # every cohort has the same +10 points error: no spread, but the range still widens
    assert esc["r"] == pytest.approx(0.10) and esc["m"] == 3 and esc["cohortes"] == [1, 2, 3] and esc["extrapolado"] is False
    assert EH.escala_de_registros([]) is None


def test_t_quantile_has_m_degrees_of_freedom():
    assert EH.t_cuantil(2) == pytest.approx(t_student.ppf(0.975, 2)) and EH.t_cuantil(6) == pytest.approx(t_student.ppf(0.975, 6))


def test_zero_scale_gives_the_old_sampling_only_range():
    r = EH.combinar([EH.componente(P, {"r": 0.0, "r_g": 0.0, "m": 3})])
    sd = np.sqrt((P * (1 - P)).sum())
    assert r["esperados"] == pytest.approx(P.sum()) and r["lo"] == pytest.approx(P.sum() - 1.96 * sd) and r["hi"] == pytest.approx(P.sum() + 1.96 * sd)


def test_shift_half_width_is_t_times_scale_times_n_and_symmetric():
    c = EH.componente(P, {"r": 0.02, "r_g": 0.0, "m": 4})
    assert c["lo_d"] == c["hi_d"] == pytest.approx(t_student.ppf(0.975, 4) * 0.02 * len(P))
    r = EH.combinar([c])
    assert r["lo"] <= r["esperados"] <= r["hi"] and r["generaciones"] == 4 and r["rango_extrapolado"] is False
    ancho = EH.combinar([EH.componente(P, {"r": 0.05, "r_g": 0.0, "m": 4})])
    assert ancho["lo"] < r["lo"] and ancho["hi"] > r["hi"] and ancho["esperados"] == r["esperados"]


def test_a_cell_with_expected_near_zero_has_a_bounded_half_width():
    p = np.full(2000, 0.0005)                                   # almost nobody graduates yet
    c = EH.componente(p, {"r": 0.004, "r_g": 0.0, "m": 3})      # an error of 0.4 points of the students
    r = EH.combinar([c])
    assert r["hi"] - r["esperados"] <= 3.2 * 0.004 * 2000 + 1.96 * np.sqrt((p * (1 - p)).sum()) + 1e-9
    assert r["hi"] < 60 and r["lo"] == 0.0                      # tens of students, not thousands


def test_program_scope_adds_the_between_program_scale_and_other_scopes_do_not():
    esc = {"r": 0.02, "r_g": 0.04, "m": 5}
    prog = EH.combinar([EH.componente(P, esc, programa=True)])
    otro = EH.combinar([EH.componente(P, esc, programa=False)])
    igual = EH.combinar([EH.componente(P, {"r": float(np.hypot(0.02, 0.04)), "r_g": 0.0, "m": 5}, programa=True)])
    assert prog["hi"] > otro["hi"] and prog["lo"] < otro["lo"]
    assert prog["lo"] == pytest.approx(igual["lo"]) and prog["hi"] == pytest.approx(igual["hi"])


def test_range_is_clipped_to_zero_and_n():
    r = EH.combinar([EH.componente(np.array([0.99, 0.98, 0.02]), {"r": 0.9, "r_g": 0.0, "m": 2})])
    assert 0.0 <= r["lo"] <= r["esperados"] <= r["hi"] <= 3.0


def test_blocks_add_shift_linearly_and_sampling_in_quadrature():
    esc = {"r": 0.03, "r_g": 0.0, "m": 3}
    a, b = np.full(100, 0.3), np.full(50, 0.6)
    ca, cb = EH.componente(a, esc), EH.componente(b, esc)
    r = EH.combinar([ca, cb])
    desplazamiento = ca["lo_d"] + cb["lo_d"]
    muestreo = np.sqrt(ca["samp"] ** 2 + cb["samp"] ** 2)
    assert r["esperados"] == pytest.approx(a.sum() + b.sum())
    assert r["lo"] == pytest.approx(a.sum() + b.sum() - np.hypot(desplazamiento, muestreo))


def test_a_cell_without_scale_leaves_the_range_null_but_keeps_the_expected():
    r = EH.combinar([EH.componente(P, {"r": 0.02, "r_g": 0.0, "m": 3}), EH.componente(P, None)])
    assert r["lo"] is None and r["hi"] is None and r["generaciones"] is None and r["esperados"] == pytest.approx(2 * P.sum())
    assert EH.combinar([]) is None


def test_extrapolated_flag_travels_to_the_total():
    assert EH.combinar([EH.componente(P, {"r": 0.02, "r_g": 0.0, "m": 3, "extrapolado": True})])["rango_extrapolado"] is True


def test_between_group_variance_is_floored_at_zero_and_positive_with_real_heterogeneity():
    rng = np.random.default_rng(0)
    n_g, p = 400, 0.3
    v = np.full(40, p * (1 - p) / n_g)
    solo_muestreo = rng.binomial(n_g, p, 40) / n_g - p
    assert EH.varianza_entre_grupos(solo_muestreo, np.zeros(40), v) < 1e-3
    assert EH.varianza_entre_grupos(solo_muestreo + rng.normal(0, 0.1, 40), np.zeros(40), v) > 0.005
    assert EH.varianza_entre_grupos(np.zeros(40), np.zeros(40), v) == 0.0


def test_scale_uses_only_programs_of_at_least_30_for_the_between_scale():
    rng = np.random.default_rng(1)
    regs = []
    for coh in (1, 2, 3):
        prog = np.repeat(np.arange(10), 100)
        p = np.full(len(prog), 0.3)
        sesgo = rng.normal(0, 0.08, 10)                        # real between-program heterogeneity, in points
        y = rng.random(len(prog)) < np.clip(0.3 + sesgo[prog], 0, 1)
        regs.append({"cohorte": coh, "p": p, "y": y.astype(int), "programa": prog})
    assert EH.escala_de_registros(regs)["r_g"] > 0.03
    pequenos = [{**r, "programa": np.arange(len(r["p"]))} for r in regs]       # one student per program: nothing to estimate
    assert EH.escala_de_registros(pequenos)["r_g"] == 0.0


def test_leave_one_out_coverage_counts_the_observed_inside_the_range():
    rng = np.random.default_rng(2)
    regs = []
    for coh in range(6):
        p = np.full(3000, 0.3)
        y = rng.random(3000) < 0.3 + rng.normal(0, 0.02)
        regs.append({"cohorte": coh, "p": p, "y": y.astype(int), "programa": np.repeat(np.arange(30), 100)})
    v = EH.validar_registros(regs)
    assert v["total"]["n"] == 6 and v["total"]["despues"] >= v["total"]["antes"] and v["programa"]["n"] == 6 * 30
    assert v["total"]["ancho_puntos_mediano"] > 0 and v["total"]["ancho_relativo_mediano"] > 0


def curvas_t3(n, U=18, h1=0.02, h2=0.01):
    from models.t3_data import cif_desde_riesgos

    return cif_desde_riesgos(np.full((n, U), h1), np.full((n, U), h2))


def cohorte_t3(cohorte, k, n=600, seg=14, U=18, sesgo=0.0, seed=0):
    rng = np.random.default_rng(seed + cohorte)
    h1, h2 = 0.02 * np.exp(sesgo), 0.01
    tiempo = np.full(n, seg)
    causa = np.zeros(n, dtype=int)
    vivo = np.ones(n, dtype=bool)
    for s in range(k + 1, seg + 1):
        u = rng.random(n)
        e1 = vivo & (u < h1)
        e2 = vivo & (u >= h1) & (u < h1 + h2)
        tiempo[e1 | e2] = s
        causa[e1], causa[e2] = 1, 2
        vivo &= ~(e1 | e2)
    return {"cohorte": cohorte, "k": k, "causas": curvas_t3(n, U), "tiempo": tiempo, "causa": causa,
            "seguimiento": np.full(n, seg), "programa": np.repeat(np.arange(n // 100), 100)}


def historia(k=2, **kw):
    return EH.Escalas(t3={k: [cohorte_t3(2018, k, seg=16, **kw), cohorte_t3(2019, k, seg=14, **kw), cohorte_t3(2020, k, seg=12, **kw)]})


def test_t3_cell_uses_only_cohorts_with_real_follow_up():
    E = historia()
    assert E.t3(2, "egreso", 1, 9)["cohortes"] == [2018, 2019, 2020] and E.t3(2, "egreso", 1, 9)["m"] == 3
    assert E.t3(2, "egreso", 1, 12)["cohortes"] == [2018, 2019]          # slot 14: 2020 (12 semesters of follow-up) is out


def test_an_unobserved_lead_takes_the_scale_of_the_nearest_observed_lead_and_is_flagged():
    E = historia()
    lejos = E.t3(2, "egreso", 1, 17)                                      # slot 19: only nobody is followed that far
    cercano = E.t3(2, "egreso", 1, 12)                                    # the largest lead with at least 2 cohorts
    assert lejos["extrapolado"] is True and lejos["r"] == pytest.approx(cercano["r"]) and lejos["m"] == cercano["m"]
    assert E.t3(2, "egreso", 1, 13)["extrapolado"] is True and E.t3(2, "egreso", 1, 13)["r"] == pytest.approx(cercano["r"])
    assert E.t3(2, "egreso", 1, 9)["extrapolado"] is False


def test_without_that_u0_the_nearest_u0_with_data_is_used():
    E = EH.Escalas(t3={2: [cohorte_t3(c, 2, seg=14) for c in (2018, 2019, 2020)]})
    cel = E.t3(2, "egreso", 17, 18)                                       # nobody is at risk after 17 semesters: another u0 serves
    assert cel is not None and cel["extrapolado"] is True


def test_t3_quantities_are_estimated_separately():
    E = historia(sesgo=0.5)
    eg, sal = E.t3(2, "egreso", 1, 6), E.t3(2, "salida", 1, 6)
    assert eg["r"] > 0.01 and sal["r"] < eg["r"] * 3 and E.t3(2, "siguen", 1, 6)["r"] > 0


def test_a_mixed_group_adds_the_shift_of_each_cell_with_its_own_scale():
    E = historia()
    p = np.full(40, 0.2)
    u0, u = np.array([1] * 25 + [1] * 15), np.array([4] * 25 + [9] * 15)
    comps = E.componentes(p, "t3", 2, "egreso", u0, u, programa=False)
    assert len(comps) == 2
    a, b = E.t3(2, "egreso", 1, 4), E.t3(2, "egreso", 1, 9)
    esperado = EH.t_cuantil(a["m"]) * a["r"] * 25 + EH.t_cuantil(b["m"]) * b["r"] * 15
    assert sum(c["lo_d"] for c in comps) == pytest.approx(esperado)
    assert EH.combinar(comps)["esperados"] == pytest.approx(8.0)
    assert not np.isclose(a["r"], b["r"])                                  # the widest cell is NOT used for everybody


def test_no_history_gives_the_null_path():
    E = EH.Escalas(t3={})
    c = E.componentes(np.full(5, 0.3), "t3", 2, "egreso", np.array([1] * 5), np.array([4] * 5))
    assert EH.combinar(c)["lo"] is None
    assert EH.combinar(E.componentes(np.full(5, 0.3), "t1", 1, "continua", None, None))["lo"] is None
    assert EH.combinar(E.componentes(np.full(5, 0.3), "t3", 2, "egreso", None, None))["lo"] is None


def test_fixed_scales_for_t1_and_t5_come_from_their_records():
    rng = np.random.default_rng(5)
    regs = []
    for coh in (2024, 2025):
        p = np.full(2000, 0.2)
        regs.append({"cohorte": coh, "p": p, "y": (rng.random(2000) < 0.3).astype(int), "programa": np.repeat(np.arange(20), 100)})
    E = EH.Escalas(fijas={("t5", 2, "eliminacion"): regs})
    (c,) = E.componentes(np.full(100, 0.2), "t5", 2, "eliminacion", None, None)
    assert c["m"] == 2 and c["lo_d"] == pytest.approx(EH.t_cuantil(2) * 0.10 * 100, rel=0.15)


def test_summary_lists_only_the_scales_that_were_used_in_points():
    E = historia()
    E.componentes(np.full(10, 0.2), "t3", 2, "egreso", np.array([1] * 10), np.array([5] * 10))
    r = E.resumen()
    assert len(r["t3"]) == 1 and r["t3"][0]["u"] == 5 and r["t3"][0]["cohortes"] == [2018, 2019, 2020] and "r" in r["t3"][0] and "s" not in r["t3"][0]
    assert r["unidad"].startswith("puntos")
