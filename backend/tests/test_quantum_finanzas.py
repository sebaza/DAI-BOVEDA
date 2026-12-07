"""Quantum revenue layer, accounting core: alignment of the mart document and the three accounting levers (no I/O, no engine)."""
from __future__ import annotations

from types import SimpleNamespace

import numpy as np
import pytest

from app.services.simulador.quantum import finanzas as F
from app.services.simulador.quantum.finanzas import AjustesFinanzas, Finanzas, alinear, ingresos, montos_por_estudiante

INGRESO = ("gratuidad", "cae", "fscu", "becas_externas", "otros_beneficios", "saldo")
NO_PERCIBIDO = ("gratuidad_ucn", "rebaja_gratuidad", "becas_internas", "posicionamiento", "decil")
PAGADORES = INGRESO + NO_PERCIBIDO
K = len(PAGADORES)


def vec(**montos) -> np.ndarray:
    return np.array([float(montos.get(p, 0.0)) for p in PAGADORES])


def hacer_fin(con, sin, prop=0.5, codigos=("A",)) -> Finanzas:
    """One row per program code; ``con`` / ``sin`` are dicts (or lists of dicts) of per-student amounts by payer."""
    con = con if isinstance(con, list) else [con] * len(codigos)
    sin = sin if isinstance(sin, list) else [sin] * len(codigos)
    props = prop if isinstance(prop, list) else [prop] * len(codigos)
    return Finanzas(version="f1", anio_base=2024, pagadores=PAGADORES, n_ingreso=len(INGRESO), programas=tuple(codigos),
                    prop_gratuidad=np.array(props, dtype=float), con=np.array([vec(**c) for c in con]), sin=np.array([vec(**s) for s in sin]),
                    avisos=(), totales_fuente={})


def ceros(a=2, p=1) -> AjustesFinanzas:
    return AjustesFinanzas(arancel_pct=np.zeros((a, p)), cobertura_pp=np.zeros((a, p)), becas_pct=np.zeros((a, p)))


CON = dict(gratuidad=3_000_000, gratuidad_ucn=950_000, saldo=50_000)
SIN = dict(cae=1_000_000, fscu=300_000, becas_externas=20_000, otros_beneficios=100_000, becas_internas=150_000, posicionamiento=100_000,
           decil=50_000, saldo=2_300_000)


def col(p: str) -> int:
    return PAGADORES.index(p)


def test_full_gratuidad_arancel_change_leaves_income_unchanged():
    fin = hacer_fin(CON, SIN, prop=1.0)
    aj = ceros()
    aj.arancel_pct[:] = 10.0
    base, _ = montos_por_estudiante(fin, ceros())
    m, _ = montos_por_estudiante(fin, aj)
    arancel = vec(**CON).sum()
    assert np.allclose(m[..., : fin.n_ingreso], base[..., : fin.n_ingreso])
    assert m[0, 0, col("gratuidad_ucn")] == pytest.approx(base[0, 0, col("gratuidad_ucn")] + 0.1 * arancel)


def test_no_gratuidad_arancel_raises_saldo():
    fin = hacer_fin(CON, SIN, prop=0.0)
    aj = ceros()
    aj.arancel_pct[:] = 10.0
    base, _ = montos_por_estudiante(fin, ceros())
    m, _ = montos_por_estudiante(fin, aj)
    arancel = vec(**SIN).sum()
    assert m[0, 0, col("saldo")] == pytest.approx(base[0, 0, col("saldo")] + 0.1 * arancel)
    others = [i for i in range(K) if i != col("saldo")]
    assert np.allclose(m[0, 0, others], base[0, 0, others])


def test_large_cut_never_negative_and_identity_holds():
    sin = dict(cae=1_000_000, fscu=300_000, becas_externas=20_000, otros_beneficios=100_000, becas_internas=900_000, posicionamiento=500_000,
               decil=200_000, saldo=250_000)  # saldo = 5 % of the 5 M arancel
    fin = hacer_fin(CON, sin, prop=0.0)
    arancel = vec(**sin).sum()
    aj = ceros()
    aj.arancel_pct[:] = -30.0
    m, _ = montos_por_estudiante(fin, aj)
    assert (m >= 0).all()
    assert m[0, 0].sum() == pytest.approx(0.7 * arancel, abs=1e-6)
    assert m[0, 0, col("saldo")] == 0.0


