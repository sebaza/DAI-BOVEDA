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


# --------------------------------------------------------------------------- #
# Reference projection with intake growth (D149)
# --------------------------------------------------------------------------- #
def _gradual_8(desde=2027, hasta=2041) -> dict:
    p = palanca("matricula_nueva", 8.0, "porcentaje")
    p["aplicacion"] = {"modo": "gradual", "desde": desde, "hasta": hasta}
    return p


def test_reference_growth_equals_the_gradual_intake_lever_run():
    """The reference is the expected row of «+8 % gradual 2027-2041» at horizon 15, for the whole UCN and for a single program view."""
    ins = insumos()
    for vista in (None, {"tipo": "carreras", "valores": ["A"]}):
        ref = nucleo.ejecutar(ins, esc(horizonte=15, vista=vista)).referencia_crecimiento
        palanca_ = _gradual_8()
        con = nucleo.ejecutar(ins, esc([palanca_], horizonte=15, vista=vista))
        assert ref is not None and (ref.pct, ref.desde, ref.hasta) == (8.0, 2026, 2041)
        assert len(ref.matricula_activa) == len(ref.ingresos) == 16
        np.testing.assert_allclose(ref.matricula_activa, [b.esperado for b in con.escenario.matricula_activa], atol=1e-6)
        np.testing.assert_allclose(ref.ingresos, [b.esperado for b in con.escenario.ingresos], atol=1e-6)


def test_reference_growth_does_not_depend_on_the_horizon_nor_on_the_levers():
    ins = insumos()
    largo = nucleo.ejecutar(ins, esc(horizonte=15)).referencia_crecimiento
    corto = nucleo.ejecutar(ins, esc(horizonte=10)).referencia_crecimiento
    assert corto.matricula_activa == pytest.approx(largo.matricula_activa[:11], abs=1e-9)
    assert corto.ingresos == pytest.approx(largo.ingresos[:11], abs=1e-9)
    con_palancas = nucleo.ejecutar(ins, esc([palanca("matricula_nueva", -20.0, "porcentaje")], horizonte=15)).referencia_crecimiento
    assert con_palancas.matricula_activa == largo.matricula_activa and con_palancas.ingresos == largo.ingresos


def test_reference_growth_leaves_the_base_untouched_and_grows_with_the_factor():
    ins = insumos()
    r = nucleo.ejecutar(ins, esc(horizonte=15))
    ref = r.referencia_crecimiento
    assert [b.esperado for b in r.base.ingresos][1:] == pytest.approx([1200.0] * 15)  # the base keeps repeating the 2026 intake
    assert ref.ingresos[0] == pytest.approx(r.base.ingresos[0].esperado)
    for i, anio in enumerate(r.anios[1:], start=1):
        assert ref.ingresos[i] == pytest.approx(1200.0 * (1 + 0.08 * min(anio - 2026, 15) / 15))
    assert ref.matricula_activa[-1] > r.base.matricula_activa[-1].esperado
    # nothing else of the result moved: same figures as before the reference existed
    sin = r.model_dump(exclude={"referencia_crecimiento"})
    nucleo.limpiar_caches()
    assert nucleo.ejecutar(ins, esc(horizonte=15)).model_dump(exclude={"referencia_crecimiento"}) == sin


def test_reference_growth_aggregates_like_the_view_scope():
    ins = insumos()
    total = nucleo.ejecutar(ins, esc(horizonte=5)).referencia_crecimiento
    partes = [nucleo.ejecutar(ins, esc(horizonte=5, vista={"tipo": "carreras", "valores": [c]})).referencia_crecimiento for c in "ABC"]
    assert total.matricula_activa == pytest.approx(np.sum([p.matricula_activa for p in partes], axis=0))
    assert total.ingresos == pytest.approx(np.sum([p.ingresos for p in partes], axis=0))


def test_reference_growth_survives_the_json_package_and_is_none_without_base_intake():
    ins = insumos()
    esperado = nucleo.ejecutar(ins, esc(horizonte=5)).referencia_crecimiento
    otro = serializacion.insumos_de_json(json.loads(json.dumps(serializacion.insumos_a_json(ins), allow_nan=False)))
    nucleo.limpiar_caches()
    assert nucleo.ejecutar(otro, esc(horizonte=5)).referencia_crecimiento == esperado
    sin = Insumos(version_datos="v0", paquete=hacer_paquete(ingresos=0.0), vacantes={}, fin=None, bt=backtest_falso())
    assert nucleo.ejecutar(sin, esc(horizonte=5)).referencia_crecimiento is None


