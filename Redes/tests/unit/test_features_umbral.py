"""Rule-proximity features of T4 / T5 (D126, ``pipelines/snapshots/features_umbral.py``): distance to the elimination threshold of the
regulation in force at the cut, courses at the edge of the 2nd / 3rd opportunity, progress against the 50 % requirement and the P58
companions. Point-in-time perturbation guards. No database."""
import itertools

import pytest

pd = pytest.importorskip("pandas")
np = pytest.importorskip("numpy")

from pipelines.snapshots import features_umbral as FU           # noqa: E402
from pipelines.snapshots import rules_variables as RV           # noqa: E402
from tests.unit.test_variables_nuevas import CORTES, MALLA, PER, POP, att    # noqa: E402

CORTES_2_4 = CORTES[["episodio_id", "k", "periodo_admision"]]


def construir(intentos, cortes=CORTES_2_4, pop=POP, malla=MALLA):
    return FU.construir_umbral(cortes, pop, pd.DataFrame(intentos), malla).set_index(["episodio_id", "k"])


# ---------------------------------------------------------------------------------------------
# the distance is the one of the projection, with the thresholds as arguments
# ---------------------------------------------------------------------------------------------
def test_distance_equals_the_projection_distance_of_letters_a_and_b_on_a_grid():
    """The frozen feature keeps letters a and b only. The projection adds letter c (D130), so it is never larger and equals the feature wherever
    letter c is not strictly the nearest."""
    from evaluation import vista_proyeccion as VP

    filas = [dict(episodio_id=i, reg_rep2_total=a, reg_rep3_cursos=b, pend_1ra=c, pend_2da=d, pend_3ra=0)
             for i, (a, b, c, d) in enumerate(itertools.product(range(0, 8), range(0, 4), range(0, 5), range(0, 4)))]
    c = pd.DataFrame(filas)
    proyeccion = VP.distancia_umbral(c)
    obtenido = FU.distancia_al_umbral(c["reg_rep2_total"], c["reg_rep3_cursos"], c["pend_1ra"], c["pend_2da"],
                                      np.full(len(c), RV.UMBRAL_2DA_NUEVO), np.full(len(c), RV.UMBRAL_3RA_NUEVO))
    esperado = proyeccion["distancia"].to_numpy()
    sin_c = (proyeccion["letra_cercana"] != "c").to_numpy()
    np.testing.assert_array_equal(obtenido[sin_c], esperado[sin_c])
    assert (obtenido[~sin_c] > esperado[~sin_c]).all() and (obtenido >= esperado).all()


def test_a_missing_threshold_leaves_only_the_other_part_of_the_distance():
    d = FU.distancia_al_umbral([0], [0], [0], [0], [np.nan], [1])
    assert d[0] == 3                               # no 3rd-opportunity failure yet and no pending course: three failures
    assert np.isnan(FU.distancia_al_umbral([0], [0], [0], [0], [np.nan], [np.nan])[0])


def test_threshold_columns_are_the_documented_ones():
    assert (RV.UMBRAL_2DA_CB_ANTIGUO, RV.UMBRAL_2DA_CP_ANTIGUO, RV.UMBRAL_3RA_ANTIGUO) == (5, 3, 1)
    assert (RV.UMBRAL_2DA_NUEVO, RV.UMBRAL_3RA_NUEVO, RV.AVANCE_MINIMO) == (6, 2, 0.5)
    assert "um_reglamento_nuevo" not in FU.UMBRAL_MODELO and set(FU.UMBRAL_MODELO) < set(FU.UMBRAL_COLS)


# ---------------------------------------------------------------------------------------------
# counts at the edge of the opportunities
# ---------------------------------------------------------------------------------------------
BASE = [
    att(1, "0001-00001", 1, False), att(2, "0001-00001", 2, False), att(3, "0001-00001", 3, False),   # failed three times (3rd)
    att(1, "0001-00002", 1, False), att(2, "0001-00002", 2, False),                                    # failed twice, pending
    att(2, "0001-00003", 1, False), att(3, "0001-00003", 2, True),                                     # failed once, approved
    att(4, "0001-00004", 1, False),                                                                    # failed once, pending
]


def test_courses_at_the_edge_of_the_second_and_third_opportunity_and_the_worst_course():
    r = construir(BASE).loc[(1, 4)]
    assert r["um_pend_1ra"] == 1 and r["um_pend_2da"] == 1
    assert r["um_rep2_total"] == 2 and r["um_rep3_cursos"] == 1
    assert r["um_max_fallas_curso"] == 3
    assert r["um_fallas_ult_sem"] == 1                       # slot 4: only 0001-00004 failed
    assert r["um_distancia"] == 0                            # a course already failed the 3rd opportunity: 50-B / 52-B
    assert not r["um_reglamento_nuevo"] and not r["um_p58"] and not r["um_ult_p58"]


