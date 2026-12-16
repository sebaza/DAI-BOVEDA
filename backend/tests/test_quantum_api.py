"""DAI Quantum API (``/simulador/quantum/*``): real engine on a small synthetic package, in-memory repositories, no database.

The loaders of the mart (``datos.version_vigente`` / ``datos.cargar``), the backtest and the D131 reader are replaced by fakes at the seam the service
uses; access goes through the in-memory adapter as in ``test_simulador_api.py``.
"""
from __future__ import annotations

import csv
import io
import json
import uuid

import numpy as np
import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from app.main import app
from app.schemas import AuthUser
from app.services import accesos
from app.services import auth as auth_service
from app.services.accesos import InMemoryAccessRepository
from app.services.neural.db import get_neural_conn
from app.services.simulador import repository as sim_repo
from app.routers import simulador as simulador_router
from app.services.simulador.quantum import datos, escenarios, finanzas as modulo_finanzas, servicio, validacion
from app.services.simulador.quantum.datos import Paquete, VersionNoEncontrada, armar_motor
from app.services.simulador.quantum.escenarios import EscenariosEnMemoria
from app.services.simulador.quantum.motor import VERSION_MOTOR, Ajustes, proyectar

LECTOR = "lector@ucn.cl"
OTRO = "otro@ucn.cl"
AJENO = "cualquiera@ucn.cl"
SOLO_NEURAL = "neural@ucn.cl"
ADMIN = "admin@ucn.cl"
J = 4
EVENTOS = np.array([0.0, 0.02, 0.05, 0.03, 0.90])


def _tasas() -> dict:
    filas = []
    for j in range(J):
        p = np.array([0.15, 0.02, 0.02, 0.01, 0.80]) if j == J - 1 else EVENTOS
        filas.append((p * 400.0).tolist())
    return {"j_max": J, "alfa": filas, "n_riesgo": [500] * J, "fuente": "propia"}


def _programa(cod, facultad, sede, n=300, prop_titulo=0.9) -> dict:
    return {"cod_programa": cod, "facultad": facultad, "sede": sede, "duracion_nominal_sem": 8, "tasas": _tasas(),
            "stock_inicial": [{"j": j, "n": n} for j in range(1, J + 1)], "destinos": {"fuera_alcance": 1.0},
            "titulacion": {"proporcion_enlazada": prop_titulo, "rezago_sem": [0.5, 0.5]}}


def hacer_paquete(ingresos=400.0, prop_titulo=0.9) -> Paquete:
    progs = [_programa("A", "Ingenieria", "Coquimbo", prop_titulo=prop_titulo), _programa("B", "Ingenieria", "Coquimbo", 250, prop_titulo),
             _programa("C", "Ciencias", "Antofagasta", 200, prop_titulo)]
    cods = [p["cod_programa"] for p in progs]
    fila = lambda a: {"anio": a, "matricula_activa": 1000.0 + a - 2022, "ingresos": 300, "egresos": 90, "cambio_programa": 10,
                      "eliminacion": 30, "dejo_ucn": 20, "persona_key": "NO-DEBE-SALIR", "stock": [1, 2, 3]}
    return Paquete(
        meta={"version_datos": "x", "corte": "202610", "secreto": "NO-DEBE-SALIR"}, motor=armar_motor(progs, "202610"),
        catalogo=[{"cod_programa": p["cod_programa"], "nombre": f"Carrera {p['cod_programa']}", "facultad": p["facultad"], "sede": p["sede"],
                   "duracion_nominal_sem": 8, "fuente": "propia", "alfa": [[1, 2, 3, 4, 5]], "rut": "1-9"} for p in progs],
        ingresos_base=np.full(len(cods), ingresos), serie={c: [fila(a) for a in range(2022, 2027)] for c in cods},
        oficial={"A": [{"anio": 2022, "matricula_oficial": 1100, "j": 3}]}, interrupcion={"A": 4.0, "B": 2.0, "C": 3.0}, backtest={"origenes": []},
        serie_completa={})


def backtest_falso(cobertura=0.9, medidos=(1, 2, 3, 4, 5), gana=True, cobertura_flujos=0.9) -> dict:
    escala = {"ucn": {h: 0.05 * h for h in medidos}}
    flujos = {"ucn": {h: 0.2 for h in medidos}}
    return {"origenes": [], "escala_relativa": escala, "cobertura_ucn": {h: cobertura for h in medidos},
            "escala_relativa_series": {"matricula_activa": escala, "egresos": flujos, "salidas": flujos},
            "cobertura_ucn_series": {"matricula_activa": {h: cobertura for h in medidos}, "egresos": {h: cobertura_flujos for h in medidos},
                                     "salidas": {h: cobertura_flujos for h in medidos}},
            "cobertura_ucn_ensanchada": {h: 0.9 for h in medidos}, "gana_a_persistencia": gana,
            "gate": {"origen": "202210", "gana": gana, "series": {"matricula_activa": {"wape_motor": 0.02, "wape_persistencia": 0.03}}}}


def vacantes_falsas() -> dict:
    return {"meta": {}, "programas": [{"cod_programa": "A", "tramos": [
        {"delta": 0, "n": 100.0, "vacantes_sin_llenar": 0.0}, {"delta": 5, "n": 104.0, "vacantes_sin_llenar": 1.0}]}]}


def _conexion_falsa():
    yield object()


@pytest.fixture()
def estado():
    """Mutable fake of the mart: current version, packages by version and the backtest in force."""
    return {"vigente": "v1", "paquetes": {"v1": hacer_paquete(), "v2": hacer_paquete(ingresos=600.0)}, "backtest": backtest_falso(),
            "vacantes": vacantes_falsas(), "finanzas": None, "costos": None}


@pytest.fixture()
def repo_esc():
    return EscenariosEnMemoria()


@pytest.fixture()
def api(monkeypatch, estado, repo_esc):
    monkeypatch.setattr(get_settings(), "boveda_database_url", "postgresql+psycopg://configurada-solo-en-test")
    r = InMemoryAccessRepository()
    r.add_module("simulador", "DAI Simulador")
    r.add_module("neural", "DAI Neural")
    for correo in (LECTOR, OTRO):
        r.grant_access("simulador", correo, "lector", by="test")
    r.grant_access("neural", SOLO_NEURAL, "lector", by="test")
    r.add_admin(ADMIN)
    accesos.configure(r)
    escenarios.configure(repo_esc)
    app.dependency_overrides[get_neural_conn] = _conexion_falsa
    monkeypatch.setattr(datos, "version_vigente", lambda conn: estado["vigente"])

    def cargar(conn, version):
        if version not in estado["paquetes"]:
            raise VersionNoEncontrada(version)
        return estado["paquetes"][version]

    monkeypatch.setattr(datos, "cargar", cargar)
    monkeypatch.setattr(datos, "cargar_finanzas", lambda conn, motor: estado["finanzas"])
    monkeypatch.setattr(datos, "cargar_costos", lambda conn, motor: estado["costos"])
    monkeypatch.setattr(validacion, "cargar_backtest", lambda version, paquete, *a, **k: estado["backtest"])
    monkeypatch.setattr(sim_repo, "simulador_vacantes", lambda conn: estado["vacantes"])
    servicio.limpiar_caches()
    with TestClient(app) as client:
        yield client
    servicio.limpiar_caches()
    app.dependency_overrides.clear()
    accesos.reset()
    escenarios.reset()


def _h(email: str) -> dict:
    user = AuthUser(email=email, name=email, auth_mode="google")
    return {"Authorization": f"Bearer {auth_service.build_login_response(user, message='', next_step='').session_token}"}


def esc(palancas=None, nombre="Prueba", vista=None, horizonte=5, realizaciones=40, semilla=7) -> dict:
    return {"nombre": nombre, "alcance_vista": vista or {"tipo": "ucn", "valores": []}, "horizonte_anios": horizonte,
            "palancas": palancas or [], "semilla": semilla, "realizaciones": realizaciones}


def palanca(tipo="matricula_nueva", valor=10.0, unidad="porcentaje", alcance=None, aplicacion=None) -> dict:
    return {"tipo": tipo, "alcance": alcance or {"tipo": "ucn", "valores": []}, "valor": valor, "unidad": unidad,
            "aplicacion": aplicacion or {"modo": "inmediata"}}


def ejecutar(api, cuerpo, email=LECTOR):
    return api.post("/simulador/quantum/ejecutar", json=cuerpo, headers=_h(email))


def guardar(api, cuerpo, email=LECTOR):
    return api.post("/simulador/quantum/escenarios", json=cuerpo, headers=_h(email))


