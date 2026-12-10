"""DAI Quantum D139: historical references (A) and observed range (B) of the effect levers. Deviations of each program-year from its pooled window
measure, references by program, lever resolution, descriptor and notice, package round trip and the parity guarantee without history."""
from __future__ import annotations

import copy
import hashlib
import json

import numpy as np
import pytest

from app.services.simulador.quantum import datos, historia, nucleo, serializacion
from app.services.simulador.quantum.identidad import huella
from app.services.simulador.quantum.motor import VERSION_MOTOR
from app.services.simulador.quantum.nucleo import Insumos
from app.services.simulador.quantum.palancas import Alcance, Escenario, ErrorPalanca, Palanca, _resolver_f, resolver, validar
from tests.test_quantum_api import backtest_falso, hacer_paquete
from tests.test_quantum_palancas import BASE, INMEDIATA, escenario, hacer_datos, medias_base, palanca


# ---------------------------------------------------------------------------------------------- the stored row, by hand
def _cohortes(retencion, egreso=None, n=100, desde=2018):
    return [{"anio": desde + i, "n": n, "retencion": r, "egreso_oportuno": None if egreso is None else egreso[i]} for i, r in enumerate(retencion)]


def _salida(tasas, n=400, desde=2019):
    return [{"anio": desde + i, "n_riesgo": n, "tasa": t} for i, t in enumerate(tasas)]


def _entidad(retencion, tasas, egreso=None, ag_ret=0.82, ag_sal=0.04, ag_egr=0.52, n=100):
    return {"cohortes": _cohortes(retencion, egreso, n), "salida": _salida(tasas),
            "agrupada": {"n": 400, "retencion": ag_ret, "egreso_oportuno": ag_egr if egreso is not None else None,
                         "salida_posterior": ag_sal, "n_riesgo": 2000}}


# P0 (Ingenieria): retention deviations (pp) 2018..2024 = -2, +2, -12 (pandemic), +8 (pandemic), -4, +1, +4; later exit (%) 2019..2024 = -10, +20
# (pandemic), +30 (pandemic), 0, -20, +10; timely graduation (pp) = -2, +2, 0, 0, +6, -4, +4.
P0 = _entidad([.80, .84, .70, .90, .78, .83, .86], [.036, .048, .052, .040, .032, .044], egreso=[.50, .54, .52, .52, .58, .48, .56])
# P1 (Ingenieria): only two valid years of retention (the rest below 30 people) -> uses its faculty's deviations
P1 = {"cohortes": [{"anio": 2018, "n": 100, "retencion": .84, "egreso_oportuno": None}, {"anio": 2019, "n": 100, "retencion": .80, "egreso_oportuno": None}]
      + [{"anio": a, "n": 12, "retencion": None, "egreso_oportuno": None} for a in range(2020, 2025)],
      "salida": _salida([.040, .040, .040, .040, .040, .040]), "agrupada": {"n": 300, "retencion": .82, "egreso_oportuno": None,
                                                                             "salida_posterior": .04, "n_riesgo": 1500}}
FAC_ING = _entidad([.81, .85, .72, .88, .80, .84, .85], [.039, .044, .048, .040, .036, .042], ag_ret=.82)   # deviations -1, +3, -10, +6, -2, +2, +3
# P2 (Ciencias): own history, different from the rest
P2 = _entidad([.70, .72, .60, .68, .74, .76, .66], [.020, .024, .018, .020, .016, .022], ag_ret=.70, ag_sal=.02)
FAC_CIE = _entidad([.70, .72, .60, .68, .74, .76, .66], [.020, .024, .018, .020, .016, .022], ag_ret=.70, ag_sal=.02)


def historia_falsa():
    return copy.deepcopy({"version": 1, "anio_desde": 2015, "min_n": 30, "ventana": ["202120", "202610"],
                          "programas": {"P0": {"facultad": "Ingenieria", **P0}, "P1": {"facultad": "Ingenieria", **P1}, "P2": {"facultad": "Ciencias", **P2}},
                          "facultades": {"Ingenieria": FAC_ING, "Ciencias": FAC_CIE}})


def _anios(serie):
    return {f["anio"]: f for f in serie}