def test_old_regulation_uses_the_threshold_of_the_cycle_of_the_student():
    cb = [att(1, c, 1, False) for c in ("0001-00001", "0001-00002", "0001-00003", "0001-00004")] + \
         [att(2, c, 2, False) for c in ("0001-00001", "0001-00002", "0001-00003", "0001-00004")]
    r = construir(cb).loc[(1, 2)]
    # Ciclo Basico: 4 courses failed in the 2nd opportunity (threshold 5), all pending in the 2nd: the 3rd-opportunity rule needs 1 failure
    assert r["um_rep2_total"] == 4 and r["um_pend_2da"] == 4 and r["um_distancia"] == 1
    cp = [att(3, c, 1, False) for c in ("0001-00007", "0001-00010", "0001-00011")] + \
         [att(4, c, 2, False) for c in ("0001-00007", "0001-00010", "0001-00011")]
    r = construir(cp).loc[(1, 4)]
    assert r["um_rep2_total"] == 3 and r["um_distancia"] == 0       # Ciclo Profesional: three failures in the 2nd opportunity (52-A)


def test_a_pending_course_failed_once_needs_one_more_failure_a_fresh_one_needs_two():
    cb = [att(1, c, 1, False) for c in ("0001-00001", "0001-00002", "0001-00003", "0001-00004")] + \
         [att(2, c, 2, False) for c in ("0001-00001", "0001-00002", "0001-00003")] + \
         [att(2, "0001-00004", 2, True)]
    r = construir(cb).loc[(1, 2)]
    # 3 courses failed twice (pending in the 2nd), one approved: the 3rd-opportunity rule is the closest (1 failure)
    assert r["um_pend_2da"] == 3 and r["um_distancia"] == 1
    una = construir([att(1, "0001-00001", 1, False)]).loc[(1, 2)]
    assert una["um_pend_1ra"] == 1 and una["um_distancia"] == 2          # old: min(d2 = 9, d3 = 2): a course failed once needs 2 more failures for the 3rd


def test_missing_cycle_leaves_only_the_third_opportunity_part():
    malla = MALLA.drop(columns="semestre_texto").assign(semestre_texto=None)
    r = construir([att(1, "0001-00001", 1, False)], malla=malla).loc[(1, 2)]
    assert r["um_distancia"] == 2


def test_nothing_recorded_gives_zero_counts_and_a_full_distance():
    r = construir([att(1, "0001-00001", 1, True)]).loc[(1, 2)]
    assert (r[["um_pend_1ra", "um_pend_2da", "um_rep2_total", "um_rep3_cursos", "um_max_fallas_curso", "um_fallas_ult_sem"]] == 0).all()
    assert r["um_distancia"] == 3


# ---------------------------------------------------------------------------------------------
# regulation in force at the cut
# ---------------------------------------------------------------------------------------------
POP_NUEVO = POP.assign(periodo_admision="202410")
CORTES_NUEVO = pd.DataFrame({"episodio_id": [1, 1], "k": [2, 4], "periodo_admision": ["202410", "202410"]})


def att_p(periodo, cod, opo, aprobado):
    return {**att(1, cod, opo, aprobado), "periodo": periodo}


def test_regulation_follows_the_period_of_the_cut_and_the_progress_requirement_only_exists_in_the_old_one():
    intentos = [att_p("202410", c, 1, False) for c in ("0001-00001", "0001-00002", "0001-00003", "0001-00004")] + \
               [att_p("202420", c, 2, False) for c in ("0001-00001", "0001-00002", "0001-00003", "0001-00004")] + \
               [att_p("202510", "0001-00007", 1, False), att_p("202520", "0001-00007", 2, False)]
    f = construir(intentos, cortes=CORTES_NUEVO, pop=POP_NUEVO)
    antiguo, nuevo = f.loc[(1, 2)], f.loc[(1, 4)]                 # cuts 202420 and 202520
    assert not antiguo["um_reglamento_nuevo"] and nuevo["um_reglamento_nuevo"]
    assert antiguo["um_distancia"] == 1                           # old rule: one failure in the 3rd opportunity eliminates
    assert nuevo["um_rep2_total"] == 5 and nuevo["um_pend_2da"] == 5
    assert nuevo["um_distancia"] == 2                             # new rule: 1 of 6 missing in the 2nd (a fresh course: 2), 2 of 2 missing in the 3rd (pending: 1 + 1)
    assert antiguo["um_dist_avance"] == 0 and antiguo["um_bajo_avance"] == 1      # two semesters without an approved credit: 52-C is met
    assert pd.isna(nuevo["um_dist_avance"]) and pd.isna(nuevo["um_bajo_avance"])
    assert not pd.isna(nuevo["um_avance_ult"])                    # the raw share is still given


