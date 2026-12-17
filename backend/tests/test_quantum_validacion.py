"""DAI Quantum data loading and backtest (``quantum/datos.py``, ``quantum/validacion.py``): synthetic documents, no database."""
from __future__ import annotations

import copy

import numpy as np
import pytest

from app.services.simulador.quantum import validacion as V
from app.services.simulador.quantum.datos import Paquete, VersionNoEncontrada, armar_motor, cargar, version_vigente
from app.services.simulador.quantum.motor import Ajustes, proyectar

J = 4
EVENTOS_P = np.array([0.0, 0.02, 0.05, 0.03, 0.90])  # egreso, cambio, eliminacion, dejo, sigue


def tasas(j_max: int = J, peso: float = 400.0) -> dict:
    filas = []
    for j in range(j_max):
        p = EVENTOS_P.copy()
        if j == j_max - 1:
            p = np.array([0.15, 0.02, 0.02, 0.01, 0.80])
        filas.append((p * peso).tolist())
    return {"j_max": j_max, "alfa": filas, "n_riesgo": [500] * j_max, "fuente": "propia"}


def programa(cod: str, facultad: str, n_stock: int = 300, **extra) -> dict:
    p = {"cod_programa": cod, "facultad": facultad, "sede": "Coquimbo", "duracion_nominal_sem": 8, "tasas": tasas(),
         "stock_inicial": [{"j": j, "n": n_stock} for j in range(1, J + 1)], "destinos": {"fuera_alcance": 1.0},
         "titulacion": {"proporcion_enlazada": 0.8, "rezago_sem": [0.5, 0.5]}}
    p.update(extra)
    return p


def ingresos_reales(origen: str, cods, base: float = 400.0, paso: float = 100.0) -> dict:
    anio0 = int(origen[:4])
    return {c: {str(a): base + paso * (a - anio0) for a in range(anio0 + 1, 2027)} for c in cods}


def origen_generado(origen: str, progs: list[dict]) -> dict:
    """An origin whose observed series is the engine's own expectation (a 'perfect' engine), with growing entrants."""
    anio0 = int(origen[:4])
    h = 2026 - anio0
    cods = [p["cod_programa"] for p in progs]
    reales = ingresos_reales(origen, cods)
    datos = armar_motor(progs, origen)
    ing = np.zeros((h + 1, len(cods)))
    for i, c in enumerate(cods):
        for a in range(1, h + 1):
            ing[a, i] = reales[c][str(anio0 + a)]
    proy = proyectar(datos, Ajustes(ing, np.ones((2 * h, len(cods), J, 5))), 2 * h, 0, 1)
    obs = {}
    for i, c in enumerate(cods):
        obs[c] = [{"anio": anio0 + a, "matricula_activa": float(proy.matricula_activa[0, a, i]), "egresos": float(proy.egresos[0, a, i]),
                   "salidas": float((proy.cambio_programa + proy.eliminacion + proy.dejo_ucn)[0, a, i])} for a in range(1, h + 1)]
    return {"origen": origen, "ventana_corta": anio0 < 2022, "programas": {p["cod_programa"]: {k: v for k, v in p.items() if k != "cod_programa"} for p in progs},
            "ingresos_reales": reales, "observado": obs}


def serie_hist(cods, anios, matricula=1200.0) -> dict:
    return {c: [{"anio": a, "matricula_activa": matricula, "ingresos": 400, "egresos": 100 + 10 * (a - 2016), "cambio_programa": 20, "eliminacion": 40, "dejo_ucn": 30}
                for a in anios] for c in cods}