def test_large_cut_beyond_the_rebates_takes_the_rest_from_the_other_payers():
    sin = dict(cae=3_000_000, saldo=100_000, becas_internas=100_000)
    fin = hacer_fin(CON, sin, prop=0.0)
    aj = ceros()
    aj.arancel_pct[:] = -30.0
    m, _ = montos_por_estudiante(fin, aj)
    assert (m >= -1e-9).all()
    assert m[0, 0].sum() == pytest.approx(0.7 * vec(**sin).sum(), abs=1e-6)


def test_large_cut_with_gratuidad_keeps_identity_and_non_negative():
    fin = hacer_fin(CON, SIN, prop=1.0)
    aj = ceros()
    aj.arancel_pct[:] = -30.0
    m, _ = montos_por_estudiante(fin, aj)
    assert (m >= 0).all()
    assert m[0, 0].sum() == pytest.approx(0.7 * vec(**CON).sum(), abs=1e-6)


def test_becas_shift_from_saldo():
    fin = hacer_fin(CON, SIN, prop=0.0)
    aj = ceros()
    aj.becas_pct[:] = 50.0
    base, _ = montos_por_estudiante(fin, ceros())
    m, _ = montos_por_estudiante(fin, aj)
    rebajas = [col(p) for p in ("becas_internas", "posicionamiento", "decil")]
    delta = 0.5 * base[0, 0, rebajas].sum()
    assert m[0, 0, rebajas].sum() == pytest.approx(base[0, 0, rebajas].sum() + delta)
    assert m[0, 0, col("saldo")] == pytest.approx(base[0, 0, col("saldo")] - delta)
    assert m[0, 0].sum() == pytest.approx(base[0, 0].sum())


def test_becas_increase_is_capped_at_the_saldo():
    sin = dict(becas_internas=800_000, posicionamiento=100_000, decil=100_000, saldo=100_000)
    fin = hacer_fin(CON, sin, prop=0.0)
    aj = ceros()
    aj.becas_pct[:] = 50.0
    m, _ = montos_por_estudiante(fin, aj)
    assert m[0, 0, col("saldo")] == pytest.approx(0.0)
    assert (m >= 0).all() and m[0, 0].sum() == pytest.approx(vec(**sin).sum())


def test_becas_cut_returns_the_money_to_the_saldo():
    fin = hacer_fin(CON, SIN, prop=0.0)
    aj = ceros()
    aj.becas_pct[:] = -50.0
    base, _ = montos_por_estudiante(fin, ceros())
    m, _ = montos_por_estudiante(fin, aj)
    assert m[0, 0, col("saldo")] > base[0, 0, col("saldo")] and m[0, 0].sum() == pytest.approx(base[0, 0].sum())


def test_becas_do_not_touch_students_with_gratuidad():
    fin = hacer_fin(CON, SIN, prop=1.0)
    aj = ceros()
    aj.becas_pct[:] = 50.0
    base, _ = montos_por_estudiante(fin, ceros())
    m, _ = montos_por_estudiante(fin, aj)
    assert np.allclose(m, base)


def test_coverage_moves_the_blend_and_is_clipped_with_notice():
    fin = hacer_fin(CON, SIN, prop=[0.9, 0.5], codigos=("A", "B"))
    aj = ceros(2, 2)
    aj.cobertura_pp[:] = 20.0
    m, avisos = montos_por_estudiante(fin, aj)
    assert avisos == ["cobertura_recortada:A"]
    esperado_a = vec(**CON)  # clipped to 1: everyone has gratuidad
    assert np.allclose(m[0, 0], esperado_a)
    esperado_b = 0.7 * vec(**CON) + 0.3 * vec(**SIN)
    assert np.allclose(m[0, 1], esperado_b)


def test_coverage_clipped_below_zero_with_notice():
    fin = hacer_fin(CON, SIN, prop=0.1)
    aj = ceros()
    aj.cobertura_pp[:] = -20.0
    m, avisos = montos_por_estudiante(fin, aj)
    assert avisos == ["cobertura_recortada:A"] and np.allclose(m[0, 0], vec(**SIN))


def test_zero_levers_equal_base_blend():
    fin = hacer_fin(CON, SIN, prop=[0.3, 0.8], codigos=("A", "B"))
    m, avisos = montos_por_estudiante(fin, ceros(3, 2))
    assert avisos == [] and m.shape == (3, 2, K)
    assert np.allclose(m[1, 0], 0.3 * vec(**CON) + 0.7 * vec(**SIN))
    assert np.allclose(m[2, 1], 0.8 * vec(**CON) + 0.2 * vec(**SIN))


