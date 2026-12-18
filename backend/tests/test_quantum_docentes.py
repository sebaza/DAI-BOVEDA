"""Students per permanent professor (D158): alignment of the staff block, the pure maths, the campus block and the JSON package (synthetic figures)."""
from __future__ import annotations

import dataclasses
import json

import numpy as np
import pytest

from app.services.simulador.quantum import costos as modulo_costos
from app.services.simulador.quantum import nucleo, serializacion
from app.services.simulador.quantum.nucleo import Insumos
from tests.test_quantum_api import hacer_paquete
from tests.test_quantum_costos import DOCS, META, entrada
from tests.test_quantum_nucleo import esc, insumos, palanca

# A, B: Ingenieria in Coquimbo; C: Ciencias in Antofagasta. Cost documents of the fixture: A, B own, C without data.
DOCENTES = {"anio": 2026, "anio_pesos": 2025, "personas": 40, "jce": 36.0, "personas_hora": 12, "jce_hora": 4.5, "por_sede": {"Coquimbo": 12.0, "Antofagasta": 24.0}}
JCE = {"A": 6.0, "B": 4.0, "C": 20.0}   # residual: Coquimbo 2.0, Antofagasta 4.0


@pytest.fixture(autouse=True)
def _caches():
    nucleo.limpiar_caches()
    yield
    nucleo.limpiar_caches()


def costos_con_docentes(docentes=DOCENTES, jce=JCE):
    docs = [{**d, "jce": jce[d["cod_programa"]]} for d in DOCS if d["cod_programa"] in ("A", "B")] + [entrada("C", "Ciencias", fuente="sin_datos") | {"jce": jce["C"]}]
    return modulo_costos.alinear(docs, {**META, "docentes": docentes}, hacer_paquete().motor)


def con_docentes(**kw) -> Insumos:
    return dataclasses.replace(insumos(), costos=costos_con_docentes(**kw))


def fila(r, nivel, sede="", facultad=""):
    return next(f for f in r.campus.docentes.filas if (f.nivel, f.sede, f.facultad) == (nivel, sede, facultad))


# ------------------------------------------------------------------------------------------------------ alignment
def test_alinear_lee_los_jce_y_el_bloque_de_docentes():
    c = costos_con_docentes()
    assert c.jce.tolist() == [6.0, 4.0, 20.0] and c.docentes["jce"] == 36.0 and c.docentes["por_sede"] == {"Coquimbo": 12.0, "Antofagasta": 24.0}


def test_un_programa_que_el_documento_no_lista_tiene_cero_jce_y_nunca_se_le_presta():
    docs = [{**d, "jce": 6.0} for d in DOCS if d["cod_programa"] == "A"] + [d for d in DOCS if d["cod_programa"] == "B"]
    c = modulo_costos.alinear(docs, {**META, "docentes": DOCENTES}, hacer_paquete().motor)
    assert c.jce.tolist() == [6.0, 0.0, 0.0]


@pytest.mark.parametrize("roto", [
    None, "no", {**DOCENTES, "por_sede": [1]}, {**DOCENTES, "jce": 0}, {**DOCENTES, "jce": float("nan")}, {**DOCENTES, "jce": -1.0},
    {**DOCENTES, "por_sede": {"Coquimbo": float("inf")}}, {**DOCENTES, "personas": "x"}, {k: v for k, v in DOCENTES.items() if k != "jce_hora"}])
def test_un_bloque_mal_formado_deja_ambos_campos_en_none(roto):
    meta = {**META, "docentes": roto} if roto is not None else META
    docs = [{**d, "jce": 1.0} for d in DOCS if d["cod_programa"] in ("A", "B")]
    c = modulo_costos.alinear(docs, meta, hacer_paquete().motor)
    assert c is not None and c.jce is None and c.docentes is None


