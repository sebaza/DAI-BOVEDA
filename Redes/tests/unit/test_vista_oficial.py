"""Official SIES figures for the view "Lo que pasó": grouping by filter, UCN from the UCN row, mapping gaps and the reconciliation line."""
import json
import sys
from pathlib import Path

import pandas as pd
import pytest

from evaluation import vista_oficial as VO

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts"))

from _neural_publicacion import revisar_identidad  # noqa: E402

R = "retencion_1er_anio"


def _programas():
    """P1, P2 in Facultad A (own SIES groups), P3 in B (own group), P4 and P5 share a group inside A, P6 (A) and P7 (B) share a group
    across faculties, P8 has no SIES code."""
    return pd.DataFrame({
        "nombre_programa": [f"Programa {i}" for i in range(1, 9)],
        "facultad_nombre": ["Facultad A", "Facultad A", "Facultad B", "Facultad A", "Facultad A", "Facultad A", "Facultad B", "Facultad B"],
        "grupo_sies": ["1|Antofagasta", "2|Antofagasta", "3|Coquimbo", "4|Antofagasta", "4|Antofagasta", "5|Antofagasta",
                       "5|Antofagasta", None]},
        index=pd.Index([f"P{i}" for i in range(1, 9)], name="cod_programa"))


def _fila(ind, periodo, nivel, clave, num, den):
    return {"indicador": ind, "periodo": periodo, "nivel": nivel, "clave": clave, "numerador": num, "denominador": den}


def _filas(ucn=(2096, 2483), indicador=R):
    grupos = {"1|Antofagasta": (100, 120), "2|Antofagasta": (80, 100), "3|Coquimbo": (50, 60), "4|Antofagasta": (30, 40),
              "5|Antofagasta": (20, 25), "9|Coquimbo": (7, 9)}                          # group 9 has no program in Neural
    f = [_fila(indicador, 2025, "programa", k, a, b) for k, (a, b) in grupos.items()]
    f.append(_fila(indicador, 2025, "ucn", VO.UCN, *ucn))
    return f


def test_programas_se_suman_a_su_facultad_con_el_diccionario_de_neural():
    r = VO.agregar_por_filtro(_filas(), _programas())[R]
    assert r["Facultad A"]["2025"]["numerador"] == 100 + 80 + 30 and r["Facultad A"]["2025"]["denominador"] == 120 + 100 + 40
    assert r["Facultad A"]["2025"]["nivel"] == "facultad"
    assert r["Facultad B"]["2025"]["denominador"] == 60                                  # only its own group: the group shared with A is not B's
    assert r["P1"]["2025"] == {"numerador": 100, "denominador": 120, "pct": pytest.approx(100 / 120), "nivel": "programa"}
    assert r["P2"]["2025"]["denominador"] == 100 and r["P3"]["2025"]["denominador"] == 60


def test_programas_con_grupo_compartido_no_tienen_cifra_propia():
    r = VO.agregar_por_filtro(_filas(), _programas())[R]
    for compartido in ("P4", "P5", "P6", "P7", "P8"):
        assert compartido not in r, compartido
    assert r["Facultad A"]["2025"]["denominador"] == 40 + 120 + 100                       # shared inside a faculty counts for the faculty
    assert 25 not in (r["Facultad A"]["2025"]["denominador"], r["Facultad B"]["2025"]["denominador"])   # shared across faculties: UCN only


def test_ucn_viene_de_la_fila_ucn_y_no_de_la_suma():
    r = VO.agregar_por_filtro(_filas(ucn=(2096, 2483)), _programas())[R]
    u = r[VO.UCN]["2025"]
    assert (u["numerador"], u["denominador"], u["nivel"]) == (2096, 2483, "ucn")
    assert u["pct"] == pytest.approx(0.8441, abs=1e-4)
    assert u["denominador"] != sum(f["denominador"] for f in _filas() if f["nivel"] == "programa")


def test_codigo_sin_mapeo_queda_en_sin_mapeo_y_en_ningun_filtro():
    sin = {}
    r = VO.agregar_por_filtro(_filas(), _programas(), sin_mapeo=sin)[R]
    assert all(v["2025"]["denominador"] != 9 for v in r.values())
    assert sin[R]["grupos_sies_sin_programa"] == 1 and sin[R]["programas_sin_mapeo"] == 1       # group 9 and program P8
    assert sin[R]["grupos_compartidos"] == 2 and sin[R]["grupos_entre_facultades"] == 1


def test_indicador_solo_ucn_no_tiene_facultades_ni_programas(monkeypatch):
    monkeypatch.setitem(VO.NIVEL, R, "ucn")
    r = VO.agregar_por_filtro(_filas(), _programas())[R]
    assert set(r) == {VO.UCN}


def test_nivel_facultad_no_tiene_programas(monkeypatch):
    monkeypatch.setitem(VO.NIVEL, R, "facultad")
    r = VO.agregar_por_filtro(_filas(), _programas())[R]
    assert set(r) == {VO.UCN, "Facultad A", "Facultad B"}


def test_cuadre_diferencia_suma_la_brecha_de_denominadores():
    c = VO.cuadre(R, "cohortes 2019 a 2025", {"numerador": 2096, "denominador": 2483},
                  {"numerador": 2256, "denominador": 2400}, [{"concepto": "salieron_primer_semestre", "n": 60}], "ucn")
    assert sum(f["n"] for f in c["diferencia"]) == 83
    assert c["diferencia"][-1] == {"concepto": "otra_diferencia", "etiqueta": "Otras diferencias de registro", "n": 23}
    assert c["diferencia"][0]["etiqueta"] and c["fuente"] == "SIES (dai_indicadores.mv_retencion_carrera)"
    assert c["oficial"]["pct"] == pytest.approx(2096 / 2483) and c["neural"]["pct"] == pytest.approx(2256 / 2400)
    assert (c["indicador"], c["periodo"], c["nivel_oficial"]) == (R, "cohortes 2019 a 2025", "ucn")


