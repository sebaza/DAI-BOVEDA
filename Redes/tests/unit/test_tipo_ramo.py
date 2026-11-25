"""Course-type groups (profesional / basicas / general / otras) relative to the student's program
(design docs/superpowers/specs/2026-11-24-neural-ramos-basicos-design.md, section «Course-type groups»): the grouping rule and its two
thresholds, the per-cut and T2 signals, the point-in-time guards, the registration of the candidates. No database."""
import pytest

pd = pytest.importorskip("pandas")
np = pytest.importorskip("numpy")

from pipelines.snapshots import features_ramos_basicos as RB    # noqa: E402
from pipelines.snapshots import features_tipo_ramo as TR        # noqa: E402


# ---------------------------------------------------------------------------------------------
# the grouping rule
# ---------------------------------------------------------------------------------------------
def test_constants():
    assert TR.GRUPOS == ("profesional", "basicas", "general", "otras")
    assert TR.EXCLUIDO == "excluido"
    assert TR.UMBRAL_GENERAL == 0.15 and TR.UMBRAL_OTRAS == 0.05
    assert TR.DEPTOS_BASICOS == {"DAMA", "DAFI", "DAQU", "DCCB"}
    assert TR.DEPTOS_GENERALES == {"DATE", "DCTE", "UNFV", "UNFG", "UNFI", "UNFE", "UNFB", "UNFC", "DDOC", "EAIN", "SSED"}
    assert TR.PREFIJOS == {"profesional": "prof", "basicas": "bas", "general": "gen", "otras": "otr"}


@pytest.mark.parametrize("depto", ["ACNV", "0000", None, float("nan")])
def test_convalidations_unassigned_and_missing_departments_are_excluded(depto):
    assert TR.grupo_departamento(depto, share=0.5) == "excluido"


@pytest.mark.parametrize("depto", ["DAMA", "DAFI", "DAQU", "DCCB"])
def test_basic_science_departments_are_basicas(depto):
    assert TR.grupo_departamento(depto, share=0.01) == "basicas"
    assert TR.grupo_departamento(depto, share=0.60) == "basicas"            # the shares never move a basic-science department


def test_in_a_program_of_the_basic_science_area_the_basic_departments_are_profesional():
    assert TR.grupo_departamento("DAMA", share=0.3, area_basicas=True) == "profesional"
    assert TR.grupo_departamento("DCCB", share=0.0, area_basicas=True) == "profesional"
    assert TR.grupo_departamento("DAMA", share=0.3, area_basicas=False) == "basicas"


@pytest.mark.parametrize("texto,esperado", [("CIENCIAS BÁSICAS", True), ("Ciencias Básicas", True), ("ciencias basicas", True),
                                            ("  CIENCIAS   BASICAS ", True), ("TECNOLOGÍA", False), ("SALUD", False), (None, False),
                                            (float("nan"), False)])
def test_the_basic_science_area_is_matched_without_accents_or_case(texto, esperado):
    assert TR.area_es_ciencias_basicas(texto) is esperado


@pytest.mark.parametrize("depto", sorted({"DATE", "DCTE", "UNFV", "UNFG", "UNFI", "UNFE", "UNFB", "UNFC", "DDOC", "EAIN"}))
def test_general_formation_units_are_general_below_the_threshold(depto):
    assert TR.grupo_departamento(depto, share=0.0) == "general"
    assert TR.grupo_departamento(depto, share=0.1499) == "general"


def test_general_formation_threshold_is_inclusive():
    assert TR.grupo_departamento("DCTE", share=0.15) == "profesional"       # e.g. Theology in a Philosophy and Religion program
    assert TR.grupo_departamento("EAIN", share=0.40) == "profesional"       # e.g. the English School in an English teaching program


def test_ssed_courses_split_by_the_family_of_their_title():
    assert TR.grupo_departamento("SSED", share=0.02, familia_basica=True) == "basicas"
    assert TR.grupo_departamento("SSED", share=0.02, familia_basica=False) == "general"
    assert TR.grupo_departamento("SSED", share=0.15, familia_basica=False) == "profesional"
    assert TR.grupo_departamento("SSED", share=0.60, familia_basica=True) == "basicas"
    assert TR.grupo_departamento("SSED", share=0.02, familia_basica=True, area_basicas=True) == "profesional"
    assert TR.grupo_departamento("DAMA", share=0.1, familia_basica=False) == "basicas"     # the flag only matters for SSED


