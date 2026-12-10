"""Quantum D139: yearly history aggregate (raw rates per entry cohort and calendar year, per program and faculty). Small synthetic exposure
frames with hand-computed expectations (no database)."""
import json

import pytest

np = pytest.importorskip("numpy")
pd = pytest.importorskip("pandas")

from evaluation import quantum_tasas as QT                      # noqa: E402
from pipelines.marts import quantum_tasas as MQ                  # noqa: E402

HASTA = "202220"


def _filas(prog, fac, adm, j, evento, n):
    """``n`` exposure rows of one (program, entry period, slot ``j``, event)."""
    return pd.DataFrame({"cod_programa": prog, "facultad": fac, "j": j, "periodo": QT.periodo_de_slot(adm, j), "evento": evento}, index=range(n))


def _expo(*bloques):
    return pd.concat(list(bloques), ignore_index=True)


def _cohorte_2021(prog="P1", fac="F1", adm="202110", n=40, elim1=4, dejo1=1, elim2=3, cambio2=2):
    """Cohort of ``n`` people: slot 1 has ``elim1`` eliminations and ``dejo1`` exits; slot 2 (at risk ``n - elim1 - dejo1``) ``elim2`` and ``cambio2``."""
    sigue1 = n - elim1 - dejo1
    return _expo(_filas(prog, fac, adm, 1, "eliminacion", elim1), _filas(prog, fac, adm, 1, "dejo_ucn", dejo1),
                 _filas(prog, fac, adm, 1, "sigue", sigue1),
                 _filas(prog, fac, adm, 2, "eliminacion", elim2), _filas(prog, fac, adm, 2, "cambio_programa", cambio2),
                 _filas(prog, fac, adm, 2, "sigue", sigue1 - elim2 - cambio2))


def _h(expo, duracion=None, hasta=HASTA, **kw):
    kw.setdefault("ventana", ("202110", hasta))
    kw.setdefault("ultimo_periodo", hasta)
    return QT.historia(expo, duracion or {"P1": 2}, hasta=hasta, **kw)


def test_constants_of_the_history():
    assert QT.ANIO_DESDE_HISTORIA == 2015 and QT.CLAVE_HISTORIA == "historia" and MQ.CLAVE_HISTORIA == "historia"


def test_cohort_retention_is_one_minus_the_cumulative_exit_with_competing_risks():
    c = _h(_cohorte_2021())["programas"]["P1"]["cohortes"]
    fila = next(f for f in c if f["anio"] == 2021)
    # slot 1: exit 5/40 = 0.125, alive 0.875; slot 2: exit 3/35, 5/35 leave in any way -> exits = 0.125 + 0.875 * 3 / 35 = 0.2
    assert fila["n"] == 40 and fila["retencion"] == pytest.approx(0.8)
    assert fila["egreso_oportuno"] is None                       # slots up to duracion + 2 are not observed


def test_a_cohort_below_the_minimum_keeps_its_n_but_publishes_no_rate():
    fila = next(f for f in _h(_cohorte_2021(n=20, elim1=2, dejo1=1, elim2=1, cambio2=1))["programas"]["P1"]["cohortes"] if f["anio"] == 2021)
    assert fila["n"] == 20 and fila["retencion"] is None and fila["egreso_oportuno"] is None


def test_a_cohort_whose_second_semester_is_not_observed_has_no_retention():
    expo = _cohorte_2021()
    expo = expo[expo["periodo"] <= "202110"]
    fila = next(f for f in _h(expo, hasta="202110")["programas"]["P1"]["cohortes"] if f["anio"] == 2021)
    assert fila["n"] == 40 and fila["retencion"] is None


def _cohorte_2019():
    adm = "201910"
    return _expo(_filas("P1", "F1", adm, 1, "sigue", 40), _filas("P1", "F1", adm, 2, "sigue", 40),
                 _filas("P1", "F1", adm, 3, "egreso", 4), _filas("P1", "F1", adm, 3, "sigue", 36),
                 _filas("P1", "F1", adm, 4, "egreso", 6), _filas("P1", "F1", adm, 4, "sigue", 30))


