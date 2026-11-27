"""Post-hoc recalibration of the T3 competing-risks hazards (experiment, docs/10_benchmark_t3.md): the shift of the multinomial
log-odds per cause, its maximum-likelihood fit on person-period rows, the rebuilt cumulative incidences and the selection helpers.
Numpy / scipy only; the database and the kept models are not needed."""
import numpy as np
import pytest

pytest.importorskip("sklearn")

from evaluation import metrics_t3 as M3                    # noqa: E402
from evaluation import recalibracion_t3 as R               # noqa: E402
from models.t3_data import cif_desde_riesgos               # noqa: E402


def hazards(n=6, U=10, seed=0):
    rng = np.random.default_rng(seed)
    h1 = rng.uniform(0.005, 0.12, (n, U))
    h2 = rng.uniform(0.005, 0.08, (n, U))
    return h1, h2


# ---------------------------------------------------------------------------------------------
# hazards <-> cumulative incidences
# ---------------------------------------------------------------------------------------------
def test_hazards_are_recovered_from_the_cumulative_incidences():
    h1, h2 = hazards()
    r1, r2 = R.riesgos_desde_cifs(cif_desde_riesgos(h1, h2))
    assert r1 == pytest.approx(h1, abs=1e-12) and r2 == pytest.approx(h2, abs=1e-12)


def test_no_risk_left_gives_finite_hazards():
    cifs = {"F1": np.array([[0.6, 0.6, 0.6]]), "F2": np.array([[0.4, 0.4, 0.4]]), "S": np.array([[0.0, 0.0, 0.0]])}
    h1, h2 = R.riesgos_desde_cifs(cifs)
    assert np.isfinite(h1).all() and np.isfinite(h2).all() and (h1 >= 0).all() and (h1 + h2 <= 1).all()


# ---------------------------------------------------------------------------------------------
# applying a shift
# ---------------------------------------------------------------------------------------------
def test_delta_zero_reproduces_the_input_curves_exactly():
    h1, h2 = hazards(n=20, U=18, seed=3)
    base = cif_desde_riesgos(h1, h2)
    banda = np.tile(np.array([0] * 6 + [1] * 2 + [2] * 10), (20, 1))
    for variante in R.VARIANTES:
        out = R.recalibrar_cifs(base, R.identidad(variante), banda)
        for c in ("F1", "F2", "S"):
            assert out[c] == pytest.approx(base[c], abs=1e-9)


def test_a_positive_delta_raises_only_its_cause_odds_against_survival():
    h1, h2 = hazards(n=3, U=4)
    p = {"variante": "V1", "a": np.array([[0.5], [0.0]]), "b": np.array([1.0, 1.0])}
    n1, n2 = R.aplicar_riesgos(h1, h2, p)
    odds = lambda h, g: h / (1 - h - g)                                       # noqa: E731
    assert odds(n1, n2) == pytest.approx(odds(h1, h2) * np.exp(0.5))
    assert (n2 / (1 - n1 - n2)) == pytest.approx(h2 / (1 - h1 - h2))            # the other cause keeps its odds against survival
    assert (n1 + n2 < 1).all()


def test_curves_stay_valid_under_extreme_shifts():
    h1, h2 = hazards(n=30, U=18, seed=5)
    base = cif_desde_riesgos(h1, h2)
    banda = np.zeros((30, 18), dtype=int)
    for a1, a2, b1 in [(8, 8, 1.0), (-8, -8, 1.0), (3, -3, 2.5), (0, 0, -1.5), (5, 0, 0.0)]:
        p = {"variante": "V3", "a": np.array([[a1], [a2]], dtype=float), "b": np.array([b1, b1])}
        out = R.recalibrar_cifs(base, p, banda)
        for c in ("F1", "F2", "S"):
            assert np.isfinite(out[c]).all() and (out[c] >= -1e-12).all() and (out[c] <= 1 + 1e-12).all()
        assert (np.diff(out["F1"], axis=1) >= -1e-12).all() and (np.diff(out["F2"], axis=1) >= -1e-12).all()
        assert (out["F1"] + out["F2"] <= 1 + 1e-12).all()
        assert out["F1"] + out["F2"] + out["S"] == pytest.approx(np.ones_like(out["S"]))


