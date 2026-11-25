"""Hyper-parameter / class-weight tuning runner (no DB, no real models): fixed grids, gates and D114 wiring."""
import itertools

import numpy as np
import pytest

from evaluation import ajuste_hiperparametros as AJ


# ---------------------------------------------------------------------------------------------------- grids
def test_catboost_grid_is_exactly_the_fixed_grid():
    g = AJ.rejilla_catboost()
    esperado = {(d, lr, l2) for d, lr, l2 in itertools.product((4, 6, 8), (0.03, 0.05, 0.08), (3.0, 5.0, 10.0))}
    assert len(g) == 27
    assert {(c["depth"], c["learning_rate"], c["l2_leaf_reg"]) for c in g} == esperado
    assert all(set(c) == {"depth", "learning_rate", "l2_leaf_reg"} for c in g)


def test_gru_grid_is_exactly_the_fixed_grid():
    g = AJ.rejilla_gru()
    assert len(g) == 9
    assert {(c["hidden"], c["dropout"]) for c in g} == set(itertools.product((32, 48, 64), (0.1, 0.2, 0.3)))


def test_logistic_grids_are_the_existing_c_grids_of_each_model_code():
    from models import logistica, t3_discreto

    assert [c["C"] for c in AJ.rejilla_lr("t1")] == list(logistica.GRID_C)
    assert [c["C"] for c in AJ.rejilla_lr("t3")] == list(t3_discreto.GRID_C)


@pytest.mark.parametrize("tarea,familia", [("t1", "cb"), ("t2", "cb"), ("t3", "gru"), ("t5", "gru"), ("t5", "cb")])
def test_the_kept_configuration_is_one_grid_point(tarea, familia):
    kept = AJ.config_conservada(familia, tarea)
    assert kept in AJ.rejilla_de(familia, tarea)


def test_kept_configurations_are_read_from_the_model_code_not_retyped():
    from evaluation import run_t2
    from models import catboost_modelo, gru, t3_redes

    assert AJ.config_conservada("cb", "t1") == {"depth": catboost_modelo.PARAMS["depth"], "learning_rate": catboost_modelo.PARAMS["learning_rate"],
                                                "l2_leaf_reg": catboost_modelo.PARAMS["l2_leaf_reg"]}
    assert AJ.config_conservada("cb", "t2")["learning_rate"] == run_t2.CB_PARAMS["learning_rate"] == 0.08
    assert AJ.config_conservada("gru", "t5") == {"hidden": gru.HIDDEN, "dropout": 0.2}
    assert AJ.config_conservada("gru", "t3") == {"hidden": t3_redes.GRU_HIDDEN, "dropout": 0.2}


def test_every_kept_model_key_is_declared_with_family_and_default_k():
    assert set(AJ.MODELOS) == {("t1", "cb_acad"), ("t1", "cb_ben_pit"), ("t1", "lr_acad"), ("t2", "cb_c_nuevas_ramos_basicos"),
                               ("t2", "cb_c_nuevas_ramos_basicos_tipo_ramo"), ("t3", "dt_lr_adm"), ("t3", "nn_gru"), ("t5", "gru_adm"), ("t5", "gru_agg"),
                               *[("t5", f"{f}_{g}") for f in ("lr", "cb", "gru") for g in ("adm", "agg", "umb")]}
    assert AJ.MODELOS[("t2", "cb_c_nuevas_ramos_basicos")]["familia"] == "cb"
    assert AJ.MODELOS[("t2", "cb_c_nuevas_ramos_basicos_tipo_ramo")] == {"k": (0,), "familia": "cb", "pesos": True}
    assert AJ.MODELOS[("t3", "nn_gru")]["pesos"] is False            # competing-risk likelihood: no single positive class
    assert AJ.MODELOS[("t5", "gru_adm")]["pesos"] is True and AJ.MODELOS[("t1", "lr_acad")]["pesos"] is False
    from models import t45_data as TD45     # D126: every T5 family is tunable at both cuts

    for (t, m), v in AJ.MODELOS.items():
        if t == "t5":
            assert set(v["k"]) == {2, 4} and AJ.GRUPO_T5[m] in TD45.GRUPOS