def hacer_paquete(origenes=("202010", "202110", "202210")) -> Paquete:
    progs = [programa("A", "Ingenieria"), programa("B", "Ingenieria", 250), programa("C", "Ciencias", 200)]
    cods = [p["cod_programa"] for p in progs]
    motor = armar_motor(progs, "202610")
    serie = serie_hist(cods, range(2016, 2027))
    return Paquete(meta={"version_datos": "q202612010000", "corte": "202610"}, motor=motor, catalogo=[], ingresos_base=np.full(len(cods), 400.0),
                   serie={c: [r for r in f if r["anio"] >= 2022] for c, f in serie.items()}, oficial={}, interrupcion={},
                   backtest={"origenes": [origen_generado(o, progs) for o in origenes]}, serie_completa=serie)


# ------------------------------------------------------------------------------------------------------ backtest
def test_backtest_uses_only_origin_inputs():
    base = hacer_paquete()
    cambiado = copy.deepcopy(base)
    for o in cambiado.backtest["origenes"]:
        anio0 = int(o["origen"][:4])
        for filas in o["observado"].values():
            for r in filas:
                r["matricula_activa"] *= 7
                r["egresos"] += 999
    for c, filas in cambiado.serie_completa.items():  # post-origin history must not reach the engine or the baselines
        for r in filas:
            if r["anio"] > 2022:
                r["matricula_activa"] = 1.0
    a, b = V.backtest(base, realizaciones=20), V.backtest(cambiado, realizaciones=20)
    for ra, rb in zip(a["origenes"], b["origenes"]):
        for s in V.SERIES:
            for k in ("p5", "p50", "p95", "esperado"):
                assert ra["ambitos"]["ucn"][s][k] == rb["ambitos"]["ucn"][s][k]
    ra, rb = a["origenes"][2]["ambitos"]["ucn"]["matricula_activa"], b["origenes"][2]["ambitos"]["ucn"]["matricula_activa"]
    assert ra["persistencia"] == rb["persistencia"]  # origin year 2022 is unchanged
    assert ra["motor"]["wape"] != rb["motor"]["wape"]  # the comparison does use the observed series


def test_backtest_reports_baselines_and_gate():
    r = V.backtest(hacer_paquete(), realizaciones=30)
    por_origen = {o["origen"]: o for o in r["origenes"]}
    assert [por_origen[k]["poblacion_truncada"] for k in ("202010", "202110", "202210")] == [True, True, False]
    ucn = por_origen["202210"]["ambitos"]["ucn"]
    for s in ("matricula_activa", "egresos", "salidas"):
        assert set(ucn[s]["motor"]) == {"wape", "mae", "sesgo", "cobertura_90"}
        assert set(ucn[s]["base_persistencia"]) == {"wape", "mae", "sesgo", "cobertura_90"}
        assert set(ucn[s]["base_tendencia"]) == {"wape", "mae", "sesgo", "cobertura_90"}
    assert ucn["matricula_activa"]["persistencia"] == [3000.0] * 4  # the origin's censored stock (not the hindsight 3600 of the history)
    assert ucn["matricula_activa"]["anios"] == [2023, 2024, 2025, 2026]
    assert ucn["egresos"]["anios"] == [2023, 2024, 2025] and len(ucn["egresos"]["p50"]) == 3  # 2026 is a partial year: no flow metrics
    assert ucn["salidas"]["anios"] == [2023, 2024, 2025]
    assert ucn["egresos"]["persistencia"] == [450.0] * 3  # observed flow of year(O) - 1 = 2021: 3 programs x 150
    pend, base = np.polyfit([2020, 2021, 2022], [3600.0, 3600.0, 3000.0], 1)  # 2020-21 history + the origin stock as the year(O) point
    assert ucn["matricula_activa"]["tendencia"] == pytest.approx([base + pend * a for a in (2023, 2024, 2025, 2026)])
    assert ucn["egresos"]["tendencia"] == pytest.approx([510.0, 540.0, 570.0])  # line on 2019-2021 (390, 420, 450)
    assert "facultad:Ingenieria" in por_origen["202210"]["ambitos"] and "facultad:Ciencias" in por_origen["202210"]["ambitos"]
    assert {"programa:A", "programa:B", "programa:C"} <= set(por_origen["202210"]["ambitos"])
    assert set(r["gate"]) == {"origen", "gana", "series"} and r["gate"]["origen"] == "202210"
    assert set(r["escala_relativa"]["ucn"]) == {1, 2, 3, 4, 5, 6}
    assert r["escala_relativa"]["ucn"][1] >= 0.0 and set(r["cobertura_ucn"]) == {1, 2, 3, 4, 5, 6}


