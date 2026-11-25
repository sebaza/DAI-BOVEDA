"""View "Lo que pasó": causes of elimination and time to graduate by program."""
import numpy as np
import pandas as pd
import pytest

from evaluation import vista_egreso as VE


def _causas(pequenos=(6, 7)):
    filas, i = [], 0
    for cod, nombre, fac, n in (("P1", "Prog uno", "F1", 60), ("P2", "Prog dos", "F1", 40),
                                ("P3", "Prog tres", "F2", pequenos[0]), ("P4", "Prog cuatro", "F2", pequenos[1])):
        for j in range(n):
            i += 1
            filas.append({"episodio_id": i, "periodo": "202010", "cod_programa": cod, "programa": nombre, "facultad": fac,
                          "cod_causal": ["0B", "0C", "0D", "0A"][j % 4] if j % 5 else "5A"})
    return pd.DataFrame(filas)


def _bloque(d, **kw):
    """The block of the academic eliminations of ``d`` (``primera_academica`` + ``cierres_por_anio``), as the view builds it."""
    primeras = VE.primera_academica(d)
    return VE.bloque_causales_programa(primeras, VE.cierres_por_anio(d, primeras), **kw)


def _academicas(n):
    """Academic eliminations among ``n`` rows of one program: ``0D`` (no inscribe) is administrative, the other causes academic."""
    return sum(1 for j in range(n) if not (j % 5 and ["0B", "0C", "0D", "0A"][j % 4] == "0D"))


def test_small_program_is_published_with_its_exact_counts():
    b = _bloque(_causas())
    assert [f["programa"] for f in b["filas"]] == ["Prog uno", "Prog dos", "Prog tres", "Prog cuatro"]
    assert [f["total"] for f in b["filas"]] == [_academicas(60), _academicas(40), _academicas(6), _academicas(7)]
    assert (b["desde"], b["hasta"]) == ("201610", "202520") and all(f["cod_programa"] is not None for f in b["filas"])


def test_no_size_based_otros_row_anywhere():
    b = _bloque(_causas(pequenos=(1, 2)))
    assert all("otros" not in f["programa"].lower() and f["cod_programa"] for f in b["filas"])
    for f in b["filas"]:
        assert all(c["grupo"] != "otros" for c in f["causales"])
    assert "OTROS_PROGRAMAS" not in dir(VE)


def test_causales_publish_every_academic_cause_with_its_exact_count_in_each_row():
    b = _bloque(_causas(pequenos=(4, 5)))
    for f in b["filas"]:
        assert [c["grupo"] for c in f["causales"]] == list(VE.GRUPOS_ACADEMICOS)
        assert sum(c["n"] for c in f["causales"]) == f["total"]
        assert [c["grupo"] for c in f["aparte"]] == list(VE.APARTE)                       # administrative closures and otras, apart
    d = _causas()
    assert _bloque(d[d["periodo"] < "201610"]) is None                                    # outside the window nothing remains
    assert _bloque(d[d["cod_programa"] == "P3"])["filas"][0]["total"] == _academicas(6)


def test_aparte_lleva_los_cierres_administrativos_y_no_entran_en_el_total():
    b = _bloque(_causas())
    f = b["filas"][0]                                                                     # Prog uno: 60 rows, the 0D ones are administrative
    admin = {c["grupo"]: c["n"] for c in f["aparte"]}
    assert admin["no_inscribe"] == 60 - _academicas(60) and admin["egresado"] == 0 and admin["otras"] == 0
    assert f["total"] + admin["no_inscribe"] == 60


def test_causales_by_faculty_rows_are_faculties():
    b = _bloque(_causas(pequenos=(20, 20)), por="facultad")
    assert b["nivel"] == "facultad" and [f["programa"] for f in b["filas"]] == ["F1", "F2"]
    assert all(f["cod_programa"] is None for f in b["filas"])


def _d(**col):
    base = {"cod_programa": "P1", "programa": "p", "duracion_nominal_sem": 10, "seguimiento_max": 16, "cohorte_anio": 2019,
            "cambio_programa": False, "eliminado": False}
    return pd.DataFrame({**base, **col})


def _t3():
    rng = np.random.default_rng(0)
    filas = []
    for cod, n in (("P1", 60), ("P2", 8)):
        for e in rng.random(n) < 0.6:
            filas.append({"cod_programa": cod, "programa": f"Prog {cod}", "duracion_nominal_sem": 10, "seguimiento_max": 16,
                          "tiempo": int(rng.integers(9, 15)), "causa": 1 if e else 2, "cambio_programa": False, "eliminado": False})
    return pd.DataFrame(filas)


