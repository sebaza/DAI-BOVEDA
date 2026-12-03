"""Yearly eliminations of the view "Lo que pasó": ACADEMIC eliminations only (first academic elimination of the person, ever).

Administrative closures (no inscribe asignaturas, egresado sin titularse) and ``otras`` are published apart, never as a rate.
"""
import numpy as np
import pandas as pd
import pytest

from evaluation import vista_egreso as VE
from evaluation import vista_historica as VH


def _h(filas):
    """History of E states: ``(persona, programa, periodo, causal)``."""
    fac = {"P1": "Facultad A", "P2": "Facultad A", "P3": "Facultad B"}
    return pd.DataFrame([{"persona_key": p, "episodio_id": i, "cod_programa": c, "programa": f"Programa {c}", "facultad": fac[c],
                          "periodo": per, "cod_causal": cau} for i, (p, c, per, cau) in enumerate(filas)])


def test_los_grupos_academicos_y_administrativos_no_se_cruzan_y_otras_no_es_ninguno():
    assert VH.GRUPOS_ACADEMICOS == ("cuarta", "tercera", "segunda", "avance", "varias")
    assert VH.GRUPOS_ADMINISTRATIVOS == ("no_inscribe", "egresado")
    assert set(VH.GRUPOS_ACADEMICOS) | set(VH.GRUPOS_ADMINISTRATIVOS) | {"otras"} == set(VH.GRUPOS_CAUSAL)
    assert not set(VH.GRUPOS_ACADEMICOS) & set(VH.GRUPOS_ADMINISTRATIVOS)
    assert [VH.grupo_causal(c) for c in ("0B", "2A", "2C", "0D", "5I", "84", "5Z", "46-C", None, "0E", "0G", "2O", "0Z")] == [
        "tercera", "segunda", "avance", "no_inscribe", "no_inscribe", "egresado", "egresado", "otras", "otras", "varias", "avance", "varias",
        "otras"]


# ------------------------------------------------------------------------------------ first academic elimination ever
def test_primera_academica_es_la_primera_de_toda_la_historia_no_solo_de_la_ventana():
    h = _h([("a", "P1", "201210", "0B"), ("a", "P1", "202310", "0B"),            # a: first academic in 2012, so NOT a 2023 elimination
            ("b", "P1", "202310", "0D"), ("b", "P1", "202410", "2B"),            # b: the 2023 closure is administrative; the first academic is 2024
            ("c", "P3", "202320", "0C"), ("c", "P1", "202420", "0B")])           # c: first academic in 2023 (P3), a later one in 2024
    p = VE.primera_academica(h).set_index("persona_key")
    assert sorted(p.index) == ["a", "b", "c"]
    assert p.loc["a", "anio"] == 2012 and p.loc["b", "anio"] == 2024 and p.loc["c", "anio"] == 2023
    assert p.loc["c", "cod_programa"] == "P3" and p.loc["c", "grupo"] == "segunda"


def test_primera_academica_ignora_administrativas_y_otras_y_desempata_de_forma_estable():
    h = _h([("a", "P1", "202310", "84"), ("a", "P1", "202320", "46-C"), ("b", "P1", "202310", "2C"), ("b", "P2", "202310", "0B")])
    p = VE.primera_academica(h)
    assert list(p["persona_key"]) == ["b"]                                         # a has no academic elimination at all
    assert p["cod_causal"].iloc[0] == "0B"                                         # same period: the smaller causal code, never an arbitrary one


def test_primera_academica_sin_persona_usa_el_episodio():
    h = _h([("a", "P1", "202310", "0B"), ("b", "P1", "202310", "0B")]).drop(columns="persona_key")
    assert len(VE.primera_academica(h)) == 2


# --------------------------------------------------------------------------------- administrative closures and «otras»
def test_cierres_administrativos_y_otras_una_por_persona_anio_sin_los_del_numerador():
    h = _h([("a", "P1", "202310", "0B"), ("a", "P2", "202320", "0D"),             # a: academic in 2023, so its 2023 closure is not a separate figure
            ("b", "P1", "202310", "0D"), ("b", "P1", "202320", "84"),             # b: two closures in 2023: one person, the last one
            ("c", "P3", "202410", "46-C"), ("c", "P3", "202420", "0D"),
            ("d", "P1", "202510", "5I")])
    primeras = VE.primera_academica(h)
    c = VE.cierres_por_anio(h, primeras)
    por = {(r.persona_key, r.anio, r.tipo): r.grupo for r in c.itertuples()}
    assert ("a", 2023, "administrativo") not in por
    assert por[("b", 2023, "administrativo")] == "egresado"                        # the last one of the year
    assert por[("c", 2024, "otras")] == "otras" and por[("c", 2024, "administrativo")] == "no_inscribe"
    assert por[("d", 2025, "administrativo")] == "no_inscribe"
    assert len(c) == len(c.drop_duplicates(["persona_key", "anio", "tipo"]))