def test_cuadre_sin_oficial():
    c = VO.cuadre(R, "cohortes 2019 a 2025", None, {"numerador": 5, "denominador": 10}, [], None)
    assert c["oficial"] is None and c["diferencia"] == [] and c["nivel_oficial"] is None
    assert c["neural"] == {"numerador": 5, "denominador": 10, "pct": 0.5}


def test_cuadre_de_matricula_cuenta_el_denominador_oficial():
    c = VO.cuadre("matricula_pregrado", "2025", {"numerador": None, "denominador": 11645}, {"numerador": 629, "denominador": 11600},
                  [{"concepto": "doble_programa", "n": 40}], "ucn")
    assert c["oficial"]["pct"] is None and sum(f["n"] for f in c["diferencia"]) == 45
    assert c["fuente"] == "SIES (dai_indicadores.mv_matricula_carrera)"


def test_cargar_oficial_lee_el_json_o_devuelve_none(tmp_path):
    assert VO.cargar_oficial(tmp_path) is None
    (tmp_path / "oficial_sies.json").write_text(json.dumps({"indicadores": {}}), encoding="utf-8")
    assert VO.cargar_oficial(tmp_path) == {"indicadores": {}}


def test_mapeo_parsea_el_codigo_sies_y_la_region():
    m = VO.mapeo_grupos([("8616", "I91S1C101J1V1"), ("8617", "I91S2C202J2V3"), ("8618", "I91S3C303J1V1"), ("8619", "malo"),
                         ("8620", None), ("8621", "I91S9C1J1V1")])
    assert m == {"8616": "101|Antofagasta", "8617": "202|Coquimbo", "8618": "303|Antofagasta"}


def test_mapeo_descarta_un_programa_con_dos_grupos_distintos():
    m = VO.mapeo_grupos([("8616", "I91S1C101J1V1"), ("8616", "I91S1C101J2V1"), ("8700", "I91S1C1J1V1"), ("8700", "I91S2C1J1V1")])
    assert m == {"8616": "101|Antofagasta"}                                              # one group twice is one group; two groups is unmapped


def test_documento_sin_claves_personales():
    doc = VO.construir_documento(_filas(), _programas())
    assert revisar_identidad(doc) == []
    texto = json.dumps(doc, ensure_ascii=False).lower()
    for prohibido in ("persona_key", "episodio", "rut"):
        assert prohibido not in texto
    assert doc["plazo_titulacion_sem"] == 2 and doc["niveles"][R] == "programa" and R in doc["indicadores"]
    assert doc["sin_mapeo"][R]["grupos_sies_sin_programa"] == 1


def test_constantes_siguen_el_archivo_de_hallazgos():
    assert VO.NIVEL == {"retencion_1er_anio": "programa", "matricula_pregrado": "programa", "titulacion_oportuna": "programa",
                        "matricula_1er_anio": "programa"}
    assert VO.PLAZO_TITULACION_SEM == 2 and VO.DENOMINADOR_ELIMINADOS == "banner"
    assert VO.INDICADORES == ("matricula_1er_anio", "matricula_pregrado", "retencion_1er_anio", "titulacion_oportuna")


RAIZ = Path(__file__).resolve().parents[2]


@pytest.mark.skipif(not (RAIZ / "artefactos" / "oficial_sies.json").exists(), reason="oficial_sies.json not generated (needs the warehouse)")
def test_archivo_real_reproduce_la_retencion_publicada_de_2025():
    doc = VO.cargar_oficial(RAIZ / "artefactos")
    u = doc["indicadores"][R][VO.UCN]
    assert (u["2025"]["numerador"], u["2025"]["denominador"]) == (2096, 2483)
    assert u["2025"]["pct"] == pytest.approx(0.8441, abs=1e-4)
    assert u["2024"]["pct"] == pytest.approx(0.8592, abs=1e-4) and u["2023"]["pct"] == pytest.approx(0.8567, abs=1e-4)
    assert u["2022"]["pct"] == pytest.approx(0.8458, abs=1e-4)
    assert revisar_identidad(doc) == []


def test_cuadre_conserva_el_nivel_de_la_fuente_aunque_no_haya_cifra_para_el_filtro():
    c = VO.cuadre(R, "cohortes 2019 a 2019", None, {"numerador": 5, "denominador": 10}, [], "ucn")
    assert c["oficial"] is None and c["nivel_oficial"] == "ucn"                          # the page then says "solo para toda la UCN"


def test_documento_lista_los_programas_atribuidos_a_cada_facultad():
    doc = VO.construir_documento(_filas(), _programas())
    # own groups (P1, P2, P3) and the group shared inside Facultad A (P4, P5) are attributed; the one shared across faculties (P6, P7) and P8 are not
    assert doc["atribucion"] == {"Facultad A": ["P1", "P2", "P4", "P5"], "Facultad B": ["P3"]}


def test_documento_lista_las_carreras_mapeadas_que_el_indicador_no_incluye():
    filas = [f for f in _filas() if f["clave"] != "2|Antofagasta"]                 # SIES has no row at all for the group of P2 (e.g. an excluded cycle)
    doc = VO.construir_documento(filas, _programas())
    assert doc["excluidos"][R] == ["P2"]                                              # P8 has no SIES code at all: that is "sin mapeo", not this
    assert "programa_fuera_del_indicador" in VO.ETIQUETAS
