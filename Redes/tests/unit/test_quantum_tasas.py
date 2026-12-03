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


# ------------------------------------------------------------------------------- egreso hazard: recency weights, last period left out
def _f(j, periodo, evento, n, prog="P1", fac="F1"):
    return pd.DataFrame({"cod_programa": prog, "facultad": fac, "j": j, "periodo": periodo, "evento": evento}, index=range(n))


def test_egreso_constants():
    assert QT.VIDA_MEDIA_EGRESO_SEM == 4


def test_egreso_hazard_leaves_out_the_last_period_of_the_window():
    # 202420: 10 egresos / 10 stay; 202510 (last, incomplete egreso recording): 20 stay and no egreso
    expo = pd.concat([_f(1, "202420", "egreso", 10), _f(1, "202420", "sigue", 10), _f(1, "202510", "sigue", 20)], ignore_index=True)
    t = tasas(expo, expo, ultimo_periodo="202510")["P1"]
    # retained rows: 10 egresos of 20 -> p_e = 0.5, n_eff = 20; counts [10, 0, 0, 0, 10] + 30 * prior [.5, 0, 0, 0, .5]
    assert np.allclose(t["alfa"], [[25, 0, 0, 0, 25]])
    assert t["n_riesgo"] == [40]                                        # the at-risk count is still the unweighted one, last period included
    # without leaving it out the egreso rate is the diluted 10 / 40
    assert np.allclose(tasas(expo, expo, vida_media_sem=float("inf"))["P1"]["alfa"], [[10 + 7.5, 0, 0, 0, 30 + 22.5]])


def test_older_egreso_weighs_less_than_a_recent_one_exact_value():
    # half-life of 1 semester: 202420 weighs 0.5 once 202510 is the last period used (202520 is left out)
    expo = pd.concat([_f(1, "202420", "egreso", 12), _f(1, "202420", "sigue", 28), _f(1, "202510", "egreso", 4), _f(1, "202510", "sigue", 36),
                      _f(1, "202520", "sigue", 50)], ignore_index=True)
    t = tasas(expo, expo, ultimo_periodo="202520", vida_media_sem=1)["P1"]
    # sum w = 0.5 * 40 + 40 = 60, sum w^2 = 0.25 * 40 + 40 = 50, sum w * egreso = 0.5 * 12 + 4 = 10
    # n_eff = 60^2 / 50 = 72, p_e = 1 / 6: egreso 12, sigue 60; faculty prior = [1/6, 0, 0, 0, 5/6]
    assert np.allclose(t["alfa"], [[12 + 5, 0, 0, 0, 60 + 25]])


def test_recent_egresos_raise_the_rate_above_the_same_egresos_long_ago():
    def alfa_egreso(periodo_egreso, periodo_sigue):
        expo = pd.concat([_f(1, periodo_egreso, "egreso", 20), _f(1, periodo_egreso, "sigue", 20), _f(1, periodo_sigue, "sigue", 40),
                          _f(1, "202520", "sigue", 5)], ignore_index=True)
        t = tasas(expo, expo, ultimo_periodo="202520")["P1"]
        a = np.array(t["alfa"][0])
        return a[0] / a.sum()
    assert alfa_egreso("202510", "202220") > 0.25 > alfa_egreso("202220", "202510")


def test_effective_total_equals_the_unweighted_count_when_all_weights_are_equal():
    expo = pd.concat([_f(1, "202410", "egreso", 6), _f(1, "202420", "cambio_programa", 4), _f(1, "202420", "dejo_ucn", 10),
                      _f(1, "202510", "sigue", 30)], ignore_index=True)
    sin_pesos = tasas(expo, expo, vida_media_sem=float("inf"))["P1"]
    cuentas = np.array([[6, 4, 0, 10, 30]], dtype=float)
    assert np.allclose(sin_pesos["alfa"], cuentas + 30 * cuentas / 50)       # n_eff = 50 = n, nothing re-scaled
    assert np.allclose(tasas(expo.assign(periodo="202510"), expo.assign(periodo="202510"))["P1"]["alfa"], sin_pesos["alfa"])   # one period: equal weights too