def test_cierres_respetan_la_ventana_publicada():
    h = _h([("a", "P1", "201510", "0D"), ("b", "P1", "202610", "0D"), ("c", "P1", "202510", "0D"), ("z", "P1", "202620", "0D")])
    assert list(VE.cierres_por_anio(h, VE.primera_academica(h))["persona_key"]) == ["c", "b"]      # 2026-1 is in; 202620 (in progress) never


# ------------------------------------------------------------------------------------------------------ yearly block
def _mat(filas):
    return pd.DataFrame([{"anio": a, "sem": s, "persona_key": p, "cod_programa": c} for a, s, p, c in filas])


def _bloque(h, mat, oficial=None, filtro=VH.UCN, global_mat=None):
    primeras = VE.primera_academica(h)
    cierres = VE.cierres_por_anio(h, primeras)
    pr = primeras.loc[(primeras["anio"] >= 2016) & (primeras["anio"] <= 2025)]
    glob = global_mat if global_mat is not None else mat
    return VH.bloque_eliminados_anio(pr, mat, oficial, filtro, cierres, VH.personas_por_anio(glob))


def test_denominador_une_matriculados_de_cualquier_semestre_regular_con_los_eliminados_del_ano():
    h = _h([("a", "P1", "202310", "0B"), ("b", "P1", "202320", "2B"), ("c", "P1", "202310", "0B")])
    mat = _mat([(2023, "10", "m1", "P1"), (2023, "20", "m2", "P1"), (2023, "10", "m1", "P2"), (2023, "10", "a", "P1")])
    f = {r["anio"]: r for r in _bloque(h, mat)}[2023]
    # persons: m1, m2 (2nd semester only), a (enrolled and eliminated) + b, c (eliminated, not enrolled that year)
    assert f["eliminados"] == 3 and f["matriculados"] == 5
    assert f["pct"] == pytest.approx(3 / 5) and f["fuente_matriculados"] == "banner"


def test_el_numerador_es_siempre_subconjunto_del_denominador_y_la_tasa_no_pasa_de_100():
    h = _h([("p%d" % i, "P1", "202310", "0B") for i in range(6)])
    f = _bloque(h, _mat([(2023, "10", "m", "P1")]))[0]
    assert f["eliminados"] == 6 and f["matriculados"] == 7 and f["pct"] <= 1


def test_una_persona_con_eliminacion_academica_previa_no_vuelve_a_ser_numerador():
    h = _h([("a", "P1", "202110", "0B"), ("a", "P1", "202310", "0B"), ("b", "P1", "202310", "0B")])
    por = {r["anio"]: r for r in _bloque(h, _mat([(2021, "10", "m", "P1"), (2023, "10", "m", "P1")]))}
    assert por[2021]["eliminados"] == 1 and por[2023]["eliminados"] == 1             # only b in 2023


def test_causales_del_numerador_son_solo_academicas_y_suman_el_total():
    h = _h([("a", "P1", "202310", "0B"), ("b", "P1", "202310", "2A"), ("c", "P1", "202310", "2C"), ("d", "P1", "202310", "0D"),
            ("e", "P1", "202310", "84"), ("f", "P1", "202310", "46-C")])
    f = _bloque(h, _mat([(2023, "10", "m", "P1")]))[0]
    assert [c["grupo"] for c in f["causales"]] == list(VH.GRUPOS_ACADEMICOS)
    assert [c["n"] for c in f["causales"]] == [0, 1, 1, 1, 0] and sum(c["n"] for c in f["causales"]) == f["eliminados"] == 3


def test_administrativos_y_otras_van_aparte_y_nunca_suman_a_la_tasa():
    h = _h([("a", "P1", "202310", "0B"), ("a", "P1", "202320", "0D"), ("d", "P1", "202310", "0D"), ("e", "P1", "202320", "84"),
            ("g", "P1", "202310", "5I"), ("f", "P1", "202310", "46-C")])
    f = _bloque(h, _mat([(2023, "10", "m", "P1")]))[0]
    assert f["eliminados"] == 1                                                    # only a is academic
    assert f["administrativos"] == 3 and [(c["grupo"], c["n"]) for c in f["administrativos_causales"]] == [("no_inscribe", 2), ("egresado", 1)]
    assert sum(c["n"] for c in f["administrativos_causales"]) == f["administrativos"]
    assert f["otras"] == 1
    assert f["pct"] == pytest.approx(f["eliminados"] / f["matriculados"])         # the apart figures are not in the rate


