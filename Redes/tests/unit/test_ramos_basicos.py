"""Basic-science family signals (design docs/superpowers/specs/2026-11-24-neural-ramos-basicos-design.md): Mathematics (DAMA),
Physics (DAFI) and Chemistry (DAQU) performance per cut (T1, T3-T6) and per T2 attempt. Family mapping, values, P58,
summer / winter at the next cut, point-in-time guards, registration of the candidate groups. No database."""
import pytest

pd = pytest.importorskip("pandas")
np = pytest.importorskip("numpy")

from pipelines.snapshots import features_ramos_basicos as RB    # noqa: E402

ADM = "201710"            # slot 1 = 201710, 2 = 201720, 3 = 201810, 4 = 201820, 5 = 201910, 6 = 201920 (P58), 7 = 202010 (P58)
PER = {1: "201710", 2: "201720", 3: "201810", 4: "201820", 5: "201910", 6: "201920", 7: "202010", 8: "202020"}
DEPTOS = pd.DataFrame({"codigo_asignatura": ["MAT-1", "MAT-2", "FIS-1", "QUI-1", "IQ-1", "EF-1", "HUM-1"],
                       "cod_depto": ["DAMA", "DAMA", "DAFI", "DAQU", "DAIQ", "HAEF", "DAHU"]})
FAM = RB.familia_por_curso(DEPTOS)


def att(periodo, cod, aprobado, nota=None, evaluado=True, heredada=False, ep=1):
    periodo = PER.get(periodo, periodo)
    nota = nota if nota is not None else (5.0 if aprobado else 3.0)
    return {"episodio_id": ep, "periodo": periodo, "codigo_asignatura": cod, "es_intento_evaluado": evaluado,
            "aprobado_curricular": aprobado, "nota_numerica": nota, "nota_es_heredada": heredada}


def cortes(*ks, ep=1, adm=ADM):
    return pd.DataFrame({"episodio_id": [ep] * len(ks), "k": list(ks), "periodo_admision": [adm] * len(ks)})


def senales(intentos, c=None):
    c = cortes(2, 4) if c is None else c
    return RB.senales_corte(c, pd.DataFrame(intentos), FAM).set_index(["episodio_id", "k"])


# ---------------------------------------------------------------------------------------------
# family mapping
# ---------------------------------------------------------------------------------------------
def test_course_department_is_the_most_frequent_one_with_alphabetical_ties():
    conteos = pd.DataFrame({"codigo_asignatura": ["A", "A", "B", "B", "C"],
                            "cod_depto": ["DAFI", "DAMA", "DAQU", "DAMA", "DAQU"], "n": [3, 10, 4, 4, 1]})
    d = RB.departamento_por_curso(conteos).set_index("codigo_asignatura")["cod_depto"]
    assert d.to_dict() == {"A": "DAMA", "B": "DAMA", "C": "DAQU"}       # B: 4 vs 4 -> DAMA < DAQU (as Q_DEPTOS orders)


def test_only_mathematics_physics_and_chemistry_are_families():
    assert RB.FAMILIAS == {"DAMA": "mat", "DAFI": "fis", "DAQU": "qui"}
    assert FAM.to_dict() == {"MAT-1": "mat", "MAT-2": "mat", "FIS-1": "fis", "QUI-1": "qui"}
    assert "DAIQ" not in RB.FAMILIAS and "HAEF" not in RB.FAMILIAS      # chemical engineering and physical education excluded


def test_column_names():
    assert RB.COLS_CORTE == [f"{f}_{s}" for f in ("mat", "fis", "qui")
                             for s in ("n_eval", "n_rep", "tasa_rep", "prom", "sin_intentos")] + ["rb_n_p58"]
    assert RB.COLS_T2 == ["fam_mat", "fam_fis", "fam_qui", "fam_n_eval_prev", "fam_n_rep_prev", "fam_tasa_rep_prev",
                          "fam_prom_prev", "fam_sin_intentos_prev", "fam_n_p58_prev"]