def test_the_elective_professional_unit_is_always_profesional():
    assert TR.grupo_departamento("UNFP", share=0.0) == "profesional"
    assert TR.grupo_departamento("UNFP", share=0.001) == "profesional"


def test_any_other_department_is_profesional_from_five_percent_and_otras_below():
    assert TR.grupo_departamento("ECCE", share=0.05) == "profesional"
    assert TR.grupo_departamento("ECCE", share=0.0499) == "otras"
    assert TR.grupo_departamento("ECCE", share=0.9) == "profesional"
    assert TR.grupo_departamento("ECCE", share=0.0) == "otras"
    assert TR.grupo_departamento("ECCE", share=float("nan")) == "otras"      # no known share is a share of 0


def test_shares_are_over_the_whole_enrolment_of_the_program_including_unassigned_departments():
    m = pd.DataFrame({"cod_programa": ["P1"] * 4 + ["P2"] * 2, "cod_depto": ["ECCE", "ECCE", "DCTE", None, "DCTE", "ECCE"],
                      "n": [60, 20, 10, 10, 1, 99]})
    p = TR.participacion(m).set_index(["cod_programa", "cod_depto"])["share"]
    assert p[("P1", "ECCE")] == pytest.approx(0.80)             # 80 of 100: the null department counts in the denominator
    assert p[("P1", "DCTE")] == pytest.approx(0.10)
    assert p[("P2", "DCTE")] == pytest.approx(0.01)
    assert ("P1", None) not in p.index and p.index.get_level_values("cod_depto").notna().all()


def _tabla(deptos, participacion, areas, familia=None):
    return TR.grupos_por_programa_curso(pd.DataFrame(deptos), pd.DataFrame(participacion), areas,
                                        pd.Series(familia or {}, dtype="object"))


def test_the_same_course_can_be_general_in_one_program_and_profesional_in_another():
    deptos = {"codigo_asignatura": ["TEO-1", "MAT-1", "SSD-1", "SSD-2"], "cod_depto": ["DCTE", "DAMA", "SSED", "SSED"]}
    part = {"cod_programa": ["FIL", "ING", "FIL", "ING", "FIL", "ING"], "cod_depto": ["DCTE", "DCTE", "DAMA", "DAMA", "SSED", "SSED"],
            "share": [0.22, 0.03, 0.01, 0.12, 0.04, 0.04]}
    t = _tabla(deptos, part, {"FIL": "HUMANIDADES", "ING": "TECNOLOGÍA"}, familia={"SSD-2": "mat"})
    g = t.set_index(["cod_programa", "codigo_asignatura"])["grupo"]
    assert g[("FIL", "TEO-1")] == "profesional" and g[("ING", "TEO-1")] == "general"
    assert g[("FIL", "MAT-1")] == "basicas" and g[("ING", "MAT-1")] == "basicas"
    assert g[("FIL", "SSD-1")] == "general" and g[("FIL", "SSD-2")] == "basicas"       # SSED split by the family of the title


def test_a_program_of_the_basic_science_area_takes_mathematics_as_profesional():
    deptos = {"codigo_asignatura": ["MAT-1", "HUM-1"], "cod_depto": ["DAMA", "DAHU"]}
    part = {"cod_programa": ["LIC", "LIC"], "cod_depto": ["DAMA", "DAHU"], "share": [0.30, 0.01]}
    g = _tabla(deptos, part, {"LIC": "CIENCIAS BÁSICAS"}).set_index("codigo_asignatura")["grupo"]
    assert g["MAT-1"] == "profesional" and g["HUM-1"] == "otras"


def test_courses_without_a_department_or_from_excluded_ones_are_excluded_and_every_course_gets_a_row_per_program():
    deptos = {"codigo_asignatura": ["CON-1", "SIN-1", "ECO-1"], "cod_depto": ["ACNV", "0000", "DAEC"]}
    part = {"cod_programa": ["P1", "P1", "P1", "P2"], "cod_depto": ["ACNV", "0000", "DAEC", "DAEC"], "share": [0.01, 0.0, 0.7, 0.01]}
    t = _tabla(deptos, part, {"P1": "SALUD", "P2": None})
    assert set(t["grupo"]) <= {*TR.GRUPOS, "excluido"} and list(t.columns) == ["cod_programa", "codigo_asignatura", "grupo"]
    g = t.set_index(["cod_programa", "codigo_asignatura"])["grupo"]
    assert g[("P1", "CON-1")] == "excluido" and g[("P1", "SIN-1")] == "excluido" and g[("P1", "ECO-1")] == "profesional"
    assert g[("P2", "ECO-1")] == "otras"
    assert len(t) == 6 and t.duplicated(["cod_programa", "codigo_asignatura"]).sum() == 0     # without a course list: every program x course