def test_flow_series_have_their_own_scale_and_coverage():
    """``egresos`` and ``salidas`` get their own relative error scale (by scope and horizon) and UCN coverage, like the stock; the stock keeps
    its legacy keys."""
    r = V.backtest(hacer_paquete(), realizaciones=30)
    assert r["escala_relativa_series"]["matricula_activa"] == r["escala_relativa"]
    assert r["cobertura_ucn_series"]["matricula_activa"] == r["cobertura_ucn"]
    for s in ("egresos", "salidas"):
        assert set(r["escala_relativa_series"][s]["ucn"]) == {1, 2, 3, 4, 5}  # flows: full calendar years only
        assert set(r["cobertura_ucn_series"][s]) == {1, 2, 3, 4, 5}
        assert "facultad:Ingenieria" in r["escala_relativa_series"][s]
        errores, dentro = [], []
        for o in r["origenes"]:
            m = o["ambitos"]["ucn"][s]
            if m["observado"][0] is not None:
                errores.append((m["observado"][0] - m["p50"][0]) / m["observado"][0])
                dentro.append(m["p5"][0] <= m["observado"][0] <= m["p95"][0])
        assert r["escala_relativa_series"][s]["ucn"][1] == pytest.approx(float(np.sqrt(np.mean(np.square(errores)))))
        assert r["cobertura_ucn_series"][s][1] == pytest.approx(float(np.mean(dentro)))


def test_flow_metrics_exclude_partial_2026():
    paquete = hacer_paquete(("202210",))
    base = V.backtest(paquete, realizaciones=20)["origenes"][0]["ambitos"]["ucn"]
    for filas in paquete.backtest["origenes"][0]["observado"].values():
        for r in filas:
            if r["anio"] == 2026:
                r["egresos"] += 5000
                r["salidas"] += 5000
    nuevo = V.backtest(paquete, realizaciones=20)["origenes"][0]["ambitos"]["ucn"]
    for s in ("egresos", "salidas"):
        assert nuevo[s]["motor"] == base[s]["motor"] and nuevo[s]["base_persistencia"] == base[s]["base_persistencia"]
    assert base["matricula_activa"]["anios"][-1] == 2026


def test_gate_horizons_use_flows_to_2025_and_stock_to_2026():
    r = V.backtest(hacer_paquete(("202210",)), realizaciones=20)
    m = r["origenes"][0]["ambitos"]["ucn"]
    obs_m, p50_m, pers_m = (np.array(m["matricula_activa"][k]) for k in ("observado", "p50", "persistencia"))
    obs_e, p50_e, pers_e = (np.array(m["egresos"][k]) for k in ("observado", "p50", "persistencia"))
    wape = lambda p, o: np.abs(p - o).sum() / np.abs(o).sum()
    assert r["gate"]["series"]["matricula_activa"]["wape_motor"] == pytest.approx(wape(p50_m[1:], obs_m[1:]))  # 2024-2026
    assert r["gate"]["series"]["egresos"]["wape_persistencia"] == pytest.approx(wape(pers_e[1:], obs_e[1:]))  # 2024-2025 only
    assert len(obs_e[1:]) == 2 and len(obs_m[1:]) == 3