@pytest.mark.parametrize("valor", [-1.0, float("nan"), "x"])
def test_un_jce_de_programa_invalido_o_ningun_jce_deja_ambos_campos_en_none(valor):
    docs = [{**d, "jce": valor if d["cod_programa"] == "A" else 1.0} for d in DOCS if d["cod_programa"] in ("A", "B")]
    assert modulo_costos.alinear(docs, {**META, "docentes": DOCENTES}, hacer_paquete().motor).jce is None
    sin = [d for d in DOCS if d["cod_programa"] in ("A", "B")]
    assert modulo_costos.alinear(sin, {**META, "docentes": DOCENTES}, hacer_paquete().motor).docentes is None


# ------------------------------------------------------------------------------------------------------ campus block
def test_sin_docentes_el_campus_no_trae_el_bloque_y_lo_demas_no_cambia():
    sin = dataclasses.replace(insumos(), costos=modulo_costos.alinear(DOCS, META, hacer_paquete().motor))
    r0 = nucleo.ejecutar(sin, esc())
    assert r0.campus.docentes is None
    con = nucleo.ejecutar(con_docentes(), esc())
    assert con.campus.docentes is not None
    assert con.campus.model_dump(exclude={"docentes"}) == r0.campus.model_dump(exclude={"docentes"})
    assert nucleo.ejecutar(insumos(), esc()).campus.docentes is None   # without costs at all


def test_filas_ucn_sedes_y_facultades_con_matricula_de_las_unidades():
    r = nucleo.ejecutar(con_docentes(), esc())
    d, n = r.campus.docentes, len(r.anios)
    assert (d.anio, d.anio_pesos, d.personas, d.jce, d.personas_hora, d.jce_hora) == (2026, 2025, 40, 36.0, 12, 4.5)
    assert [(f.nivel, f.sede, f.facultad) for f in d.filas] == [("ucn", "", ""), ("sede", "Antofagasta", ""), ("sede", "Coquimbo", ""),
                                                                 ("facultad", "Antofagasta", "Ciencias"), ("facultad", "Coquimbo", "Ingenieria")]
    unidades = {(u.sede, u.facultad): u for u in r.campus.unidades}
    ing = fila(r, "facultad", "Coquimbo", "Ingenieria")
    assert ing.jce_base == [10.0] * n and ing.jce_escenario == [10.0] * n
    assert ing.matricula_base == pytest.approx(unidades[("Coquimbo", "Ingenieria")].matricula_base)
    assert fila(r, "facultad", "Antofagasta", "Ciencias").jce_base == [20.0] * n
    assert fila(r, "sede", "Coquimbo").jce_base == [12.0] * n and fila(r, "sede", "Antofagasta").jce_base == [24.0] * n   # physical staff incl. residual
    assert fila(r, "ucn").jce_base == [36.0] * n
    assert d.sin_asignar == {"Antofagasta": pytest.approx(4.0), "Coquimbo": pytest.approx(2.0)}
    assert fila(r, "ucn").matricula_base == pytest.approx([sum(u.matricula_base[i] for u in unidades.values()) for i in range(n)])


def test_la_palanca_de_planta_mueve_el_jce_del_escenario_y_nunca_el_de_la_base():
    r = nucleo.ejecutar(con_docentes(), esc([palanca("planta_academica", 10.0, "porcentaje")]))
    n = len(r.anios)
    for f in r.campus.docentes.filas:
        assert f.jce_base == pytest.approx([f.jce_base[0]] * n)
    ing = fila(r, "facultad", "Coquimbo", "Ingenieria")
    assert ing.jce_escenario[0] == pytest.approx(10.0) and ing.jce_escenario[-1] == pytest.approx(11.0)    # the cut year never moves
    assert fila(r, "ucn").jce_escenario[-1] == pytest.approx(36.0 * 1.1)                                    # all programs share the pct: residuals move too
    assert fila(r, "sede", "Coquimbo").jce_escenario[-1] == pytest.approx(12.0 * 1.1)


