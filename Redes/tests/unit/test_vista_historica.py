"""View "Lo que pasó": aggregation rules, causal grouping, exact counts for every group size, migration guard and exporter rows."""
import copy
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from evaluation import vista_historica as VH
from pipelines.marts import vista_historica as MV
from pipelines.migrate import validate_sql

SQL = Path(__file__).resolve().parents[2] / "sql" / "core" / "029_vista_historica.sql"


def test_causal_groups_follow_p117_and_unknown_codes_fall_in_otras():
    assert [VH.grupo_causal(c) for c in ("0B", "2B", "5B")] == ["tercera"] * 3
    assert [VH.grupo_causal(c) for c in ("0C", "2A", "5A")] == ["segunda"] * 3
    assert [VH.grupo_causal(c) for c in ("0D", "2D", "5I")] == ["no_inscribe"] * 3
    assert [VH.grupo_causal(c) for c in ("0A", "2C")] == ["avance"] * 2
    assert [VH.grupo_causal(c) for c in ("84", "5Z")] == ["egresado"] * 2
    assert [VH.grupo_causal(c) for c in ("0E", "0Z", "5D", "29", "xx", None, float("nan"))] == ["varias", "otras", "avance", "varias", "otras", "otras", "otras"]
    assert VH.grupo_causal("00") == "apto"                                       # not an elimination: ``sin_apto`` drops it where the states are read


def _t3(n=200):
    """Episodes of one cohort with the columns of ``Q_T3`` that the document needs (no traslado, 16 semesters of follow-up)."""
    rng = np.random.default_rng(0)
    causa = rng.choice([0, 1, 2], size=n, p=[0.3, 0.2, 0.5])
    return pd.DataFrame({"episodio_id": np.arange(n), "tiempo": rng.integers(1, 15, size=n), "causa": causa, "eliminado": causa == 2,
                         "cambio_programa": False, "seguimiento_max": 16, "tiempo_titulacion": np.nan,
                         "matriculado_siguiente": causa != 2})


def test_semestres_counts_exits_by_semester_and_first_year_share():
    d = _t3()
    b = VH.bloque_semestres(d)
    sal = d[d["causa"] == 2]
    assert b["n"] == len(d) and b["bajas"] == len(sal)
    assert [f["semestre"] for f in b["filas"]] == list(range(1, 15))
    for f in b["filas"]:
        c = int(((sal["tiempo"] == f["semestre"]) & sal["eliminado"]).sum())
        assert f["eliminados"] == c
    assert b["pct_bajas_primer_anio"] == pytest.approx((sal["tiempo"] <= 2).mean())


def test_semestres_splits_leave_and_eliminated_and_ignores_other_causes():
    d = pd.DataFrame({"tiempo": [3] * 30, "causa": [2] * 20 + [1] * 5 + [0] * 5, "eliminado": [True] * 12 + [False] * 18})
    f = VH.bloque_semestres(d)["filas"][2]
    assert f["eliminados"] == 12
    assert f["dejan"] == 8 and f["pct_dejan"] == pytest.approx(8 / 30)        # 8 people leave: published exactly


def test_small_group_is_published_with_exact_counts():
    assert VH.bloque_semestres(_t3(9))["n"] == 9
    b = VH.bloque_siguieron(np.zeros(500, dtype=int), np.full(500, 0.1))             # no event: everybody continued
    assert b["siguieron"] == 500 and b["pct_siguieron"] == 1.0
    c = VH.curva_alcance(np.array([1] * 5 + [0] * 100), np.linspace(0, 1, 105))
    assert c["eventos"] == 5 and c["n"] == 105 and 0 <= c["alcanzados"] <= 5


def test_empty_group_is_not_published():
    vacio = pd.DataFrame({"tiempo": [], "causa": [], "eliminado": []})
    assert VH.bloque_semestres(vacio) is None
    assert VH.bloque_siguieron(np.array([], dtype=int), np.array([])) is None
    assert VH.curva_alcance(np.zeros(50, dtype=int), np.linspace(0, 1, 50)) is None          # no event: no share to reach
    assert VH.bloque_causales(pd.Series([], dtype=object)) is None


def test_siguieron_expected_is_n_minus_the_sum_of_probabilities():
    y = np.array([1] * 20 + [0] * 180)
    p = np.full(200, 0.15)
    b = VH.bloque_siguieron(y, p)
    assert b["siguieron"] == 180 and b["esperados"] == pytest.approx(170.0) and b["diferencia"] == pytest.approx(10.0)
    assert b["pct_siguieron"] == pytest.approx(0.9) and b["pct_esperado"] == pytest.approx(0.85)


def test_capture_curve_of_a_perfect_ranking_and_of_a_random_one():
    y = np.array([1] * 20 + [0] * 180)
    perfecto = VH.curva_alcance(y, y.astype(float))
    assert perfecto["alcanzados"] == 20 and perfecto["de_cada_10"] == 10.0 and perfecto["al_azar_de_cada_10"] == 1.0
    assert perfecto["curva"][0] == {"apoyados": 0.0, "alcanzados": 0.0} and perfecto["curva"][-1]["alcanzados"] == 1.0
    assert all(a["alcanzados"] <= b["alcanzados"] for a, b in zip(perfecto["curva"], perfecto["curva"][1:]))
    azar = VH.curva_alcance(y, np.random.default_rng(3).random(200))
    assert azar is None or azar["pct_alcanzado"] < 0.5


def test_years_have_expected_only_where_every_row_has_a_prediction():
    n = 200
    filas = []
    for cohorte, con_p in ((2019, False), (2022, True)):
        res = ["eliminacion"] * 30 + ["continua"] * (n - 30)
        filas.append(pd.DataFrame({"cohorte_anio": cohorte, "resultado": res, "p": 0.2 if con_p else np.nan}))
    anios = VH.bloque_anios(pd.concat(filas, ignore_index=True))
    assert [a["anio"] for a in anios] == [2020, 2023]                       # year = cohort + 1
    assert anios[0]["esperados"] is None and anios[0]["tasa"] == pytest.approx(0.15)
    assert anios[1]["esperados"] == pytest.approx(40.0) and anios[1]["tasa_esperada"] == pytest.approx(0.2)


def test_partial_year_is_flagged_and_excluded_from_the_key_figure():
    obs = pd.DataFrame({"cohorte_anio": 2023, "resultado": ["eliminacion"] * 20 + ["continua"] * 80, "p": np.nan})
    cens = pd.DataFrame({"cohorte_anio": 2024, "resultado": ["eliminacion"] * 15 + ["continua"] * 60 + ["censurado"] * 30, "p": np.nan})
    anios = VH.bloque_anios(pd.concat([obs, cens], ignore_index=True))
    assert [a["parcial"] for a in anios] == [False, True]
    assert VH.bloque_eliminados(anios, None)["clave"] is None                  # the key figure is the yearly total, not T5


def test_causales_publish_every_cause_with_its_exact_count_and_no_otros_row():
    cods = pd.Series(["0B"] * 50 + ["0D"] * 40 + ["84"] * 5 + ["0A"] * 20)
    b = VH.bloque_causales(cods)
    por = {f["grupo"]: f for f in b["filas"]}
    assert b["total"] == 115 and por["tercera"]["pct"] == pytest.approx(50 / 115)
    assert por["egresado"]["n"] == 5 and por["avance"]["n"] == 20 and por["segunda"]["n"] == 0
    assert [f["grupo"] for f in b["filas"]] == list(VH.GRUPOS_CAUSAL)          # the closed P117 list; "otras" is a cause, not a size bucket
    assert "otros" not in por and sum(f["n"] for f in b["filas"]) == b["total"]


def test_no_size_based_otros_row_anywhere():
    cods = pd.Series(["0B"] * 3 + ["0D"] * 2 + ["84"])
    b = VH.bloque_causales(cods)
    assert b["total"] == 6 and {f["grupo"]: f["n"] for f in b["filas"]}["tercera"] == 3
    assert all(f["grupo"] != "otros" for f in b["filas"])
    assert "otros" not in json.dumps(_documento_pequeno(), default=int)


def test_eliminated_causes_use_the_same_window_and_one_elimination_per_episode_as_the_program_block():
    fac = ["Facultad A"] * 40
    causas = pd.DataFrame({"facultad": fac, "episodio_id": list(range(35)) + [0, 1, 2, 3, 4],
                           "periodo": ["202010"] * 35 + ["202110"] * 3 + ["202610", "202620"],
                           "cod_programa": "P1", "programa": "Uno", "cod_causal": ["0B"] * 40})
    d = VH.construir_documento(_t3(40).assign(facultad="Facultad A", cohorte_anio=2018),
                               pd.DataFrame({"facultad": ["Facultad A"] * 40, "cohorte_anio": 2022}), np.zeros(40, dtype=int),
                               np.zeros(40), pd.DataFrame({"facultad": ["Facultad A"] * 40, "cohorte_anio": 2022, "resultado": "continua",
                                                           "p": 0.1}), causas)
    total_e1 = d["eliminados"]["Toda la UCN"]["causales"]["total"]
    total_e2 = sum(f["total"] for f in d["causales_programa"]["Toda la UCN"]["filas"])
    assert total_e1 == total_e2 == 35
def test_document_has_one_entry_per_filter_and_no_person_columns():
    rng = np.random.default_rng(1)
    n = 300
    fac = np.array(["Facultad A", "Facultad B", "Sin facultad"])[rng.integers(0, 3, n)]
    t3 = _t3(n).assign(facultad=fac, cohorte_anio=2018)
    y = (rng.random(n) < 0.2).astype(int)
    t1 = pd.DataFrame({"facultad": fac, "cohorte_anio": 2022})
    t5 = pd.DataFrame({"facultad": fac, "cohorte_anio": 2022,
                       "resultado": np.where(rng.random(n) < 0.2, "eliminacion", "continua"), "p": rng.random(n) * 0.3})
    causas = pd.DataFrame({"facultad": fac, "cod_causal": rng.choice(["0B", "0D", "2C"], n)})
    doc = VH.construir_documento(t3, t1, y, rng.random(n), t5, causas)
    assert doc["filtros"] == ["Toda la UCN", "Facultad A", "Facultad B"]
    assert set(doc["semestres"]) == set(doc["filtros"]) and "Sin facultad" not in doc["semestres"]
    texto = json.dumps(doc, default=int).lower()
    for prohibido in ("persona_key", "episodio", "rut"):
        assert prohibido not in texto


def test_migration_is_accepted_by_the_runner_guard_and_is_create_only():
    texto = SQL.read_text(encoding="utf-8")
    assert len(validate_sql(texto, SQL.name)) == 1
    assert "neural_mart.vista_historica" in texto


def test_exporter_rows_one_per_block_and_filter():
    doc = {"version": 1, "filtros": ["Toda la UCN", "A"], "cohortes": {}, "semestres": {"Toda la UCN": {"n": 1}, "A": {"n": 2}},
           "siguieron": {"Toda la UCN": {}}, "eliminados": {}, "alcance": {}, "por_facultad": [{"facultad": "A"}]}
    filas = MV.filas(doc)
    assert {(b, f) for b, f, _ in filas} == {("meta", "Toda la UCN"), ("semestres", "Toda la UCN"), ("semestres", "A"),
                                             ("siguieron", "Toda la UCN"), ("por_facultad", "Toda la UCN")}
    assert all(isinstance(json.loads(c), (dict, list)) for _, _, c in filas)
    assert "n_min" not in MV.META and "n_min" not in json.loads(next(c for b, f, c in filas if b == "meta"))


def test_years_with_few_eliminations_are_published():
    obs = pd.DataFrame({"cohorte_anio": 2023, "resultado": ["eliminacion"] * 2 + ["continua"] * 4, "p": np.nan})
    assert VH.bloque_anios(obs) == [{"anio": 2024, "n": 6, "eliminados": 2, "tasa": pytest.approx(2 / 6), "parcial": False,
                                     "esperados": None, "tasa_esperada": None}]


def test_yearly_totals_count_distinct_episodes_per_calendar_year_up_to_202610():
    filas = [(e, "201910", "0B") for e in range(12)] + [(e, "201920", "0B") for e in range(6, 20)]   # episodes 6-11 twice in 2019
    filas += [(100 + e, "202520", "5B") for e in range(15)] + [(300 + e, "202610", "5B") for e in range(30)] + [(500, "202010", "0D")]
    filas += [(700 + e, "202620", "5B") for e in range(9)]                                           # 202620 is in progress: never read
    d = pd.DataFrame(filas, columns=["episodio_id", "periodo", "cod_causal"])
    assert VH.bloque_totales(d) == [{"anio": 2019, "eliminados": 20}, {"anio": 2020, "eliminados": 1}, {"anio": 2025, "eliminados": 15},
                                    {"anio": 2026, "eliminados": 30}]                                # 2026: its 1st semester only
    b = VH.bloque_eliminados([], None, VH.bloque_totales(d))
    assert b["clave"] == {"anio": 2025, "eliminados": 15} and b["totales"][0]["anio"] == 2019      # the headline is the last FULL year


def test_document_has_no_person_level_keys():
    rng = np.random.default_rng(2)
    n = 400
    fac = np.array(["Facultad A", "Facultad B"])[rng.integers(0, 2, n)]
    t3 = _t3(n).assign(facultad=fac, cohorte_anio=2018, cod_programa=np.where(fac == "Facultad A", "P1", "P2"), programa="Prog",
                       duracion_nominal_sem=10)
    t1 = pd.DataFrame({"facultad": fac, "cohorte_anio": 2022, "via_clase": rng.choice(["regular", "especial"], n),
                       "tipo_colegio": rng.choice(["H1", "T1"], n), "pct_ponderado": rng.uniform(300, 900, n),
                       "reprobados": rng.integers(0, 5, n)})
    t5 = pd.DataFrame({"facultad": fac, "cohorte_anio": 2022, "resultado": "continua", "p": rng.random(n) * 0.3})
    causas = pd.DataFrame({"facultad": fac, "episodio_id": np.arange(n), "periodo": "202010", "persona_key": [f"p{i % 250}" for i in range(n)],
                           "cod_programa": np.where(fac == "Facultad A", "P1", "P2"), "programa": np.where(fac == "Facultad A", "Uno", "Dos"),
                           "cod_causal": rng.choice(["0B", "0D", "2C"], n)})
    matricula = pd.DataFrame({"facultad": fac, "anio": 2020, "sem": "10", "persona_key": [f"p{i}" for i in range(n)],
                              "cod_programa": np.where(fac == "Facultad A", "P1", "P2")})
    ramos = pd.DataFrame({"facultad": fac[:60], "codigo": [f"C{i % 12}" for i in range(60)], "nombre": [f"Curso {i % 12}" for i in range(60)],
                          "depto": "DM", "semestre": [1 + i % 4 for i in range(60)], "intentos": 80, "reprobados": 30})
    esperado = pd.DataFrame({"facultad": fac[:40], "ventana": ["prueba", "posterior"] * 20, "codigo": [f"C{i % 10}" for i in range(40)],
                             "nombre": [f"Curso {i % 10}" for i in range(40)], "depto": "DM", "depto_desc": "Matemática",
                             "intentos": 100, "observados": 30, "esperados": 25.0, "varianza": 18.0})
    prerreq = pd.DataFrame({"cod_programa": "P1", "catalogo": "1", "codigo_requisito": ["C0", "C1"], "codigo_asignatura": ["C1", "C2"]})
    doc = VH.construir_documento(t3, t1, (rng.random(n) < 0.2).astype(int), rng.random(n), t5, causas,
                                 ramos=ramos, esperado=esperado, prerreq=prerreq, matricula=matricula)
    primero = doc["eliminados"][VH.UCN]["por_anio"][0]
    assert 0 < primero["eliminados"] <= 250 and primero["matriculados"] >= n      # academic persons only; Banner enrollment united with them
    nuevos = ("perfil_ingreso", "primer_semestre", "ramos_reprobados", "ramos_esperado", "cuellos_botella", "semestre_malla",
              "causales_programa", "tiempo_egreso")
    assert all(doc[b] for b in nuevos) and set(nuevos) <= set(MV.BLOQUES)
    assert VH.UCN in doc["causales_programa"] and doc["causales_programa"][VH.UCN]["nivel"] == "facultad"
    texto = json.dumps(doc, default=int).lower()
    for prohibido in ("persona_key", "episodio", "docente", "nrc", "seccion", "sección", "rut"):
        assert prohibido not in texto
    assert len(VH.resumen(doc).splitlines()) == 10


