"""Admission-vacancy simulator: applicant pool, enrollment rates, steps and validation (aggregates only; synthetic frames)."""
import numpy as np
import pandas as pd
import pytest

from evaluation import simulador_vacantes as SV

PER = "202610"


def via_fila(i, persona, prog, via="LS", pond=600.0, mat="N", year=PER, **extra):
    base = {"postulacion_via_id": i, "year_admision": year, "persona_key": persona, "cod_carrera": prog, "cod_admision": via,
            "preferencia": "1", "matricula": mat, "puntaje_leng": 500.0 + i, "puntaje_mat": 520.0 + i, "puntaje_ciencias": 480.0,
            "puntaje_historia": 490.0, "puntaje_nem": 550.0, "puntaje_ranking": 560.0, "notas_em": 6.0, "ponderado": pond,
            "tipo_colegio": "H1-Humanista", "depend_colegio": "2-Particular subvencionado", "region_colegio": "REGION"}
    base.update(extra)
    return base


def frame(*filas):
    return pd.DataFrame(list(filas))


def mats(*filas):
    cols = ["persona_key", "cod_programa", "periodo_admision", "episodio_id", "cod_admision", "ponderado"]
    return pd.DataFrame(list(filas), columns=cols)


# ------------------------------------------------------------------------------------------------------ Task 1: pool
def test_pool_counts_applicant_once_with_max_score():
    via = frame(via_fila(1, "A", "P", "LS", 600.0), via_fila(2, "A", "P", "LE", 650.0))
    pool = SV.pool_postulantes(via, mats())
    assert len(pool) == 1 and pool.iloc[0]["ponderado"] == 650.0 and pool.iloc[0]["rango"] == 1


def test_pool_excludes_enrolled_in_same_program():
    via = frame(via_fila(1, "A", "P", pond=700.0), via_fila(2, "B", "P", pond=650.0), via_fila(3, "A", "Q", pond=700.0))
    pool = SV.pool_postulantes(via, mats(("A", "P", PER, 10, "LS", 700.0)))
    assert set(zip(pool["cod_programa"], pool["persona_key"])) == {("P", "B"), ("Q", "A")}


def test_pool_flags_enrolled_in_other_ucn_program():
    via = frame(via_fila(1, "A", "P", pond=700.0), via_fila(2, "B", "P", pond=650.0))
    pool = SV.pool_postulantes(via, mats(("A", "Q", PER, 11, "LS", 700.0)))
    a = pool.loc[pool["persona_key"] == "A"].iloc[0]
    b = pool.loc[pool["persona_key"] == "B"].iloc[0]
    assert bool(a["otra_carrera_ucn"]) is True and bool(b["otra_carrera_ucn"]) is False and len(pool) == 2


def test_pool_only_regular_routes():
    via = frame(via_fila(1, "A", "P", "PC", 700.0), via_fila(2, "B", "P", "LE", 600.0))
    pool = SV.pool_postulantes(via, mats())
    assert list(pool["persona_key"]) == ["B"]


def test_pool_is_ranked_by_score_desc_within_program_and_ignores_other_years():
    via = frame(via_fila(1, "A", "P", pond=600.0), via_fila(2, "B", "P", pond=700.0), via_fila(3, "C", "P", pond=650.0),
                via_fila(4, "D", "P", pond=900.0, year="202510"), via_fila(5, "E", "Q", pond=500.0))
    pool = SV.pool_postulantes(via, mats())
    p = pool.loc[pool["cod_programa"] == "P"]
    assert list(p["persona_key"]) == ["B", "C", "A"] and list(p["rango"]) == [1, 2, 3]
    assert pool.loc[pool["cod_programa"] == "Q", "rango"].tolist() == [1]


def test_pool_rescales_the_weighted_score_like_the_snapshot():
    via = frame(via_fila(1, "A", "P", pond=6000.0), via_fila(2, "B", "P", pond=650.0))
    pool = SV.pool_postulantes(via, mats())
    assert pool.set_index("persona_key").loc["A", "ponderado"] == pytest.approx(600.0)