def test_complexity_orders_simpler_configurations_first():
    a, b = {"depth": 4, "learning_rate": 0.05, "l2_leaf_reg": 5.0}, {"depth": 8, "learning_rate": 0.05, "l2_leaf_reg": 5.0}
    assert AJ.complejidad(a) < AJ.complejidad(b)
    assert AJ.complejidad({"hidden": 32, "dropout": 0.2}) < AJ.complejidad({"hidden": 64, "dropout": 0.2})
    assert AJ.complejidad({"C": 0.01}) < AJ.complejidad({"C": 1.0})


# ---------------------------------------------------------------------------------------------------- class weights
def test_class_weight_gate_rejects_when_ece_worsens_and_accepts_when_not():
    assert AJ.compuerta_pesos(ece_pesado=0.031, ece_conservado=0.030) is False
    assert AJ.compuerta_pesos(ece_pesado=0.030, ece_conservado=0.030) is True
    assert AJ.compuerta_pesos(ece_pesado=0.012, ece_conservado=0.030) is True
    assert AJ.compuerta_pesos(ece_pesado=float("nan"), ece_conservado=0.030) is False


def test_positive_class_weight_is_negatives_over_positives_of_train():
    y = np.array([0] * 90 + [1] * 10)
    assert AJ.peso_positivo(y) == pytest.approx(9.0)
    with pytest.raises(ValueError):
        AJ.peso_positivo(np.zeros(5))


def test_platt_removes_the_log_odds_shift_that_balanced_weights_induce():
    rng = np.random.default_rng(0)
    p_true = rng.beta(1, 9, 20000)
    y = (rng.random(20000) < p_true).astype(int)
    odds = p_true / (1 - p_true) * 9.0                             # what balanced weights do to the odds (neg / pos = 9)
    p_w = odds / (1 + odds)
    assert p_w.mean() > 2 * y.mean()
    cal = AJ.CalibradorPlatt().fit(p_w, y)
    assert abs(cal.transform(p_w).mean() - y.mean()) < 0.01
    assert np.all(np.diff(cal.transform(np.linspace(0.01, 0.99, 50))) >= 0)       # monotone: never changes the ranking


class _Espia:
    """Calibrator spy: records every row it is fitted with."""
    visto = []

    def fit(self, p, y):
        _Espia.visto.append((np.asarray(p).copy(), np.asarray(y).copy()))
        self.base = AJ.CalibradorPlatt().fit(p, y)
        return self

    def transform(self, p):
        return self.base.transform(p)


def test_calibration_is_fitted_on_train_rows_only():
    rng = np.random.default_rng(1)
    p_tr, y_tr = rng.random(500), rng.integers(0, 2, 500)
    evals = {"valid": rng.random(300) + 7.0, "test": rng.random(200) + 9.0}      # values that cannot be confused with train
    _Espia.visto = []
    salida = AJ.calibrar_en_train(p_tr, y_tr, evals, calibrador=_Espia)
    assert len(_Espia.visto) == 1
    p_visto, y_visto = _Espia.visto[0]
    assert np.array_equal(p_visto, p_tr) and np.array_equal(y_visto, y_tr)
    assert not (np.isin(p_visto, evals["valid"]).any() or np.isin(p_visto, evals["test"]).any())
    assert set(salida) == {"valid", "test"} and salida["valid"].shape == (300,)


def test_calibrator_parameters_do_not_depend_on_valid_or_test():
    rng = np.random.default_rng(2)
    p_tr, y_tr = rng.random(800), rng.integers(0, 2, 800)
    a = AJ.CalibradorPlatt().fit(p_tr, y_tr)
    probe = rng.random(50)
    # whatever happens to other splits afterwards, the fitted mapping is the same function of its input
    assert np.array_equal(a.transform(probe), AJ.CalibradorPlatt().fit(p_tr, y_tr).transform(probe))
    assert not np.array_equal(a.transform(probe), AJ.CalibradorPlatt().fit(p_tr[:400], y_tr[:400]).transform(probe))


# ---------------------------------------------------------------------------------------------------- output guard
def test_output_names_can_only_be_new_tuning_files():
    for ok in ("ajuste_t1_k1_cb_acad", "smoke_ajuste_cb_t1"):
        assert AJ.validar_salida(ok) == ok
    for mal in ("resultados_t1", "t1_k1", "ablacion_variables_t3", "t3_k2_valid", "modelos", "../x", "ajuste/x"):
        with pytest.raises(ValueError):
            AJ.validar_salida(mal)