def test_semestres_publish_every_cell_even_when_it_is_one_to_nine():
    d = pd.DataFrame({"tiempo": [1] * 15 + [2] * 23 + [5] * 30, "causa": [2] * 68,
                      "eliminado": [False] * 15 + [True] * 3 + [False] * 20 + [False] * 30})
    d = pd.concat([d, pd.DataFrame({"tiempo": [1] * 40, "causa": [1] * 40, "eliminado": [False] * 40})], ignore_index=True)
    b = VH.bloque_semestres(d)
    assert b["filas"][1]["eliminados"] == 3 and b["filas"][1]["dejan"] == 20
    assert b["bajas_primer_anio"] == 38 and b["bajas"] == 68
    assert b["pct_bajas_primer_anio"] == pytest.approx(38 / 68) and b["pct_bajas"] == pytest.approx(68 / 108)


def test_zero_n_group_has_null_pct():
    sin_bajas = pd.DataFrame({"tiempo": [1] * 12, "causa": [1] * 12, "eliminado": [False] * 12})   # nobody leaves: total 0
    b = VH.bloque_semestres(sin_bajas)
    assert b["bajas"] == 0 and b["pct_bajas_primer_anio"] is None and b["pct_bajas"] == 0.0
    assert all(f["dejan"] == 0 and f["pct_dejan"] == 0.0 for f in b["filas"])                  # n > 0: a true zero is 0 %
    assert VH._pct(0, 0) is None and VH._pct(3, 0) is None


def _documento_pequeno():
    """A 3-person faculty next to a big one."""
    rng = np.random.default_rng(5)
    fac = np.array(["Grande"] * 60 + ["Chica"] * 3)
    n = len(fac)
    t3 = _t3(n).assign(facultad=fac, cohorte_anio=2018)
    t1 = pd.DataFrame({"facultad": fac, "cohorte_anio": 2022})
    t5 = pd.DataFrame({"facultad": fac, "cohorte_anio": 2022, "resultado": np.where(rng.random(n) < 0.3, "eliminacion", "continua"),
                       "p": rng.random(n) * 0.3})
    causas = pd.DataFrame({"facultad": fac, "cod_causal": rng.choice(["0B", "0D", "2C"], n)})
    y = np.array([1, 0, 1] * 21)
    return VH.construir_documento(t3, t1, y, rng.random(n), t5, causas)


def test_small_faculty_block_is_published_with_exact_counts():
    doc = _documento_pequeno()
    assert doc["filtros"] == ["Toda la UCN", "Chica", "Grande"]
    chica = doc["siguieron"]["Chica"]
    assert chica["n"] == 3 and chica["siguieron"] == 1 and chica["pct_siguieron"] == pytest.approx(1 / 3)     # y = [1, 0, 1]
    assert doc["semestres"]["Chica"]["n"] == 3
    assert {p["facultad"]: p["n"] for p in doc["por_facultad"]} == {"Chica": 3, "Grande": 60}
    assert doc["eliminados"]["Chica"]["causales"]["total"] == 3
    assert "n_min" not in doc


def test_every_percentage_row_carries_its_n():
    doc = _documento_pequeno()
    for f in doc["semestres"]["Chica"]["filas"]:
        assert f["pct_dejan"] is None or doc["semestres"]["Chica"]["n"] > 0
    for c in doc["eliminados"]["Chica"]["causales"]["filas"]:
        assert "n" in c and "pct" in c
    for a in doc["eliminados"]["Chica"]["anios"]:
        assert "n" in a and "tasa" in a


# ------------------------------------------------------------------------------------- program filter and model behind each block
PROGRAMAS = pd.DataFrame({"nombre_programa": ["Uno", "Dos", "Tres"], "facultad_nombre": ["Facultad A", "Facultad A", "Facultad B"]},
                         index=pd.Index(["P1", "P2", "P3"], name="cod_programa"))
OBSERVADOS = ("semestres", "ramos_reprobados", "cuellos_botella", "semestre_malla", "causales_programa", "tiempo_egreso")
DESCRIPTIVOS = ("senales", "esperar_semestre")


def _documento_completo(programas=PROGRAMAS, senales=None, oficial=None):
    """Every block, for 3 programs: P1 (149 students), P2 (ONE student) and P3 (150), in two faculties."""
    rng = np.random.default_rng(11)
    cod = np.array(["P1"] * 149 + ["P2"] + ["P3"] * 150)
    n = len(cod)
    fac = np.where(cod == "P3", "Facultad B", "Facultad A")
    y = (rng.random(n) < 0.2).astype(int)
    y[cod == "P2"] = 1
    t3 = _t3(n).assign(facultad=fac, cod_programa=cod, cohorte_anio=2018, programa="Prog", duracion_nominal_sem=10)
    t1 = pd.DataFrame({"facultad": fac, "cod_programa": cod, "cohorte_anio": 2022, "via_clase": rng.choice(["regular", "especial"], n),
                       "tipo_colegio": rng.choice(["H1", "T1"], n), "pct_ponderado": rng.uniform(300, 900, n),
                       "reprobados": rng.integers(0, 5, n)})
    t5 = pd.DataFrame({"facultad": fac, "cod_programa": cod, "cohorte_anio": 2022, "resultado": "continua", "p": rng.random(n) * 0.3})
    causas = pd.DataFrame({"facultad": fac, "cod_programa": cod, "programa": np.select([cod == "P1", cod == "P2"], ["Uno", "Dos"], "Tres"),
                           "episodio_id": np.arange(n), "periodo": "202010", "cod_causal": rng.choice(["0B", "0D", "2C"], n)})
    cr, ce = np.array(["P1", "P2", "P3"] * 20), np.array(["P1", "P2", "P3"] * 14)[:40]
    fr, fe = np.where(cr == "P3", "Facultad B", "Facultad A"), np.where(ce == "P3", "Facultad B", "Facultad A")
    ramos = pd.DataFrame({"facultad": fr, "cod_programa": cr, "codigo": [f"C{(i // 3) % 12}" for i in range(60)],
                          "nombre": [f"Curso {(i // 3) % 12}" for i in range(60)], "depto": "DM", "semestre": [1 + i % 4 for i in range(60)],
                          "intentos": 80, "reprobados": 30})
    esperado = pd.DataFrame({"facultad": fe, "cod_programa": ce, "ventana": ["prueba", "posterior"] * 20, "codigo": [f"C{i % 10}" for i in range(40)],
                             "nombre": [f"Curso {i % 10}" for i in range(40)], "depto": "DM", "depto_desc": "Matemática",
                             "intentos": 100, "observados": 30, "esperados": 25.0, "varianza": 18.0})
    prerreq = pd.DataFrame({"cod_programa": "P1", "catalogo": "1", "codigo_requisito": ["C0", "C1", "C2"], "codigo_asignatura": ["C1", "C2", "C3"]})
    senales = senales if senales is not None else {"tareas": [{"tarea": "t1", "k": 1, "modelo": "cb_acad", "n_muestra": 100, "senales": []}]}
    esperar = {"comparaciones": [{"tarea": "t1", "k_antes": 1, "k_despues": 2, "de_cada_10_antes": 5.0, "de_cada_10_despues": 6.0}]}
    return VH.construir_documento(t3, t1, y, rng.random(n), t5, causas, ramos=ramos, esperado=esperado, prerreq=prerreq,
                                  senales=senales, esperar_semestre=esperar, programas=programas, oficial=oficial)


def test_every_block_is_published_per_program():
    doc = _documento_completo()
    for bloque in MV.BLOQUES:
        if bloque in DESCRIPTIVOS:
            continue
        assert {"P1", "P2", "P3"} <= set(doc[bloque]), bloque
    assert doc["siguieron"]["P2"]["n"] == 1 and doc["semestres"]["P2"]["n"] == 1                 # a program of ONE student is published
    assert doc["siguieron"]["P1"]["n"] == 149 and doc["siguieron"]["Facultad A"]["n"] == 150
    assert [f["cod_programa"] for f in doc["causales_programa"]["P2"]["filas"]] == ["P2"]
    assert {f["cod_programa"] for f in doc["causales_programa"]["Facultad A"]["filas"]} == {"P1", "P2"}
    assert doc["eliminados"]["P3"]["causales"]["total"] == 150


def test_program_filter_carries_faculty_and_name():
    doc = _documento_completo()
    assert doc["programas"] == [{"codigo": "P2", "nombre": "Dos", "facultad": "Facultad A"},           # by faculty, then by name
                                {"codigo": "P1", "nombre": "Uno", "facultad": "Facultad A"},
                                {"codigo": "P3", "nombre": "Tres", "facultad": "Facultad B"}]
    assert doc["filtros"] == ["Toda la UCN", "Facultad A", "Facultad B"]                           # the existing filters do not change
    assert "programas" in MV.META and "modelos" in MV.META
    meta = json.loads(next(c for b, f, c in MV.filas(doc) if b == "meta"))
    assert meta["programas"] == doc["programas"]
    assert {("siguieron", "P2"), ("siguieron", "Facultad A"), ("siguieron", "Toda la UCN")} <= {(b, f) for b, f, _ in MV.filas(doc)}


def test_without_a_program_dictionary_only_ucn_and_faculties_are_published():
    doc = _documento_completo(programas=None)
    assert doc["programas"] == [] and set(doc["siguieron"]) == {"Toda la UCN", "Facultad A", "Facultad B"}


def test_model_blocks_declare_their_model_and_observed_blocks_null():
    doc = _documento_completo()
    for filtro in ("Toda la UCN", "Facultad B", "P2"):
        for bloque in OBSERVADOS:
            assert doc[bloque][filtro]["modelo"] is None and "modelos" not in doc[bloque][filtro], (bloque, filtro)
    t1 = {"tarea": "T1", "tarea_nombre": "Continuidad", "modelo": "cb_acad", "modelo_nombre": "CatBoost (ingreso + agregados)", "k": 1,
          "corte": "1.er semestre", "tipo": "esperado"}
    for bloque in ("siguieron", "alcance", "perfil_ingreso", "primer_semestre"):
        for filtro in ("Toda la UCN", "P2"):
            m = dict(doc[bloque][filtro]["modelo"])
            assert m.pop("particion").startswith("Prueba") and m == t1, (bloque, filtro)
    e = doc["eliminados"]["P1"]["modelo"]
    assert (e["tarea"], e["tarea_nombre"], e["modelo"], e["k"], e["corte"], e["tipo"]) == ("T5", "Eliminación", "lr_umb", 2, "2.º semestre", "esperado")
    r = doc["ramos_esperado"]["P3"]["modelo"]
    assert (r["tarea"], r["modelo"], r["k"], r["tipo"]) == ("T2", "cb_c_nuevas_ramos_basicos_tipo_ramo", 0, "esperado") and "2023" in r["particion"]
    assert doc["modelos"]["semestres"] is None and doc["modelos"]["siguieron"]["modelo"] == "cb_acad" and doc["modelos"]["por_facultad"]["tarea"] == "T1"


def test_model_description_blocks_do_not_vary_by_population():
    con, sin = _documento_completo(), _documento_completo(programas=None)
    for bloque in DESCRIPTIVOS:
        assert set(con[bloque]) == {"Toda la UCN"} and con[bloque]["Toda la UCN"]["aplica_a_poblacion"] is False, bloque
        assert con[bloque] == sin[bloque]                                                           # the same with or without program filters
        assert con[bloque]["Toda la UCN"]["modelo"] is None and len(con[bloque]["Toda la UCN"]["modelos"]) >= 1
    assert con["senales"]["Toda la UCN"]["modelos"][0]["modelo"] == "cb_acad"
    assert [m["modelo"] for m in con["esperar_semestre"]["Toda la UCN"]["modelos"]] == ["cb_acad", "lr_acad"]


def test_program_blocks_have_no_person_level_keys():
    texto = json.dumps(_documento_completo(), default=int, ensure_ascii=False).lower()
    for prohibido in ("persona_key", "episodio", "docente", "nrc", "seccion", "sección", "rut"):
        assert prohibido not in texto, prohibido


# ------------------------------------------------------------------------------------------- section 1: trajectory of a generation
def _ep(causa, tiempo, *, seg=16, coh=2019, cambio=False, elim=False, **extra):
    return {"cohorte_anio": coh, "seguimiento_max": seg, "causa": causa, "tiempo": tiempo, "cambio_programa": cambio, "eliminado": elim, "matriculado_actual": False, **extra}


def test_cohortes_elegibles_exigen_14_semestres_a_todos_sus_episodios():
    t3 = pd.DataFrame([_ep(0, 14, seg=14), _ep(1, 8, seg=15), _ep(2, 3, seg=14),                      # 2019: minimum 14
                       _ep(0, 13, seg=13, coh=2020), _ep(0, 13, seg=14, coh=2020), _ep(0, 13, seg=15, coh=2020),   # 2020: one episode with 13
                       _ep(1, 5, seg=20, coh=2015), _ep(0, 20, seg=22, coh=2015)])
    assert VH.HORIZONTE_SEM == 14
    assert VH.cohortes_elegibles(t3) == [2015, 2019]


def test_embudo_suma_n_y_respeta_el_orden_de_clases():
    d = pd.DataFrame([_ep(1, 14), _ep(1, 15),                                  # egress inside the horizon / at semester 15 (still enrolled)
                      _ep(2, 5, cambio=True, elim=True),                       # transfer and last state E at once: change of program
                      _ep(2, 5, elim=True), _ep(2, 6), _ep(2, 14), _ep(2, 15),
                      _ep(0, 14), _ep(0, 16),                                  # censored at or after the horizon: enrolled
                      _ep(0, 10)])                                             # censored before the horizon: no information
    clase = VH.clasificar(d)
    assert list(clase) == ["egresado", "matriculado", "cambio_programa", "eliminado", "dejo_ucn", "dejo_ucn", "matriculado",
                           "matriculado", "matriculado", "sin_informacion"]
    assert set(clase) <= set(VH.CLASES)
    b = VH.bloque_trayectoria(d.assign(clase=clase))
    assert b["n"] == 10 and sum(b["embudo"].values()) == b["n"]
    assert b["embudo"] == {"egresados": 1, "matriculados": 4, "cambio_programa": 1, "dejaron_ucn": 2, "eliminados": 1, "sin_informacion": 1}
    assert b["horizonte_sem"] == 14 and b["cohortes"] == [2019, 2019]


def test_traslado_desde_la_especialidad_cuenta_como_cambio():
    d = pd.DataFrame([_ep(2, 4, cambio=True), _ep(2, 4)])                      # the first one: transfer recorded on the specialty episode
    assert list(VH.clasificar(d)) == ["cambio_programa", "dejo_ucn"]
    assert "episodio_especialidad_id" in VH.Q_T3 and "IN (s.episodio_id, s.episodio_especialidad_id)" in VH.Q_T3
    assert "neural_mart.programa_traslados" in VH.Q_T3 and "s.k = 0" in VH.Q_T3 and "seguimiento_max >=" not in VH.Q_T3


def test_la_eleccion_de_especialidad_no_es_cambio_de_carrera():
    """Only transfers that count as leaving the origin (``cuenta_abandono``, the T4 rule) make an exit a program change: a Plan Comun
    student who chose a specialty and later left the UCN is a «dejó la UCN», not a «cambio de carrera»."""
    cambio = VH.Q_T3.split("AS cambio_programa")[0].rsplit("EXISTS", 1)[1]
    assert "t.cuenta_abandono" in cambio


def test_primer_anio_esta_dentro_de_las_salidas():
    d = pd.DataFrame([_ep(2, 1, cambio=True), _ep(2, 2), _ep(2, 2, elim=True), _ep(2, 3, elim=True), _ep(2, 9), _ep(1, 8), _ep(0, 14)])
    b = VH.bloque_trayectoria(d.assign(clase=VH.clasificar(d)))
    p = b["primer_anio"]
    assert p == {"dejaron": 3, "cambio_programa": 1, "dejaron_ucn": 1, "eliminados": 1}
    assert p["dejaron"] <= b["embudo"]["cambio_programa"] + b["embudo"]["dejaron_ucn"] + b["embudo"]["eliminados"]
    assert p["dejaron"] == p["cambio_programa"] + p["dejaron_ucn"] + p["eliminados"]