def test_only_the_courses_a_program_actually_has_get_a_row():
    deptos = {"codigo_asignatura": ["A-1", "B-1"], "cod_depto": ["DAEC", "DAEC"]}
    part = {"cod_programa": ["P1"], "cod_depto": ["DAEC"], "share": [0.5]}
    inscripciones = pd.DataFrame({"cod_programa": ["P1"], "codigo_asignatura": ["A-1"]})
    t = TR.grupos_por_programa_curso(pd.DataFrame(deptos), pd.DataFrame(part), {"P1": "SALUD"}, pd.Series(dtype="object"),
                                     cursos_por_programa=inscripciones)
    assert t[["cod_programa", "codigo_asignatura"]].values.tolist() == [["P1", "A-1"]]


# ---------------------------------------------------------------------------------------------
# department names shown to users
# ---------------------------------------------------------------------------------------------
@pytest.mark.parametrize("crudo,esperado", [
    ("Depto. De Matemáticas", "Departamento de Matemáticas"),
    ("Departamento De Física", "Departamento de Física"),
    ("Escuela De Ingeniería", "Escuela de Ingeniería"),
    ("Dir. Gral. De Pregrado", "Dirección General de Pregrado"),
    ("Depto. De Teología Afta.", "Departamento de Teología Antofagasta"),
    ("Depto. De Teología Cqbo.", "Departamento de Teología Coquimbo"),
    ("Fac. De Ing. Y Cs. Geológicas", "Facultad de Ingeniería y Ciencias Geológicas"),
    ("Escuela De Cs. Empresariales", "Escuela de Ciencias Empresariales"),
    ("Formación Gral. Valórica", "Formación General Valórica"),
    ("Secretaría De Sede", "Secretaría de Sede"),
    ("Depto. De Ing. De Sist. Y Com.", "Departamento de Ingeniería de Sistemas y Computación"),
    ("Depto. Aud., Cont. Y C. De G.", "Departamento de Auditoría, Contabilidad y Control de Gestión"),
    ("Depto. Ens. Cs. Básicas", "Departamento de Enseñanza de Ciencias Básicas"),
])
def test_department_names_are_expanded_into_plain_spanish(crudo, esperado):
    assert TR.nombre_departamento(crudo) == esperado


def test_department_names_survive_missing_values_and_mojibake():
    assert TR.nombre_departamento(None, "XXXX") == "XXXX" and TR.nombre_departamento("  ", "XXXX") == "XXXX"
    assert TR.reparar_texto("Depto. De MatemÃ¡ticas") == "Depto. De Matemáticas"      # UTF-8 read as latin-1
    assert TR.reparar_texto("Depto. De Matemáticas") == "Depto. De Matemáticas"        # clean text is untouched
    assert TR.nombre_departamento("Depto. De MatemÃ¡ticas") == "Departamento de Matemáticas"


def test_most_frequent_department_name_per_code():
    c = pd.DataFrame({"cod_depto": ["DAMA", "DAMA", "DAFI"], "nom_depto": ["Depto. De Matemáticas", "Mat", "Departamento De Física"],
                      "n": [10, 3, 5]})
    assert TR.nombres_departamentos(c) == {"DAMA": "Departamento de Matemáticas", "DAFI": "Departamento de Física"}


# ---------------------------------------------------------------------------------------------
# signals per cut
# ---------------------------------------------------------------------------------------------
ADM = "201710"            # slot 1 = 201710, 2 = 201720, 3 = 201810, 4 = 201820, 5 = 201910, 6 = 201920 (P58), 7 = 202010 (P58)
PER = {1: "201710", 2: "201720", 3: "201810", 4: "201820", 5: "201910", 6: "201920", 7: "202010", 8: "202020"}
TABLA = pd.DataFrame({"cod_programa": ["P1"] * 6 + ["P2"],
                      "codigo_asignatura": ["PRO-1", "PRO-2", "BAS-1", "GEN-1", "OTR-1", "EXC-1", "GEN-1"],
                      "grupo": ["profesional", "profesional", "basicas", "general", "otras", "excluido", "profesional"]})