# ---------------------------------------------------------------------------------------------- deviations
def test_retention_deviation_is_yearly_minus_pooled_in_points_and_flags_the_pandemic():
    d = _anios(historia.desviaciones(historia_falsa(), "P0", "Ingenieria", "retencion_primer_anio"))
    assert d[2018]["valor"] == pytest.approx(-2.0) and d[2024]["valor"] == pytest.approx(4.0) and d[2021]["valor"] == pytest.approx(8.0)
    assert [a for a, f in d.items() if f["pandemia"]] == [2020, 2021] and sorted(d) == list(range(2018, 2025))


def test_later_exit_deviation_is_the_relative_change_in_percent():
    d = _anios(historia.desviaciones(historia_falsa(), "P0", "Ingenieria", "salida_posterior"))
    assert d[2019]["valor"] == pytest.approx(-10.0) and d[2021]["valor"] == pytest.approx(30.0) and d[2023]["valor"] == pytest.approx(-20.0)


def test_timely_graduation_deviation_is_in_points():
    d = _anios(historia.desviaciones(historia_falsa(), "P0", "Ingenieria", "egreso_oportuno"))
    assert d[2022]["valor"] == pytest.approx(6.0) and d[2023]["valor"] == pytest.approx(-4.0)


def test_a_year_below_thirty_people_does_not_count():
    h = historia_falsa()
    h["programas"]["P0"]["cohortes"][3] = {"anio": 2021, "n": 29, "retencion": .99, "egreso_oportuno": None}
    h["programas"]["P0"]["salida"][5] = {"anio": 2024, "n_riesgo": 29, "tasa": .5}
    assert 2021 not in _anios(historia.desviaciones(h, "P0", "Ingenieria", "retencion_primer_anio"))
    assert 2024 not in _anios(historia.desviaciones(h, "P0", "Ingenieria", "salida_posterior"))


def test_program_with_fewer_than_three_valid_years_uses_its_faculty():
    d = _anios(historia.desviaciones(historia_falsa(), "P1", "Ingenieria", "retencion_primer_anio"))
    assert sorted(d) == list(range(2018, 2025)) and d[2018]["valor"] == pytest.approx(-1.0) and d[2020]["valor"] == pytest.approx(-10.0)


def test_program_missing_from_the_history_uses_its_faculty_and_a_faculty_without_history_gives_nothing():
    assert len(historia.desviaciones(historia_falsa(), "NUEVO", "Ciencias", "retencion_primer_anio")) == 7
    assert historia.desviaciones(historia_falsa(), "NUEVO", "Derecho", "retencion_primer_anio") == []
    assert historia.desviaciones(None, "P0", "Ingenieria", "retencion_primer_anio") == []


# ---------------------------------------------------------------------------------------------- references
def test_references_exclude_the_pandemic_years_and_follow_each_lever_direction():
    h = historia_falsa()
    ret = historia.desviaciones(h, "P0", "Ingenieria", "retencion_primer_anio")
    assert historia.referencia(ret, "retencion_primer_anio", "mejor") == pytest.approx(4.0)    # not the +8 of 2021
    assert historia.referencia(ret, "retencion_primer_anio", "peor") == pytest.approx(-4.0)    # not the -12 of 2020
    assert historia.referencia(ret, "retencion_primer_anio", "reciente") == pytest.approx((-4 + 1 + 4) / 3)
    sal = historia.desviaciones(h, "P0", "Ingenieria", "salida_posterior")
    assert historia.referencia(sal, "salida_posterior", "mejor") == pytest.approx(-20.0)       # lowest exit hazard is the best
    assert historia.referencia(sal, "salida_posterior", "peor") == pytest.approx(10.0)         # not the +30 of 2021
    assert historia.referencia(sal, "salida_posterior", "reciente") == pytest.approx((0 - 20 + 10) / 3)


def test_reference_needs_at_least_one_non_pandemic_year():
    solo = [{"anio": 2020, "valor": 3.0, "pandemia": True}, {"anio": 2021, "valor": 1.0, "pandemia": True}]
    assert historia.referencia(solo, "retencion_primer_anio", "mejor") is None and historia.referencia([], "retencion_primer_anio", "peor") is None


def test_each_program_gets_its_own_reference_value():
    valores, sin = historia.valores_por_programa(historia_falsa(), hacer_datos(), "retencion_primer_anio", "mejor")
    # P0: own best +4; P1: faculty Ingenieria best (non-pandemic) +3; P2: own best +6
    assert valores.tolist() == pytest.approx([4.0, 3.0, 6.0]) and sin == []