def test_non_egreso_outcomes_keep_their_relative_shares():
    expo = pd.concat([_f(1, "202220", "egreso", 30), _f(1, "202220", "cambio_programa", 4), _f(1, "202220", "dejo_ucn", 4), _f(1, "202220", "sigue", 22),
                      _f(1, "202510", "egreso", 5), _f(1, "202510", "cambio_programa", 6), _f(1, "202510", "dejo_ucn", 16), _f(1, "202510", "sigue", 48),
                      _f(1, "202520", "sigue", 10)], ignore_index=True)
    a = np.array(tasas(expo, expo, ultimo_periodo="202520")["P1"]["alfa"][0])
    # unweighted non-egreso counts: cambio 10, dejo 20, sigue 80 -> 1 : 2 : 8, both in the counts and in the faculty target
    assert a[2] == pytest.approx(0)
    assert a[3] / a[1] == pytest.approx(2.0) and a[4] / a[1] == pytest.approx(8.0)
    assert a[0] / a.sum() < 35 / 145                                                  # the old egresos weigh less than their raw share


def test_min_risk_and_tail_rules_use_unweighted_counts():
    # slot 1: 45 at risk; slot 2: 31 (30 old + 1 recent); slot 3: 29. The weights make slot 2 almost empty, but 31 >= 30 raw
    expo = pd.concat([_f(1, "202020", "sigue", 40), _f(1, "202510", "egreso", 5), _f(2, "202110", "sigue", 30), _f(2, "202510", "sigue", 1),
                      _f(3, "202110", "sigue", 29)], ignore_index=True)
    t = tasas(expo, expo, ultimo_periodo="202520", vida_media_sem=0.1)["P1"]
    assert t["fuente"] == "propia" and t["j_max"] == 2 and t["n_riesgo"] == [45, 31]
    assert sum(t["alfa"][1]) - 30 < 3                                                 # n_eff of slot 2 is about 1 although 31 are at risk


def test_last_period_is_left_out_only_at_the_real_cut():
    assert QT.periodo_incompleto(QT.CORTE) == "202610"                  # production window: egreso recording of its last period is incomplete
    assert QT.periodo_incompleto("202210") is None and QT.periodo_incompleto("202010") is None   # backtest origin: complete (final data)


def test_backtest_keeps_the_origin_period(monkeypatch):
    vistos = []
    real = QT.tasas
    monkeypatch.setattr(QT, "tasas", lambda *a, **k: (vistos.append(k.get("ultimo_periodo")), real(*a, **k))[1])
    QT.entradas_backtest(_t3_backtest(), TR_VACIO, TIT_VACIO, MAT_VACIA, "202110")
    assert vistos == [None]


def test_production_window_passes_the_cut_as_last_period(monkeypatch):
    from evaluation import quantum_documento as QD
    vistos = []
    real = QT.tasas
    monkeypatch.setattr(QT, "tasas", lambda *a, **k: (vistos.append(k.get("ultimo_periodo")), real(*a, **k))[1])
    t3 = _t3_backtest().assign(facultad="F1")
    entradas = {"t3": t3, "traslados": TR_VACIO, "titulos": TIT_VACIO, "matricula": MAT_VACIA, "programas": pd.DataFrame()}
    try:
        QD.construir_con(entradas, None)
    except Exception:
        pass                                                             # only the call to ``tasas`` matters here
    assert vistos and vistos[0] == "202610"


# ---------------------------------------------------------------------------------------------- task 2: stock, entrants, series
def _e2(i, adm, tiempo, causa, prog="P1", persona=None, matriculado_actual=True, **kw):
    tipo = kw.pop("salida_tipo", None)
    f = _ep(i, tiempo, causa, adm=adm, prog=prog, **kw)
    if tipo is not None:
        f["salida_tipo"] = tipo
    f.update({"persona_key": persona or f"p{i}", "matriculado_actual": matriculado_actual, "duracion_nominal_sem": 10})
    return f


def _tr(origen_ep, destino_ep, orig, dest, periodo, cuenta=True):
    return {"origen_episodio_id": origen_ep, "destino_episodio_id": destino_ep, "cod_programa_origen": orig, "cod_programa_destino": dest,
            "primer_periodo_destino": periodo, "anio_traslado": int(periodo[:4]), "cuenta_abandono": cuenta}