def att(periodo, cod, aprobado, nota=None, evaluado=True, heredada=False, ep=1, prog="P1"):
    periodo = PER.get(periodo, periodo)
    nota = nota if nota is not None else (5.0 if aprobado else 3.0)
    return {"episodio_id": ep, "periodo": periodo, "cod_carrera": prog, "codigo_asignatura": cod, "es_intento_evaluado": evaluado,
            "aprobado_curricular": aprobado, "nota_numerica": nota, "nota_es_heredada": heredada}


def cortes(*ks, ep=1, adm=ADM):
    return pd.DataFrame({"episodio_id": [ep] * len(ks), "k": list(ks), "periodo_admision": [adm] * len(ks)})


def senales(intentos, c=None):
    c = cortes(2, 4) if c is None else c
    return TR.senales_corte(c, pd.DataFrame(intentos), TABLA).set_index(["episodio_id", "k"])


def test_column_names():
    sufijos = ("n_eval", "n_rep", "tasa_rep", "prom", "sin_intentos")
    assert TR.COLS_CORTE == [f"{p}_{s}" for p in ("prof", "bas", "gen", "otr") for s in sufijos] + ["tr_n_p58"]
    assert TR.COLS_T2 == ["tipo_prof", "tipo_bas", "tipo_gen", "tipo_otr", "tipo_n_eval_prev", "tipo_n_rep_prev", "tipo_tasa_rep_prev",
                          "tipo_prom_prev", "tipo_sin_intentos_prev", "tipo_n_p58_prev"]
    assert set(TR.COLS_CORTE).isdisjoint(RB.COLS_CORTE) and set(TR.COLS_T2).isdisjoint(RB.COLS_T2)


def test_each_signal_on_a_small_frame():
    f = senales([att(1, "PRO-1", False, 3.0), att(2, "PRO-1", False, 2.0), att(2, "PRO-2", True, 5.0),
                 att(1, "BAS-1", True, 6.0), att(1, "GEN-1", False, 1.0), att(1, "EXC-1", False, 1.0)])
    r = f.loc[(1, 2)]
    assert r["prof_n_eval"] == 3 and r["prof_n_rep"] == 2
    assert r["prof_tasa_rep"] == pytest.approx(2 / 3) and r["prof_prom"] == pytest.approx(10 / 3) and r["prof_sin_intentos"] == 0
    assert r["bas_n_eval"] == 1 and r["bas_n_rep"] == 0 and r["bas_tasa_rep"] == 0 and r["bas_prom"] == pytest.approx(6.0)
    assert r["gen_n_eval"] == 1 and r["gen_n_rep"] == 1 and r["gen_tasa_rep"] == 1
    # no evaluated attempt: counts 0, rate and average missing, indicator on
    assert r["otr_n_eval"] == 0 and r["otr_n_rep"] == 0 and np.isnan(r["otr_tasa_rep"]) and np.isnan(r["otr_prom"])
    assert r["otr_sin_intentos"] == 1 and r["tr_n_p58"] == 0                  # the excluded course counts nowhere


def test_the_group_of_a_course_depends_on_the_program_of_the_attempt():
    f = senales([att(1, "GEN-1", False, prog="P1"), att(1, "GEN-1", False, prog="P2"), att(2, "GEN-1", True, prog="P2")])
    r = f.loc[(1, 2)]
    assert r["gen_n_eval"] == 1 and r["gen_n_rep"] == 1             # general in P1
    assert r["prof_n_eval"] == 2 and r["prof_n_rep"] == 1           # professional in P2


def test_attempts_of_courses_without_a_group_do_not_count():
    f = senales([att(1, "NOEXISTE", False), att(1, "PRO-1", True, prog="P9")])
    r = f.loc[(1, 2)]
    assert all(r[f"{p}_n_eval"] == 0 for p in ("prof", "bas", "gen", "otr"))


def test_not_evaluated_attempts_do_not_count_and_inherited_grades_do_not_enter_the_average():
    f = senales([att(1, "PRO-1", False, evaluado=False), att(1, "PRO-2", True, 7.0, heredada=True), att(2, "PRO-1", True, 5.0)])
    r = f.loc[(1, 2)]
    assert r["prof_n_eval"] == 2 and r["prof_n_rep"] == 0 and r["prof_prom"] == pytest.approx(5.0)


