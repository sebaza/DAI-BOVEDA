"""Sweep of DAI Quantum (D140, part B): ``nucleo.barrido`` runs one lever template on each group of the view scope (faculty or program) against
the base, with the same seed and draws, and ``POST /simulador/quantum/barrido`` serves it. The core is DB-free: it runs the same in the browser."""
from __future__ import annotations

import json
from dataclasses import replace

import pytest

from app.services.simulador.quantum import escenarios, nucleo, serializacion
from app.services.simulador.quantum.nucleo import EjecucionCancelada
from app.services.simulador.quantum.palancas import ErrorPalanca
from app.services.simulador.quantum.schemas import SolicitudBarrido
from tests.test_quantum_api import _h, LECTOR, AJENO, SOLO_NEURAL, api, estado, repo_esc  # noqa: F401 - fixtures
from tests.test_quantum_historia import FAC_ING, P0
from tests.test_quantum_nucleo import esc, insumos, palanca


@pytest.fixture(autouse=True)
def _caches():
    nucleo.limpiar_caches()
    yield
    nucleo.limpiar_caches()


def solicitud(tipo="matricula_nueva", valor=10.0, unidad="porcentaje", agrupar="carrera", vista=None, horizonte=3, realizaciones=30, semilla=5,
              aplicacion=None, referencia=None, alcance=None) -> SolicitudBarrido:
    pal = {"tipo": tipo, "valor": valor, "unidad": unidad, "aplicacion": aplicacion or {"modo": "inmediata"}}
    if referencia:
        pal["referencia"] = referencia
    if alcance:
        pal["alcance"] = alcance
    return SolicitudBarrido.model_validate({"alcance_vista": vista or {"tipo": "ucn", "valores": []}, "horizonte_anios": horizonte, "palanca": pal,
                                            "agrupar_por": agrupar, "realizaciones": realizaciones, "semilla": semilla})


def por_grupo(r) -> dict:
    return {f.grupo: f for f in r.filas}


def completa(ins, tipo, valor, unidad, programas, vista=None, horizonte=3, realizaciones=30, semilla=5):
    """A full run with the lever scoped to ``programas``, as the user would build it."""
    return nucleo.ejecutar(ins, esc([palanca(tipo, valor, unidad, {"tipo": "carreras", "valores": programas})], vista=vista, horizonte=horizonte,
                                    realizaciones=realizaciones, semilla=semilla))


# --------------------------------------------------------------------------- #
# Same figures as a full run
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("tipo,valor,unidad", [("matricula_nueva", 10.0, "porcentaje"), ("matricula_nueva", 20.0, "absoluto"),
                                               ("retencion_primer_anio", 3.0, "pp"), ("salida_posterior", -10.0, "porcentaje"),
                                               ("egreso_oportuno", 4.0, "pp")])
@pytest.mark.parametrize("agrupar,grupos", [("carrera", {"A": ["A"], "B": ["B"], "C": ["C"]}),
                                            ("facultad", {"Ingenieria": ["A", "B"], "Ciencias": ["C"]})])
def test_each_group_gives_the_difference_of_a_full_run_scoped_to_it(tipo, valor, unidad, agrupar, grupos):
    ins = insumos()
    r = nucleo.barrido(ins, solicitud(tipo, valor, unidad, agrupar))
    filas = por_grupo(r)
    assert set(filas) == set(grupos)
    for grupo, programas in grupos.items():
        j = completa(ins, tipo, valor, unidad, programas)
        f = filas[grupo]
        assert f.motivo is None
        assert f.delta_matricula == pytest.approx(j.diferencia.matricula_activa[-1].esperado, rel=1e-12, abs=1e-12)
        assert f.delta_egresos == pytest.approx(j.acumulado["egresos"], rel=1e-12, abs=1e-12)
        assert f.delta_ingreso == pytest.approx(j.finanzas.ingreso_diferencia[-1].esperado, rel=1e-12, abs=1e-9)