TR_VACIO = pd.DataFrame(columns=["origen_episodio_id", "destino_episodio_id", "cod_programa_origen", "cod_programa_destino",
                                 "primer_periodo_destino", "anio_traslado", "cuenta_abandono"])
MAT_VACIA = pd.DataFrame({"anio": [], "sem": [], "cod_programa": [], "persona_key": []})
TIT_VACIO = pd.DataFrame(columns=["persona_key", "codigo_carrera", "fecha_titulacion", "episodio_id"])


def test_initial_stock_counts_open_episodes_at_their_slot():
    t3 = _t3(_e2(1, "202410", 5, 0), _e2(2, "202410", 5, 0), _e2(3, "202510", 3, 0, prog="P2"))
    s = QT.stock_inicial(t3)
    assert s["P1"] == [{"j": 5, "n": 2}] and s["P2"] == [{"j": 3, "n": 1}]


def test_initial_stock_keeps_interruptions_and_drops_exited_graduated_and_later_cohorts():
    t3 = _t3(_e2(1, "202410", 5, 0),                      # open
             _e2(2, "202410", 2, 0),                      # interrupted (censored early, no event): still stock
             _e2(3, "202410", 3, 2),                      # exited at 202510
             _e2(4, "202410", 5, 1),                      # graduated at 202610 (event at the cut)
             _e2(5, "202620", 1, 0))                      # admitted after the cut
    assert QT.stock_inicial(t3) == {"P1": [{"j": 5, "n": 2}]}


def test_initial_stock_at_an_earlier_cut():
    t3 = _t3(_e2(1, "202010", 12, 2), _e2(2, "202110", 8, 0))
    # at 202110: the first one is at slot 3 and has no event yet; the second one enters (slot 1)
    assert QT.stock_inicial(t3, "202110") == {"P1": [{"j": 1, "n": 1}, {"j": 3, "n": 1}]}


def test_interruption_is_the_share_of_the_stock_not_enrolled():
    t3 = _t3(_e2(1, "202410", 5, 0), _e2(2, "202410", 5, 0, matriculado_actual=False), _e2(3, "202410", 3, 2, matriculado_actual=False))
    assert QT.interrupcion(t3) == {"P1": 0.5}


def test_entrants_exclude_internal_transfer_destinations():
    t3 = _t3(_e2(1, "202310", 4, 0), _e2(2, "202310", 4, 0), _e2(3, "202310", 4, 0), _e2(4, "202410", 4, 0), _e2(5, "202310", 4, 0, prog="P2"))
    tr = pd.DataFrame([_tr(90, 2, "P2", "P1", "202310"), _tr(91, 3, "P2", "P1", "202310", cuenta=False)])
    assert QT.ingresos(t3, tr, 2023) == {"P1": 2, "P2": 1}


def test_entrants_without_transfers():
    assert QT.ingresos(_t3(_e2(1, "202310", 4, 0)), TR_VACIO, 2023) == {"P1": 1}


def test_destination_shares_sum_to_one_including_out_of_scope():
    tr = pd.DataFrame([_tr(1, 11, "P1", "P2", "202220"), _tr(2, 12, "P1", "P2", "202310"), _tr(3, 13, "P1", "X9", "202310"),
                       _tr(4, 14, "P1", "P3", "202310", cuenta=False),            # not a loss for the origin
                       _tr(5, 15, "P1", "P2", "202620"),                          # outside the window
                       _tr(6, 16, "P2", "P1", "202310")])
    d = QT.destinos(tr, "202210", "202510", poblacion=["P1", "P2"])
    assert d["P1"] == pytest.approx({"P2": 2 / 3, "fuera_alcance": 1 / 3})
    assert sum(d["P1"].values()) == pytest.approx(1) and sum(d["P2"].values()) == pytest.approx(1)


