"""Enrollment layer of the Quantum engine (D157): who of the stock and of the egresses is enrolled in an AAAA10 semester."""
from __future__ import annotations

import dataclasses
import json
import re
from pathlib import Path

import numpy as np
import pytest

from app.services.simulador.quantum import serializacion
from app.services.simulador.quantum.datos import armar_motor
from app.services.simulador.quantum.motor import GRUPOS_SLOT, Ajustes, agregar, proyectar

EGRESO, SIGUE = [1.0, 0, 0, 0, 0], [0, 0, 0, 0, 1.0]


def _bloque(corte, en_carrera=(1.0, 1.0, 1.0), en_otra=None, permanencia=(0.0,), egresados=(), fuera=0, permanencia_fuera=0.5):
    return {"corte": corte, "en_carrera": list(en_carrera), "en_otra": en_otra or {}, "permanencia_egreso": list(permanencia),
            "egresados": [{"cohorte": a, "rezago": b, "n": n} for a, b, n in egresados], "fuera": fuera, "permanencia_fuera": permanencia_fuera}


def _entrada(cod, alfa, stock, bloque, destinos=None):
    e = {"cod_programa": cod, "facultad": "F", "sede": "S", "duracion_nominal_sem": 2, "destinos": destinos or {},
         "tasas": {"j_max": len(alfa), "alfa": alfa, "n_riesgo": [100] * len(alfa), "fuente": "propia"},
         "stock_inicial": [{"j": j, "n": n} for j, n in stock], "titulacion": {"proporcion_enlazada": 1.0, "rezago_sem": [1.0]}}
    return e if bloque is None else {**e, "matriculados": bloque}


def _correr(entradas, anios=2, ingresos=0.0, realizaciones=0, **kw):
    datos = armar_motor(entradas, "202610")
    p, j = datos.stock.shape
    s = 2 * anios + 1
    return proyectar(datos, Ajustes(ingresos=np.full((anios + 1, p), ingresos), mult=np.ones((s, p, j, 5))), s, realizaciones, 1, **kw)


def test_interrupted_people_are_not_enrolled_and_the_stock_does_not_move():
    con = _correr([_entrada("A", [SIGUE] * 8, [(1, 100)], _bloque(90, (0.9, 0.8, 0.5)))], semestral=True)
    sin = _correr([_entrada("A", [SIGUE] * 8, [(1, 100)], None)], semestral=True)
    assert con.matricula_activa[0, :, 0].tolist() == pytest.approx([90, 80, 50])  # slots 1, 3 and 5 completed
    assert sin.matricula_activa[0, :, 0].tolist() == [100, 100, 100]
    assert np.array_equal(con.semestral["stock"], sin.semestral["stock"])


def test_the_cut_year_is_the_enrollment_on_record_in_every_realization():
    r = _correr([_entrada("A", [[1.0, 1, 1, 1, 20]] * 8, [(1, 100)], _bloque(87, (0.9, 0.9, 0.9)))], realizaciones=20)
    assert (r.matricula_activa[:, 0, 0] == 87).all()


def test_people_who_egressed_stay_enrolled_by_their_lag():
    # everyone egresses in 202620; one year later (202710) the lag is 1, two years later 3. The 10 of before are at lag 2 in 202610: 4, then 6
    r = _correr([_entrada("A", [EGRESO] * 4, [(1, 100)], _bloque(100, permanencia=(0.9, 0.8, 0.7, 0.6, 0.5, 0.0, 0.1), egresados=[(2022, 2, 10)]))])
    assert r.egresos[0, :, 0].tolist() == [100, 0, 0]
    assert r.matricula_activa[0, :, 0].tolist() == pytest.approx([100, 80 + 5, 60 + 1])


def test_plan_comun_counts_in_the_program_of_enrollment_and_nobody_is_lost():
    r = _correr([_entrada("A", [SIGUE] * 8, [], _bloque(0)),
                 _entrada("PC", [SIGUE] * 8, [(1, 50)], _bloque(50, (1.0, 0.0, 0.0), {"A": [0.0, 1.0, 1.0], "NO_CARGADA": [0, 0, 0]}))])
    assert r.matricula_activa[0].tolist() == [[0, 50], [50, 0], [50, 0]]


def test_people_outside_the_population_fade_out():
    r = _correr([_entrada("A", [SIGUE] * 8, [], _bloque(8, fuera=8))])
    assert r.matricula_activa[0, :, 0].tolist() == [8, 4, 2]


def test_a_transfer_is_enrolled_in_its_destination_from_the_next_semester():
    cambia = [[0, 1.0, 0, 0, 0] if j == 2 else SIGUE for j in range(8)]  # leaves in 202710 and starts in 202720
    r = _correr([_entrada("A", cambia, [(1, 10)], _bloque(10), {"B": 1.0}), _entrada("B", [SIGUE] * 8, [], _bloque(0))])
    assert r.matricula_activa[0, :, 1].tolist() == [0, 0, 10]


def _mezcla():
    alfa = [[2.0, 1, 1, 1, 20]] * 8
    return [_entrada("A", alfa, [(1, 60), (3, 40), (7, 12)], _bloque(101, (0.95, 0.9, 0.97), None, (0.5, 0.4, 0.3), [(2020, 1, 9), (1990, 0, 2)], 5), {"B": 1.0}),
            _entrada("B", alfa, [(1, 30)], _bloque(31, (0.9, 0.3, 0.2), {"A": [0.0, 0.5, 0.6]}, (0.1,)), {"A": 1.0})]


def test_the_entry_cohorts_add_up_to_the_enrollment():
    r = _correr(_mezcla(), anios=5, ingresos=25.0)
    assert np.allclose(r.cohortes_activos.sum(0), r.matricula_activa[0])
    agregado = agregar(r, [0, 1])
    assert np.allclose(agregado["cohortes_activos"].sum(0), agregado["matricula_activa"][0])


def test_the_expectation_is_the_mean_of_the_realizations():
    r = _correr(_mezcla(), anios=5, ingresos=25.0, realizaciones=1500)
    assert np.allclose(r.matricula_activa[1:].mean(0), r.matricula_activa[0], rtol=0.04)


def test_a_version_without_the_block_keeps_the_stock():
    entradas = _mezcla()
    entradas[1].pop("matriculados")
    assert armar_motor(entradas, "202610").matriculados is None


def test_the_package_carries_the_block():
    datos = armar_motor(_mezcla(), "202610")
    vuelta = serializacion._decodificar(json.loads(json.dumps(serializacion._codificar(datos), allow_nan=False)))
    for f in dataclasses.fields(datos.matriculados):
        assert np.array_equal(getattr(vuelta.matriculados, f.name), getattr(datos.matriculados, f.name))


def test_the_slot_groups_are_the_ones_of_the_estimation():
    fuente = (Path(__file__).resolve().parents[2] / "Redes" / "evaluation" / "quantum_matricula.py").read_text(encoding="utf-8")
    assert re.search(r"^GRUPOS_SLOT = (\(.*?\))", fuente, re.M).group(1) == str(GRUPOS_SLOT)
