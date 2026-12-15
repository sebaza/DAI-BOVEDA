"""Campus block of a Quantum run: expected students and tuition income per academic unit (sede + facultad) and program, base vs scenario."""
from __future__ import annotations

import dataclasses

import numpy as np
import pytest

from app.services.simulador.quantum import nucleo
from app.services.simulador.quantum.datos import Paquete, armar_motor
from app.services.simulador.quantum.nucleo import Insumos
from tests.test_quantum_api import _programa, backtest_falso, hacer_finanzas, hacer_paquete
from tests.test_quantum_nucleo import esc, insumos, palanca


@pytest.fixture(autouse=True)
def _caches():
    nucleo.limpiar_caches()
    yield
    nucleo.limpiar_caches()


def insumos_dos_sedes(con_finanzas: bool = True) -> Insumos:
    """A (Ingenieria, Coquimbo); B and C share the faculty name 'Juridicas' in two campuses."""
    p = hacer_paquete()
    progs = [_programa("A", "Ingenieria", "Coquimbo"), _programa("B", "Juridicas", "Coquimbo", 250), _programa("C", "Juridicas", "Antofagasta", 200)]
    p = dataclasses.replace(p, motor=armar_motor(progs, "202610"))
    return Insumos(version_datos="v1", paquete=p, vacantes={}, fin=hacer_finanzas(p) if con_finanzas else None, bt=backtest_falso())


def por_clave(r) -> dict:
    return {(u.sede, u.facultad): u for u in r.campus.unidades}


def test_block_is_present_and_series_follow_years():
    r = nucleo.ejecutar(insumos(), esc())
    assert r.campus is not None
    for u in r.campus.unidades:
        assert len(u.matricula_base) == len(u.matricula_escenario) == len(r.anios)
        assert len(u.ingreso_base) == len(u.ingreso_escenario) == len(r.anios)
        assert [c.codigo for c in u.carreras] == sorted(c.codigo for c in u.carreras)
    assert [(u.sede, u.facultad) for u in r.campus.unidades] == sorted((u.sede, u.facultad) for u in r.campus.unidades)
    assert {c.codigo for u in r.campus.unidades for c in u.carreras} == {"A", "B", "C"}


def test_units_add_up_to_the_ucn_expected_enrollment_and_income():
    ins = insumos()
    e = esc([palanca("matricula_nueva", 10.0, "porcentaje", {"tipo": "carreras", "valores": ["A"]}), palanca("arancel", 5.0, "porcentaje")])
    r = nucleo.ejecutar(ins, e)
    # The enrollment of the run, summed over all programs, is the UCN expectation row.
    tot_b = np.sum([u.matricula_base for u in r.campus.unidades], axis=0)
    tot_e = np.sum([u.matricula_escenario for u in r.campus.unidades], axis=0)
    assert tot_b == pytest.approx([b.esperado for b in r.base.matricula_activa])
    assert tot_e == pytest.approx([b.esperado for b in r.escenario.matricula_activa])
    assert not np.allclose(tot_b, tot_e)  # the lever really moved something: the test can fail
    assert np.sum([u.ingreso_base for u in r.campus.unidades], axis=0) == pytest.approx([b.esperado for b in r.finanzas.ingreso_base])
    assert np.sum([u.ingreso_escenario for u in r.campus.unidades], axis=0) == pytest.approx([b.esperado for b in r.finanzas.ingreso_escenario])
    assert not np.allclose([b.esperado for b in r.finanzas.ingreso_base], [b.esperado for b in r.finanzas.ingreso_escenario])


def test_unit_series_are_the_sum_of_its_programs():
    r = nucleo.ejecutar(insumos(), esc([palanca("arancel", 5.0, "porcentaje")]))
    for u in r.campus.unidades:
        for campo in ("matricula_base", "matricula_escenario", "ingreso_base", "ingreso_escenario"):
            assert getattr(u, campo) == pytest.approx(np.sum([getattr(c, campo) for c in u.carreras], axis=0))


def test_same_faculty_name_in_two_campuses_gives_two_units():
    r = nucleo.ejecutar(insumos_dos_sedes(), esc())
    u = por_clave(r)
    assert set(u) == {("Coquimbo", "Ingenieria"), ("Coquimbo", "Juridicas"), ("Antofagasta", "Juridicas")}
    assert [c.codigo for c in u[("Coquimbo", "Juridicas")].carreras] == ["B"]
    assert [c.codigo for c in u[("Antofagasta", "Juridicas")].carreras] == ["C"]
    assert list(u) == sorted(u)


def test_coverage_does_not_depend_on_the_view_scope():
    ins = insumos_dos_sedes()
    amplio = nucleo.ejecutar(ins, esc()).campus
    una = nucleo.ejecutar(ins, esc(vista={"tipo": "facultad", "valores": ["Ingenieria"]})).campus
    assert [(u.sede, u.facultad, [c.codigo for c in u.carreras]) for u in una.unidades] == \
           [(u.sede, u.facultad, [c.codigo for c in u.carreras]) for u in amplio.unidades]
    assert una.unidades[0].matricula_base == pytest.approx(amplio.unidades[0].matricula_base)


def test_a_lever_on_one_program_moves_only_its_unit():
    # No internal transfers in the fixture (every destination is outside the scope), so no other unit may move.
    r = nucleo.ejecutar(insumos_dos_sedes(), esc([palanca("matricula_nueva", 20.0, "porcentaje", {"tipo": "carreras", "valores": ["B"]})]))
    u = por_clave(r)
    movida = u[("Coquimbo", "Juridicas")]
    assert not np.allclose(movida.matricula_base, movida.matricula_escenario)
    assert movida.carreras[0].matricula_escenario != pytest.approx(movida.carreras[0].matricula_base)
    for clave in (("Coquimbo", "Ingenieria"), ("Antofagasta", "Juridicas")):
        assert u[clave].matricula_escenario == pytest.approx(u[clave].matricula_base)
        assert u[clave].ingreso_escenario == pytest.approx(u[clave].ingreso_base)


def test_without_finance_data_income_is_null_and_enrollment_stays():
    r = nucleo.ejecutar(insumos(con_finanzas=False), esc())
    assert r.finanzas is None and r.campus is not None
    for u in r.campus.unidades:
        assert u.ingreso_base is None and u.ingreso_escenario is None and u.matricula_base
        assert all(c.ingreso_base is None and c.ingreso_escenario is None for c in u.carreras)


def test_without_levers_base_equals_scenario():
    r = nucleo.ejecutar(insumos(), esc())
    for u in r.campus.unidades:
        assert u.matricula_base == u.matricula_escenario and u.ingreso_base == u.ingreso_escenario
        assert all(c.matricula_base == c.matricula_escenario and c.ingreso_base == c.ingreso_escenario for c in u.carreras)


def test_campus_does_not_change_existing_figures():
    r = nucleo.ejecutar(insumos(), esc([palanca("arancel", 5.0, "porcentaje")]))
    plano = r.model_dump(exclude={"campus"})
    assert plano["finanzas"] is not None and plano["radiografia"] is not None