def test_graduation_lag_distribution_sums_to_one():
    # egress at slot 6 of 202110 = 202320
    t3 = _t3(*[_e2(i, "202110", 6, 1, persona=f"q{i}") for i in (1, 2, 3, 4)], _e2(5, "202110", 6, 0))
    tit = pd.DataFrame([{"persona_key": "x", "codigo_carrera": "P1", "fecha_titulacion": "2023-12-15", "episodio_id": 1},      # lag 0
                        {"persona_key": "q2", "codigo_carrera": "P1", "fecha_titulacion": "2024-03-10", "episodio_id": None},   # lag 1, by person
                        {"persona_key": "q3", "codigo_carrera": "P1", "fecha_titulacion": "2024-09-01", "episodio_id": 3},      # lag 2
                        {"persona_key": "q4", "codigo_carrera": "OTRO", "fecha_titulacion": "2024-03-10", "episodio_id": None}])  # other program
    r = QT.titulacion(t3, tit)["P1"]
    assert r["proporcion_enlazada"] == pytest.approx(3 / 4)
    assert r["rezago_sem"] == pytest.approx([1 / 3, 1 / 3, 1 / 3]) and sum(r["rezago_sem"]) == pytest.approx(1)


def test_graduation_without_linked_titles_has_empty_lag_list():
    assert QT.titulacion(_t3(_e2(1, "202110", 6, 1)), TIT_VACIO)["P1"] == {"proporcion_enlazada": 0.0, "rezago_sem": []}


def test_graduation_negative_lag_is_clipped_to_zero():
    t3 = _t3(_e2(1, "202110", 6, 1))                       # egress 202320; title dated earlier (202310)
    tit = pd.DataFrame([{"persona_key": "p1", "codigo_carrera": "P1", "fecha_titulacion": "2023-03-01", "episodio_id": 1}])
    assert QT.titulacion(t3, tit)["P1"]["rezago_sem"] == [1.0]


def _t3_serie():
    return _t3(_e2(1, "202110", 10, 0), _e2(2, "202110", 3, 2), _e2(3, "202210", 10, 0), _e2(4, "202210", 2, 1), _e2(5, "202210", 2, 2, elim=True),
               _e2(6, "202210", 2, 2, cambio=True))


def test_series_active_stock_is_aaaa10_snapshot():
    s = QT.serie(_t3_serie(), MAT_VACIA, TR_VACIO, 2021, 2023)["P1"]
    por = {r["anio"]: r for r in s}
    # 2021: eps 1, 2 | 2022: 1, 3, 4, 5, 6 (2 has its event at 202210) | 2023: 1, 3 (4, 5, 6 left at 202220)
    assert [por[a]["matricula_activa"] for a in (2021, 2022, 2023)] == [2, 5, 2]
    assert [por[a]["ingresos"] for a in (2021, 2022, 2023)] == [2, 4, 0]
    assert por[2022]["dejo_ucn"] == 1 and por[2022]["egresos"] == 1 and por[2022]["eliminacion"] == 1 and por[2022]["cambio_programa"] == 1
    assert por[2023]["egresos"] == 0
    assert set(por[2022]) == {"anio", "matricula_activa", "ingresos", "egresos", "cambio_programa", "eliminacion", "dejo_ucn", "matricula_banner"}


def test_series_flows_sum_both_semesters_and_banner_is_a_reference_column():
    t3 = _t3(_e2(1, "202210", 2, 1), _e2(2, "202210", 1, 1))                       # egress at 202220 and at 202210
    mat = pd.DataFrame({"anio": [2022, 2022, 2022, 2022], "sem": ["10", "10", "20", "10"], "cod_programa": ["P1"] * 4,
                        "persona_key": ["a", "b", "a", "b"]})
    r = QT.serie(t3, mat, TR_VACIO, 2022, 2022)["P1"][0]
    assert r["egresos"] == 2 and r["matricula_banner"] == 2 and r["matricula_activa"] == 1


def test_series_entrants_exclude_internal_transfers():
    t3 = _t3(_e2(1, "202210", 4, 0), _e2(2, "202210", 4, 0))
    tr = pd.DataFrame([_tr(90, 2, "P2", "P1", "202210")])
    r = QT.serie(t3, MAT_VACIA, tr, 2022, 2022)["P1"][0]
    assert r["ingresos"] == 1 and r["matricula_activa"] == 2                      # the transfer destination is still enrolled