def test_reference_growth_respects_cancellation_and_stays_out_of_the_projection_cache():
    ins = insumos()
    nucleo.ejecutar(ins, esc(horizonte=3))
    claves = len(nucleo._PROYECCIONES._datos)
    assert claves == 1  # only the base run: the reference does not take a slot
    with pytest.raises(nucleo.EjecucionCancelada):
        nucleo.ejecutar(ins, esc(horizonte=5), cancelada=lambda: True)


def test_assumptions_say_what_active_enrolment_counts_and_that_the_base_has_no_growth():
    r = nucleo.ejecutar(insumos(), esc())
    texto = " ".join(r.supuestos)
    assert "personas matriculadas en el primer semestre" in texto and "no cuenta las interrupciones" in texto
    assert "no proyecta crecimiento" in texto and "ilustración" in texto


# --------------------------------------------------------------------------- #
# Official total (D149)
# --------------------------------------------------------------------------- #
def _con_oficial(oficial=None, meta_extra=None) -> Insumos:
    from dataclasses import replace

    p = hacer_paquete()
    p = replace(p, meta={**p.meta, **(meta_extra or {})}, oficial=oficial if oficial is not None else p.oficial)
    return Insumos(version_datos="v1", paquete=p, vacantes={}, fin=None, bt=backtest_falso())


def test_official_ucn_uses_the_institution_total_of_the_meta_row_from_the_historic_years():
    ins = _con_oficial(meta_extra={"oficial_ucn": [{"anio": 2010, "matricula_oficial": 9000}, {"anio": 2022, "matricula_oficial": 12000},
                                                   {"anio": 2026, "matricula_oficial": 12139}]})
    puntos = nucleo.base(ins, "ucn", "").oficial
    assert [(o.anio, o.matricula_oficial, o.completo) for o in puntos] == [(2022, 12000, True), (2026, 12139, True)]
    assert [o.programas for o in puntos] == [1, 0]  # programs with their own figure, as before


def test_official_without_the_total_is_the_partial_sum_flagged_incomplete_when_a_program_lacks_its_figure():
    ins = _con_oficial()
    ucn = nucleo.base(ins, "ucn", "").oficial
    assert [(o.anio, o.matricula_oficial, o.programas, o.completo) for o in ucn] == [(2022, 1100, 1, False)]  # B and C have students but no figure
    assert [o.completo for o in nucleo.base(ins, "carreras", "A").oficial] == [True]
    assert [o.completo for o in nucleo.base(ins, "carreras", "A,B").oficial] == [False]
    assert [o.completo for o in nucleo.base(ins, "facultad", "Ingenieria").oficial] == [False]
    # the institution total is for the whole UCN only: other scopes keep summing their own programs
    con_total = _con_oficial(meta_extra={"oficial_ucn": [{"anio": 2022, "matricula_oficial": 12000}]})
    assert [(o.matricula_oficial, o.completo) for o in nucleo.base(con_total, "carreras", "A").oficial] == [(1100, True)]


def test_a_program_without_students_that_year_does_not_make_the_official_sum_incomplete():
    from dataclasses import replace

    ins = _con_oficial()
    p = ins.paquete
    serie = {**p.serie, "B": [{**f, "matricula_activa": 0.0} for f in p.serie["B"]], "C": [{**f, "matricula_activa": 0} for f in p.serie["C"]]}
    solo = Insumos(version_datos="v1", paquete=replace(p, serie=serie), vacantes={}, fin=None, bt=backtest_falso())
    assert [o.completo for o in nucleo.base(solo, "ucn", "").oficial] == [True]


# --------------------------------------------------------------------------- #
# Why the figures change (D150): the effect of each lever type on its own
# --------------------------------------------------------------------------- #
def _con_costos():
    from tests.test_quantum_costos import insumos_con_costos
    return insumos_con_costos()


def _por_tipo(r) -> dict:
    return {c.tipo: c for c in r.contribuciones}