# --------------------------------------------------------------------------- #
# Access
# --------------------------------------------------------------------------- #
RUTAS = [("get", "/simulador/quantum/base"), ("post", "/simulador/quantum/ejecutar"), ("get", "/simulador/quantum/escenarios"),
         ("post", "/simulador/quantum/escenarios"), ("get", f"/simulador/quantum/escenarios/{uuid.uuid4()}"),
         ("get", f"/simulador/quantum/escenarios/{uuid.uuid4()}/ejecutar"), ("get", "/simulador/quantum/validacion"),
         ("get", "/simulador/quantum/paquete")]


@pytest.mark.parametrize("metodo,ruta", RUTAS)
def test_requires_module_access(api, metodo, ruta):
    kw = {"json": esc()} if metodo == "post" else {}
    assert getattr(api, metodo)(ruta, **kw).status_code == 401
    for correo in (AJENO, SOLO_NEURAL):
        assert getattr(api, metodo)(ruta, headers=_h(correo), **kw).status_code == 403


# --------------------------------------------------------------------------- #
# Run: base, scenario, difference
# --------------------------------------------------------------------------- #
def test_run_returns_base_scenario_and_difference(api):
    r = ejecutar(api, esc([palanca(valor=20.0)]))
    assert r.status_code == 200
    j = r.json()
    assert j["version_datos"] == "v1" and j["version_vigente"] is True and j["version_motor"] == VERSION_MOTOR
    assert j["semilla"] == 7 and j["realizaciones"] == 40 and j["horizonte_anios"] == 5
    assert j["anios"] == [2026, 2027, 2028, 2029, 2030, 2031]
    for nombre in ("base", "escenario", "diferencia"):
        for serie in ("matricula_activa", "ingresos", "egresos", "titulados"):
            assert len(j[nombre][serie]) == 6
    b, e, d = (j[k]["matricula_activa"][-1] for k in ("base", "escenario", "diferencia"))
    assert e["esperado"] > b["esperado"] and d["esperado"] == pytest.approx(e["esperado"] - b["esperado"])
    assert set(b) == {"esperado", "p5", "p50", "p95", "extrapolado"} and b["p5"] <= b["p50"] <= b["p95"]
    assert j["diferencia_pct"][0] == 0 and j["diferencia_pct"][-1] == pytest.approx(d["esperado"] / b["esperado"] * 100.0)
    assert j["acumulado"]["ingresos"] > 0 and j["rango"] == "monte_carlo" and j["aviso_validacion"] is False
    assert [f["anio"] for f in j["flujos"]] == [2027, 2028, 2029, 2030, 2031]
    f = j["flujos"][0]
    assert set(f) == {"anio", "previo", "ingresos", "traslados_entrantes", "egresos", "cambio_programa", "eliminacion", "dejo_ucn", "siguen"}
    assert f["siguen"] >= 0 and f["previo"] >= 0
    assert j["cohortes"] and all(len(c["activos"]) == len(c["egresos"]) == 6 for c in j["cohortes"])
    assert "matricula_no_oficial" in j["avisos"] and j["supuestos"]


def test_sankey_flows_balance_and_follow_the_engine_semester_stock(api, estado):
    """``previo`` = stock carried into AAAA10 (before the new cohort), ``siguen`` = stock after AAAA20 (the last year too: it is a full year,
    so its ``siguen`` is the stock after the last projected semester): entries and exits of the year balance exactly and ``siguen`` of a year
    is ``previo`` of the next."""
    j = ejecutar(api, esc([palanca(valor=20.0)], vista={"tipo": "facultad", "valores": ["Ingenieria"]}, horizonte=5)).json()
    p = estado["paquetes"]["v1"]
    n, slots = p.motor.stock.shape
    semestres = 11
    ingresos = np.tile(p.ingresos_base * 1.2, (6, 1))
    proy = proyectar(p.motor, Ajustes(ingresos=ingresos, mult=np.ones((semestres, n, slots, 5))), semestres, 0, 7, semestral=True)
    stock = proy.semestral["stock"][0][:, [0, 1]].sum(-1)  # programs A and B (Ingenieria)
    egresos = proy.semestral["egresos"][0][:, [0, 1]].sum(-1)
    flujos = j["flujos"]
    assert len(flujos) == 5
    for k, f in enumerate(flujos, start=1):
        entra = f["ingresos"] + f["traslados_entrantes"]
        sale = f["egresos"] + f["cambio_programa"] + f["eliminacion"] + f["dejo_ucn"]
        assert f["previo"] == pytest.approx(stock[2 * k - 1])
        assert f["siguen"] == pytest.approx(stock[2 * k + 1])
        assert f["egresos"] == pytest.approx(egresos[2 * k - 1] + egresos[2 * k])  # AAAA10 + AAAA20
        assert f["previo"] + entra - sale == pytest.approx(f["siguen"])
    assert flujos[-1]["siguen"] == pytest.approx(stock[-1])
    for antes, despues in zip(flujos, flujos[1:]):
        assert antes["siguen"] == pytest.approx(despues["previo"])


def test_cohort_rows_serve_actives_egresses_and_titles(api, estado):
    """Each cohort row serves its expected actives, egresses and titles per year; egresses and titles add up to the scenario's yearly series."""
    j = ejecutar(api, esc([palanca(valor=20.0)])).json()
    filas = j["cohortes"]
    assert filas and all(set(f) == {"cohorte", "activos", "egresos", "titulados"} for f in filas)
    for a in range(1, len(j["anios"])):
        egresos = sum(f["egresos"][a] or 0.0 for f in filas)
        titulados = sum(f["titulados"][a] or 0.0 for f in filas)
        assert egresos == pytest.approx(j["escenario"]["egresos"][a]["esperado"])
        assert titulados == pytest.approx(j["escenario"]["titulados"][a]["esperado"])
    estado["paquetes"]["v1"] = hacer_paquete(prop_titulo=0.5)
    assert all(f["titulados"] is None for f in ejecutar(api, esc(nombre="no medible")).json()["cohortes"])


def test_base_scenario_with_no_levers_has_zero_difference(api):
    j = ejecutar(api, esc()).json()
    for serie, bandas in j["diferencia"].items():
        if bandas is None:
            continue
        for b in bandas:
            assert b["esperado"] == 0 and b["p5"] == 0 and b["p50"] == 0 and b["p95"] == 0, serie
    assert all(v == 0 for v in j["diferencia_pct"]) and all(v == 0 for v in j["acumulado"].values())
    assert j["base"] == j["escenario"]


def test_view_scope_aggregates_only_its_programs(api):
    todo = ejecutar(api, esc()).json()["base"]["matricula_activa"][0]["esperado"]
    una = ejecutar(api, esc(vista={"tipo": "carreras", "valores": ["A"]})).json()["base"]["matricula_activa"][0]["esperado"]
    assert una == pytest.approx(1200.0) and todo == pytest.approx(1200.0 + 1000.0 + 800.0)


def test_conflicting_levers_return_422_with_field(api):
    cuerpo = esc([palanca("vacantes", 5.0, "personas", {"tipo": "carreras", "valores": ["A"]}),
                  palanca("matricula_nueva", 10.0, "porcentaje", {"tipo": "carreras", "valores": ["A"]})])
    r = ejecutar(api, cuerpo)
    assert r.status_code == 422 and r.json()["detail"]["campo"] == "palancas" and "vacantes" in r.json()["detail"]["mensaje"]
    assert ejecutar(api, esc(realizaciones=5000)).json()["detail"]["campo"] == "realizaciones"
    assert api.get("/simulador/quantum/base", params={"tipo": "facultad", "valor": "Nada"}, headers=_h(LECTOR)).status_code == 422


def test_group_absolute_intake_is_described_and_bounded(api):
    """The base describes how many programs a lever reaches in the scope and the per-program bound of the absolute intake lever."""
    j = api.get("/simulador/quantum/base", params={"tipo": "facultad", "valor": "Ingenieria"}, headers=_h(LECTOR)).json()
    d = {p["tipo"]: p for p in j["palancas"]}
    assert d["matricula_nueva"]["carreras"] == 2 and d["matricula_nueva"]["absoluto_maximo"] == pytest.approx(200.0)
    assert d["retencion_primer_anio"]["carreras"] == 2 and d["retencion_primer_anio"]["absoluto_maximo"] is None
    fuera = ejecutar(api, esc([palanca("matricula_nueva", 250.0, "absoluto")]))
    assert fuera.status_code == 422 and fuera.json()["detail"]["campo"] == "palancas" and "«matricula_nueva»" in fuera.json()["detail"]["mensaje"]
    assert guardar(api, esc([palanca("matricula_nueva", -250.0, "absoluto")])).status_code == 422
    dentro = ejecutar(api, esc([palanca("matricula_nueva", 200.0, "absoluto")])).json()
    assert dentro["diferencia"]["ingresos"][1]["esperado"] == pytest.approx(600.0)  # +200 in each of the 3 programs