def test_timely_graduation_accumulates_egreso_up_to_duration_plus_two():
    fila = next(f for f in _h(_cohorte_2019())["programas"]["P1"]["cohortes"] if f["anio"] == 2019)
    # duracion 2 -> 4 slots: 4/40 = 0.1 at slot 3, then 0.9 * 6/36 = 0.15 at slot 4
    assert fila["egreso_oportuno"] == pytest.approx(0.25)
    assert fila["retencion"] == pytest.approx(1.0)


def test_graduation_leaves_out_the_incomplete_last_period():
    adm = "202110"                                                # entry year 2021; slot 4 = 202220 = the incomplete period
    expo = _expo(_filas("P1", "F1", adm, 1, "sigue", 40), _filas("P1", "F1", adm, 2, "sigue", 40), _filas("P1", "F1", adm, 3, "sigue", 40),
                 _filas("P1", "F1", adm, 4, "egreso", 40))
    fila = next(f for f in _h(expo)["programas"]["P1"]["cohortes"] if f["anio"] == 2021)
    assert fila["egreso_oportuno"] is None
    sin_limite = QT.historia(expo, {"P1": 2}, hasta=HASTA, ventana=("202110", HASTA), ultimo_periodo=None)
    assert next(f for f in sin_limite["programas"]["P1"]["cohortes"] if f["anio"] == 2021)["egreso_oportuno"] == pytest.approx(1.0)


def test_faculty_retention_pools_the_counts_of_its_programs():
    expo = _expo(_cohorte_2021("P1"), _cohorte_2021("P2", n=60, elim1=0, dejo1=0, elim2=0, cambio2=0))
    expo["facultad"] = "F1"
    fila = next(f for f in _h(expo, {"P1": 2, "P2": 2})["facultades"]["F1"]["cohortes"] if f["anio"] == 2021)
    # slot 1: 5 exits of 100 -> 0.05, alive 0.95; slot 2 (95 at risk): 3 exits -> 0.95 * 3/95 = 0.03; retention = 1 - 0.08
    assert fila["n"] == 100 and fila["retencion"] == pytest.approx(0.92)


def test_later_exit_hazard_is_events_over_people_at_risk_per_calendar_year():
    adm = "201910"
    expo = _expo(_filas("P1", "F1", adm, 3, "eliminacion", 3), _filas("P1", "F1", adm, 3, "dejo_ucn", 2), _filas("P1", "F1", adm, 3, "egreso", 5),
                 _filas("P1", "F1", adm, 3, "sigue", 70),     # 202010: j = 3 of the 2019 cohort
                 _filas("P1", "F1", adm, 4, "dejo_ucn", 4), _filas("P1", "F1", adm, 4, "sigue", 66),    # 202020
                 _filas("P1", "F1", adm, 1, "eliminacion", 40), _filas("P1", "F1", adm, 1, "sigue", 60))  # j = 1 never counts
    s = {f["anio"]: f for f in _h(expo, ventana=("202010", "202020"))["programas"]["P1"]["salida"]}
    assert s[2020]["n_riesgo"] == 150 and s[2020]["tasa"] == pytest.approx(9 / 150)


def test_later_exit_year_below_the_minimum_publishes_no_rate_and_a_half_year_is_not_a_year():
    adm = "202010"
    expo = _expo(_filas("P1", "F1", adm, 3, "dejo_ucn", 1), _filas("P1", "F1", adm, 3, "sigue", 9),
                 _filas("P1", "F1", adm, 4, "sigue", 10))
    s = {f["anio"]: f for f in _h(expo)["programas"]["P1"]["salida"]}
    assert s[2021]["n_riesgo"] == 20 and s[2021]["tasa"] is None
    corta = QT.historia(expo, {"P1": 2}, hasta="202110", ventana=("202110", "202110"), ultimo_periodo="202110")
    assert 2021 not in {f["anio"] for f in corta["programas"]["P1"]["salida"]}