# ---------------------------------------------------------------------------------------------- lever: schema, validation, resolution
def _ref(tipo, ref, alcance=None, valor=0.0, unidad=None):
    return Palanca(tipo=tipo, alcance=alcance or Alcance(tipo="ucn"), valor=valor, unidad=unidad or ("pp" if tipo != "salida_posterior" else "porcentaje"),
                   aplicacion=INMEDIATA, referencia=ref)


def test_lever_reference_is_optional_and_a_scenario_without_it_dumps_as_before():
    p = palanca("retencion_primer_anio", 2.0, "pp")
    assert p.referencia is None and "referencia" not in p.model_dump(mode="json") and "referencia" not in p.model_dump()
    assert _ref("retencion_primer_anio", "mejor").model_dump(mode="json")["referencia"] == "mejor"
    with pytest.raises(ValueError):
        _ref("retencion_primer_anio", "optimista")


def test_fingerprint_changes_with_the_reference_and_is_unchanged_without_it():
    e0 = escenario([palanca("retencion_primer_anio", 0.0, "pp")])
    mejor, peor = (escenario([_ref("retencion_primer_anio", r)]) for r in ("mejor", "peor"))
    assert len({huella(e0, "v1"), huella(mejor, "v1"), huella(peor, "v1")}) == 3
    doc = {"escenario": e0.model_dump(mode="json"), "version_datos": "v1", "version_motor": VERSION_MOTOR, "d131": ""}
    esperado = hashlib.sha256(json.dumps(doc, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")).hexdigest()
    assert huella(e0, "v1") == esperado and '"referencia"' not in json.dumps(doc)


@pytest.mark.parametrize("tipo,unidad", [("egreso_oportuno", "pp"), ("matricula_nueva", "porcentaje"), ("arancel", "porcentaje")])
def test_reference_is_refused_on_other_levers(tipo, unidad):
    with pytest.raises(ErrorPalanca, match="referencia"):
        validar(escenario([_ref(tipo, "mejor", unidad=unidad)]), hacer_datos(), {}, BASE, historia=historia_falsa())


def test_reference_without_history_is_refused():
    with pytest.raises(ErrorPalanca, match="historia"):
        validar(escenario([_ref("retencion_primer_anio", "peor")]), hacer_datos(), {}, BASE, historia=None)
    validar(escenario([_ref("retencion_primer_anio", "peor", valor=99.0)]), hacer_datos(), {}, BASE, historia=historia_falsa())   # valor is ignored


def test_retention_reference_applies_each_programs_own_value():
    h, d = historia_falsa(), hacer_datos()
    con_ref, avisos = resolver(escenario([_ref("retencion_primer_anio", "mejor")]), d, {}, BASE, historia=h)
    valores = [4.0, 3.0, 6.0]
    for i, v in enumerate(valores):
        manual, _ = resolver(escenario([palanca("retencion_primer_anio", v, "pp", Alcance(tipo="carreras", valores=[d.programas[i]]))]), d, {}, BASE)
        assert np.allclose(con_ref.mult[:, i], manual.mult[:, i], rtol=0, atol=1e-12)
    assert not np.allclose(con_ref.mult[:, 0], con_ref.mult[:, 2]) and "supuesto_efecto" in avisos


def test_later_exit_reference_scales_each_program_by_its_own_percent():
    d = hacer_datos()
    con_ref, _ = resolver(escenario([_ref("salida_posterior", "peor")]), d, {}, BASE, historia=historia_falsa())
    # worst non-pandemic year: P0 +10 %, P1 uses Ingenieria (faculty +3 deviations are retention; exit worst = +10 %?) checked against a manual lever
    valores, _ = historia.valores_por_programa(historia_falsa(), d, "salida_posterior", "peor")
    assert valores[0] == pytest.approx(10.0)
    for i, v in enumerate(valores):
        manual, _ = resolver(escenario([palanca("salida_posterior", float(v), "porcentaje", Alcance(tipo="carreras", valores=[d.programas[i]]))]), d, {}, BASE)
        assert np.allclose(con_ref.mult[:, i], manual.mult[:, i], rtol=0, atol=1e-12)


def test_reference_follows_the_timing_of_the_lever():
    d = hacer_datos()
    gradual = Palanca(tipo="retencion_primer_anio", alcance=Alcance(tipo="ucn"), valor=0.0, unidad="pp", referencia="mejor",
                      aplicacion={"modo": "gradual", "desde": 2027, "hasta": 2028})
    a, _ = resolver(escenario([gradual]), d, {}, BASE, historia=historia_falsa())
    plena, _ = resolver(escenario([_ref("retencion_primer_anio", "mejor")]), d, {}, BASE, historia=historia_falsa())
    assert not np.allclose(a.mult[2], plena.mult[2]) and np.allclose(a.mult[-1], plena.mult[-1], rtol=0, atol=1e-12)


def test_program_without_a_usable_history_gets_zero_and_a_notice():
    h = historia_falsa()
    h["programas"]["P2"]["cohortes"] = []
    h["facultades"]["Ciencias"]["cohortes"] = []
    _, avisos = resolver(escenario([_ref("retencion_primer_anio", "mejor")]), hacer_datos(), {}, BASE, historia=h)
    assert "referencia_sin_historia:P2" in avisos


def test_array_target_of_the_solver_equals_the_scalar_one_bitwise():
    d = hacer_datos()
    from app.services.simulador.quantum.palancas import _medias, _tope_factor, _EVENTOS_SALIDA

    medias = _medias(np.asarray(d.alfa))
    tope = _tope_factor(medias, _EVENTOS_SALIDA)
    dur = np.rint(d.duracion_nominal).astype(np.int64)
    f1, s1 = _resolver_f("retencion_primer_anio", medias, tope, dur, 2.5)
    f2, s2 = _resolver_f("retencion_primer_anio", medias, tope, dur, np.full(3, 2.5))
    assert np.array_equal(f1, f2) and np.array_equal(s1, s2)
    f3, s3 = _resolver_f("retencion_primer_anio", medias, tope, dur, np.array([2.5, 0.0, 2.5]))
    assert f3[1] == 1.0 and not s3[1] and f3[0] == f1[0]


# ---------------------------------------------------------------------------------------------- descriptor
def _insumos(con_historia=True):
    p = hacer_paquete()
    return Insumos(version_datos="v1", paquete=p if not con_historia else _con_historia(p), vacantes={}, fin=None, bt=backtest_falso())


def _con_historia(p):
    import dataclasses

    h = historia_falsa()
    # the synthetic package has programs A, B (Ingenieria) and C (Ciencias)
    h["programas"] = copy.deepcopy({"A": {"facultad": "Ingenieria", **P0}, "B": {"facultad": "Ingenieria", **P1}, "C": {"facultad": "Ciencias", **P2}})
    return dataclasses.replace(p, historia=h)


def _descriptor(b, tipo):
    return next(x for x in b.palancas if x.tipo == tipo)


def test_descriptor_has_no_base_nor_history_without_them_in_the_package():
    d = _descriptor(nucleo.base(_insumos(False), "ucn", ""), "retencion_primer_anio")
    assert d.historico is None and d.base is not None                     # the base comes from the engine rates, not from the history


def test_descriptor_base_is_the_entrant_weighted_engine_curve_in_percent():
    ins = _insumos()
    from app.services.simulador.quantum.palancas import _curva, _medias, _tope_factor, _EVENTOS_SALIDA, _EVENTOS_EGRESO

    m = ins.paquete.motor
    medias = _medias(np.asarray(m.alfa))
    dur = np.rint(m.duracion_nominal).astype(np.int64)
    w = np.asarray(ins.paquete.ingresos_base)
    ret = 1.0 - _curva("retencion_primer_anio", medias, _tope_factor(medias, _EVENTOS_SALIDA), dur, np.ones(3))
    egr = _curva("egreso_oportuno", medias, _tope_factor(medias, _EVENTOS_EGRESO), dur, np.ones(3))
    b = nucleo.base(ins, "ucn", "")
    assert _descriptor(b, "retencion_primer_anio").base == pytest.approx(100.0 * float(np.average(ret, weights=w)))
    assert _descriptor(b, "egreso_oportuno").base == pytest.approx(100.0 * float(np.average(egr, weights=w)))
    s = _descriptor(b, "salida_posterior").base
    assert 0.0 < s < 100.0
    solo_c = nucleo.base(ins, "carreras", "C")
    assert _descriptor(solo_c, "retencion_primer_anio").base == pytest.approx(100.0 * float(ret[2]))


def test_descriptor_history_is_the_entrant_weighted_band_of_the_scope():
    ins = _insumos()
    b = nucleo.base(ins, "ucn", "")
    h = _descriptor(b, "retencion_primer_anio").historico
    assert (h.desde, h.hasta, h.poco_firme) == (2018, 2024, False) and [x.anio for x in h.anios] == list(range(2018, 2025))
    # equal base entrants: the scope value of 2018 is the mean of A (-2), B (faculty: -1) and C (own: -0 from .70 vs .70)
    d = historia.desviaciones(ins.paquete.historia, "A", "Ingenieria", "retencion_primer_anio")
    esperado = {x.anio: x.valor for x in h.anios}
    assert esperado[2018] == pytest.approx((-2.0 + -1.0 + 0.0) / 3.0)
    assert h.minimo == pytest.approx(min(esperado.values())) and h.maximo == pytest.approx(max(esperado.values()))
    assert [x.anio for x in h.anios if x.pandemia] == [2020, 2021] and d
    # the band keeps the pandemic years even though they are not references
    assert h.minimo <= min(x.valor for x in h.anios if not x.pandemia) and h.maximo >= max(x.valor for x in h.anios if not x.pandemia)


def test_descriptor_references_are_the_weighted_mean_of_the_program_references():
    ins = _insumos()
    h = _descriptor(nucleo.base(ins, "ucn", ""), "retencion_primer_anio").historico
    valores, _ = historia.valores_por_programa(ins.paquete.historia, ins.paquete.motor, "retencion_primer_anio", "mejor")
    assert h.referencias.mejor == pytest.approx(float(valores.mean()))
    solo = _descriptor(nucleo.base(ins, "carreras", "A"), "retencion_primer_anio").historico
    assert solo.referencias.mejor == pytest.approx(4.0) and solo.referencias.peor == pytest.approx(-4.0)


def test_descriptor_of_timely_graduation_has_a_band_but_no_references_and_is_flagged_weak():
    h = _descriptor(nucleo.base(_insumos(), "carreras", "A"), "egreso_oportuno").historico
    assert h.poco_firme is True and h.referencias is None and h.minimo == pytest.approx(-4.0) and h.maximo == pytest.approx(6.0)


def test_other_levers_have_no_base_nor_history_in_the_descriptor():
    b = nucleo.base(_insumos(), "ucn", "")
    for t in ("matricula_nueva", "vacantes"):
        x = _descriptor(b, t)
        assert x.base is None and x.historico is None


# ---------------------------------------------------------------------------------------------- notice outside the observed range
def _avisos(ins, palancas):
    return nucleo.ejecutar(ins, escenario(palancas, horizonte=3, realizaciones=20)).avisos


def test_manual_value_outside_the_observed_band_adds_a_non_blocking_notice():
    ins = _insumos()
    band = _descriptor(nucleo.base(ins, "ucn", ""), "retencion_primer_anio").historico
    fuera = _avisos(ins, [palanca("retencion_primer_anio", band.maximo + 1.0, "pp")])
    dentro = _avisos(ins, [palanca("retencion_primer_anio", (band.minimo + band.maximo) / 2, "pp")])
    assert "fuera_de_lo_observado:retencion_primer_anio" in fuera and "fuera_de_lo_observado:retencion_primer_anio" not in dentro
    assert "supuesto_efecto" in fuera
    assert "fuera_de_lo_observado:retencion_primer_anio" in _avisos(ins, [palanca("retencion_primer_anio", band.minimo - 0.5, "pp")])


def test_notice_uses_the_scope_of_the_lever_and_skips_zero_references_and_missing_history():
    ins = _insumos()
    solo_a = Alcance(tipo="carreras", valores=["A"])
    assert "fuera_de_lo_observado:retencion_primer_anio" not in _avisos(ins, [palanca("retencion_primer_anio", 5.0, "pp", solo_a)])   # A: max +8 (2021)
    assert "fuera_de_lo_observado:retencion_primer_anio" in _avisos(ins, [palanca("retencion_primer_anio", 9.0, "pp", solo_a)])
    assert "fuera_de_lo_observado:salida_posterior" in _avisos(ins, [palanca("salida_posterior", 45.0, "porcentaje")])
    assert not [a for a in _avisos(ins, [palanca("retencion_primer_anio", 0.0, "pp")]) if a.startswith("fuera_de")]
    assert not [a for a in _avisos(ins, [_ref("retencion_primer_anio", "mejor")]) if a.startswith("fuera_de")]
    assert not [a for a in _avisos(_insumos(False), [palanca("retencion_primer_anio", 19.0, "pp")]) if a.startswith("fuera_de")]


# ---------------------------------------------------------------------------------------------- run, package, parity
def test_a_reference_scenario_runs_and_differs_from_the_base():
    ins = _insumos()
    r = nucleo.ejecutar(ins, escenario([_ref("retencion_primer_anio", "mejor"), _ref("salida_posterior", "mejor")], horizonte=3, realizaciones=20))
    assert r.acumulado["egresos"] != 0 or r.diferencia_pct[-1] != 0
    again = nucleo.ejecutar(ins, escenario([_ref("retencion_primer_anio", "mejor"), _ref("salida_posterior", "mejor")], horizonte=3, realizaciones=20))
    assert again is r


def test_package_round_trip_keeps_the_history_and_an_old_package_still_loads():
    ins = _insumos()
    doc = json.loads(json.dumps(serializacion.insumos_a_json(ins), allow_nan=False))
    assert serializacion.insumos_de_json(doc).paquete.historia == ins.paquete.historia
    viejo = copy.deepcopy(doc)
    del viejo["paquete"]["campos"]["historia"]
    assert serializacion.insumos_de_json(viejo).paquete.historia is None
    e = escenario([_ref("retencion_primer_anio", "reciente")], horizonte=3, realizaciones=20)
    nucleo.limpiar_caches()
    a = nucleo.ejecutar(ins, e)
    nucleo.limpiar_caches()
    b = nucleo.ejecutar(serializacion.insumos_de_json(doc), e)
    assert a.model_dump() == b.model_dump()


def test_without_history_existing_scenarios_are_bit_identical_to_the_legacy_path():
    """No historia in the package: every existing lever resolves exactly as before D139 (the scalar solver path is untouched)."""
    d = hacer_datos()
    for tipo, valor, unidad in (("retencion_primer_anio", 3.0, "pp"), ("salida_posterior", -15.0, "porcentaje"), ("egreso_oportuno", 4.0, "pp")):
        sin, av_sin = resolver(escenario([palanca(tipo, valor, unidad)]), d, {}, BASE)
        con_none, av_none = resolver(escenario([palanca(tipo, valor, unidad)]), d, {}, BASE, historia=None)
        assert np.array_equal(sin.mult, con_none.mult) and np.array_equal(sin.ingresos, con_none.ingresos) and av_sin == av_none
        assert not [a for a in av_sin if a.startswith("fuera_de")]
    e = escenario([palanca("retencion_primer_anio", 3.0, "pp"), palanca("matricula_nueva", 5.0, "porcentaje")], horizonte=3, realizaciones=20)
    a = nucleo.ejecutar(_insumos(False), e)
    nucleo.limpiar_caches()
    b = nucleo.ejecutar(_insumos(True), e)
    assert a.model_dump(exclude={"avisos"}) == b.model_dump(exclude={"avisos"})                 # history only adds notices


def test_history_row_is_not_a_program_when_the_package_is_assembled():
    filas = [{"cod_programa": "meta", "facultad": "x", "contenido": {"corte": "202610"}},
             {"cod_programa": "backtest", "facultad": "x", "contenido": {"origenes": []}},
             {"cod_programa": "historia", "facultad": "x", "contenido": historia_falsa()}]
    for cod, p in (("A", "Ingenieria"), ("B", "Ciencias")):
        from tests.test_quantum_api import _programa

        filas.append({"cod_programa": cod, "facultad": p, "contenido": {**_programa(cod, p, "Coquimbo"), "nombre": cod, "ingresos_base": 100}})
    paquete = datos._paquete(filas, "vX")
    assert paquete.motor.programas == ("A", "B") and paquete.historia == historia_falsa()
    assert datos._paquete(filas[:2] + filas[3:], "vX").historia is None