def test_seed_and_lever_count_are_bounded(api):
    """A seed outside a Postgres bigint or a negative one, and an unbounded lever list, are rejected before any work (422, not 500/503)."""
    for semilla in (-1, 2 ** 63):
        assert ejecutar(api, esc(semilla=semilla)).status_code == 422
        assert guardar(api, esc(semilla=semilla)).status_code == 422
    assert ejecutar(api, esc(semilla=2 ** 63 - 1)).status_code == 200
    assert ejecutar(api, esc([palanca(valor=1.0)] * 51)).status_code == 422


def test_partial_years_are_labeled_with_their_semesters(api):
    """Only the cut year is partial (its AAAA20 semester); every projected year, the last one included, holds both semesters:
    ``periodos_por_anio`` says so, the CSV carries it per row and the served assumptions explain titles before the cut."""
    j = ejecutar(api, esc(horizonte=5)).json()
    assert j["periodos_por_anio"] == [["202620"], ["202710", "202720"], ["202810", "202820"], ["202910", "202920"], ["203010", "203020"],
                                      ["203110", "203120"]]
    assert any("egresos anteriores al corte" in x for x in j["supuestos"])
    medio = [x for x in j["supuestos"] if "medio año" in x]
    assert len(medio) == 1 and "año de corte" in medio[0] and "último año" not in medio[0]
    g = guardar(api, esc()).json()
    texto = api.get(f"/simulador/quantum/escenarios/{g['id']}/exportar", params={"formato": "csv"}, headers=_h(LECTOR)).text
    filas = list(csv.DictReader(io.StringIO(chr(10).join(x for x in texto.splitlines() if not x.startswith("#")))))
    periodo = {(f["anio"], f["indicador"]): f["periodos"] for f in filas}
    assert periodo[("2026", "egresos")] == "202620" and periodo[("2027", "egresos")] == "202710+202720"
    assert periodo[("2031", "egresos")] == "203110+203120" and periodo[("2026", "matricula_activa")] == "202610"
    assert periodo[("2031", "matricula_activa")] == "203110"


def test_vacancy_lever_uses_the_d131_steps(api):
    ok = ejecutar(api, esc([palanca("vacantes", 5.0, "personas", {"tipo": "carreras", "valores": ["A"]})]))
    assert ok.status_code == 200 and ok.json()["diferencia"]["ingresos"][1]["esperado"] == pytest.approx(4.0)  # +5 vacancies, 1 already unfilled
    assert ejecutar(api, esc([palanca("vacantes", 10.0, "personas", {"tipo": "carreras", "valores": ["A"]})])).status_code == 422


def test_vacancy_lever_on_broad_scope_saves_a_snapshot_of_the_programs_that_move(api, estado):
    estado["vacantes"]["programas"].append({"cod_programa": "B", "tramos": [{"delta": 5, "n": 90.0, "vacantes_sin_llenar": 2.0}]})
    vac = palanca("vacantes", 5.0, "personas", {"tipo": "facultad", "valores": ["Ingenieria"]})
    g = guardar(api, esc([vac])).json()
    assert g["vacantes_d131"] == {"A": [{"delta": 5.0, "vacantes_sin_llenar": 1.0}], "B": [{"delta": 5.0, "vacantes_sin_llenar": 2.0}]}
    ucn = palanca("vacantes", 5.0, "personas")
    g2 = guardar(api, esc([ucn])).json()
    assert sorted(g2["vacantes_d131"]) == ["A", "B"]
    r = api.get(f"/simulador/quantum/escenarios/{g2['id']}/ejecutar", headers=_h(LECTOR)).json()
    assert r["avisos"].count("vacantes_omitida:C") == 1 and r["diferencia"]["ingresos"][1]["esperado"] == pytest.approx(4.0 + 3.0)
    base = api.get("/simulador/quantum/base", params={"tipo": "ucn", "valor": ""}, headers=_h(LECTOR)).json()
    assert next(p for p in base["palancas"] if p["tipo"] == "vacantes")["pasos_alcance"] == [0.0, 5.0]


def _vacantes_a(sin_llenar=1.0, con_tramo=True) -> dict:
    tramos = [{"delta": 0, "n": 100.0, "vacantes_sin_llenar": 0.0}]
    if con_tramo:
        tramos.append({"delta": 5, "n": 104.0, "vacantes_sin_llenar": sin_llenar, "perfil": {"tipo_colegio": {"x": 1.0}}})
    return {"meta": {}, "programas": [{"cod_programa": "A", "tramos": tramos}]}


def test_saved_vacancy_scenario_runs_on_its_d131_snapshot(api, estado):
    """A saved scenario stores the D131 steps it used and runs on them after the mart is re-exported (DELETE + INSERT, no versions)."""
    vac = palanca("vacantes", 5.0, "personas", {"tipo": "carreras", "valores": ["A"]})
    g = guardar(api, esc([vac])).json()
    assert g["vacantes_d131"] == {"A": [{"delta": 5.0, "vacantes_sin_llenar": 1.0}]}
    url = f"/simulador/quantum/escenarios/{g['id']}"
    antes = api.get(url + "/ejecutar", headers=_h(LECTOR)).json()
    estado["vacantes"] = _vacantes_a(sin_llenar=3.0)
    despues = api.get(url + "/ejecutar", headers=_h(LECTOR)).json()
    assert despues["diferencia"]["ingresos"][1]["esperado"] == pytest.approx(4.0) and despues["huella_d131"] == antes["huella_d131"]
    assert "vacantes_d131_vigente" not in despues["avisos"]
    estado["vacantes"] = _vacantes_a(con_tramo=False)
    assert api.get(url + "/ejecutar", headers=_h(LECTOR)).status_code == 200
    exportado = api.get(url + "/exportar", params={"formato": "json"}, headers=_h(LECTOR)).json()
    assert exportado["vacantes_d131"] == g["vacantes_d131"] and exportado["resultado"]["huella_d131"] == antes["huella_d131"]
    csv_ = api.get(url + "/exportar", params={"formato": "csv"}, headers=_h(LECTOR)).text
    assert f"huella_d131: {antes['huella_d131']}" in csv_
    # editing keeps the stored steps of the levers it still has
    editado = api.put(url, json=esc([vac], nombre="Editado"), headers=_h(LECTOR))
    assert editado.status_code == 200 and editado.json()["vacantes_d131"] == g["vacantes_d131"]


def test_ad_hoc_fingerprint_follows_the_d131_inputs_used(api, estado, repo_esc):
    vac = palanca("vacantes", 5.0, "personas", {"tipo": "carreras", "valores": ["A"]})
    a = ejecutar(api, esc([vac])).json()
    estado["vacantes"] = _vacantes_a(sin_llenar=2.0)
    b = ejecutar(api, esc([vac])).json()
    assert a["huella_d131"] != b["huella_d131"] and repo_esc.auditoria[0][1] != repo_esc.auditoria[1][1]
    assert b["diferencia"]["ingresos"][1]["esperado"] == pytest.approx(3.0)
    sin_a = ejecutar(api, esc()).json()["huella_d131"]
    estado["vacantes"] = _vacantes_a(sin_llenar=4.0)
    assert ejecutar(api, esc()).json()["huella_d131"] == sin_a  # no vacancy lever: the D131 mart is not an input


def test_legacy_saved_scenario_without_snapshot_uses_live_d131_with_notice(api, estado, repo_esc):
    vac = palanca("vacantes", 5.0, "personas", {"tipo": "carreras", "valores": ["A"]})
    g = repo_esc.crear(escenarios.Escenario.model_validate(esc([vac])), LECTOR, "v1", VERSION_MOTOR)
    estado["vacantes"] = _vacantes_a(sin_llenar=2.0)
    r = api.get(f"/simulador/quantum/escenarios/{g.id}/ejecutar", headers=_h(LECTOR)).json()
    assert "vacantes_d131_vigente" in r["avisos"] and r["diferencia"]["ingresos"][1]["esperado"] == pytest.approx(3.0)
    sin = repo_esc.crear(escenarios.Escenario.model_validate(esc()), LECTOR, "v1", VERSION_MOTOR)
    assert "vacantes_d131_vigente" not in api.get(f"/simulador/quantum/escenarios/{sin.id}/ejecutar", headers=_h(LECTOR)).json()["avisos"]