def test_the_view_scope_is_respected_and_spill_over_to_other_programs_counts():
    """The aggregate is the view's: a group outside the view is not listed, and a lever on a program moves the view's total."""
    ins = insumos()
    vista = {"tipo": "carreras", "valores": ["B", "C"]}
    r = nucleo.barrido(ins, solicitud(agrupar="carrera", vista=vista))
    assert [f.grupo for f in r.filas] == ["C", "B"]
    j = completa(ins, "matricula_nueva", 10.0, "porcentaje", ["B"], vista=vista)
    assert por_grupo(r)["B"].delta_matricula == pytest.approx(j.diferencia.matricula_activa[-1].esperado, rel=1e-12)
    rf = nucleo.barrido(ins, solicitud(agrupar="facultad", vista=vista))
    assert por_grupo(rf)["Ingenieria"].n_carreras == 1  # only B of Ingenieria is inside the view
    jf = completa(ins, "matricula_nueva", 10.0, "porcentaje", ["B"], vista=vista)
    assert por_grupo(rf)["Ingenieria"].delta_matricula == pytest.approx(jf.diferencia.matricula_activa[-1].esperado, rel=1e-12)


def test_the_lever_scope_sent_in_the_template_is_ignored():
    ins = insumos()
    a = nucleo.barrido(ins, solicitud())
    b = nucleo.barrido(ins, solicitud(alcance={"tipo": "carreras", "valores": ["A"]}))
    assert a.model_dump() == b.model_dump()


def test_without_finance_data_the_revenue_is_null():
    r = nucleo.barrido(insumos(con_finanzas=False), solicitud())
    assert all(f.delta_ingreso is None and f.por100_ingreso is None for f in r.filas)
    assert all(f.delta_matricula is not None for f in r.filas)


def test_base_is_computed_once_and_each_group_runs_once(monkeypatch):
    llamadas = []
    original = nucleo.proyectar
    monkeypatch.setattr(nucleo, "proyectar", lambda *a, **k: (llamadas.append(1), original(*a, **k))[1])
    nucleo.barrido(insumos(), solicitud(agrupar="carrera"))
    assert len(llamadas) == 1 + 3


# --------------------------------------------------------------------------- #
# Groups that cannot apply
# --------------------------------------------------------------------------- #
def test_groups_without_a_vacancy_step_come_back_with_their_reason_and_no_figures():
    ins = insumos()  # only A has D131 steps (+5)
    r = nucleo.barrido(ins, solicitud("vacantes", 5.0, "personas", "carrera"))
    f = por_grupo(r)
    assert f["A"].motivo is None and f["A"].delta_matricula is not None
    j = completa(ins, "vacantes", 5.0, "personas", ["A"])
    assert f["A"].delta_matricula == pytest.approx(j.diferencia.matricula_activa[-1].esperado, rel=1e-12)
    for cod in ("B", "C"):
        assert f[cod].motivo == "sin_tramo_vacantes"
        assert (f[cod].delta_matricula, f[cod].delta_egresos, f[cod].delta_ingreso) == (None, None, None)
        assert (f[cod].por100_matricula, f[cod].por100_egresos, f[cod].por100_ingreso) == (None, None, None)
        assert f[cod].ingresos_base == 400.0 and f[cod].n_carreras == 1
    rf = por_grupo(nucleo.barrido(ins, solicitud("vacantes", 5.0, "personas", "facultad")))
    assert rf["Ingenieria"].motivo is None and rf["Ciencias"].motivo == "sin_tramo_vacantes"
    sin = nucleo.barrido(ins, solicitud("vacantes", 10.0, "personas", "carrera"))  # no program has that step: reasons, not an error
    assert {f.motivo for f in sin.filas} == {"sin_tramo_vacantes"}


def test_a_group_without_base_entrants_cannot_take_an_intake_lever():
    ins = insumos()
    ins.paquete.ingresos_base[2] = 0.0  # C
    f = por_grupo(nucleo.barrido(ins, solicitud("matricula_nueva", 10.0, "porcentaje")))
    assert f["C"].motivo == "sin_ingresos_base" and f["C"].delta_matricula is None and f["C"].ingresos_base == 0.0
    assert f["A"].motivo is None