def test_levers_are_applied_per_year_and_program():
    fin = hacer_fin(CON, SIN, prop=0.0, codigos=("A", "B"))
    aj = ceros(3, 2)
    aj.arancel_pct[2, 1] = 10.0
    base, _ = montos_por_estudiante(fin, ceros(3, 2))
    m, _ = montos_por_estudiante(fin, aj)
    changed = ~np.isclose(m, base).all(-1)
    assert changed.tolist() == [[False, False], [False, False], [False, True]]


# ------------------------------------------------------------------------------------------------------ alignment
def entrada(cod, fac, n, con, sin, prop, n_con=None, anio=2024):
    n_con = round(n * prop) if n_con is None else n_con
    return {"cod_programa": cod, "facultad": fac, "anios": [
        {"anio": 2023, "n": 1, "n_con": 0, "n_sin": 1, "prop_gratuidad": 0.0, "prop_cae": 0, "prop_fscu": 0,
         "con_gratuidad": {p: 999.0 for p in PAGADORES}, "sin_gratuidad": {p: 999.0 for p in PAGADORES}, "fuente_con": "programa",
         "fuente_sin": "programa"},
        {"anio": anio, "n": n, "n_con": n_con, "n_sin": n - n_con, "prop_gratuidad": prop, "prop_cae": 0.1, "prop_fscu": 0.1,
         "con_gratuidad": {p: float(v) for p, v in zip(PAGADORES, vec(**con))}, "sin_gratuidad": {p: float(v) for p, v in zip(PAGADORES, vec(**sin))},
         "fuente_con": "programa", "fuente_sin": "programa"}]}


META = {"version_datos": "q202612070905", "anio_base": 2024, "pagadores_ingreso": list(INGRESO), "pagadores_no_percibido": list(NO_PERCIBIDO),
        "totales": {"2024": {"n": 100, "arancel": 1.0e9}}}
DATOS = SimpleNamespace(programas=("A", "B", "NUEVA"), facultad=("F1", "F1", "F1"))


def test_alinear_uses_the_base_year_entry_and_orders_rows_like_the_engine():
    docs = [entrada("B", "F1", 10, dict(gratuidad=1.0, gratuidad_ucn=1.0), dict(saldo=4.0), 0.4),
            entrada("A", "F1", 20, dict(gratuidad=2.0, gratuidad_ucn=2.0), dict(saldo=8.0), 0.2)]
    fin = alinear(docs, META, SimpleNamespace(programas=("A", "B"), facultad=("F1", "F1")))
    assert fin.version == "q202612070905" and fin.anio_base == 2024 and fin.pagadores == PAGADORES and fin.n_ingreso == 6
    assert fin.prop_gratuidad.tolist() == [0.2, 0.4]
    assert fin.con[0, col("gratuidad")] == 2.0 and fin.con[1, col("gratuidad")] == 1.0
    assert fin.sin[0, col("saldo")] == 8.0 and fin.avisos == ()
    assert fin.totales_fuente["n"] == 100


def test_missing_program_gets_faculty_mean_and_notice():
    docs = [entrada("A", "F1", 30, dict(gratuidad=3.0, gratuidad_ucn=3.0), dict(saldo=10.0), 0.5, n_con=10),
            entrada("B", "F1", 10, dict(gratuidad=7.0, gratuidad_ucn=7.0), dict(saldo=20.0), 0.5, n_con=10)]
    fin = alinear(docs, META, DATOS)
    i = DATOS.programas.index("NUEVA")
    # "con": weights n_con = 10 and 10; "sin": weights n_sin = 20 and 0
    assert fin.con[i, col("gratuidad")] == pytest.approx(5.0)
    assert fin.sin[i, col("saldo")] == pytest.approx(10.0)
    assert fin.prop_gratuidad[i] == pytest.approx(20 / 40)
    assert "finanzas_sin_datos:NUEVA" in fin.avisos and len(fin.avisos) == 1


def test_missing_program_falls_back_to_the_ucn_mean_when_its_faculty_has_no_data():
    docs = [entrada("A", "F2", 10, dict(gratuidad=4.0, gratuidad_ucn=4.0), dict(saldo=6.0), 0.5, n_con=5)]
    fin = alinear(docs, META, SimpleNamespace(programas=("A", "X"), facultad=("F2", "F9")))
    assert fin.con[1, col("gratuidad")] == pytest.approx(4.0) and fin.sin[1, col("saldo")] == pytest.approx(6.0)
    assert fin.avisos == ("finanzas_sin_datos:X",)