def test_saved_scenario_serves_its_stored_engine_version_and_runs_on_the_current_one(api, repo_esc):
    """A scenario saved with an earlier engine keeps its stored ``version_motor`` in the list and the detail (the page compares it with the
    result's to warn that the figures may differ); running it uses the current engine and never rewrites the stored value."""
    g = repo_esc.crear(escenarios.Escenario.model_validate(esc()), LECTOR, "v1", "1.1.0")
    assert VERSION_MOTOR != "1.1.0"
    lista = api.get("/simulador/quantum/escenarios", headers=_h(LECTOR)).json()
    assert [x["version_motor"] for x in lista if x["id"] == str(g.id)] == ["1.1.0"]
    r = api.get(f"/simulador/quantum/escenarios/{g.id}/ejecutar", headers=_h(LECTOR)).json()
    assert r["version_motor"] == VERSION_MOTOR
    assert api.get(f"/simulador/quantum/escenarios/{g.id}", headers=_h(LECTOR)).json()["version_motor"] == "1.1.0"


def test_unknown_data_version_answers_404(api, estado):
    estado["paquetes"].clear()
    assert ejecutar(api, esc()).status_code == 404


# --------------------------------------------------------------------------- #
# Avisos
# --------------------------------------------------------------------------- #
def test_titulados_null_when_not_measurable(api, estado):
    estado["paquetes"]["v1"] = hacer_paquete(prop_titulo=0.5)
    j = ejecutar(api, esc()).json()
    assert j["titulacion_medible"] is False and "titulacion_no_medible" in j["avisos"]
    assert j["base"]["titulados"] is None and j["escenario"]["titulados"] is None and j["diferencia"]["titulados"] is None
    assert "titulados" not in j["acumulado"]
    estado["paquetes"]["v1"] = hacer_paquete(prop_titulo=0.8)
    j = ejecutar(api, esc()).json()
    assert j["titulacion_medible"] is True and "titulacion_no_medible" not in j["avisos"] and len(j["base"]["titulados"]) == 6


def test_widened_range_and_extrapolation_are_flagged(api, estado):
    estado["backtest"] = backtest_falso(cobertura=0.5, medidos=(1, 2, 3), gana=False)
    j = ejecutar(api, esc()).json()
    assert j["rango"] == "ensanchado_backtest" and {"ensanchado_backtest", "extrapolado"} <= set(j["avisos"]) and j["aviso_validacion"] is True
    bandas = j["base"]["matricula_activa"]
    assert bandas[0]["extrapolado"] is False and bandas[1]["extrapolado"] is False and bandas[4]["extrapolado"] is True
    estado["backtest"] = backtest_falso()
    assert ejecutar(api, esc()).json()["rango"] == "monte_carlo"


def test_each_series_is_widened_with_its_own_backtest_error(api, estado):
    """Flows are widened with their own backtest scale (exits: the ``salidas`` scale on each exit series); ``rangos`` says, per series, whether
    the band was widened, is a validated Monte Carlo band or is Monte Carlo only (not validated: entrants, incoming transfers, titles)."""
    estado["backtest"] = backtest_falso(cobertura=0.9, cobertura_flujos=0.5)
    ancho = lambda b: b["p95"] - b["p5"]
    j = ejecutar(api, esc()).json()
    estado["backtest"] = backtest_falso(cobertura=0.9, cobertura_flujos=0.9)
    sin = ejecutar(api, esc(semilla=7, nombre="otra")).json()
    assert j["rangos"] == {"matricula_activa": "monte_carlo", "egresos": "ensanchado_backtest", "cambio_programa": "ensanchado_backtest",
                           "eliminacion": "ensanchado_backtest", "dejo_ucn": "ensanchado_backtest", "ingresos": "solo_monte_carlo",
                           "traslados_entrantes": "solo_monte_carlo", "titulados": "solo_monte_carlo"}
    assert j["rango"] == "ensanchado_backtest" and "ensanchado_backtest" in j["avisos"]
    for s in ("egresos", "cambio_programa", "eliminacion", "dejo_ucn"):
        b, s0 = j["base"][s][1], sin["base"][s][1]
        assert ancho(b) == pytest.approx(ancho(s0) + 2 * 1.96 * 0.2 * b["esperado"], rel=1e-6) or b["p5"] == 0.0, s
        assert b["esperado"] == s0["esperado"]
    for s in ("matricula_activa", "ingresos", "traslados_entrantes", "titulados"):
        assert j["base"][s] == sin["base"][s], s
    assert sin["rangos"]["egresos"] == "monte_carlo" and sin["rango"] == "monte_carlo"
    assert any("titulados" in x.lower() and "monte carlo" in x.lower() for x in j["supuestos"])


def test_effect_levers_carry_their_assumption_notice(api):
    j = ejecutar(api, esc([palanca("retencion_primer_anio", 3.0, "pp")])).json()
    assert "supuesto_efecto" in j["avisos"] and any("supuesto" in s.lower() for s in j["supuestos"])


# --------------------------------------------------------------------------- #
# Saved scenarios
# --------------------------------------------------------------------------- #
def test_saved_scenario_runs_on_its_own_data_version(api, estado):
    g = guardar(api, esc([palanca()])).json()
    assert g["version_datos"] == "v1" and g["version_motor"] == VERSION_MOTOR and g["autor_correo"] == LECTOR
    estado["vigente"] = "v2"
    guardado = api.get(f"/simulador/quantum/escenarios/{g['id']}/ejecutar", headers=_h(OTRO)).json()
    assert guardado["version_datos"] == "v1" and guardado["version_vigente"] is False
    nuevo = ejecutar(api, esc([palanca()])).json()
    assert nuevo["version_datos"] == "v2" and nuevo["version_vigente"] is True
    assert guardado["base"]["ingresos"][1]["esperado"] != nuevo["base"]["ingresos"][1]["esperado"]


def test_save_validates_and_lists(api):
    assert guardar(api, esc(realizaciones=5000)).status_code == 422
    a = guardar(api, esc(nombre="Uno")).json()
    guardar(api, esc(nombre="Dos"), email=OTRO)
    nombres = {x["nombre"] for x in api.get("/simulador/quantum/escenarios", headers=_h(LECTOR)).json()}
    assert nombres == {"Uno", "Dos"}
    assert api.get(f"/simulador/quantum/escenarios/{a['id']}", headers=_h(OTRO)).json()["escenario"]["nombre"] == "Uno"
    assert api.get(f"/simulador/quantum/escenarios/{uuid.uuid4()}", headers=_h(OTRO)).status_code == 404


def test_only_author_or_admin_edits_and_archives(api):
    g = guardar(api, esc(nombre="Mio")).json()
    url = f"/simulador/quantum/escenarios/{g['id']}"
    assert api.put(url, json=esc(nombre="Ajeno"), headers=_h(OTRO)).status_code == 403
    assert api.post(url + "/archivar", headers=_h(OTRO)).status_code == 403
    nuevo = api.put(url, json=esc(nombre="Editado", semilla=9), headers=_h(LECTOR))
    assert nuevo.status_code == 200 and nuevo.json()["nombre"] == "Editado" and nuevo.json()["escenario"]["semilla"] == 9
    assert nuevo.json()["version_datos"] == "v1"
    assert api.put(url, json=esc(realizaciones=5000), headers=_h(LECTOR)).status_code == 422
    assert api.post(url + "/archivar", headers=_h(ADMIN)).status_code == 204
    assert api.get(url, headers=_h(OTRO)).status_code == 404 and api.get(url, headers=_h(LECTOR)).status_code == 200


def test_duplicate_has_caller_as_author_current_versions_and_origin(api, estado):
    g = guardar(api, esc(nombre="Plan", palancas=[palanca()]), email=LECTOR).json()
    estado["vigente"] = "v2"
    r = api.post(f"/simulador/quantum/escenarios/{g['id']}/duplicar", headers=_h("Otro@UCN.cl"))
    assert r.status_code == 201
    c = r.json()
    assert c["id"] != g["id"] and c["nombre"] == "Plan (copia)" and c["autor_correo"] == OTRO
    assert c["version_datos"] == "v2" and c["version_motor"] == VERSION_MOTOR and c["origen_id"] == g["id"]
    assert c["escenario"]["palancas"] == g["escenario"]["palancas"]
    largo = guardar(api, esc(nombre="x" * 120)).json()
    assert len(api.post(f"/simulador/quantum/escenarios/{largo['id']}/duplicar", headers=_h(LECTOR)).json()["nombre"]) <= 120
    assert api.post(f"/simulador/quantum/escenarios/{uuid.uuid4()}/duplicar", headers=_h(LECTOR)).status_code == 404


# --------------------------------------------------------------------------- #
# Exports
# --------------------------------------------------------------------------- #
def test_reproducible_json_export_is_bytewise_identical(api):
    g = guardar(api, esc([palanca()])).json()
    url = f"/simulador/quantum/escenarios/{g['id']}/exportar"
    a, b = api.get(url, params={"formato": "json"}, headers=_h(LECTOR)), api.get(url, params={"formato": "json"}, headers=_h(OTRO))
    assert a.status_code == 200 and a.content == b.content
    j = a.json()
    assert j["escenario"]["nombre"] == "Prueba" and j["semilla"] == 7
    assert j["versiones"] == {"datos": "v1", "motor": VERSION_MOTOR} and j["resultado"]["version_datos"] == "v1"