def test_pool_drops_applicants_without_a_score():
    via = frame(via_fila(1, "A", "P", pond=0.0), via_fila(2, "B", "P", pond=650.0))
    assert list(SV.pool_postulantes(via, mats())["persona_key"]) == ["B"]


def test_retirables_lowest_score_first_and_regular_routes_only():
    m = mats(("A", "P", PER, 1, "LS", 700.0), ("B", "P", PER, 2, "LE", 610.0), ("C", "P", PER, 3, "LS", 650.0),
             ("D", "P", PER, 4, "PC", 300.0), ("E", "P", "202510", 5, "LS", 100.0), ("F", "Q", PER, 6, "LS", 500.0))
    r = SV.retirables(m)
    p = r.loc[r["cod_programa"] == "P"]
    assert list(p["episodio_id"]) == [2, 3, 1] and list(p["orden"]) == [1, 2, 3]
    assert list(r.loc[r["cod_programa"] == "Q", "episodio_id"]) == [6]


def test_retirables_without_a_score_go_last():
    m = mats(("A", "P", PER, 1, "LS", np.nan), ("B", "P", PER, 2, "LS", 610.0))
    assert list(SV.retirables(m)["episodio_id"]) == [2, 1]


# ------------------------------------------------------------------------------------------------------ Task 1: model rows
def snap_k0(prog="P", n=4):
    d = pd.DataFrame({"episodio_id": range(n), "cod_programa": prog, "periodo_admision": PER, "k": 0, "duracion_nominal": 10.0,
                      "creditos_malla_total": 300.0, "malla_conocida": True, "trayectoria_plan_comun": False,
                      "especialidad_conocida_al_corte": False, "sede": "1", "via_clase": "regular", "cod_admision": "LS"})
    d.loc[0, "duracion_nominal"] = 12.0                     # the mode wins
    d.loc[0, "sede"] = "2"
    return d


def test_model_rows_match_snapshot_for_enrolled():
    from pipelines.snapshots import features as F

    via = frame(*[via_fila(i + 1, f"A{i}", "P", "LS", 560.0 + 10 * i, "Y" if i < 3 else "N", year=PER) for i in range(5)],
                *[via_fila(100 + i, f"Z{i}", "P", "LS", 500.0 + 20 * i, "N", year="202510") for i in range(3)])
    pop = pd.DataFrame({"episodio_id": [0, 1, 2], "persona_key": ["A0", "A1", "A2"], "cod_programa": "P",
                        "periodo_admision": PER, "cod_admision": "LS"})
    esperado = F.features_admision(pop, via).set_index("episodio_id")
    pool = pd.DataFrame({"cod_programa": "P", "persona_key": ["A0", "A1", "A2"], "postulacion_via_id": [1, 2, 3]})
    filas = SV.filas_modelo(pool, via, snap_k0(), cod_admision_fijo=None)
    assert len(filas) == 3
    filas = filas.set_index("persona_key")
    for i, persona in enumerate(["A0", "A1", "A2"]):
        for col in SV.MM_COLS + ["preferencia", "tipo_colegio", "depend_colegio", "prueba_admision"]:
            a, b = filas.loc[persona, col], esperado.loc[i, col]
            assert (pd.isna(a) and pd.isna(b)) or a == pytest.approx(b) if isinstance(b, float) else a == b, col
        assert bool(filas.loc[persona, "con_postulacion"]) is True
    assert (filas["duracion_nominal"] == 10.0).all() and (filas["sede"] == "1").all() and (filas["via_clase"] == "regular").all()
    assert (filas["cod_admision"] == "LS").all()


