"""Grouping of the counts of 1 to 9 people before the DAI Simulador package is published (scripts/_agrupar_simulador.py)."""
import dataclasses
import json
import sys
from pathlib import Path

import numpy as np
import pytest

from app.services.simulador.quantum import nucleo, serializacion
from app.services.simulador.quantum.motor import Matriculados
from tests.test_quantum_nucleo import esc, insumos

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))

import _agrupar_simulador as A  # noqa: E402
import publicar_warehouse_simulador as P  # noqa: E402


def _con_matriculados(ins, corte=None):
    """The test inputs with the enrollment block every current data version has, and yearly series in people."""
    p, m = ins.paquete, ins.paquete.motor
    n = len(m.programas)
    corte = np.maximum(np.rint(m.stock.sum(1)), 40.0) if corte is None else np.asarray(corte, dtype=float)
    q = Matriculados(corte=corte, en_carrera=np.full((n, 3), 0.9), otra_par=np.zeros((0, 2), dtype=np.int64), otra_parte=np.zeros((0, 3)),
                     permanencia=np.tile([0.4, 0.2, 0.1, 0.05], (n, 1)), previos=np.array([[i, 2020, r, 3.0] for i in range(n) for r in range(4)]),
                     fuera=np.arange(n, dtype=float), permanencia_fuera=0.6)
    serie = {c: [{"anio": a, "matricula_activa": int(corte[i]), "ingresos": 12, "egresos": 6, "cambio_programa": 2} for a in (2024, 2025, 2026)]
             for i, c in enumerate(m.programas)}
    paquete = dataclasses.replace(p, motor=dataclasses.replace(m, stock=np.rint(m.stock), matriculados=q), serie=serie, serie_completa=serie, oficial={}, historia=None,
                                  ingresos_base=np.maximum(np.rint(p.ingresos_base), 20.0))
    return dataclasses.replace(ins, paquete=paquete)


@pytest.fixture()
def cuerpo():
    return json.dumps(serializacion.insumos_a_json(_con_matriculados(insumos()))).encode("utf-8")


# --------------------------------------------------------------------------- pieces
@pytest.mark.parametrize("fila", [[0, 3, 40, 2, 0, 9, 25], [4, 4, 4, 0], [12, 0, 0, 15], [1, 1, 1, 1, 1, 1, 1, 1, 1, 1]])
def test_plegar_keeps_the_total_and_leaves_no_small_cell(fila):
    v = A.plegar(np.array(fila, dtype=float))
    assert v.sum() == sum(fila) and not A.chico(v).any()


def test_plegar_does_not_touch_a_row_without_small_cells():
    assert A.plegar(np.array([12.0, 0.0, 10.0])).tolist() == [12.0, 0.0, 10.0]


def test_every_vacancy_step_stays_without_the_profile_of_the_applicants():
    def tramo(d):
        return {"delta": d, "n": 5.0, "perfil": {"ponderado_medio": 600}, "n_traslado": 1, "anios": [
            {"anio": 2027, **{c: {"esperado": 5 * f, "var_muestreo": 1, "semiancho": 1} for c, f in (("siguen", .6), ("egresados", .1), ("salidas", .3))}}]}
    r = A._vacantes({"X": [tramo(d) for d in (-10, -5, 5, 10)]})
    assert [t["delta"] for t in r["X"]] == [-10, -5, 5, 10] and set(r["X"][0]) == {"delta", "n", "anios"}
    assert r["X"][0]["anios"][0]["siguen"] == {"esperado": 3.0}


def test_history_keeps_its_rates_and_not_its_sample_sizes():
    e = {"agrupada": {"retencion": 0.8, "n": 44}, "cohortes": [{"anio": 2020, "n": 44, "retencion": 0.8123, "egresados": 3}, {"anio": 2021, "n": 12, "retencion": 0.5}],
         "salida": [{"anio": 2020, "n_riesgo": 71, "tasa": 0.031}]}
    r = A._historia({"programas": {"X": e, "Z": e}, "facultades": {"F": e}}, ["X"])
    assert set(r["programas"]) == {"X"} and r["facultades"]["F"] == r["programas"]["X"] == {
        "agrupada": {"retencion": 0.8}, "cohortes": [{"anio": 2020, "n": 30, "retencion": 0.8123}], "salida": [{"anio": 2020, "n_riesgo": 30, "tasa": 0.031}]}


# --------------------------------------------------------------------------- the whole package
def test_the_grouped_package_passes_the_gate_and_the_original_does_not(cuerpo):
    nuevo, resumen = A.agrupar_paquete(cuerpo)
    doc = json.loads(nuevo)
    assert A.conteos_chicos(doc) == [] and resumen["previos"] > 0
    original = {**json.loads(cuerpo), "agrupacion": {"regla": 1, "minimo": 10}}
    assert {"previos", "serie.egresos", "serie_completa"} <= set(A.conteos_chicos(original))
    assert A.conteos_chicos(json.loads(cuerpo)) == ["agrupacion"]