def test_program_with_zero_students_in_the_document_is_reported_but_keeps_its_fallback_values():
    docs = [entrada("A", "F1", 10, dict(gratuidad=4.0, gratuidad_ucn=4.0), dict(saldo=6.0), 0.5, n_con=5),
            entrada("B", "F1", 0, dict(gratuidad=9.0, gratuidad_ucn=9.0), dict(saldo=9.0), 0.5, n_con=0)]
    fin = alinear(docs, META, SimpleNamespace(programas=("A", "B"), facultad=("F1", "F1")))
    assert fin.con[1, col("gratuidad")] == 9.0 and fin.avisos == ("finanzas_sin_datos:B",)


def test_program_without_a_base_year_entry_is_treated_as_missing():
    docs = [entrada("A", "F1", 10, dict(gratuidad=4.0, gratuidad_ucn=4.0), dict(saldo=6.0), 0.5, n_con=5),
            entrada("B", "F1", 10, dict(gratuidad=9.0, gratuidad_ucn=9.0), dict(saldo=9.0), 0.5, n_con=5, anio=2023)]
    fin = alinear(docs, META, SimpleNamespace(programas=("A", "B"), facultad=("F1", "F1")))
    assert fin.con[1, col("gratuidad")] == pytest.approx(4.0) and fin.avisos == ("finanzas_sin_datos:B",)


# ------------------------------------------------------------------------------------------------------ revenue
def test_ingresos_shape_and_linearity():
    fin = hacer_fin(CON, SIN, prop=0.4, codigos=("A", "B"))
    montos, _ = montos_por_estudiante(fin, ceros(4, 2))
    for r in (0, 3):
        stock = np.random.default_rng(1).uniform(10, 100, size=(r + 1, 4, 2))
        res = ingresos(stock, montos)
        assert res.shape == (r + 1, 4, 2, K)
        assert np.allclose(ingresos(2 * stock, montos), 2 * res)
        assert np.allclose(res.sum(-1), stock * montos.sum(-1))


def test_adjustments_helpers_report_neutral():
    aj = ceros(3, 2)
    assert aj.es_neutro()
    aj.becas_pct[0, 0] = 1.0
    assert not aj.es_neutro()


# ------------------------------------------------------------------------------------------------------ levers -> adjustments
from app.services.simulador.quantum.palancas import ErrorPalanca, Escenario  # noqa: E402

MOTOR = SimpleNamespace(programas=("A", "B"), facultad=("F1", "F2"), sede=("S1", "S1"), corte="202610")


def escenario(palancas, horizonte=3) -> Escenario:
    return Escenario.model_validate({"nombre": "t", "alcance_vista": {"tipo": "ucn"}, "horizonte_anios": horizonte, "palancas": palancas,
                                     "semilla": 1, "realizaciones": 10})


def palanca(tipo, valor, unidad, alcance=None, aplicacion=None):
    return {"tipo": tipo, "alcance": alcance or {"tipo": "ucn"}, "valor": valor, "unidad": unidad, "aplicacion": aplicacion or {"modo": "inmediata"}}


def test_resolver_finanzas_without_finance_levers_is_neutral():
    aj = F.resolver_finanzas(escenario([]), MOTOR)
    assert aj.arancel_pct.shape == (4, 2) and aj.es_neutro()


def test_resolver_finanzas_timing_scope_and_cut_year():
    esc = escenario([palanca("arancel", 10.0, "porcentaje", {"tipo": "carreras", "valores": ["A"]}, {"modo": "gradual", "desde": 2027, "hasta": 2028}),
                     palanca("cobertura_gratuidad", 5.0, "pp", {"tipo": "facultad", "valores": ["F2"]}, {"modo": "desde", "desde": 2028}),
                     palanca("becas_propias", -20.0, "porcentaje")])
    aj = F.resolver_finanzas(esc, MOTOR)
    assert aj.arancel_pct[:, 0].tolist() == [0.0, 5.0, 10.0, 10.0] and aj.arancel_pct[:, 1].tolist() == [0.0] * 4
    assert aj.cobertura_pp[:, 1].tolist() == [0.0, 0.0, 5.0, 5.0] and aj.cobertura_pp[:, 0].tolist() == [0.0] * 4
    assert aj.becas_pct[:, :].tolist() == [[0.0, 0.0]] + [[-20.0, -20.0]] * 3