def test_a_rate_lever_on_a_group_without_entrants_has_figures_but_no_per_100():
    ins = insumos()
    ins.paquete.ingresos_base[2] = 0.0
    f = por_grupo(nucleo.barrido(ins, solicitud("retencion_primer_anio", 3.0, "pp")))["C"]
    assert f.motivo is None and f.delta_matricula is not None and f.ingresos_base == 0.0
    assert (f.por100_matricula, f.por100_egresos, f.por100_ingreso) == (None, None, None)


def test_the_absolute_intake_bound_is_per_group():
    """+150 people per program is within the bound of A (200) but not of the group with the smallest intake."""
    ins = insumos()
    ins.paquete.ingresos_base[:] = [400.0, 400.0, 200.0]
    f = por_grupo(nucleo.barrido(ins, solicitud("matricula_nueva", 150.0, "absoluto")))
    assert f["A"].motivo is None and f["B"].motivo is None
    assert f["C"].motivo == "fuera_de_tope" and f["C"].delta_matricula is None


@pytest.fixture()
def con_historia():
    ins = insumos()
    historia = {"version": 1, "anio_desde": 2015, "min_n": 30, "ventana": ["202120", "202610"],
                "programas": {"A": {"facultad": "Ingenieria", **P0}}, "facultades": {"Ingenieria": FAC_ING}}
    return replace(ins, paquete=replace(ins.paquete, historia=historia))


def test_a_reference_without_history_gives_a_reason_for_that_group(con_historia):
    ins = con_historia
    f = por_grupo(nucleo.barrido(ins, solicitud("retencion_primer_anio", 0.0, "pp", "carrera", referencia="mejor")))
    assert f["A"].motivo is None and f["B"].motivo is None  # B has no own entry but its faculty has one
    assert f["C"].motivo == "referencia_sin_historia" and f["C"].delta_matricula is None
    j = nucleo.ejecutar(ins, esc([{**palanca("retencion_primer_anio", 0.0, "pp", {"tipo": "carreras", "valores": ["A"]}), "referencia": "mejor"}]))
    assert f["A"].delta_matricula == pytest.approx(j.diferencia.matricula_activa[-1].esperado, rel=1e-12)
    rf = por_grupo(nucleo.barrido(ins, solicitud("salida_posterior", 0.0, "porcentaje", "facultad", referencia="reciente")))
    assert rf["Ingenieria"].motivo is None and rf["Ciencias"].motivo == "referencia_sin_historia"


def test_a_reference_on_a_data_version_without_history_is_an_error():
    with pytest.raises(ErrorPalanca, match="historia anual"):
        nucleo.barrido(insumos(), solicitud("retencion_primer_anio", 0.0, "pp", referencia="mejor"))


# --------------------------------------------------------------------------- #
# Order and normalization
# --------------------------------------------------------------------------- #
def test_group_order_is_stable():
    ins = insumos()
    assert [f.grupo for f in nucleo.barrido(ins, solicitud(agrupar="facultad")).filas] == ["Ciencias", "Ingenieria"]
    esperado = ["C", "A", "B"]  # by faculty, then by code
    assert [f.grupo for f in nucleo.barrido(ins, solicitud(agrupar="carrera")).filas] == esperado
    nucleo.limpiar_caches()
    assert [f.grupo for f in nucleo.barrido(ins, solicitud(agrupar="carrera", vista={"tipo": "carreras", "valores": ["B", "A", "C"]})).filas] == esperado
    assert [f.grupo for f in nucleo.barrido(ins, solicitud(agrupar="carrera", semilla=99, realizaciones=20)).filas] == esperado


def test_names_counts_and_base_entrants_of_each_group():
    ins = insumos()
    ins.paquete.ingresos_base[:] = [400.0, 250.0, 100.0]
    f = por_grupo(nucleo.barrido(ins, solicitud(agrupar="facultad")))
    assert (f["Ingenieria"].n_carreras, f["Ingenieria"].ingresos_base, f["Ingenieria"].nombre) == (2, 650.0, "Ingenieria")
    assert (f["Ciencias"].n_carreras, f["Ciencias"].ingresos_base) == (1, 100.0)
    c = por_grupo(nucleo.barrido(ins, solicitud(agrupar="carrera")))
    assert (c["A"].nombre, c["A"].facultad, c["A"].n_carreras, c["A"].ingresos_base) == ("Carrera A", "Ingenieria", 1, 400.0)


