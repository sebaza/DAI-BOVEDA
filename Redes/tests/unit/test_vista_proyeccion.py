"""View "Lo que viene": populations, range, Art. 46 threshold, no double counting, groups of any size and the reproduction gate."""
import json
import re
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from evaluation import error_historico as EH
from evaluation import modelos_conservados as MC
from evaluation import vista_proyeccion as VP
from pipelines.marts import vista_proyeccion as MV


# ------------------------------------------------------------------------------------------------ helpers
class EscalasFalsas:
    """A constant scale for every population (the real ones come from ``error_historico``); records the scope it was asked for."""

    def __init__(self, r=0.02, r_g=0.03, m=3, extrapolado=False):
        self.esc = {"r": r, "r_g": r_g, "m": m, "extrapolado": extrapolado}
        self.pedidos = []

    def componentes(self, p, tarea, k, cantidad, u0, u, programa=False):
        self.pedidos.append((tarea, k, cantidad, programa))
        return [EH.componente(p, self.esc, programa)]

    def resumen(self):
        return {"unidad": "puntos", "t3": [], "fijas": []}


ESC = EscalasFalsas()
def poblacion(inicio, n, cohorte, k, modelo, corte, horizonte, p, facultad="Ingeniería", obs=0, p2=None, persona=None):
    ids = np.arange(inicio, inicio + n)
    d = pd.DataFrame({"episodio_id": ids, "persona_key": [f"x{i}" for i in ids] if persona is None else persona,
                      "facultad": facultad, "cohorte": cohorte, "k": k, "modelo": modelo, "corte": corte,
                      "horizonte": horizonte, "p": float(p), "obs": np.arange(n) < obs})
    if p2 is not None:                                  # egress block: cumulative at the nominal duration and two semesters later
        d["p_nominal"], d["p_nominal_mas_2"] = float(p), float(p2)
        d["per_nominal"], d["per_nominal_mas_2"] = "203010", "203110"
    return d


def eliminacion(n25=30, n24=25, facultad="Ingeniería"):
    return pd.concat([poblacion(1, n25, 2025, 2, "lr_umb", "202520", "202620", 0.1, facultad, obs=3),
                      poblacion(1000, n24, 2024, 4, "lr_umb", "202520", "202620", 0.2, facultad, obs=2)], ignore_index=True)


PER_ATT = {"202610": "202610", "202620": "202620"}


def intento(ep, codigo, opo, periodo="202610", aprobado=False, evaluado=True):
    return {"episodio_id": ep, "periodo": periodo, "codigo_asignatura": codigo, "oportunidad": opo,
            "es_intento_evaluado": evaluado, "aprobado_curricular": aprobado}


def intentos_y_actuales():
    """58 current students by Art. 46 distance: 12 at the threshold (6 courses failed in the 2nd opportunity), 22 at one (5 of 2nd plus
    a pending course failed once; or 1 course of 3rd plus a course failed twice), 12 at two (4 of 2nd, all pending) and 12 far away
    (no failure at all)."""
    filas, grupos, ep = [], {}, 0
    plan = [("umbral", 12, lambda e: [intento(e, f"C{j}", 2) for j in range(6)]),
            ("a1_rep2", 11, lambda e: [intento(e, f"C{j}", 2) for j in range(5)] + [intento(e, "C9", 1)]),
            ("a1_rep3", 11, lambda e: [intento(e, "C0", 3), intento(e, "C1", 2)]),
            ("a2", 12, lambda e: [intento(e, f"C{j}", 2) for j in range(4)]),
            ("lejos", 12, lambda e: [intento(e, "C0", 1, aprobado=True)])]
    for nombre, n, f in plan:
        for _ in range(n):
            ep += 1
            filas += f(ep)
            grupos[ep] = nombre
    actuales = pd.DataFrame({"episodio_id": list(grupos), "facultad": "Ingeniería", "cod_programa": "P1", "cohorte": 2023,
                             "persona_key": [f"p{e}" for e in grupos]})
    return pd.DataFrame(filas), actuales, grupos


# ------------------------------------------------------------------------------------------------ the spec table
def test_poblaciones_match_the_spec_table():
    assert VP.CORTE_ACTUAL == "202610"
    assert VP.POBLACIONES == (
        {"bloque": "continuidad", "tarea": "t1", "k": 1, "modelo": "cb_ben_pit", "cohorte": 2026},
        {"bloque": "continuidad", "tarea": "t3", "k": 2, "modelo": "nn_gru", "cohorte": 2025},
        {"bloque": "continuidad", "tarea": "t3", "k": 4, "modelo": "nn_gru", "cohorte": 2024},
        {"bloque": "eliminacion", "tarea": "t5", "k": 2, "modelo": "lr_umb", "cohorte": 2025},
        {"bloque": "eliminacion", "tarea": "t5", "k": 4, "modelo": "lr_umb", "cohorte": 2024},
        {"bloque": "egreso", "tarea": "t3", "k": 0, "modelo": "dt_lr_adm", "cohorte": 2026},
        {"bloque": "egreso", "tarea": "t3", "k": 2, "modelo": "nn_gru", "cohorte": 2025},
        {"bloque": "egreso", "tarea": "t3", "k": 4, "modelo": "nn_gru", "cohorte": 2024})
    for p in VP.POBLACIONES:                       # every population is a kept model
        assert (p["tarea"], p["k"], p["modelo"]) in MC.CLAVES


# ------------------------------------------------------------------------------------------------ range
def test_rango_is_sum_and_normal_interval():
    s, lo, hi = VP.rango(np.array([0.5] * 100))
    assert s == pytest.approx(50) and lo == pytest.approx(50 - 9.8) and hi == pytest.approx(50 + 9.8)


def test_rango_is_clipped_to_zero_and_n():
    s, lo, hi = VP.rango(np.array([0.99, 0.99, 0.01]))
    assert 0 <= lo <= s <= hi <= 3
    assert VP.rango(np.zeros(5)) == (0.0, 0.0, 0.0)
    assert VP.rango(np.ones(5)) == (5.0, 5.0, 5.0)


# ------------------------------------------------------------------------------------------------ Art. 46 threshold
def test_umbral_categories_are_exclusive_and_use_art46():
    intentos, actuales, grupos = intentos_y_actuales()
    u = VP.umbral_actual(intentos, actuales).set_index("episodio_id")
    dist = {"umbral": 0, "a1_rep2": 1, "a1_rep3": 1, "a2": 2, "lejos": 4}
    for ep, g in grupos.items():
        assert u.loc[ep, "distancia"] == dist[g], g
    assert u.loc[1, "reg_rep2_total"] == 6 and u.loc[1, "reg_rep3_cursos"] == 0         # 6 rep2 -> at the threshold
    assert u.loc[25, "reg_rep3_cursos"] == 1 and u.loc[25, "pend_2da"] == 1             # 1 course of 3rd + one failed twice -> one away
    b = VP.bloque_umbral(u.reset_index())
    assert b["n"] == 58 and b["nota_p58"] is True
    assert (b["en_umbral"], b["a_1"], b["a_2"], b["lejos"]) == (12, 22, 12, 12)
    assert b["en_umbral"] + b["a_1"] + b["a_2"] + b["lejos"] == b["n"]


def test_distance_counts_the_failures_still_needed():
    def d(rep2=0, rep3=0, p1=0, p2=0, p3=0):
        c = pd.DataFrame({"episodio_id": [1], "reg_rep2_total": [rep2], "reg_rep3_cursos": [rep3], "pend_1ra": [p1], "pend_2da": [p2],
                          "pend_3ra": [p3]})
        return int(VP.distancia_umbral(c).loc[0, "distancia"])

    assert d() == 4                                   # no failures: 12 for the 2nd criterion, 3 + 3 for the 3rd, 4 for letter c
    assert d(rep3=2) == 0 and d(rep2=6) == 0
    assert d(rep2=5) == 2                             # the missing course must fail twice ...
    assert d(rep2=5, p1=1) == 1                       # ... unless one is pending after a failed 1st opportunity
    assert d(rep3=1, p2=1) == 1                       # a course at risk of the 3rd opportunity
    assert d(rep3=1) == 3                             # no course at risk: it needs three failures
    assert d(p2=2) == 2 and d(p1=2) == 3              # letter c: a course failed once needs three more failures to reach the 4th opportunity


def test_a_course_failed_twice_in_second_opportunity_counts_once_and_passes_do_not_count():
    intentos = pd.DataFrame([intento(1, "C0", 2), intento(1, "C0", 2, periodo="202520"), intento(1, "C1", 2, aprobado=True),
                             intento(1, "C2", 2, evaluado=False)])
    u = VP.umbral_actual(intentos, pd.DataFrame({"episodio_id": [1], "facultad": ["X"]}))
    assert u.loc[0, "reg_rep2_total"] == 1


