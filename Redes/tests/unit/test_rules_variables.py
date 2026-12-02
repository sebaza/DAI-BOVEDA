"""Transition period of the 2024 undergraduate regulation (Decreto 64/2024)."""

from pipelines.snapshots import rules_variables as RV


def test_transition_periods():
    assert RV.TRANSICION_REGLAMENTO == ("202420", "202510")
    assert RV.en_transicion("202420") and RV.en_transicion("202510")
    assert not RV.en_transicion("202410") and not RV.en_transicion("202520") and not RV.en_transicion(None)


def test_new_regulation_start_is_unchanged():
    assert RV.REGLAMENTO_NUEVO_DESDE == "202520"