def test_json_export_does_not_change_when_the_current_version_changes(api, estado):
    g = guardar(api, esc([palanca()])).json()
    url = f"/simulador/quantum/escenarios/{g['id']}/exportar"
    antes = api.get(url, params={"formato": "json"}, headers=_h(LECTOR))
    estado["vigente"] = "v2"
    despues = api.get(url, params={"formato": "json"}, headers=_h(LECTOR))
    assert antes.content == despues.content and "version_vigente" not in antes.text
    assert api.get(f"/simulador/quantum/escenarios/{g['id']}/ejecutar", headers=_h(LECTOR)).json()["version_vigente"] is False


def test_csv_export_has_header_with_versions_and_seed(api):
    g = guardar(api, esc([palanca()], nombre="Plan\nmalicioso")).json()
    r = api.get(f"/simulador/quantum/escenarios/{g['id']}/exportar", params={"formato": "csv"}, headers=_h(LECTOR))
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv") and "attachment" in r.headers["content-disposition"]
    lineas = r.text.splitlines()
    cabecera = [x for x in lineas if x.startswith("#")]
    texto = "\n".join(cabecera)
    assert "escenario: Plan malicioso" in texto and "version_datos: v1" in texto and f"version_motor: {VERSION_MOTOR}" in texto
    assert "semilla: 7" in texto and "fecha_ejecucion:" in texto
    filas = list(csv.DictReader(io.StringIO("\n".join(x for x in lineas if not x.startswith("#")))))
    assert list(filas[0]) == ["anio", "indicador", "base_esperado", "base_p5", "base_p95", "escenario_esperado", "escenario_p5",
                              "escenario_p95", "diferencia", "rango", "periodos"]
    assert {f["rango"] for f in filas if f["indicador"] == "titulados"} == {"solo_monte_carlo"}
    assert {f["indicador"] for f in filas} >= {"matricula_activa", "ingresos", "egresos"} and {int(f["anio"]) for f in filas} == set(range(2026, 2032))
    assert api.get(f"/simulador/quantum/escenarios/{g['id']}/exportar", params={"formato": "xml"}, headers=_h(LECTOR)).status_code == 422


# --------------------------------------------------------------------------- #
# Audit: fail closed
# --------------------------------------------------------------------------- #
def test_every_execution_is_audited_with_the_fingerprint(api, repo_esc):
    ejecutar(api, esc(), email="Lector@UCN.cl")
    g = guardar(api, esc()).json()
    api.get(f"/simulador/quantum/escenarios/{g['id']}/ejecutar", headers=_h(OTRO))
    (c1, h1, v1, id1), (c2, h2, v2, id2) = repo_esc.auditoria
    assert (c1, v1, id1) == (LECTOR, "v1", None) and (c2, v2, str(id2)) == (OTRO, "v1", g["id"]) and len(h1) == 64 and h1 == h2


def test_audit_failure_returns_503_and_no_result(api, repo_esc):
    repo_esc.fallar_auditoria = True
    r = ejecutar(api, esc([palanca()]))
    assert r.status_code == 503 and "matricula_activa" not in r.text and set(r.json()) == {"detail"}
    g = repo_esc.crear(escenarios.Escenario.model_validate(esc()), LECTOR, "v1", VERSION_MOTOR)
    for ruta in (f"/ejecutar", f"/exportar?formato=json", f"/exportar?formato=csv"):
        r = api.get(f"/simulador/quantum/escenarios/{g.id}{ruta}", headers=_h(LECTOR))
        assert r.status_code == 503 and "matricula_activa" not in r.text


def test_run_abandoned_by_the_client_is_not_delivered_nor_audited(api, repo_esc, monkeypatch):
    """A request whose client already closed the connection is dropped before computing (and before auditing)."""
    real = simulador_router._cliente_se_fue
    monkeypatch.setattr(simulador_router, "_cliente_se_fue", lambda request: True)
    r = ejecutar(api, esc([palanca()]))
    assert r.status_code == 499 and "matricula_activa" not in r.text and repo_esc.auditoria == []
    g = repo_esc.crear(escenarios.Escenario.model_validate(esc()), LECTOR, "v1", VERSION_MOTOR)
    assert api.get(f"/simulador/quantum/escenarios/{g.id}/ejecutar", headers=_h(LECTOR)).status_code == 499 and repo_esc.auditoria == []
    assert real(object()) is False  # any doubt: the client is still there


def test_missing_repository_answers_503(api):
    escenarios.configure(escenarios.EscenariosDenegado("sin base"))
    assert api.get("/simulador/quantum/escenarios", headers=_h(LECTOR)).status_code == 503
    assert ejecutar(api, esc()).status_code == 503


# --------------------------------------------------------------------------- #
# Base, validation, disclosure
# --------------------------------------------------------------------------- #
def test_base_describes_scope_history_and_levers(api):
    j = api.get("/simulador/quantum/base", params={"tipo": "carreras", "valor": "A,B"}, headers=_h(LECTOR)).json()
    assert j["version_datos"] == "v1" and j["horizontes"] == [1, 3, 5, 10, 15]
    assert {c["cod_programa"] for c in j["catalogo"]} == {"A", "B", "C"}
    assert {p["tipo"] for p in j["palancas"]} == {"matricula_nueva", "vacantes", "retencion_primer_anio", "salida_posterior", "egreso_oportuno", "titulacion"}
    assert [h["anio"] for h in j["historico"]] == [2022, 2023, 2024, 2025, 2026] and j["historico"][0]["matricula_activa"] == 2000.0
    assert j["oficial"] == [{"anio": 2022, "matricula_oficial": 1100, "programas": 1, "completo": False}] and j["interrupcion_pct"] == pytest.approx(3.0, abs=1.0)
    ucn = api.get("/simulador/quantum/base", headers=_h(LECTOR)).json()
    assert ucn["historico"][0]["matricula_activa"] == 3000.0


def test_validation_endpoint_serves_the_gate_for_the_current_version(api, estado):
    j = api.get("/simulador/quantum/validacion", headers=_h(LECTOR)).json()
    assert j["version_datos"] == "v1" and j["aviso_validacion"] is False and j["gana_a_persistencia"] is True
    assert j["cobertura_ucn"]["1"] == 0.9
    estado["backtest"] = backtest_falso(gana=False)
    assert api.get("/simulador/quantum/validacion", headers=_h(LECTOR)).json()["aviso_validacion"] is True


def _claves(x):
    if isinstance(x, dict):
        for k, v in x.items():
            yield k
            yield from _claves(v)
    elif isinstance(x, list):
        for v in x:
            yield from _claves(v)


def test_no_stock_by_program_and_slot_in_any_response(api):
    g = guardar(api, esc([palanca()])).json()
    base = f"/simulador/quantum/escenarios/{g['id']}"
    respuestas = [ejecutar(api, esc([palanca()])), api.get("/simulador/quantum/base", headers=_h(LECTOR)),
                  api.get("/simulador/quantum/validacion", headers=_h(LECTOR)), api.get("/simulador/quantum/escenarios", headers=_h(LECTOR)),
                  api.get(base, headers=_h(LECTOR)), api.get(base + "/ejecutar", headers=_h(LECTOR)),
                  api.get(base + "/exportar", params={"formato": "json"}, headers=_h(LECTOR))]
    for r in respuestas:
        assert r.status_code == 200, r.url
        assert not {"j", "stock", "alfa", "stock_inicial", "destinos"} & set(_claves(r.json())), r.url


def test_response_fields_are_allowlisted(api):
    g = guardar(api, esc()).json()
    textos = [ejecutar(api, esc()).text, api.get("/simulador/quantum/base", headers=_h(LECTOR)).text,
              api.get(f"/simulador/quantum/escenarios/{g['id']}/ejecutar", headers=_h(LECTOR)).text,
              api.get(f"/simulador/quantum/escenarios/{g['id']}/exportar", params={"formato": "csv"}, headers=_h(LECTOR)).text,
              api.get(f"/simulador/quantum/escenarios/{g['id']}/exportar", params={"formato": "json"}, headers=_h(LECTOR)).text]
    for t in textos:
        for prohibido in ("NO-DEBE-SALIR", "persona_key", "secreto", "rut", "alfa"):
            assert prohibido not in t, prohibido


def test_history_is_served_from_2022_only(api, estado):
    for filas in estado["paquetes"]["v1"].serie.values():
        filas.insert(0, {"anio": 2016, "matricula_activa": 1.0})  # a package that still held earlier years
    j = api.get("/simulador/quantum/base", headers=_h(LECTOR)).json()
    assert min(h["anio"] for h in j["historico"]) >= 2022