def test_future_attempts_do_not_change_the_threshold():
    intentos, actuales, _ = intentos_y_actuales()
    antes = VP.umbral_actual(intentos, actuales)
    futuro = pd.DataFrame([intento(e, f"F{j}", 2, periodo="202620") for e in actuales["episodio_id"] for j in range(3)]
                          + [intento(e, "F9", 3, periodo="202710") for e in actuales["episodio_id"]])
    despues = VP.umbral_actual(pd.concat([intentos, futuro], ignore_index=True), actuales)
    pd.testing.assert_frame_equal(antes, despues)


def test_letter_c_pending_third_puts_student_at_1():
    c = pd.DataFrame({"episodio_id": [1], "reg_rep2_total": [0], "reg_rep3_cursos": [1], "pend_1ra": [0], "pend_2da": [0], "pend_3ra": [1]})
    u = VP.distancia_umbral(c)
    assert u.loc[0, "distancia"] == 1 and u.loc[0, "letra_cercana"] == "c"


def test_letter_c_pending_second_puts_student_at_2():
    c = pd.DataFrame({"episodio_id": [1], "reg_rep2_total": [0], "reg_rep3_cursos": [0], "pend_1ra": [0], "pend_2da": [1], "pend_3ra": [0]})
    assert VP.distancia_umbral(c).loc[0, "distancia"] == 2


def test_nearest_letter_ties_go_to_the_first_letter():
    c = pd.DataFrame({"episodio_id": [1, 2, 3], "reg_rep2_total": [6, 0, 5], "reg_rep3_cursos": [0, 1, 0],
                      "pend_1ra": [0, 0, 1], "pend_2da": [0, 0, 0], "pend_3ra": [1, 0, 1]})
    u = VP.distancia_umbral(c)
    assert list(u["distancia"]) == [0, 3, 1] and list(u["letra_cercana"]) == ["a", "b", "a"]    # row 1: a at 0 (c at 1); row 3: a and c tie at 1


def test_third_failure_later_approved_is_not_pending():
    # course X: failed in 1st, 2nd and 3rd opportunity, approved in the 4th -> letter c does not count it; it still counts for letter b
    intentos = pd.DataFrame([intento(1, "X", 1, periodo="202410"), intento(1, "X", 2, periodo="202420"),
                             intento(1, "X", 3, periodo="202510"), intento(1, "X", 4, periodo="202520", aprobado=True)])
    u = VP.contar_umbral(intentos, pd.DataFrame({"episodio_id": [1], "facultad": ["X"]}))
    assert u.loc[0, "pend_3ra"] == 0 and u.loc[0, "reg_rep3_cursos"] == 1 and u.loc[0, "pend_2da"] == 0
    # the same course failed in the 3rd opportunity and not approved after: pending
    pendiente = pd.DataFrame([intento(1, "X", 1, periodo="202410"), intento(1, "X", 2, periodo="202420"), intento(1, "X", 3, periodo="202510")])
    assert VP.contar_umbral(pendiente, pd.DataFrame({"episodio_id": [1], "facultad": ["X"]})).loc[0, "pend_3ra"] == 1


def test_art45_alert_two_second_failures_in_cut():
    intentos = pd.DataFrame([intento(1, "A", 2), intento(1, "B", 2), intento(2, "A", 2), intento(2, "B", 2, periodo="202520"),
                             intento(3, "A", 2), intento(3, "B", 2, aprobado=True)])
    u = VP.contar_umbral(intentos, pd.DataFrame({"episodio_id": [1, 2, 3], "facultad": "X"})).set_index("episodio_id")
    assert bool(u.loc[1, "alerta_art45"]) and not bool(u.loc[2, "alerta_art45"]) and not bool(u.loc[3, "alerta_art45"])


def test_art45_alert_first_third_failure_only():
    intentos = pd.DataFrame([intento(1, "A", 3), intento(1, "B", 3, periodo="202520"),                       # an earlier 3rd failure: no alert
                             intento(2, "A", 3),                                                              # the first one ever, in the cut: alert
                             intento(3, "A", 3, periodo="202520")])                                           # only earlier: no alert for the cut
    u = VP.contar_umbral(intentos, pd.DataFrame({"episodio_id": [1, 2, 3], "facultad": "X"})).set_index("episodio_id")
    assert not bool(u.loc[1, "alerta_art45"]) and bool(u.loc[2, "alerta_art45"]) and not bool(u.loc[3, "alerta_art45"])


def test_bloque_umbral_reports_alert_and_letter():
    u = pd.DataFrame({"episodio_id": range(4), "distancia": [0, 1, 1, 3], "alerta_art45": [True, False, True, False],
                      "letra_cercana": ["c", "a", "c", "c"]})
    b = VP.bloque_umbral(u)
    assert b["alerta_art45"] == 2 and b["letra_cercana"] == {"a": 1, "b": 0, "c": 3}
    assert "alerta_art45" not in VP.bloque_umbral(pd.DataFrame({"episodio_id": [1], "distancia": [0]}))        # old frames keep the old block


def test_umbral_has_all_four_categories_for_small_faculty():
    u = pd.DataFrame({"episodio_id": range(60), "distancia": [0] * 4 + [1] * 6 + [2] * 20 + [3] * 30})
    b = VP.bloque_umbral(u)
    assert (b["n"], b["en_umbral"], b["a_1"], b["a_2"], b["lejos"]) == (60, 4, 6, 20, 30)
    assert "otros" not in b and b["en_umbral"] + b["a_1"] + b["a_2"] + b["lejos"] == b["n"]
    chica = VP.bloque_umbral(pd.DataFrame({"episodio_id": range(3), "distancia": [0, 0, 5]}))
    assert (chica["n"], chica["en_umbral"], chica["a_1"], chica["a_2"], chica["lejos"]) == (3, 2, 0, 0, 1)    # empty categories are 0, never missing


def test_threshold_block_is_published_for_a_few_students_and_none_for_nobody():
    assert VP.bloque_umbral(pd.DataFrame({"episodio_id": range(9), "distancia": [0] * 9}))["en_umbral"] == 9
    assert VP.bloque_umbral(pd.DataFrame({"episodio_id": [], "distancia": []})) is None


# ------------------------------------------------------------------------------------------------ blocks
def test_nobody_is_counted_twice_within_a_block():
    d = eliminacion()
    b = VP.bloque_eliminacion(d, ESC)
    assert b["n"] == 55 and sum(c["n"] for c in b["por_cohorte"]) == b["n"]
    assert d["episodio_id"].is_unique
    esperado = 30 * 0.1 + 25 * 0.2
    assert b["esperados"] == pytest.approx(esperado, abs=0.05) and b["lo"] < b["esperados"] < b["hi"]
    solapada = pd.concat([d, d.iloc[:3]], ignore_index=True)
    with pytest.raises(ValueError, match="twice"):
        VP.bloque_eliminacion(solapada)


def test_elimination_reports_what_already_happened_apart_and_never_adds_it_to_the_expected():
    d = eliminacion()
    b = VP.bloque_eliminacion(d)
    assert b["observados_hasta_hoy"] == 5                                             # 3 + 2 observed: exact
    assert b["periodo_observado"] == "202610" and b["orientativo"] is True
    d2 = d.assign(obs=True)
    b2 = VP.bloque_eliminacion(d2)
    assert b2["observados_hasta_hoy"] == 55
    assert b2["esperados"] == b["esperados"]                                         # unchanged by what was observed
    assert all("observados_hasta_hoy" not in c for c in b2["por_cohorte"])           # reported once, for the whole block


def test_every_cohort_entry_carries_its_cut_and_horizon():
    c = VP.bloque_eliminacion(eliminacion())["por_cohorte"]
    assert {(e["cohorte"], e["k"], e["modelo"]["modelo"], e["corte"], e["horizonte"]) for e in c} == {
        (2025, 2, "lr_umb", "202520", "202620"), (2024, 4, "lr_umb", "202520", "202620")}


def test_small_cohort_groups_are_listed_one_by_one_without_otros():
    d = pd.concat([poblacion(1, 30, 2025, 2, "lr_umb", "202520", "202620", 0.1),
                   poblacion(1000, 4, 2024, 4, "lr_umb", "202520", "202620", 0.2),
                   poblacion(2000, 6, 2023, 4, "lr_umb", "202510", "202610", 0.2)], ignore_index=True)
    b = VP.bloque_eliminacion(d)
    assert b["n"] == 40 and sum(c["n"] for c in b["por_cohorte"]) == 40
    assert [(c["cohorte"], c["n"]) for c in b["por_cohorte"]] == [(2025, 30), (2024, 4), (2023, 6)]
    assert all(c["cohorte"] != "otros" for c in b["por_cohorte"])


