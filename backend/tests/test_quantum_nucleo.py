"""DB-free core of DAI Quantum (``quantum/nucleo.py``) and its JSON package (``quantum/serializacion.py``): the browser (Pyodide, numpy + pydantic
only) runs these modules, so the import graph must not reach SQLAlchemy, the settings, the auth schemas or the repository, and a package that
went through JSON must give bitwise the same results as the original."""
from __future__ import annotations

import json
import subprocess
import sys
import textwrap
from pathlib import Path

import numpy as np
import pytest

from app.services.simulador.quantum import nucleo, serializacion
from app.services.simulador.quantum.motor import VERSION_MOTOR
from app.services.simulador.quantum.nucleo import Insumos
from app.services.simulador.quantum.palancas import Escenario
from tests.test_quantum_api import backtest_falso, hacer_finanzas, hacer_paquete, vacantes_falsas

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND.parent / "scripts"))


def _vacantes() -> dict:
    return {p["cod_programa"]: list(p["tramos"]) for p in vacantes_falsas()["programas"]}


def insumos(con_finanzas: bool = True, con_vacantes: bool = True) -> Insumos:
    p = hacer_paquete()
    return Insumos(version_datos="v1", paquete=p, vacantes=_vacantes() if con_vacantes else {},
                   fin=hacer_finanzas(p) if con_finanzas else None, bt=backtest_falso())


def esc(palancas=None, vista=None, horizonte=3, realizaciones=30, semilla=5) -> Escenario:
    return Escenario.model_validate({"nombre": "Prueba", "alcance_vista": vista or {"tipo": "ucn", "valores": []}, "horizonte_anios": horizonte,
                                     "palancas": palancas or [], "semilla": semilla, "realizaciones": realizaciones})


def palanca(tipo, valor, unidad, alcance=None) -> dict:
    return {"tipo": tipo, "alcance": alcance or {"tipo": "ucn", "valores": []}, "valor": valor, "unidad": unidad, "aplicacion": {"modo": "inmediata"}}


@pytest.fixture(autouse=True)
def _caches():
    nucleo.limpiar_caches()
    yield
    nucleo.limpiar_caches()


# --------------------------------------------------------------------------- #
# Import graph
# --------------------------------------------------------------------------- #
def test_core_imports_without_the_database_stack():
    """The core and the package serializer import with SQLAlchemy, the settings, the auth schemas and the repository made unimportable."""
    codigo = textwrap.dedent("""
        import sys
        for nombre in ("sqlalchemy", "app.config", "app.schemas", "app.services.simulador.repository", "psycopg", "fastapi"):
            sys.modules[nombre] = None
        from app.services.simulador.quantum import nucleo, serializacion
        assert callable(nucleo.ejecutar) and callable(nucleo.base) and callable(nucleo.validacion) and callable(serializacion.insumos_de_json)
        for nombre in ("app.services.simulador.quantum.servicio", "app.services.simulador.quantum.escenarios"):
            assert nombre not in sys.modules, nombre
        print("ok")
    """)
    r = subprocess.run([sys.executable, "-c", codigo], cwd=BACKEND, capture_output=True, text=True)
    assert r.returncode == 0 and r.stdout.strip() == "ok", r.stderr[-2000:]


# --------------------------------------------------------------------------- #
# Core behaviour
# --------------------------------------------------------------------------- #
def test_ejecutar_without_audit_matches_a_second_run_and_is_cached():
    ins = insumos()
    e = esc([palanca("matricula_nueva", 10.0, "porcentaje")])
    a = nucleo.ejecutar(ins, e)
    assert a.version_datos == "v1" and a.version_motor == VERSION_MOTOR and a.version_vigente is True
    assert nucleo.ejecutar(ins, e) is a  # the result cache is keyed by the fingerprint and the very inputs
    nucleo.limpiar_caches()
    assert nucleo.ejecutar(ins, e).model_dump() == a.model_dump()


def test_ejecutar_cancelled_run_raises():
    with pytest.raises(nucleo.EjecucionCancelada):
        nucleo.ejecutar(insumos(), esc(), cancelada=lambda: True)


def test_base_and_validacion_are_pure_functions_of_the_inputs():
    ins = insumos()
    b = nucleo.base(ins, "carreras", "A, B")
    assert b.version_datos == "v1" and b.finanzas_disponible is True and {p.tipo for p in b.palancas} >= {"arancel", "vacantes"}
    assert nucleo.base(insumos(con_finanzas=False), "ucn", "").finanzas_disponible is False
    v = nucleo.validacion(ins)
    assert v.version_datos == "v1" and v.gana_a_persistencia is True