# --------------------------------------------------------------------------- #
# Revenue layer (finanzas)
# --------------------------------------------------------------------------- #
PAGADORES = modulo_finanzas.PAGADORES


def _pagos(**montos) -> dict:
    return {p: float(montos.get(p, 0.0)) for p in PAGADORES}


def _doc_programa(cod, facultad, n=100, n_con=40, canario=False) -> dict:
    con = _pagos(gratuidad=3_000_000, gratuidad_ucn=900_000, saldo=100_000)
    sin = _pagos(cae=1_000_000, fscu=300_000, becas_externas=20_000, otros_beneficios=100_000, becas_internas=150_000, posicionamiento=100_000,
                 decil=50_000, saldo=2_300_000)
    anio = {"anio": 2024, "n": n, "n_con": n_con, "n_sin": n - n_con, "prop_gratuidad": n_con / n, "prop_cae": 0.2, "prop_fscu": 0.1,
            "con_gratuidad": con, "sin_gratuidad": sin, "arancel_con": sum(con.values()), "arancel_sin": sum(sin.values()),
            "fuente_con": "programa", "fuente_sin": "programa"}
    if canario:
        anio["secreto"] = "NO-DEBE-SALIR"
        anio["persona_key"] = "NO-DEBE-SALIR"
    return {"cod_programa": cod, "facultad": facultad, "anios": [anio], **({"secreto": "NO-DEBE-SALIR"} if canario else {})}


def hacer_finanzas(paquete, codigos=("A", "B", "C"), version="f1", canario=False):
    docs = [_doc_programa(c, f, canario=canario) for c, f in (("A", "Ingenieria"), ("B", "Ingenieria"), ("C", "Ciencias")) if c in codigos]
    meta = {"version_datos": version, "anio_base": 2024, "totales": {"2024": {"n": 300, "arancel": 1.0, **({"secreto": "NO-DEBE-SALIR"} if canario else {})}}}
    if canario:
        meta["secreto"] = "NO-DEBE-SALIR"
    return modulo_finanzas.alinear(docs, meta, paquete.motor)


@pytest.fixture()
def con_finanzas(estado):
    estado["finanzas"] = hacer_finanzas(estado["paquetes"]["v1"])
    return estado


def test_ejecutar_without_finanzas_returns_null_block(api):
    j = ejecutar(api, esc([palanca()])).json()
    assert j["finanzas"] is None
    assert not [a for a in j["avisos"] if a.startswith(("finanzas", "cobertura", "contable"))]


@pytest.mark.parametrize("tipo,valor,unidad", [("arancel", 10.0, "porcentaje"), ("cobertura_gratuidad", 5.0, "pp"), ("becas_propias", 10.0, "porcentaje")])
def test_finance_lever_without_data_is_422(api, tipo, valor, unidad):
    r = ejecutar(api, esc([palanca(tipo, valor, unidad)]))
    assert r.status_code == 422 and r.json()["detail"]["campo"] == "palancas"
    assert "No hay datos de ingresos cargados" in r.json()["detail"]["mensaje"]
    assert guardar(api, esc([palanca(tipo, valor, unidad)])).status_code == 422


def test_finance_lever_validates_unit_and_range(api, con_finanzas):
    assert ejecutar(api, esc([palanca("arancel", 31.0, "porcentaje")])).status_code == 422
    assert ejecutar(api, esc([palanca("arancel", 10.0, "pp")])).status_code == 422
    assert ejecutar(api, esc([palanca("cobertura_gratuidad", 5.0, "porcentaje")])).status_code == 422
    assert ejecutar(api, esc([palanca("becas_propias", -51.0, "porcentaje")])).status_code == 422
    assert ejecutar(api, esc([palanca("arancel", 30.0, "porcentaje")])).status_code == 200


def test_base_offers_finance_levers_only_with_data(api, estado):
    sin = api.get("/simulador/quantum/base", headers=_h(LECTOR)).json()
    assert sin["finanzas_disponible"] is False and not {"arancel", "cobertura_gratuidad", "becas_propias"} & {p["tipo"] for p in sin["palancas"]}
    estado["finanzas"] = hacer_finanzas(estado["paquetes"]["v1"])
    con = api.get("/simulador/quantum/base", headers=_h(LECTOR)).json()
    assert con["finanzas_disponible"] is True
    por_tipo = {p["tipo"]: p for p in con["palancas"]}
    assert por_tipo["arancel"]["unidades"] == ["porcentaje"] and (por_tipo["arancel"]["minimo"], por_tipo["arancel"]["maximo"]) == (-30.0, 30.0)
    assert por_tipo["cobertura_gratuidad"]["unidades"] == ["pp"] and por_tipo["cobertura_gratuidad"]["maximo"] == 20.0
    assert por_tipo["becas_propias"]["unidades"] == ["porcentaje"] and por_tipo["becas_propias"]["minimo"] == -50.0
    assert not any(por_tipo[t]["supuesto_efecto"] for t in ("arancel", "cobertura_gratuidad", "becas_propias"))


def test_finanzas_block_matches_the_stock_times_the_amounts(api, con_finanzas):
    j = ejecutar(api, esc()).json()
    f = j["finanzas"]
    assert f["version_finanzas"] == "f1" and f["anio_base"] == 2024 and "Monto facturado, no recaudado" in f["nota"] and "2024" in f["nota"]
    ingreso_por_alumno = 3_000_000 * 0.4 + 0 + 100_000 * 0.4 + 0.6 * (1_000_000 + 300_000 + 20_000 + 100_000 + 2_300_000) + 0.6 * 0.0
    assert ingreso_por_alumno == pytest.approx(0.4 * 3_100_000 + 0.6 * 3_720_000)
    matricula = [b["esperado"] for b in j["base"]["matricula_activa"]]
    assert [b["esperado"] for b in f["ingreso_base"]] == pytest.approx([m * ingreso_por_alumno for m in matricula])
    assert [p["pagador"] for p in f["por_pagador"]] == list(PAGADORES) and [p["tipo"] for p in f["por_pagador"]][:6] == ["ingreso"] * 6
    assert f["rango"] == "solo_monte_carlo" and all(b["p5"] <= b["p50"] <= b["p95"] for b in f["ingreso_base"])
    assert f["conciliacion"]["total_reconstruido_anio_base"] == pytest.approx(300 * ingreso_por_alumno)
    total_pagadores = [sum(p["base"][i] for p in f["por_pagador"] if p["tipo"] == "ingreso") for i in range(6)]
    assert total_pagadores == pytest.approx([b["esperado"] for b in f["ingreso_base"]])


def test_arancel_lever_changes_income_not_stock(api, con_finanzas):
    j = ejecutar(api, esc([palanca("arancel", 10.0, "porcentaje")])).json()
    assert j["base"]["matricula_activa"] == j["escenario"]["matricula_activa"] and j["base"] == j["escenario"]
    f = j["finanzas"]
    assert f["ingreso_diferencia"][0]["esperado"] == 0 and f["ingreso_diferencia"][-1]["esperado"] > 0
    assert f["ingreso_diferencia"][-1]["p5"] > 0
    assert f["no_percibido_escenario"][-1] > f["no_percibido_base"][-1]
    assert "contable_sin_efecto_matricula" in j["avisos"] and any("reglas contables" in t for t in j["supuestos"])


def test_scenario_minus_base_is_zero_without_finance_levers_or_stock_change(api, con_finanzas):
    f = ejecutar(api, esc()).json()["finanzas"]
    for b in f["ingreso_diferencia"]:
        assert b["esperado"] == b["p5"] == b["p50"] == b["p95"] == 0
    assert f["ingreso_base"] == f["ingreso_escenario"]
    assert all(p["base"] == p["escenario"] for p in f["por_pagador"])


def test_stock_levers_move_income_through_the_stock(api, con_finanzas):
    f = ejecutar(api, esc([palanca(valor=20.0)])).json()["finanzas"]
    assert f["ingreso_diferencia"][-1]["esperado"] > 0


def test_scope_total_equals_sum_of_programs(api, con_finanzas):
    for vista in ({"tipo": "ucn", "valores": []}, {"tipo": "facultad", "valores": ["Ingenieria"]}, {"tipo": "carreras", "valores": ["A", "C"]}):
        f = ejecutar(api, esc([palanca("arancel", 10.0, "porcentaje")], vista=vista)).json()["finanzas"]
        carreras = [u for u in f["unidades"] if u["tipo"] == "carrera"]
        for campo, banda in (("base", "ingreso_base"), ("escenario", "ingreso_escenario")):
            assert sum(u[campo] for u in carreras) == pytest.approx(f[banda][-1]["esperado"]), (vista, campo)
            assert sum(u[campo] for u in f["unidades"] if u["tipo"] == "facultad") == pytest.approx(f[banda][-1]["esperado"])
    una = ejecutar(api, esc(vista={"tipo": "carreras", "valores": ["A"]})).json()["finanzas"]
    assert [u["codigo"] for u in una["unidades"] if u["tipo"] == "carrera"] == ["A"]
    assert una["unidades"][-1]["nombre"] == "Carrera A"