def test_projection_published_for_group_of_one():
    d = poblacion(1, 1, 2026, 1, "cb_ben_pit", "202610", "202710", 0.8)
    b = VP.bloque_continuidad(d, ESC)
    assert b["n"] == 1 and b["esperados"] == pytest.approx(0.8) and "lo" in b and "hi" in b
    assert 0 <= b["lo"] <= b["esperados"] <= b["hi"] <= 1
    assert b["por_cohorte"][0]["esperados"] == pytest.approx(0.8) and "lo" in b["por_cohorte"][0]
    e = poblacion(1, 1, 2025, 2, "nn_gru", "202520", "nominal_mas_2", 0.3, p2=0.5)
    e["trunc"] = False
    g = VP.bloque_egreso(e, ESC)
    assert g["nominal"]["esperados"] == pytest.approx(0.3) and g["nominal"]["lo"] <= 0.3 <= g["nominal"]["hi"]


def test_block_is_none_only_for_nobody():
    assert VP.bloque_continuidad(poblacion(1, 9, 2026, 1, "cb_ben_pit", "202610", "202710", 0.8))["n"] == 9
    assert VP.bloque_continuidad(poblacion(1, 0, 2026, 1, "cb_ben_pit", "202610", "202710", 0.8)) is None


def test_continuity_expected_is_the_sum_of_the_probability_of_continuing():
    d = pd.concat([poblacion(1, 40, 2026, 1, "cb_ben_pit", "202610", "202710", 0.9),
                   poblacion(1000, 20, 2025, 2, "lr_acad", "202520", "202620", 0.7)], ignore_index=True)
    b = VP.bloque_continuidad(d, ESC)
    assert b["n"] == 60 and b["esperados"] == pytest.approx(40 * 0.9 + 20 * 0.7, abs=0.05)
    assert 0 <= b["lo"] < b["esperados"] < b["hi"] <= 60


def test_egress_hito_is_the_cumulative_incidence_at_the_nominal_slot_with_its_calendar_period():
    cif = np.tile(np.linspace(0.05, 1.0, 20), (2, 1))                      # k = 0: u = 1..20
    p, per, trunc = VP.hito_egreso(cif, ["202610", "202610"], np.array([10, 8]), 0, 0)
    assert p[0] == pytest.approx(cif[0, 9]) and p[1] == pytest.approx(cif[1, 7])    # u = slot - k
    assert per == ["203020", "202920"] and not trunc.any()                          # slot 10 of 202610 is 203020
    p2, per2, _ = VP.hito_egreso(cif, ["202610", "202610"], np.array([10, 8]), 0, 2)
    assert p2[0] == pytest.approx(cif[0, 11]) and per2[0] == "203120"
    p4, per4, _ = VP.hito_egreso(cif[:, :16], ["202410", "202410"], np.array([10, 10]), 4, 0)       # k = 4: U = 16, u = 6
    assert p4[0] == pytest.approx(cif[0, 5]) and per4[0] == "202820"


def test_egress_milestone_already_in_the_past_is_not_a_projection():
    cif = np.tile(np.linspace(0.05, 1.0, 16), (3, 1))                      # k = 4, cohort 2024: slot 5 is 202610 (already happened)
    p, per, _ = VP.hito_egreso(cif, ["202410"] * 3, np.array([4, 5, 7]), 4, 0)       # duration <= k, = the closed period, ahead
    assert np.isnan(p[0]) and np.isnan(p[1]) and per[:2] == [None, None]
    assert p[2] == pytest.approx(cif[2, 2]) and per[2] > "202610"
    p2, per2, _ = VP.hito_egreso(cif, ["202410"] * 3, np.array([2, 3, 4]), 4, 2)     # nominal + 2 <= k for the first one
    assert np.isnan(p2[0]) and np.isnan(p2[1]) and per2[2] == "202620" and not np.isnan(p2[2])


def test_egress_milestone_beyond_the_model_horizon_is_clipped_and_flagged():
    cif = np.tile(np.linspace(0.05, 1.0, 16), (1, 1))                      # k = 4: U = 16
    p, per, trunc = VP.hito_egreso(cif, ["202410"], np.array([19]), 4, 0)            # u = 15 fits; with +2 it does not
    assert not trunc[0]
    p, per, trunc = VP.hito_egreso(cif, ["202410"], np.array([19]), 4, 2)            # u = 17 > 16
    assert trunc[0] and p[0] == pytest.approx(cif[0, 15])


def test_egress_block_counts_milestones_already_past_apart_and_keeps_periods_in_the_future():
    d = pd.concat([poblacion(1, 40, 2025, 2, "nn_gru", "202520", "nominal_mas_2", 0.3, p2=0.5)], ignore_index=True)
    d.loc[:11, ["p_nominal", "per_nominal"]] = [np.nan, None]
    d["trunc"] = False
    b = VP.bloque_egreso(d)
    assert b["ya_pasado_nominal"] == 12 and b["ya_pasado_nominal_mas_2"] == 0 and b["horizonte_truncado"] == 0
    assert b["nominal"]["esperados"] == pytest.approx(28 * 0.3, abs=0.05)             # the past rows are out of the figure
    assert b["nominal"]["desde"] > "202610" and b["nominal_mas_2"]["esperados"] == pytest.approx(40 * 0.5, abs=0.05)


def test_egress_block_has_the_expected_at_nominal_and_nominal_plus_two_with_their_periods():
    d = pd.concat([poblacion(1, 40, 2026, 0, "dt_lr_adm", "202610", "nominal_mas_2", 0.2, p2=0.4),
                   poblacion(1000, 30, 2025, 2, "nn_gru", "202520", "nominal_mas_2", 0.3, p2=0.5)], ignore_index=True)
    b = VP.bloque_egreso(d, ESC)
    assert b["n"] == 70 and "regla" in b and "anios" not in b
    assert b["nominal"]["esperados"] == pytest.approx(40 * 0.2 + 30 * 0.3, abs=0.05)
    assert b["nominal_mas_2"]["esperados"] == pytest.approx(40 * 0.4 + 30 * 0.5, abs=0.05)
    assert (b["nominal"]["desde"], b["nominal"]["hasta"]) == ("203010", "203010")
    assert b["nominal"]["lo"] <= b["nominal"]["esperados"] <= b["nominal"]["hi"]
    assert sum(c["n"] for c in b["por_cohorte"]) == 70
    assert all({"nominal", "nominal_mas_2"} <= set(c) for c in b["por_cohorte"])


def test_egress_milestone_with_few_rows_ahead_or_past_is_published_with_exact_counts():
    d = poblacion(1, 40, 2025, 2, "nn_gru", "202520", "nominal_mas_2", 0.3, p2=0.5)
    d["trunc"] = False
    d.loc[:34, ["p_nominal", "per_nominal"]] = [np.nan, None]                     # 5 rows ahead
    d.loc[:6, ["p_nominal_mas_2", "per_nominal_mas_2"]] = [np.nan, None]          # 7 already past
    b = VP.bloque_egreso(d)
    assert b["nominal"]["esperados"] == pytest.approx(5 * 0.3, abs=0.05)
    assert b["nominal_mas_2"]["esperados"] == pytest.approx(33 * 0.5, abs=0.05)
    assert b["por_cohorte"][0]["nominal"] is not None
    assert b["ya_pasado_nominal"] == 35 and b["ya_pasado_nominal_mas_2"] == 7


def test_egress_milestone_with_nobody_ahead_has_no_figure():
    d = poblacion(1, 12, 2025, 2, "nn_gru", "202520", "nominal_mas_2", 0.3, p2=0.5)
    d["trunc"] = False
    d[["p_nominal", "per_nominal"]] = [np.nan, None]
    b = VP.bloque_egreso(d)
    assert b["nominal"] is None and b["ya_pasado_nominal"] == 12 and b["nominal_mas_2"] is not None


def test_egress_milestone_with_ten_rows_ahead_and_none_past_is_published():
    d = poblacion(1, 40, 2025, 2, "nn_gru", "202520", "nominal_mas_2", 0.3, p2=0.5)
    d["trunc"] = False
    d.loc[:29, ["p_nominal", "per_nominal"]] = [np.nan, None]                     # exactly 10 ahead
    b = VP.bloque_egreso(d)
    assert b["nominal"]["esperados"] == pytest.approx(10 * 0.3, abs=0.05) and b["nominal_mas_2"] is not None


# ------------------------------------------------------------------------------------------------ current students
def _unidades():
    pop = pd.DataFrame({"episodio_id": [1, 2, 3, 4, 5, 6], "persona_key": list("abcdef"), "cod_programa": "P1",
                        "periodo_admision": ["202410", "202410", "202410", "202410", "202610", "202310"]})
    e = pd.DataFrame([
        (1, "202610", 1, "M"), (2, "202610", 1, "E"), (3, "202610", 1, "G"), (4, "202520", 1, "M"),        # 4: nothing in 202610
        (5, "202610", 1, "N"), (6, "202610", 1, "M"), (6, "202620", 2, "E")], columns=["episodio_id", "periodo", "orden_canonico", "cod_estado"])
    e["es_correccion_sistema"] = False
    return pop, e


