import json

import pandas as pd
import pytest

from evaluation import quantum_matricula as QM

TRASLADOS = pd.DataFrame(columns=["origen_episodio_id", "destino_episodio_id", "primer_periodo_destino", "cuenta_abandono"])


def _t3(filas):
    """(episode, person, program, admission, tiempo, causa, salida_tipo)"""
    d = pd.DataFrame(filas, columns=["episodio_id", "persona_key", "cod_programa", "periodo_admision", "tiempo", "causa", "salida_tipo"])
    return d.assign(cambio_programa=False, ultimo_e=False, ultimo_causal=None, seguimiento_max=20)


def _mat(filas):
    return pd.DataFrame([(q, c, int(p[:4]), p[4:]) for q, c, p in filas], columns=["persona_key", "cod_programa", "anio", "sem"])


@pytest.fixture
def corte_2024():
    t3 = _t3([
        (1, "a", "100", "202310", 7, 0, None),             # open and enrolled
        (2, "b", "100", "202310", 7, 0, None),             # open, not enrolled at the cut, enrolled again a year later
        (3, "c", "100", "201910", 10, 1, None),            # egress in 202320, still enrolled
        (4, "d", "100", "202210", 4, 2, "explicita"),      # exit in 202320, still enrolled
        (5, "e", "900", "202210", 9, 0, None),             # Plan Comun episode enrolled under its specialty
    ])
    mat = _mat([("a", "100", "202410"), ("b", "100", "202320"), ("b", "100", "202510"), ("c", "100", "202410"), ("d", "100", "202410"),
                ("e", "200", "202410"), ("f", "100", "202410")])
    return QM.conteos_corte(t3, TRASLADOS, mat, {5: "200"}, {("f", "100"): "201310"}, "202410")


def test_each_enrollment_is_counted_once(corte_2024):
    c = corte_2024
    matriculados = sum(r["n"] for k in ("stock", "egresados", "salidas") for r in c[k] if r["cod_matricula"]) + sum(r["n"] for r in c["fuera"])
    assert c["matricula"] == matriculados == 5


def test_interruption_is_open_without_enrollment_and_keeps_its_return(corte_2024):
    (r,) = [r for r in corte_2024["stock"] if not r["cod_matricula"]]
    assert (r["cod"], r["j"], r["ausencia"], r["despues"], r["n"]) == ("100", 3, 1, True, 1)


def test_egress_still_enrolled_has_cohort_and_lag(corte_2024):
    (r,) = corte_2024["egresados"]
    assert (r["cohorte"], r["rezago"], r["cod_matricula"]) == (2019, 1, "100")


def test_plan_comun_is_enrolled_under_the_specialty(corte_2024):
    (r,) = [r for r in corte_2024["stock"] if r["cod"] == "900"]
    assert r["cod_matricula"] == "200"


def test_enrollment_outside_the_population_keeps_its_admission_year(corte_2024):
    assert corte_2024["fuera"] == [{"cod": "100", "admision": "2013", "n": 1}]


def test_one_enrollment_of_two_episodes_goes_to_the_open_one():
    t3 = _t3([(1, "a", "100", "201910", 4, 2, "explicita"), (2, "a", "100", "202310", 7, 0, None)])
    c = QM.conteos_corte(t3, TRASLADOS, _mat([("a", "100", "202410")]), {}, {}, "202410")
    assert c["salidas"] == [] and c["fuera"] == [] and c["stock"][0]["cod_matricula"] == "100"


def test_the_year_after_the_last_cut_is_unknown_and_there_are_no_person_keys():
    t3 = _t3([(1, "persona-x", "100", "202310", 7, 0, None)])
    c = QM.conteos_corte(t3, TRASLADOS, _mat([("persona-x", "100", "202610")]), {}, {}, "202610")
    assert c["stock"][0]["despues"] is None
    assert "persona" not in json.dumps(c)