def test_resolver_finanzas_ignores_the_other_levers():
    esc = escenario([palanca("retencion_primer_anio", 3.0, "pp")])
    assert F.resolver_finanzas(esc, MOTOR).es_neutro()


def test_overlapping_levers_beyond_the_range_are_refused():
    esc = escenario([palanca("arancel", 20.0, "porcentaje"), palanca("arancel", 20.0, "porcentaje", {"tipo": "carreras", "valores": ["A"]})])
    with pytest.raises(ErrorPalanca, match="arancel"):
        F.resolver_finanzas(esc, MOTOR)


def test_finance_lever_without_data_is_refused_and_without_lever_is_not():
    with pytest.raises(ErrorPalanca, match="No hay datos de ingresos cargados"):
        F.validar_finanzas(escenario([palanca("becas_propias", 10.0, "porcentaje")]), MOTOR, None)
    F.validar_finanzas(escenario([palanca("retencion_primer_anio", 3.0, "pp")]), MOTOR, None)
    F.validar_finanzas(escenario([palanca("becas_propias", 10.0, "porcentaje")]), MOTOR, hacer_fin(CON, SIN, codigos=("A", "B")))


def test_usa_finanzas_detects_the_accounting_levers():
    assert F.usa_finanzas(escenario([palanca("arancel", 1.0, "porcentaje")]))
    assert not F.usa_finanzas(escenario([palanca("retencion_primer_anio", 3.0, "pp")]))


# ------------------------------------------------------------------------------------------------------ loading
import json  # noqa: E402

from app.services.simulador.quantum import datos  # noqa: E402


class _Resultado:
    def __init__(self, filas=(), escalar=None):
        self._filas, self._escalar = list(filas), escalar

    def mappings(self):
        return self

    def all(self):
        return self._filas

    def scalar(self):
        return self._escalar


class ConexionFalsa:
    def __init__(self, existe=True, filas=()):
        self.existe, self.filas, self.sql = existe, list(filas), []

    def execute(self, consulta, params=None):
        texto = str(consulta)
        self.sql.append(texto)
        if "to_regclass" in texto:
            return _Resultado(escalar=self.existe)
        if "ORDER BY creado DESC" in texto:
            metas = [f for f in self.filas if f["cod_programa"] == "meta"]
            return _Resultado([{"version_datos": metas[-1]["version_datos"]}] if metas else [])
        return _Resultado([f for f in self.filas if f["version_datos"] == params["v"]])


def filas_mart(version="qf1"):
    docs = [entrada("A", "F1", 10, dict(gratuidad=4.0, gratuidad_ucn=4.0), dict(saldo=6.0), 0.5, n_con=5),
            entrada("B", "F2", 10, dict(gratuidad=2.0, gratuidad_ucn=2.0), dict(saldo=3.0), 0.5, n_con=5)]
    meta = {**META, "version_datos": version}
    return [{"version_datos": version, "cod_programa": "meta", "facultad": "Toda la UCN", "contenido": json.dumps(meta)}] + [
        {"version_datos": version, "cod_programa": d["cod_programa"], "facultad": d["facultad"], "contenido": json.dumps(d)} for d in docs]


def test_cargar_finanzas_returns_none_when_the_table_is_missing_without_failing_the_transaction():
    c = ConexionFalsa(existe=False)
    assert datos.cargar_finanzas(c, MOTOR) is None
    assert len(c.sql) == 1 and "to_regclass" in c.sql[0]


def test_cargar_finanzas_returns_none_when_the_table_is_empty():
    assert datos.cargar_finanzas(ConexionFalsa(existe=True, filas=[]), MOTOR) is None


def test_cargar_finanzas_reads_the_latest_version_aligned_and_cached():
    datos.cargar_finanzas.cache_clear()
    c = ConexionFalsa(filas=filas_mart("qf1"))
    fin = datos.cargar_finanzas(c, MOTOR)
    assert fin.version == "qf1" and fin.programas == ("A", "B") and fin.con[0, col("gratuidad")] == 4.0
    lecturas = sum("FROM quantum_finanzas WHERE version_datos" in s for s in c.sql)
    assert datos.cargar_finanzas(c, MOTOR) is fin
    assert sum("FROM quantum_finanzas WHERE version_datos" in s for s in c.sql) == lecturas
    c.filas += filas_mart("qf2")
    assert datos.cargar_finanzas(c, MOTOR).version == "qf2"
    datos.cargar_finanzas.cache_clear()