def test_semestres_suman_las_bajas_del_embudo():
    rng = np.random.default_rng(4)
    n = 400
    causa = rng.choice([0, 1, 2], size=n, p=[0.3, 0.2, 0.5])
    d = pd.DataFrame({"cohorte_anio": 2019, "seguimiento_max": 15, "causa": causa, "tiempo": np.where(causa == 0, 14, rng.integers(1, 16, n)),
                      "cambio_programa": (causa == 2) & (rng.random(n) < 0.2), "eliminado": (causa == 2) & (rng.random(n) < 0.3)})
    d["clase"] = VH.clasificar(d)
    b = VH.bloque_semestres(d)
    t = VH.bloque_trayectoria(d)
    assert len(b["filas"]) == 14 and b["n"] == t["n"]
    assert sum(f["cambio_programa"] + f["dejan_ucn"] + f["eliminados"] for f in b["filas"]) == b["bajas"]
    assert b["bajas"] == t["embudo"]["cambio_programa"] + t["embudo"]["dejaron_ucn"] + t["embudo"]["eliminados"]
    assert all(f["dejan"] == f["cambio_programa"] + f["dejan_ucn"] for f in b["filas"])
    assert b["bajas_primer_anio"] == t["primer_anio"]["dejaron"]
    assert b["pct_bajas_primer_anio"] == pytest.approx(b["bajas_primer_anio"] / b["bajas"])


def test_trayectoria_vacia_es_none():
    vacio = pd.DataFrame({"cohorte_anio": [], "seguimiento_max": [], "causa": [], "tiempo": [], "cambio_programa": [], "eliminado": [],
                          "clase": []})
    assert VH.bloque_trayectoria(vacio) is None and VH.bloque_semestres(vacio) is None
    assert VH.cohortes_elegibles(vacio) == []


def _t3_documento():
    """Two programs: P1 has cohorts 2019 (eligible) and 2022; P9 only has the 2022 cohort, which has too little follow-up."""
    filas = []
    for i in range(30):
        filas.append(dict(_ep([1, 2, 0][i % 3], [8, 4, 14][i % 3], seg=14 + i % 2, cambio=i % 6 == 1), episodio_id=i, cod_programa="P1",
                          programa="Uno", facultad="Facultad A", duracion_nominal_sem=10, tiempo_titulacion=np.nan))
    for i in range(10):
        filas.append(dict(_ep(0, 4, seg=4, coh=2022), episodio_id=100 + i, cod_programa="P9", programa="Nueve", facultad="Facultad A",
                          duracion_nominal_sem=8, tiempo_titulacion=np.nan))
    return pd.DataFrame(filas)


def test_documento_trayectoria_usa_solo_cohortes_elegibles_y_los_mismos_episodios():
    t3 = _t3_documento()
    prog = pd.DataFrame({"nombre_programa": ["Uno", "Nueve"], "facultad_nombre": "Facultad A"}, index=pd.Index(["P1", "P9"], name="cod_programa"))
    t1 = pd.DataFrame({"facultad": "Facultad A", "cohorte_anio": 2022, "cod_programa": ["P1", "P9"] * 5})
    t5 = pd.DataFrame({"facultad": "Facultad A", "cohorte_anio": 2022, "cod_programa": "P1", "resultado": "continua", "p": 0.1}, index=range(4))
    causas = pd.DataFrame({"facultad": ["Facultad A"], "cod_programa": ["P1"], "cod_causal": ["0B"]})
    d = VH.construir_documento(t3, t1, np.zeros(10, dtype=int), np.zeros(10), t5, causas, programas=prog)
    assert d["horizonte_sem"] == 14
    assert d["cohortes"]["trayectoria"] == d["cohortes"]["semestres"] == d["cohortes"]["tiempo_egreso"] == [2019, 2019]
    u = d["trayectoria"][VH.UCN]
    assert u["n"] == 30 and d["semestres"][VH.UCN]["n"] == 30 and d["tiempo_egreso"][VH.UCN]["n"] == 30
    assert sum(u["embudo"].values()) == 30 and "trayectoria" in VH.BLOQUES_OBSERVADOS
    assert "P9" not in d["trayectoria"] and "P9" not in d["semestres"] and "P9" not in d["tiempo_egreso"]      # no generation with 7 years: no trajectory
    assert "P9" in d["siguieron"]                                                                            # the other sections still show the program
    assert d["trayectoria"]["P1"]["n"] == 30 and d["modelos"]["trayectoria"] is None and d["trayectoria"]["P1"]["modelo"] is None
    texto = json.dumps(d, default=int).lower()
    for prohibido in ("persona_key", "episodio", "rut"):
        assert prohibido not in texto


# ---------------------------------------------------------------------------- section 3: eliminated by calendar year and person
def _causas_anuales():
    """Eliminations of 3 programs in 2 faculties over 2023-2025 (+ a 202610 row outside the window). ``a1`` has an academic elimination and an
    administrative closure in 2023 (counts once, academically); ``x`` two academic eliminations (counts once, in the FIRST: program P3);
    ``b2`` (2024) and ``e`` (2025) are administrative closures only: apart, never in the academic series."""
    filas = [("a1", "P1", "202310", "0B"), ("a1", "P2", "202320", "0D"),
             ("x", "P3", "202310", "2B"), ("x", "P1", "202320", "2B"),
             ("a2", "P1", "202410", "0B"), ("b1", "P3", "202410", "2B"), ("b2", "P3", "202420", "84"),
             ("c", "P3", "202510", "0A"), ("d", "P1", "202510", "5B"), ("e", "P2", "202520", "5I"),
             ("z", "P1", "202610", "5B")]
    fac = {"P1": "Facultad A", "P2": "Facultad A", "P3": "Facultad B"}
    return pd.DataFrame([{"persona_key": p, "episodio_id": i, "cod_programa": c, "programa": f"Programa {c}", "facultad": fac[c],
                          "periodo": per, "cod_causal": cau} for i, (p, c, per, cau) in enumerate(filas)])


def _matricula_anual():
    """Banner enrollment (1st semester) of 2023-2025: ``m1`` is in two programs of two faculties."""
    filas = []
    for anio in (2023, 2024, 2025):
        for p, c in (("m1", "P1"), ("m1", "P3"), ("m2", "P1"), ("m3", "P2"), ("m4", "P3"), ("m5", "P3")):
            filas.append({"anio": anio, "sem": "10", "persona_key": p, "cod_programa": c, "facultad": "Facultad B" if c == "P3" else "Facultad A"})
    return pd.DataFrame(filas)


def _matricula_2026():
    return pd.DataFrame([{"anio": 2026, "sem": "10", "persona_key": f"n{i}", "cod_programa": "P1", "facultad": "Facultad A"} for i in range(5)])


def _documento_anual(oficial=None, matricula="si"):
    rng = np.random.default_rng(8)
    n = 60
    fac = np.array(["Facultad A", "Facultad B"])[rng.integers(0, 2, n)]
    cod = np.where(fac == "Facultad A", "P1", "P3")
    t3 = _t3(n).assign(facultad=fac, cod_programa=cod, cohorte_anio=2018, programa="Prog", duracion_nominal_sem=10)
    t1 = pd.DataFrame({"facultad": fac, "cod_programa": cod, "cohorte_anio": 2022})
    t5 = pd.DataFrame({"facultad": fac, "cod_programa": cod, "cohorte_anio": 2022, "resultado": "continua", "p": 0.1})
    prog = pd.DataFrame({"nombre_programa": ["Uno", "Dos", "Tres"], "facultad_nombre": ["Facultad A", "Facultad A", "Facultad B"]},
                        index=pd.Index(["P1", "P2", "P3"], name="cod_programa"))
    return VH.construir_documento(t3, t1, (rng.random(n) < 0.2).astype(int), rng.random(n), t5, _causas_anuales(), programas=prog,
                                  matricula=(pd.concat([_matricula_anual(), _matricula_2026()], ignore_index=True) if matricula == "2026"
                                             else _matricula_anual() if matricula == "si" else None), oficial=oficial)


def _por_anio(doc, filtro):
    return {a["anio"]: a for a in doc["eliminados"][filtro]["por_anio"]}


def test_persona_eliminada_dos_veces_el_mismo_anio_cuenta_una_vez():
    from evaluation import vista_egreso as VE

    d = VE.primera_academica(_causas_anuales())
    assert len(d) == len(d.drop_duplicates("persona_key")) == 7                    # one row per person (z is 2026: the caller cuts the window); b2 and e are administrative only
    primera = d.set_index("persona_key")
    assert primera.loc["a1", "cod_programa"] == "P1" and primera.loc["x", "cod_programa"] == "P3"      # the FIRST academic elimination, not the last
    doc = _documento_anual()
    assert _por_anio(doc, VH.UCN)[2023]["eliminados"] == 2                         # a1 and x, not 4 episodes
    assert _por_anio(doc, "Facultad A")[2023]["eliminados"] == 1 and _por_anio(doc, "Facultad B")[2023]["eliminados"] == 1
    assert [_por_anio(doc, VH.UCN)[a]["administrativos"] for a in (2023, 2024, 2025)] == [0, 1, 1]      # a1's closure is inside his academic year


def test_causales_del_anio_suman_el_total_del_anio():
    doc = _documento_anual()
    for filtro, bloque in doc["eliminados"].items():
        for a in bloque["por_anio"]:
            assert sum(c["n"] for c in a["causales"]) == a["eliminados"], (filtro, a["anio"])
            assert [c["grupo"] for c in a["causales"]] == list(VH.GRUPOS_ACADEMICOS)


def test_filas_de_programa_suman_el_total_de_la_facultad_en_cada_anio():
    doc = _documento_anual()
    for anio in (2023, 2024, 2025):
        a = sum(_por_anio(doc, p).get(anio, {"eliminados": 0})["eliminados"] for p in ("P1", "P2"))
        assert a == _por_anio(doc, "Facultad A")[anio]["eliminados"]
        total = sum(_por_anio(doc, f).get(anio, {"eliminados": 0})["eliminados"] for f in ("Facultad A", "Facultad B"))
        assert total == _por_anio(doc, VH.UCN)[anio]["eliminados"]
    for filtro, bloque in doc["causales_programa"].items():
        for anio in bloque["anios"]:
            assert anio["total"] == sum(f["total"] for f in anio["filas"]) == _por_anio(doc, filtro)[anio["anio"]]["eliminados"]
            assert all(sum(c["n"] for c in f["causales"]) == f["total"] for f in anio["filas"])
            assert all(c["grupo"] in VH.GRUPOS_ACADEMICOS for f in anio["filas"] for c in f["causales"])
        assert "filas" in bloque and "desde" in bloque and "hasta" in bloque                  # the inherited fields stay


def test_totales_heredados_igualan_por_anio():
    doc = _documento_anual()
    for filtro, bloque in doc["eliminados"].items():
        assert bloque["totales"] == [{"anio": a["anio"], "eliminados": a["eliminados"], "parcial": a["parcial"]} for a in bloque["por_anio"]], filtro
        completos = [t for t in bloque["totales"] if not t["parcial"]]
        assert bloque["clave"] == {k: completos[-1][k] for k in ("anio", "eliminados")}               # the headline is the last FULL year, never 2026
    assert doc["eliminados"][VH.UCN]["anio_resumen"] == 2025
    d = pd.DataFrame({"persona_key": ["a", "a", "b"], "episodio_id": [1, 2, 3], "periodo": ["202010", "202020", "202010"], "cod_causal": "0B"})
    assert VH.bloque_totales(d) == [{"anio": 2020, "eliminados": 2}]


def test_matriculados_son_personas_distintas_del_filtro():
    doc = _documento_anual()
    # enrolled persons united with the persons of the numerator (c and d are eliminated and not enrolled in this example)
    assert _por_anio(doc, VH.UCN)[2025]["matriculados"] == 7                       # m1 is in two programs: one person; + c, d
    assert _por_anio(doc, "Facultad A")[2025]["matriculados"] == 4 and _por_anio(doc, "Facultad B")[2025]["matriculados"] == 4
    assert _por_anio(doc, "P1")[2025]["matriculados"] == 3 and _por_anio(doc, "P3")[2025]["matriculados"] == 4
    a = _por_anio(doc, VH.UCN)[2025]
    assert a["fuente_matriculados"] == "banner" and a["pct"] == pytest.approx(a["eliminados"] / 7)
    sin = _por_anio(_documento_anual(matricula="no"), VH.UCN)[2025]
    assert sin["matriculados"] is None and sin["pct"] is None and sin["fuente_matriculados"] is None


def test_anio_resumen_es_2025_aunque_haya_filas_de_202610():
    doc = _documento_anual()
    assert any(r == "202610" for r in _causas_anuales()["periodo"])
    assert doc["eliminados"][VH.UCN]["anio_resumen"] == 2025 and 2026 in _por_anio(doc, VH.UCN)
    assert all(b["anio_resumen"] == 2025 for b in doc["eliminados"].values())


def test_el_ano_2026_se_publica_parcial_con_sus_conteos_y_sin_tasa_ni_cuadre_ni_volvieron():
    oficial = {"indicadores": {"matricula_pregrado": {VH.UCN: {"2026": {"numerador": None, "denominador": 9, "pct": None, "nivel": "ucn"}}}}}
    doc = _documento_anual(oficial=oficial, matricula="2026")
    a = _por_anio(doc, VH.UCN)
    assert a[2026]["parcial"] is True and a[2026]["periodos_cerrados"] == ["202610"] and a[2026]["sin_tasa"] == "anio_parcial"
    assert a[2026]["eliminados"] == 1 and a[2026]["matriculados"] == 6                                      # z + the 5 persons enrolled in 2026-1
    assert a[2026]["pct"] is None and a[2026]["cuadre"] is None and a[2026]["volvieron"] is None
    assert sum(c["n"] for c in a[2026]["causales"]) == a[2026]["eliminados"]
    for anio in (2023, 2024, 2025):                                                                         # the full years are untouched
        assert a[anio]["parcial"] is False and a[anio]["periodos_cerrados"] == [f"{anio}10", f"{anio}20"] and a[anio]["sin_tasa"] is None
        assert a[anio]["pct"] is not None
    assert a[2025]["volvieron"] is None                                                                      # 2026 is not a full next year
    assert [t["parcial"] for t in doc["eliminados"][VH.UCN]["totales"]][-2:] == [False, True]
    assert VH.verificar_conciliacion(doc) == []


def test_causales_por_programa_trae_2026_parcial_y_no_lo_suma_al_periodo_completo():
    doc = _documento_anual()
    b = doc["causales_programa"][VH.UCN]
    por = {a["anio"]: a for a in b["anios"]}
    assert por[2026]["parcial"] is True and por[2026]["periodos_cerrados"] == ["202610"] and por[2026]["total"] == 1
    assert por[2025]["parcial"] is False and b["hasta"] == VH.PERIODO_TOTALES_HASTA
    assert sum(f["total"] for f in b["filas"]) == sum(a["total"] for a in b["anios"] if not a["parcial"])     # the period total is full years only
    assert por[2026]["total"] == _por_anio(doc, VH.UCN)[2026]["eliminados"]


def test_las_consultas_anuales_no_leen_nada_despues_del_corte():
    assert VH.PERIODO_ANUAL_HASTA == VH.CORTE_SEGUIMIENTO == "202610" and VH.ANIO_COMPLETO_HASTA == 2025 and VH.ANIO_PARCIAL == 2026
    assert "e.periodo <= %s" in VH.Q_MATRICULA and "e.periodo <= %s" in VH.Q_CAUSAS and "AND periodo <= %s" in VH.Q_T3
    assert VH.Q_MATRICULA.count("%s") == 3 and VH.Q_CAUSAS.count("%s") == 1 and VH.Q_T3.count("%s") == 2
    assert VH.periodos_cerrados_anio(2026) == ["202610"] and VH.periodos_cerrados_anio(2025) == ["202510", "202520"]
    assert VH.anio_parcial(2026) and not VH.anio_parcial(2025)


def test_cuadre_de_matricula_solo_en_ucn():
    oficial = {"indicadores": {"matricula_pregrado": {VH.UCN: {"2025": {"numerador": None, "denominador": 9, "pct": None, "nivel": "ucn"}}}}}
    doc = _documento_anual(oficial=oficial)
    c = _por_anio(doc, VH.UCN)[2025]["cuadre"]
    assert c["indicador"] == "matricula_pregrado" and c["oficial"]["denominador"] == 9 and c["neural"]["denominador"] == 7
    assert c["diferencia"][0]["concepto"] == "doble_programa" and c["diferencia"][0]["n"] == 6 - 5       # 6 person-program rows, 5 persons
    conceptos = {f["concepto"]: f["n"] for f in c["diferencia"]}
    assert conceptos["eliminados_sin_matricula"] == -2 and conceptos["solo_segundo_semestre"] == 0   # c and d have no enrollment
    assert sum(f["n"] for f in c["diferencia"]) == 9 - 7 and c["diferencia"][-1]["concepto"] == "otra_diferencia"
    assert _por_anio(doc, VH.UCN)[2024]["cuadre"]["oficial"] is None               # SIES has no figure for 2024 in this example
    for filtro in ("Facultad A", "Facultad B", "P1", "P3"):
        assert all(a["cuadre"] is None for a in doc["eliminados"][filtro]["por_anio"]), filtro
    sin = _por_anio(_documento_anual(), VH.UCN)[2025]["cuadre"]
    assert sin["oficial"] is None and sin["diferencia"] == []