# ---------------------------------------------------------------------------------------------
# bands
# ---------------------------------------------------------------------------------------------
def test_bands_are_up_to_the_nominal_slot_the_next_two_and_beyond():
    banda = R.bandas(np.array([1, 8, 9, 10, 11, 12]), np.array([8, 8, 8, 8, 8, 8]))
    assert banda.tolist() == [0, 0, 1, 1, 2, 2]
    por_fila = R.bandas(np.array([[9, 10], [9, 10]]), np.array([[8], [10]]))      # per-episode nominal duration
    assert por_fila.tolist() == [[1, 1], [0, 0]]


# ---------------------------------------------------------------------------------------------
# maximum likelihood
# ---------------------------------------------------------------------------------------------
def test_v1_matches_the_hand_computed_maximum_likelihood():
    """One slot, baseline hazards (0.3, 0.1, survive 0.6), observed 50 survive / 30 graduate / 20 exit: two free log-odds shifts
    saturate the three proportions, so ``delta_c = log(n_c / n_0) - log(h_c / h_0)``."""
    n = 100
    h1, h2 = np.full((n, 1), 0.3), np.full((n, 1), 0.1)
    u = np.ones(n, dtype=int)
    causa = np.array([0] * 50 + [1] * 30 + [2] * 20)
    p = R.ajustar(h1, h2, u, causa, "V1", banda=np.zeros((n, 1), dtype=int))
    assert p["a"][0, 0] == pytest.approx(np.log(30 / 50) - np.log(0.3 / 0.6), abs=1e-6)
    assert p["a"][1, 0] == pytest.approx(np.log(20 / 50) - np.log(0.1 / 0.6), abs=1e-6)
    assert p["a"][0, 0] == pytest.approx(np.log(1.2), abs=1e-6) and p["a"][1, 0] == pytest.approx(np.log(2.4), abs=1e-6)


def test_censored_episodes_contribute_only_their_survived_semesters():
    """Two slots with constant baseline; episodes: 40 leave at 1 via cause 1, 60 survive slot 1 and are censored at slot 2
    (class 0 at both). With censoring at u = 2 the slot-2 rows are survivals, so the fit is driven by 100 rows at slot 1
    (40 events) and 60 survivals at slot 2: closed form via the saturated proportions of the pooled rows."""
    h1 = np.full((100, 2), 0.2)
    h2 = np.full((100, 2), 0.05)
    u = np.array([1] * 40 + [2] * 60)
    causa = np.array([1] * 40 + [0] * 60)
    p = R.ajustar(h1, h2, u, causa, "V1", banda=np.zeros((100, 2), dtype=int))
    # pooled rows: 160 (100 at slot 1, 60 at slot 2); 40 graduate, 0 exit, 120 survive. delta_2 -> -inf (bounded), delta_1 closed form
    assert p["a"][0, 0] == pytest.approx(np.log(40 / 120) - np.log(0.2 / 0.75), abs=1e-4)
    assert p["a"][1, 0] < -5.0


def test_known_offsets_are_recovered_from_simulated_follow_up():
    n, U = 30000, 8
    rng = np.random.default_rng(11)
    h1 = rng.uniform(0.03, 0.15, (n, U))
    h2 = rng.uniform(0.02, 0.10, (n, U))
    verdad = {"variante": "V1", "a": np.array([[0.5], [-0.4]]), "b": np.array([1.0, 1.0])}
    t1, t2 = R.aplicar_riesgos(h1, h2, verdad)
    u, causa = simular(t1, t2, rng)
    p = R.ajustar(h1, h2, u, causa, "V1", banda=np.zeros((n, U), dtype=int))
    assert p["a"][0, 0] == pytest.approx(0.5, abs=0.06) and p["a"][1, 0] == pytest.approx(-0.4, abs=0.06)