def test_model_rows_use_the_regular_route_by_default_and_drop_programs_without_facts():
    via = frame(via_fila(1, "A", "P", "LE", 600.0), via_fila(2, "B", "X", "LS", 640.0), via_fila(3, "C", "P", "LS", 620.0))
    pool = pd.DataFrame({"cod_programa": ["P", "X", "P"], "persona_key": ["A", "B", "C"], "postulacion_via_id": [1, 2, 3]})
    filas = SV.filas_modelo(pool, via, snap_k0())
    assert set(filas["persona_key"]) == {"A", "C"} and (filas["cod_admision"] == "LS").all()


# ------------------------------------------------------------------------------------------------------ Task 2: acceptance rate of the waiting list (rule of 02-12-2026)
def programas_df(**fac):
    return pd.DataFrame({"facultad_nombre": list(fac.values())}, index=list(fac.keys()))


def historia_p(year="202610", prog="P", prefijo="x"):
    """LS enrolled L1, L2; waiting list E1..E6 (680 .. 630) where E2 (670) and E5 (640) enrolled: the lowest LE enrollee is 640, so the region is E1..E5."""
    filas = [via_fila(1, f"{prefijo}L1", prog, "LS", 700.0, "Y", year=year), via_fila(2, f"{prefijo}L2", prog, "LS", 690.0, "Y", year=year)]
    for i, (pond, mat) in enumerate([(680, "N"), (670, "Y"), (660, "N"), (650, "N"), (640, "Y"), (630, "N")]):
        filas.append(via_fila(10 + i, f"{prefijo}E{i + 1}", prog, "LE", float(pond), mat, year=year))
    return filas


@pytest.fixture
def pequeno(monkeypatch):
    monkeypatch.setattr(SV, "MIN_FILAS", 2)


def fila_nivel(t, nivel, clave):
    return t.loc[(t["nivel"] == nivel) & (t["clave"] == clave)].iloc[0]


def test_acceptance_rate_on_a_synthetic_year(pequeno):
    t = SV.tasa_aceptacion(frame(*historia_p()), programas_df(P="F1"), anios=("2026",))
    assert list(t.columns) == ["nivel", "clave", "filas", "matriculados", "tasa"]
    p = fila_nivel(t, "programa", "P")
    assert p["filas"] == 5 and p["matriculados"] == 2 and p["tasa"] == pytest.approx(0.4)          # E1..E5; E6 is below the last enrollee, LS rows do not count
    assert set(t["nivel"]) == {"programa", "facultad", "ucn"}
    assert fila_nivel(t, "facultad", "F1")["tasa"] == pytest.approx(0.4) and fila_nivel(t, "ucn", "UCN")["filas"] == 5


def test_rates_are_pooled_over_the_years_and_other_years_are_ignored(pequeno):
    via = frame(*historia_p("202610", "P", "a"), *historia_p("202510", "P", "b"), *historia_p("202210", "P", "c"))
    p = fila_nivel(SV.tasa_aceptacion(via, programas_df(P="F1"), anios=("2025", "2026")), "programa", "P")
    assert p["filas"] == 10 and p["matriculados"] == 4


def test_the_last_enrollee_is_taken_year_by_year(pequeno):
    otro = [via_fila(70, "yE1", "P", "LE", 600.0, "Y", year="202510"), via_fila(71, "yE2", "P", "LE", 590.0, "N", year="202510")]
    p = fila_nivel(SV.tasa_aceptacion(frame(*historia_p(), *otro), programas_df(P="F1"), anios=("2025", "2026")), "programa", "P")
    assert p["filas"] == 5 + 1 and p["matriculados"] == 3                                           # 2025: only the row of the enrollee itself reaches 600


def test_falls_back_to_the_faculty_when_the_program_has_few_rows(monkeypatch):
    monkeypatch.setattr(SV, "MIN_FILAS", 6)
    q = [via_fila(80, "qE1", "Q", "LE", 680.0, "Y")]
    t = SV.tasa_aceptacion(frame(*historia_p(), *q), programas_df(P="F1", Q="F1"), anios=("2026",))
    tasa, nivel = SV.aceptacion_para(t, "P", "F1")
    assert nivel == "facultad" and tasa == pytest.approx(3 / 6)                                      # P alone has 5 rows (below 6); the faculty has 6


