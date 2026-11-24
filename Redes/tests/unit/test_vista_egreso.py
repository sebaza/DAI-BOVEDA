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


def test_small_program_is_published_with_its_exact_counts():
    b = VE.bloque_causales_programa(_causas())
    assert [f["programa"] for f in b["filas"]] == ["Prog uno", "Prog dos", "Prog tres", "Prog cuatro"]
    assert [f["total"] for f in b["filas"]] == [60, 40, 6, 7] and (b["desde"], b["hasta"]) == ("201610", "202520")
    assert all(f["cod_programa"] is not None for f in b["filas"])


def test_no_size_based_otros_row_anywhere():
    b = VE.bloque_causales_programa(_causas(pequenos=(1, 2)))
    assert all("otros" not in f["programa"].lower() and f["cod_programa"] for f in b["filas"])
    for f in b["filas"]:
        assert all(c["grupo"] != "otros" for c in f["causales"])
    assert "OTROS_PROGRAMAS" not in dir(VE)


def test_causales_publish_every_cause_with_its_exact_count_in_each_row():
    b = VE.bloque_causales_programa(_causas(pequenos=(4, 5)))
    for f in b["filas"]:
        assert [c["grupo"] for c in f["causales"]] == list(VE.GRUPOS_CAUSAL)
        assert sum(c["n"] for c in f["causales"]) == f["total"]
    d = _causas()
    assert VE.bloque_causales_programa(d[d["periodo"] < "201610"]) is None    # outside the window nothing remains
    assert VE.bloque_causales_programa(d[d["cod_programa"] == "P3"])["filas"][0]["total"] == 6


def test_causales_by_faculty_rows_are_faculties():
    b = VE.bloque_causales_programa(_causas(pequenos=(20, 20)), por="facultad")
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
    f = VE.bloque_causales_programa(_causas(pequenos=(3, 3)))["filas"][2]
    cero = [c for c in f["causales"] if c["n"] == 0]
    assert cero and all("pct" not in c for c in f["causales"]) and sum(c["n"] for c in f["causales"]) == f["total"]
    r = VE.bloque_tiempo(_d(tiempo=[30] * 4, causa=2))["filas"][0]
    assert r["n"] == 4 and (r["pct_a_tiempo"], r["pct_mas_1"], r["pct_mas_2"]) == (0.0, 0.0, 0.0)
