"""D114 decision helper of the T1 ablation of the new variables (no models are trained here)."""
import pytest

from evaluation import run_nuevas_t1 as R


def ev(ap, deltas):
    """``ap``: valid AP per model; ``deltas``: {candidate: (punto, lo, hi)} against the kept model ``cb_acad``."""
    out = {m: {"ap": {"punto": v, "lo": v - 0.03, "hi": v + 0.03}} for m, v in ap.items()}
    for c, (p, lo, hi) in deltas.items():
        out[f"{c}__vs__cb_acad"] = {"ap": {"punto": p, "lo": lo, "hi": hi}}
    return out


def test_model_names():
    assert R.nombre_modelo("cb", R.GRUPO_ACAD) == "cb_acad" and R.nombre_modelo("lr", R.GRUPO_NUEVAS) == "lr_nuevas"
    assert R.nombre_modelo("cb", "pre_entry+academico+malla") == "cb_nuevas_malla"


def test_the_kept_model_stays_unless_the_paired_interval_excludes_zero_in_favour_of_the_candidate():
    e = ev({"cb_acad": 0.30, "cb_nuevas": 0.33, "lr_nuevas": 0.31}, {"cb_nuevas": (0.03, -0.001, 0.06), "lr_nuevas": (0.01, -0.02, 0.04)})
    d = R.decision_d114(e, "cb_acad", R.PRIMARIOS)
    assert d["decision"] == "se_conserva" and d["modelo"] == "cb_acad"
    e = ev({"cb_acad": 0.30, "cb_nuevas": 0.33, "lr_nuevas": 0.31}, {"cb_nuevas": (0.03, 0.005, 0.06), "lr_nuevas": (0.01, -0.02, 0.04)})
    d = R.decision_d114(e, "cb_acad", R.PRIMARIOS)
    assert d["decision"] == "reemplaza" and d["modelo"] == "cb_nuevas"


def test_an_interval_below_zero_never_replaces_and_an_ap_tie_goes_to_the_simpler_family():
    e = ev({"cb_acad": 0.30, "cb_nuevas": 0.28, "lr_nuevas": 0.28}, {"cb_nuevas": (-0.02, -0.05, 0.0), "lr_nuevas": (-0.02, -0.04, 0.0)})
    assert R.decision_d114(e, "cb_acad", R.PRIMARIOS)["decision"] == "se_conserva"
    e = ev({"cb_acad": 0.30, "cb_nuevas": 0.35, "lr_nuevas": 0.35}, {"cb_nuevas": (0.05, 0.01, 0.09), "lr_nuevas": (0.05, 0.01, 0.09)})
    assert R.decision_d114(e, "cb_acad", R.PRIMARIOS)["modelo"] == "lr_nuevas"


def test_t2_decision_uses_the_paired_delta_of_the_cluster_bootstrap():
    from evaluation import run_nuevas_t2 as R2

    def e(ap, delta):
        return {"cb_c": {"ap": {"punto": 0.49, "lo": 0.48, "hi": 0.5}}, "cb_c_nuevas": {"ap": {"punto": ap, "lo": 0, "hi": 1}},
                "lr_c_nuevas": {"ap": {"punto": 0.45, "lo": 0, "hi": 1}},
                "__delta__cb_c_nuevas__cb_c": {"ap": {"punto": delta[0], "lo": delta[1], "hi": delta[2]}},
                "__delta__lr_c_nuevas__cb_c": {"ap": {"punto": -0.04, "lo": -0.05, "hi": -0.03}}}
    assert R2.decision_d114(e(0.50, (0.01, -0.002, 0.02)), "cb_c", R2.PRIMARIOS)["decision"] == "se_conserva"
    d = R2.decision_d114(e(0.51, (0.02, 0.01, 0.03)), "cb_c", R2.PRIMARIOS)
    assert d["decision"] == "reemplaza" and d["modelo"] == "cb_c_nuevas"


def test_t2_merge_adds_the_candidates_and_refuses_when_the_kept_model_does_not_reproduce():
    from evaluation import run_nuevas_t2 as R2

    def m(ap):
        return {"ap": {"punto": ap, "lo": ap - 0.01, "hi": ap + 0.01}}

    def bloque(extra):
        d = {"cb_c": m(0.5), "lr_c": m(0.47), **extra}
        return d
    prev = {"evaluacion": {"pares": [["cb_c", "lr_c"]], **{sp: bloque({}) for sp in R2.SPLITS_EVAL}, "calibracion_test": {"cb_c": [1]}},
            "info": {"cb_c": {}}, "tiempos_s": {"cb_c": 1.0}}
    nuevo = {"evaluacion": {"pares": [["cb_c_nuevas", "cb_c"], ["lr_c_nuevas", "lr_c"], ["cb_c", "lr_c"]],
                            **{sp: bloque({"cb_c_nuevas": m(0.51), "lr_c_nuevas": m(0.48), "__delta__cb_c_nuevas__cb_c": m(0.01),
                                           "__delta__lr_c_nuevas__lr_c": m(0.01), "__delta__cb_c__lr_c": m(0.03)})
                               for sp in R2.SPLITS_EVAL}, "d114": {"decision": "reemplaza"}},
             "info": {"cb_c_nuevas": {"x": 1}, "lr_c_nuevas": {"x": 2}}, "tiempos_s": {"cb_c_nuevas": 5.0}, "snapshot_hash": "h"}
    out = R2.fusionar_resultados(prev, nuevo, ("cb_c_nuevas", "lr_c_nuevas"), {"calibracion_test": {"cb_c_nuevas": [2]}})
    assert out["evaluacion"]["valid"]["cb_c_nuevas"]["ap"]["punto"] == 0.51
    assert "__delta__cb_c_nuevas__cb_c" in out["evaluacion"]["test"] and "__delta__cb_c__lr_c" not in out["evaluacion"]["test"]
    assert out["evaluacion"]["calibracion_test"] == {"cb_c": [1], "cb_c_nuevas": [2]}
    assert out["info"]["lr_c_nuevas"] == {"x": 2} and out["tiempos_s"]["cb_c_nuevas"] == 5.0 and "cb_c_nuevas" not in prev["evaluacion"]["valid"]
    nuevo["evaluacion"]["valid"]["cb_c"] = m(0.49)
    with pytest.raises(RuntimeError):
        R2.fusionar_resultados(prev, nuevo, ("cb_c_nuevas",), {})