def test_matricula_banner_excluye_la_matricula_en_tramite():
    assert "de.clase_estado = 'matricula'" in VH.Q_MATRICULA and "de.cod_estado <> 'J'" in VH.Q_MATRICULA
    assert "p.id_nivel = 1" in VH.Q_MATRICULA and "('IN', 'PE', 'IE')" in VH.Q_MATRICULA and "NOT e.es_correccion_sistema" in VH.Q_MATRICULA
    assert "IN ('10', '20')" in VH.Q_MATRICULA and "AS sem" in VH.Q_MATRICULA                        # any regular semester; ``sem`` names the SIES one


# ----------------------------------------------------------------------------- reconciliation lines and the sum check (task 5)
def _ofi(indicador, filtro, cifras, nivel="ucn"):
    """``{"indicadores": ...}`` as ``vista_oficial.cargar_oficial`` returns it; ``cifras`` = ``{periodo: (numerador, denominador)}``."""
    return {"indicadores": {indicador: {filtro: {str(p): {"numerador": a, "denominador": b, "pct": None, "nivel": nivel}
                                                 for p, (a, b) in cifras.items()}}}}


def _tray(n_extra=0):
    """10 episodes of cohort 2019: 2 transfers in semester 1, a leave and an elimination in semester 2, a leave in semester 9."""
    filas = [dict(_ep(2, 1, cambio=True)) for _ in range(2)] + [_ep(2, 2), _ep(2, 2, elim=True), _ep(2, 9)] + [_ep(1, 8), _ep(1, 10)]
    filas += [_ep(0, 14), _ep(0, 14), _ep(0, 15)]
    d = pd.DataFrame(filas)
    return d.assign(clase=VH.clasificar(d), duracion_nominal_sem=10, tiempo_titulacion=[np.nan] * 5 + [8.0, 12.0, np.nan, np.nan, np.nan],
                    reingreso=[True, False, False, True, False, False, True, False, False, False])


def _tray_cohortes():
    """20 episodes in two cohorts: 2015 (12, 10 enrolled the year after) and 2016 (8, 6 enrolled), with the columns of ``_tray``."""
    filas = [_ep(0, 14, coh=2015) for _ in range(12)] + [_ep(0, 14, coh=2016) for _ in range(8)]
    d = pd.DataFrame(filas)
    return d.assign(clase=VH.clasificar(d), duracion_nominal_sem=10, tiempo_titulacion=np.nan, reingreso=False,
                    matriculado_siguiente=[True] * 10 + [False] * 2 + [True] * 6 + [False] * 2)


def test_por_cohorte_suma_exacto_al_cuadre():
    filas = VH.retencion_por_cohorte(_tray_cohortes(), _ofi("retencion_1er_anio", VH.UCN, {2015: (9, 11), 2016: (7, 9)}), VH.UCN, True)
    assert [f["cohorte"] for f in filas] == [2015, 2016]
    assert filas[0]["neural"] == {"numerador": 10, "denominador": 12}
    assert filas[1]["oficial"] == {"numerador": 7, "denominador": 9}
    assert sum(f["neural"]["denominador"] for f in filas) == 20


def test_por_cohorte_sin_cifra_oficial_lleva_oficial_nulo():
    filas = VH.retencion_por_cohorte(_tray_cohortes(), None, VH.UCN, False)
    assert all(f["oficial"] is None for f in filas) and len(filas) == 2


def test_por_cohorte_sin_columna_es_vacio():
    assert VH.retencion_por_cohorte(_tray_cohortes().drop(columns="matriculado_siguiente"), None, VH.UCN, False) == []


def test_cuadre_de_retencion_trae_por_cohorte_y_titulacion_no():
    d = _tray_cohortes()
    b = VH.bloque_trayectoria(d)
    cuadres = {c["indicador"]: c for c in VH.cuadres_trayectoria(d, b, _ofi("retencion_1er_anio", VH.UCN, {2015: (9, 11), 2016: (7, 9)}), VH.UCN)}
    ret = cuadres["retencion_1er_anio"]
    assert [f["cohorte"] for f in ret["por_cohorte"]] == [2015, 2016]
    assert ret["por_cohorte"][0]["oficial"] == {"numerador": 9, "denominador": 11}
    assert sum(f["neural"]["numerador"] for f in ret["por_cohorte"]) == ret["neural"]["numerador"] == 16
    assert "por_cohorte" not in cuadres["titulacion_oportuna"]
    sin = VH.cuadres_trayectoria(d, b, None, VH.UCN)[0]
    assert len(sin["por_cohorte"]) == 2 and all(f["oficial"] is None for f in sin["por_cohorte"])      # no official figure: Neural rows alone


def test_por_cohorte_cubre_la_cohorte_oficial_sin_entradas_neural_y_el_documento_concilia():
    d = _tray_cohortes().assign(cohorte_anio=lambda x: x["cohorte_anio"].replace(2016, 2017))      # Neural has 2015 and 2017, no entry of 2016
    ofi = _ofi("retencion_1er_anio", VH.UCN, {2015: (9, 11), 2016: (7, 9), 2017: (6, 8)})          # SIES has the three cohorts
    b = VH.bloque_trayectoria(d)
    assert b["cohortes"] == [2015, 2017]
    c = VH.cuadres_trayectoria(d, b, ofi, VH.UCN)[0]
    filas = c["por_cohorte"]
    assert [f["cohorte"] for f in filas] == [2015, 2016, 2017]
    assert filas[1] == {"cohorte": 2016, "oficial": {"numerador": 7, "denominador": 9}, "neural": {"numerador": 0, "denominador": 0}}
    assert sum(f["oficial"]["denominador"] for f in filas) == c["oficial"]["denominador"] == 28
    assert sum(f["neural"]["denominador"] for f in filas) == c["neural"]["denominador"] == 20
    doc = {"trayectoria": {VH.UCN: {"n": b["n"], "embudo": b["embudo"], "primer_anio": b["primer_anio"], "cuadre": [c]}}}
    assert not any("cohortes" in m for m in VH.verificar_conciliacion(doc))
    assert [f["cohorte"] for f in VH.retencion_por_cohorte(d, None, VH.UCN, False, [2015, 2016, 2017])] == [2015, 2017]   # no figure: entries only
    assert [f["cohorte"] for f in VH.retencion_por_cohorte(d, ofi, VH.UCN, True, [2015, 2016])] == [2015, 2016, 2017]   # entries outside the range keep their row


def test_la_regla_por_cohorte_revisa_tambien_el_lado_oficial():
    base = _documento_completo(oficial=_ofi("retencion_1er_anio", VH.UCN, {2018: (300, 330), 2022: (280, 310)}))
    assert VH.verificar_conciliacion(base) == []
    for nombre, mutar in {
        "oficial no suma": lambda c: c["por_cohorte"][0]["oficial"].__setitem__("denominador", c["por_cohorte"][0]["oficial"]["denominador"] + 1),
        "oficial nulo": lambda c: c["por_cohorte"][0].__setitem__("oficial", None),
    }.items():
        for bloque in ("trayectoria", "siguieron"):
            doc = copy.deepcopy(base)
            c = doc[bloque][VH.UCN]["cuadre"][0]
            assert c["oficial"] and c["por_cohorte"], (nombre, bloque)
            mutar(c)
            assert any("cohortes" in m and bloque in m for m in VH.verificar_conciliacion(doc)), (nombre, bloque)


def test_bloque_tiempo_lleva_la_sede():
    from evaluation import vista_egreso as VE

    d = pd.DataFrame({"cod_programa": ["A"] * 3 + ["B"] * 3, "programa": ["Uno"] * 3 + ["Dos"] * 3, "duracion_nominal_sem": 10,
                      "seguimiento_max": 16, "cohorte_anio": 2019, "cambio_programa": False, "eliminado": False,
                      "tiempo": 12, "causa": 1, "sede": [1] * 3 + [2] * 3})
    assert {f["cod_programa"]: f["sede"] for f in VE.bloque_tiempo(d)["filas"]} == {"A": "Antofagasta", "B": "Coquimbo"}
    assert all(f["sede"] is None for f in VE.bloque_tiempo(d.drop(columns="sede"))["filas"])
    assert all(f["sede"] is None for f in VE.bloque_tiempo(d.assign(sede=None))["filas"])


def test_retencion_de_trayectoria_cuenta_el_cambio_como_retenido():
    d = _tray()
    b = VH.bloque_trayectoria(d)
    assert b["n"] == 10 and b["primer_anio"] == {"dejaron": 4, "cambio_programa": 2, "dejaron_ucn": 1, "eliminados": 1}
    c = next(x for x in VH.cuadres_trayectoria(d, b, _ofi("retencion_1er_anio", VH.UCN, {2019: (8, 9)}), VH.UCN) if x["indicador"] == "retencion_1er_anio")
    assert c["periodo"] == "cohortes 2019 a 2019" and c["nivel_oficial"] == "ucn"
    assert c["neural"]["denominador"] == 10 and c["neural"]["numerador"] == 10 - (1 + 1)          # the 2 transfers are retained; later exits are not first-year exits
    assert c["oficial"]["denominador"] == 9 and sum(f["n"] for f in c["diferencia"]) == 9 - 10
    assert c["fuente"] == "SIES (dai_indicadores.mv_retencion_carrera)"


def test_cuadre_de_trayectoria_sin_cifra_oficial_la_nombra_y_no_la_oculta():
    d = _tray()
    b = VH.bloque_trayectoria(d)
    sin = VH.cuadres_trayectoria(d, b, None, "Facultad A")
    assert [c["indicador"] for c in sin] == ["retencion_1er_anio", "titulacion_oportuna"] and all(c["oficial"] is None for c in sin)
    assert all(c["diferencia"] == [] and c["nivel_oficial"] is None for c in sin)
    parcial = VH.cuadres_trayectoria(d, b, _ofi("retencion_1er_anio", "Facultad A", {2018: (1, 2)}), "Facultad A")
    assert parcial[0]["oficial"] is None                               # SIES lacks cohort 2019 for this filter: no partial figure
    otro = VH.cuadres_trayectoria(d, b, _ofi("retencion_1er_anio", VH.UCN, {2019: (1, 2)}), "Facultad A")
    assert otro[0]["oficial"] is None                                   # the UCN figure never stands in for a faculty


def test_cuadre_titulacion_cuenta_solo_lo_observable_con_el_plazo_de_hallazgos():
    d = _tray()
    d = pd.concat([d, d.iloc[:1].assign(duracion_nominal_sem=14, seguimiento_max=14, tiempo_titulacion=np.nan)], ignore_index=True)   # not observable
    d["clase"] = VH.clasificar(d)
    b = VH.bloque_trayectoria(d)
    c = next(x for x in VH.cuadres_trayectoria(d, b, _ofi("titulacion_oportuna", VH.UCN, {2019: (2, 10)}), VH.UCN) if x["indicador"] == "titulacion_oportuna")
    assert c["neural"]["denominador"] == 10 and c["neural"]["numerador"] == 2        # 8 <= 12 and 12 <= 12; the 14-semester episode needs 16
    assert sum(f["n"] for f in c["diferencia"]) == 0 and c["diferencia"][-1]["concepto"] == "otra_diferencia"


def test_cuadre_titulacion_sin_plazo_dice_definicion_distinta(monkeypatch):
    from evaluation import vista_oficial as VO

    monkeypatch.setattr(VO, "PLAZO_TITULACION_SEM", None)
    d = _tray()
    b = VH.bloque_trayectoria(d)
    c = next(x for x in VH.cuadres_trayectoria(d, b, _ofi("titulacion_oportuna", VH.UCN, {2019: (2, 10)}), VH.UCN) if x["indicador"] == "titulacion_oportuna")
    assert c["neural"]["numerador"] is None and c["neural"]["pct"] is None
    assert c["diferencia"] == [{"concepto": "definicion_distinta", "etiqueta": "SIES cuenta titulación; Neural mide egreso", "n": 0}]


def _doc_con_sin_facultad(oficial=None):
    rng = np.random.default_rng(21)
    n = 90
    fac = np.array(["Facultad A", "Facultad B", "Sin facultad"])[rng.integers(0, 3, n)]
    cod = np.select([fac == "Facultad A", fac == "Facultad B"], ["P1", "P2"], "P9")
    t3 = _t3(n).assign(facultad=fac, cod_programa=cod, programa="Prog", duracion_nominal_sem=10, cohorte_anio=np.where(rng.random(n) < 0.5, 2022, 2023))
    t3["cambio_programa"] = (t3["causa"] == 2) & (rng.random(n) < 0.3)
    t3["reingreso"] = rng.random(n) < 0.15
    t1 = pd.DataFrame({"facultad": fac, "cod_programa": cod, "cohorte_anio": np.where(rng.random(n) < 0.5, 2022, 2023),
                       "reprobados": np.where(rng.random(n) < 0.2, np.nan, rng.integers(0, 4, n)), "reingreso": rng.random(n) < 0.15})
    t5 = pd.DataFrame({"facultad": fac, "cohorte_anio": 2022, "resultado": "continua", "p": 0.1})
    causas = pd.DataFrame({"facultad": fac, "cod_causal": "0B"})
    doc = VH.construir_documento(t3, t1, (rng.random(n) < 0.15).astype(int), rng.random(n) * 0.3, t5, causas, oficial=oficial)
    return doc, t1, t3


def test_siguieron_trae_por_cohorte_que_suma_el_cuadre_y_la_regla_lo_detecta():
    doc, _, _ = _doc_con_sin_facultad()
    c = doc["siguieron"][VH.UCN]["cuadre"][0]
    assert [f["cohorte"] for f in c["por_cohorte"]] == [2022, 2023]
    assert sum(f["neural"]["denominador"] for f in c["por_cohorte"]) == c["neural"]["denominador"]
    assert sum(f["neural"]["numerador"] for f in c["por_cohorte"]) == c["neural"]["numerador"]
    assert VH.verificar_conciliacion(doc) == []
    c["por_cohorte"][0]["neural"]["numerador"] += 1
    assert any("siguieron" in m for m in VH.verificar_conciliacion(doc))


def test_por_facultad_mas_sin_facultad_suma_n():
    doc, t1, _ = _doc_con_sin_facultad()
    u = doc["siguieron"][VH.UCN]
    assert u["sin_facultad"] == int((t1["facultad"] == "Sin facultad").sum()) > 0
    assert sum(f["n"] for f in doc["por_facultad"]) + u["sin_facultad"] == u["n"]
    assert all(doc["siguieron"][f]["sin_facultad"] == 0 for f in doc["siguieron"] if f != VH.UCN)


def test_cuadre_de_siguieron_cuenta_a_quienes_salieron_en_el_primer_semestre():
    ofi = _ofi("retencion_1er_anio", VH.UCN, {2022: (60, 70), 2023: (70, 80)})
    doc, t1, t3 = _doc_con_sin_facultad(ofi)
    c = doc["siguieron"][VH.UCN]["cuadre"]
    assert len(c) == 1 and c[0]["indicador"] == "retencion_1er_anio" and c[0]["periodo"] == "cohortes 2022 a 2023"
    # the Neural side is the SIES rule over the T3 entries of the test cohorts (leavers of the 1st semester included)
    assert c[0]["neural"] == {"numerador": int(t3["matriculado_siguiente"].sum()), "denominador": len(t3),
                              "pct": pytest.approx(t3["matriculado_siguiente"].mean())}
    assert "salieron_primer_semestre" not in [f["concepto"] for f in c[0]["diferencia"]]
    re = int(t3["reingreso"].sum())
    assert re > 0 and c[0]["diferencia"][0] == {"concepto": "reingreso_otra_carrera", "etiqueta": c[0]["diferencia"][0]["etiqueta"], "n": -re}
    assert c[0]["diferencia"][-1]["concepto"] == "otra_diferencia"
    assert c[0]["oficial"]["denominador"] == 150 and sum(f["n"] for f in c[0]["diferencia"]) == 150 - len(t3)
    salieron = int(((t3["causa"] == 2) & (t3["tiempo"] == 1) & ~t3["cambio_programa"]).sum())
    pu = doc["siguieron"][VH.UCN]["puente"]                                                       # bridge between the SIES entries and the model frame
    assert pu == {"entradas": len(t3), "salieron_primer_semestre": salieron, "sin_t1_otro": len(t3) - salieron - doc["siguieron"][VH.UCN]["n"],
                  "base_modelo": doc["siguieron"][VH.UCN]["n"]}
    assert pu["entradas"] - pu["salieron_primer_semestre"] - pu["sin_t1_otro"] == pu["base_modelo"]
    assert doc["siguieron"]["Facultad A"]["cuadre"][0]["oficial"] is None          # SIES here only has the UCN figure
    assert doc["oficial"] is None or "indicadores" not in doc["oficial"]           # the document keeps only the summary of the official file