def test_scope_bands_come_from_summing_realizations_not_percentiles(api, con_finanzas):
    j = ejecutar(api, esc(vista={"tipo": "ucn", "valores": []}, realizaciones=60)).json()
    f = j["finanzas"]
    ancho_ingreso = (f["ingreso_base"][-1]["p95"] - f["ingreso_base"][-1]["p5"]) / f["ingreso_base"][-1]["esperado"]
    ancho_stock = (j["base"]["matricula_activa"][-1]["p95"] - j["base"]["matricula_activa"][-1]["p5"]) / j["base"]["matricula_activa"][-1]["esperado"]
    assert ancho_ingreso == pytest.approx(ancho_stock, rel=0.25)  # same realizations, so the same relative spread


def test_with_zero_realizations_every_band_value_is_equal(estado):
    paquete = estado["paquetes"]["v1"]
    fin = hacer_finanzas(paquete)
    e = servicio.Escenario.model_validate(esc([palanca("arancel", 10.0, "porcentaje")], realizaciones=1))
    n, slots = paquete.motor.stock.shape
    ajustes = Ajustes(ingresos=np.tile(paquete.ingresos_base, (6, 1)), mult=np.ones((11, n, slots, 5)))
    proy = proyectar(paquete.motor, ajustes, 11, 0, 7)
    f, _ = servicio._finanzas(e, paquete.motor, paquete, fin, proy, proy, np.arange(n), proy.anios)
    for banda in f.ingreso_base + f.ingreso_escenario + f.ingreso_diferencia:
        assert banda.esperado == banda.p5 == banda.p50 == banda.p95


def test_missing_program_notice_goes_to_avisos_only_for_programs_in_the_view(api, estado):
    estado["finanzas"] = hacer_finanzas(estado["paquetes"]["v1"], codigos=("A", "B"))
    j = ejecutar(api, esc()).json()
    assert "finanzas_sin_datos:C" in j["avisos"]
    assert j["finanzas"]["unidades"] and sum(u["base"] for u in j["finanzas"]["unidades"] if u["tipo"] == "carrera") > 0
    assert "finanzas_sin_datos:C" not in ejecutar(api, esc(vista={"tipo": "carreras", "valores": ["A"]})).json()["avisos"]


def _finanzas_directo(estado, codigos, anular=()):
    """Runs ``servicio._finanzas`` over every program with the expectation stock of the programs in ``anular`` zeroed (closed programs)."""
    paquete = estado["paquetes"]["v1"]
    fin = hacer_finanzas(paquete, codigos=codigos)
    e = servicio.Escenario.model_validate(esc(realizaciones=1))
    n, slots = paquete.motor.stock.shape
    ajustes = Ajustes(ingresos=np.tile(paquete.ingresos_base, (6, 1)), mult=np.ones((11, n, slots, 5)))
    proy = proyectar(paquete.motor, ajustes, 11, 0, 7)
    for cod in anular:
        proy.matricula_activa[..., paquete.motor.programas.index(cod)] = 0.0
    return servicio._finanzas(e, paquete.motor, paquete, fin, proy, proy, np.arange(n), proy.anios)


def test_missing_program_notice_skips_programs_without_projected_enrollment(estado):
    f, avisos = _finanzas_directo(estado, codigos=("A",), anular=("B",))
    assert avisos == ["finanzas_sin_datos:C"]  # B is also missing from the data, but it has no projected students
    f_todos, avisos_todos = _finanzas_directo(estado, codigos=("A",))
    assert sorted(avisos_todos) == ["finanzas_sin_datos:B", "finanzas_sin_datos:C"]


def test_weight_of_borrowed_amounts_is_the_flagged_share_of_the_last_year_base_revenue(estado):
    f, avisos = _finanzas_directo(estado, codigos=("A", "B"), anular=())
    carreras = {u.codigo: u.base for u in f.unidades if u.tipo == "carrera"}
    assert avisos == ["finanzas_sin_datos:C"]
    assert f.peso_montos_ajenos == pytest.approx(carreras["C"] / sum(carreras.values())) and 0 < f.peso_montos_ajenos < 1
    f_cerrada, _ = _finanzas_directo(estado, codigos=("A", "B"), anular=("C",))
    assert f_cerrada.peso_montos_ajenos is None


def test_weight_of_borrowed_amounts_is_none_when_nothing_is_flagged(estado):
    f, avisos = _finanzas_directo(estado, codigos=("A", "B", "C"))
    assert avisos == [] and f.peso_montos_ajenos is None


def test_weight_of_borrowed_amounts_is_served(api, estado):
    estado["finanzas"] = hacer_finanzas(estado["paquetes"]["v1"], codigos=("A", "B"))
    f = ejecutar(api, esc()).json()["finanzas"]
    carreras = {u["codigo"]: u["base"] for u in f["unidades"] if u["tipo"] == "carrera"}
    assert f["peso_montos_ajenos"] == pytest.approx(carreras["C"] / sum(carreras.values()))
    estado["finanzas"] = hacer_finanzas(estado["paquetes"]["v1"])
    assert ejecutar(api, esc()).json()["finanzas"]["peso_montos_ajenos"] is None


def test_clipped_coverage_notice_goes_to_avisos(api, estado):
    fin = hacer_finanzas(estado["paquetes"]["v1"])
    fin.prop_gratuidad[2] = 0.95  # program C
    estado["finanzas"] = fin
    lever = palanca("cobertura_gratuidad", 20.0, "pp")
    j = ejecutar(api, esc([lever])).json()
    assert j["avisos"].count("cobertura_recortada:C") == 1 and not any(a.startswith("cobertura_recortada:") and a[-1] in "AB" for a in j["avisos"])
    assert "cobertura_recortada:C" not in ejecutar(api, esc([lever], vista={"tipo": "carreras", "valores": ["A"]})).json()["avisos"]


def test_finanzas_block_has_no_leak_canaries(api, estado):
    estado["finanzas"] = hacer_finanzas(estado["paquetes"]["v1"], canario=True)
    g = guardar(api, esc([palanca("arancel", 10.0, "porcentaje")])).json()
    base = f"/simulador/quantum/escenarios/{g['id']}"
    respuestas = [ejecutar(api, esc([palanca("arancel", 10.0, "porcentaje")])), api.get("/simulador/quantum/base", headers=_h(LECTOR)),
                  api.get(base + "/ejecutar", headers=_h(LECTOR)), api.get(base + "/exportar", params={"formato": "json"}, headers=_h(LECTOR)),
                  api.get(base + "/exportar", params={"formato": "csv"}, headers=_h(LECTOR))]
    for r in respuestas:
        assert r.status_code == 200, r.url
        for prohibido in ("NO-DEBE-SALIR", "persona_key", "secreto", "totales_fuente"):
            assert prohibido not in r.text, (r.url, prohibido)
    assert ejecutar(api, esc()).json()["finanzas"] is not None


def test_huella_changes_with_version_finanzas(api, estado):
    e = servicio.Escenario.model_validate(esc([palanca("arancel", 10.0, "porcentaje")]))
    assert escenarios.huella(e, "v1", "", "f1") != escenarios.huella(e, "v1")
    assert escenarios.huella(e, "v1", "", "f1") != escenarios.huella(e, "v1", "", "f2")
    assert escenarios.huella(e, "v1", "", None) == escenarios.huella(e, "v1")  # no finance data: the fingerprint is the one of before
    estado["finanzas"] = hacer_finanzas(estado["paquetes"]["v1"], version="f1")
    a = ejecutar(api, esc([palanca("arancel", 10.0, "porcentaje")])).json()["finanzas"]["version_finanzas"]
    estado["finanzas"] = hacer_finanzas(estado["paquetes"]["v1"], version="f2")
    assert a == "f1" and ejecutar(api, esc([palanca("arancel", 10.0, "porcentaje")])).json()["finanzas"]["version_finanzas"] == "f2"


def test_csv_export_includes_income_rows(api, con_finanzas):
    g = guardar(api, esc([palanca("arancel", 10.0, "porcentaje")])).json()
    r = api.get(f"/simulador/quantum/escenarios/{g['id']}/exportar", params={"formato": "csv"}, headers=_h(LECTOR))
    filas = list(csv.DictReader(io.StringIO("\n".join(x for x in r.text.splitlines() if not x.startswith("#")))))
    indicadores = {f["indicador"] for f in filas}
    assert {"ingreso_arancel", "ingreso_saldo", "no_percibido_gratuidad_ucn"} <= indicadores
    assert {f["rango"] for f in filas if f["indicador"] == "ingreso_arancel"} == {"solo_monte_carlo"}