def test_per_100_base_entrants_is_the_figure_over_the_entrants_of_the_group():
    ins = insumos()
    ins.paquete.ingresos_base[:] = [400.0, 250.0, 100.0]
    for f in nucleo.barrido(ins, solicitud(agrupar="facultad")).filas:
        k = 100.0 / f.ingresos_base
        assert f.por100_matricula == pytest.approx(f.delta_matricula * k, rel=1e-12)
        assert f.por100_egresos == pytest.approx(f.delta_egresos * k, rel=1e-12)
        assert f.por100_ingreso == pytest.approx(f.delta_ingreso * k, rel=1e-12)


def test_response_carries_the_versions_and_the_request_echo():
    r = nucleo.barrido(insumos(), solicitud(horizonte=5, realizaciones=40, semilla=9))
    assert (r.version_datos, r.version_vigente, r.semilla, r.realizaciones, r.horizonte_anios, r.agrupar_por) == ("v1", True, 9, 40, 5, "carrera")
    assert r.version_motor == nucleo.VERSION_MOTOR and r.anio_final == r.anios[-1] and len(r.anios) == 6


# --------------------------------------------------------------------------- #
# Validation, cancellation, progress
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("cambios,texto", [
    ({"realizaciones": 19}, "realizaciones"), ({"realizaciones": 501}, "realizaciones"),
    ({"tipo": "matricula_nueva", "valor": 80.0, "unidad": "porcentaje"}, "entre -50 y 50"),
    ({"tipo": "retencion_primer_anio", "valor": 3.0, "unidad": "porcentaje"}, "pp"),
    ({"tipo": "arancel", "valor": 5.0, "unidad": "porcentaje"}, "arancel"),
    ({"aplicacion": {"modo": "desde"}}, "año"),
    ({"vista": {"tipo": "carreras", "valores": ["ZZ"]}}, "no existe"),
    ({"vista": {"tipo": "facultad", "valores": []}}, "al menos un valor"),
])
def test_invalid_requests_raise_the_lever_error(cambios, texto):
    with pytest.raises(ErrorPalanca, match=texto):
        nucleo.barrido(insumos(), solicitud(**cambios))


def test_too_many_groups_are_refused(monkeypatch):
    monkeypatch.setattr(nucleo, "MAX_GRUPOS_BARRIDO", 2)
    with pytest.raises(ErrorPalanca, match="grupos"):
        nucleo.barrido(insumos(), solicitud(agrupar="carrera"))
    assert len(nucleo.barrido(insumos(), solicitud(agrupar="facultad")).filas) == 2


def test_at_least_sixty_one_groups_fit():
    assert nucleo.MAX_GRUPOS_BARRIDO >= 61


def test_cancellation_stops_the_sweep():
    with pytest.raises(EjecucionCancelada):
        nucleo.barrido(insumos(), solicitud(), cancelada=lambda: True)
    avance = []
    with pytest.raises(EjecucionCancelada):  # the client goes away after the first group
        nucleo.barrido(insumos(), solicitud(), cancelada=lambda: len(avance) >= 1, progreso=lambda i, n: avance.append((i, n)))
    assert avance == [(1, 3)]


def test_progress_reports_every_group():
    avance = []
    nucleo.barrido(insumos(), solicitud(agrupar="carrera"), progreso=lambda i, n: avance.append((i, n)))
    assert avance == [(1, 3), (2, 3), (3, 3)]


# --------------------------------------------------------------------------- #
# Parity with the JSON package (what the browser runs)
# --------------------------------------------------------------------------- #
@pytest.mark.parametrize("sol", [
    solicitud(), solicitud(agrupar="facultad"), solicitud("retencion_primer_anio", 3.0, "pp", "facultad"),
    solicitud("vacantes", 5.0, "personas", "carrera"), solicitud("matricula_nueva", 20.0, "absoluto", "carrera", vista={"tipo": "facultad", "valores": ["Ingenieria"]}),
])
def test_the_sweep_on_round_tripped_inputs_is_identical(sol):
    ins = insumos()
    original = nucleo.barrido(ins, sol).model_dump()
    otro = serializacion.insumos_de_json(json.loads(json.dumps(serializacion.insumos_a_json(ins), allow_nan=False)))
    nucleo.limpiar_caches()
    assert nucleo.barrido(otro, sol).model_dump() == original