def test_periods_without_recorded_failures_are_excluded_and_flagged_P58():
    c = cortes(5, 7)
    f = senales([att(5, "PRO-1", False), att(6, "PRO-1", False), att(7, "PRO-1", True, 4.0), att(7, "GEN-1", False)], c)
    assert f.loc[(1, 5)]["prof_n_eval"] == 1 and f.loc[(1, 5)]["tr_n_p58"] == 0
    r = f.loc[(1, 7)]
    assert r["prof_n_eval"] == 1 and r["prof_n_rep"] == 1 and r["prof_prom"] == pytest.approx(3.0)
    assert r["gen_n_eval"] == 0 and r["gen_sin_intentos"] == 1
    assert r["tr_n_p58"] == 3


def test_summer_and_winter_courses_count_at_the_next_cut():
    c = cortes(1, 2, 3)
    f = senales([att("201715", "PRO-1", False), att("201725", "GEN-1", False)], c)
    assert f.loc[(1, 1)]["prof_n_eval"] == 0
    assert f.loc[(1, 2)]["prof_n_eval"] == 1 and f.loc[(1, 2)]["gen_n_eval"] == 0
    assert f.loc[(1, 3)]["gen_n_eval"] == 1


def test_cut_zero_has_no_signal():
    f = senales([att(1, "PRO-1", True)], cortes(0, 2))
    assert f.loc[(1, 0)][TR.COLS_CORTE].isna().all()
    assert f.loc[(1, 2)]["prof_n_eval"] == 1


def test_other_students_do_not_mix_and_every_cut_gets_a_row():
    c = pd.concat([cortes(2), cortes(2, ep=2, adm="201810")], ignore_index=True)
    f = senales([att(1, "PRO-1", False), att("201810", "PRO-1", True, ep=2)], c)
    assert len(f) == 2 and f.loc[(1, 2)]["prof_n_rep"] == 1 and f.loc[(2, 2)]["prof_n_rep"] == 0 and f.loc[(2, 2)]["prof_n_eval"] == 1


BASE = [att(1, "PRO-1", False), att(2, "PRO-1", True, 4.5), att(2, "GEN-1", False), att(1, "BAS-1", True)]


@pytest.mark.parametrize("cambio", ["agregar", "cambiar_nota", "invertir", "borrar", "no_evaluado", "verano_siguiente"])
def test_facts_after_the_cut_never_change_a_signal(cambio):
    futuro = [att(3, "PRO-2", False, 2.0), att(3, "GEN-1", True, 6.0), att(4, "BAS-1", False)]
    otro = {"agregar": futuro + [att(4, "PRO-1", False)],
            "cambiar_nota": [{**a, "nota_numerica": 7.0} for a in futuro],
            "invertir": [{**a, "aprobado_curricular": not a["aprobado_curricular"]} for a in futuro],
            "borrar": futuro[:1],
            "no_evaluado": [{**a, "es_intento_evaluado": False} for a in futuro],
            "verano_siguiente": futuro + [att("201725", "PRO-1", False)]}[cambio]
    a = senales(BASE + futuro, cortes(2, 4)).loc[(1, 2)]
    b = senales(BASE + otro, cortes(2, 4)).loc[(1, 2)]
    pd.testing.assert_series_equal(a, b)
    assert not senales(BASE + futuro, cortes(4)).loc[(1, 4)].equals(senales(BASE, cortes(4)).loc[(1, 4)])


# ---------------------------------------------------------------------------------------------
# T2: group of the target course and the student's earlier record in that group
# ---------------------------------------------------------------------------------------------
def filas_t2(*filas):
    return pd.DataFrame([{"intento_id": i, "episodio_id": ep, "periodo": PER.get(p, p), "cod_carrera": prog, "codigo_asignatura": c}
                         for i, ep, p, c, prog in filas])


def t2(filas, intentos):
    return TR.senales_t2(filas, pd.DataFrame(intentos), TABLA).set_index("intento_id")


HIST = [att(1, "PRO-1", False, 3.0), att(1, "PRO-2", True, 5.0), att(1, "GEN-1", False, 2.0),
        att(2, "PRO-1", True, 6.0), att(2, "BAS-1", True, 5.5), att(3, "PRO-2", False, 3.5)]
ONEHOT = ["tipo_prof", "tipo_bas", "tipo_gen", "tipo_otr"]