def test_totals_by_program_are_kept_and_the_browser_engine_runs(cuerpo):
    a, b = (serializacion.insumos_de_json(json.loads(x)) for x in (cuerpo, A.agrupar_paquete(cuerpo)[0]))
    assert b.paquete.motor.programas == a.paquete.motor.programas
    assert np.allclose(b.paquete.motor.stock.sum(1), a.paquete.motor.stock.sum(1)) and np.array_equal(b.paquete.motor.matriculados.corte, a.paquete.motor.matriculados.corte)
    x, y = a.paquete.motor, b.paquete.motor
    assert np.allclose(x.alfa / x.alfa.sum(-1, keepdims=True), y.alfa / y.alfa.sum(-1, keepdims=True))  # the rates are published as they are
    for campo in ("destinos", "rezago", "prop_titulo"):
        assert np.allclose(getattr(x, campo), getattr(y, campo))
    assert x.matriculados.previos[:, 3].sum() == y.matriculados.previos[:, 3].sum()
    nucleo.limpiar_caches()
    r = nucleo.ejecutar(b, esc())
    assert np.isfinite(r.base.matricula_activa[-1].esperado)
    assert nucleo.base(b, "ucn", "").historico and nucleo.validacion(b) == nucleo.validacion(a)


def test_a_past_year_with_few_people_moves_and_the_yearly_total_stays(cuerpo):
    ins = serializacion.insumos_de_json(json.loads(cuerpo))
    chica = ins.paquete.motor.programas[0]
    serie = {c: [dict(f) for f in v] for c, v in ins.paquete.serie.items()}
    serie[chica][0]["matricula_activa"] = 4
    ins = dataclasses.replace(ins, paquete=dataclasses.replace(ins.paquete, serie=serie))
    b, resumen = A.agrupar(ins)
    total = lambda s: sum(f.get("matricula_activa") or 0 for v in s.values() for f in v if f["anio"] == 2024)  # noqa: E731
    assert resumen["grupos"] == 0 and total(b.paquete.serie) == total(serie)
    assert [f["anio"] for f in b.paquete.serie[chica] if "matricula_activa" in f] == [2025, 2026]


def test_the_result_is_the_same_every_time(cuerpo):
    assert A.agrupar_paquete(cuerpo)[0] == A.agrupar_paquete(cuerpo)[0]


def test_a_small_program_disappears_into_otras_carreras():
    ins = insumos()
    n = len(ins.paquete.motor.programas)
    ins = _con_matriculados(ins, corte=[4.0] + [60.0] * (n - 1))
    chica = ins.paquete.motor.programas[0]
    b, resumen = A.agrupar(ins)
    m = b.paquete.motor
    assert resumen["grupos"] == 1 and chica not in m.programas and "otras01" in m.programas
    texto = json.dumps(serializacion.insumos_a_json(b), ensure_ascii=False)
    assert f'"{chica}"' not in texto and "OTRAS CARRERAS" in texto
    assert m.matriculados.corte.sum() == 4 + 60 * (n - 1)
    assert set(b.fin.programas) == set(m.programas) == {c["cod_programa"] for c in b.paquete.catalogo}


# --------------------------------------------------------------------------- publisher
def test_the_publisher_groups_every_route_and_empties_vacantes(cuerpo):
    lineas = []
    r = dict((ruta, c) for ruta, _, c in P.agrupar_respuestas(
        [(P.RUTA_VACANTES, "", b'{"disponible":true,"programas":[{"cod_programa":"1"}]}'), (P.RUTA_PAQUETE, "", cuerpo), (P.RUTA_ASISTENTE, "", b"{}")], lineas.append))
    assert json.loads(r[P.RUTA_VACANTES]) == {"disponible": True, "programas": []} and r[P.RUTA_ASISTENTE] == b"{}"
    assert A.conteos_chicos(json.loads(r[P.RUTA_PAQUETE])) == [] and "No direct count under 10 left" in lineas[0]


def test_the_publisher_refuses_when_a_small_count_is_left(cuerpo, monkeypatch):
    monkeypatch.setattr(P, "agrupar_paquete", lambda c: (json.dumps({**json.loads(c), "agrupacion": {"minimo": 10}}).encode(), {"carreras": 0, "grupos": 0, "semestres": 0, "previos": 0}))
    with pytest.raises(P.PublicacionError, match="Counts under 10 people are left in .*previos"):
        P.agrupar_respuestas([(P.RUTA_PAQUETE, "", cuerpo)], lambda *_: None)