def test_the_sweep_with_history_on_round_tripped_inputs_is_identical(con_historia):
    sol = solicitud("retencion_primer_anio", 0.0, "pp", "carrera", referencia="peor")
    original = nucleo.barrido(con_historia, sol).model_dump()
    otro = serializacion.insumos_de_json(json.loads(json.dumps(serializacion.insumos_a_json(con_historia), allow_nan=False)))
    nucleo.limpiar_caches()
    assert nucleo.barrido(otro, sol).model_dump() == original


def test_the_same_seed_gives_the_same_sweep():
    ins = insumos()
    a = nucleo.barrido(ins, solicitud()).model_dump()
    nucleo.limpiar_caches()
    assert nucleo.barrido(ins, solicitud()).model_dump() == a


# --------------------------------------------------------------------------- #
# Batches (the browser runs a few groups per call)
# --------------------------------------------------------------------------- #
def con_grupos(sol: SolicitudBarrido, grupos) -> SolicitudBarrido:
    return sol.model_copy(update={"grupos": grupos})


@pytest.mark.parametrize("sol,lotes", [
    (solicitud(agrupar="carrera"), [["C"], ["B", "A"]]),  # the order of the batch does not matter: the canonical one wins
    (solicitud(agrupar="carrera"), [["A"], ["B"], ["C"]]),
    (solicitud("vacantes", 5.0, "personas", "carrera"), [["C", "A"], ["B"]]),
    (solicitud("retencion_primer_anio", 3.0, "pp", "facultad"), [["Ingenieria"], ["Ciencias"]]),
])
def test_batches_give_exactly_the_rows_of_the_full_call(sol, lotes):
    ins = insumos()
    completo = nucleo.barrido(ins, sol)
    nucleo.limpiar_caches()
    filas = []
    for lote in lotes:
        r = nucleo.barrido(ins, con_grupos(sol, lote))
        assert r.grupos_todos == completo.grupos_todos and [f.grupo for f in r.filas] == [g for g in (x.grupo for x in completo.grupos_todos) if g in lote]
        assert (r.anios, r.semilla, r.realizaciones) == (completo.anios, completo.semilla, completo.realizaciones)
        filas += r.filas
    ordenadas = {f.grupo: f for f in filas}
    assert [ordenadas[g.grupo].model_dump() for g in completo.grupos_todos] == [f.model_dump() for f in completo.filas]


def test_batches_reuse_the_cached_base(monkeypatch):
    llamadas = []
    original = nucleo.proyectar
    monkeypatch.setattr(nucleo, "proyectar", lambda *a, **k: (llamadas.append(1), original(*a, **k))[1])
    ins = insumos()
    nucleo.barrido(ins, con_grupos(solicitud(), ["A"]))
    nucleo.barrido(ins, con_grupos(solicitud(), ["B", "C"]))
    assert len(llamadas) == 1 + 1 + 2  # the base once, then one run per group


def test_the_full_response_lists_every_group_in_order_with_names():
    r = nucleo.barrido(insumos(), solicitud(agrupar="carrera"))
    assert [(g.grupo, g.nombre, g.facultad, g.n_carreras) for g in r.grupos_todos] == [
        ("C", "Carrera C", "Ciencias", 1), ("A", "Carrera A", "Ingenieria", 1), ("B", "Carrera B", "Ingenieria", 1)]


def test_an_empty_batch_only_lists_the_groups_and_runs_nothing(monkeypatch):
    llamadas = []
    monkeypatch.setattr(nucleo, "proyectar", lambda *a, **k: llamadas.append(1))
    ins = insumos()
    vacio = nucleo.barrido(ins, con_grupos(solicitud(horizonte=5), []))
    assert llamadas == [] and vacio.filas == [] and len(vacio.grupos_todos) == 3
    monkeypatch.undo()
    assert vacio.anios == nucleo.barrido(ins, solicitud(horizonte=5)).anios and vacio.anio_final == vacio.anios[-1]