def _t3_backtest():
    filas, i = [], 0
    for adm in ("201510", "201610", "201710", "201810", "201910", "202010", "202110", "202210", "202310"):
        for t, c in ((3, 2), (6, 1), (14, 0), (14, 0)):
            i += 1
            filas.append(_e2(i, adm, t, c))
    return _t3(*filas)


def test_backtest_audit_lists_only_periods_up_to_origin():
    t3 = _t3_backtest()
    tr = pd.DataFrame([_tr(1, 901, "P1", "P2", "201910"), _tr(2, 902, "P1", "P3", "202220")])        # the second one is after the origin
    tit = pd.DataFrame([{"persona_key": "p2", "codigo_carrera": "P1", "fecha_titulacion": "2022-05-01", "episodio_id": 2}])   # after the origin
    e = QT.entradas_backtest(t3, tr, tit, MAT_VACIA, "202110", auditar=True)
    assert e["_auditoria_periodos"] and max(r["periodo"] for r in e["_auditoria_periodos"]) <= "202110"
    assert e["destinos"]["P1"] == {"fuera_alcance": 1.0}                                            # P3 (202220) never enters
    assert e["titulacion"]["P1"] == {"proporcion_enlazada": 0.0, "rezago_sem": []}
    assert all(r["anio"] > 2021 for r in e["observado"]["P1"])
    assert "_auditoria_periodos" not in QT.entradas_backtest(t3, tr, tit, MAT_VACIA, "202110")


def test_backtest_inputs_have_the_expected_shape():
    t3 = _t3_backtest()
    e = QT.entradas_backtest(t3, TR_VACIO, TIT_VACIO, MAT_VACIA, "202110")
    assert e["stock"] == QT.stock_inicial(QT.censurar_en(t3, TR_VACIO, "202110"), "202110")
    assert set(e["tasas"]) == {"P1"} and e["facultad"] == {"P1": "F1"} and e["duracion_nominal_sem"] == {"P1": 10}
    assert e["ingresos_reales"]["P1"] == {2022: 4, 2023: 4, 2024: 0, 2025: 0, 2026: 0}
    assert [r["anio"] for r in e["observado"]["P1"]] == [2022, 2023, 2024, 2025, 2026]


def test_backtest_window_is_ten_regular_periods_ending_at_each_origin():
    t3 = _t3_backtest()
    esperado = {"202010": "201520", "202110": "201620", "202210": "201720"}
    for origen, desde in esperado.items():
        e = QT.entradas_backtest(t3, TR_VACIO, TIT_VACIO, MAT_VACIA, origen)
        assert e["ventana"] == [desde, origen] and e["ventana_corta"] is False
        assert e["causa_hasta"] == min(origen, "202410")
        periodos = [QT.periodo_de_slot(desde, k) for k in range(1, 11)]
        assert periodos[-1] == origen                                              # exactly 10 periods, ending at the origin


def test_backtest_window_is_clipped_and_flagged_when_history_is_short():
    assert QT._ventana("202010") == ("201520", False)
    assert QT._ventana("201910") == ("201510", True)                               # 10 periods would start at 201420


def test_backtest_rejects_unknown_origin():
    with pytest.raises(ValueError):
        QT.entradas_backtest(_t3_backtest(), TR_VACIO, TIT_VACIO, MAT_VACIA, "202310")


def test_origins_constant():
    assert QT.ORIGENES == ("202010", "202110", "202210")


# ---------------------------------------------------------------------------------------------- fix round 1
def test_recensor_keeps_known_exits_and_censors_the_rest_at_the_origin():
    # origin 202110 = slot 5 of a 201910 admission: an exit without a known type follows the conservative absence rule (known when its
    # period <= 202020, slot 4), an egress when <= 202110 (slot 5)
    t3 = _t3(_e2(1, "201910", 3, 2),      # exit at 202010 (slot 3): known
             _e2(2, "201910", 5, 2),      # exit at 202110 (= origin) without a type: absence rule -> not yet knowable, censored at the origin
             _e2(3, "201910", 7, 2),      # exit after the origin -> censored
             _e2(4, "201910", 5, 1),      # egress at 202110: known
             _e2(5, "201910", 7, 1),      # egress after the origin -> censored
             _e2(6, "201910", 20, 0),     # censored far after the origin -> truncated at the origin (slot 5)
             _e2(7, "202120", 1, 0))      # admitted after the origin -> dropped
    c = QT.censurar_en(t3, TR_VACIO, "202110").set_index("episodio_id")
    assert c["causa"].to_dict() == {1: 2, 2: 0, 3: 0, 4: 1, 5: 0, 6: 0}
    assert c["tiempo"].to_dict() == {1: 3, 2: 5, 3: 5, 4: 5, 5: 5, 6: 5}