def test_volvieron_son_los_del_numerador_con_matricula_el_ano_siguiente_en_cualquier_programa():
    h = _h([("a", "P1", "202310", "0B"), ("b", "P1", "202310", "0B"), ("c", "P1", "202310", "0B"), ("d", "P1", "202410", "0B")])
    mat = _mat([(2023, "10", "m", "P1"), (2024, "10", "a", "P3"), (2024, "20", "b", "P2"), (2025, "10", "c", "P1"), (2024, "10", "d", "P1")])
    por = {r["anio"]: r for r in _bloque(h, mat)}
    assert por[2023]["volvieron"] == 2                                             # a (other program) and b (2nd semester) came back in 2024; c did not
    assert por[2024]["volvieron"] == 0                                             # d is eliminated in 2024 and is not enrolled in 2025
    assert 2025 not in por or por[2025]["volvieron"] is None


def test_volvieron_es_nulo_cuando_el_ano_siguiente_no_esta_observado():
    h = _h([("a", "P1", "202510", "0B")])
    f = _bloque(h, _mat([(2025, "10", "m", "P1")]))[-1]
    assert f["anio"] == 2025 and f["volvieron"] is None
    assert VH.bloque_eliminados_anio(VE.primera_academica(h), _mat([(2025, "10", "m", "P1")]), None, VH.UCN, None, None)[-1]["volvieron"] is None


def test_filtro_cuenta_los_matriculados_de_sus_programas_mas_sus_eliminados_pero_volvieron_mira_todo_ucn():
    h = _h([("a", "P3", "202310", "0B"), ("b", "P1", "202310", "0B")])
    mat = _mat([(2023, "10", "m", "P3"), (2023, "10", "n", "P1"), (2024, "10", "a", "P1")])
    propias = VE.primera_academica(h).query("cod_programa == 'P3'")                  # the faculty's own numerator and its own enrollment frame
    f = VH.bloque_eliminados_anio(propias, mat.loc[mat["cod_programa"] == "P3"], None, "Facultad B", None, VH.personas_por_anio(mat))[0]
    assert (f["eliminados"], f["matriculados"]) == (1, 2)                           # m + the eliminated person a
    assert f["volvieron"] == 1                                                       # a came back, in a program of ANOTHER faculty: any program counts


def test_cuadre_ucn_nombra_lo_que_cambia_frente_a_sies():
    h = _h([("a", "P1", "202310", "0B"), ("b", "P1", "202310", "0B")])
    mat = _mat([(2023, "10", "m1", "P1"), (2023, "10", "m1", "P2"), (2023, "10", "m2", "P1"), (2023, "20", "m3", "P1")])
    oficial = {"indicadores": {"matricula_pregrado": {VH.UCN: {"2023": {"numerador": None, "denominador": 9, "pct": None, "nivel": "ucn"}}}}}
    f = _bloque(h, mat, oficial)[0]
    c = f["cuadre"]
    # persons: m1, m2, m3 + a, b = 5; 1st-semester person-program rows: 3 (m1 twice, m2) for 2 persons
    assert c["neural"]["denominador"] == 5 and c["oficial"]["denominador"] == 9
    conceptos = {d["concepto"]: d["n"] for d in c["diferencia"]}
    assert conceptos["doble_programa"] == 1 and conceptos["solo_segundo_semestre"] == -1 and conceptos["eliminados_sin_matricula"] == -2
    assert sum(d["n"] for d in c["diferencia"]) == 9 - 5 and c["diferencia"][-1]["concepto"] == "otra_diferencia"


def test_cuadre_solo_para_toda_la_ucn():
    h = _h([("a", "P1", "202310", "0B")])
    assert _bloque(h, _mat([(2023, "10", "m", "P1")]), filtro="Facultad A")[0]["cuadre"] is None


def test_denominador_sies_se_mantiene_como_opcion(monkeypatch):
    from evaluation import vista_oficial as VO

    monkeypatch.setattr(VO, "DENOMINADOR_ELIMINADOS", "sies")
    h = _h([("a", "P1", "202310", "0B")])
    oficial = {"indicadores": {"matricula_pregrado": {VH.UCN: {"2023": {"numerador": None, "denominador": 40, "pct": None, "nivel": "ucn"}}}}}
    f = _bloque(h, _mat([(2023, "10", "m", "P1")]), oficial)[0]
    assert f["matriculados"] == 40 and f["fuente_matriculados"] == "sies" and f["pct"] == pytest.approx(1 / 40)