# ---------------------------------------------------------------------------------------------
# per-cut signals
# ---------------------------------------------------------------------------------------------
def test_each_signal_on_a_small_frame():
    f = senales([att(1, "MAT-1", False, 3.0), att(2, "MAT-1", False, 2.0), att(2, "MAT-2", True, 5.0),
                 att(1, "QUI-1", True, 6.0), att(1, "HUM-1", False, 1.0), att(1, "IQ-1", False, 1.0)])
    r = f.loc[(1, 2)]
    assert r["mat_n_eval"] == 3 and r["mat_n_rep"] == 2
    assert r["mat_tasa_rep"] == pytest.approx(2 / 3) and r["mat_prom"] == pytest.approx(10 / 3)
    assert r["mat_sin_intentos"] == 0
    assert r["qui_n_eval"] == 1 and r["qui_n_rep"] == 0 and r["qui_tasa_rep"] == 0 and r["qui_prom"] == pytest.approx(6.0)
    # no evaluated attempt: counts 0, rate and average missing, indicator on
    assert r["fis_n_eval"] == 0 and r["fis_n_rep"] == 0 and np.isnan(r["fis_tasa_rep"]) and np.isnan(r["fis_prom"])
    assert r["fis_sin_intentos"] == 1
    assert r["rb_n_p58"] == 0


def test_not_evaluated_attempts_do_not_count_and_inherited_grades_do_not_enter_the_average():
    f = senales([att(1, "MAT-1", False, evaluado=False), att(1, "MAT-2", True, 7.0, heredada=True), att(2, "MAT-1", True, 5.0)])
    r = f.loc[(1, 2)]
    assert r["mat_n_eval"] == 2 and r["mat_n_rep"] == 0
    assert r["mat_prom"] == pytest.approx(5.0)


def test_periods_without_recorded_failures_are_excluded_and_flagged_P58():
    c = cortes(5, 7)
    f = senales([att(5, "FIS-1", False), att(6, "FIS-1", False), att(7, "FIS-1", True, 4.0), att(7, "QUI-1", False)], c)
    assert f.loc[(1, 5)]["fis_n_eval"] == 1 and f.loc[(1, 5)]["rb_n_p58"] == 0
    r = f.loc[(1, 7)]
    assert r["fis_n_eval"] == 1 and r["fis_n_rep"] == 1 and r["fis_prom"] == pytest.approx(3.0)   # 201920 / 202010 not counted
    assert r["qui_n_eval"] == 0 and r["qui_sin_intentos"] == 1
    assert r["rb_n_p58"] == 3                                                                      # but flagged


def test_summer_and_winter_courses_count_at_the_next_cut():
    c = cortes(1, 2, 3)
    f = senales([att("201715", "MAT-1", False), att("201725", "FIS-1", False)], c)    # winter after 201710, summer after 201720
    assert f.loc[(1, 1)]["mat_n_eval"] == 0
    assert f.loc[(1, 2)]["mat_n_eval"] == 1 and f.loc[(1, 2)]["fis_n_eval"] == 0
    assert f.loc[(1, 3)]["fis_n_eval"] == 1


def test_cut_zero_has_no_signal():
    f = senales([att(1, "MAT-1", True)], cortes(0, 2))
    assert f.loc[(1, 0)][RB.COLS_CORTE].isna().all()
    assert f.loc[(1, 2)]["mat_n_eval"] == 1


def test_other_students_do_not_mix_and_every_cut_gets_a_row():
    c = pd.concat([cortes(2), cortes(2, ep=2, adm="201810")], ignore_index=True)
    f = senales([att(1, "MAT-1", False), att("201810", "MAT-1", True, ep=2)], c)
    assert len(f) == 2
    assert f.loc[(1, 2)]["mat_n_rep"] == 1 and f.loc[(2, 2)]["mat_n_rep"] == 0
    assert f.loc[(2, 2)]["mat_n_eval"] == 1


def test_attempts_before_admission_or_with_a_bad_period_are_ignored():
    f = senales([att("201620", "MAT-1", False), att("2017X0", "MAT-1", False), att(1, "MAT-2", True)])
    assert f.loc[(1, 2)]["mat_n_eval"] == 1


BASE = [att(1, "MAT-1", False), att(2, "MAT-1", True, 4.5), att(2, "FIS-1", False), att(1, "QUI-1", True)]


@pytest.mark.parametrize("cambio", ["agregar", "cambiar_nota", "invertir", "borrar", "no_evaluado", "verano_siguiente"])
def test_facts_after_the_cut_never_change_a_signal(cambio):
    futuro = [att(3, "MAT-2", False, 2.0), att(3, "FIS-1", True, 6.0), att(4, "QUI-1", False)]
    otro = {"agregar": futuro + [att(4, "MAT-1", False)],
            "cambiar_nota": [{**a, "nota_numerica": 7.0} for a in futuro],
            "invertir": [{**a, "aprobado_curricular": not a["aprobado_curricular"]} for a in futuro],
            "borrar": futuro[:1],
            "no_evaluado": [{**a, "es_intento_evaluado": False} for a in futuro],
            "verano_siguiente": futuro + [att("201725", "MAT-1", False)]}[cambio]
    a = senales(BASE + futuro, cortes(2, 4)).loc[(1, 2)]
    b = senales(BASE + otro, cortes(2, 4)).loc[(1, 2)]
    pd.testing.assert_series_equal(a, b)
    # the later cut does see them
    assert not senales(BASE + futuro, cortes(4)).loc[(1, 4)].equals(senales(BASE, cortes(4)).loc[(1, 4)])