def test_recensor_explicit_exit_is_known_from_its_own_period():
    # origin 202110 = slot 5 of a 201910 admission; an explicit exit state is on record in the exit period itself
    t3 = _t3(_e2(1, "201910", 5, 2, salida_tipo="explicita"),     # at the origin: known, counted as an exit
             _e2(2, "201910", 6, 2, salida_tipo="explicita"),     # one period after the origin: censored
             _e2(3, "201910", 4, 2, salida_tipo="explicita"))     # before the origin: known
    c = QT.censurar_en(t3, TR_VACIO, "202110").set_index("episodio_id")
    assert c["causa"].to_dict() == {1: 2, 2: 0, 3: 2}
    assert c["tiempo"].to_dict() == {1: 5, 2: 5, 3: 4}
    assert QT.stock_inicial(c.reset_index(), "202110") == {"P1": [{"j": 5, "n": 1}]}       # only the censored one stays in the stock


def test_recensor_absence_exit_needs_one_period_of_absence():
    t3 = _t3(_e2(1, "201910", 4, 2, salida_tipo="ausencia"),      # at O-1: known (absent at O)
             _e2(2, "201910", 5, 2, salida_tipo="ausencia"),      # at O: not yet knowable
             _e2(3, "201910", 3, 2, salida_tipo="ausencia"))      # before O-1: known
    c = QT.censurar_en(t3, TR_VACIO, "202110").set_index("episodio_id")
    assert c["causa"].to_dict() == {1: 2, 2: 0, 3: 2}
    assert c["tiempo"].to_dict() == {1: 4, 2: 5, 3: 3}


def test_recensor_unknown_or_missing_exit_type_uses_the_conservative_absence_rule():
    t3 = _t3(_e2(1, "201910", 5, 2), _e2(2, "201910", 4, 2), _e2(3, "201910", 5, 2), _e2(4, "201910", 5, 2))
    t3["salida_tipo"] = [None, None, float("nan"), "otro"]          # None / NaN / unrecognised value
    c = QT.censurar_en(t3, TR_VACIO, "202110").set_index("episodio_id")
    assert c["causa"].to_dict() == {1: 0, 2: 2, 3: 0, 4: 0}
    # a frame without the column behaves the same
    sin = QT.censurar_en(t3.drop(columns="salida_tipo"), TR_VACIO, "202110").set_index("episodio_id")
    assert sin["causa"].to_dict() == {1: 0, 2: 2, 3: 0, 4: 0}


def test_recensor_egress_rule_is_unchanged_by_the_exit_type():
    t3 = _t3(_e2(1, "201910", 5, 1, salida_tipo="explicita"), _e2(2, "201910", 6, 1, salida_tipo="ausencia"))
    c = QT.censurar_en(t3, TR_VACIO, "202110").set_index("episodio_id")
    assert c["causa"].to_dict() == {1: 1, 2: 0}


def test_recensor_transfer_after_the_origin_is_not_a_transfer():
    t3 = _t3(_e2(1, "201910", 3, 2, cambio=True), _e2(2, "201910", 3, 2, cambio=True), _e2(3, "201910", 3, 2, cambio=True, elim=True))
    tr = pd.DataFrame([_tr(1, 91, "P1", "P2", "202020"), _tr(2, 92, "P1", "P2", "202120"), _tr(3, 93, "P1", "P2", "202120")])
    c = QT.censurar_en(t3, tr, "202110").set_index("episodio_id")
    assert c["cambio_programa"].to_dict() == {1: True, 2: False, 3: False}
    e = QT.exposicion(c.reset_index().assign(facultad="F1"), "201910", "202110")
    assert sorted(e.loc[e["j"] == 3, "evento"]) == ["cambio_programa", "dejo_ucn", "eliminacion"]