def test_current_students_need_enrolment_or_attempts_in_the_last_closed_period_and_no_exit():
    pop, e = _unidades()
    it = pd.DataFrame([intento(4, "C0", 1, periodo="202610"), intento(2, "C0", 1, periodo="202610")])
    a = VP.seleccionar_actuales(pop, e, it, titulados=set())
    # 1 enrolled; 2 eliminated at the close; 3 graduated; 4 attempts in 202610 (counts); 5 new; 6 the 202620 elimination is not read
    assert sorted(a["episodio_id"]) == [1, 4, 5, 6]


def test_nothing_of_the_period_in_progress_makes_a_student_current_or_ended():
    pop, e = _unidades()
    solo_futuro = pd.DataFrame([intento(4, "C0", 1, periodo="202620")])
    a = VP.seleccionar_actuales(pop, e, solo_futuro, titulados=set())
    assert 4 not in set(a["episodio_id"]) and 6 in set(a["episodio_id"])         # 202620 attempts do not enrol; 202620 E does not end


def test_a_graduation_row_ends_the_student_and_a_reintegro_brings_them_back():
    pop, e = _unidades()
    e = pd.concat([e, pd.DataFrame([(2, "202610", 2, "I")], columns=["episodio_id", "periodo", "orden_canonico", "cod_estado"]).assign(
        es_correccion_sistema=False)], ignore_index=True)
    a = VP.seleccionar_actuales(pop, e, pd.DataFrame(columns=["episodio_id", "periodo"]), titulados={1})
    assert sorted(a["episodio_id"]) == [2, 5, 6]


# ------------------------------------------------------------------------------------------------ the document
def documento(**kw):
    intentos, actuales, _ = intentos_y_actuales()
    pob = {"continuidad": pd.concat([poblacion(5000, 40, 2026, 1, "cb_ben_pit", "202610", "202710", 0.9),
                                     poblacion(6000, 20, 2025, 2, "lr_acad", "202520", "202620", 0.7)], ignore_index=True),
           "eliminacion": eliminacion(),
           "egreso": poblacion(7000, 40, 2026, 0, "dt_lr_adm", "202610", "202820", 0.0, p2=0.05)}
    pob.update(kw)
    return VP.construir_documento(actuales, intentos, pob)


def test_document_has_the_published_shape():
    d = documento()
    assert d["version"] == 1 and d["corte"] == "202610" and "n_min" not in d
    assert set(d) >= {"filtros", "sin_proyeccion", "continuidad", "eliminacion", "egreso", "umbral"}
    assert d["filtros"][0] == VP.UCN and VP.UCN in d["continuidad"] and d["umbral"][VP.UCN]["n"] == 58
    assert d["eliminacion"][VP.UCN]["orientativo"] is True


def test_students_without_a_model_population_are_counted_apart():
    d = documento()
    assert d["sin_proyeccion"]["n"] == 58                    # none of the 58 current students (persons p1..p58) is in a population
    en_pob = documento(continuidad=poblacion(1, 20, 2026, 1, "cb_ben_pit", "202610", "202710", 0.9, persona=[f"p{i}" for i in range(1, 21)]))
    assert en_pob["sin_proyeccion"]["n"] == 38


def test_document_has_no_person_level_keys():
    txt = re.sub(r'"modelo_nombre": "[^"]*"', "", json.dumps(documento(), ensure_ascii=False))      # a model's NAME may say "persona-período"
    for prohibido in ("episodio", "persona", "docente", "nrc", "seccion", "sección"):
        assert prohibido not in txt.lower(), prohibido
    assert not re.search(r"[0-9a-f]{64}", txt)


def test_small_faculty_block_is_published_with_exact_counts():
    pob = eliminacion(n25=2, n24=1, facultad="Salud")
    d = documento(eliminacion=pd.concat([eliminacion(), pob.assign(episodio_id=pob["episodio_id"] + 90000)], ignore_index=True))
    s = d["eliminacion"]["Salud"]
    assert s["n"] == 3 and [c["n"] for c in s["por_cohorte"]] == [2, 1]
    assert s["esperados"] == pytest.approx(2 * 0.1 + 0.2, abs=0.05)
    assert d["eliminacion"][VP.UCN]["n"] == 58
    assert "otros" not in json.dumps(d)


def test_umbral_block_is_published_for_every_filter():
    d = documento()
    assert d["umbral"][VP.UCN]["n"] == 58 and "otros" not in d["umbral"][VP.UCN]


# ------------------------------------------------------------------------------------------------ gate and mart
def test_projection_aborts_when_a_model_does_not_reproduce(tmp_path, monkeypatch):
    def no_reproduce(conn, tarea, k, nombre, artefactos):
        raise MC.ReproduccionFallida(f"{tarea} k={k} {nombre}: max|dp|=0.5 exceeds the tolerance")

    intentos, actuales, _ = intentos_y_actuales()
    monkeypatch.setattr(VP, "_cuentas_actuales", lambda conn, art: (actuales, VP.contar_umbral(intentos, actuales), {}))
    monkeypatch.setattr(VP.FA, "cargar_programas", lambda conn: pd.DataFrame({"facultad_nombre": ["Ingeniería"]}, index=["P1"]))
    monkeypatch.setattr(VP.MC, "cargar_o_ajustar", no_reproduce)
    monkeypatch.setattr(VP, "_filas_de_poblacion", lambda conn, pob, personas=None: (pd.DataFrame({"episodio_id": [1]}), None))
    with pytest.raises(MC.ReproduccionFallida, match="exceeds the tolerance"):
        VP.construir(None, tmp_path)
    assert not (tmp_path / "vista_proyeccion.json").exists()


def test_mart_rows_are_one_per_block_and_filter_plus_meta():
    rows = MV.filas(documento())
    bloques = {b for b, _, _ in rows}
    assert bloques == {"meta", "continuidad", "eliminacion", "egreso", "umbral"}
    assert ("meta", VP.UCN) in {(b, f) for b, f, _ in rows}
    for _, _, contenido in rows:
        json.loads(contenido)
    meta = json.loads(next(c for b, f, c in rows if b == "meta"))
    assert meta["corte"] == "202610" and meta["sin_proyeccion"]["n"] == 58 and "n_min" not in meta


PT1 = {"bloque": "continuidad", "tarea": "t1", "k": 2, "modelo": "lr_acad", "cohorte": 2025}      # a T1 population for the cache tests


class ModeloFalso:
    def __init__(self):
        self.llamadas = 0

    def predecir(self, filas, sem=None):
        self.llamadas += 1
        return filas["x"].to_numpy() * 0.1


def _preparar_cache(monkeypatch, filas):
    modelo = ModeloFalso()
    verificaciones = []
    monkeypatch.setattr(VP, "_filas_de_poblacion", lambda conn, pob, personas=None: (filas["f"], None))
    monkeypatch.setattr(VP.MC, "cargar_o_ajustar", lambda conn, t, k, n, art: verificaciones.append(1) or modelo)
    return modelo, verificaciones


def test_a_changed_feature_value_with_the_same_ids_is_a_cache_miss(tmp_path, monkeypatch):
    f = {"f": pd.DataFrame({"episodio_id": [1, 2], "persona_key": ["a", "b"], "cod_programa": "P1", "periodo_admision": "202510", "x": [1.0, 2.0]})}
    modelo, _ = _preparar_cache(monkeypatch, f)
    pob = PT1                                                      # t1 lr_acad
    VP._salida_modelo(None, pob, tmp_path)
    VP._salida_modelo(None, pob, tmp_path)
    assert modelo.llamadas == 1 and len(list((tmp_path / "proyeccion_cache").glob("*.npy"))) == 1
    f["f"] = f["f"].assign(x=[1.0, 2.5])                           # same ids, one feature changed
    out = VP._salida_modelo(None, pob, tmp_path)
    assert modelo.llamadas == 2 and out["salida"][1] == pytest.approx(0.25)


def test_a_cache_hit_still_runs_the_reproduction_check(tmp_path, monkeypatch):
    f = {"f": pd.DataFrame({"episodio_id": [1, 2], "persona_key": ["a", "b"], "cod_programa": "P1", "periodo_admision": "202510", "x": [1.0, 2.0]})}
    modelo, verificaciones = _preparar_cache(monkeypatch, f)
    pob = PT1
    VP._salida_modelo(None, pob, tmp_path)
    VP._salida_modelo(None, pob, tmp_path)                         # hit
    assert len(verificaciones) == 2 and modelo.llamadas == 1       # verified both times, predicted once

    def no_reproduce(conn, t, k, n, art):
        raise MC.ReproduccionFallida("max|dp|=0.5 exceeds the tolerance")

    monkeypatch.setattr(VP.MC, "cargar_o_ajustar", no_reproduce)
    with pytest.raises(MC.ReproduccionFallida):
        VP._salida_modelo(None, pob, tmp_path)                     # a hit does not bypass the gate
    assert not (tmp_path / "vista_proyeccion.json").exists()