def test_tiempo_publishes_small_programs_with_exact_shares():
    b = VE.bloque_tiempo(_t3())
    assert [f["cod_programa"] for f in b["filas"]] == ["P1", "P2"]       # P2 has 8 episodes and is published
    f = b["filas"][0]
    assert f["n"] == 60 and f["duracion_nominal_sem"] == 10 and b["filas"][1]["n"] == 8
    present = [f["pct_a_tiempo"], f["pct_mas_1"], f["pct_mas_2"]]
    assert all(v is not None and 0 <= v <= 1 for v in present) and present == sorted(present)      # cumulative
    assert "regla_duracion" in b and b["horizonte_sem"] == 14 and "7 años" in b["regla_duracion"]


def test_tiempo_shares_are_never_hidden_for_small_counts():
    d = _d(tiempo=[10] * 3 + [12] * 27 + [14] * 20, causa=1, seguimiento_max=20)
    f = VE.bloque_tiempo(d)["filas"][0]
    assert f["pct_a_tiempo"] == pytest.approx(3 / 50) and f["pct_mas_1"] == pytest.approx(30 / 50) and f["pct_mas_2"] == 1.0
    assert (f["egresados"], f["a_tiempo"], f["mas_1"], f["mas_2"], f["despues"]) == (50, 3, 27, 20, 0)
    d = _d(tiempo=[10] * 10 + [12] * 5 + [14] * 20 + [30] * 15, causa=[1] * 35 + [2] * 15, seguimiento_max=32)
    f = VE.bloque_tiempo(d)["filas"][0]
    assert (f["pct_a_tiempo"], f["pct_mas_1"], f["pct_mas_2"]) == (pytest.approx(10 / 50), pytest.approx(15 / 50), pytest.approx(35 / 50))


def test_tiempo_suma_egresados_y_sin_duracion():
    d = pd.concat([_d(tiempo=[8, 9, 11, 14, 14, 3], causa=[1, 1, 1, 1, 2, 2]),
                   _d(cod_programa="P2", programa="q", duracion_nominal_sem=12, tiempo=[12, 13, 14], causa=1),
                   _d(cod_programa="P3", programa="r", duracion_nominal_sem=np.nan, tiempo=[6, 7, 20], causa=[1, 1, 0])], ignore_index=True)
    b = VE.bloque_tiempo(d)
    assert b["n"] == 12 and b["egresados"] == 9 and [f["cod_programa"] for f in b["filas"]] == ["P1", "P2"]
    assert sum(f["n"] for f in b["filas"]) + b["sin_duracion"]["n"] == b["n"]
    assert sum(f["egresados"] for f in b["filas"]) + b["sin_duracion"]["egresados"] == b["egresados"]
    assert b["sin_duracion"] == {"n": 3, "egresados": 2}
    f = b["filas"][0]
    assert (f["n"], f["egresados"], f["a_tiempo"], f["mas_1"], f["mas_2"], f["despues"]) == (6, 4, 2, 1, 1, 0)


def test_tiempo_fuera_de_horizonte():
    d = _d(duracion_nominal_sem=12, tiempo=[10, 12, 13, 14, 14], causa=1)
    f = VE.bloque_tiempo(d)["filas"][0]
    assert f["mas_2"] is None and f["pct_mas_2"] is None and f["fuera_horizonte"] == ["mas_2"]
    assert f["a_tiempo"] + f["mas_1"] + f["despues"] == f["egresados"] == 5
    assert (f["a_tiempo"], f["mas_1"]) == (2, 3) and f["pct_mas_1"] == pytest.approx(5 / 5)
    d = _d(duracion_nominal_sem=14, tiempo=[14, 14], causa=1)
    f = VE.bloque_tiempo(d)["filas"][0]
    assert f["a_tiempo"] == 2 and f["mas_1"] is None and f["mas_2"] is None and f["fuera_horizonte"] == ["mas_1", "mas_2"] and f["despues"] == 0
    d = _d(duracion_nominal_sem=16, tiempo=[10], causa=1)
    f = VE.bloque_tiempo(d)["filas"][0]
    assert f["a_tiempo"] is None and f["pct_a_tiempo"] is None and f["fuera_horizonte"] == ["a_tiempo", "mas_1", "mas_2"] and f["despues"] == 1


def test_tiempo_vacio_es_none():
    assert VE.bloque_tiempo(_d(tiempo=[], causa=[]).iloc[0:0]) is None


def test_zero_n_group_has_null_pct():
    assert VE._pct_acumulado(0, 0) is None and VE._pct_acumulado(0, 5) == 0.0
    # real blocks: a cause with n = 0 inside a program row carries its count and no percentage; a program nobody graduates from has 0 %
    f = _bloque(_causas(pequenos=(3, 3)))["filas"][2]
    cero = [c for c in f["causales"] if c["n"] == 0]
    assert cero and all("pct" not in c for c in f["causales"]) and sum(c["n"] for c in f["causales"]) == f["total"]
    r = VE.bloque_tiempo(_d(tiempo=[30] * 4, causa=2))["filas"][0]
    assert r["n"] == 4 and (r["pct_a_tiempo"], r["pct_mas_1"], r["pct_mas_2"]) == (0.0, 0.0, 0.0)