def test_missing_observed_year_is_skipped_and_flagged():
    paquete = hacer_paquete(("202210",))
    for filas in paquete.backtest["origenes"][0]["observado"].values():
        filas[:] = [r for r in filas if r["anio"] != 2025]
    ucn = V.backtest(paquete, realizaciones=20)["origenes"][0]["ambitos"]["ucn"]
    assert ucn["matricula_activa"]["incompleto"] is True and ucn["egresos"]["incompleto"] is True
    assert ucn["matricula_activa"]["observado"][2] is None  # 2025 is missing, not 0
    assert ucn["matricula_activa"]["motor"]["sesgo"] is not None and abs(ucn["matricula_activa"]["motor"]["sesgo"]) < 200  # (a 0-filled year would give thousands) computed on 2023, 2024, 2026
    assert V.backtest(hacer_paquete(("202210",)), realizaciones=10)["origenes"][0]["ambitos"]["ucn"]["egresos"]["incompleto"] is False


def test_program_scope_needs_30_active_every_year():
    paquete = hacer_paquete(("202210",))
    for r in paquete.backtest["origenes"][0]["observado"]["C"]:
        r["matricula_activa"] = 10.0 if r["anio"] == 2025 else r["matricula_activa"]
    ambitos = V.backtest(paquete, realizaciones=10)["origenes"][0]["ambitos"]
    assert "programa:C" not in ambitos and "programa:A" in ambitos
    assert "facultad:Ciencias" in ambitos  # the faculty is still compared


def test_perfect_engine_beats_persistence():
    r = V.backtest(hacer_paquete(("202210",)), realizaciones=60)
    assert r["gana_a_persistencia"] is True
    assert all(d["wape_motor"] < d["wape_persistencia"] for d in r["gate"]["series"].values())
    assert set(r["gate"]["series"]) == {"matricula_activa", "egresos"}
    assert V.aviso_validacion(r) is False


def test_gate_only_uses_origin_202210():
    r = V.backtest(hacer_paquete(("202010", "202110")), realizaciones=10)
    assert r["gana_a_persistencia"] is None and V.aviso_validacion(r) is True


def test_backtest_is_reproducible_and_cached_per_version():
    paquete = hacer_paquete(("202210",))
    V.cargar_backtest.cache_clear()
    assert V.backtest(paquete, realizaciones=15) == V.backtest(paquete, realizaciones=15)
    assert V.cargar_backtest("q1", paquete, 15) is V.cargar_backtest("q1", paquete, 15)
    assert V.cargar_backtest("q2", paquete, 15) is not V.cargar_backtest("q1", paquete, 15)  # keyed by the version argument


# ------------------------------------------------------------------------------------------------------ widening
def bandas(cobertura):
    return {"p5": np.array([80.0, 90.0, 5.0]), "p50": np.array([100.0, 100.0, 10.0]), "p95": np.array([120.0, 110.0, 15.0]), "cobertura": cobertura}


def test_widening_applies_only_when_coverage_below_80():
    esperado = np.array([100.0, 100.0, 10.0])
    r = V.ensanchar(bandas({1: 0.9, 2: 0.5, 3: 0.8}), {1: 0.5, 2: 0.1, 3: 1.0}, esperado)
    assert r["p5"][0] == 80.0 and r["p95"][0] == 120.0  # coverage 0.9: untouched
    assert r["p5"][1] == pytest.approx(90.0 - 1.96 * 0.1 * 100.0) and r["p95"][1] == pytest.approx(110.0 + 1.96 * 0.1 * 100.0)
    assert r["p95"][2] == pytest.approx(15.0 + 1.96 * 0.1 * 10.0)  # its own coverage is enough, but the one of a shorter horizon was not
    assert r["ensanchado"] == [False, True, True] and r["rango"] == "ensanchado_backtest"
    assert list(r["p50"]) == [100.0, 100.0, 10.0]
    sin = V.ensanchar(bandas({1: 0.9, 2: 0.95, 3: 0.8}), {1: 0.5, 2: 0.1, 3: 1.0}, esperado)
    assert sin["rango"] == "monte_carlo" and list(sin["p5"]) == [80.0, 90.0, 5.0]