def test_cache_key_covers_the_model_file_and_the_saved_predictions_file(tmp_path, monkeypatch):
    f = {"f": pd.DataFrame({"episodio_id": [1], "persona_key": ["a"], "cod_programa": "P1", "periodo_admision": "202510", "x": [1.0]})}
    modelo, _ = _preparar_cache(monkeypatch, f)
    pob = PT1
    VP._salida_modelo(None, pob, tmp_path)
    (tmp_path / "preds").mkdir()
    (tmp_path / "preds" / "t1_nuevas_k2.npz").write_bytes(b"saved predictions v2")        # the file it is verified against appeared / changed
    VP._salida_modelo(None, pob, tmp_path)
    assert modelo.llamadas == 2


# ------------------------------------------------------------------------------------------------ population selection
def test_population_is_selected_by_cohort_k_cut_and_current_at_that_cut_never_by_the_label(monkeypatch):
    snap = pd.DataFrame({
        "episodio_id": [1, 2, 3, 4, 5, 6], "persona_key": list("abcdef"), "k": 2, "cohorte_anio": [2025, 2025, 2025, 2025, 2024, 2025],
        "periodo_admision": ["202510"] * 4 + ["202410", "202520"], "causa": [0, 2, 1, 0, 0, 0],
        "resultado": ["censurado", "eliminacion", "egreso", "censurado", "censurado", "censurado"]})
    monkeypatch.setattr(VP.MC, "snapshot_t3", lambda conn: (snap, None))
    monkeypatch.setattr(VP.MC, "snapshot_t5", lambda conn: (snap, None))
    # cut 202520 (admission 202510): a, b, c, e current; b was eliminated in 202610 and c graduated in 202610 (so they are NOT current
    # at 202610) but they were at their cut and the model predicts exactly those events: they stay in. d was not current at the cut.
    # f (admission 202520) has its cut at 202610 and is current then. e belongs to another cohort.
    personas = {"202520": {"a", "b", "c", "e"}, "202610": {"a", "f"}}
    t5 = next(p for p in VP.POBLACIONES if p["tarea"] == "t5" and p["cohorte"] == 2025)
    filas, _ = VP._filas_de_poblacion(None, t5, personas=personas)
    assert sorted(filas["episodio_id"]) == [1, 2, 3, 6]
    t3 = next(p for p in VP.POBLACIONES if p["bloque"] == "egreso" and p["cohorte"] == 2025)       # T3 asks for who is still current at the close
    filas, _ = VP._filas_de_poblacion(None, t3, personas=personas)
    assert sorted(filas["episodio_id"]) == [1, 6]


def test_current_at_an_earlier_cut_ignores_what_happened_afterwards():
    pop, e = _unidades()                                   # 6: M 202610, E 202620; 2: E 202610
    e = pd.concat([e, pd.DataFrame([(2, "202520", 0, "M")], columns=["episodio_id", "periodo", "orden_canonico", "cod_estado"]).assign(
        es_correccion_sistema=False)], ignore_index=True)
    a = VP.seleccionar_actuales(pop, e, pd.DataFrame(columns=["episodio_id", "periodo"]), titulados={}, corte="202520")
    assert sorted(a["episodio_id"]) == [2, 4]              # 2 was enrolled in 202520 (eliminated only in 202610); 4 too
    t = VP.seleccionar_actuales(pop, e, pd.DataFrame(columns=["episodio_id", "periodo"]), titulados={2: "202610", 4: "202520"}, corte="202520")
    assert sorted(t["episodio_id"]) == [2]                 # a degree of 202610 is after that cut; a degree of 202520 is not


def test_elimination_after_the_cut_still_counts_in_the_observed_so_far():
    d = eliminacion()
    d["obs"] = True                                        # everybody eliminated in 202610, still part of the cohort of the cut
    b = VP.bloque_eliminacion(d)
    assert b["n"] == 55 and b["observados_hasta_hoy"] == 55


def test_population_excludes_rows_whose_cut_is_not_closed(monkeypatch):
    snap = pd.DataFrame({"episodio_id": [1, 2], "persona_key": ["a", "b"], "k": 1, "cohorte_anio": 2026,
                         "periodo_corte": ["202610", "202620"], "estado_muestra": ["censurada", "censurada"]})
    monkeypatch.setattr(VP.MC, "snapshot_t1", lambda conn: snap)
    filas, _ = VP._filas_de_poblacion(None, VP.POBLACIONES[0], personas={"202610": {"a", "b"}, "202620": {"a", "b"}})
    assert list(filas["episodio_id"]) == [1]


def test_benefit_model_rows_without_load_history_are_counted_in_each_entry():
    d = pd.concat([poblacion(1, 40, 2026, 1, "cb_ben_pit", "202610", "202710", 0.9),
                   poblacion(1000, 30, 2025, 2, "lr_acad", "202520", "202620", 0.7)], ignore_index=True)
    d["sin_hist"] = np.where(d["modelo"] == "cb_ben_pit", np.arange(len(d)) < 12, np.nan)
    c = {e["modelo"]["modelo"]: e for e in VP.bloque_continuidad(d)["por_cohorte"]}
    assert c["cb_ben_pit"]["sin_historial_beneficios"] == 12 and "sin_historial_beneficios" not in c["lr_acad"]
    d["sin_hist"] = np.where(d["modelo"] == "cb_ben_pit", np.arange(len(d)) < 4, np.nan)
    assert VP.bloque_continuidad(d)["por_cohorte"][0]["sin_historial_beneficios"] == 4         # 1-9: exact


# ------------------------------------------------------------------------------------------------ program filter and model behind each block
PROGRAMAS = pd.DataFrame({"nombre_programa": ["Uno", "Dos"], "facultad_nombre": ["Ingeniería", "Salud"]},
                         index=pd.Index(["P1", "P2"], name="cod_programa"))


def _con_programa(d, cod_por_fila):
    """Splits a population in two programs of two faculties (P1 Ingeniería, P2 Salud) by the row position."""
    cod = np.where(np.arange(len(d)) % cod_por_fila == 0, "P2", "P1")
    return d.assign(cod_programa=cod, facultad=np.where(cod == "P2", "Salud", "Ingeniería"))


def _documento_programas():
    pob = {"continuidad": pd.concat([poblacion(5000, 40, 2026, 1, "cb_ben_pit", "202610", "202710", 0.9),
                                     poblacion(6000, 20, 2025, 2, "lr_acad", "202520", "202620", 0.7)], ignore_index=True),
           "eliminacion": eliminacion(),
           "egreso": poblacion(7000, 40, 2026, 0, "dt_lr_adm", "202610", "202820", 0.0, p2=0.05)}
    pob = {b: _con_programa(d, 20) for b, d in pob.items()}
    pob["continuidad"].loc[pob["continuidad"].index[-1], "cod_programa"] = "P2"
    intentos, actuales, _ = intentos_y_actuales()
    return VP.construir_documento(actuales, intentos, pob, programas=PROGRAMAS)


def test_every_block_is_published_per_program_in_the_projection():
    d = _documento_programas()
    for bloque in VP.BLOQUES:
        assert "P1" in d[bloque], bloque                                  # P1 is in every population and in the current students
    for bloque in ("continuidad", "eliminacion", "egreso"):
        assert "P2" in d[bloque] and d[bloque]["P2"]["n"] < d[bloque][VP.UCN]["n"]
    assert d["umbral"]["P1"]["n"] == 58 and "P2" not in d["umbral"]       # nobody of P2 is current: no block, not an empty one
    assert d["continuidad"]["P1"]["n"] + d["continuidad"]["P2"]["n"] == d["continuidad"][VP.UCN]["n"]
    assert d["filtros"] == [VP.UCN, "Ingeniería", "Salud"]               # the existing filters do not change


def test_program_filter_carries_faculty_and_name_in_the_projection():
    d = _documento_programas()
    assert d["programas"] == [{"codigo": "P1", "nombre": "Uno", "facultad": "Ingeniería"}, {"codigo": "P2", "nombre": "Dos", "facultad": "Salud"}]
    assert "programas" in MV.META and "modelos" in MV.META
    meta = json.loads(next(c for b, f, c in MV.filas(d) if b == "meta"))
    assert meta["programas"] == d["programas"]
    assert ("continuidad", "P2") in {(b, f) for b, f, _ in MV.filas(d)}