def test_v3_recovers_intercept_and_slope_and_v2_recovers_the_band_shifts():
    n, U = 40000, 8
    rng = np.random.default_rng(12)
    h1 = rng.uniform(0.01, 0.25, (n, U))
    h2 = rng.uniform(0.01, 0.15, (n, U))
    verdad3 = {"variante": "V3", "a": np.array([[0.3], [-0.2]]), "b": np.array([0.7, 1.2])}
    t1, t2 = R.aplicar_riesgos(h1, h2, verdad3)
    u, causa = simular(t1, t2, rng)
    p3 = R.ajustar(h1, h2, u, causa, "V3", banda=np.zeros((n, U), dtype=int))
    assert p3["a"][:, 0] == pytest.approx([0.3, -0.2], abs=0.12) and p3["b"] == pytest.approx([0.7, 1.2], abs=0.1)
    banda = np.tile(np.array([0, 0, 0, 1, 1, 2, 2, 2]), (n, 1))
    verdad2 = {"variante": "V2", "a": np.array([[0.4, 0.0, -0.5], [-0.3, 0.2, 0.0]]), "b": np.array([1.0, 1.0])}
    t1, t2 = R.aplicar_riesgos(h1, h2, verdad2, banda)
    u, causa = simular(t1, t2, rng)
    p2 = R.ajustar(h1, h2, u, causa, "V2", banda=banda)
    assert p2["a"] == pytest.approx(verdad2["a"], abs=0.12)


def test_fit_is_deterministic():
    h1, h2 = hazards(n=500, U=6, seed=2)
    rng = np.random.default_rng(1)
    u, causa = simular(h1, h2, rng)
    a = R.ajustar(h1, h2, u, causa, "V3", banda=np.zeros((500, 6), dtype=int))
    b = R.ajustar(h1, h2, u, causa, "V3", banda=np.zeros((500, 6), dtype=int))
    assert np.array_equal(a["a"], b["a"]) and np.array_equal(a["b"], b["b"])


def test_single_band_variants_ignore_the_band_matrix():
    h1, h2 = hazards(n=300, U=6, seed=9)
    u, causa = simular(h1, h2, np.random.default_rng(2))
    banda = np.tile(np.array([0, 0, 1, 1, 2, 2]), (300, 1))
    a = R.ajustar(h1, h2, u, causa, "V1", banda=banda)
    b = R.ajustar(h1, h2, u, causa, "V1", banda=np.zeros_like(banda))
    assert np.array_equal(a["a"], b["a"])


def simular(h1, h2, rng):
    """Discrete-time follow-up: each episode leaves at the first slot it draws an event; those never leaving are censored at U."""
    n, U = h1.shape
    r = rng.uniform(size=(n, U))
    sale1 = r < h1
    sale2 = (r >= h1) & (r < h1 + h2)
    sale = sale1 | sale2
    primero = np.where(sale.any(axis=1), sale.argmax(axis=1) + 1, U)
    idx = np.arange(n)
    causa = np.where(sale.any(axis=1), np.where(sale1[idx, primero - 1], 1, 2), 0)
    return primero, causa


# ---------------------------------------------------------------------------------------------
# cross-fitting halves, per-episode scores, paired bootstrap, selection
# ---------------------------------------------------------------------------------------------
def test_halves_split_whole_programs_and_balance_the_episodes():
    prog = np.array(["a"] * 50 + ["b"] * 30 + ["c"] * 30 + ["d"] * 20 + ["e"] * 10)
    mitad = R.mitades_por_programa(prog)
    assert set(mitad) == {0, 1}
    for p in set(prog):
        assert len(set(mitad[prog == p])) == 1                                 # a program never straddles the halves
    assert abs((mitad == 0).sum() - (mitad == 1).sum()) <= 20
    assert np.array_equal(mitad, R.mitades_por_programa(prog))                 # deterministic


