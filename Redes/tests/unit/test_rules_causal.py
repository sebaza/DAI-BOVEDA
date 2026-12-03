"""One meaning of «eliminación»: the causal code of an ``E`` state is academic, administrative, «otras» or not an elimination."""

import pytest

from pipelines.snapshots import rules_causal as RC

# Code -> text of ``neural_stg.ban_estados_academicos.causal`` as read from staging (2008-2026).
TEXTOS = {
    "00": "Apto",
    "0A": "Afecto Art. 50 A", "0B": "Afecto Art. 50 B", "0C": "Afecto Art. 50 C", "0D": "Afecto Art. 50 D",
    "0E": "Afecto Art. 50 A y B", "0F": "Afecto Art. 50 A y C", "0G": "Afecto Art. 50 A y D", "0H": "Afecto Art. 50 B y C",
    "0K": "Afecto Art. 50 A, B y C", "0Z": "Afecto Art. 50 Otros/Migración",
    "29": "Art. 29 Fac.Medicina",
    "2A": "Afecto Art. 52 A", "2B": "Afecto Art. 52 B", "2C": "Afecto Art. 52 C", "2D": "Afecto Art. 52 D",
    "2F": "Afecto Art. 52 A y B", "2G": "Afecto Art. 52 A y C", "2J": "Afecto Art. 52 B y C", "2O": "Afecto Art. 52 A, B y C",
    "2Z": "Afecto Art. 52 Otros/Migración",
    "3C": "Afecto Art.52 C + Art 29M.", "3D": "Afecto Art.52 D + Art 29M.",
    "5A": "Afecto Art.46 A", "5B": "Afecto Art.46 B", "5C": "Afecto Art.46 A y B", "5D": "Afecto Art.46 C",
    "5E": "Afecto Art.46 A y C", "5F": "Afecto Art.46 B y C", "5I": "Afecto Art.46 D",
    "5Z": "Afecto Art.51 Egres.Elim.", "84": "Afecto Art.77 (84) Egres.Elim.",
}


def test_la_tabla_estatica_es_la_lectura_del_texto_de_staging():
    assert RC.construir_tabla(TEXTOS) == RC.TABLA_CAUSAL


@pytest.mark.parametrize("texto,esperado", [("Afecto Art. 50 A y B", (50, ("A", "B"))), ("Afecto Art. 52 A, B y C", (52, ("A", "B", "C"))),
                                            ("Afecto Art.46 D", (46, ("D",))), ("Afecto Art.52 C + Art 29M.", (52, ("C",))),
                                            ("Afecto Art. 50 Otros/Migración", None), ("Afecto Art.51 Egres.Elim.", None), ("Apto", None), (None, None)])
def test_parsea_articulo_y_letras(texto, esperado):
    assert RC.parsear_causal(texto) == esperado


def test_letras_por_articulo():
    assert [RC.grupo_causal(c) for c in ("0A", "0B", "0C", "0D")] == ["avance", "tercera", "segunda", "no_inscribe"]
    assert [RC.grupo_causal(c) for c in ("2A", "2B", "2C", "2D")] == ["segunda", "tercera", "avance", "no_inscribe"]
    assert [RC.grupo_causal(c) for c in ("5A", "5B", "5D", "5I")] == ["segunda", "tercera", "cuarta", "no_inscribe"]


def test_combinadas_van_a_varias_salvo_que_todas_las_letras_academicas_sean_un_solo_grupo():
    assert [RC.grupo_causal(c) for c in ("0E", "0F", "0H", "0K", "2F", "2G", "2J", "2O", "5C", "5E", "5F")] == ["varias"] * 11
    assert RC.grupo_causal("0G") == "avance"                                       # A y D: the only academic letter is A
    assert RC.es_academica("0G") and not RC.es_administrativa("0G")


def test_tipos():
    assert {c: RC.tipo_causal(c) for c in ("0B", "2A", "0K", "29", "3C", "3D")} == {c: "academica" for c in ("0B", "2A", "0K", "29", "3C", "3D")}
    assert {c: RC.tipo_causal(c) for c in ("0D", "2D", "5I", "84", "5Z")} == {c: "administrativa" for c in ("0D", "2D", "5I", "84", "5Z")}
    assert all(RC.tipo_causal(c) == "otras" for c in ("0Z", "2Z", None, "", "ZZ", "46-C", float("nan")))
    assert RC.tipo_causal("00") == "no_eliminacion" and RC.grupo_causal("00") == RC.APTO


def test_codigo_con_espacios_y_minusculas():
    assert RC.grupo_causal(" 0b ") == "tercera"


def test_los_grupos_academicos_y_administrativos_no_se_cruzan():
    assert set(RC.GRUPOS_ACADEMICOS) | set(RC.GRUPOS_ADMINISTRATIVOS) | {"otras"} == set(RC.GRUPOS_CAUSAL)
    assert not set(RC.GRUPOS_ACADEMICOS) & set(RC.GRUPOS_ADMINISTRATIVOS)
    assert RC.GRUPOS_CAUSAL["varias"] == "Varias causas académicas"


def test_art46_c_is_fourth_opportunity():
    assert RC.grupo_causal("5D") == "cuarta"
    assert RC.GRUPOS_CAUSAL["cuarta"] == "4.ª oportunidad"
    assert RC.es_academica("5D")
    assert RC.grupo_causal("5E") == "varias" and RC.grupo_causal("5F") == "varias"
    assert RC.grupo_causal("5I") == "no_inscribe" and not RC.es_academica("5I")
    assert not hasattr(RC, "ART46_C_SIN_CONFIRMAR") and not hasattr(RC, "CODIGOS_ART46_C")


def test_cuarta_is_first_in_group_order_and_academic():
    assert list(RC.GRUPOS_CAUSAL)[0] == "cuarta" and RC.GRUPOS_ACADEMICOS[0] == "cuarta"


def test_construir_tabla_reads_art46_c_as_fourth():
    assert RC.construir_tabla({"5D": "Afecto Art. 46 C"})["5D"] == "cuarta"
