"""Coquimbo basic sciences (DCCB / SSED): family by the most frequent title of the course; Antofagasta departments unchanged."""
import pytest

pd = pytest.importorskip("pandas")

from pipelines.snapshots import features_ramos_basicos as RB    # noqa: E402


def _t(rows):
    return pd.DataFrame(rows, columns=["codigo_asignatura", "titulo", "n"])


def _d(rows):
    return pd.DataFrame(rows, columns=["codigo_asignatura", "cod_depto"])


def test_normalizar_titulo_quita_acentos_mayusculas_y_espacios():
    assert RB.normalizar_titulo("  FÍsica   I  ") == "FISICA I"
    assert RB.normalizar_titulo("ALGEBRA                       ") == "ALGEBRA"
    assert RB.normalizar_titulo(None) == ""


def test_dccb_se_reparte_por_titulo():
    deptos = _d([("DCCB-1", "DCCB"), ("DCCB-2", "DCCB"), ("DCCB-3", "DCCB"), ("DCCB-4", "DCCB"), ("DCCB-5", "DCCB"), ("DCCB-6", "DCCB")])
    titulos = _t([("DCCB-1", "CÁLCULO I", 10), ("DCCB-2", "ÁLGEBRA LINEAL", 5), ("DCCB-3", "ECUACIONES DIFERENCIALES", 5),
                  ("DCCB-4", "INTRODUCCIÓN A LA FÍSICA", 5), ("DCCB-5", "QUÍMICA GENERAL", 5), ("DCCB-6", "ESTADÍSTICA", 5)])
    f = RB.familia_por_curso(deptos, titulos)
    assert f.to_dict() == {"DCCB-1": "mat", "DCCB-2": "mat", "DCCB-3": "mat", "DCCB-4": "fis", "DCCB-5": "qui"}


def test_ssed_solo_matematica_por_titulo_y_el_ingles_no_tiene_familia():
    deptos = _d([("SSED-1", "SSED"), ("SSED-2", "SSED"), ("SSED-3", "SSED"), ("SSED-4", "SSED")])
    titulos = _t([("SSED-1", "INGLÉS 1   ", 9), ("SSED-2", "CALCULO I   ", 4), ("SSED-3", "ALGEBRA", 4), ("SSED-4", "COMUNICACIÓN EFECTIVA I", 3)])
    assert RB.familia_por_curso(deptos, titulos).to_dict() == {"SSED-2": "mat", "SSED-3": "mat"}


def test_el_titulo_mas_frecuente_decide_tras_normalizar():
    deptos = _d([("DCCB-1", "DCCB")])
    titulos = _t([("DCCB-1", "FÍSICA I", 3), ("DCCB-1", "FISICA I  ", 3), ("DCCB-1", "ESTADISTICA", 5)])
    assert RB.familia_por_curso(deptos, titulos).to_dict() == {"DCCB-1": "fis"}      # 6 normalised FISICA I vs 5


def test_antofagasta_no_cambia_y_otros_departamentos_siguen_fuera():
    deptos = _d([("A-1", "DAMA"), ("A-2", "DAFI"), ("A-3", "DAQU"), ("A-4", "DAIQ"), ("A-5", "HAEF"), ("A-6", "DAIC")])
    titulos = _t([("A-1", "INGLES", 1), ("A-4", "FISICA APLICADA", 9), ("A-6", "MECANICA DE SUELOS", 9)])
    assert RB.familia_por_curso(deptos, titulos).to_dict() == {"A-1": "mat", "A-2": "fis", "A-3": "qui"}
    assert RB.familia_por_curso(deptos).to_dict() == {"A-1": "mat", "A-2": "fis", "A-3": "qui"}


def test_dccb_sin_titulos_no_tiene_familia():
    assert RB.familia_por_curso(_d([("DCCB-1", "DCCB")])).empty
