"""The campus (sede) next to a program name: several programs share a name in different campuses (8613 / 8616, 8373 / 8376)."""
import pandas as pd

from evaluation import facultades as FA
from evaluation import vista_historica as VH
from pipelines.marts import resumen_tareas as RT


def test_nombre_con_sede_agrega_la_sede_conocida_y_deja_igual_lo_demas():
    assert FA.nombre_con_sede("DERECHO", "1") == "DERECHO · Antofagasta"
    assert FA.nombre_con_sede("DERECHO", 2) == "DERECHO · Coquimbo"
    assert FA.nombre_con_sede("DERECHO", None) == "DERECHO"
    assert FA.nombre_con_sede("DERECHO", "9") == "DERECHO"
    assert FA.nombre_con_sede("DERECHO", float("nan")) == "DERECHO"
    assert FA.nombre_con_sede("DERECHO · Coquimbo", "2") == "DERECHO · Coquimbo"                   # idempotent


def _dic(con_sede=True):
    d = pd.DataFrame({"nombre_programa": ["DERECHO", "DERECHO"], "facultad_nombre": ["Fac J", "Fac J"]}, index=pd.Index(["8373", "8376"], name="cod_programa"))
    return d.assign(sede=["1", "2"]) if con_sede else d


def test_lista_programas_distingue_dos_programas_con_el_mismo_nombre_por_su_sede():
    out = VH.lista_programas(_dic(), ["8373", "8376"], ["Fac J"])
    assert [p["nombre"] for p in out] == ["DERECHO · Antofagasta", "DERECHO · Coquimbo"]
    assert [p["codigo"] for p in out] == ["8373", "8376"]


def test_lista_programas_sin_columna_de_sede_conserva_el_nombre():
    assert [p["nombre"] for p in VH.lista_programas(_dic(False), ["8373"], ["Fac J"])] == ["DERECHO"]


def test_nombre_de_grupo_del_resumen_usa_la_sede_cuando_el_diccionario_la_trae():
    assert RT._nombre_programa("8376", {"nombre": "DERECHO"}, {"8376": ("DERECHO", "Fac J", "2")}) == ("DERECHO · Coquimbo", "Fac J")
    assert RT._nombre_programa("8376", {"nombre": "DERECHO"}, {"8376": ("DERECHO", "Fac J")}) == ("DERECHO", "Fac J")      # two-part dictionary: unchanged