def test_projection_cohorts_each_declare_task_model_and_cut():
    d = _documento_programas()
    for filtro in (VP.UCN, "P1", "P2"):
        cont = {c["cohorte"]: c["modelo"] for c in d["continuidad"][filtro]["por_cohorte"]}
        assert (cont[2026]["tarea"], cont[2026]["tarea_nombre"], cont[2026]["k"], cont[2026]["modelo"]) == ("T1", "Continuidad", 1, "cb_ben_pit")
        assert (cont[2026]["corte"], cont[2026]["tipo"]) == ("1.er semestre", "proyeccion")
        assert (cont[2025]["tarea"], cont[2025]["k"], cont[2025]["modelo"], cont[2025]["corte"]) == ("T1", 2, "lr_acad", "2.º semestre")
    elim = {c["cohorte"]: c["modelo"] for c in d["eliminacion"][VP.UCN]["por_cohorte"]}
    assert [(elim[2025]["tarea"], elim[2025]["modelo"], elim[2025]["k"]), (elim[2024]["tarea"], elim[2024]["modelo"], elim[2024]["k"])] == \
        [("T5", "lr_umb", 2), ("T5", "lr_umb", 4)]
    egr = d["egreso"][VP.UCN]["por_cohorte"][0]["modelo"]
    assert (egr["tarea"], egr["modelo"], egr["k"], egr["corte"], egr["tipo"]) == ("T3", "dt_lr_adm", 0, "ingreso", "proyeccion")
    for m in (cont[2026], cont[2025], elim[2024], egr):
        assert m["modelo_nombre"] and m["tarea_nombre"] and m["particion"]


def test_projection_blocks_list_their_models_and_the_threshold_is_observed():
    d = _documento_programas()
    for bloque in ("continuidad", "eliminacion", "egreso"):
        b = d[bloque]["P1"]
        assert b["modelo"] is None and {m["modelo"] for m in b["modelos"]} == {c["modelo"]["modelo"] for c in b["por_cohorte"]}
    assert d["umbral"]["P1"]["modelo"] is None and "modelos" not in d["umbral"]["P1"]
    assert d["modelos"]["umbral"] is None and {m["modelo"] for m in d["modelos"]["continuidad"]} == {"cb_ben_pit", "lr_acad"}


# ------------------------------------------------------------------------------------------------ dispersion
def _admitidos(*admisiones, duracion=10):
    return pd.DataFrame({"episodio_id": range(1, len(admisiones) + 1), "periodo_admision": list(admisiones),
                         "duracion_nominal_sem": duracion})


def test_dispersion_counts_more_than_the_duration_plus_four_regular_semesters_since_entry():
    # corte 202610; nominal duration 10: entry 202010 -> 13 regular semesters elapsed (> 14? no), 201910 -> 15 (> 14: yes)
    adm = _admitidos("202110", "202020", "202010", "201920", "201910", "201510")
    r = VP.marcar_dispersion(adm)
    assert list(r["semestres_desde_ingreso"]) == [11, 12, 13, 14, 15, 23]
    assert list(r["dispersion"]) == [False, False, False, False, True, True]               # exactly duration + 4 is not dispersion


def test_dispersion_uses_the_programs_own_duration_and_counts_interruptions_as_elapsed_time():
    adm = pd.DataFrame({"episodio_id": [1, 2], "periodo_admision": ["201910", "201910"], "duracion_nominal_sem": [12, 10]})
    assert list(VP.marcar_dispersion(adm)["dispersion"]) == [False, True]                  # 15 semesters: not > 16, but > 14


def test_dispersion_without_a_duration_is_not_counted_and_is_reported():
    adm = pd.DataFrame({"episodio_id": [1, 2], "periodo_admision": ["201510", "201510"], "duracion_nominal_sem": [np.nan, 10]})
    r = VP.marcar_dispersion(adm)
    assert list(r["dispersion"]) == [False, True] and list(r["sin_duracion"]) == [True, False]


def test_umbral_block_carries_the_dispersion_count_with_the_same_population_and_scopes():
    intentos, actuales, _ = intentos_y_actuales()
    adm = pd.DataFrame({"episodio_id": actuales["episodio_id"], "periodo_admision": "202110", "duracion_nominal_sem": 10})
    adm.loc[adm["episodio_id"] <= 7, "periodo_admision"] = "201510"                          # 7 students far beyond duration + 2 years
    adm.loc[adm["episodio_id"] == 8, "duracion_nominal_sem"] = float("nan")
    pob = {"continuidad": poblacion(5000, 40, 2026, 1, "cb_ben_pit", "202610", "202710", 0.9), "eliminacion": eliminacion(),
           "egreso": poblacion(7000, 40, 2026, 0, "dt_lr_adm", "202610", "202820", 0.0, p2=0.05)}
    d = VP.construir_documento(actuales, intentos, pob, dispersion=VP.marcar_dispersion(adm))
    u = d["umbral"][VP.UCN]
    assert u["n"] == 58 and u["dispersion"] == 7 and u["dispersion_sin_duracion"] == 1
    assert u["en_umbral"] == 12 and "distancia" not in u                                      # the threshold keeps its name and meaning
    assert d["umbral"]["Ingeniería"]["dispersion"] == 7


def test_document_without_the_durations_has_no_dispersion_key():
    assert "dispersion" not in documento()["umbral"][VP.UCN]


def test_a_unit_without_its_own_duration_uses_the_most_frequent_one_of_its_program():
    snap = pd.DataFrame({"cod_programa": ["P1"] * 5 + ["P2"] * 2, "duracion_nominal_sem": [10, 10, 12, 10, 12, 8, 8]})
    moda = VP.duracion_modal(snap)
    assert moda["P1"] == 10 and moda["P2"] == 8
    d = pd.DataFrame({"episodio_id": [1, 2, 3, 4], "cod_programa": ["P1", "P1", "P2", "P9"], "periodo_admision": "201210",
                      "duracion_nominal_sem": [12.0, np.nan, np.nan, np.nan]})
    r = VP.completar_duracion(d, moda)
    assert list(r["duracion_nominal_sem"].iloc[:3]) == [12.0, 10.0, 8.0] and np.isnan(r["duracion_nominal_sem"].iloc[3])   # P9: unknown
    assert list(VP.marcar_dispersion(r)["sin_duracion"]) == [False, False, False, True]


# ------------------------------------------------------------------------------------------------ yearly outlook (T3) and the 2027 horizon
def salida_t3(n, adm, k, modelo="nn_gru", h1=0.02, h2=0.01, U=None, inicio=1, persona=None):
    """What ``_salida_modelo`` returns for a T3 population: base columns and the three curves ``[F1, F2, S]`` of constant hazards."""
    from models.t3_data import JMAX, cif_desde_riesgos

    U = JMAX - k if U is None else U
    c = cif_desde_riesgos(np.full((n, U), h1), np.full((n, U), h2))
    ids = np.arange(inicio, inicio + n)
    base = pd.DataFrame({"episodio_id": ids, "persona_key": [f"t{i}" for i in ids] if persona is None else persona, "cod_programa": "P1",
                         "periodo_admision": adm, "duracion_nominal": 10})
    return {"base": base, "salida": np.stack([c["F1"], c["F2"], c["S"]])}


def filas_t3(n=50, adm="202510", k=2, cohorte=2025, bloque="egreso", **kw):
    pob = {"bloque": bloque, "tarea": "t3", "k": k, "modelo": "dt_lr_adm" if k == 0 else "nn_gru", "cohorte": cohorte}
    return VP._a_filas(pob, salida_t3(n, adm, k, **kw)).assign(facultad="Ingeniería")


def test_poblaciones_continuity_uses_t1_for_the_newest_cohort_and_t3_for_the_rest():
    cont = [(p["tarea"], p["k"], p["modelo"], p["cohorte"]) for p in VP.POBLACIONES if p["bloque"] == "continuidad"]
    assert cont == [("t1", 1, "cb_ben_pit", 2026), ("t3", 2, "nn_gru", 2025), ("t3", 4, "nn_gru", 2024)]


def test_t3_rows_carry_the_yearly_outlook_conditioned_on_the_close():
    f = filas_t3(40)
    assert {"egresados_2026", "salidas_2026", "siguen_2026", "egresados_2027", "siguen_2034"} <= set(f)
    for y in range(2026, 2035):
        assert np.allclose(f[f"egresados_{y}"] + f[f"salidas_{y}"] + f[f"siguen_{y}"], 1.0)
    assert f["egresados_2035"].isna().all()                                      # slot 20 of 202510 is 203420: nothing beyond is predicted
    assert (f["egresados_2027"] > f["egresados_2026"]).all()