def test_unknown_groups_are_a_field_error():
    with pytest.raises(ErrorPalanca) as e:
        nucleo.barrido(insumos(), con_grupos(solicitud(agrupar="carrera"), ["A", "ZZ"]))
    assert e.value.campo == "grupos" and "ZZ" in e.value.mensaje
    with pytest.raises(ErrorPalanca):
        nucleo.barrido(insumos(), con_grupos(solicitud(agrupar="facultad"), ["A"]))  # a program code is not a faculty


def test_progress_counts_the_batch():
    avance = []
    nucleo.barrido(insumos(), con_grupos(solicitud(), ["A", "B"]), progreso=lambda i, n: avance.append((i, n)))
    assert avance == [(1, 2), (2, 2)]


# --------------------------------------------------------------------------- #
# HTTP
# --------------------------------------------------------------------------- #
def cuerpo(**cambios) -> dict:
    base = {"alcance_vista": {"tipo": "ucn", "valores": []}, "horizonte_anios": 3, "agrupar_por": "carrera", "realizaciones": 30, "semilla": 5,
            "palanca": {"tipo": "matricula_nueva", "valor": 10.0, "unidad": "porcentaje", "aplicacion": {"modo": "inmediata"}}}
    return {**base, **cambios}


def test_the_route_requires_module_access(api):
    assert api.post("/simulador/quantum/barrido", json=cuerpo()).status_code == 401
    for correo in (AJENO, SOLO_NEURAL):
        assert api.post("/simulador/quantum/barrido", json=cuerpo(), headers=_h(correo)).status_code == 403


def test_the_route_runs_the_sweep_on_the_current_version_and_audits_it(api, repo_esc):
    r = api.post("/simulador/quantum/barrido", json=cuerpo(agrupar_por="facultad"), headers=_h(LECTOR))
    assert r.status_code == 200, r.text
    doc = r.json()
    assert [f["grupo"] for f in doc["filas"]] == ["Ciencias", "Ingenieria"]
    assert doc["version_datos"] == "v1" and doc["version_vigente"] is True
    assert set(doc["filas"][0]) == {"grupo", "nombre", "facultad", "n_carreras", "ingresos_base", "motivo", "delta_matricula", "delta_egresos",
                                    "delta_ingreso", "delta_margen", "delta_titulados", "por100_matricula", "por100_egresos", "por100_ingreso", "avisos"}
    assert [g["grupo"] for g in doc["grupos_todos"]] == ["Ciencias", "Ingenieria"]
    parcial = api.post("/simulador/quantum/barrido", json=cuerpo(agrupar_por="facultad", grupos=["Ingenieria"]), headers=_h(LECTOR)).json()
    assert [f["grupo"] for f in parcial["filas"]] == ["Ingenieria"] and parcial["filas"][0] == doc["filas"][1]
    malo = api.post("/simulador/quantum/barrido", json=cuerpo(grupos=["ZZ"]), headers=_h(LECTOR))
    assert malo.status_code == 422 and malo.json()["detail"]["campo"] == "grupos"
    del repo_esc.auditoria[1:]
    assert len(repo_esc.auditoria) == 1 and repo_esc.auditoria[0][0] == LECTOR and repo_esc.auditoria[0][2] == "v1"
    api.post("/simulador/quantum/barrido", json=cuerpo(agrupar_por="facultad"), headers=_h(LECTOR))
    assert repo_esc.auditoria[0][1] == repo_esc.auditoria[1][1]  # the same request has the same fingerprint
    api.post("/simulador/quantum/barrido", json=cuerpo(agrupar_por="carrera"), headers=_h(LECTOR))
    assert repo_esc.auditoria[2][1] != repo_esc.auditoria[0][1]


def test_the_route_answers_lever_errors_with_422_and_a_failed_audit_delivers_nothing(api, repo_esc):
    r = api.post("/simulador/quantum/barrido", json=cuerpo(realizaciones=5), headers=_h(LECTOR))
    assert r.status_code == 422 and "realizaciones" in r.text
    repo_esc.fallar_auditoria = True
    r = api.post("/simulador/quantum/barrido", json=cuerpo(), headers=_h(LECTOR))
    assert r.status_code >= 500 and "filas" not in r.text