# ------------------------------------------------------------------------------------------------------ estimation and document (D157)
def _conteo(corte, derecho=80, sin=10):
    """Program 100 (faculty A): 90 of 100 open episodes enrolled; 900 (Plan Comun) enrolled under 100 from slot 3; 200 (Derecho): egressed people enrolled."""
    return {"corte": corte, "matricula": 0,
            "stock": [{"cod": "100", "j": 1, "final": "abierto", "cod_matricula": "100", "ausencia": 0, "despues": None, "n": 100 - sin},
                      {"cod": "100", "j": 1, "final": "abierto", "cod_matricula": "", "ausencia": 1, "despues": None, "n": sin},
                      {"cod": "8643", "j": 1, "final": "abierto", "cod_matricula": "8643", "ausencia": 0, "despues": None, "n": 20},
                      {"cod": "8643", "j": 3, "final": "abierto", "cod_matricula": "100", "ausencia": 0, "despues": None, "n": 8},
                      {"cod": "8643", "j": 3, "final": "abierto", "cod_matricula": "", "ausencia": 1, "despues": None, "n": 2}],
            "egresados": [{"cod": "200", "cohorte": 2019, "rezago": 1, "cod_matricula": "200", "despues": None, "n": derecho},
                          {"cod": "200", "cohorte": 2019, "rezago": 1, "cod_matricula": "", "despues": None, "n": 100 - derecho}],
            "salidas": [], "fuera": [{"cod": "200", "admision": "2012", "n": 3}]}


FACULTAD = {"100": "A", "200": "Juridicas", "8643": "A"}


def test_the_cut_is_the_enrollment_on_record_by_program_of_enrollment():
    b = QM.estimar({"cortes": [_conteo("202610")]}, "202610", FACULTAD)
    assert {c: b[c]["corte"] for c in b} == {"100": 98, "200": 83, "8643": 20}


def test_plan_comun_keeps_its_own_shares_split_by_specialty():
    b = QM.estimar({"cortes": [_conteo("202610")]}, "202610", FACULTAD)["8643"]
    assert b["en_carrera"] == [1.0, 0.0, 0.0] and b["en_otra"] == {"100": [0.0, 0.8, 0.0]}


def test_the_permanence_after_the_egress_is_the_one_of_its_faculty():
    b = QM.estimar({"cortes": [_conteo("202610")]}, "202610", FACULTAD)
    assert b["200"]["permanencia_egreso"][1] == pytest.approx(0.8) and not any(b["100"]["permanencia_egreso"])
    assert b["200"]["egresados"] == [{"cohorte": 2019, "rezago": 1, "n": 100}]


def test_an_origin_never_reads_a_later_cut():
    tarde = {"cortes": [_conteo("202210"), _conteo("202310", derecho=10, sin=60)]}
    assert QM.estimar(tarde, "202210", FACULTAD) == QM.estimar({"cortes": [_conteo("202210")]}, "202210", FACULTAD)
    with pytest.raises(ValueError):
        QM.estimar(tarde, "202110", FACULTAD)


def _documento(matricula_100=98):
    filas = {"100": matricula_100, "200": 83, "8643": 20}
    serie = lambda c: [{"anio": 2026, "matricula_activa": 1, "egresos": 5, "matricula_banner": filas[c]}]
    return {"meta": {"corte": "202610", "huella": "x", "definiciones": ["Las interrupciones forman parte del stock.", "Otra."]},
            "programas": [{"cod_programa": c, "facultad": f, "serie": serie(c), "interrupcion_pct": 0.5} for c, f in FACULTAD.items()],
            "backtest": {"origenes": [{"origen": "202210", "programas": {c: {"facultad": f} for c, f in FACULTAD.items()},
                                       "observado": {"100": [{"anio": 2026, "matricula_activa": 1, "egresos": 5, "salidas": 2}]}}]}}


def test_the_document_takes_the_enrollment_on_record_and_keeps_the_stock_apart():
    doc = QM.aplicar(_documento(), {"cortes": [_conteo("202210"), _conteo("202610")]})
    p = {x["cod_programa"]: x for x in doc["programas"]}
    assert p["100"]["serie"][0] == {"anio": 2026, "matricula_activa": 98, "en_curso": 1, "egresos": 5, "matricula_banner": 98}
    assert p["100"]["interrupcion_pct"] == pytest.approx(0.1) and p["100"]["matriculados"]["corte"] == 98
    o = doc["backtest"]["origenes"][0]
    assert o["observado"]["100"][0]["matricula_activa"] == 98 and "matriculados" in o["programas"]["200"]
    assert "no cuentan como matrícula" in doc["meta"]["definiciones"][0] and doc["meta"]["definiciones"][1] == "Otra."
    assert doc["meta"]["huella"] != "x"


def test_counts_of_other_data_are_refused():
    with pytest.raises(ValueError, match="same data"):
        QM.aplicar(_documento(matricula_100=97), {"cortes": [_conteo("202210"), _conteo("202610")]})
