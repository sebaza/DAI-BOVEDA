"""Quantum Core, task 1: exposure and competing-risk transition rates. Small synthetic frames only (no database)."""
import pytest

np = pytest.importorskip("numpy")
pd = pytest.importorskip("pandas")

from evaluation import quantum_tasas as QT               # noqa: E402
from evaluation.quantum_tasas import EVENTOS, periodo_de_slot, exposicion, tasas   # noqa: E402


def _ep(i, tiempo, causa, adm="202110", prog="P1", fac="F1", cambio=False, elim=False):
    return {"episodio_id": i, "cod_programa": prog, "facultad": fac, "periodo_admision": adm, "tiempo": tiempo,
            "causa": causa, "cambio_programa": cambio, "eliminado": elim}


def _t3(*filas):
    return pd.DataFrame(list(filas))


def _expo(prog, fac, j, evento, n):
    """``n`` exposure rows of one (program, slot, event)."""
    return pd.DataFrame({"cod_programa": prog, "facultad": fac, "j": j, "periodo": "202210", "evento": evento}, index=range(n))


def test_constants():
    assert (QT.CORTE, QT.VENTANA, QT.CAUSA_HASTA, QT.M_CONTRACCION, QT.MIN_RIESGO) == ("202610", ("202120", "202610"), "202410", 30, 30)
    assert QT.EVENTOS == ("egreso", "cambio_programa", "eliminacion", "dejo_ucn", "sigue")


def test_slot_period_advances_regular_semesters():
    assert periodo_de_slot("202110", 1) == "202110" and periodo_de_slot("202110", 2) == "202120" and periodo_de_slot("202110", 3) == "202210"


def test_exposure_marks_event_only_at_its_slot():
    e = exposicion(_t3(_ep(1, 3, 2)), "201910", "202610").sort_values("j")
    assert e["j"].tolist() == [1, 2, 3]
    assert e["evento"].tolist() == ["sigue", "sigue", "dejo_ucn"]
    assert e["periodo"].tolist() == ["202110", "202120", "202210"]
    assert set(e.columns) >= {"cod_programa", "facultad", "j", "periodo", "evento"}


def test_exposure_censored_episode_has_no_event():
    e = exposicion(_t3(_ep(1, 4, 0)), "201910", "202610")
    assert len(e) == 4 and set(e["evento"]) == {"sigue"}


def test_exposure_egress_and_academic_elimination():
    e = exposicion(_t3(_ep(1, 2, 1), _ep(2, 2, 2, elim=True)), "201910", "202610")
    last = e[e["j"] == 2].set_index("cod_programa")["evento"]
    assert sorted(last.tolist()) == ["egreso", "eliminacion"]


def test_exposure_respects_calendar_window():
    e = exposicion(_t3(_ep(1, 12, 0, adm="201910")), "202120", "202610")
    assert e["periodo"].min() >= "202120" and e["periodo"].max() <= "202610"
    assert e["j"].tolist() == sorted(e["j"].tolist()) and e["j"].min() == 6 and e["j"].max() == 12


def test_exposure_transfer_takes_precedence_over_elimination():
    e = exposicion(_t3(_ep(1, 2, 2, cambio=True, elim=True)), "201910", "202610")
    assert e.loc[e["j"] == 2, "evento"].iloc[0] == "cambio_programa"


def test_exposure_event_outside_window_leaves_no_event_row():
    # event at slot 3 (202210) but the window ends at 202120: the event is not counted
    e = exposicion(_t3(_ep(1, 3, 2)), "201910", "202120")
    assert e["j"].tolist() == [1, 2] and set(e["evento"]) == {"sigue"}


def _exp_prog(prog="P1", fac="F1", riesgo=(100, 80, 40), exit_pct=0.1):
    partes = []
    for j, n in enumerate(riesgo, start=1):
        x = int(round(n * exit_pct))
        partes += [_expo(prog, fac, j, "dejo_ucn", x), _expo(prog, fac, j, "sigue", n - x)]
    return pd.concat(partes, ignore_index=True)


def test_rates_rows_sum_to_one_and_are_nonnegative():
    expo = _exp_prog()
    t = tasas(expo, expo)["P1"]
    a = np.array(t["alfa"])
    p = a / a.sum(1, keepdims=True)
    assert a.shape == (3, 5) and t["j_max"] == 3 and t["n_riesgo"] == [100, 80, 40] and t["fuente"] == "propia"
    assert np.allclose(p.sum(1), 1) and (p >= 0).all()


def test_rates_shrink_small_program_toward_faculty():
    # P2: 3 at risk, 3 exits (raw exit rate 100 %) vs a faculty with ~10 % exit
    expo = pd.concat([_exp_prog("PA", "F1", (1000,), 0.1), _expo("P2", "F1", 1, "dejo_ucn", 3)], ignore_index=True)
    t = tasas(expo, expo, min_riesgo=3)["P2"]
    a = np.array(t["alfa"][0])
    p_exit = (a[2] + a[3]) / a.sum()
    assert t["fuente"] == "propia" and 0.1 < p_exit < 0.3


def test_rates_tail_slot_is_last_with_min_risk():
    expo = _exp_prog(riesgo=(100, 80, 40, 29, 5))
    t = tasas(expo, expo)["P1"]
    assert t["j_max"] == 3 and len(t["alfa"]) == 3
    # the tail row pools slots 3..5
    assert sum(t["alfa"][2]) == pytest.approx(40 + 29 + 5 + 30)


def test_program_with_few_at_risk_uses_faculty_rates():
    expo = pd.concat([_exp_prog("PA", "F1", (500, 400, 300), 0.2), _exp_prog("P2", "F1", (12,), 0.0)], ignore_index=True)
    t = tasas(expo, expo)["P2"]
    a = np.array(t["alfa"])
    assert t["fuente"] == "facultad" and t["j_max"] == 3 and t["n_riesgo"][0] == 12
    # exactly the faculty-only posterior: faculty counts (PA + P2) + m * faculty proportions, no own counts blended in; all exits are dejo_ucn
    fac = [(512, 100), (400, 80), (300, 60)]
    esperado = np.array([[0, 0, 0, x, n - x] for n, x in fac], dtype=float)
    esperado += 30 * esperado / esperado.sum(1, keepdims=True)
    assert a.shape == (3, 5) and np.allclose(a, esperado)


def test_cause_split_uses_its_own_window():
    expo = _exp_prog()
    causa = pd.concat([_expo("P1", "F1", 1, "eliminacion", 50), _expo("P1", "F1", 1, "sigue", 100)], ignore_index=True)
    a = np.array(tasas(expo, causa)["P1"]["alfa"])
    assert a[:, 3].sum() == pytest.approx(0) and a[:, 2].sum() > 0
    # totals still come from expo: exits (counts) at slot 1 = 10 -> all in eliminacion
    assert a[0, 2] > 10 - 1e-9
