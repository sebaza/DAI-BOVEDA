"""D114 selection of T5 with the rule-proximity group (D126): pure decision logic, no database."""
from evaluation import seleccion_t5_d126 as SEL


def d(lo, hi):
    return {"punto": (lo + hi) / 2, "lo": lo, "hi": hi}


def test_complexity_orders_family_then_group():
    assert SEL.complejidad("lr_umb") < SEL.complejidad("cb_adm") < SEL.complejidad("gru_adm")
    assert SEL.complejidad("lr_adm") < SEL.complejidad("lr_agg") < SEL.complejidad("lr_umb")


def test_incumbent_stays_unless_a_candidate_has_an_interval_above_zero():
    ap = {"lr_agg": 0.22, "lr_umb": 0.26, "cb_umb": 0.25}
    assert SEL.decidir(ap, lambda a, b: d(-0.01, 0.08))["elegido"] == "lr_agg"


def test_best_winner_moves_to_a_simpler_winner_when_the_difference_is_not_significant():
    ap = {"lr_agg": 0.22, "lr_umb": 0.30, "cb_umb": 0.31, "gru_umb": 0.32}
    sig = {("lr_umb", "lr_agg"), ("cb_umb", "lr_agg"), ("gru_umb", "lr_agg")}

    def delta(a, b):
        return d(0.01, 0.1) if (a, b) in sig else d(-0.02, 0.03)
    r = SEL.decidir(ap, delta)
    assert r["mejor_valid"] == "gru_umb" and r["elegido"] == "lr_umb"


def test_best_winner_stays_when_it_beats_the_simpler_one_with_an_interval_above_zero():
    ap = {"lr_agg": 0.2, "lr_umb": 0.3, "cb_umb": 0.4}
    delta = lambda a, b: d(0.02, 0.2)           # noqa: E731
    assert SEL.decidir(ap, delta)["elegido"] == "cb_umb"


def test_t5_keeps_validation_winner_even_when_test_is_reversed(monkeypatch):
    import pandas as pd
    import numpy as np
    from evaluation import seleccion_t5_d126 as sel
    d = pd.DataFrame({"episodio_id": np.arange(100), "persona_key": np.arange(100), "y5": [0, 1] * 50})
    def load(k, split, ids, names):
        y = d.y5.to_numpy()
        return {"lr_agg": 1-y if split == "valid" else y, "lr_umb": y if split == "valid" else 1-y, "gru_adm": np.zeros(100)}
    monkeypatch.setattr(sel, "_cargar", load)
    assert sel.evaluar({"valid": d, "test": d}, 2, 20)["conservado"] == "lr_umb"