def _esperado(serie) -> list:
    return [b.esperado for b in serie]


def test_contributions_are_none_without_levers_and_keep_the_engine_version():
    assert VERSION_MOTOR == "1.10.0"
    assert nucleo.ejecutar(insumos(), esc()).contribuciones is None


def test_a_single_lever_contributes_the_whole_difference_of_the_result():
    r = nucleo.ejecutar(_con_costos(), esc([palanca("matricula_nueva", 20.0, "porcentaje")], horizonte=5))
    assert [c.tipo for c in r.contribuciones] == ["matricula_nueva"]
    c = r.contribuciones[0]
    d = r.diferencia
    assert c.matricula == pytest.approx(_esperado(d.matricula_activa)) and c.matricula[-1] > 0
    assert c.ingresos == pytest.approx(_esperado(d.ingresos))
    assert c.egresos == pytest.approx(_esperado(d.egresos))
    assert c.salidas == pytest.approx(np.add(_esperado(d.eliminacion), _esperado(d.dejo_ucn)))
    assert c.titulados == pytest.approx(_esperado(d.titulados))
    assert c.ingreso == pytest.approx(_esperado(r.finanzas.ingreso_diferencia))
    assert c.margen == pytest.approx(_esperado(r.finanzas.margen.margen_diferencia))
    base_np, esc_np = r.finanzas.no_percibido_base, r.finanzas.no_percibido_escenario
    assert c.no_percibido == pytest.approx([e - b for b, e in zip(base_np, esc_np)])
    assert len(c.matricula) == len(r.anios)


def test_each_of_two_levers_equals_the_run_of_that_lever_alone():
    ins = _con_costos()
    mat, ret = palanca("matricula_nueva", 20.0, "porcentaje"), palanca("retencion_primer_anio", 4.0, "pp")
    conjunto = _por_tipo(nucleo.ejecutar(ins, esc([mat, ret], horizonte=5)))
    assert list(conjunto) == ["matricula_nueva", "retencion_primer_anio"]
    for p in (mat, ret):
        sola = nucleo.ejecutar(ins, esc([p], horizonte=5))
        assert sola.contribuciones[0].model_dump() == pytest.approx(conjunto[p["tipo"]].model_dump())
        c = conjunto[p["tipo"]]
        assert c.matricula == pytest.approx(_esperado(sola.diferencia.matricula_activa))
        assert c.margen == pytest.approx(_esperado(sola.finanzas.margen.margen_diferencia))


def test_an_accounting_lever_moves_income_but_not_the_stock():
    ins = _con_costos()
    r = nucleo.ejecutar(ins, esc([palanca("matricula_nueva", 20.0, "porcentaje"), palanca("arancel", 10.0, "porcentaje")], horizonte=3))
    arancel = _por_tipo(r)["arancel"]
    assert arancel.matricula == [0.0] * len(r.anios) and arancel.egresos == [0.0] * len(r.anios) and arancel.salidas == [0.0] * len(r.anios)
    assert any(abs(v) > 1e-6 for v in arancel.ingreso)
    assert arancel.margen == pytest.approx(arancel.ingreso)  # the fee does not change the cost


def test_cost_levers_move_the_margin_only():
    r = nucleo.ejecutar(_con_costos(), esc([palanca("planta_academica", 10.0, "porcentaje"), palanca("honorarios_hora", 10.0, "porcentaje")], horizonte=3))
    planta, honorarios = _por_tipo(r)["planta_academica"], _por_tipo(r)["honorarios_hora"]
    for c in (planta, honorarios):
        assert c.matricula == [0.0] * len(r.anios) and c.ingreso == [0.0] * len(r.anios)
        assert c.margen[-1] < 0


def test_titulacion_changes_only_the_titles():
    r = nucleo.ejecutar(insumos(), esc([palanca("titulacion", 5.0, "pp"), palanca("matricula_nueva", 10.0, "porcentaje")], horizonte=5))
    t = _por_tipo(r)["titulacion"]
    assert t.matricula == pytest.approx([0.0] * len(r.anios)) and t.egresos == pytest.approx([0.0] * len(r.anios))
    assert t.ingresos == pytest.approx([0.0] * len(r.anios)) and t.salidas == pytest.approx([0.0] * len(r.anios))
    assert t.titulados[-1] > 0 and t.ingreso == pytest.approx([0.0] * len(r.anios))