def test_per_episode_ibs_matches_the_benchmark_ibs_for_graduation():
    rng = np.random.default_rng(4)
    n, k = 200, 2
    t = rng.integers(k + 1, 15, n)
    c = rng.choice([0, 1, 2], n)
    seg = np.maximum(t, rng.integers(10, 16, n))
    F = np.sort(rng.uniform(0, 1, (n, 18)), axis=1)
    grid = np.arange(k + 1, 13)
    e = R.error_por_episodio(t, c, seg, F[:, :len(grid)], grid, causa_objetivo=1)
    ok = ~np.isnan(e)
    assert ok.sum() == (seg >= 12).sum()
    assert e[ok].mean() == pytest.approx(M3.ibs(t, c, seg, F[:, :len(grid)], grid))


def test_paired_interval_of_identical_scores_is_exactly_zero_and_of_a_better_one_excludes_zero():
    rng = np.random.default_rng(0)
    e0 = rng.uniform(0.05, 0.2, 500)
    punto, lo, hi = R.ic_delta(e0, e0.copy(), n_boot=200, seed=7)
    assert punto == 0 == lo == hi
    punto, lo, hi = R.ic_delta(e0 - 0.01, e0, n_boot=200, seed=7)
    assert punto == pytest.approx(-0.01) and hi < 0


def test_ineligible_episodes_are_left_out_of_the_paired_interval():
    e0 = np.array([0.1, 0.2, np.nan, 0.3])
    e1 = np.array([0.0, 0.2, np.nan, 0.3])
    punto, _, _ = R.ic_delta(e1, e0, n_boot=50, seed=1)
    assert punto == pytest.approx(-0.1 / 3)


def test_selection_needs_a_significant_win_and_ties_go_to_the_simpler_variant():
    def delta_de(tabla):
        return lambda a, b: tabla[(a, b)]
    ganador = (-0.002, -0.003, -0.001)
    empate = (-0.0005, -0.002, 0.001)
    # nobody significant -> keep V0
    assert R.elegir(delta_de({("V1", "V0"): empate, ("V3", "V0"): empate, ("V2", "V0"): empate})) == "V0"
    # V1 wins; V3 and V2 beat V0 but do not beat V1 significantly -> V1 (simpler)
    t = {("V1", "V0"): ganador, ("V3", "V0"): ganador, ("V2", "V0"): ganador, ("V3", "V1"): empate, ("V2", "V1"): empate}
    assert R.elegir(delta_de(t)) == "V1"
    # V3 beats V1 significantly; V2 does not beat V3 -> V3
    t = {("V1", "V0"): ganador, ("V3", "V0"): ganador, ("V2", "V0"): ganador, ("V3", "V1"): ganador, ("V2", "V3"): empate}
    assert R.elegir(delta_de(t)) == "V3"
    # a significant LOSS never wins
    perdida = (0.004, 0.002, 0.006)
    assert R.elegir(delta_de({("V1", "V0"): perdida, ("V3", "V0"): perdida, ("V2", "V0"): perdida})) == "V0"


def test_adoptable_only_when_no_confirmation_split_loses_significantly():
    assert R.adoptable({"test": (0.0, -0.001, 0.001), "posterior": (-0.002, -0.004, -0.0005)})
    assert not R.adoptable({"test": (0.003, 0.001, 0.005), "posterior": (-0.002, -0.004, -0.0005)})
    assert not R.adoptable({"test": (0.0, -0.001, 0.001), "posterior": (0.002, 0.0004, 0.004)})