def test_una_palanca_de_una_sede_mueve_solo_esa_sede_y_su_residuo():
    r = nucleo.ejecutar(con_docentes(), esc([palanca("planta_academica", 10.0, "porcentaje", {"tipo": "sede", "valores": ["Coquimbo"]})]))
    assert fila(r, "sede", "Coquimbo").jce_escenario[-1] == pytest.approx(12.0 * 1.1)
    assert fila(r, "sede", "Antofagasta").jce_escenario[-1] == pytest.approx(24.0)
    assert fila(r, "ucn").jce_escenario[-1] == pytest.approx(13.2 + 24.0)


def test_el_residuo_de_la_sede_no_se_mueve_en_los_anios_en_que_sus_carreras_difieren():
    c = costos_con_docentes()
    mat = np.ones((2, 3))
    pct = np.array([[0.0, 0.0, 0.0], [10.0, 0.0, 0.0]])    # year 1: A moves, B (same sede) does not
    f = {x["nivel"] + x["sede"] + x["facultad"]: x for x in modulo_costos.docentes_campus(c, ["Coquimbo", "Coquimbo", "Antofagasta"], ["I", "I", "C"], mat, mat, pct)["filas"]}
    assert f["sedeCoquimbo"]["jce_escenario"] == pytest.approx([12.0, 6.6 + 4.0 + 2.0])
    assert f["sedeAntofagasta"]["jce_escenario"] == pytest.approx([24.0, 24.0])


def test_se_omiten_facultades_sin_jce_o_sin_estudiantes():
    c = costos_con_docentes(jce={"A": 6.0, "B": 4.0, "C": 0.0}, docentes={**DOCENTES, "jce": 16.0, "por_sede": {"Coquimbo": 10.0, "Antofagasta": 6.0}})
    r = nucleo.ejecutar(dataclasses.replace(insumos(), costos=c), esc())
    assert [(f.nivel, f.facultad) for f in r.campus.docentes.filas if f.nivel == "facultad"] == [("facultad", "Ingenieria")]
    mb = np.zeros((3, 3))
    assert modulo_costos.docentes_campus(c, ["Coquimbo"] * 3, ["I"] * 3, mb, mb)["filas"][-1]["nivel"] == "sede"   # no students: no faculty row


def test_funcion_pura_sin_docentes_devuelve_none():
    c = modulo_costos.alinear(DOCS, META, hacer_paquete().motor)
    assert modulo_costos.docentes_campus(c, ["a"] * 3, ["f"] * 3, np.ones((2, 3)), np.ones((2, 3))) is None


# ------------------------------------------------------------------------------------------------------ package
def test_el_paquete_con_docentes_da_la_vuelta_exacta_y_el_normal_no_los_lleva():
    ins = con_docentes()
    assert "jce" not in json.dumps(serializacion.insumos_a_json(ins))
    doc = json.loads(json.dumps(serializacion.insumos_a_json(ins, con_costos=True), allow_nan=False))
    vuelta = serializacion.insumos_de_json(doc)
    assert np.array_equal(vuelta.costos.jce, ins.costos.jce) and vuelta.costos.docentes == ins.costos.docentes
    a, b = nucleo.ejecutar(ins, esc([palanca("planta_academica", 5.0, "porcentaje")])), nucleo.ejecutar(vuelta, esc([palanca("planta_academica", 5.0, "porcentaje")]))
    assert a.campus.docentes == b.campus.docentes


def test_un_paquete_escrito_antes_de_los_docentes_se_lee_y_da_los_mismos_resultados():
    ins = dataclasses.replace(insumos(), costos=modulo_costos.alinear(DOCS, META, hacer_paquete().motor))
    doc = json.loads(json.dumps(serializacion.insumos_a_json(ins, con_costos=True), allow_nan=False))
    campos = doc["costos"]["campos"]
    campos.pop("jce", None)
    campos.pop("docentes", None)
    vuelta = serializacion.insumos_de_json(doc)
    assert vuelta.costos.jce is None and vuelta.costos.docentes is None
    assert nucleo.ejecutar(vuelta, esc()).campus.model_dump() == nucleo.ejecutar(ins, esc()).campus.model_dump()