def test_t2_merge_can_adopt_a_candidate_whose_reference_is_the_current_kept_model():
    """D127: the course-type run compares against ``cb_c_nuevas`` (already in ``resultados_t2.json``); a pair whose other end is not merged is skipped."""
    from evaluation import run_nuevas_t2 as R2

    def m(ap):
        return {"ap": {"punto": ap, "lo": ap - 0.01, "hi": ap + 0.01}}
    N = "cb_c_nuevas_ramos_basicos_tipo_ramo"
    prev = {"evaluacion": {"pares": [["cb_c_nuevas", "cb_c"]], **{sp: {"cb_c_nuevas": m(0.5)} for sp in R2.SPLITS_EVAL}},
            "info": {"cb_c_nuevas": {}}, "tiempos_s": {}}
    nuevo = {"evaluacion": {"pares": [[N, "cb_c_nuevas"], [f"lr_{N[3:]}", "cb_c_nuevas"], [N, f"lr_{N[3:]}"]],
                            **{sp: {"cb_c_nuevas": m(0.5), N: m(0.51), f"lr_{N[3:]}": m(0.4), f"__delta__{N}__cb_c_nuevas": m(0.01),
                                    f"__delta__lr_{N[3:]}__cb_c_nuevas": m(-0.1), f"__delta__{N}__lr_{N[3:]}": m(0.1)}
                               for sp in R2.SPLITS_EVAL}, "d114": {"decision": "se_conserva"}},
             "info": {N: {"x": 1}}, "tiempos_s": {N: 7.0}, "snapshot_hash": "h"}
    out = R2.fusionar_resultados(prev, nuevo, (N,), {}, kept="cb_c_nuevas", registro="adopcion_t2_tipo_ramo", motivo="amendment")
    ev = out["evaluacion"]
    assert ev["test"][N]["ap"]["punto"] == 0.51 and f"__delta__{N}__cb_c_nuevas" in ev["test"]
    assert f"lr_{N[3:]}" not in ev["test"] and f"__delta__{N}__lr_{N[3:]}" not in ev["test"]
    assert [N, "cb_c_nuevas"] in ev["pares"] and [N, f"lr_{N[3:]}"] not in ev["pares"]
    assert out["adopcion_t2_tipo_ramo"]["modelos"] == [N] and out["adopcion_t2_tipo_ramo"]["motivo"] == "amendment"
    assert "adopcion_d114_nuevas" not in out
    nuevo["evaluacion"]["valid"]["cb_c_nuevas"] = m(0.49)
    with pytest.raises(RuntimeError):
        R2.fusionar_resultados(prev, nuevo, (N,), {}, kept="cb_c_nuevas", registro="adopcion_t2_tipo_ramo", motivo="amendment")


def test_course_type_adoption_gate_follows_the_t2_amendment():
    """Validation WITHOUT P58 must exclude 0 in favour; neither confirmation split may show a significant loss."""
    from evaluation import run_nuevas_t2 as R2
    N, K = R2.NOMBRE_TIPO, R2.KEPT_RAMOS

    def ap(lo, hi):
        return {"ap": {"punto": (lo + hi) / 2, "lo": lo, "hi": hi}}

    def ev(sin_p58=(0.006, 0.01), test=(0.004, 0.006), post=(0.002, 0.004)):
        return {"valid_sin_p58": {f"__delta__{N}__{K}": ap(*sin_p58)}, "test": {f"__delta__{N}__{K}": ap(*test)},
                "posterior": {f"__delta__{N}__{K}": ap(*post)}}
    assert R2.cumple_enmienda_tipo(ev()) is True
    assert R2.cumple_enmienda_tipo(ev(sin_p58=(-0.001, 0.01))) is False
    assert R2.cumple_enmienda_tipo(ev(test=(-0.02, -0.01))) is False
    assert R2.cumple_enmienda_tipo(ev(post=(-0.02, -0.01))) is False
    assert R2.cumple_enmienda_tipo({}) is False


def test_merge_tolerance_lets_float32_reads_of_the_kept_model_through():
    from evaluation import run_nuevas_t2 as R2

    def m(ap):
        return {"ap": {"punto": ap, "lo": ap - 0.01, "hi": ap + 0.01}}
    N = "cb_x"
    prev = {"evaluacion": {"pares": [], **{sp: {"cb_c_nuevas": m(0.5)} for sp in R2.SPLITS_EVAL}}, "info": {}, "tiempos_s": {}}
    nuevo = {"evaluacion": {"pares": [], **{sp: {"cb_c_nuevas": m(0.5 + 3e-8), N: m(0.51)} for sp in R2.SPLITS_EVAL}, "d114": {}},
             "info": {N: {}}, "tiempos_s": {}, "snapshot_hash": "h"}
    with pytest.raises(RuntimeError):
        R2.fusionar_resultados(prev, nuevo, (N,), {}, kept="cb_c_nuevas")
    assert N in R2.fusionar_resultados(prev, nuevo, (N,), {}, kept="cb_c_nuevas", tol=1e-6)["evaluacion"]["valid"]