# ---------------------------------------------------------------------------------------------
# observed incidence with follow-up
# ---------------------------------------------------------------------------------------------
def test_observed_incidence_is_withheld_where_nobody_is_followed():
    t = np.array([1, 1, 2, 3, 3, 3])
    c = np.array([1, 2, 1, 0, 2, 0])
    obs = R.incidencia_observada(t, c, grid=np.array([1, 2, 3, 4, 5]), min_en_riesgo=2)
    assert obs["F1"][:3] == pytest.approx([1 / 6, 1 / 3, 1 / 3])
    assert obs["F2"][:3] == pytest.approx([1 / 6, 1 / 6, 1 / 3])
    assert np.isnan(obs["F1"][3:]).all() and np.isnan(obs["F2"][3:]).all()                  # at risk at 4 and 5: nobody
    assert obs["en_riesgo"].tolist() == [6, 4, 3, 0, 0]


# ---------------------------------------------------------------------------------------------
# end to end on synthetic data (no database)
# ---------------------------------------------------------------------------------------------
def _partes_sinteticas(k=2, sesgo=0.6, seed=21):
    import pandas as pd

    U = 20 - k
    rng = np.random.default_rng(seed)
    partes, cifs = {}, {}
    for split, n, seg_max in (("train", 1200, 20), ("valid", 2500, 16), ("test", 1500, 12), ("posterior", 1500, 8)):
        base1 = rng.uniform(0.02, 0.12, (n, U))
        base2 = rng.uniform(0.02, 0.08, (n, U))
        verdad = R.aplicar_riesgos(base1, base2, {"variante": "V1", "a": np.array([[sesgo], [-sesgo / 2]]), "b": np.ones(2)})
        u, causa = simular(*verdad, rng)
        u_cens = np.minimum(u, seg_max - k)
        causa = np.where(u > seg_max - k, 0, causa)
        partes[split] = pd.DataFrame({
            "tiempo": u_cens + k, "causa": causa, "seguimiento_max": seg_max, "duracion_nominal": 8.0,
            "cod_programa": rng.choice(list("ABCDEF"), n), "cohorte_anio": {"train": 2016, "valid": 2018, "test": 2019, "posterior": 2022}[split]})
        cifs[split] = cif_desde_riesgos(base1, base2)
    return partes, cifs


def test_analysis_recovers_a_planted_bias_and_confirms_it_out_of_sample():
    partes, cifs = _partes_sinteticas()
    r = R.analizar_k(2, partes, cifs, n_boot=40, n_boot_post=40, device=None, log=lambda m: None)
    assert r["seleccion"]["elegida"] in ("V1", "V3", "V2")
    assert set(r["seleccion"]["comparaciones_pareadas_ibs_egreso"]) == {"V1_vs_V0", "V3_vs_V0", "V2_vs_V0", "V3_vs_V1", "V2_vs_V1", "V2_vs_V3"}
    p1 = r["parametros"]["V1"]["a"]
    assert p1[0][0] == pytest.approx(0.6, abs=0.15) and p1[1][0] == pytest.approx(-0.3, abs=0.15)
    d = r["confirmacion"]["test"]["egreso_delta_vs_V0"]["V1"]["ibs"]
    assert d["punto"] < 0 and d["hi"] < 0                                          # the planted bias is corrected on a fresh split
    assert r["adoptable"]["V1"] is True
    s = r["confirmacion"]["test"]["salida"]["ibs_delta_vs_V0"]["V1"]
    assert s["punto"] < 0
    assert set(r["d128"]) >= {"2018-19", "2019 (test, fuera de muestra)"}
    for fila in r["d128"]["2018-19"]["cortes"]:
        assert set(fila["pred_egreso"]) == {"V0", "V1", "V2", "V3"}


def test_without_bias_the_identity_is_kept():
    partes, cifs = _partes_sinteticas(sesgo=0.0, seed=33)
    r = R.analizar_k(2, partes, cifs, n_boot=40, n_boot_post=40, device=None, log=lambda m: None)
    assert r["seleccion"]["elegida"] == "V0" and r["adoptable_elegida"] is False