# ---------------------------------------------------------------------------------- full delay distribution (right-censored)
def _atraso_d(**col):
    return _d(**{"causa": 1, **col})


def test_atraso_lists_every_year_of_delay_up_to_the_end_of_follow_up():
    # nominal duration 10: bands are <=10, 11-12, 13-14, 15-16, 17-18, 19-20 semesters; follow-up of 22 covers all of them
    d = _atraso_d(duracion_nominal_sem=10, seguimiento_max=22, tiempo=[10, 10, 12, 13, 16, 19, 20], causa=[1, 1, 1, 1, 1, 1, 2])
    b = VE.bloque_atraso(d)
    assert [f["anios"] for f in b["filas"]] == [0, 1, 2, 3, 4, 5, 6]
    assert [f["egresados"] for f in b["filas"]] == [2, 1, 1, 1, 0, 1, 0]
    assert all(f["observados"] == 7 for f in b["filas"]) and b["n"] == 7
    assert [f["hasta_aqui"] for f in b["filas"]] == [2, 3, 4, 5, 5, 6, 6]
    assert b["filas"][5]["pct_acumulado"] == pytest.approx(6 / 7) and b["filas"][1]["pct"] == pytest.approx(1 / 7)


def test_atraso_does_not_count_unobserved_cohorts_as_not_graduated():
    # cohort A has 12 semesters of follow-up (covers delay years 0 and 1 only), cohort B has 16 (covers up to year 3)
    a = _atraso_d(duracion_nominal_sem=10, seguimiento_max=12, cohorte_anio=2022, tiempo=[10, 12, 12, 12], causa=[1, 1, 0, 0])
    c = _atraso_d(duracion_nominal_sem=10, seguimiento_max=16, cohorte_anio=2020, tiempo=[10, 14, 16, 16], causa=[1, 1, 0, 0])
    b = VE.bloque_atraso(pd.concat([a, c], ignore_index=True))
    f = {x["anios"]: x for x in b["filas"]}
    assert sorted(f) == [0, 1, 2, 3]
    assert (f[0]["observados"], f[1]["observados"]) == (8, 8)
    assert (f[2]["observados"], f[3]["observados"]) == (4, 4)                    # only cohort B is observed that long
    assert f[2]["sin_seguimiento"] == 4 and f[0]["sin_seguimiento"] == 0
    assert f[2]["cohortes"] == [2020, 2020] and f[0]["cohortes"] == [2020, 2022]
    assert f[2]["egresados"] == 1 and f[2]["pct"] == pytest.approx(1 / 4)       # the 4 of cohort A are neither graduated nor "not graduated"


def test_atraso_oportuna_is_the_nominal_duration_plus_one_year():
    d = _atraso_d(duracion_nominal_sem=10, seguimiento_max=20, tiempo=[10, 11, 12, 13, 14], causa=1)
    b = VE.bloque_atraso(d)
    assert b["oportuna"] == {"plazo_sem": 2, "observados": 5, "egresados": 3, "pct": pytest.approx(3 / 5)}     # <= 12 semesters
    assert b["oportuna"]["egresados"] == b["filas"][1]["hasta_aqui"]


def test_atraso_oportuna_is_missing_when_the_second_band_is_not_observed():
    d = _atraso_d(duracion_nominal_sem=10, seguimiento_max=11, tiempo=[10, 11], causa=[1, 0])
    b = VE.bloque_atraso(d)
    assert [f["anios"] for f in b["filas"]] == [0] and b["oportuna"] is None


def test_atraso_uses_each_programs_own_duration_and_skips_unknown_ones():
    d = pd.concat([_atraso_d(duracion_nominal_sem=10, seguimiento_max=14, tiempo=[10, 13]),
                   _atraso_d(cod_programa="P2", duracion_nominal_sem=12, seguimiento_max=14, tiempo=[12, 14]),
                   _atraso_d(cod_programa="P3", duracion_nominal_sem=np.nan, seguimiento_max=14, tiempo=[5])], ignore_index=True)
    b = VE.bloque_atraso(d)
    f = {x["anios"]: x for x in b["filas"]}
    assert b["sin_duracion"] == 1 and b["n"] == 4
    assert (f[0]["egresados"], f[1]["egresados"], f[2]["egresados"]) == (2, 1, 1) and f[2]["observados"] == 2     # year 2 only for P1


def test_atraso_empty_is_none_and_has_no_person_level_keys():
    assert VE.bloque_atraso(_d(tiempo=[], causa=[]).iloc[0:0]) is None
    txt = str(VE.bloque_atraso(_atraso_d(tiempo=[10, 12])))
    assert "episodio" not in txt and "persona" not in txt