def test_vacancies_on_a_broad_scope_skip_programs_without_steps_and_notify_the_view():
    """Only A has D131 steps: UCN +5 moves A alone; B and C (with intake) are notified, but only those inside the view scope."""
    ins = insumos()
    palancas = [palanca("vacantes", 5.0, "personas")]
    r = nucleo.ejecutar(ins, esc(palancas))
    assert r.diferencia.ingresos[1].esperado == pytest.approx(4.0)  # +5 vacancies, 1 already unfilled, in A only
    assert [a for a in r.avisos if a.startswith("vacantes_omitida:")] == ["vacantes_omitida:B", "vacantes_omitida:C"]
    solo_a = nucleo.ejecutar(ins, esc(palancas, vista={"tipo": "carreras", "valores": ["A"]}))
    assert not any(a.startswith("vacantes_omitida:") for a in solo_a.avisos)
    solo_b = nucleo.ejecutar(ins, esc(palancas, vista={"tipo": "carreras", "valores": ["B"]}))
    assert [a for a in solo_b.avisos if a.startswith("vacantes_omitida:")] == ["vacantes_omitida:B"]
    # the same program alone gives the same numbers as inside the broad scope
    sola = nucleo.ejecutar(ins, esc([palanca("vacantes", 5.0, "personas", {"tipo": "carreras", "valores": ["A"]})]))
    assert sola.diferencia.ingresos[1].esperado == r.diferencia.ingresos[1].esperado
    with pytest.raises(Exception, match="Ninguna carrera del alcance"):
        nucleo.ejecutar(ins, esc([palanca("vacantes", 10.0, "personas")]))
    assert _vacantes_instantanea(ins, palancas) == {"A": [{"delta": 5.0, "vacantes_sin_llenar": 1.0}]}


def _vacantes_instantanea(ins, palancas) -> dict:
    return nucleo._instantanea(esc(palancas), ins.vacantes, ins.paquete.motor)


def test_base_describes_the_vacancy_steps_of_the_scope():
    ins = insumos()
    d = lambda tipo, valor: next(p for p in nucleo.base(ins, tipo, valor).palancas if p.tipo == "vacantes")
    assert d("ucn", "").pasos_alcance == [0.0, 5.0] and d("ucn", "").pasos == {"A": [0.0, 5.0]}
    assert d("carreras", "A,B").pasos_alcance == [0.0, 5.0]
    assert d("carreras", "B,C").pasos_alcance is None and d("carreras", "B,C").pasos == {}


def test_export_helpers_need_no_saved_scenario():
    ins = insumos()
    e = esc([palanca("vacantes", 5.0, "personas", {"tipo": "carreras", "valores": ["A"]})])
    r = nucleo.ejecutar(ins, e)
    doc = json.loads(nucleo.exportar_json(e, r, {"A": [{"delta": 5.0, "vacantes_sin_llenar": 1.0}]}))
    assert doc["escenario"]["nombre"] == "Prueba" and doc["versiones"] == {"datos": "v1", "motor": VERSION_MOTOR} and "version_vigente" not in doc["resultado"]
    assert doc["vacantes_d131"] == {"A": [{"delta": 5.0, "vacantes_sin_llenar": 1.0}]}
    assert nucleo.exportar_json(e, r) == nucleo.exportar_json(e, r)
    csv_ = nucleo.exportar_csv(e, r)
    assert csv_.startswith("# escenario: Prueba\n# version_datos: v1\n") and "ingreso_arancel" in csv_


# --------------------------------------------------------------------------- #
# JSON package
# --------------------------------------------------------------------------- #
def _igual(a, b, ruta="") -> None:
    """Structural equality that also checks dtype, shape and container types (tuple vs list)."""
    assert type(a) is type(b), f"{ruta}: {type(a)} != {type(b)}"
    if isinstance(a, np.ndarray):
        assert a.dtype == b.dtype and a.shape == b.shape, ruta
        assert np.array_equal(a, b, equal_nan=a.dtype.kind == "f"), ruta
        if a.dtype.kind == "f":
            assert a.tobytes() == np.ascontiguousarray(b).tobytes() or np.array_equal(a, b, equal_nan=True), ruta
    elif isinstance(a, dict):
        assert list(a) == list(b), ruta
        for k in a:
            assert type(k) is type(next(x for x in b if x == k)), f"{ruta}: key type {k!r}"
            _igual(a[k], b[k], f"{ruta}.{k}")
    elif isinstance(a, (list, tuple)):
        assert len(a) == len(b), ruta
        for i, (x, y) in enumerate(zip(a, b)):
            _igual(x, y, f"{ruta}[{i}]")
    elif isinstance(a, float) and a != a:
        assert b != b, ruta
    elif hasattr(a, "__dataclass_fields__"):
        for f in a.__dataclass_fields__:
            _igual(getattr(a, f), getattr(b, f), f"{ruta}.{f}")
    else:
        assert a == b, ruta