def test_t2_one_hot_of_the_target_course_group():
    r = t2(filas_t2((10, 1, 2, "PRO-1", "P1"), (11, 1, 2, "BAS-1", "P1"), (12, 1, 2, "GEN-1", "P1"), (13, 1, 2, "OTR-1", "P1"),
                    (14, 1, 2, "EXC-1", "P1"), (15, 1, 2, "GEN-1", "P2")), HIST)
    assert r.loc[10, ONEHOT].tolist() == [1, 0, 0, 0]
    assert r.loc[11, ONEHOT].tolist() == [0, 1, 0, 0]
    assert r.loc[12, ONEHOT].tolist() == [0, 0, 1, 0]
    assert r.loc[13, ONEHOT].tolist() == [0, 0, 0, 1]
    assert r.loc[15, ONEHOT].tolist() == [1, 0, 0, 0]                  # the same course is professional in P2
    assert r.loc[14, ONEHOT].tolist() == [0, 0, 0, 0] and r.loc[14, TR.COLS_T2[4:]].isna().all()     # excluded: no group record


def test_t2_prior_record_uses_strictly_earlier_periods_of_the_same_group():
    r = t2(filas_t2((10, 1, 2, "PRO-1", "P1"), (11, 1, 3, "PRO-2", "P1"), (12, 1, 1, "PRO-1", "P1"), (13, 1, 2, "BAS-1", "P1"),
                    (14, 1, 3, "GEN-1", "P1")), HIST)
    a = r.loc[10]                                                     # 201720: only 201710 professional (3.0 failed, 5.0 passed)
    assert a["tipo_n_eval_prev"] == 2 and a["tipo_n_rep_prev"] == 1 and a["tipo_tasa_rep_prev"] == pytest.approx(0.5)
    assert a["tipo_prom_prev"] == pytest.approx(4.0) and a["tipo_sin_intentos_prev"] == 0
    b = r.loc[11]                                                     # 201810: + 201720 professional (6.0 passed)
    assert b["tipo_n_eval_prev"] == 3 and b["tipo_n_rep_prev"] == 1 and b["tipo_prom_prev"] == pytest.approx(14 / 3)
    c = r.loc[12]
    assert c["tipo_n_eval_prev"] == 0 and np.isnan(c["tipo_tasa_rep_prev"]) and np.isnan(c["tipo_prom_prev"]) and c["tipo_sin_intentos_prev"] == 1
    d = r.loc[13]                                                     # basic in 201720: its own period does not count
    assert d["tipo_n_eval_prev"] == 0 and d["tipo_sin_intentos_prev"] == 1
    e = r.loc[14]
    assert e["tipo_n_eval_prev"] == 1 and e["tipo_n_rep_prev"] == 1 and e["tipo_prom_prev"] == pytest.approx(2.0)


def test_t2_other_students_and_p58_periods_do_not_count():
    it = HIST + [att(1, "PRO-1", False, 1.0, ep=2), att(6, "PRO-1", False, 2.0), att(7, "PRO-2", True, 6.0)]
    r = t2(filas_t2((10, 1, 8, "PRO-1", "P1"), (11, 2, 2, "PRO-1", "P1")), it)
    assert r.loc[10]["tipo_n_eval_prev"] == 4 and r.loc[10]["tipo_n_rep_prev"] == 2 and r.loc[10]["tipo_n_p58_prev"] == 2
    assert r.loc[11]["tipo_n_eval_prev"] == 1 and r.loc[11]["tipo_n_rep_prev"] == 1


def test_t2_keeps_the_rows_and_their_order():
    f = filas_t2((12, 1, 3, "PRO-1", "P1"), (10, 1, 2, "GEN-1", "P1"), (11, 1, 1, "EXC-1", "P1"))
    out = TR.senales_t2(f, pd.DataFrame(HIST), TABLA)
    assert out["intento_id"].tolist() == [12, 10, 11] and list(out.columns) == ["intento_id", *TR.COLS_T2]


@pytest.mark.parametrize("cambio", ["cambiar", "borrar", "agregar", "invertir"])
def test_t2_facts_of_the_period_or_later_never_change_the_signals(cambio):
    fila = filas_t2((10, 1, 3, "PRO-1", "P1"))
    desde = [a for a in HIST if a["periodo"] >= PER[3]]
    antes = [a for a in HIST if a["periodo"] < PER[3]]
    otro = {"cambiar": [{**a, "nota_numerica": 1.0} for a in desde], "borrar": [],
            "agregar": desde + [att(4, "PRO-1", False), att(3, "PRO-2", False)],
            "invertir": [{**a, "aprobado_curricular": not a["aprobado_curricular"]} for a in desde]}[cambio]
    pd.testing.assert_series_equal(t2(fila, antes + desde).loc[10], t2(fila, antes + otro).loc[10])