def test_the_egress_block_gives_each_cohort_year_by_year_and_the_counts_add_up_to_n():
    d = pd.concat([filas_t3(40, "202610", 0, 2026, inicio=1), filas_t3(30, "202510", 2, 2025, inicio=1000)], ignore_index=True)
    b = VP.bloque_egreso(d, ESC)
    por = {e["cohorte"]: e for e in b["perspectiva"]}
    assert list(por) == [2026, 2025] and por[2026]["n"] == 40 and por[2025]["n"] == 30
    assert [a["anio"] for a in por[2025]["anios"]][:2] == [2026, 2027] and por[2025]["anios"][-1]["anio"] == 2034
    assert por[2026]["anios"][-1]["anio"] == 2035                                # slot 20 of 202610 is 203520
    for e in por.values():
        for a in e["anios"]:
            tot = a["egresados"]["esperados"] + a["salidas"]["esperados"] + a["siguen"]["esperados"]
            assert tot == pytest.approx(e["n"], abs=0.15), (e["cohorte"], a["anio"])
            assert a["periodo"] == f"{a['anio']}20"
            for m in ("egresados", "salidas", "siguen"):
                assert 0 <= a[m]["lo"] <= a[m]["esperados"] <= a[m]["hi"] <= e["n"]
    assert por[2025]["modelo"]["tarea"] == "T3" and por[2025]["modelo"]["k"] == 2 and por[2025]["modelo"]["tipo"] == "proyeccion"


def test_the_egress_block_has_the_horizon_2027_with_every_cohort_inside():
    d = pd.concat([filas_t3(40, "202610", 0, 2026, inicio=1), filas_t3(30, "202510", 2, 2025, inicio=1000)], ignore_index=True)
    h = VP.bloque_egreso(d)["horizonte_2027"]
    assert h["periodo"] == "202720" and h["n"] == 70
    assert h["egresados"]["esperados"] == pytest.approx(d["egresados_2027"].sum(), abs=0.06)
    assert h["egresados"]["esperados"] + h["salidas"]["esperados"] + h["siguen"]["esperados"] == pytest.approx(70, abs=0.15)


def test_a_cohort_stops_at_the_last_year_every_student_of_it_has():
    d = filas_t3(20, "202510", 2, 2025)
    d.loc[:4, "egresados_2030"] = np.nan                                       # five of them have no prediction that far
    e = VP.bloque_egreso(d)["perspectiva"][0]
    assert e["anios"][-1]["anio"] == 2029 and e["ultimo_anio"] == 2029


def test_an_egress_block_without_yearly_columns_keeps_its_old_shape():
    b = VP.bloque_egreso(poblacion(1, 40, 2026, 0, "dt_lr_adm", "202610", "nominal_mas_2", 0.2, p2=0.4))
    assert "perspectiva" not in b and "horizonte_2027" not in b


def test_t3_continuity_is_the_probability_of_still_being_at_risk_at_the_end_of_2026():
    f = filas_t3(40, bloque="continuidad")
    assert f["p"].to_numpy() == pytest.approx(f["siguen_2026"].to_numpy()) and (f["horizonte"] == "202620").all()
    d = pd.concat([poblacion(5000, 40, 2026, 1, "cb_ben_pit", "202610", "202710", 0.9).assign(tarea="t1"), f.assign(episodio_id=f["episodio_id"] + 9000)],
                  ignore_index=True)
    b = VP.bloque_continuidad(d)
    modelos = {c["cohorte"]: c["modelo"]["tarea"] for c in b["por_cohorte"]}
    assert modelos == {2026: "T1", 2025: "T3"} and b["n"] == 80
    assert all("tarea" not in c for c in b["por_cohorte"])
    assert b["esperados"] == pytest.approx(40 * 0.9 + f["p"].sum(), abs=0.15)


def test_the_nominal_milestones_use_the_students_who_are_still_current_and_the_same_conditioning():
    from models.t3_data import cif_desde_riesgos

    c = cif_desde_riesgos(np.full((2, 18), 0.03), np.full((2, 18), 0.02))
    p, per, _ = VP.hito_egreso(c["F1"], ["202510"] * 2, np.array([10, 10]), 2, 0, causas=c)
    s0 = c["S"][:, 0]                                                           # 202610 is slot 3, u0 = 1
    assert p[0] == pytest.approx((c["F1"][0, 7] - c["F1"][0, 0]) / s0[0]) and per[0] == "202920"
    assert p[0] != pytest.approx(c["F1"][0, 7])                                 # not the plain curve from the cut: what happened in 202610 is known


def test_the_t3_populations_keep_only_who_is_current_at_the_close_of_202610(monkeypatch):
    snap = pd.DataFrame({"episodio_id": [1, 2, 3], "persona_key": list("abc"), "k": 2, "cohorte_anio": 2025, "periodo_admision": "202510",
                         "causa": 0, "resultado": "censurado"})
    monkeypatch.setattr(VP.MC, "snapshot_t3", lambda conn: (snap, None))
    personas = {"202520": {"a", "b", "c"}, "202610": {"a", "c"}}               # b was current at the cut and left in 202610
    pob = next(p for p in VP.POBLACIONES if p["bloque"] == "egreso" and p["cohorte"] == 2025)
    filas, _ = VP._filas_de_poblacion(None, pob, personas=personas)
    assert sorted(filas["episodio_id"]) == [1, 3]


def test_the_milestone_figure_is_the_yearly_outlook_of_the_year_it_falls_in():
    f = filas_t3(60, "202510", 2, 2025, h1=0.03, h2=0.02)                       # duration 10: slot 12 of 202510 is 203020
    b = VP.bloque_egreso(f)
    anio = next(a for a in b["perspectiva"][0]["anios"] if a["anio"] == 2030)
    assert b["nominal_mas_2"]["hasta"] == "203020"
    assert b["nominal_mas_2"]["esperados"] == pytest.approx(anio["egresados"]["esperados"], abs=0.06)


# ------------------------------------------------------------------------------------------------ ranges with the historical error
def test_without_scales_every_range_is_null_but_the_expected_stays():
    b = VP.bloque_continuidad(poblacion(1, 50, 2026, 1, "cb_ben_pit", "202610", "202710", 0.8))
    assert b["esperados"] == pytest.approx(40.0) and b["lo"] is None and b["hi"] is None and b["generaciones"] is None
    assert b["por_cohorte"][0]["lo"] is None and b["por_cohorte"][0]["esperados"] == pytest.approx(40.0)


def test_the_range_is_wider_than_the_sampling_one_and_does_not_move_the_point():
    d = poblacion(1, 400, 2026, 1, "cb_ben_pit", "202610", "202710", 0.8)
    b = VP.bloque_continuidad(d, ESC)
    s, lo, hi = VP.rango(d["p"].to_numpy())
    assert b["esperados"] == pytest.approx(s, abs=0.05) and b["lo"] < lo and b["hi"] > hi
    assert b["generaciones"] == 3 and b["rango_extrapolado"] is False


def test_only_a_program_adds_the_between_program_scale_and_the_extrapolation_flag_travels():
    d = poblacion(1, 400, 2026, 1, "cb_ben_pit", "202610", "202710", 0.8)
    ucn = VP.bloque_continuidad(d, EscalasFalsas(), False)
    prog = VP.bloque_continuidad(d, EscalasFalsas(), True)
    assert prog["hi"] - prog["lo"] > ucn["hi"] - ucn["lo"]
    assert VP.bloque_continuidad(d, EscalasFalsas(extrapolado=True))["rango_extrapolado"] is True
    esc = EscalasFalsas()
    VP.bloque_continuidad(d, esc, True)
    assert all(pedido[3] is True for pedido in esc.pedidos)


def test_the_sampling_only_helper_no_longer_claims_to_carry_the_calibration_error():
    assert "carries the model's calibration error" not in (VP.__doc__ or "")
    assert "does NOT carry the calibration error" in VP.rango.__doc__


def test_the_document_carries_the_scales_and_only_programs_use_the_between_program_scale():
    pob = {"continuidad": poblacion(5000, 60, 2026, 1, "cb_ben_pit", "202610", "202710", 0.9), "eliminacion": eliminacion(),
           "egreso": poblacion(7000, 40, 2026, 0, "dt_lr_adm", "202610", "202820", 0.0, p2=0.05)}
    pob = {b: _con_programa(d, 20) for b, d in pob.items()}
    intentos, actuales, _ = intentos_y_actuales()
    esc = EscalasFalsas()
    d = VP.construir_documento(actuales, intentos, pob, programas=PROGRAMAS, escalas=esc)
    assert d["error_historico"]["metodo"] == "error_historico" and d["error_historico"]["escalas"] == {"unidad": "puntos", "t3": [], "fijas": []}
    assert d["error_historico"]["cohortes"]["t3"] == [2018, 2019, 2020] and set(d["error_historico"]["alcance"]) == {"universidad_y_facultad", "programa"}
    asked = {(p[3]) for p in esc.pedidos}
    assert asked == {True, False}                                     # programs ask with the program scope, the faculty and UCN without it
    for f in ("P1", "P2"):
        ucn, prog = d["continuidad"][VP.UCN], d["continuidad"][f]
        assert prog["generaciones"] == 3 and ucn["lo"] is not None and prog["lo"] is not None