def test_a_program_with_no_waiting_list_enrollee_uses_faculty_then_ucn(pequeno):
    sin_le = [via_fila(50, "S1", "Z", "LS", 700.0, "Y"), via_fila(51, "S2", "Z", "LE", 650.0, "N")]
    t = SV.tasa_aceptacion(frame(*historia_p(), *sin_le), programas_df(P="F1", Z="F1"), anios=("2026",))
    assert not ((t["nivel"] == "programa") & (t["clave"] == "Z")).any()
    assert SV.aceptacion_para(t, "Z", "F1") == (pytest.approx(0.4), "facultad")
    assert SV.aceptacion_para(t, "Z", "Sin facultad conocida") == (pytest.approx(0.4), "ucn")


def test_the_program_level_is_used_when_it_has_enough_rows(pequeno):
    t = SV.tasa_aceptacion(frame(*historia_p()), programas_df(P="F1"), anios=("2026",))
    assert SV.aceptacion_para(t, "P", "F1") == (pytest.approx(0.4), "programa")


def test_largest_called_region_of_a_program_over_the_years():
    via = frame(*historia_p("202610", "P", "a"), *historia_p("202510", "P", "b")[:5])             # 2025: LE rows E1..E3, enrollee E2 -> region E1, E2
    m = SV.region_le_maxima(via, anios=("2025", "2026"))
    assert m["P"] == 5


# ------------------------------------------------------------------------------------------------------ Task 2b: filling a step
def colegios(n):
    return np.array(["H1"] * n, dtype=object)


def llenado(n, tasa=0.4, region_max=200, otra=None, ponderado=None, causas=None):
    return SV.Personas.de_llenado(curvas(n) if causas is None else causas, tasa, np.linspace(700, 600, n) if ponderado is None else ponderado, colegios(n),
                                  np.zeros(n, dtype=bool) if otra is None else otra, region_max=region_max)


def test_filling_gives_each_applicant_the_rate_and_splits_the_one_that_crosses_a_step():
    W = SV.pesos_de_llenado(100, 0.4)
    assert W.shape == (6, 100)
    assert np.allclose(W.sum(axis=1), 5.0) and np.isclose(W.sum(), 30.0)                            # six steps of 5, filled
    assert np.allclose(W[0, :12], 0.4) and np.isclose(W[0, 12], 0.2) and np.isclose(W[1, 12], 0.2)  # applicant 13 straddles the first two steps (4.8 .. 5.2)
    assert np.allclose(W.sum(axis=0)[:75], 0.4) and np.allclose(W.sum(axis=0)[75:], 0.0)           # nobody weighs more than the rate; 75 applicants fill 30


def test_filling_with_rate_one_is_the_plain_blocks_of_five():
    W = SV.pesos_de_llenado(40, 1.0)
    assert np.allclose(W[1], np.r_[np.zeros(5), np.ones(5), np.zeros(30)])


def test_filling_stops_where_the_pool_runs_out():
    W = SV.pesos_de_llenado(10, 0.4)                                                                # only 4 people-equivalents exist
    assert np.isclose(W[0].sum(), 4.0) and np.allclose(W[1:], 0.0)


def test_a_step_that_fills_reports_nothing_unfilled_and_one_that_does_not_reports_the_rest():
    t = SV.tramos_programa(10, llenado(10), None, EscalasFalsas(ESCALA))
    assert [x["delta"] for x in t] == [5]                                                            # the steps with no weight at all are dropped
    assert t[0]["vacantes_sin_llenar"] == pytest.approx(1.0) and t[0]["n"] == pytest.approx(4.0)
    t = SV.tramos_programa(10, llenado(100), None, EscalasFalsas(ESCALA))
    assert [x["delta"] for x in t] == [5, 10, 15, 20, 25, 30] and all(x["vacantes_sin_llenar"] == pytest.approx(0.0, abs=1e-9) for x in t)
    assert all(x["n"] == pytest.approx(5.0) for x in t)