def test_saved_scenario_with_finance_levers_runs_with_the_finance_block(api, con_finanzas):
    g = guardar(api, esc([palanca("becas_propias", 20.0, "porcentaje")])).json()
    j = api.get(f"/simulador/quantum/escenarios/{g['id']}/ejecutar", headers=_h(LECTOR)).json()
    assert j["finanzas"] is not None and j["finanzas"]["ingreso_diferencia"][-1]["esperado"] != 0


# --------------------------------------------------------------------------- #
# Radiography of the engine (D135)
# --------------------------------------------------------------------------- #
def test_radiografia_block_shape_allow_list_and_disclosure(api):
    j = ejecutar(api, esc([palanca("retencion_primer_anio", 3.0, "pp")], vista={"tipo": "carreras", "valores": ["A"]})).json()
    r = j["radiografia"]
    assert r["anio_referencia"] == 2031 == j["anios"][-1] and r["desenlaces"] == ["egreso", "cambio_programa", "eliminacion", "dejo_ucn"]
    assert set(r) == {"anio_referencia", "desenlaces", "tamano_cohorte_base", "tamano_cohorte_escenario", "carreras", "carreras_facultad",
                      "duracion_nominal", "filas", "totales", "restan_base", "restan_escenario", "palancas_ingreso", "rango", "avisos", "ingresos",
                      "ingresos_reales_base"}
    assert r["rango"] == "solo_incertidumbre_tasas" and r["duracion_nominal"] == 8.0 and r["carreras"] == 1 and r["carreras_facultad"] == 0
    assert [f["semestre"] for f in r["filas"]] == [1, 2, 3, 4]
    assert set(r["filas"][0]) == {"semestre", "n_riesgo", "pocos_casos", "palancas", "saturada", "tasas_base", "tasas_escenario", "siguen_base",
                                  "siguen_escenario", "siguen_p5", "siguen_p95", "salidas_base", "salidas_escenario"}
    assert [f["n_riesgo"] for f in r["filas"]] == [500] * 4 and not any(f["pocos_casos"] for f in r["filas"])
    assert r["filas"][0]["palancas"] == ["retencion_primer_anio"] and r["filas"][2]["palancas"] == []
    assert r["totales"]["semestres_matriculados"]["escenario"] > r["totales"]["semestres_matriculados"]["base"]
    crudo = str(j)
    assert "NO-DEBE-SALIR" not in crudo
    assert ejecutar(api, esc(vista={"tipo": "ucn", "valores": []})).json()["radiografia"]["duracion_nominal"] is None
    assert r["ingresos"] is None  # no finance mart loaded


def test_revenue_radiography_with_finance_data_follows_the_levers_and_the_scope(api, con_finanzas):
    j = ejecutar(api, esc([palanca("arancel", 10.0, "porcentaje")], vista={"tipo": "carreras", "valores": ["A"]})).json()
    r = j["radiografia"]["ingresos"]
    assert r["unidad"] == "M$ de 2024, facturado" and len(r["filas"]) == len(j["radiografia"]["filas"])
    assert set(r) == {"unidad", "pagadores_ingreso", "pagadores_no_percibido", "filas", "totales", "avisos"}
    sig = [f["siguen_base"] for f in j["radiografia"]["filas"]]
    assert sig == pytest.approx([f["siguen_escenario"] for f in j["radiografia"]["filas"]])  # arancel lever: same people
    tot = r["totales"]
    assert tot["ingreso_total"]["escenario"] > tot["ingreso_total"]["base"] > 0
    assert "NO-DEBE-SALIR" not in str(j)
    # the first-semester arancel (income + not received) is the program's billed arancel over two, per entrant
    f0 = r["filas"][0]
    assert sum(f0["ingreso_base"]) + sum(f0["no_percibido_base"]) > 0
    assert "monto_constante_por_semestre" in r["avisos"] and "montos_de_facultad" not in r["avisos"]


def test_revenue_radiography_flags_faculty_amounts_and_does_not_change_the_enrollment(api, estado):
    estado["finanzas"] = hacer_finanzas(estado["paquetes"]["v1"], codigos=("A", "B"))
    con = ejecutar(api, esc([palanca()], vista={"tipo": "ucn", "valores": []})).json()
    assert "montos_de_facultad" in con["radiografia"]["ingresos"]["avisos"]
    estado["finanzas"] = None
    sin = ejecutar(api, esc([palanca()], vista={"tipo": "ucn", "valores": []})).json()
    assert sin["radiografia"]["ingresos"] is None
    assert {k: v for k, v in con["radiografia"].items() if k != "ingresos"} == {k: v for k, v in sin["radiografia"].items() if k != "ingresos"}
    assert con["base"] == sin["base"] and con["escenario"] == sin["escenario"]


def test_radiografia_goes_into_the_json_export_and_the_cached_run_is_audited(api):
    g = guardar(api, esc([palanca("matricula_nueva", 10.0)])).json()
    url = f"/simulador/quantum/escenarios/{g['id']}"
    corrida = api.get(url + "/ejecutar", headers=_h(LECTOR)).json()
    exportado = api.get(url + "/exportar", params={"formato": "json"}, headers=_h(LECTOR)).json()
    assert exportado["resultado"]["radiografia"] == corrida["radiografia"] and corrida["radiografia"]["palancas_ingreso"] == ["matricula_nueva"]
    assert corrida["radiografia"]["tamano_cohorte_escenario"] == pytest.approx(110.0)


# --------------------------------------------------------------------------- #
# JSON package of the inputs (browser engine, published to the warehouse)
# --------------------------------------------------------------------------- #
def test_paquete_route_serves_the_inputs_of_the_current_version_as_strict_json(api, con_finanzas):
    from app.services.simulador.quantum import nucleo, serializacion

    r = api.get("/simulador/quantum/paquete", headers=_h(LECTOR))
    assert r.status_code == 200 and r.headers["content-type"].startswith("application/json")
    assert r.headers["cache-control"] == "private, no-cache" and r.headers["etag"]
    doc = json.loads(r.content, parse_constant=lambda c: pytest.fail(f"non-strict JSON constant {c}"))
    assert doc["formato"] == serializacion.FORMATO and doc["version_motor"] == VERSION_MOTOR and doc["version_datos"] == "v1"
    assert set(doc) == {"formato", "version_motor", "version_datos", "paquete", "vacantes", "finanzas", "backtest"}
    ins = serializacion.insumos_de_json(doc)
    e = esc([palanca("arancel", 10.0, "porcentaje"), palanca("matricula_nueva", 10.0, "porcentaje")])
    servidor = ejecutar(api, e).json()
    local = nucleo.ejecutar(ins, simulador_router.Escenario.model_validate(e)).model_dump(mode="json")
    assert {**local, "version_vigente": True} == servidor


def test_paquete_route_revalidates_with_the_etag_and_follows_the_data_version(api, estado):
    primera = api.get("/simulador/quantum/paquete", headers=_h(LECTOR))
    again = api.get("/simulador/quantum/paquete", headers={**_h(LECTOR), "If-None-Match": primera.headers["etag"]})
    assert again.status_code == 304 and again.content == b""
    estado["vigente"] = "v2"
    otra = api.get("/simulador/quantum/paquete", headers={**_h(LECTOR), "If-None-Match": primera.headers["etag"]})
    assert otra.status_code == 200 and otra.json()["version_datos"] == "v2" and otra.headers["etag"] != primera.headers["etag"]


def test_paquete_route_never_carries_costs_even_when_they_are_loaded(api, con_finanzas):
    import dataclasses

    from tests.test_quantum_costos import costos_de_prueba

    base = api.get("/simulador/quantum/paquete", headers=_h(LECTOR))
    costos = costos_de_prueba(con_finanzas["paquetes"]["v1"])
    con_finanzas["costos"] = dataclasses.replace(costos, investigacion=costos.planta * 0.5, investigacion_por_est=costos.planta_por_est * 0.5)
    servicio.limpiar_caches()
    r = api.get("/simulador/quantum/paquete", headers=_h(LECTOR))
    assert r.status_code == 200
    assert b"costo" not in r.content.lower() and b"investigacion" not in r.content.lower() and "costos" not in r.json()
    assert r.content == base.content  # byte-identical to the package without costs
    corrida = ejecutar(api, esc()).json()
    assert corrida["campus"]["costos"]["version_costos"] == "c1"  # the run itself does use them (authorised, local)
    assert all(u["costo_base"] and u["investigacion_base"] for u in corrida["campus"]["unidades"])