def test_cli_defaults_and_validation():
    a = AJ.parsear(["--tarea", "t5", "--modelo", "gru_agg"])
    assert (a.tarea, a.k, a.modelo, a.seeds, a.boot) == ("t5", 4, "gru_agg", 3, 1000)
    assert a.salida == "ajuste_t5_k4_gru_agg"
    b = AJ.parsear(["--tarea", "t2", "--muestra", "20", "--seeds", "1", "--boot", "20", "--salida", "smoke_ajuste_x"])
    assert (b.modelo, b.k, b.muestra, b.salida) == ("cb_c_nuevas_ramos_basicos_tipo_ramo", 0, 20, "smoke_ajuste_x")
    assert AJ.parsear(["--tarea", "t2", "--modelo", "cb_c_nuevas_ramos_basicos"]).modelo == "cb_c_nuevas_ramos_basicos"
    with pytest.raises(SystemExit):
        AJ.parsear(["--tarea", "t1", "--modelo", "gru_adm"])
    with pytest.raises(SystemExit):
        AJ.parsear(["--tarea", "t1", "--modelo", "cb_acad", "--k", "4"])


# ---------------------------------------------------------------------------------------------------- orchestration with a fake problem
def _problema(mejora=0.0, ece_pesado_mejor=True, n=3000, sesgo_pesos=False, semilla=0):
    """Binary problem whose predictions are a deterministic function of the configuration. The kept point has score quality 1.0;
    the configuration depth=8 gets ``1 + mejora``; every other one is the kept score plus a tiny perturbation (a tie)."""
    rng = np.random.default_rng(semilla)
    y = {s: (rng.random(n) < 0.2).astype(int) for s in ("valid", "test")}
    y_tr = (rng.random(n) < 0.2).astype(int)
    ruido = {s: rng.normal(size=n) for s in ("valid", "test", "train")}
    yy = {**y, "train": y_tr}

    def pred(split, calidad, eps=0.0):
        z = calidad * 1.5 * (yy[split] - 0.2) + ruido[split] + eps
        return 1 / (1 + np.exp(-(z - 1.6)))

    llamadas = []

    def ajustar(cfg, ponderado=False, con_train=False):
        llamadas.append((dict(cfg), ponderado, con_train))
        kept = AJ.config_conservada("cb", "t1")
        if ponderado:
            q = 1.0
            out = {s: np.clip(pred(s, q) * (3.0 if sesgo_pesos else 1.0), 1e-4, 1 - 1e-4) for s in ("valid", "test")}
            if con_train:
                out["train"] = np.clip(pred("train", q) * (3.0 if sesgo_pesos else 1.0), 1e-4, 1 - 1e-4)
            return out
        calidad = 1.0 + (mejora if cfg["depth"] == 8 and cfg["learning_rate"] == 0.08 and cfg["l2_leaf_reg"] == 10.0 else 0.0)
        eps = 0.0 if cfg == kept else 1e-3 * (cfg["depth"] + 10 * cfg["learning_rate"])
        return {s: pred(s, calidad, eps) for s in ("valid", "test")}

    ev = AJ.EvalBinario(y, {s: np.arange(n) for s in y}, {})
    p = AJ.Problema(tarea="t1", k=1, modelo="cb_acad", familia="cb", rejilla=AJ.rejilla_catboost(),
                    conservada=AJ.config_conservada("cb", "t1"), evaluador=ev, ajustar=ajustar, splits=("valid", "test"),
                    y_train=y_tr, guardada={s: ajustar(AJ.config_conservada("cb", "t1"))[s] + 2e-7 for s in ("valid", "test")},
                    ids={s: np.arange(n) for s in y}, soporta_pesos=True, reproduccion_comparable=True, meta={})
    llamadas.clear()
    p._llamadas = llamadas
    return p


def test_a_tie_keeps_the_kept_model_and_every_configuration_is_recorded(tmp_path):
    p = _problema(mejora=0.0)
    r = AJ.ejecutar(p, n_boot=60, log=lambda m: None)
    assert r["decision"]["decision"] == "se_conserva" and r["decision"]["modelo"] == AJ.id_config(p.conservada)
    ids = [c["id"] for c in r["configuraciones"] if not c["ponderada"]]
    assert len(ids) == 27 and len(set(ids)) == 27
    assert all({"valid", "test"} <= set(c) and "ap" in c["valid"] and "ece" in c["test"] for c in r["configuraciones"])
    assert sum(c["conservada"] for c in r["configuraciones"]) == 1