def test_widening_never_shrinks_with_the_horizon():
    r = V.ensanchar(bandas({1: 0.0, 2: 0.0, 3: 1.0}), {1: 0.05, 2: 0.04, 3: 0.01}, np.array([100.0, 100.0, 100.0]))
    anadido = r["p95"] - np.array([120.0, 110.0, 15.0])
    assert anadido == pytest.approx([1.96 * 0.05 * 100.0] * 3)


def test_widening_clips_lower_side_at_zero():
    r = V.ensanchar(bandas({1: 0.0, 2: 0.0, 3: 0.0}), {1: 1.0, 2: 1.0, 3: 1.0}, np.array([100.0, 100.0, 10.0]))
    assert r["p5"][2] == 0.0 and r["p95"][2] == pytest.approx(15.0 + 1.96 * 10.0)


def test_widening_beyond_measured_horizon_is_flagged():
    b = {"p5": np.array([1.0, 1.0, 1.0, 1.0]), "p50": np.array([2.0] * 4), "p95": np.array([3.0] * 4), "cobertura": {1: 0.9, 2: 0.4}}
    r = V.ensanchar(b, {1: 0.2, 2: 0.3}, np.array([10.0, 10.0, 10.0, 10.0]))
    assert r["extrapolado"] == [False, False, True, True]
    assert r["ensanchado"] == [False, True, True, True]  # horizons 3 and 4 borrow horizon 2 (coverage 0.4, scale 0.3)
    assert r["p95"][3] == pytest.approx(3.0 + 1.96 * 0.3 * 10.0)


def test_aviso_validacion_conditions():
    assert V.aviso_validacion({"gana_a_persistencia": True, "cobertura_ucn_ensanchada": {1: 0.9, 2: 1.0}}) is False
    assert V.aviso_validacion({"gana_a_persistencia": False, "cobertura_ucn_ensanchada": {1: 0.9}}) is True
    assert V.aviso_validacion({"gana_a_persistencia": True, "cobertura_ucn_ensanchada": {1: 0.9, 2: 0.6}}) is True


# ------------------------------------------------------------------------------------------------------ loading
def test_stock_shift_destinos_and_padding():
    a = programa("A", "F", tasas=tasas(2), stock_inicial=[{"j": 1, "n": 10}, {"j": 2, "n": 20}, {"j": 9, "n": 5}],
                 destinos={"B": 0.3, "fuera_alcance": 0.1, "ZZZ": 0.1}, titulacion={"proporcion_enlazada": 0.5, "rezago_sem": [0.2, 0.3, 0.1]})
    b = programa("B", "F", tasas=tasas(4), stock_inicial=[], destinos={}, titulacion=None)
    m = armar_motor([a, b], "202610")
    assert m.alfa.shape == (2, 4, 5)  # J = largest j_max
    np.testing.assert_allclose(m.alfa[0, 2], m.alfa[0, 1])  # rows past j_max repeat the tail row
    np.testing.assert_allclose(m.alfa[0, 3], m.alfa[0, 1])
    # completed slot j is at risk in slot j + 1 -> zero-based index j; slot 1 (index 0) is empty; slots past J fall in the tail
    assert list(m.stock[0]) == [0.0, 10.0, 20.0, 5.0]
    np.testing.assert_allclose(m.destinos[0], [0.0, 0.6, 0.4])  # B 0.3/0.5, fuera + unknown 0.2/0.5
    np.testing.assert_allclose(m.destinos[1], [0.0, 0.0, 1.0])  # no destinations -> out of scope
    # B has no titles on record: unknown, so it takes the share and the lag of its faculty (D147)
    assert m.rezago.shape == (2, 3) and list(m.rezago[1]) == [0.2, 0.3, 0.1]
    assert list(m.prop_titulo) == [0.5, 0.5]


class _Resultado:
    def __init__(self, filas):
        self.filas = filas

    def mappings(self):
        return self

    def all(self):
        return self.filas