def test_extrapolation_is_flagged_when_a_step_needs_more_applicants_than_the_largest_called_region():
    t = SV.tramos_programa(10, llenado(100, region_max=30), None, EscalasFalsas(ESCALA))
    assert [x["extrapolado"] for x in t] == [False, False, True, True, True, True]                  # step 3 reaches applicant 31 or more, past 30


def test_filled_steps_add_the_weighted_expected_change():
    c = curvas(100)
    t = SV.tramos_programa(10, llenado(100, causas=c), None, EscalasFalsas(ESCALA))
    W = SV.pesos_de_llenado(100, 0.4)
    for j, paso in enumerate(t):
        a = {x["anio"]: x for x in paso["anios"]}[2027]
        assert a["siguen"]["esperado"] == pytest.approx(float((W[j] * c["S"][:, 1]).sum()))
    suma_f = sum({x["anio"]: x for x in p["anios"]}[2027]["egresados"]["esperado"] for p in t)
    assert suma_f == pytest.approx(float((W.sum(axis=0) * c["F1"][:, 1]).sum()))                    # an applicant split between two steps contributes the fraction to each


def test_profile_is_cumulative_weighted_and_hidden_below_ten_effective_people():
    pond = np.linspace(700, 600, 100)
    t = SV.tramos_programa(10, llenado(100, ponderado=pond), None, EscalasFalsas(ESCALA))
    assert t[0]["perfil"] is None and t[1]["perfil"] is not None
    W = SV.pesos_de_llenado(100, 0.4)[:2].sum(axis=0)
    assert t[1]["perfil"]["ponderado_medio"] == pytest.approx(float((W * pond).sum() / W.sum()), abs=1e-3)
    assert t[1]["perfil"]["tipo_colegio"] == {"H1": pytest.approx(1.0)}


def test_transfers_are_counted_with_their_weight():
    otra = np.zeros(100, dtype=bool)
    otra[:5] = True
    t = SV.tramos_programa(10, llenado(100, otra=otra), None, EscalasFalsas(ESCALA))
    assert t[0]["n_traslado"] == pytest.approx(2.0)                                                  # five applicants at weight 0.4


# ------------------------------------------------------------------------------------------------------ Task 3: steps per program
def curvas(n, h1=0.01, h2=0.02, U=20):
    from models.t3_data import cif_desde_riesgos

    return cif_desde_riesgos(np.full((n, U), h1), np.full((n, U), h2))


def personas(n, peso=1.0, causas=None, otra=None, extrapolado=None, ponderado=None, colegio="H1"):
    return SV.Personas.por_bloques(peso=np.full(n, peso) if np.isscalar(peso) else np.asarray(peso, dtype="float64"),
                       extrapolado=np.zeros(n, dtype=bool) if extrapolado is None else np.asarray(extrapolado, dtype=bool),
                       otra=np.zeros(n, dtype=bool) if otra is None else np.asarray(otra, dtype=bool),
                       ponderado=np.linspace(700, 600, n) if ponderado is None else np.asarray(ponderado, dtype="float64"),
                       colegio=np.array([colegio] * n, dtype=object), causas=curvas(n) if causas is None else causas)


class EscalasFalsas:
    """Stands in for ``error_historico.Escalas``: one fixed scale for every cell (or none)."""

    def __init__(self, escala=None):
        self.escala = escala
        self.llamadas = []

    def t3(self, k, cantidad, u0, u):
        self.llamadas.append((k, cantidad, u0, u))
        return self.escala


ESCALA = {"r": 0.02, "r_g": 0.03, "m": 2, "cohortes": [2019, 2020], "extrapolado": False}


def test_calendar_year_to_semesters_after_entry():
    assert SV.u_de_anio(2027) == 2 and SV.u_de_anio(2030) == 8 and SV.u_de_anio(2036) == 20