def test_a_clearly_better_configuration_replaces_the_kept_one_only_if_the_paired_interval_excludes_zero():
    p = _problema(mejora=2.0)
    r = AJ.ejecutar(p, n_boot=100, log=lambda m: None)
    d = r["decision"]
    assert d["decision"] == "reemplaza"
    assert d["modelo"] == AJ.id_config({"depth": 8, "learning_rate": 0.08, "l2_leaf_reg": 10.0})
    assert d["valid"]["ap"]["lo"] > 0
    assert d["parametros_ganadora"] == {"depth": 8, "learning_rate": 0.08, "l2_leaf_reg": 10.0}
    assert {"test"} <= set(d["confirmacion"])


def test_a_replacement_reports_whether_the_test_split_confirms_contradicts_or_does_not_contradict_it():
    assert AJ.veredicto_prueba({"lo": 0.001, "hi": 0.02}) == "confirma"
    assert AJ.veredicto_prueba({"lo": -0.02, "hi": -0.001}) == "contradice"
    assert AJ.veredicto_prueba({"lo": -0.01, "hi": 0.02}) == "no contradice (IC incluye el cero)"
    p = _problema(mejora=2.0)
    d = AJ.ejecutar(p, n_boot=60, log=lambda m: None)["decision"]
    assert d["decision"] == "reemplaza" and d["prueba_test"] == AJ.veredicto_prueba(d["confirmacion"]["test"]["ap"])
    assert AJ.ejecutar(_problema(mejora=0.0), n_boot=60, log=lambda m: None)["decision"]["prueba_test"] is None


def test_the_kept_configuration_reproduces_the_saved_predictions_and_the_difference_is_reported():
    p = _problema()
    r = AJ.ejecutar(p, n_boot=20, log=lambda m: None)
    assert r["reproduccion"]["valid_max_abs"] == pytest.approx(2e-7, abs=1e-9)
    assert r["reproduccion"]["comparable"] is True


def test_weights_variant_is_calibrated_on_train_and_rejected_when_validation_ece_is_worse(monkeypatch):
    p = _problema(sesgo_pesos=True)                                   # uncalibrated weighted probabilities are inflated x3
    visto = []
    original = AJ.CalibradorPlatt

    class Espia(original):
        def fit(self, p_, y_):
            visto.append((len(p_), len(y_)))
            return super().fit(p_, y_)

    monkeypatch.setattr(AJ, "CalibradorPlatt", Espia)
    r = AJ.ejecutar(p, n_boot=20, log=lambda m: None)
    assert visto == [(len(p.y_train), len(p.y_train))]                 # fitted once, on exactly the train rows
    w = r["pesos"]
    assert w["aplica"] is True and w["calibracion"] == "platt"
    assert w["ece_valid_sin_calibrar"] > r["conservada"]["valid"]["ece"]
    assert w["aceptada"] == (w["ece_valid_calibrada"] <= w["ece_valid_conservada"])
    # the weighted-calibrated configuration is listed with its numbers whatever the gate says
    pond = [c for c in r["configuraciones"] if c["ponderada"]]
    assert len(pond) == 1 and "ap" in pond[0]["valid"]


def test_a_rejected_weights_variant_can_never_be_the_winner():
    p = _problema(sesgo_pesos=True)
    r = AJ.ejecutar(p, n_boot=20, log=lambda m: None)
    if not r["pesos"]["aceptada"]:
        assert not r["decision"]["modelo"].endswith("pesos=balanced")


def test_models_without_weights_skip_the_variant_but_say_so():
    p = _problema()
    p.soporta_pesos = False
    r = AJ.ejecutar(p, n_boot=20, log=lambda m: None)
    assert r["pesos"] == {"aplica": False, "motivo": "no_aplica_a_esta_familia"}
    assert not any(c["ponderada"] for c in r["configuraciones"])


def test_weights_stage_asks_for_train_predictions_only_there():
    p = _problema()
    AJ.ejecutar(p, n_boot=20, log=lambda m: None)
    con_train = [(c, w) for c, w, t in p._llamadas if t]
    assert con_train == [(AJ.config_conservada("cb", "t1"), True)]


# ---------------------------------------------------------------------------------------------------- D114 wiring per task
def test_binary_and_t2_rules_need_an_interval_above_zero():
    ev = AJ.EvalBinario({"valid": np.array([0, 1])}, {"valid": np.arange(2)}, {})
    assert ev.gana({"ap": {"punto": 0.02, "lo": 0.001, "hi": 0.04}}) is True
    assert ev.gana({"ap": {"punto": 0.02, "lo": -0.001, "hi": 0.04}}) is False
    assert ev.gana({"ap": {"punto": 0.02, "lo": 0.0, "hi": 0.04}}) is False        # a tie keeps the kept model