class ConexionFalsa:
    def __init__(self, filas=(), vigente=None):
        self.filas, self.vigente, self.consultas = list(filas), vigente, 0

    def execute(self, sentencia, params=None):
        self.consultas += 1
        if "ORDER BY creado" in str(sentencia):
            return _Resultado([] if self.vigente is None else [{"version_datos": self.vigente}])
        return _Resultado([f for f in self.filas if f["version_datos"] == (params or {}).get("v")])


def filas_documento(version="q1"):
    progs = [programa("A", "Ingenieria", serie=serie_hist(["A"], range(2016, 2027))["A"], oficial=[{"anio": 2020, "matricula_oficial": 5}, {"anio": 2023, "matricula_oficial": 6}],
                      ingresos_base=400, interrupcion_pct=0.05, nombre="Prog A"),
             programa("B", "Ciencias", tasas=None, serie=[])]
    filas = [{"version_datos": version, "cod_programa": "meta", "facultad": "Toda la UCN", "contenido": {"version_datos": version, "corte": "202610"}},
             {"version_datos": version, "cod_programa": "backtest", "facultad": "Toda la UCN", "contenido": {"origenes": []}}]
    filas += [{"version_datos": version, "cod_programa": p["cod_programa"], "facultad": p["facultad"], "contenido": p} for p in progs]
    return filas


def test_load_rejects_unknown_version():
    cargar.cache_clear()
    with pytest.raises(VersionNoEncontrada):
        cargar(ConexionFalsa(), "nada")
    with pytest.raises(VersionNoEncontrada):
        version_vigente(ConexionFalsa())
    assert version_vigente(ConexionFalsa(vigente="q9")) == "q9"


def test_load_builds_package_and_caches_by_version():
    cargar.cache_clear()
    conn = ConexionFalsa(filas_documento("q1"))
    p = cargar(conn, "q1")
    assert p.historico_desde == 2022 and p.meta["corte"] == "202610"
    assert p.motor.programas == ("A",)  # the program without rates is not modelled
    assert [c["cod_programa"] for c in p.catalogo] == ["A"] and p.catalogo[0]["fuente"] == "propia" and p.catalogo[0]["nombre"] == "Prog A"
    assert set(p.catalogo[0]) == {"cod_programa", "nombre", "facultad", "sede", "duracion_nominal_sem", "fuente"}
    assert [r["anio"] for r in p.serie["A"]] == list(range(2022, 2027))  # earlier years are not served
    assert [r["anio"] for r in p.serie_completa["A"]][0] == 2016
    assert [r["anio"] for r in p.oficial["A"]] == [2023]
    assert list(p.ingresos_base) == [400.0] and p.interrupcion == {"A": 5.0} and p.backtest == {"origenes": []}
    n = conn.consultas
    assert cargar(ConexionFalsa(), "q1") is p and conn.consultas == n  # cached: a different connection is not queried


def test_backtest_projects_each_origin_up_to_the_last_observed_semester(monkeypatch):
    """The backtest keeps 2 * h_max semesters (origin AAAA20 .. 202610): 202610 is the last observed semester, so 2026 holds one semester
    there and its flows are never compared (only full years up to 2025); the production horizon (2H + 1 semesters) does not apply."""
    periodos = {}
    original = V.proyectar

    def espia(datos, ajustes, semestres, *args, **kwargs):
        proy = original(datos, ajustes, semestres, *args, **kwargs)
        periodos[str(datos.corte)] = proy.periodos
        return proy

    monkeypatch.setattr(V, "proyectar", espia)
    r = V.backtest(hacer_paquete(("202110", "202210")), realizaciones=5)
    assert periodos["202110"][0] == "202120" and periodos["202110"][-1] == "202610" and len(periodos["202110"]) == 10
    assert periodos["202210"][-1] == "202610" and len(periodos["202210"]) == 8
    for o in r["origenes"]:
        ucn = o["ambitos"][V.UCN]
        assert ucn["egresos"]["anios"][-1] == 2025 and ucn["matricula_activa"]["anios"][-1] == 2026