def test_years_stop_at_nominal_plus_two_years_and_never_pass_the_model_grid():
    assert [a for a, _ in SV.anios_simulados(10)] == list(range(2027, 2034))                    # u <= 14
    assert [u for _, u in SV.anios_simulados(10)][-1] == 14
    assert [a for a, _ in SV.anios_simulados(20)] == list(range(2027, 2037))                    # capped at u = 20
    assert SV.anios_simulados(1) == [(2027, 2), (2028, 4)]                                      # u <= 5


def test_positive_step_is_weighted_and_adds_with_a_plus_sign():
    pos = personas(5, peso=[0.5, 0.5, 1.0, 1.0, 0.2])
    t = SV.tramos_programa(10, pos, None, EscalasFalsas(ESCALA))
    assert [x["delta"] for x in t] == [5]
    a = {x["anio"]: x for x in t[0]["anios"]}[2027]                                              # u = 2 -> column 1
    c = curvas(5)
    w = np.array([0.5, 0.5, 1.0, 1.0, 0.2])
    assert a["egresados"]["esperado"] == pytest.approx(float((w * c["F1"][:, 1]).sum()))
    assert a["salidas"]["esperado"] == pytest.approx(float((w * c["F2"][:, 1]).sum()))
    assert a["siguen"]["esperado"] == pytest.approx(float((w * c["S"][:, 1]).sum()))
    q = w * c["F2"][:, 1]
    assert a["salidas"]["var_muestreo"] == pytest.approx(float((q * (1 - q)).sum()))


def test_negative_step_removes_with_weight_one_and_a_minus_sign():
    neg = personas(5, peso=1.0)
    t = SV.tramos_programa(10, None, neg, EscalasFalsas(ESCALA))
    assert [x["delta"] for x in t] == [-5]
    a = {x["anio"]: x for x in t[0]["anios"]}[2030]                                              # u = 8 -> column 7
    c = curvas(5)
    assert a["siguen"]["esperado"] == pytest.approx(-float(c["S"][:, 7].sum()))
    assert a["siguen"]["var_muestreo"] > 0
    assert t[0]["n_traslado"] == 0 and t[0]["extrapolado"] is False


def test_steps_are_increments_of_five_people_each():
    pos = personas(12)
    t = SV.tramos_programa(10, pos, None, EscalasFalsas(ESCALA))
    assert [x["delta"] for x in t] == [5, 10] and all(x["n"] == 5 for x in t)               # the last 2 people do not make a step
    a1, a2 = ({y["anio"]: y for y in x["anios"]}[2027] for x in t)
    one = personas(12)
    assert a1["siguen"]["esperado"] == pytest.approx(float(curvas(12)["S"][:5, 1].sum()))
    assert a2["siguen"]["esperado"] == pytest.approx(float(curvas(12)["S"][5:10, 1].sum()))


def test_a_four_person_pool_gives_no_positive_step():
    assert SV.tramos_programa(10, personas(4), None, EscalasFalsas(ESCALA)) == []


def test_never_more_than_six_steps_per_side():
    t = SV.tramos_programa(10, personas(50), personas(50), EscalasFalsas(ESCALA))
    assert [x["delta"] for x in t if x["delta"] > 0] == [5, 10, 15, 20, 25, 30]
    assert [x["delta"] for x in t if x["delta"] < 0] == [-5, -10, -15, -20, -25, -30]


def test_a_reduction_stops_at_the_enrollees_that_exist_never_below_zero():
    t = SV.tramos_programa(10, None, personas(20), EscalasFalsas(ESCALA))
    assert [x["delta"] for x in t] == [-5, -10, -15, -20]


def test_missing_scale_gives_no_range_not_zero():
    t = SV.tramos_programa(10, personas(5), None, EscalasFalsas(None))
    a = t[0]["anios"][0]["siguen"]
    assert a["semiancho"] is None and a["sin_rango"] is True and a["rango_extrapolado"] is False and a["var_muestreo"] > 0