def test_round_trip_every_field_and_the_wire_is_strict_json():
    ins = insumos()
    doc = serializacion.insumos_a_json(ins)
    assert set(doc) == {"formato", "version_motor", "version_datos", "paquete", "vacantes", "finanzas", "backtest"}
    assert doc["formato"] == serializacion.FORMATO and doc["version_motor"] == VERSION_MOTOR
    texto = json.dumps(doc, allow_nan=False)  # no NaN / inf may reach the wire
    otro = serializacion.insumos_de_json(json.loads(texto))
    assert otro.version_datos == ins.version_datos
    _igual(ins.paquete, otro.paquete, "paquete")
    _igual(ins.fin, otro.fin, "fin")
    _igual(ins.vacantes, otro.vacantes, "vacantes")
    _igual(ins.bt, otro.bt, "bt")


def test_round_trip_without_finance_and_with_non_finite_numbers_and_awkward_keys():
    ins = insumos(con_finanzas=False)
    ins.paquete.motor.n_riesgo[0, 0] = np.nan
    ins.paquete.motor.alfa[1, 0, 0] = np.inf
    ins.paquete.motor.alfa[1, 0, 1] = -np.inf
    ins.paquete.meta["$raro"] = {"t": (1, 2), 3: [0.1, float("nan")], "bool": True, "nada": None, "grande": 2 ** 70}
    ins.bt["-0"] = -0.0
    texto = json.dumps(serializacion.insumos_a_json(ins), allow_nan=False)
    otro = serializacion.insumos_de_json(json.loads(texto))
    assert otro.fin is None
    _igual(ins.paquete, otro.paquete, "paquete")
    assert str(otro.bt["-0"]) == "-0.0"


def test_float64_values_are_exact():
    ins = insumos()
    ins.paquete.motor.stock[0, :3] = [0.1 + 0.2, 1 / 3, 5e-324]
    otro = serializacion.insumos_de_json(json.loads(json.dumps(serializacion.insumos_a_json(ins))))
    assert otro.paquete.motor.stock.tobytes() == ins.paquete.motor.stock.tobytes()


def test_mismatched_format_or_engine_is_refused():
    doc = serializacion.insumos_a_json(insumos())
    with pytest.raises(serializacion.PaqueteIncompatible):
        serializacion.insumos_de_json({**doc, "formato": doc["formato"] + 1})
    with pytest.raises(serializacion.PaqueteIncompatible):
        serializacion.insumos_de_json({**doc, "version_motor": "0.0.0"})
    with pytest.raises(serializacion.PaqueteIncompatible):
        serializacion.insumos_de_json({k: v for k, v in doc.items() if k != "paquete"})


@pytest.mark.parametrize("nombre,palancas,vista", [
    ("sin palancas", [], None),
    ("matricula", [palanca("matricula_nueva", 10.0, "porcentaje")], {"tipo": "facultad", "valores": ["Ingenieria"]}),
    ("retencion", [palanca("retencion_primer_anio", 3.0, "pp")], None),
    ("finanzas", [palanca("arancel", 10.0, "porcentaje"), palanca("cobertura_gratuidad", 5.0, "pp"), palanca("becas_propias", 10.0, "porcentaje")], None),
    ("vacantes", [palanca("vacantes", 5.0, "personas", {"tipo": "carreras", "valores": ["A"]})], {"tipo": "carreras", "valores": ["A", "C"]}),
    ("mixto", [palanca("matricula_nueva", -5.0, "porcentaje", {"tipo": "carreras", "valores": ["B", "C"]}), palanca("arancel", 5.0, "porcentaje"),
               palanca("vacantes", 5.0, "personas", {"tipo": "carreras", "valores": ["A"]})], None),
])
def test_ejecutar_on_round_tripped_inputs_is_identical(nombre, palancas, vista):
    ins = insumos()
    e = esc(palancas, vista)
    original = nucleo.ejecutar(ins, e).model_dump()
    otro = serializacion.insumos_de_json(json.loads(json.dumps(serializacion.insumos_a_json(ins), allow_nan=False)))
    nucleo.limpiar_caches()
    assert nucleo.ejecutar(otro, e).model_dump() == original
    assert nucleo.base(otro, "ucn", "").model_dump() == nucleo.base(ins, "ucn", "").model_dump()
    assert nucleo.validacion(otro).model_dump() == nucleo.validacion(ins).model_dump()


def test_package_has_no_identity_keys_and_reports_its_size():
    from _neural_publicacion import revisar_identidad  # scripts/ is on sys.path through the publisher tests

    ins = insumos()
    ins.paquete.catalogo[:] = [{k: v for k, v in c.items() if k not in ("rut", "alfa")} for c in ins.paquete.catalogo]
    texto = json.dumps(serializacion.insumos_a_json(ins), allow_nan=False, separators=(",", ":"))
    assert revisar_identidad(json.loads(texto)) == []
    print(f"synthetic package: {len(texto.encode()) / 1e6:.3f} MB")
