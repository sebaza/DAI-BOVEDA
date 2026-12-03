"""Level shifts for the 2024 regulation: the pure functions, the fixed adoption rule and the person-period row selection."""
import numpy as np
import pandas as pd
import pytest

from evaluation import ajuste_reglamento as AR
from evaluation import recalibracion_t3 as RT3


# ------------------------------------------------------------------------------------------------ the shift
def test_shift_recovers_known_offset():
    rng = np.random.default_rng(0)
    p = rng.uniform(.05, .4, 20000)
    y = rng.random(20000) < AR.aplicar_desplazamiento(p, -1.0)
    assert abs(AR.desplazamiento_logit(p, y) + 1.0) < 0.05


def test_shift_bounded_when_no_events():
    assert AR.desplazamiento_logit(np.full(100, .2), np.zeros(100, bool)) == -6.0
    assert AR.desplazamiento_logit(np.full(100, .2), np.ones(100, bool)) == 6.0
    assert AR.desplazamiento_logit(np.array([]), np.array([], dtype=bool)) == 0.0          # nothing to fit: no shift


def test_apply_zero_shift_is_identity_and_stays_in_the_open_interval():
    p = np.array([0.0, 0.01, 0.5, 0.99, 1.0])
    assert np.allclose(AR.aplicar_desplazamiento(p, 0.0)[1:4], p[1:4])
    q = AR.aplicar_desplazamiento(p, 2.0)
    assert np.all((q > 0) & (q < 1)) and np.all(np.diff(q) >= 0)


# ------------------------------------------------------------------------------------------------ the adoption rule
def _datos(n_eventos, n=6000, seed=1):
    rng = np.random.default_rng(seed)
    p = rng.uniform(.05, .4, n)
    y = np.zeros(n, dtype=bool)
    y[rng.permutation(n)[:n_eventos]] = True
    return p, y, np.arange(n)


def test_juzgar_requires_twenty_events():
    p, y, persona = _datos(19)
    r = AR.juzgar(p, y, persona, a=-1.0)
    assert not r["adoptado"] and r["motivo"] == "pocos_eventos" and r["eventos"] == 19
    assert AR.MIN_EVENTOS_COMPROBACION == 20


def test_juzgar_adopts_only_when_ci_below_zero():
    rng = np.random.default_rng(2)
    p = rng.uniform(.05, .4, 8000)
    y = rng.random(8000) < AR.aplicar_desplazamiento(p, -1.0)
    persona = np.arange(8000)
    bueno = AR.juzgar(p, y, persona, a=-1.0)
    assert bueno["adoptado"] and bueno["motivo"] == "adoptado" and bueno["ic_delta"][2] < 0
    assert bueno["brier_despues"] < bueno["brier_antes"] and abs(bueno["eo_despues"] - 1) < abs(bueno["eo_antes"] - 1)
    nulo = AR.juzgar(p, y, persona, a=0.0)
    assert not nulo["adoptado"] and nulo["motivo"] == "no_mejora" and nulo["ic_delta"] == [0.0, 0.0, 0.0]
    malo = AR.juzgar(p, y, persona, a=+1.5)
    assert not malo["adoptado"] and malo["motivo"] == "no_mejora" and malo["ic_delta"][0] > 0


def test_juzgar_does_not_adopt_when_the_interval_touches_zero():
    rng = np.random.default_rng(3)
    p = rng.uniform(.05, .4, 400)
    y = rng.random(400) < AR.aplicar_desplazamiento(p, -0.05)               # a tiny true offset: a small gain that the interval cannot exclude
    r = AR.juzgar(p, y, np.arange(400), a=-0.05)
    assert r["eventos"] >= 20 and not r["adoptado"] and r["motivo"] == "no_mejora"


def test_bootstrap_is_paired_by_person():
    rng = np.random.default_rng(4)
    base_p = rng.uniform(.05, .4, 300)
    base_y = rng.random(300) < AR.aplicar_desplazamiento(base_p, -1.0)
    p, y = np.repeat(base_p, 5), np.repeat(base_y, 5)
    por_persona = AR.juzgar(p, y, np.repeat(np.arange(300), 5), a=-1.0)["ic_delta"]
    como_independientes = AR.juzgar(p, y, np.arange(1500), a=-1.0)["ic_delta"]
    assert (por_persona[2] - por_persona[1]) > 1.5 * (como_independientes[2] - como_independientes[1])
    assert por_persona[0] == pytest.approx(como_independientes[0])           # the point estimate does not depend on the clustering


def test_juzgar_is_deterministic_and_reports_calibration():
    p, y, persona = _datos(300)
    assert AR.juzgar(p, y, persona, a=-1.0) == AR.juzgar(p, y, persona, a=-1.0)
    r = AR.juzgar(p, y, persona, a=-1.0)
    assert r["n"] == 6000 and r["eo_antes"] == pytest.approx(p.sum() / 300)
    assert AR.juzgar(p[:50], np.zeros(50, bool), np.arange(50), a=-1.0)["eo_antes"] is None      # E/O is undefined with no event


def test_juzgar_accepts_the_probabilities_after_the_shift():
    p, y, persona = _datos(400)
    despues = AR.aplicar_desplazamiento(p, -1.0)
    assert AR.juzgar(p, y, persona, a=-1.0, p_despues=despues) == AR.juzgar(p, y, persona, a=-1.0)