def test_half_width_is_the_program_scale_times_the_effective_n():
    from evaluation import error_historico as EH

    pos = personas(5, peso=[0.5, 0.5, 1.0, 1.0, 0.2])
    esc = EscalasFalsas({**ESCALA, "extrapolado": True})
    t = SV.tramos_programa(10, pos, None, esc)
    a = t[0]["anios"][0]["egresados"]
    esperado = EH.t_cuantil(2) * float(np.hypot(0.02, 0.03)) * 3.2
    assert a["semiancho"] == pytest.approx(esperado) and a["sin_rango"] is False and a["rango_extrapolado"] is True
    assert (0, "egreso", 0, 2) in esc.llamadas                                                   # conditioning point u0 = 0, lead u = 2


def test_transfers_and_extrapolation_are_counted_per_step():
    pos = personas(10, otra=[1, 1, 0, 0, 0, 0, 0, 0, 0, 1], extrapolado=[0, 0, 0, 0, 0, 0, 0, 0, 1, 0])
    t = SV.tramos_programa(10, pos, None, EscalasFalsas(ESCALA))
    assert [x["n_traslado"] for x in t] == [2, 1] and [x["extrapolado"] for x in t] == [False, True]


def test_the_profile_is_hidden_for_five_people_and_cumulative_from_ten():
    pos = personas(10, ponderado=[700, 690, 680, 670, 660, 650, 640, 630, 620, 610], colegio="H1")
    pos.colegio[:3] = "T1"
    t = SV.tramos_programa(10, pos, None, EscalasFalsas(ESCALA))
    assert t[0]["perfil"] is None
    assert t[1]["perfil"]["ponderado_medio"] == pytest.approx(655.0)
    assert t[1]["perfil"]["tipo_colegio"] == {"H1": pytest.approx(0.7), "T1": pytest.approx(0.3)}


def test_adopted_exit_shift_keeps_the_three_quantities_adding_up_to_the_effective_n():
    ajustada = SV.ajustar_causas(curvas(6), {("t3", 0, "salida"): 0.4})
    assert np.allclose(ajustada["F1"] + ajustada["F2"] + ajustada["S"], 1.0)
    assert not np.allclose(ajustada["F2"], curvas(6)["F2"])                                      # the shift did move the exits
    pos = personas(6, peso=[0.9, 0.4, 0.7, 0.3, 0.8, 0.5], causas=ajustada)
    t = SV.tramos_programa(10, pos, None, EscalasFalsas(ESCALA))
    for a in t[0]["anios"]:
        suma = a["egresados"]["esperado"] + a["salidas"]["esperado"] + a["siguen"]["esperado"]
        assert suma == pytest.approx(0.9 + 0.4 + 0.7 + 0.3 + 0.8, abs=1e-9)


# ------------------------------------------------------------------------------------------------------ Task 4: validation on marginal admits
def historia_sintetica(n=40, seg=20, h1=0.01, h2=0.02, programa="P", y_egreso=0.0):
    c = curvas(n, h1, h2)
    tiempo = np.full(n, 20)
    causa = np.zeros(n, dtype=int)
    causa[: int(round(y_egreso * n))] = 1                                   # graduated early: observed graduates
    tiempo[: int(round(y_egreso * n))] = 8
    d = pd.DataFrame({"programa": programa, "tiempo": tiempo, "causa": causa, "seguimiento": seg})
    return d, c


def test_cells_compare_expected_and_observed_per_program_and_in_total():
    d, c = historia_sintetica(n=40, y_egreso=0.5)
    celdas = SV.celdas_validacion(d, c, EscalasFalsas(ESCALA), horizontes=(8,))
    egreso = [x for x in celdas if x["cantidad"] == "egreso"]
    assert {x["programa"] for x in egreso} == {"P", "TOTAL"}
    p = next(x for x in egreso if x["programa"] == "P")
    assert p["n"] == 40 and p["observado"] == 20 and p["esperado"] == pytest.approx(float(c["F1"][:, 7].sum()))