def test_sin_columna_de_semestre_la_matricula_cuenta_como_primer_semestre():
    h = _h([("a", "P1", "202310", "0B")])
    mat = _mat([(2023, "10", "m", "P1")]).drop(columns="sem")
    assert _bloque(h, mat)[0]["matriculados"] == 2


def test_sin_matricula_no_hay_tasa_pero_si_los_eliminados():
    h = _h([("a", "P1", "202310", "0B")])
    f = VH.bloque_eliminados_anio(VE.primera_academica(h), None, None, VH.UCN, None, None)[0]
    assert f["eliminados"] == 1 and f["matriculados"] is None and f["pct"] is None and f["fuente_matriculados"] is None


# ----------------------------------------------------------------------------------- causes by program (second block)
def test_causales_por_programa_suman_el_total_academico_del_ano_y_traen_lo_aparte():
    h = _h([("a", "P1", "202310", "0B"), ("b", "P2", "202310", "2A"), ("c", "P3", "202310", "0B"), ("c", "P3", "202320", "0D"),
            ("d", "P1", "202310", "0D"), ("e", "P2", "202320", "46-C")])
    primeras = VE.primera_academica(h)
    cierres = VE.cierres_por_anio(h, primeras)
    b = VE.bloque_causales_programa(primeras, cierres, por="programa")
    anio = b["anios"][0]
    assert anio["anio"] == 2023 and anio["total"] == 3 == sum(f["total"] for f in anio["filas"])
    for f in anio["filas"]:
        assert [c["grupo"] for c in f["causales"]] == list(VH.GRUPOS_ACADEMICOS) and sum(c["n"] for c in f["causales"]) == f["total"]
        assert [c["grupo"] for c in f["aparte"]] == ["no_inscribe", "egresado", "otras"]
    p1 = next(f for f in anio["filas"] if f["cod_programa"] == "P1")
    assert [c["n"] for c in p1["aparte"]] == [1, 0, 0]                              # d: a closure, not an elimination
    assert next(f for f in anio["filas"] if f["cod_programa"] == "P2")["aparte"][2]["n"] == 1      # e: «otras»
    assert next(f for f in anio["filas"] if f["cod_programa"] == "P3")["aparte"][0]["n"] == 0      # c: academic in 2023, its closure is not apart
    assert b["nivel"] == "programa" and "filas" in b and "desde" in b and "hasta" in b


def test_causales_por_facultad_agrupan_programas():
    h = _h([("a", "P1", "202310", "0B"), ("b", "P2", "202310", "2A"), ("c", "P3", "202310", "0B")])
    primeras = VE.primera_academica(h)
    b = VE.bloque_causales_programa(primeras, VE.cierres_por_anio(h, primeras), por="facultad")
    assert {f["programa"]: f["total"] for f in b["anios"][0]["filas"]} == {"Facultad A": 2, "Facultad B": 1}


def test_bloque_causales_programa_sin_eliminaciones_academicas_es_none():
    h = _h([("a", "P1", "202310", "0D")])
    primeras = VE.primera_academica(h)
    assert VE.bloque_causales_programa(primeras, VE.cierres_por_anio(h, primeras)) is None


def test_causal_combinada_es_academica_en_varias_y_apto_no_es_eliminacion():
    h = _h([("a", "P1", "202310", "0E"), ("b", "P1", "202310", "2O"), ("c", "P1", "202310", "0G"), ("d", "P1", "202310", "00")])
    h = VH.sin_apto(h)
    assert sorted(h["persona_key"]) == ["a", "b", "c"]                              # "Apto" is dropped where the states are read
    f = _bloque(h, _mat([(2023, "10", "m", "P1")]))[0]
    assert f["eliminados"] == 3 and {c["grupo"]: c["n"] for c in f["causales"]} == {"cuarta": 0, "tercera": 0, "segunda": 0, "avance": 1, "varias": 2}


def test_ultimo_e_academico_es_eliminado_y_el_administrativo_es_dejo_ucn():
    t3 = pd.DataFrame({"tiempo": [4, 4, 4, 4, 4], "causa": [2, 2, 2, 2, 1], "cambio_programa": False,
                       "ultimo_e": [True, True, True, False, True], "ultimo_causal": ["0B", "0D", None, "0B", "84"]})
    t3 = VH.con_eliminado_academico(t3)
    assert list(t3["eliminado"]) == [True, False, False, False, False]
    assert list(VH.clasificar(t3)) == ["eliminado", "dejo_ucn", "dejo_ucn", "dejo_ucn", "egresado"]      # an egress stays egresado