def test_t3_rule_needs_c_index_gain_and_an_ibs_that_is_not_worse():
    ev = AJ.EvalT3.__new__(AJ.EvalT3)
    mejor_c = {"punto": 0.01, "lo": 0.002, "hi": 0.02}
    assert ev.gana({"c_12": mejor_c, "ibs": {"punto": -0.001, "lo": -0.003, "hi": 0.001}}) is True
    assert ev.gana({"c_12": mejor_c, "ibs": {"punto": 0.004, "lo": 0.001, "hi": 0.007}}) is False     # IBS clearly worse
    assert ev.gana({"c_12": {"punto": 0.01, "lo": -0.002, "hi": 0.02}, "ibs": {"punto": 0.0, "lo": -0.001, "hi": 0.001}}) is False


# ---------------------------------------------------------------------------------------------------- network knobs keep the kept behaviour
def _conj_gru(n=200, seed=0):
    from models import gru as G

    rng = np.random.default_rng(seed)
    seq = rng.normal(size=(n, 2, 3)).astype("float32")
    num = rng.normal(size=(n, 4)).astype("float32")
    cats = rng.integers(0, 3, size=(n, 1)).astype("int64")
    y = (rng.random(n) < 0.3).astype("int8")
    return G.Conjunto(seq, num, cats, y)


def test_gru_default_arguments_are_the_kept_model_and_explicit_defaults_give_the_same_weights():
    import torch

    from models import gru as G

    tr, va = _conj_gru(300, 0), _conj_gru(100, 1)
    dev = torch.device("cpu")
    a = G.entrenar(tr, va, [3], seed=0, device=dev)
    b = G.entrenar(tr, va, [3], seed=0, device=dev, hidden=G.HIDDEN, dropout=0.2, pos_weight=None)
    assert a["n_parametros"] == b["n_parametros"]
    for k, v in a["model"].state_dict().items():
        assert torch.equal(v, b["model"].state_dict()[k])
    c = G.entrenar(tr, va, [3], seed=0, device=dev, hidden=32, dropout=0.1)
    assert c["n_parametros"] < a["n_parametros"]
    d = G.entrenar(tr, va, [3], seed=0, device=dev, pos_weight=5.0)
    assert d["n_parametros"] == a["n_parametros"]


def test_t3_network_knobs_default_to_the_kept_model():
    import inspect

    from models import t3_redes as NR

    sig = inspect.signature(NR.entrenar)
    assert sig.parameters["gru_hidden"].default is None and sig.parameters["dropout"].default is None


# ---------------------------------------------------------------------------------------------------- T2 amendment and confirmation rule
def test_t2_clean_mask_needs_both_p58_counts_to_be_zero_and_nan_counts_as_zero():
    import pandas as pd

    d = pd.DataFrame({"fam_n_p58_prev": [0, 1, np.nan, 0, 2], "tipo_n_p58_prev": [0, 0, 0, np.nan, 0]})
    assert AJ.mascara_limpia_t2(d).tolist() == [True, False, True, True, False]
    solo = d[["fam_n_p58_prev"]]                                   # the older base has no course-type columns
    assert AJ.mascara_limpia_t2(solo).tolist() == [True, False, True, True, False]
    assert AJ.mascara_limpia_t2(pd.DataFrame({"x": [1, 2]})) is None


class _EvalSel(AJ.EvalBinario):
    """Binary evaluator that, like T2, selects on a clean validation subset; records the masks it is asked to compare on."""
    def __init__(self, *a, mascara, **k):
        super().__init__(*a, **k)
        self.mascara, self.vistas = mascara, []

    def mascara_seleccion(self, split):
        return self.mascara if split == "valid" else None

    def comparar(self, split, p_cand, p_kept, n_boot, mascara=None):
        self.vistas.append((split, None if mascara is None else int(mascara.sum())))
        return super().comparar(split, p_cand, p_kept, n_boot, mascara)

    def puntuales_seleccion(self, split, p):
        return self.puntuales(split, p) if split != "valid" else AJ.EvalBinario.puntuales(self, "valid", p) | {
            "ap": float(__import__("evaluation.metrics", fromlist=["x"]).metricas(self.y["valid"][self.mascara], np.asarray(p)[self.mascara])["ap"])}