# ---------------------------------------------------------------------------------------------
# progress against the 50 % requirement (52-C, old regulation)
# ---------------------------------------------------------------------------------------------
def test_progress_share_run_distance_and_flag():
    intentos = [att(1, "0001-00001", 1, False), att(1, "0001-00002", 1, True),          # 4 / 8 = 0.5 (not below)
                att(2, "0001-00003", 1, False), att(2, "0001-00004", 1, False),         # 0 / 8
                att(3, "0001-00001", 2, False), att(3, "0001-00003", 2, False),         # 0 / 8
                att(4, "0001-00001", 3, True), att(4, "0001-00003", 3, True)]           # 8 / 8
    f = construir(intentos)
    r2, r4 = f.loc[(1, 2)], f.loc[(1, 4)]
    assert r2["um_avance_ult"] == 0.0 and r2["um_consec_avance_lt50"] == 1 and r2["um_dist_avance"] == 1 and r2["um_bajo_avance"] == 1
    assert r4["um_avance_ult"] == 1.0 and r4["um_consec_avance_lt50"] == 0 and r4["um_dist_avance"] == 2 and r4["um_bajo_avance"] == 0


def test_no_evaluated_credits_leaves_the_progress_missing():
    r = construir([att(1, "0001-00001", 1, True, evaluado=False)]).loc[(1, 2)]
    assert pd.isna(r["um_avance_ult"]) and pd.isna(r["um_bajo_avance"]) and r["um_consec_avance_lt50"] == 0


# ---------------------------------------------------------------------------------------------
# P58: no failure is recorded in 201920 / 202010
# ---------------------------------------------------------------------------------------------
CORTES_P58 = pd.DataFrame({"episodio_id": [1, 1], "k": [5, 7], "periodo_admision": ["201710", "201710"]})


def test_p58_semesters_never_produce_a_failure_and_raise_the_companion_flags():
    intentos = [att(5, "0001-00001", 1, False), att(6, "0001-00001", 2, False),          # slot 6 = 201920 (P58): the failure is not recorded
                att(6, "0001-00002", 1, True), att(7, "0001-00003", 1, False)]           # slot 7 = 202010 (P58)
    f = construir(intentos, cortes=CORTES_P58)
    r5, r7 = f.loc[(1, 5)], f.loc[(1, 7)]
    assert not r5["um_p58"] and not r5["um_ult_p58"] and r5["um_fallas_ult_sem"] == 1
    assert r7["um_p58"] and r7["um_ult_p58"]
    assert r7["um_rep2_total"] == 0 and r7["um_fallas_ult_sem"] == 0       # counts over recorded semesters only: a lower bound
    assert r7["um_max_fallas_curso"] == 1                                  # only the slot-5 failure is recorded


def test_the_flag_needs_attempts_in_the_p58_semester():
    intentos = [att(5, "0001-00001", 1, False)]                                         # nothing in slots 6 and 7
    r = construir(intentos, cortes=CORTES_P58).loc[(1, 7)]
    assert not r["um_p58"] and not r["um_ult_p58"]


# ---------------------------------------------------------------------------------------------
# point-in-time guard
# ---------------------------------------------------------------------------------------------
def test_attempts_after_the_cut_never_change_a_feature():
    base = [att(1, "0001-00001", 1, False), att(2, "0001-00001", 2, False), att(1, "0001-00002", 1, True)]
    futuro = [att(3, "0001-00001", 3, False), att(4, "0001-00003", 1, False), att(4, "0001-00002", 1, False)]
    a = construir(base).loc[(1, 2)]
    b = construir(base + futuro).loc[(1, 2)]
    pd.testing.assert_series_equal(a, b)
    assert not construir(base).loc[(1, 4)].equals(construir(base + futuro).loc[(1, 4)])     # the later cut does see them


def test_a_failure_in_the_first_slot_after_the_cut_changes_nothing_at_that_cut_but_everything_at_the_next():
    base = [att(1, "0001-00001", 1, False), att(2, "0001-00002", 1, True)]
    cambiado = base + [att(3, "0001-00001", 2, False)]                                  # slot 3 > k = 2
    a, b = construir(base), construir(cambiado)
    pd.testing.assert_series_equal(a.loc[(1, 2)], b.loc[(1, 2)])
    assert a.loc[(1, 4)]["um_rep2_total"] == 0 and b.loc[(1, 4)]["um_rep2_total"] == 1


def test_k_zero_is_refused_and_the_row_order_follows_the_cuts():
    with pytest.raises(ValueError):
        FU.construir_umbral(pd.DataFrame({"episodio_id": [1], "k": [0], "periodo_admision": ["201710"]}), POP, pd.DataFrame([att(1, "0001-00001", 1, True)]), MALLA)
    c = pd.DataFrame({"episodio_id": [1, 1], "k": [4, 2], "periodo_admision": ["201710", "201710"]})
    out = FU.construir_umbral(c, POP, pd.DataFrame([att(1, "0001-00001", 1, False)]), MALLA)
    assert out["k"].tolist() == [4, 2] and list(out.columns) == ["episodio_id", "k", *FU.UMBRAL_COLS]


def test_without_attempt_detail_the_columns_are_missing_not_zero():
    out = FU.sin_detalle(CORTES_2_4)
    assert out["um_pend_1ra"].isna().all() and not out["um_p58"].any() and list(out.columns) == ["episodio_id", "k", *FU.UMBRAL_COLS]