def test_follow_up_censoring_leaves_out_people_not_followed_to_the_horizon():
    d, c = historia_sintetica(n=40, seg=10)
    celdas = SV.celdas_validacion(d, c, EscalasFalsas(ESCALA), horizontes=(8, 12))
    assert {x["u"] for x in celdas} == {8}                                  # nobody was followed to u = 12
    d.loc[:9, "seguimiento"] = 20                                          # 10 people are: below the minimum of 30
    assert SV.celdas_validacion(d, c, EscalasFalsas(ESCALA), horizontes=(12,)) == []


def test_a_cell_without_a_scale_is_not_evaluated_and_never_counts_as_outside():
    d, c = historia_sintetica(n=40, y_egreso=0.9)
    celdas = SV.celdas_validacion(d, c, EscalasFalsas(None), horizontes=(8,))
    assert all(x["lo"] is None and x["dentro"] is None for x in celdas)
    assert SV.aviso_desde_celdas(celdas) == {"celdas_evaluadas": 0, "celdas_fuera": 0, "pct_fuera": None, "aviso": False}


def test_warning_fires_when_more_than_half_of_the_program_cells_fall_outside():
    d, c = historia_sintetica(n=40, y_egreso=0.9)                          # observed graduates far above the 1 % expected
    fuera = SV.celdas_validacion(d, c, EscalasFalsas({"r": 0.0001, "r_g": 0.0, "m": 2, "cohortes": [1, 2], "extrapolado": False}), horizontes=(8, 12))
    aviso = SV.aviso_desde_celdas(fuera)
    assert aviso["aviso"] is True and aviso["celdas_fuera"] > aviso["celdas_evaluadas"] / 2
    dentro = SV.celdas_validacion(d, c, EscalasFalsas({"r": 5.0, "r_g": 5.0, "m": 2, "cohortes": [1, 2], "extrapolado": False}), horizontes=(8, 12))
    assert SV.aviso_desde_celdas(dentro)["aviso"] is False


def test_the_total_row_does_not_count_for_the_warning():
    d, c = historia_sintetica(n=40, y_egreso=0.9)
    celdas = SV.celdas_validacion(d, c, EscalasFalsas({"r": 0.0001, "r_g": 0.0, "m": 2, "cohortes": [1, 2], "extrapolado": False}), horizontes=(8,))
    por_programa = [x for x in celdas if x["programa"] != "TOTAL"]
    assert SV.aviso_desde_celdas(celdas)["celdas_evaluadas"] == len([x for x in por_programa if x["dentro"] is not None])


def test_lowest_ten_percent_of_each_program_and_cohort():
    d = pd.DataFrame({"programa": ["P"] * 20 + ["Q"] * 10, "cohorte": 2019, "mm_ponderado": list(range(20)) + list(range(10))})
    m = SV.marginales_por_puntaje(d)
    assert m.sum() == 3 and m[:2].all() and not m[2:20].any() and m[20] and not m[21:].any()


def test_applicant_without_a_score_is_never_a_marginal_admit():
    d = pd.DataFrame({"programa": "P", "cohorte": 2019, "mm_ponderado": [np.nan] * 5 + list(range(10, 25))})
    assert not SV.marginales_por_puntaje(d)[:5].any()


# ------------------------------------------------------------------------------------------------------ readable school-type labels
def test_school_type_label_is_the_readable_name_in_sentence_case():
    assert SV.etiqueta_colegio("H1-Humanista Científico Diurno") == "Humanista científico diurno"
    assert SV.etiqueta_colegio("T3-Técnico Profesional Servicios y Técnica") == "Técnico profesional servicios y técnica"
    assert SV.etiqueta_colegio("") == "Sin dato" and SV.etiqueta_colegio(None) == "Sin dato" and SV.etiqueta_colegio("T9") == "T9"