def test_t2_selection_and_decision_use_the_clean_validation_subset_and_the_json_says_so():
    p = _problema(mejora=2.0)
    n = len(p.evaluador.y["valid"])
    mask = np.arange(n) >= 1000
    p.evaluador = _EvalSel(p.evaluador.y, p.evaluador.grupos, {}, mascara=mask)
    r = AJ.ejecutar(p, n_boot=40, log=lambda m: None)
    assert ("valid", int(mask.sum())) in p.evaluador.vistas                      # the decision bootstrap ran on the clean subset
    d = r["decision"]
    assert d["regla_decisora"] == "d114_valid_sin_p58" and d["seleccion_n_filas"] == int(mask.sum())
    assert "valid_completa" in d["confirmacion"]                                  # full validation reported as confirmation
    assert d["decision"] == "reemplaza"


def test_other_tasks_decide_on_the_full_validation_split_and_say_so():
    r = AJ.ejecutar(_problema(mejora=2.0), n_boot=40, log=lambda m: None)
    assert r["decision"]["regla_decisora"] == "d114_valid" and r["decision"]["seleccion_n_filas"] is None
    assert "valid_completa" not in r["decision"]["confirmacion"]


def test_confirmation_rule_rejects_a_valid_win_when_test_or_posterior_lose_significantly():
    perdida = {"ap": {"punto": -0.02, "lo": -0.03, "hi": -0.005}}
    neutra = {"ap": {"punto": 0.001, "lo": -0.01, "hi": 0.01}}
    ganancia = {"ap": {"punto": 0.02, "lo": 0.005, "hi": 0.03}}
    ev = AJ.EvalBinario({}, {}, {})
    assert AJ.splits_que_rechazan({"test": perdida, "posterior": ganancia}, ev) == ["test"]
    assert AJ.splits_que_rechazan({"test": ganancia, "posterior": perdida}, ev) == ["posterior"]
    assert AJ.splits_que_rechazan({"test": neutra, "posterior": ganancia, "valid_sin_p58": perdida}, ev) == []   # only test / posterior count
    # T3: the headline is the C-index at 12 (posterior only has horizons 8 and 10: its longest, 10)
    t3 = AJ.EvalT3.__new__(AJ.EvalT3)
    mal = {"c_12": {"lo": -0.02, "hi": -0.004}, "ibs": {"lo": 0, "hi": 0}}
    assert AJ.splits_que_rechazan({"test": mal}, t3) == ["test"]
    assert AJ.splits_que_rechazan({"posterior": {"c_10": {"lo": -0.02, "hi": -0.004}}}, t3) == ["posterior"]
    assert AJ.splits_que_rechazan({"posterior": {"c_10": {"lo": -0.01, "hi": 0.004}}}, t3) == []


def test_a_valid_win_contradicted_by_test_is_rejected_by_the_runner():
    p = _problema(mejora=2.0)
    original = p.ajustar

    def ajustar(cfg, ponderado=False, con_train=False):
        out = original(cfg, ponderado, con_train)
        if not ponderado and cfg == {"depth": 8, "learning_rate": 0.08, "l2_leaf_reg": 10.0}:
            out = {**out, "test": 1.0 - out["test"]}                              # the winner ranks the test split backwards
        return out
    p.ajustar = ajustar
    d = AJ.ejecutar(p, n_boot=60, log=lambda m: None)["decision"]
    assert d["candidato_gana_en_valid"] is True and d["rechazada_por_confirmacion"] == ["test"]
    assert d["decision"] == "se_conserva" and d["regla_decisora"] == "confirmacion_rechaza"
    assert d["parametros_ganadora"] == AJ.config_conservada("cb", "t1")


def test_a_valid_win_not_contradicted_is_accepted_and_a_tie_says_the_gate_did_not_pass():
    d = AJ.ejecutar(_problema(mejora=2.0), n_boot=60, log=lambda m: None)["decision"]
    assert d["decision"] == "reemplaza" and d["rechazada_por_confirmacion"] == [] and d["regla_decisora"] == "d114_valid"
    d = AJ.ejecutar(_problema(mejora=0.0), n_boot=60, log=lambda m: None)["decision"]
    assert d["decision"] == "se_conserva" and d["regla_decisora"] == "d114_no_gana" and d["candidato_gana_en_valid"] is False