# ---------------------------------------------------------------------------------------------
# first-year aggregates by group (vista_historica) use the same mapping
# ---------------------------------------------------------------------------------------------
def test_group_of_each_attempt_for_the_first_year_view():
    it = pd.DataFrame({"cod_carrera": ["P1", "P1", "P2", "P1"], "codigo_asignatura": ["PRO-1", "GEN-1", "GEN-1", "EXC-1"]})
    assert TR.grupo_de_intentos(it, TABLA).tolist() == ["profesional", "general", "profesional", "excluido"]
    it2 = pd.DataFrame({"cod_carrera": ["P1"], "codigo_asignatura": ["XXX"]})
    assert TR.grupo_de_intentos(it2, TABLA).isna().all()


# ---------------------------------------------------------------------------------------------
# registration of the candidates: kept groups unchanged, forbidden-column guards pass, every column has a family
# ---------------------------------------------------------------------------------------------
def test_candidate_groups_extend_the_kept_ones_and_the_earlier_candidates_do_not_change():
    from models import data as D
    from models import t2_data as TD2
    from models import vars_nuevas_data as VD

    num, cat = D.GRUPOS_TIPO["pre_entry+academico+tipo_ramo"]
    num0, cat0 = D.GRUPOS["pre_entry+academico"]
    assert num == num0 + TR.COLS_CORTE and cat == cat0
    assert set(D.GRUPOS) == {"pre_entry", "pre_entry+academico"} and set(D.GRUPOS_RAMOS) == {"pre_entry+academico+ramos_basicos"}
    c0 = TD2.CONJUNTOS["c_nuevas"]
    assert TD2.CONJUNTOS["c_nuevas+tipo_ramo"] == (c0[0] + TR.COLS_T2, c0[1])
    assert TD2.CONJUNTOS["c_nuevas+ramos_basicos+tipo_ramo"] == (c0[0] + RB.COLS_T2 + TR.COLS_T2, c0[1])
    assert TD2.CONJUNTOS["c_nuevas+ramos_basicos"] == (c0[0] + RB.COLS_T2, c0[1])         # the earlier candidate is intact
    assert VD.BLOQUES["tipo_ramo"] == TR.COLS_CORTE and VD.T6_BLOQUES["tipo_ramo"] == (TR.COLS_CORTE, [])
    assert VD.BLOQUES["ramos_basicos"] == RB.COLS_CORTE
    assert set(VD.BLOQUES["todo"]).isdisjoint(TR.COLS_CORTE)


def test_new_columns_pass_every_forbidden_column_guard():
    from models import data as D
    from models import t2_data as TD2
    from models import t3_data as TD3
    from models import t45_data as TD45
    from models import t6_data as TD6
    from models import vars_nuevas_data as VD

    D.assert_sin_fuga(D.GRUPOS_TIPO["pre_entry+academico+tipo_ramo"][0])
    for c in ("c_nuevas+tipo_ramo", "c_nuevas+ramos_basicos+tipo_ramo"):
        TD2.verificar_sin_fuga(*TD2.CONJUNTOS[c])
    VD.verificar_sin_fuga_nuevas(VD.BLOQUES["tipo_ramo"])
    TD3.verificar_sin_fuga(TR.COLS_CORTE, [])
    TD45.verificar_sin_fuga(TR.COLS_CORTE, [])
    TD6.verificar_sin_fuga(TR.COLS_CORTE, [])
    for prohibidas in (D.FORBIDDEN, TD2.PRIOR_OUTCOME, TD3.PROHIBIDAS, TD45.PROHIBIDAS, TD6.PROHIBIDAS, VD.PROHIBIDAS_NUEVAS):
        assert prohibidas.isdisjoint(TR.COLS_CORTE + TR.COLS_T2)


def test_every_new_column_has_a_plain_language_family():
    from evaluation import familias_variables as FV

    fam = FV.agrupar(TR.COLS_CORTE + TR.COLS_T2)
    assert set(fam) == {"tipo_ramo"}
    assert FV.ETIQUETA_FAMILIA["tipo_ramo"]
    assert FV.agrupar(RB.COLS_CORTE + RB.COLS_T2).keys() == {"ramos_basicos"}              # the earlier family is intact