# ------------------------------------------------------------------------------------------------ T3 person-semester rows
def _fila_t3(adm="202410", tiempo=7, causa=2, k=2):
    return {"persona_key": "x", "episodio_id": 1, "periodo_admision": adm, "tiempo": tiempo, "causa": causa, "k": k}


def test_semester_row_is_chosen_by_calendar_period_of_the_slot():
    # admitted 202410: slot 1 = 202410, 2 = 202420, 3 = 202510, 4 = 202520, 5 = 202610; k = 2 -> u = slot - 2
    d = pd.DataFrame([_fila_t3(tiempo=5, causa=0)])
    est = AR.semestre_en_periodo(d, "202520")
    cmp_ = AR.semestre_en_periodo(d, "202610")
    assert list(est["u"]) == [2] and list(cmp_["u"]) == [3]
    assert list(est["clase"]) == [0] and list(cmp_["clase"]) == [0]        # censored at slot 5: alive in both semesters


def test_event_belongs_to_its_own_semester_only():
    d = pd.DataFrame([_fila_t3(tiempo=4, causa=1)])                       # graduates in slot 4 = 202520
    est, cmp_ = AR.semestre_en_periodo(d, "202520"), AR.semestre_en_periodo(d, "202610")
    assert list(est["clase"]) == [1] and len(cmp_) == 0                   # nothing after the exit: not at risk in 202610


def test_a_person_who_left_before_the_period_has_no_row_and_the_horizon_is_respected():
    d = pd.DataFrame([_fila_t3(tiempo=3, causa=2), _fila_t3(adm="202410", tiempo=25, causa=0)])
    assert len(AR.semestre_en_periodo(d, "202520")) == 1                  # the first one left in slot 3 (202510)
    lejos = pd.DataFrame([_fila_t3(adm="201510", tiempo=25, causa=0)])    # admitted 2015: 202520 is slot 21 > JMAX
    assert len(AR.semestre_en_periodo(lejos, "202520")) == 0


def test_t3_shift_is_finite_with_no_events_and_matches_the_multinomial_fit():
    rng = np.random.default_rng(5)
    h1, h2 = rng.uniform(.01, .05, 4000), rng.uniform(.02, .10, 4000)
    a = AR.ajuste_t3(h1, h2, np.zeros(4000, dtype="int64"))
    assert a == (-6.0, -6.0)                                            # no event of either cause: bounded, not an error
    clase = rng.choice([0, 1, 2], 4000, p=[.9, .02, .08])
    a1, a2 = AR.ajuste_t3(h1, h2, clase)
    ref = RT3.ajustar(h1[:, None], h2[:, None], np.ones(4000, dtype="int64"), clase, "V1")["a"]
    assert (a1, a2) == pytest.approx((np.clip(ref[0, 0], -6, 6), np.clip(ref[1, 0], -6, 6)))
    d1, d2 = AR.riesgos_desplazados(h1, h2, (a1, a2))
    assert np.all(d1 + d2 < 1) and d1.shape == h1.shape


# ------------------------------------------------------------------------------------------------ a cell
def test_celda_binaria_sin_periodo_de_comprobacion():
    d = pd.DataFrame({"p": [.2, .3], "y": [0, 1], "persona": ["a", "b"], "decidido": ["202520", "202520"]})
    r = AR.celda_binaria(d, "t5", 2, None, "lr_umb")
    assert r["motivo"] == "sin_periodo_comprobacion" and r["a"] is None and r["adoptado"] is False and r["n_est"] == 2


def test_celda_binaria_adopts_and_publishes_the_pooled_shift():
    rng = np.random.default_rng(6)
    p = rng.uniform(.05, .4, 6000)
    y = rng.random(6000) < AR.aplicar_desplazamiento(p, -1.0)
    d = pd.DataFrame({"p": p, "y": y.astype(int), "persona": np.arange(6000), "decidido": ["202520"] * 3000 + ["202610"] * 3000})
    r = AR.celda_binaria(d, "t1", 2, None, "lr_acad")
    assert r["adoptado"] and r["motivo"] == "adoptado" and abs(r["a"] + 1.0) < 0.2
    assert r["a_publicado"] == pytest.approx(AR.desplazamiento_logit(p, y)) and r["n_est"] == 3000 and r["n"] == 3000
    assert set(r) >= {"tarea", "k", "causa", "modelo", "a", "n_est", "eventos_est", "n", "eventos", "brier_antes", "brier_despues", "ic_delta",
                      "eo_antes", "eo_despues", "adoptado", "motivo"}


def test_celda_with_no_events_in_estimation_stays_finite_and_is_not_adopted():
    d = pd.DataFrame({"p": np.full(400, .2), "y": [0] * 200 + [1] * 200, "persona": np.arange(400), "decidido": ["202520"] * 200 + ["202610"] * 200})
    r = AR.celda_binaria(d, "t5", 2, None, "lr_umb")
    assert r["a"] == -6.0 and np.isfinite(r["brier_despues"]) and not r["adoptado"]


def test_periods_and_cells_without_a_kept_model():
    assert AR.ESTIMACION == "202520" and AR.COMPROBACION == "202610"
    assert [c[:3] for c in AR.CELDAS_SIN_MODELO] == [("t4", 2, None), ("t4", 4, None), ("t6", 0, None)]