def test_verificar_conciliacion_detecta_un_embudo_que_no_suma():
    doc = _documento_completo()
    assert VH.verificar_conciliacion(doc) == []
    doc["trayectoria"]["P1"]["embudo"]["egresados"] += 1
    msgs = VH.verificar_conciliacion(doc)
    assert any("el embudo no suma n" in m and "P1" in m for m in msgs)
    assert all("embudo" in m and "P1" in m for m in msgs)           # the closed cohorts no longer match this funnel either


def test_verificar_conciliacion_revisa_el_puente_de_siguieron():
    import copy

    doc, _, _ = _doc_con_sin_facultad()
    assert VH.verificar_conciliacion(doc) == []
    mal = copy.deepcopy(doc)
    mal["siguieron"][VH.UCN]["puente"]["sin_t1_otro"] += 1
    assert any("puente" in m for m in VH.verificar_conciliacion(mal))


def test_verificar_conciliacion_detecta_cada_regla():
    import copy

    base = _documento_completo()
    cambios = {
        "semestres": lambda d: d["semestres"]["P1"]["filas"][0].__setitem__("eliminados", d["semestres"]["P1"]["filas"][0]["eliminados"] + 1),
        "n distinto": lambda d: d["semestres"]["P3"].__setitem__("n", d["semestres"]["P3"]["n"] + 1),
        "tiempo": lambda d: d["tiempo_egreso"]["P3"]["sin_duracion"].__setitem__("n", 5),
        "causales del año": lambda d: d["eliminados"]["P1"]["por_anio"][0]["causales"][0].__setitem__("n", 99),
        "año de causales_programa": lambda d: d["causales_programa"]["P1"]["anios"][0].__setitem__("total", 99),
        "cuadre": lambda d: d["siguieron"]["P1"].__setitem__("cuadre", [{"oficial": {"denominador": 10}, "neural": {"denominador": 3}, "diferencia": [{"n": 1}]}]),
        "sin_facultad": lambda d: d["siguieron"][VH.UCN].__setitem__("sin_facultad", 5),
        "sin_ramos": lambda d: d["primer_semestre"]["P1"].__setitem__("sin_ramos", 5),
        "por_cohorte": lambda d: d["trayectoria"][VH.UCN]["cuadre"][0]["por_cohorte"][0]["neural"].__setitem__(
            "denominador", d["trayectoria"][VH.UCN]["cuadre"][0]["por_cohorte"][0]["neural"]["denominador"] + 1),
    }
    for nombre, mutar in cambios.items():
        doc = copy.deepcopy(base)
        mutar(doc)
        assert len(VH.verificar_conciliacion(doc)) >= 1, nombre


def test_documento_real_de_ejemplo_concilia():
    doc = _documento_completo(oficial=_ofi("retencion_1er_anio", VH.UCN, {2018: (300, 330), 2022: (280, 310)}))
    assert VH.verificar_conciliacion(doc) == []
    assert doc["trayectoria"][VH.UCN]["cuadre"][0]["oficial"]["denominador"] == 330
    assert doc["siguieron"][VH.UCN]["cuadre"][0]["oficial"]["denominador"] == 310
    for f, b in doc["primer_semestre"].items():
        assert b["n_total"] - b["n"] == b["sin_ramos"], f
    texto = json.dumps(doc, default=int).lower()
    for prohibido in ("persona_key", "episodio", "rut"):
        assert prohibido not in texto


def test_exporter_incluye_trayectoria_y_los_campos_nuevos_del_meta():
    assert "trayectoria" in MV.BLOQUES and "horizonte_sem" in MV.META and "oficial" in MV.META
    doc = {"version": 1, "horizonte_sem": 14, "oficial": {"plazo_titulacion_sem": 2}, "trayectoria": {"Toda la UCN": {"n": 3}, "A": {"n": 1}}}
    filas = MV.filas(doc)
    assert ("trayectoria", "Toda la UCN") in {(b, f) for b, f, _ in filas} and ("trayectoria", "A") in {(b, f) for b, f, _ in filas}
    meta = json.loads(next(c for b, f, c in filas if b == "meta"))
    assert meta["horizonte_sem"] == 14 and meta["oficial"] == {"plazo_titulacion_sem": 2}


def test_la_migracion_035_amplia_el_check_con_trayectoria():
    texto = (SQL.parent / "035_vista_historica_trayectoria.sql").read_text(encoding="utf-8")
    assert len(validate_sql(texto, "035_vista_historica_trayectoria.sql")) >= 2
    for b in ("trayectoria", *(b for b in MV.BLOQUES if b != "generaciones"), "meta"):
        assert f"'{b}'" in texto, b
    assert "persona_key" not in texto.lower() and "episodio_id" not in texto.lower()


def test_la_migracion_036_amplia_el_check_con_generaciones():
    texto = (SQL.parent / "036_vista_historica_generaciones.sql").read_text(encoding="utf-8")
    assert len(validate_sql(texto, "036_vista_historica_generaciones.sql")) >= 2
    for b in ("generaciones", *MV.BLOQUES, "meta", "por_facultad"):
        assert f"'{b}'" in texto, b
    assert "persona_key" not in texto.lower() and "episodio_id" not in texto.lower()


def test_cuadre_de_trayectoria_nombra_los_reingresos_y_cierra():
    d = _tray()
    b = VH.bloque_trayectoria(d)
    for ind, cifras in (("retencion_1er_anio", (8, 9)), ("titulacion_oportuna", (2, 10))):
        c = next(x for x in VH.cuadres_trayectoria(d, b, _ofi(ind, VH.UCN, {2019: cifras}), VH.UCN) if x["indicador"] == ind)
        conceptos = [f["concepto"] for f in c["diferencia"]]
        assert conceptos[0] == "reingreso_otra_carrera" and conceptos[-1] == "otra_diferencia", ind
        assert c["diferencia"][0]["n"] == -(3 if ind == "retencion_1er_anio" else 3)
        assert sum(f["n"] for f in c["diferencia"]) == c["oficial"]["denominador"] - c["neural"]["denominador"]
    sin = VH.cuadres_trayectoria(d.drop(columns="reingreso"), b, _ofi("retencion_1er_anio", VH.UCN, {2019: (8, 9)}), VH.UCN)[0]
    assert [f["concepto"] for f in sin["diferencia"]] == ["otra_diferencia"]               # no column, no invented concept


def test_las_consultas_marcan_el_reingreso_con_un_episodio_anterior_de_pregrado():
    for q, alias in ((VH.Q_T3, "s"), (VH.Q_T1, "s")):
        assert "AS reingreso" in q and "p2.id_nivel = 1" in q and f"e2.periodo_admision < {alias}.periodo_admision" in q
        assert "e2.episodio_id <> s.episodio_id" in q


def test_facultad_con_una_carrera_sin_cifra_oficial_la_nombra_y_cierra_con_poco():
    # P_a is attributed to the faculty figure of SIES, P_b has no SIES group of its own: its entries are named, not left in the remainder
    d = pd.concat([_tray().assign(cod_programa="Pa"), _tray().assign(cod_programa="Pb", reingreso=[False] * 10)], ignore_index=True)
    b = VH.bloque_trayectoria(d)
    ofi = _ofi("retencion_1er_anio", "Facultad A", {2019: (7, 9)}, nivel="facultad")
    ofi["atribucion"] = {"Facultad A": ["Pa"]}
    c = VH.cuadres_trayectoria(d, b, ofi, "Facultad A")[0]
    assert [f["concepto"] for f in c["diferencia"]] == ["programas_sin_cifra_oficial", "reingreso_otra_carrera", "otra_diferencia"]
    assert c["diferencia"][0]["n"] == -10 and c["diferencia"][1]["n"] == -3          # reentries only over the attributed program
    assert c["diferencia"][2]["n"] == 9 - 20 + 10 + 3 and sum(f["n"] for f in c["diferencia"]) == 9 - 20
    assert c["diferencia"][0]["etiqueta"].startswith("Ingresos en carreras sin cifra SIES")
    # a program filter (own figure) and the UCN have every entry attributed: no such row
    ofi_p = _ofi("retencion_1er_anio", "Pa", {2019: (7, 9)}, nivel="programa")
    ofi_p["atribucion"] = {"Facultad A": ["Pa"]}
    cp = VH.cuadres_trayectoria(d[d["cod_programa"] == "Pa"], VH.bloque_trayectoria(d[d["cod_programa"] == "Pa"]), ofi_p, "Pa")[0]
    assert "programas_sin_cifra_oficial" not in [f["concepto"] for f in cp["diferencia"]]
    sin = VH.cuadres_trayectoria(d, b, _ofi("retencion_1er_anio", "Otra", {2019: (7, 9)}), "Facultad A")[0]
    assert sin["oficial"] is None and sin["diferencia"] == []                          # no official figure: no rows


def test_siguieron_de_una_facultad_nombra_las_carreras_sin_cifra_oficial():
    n = 40
    t1 = pd.DataFrame({"facultad": "Facultad A", "cod_programa": ["Pa"] * 30 + ["Pb"] * 10, "cohorte_anio": 2022,
                       "reingreso": [True] * 5 + [False] * 35, "reprobados": 1})
    t3 = _t3(n).assign(facultad="Facultad A", cod_programa=["Pa"] * 30 + ["Pb"] * 10, cohorte_anio=2022, programa="p", duracion_nominal_sem=10)
    t3["tiempo"], t3["causa"] = 1, 2                                               # everybody left in the 1st semester: 30 attributed, 10 not
    t3["reingreso"] = [True] * 5 + [False] * 35
    t3["matriculado_siguiente"] = [True] * 20 + [False] * 20
    ofi = _ofi("retencion_1er_anio", "Facultad A", {2022: (30, 60)}, nivel="facultad")
    ofi["atribucion"] = {"Facultad A": ["Pa"]}
    t5 = pd.DataFrame({"facultad": "Facultad A", "cohorte_anio": 2022, "resultado": "continua", "p": 0.1}, index=range(2))
    doc = VH.construir_documento(t3, t1, np.zeros(n, dtype=int), np.full(n, 0.1), t5, pd.DataFrame({"facultad": ["Facultad A"], "cod_causal": ["0B"]}), oficial=ofi)
    c = doc["siguieron"]["Facultad A"]["cuadre"][0]
    assert [f["concepto"] for f in c["diferencia"]] == ["programas_sin_cifra_oficial", "reingreso_otra_carrera", "otra_diferencia"]
    assert [f["n"] for f in c["diferencia"][:2]] == [-10, -5]                       # reentries only of the attributed program
    assert c["neural"] == {"numerador": 20, "denominador": 40, "pct": 0.5} and sum(f["n"] for f in c["diferencia"]) == 60 - n


def test_carrera_que_sies_no_incluye_en_el_indicador_se_nombra_en_la_facultad_y_no_cambia_la_ucn():
    d = pd.concat([_tray().assign(cod_programa="Pa"), _tray().assign(cod_programa="Pb", reingreso=[False] * 10),
                   _tray().assign(cod_programa="Pc")], ignore_index=True)           # Pa attributed; Pb outside the faculty figure; Pc attributed but excluded by SIES
    b = VH.bloque_trayectoria(d)
    ofi = _ofi("retencion_1er_anio", "Facultad A", {2019: (7, 9)}, nivel="facultad")
    ofi.update({"atribucion": {"Facultad A": ["Pa", "Pc"]}, "excluidos": {"retencion_1er_anio": ["Pc"]}})
    c = VH.cuadres_trayectoria(d, b, ofi, "Facultad A")[0]
    assert [f["concepto"] for f in c["diferencia"]] == ["programa_fuera_del_indicador", "programas_sin_cifra_oficial", "reingreso_otra_carrera", "otra_diferencia"]
    assert [f["n"] for f in c["diferencia"][:3]] == [-10, -10, -3] and sum(f["n"] for f in c["diferencia"]) == 9 - 30
    ucn = _ofi("retencion_1er_anio", VH.UCN, {2019: (7, 9)})
    ucn["excluidos"] = {"retencion_1er_anio": ["Pc"]}
    cu = VH.cuadres_trayectoria(d, b, ucn, VH.UCN)[0]
    assert [f["concepto"] for f in cu["diferencia"]] == ["reingreso_otra_carrera", "otra_diferencia"]       # the whole UCN keeps the reentries alone
    assert cu["diferencia"][0]["n"] == -6 and sum(f["n"] for f in cu["diferencia"]) == 9 - 30


def test_retencion_de_trayectoria_usa_la_matricula_de_banner_del_ano_siguiente():
    d = _tray().assign(matriculado_siguiente=[True, True, False, False, False, True, True, True, False, True])    # 6 enrolled one year after entry
    b = VH.bloque_trayectoria(d)
    c = VH.cuadres_trayectoria(d, b, _ofi("retencion_1er_anio", VH.UCN, {2019: (8, 9)}), VH.UCN)[0]
    assert c["neural"] == {"numerador": 6, "denominador": 10, "pct": pytest.approx(0.6)}            # same entry set, SIES rule
    assert sum(f["n"] for f in c["diferencia"]) == 9 - 10 and c["diferencia"][-1]["concepto"] == "otra_diferencia"
    sin = VH.cuadres_trayectoria(d.drop(columns="matriculado_siguiente"), b, _ofi("retencion_1er_anio", VH.UCN, {2019: (8, 9)}), VH.UCN)[0]
    assert sin["neural"]["numerador"] == 8                                                          # without the flag: the old exit-based count


def test_q_t3_marca_la_matricula_del_primer_semestre_del_ano_siguiente_con_la_regla_de_matricula():
    q = VH.Q_T3
    assert "AS matriculado_siguiente" in q and "s.cohorte_anio + 1" in q and "de.cod_estado <> 'J'" in q
    assert "substr(e.periodo, 5, 2) = '10'" in q and "p3.id_nivel = 1" in q and "('IN', 'PE', 'IE')" in q and "NOT e.es_correccion_sistema" in q


def test_primer_anio_sigue_la_regla_de_banner_y_es_el_complemento_de_la_retencion():
    flag = [True, True, False, False, False, True, True, True, False, True]
    d = _tray().assign(matriculado_siguiente=flag)
    b = VH.bloque_trayectoria(d)
    p = b["primer_anio"]
    assert p["no_siguieron"] == 4 and p["dejaron"] == p["no_siguieron"]                      # the legacy key now equals the complement of retention
    assert p["con_salida_registrada"] == 2 and p["sin_salida_registrada"] == 2               # the two with a T3 exit by semester 2 (index 2 and 3) vs the rest
    assert p["con_salida_registrada"] + p["sin_salida_registrada"] == p["no_siguieron"]
    assert (p["cambio_programa"], p["dejaron_ucn"], p["eliminados"]) == (2, 1, 1)             # registered exits by semester 2 (T3), kept as they were
    c = VH.cuadres_trayectoria(d, b, None, VH.UCN)[0]
    assert c["neural"]["numerador"] == b["n"] - p["no_siguieron"]
    s = VH.bloque_semestres(d)
    assert s["medida"] == "salida_registrada" and s["bajas_primer_anio"] == 4


def test_verificar_conciliacion_exige_que_primer_anio_sea_el_complemento_de_la_retencion():
    import copy

    doc = _documento_completo(oficial=_ofi("retencion_1er_anio", VH.UCN, {2018: (300, 330)}))
    assert VH.verificar_conciliacion(doc) == []
    assert "no_siguieron" in doc["trayectoria"]["P1"]["primer_anio"]
    mal = copy.deepcopy(doc)
    mal["trayectoria"][VH.UCN]["primer_anio"]["no_siguieron"] += 1
    assert any("primer año" in m for m in VH.verificar_conciliacion(mal))
    mal = copy.deepcopy(doc)
    mal["trayectoria"]["P1"]["primer_anio"]["sin_salida_registrada"] += 1
    assert any("primer año" in m for m in VH.verificar_conciliacion(mal))