# ---------------------------------------------------------------------------------------------
# T2: family of the target course and the student's earlier record in that family
# ---------------------------------------------------------------------------------------------
def filas_t2(*filas):
    return pd.DataFrame([{"intento_id": i, "episodio_id": ep, "periodo": PER.get(p, p), "codigo_asignatura": c}
                         for i, ep, p, c in filas])


def t2(filas, intentos):
    return RB.senales_t2(filas, pd.DataFrame(intentos), FAM).set_index("intento_id")


HIST = [att(1, "MAT-1", False, 3.0), att(1, "MAT-2", True, 5.0), att(1, "FIS-1", False, 2.0),
        att(2, "MAT-1", True, 6.0), att(2, "QUI-1", True, 5.5), att(3, "MAT-2", False, 3.5)]


def test_t2_one_hot_of_the_target_course_family():
    r = t2(filas_t2((10, 1, 2, "MAT-1"), (11, 1, 2, "FIS-1"), (12, 1, 2, "QUI-1"), (13, 1, 2, "HUM-1"), (14, 1, 2, "IQ-1")), HIST)
    assert r.loc[10, ["fam_mat", "fam_fis", "fam_qui"]].tolist() == [1, 0, 0]
    assert r.loc[11, ["fam_mat", "fam_fis", "fam_qui"]].tolist() == [0, 1, 0]
    assert r.loc[12, ["fam_mat", "fam_fis", "fam_qui"]].tolist() == [0, 0, 1]
    for i in (13, 14):
        assert r.loc[i, ["fam_mat", "fam_fis", "fam_qui"]].tolist() == [0, 0, 0]
        assert r.loc[i, RB.COLS_T2[3:]].isna().all()                  # no family: no family record


def test_t2_prior_record_uses_strictly_earlier_periods_of_the_same_family():
    r = t2(filas_t2((10, 1, 2, "MAT-1"), (11, 1, 3, "MAT-2"), (12, 1, 1, "MAT-1"), (13, 1, 2, "QUI-1"), (14, 1, 3, "FIS-1")), HIST)
    a = r.loc[10]                                                     # 201720: only 201710 mathematics (3.0 failed, 5.0 passed)
    assert a["fam_n_eval_prev"] == 2 and a["fam_n_rep_prev"] == 1 and a["fam_tasa_rep_prev"] == pytest.approx(0.5)
    assert a["fam_prom_prev"] == pytest.approx(4.0) and a["fam_sin_intentos_prev"] == 0
    b = r.loc[11]                                                     # 201810: + 201720 mathematics (6.0 passed)
    assert b["fam_n_eval_prev"] == 3 and b["fam_n_rep_prev"] == 1 and b["fam_prom_prev"] == pytest.approx(14 / 3)
    c = r.loc[12]                                                     # first period: no history
    assert c["fam_n_eval_prev"] == 0 and np.isnan(c["fam_tasa_rep_prev"]) and np.isnan(c["fam_prom_prev"])
    assert c["fam_sin_intentos_prev"] == 1
    d = r.loc[13]                                                     # chemistry in 201720: its own period does not count
    assert d["fam_n_eval_prev"] == 0 and d["fam_sin_intentos_prev"] == 1
    e = r.loc[14]
    assert e["fam_n_eval_prev"] == 1 and e["fam_n_rep_prev"] == 1 and e["fam_prom_prev"] == pytest.approx(2.0)


def test_t2_other_students_and_p58_periods_do_not_count():
    it = HIST + [att(1, "MAT-1", False, 1.0, ep=2), att(6, "MAT-1", False, 2.0), att(7, "MAT-2", True, 6.0)]
    r = t2(filas_t2((10, 1, 8, "MAT-1"), (11, 2, 2, "MAT-1")), it)
    assert r.loc[10]["fam_n_eval_prev"] == 4 and r.loc[10]["fam_n_rep_prev"] == 2    # 201920 / 202010 left out
    assert r.loc[10]["fam_n_p58_prev"] == 2                                          # and flagged
    assert r.loc[11]["fam_n_eval_prev"] == 1 and r.loc[11]["fam_n_rep_prev"] == 1