def test_merge_of_the_side_tables_keeps_rows_and_order():
    from models import vars_nuevas_data as VD

    snap = pd.DataFrame({"episodio_id": [2, 1, 1, 3], "k": [2, 4, 2, 2], "x": [1, 2, 3, 4]})
    v = pd.DataFrame({"episodio_id": [1, 1, 2], "k": [2, 4, 2], **{c: 1.0 for c in TR.COLS_CORTE}})
    u = VD.unir_tipo(snap, v)
    assert list(u["episodio_id"]) == [2, 1, 1, 3] and list(u["x"]) == [1, 2, 3, 4]
    assert u.loc[3, TR.COLS_CORTE].isna().all() and (u.loc[:2, "prof_n_eval"] == 1.0).all()
    with pytest.raises(ValueError):
        VD.unir_tipo(snap, pd.concat([v, v]))


def test_builder_summary_is_aggregate_coverage_per_cut_and_group():
    from pipelines.snapshots import tipo_ramo as B

    v = pd.DataFrame({"episodio_id": [1, 2, 3, 1], "k": [2, 2, 2, 4], **{c: [0.0, 1.0, 1.0, 0.0] for c in TR.COLS_CORTE}})
    v["prof_n_eval"] = [0.0, 2.0, 3.0, 1.0]
    r = B.cobertura(v, "t1")
    assert r["t1_k2_con_prof"] == "0.6667" and r["t1_k4_con_prof"] == "1.0000" and r["t1_k2_filas"] == "3"
    assert all(isinstance(x, str) for x in r.values())


def test_runners_know_the_new_candidates_and_never_default_to_earlier_files():
    from evaluation import ablacion_variables as AB
    from evaluation import run_nuevas_t1 as R1
    from evaluation import run_nuevas_t2 as R2

    assert R1.nombre_modelo("cb", R1.GRUPO_TIPO) == "cb_tipo_ramo" and R1.nombre_modelo("lr", R1.GRUPO_ACAD) == "lr_acad"
    assert R1.nombre_modelo("cb", R1.GRUPO_RAMOS) == "cb_ramos_basicos"
    assert R1.PRIMARIOS_TIPO == ("lr_tipo_ramo", "cb_tipo_ramo")
    assert R1.parsear(["--conjunto", "tipo_ramo"]).salida == "resultados_t1_tipo_ramo"
    assert R1.parsear([]).salida == "resultados_t1_nuevas" and R1.parsear(["--conjunto", "ramos_basicos"]).salida == "resultados_t1_ramos_basicos"
    assert R1.prefijo_preds("resultados_t1_tipo_ramo") == "t1_tipo_ramo"
    assert R2.parsear(["--conjunto", "c_nuevas+tipo_ramo"]).salida == "resultados_t2_tipo_ramo"
    assert R2.parsear(["--conjunto", "c_nuevas+ramos_basicos+tipo_ramo"]).salida == "resultados_t2_ramos_basicos_tipo_ramo"
    assert R2.parsear([]).salida == "resultados_t2_nuevas"
    assert R2.parsear(["--conjunto", "c_nuevas+ramos_basicos"]).salida == "resultados_t2_ramos_basicos"
    assert AB.parsear(["--tarea", "t6", "--bloques", "tipo_ramo"]).salida == "ablacion_tipo_ramo"
    assert "tipo_ramo" in AB.VD.BLOQUES


def test_t2_p58_check_reads_the_columns_it_is_given_and_the_default_is_unchanged():
    from evaluation import run_nuevas_t2 as R2

    rng = np.random.default_rng(0)
    n = 400
    valid = pd.DataFrame({"persona_key": [f"p{i % 80}" for i in range(n)], "periodo": ["202310", "202320"] * (n // 2),
                          "y": rng.integers(0, 2, n), "tipo_n_p58_prev": [0.0] * 300 + [2.0] * 100, "fam_n_p58_prev": [0.0] * 350 + [1.0] * 50})
    preds = {"valid": {"a": rng.random(n), "b": rng.random(n)}}
    r = R2.valid_sin_p58({"valid": valid}, preds, 5, [("a", "b")], ("tipo_n_p58_prev",))
    assert r["n"] == 300
    both = R2.valid_sin_p58({"valid": valid}, preds, 5, [("a", "b")], ("tipo_n_p58_prev", "fam_n_p58_prev"))
    assert both["n"] == 300
    assert R2.valid_sin_p58({"valid": valid}, preds, 5, [("a", "b")])["n"] == 350             # the earlier run reads the family column
    sin_fam = {"valid": valid.drop(columns="fam_n_p58_prev")}                                   # a set without the basic-science block
    assert R2.valid_sin_p58(sin_fam, preds, 5, [("a", "b")], ("tipo_n_p58_prev",))["n"] == 300