# ------------------------------------------------------------------------------ per-cohort outcomes ("generaciones")
def _gen_t3():
    """Cohort 2018 (closed: 16 semesters of follow-up everywhere) and cohort 2023 (in progress: 3 to 5 semesters), one program."""
    cerrada = [_ep(1, 8, coh=2018), _ep(1, 15, coh=2018), _ep(2, 5, coh=2018, cambio=True), _ep(2, 6, coh=2018, elim=True),
               _ep(2, 7, coh=2018), _ep(0, 16, coh=2018), _ep(0, 10, coh=2018)]
    en_curso = [_ep(1, 2, seg=3, coh=2023), _ep(2, 1, seg=5, coh=2023, cambio=True), _ep(2, 2, seg=4, coh=2023, elim=True),
                _ep(2, 3, seg=4, coh=2023), _ep(0, 3, seg=3, coh=2023), _ep(0, 5, seg=5, coh=2023)]
    d = pd.DataFrame(cerrada + en_curso)
    d["matriculado_siguiente"] = [True, True, False, False, False, True, True] + [True, False, False, True, True, True]
    # in-progress cohort 2023 (entry 202310, nominal duration 8): the two censored episodes are the last two rows; the first of them is
    # enrolled in 202610 and the second is not
    d["matriculado_actual"] = [False] * 7 + [False, False, False, False, True, False]
    d["periodo_admision"] = ["201810"] * 7 + ["202310"] * 6
    d["duracion_nominal_sem"] = 8
    d["cod_programa"] = "P1"
    return d.assign(clase=VH.clasificar(d))


def test_generaciones_una_fila_por_cohorte_con_resultado_que_suma_n():
    d = _gen_t3()
    b = VH.bloque_generaciones(d, VH.cohortes_elegibles(d), "202520")
    assert b["horizonte_sem"] == 14 and b["corte"] == "202520" and [f["cohorte"] for f in b["filas"]] == [2018, 2023]
    cerrada, curso = b["filas"]
    assert cerrada["estado"] == "cerrada" and cerrada["n"] == 7 and cerrada["pocos_casos"] is True
    assert cerrada["semestres_observados"] == 14                                         # 16 observed, capped at the horizon
    assert cerrada["resultado"] == {"egresados": 1, "matriculados": 2, "cambio_programa": 1, "dejaron_ucn": 1, "eliminados": 1,
                                    "sin_informacion": 1}                                # egress at 15 and the censored 16 are still enrolled
    assert curso["estado"] == "en_curso" and curso["n"] == 6 and curso["semestres_observados"] == 3
    assert curso["resultado"] == {"egresados": 1, "cambio_programa": 1, "dejaron_ucn": 1, "eliminados": 1,
                                  "matriculado_en_plazo": 1, "matriculado_sobre_plazo": 0, "sin_matricula_actual": 1}
    assert all(sum(f["resultado"].values()) == f["n"] for f in b["filas"])


def test_generaciones_siguieron_2do_anio_usa_la_misma_regla_que_la_retencion():
    d = _gen_t3()
    b = VH.bloque_generaciones(d, [2018], "202520")
    assert b["filas"][0]["siguieron_2do_anio"] == {"numerador": 4, "denominador": 7}
    assert b["filas"][1]["siguieron_2do_anio"] == {"numerador": 4, "denominador": 6}
    retenidos = VH.retencion_por_cohorte(d, None, VH.UCN, False)
    assert [(r["neural"]["numerador"], r["neural"]["denominador"]) for r in retenidos] == [(4, 7), (4, 6)]
    corta = d.assign(seguimiento_max=np.where(d["cohorte_anio"] == 2023, 1, d["seguimiento_max"]))
    assert VH.bloque_generaciones(corta, [2018], "202520")["filas"][1]["siguieron_2do_anio"] is None   # year 2 not observed yet
    sin_columna = d.drop(columns="matriculado_siguiente")
    assert all(f["siguieron_2do_anio"] is None for f in VH.bloque_generaciones(sin_columna, [2018], "202520")["filas"])


def test_generaciones_vacio_es_none():
    d = _gen_t3().iloc[0:0]
    assert VH.bloque_generaciones(d, [], "202520") is None


def _documento_generaciones():
    t3 = _gen_t3().assign(episodio_id=range(13), cod_programa=["P1"] * 7 + ["P2"] * 6, programa="Uno", facultad="Facultad A",
                          duracion_nominal_sem=10, tiempo_titulacion=np.nan)
    prog = pd.DataFrame({"nombre_programa": ["Uno", "Dos"], "facultad_nombre": "Facultad A"}, index=pd.Index(["P1", "P2"], name="cod_programa"))
    t1 = pd.DataFrame({"facultad": "Facultad A", "cohorte_anio": 2022, "cod_programa": ["P1", "P2"] * 5})
    t5 = pd.DataFrame({"facultad": "Facultad A", "cohorte_anio": 2022, "cod_programa": "P1", "resultado": "continua", "p": 0.1}, index=range(4))
    causas = pd.DataFrame({"facultad": ["Facultad A"], "cod_programa": ["P1"], "cod_causal": ["0B"]})
    return VH.construir_documento(t3, t1, np.zeros(10, dtype=int), np.zeros(10), t5, causas, programas=prog)


def test_documento_publica_generaciones_en_cada_filtro_y_las_cerradas_igualan_el_embudo():
    doc = _documento_generaciones()
    assert "generaciones" in MV.BLOQUES and set(doc["generaciones"]) >= {VH.UCN, "Facultad A", "P1", "P2"}
    assert doc["generaciones"][VH.UCN]["corte"] == VH.CORTE_SEGUIMIENTO
    assert [f["cohorte"] for f in doc["generaciones"]["P1"]["filas"]] == [2018] and doc["generaciones"]["P2"]["filas"][0]["cohorte"] == 2023
    assert [f["estado"] for f in doc["generaciones"][VH.UCN]["filas"]] == ["cerrada", "en_curso"]
    for f, g in doc["generaciones"].items():
        cerradas = [x["resultado"] for x in g["filas"] if x["estado"] == "cerrada"]
        embudo = (doc["trayectoria"].get(f) or {}).get("embudo", {})
        assert {k: sum(r[k] for r in cerradas) for k in embudo} == embudo, f
    assert "P2" not in doc["trayectoria"]                                              # only in-progress cohorts: no funnel, no closed rows
    assert VH.verificar_conciliacion(doc) == []
    texto = json.dumps(doc["generaciones"], default=int).lower()
    assert all(p not in texto for p in ("persona_key", "episodio", "rut", "modelo", "esperad"))


def test_verificar_conciliacion_detecta_una_generacion_que_no_cuadra_con_el_embudo():
    doc = _documento_generaciones()
    fila = doc["generaciones"][VH.UCN]["filas"][0]
    fila["resultado"]["egresados"] += 1
    fila["resultado"]["matriculados"] -= 1                                              # still adds up to n, but no longer matches the funnel
    msgs = VH.verificar_conciliacion(doc)
    assert len(msgs) == 1 and "generaciones" in msgs[0] and "embudo" in msgs[0] and VH.UCN in msgs[0]


def test_verificar_conciliacion_detecta_una_fila_que_no_suma_n():
    doc = _documento_generaciones()
    doc["generaciones"]["P2"]["filas"][0]["resultado"]["sin_matricula_actual"] += 1
    msgs = VH.verificar_conciliacion(doc)
    assert any("generaciones" in m and "P2" in m for m in msgs)
    doc = _documento_generaciones()
    doc["generaciones"]["P1"]["filas"][0]["resultado"]["eliminados"] += 1
    assert any("generaciones" in m for m in VH.verificar_conciliacion(doc))


# ------------------------------------------------------------------ first-year course failure of each cohort (T2, observed)
def _pa(rows):
    """Aggregated attempts per (episode, period): ``(episodio_id, periodo, evaluados, reprobados)``."""
    return pd.DataFrame(rows, columns=["episodio_id", "periodo", "intentos", "reprobados"])


def _gen_pa(adm, *, coh=None, **extra):
    """One cohort row source: episodes ``{id: periodo_admision}``; every episode closed in 3 semesters is enough for the block."""
    filas = [_ep(0, 3, seg=3, coh=coh or int(a[:4]), episodio_id=i, periodo_admision=a, **extra) for i, a in adm.items()]
    d = pd.DataFrame(filas)
    d["matriculado_siguiente"] = True
    return d


def _fila(d, pa, cohorte, corte="202610"):
    b = VH.bloque_generaciones(d, [], corte, primer_anio=pa)
    return next(f for f in b["filas"] if f["cohorte"] == cohorte)


def test_reprobacion_primer_anio_cuenta_solo_los_dos_primeros_semestres_regulares():
    d = _gen_pa({1: "202210", 2: "202210"})
    pa = _pa([(1, "202210", 5, 1), (1, "202215", 9, 9), (1, "202220", 4, 2), (1, "202310", 6, 6),     # summer and 2nd year are out
              (2, "202210", 3, 0), (2, "202220", 2, 1), (2, "202310", 8, 8)])
    f = _fila(d, pa, 2022)
    assert f["reprobacion_primer_anio"] == {"reprobados": 4, "evaluados": 14, "semestres_contados": 2, "hasta": "202220"}
    assert f["reprobacion_primer_anio_motivo"] is None


def test_reprobacion_primer_anio_admision_del_segundo_semestre_va_de_YYYY20_a_YYYY_mas_1_10():
    d = _gen_pa({1: "202220"})
    pa = _pa([(1, "202210", 7, 7), (1, "202220", 5, 2), (1, "202310", 4, 1), (1, "202320", 9, 9)])
    r = _fila(d, pa, 2022)["reprobacion_primer_anio"]
    assert (r["reprobados"], r["evaluados"], r["semestres_contados"]) == (3, 9, 2)


def test_reprobacion_primer_anio_mezcla_admisiones_10_y_20_de_la_misma_generacion():
    d = _gen_pa({1: "202210", 2: "202220"})
    pa = _pa([(1, "202210", 4, 1), (1, "202220", 4, 1), (1, "202310", 9, 9), (2, "202220", 2, 1), (2, "202310", 2, 0)])
    r = _fila(d, pa, 2022)["reprobacion_primer_anio"]
    assert (r["reprobados"], r["evaluados"]) == (3, 12)


def test_reprobacion_primer_anio_aprobados_sin_intento_evaluado_no_suman():
    d = _gen_pa({1: "202210", 2: "202210"})
    pa = _pa([(1, "202210", 5, 0)])                                                                  # episode 2 has no attempts at all
    r = _fila(d, pa, 2022)["reprobacion_primer_anio"]
    assert (r["reprobados"], r["evaluados"]) == (0, 5)


def test_reprobacion_primer_anio_excluye_los_periodos_201920_y_202010_como_unidades():
    d = _gen_pa({1: "201910", 2: "201920", 3: "202010", 4: "202020"})
    pa = _pa([(1, "201910", 10, 2), (1, "201920", 10, 0), (2, "201920", 10, 0), (2, "202010", 10, 0),
              (3, "202010", 10, 0), (3, "202020", 6, 3), (4, "202020", 4, 1), (4, "202110", 4, 1)])
    # cohort 2019: only 201910 of the 201910 episode counts (the 201920 episode has nothing left): one semester
    f19 = _fila(d, pa, 2019)["reprobacion_primer_anio"]
    assert (f19["reprobados"], f19["evaluados"], f19["semestres_contados"]) == (2, 10, 1)
    # cohort 2020: 202010 is excluded, 202020 counts for the 202010 episode (1 semester); the 202020 episode counts two
    f20 = _fila(d, pa, 2020)["reprobacion_primer_anio"]
    assert (f20["reprobados"], f20["evaluados"], f20["semestres_contados"]) == (5, 14, 1)
    assert _fila(d, pa, 2019)["reprobacion_primer_anio_motivo"] == "pandemia_parcial"
    assert _fila(d, pa, 2020)["reprobacion_primer_anio_motivo"] == "pandemia_parcial"


def test_reprobacion_primer_anio_es_nula_por_pandemia_si_toda_la_ventana_esta_excluida():
    d = _gen_pa({1: "201920"})
    pa = _pa([(1, "201920", 10, 0), (1, "202010", 10, 0)])
    f = _fila(d, pa, 2019)
    assert f["reprobacion_primer_anio"] is None and f["reprobacion_primer_anio_motivo"] == "pandemia"


def test_reprobacion_primer_anio_cohorte_2026_cuenta_solo_202610():
    d = _gen_pa({1: "202610", 2: "202610"})
    pa = _pa([(1, "202610", 5, 1), (2, "202610", 3, 0)])
    r = _fila(d, pa, 2026)["reprobacion_primer_anio"]
    assert (r["reprobados"], r["evaluados"], r["semestres_contados"]) == (1, 8, 1)


def test_reprobacion_primer_anio_es_nula_si_aun_no_hay_semestre_observado_o_faltan_las_entradas():
    d = _gen_pa({1: "202620"})                                                                       # first regular semester is after the cut
    f = _fila(d, _pa([]), 2026)
    assert f["reprobacion_primer_anio"] is None and f["reprobacion_primer_anio_motivo"] == "sin_observar"
    assert VH.bloque_generaciones(d, [], "202610")["filas"][0]["reprobacion_primer_anio"] is None       # no attempts frame at all
    sin_adm = _gen_pa({1: "202210"}).drop(columns="periodo_admision")
    assert VH.bloque_generaciones(sin_adm, [], "202610", primer_anio=_pa([]))["filas"][0]["reprobacion_primer_anio"] is None


def test_reprobacion_primer_anio_observada_sin_notas_es_nula_sin_inventar_cero_de_cero():
    d = _gen_pa({1: "202210"})
    f = _fila(d, _pa([]), 2022)
    assert f["reprobacion_primer_anio"] is None and f["reprobacion_primer_anio_motivo"] == "sin_notas"


def test_documento_con_reprobacion_primer_anio_sigue_conciliando_y_no_publica_personas():
    t3 = _gen_t3().assign(episodio_id=range(13), cod_programa=["P1"] * 7 + ["P2"] * 6, programa="Uno", facultad="Facultad A",
                          duracion_nominal_sem=10, tiempo_titulacion=np.nan,
                          periodo_admision=["201810"] * 7 + ["202310"] * 6)
    prog = pd.DataFrame({"nombre_programa": ["Uno", "Dos"], "facultad_nombre": "Facultad A"}, index=pd.Index(["P1", "P2"], name="cod_programa"))
    t1 = pd.DataFrame({"facultad": "Facultad A", "cohorte_anio": 2022, "cod_programa": ["P1", "P2"] * 5})
    t5 = pd.DataFrame({"facultad": "Facultad A", "cohorte_anio": 2022, "cod_programa": "P1", "resultado": "continua", "p": 0.1}, index=range(4))
    causas = pd.DataFrame({"facultad": ["Facultad A"], "cod_programa": ["P1"], "cod_causal": ["0B"]})
    pa = _pa([(0, "201810", 4, 1), (0, "201820", 4, 1), (7, "202310", 3, 1), (8, "202310", 2, 0), (8, "202320", 2, 1)])
    doc = VH.construir_documento(t3, t1, np.zeros(10, dtype=int), np.zeros(10), t5, causas, programas=prog, primer_anio=pa)
    ucn = {f["cohorte"]: f["reprobacion_primer_anio"] for f in doc["generaciones"][VH.UCN]["filas"]}
    assert (ucn[2018]["reprobados"], ucn[2018]["evaluados"]) == (2, 8) and (ucn[2023]["reprobados"], ucn[2023]["evaluados"]) == (2, 7)
    assert {f["cohorte"]: f["reprobacion_primer_anio"]["evaluados"] for f in doc["generaciones"]["P2"]["filas"]} == {2023: 7}
    assert VH.verificar_conciliacion(doc) == []
    texto = json.dumps(doc["generaciones"], default=int).lower()
    assert all(p not in texto for p in ("persona_key", "episodio", "rut", "periodo_admision"))


# ------------------------------------------------------- SIES first-year retention on every "generaciones" row
def test_generaciones_trae_la_retencion_oficial_de_cada_cohorte_y_nula_sin_cifra():
    d = _gen_t3()
    ofi = _ofi("retencion_1er_anio", VH.UCN, {2018: (9, 11)})                           # SIES has no figure for 2023
    filas = VH.bloque_generaciones(d, [2018], "202520", oficial=ofi, filtro=VH.UCN)["filas"]
    assert filas[0]["retencion_oficial"] == {"numerador": 9, "denominador": 11}
    assert filas[1]["retencion_oficial"] is None
    assert all(f["retencion_oficial"] is None for f in VH.bloque_generaciones(d, [2018], "202520")["filas"])          # no SIES at all
    otro = VH.bloque_generaciones(d, [2018], "202520", oficial=ofi, filtro="Facultad A")["filas"]                     # figure of another filter
    assert all(f["retencion_oficial"] is None for f in otro)


