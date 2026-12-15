"""D147: programs without data up to their graduation semester borrow rates (and the title share) from mature programs. Synthetic data only."""
from __future__ import annotations

import numpy as np

from app.services.simulador.quantum.datos import PESO_PRESTAMO, armar_motor
from app.services.simulador.quantum.motor import Ajustes, proyectar

SALIDA = [0.02, 0.03, 0.01]  # cambio, eliminacion, dejo


def tasas(egreso: list, n: float = 200.0, fuente: str = "propia") -> dict:
    return {"j_max": len(egreso), "alfa": [[e * n, *(s * n for s in SALIDA), (1 - e - sum(SALIDA)) * n] for e in egreso],
            "n_riesgo": [int(n)] * len(egreso), "fuente": fuente}


def programa(cod: str, egreso: list, duracion: int, facultad: str = "F", **extra) -> dict:
    return {"cod_programa": cod, "facultad": facultad, "sede": "Antofagasta", "duracion_nominal_sem": duracion, "tasas": tasas(egreso),
            "stock_inicial": [], "destinos": {}, "titulacion": {"proporcion_enlazada": 0.9, "rezago_sem": [0.5, 0.5]}, **extra}


MADURA = [0, 0, 0, 0, 0, 0, 0, 0.3, 0.5, 0.4]  # nominal 8, rates up to nominal + 2
SIN_TITULOS = {"proporcion_enlazada": 0.0, "rezago_sem": []}


def medias(m, i):
    return m.alfa[i] / m.alfa[i].sum(-1, keepdims=True)


def test_a_new_program_borrows_from_its_last_own_semester_and_then_graduates():
    m = armar_motor([programa("M", MADURA, 8), programa("N", [0, 0, 0.002], 8)], "202610")
    p = medias(m, 1)
    np.testing.assert_allclose(p[:2, 0], 0)                      # its own rates before its last semester
    np.testing.assert_allclose(p[2:, 0], MADURA[2:], atol=1e-12)  # borrowed from there on
    np.testing.assert_allclose(m.alfa[1, 2:].sum(-1), PESO_PRESTAMO)  # borrowed rates weigh like the faculty prior: a wide range
    assert list(m.j_max) == [10, 10]
    assert list(m.n_riesgo[1]) == [200, 200, 200] + [0] * 7      # people actually observed: never invented


def test_borrowed_rates_line_up_with_the_nominal_length():
    m = armar_motor([programa("M", MADURA, 8), programa("N", [0, 0], 6)], "202610")
    p = medias(m, 1)[:, 0]
    assert p[4] == 0 and np.isclose(p[5], 0.3) and np.isclose(p[6], 0.5) and np.isclose(p[7], 0.4)  # nominal at semester 6, not 8


def test_a_mature_program_never_changes():
    solo = armar_motor([programa("M", MADURA, 8)], "202610")
    con = armar_motor([programa("M", MADURA, 8), programa("N", [0, 0], 8)], "202610")
    np.testing.assert_array_equal(solo.alfa[0], con.alfa[0])
    justa = armar_motor([programa("M", MADURA, 8), programa("J", [0] * 7 + [0.25], 8)], "202610")  # data up to its nominal semester: own rates
    assert np.isclose(medias(justa, 1)[-1, 0], 0.25)


def test_the_reference_is_the_faculty_then_the_same_length_then_nothing():
    otra = programa("X", [0] * 7 + [0.9, 0.9], 8, "G")
    m = armar_motor([programa("M", MADURA, 8), otra, programa("N", [0, 0], 8)], "202610")
    assert np.isclose(medias(m, 2)[7, 0], 0.3)                   # only its own faculty
    m = armar_motor([otra, programa("Y", [0] * 9 + [0.1, 0.1], 10, "H"), programa("N", [0, 0], 8)], "202610")
    assert np.isclose(medias(m, 2)[7, 0], 0.9)                   # no mature program in the faculty: the university's of the same length
    m = armar_motor([programa("A", [0, 0.1], 8), programa("N", [0, 0.2], 8)], "202610")
    np.testing.assert_allclose(medias(m, 1)[:, 0], [0, 0.2])     # nobody is mature: as before


def test_the_reference_weighs_each_program_by_the_people_observed():
    grande, chica = programa("M", MADURA, 8), programa("C", [0] * 7 + [0.9, 0.9, 0.9], 8)
    chica["tasas"]["n_riesgo"], grande["tasas"]["n_riesgo"] = [100] * 10, [300] * 10
    m = armar_motor([grande, chica, programa("N", [0, 0], 8)], "202610")
    assert np.isclose(medias(m, 2)[7, 0], 0.75 * 0.3 + 0.25 * 0.9)


def test_a_program_on_faculty_rates_or_without_length_is_left_alone():
    f = programa("N", [0, 0.2], 8)
    f["tasas"]["fuente"] = "facultad"
    sin = programa("S", [0, 0.2], 8, duracion_nominal_sem=None)
    m = armar_motor([programa("M", MADURA, 8), f, sin], "202610")
    for i in (1, 2):
        np.testing.assert_allclose(medias(m, i)[1:, 0], 0.2)


def test_no_title_on_record_is_unknown_and_takes_the_faculty_share():
    otra = programa("X", MADURA, 8, "G", titulacion={"proporcion_enlazada": 0.3, "rezago_sem": [1.0]})
    m = armar_motor([programa("M", MADURA, 8), otra, programa("N", [0, 0], 8, titulacion=SIN_TITULOS), programa("D", MADURA, 8, "Z", titulacion=None)], "202610")
    np.testing.assert_allclose(m.prop_titulo, [0.9, 0.3, 0.9, 0.6])  # N: its faculty; D: no faculty data, the university's mean
    np.testing.assert_allclose(m.rezago[2], [0.5, 0.5])
    np.testing.assert_allclose(m.rezago[3].sum(), 1)
    nadie = armar_motor([programa("A", MADURA, 8, titulacion=SIN_TITULOS)], "202610")
    assert list(nadie.prop_titulo) == [0.0]


def test_the_enrolment_of_a_new_program_stops_growing():
    progs = [programa("M", MADURA, 8), programa("N", [0, 0, 0], 8)]
    m = armar_motor(progs, "202610")
    h = 15
    proy = proyectar(m, Ajustes(ingresos=np.full((h + 1, 2), 50.0), mult=np.ones((2 * h, 2, m.alfa.shape[1], 5))), 2 * h, 0, 1)
    mat = proy.matricula_activa[0]
    np.testing.assert_allclose(mat[-1, 1], mat[-1, 0], rtol=0.01)   # same entrants, same rates: it ends like the mature one
    assert abs(mat[-1, 1] - mat[-2, 1]) < 0.5