def test_a_document_without_scales_publishes_null_ranges_not_sampling_ones():
    d = documento()
    for b in ("continuidad", "eliminacion"):
        assert d[b][VP.UCN]["lo"] is None and d[b][VP.UCN]["hi"] is None
    assert d["error_historico"]["escalas"] is None


def test_the_error_history_travels_in_the_meta_row():
    assert "error_historico" in MV.META
    meta = json.loads(next(c for b, f, c in MV.filas(documento()) if b == "meta"))
    assert "error_historico" in meta


# ------------------------------------------------------------------------------------------------ adjustments of the 2024 regulation (D130)
RUTA_DORADA = Path(__file__).resolve().parents[1] / "fixtures" / "vista_proyeccion_sin_ajuste.json"


def documento_dorado(**kw):
    """The reference document: programs, historical scales and every block, built without any adjustment."""
    pob = {"continuidad": pd.concat([poblacion(5000, 40, 2026, 1, "cb_ben_pit", "202610", "202710", 0.9),
                                     poblacion(6000, 20, 2025, 2, "lr_acad", "202520", "202620", 0.7)], ignore_index=True),
           "eliminacion": eliminacion(), "egreso": poblacion(7000, 40, 2026, 0, "dt_lr_adm", "202610", "202820", 0.0, p2=0.05)}
    pob = {b: _con_programa(d, 20) for b, d in pob.items()}
    intentos, actuales, _ = intentos_y_actuales()
    return VP.construir_documento(actuales, intentos, pob, programas=PROGRAMAS, escalas=EscalasFalsas(), **kw)


def _a_json(d):
    from evaluation.grupos_facultad import sin_nan

    return json.loads(json.dumps(sin_nan(d), ensure_ascii=False, allow_nan=False, default=int))


def test_document_without_adjustments_is_identical_to_the_reference():
    ref = json.loads(RUTA_DORADA.read_text(encoding="utf-8"))
    assert _a_json(documento_dorado()) == ref
    assert _a_json(documento_dorado(ajuste=None)) == ref                          # no adjustment block: nothing is added to the document


def test_adjustment_block_is_only_added_when_given():
    info = {"celdas_adoptadas": [{"tarea": "t5", "k": 2, "causa": None}], "celdas_evaluadas": 13, "supuesto": "x"}
    d = _a_json(documento_dorado(ajuste=info))
    assert d.pop("ajuste_reglamento") == info
    assert d == json.loads(RUTA_DORADA.read_text(encoding="utf-8"))
    assert "ajuste_reglamento" in MV.META


def test_load_adjustments_keeps_only_adopted_cells_with_the_published_shift(tmp_path):
    assert VP.cargar_ajustes(tmp_path / "no_existe.json") == {}                    # a missing file means "nothing adopted"
    doc = {"version": 1, "supuesto": "s", "celdas": [
        {"tarea": "t5", "k": 2, "causa": None, "adoptado": True, "a": -0.5, "a_publicado": -0.7},
        {"tarea": "t3", "k": 2, "causa": "salida", "adoptado": True, "a": 0.2, "a_publicado": 0.25},
        {"tarea": "t1", "k": 1, "causa": None, "adoptado": False, "a": -1.0},
        {"tarea": "t4", "k": 2, "causa": None, "adoptado": False, "a": None}]}
    ruta = tmp_path / "a.json"
    ruta.write_text(json.dumps(doc), encoding="utf-8")
    assert VP.cargar_ajustes(ruta) == {("t5", 2, None): -0.7, ("t3", 2, "salida"): 0.25}
    info = VP.descripcion_ajuste(doc)
    assert info == {"celdas_adoptadas": [{"tarea": "t5", "k": 2, "causa": None}, {"tarea": "t3", "k": 2, "causa": "salida"}],
                    "celdas_evaluadas": 4, "supuesto": "s"}


def _pob(tarea, k, modelo, cohorte, bloque):
    return {"bloque": bloque, "tarea": tarea, "k": k, "modelo": modelo, "cohorte": cohorte}


def _base(n, adm="202420", inicio=1, duracion=10):
    ids = np.arange(inicio, inicio + n)
    return pd.DataFrame({"episodio_id": ids, "persona_key": [f"x{i}" for i in ids], "cod_programa": "P1", "periodo_admision": adm,
                         "duracion_nominal": float(duracion), "periodo_corte": "202520", "periodo_horizonte": "202620"})


def test_adopted_t5_shift_changes_only_that_cell_and_recomputes_its_range():
    p2, p4 = np.full(30, 0.10), np.full(25, 0.20)
    s2 = {"base": _base(30, "202410"), "salida": p2, "obs": np.zeros(30, bool)}
    s4 = {"base": _base(25, "202310", 1000), "salida": p4, "obs": np.zeros(25, bool)}
    pob2, pob4 = _pob("t5", 2, "lr_umb", 2025, "eliminacion"), _pob("t5", 4, "lr_umb", 2024, "eliminacion")
    sin = pd.concat([VP._a_filas(pob2, s2), VP._a_filas(pob4, s4)], ignore_index=True).assign(facultad="Ingeniería")
    con = pd.concat([VP._a_filas(pob2, s2, {("t5", 2, None): -1.0}), VP._a_filas(pob4, s4, {("t5", 2, None): -1.0})],
                    ignore_index=True).assign(facultad="Ingeniería")
    assert np.allclose(con.loc[con["k"] == 4, "p"], sin.loc[sin["k"] == 4, "p"])                # the other cell is untouched
    assert np.allclose(con.loc[con["k"] == 2, "p"], VP.aplicar_ajuste_binario(p2, -1.0)) and (con.loc[con["k"] == 2, "p"] < 0.10).all()
    b_sin, b_con = VP.bloque_eliminacion(sin, ESC), VP.bloque_eliminacion(con, ESC)
    c_sin = {c["k"]: c for c in b_sin["por_cohorte"]}
    c_con = {c["k"]: c for c in b_con["por_cohorte"]}
    assert c_con[4] == c_sin[4] and c_con[2]["esperados"] < c_sin[2]["esperados"]
    esperado = EH.combinar([EH.componente(VP.aplicar_ajuste_binario(p2, -1.0), ESC.esc, False)])
    assert (c_con[2]["lo"], c_con[2]["hi"]) == (round(esperado["lo"], 1), round(esperado["hi"], 1))      # range from the SHIFTED probabilities


def test_adopted_t1_shift_moves_the_probability_of_not_continuing_and_the_continuity_follows():
    s = {"base": _base(20, "202610"), "salida": np.full(20, 0.10)}
    pob = _pob("t1", 1, "cb_ben_pit", 2026, "continuidad")
    sin, con = VP._a_filas(pob, s), VP._a_filas(pob, s, {("t1", 1, None): -1.0})
    assert np.allclose(sin["p"], 0.90) and np.allclose(con["p"], 1.0 - VP.aplicar_ajuste_binario(np.full(20, 0.10), -1.0)) and (con["p"] > sin["p"]).all()
    assert VP._a_filas(pob, s, {("t5", 2, None): -1.0})["p"].equals(sin["p"])               # another cell's shift never reaches it


def _cifs(n, U=18, seed=0):
    rng = np.random.default_rng(seed)
    h1, h2 = rng.uniform(.005, .05, (n, U)), rng.uniform(.01, .08, (n, U))
    from models.t3_data import cif_desde_riesgos

    c = cif_desde_riesgos(h1, h2)
    return np.stack([c["F1"], c["F2"], c["S"]])


def test_adopted_t3_shift_keeps_graduated_left_and_still_studying_adding_to_one():
    b = _base(40, "202420", duracion=10)
    s = {"base": b, "salida": _cifs(40)}
    pob = _pob("t3", 2, "nn_gru", 2025, "egreso")
    sin = VP._a_filas(pob, s)
    solo_salida = VP._a_filas(pob, s, {("t3", 2, "salida"): -0.7})
    ambas = VP._a_filas(pob, s, {("t3", 2, "salida"): -0.7, ("t3", 2, "egreso"): 0.4})
    for d in (sin, solo_salida, ambas):
        for a in VP.ANIOS:
            if f"egresados_{a}" in d and d[f"egresados_{a}"].notna().all():
                assert np.allclose(d[f"egresados_{a}"] + d[f"salidas_{a}"] + d[f"siguen_{a}"], 1.0)
    a = VP.ANIOS[1]
    assert (solo_salida[f"salidas_{a}"] < sin[f"salidas_{a}"]).all() and (ambas[f"egresados_{a}"] > sin[f"egresados_{a}"]).all()
    assert (solo_salida["p_nominal"].notna() == sin["p_nominal"].notna()).all()
    solo_otro_k = VP._a_filas(pob, s, {("t3", 4, "salida"): -0.7})
    pd.testing.assert_frame_equal(solo_otro_k, sin)                                           # a shift of another k never reaches this cell