def test_without_finance_data_the_money_lists_are_none():
    c = nucleo.ejecutar(insumos(con_finanzas=False), esc([palanca("matricula_nueva", 10.0, "porcentaje")])).contribuciones[0]
    assert c.ingreso is None and c.no_percibido is None and c.margen is None and c.matricula[-1] > 0
    sin_costos = nucleo.ejecutar(insumos(), esc([palanca("matricula_nueva", 10.0, "porcentaje")])).contribuciones[0]
    assert sin_costos.ingreso is not None and sin_costos.margen is None


def test_several_levers_of_the_same_type_are_one_entry():
    ins = insumos()
    a = palanca("matricula_nueva", 10.0, "porcentaje", {"tipo": "carreras", "valores": ["A"]})
    b = palanca("matricula_nueva", -15.0, "porcentaje", {"tipo": "carreras", "valores": ["B", "C"]})
    r = nucleo.ejecutar(ins, esc([a, b], horizonte=3))
    assert [c.tipo for c in r.contribuciones] == ["matricula_nueva"]
    assert r.contribuciones[0].matricula == pytest.approx(_esperado(r.diferencia.matricula_activa))
    con_otro = nucleo.ejecutar(ins, esc([a, b, palanca("retencion_primer_anio", 3.0, "pp")], horizonte=3))
    assert _por_tipo(con_otro)["matricula_nueva"].matricula == pytest.approx(r.contribuciones[0].matricula)


def test_a_variable_outside_the_view_scope_contributes_about_nothing():
    ins = insumos()
    palancas = [palanca("matricula_nueva", 20.0, "porcentaje", {"tipo": "carreras", "valores": ["A"]}), palanca("arancel", 10.0, "porcentaje", {"tipo": "carreras", "valores": ["A"]})]
    r = nucleo.ejecutar(ins, esc(palancas, vista={"tipo": "carreras", "valores": ["C"]}, horizonte=3))
    for c in r.contribuciones:
        for campo in ("matricula", "ingresos", "egresos", "salidas", "titulados", "ingreso", "no_percibido"):
            assert getattr(c, campo) == pytest.approx([0.0] * len(r.anios), abs=1e-6)


def test_contributions_do_not_touch_the_rest_of_the_result(monkeypatch):
    ins = insumos()
    e = esc([palanca("matricula_nueva", 20.0, "porcentaje"), palanca("retencion_primer_anio", 3.0, "pp"), palanca("arancel", 5.0, "porcentaje")], horizonte=3)
    con = nucleo.ejecutar(ins, e)
    nucleo.limpiar_caches()
    monkeypatch.setattr(nucleo, "_contribuciones", lambda *a, **k: None)
    sin = nucleo.ejecutar(ins, e)
    assert con.contribuciones and sin.contribuciones is None
    assert con.model_dump(exclude={"contribuciones"}) == sin.model_dump(exclude={"contribuciones"})


def test_contributions_stay_out_of_the_projection_cache_and_respect_cancellation():
    ins = insumos()
    e = esc([palanca("matricula_nueva", 20.0, "porcentaje"), palanca("retencion_primer_anio", 3.0, "pp")], horizonte=3)
    nucleo.ejecutar(ins, e)
    assert len(nucleo._PROYECCIONES._datos) == 2  # base and scenario only: the isolated runs take no slot
    nucleo.limpiar_caches()
    llamadas = []
    def cancelada():
        llamadas.append(1)
        return len(llamadas) > 3
    with pytest.raises(nucleo.EjecucionCancelada):
        nucleo.ejecutar(ins, e, cancelada=cancelada)


def test_vacancy_levers_resolve_in_isolation_with_the_same_steps():
    ins = insumos()
    a = palanca("vacantes", 5.0, "personas", {"tipo": "carreras", "valores": ["A"]})
    r = nucleo.ejecutar(ins, esc([a, palanca("matricula_nueva", 10.0, "porcentaje", {"tipo": "carreras", "valores": ["B"]})], horizonte=3))
    sola = nucleo.ejecutar(ins, esc([a], horizonte=3))
    assert _por_tipo(r)["vacantes"].matricula == pytest.approx(_esperado(sola.diferencia.matricula_activa))
