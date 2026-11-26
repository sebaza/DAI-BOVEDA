"""Yearly outlook of the current students from the T3 competing-risk curves: conditioning on being at risk at the close, calendar years, horizon."""
import numpy as np
import pytest

from evaluation import perspectiva_t3 as P

CORTE = "202610"


def curvas(n=3, U=18, h1=0.02, h2=0.01):
    """Constant cause-specific hazards -> F1, F2, S of shape [n, U] (same rule as ``models.t3_data.cif_desde_riesgos``)."""
    from models.t3_data import cif_desde_riesgos

    return cif_desde_riesgos(np.full((n, U), h1), np.full((n, U), h2))


def test_conditioning_on_survival_gives_probabilities_that_add_up_to_one():
    c = curvas(n=4, U=18)
    g, l, r = P.condicionado(c, np.full(4, 1), np.full(4, 5))
    assert np.allclose(g + l + r, 1.0) and (g > 0).all() and (l > 0).all() and (r < 1).all()
    s0 = c["S"][:, 0]
    assert g == pytest.approx((c["F1"][:, 4] - c["F1"][:, 0]) / s0)               # u = 5 -> column 4; u0 = 1 -> column 0


def test_without_observed_time_it_is_the_plain_cumulative_incidence():
    c = curvas(n=2, U=20)
    g, l, r = P.condicionado(c, np.zeros(2, dtype=int), np.full(2, 3))               # cut at the close: nothing observed yet
    assert g == pytest.approx(c["F1"][:, 2]) and l == pytest.approx(c["F2"][:, 2]) and r == pytest.approx(c["S"][:, 2])


def test_a_horizon_not_after_the_observed_time_adds_nothing():
    c = curvas(n=2, U=20)
    g, l, r = P.condicionado(c, np.full(2, 3), np.full(2, 3))
    assert (g == 0).all() and (l == 0).all() and (r == 1).all()


def test_a_student_with_no_risk_left_at_the_close_is_not_scored_out_of_range():
    c = {"F1": np.array([[0.6, 0.6, 0.6]]), "F2": np.array([[0.4, 0.4, 0.4]]), "S": np.array([[0.0, 0.0, 0.0]])}
    g, l, r = P.condicionado(c, np.array([1]), np.array([3]))
    assert np.isfinite([g, l, r]).all() and 0 <= g[0] <= 1 and 0 <= l[0] <= 1 and r[0] == pytest.approx(1 - g[0] - l[0])


def test_calendar_years_end_at_the_second_semester_and_stop_at_the_last_semester_the_model_predicts():
    # admission 202510 and cut k = 2 (end of 202520); 202610 is slot 3 (u0 = 1); the model sees 18 semesters after the cut = slot 20 = 203420
    c = curvas(n=2, U=18)
    a = P.por_anio(c, ["202510", "202510"], 2, CORTE, range(2026, 2037))
    assert sorted(a) == list(range(2026, 2037))
    assert np.isfinite(a[2034]["egresados"]).all()                                   # 203420 is slot 20: still predicted
    assert np.isnan(a[2035]["egresados"]).all() and np.isnan(a[2036]["siguen"]).all()   # beyond: never extrapolated


def test_a_cut_at_the_close_has_nothing_observed_so_the_first_year_is_the_plain_curve():
    c = curvas(n=1, U=18)
    a = P.por_anio(c, ["202520"], 2, CORTE, [2026, 2034, 2035])                      # admission 202520, k = 2: the cut is 202610 itself
    assert a[2026]["egresados"][0] == pytest.approx(c["F1"][0, 0])                  # 202620 is u = 1
    assert np.isfinite(a[2034]["egresados"][0]) and np.isnan(a[2035]["egresados"][0])


def test_each_year_adds_up_to_one_per_student_and_grows_with_time():
    c = curvas(n=3, U=18)
    a = P.por_anio(c, ["202510"] * 3, 2, CORTE, range(2026, 2030))
    for y in range(2026, 2030):
        assert np.allclose(a[y]["egresados"] + a[y]["salidas"] + a[y]["siguen"], 1.0)
    assert (a[2027]["egresados"] > a[2026]["egresados"]).all() and (a[2027]["siguen"] < a[2026]["siguen"]).all()


def test_the_end_of_2026_is_one_semester_after_the_close_and_2027_three():
    c = curvas(n=1, U=20)
    a = P.por_anio(c, ["202610"], 0, CORTE, [2026, 2027])                            # k = 0: slot 1 is 202610, u0 = 1
    g1, _, _ = P.condicionado(c, np.array([1]), np.array([2]))                       # 202620 is slot 2
    g3, _, _ = P.condicionado(c, np.array([1]), np.array([4]))                       # 202720 is slot 4
    assert a[2026]["egresados"][0] == pytest.approx(g1[0]) and a[2027]["egresados"][0] == pytest.approx(g3[0])