def test_pooled_window_measures_use_only_rows_of_the_window():
    expo = _expo(_cohorte_2021(adm="202010", n=50, elim1=10, dejo1=0, elim2=0, cambio2=0), _cohorte_2021(adm="202110"))
    h = QT.historia(expo, {"P1": 2}, hasta=HASTA, ventana=("202110", HASTA), ultimo_periodo=HASTA)
    # slot 1 of the window: only the 2021 cohort (202110); slot 2 (202120): the 2021 cohort and slot 2 of the 2020 cohort is 202020 (outside)
    ag = h["programas"]["P1"]["agrupada"]
    assert ag["retencion"] == pytest.approx(0.8) and ag["n"] == 40


def test_document_is_aggregates_only_and_json_serializable():
    h = _h(_cohorte_2021())
    assert MQ.claves_de_persona(h) == []
    assert h["anio_desde"] == 2015 and h["min_n"] == 30 and h["ventana"] == ["202110", HASTA]
    assert h["programas"]["P1"]["facultad"] == "F1"
    json.loads(MQ.a_json(h))


def test_entry_cohorts_before_the_first_period_are_left_out():
    adm = "201420"                                                # entry year 2015, but its slot 1 lies before PRIMER_PERIODO
    expo = _expo(_filas("P1", "F1", adm, 2, "sigue", 40))
    expo = expo[expo["periodo"] >= QT.PRIMER_PERIODO]
    assert "P1" not in _h(expo)["programas"]


def _bloque(prog, adm, j, n, salen):
    return _expo(_filas(prog, "F1", adm, j, "dejo_ucn", salen), _filas(prog, "F1", adm, j, "sigue", n - salen))


def test_later_exit_year_is_dropped_while_the_cohorts_do_not_cover_every_slot():
    # duracion 2: slots 3..4. The first cohort enters 201510, so 2016 holds only its j = 3-4 and no older cohort: left-truncated, and its hazard
    # (half of them leave) would show a huge positive deviation against the pooled window (2 %).
    expo = _expo(_bloque("P1", "201510", 3, 40, 20), _bloque("P1", "201510", 4, 40, 20),
                 _bloque("P1", "202110", 3, 100, 2), _bloque("P1", "202110", 4, 100, 2))
    h = _h(expo, ventana=("202210", "202220"))["programas"]["P1"]
    assert 2016 not in {f["anio"] for f in h["salida"]}
    assert {f["anio"] for f in h["salida"]} == {2022} and h["agrupada"]["salida_posterior"] == pytest.approx(0.02)
    assert h["salida"][0]["tasa"] == pytest.approx(0.02)


def test_later_exit_year_is_standardized_by_slot_with_the_window_mix():
    # window 2022-2023: slot 3 holds 400 of 600 people at risk, slot 4 the other 200. Both years have the same hazard per slot (2 % and 4 %) but
    # a different mix of slots (100/100 against 300/100): standardized, they are the same number as the window.
    expo = _expo(_bloque("P1", "202110", 3, 50, 1), _bloque("P1", "202120", 3, 50, 1), _bloque("P1", "202020", 4, 50, 2), _bloque("P1", "202110", 4, 50, 2),
                 _bloque("P1", "202210", 3, 150, 3), _bloque("P1", "202220", 3, 150, 3), _bloque("P1", "202120", 4, 50, 2), _bloque("P1", "202210", 4, 50, 2))
    h = _h(expo, hasta="202320", ventana=("202210", "202320"))["programas"]["P1"]
    esperado = (400 * 0.02 + 200 * 0.04) / 600
    assert h["agrupada"]["salida_posterior"] == pytest.approx(esperado)
    s = {f["anio"]: f for f in h["salida"]}
    assert s[2022]["tasa"] == pytest.approx(esperado) and s[2023]["tasa"] == pytest.approx(esperado)
    assert s[2022]["n_riesgo"] == 200 and s[2023]["n_riesgo"] == 400