def test_generaciones_y_cuadre_dan_la_misma_cifra_en_cada_cohorte_comun():
    d = _gen_t3()
    ofi = _ofi("retencion_1er_anio", VH.UCN, {2018: (9, 11), 2023: (5, 8)})
    gen = {f["cohorte"]: f for f in VH.bloque_generaciones(d, [2018], "202520", oficial=ofi, filtro=VH.UCN)["filas"]}
    for c in VH.retencion_por_cohorte(d, ofi, VH.UCN, True, [2018, 2023]):
        assert gen[c["cohorte"]]["siguieron_2do_anio"] == c["neural"]
        if c["oficial"] is not None and gen[c["cohorte"]]["retencion_oficial"] is not None:
            assert gen[c["cohorte"]]["retencion_oficial"] == c["oficial"]          # figure vs null is allowed (see next test)


def test_generaciones_conserva_la_cifra_sies_cuando_el_cuadre_la_oculta_por_rango_incompleto():
    d = _gen_t3()
    ofi = _ofi("retencion_1er_anio", VH.UCN, {2018: (9, 11)})                           # SIES lacks 2023: the cuadre range is incomplete
    cuadre = VH.retencion_por_cohorte(d, ofi, VH.UCN, False, [2018, 2023])
    assert all(c["oficial"] is None for c in cuadre)                                    # cuadre hides every per-cohort SIES figure
    fila = VH.bloque_generaciones(d, [2018], "202520", oficial=ofi, filtro=VH.UCN)["filas"][0]
    assert fila["retencion_oficial"] == {"numerador": 9, "denominador": 11}


def test_documento_pasa_el_oficial_a_las_generaciones_de_cada_filtro():
    doc = _documento_generaciones()
    assert all("retencion_oficial" in f for g in doc["generaciones"].values() for f in g["filas"])


# ------------------------------------------- first-year failure by basic-science family (mat / fis / qui) on every "generaciones" row
def _pf(rows):
    """Aggregated family attempts per (episode, period, family): ``(episodio_id, periodo, fam, evaluados, reprobados)``."""
    return pd.DataFrame(rows, columns=["episodio_id", "periodo", "fam", "intentos", "reprobados"])


def _fila_fam(d, pa, pf, cohorte, corte="202610"):
    b = VH.bloque_generaciones(d, [], corte, primer_anio=pa, primer_anio_familias=pf)
    return next(f for f in b["filas"] if f["cohorte"] == cohorte)


def test_ramos_basicos_primer_anio_separa_por_familia_en_la_misma_ventana():
    d = _gen_pa({1: "202210", 2: "202210"})
    pa = _pa([(1, "202210", 8, 3), (1, "202220", 6, 2), (1, "202310", 9, 9), (2, "202210", 5, 1)])
    pf = _pf([(1, "202210", "mat", 3, 2), (1, "202220", "mat", 2, 1), (1, "202220", "fis", 2, 1), (1, "202310", "mat", 9, 9),
              (2, "202210", "qui", 2, 0), (2, "202210", "mat", 1, 0)])
    f = _fila_fam(d, pa, pf, 2022)
    assert f["ramos_basicos_primer_anio"] == {"mat": {"reprobados": 3, "evaluados": 6}, "fis": {"reprobados": 1, "evaluados": 2},
                                              "qui": {"reprobados": 0, "evaluados": 2}}


def test_ramos_basicos_primer_anio_la_suma_de_familias_no_supera_la_reprobacion_total():
    d = _gen_pa({1: "202210", 2: "202220"})
    pa = _pa([(1, "202210", 8, 3), (1, "202220", 6, 2), (2, "202220", 5, 1), (2, "202310", 4, 4)])
    pf = _pf([(1, "202210", "mat", 3, 2), (1, "202220", "fis", 2, 1), (2, "202220", "qui", 2, 1), (2, "202310", "mat", 2, 2)])
    f = _fila_fam(d, pa, pf, 2022)
    fam = f["ramos_basicos_primer_anio"]
    total = f["reprobacion_primer_anio"]
    assert sum(v["evaluados"] for v in fam.values() if v) <= total["evaluados"]
    assert sum(v["reprobados"] for v in fam.values() if v) <= total["reprobados"]


def test_ramos_basicos_primer_anio_excluye_p58_y_es_nula_la_familia_sin_notas():
    d = _gen_pa({1: "201910", 2: "202010"})
    pa = _pa([(1, "201910", 5, 1), (1, "201920", 5, 5), (2, "202020", 4, 1)])
    pf = _pf([(1, "201910", "mat", 3, 1), (1, "201920", "mat", 9, 9), (1, "201920", "fis", 9, 9), (2, "202010", "qui", 7, 7)])
    f = _fila_fam(d, pa, pf, 2019)
    assert f["ramos_basicos_primer_anio"] == {"mat": {"reprobados": 1, "evaluados": 3}, "fis": None, "qui": None}
    q = _fila_fam(d, pa, pf, 2020)["ramos_basicos_primer_anio"]
    assert q == {"mat": None, "fis": None, "qui": None}                                              # 202010 is P58: nothing left to count


def test_ramos_basicos_primer_anio_es_nulo_sin_entradas_o_sin_semestre_observado():
    d = _gen_pa({1: "202210"})
    assert VH.bloque_generaciones(d, [], "202610", primer_anio=_pa([]))["filas"][0]["ramos_basicos_primer_anio"] is None
    d2 = _gen_pa({1: "202620"})
    assert _fila_fam(d2, _pa([]), _pf([]), 2026)["ramos_basicos_primer_anio"] is None


def test_documento_con_ramos_basicos_no_publica_personas():
    t3 = _gen_t3().assign(episodio_id=range(13), cod_programa=["P1"] * 7 + ["P2"] * 6, programa="Uno", facultad="Facultad A",
                          duracion_nominal_sem=10, tiempo_titulacion=np.nan,
                          periodo_admision=["201810"] * 7 + ["202310"] * 6)
    prog = pd.DataFrame({"nombre_programa": ["Uno", "Dos"], "facultad_nombre": "Facultad A"}, index=pd.Index(["P1", "P2"], name="cod_programa"))
    t1 = pd.DataFrame({"facultad": "Facultad A", "cohorte_anio": 2022, "cod_programa": ["P1", "P2"] * 5})
    t5 = pd.DataFrame({"facultad": "Facultad A", "cohorte_anio": 2022, "cod_programa": "P1", "resultado": "continua", "p": 0.1}, index=range(4))
    causas = pd.DataFrame({"facultad": ["Facultad A"], "cod_programa": ["P1"], "cod_causal": ["0B"]})
    pa = _pa([(0, "201810", 4, 1), (7, "202310", 3, 1)])
    pf = _pf([(0, "201810", "mat", 2, 1), (7, "202310", "fis", 2, 1)])
    doc = VH.construir_documento(t3, t1, np.zeros(10, dtype=int), np.zeros(10), t5, causas, programas=prog, primer_anio=pa,
                                 primer_anio_familias=pf)
    ucn = {f["cohorte"]: f["ramos_basicos_primer_anio"] for f in doc["generaciones"][VH.UCN]["filas"]}
    assert ucn[2018]["mat"] == {"reprobados": 1, "evaluados": 2} and ucn[2023]["fis"] == {"reprobados": 1, "evaluados": 2}
    assert VH.verificar_conciliacion(doc) == []
    texto = json.dumps(doc["generaciones"], default=int).lower()
    assert all(p not in texto for p in ("persona_key", "episodio", "rut", "periodo_admision"))



# ------------------------------------------- first-year failure by course type (profesional / basicas / general / otras) and department
def _pt(rows):
    """Aggregated attempts per (episode, period, group, department): ``(episodio_id, periodo, grupo, cod_depto, evaluados, reprobados)``."""
    return pd.DataFrame(rows, columns=["episodio_id", "periodo", "grupo", "cod_depto", "intentos", "reprobados"])


NOMBRES_DEPTO = {"DAMA": "Departamento de Matemáticas", "DAFI": "Departamento de Física", "DATE": "Departamento de Teología Antofagasta",
                 "ECIN": "Escuela de Ingeniería", "ECCE": "Escuela de Ciencias Empresariales"}


def _fila_tipo(d, pa, pt, cohorte, corte="202610", nombres=NOMBRES_DEPTO):
    b = VH.bloque_generaciones(d, [], corte, primer_anio=pa, primer_anio_tipos=pt, nombres_deptos=nombres)
    return next(f for f in b["filas"] if f["cohorte"] == cohorte)


def test_ramos_por_tipo_separa_los_cuatro_grupos_en_la_misma_ventana():
    d = _gen_pa({1: "202210", 2: "202210"})
    pa = _pa([(1, "202210", 12, 5), (1, "202220", 8, 2), (1, "202310", 9, 9), (2, "202210", 6, 1)])
    pt = _pt([(1, "202210", "profesional", "ECIN", 5, 1), (1, "202210", "basicas", "DAMA", 4, 3), (1, "202210", "general", "DATE", 3, 1),
              (1, "202220", "profesional", "ECIN", 6, 1), (1, "202220", "otras", "ECCE", 2, 1), (1, "202310", "profesional", "ECIN", 9, 9),
              (2, "202210", "profesional", "ECIN", 4, 0), (2, "202210", "basicas", "DAFI", 2, 1)])
    t = _fila_tipo(d, pa, pt, 2022)["ramos_por_tipo_primer_anio"]
    assert {k: t[k] for k in ("profesional", "basicas", "general", "otras")} == {
        "profesional": {"reprobados": 2, "evaluados": 15}, "basicas": {"reprobados": 4, "evaluados": 6},
        "general": {"reprobados": 1, "evaluados": 3}, "otras": {"reprobados": 1, "evaluados": 2}}     # 202310 is outside the window


def test_ramos_por_tipo_los_grupos_suman_a_lo_mas_la_reprobacion_total_y_una_clase_sin_notas_es_nula():
    d = _gen_pa({1: "202210"})
    pa = _pa([(1, "202210", 10, 4), (1, "202220", 4, 1)])
    pt = _pt([(1, "202210", "profesional", "ECIN", 8, 3), (1, "202220", "basicas", "DAMA", 3, 1)])
    f = _fila_tipo(d, pa, pt, 2022)
    t = f["ramos_por_tipo_primer_anio"]
    assert t["general"] is None and t["otras"] is None
    grupos = [t[k] for k in ("profesional", "basicas", "general", "otras") if t[k]]
    assert sum(g["evaluados"] for g in grupos) <= f["reprobacion_primer_anio"]["evaluados"]
    assert sum(g["reprobados"] for g in grupos) <= f["reprobacion_primer_anio"]["reprobados"]


def test_ramos_por_tipo_excluye_p58_y_es_nulo_sin_entradas_o_sin_semestre_observado():
    d = _gen_pa({1: "201910"})
    pa = _pa([(1, "201910", 5, 1), (1, "201920", 5, 5)])
    pt = _pt([(1, "201910", "profesional", "ECIN", 3, 1), (1, "201920", "profesional", "ECIN", 9, 9)])
    assert _fila_tipo(d, pa, pt, 2019)["ramos_por_tipo_primer_anio"]["profesional"] == {"reprobados": 1, "evaluados": 3}
    d1 = _gen_pa({1: "202210"})
    assert VH.bloque_generaciones(d1, [], "202610", primer_anio=_pa([]))["filas"][0]["ramos_por_tipo_primer_anio"] is None
    d2 = _gen_pa({1: "202620"})
    assert _fila_tipo(d2, _pa([]), _pt([]), 2026)["ramos_por_tipo_primer_anio"] is None


def test_departamentos_van_con_nombre_ordenados_y_suman_el_total_del_grupo():
    d = _gen_pa({1: "202210"})
    pa = _pa([(1, "202210", 60, 20)])
    pt = _pt([(1, "202210", "profesional", "ECIN", 30, 4), (1, "202210", "profesional", "ECCE", 12, 2), (1, "202210", "basicas", "DAMA", 15, 9),
              (1, "202210", "basicas", "DAFI", 12, 5)])
    t = _fila_tipo(d, pa, pt, 2022)["ramos_por_tipo_primer_anio"]
    assert t["departamentos"] == [
        {"grupo": "profesional", "cod_depto": "ECIN", "nombre": "Escuela de Ingeniería", "reprobados": 4, "evaluados": 30},
        {"grupo": "profesional", "cod_depto": "ECCE", "nombre": "Escuela de Ciencias Empresariales", "reprobados": 2, "evaluados": 12},
        {"grupo": "basicas", "cod_depto": "DAMA", "nombre": "Departamento de Matemáticas", "reprobados": 9, "evaluados": 15},
        {"grupo": "basicas", "cod_depto": "DAFI", "nombre": "Departamento de Física", "reprobados": 5, "evaluados": 12}]
    for g in ("profesional", "basicas"):
        assert sum(x["evaluados"] for x in t["departamentos"] if x["grupo"] == g) == t[g]["evaluados"]
        assert sum(x["reprobados"] for x in t["departamentos"] if x["grupo"] == g) == t[g]["reprobados"]


def test_departamentos_con_menos_de_diez_evaluados_se_juntan_en_otros_departamentos_por_grupo():
    d = _gen_pa({1: "202210", 2: "202210"})
    pa = _pa([(1, "202210", 40, 10), (2, "202210", 10, 3)])
    pt = _pt([(1, "202210", "profesional", "ECIN", 25, 3), (1, "202210", "profesional", "ECCE", 4, 1), (2, "202210", "profesional", "ECCE", 3, 1),
              (1, "202210", "general", "DATE", 9, 1), (2, "202210", "general", "DATE", 1, 0), (1, "202210", "basicas", "DAMA", 5, 2)])
    t = _fila_tipo(d, pa, pt, 2022)["ramos_por_tipo_primer_anio"]
    lista = t["departamentos"]
    assert {"grupo": "profesional", "cod_depto": "ECIN", "nombre": "Escuela de Ingeniería", "reprobados": 3, "evaluados": 25} in lista
    assert {"grupo": "profesional", "cod_depto": None, "nombre": "Otros departamentos", "reprobados": 2, "evaluados": 7} in lista    # ECCE: 4 + 3
    assert {"grupo": "general", "cod_depto": "DATE", "nombre": "Departamento de Teología Antofagasta", "reprobados": 1, "evaluados": 10} in lista
    assert {"grupo": "basicas", "cod_depto": None, "nombre": "Otros departamentos", "reprobados": 2, "evaluados": 5} in lista
    assert all(x["cod_depto"] is None or x["evaluados"] >= VH.MIN_EVALUADOS_DEPTO for x in lista)
    assert sum(1 for x in lista if x["nombre"] == "Otros departamentos" and x["grupo"] == "profesional") == 1
    assert [x["grupo"] for x in lista] == sorted((x["grupo"] for x in lista), key=("profesional", "basicas", "general", "otras").index)
    assert [x["nombre"] for x in lista if x["grupo"] == "profesional"][-1] == "Otros departamentos"                    # "Otros" closes its group


def test_departamento_sin_nombre_conocido_muestra_su_codigo():
    d = _gen_pa({1: "202210"})
    pa = _pa([(1, "202210", 20, 5)])
    pt = _pt([(1, "202210", "otras", "ZZZZ", 12, 5)])
    t = _fila_tipo(d, pa, pt, 2022, nombres={})["ramos_por_tipo_primer_anio"]
    assert t["departamentos"] == [{"grupo": "otras", "cod_depto": "ZZZZ", "nombre": "ZZZZ", "reprobados": 5, "evaluados": 12}]