def test_t2_keeps_the_rows_and_their_order():
    f = filas_t2((12, 1, 3, "MAT-1"), (10, 1, 2, "FIS-1"), (11, 1, 1, "HUM-1"))
    out = RB.senales_t2(f, pd.DataFrame(HIST), FAM)
    assert out["intento_id"].tolist() == [12, 10, 11] and list(out.columns) == ["intento_id", *RB.COLS_T2]


@pytest.mark.parametrize("cambio", ["cambiar", "borrar", "agregar", "invertir"])
def test_t2_facts_of_the_period_or_later_never_change_the_signals(cambio):
    fila = filas_t2((10, 1, 3, "MAT-1"))
    desde = [a for a in HIST if a["periodo"] >= PER[3]]
    antes = [a for a in HIST if a["periodo"] < PER[3]]
    otro = {"cambiar": [{**a, "nota_numerica": 1.0} for a in desde], "borrar": [],
            "agregar": desde + [att(4, "MAT-1", False), att(3, "MAT-2", False)],
            "invertir": [{**a, "aprobado_curricular": not a["aprobado_curricular"]} for a in desde]}[cambio]
    pd.testing.assert_series_equal(t2(fila, antes + desde).loc[10], t2(fila, antes + otro).loc[10])


# ---------------------------------------------------------------------------------------------
# registration of the candidates: kept groups unchanged, forbidden-column guards pass, every column has a family
# ---------------------------------------------------------------------------------------------
def test_candidate_groups_extend_the_kept_ones_and_the_kept_groups_do_not_change():
    from models import data as D
    from models import t2_data as TD2
    from models import vars_nuevas_data as VD

    num, cat = D.GRUPOS_RAMOS["pre_entry+academico+ramos_basicos"]
    num0, cat0 = D.GRUPOS["pre_entry+academico"]
    assert num == num0 + RB.COLS_CORTE and cat == cat0
    assert set(D.GRUPOS) == {"pre_entry", "pre_entry+academico"}
    n2, c2 = TD2.CONJUNTOS["c_nuevas+ramos_basicos"]
    assert n2 == TD2.CONJUNTOS["c_nuevas"][0] + RB.COLS_T2 and c2 == TD2.CONJUNTOS["c_nuevas"][1]
    assert VD.BLOQUES["ramos_basicos"] == RB.COLS_CORTE
    assert VD.T6_BLOQUES["ramos_basicos"] == (RB.COLS_CORTE, [])
    assert set(VD.BLOQUES["todo"]).isdisjoint(RB.COLS_CORTE)                # the earlier blocks keep their columns


def test_new_columns_pass_every_forbidden_column_guard():
    from models import data as D
    from models import t2_data as TD2
    from models import t3_data as TD3
    from models import t45_data as TD45
    from models import t6_data as TD6
    from models import vars_nuevas_data as VD

    D.assert_sin_fuga(D.GRUPOS_RAMOS["pre_entry+academico+ramos_basicos"][0])
    TD2.verificar_sin_fuga(*TD2.CONJUNTOS["c_nuevas+ramos_basicos"])
    VD.verificar_sin_fuga_nuevas(VD.BLOQUES["ramos_basicos"])
    TD3.verificar_sin_fuga(RB.COLS_CORTE, [])
    TD45.verificar_sin_fuga(RB.COLS_CORTE, [])
    TD6.verificar_sin_fuga(RB.COLS_CORTE, [])
    for prohibidas in (D.FORBIDDEN, TD2.PRIOR_OUTCOME, TD3.PROHIBIDAS, TD45.PROHIBIDAS, TD6.PROHIBIDAS, VD.PROHIBIDAS_NUEVAS):
        assert prohibidas.isdisjoint(RB.COLS_CORTE + RB.COLS_T2)


def test_every_new_column_has_a_plain_language_family():
    from evaluation import familias_variables as FV

    fam = FV.agrupar(RB.COLS_CORTE + RB.COLS_T2)
    assert set(fam) == {"ramos_basicos"}
    assert FV.ETIQUETA_FAMILIA["ramos_basicos"]