def _manipular_despues_de(t3, origen):
    """Rewrites everything that happens after ``origen`` (and what is not yet knowable at it) and adds post-origin episodes."""
    o = QT.base_ordinal(origen)
    d = t3.copy()
    base = d["periodo_admision"].map(QT.base_ordinal)
    fin = base + d["tiempo"] - 1
    # known egress (<= origin) untouched; any exit at the origin (absence rule: not yet knowable) or later disappears, any egress after the origin becomes an exit
    d.loc[(d["causa"] == 2) & (fin > o - 1), ["causa", "tiempo"]] = [0, 14]
    d.loc[(d["causa"] == 1) & (fin > o), "causa"] = 2
    d.loc[(d["causa"] == 1) & (fin > o), "cambio_programa"] = True
    # open episodes become exits after the origin, with a transfer
    abiertos = d.index[(d["causa"] == 0) & (base <= o)]
    d.loc[abiertos, ["causa", "cambio_programa"]] = [2, True]
    d.loc[abiertos, "tiempo"] = (o - base[abiertos] + 1 + 3).to_numpy()
    extra = _t3(*[_e2(900 + k, adm, 3, 2, cambio=True) for k, adm in enumerate(("202120", "202210", "202310"))])
    return pd.concat([d, extra], ignore_index=True)


def test_backtest_inputs_are_invariant_to_what_happens_after_the_origin():
    # O = 202110 is slot 4 of a 201920 admission: 801 exits at O (slot 4, absence rule: not knowable); 802 exits at O-2 (slot 2, known) but its transfer starts after O
    t3 = pd.concat([_t3_backtest(), _t3(_e2(801, "201920", 4, 2), _e2(802, "201920", 2, 2, cambio=True))], ignore_index=True)
    tr = pd.DataFrame([_tr(1, 901, "P1", "P2", "201910"), _tr(2, 902, "P1", "P3", "202220"), _tr(802, 903, "P1", "P2", "202120")])
    tit = pd.DataFrame([{"persona_key": "p2", "codigo_carrera": "P1", "fecha_titulacion": "2019-05-01", "episodio_id": 2},
                        {"persona_key": "p6", "codigo_carrera": "P1", "fecha_titulacion": "2022-05-01", "episodio_id": 6}])
    t3b = _manipular_despues_de(t3, "202110")
    t3b.loc[t3b["episodio_id"] == 802, "cambio_programa"] = False                  # the transfer (after O) never happened
    tr_b = pd.concat([tr[tr["origen_episodio_id"] != 802], pd.DataFrame([_tr(i, 950 + i, "P1", "P4", "202120") for i in range(10, 14)])],
                     ignore_index=True)
    a = QT.entradas_backtest(t3, tr, tit, MAT_VACIA, "202110")
    b = QT.entradas_backtest(t3b, tr_b, tit, MAT_VACIA, "202110")
    assert a["tasas"] and a["stock"] and a["destinos"]
    for clave in ("tasas", "stock", "destinos", "titulacion"):
        assert a[clave] == b[clave], clave


def test_entrants_of_a_year_are_its_x10_admissions_plus_the_previous_x20_ones():
    t3 = _t3(_e2(1, "202310", 4, 0), _e2(2, "202320", 4, 0), _e2(3, "202410", 4, 0), _e2(4, "202420", 4, 0), _e2(5, "202315", 4, 0))
    assert QT.ingresos(t3, TR_VACIO, 2023) == {"P1": 1}                              # 202310 only (202320 enters in 2024; 202315 is not regular)
    assert QT.ingresos(t3, TR_VACIO, 2024) == {"P1": 2}                              # 202410 + 202320
    s = {r["anio"]: r for r in QT.serie(t3, MAT_VACIA, TR_VACIO, 2023, 2025)["P1"]}
    assert [s[a]["ingresos"] for a in (2023, 2024, 2025)] == [1, 2, 1]
    e = QT.entradas_backtest(_t3_backtest(), TR_VACIO, TIT_VACIO, MAT_VACIA, "202110")
    assert e["ingresos_reales"]["P1"][2022] == 4