def test_documento_con_ramos_por_tipo_no_publica_personas():
    t3 = _gen_t3().assign(episodio_id=range(13), cod_programa=["P1"] * 7 + ["P2"] * 6, programa="Uno", facultad="Facultad A",
                          duracion_nominal_sem=10, tiempo_titulacion=np.nan,
                          periodo_admision=["201810"] * 7 + ["202310"] * 6)
    prog = pd.DataFrame({"nombre_programa": ["Uno", "Dos"], "facultad_nombre": "Facultad A"}, index=pd.Index(["P1", "P2"], name="cod_programa"))
    t1 = pd.DataFrame({"facultad": "Facultad A", "cohorte_anio": 2022, "cod_programa": ["P1", "P2"] * 5})
    t5 = pd.DataFrame({"facultad": "Facultad A", "cohorte_anio": 2022, "cod_programa": "P1", "resultado": "continua", "p": 0.1}, index=range(4))
    causas = pd.DataFrame({"facultad": ["Facultad A"], "cod_programa": ["P1"], "cod_causal": ["0B"]})
    pa = _pa([(0, "201810", 4, 1), (7, "202310", 3, 1)])
    pt = _pt([(0, "201810", "profesional", "ECIN", 12, 1), (7, "202310", "general", "DATE", 3, 1)])
    doc = VH.construir_documento(t3, t1, np.zeros(10, dtype=int), np.zeros(10), t5, causas, programas=prog, primer_anio=pa,
                                 primer_anio_tipos=pt, nombres_deptos=NOMBRES_DEPTO)
    ucn = {f["cohorte"]: f["ramos_por_tipo_primer_anio"] for f in doc["generaciones"][VH.UCN]["filas"]}
    assert ucn[2018]["profesional"] == {"reprobados": 1, "evaluados": 12} and ucn[2023]["general"] == {"reprobados": 1, "evaluados": 3}
    assert VH.verificar_conciliacion(doc) == []
    texto = json.dumps(doc["generaciones"], default=int).lower()
    assert all(p not in texto for p in ("persona_key", "episodio", "rut", "periodo_admision"))


def test_agregar_primer_anio_tipos_clasifica_por_programa_y_descarta_excluidos():
    cursos = pd.DataFrame({"episodio_id": [1, 1, 1, 2, 2], "periodo": ["202210"] * 5, "cod_carrera": ["P1", "P1", "P1", "P2", "P2"],
                           "codigo_asignatura": ["A-1", "B-1", "C-1", "B-1", "Z-9"], "intentos": [1, 2, 1, 3, 1], "reprobados": [0, 1, 1, 2, 0]})
    tabla = pd.DataFrame({"cod_programa": ["P1", "P1", "P1", "P2"], "codigo_asignatura": ["A-1", "B-1", "C-1", "B-1"],
                          "grupo": ["profesional", "general", "excluido", "profesional"]})
    deptos = pd.DataFrame({"codigo_asignatura": ["A-1", "B-1", "C-1"], "cod_depto": ["ECIN", "DATE", "ACNV"]})
    r = VH.agregar_primer_anio_tipos(cursos, tabla, deptos).sort_values(["episodio_id", "grupo"]).reset_index(drop=True)
    assert list(r.columns) == ["episodio_id", "periodo", "grupo", "cod_depto", "intentos", "reprobados"]
    assert r[["episodio_id", "grupo", "cod_depto", "intentos", "reprobados"]].values.tolist() == [
        [1, "general", "DATE", 2, 1], [1, "profesional", "ECIN", 1, 0], [2, "profesional", "DATE", 3, 2]]    # excluded and unmapped dropped


# ------------------------------------------------- like-for-like usual of a cohort still in progress (generaciones)
def _cerrada_usual(coh, n_elim_s2, n_elim_tarde, total=10):
    """A closed cohort of ``total`` entries: ``n_elim_s2`` eliminated at semester 2, ``n_elim_tarde`` eliminated at semester 9, the rest enrolled."""
    f = [_ep(2, 2, seg=16, coh=coh, elim=True) for _ in range(n_elim_s2)] + [_ep(2, 9, seg=16, coh=coh, elim=True) for _ in range(n_elim_tarde)]
    f += [_ep(0, 16, seg=16, coh=coh) for _ in range(total - n_elim_s2 - n_elim_tarde)]
    return f


def test_clasificar_con_horizonte_corto_deja_como_matriculado_lo_que_ocurre_despues():
    d = pd.DataFrame([_ep(2, 2, elim=True), _ep(2, 9, elim=True), _ep(1, 3), _ep(2, 1, cambio=True)])
    assert list(VH.clasificar(d, 2)) == ["eliminado", "matriculado", "matriculado", "cambio_programa"]
    assert list(VH.clasificar(d)) == list(VH.clasificar(d, VH.HORIZONTE_SEM))


def test_habitual_a_la_fecha_es_la_mediana_de_las_cerradas_al_mismo_numero_de_semestres():
    d = pd.DataFrame(_cerrada_usual(2016, 1, 5) + _cerrada_usual(2017, 3, 2) + _cerrada_usual(2018, 2, 0) + _cerrada_usual(2019, 9, 0)
                     + [_ep(0, 1, seg=1, coh=2026)])
    h = VH.habitual_a_la_fecha(d, [2016, 2017, 2018, 2019], 2026, 1)
    assert h["semestres"] == 1 and h["n_cerradas"] == 4
    assert h["eliminados"] == 0.0 and h["egresados"] == 0.0                       # nobody is eliminated within the first semester
    h2 = VH.habitual_a_la_fecha(d, [2016, 2017, 2018, 2019], 2026, 2)
    assert h2["eliminados"] == pytest.approx(np.median([0.1, 0.3, 0.2, 0.9]))
    h9 = VH.habitual_a_la_fecha(d, [2016, 2017, 2018, 2019], 2026, 9)
    assert h9["eliminados"] == pytest.approx(np.median([0.6, 0.5, 0.2, 0.9]))      # the full-horizon figure is NOT the one at 2 semesters


def test_habitual_a_la_fecha_excluye_a_la_generacion_elegida_y_pide_tres_cerradas():
    d = pd.DataFrame(_cerrada_usual(2016, 1, 0) + _cerrada_usual(2017, 3, 0) + _cerrada_usual(2018, 2, 0))
    assert VH.habitual_a_la_fecha(d, [2016, 2017, 2018], 2016, 2)["eliminados"] is None            # only 2 left once 2016 is excluded
    assert VH.habitual_a_la_fecha(d, [2016, 2017, 2018], 2016, 2)["n_cerradas"] == 2
    assert VH.habitual_a_la_fecha(d, [2016, 2017, 2018], 2026, 2)["eliminados"] == pytest.approx(0.2)


def test_generaciones_en_curso_llevan_habitual_a_la_fecha_y_las_cerradas_no():
    d = pd.DataFrame(_cerrada_usual(2016, 1, 0) + _cerrada_usual(2017, 3, 0) + _cerrada_usual(2018, 2, 0) + [_ep(0, 1, seg=1, coh=2026)])
    filas = {f["cohorte"]: f for f in VH.bloque_generaciones(d, [2016, 2017, 2018], "202610")["filas"]}
    assert filas[2016]["habitual_a_la_fecha"] is None
    h = filas[2026]["habitual_a_la_fecha"]
    assert h["semestres"] == 1 and h["n_cerradas"] == 3 and h["eliminados"] == 0.0


# ------------------------------------------------------------------------- first semester only of the first year
def test_reprobacion_primer_semestre_cuenta_solo_el_primer_semestre_de_la_ventana():
    d = _gen_pa({1: "202210", 2: "202210"})
    pa = _pa([(1, "202210", 5, 1), (1, "202220", 4, 2), (2, "202210", 3, 0), (2, "202220", 2, 1)])
    f = _fila(d, pa, 2022)
    assert f["reprobacion_primer_semestre"] == {"reprobados": 1, "evaluados": 8, "semestres_contados": 1, "hasta": "202210"}
    assert f["reprobacion_primer_anio"] == {"reprobados": 4, "evaluados": 14, "semestres_contados": 2, "hasta": "202220"}


def test_reprobacion_primer_semestre_none_si_el_primero_es_periodo_sin_registro_o_no_cerro():
    d = _gen_pa({1: "202010"})                                                    # 202010 is a P58 period: no failure recorded
    pa = _pa([(1, "202010", 5, 5), (1, "202020", 4, 2)])
    f = _fila(d, pa, 2020)
    assert f["reprobacion_primer_semestre"] is None and f["reprobacion_primer_anio"]["semestres_contados"] == 1
    d2 = _gen_pa({1: "202620"})
    assert _fila(d2, _pa([(1, "202620", 3, 1)]), 2026)["reprobacion_primer_semestre"] is None   # 202620 is after the cut


def test_reprobacion_primer_anio_nombra_el_ultimo_periodo_contado():
    d = _gen_pa({1: "202610"})
    f = _fila(d, _pa([(1, "202610", 10, 2)]), 2026)
    assert f["reprobacion_primer_anio"] == {"reprobados": 2, "evaluados": 10, "semestres_contados": 1, "hasta": "202610"}
    assert f["reprobacion_primer_semestre"] == f["reprobacion_primer_anio"]


def test_ramos_primer_semestre_por_familia_y_por_tipo_usan_la_misma_ventana():
    d = _gen_pa({1: "202210"})
    pf = pd.DataFrame([(1, "202210", "mat", 4, 1), (1, "202220", "mat", 6, 3)], columns=["episodio_id", "periodo", "fam", "intentos", "reprobados"])
    pt = pd.DataFrame([(1, "202210", "basicas", "D1", 4, 1), (1, "202220", "basicas", "D1", 6, 3)],
                      columns=["episodio_id", "periodo", "grupo", "cod_depto", "intentos", "reprobados"])
    b = VH.bloque_generaciones(d, [], "202620", primer_anio=_pa([]), primer_anio_familias=pf, primer_anio_tipos=pt, nombres_deptos={"D1": "Uno"})
    f = b["filas"][0]
    assert f["ramos_basicos_primer_semestre"]["mat"] == {"reprobados": 1, "evaluados": 4}
    assert f["ramos_basicos_primer_anio"]["mat"] == {"reprobados": 4, "evaluados": 10}
    assert f["ramos_por_tipo_primer_semestre"]["basicas"] == {"reprobados": 1, "evaluados": 4}
    assert f["ramos_por_tipo_primer_semestre"]["departamentos"] == []


def test_documento_tiempo_egreso_trae_la_distribucion_de_atraso_de_todas_las_generaciones():
    t3 = _t3_documento()
    prog = pd.DataFrame({"nombre_programa": ["Uno", "Nueve"], "facultad_nombre": "Facultad A"}, index=pd.Index(["P1", "P9"], name="cod_programa"))
    t1 = pd.DataFrame({"facultad": "Facultad A", "cohorte_anio": 2022, "cod_programa": ["P1", "P9"] * 5})
    t5 = pd.DataFrame({"facultad": "Facultad A", "cohorte_anio": 2022, "cod_programa": "P1", "resultado": "continua", "p": 0.1}, index=range(4))
    causas = pd.DataFrame({"facultad": ["Facultad A"], "cod_programa": ["P1"], "cod_causal": ["0B"]})
    d = VH.construir_documento(t3, t1, np.zeros(10, dtype=int), np.zeros(10), t5, causas, programas=prog)
    a = d["tiempo_egreso"][VH.UCN]["atraso"]
    assert a["n"] == 40 and a["cohortes"] == [2019, 2022]                      # every cohort, not only the closed ones
    assert [f["anios"] for f in a["filas"]][:2] == [0, 1] and a["filas"][0]["observados"] == 30       # the 2022 cohort (4 semesters) lives no year of delay yet
    assert a["filas"][0]["sin_seguimiento"] == 10 and d["tiempo_egreso"][VH.UCN]["n"] == 30            # the closed-cohort block is unchanged


# ------------------------------------------------- «sin cierre» split: enrolled within the term / beyond it / not enrolled in 2026-1
def _en_curso(filas):
    """In-progress episodes ``(causa, matriculado_actual, periodo_admision, duracion)`` of one program, one cohort per admission year."""
    d = pd.DataFrame([{"causa": c, "matriculado_actual": m, "periodo_admision": p, "duracion_nominal_sem": dur, "cod_programa": "P1"}
                      for c, m, p, dur in filas])
    return d.assign(cohorte_anio=d["periodo_admision"].str[:4].astype(int), seguimiento_max=3, tiempo=3, cambio_programa=False, eliminado=False,
                    episodio_id=range(len(d)))


def test_sin_cierre_se_parte_en_plazo_sobre_plazo_y_sin_matricula_actual():
    # corte 202610 (the admission semester is the 1st): entry 202310 is semester 7, 202120 is semester 10 = 8 + 2 (the boundary, still
    # within), 202110 is semester 11 and 201810 semester 17 (beyond)
    d = _en_curso([(0, True, "202310", 8), (0, True, "202120", 8), (0, True, "202110", 8), (0, True, "201810", 8),
                   (0, False, "202310", 8), (0, False, "201810", 8), (1, True, "202310", 8), (2, False, "202310", 8)])
    clase = VH.clasificar_en_curso(VH.con_estado_plazo(d, "202610"))
    assert list(clase) == ["matriculado_en_plazo", "matriculado_en_plazo", "matriculado_sobre_plazo", "matriculado_sobre_plazo",
                           "sin_matricula_actual", "sin_matricula_actual", "egresado", "dejo_ucn"]
    # the same boundary with another duration: 10 + 2 = 12 -> entry 202020 (semester 12) within, 202010 (semester 13) beyond
    limite = VH.con_estado_plazo(_en_curso([(0, True, "202020", 10), (0, True, "202010", 10)]), "202610")
    assert list(VH.clasificar_en_curso(limite)) == ["matriculado_en_plazo", "matriculado_sobre_plazo"]


def test_sin_cierre_usa_la_duracion_modal_del_programa_cuando_falta_la_propia():
    d = _en_curso([(0, True, "201810", 8), (0, True, "201810", 8), (0, True, "201810", np.nan), (0, True, "202510", np.nan)])
    clase = VH.clasificar_en_curso(VH.con_estado_plazo(d, "202610"))
    assert list(clase) == ["matriculado_sobre_plazo"] * 3 + ["matriculado_en_plazo"]       # the NaN of 2018 takes the program mode (8): beyond


def test_las_tres_partes_suman_el_antiguo_sin_cierre_en_cada_cohorte_y_filtro():
    rng = np.random.default_rng(3)
    n = 400
    d = _en_curso([(int(c), bool(m), p, 8) for c, m, p in zip(rng.choice([0, 1, 2], n, p=[0.6, 0.2, 0.2]), rng.random(n) < 0.7,
                                                              rng.choice(["201810", "202010", "202210", "202310", "202410", "202510"], n))])
    d = d.assign(facultad=np.where(rng.random(n) < 0.5, "Facultad A", "Facultad B"), programa="Uno", reingreso=False)
    d = VH.con_estado_plazo(d, "202610")
    viejo = VH.clasificar_en_curso(d).eq("sin_cierre")                               # removed class: nothing may be left under it
    assert not viejo.any()
    pendientes = d["causa"] == 0
    partes = VH.clasificar_en_curso(d)[pendientes]
    assert set(partes) <= {"matriculado_en_plazo", "matriculado_sobre_plazo", "sin_matricula_actual"} and len(partes) == int(pendientes.sum())
    for fac, g in d.groupby("facultad"):
        b = VH.bloque_generaciones(g, [], "202610")
        for fila in b["filas"]:
            r = fila["resultado"]
            esperado = int(((g["cohorte_anio"] == fila["cohorte"]) & (g["causa"] == 0)).sum())
            assert r["matriculado_en_plazo"] + r["matriculado_sobre_plazo"] + r["sin_matricula_actual"] == esperado
            assert sum(r.values()) == fila["n"] and "sin_cierre" not in r


def test_documento_publica_las_tres_partes_y_sigue_conciliando():
    doc = _documento_generaciones()
    fila = doc["generaciones"][VH.UCN]["filas"][1]
    assert fila["resultado"]["matriculado_en_plazo"] + fila["resultado"]["matriculado_sobre_plazo"] + fila["resultado"]["sin_matricula_actual"] == 2
    assert "sin_cierre" not in json.dumps(doc["generaciones"])
    assert VH.verificar_conciliacion(doc) == []


def test_clasificar_en_curso_exige_la_matricula_actual_para_partir_los_pendientes():
    d = pd.DataFrame({"causa": [0, 1], "cambio_programa": False, "eliminado": False})
    with pytest.raises(ValueError, match="matriculado_actual"):
        VH.clasificar_en_curso(d)
    assert list(VH.clasificar_en_curso(d.iloc[1:])) == ["egresado"]                   # nothing pending: no enrolment needed


def test_q_t3_trae_la_matricula_del_corte_con_la_misma_definicion_que_el_resto_de_la_vista():
    q = VH.Q_T3
    assert q.count("%s") == 2                                                      # the cut period is the only parameter (last state and enrolment; none in a comment)
    parte = q.split("AS matriculado_actual")[0].rsplit("EXISTS", 1)[1]
    assert "clase_estado = 'matricula'" in parte and "cod_estado <> 'J'" in parte and "NOT em.es_correccion_sistema" in parte
    assert "em.episodio_id = s.episodio_id" in parte and "em.periodo = %s" in parte
    assert "cod_estado <> 'J'" in VH.Q_MATRICULA                                    # the same "Matrícula en trámite" exclusion as the yearly enrollment