def test_merge_of_the_side_tables_keeps_rows_and_order():
    from models import vars_nuevas_data as VD

    snap = pd.DataFrame({"episodio_id": [2, 1, 1, 3], "k": [2, 4, 2, 2], "x": [1, 2, 3, 4]})
    v = pd.DataFrame({"episodio_id": [1, 1, 2], "k": [2, 4, 2], **{c: 1.0 for c in RB.COLS_CORTE}})
    u = VD.unir_ramos(snap, v)
    assert list(u["episodio_id"]) == [2, 1, 1, 3] and list(u["x"]) == [1, 2, 3, 4]
    assert u.loc[3, RB.COLS_CORTE].isna().all() and (u.loc[:2, "mat_n_eval"] == 1.0).all()
    with pytest.raises(ValueError):
        VD.unir_ramos(snap, pd.concat([v, v]))


# ---------------------------------------------------------------------------------------------
# runners: names, smoke outputs never overwrite the kept artefacts, train subsample
# ---------------------------------------------------------------------------------------------
def test_t1_candidate_names_and_prediction_files():
    from evaluation import run_nuevas_t1 as R1

    assert R1.nombre_modelo("cb", R1.GRUPO_RAMOS) == "cb_ramos_basicos"
    assert R1.nombre_modelo("lr", R1.GRUPO_ACAD) == "lr_acad"
    assert R1.prefijo_preds("resultados_t1_nuevas") == "t1_nuevas"            # the earlier run keeps its file names
    assert R1.prefijo_preds("resultados_t1_ramos_basicos") == "t1_ramos_basicos"
    assert R1.prefijo_preds("smoke_t1_ramos") == "smoke_t1_ramos"


def test_t2_prediction_files_and_candidate_names():
    from evaluation import run_nuevas_t2 as R2

    assert R2.prefijo_preds("resultados_t2_nuevas") == "t2_nuevas"
    assert R2.prefijo_preds("smoke_t2_ramos") == "smoke_t2_ramos"
    assert R2.KEPT_RAMOS == "cb_c_nuevas"
    assert R2.PRIMARIOS_RAMOS == ("lr_c_nuevas_ramos_basicos", "cb_c_nuevas_ramos_basicos")


def test_ablation_output_names_never_hit_the_kept_files():
    from evaluation import ablacion_variables as AB

    assert AB.nombre_preds(None, "t3_k2_valid") == "abl_t3_k2_valid"           # unchanged default
    assert AB.nombre_preds("smoke_abl", "t3_k2_valid") == "smoke_abl_t3_k2_valid"
    assert AB.nombre_json(None, "t45") == "ablacion_variables_t45"
    assert AB.nombre_json("smoke_abl", "t45") == "smoke_abl_t45"


def test_train_subsample_is_by_person_and_leaves_valid_and_test_whole():
    from evaluation import ablacion_variables as AB

    parts = {"train": pd.DataFrame({"persona_key": list("aabbccddee") * 10, "x": range(100)}),
             "valid": pd.DataFrame({"persona_key": list("xyz"), "x": range(3)})}
    m = AB.submuestra_train(parts, 5)
    assert m["valid"] is parts["valid"]
    assert 0 < m["train"]["persona_key"].nunique() < 5
    assert set(m["train"]["persona_key"]) <= set("abcde")
    for p in m["train"]["persona_key"].unique():                     # whole persons
        assert (m["train"]["persona_key"] == p).sum() == (parts["train"]["persona_key"] == p).sum()
    assert AB.submuestra_train(parts, None) is parts


# ---------------------------------------------------------------------------------------------
# builder: aggregates only
# ---------------------------------------------------------------------------------------------
def test_builder_summary_is_aggregate_coverage_per_cut_and_family():
    from pipelines.snapshots import ramos_basicos as B

    v = pd.DataFrame({"episodio_id": [1, 2, 3, 1], "k": [2, 2, 2, 4],
                      **{c: [0.0, 1.0, 1.0, 0.0] for c in RB.COLS_CORTE}})
    v["mat_n_eval"] = [0.0, 2.0, 3.0, 1.0]
    r = B.cobertura(v, "t1")
    assert r["t1_k2_con_mat"] == "0.6667" and r["t1_k4_con_mat"] == "1.0000"
    assert r["t1_k2_filas"] == "3"
    assert all(isinstance(x, str) for x in r.values())


def test_a_run_with_other_blocks_never_defaults_to_the_files_of_the_earlier_ablation():
    from evaluation import ablacion_variables as AB

    assert AB.parsear(["--tarea", "t6", "--bloques", "ramos_basicos"]).salida == "ablacion_ramos_basicos"
    assert AB.parsear(["--tarea", "t6"]).salida is None                                   # the earlier default run is unchanged
    assert AB.parsear(["--tarea", "t3", "--bloques", "ramos_basicos", "--salida", "x"]).salida == "x"
