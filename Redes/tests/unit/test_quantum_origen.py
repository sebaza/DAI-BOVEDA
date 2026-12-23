"""Backtest origins built with what was on record at their date (``evaluation.quantum_origen``): no database."""
import pandas as pd
import pytest

from evaluation import quantum_documento as QD
from evaluation import quantum_matricula as QM
from evaluation import quantum_origen as QO
from evaluation import quantum_tasas as QT
from pipelines.marts.rules import base_ordinal
from pipelines.snapshots import features_t3 as F3

MATRICULADO, SALE, EGRESA = "N", "R", "G"
TRASLADOS = pd.DataFrame(columns=["origen_episodio_id", "destino_episodio_id", "cod_programa_origen", "cod_programa_destino",
                                  "primer_periodo_destino", "cuenta_abandono"])
TITULOS = pd.DataFrame(columns=["persona_key", "codigo_carrera", "episodio_id", "fecha_titulacion"])
SIN_TITULO = pd.DataFrame(columns=["persona_key", "episodio_id", "periodo"])


def _per(adm, j):
    return QT.periodo_de_slot(adm, j)


def _hechos(historias):
    """``{episode: (admission, {slot: state})}`` as the frames of ``cargar_hechos``."""
    ep = pd.DataFrame([{"episodio_id": i, "persona_key": f"p{i}", "cod_programa": "100", "periodo_admision": adm, "cod_admision": "PS",
                        "catalogo_inicial": "201510", "id_nivel": 1} for i, (adm, _) in historias.items()])
    es = pd.DataFrame([{"persona_key": f"p{i}", "episodio_id": i, "periodo": _per(adm, j), "cod_estado": e, "es_correccion_sistema": False}
                       for i, (adm, estados) in historias.items() for j, e in estados.items()])
    es["episodio_id"] = es["episodio_id"].astype("Int64")
    return {"episodios": ep, "estados": es, "titulacion": SIN_TITULO}


def _final(hechos, corte="202610"):
    """The T3 population of the document (events resolved with everything up to ``corte``)."""
    u = F3.unidades_t3(hechos["episodios"], hechos["estados"], hechos["titulacion"])
    e = F3.resolver_eventos(F3.hechos_episodio(u.pop, u.estados, u.egreso, _per(corte, 2)))
    d = u.pop[["episodio_id", "persona_key", "cod_programa", "periodo_admision"]].reset_index(drop=True)
    e = e.loc[d["episodio_id"]].reset_index(drop=True)
    return d.assign(tiempo=e["tiempo"], causa=e["causa"], salida_tipo=e["salida_tipo"], seguimiento_max=e["seguimiento_max"], cambio_programa=False,
                    eliminado=False, ultimo_e=False, ultimo_causal=None, reingreso=False, matriculado_actual=True, facultad="Ingeniería",
                    duracion_nominal_sem=10, episodio_especialidad_id=None, programa="ICI", sede=1)


def _seguidos(desde, hasta):
    return {j: MATRICULADO for j in range(desde, hasta + 1)}


# origin 202110 is slot 5 of a 201910 admission
VUELVE = {**_seguidos(1, 4), 5: SALE, **_seguidos(8, 15)}          # exit on record at 202110, enrolled again from 202220
SE_VA = {**_seguidos(1, 4), 5: SALE}
SIGUE = _seguidos(1, 15)
AUSENTE = {**_seguidos(1, 3), **_seguidos(8, 15)}                  # no state at 202020 and 202110, back at 202220


def _indice(d):
    return d.set_index("episodio_id")


def test_an_exit_undone_later_is_an_exit_at_the_origin():
    h = _hechos({1: ("201910", VUELVE), 2: ("201910", SE_VA), 3: ("201910", SIGUE)})
    t3 = _final(h)
    assert _indice(t3)["causa"].to_dict() == {1: 0, 2: 2, 3: 0}                                       # the final data know that 1 came back
    assert _indice(QT.censurar_en(t3, TRASLADOS, "202110"))["causa"].to_dict() == {1: 0, 2: 2, 3: 0}  # and the older rule lets the origin know it
    c = _indice(QO.conocido_en(t3, TRASLADOS, h, "202110"))
    assert c["causa"].to_dict() == {1: 2, 2: 2, 3: 0} and c.loc[1, "tiempo"] == 5 and c.loc[1, "salida_tipo"] == "explicita"


def test_whoever_is_back_by_the_origin_is_open_again():
    h = _hechos({1: ("201910", VUELVE), 2: ("201910", SE_VA)})
    c = _indice(QO.conocido_en(_final(h), TRASLADOS, h, "202310"))
    assert c["causa"].to_dict() == {1: 0, 2: 2} and c.loc[1, "tiempo"] == 9


def test_an_absence_is_an_exit_until_the_person_returns():
    h = _hechos({1: ("201910", AUSENTE)})
    t3 = _final(h)
    assert t3["causa"].tolist() == [0]
    c = QO.conocido_en(t3, TRASLADOS, h, "202110").iloc[0]
    assert (c["causa"], c["tiempo"], c["salida_tipo"]) == (2, 4, "ausencia")


def test_what_happens_after_the_origin_changes_nothing():
    antes = {1: ("201910", VUELVE), 2: ("201910", SE_VA), 3: ("201910", SIGUE), 4: ("202010", _seguidos(1, 8))}
    despues = {i: (adm, {j: e for j, e in s.items() if _per(adm, j) <= "202110"}) for i, (adm, s) in antes.items()}
    despues = {i: (adm, {**s, 14: EGRESA}) for i, (adm, s) in despues.items()}
    a, b = ((lambda h: QO.conocido_en(_final(h), TRASLADOS, h, "202110"))(_hechos(x)) for x in (antes, despues))
    pd.testing.assert_frame_equal(a[["episodio_id", "tiempo", "causa", "salida_tipo"]], b[["episodio_id", "tiempo", "causa", "salida_tipo"]])


def test_the_program_length_is_the_one_known_at_the_origin():
    h = _hechos({1: ("202310", _seguidos(1, 7)), 2: ("201910", SIGUE)})
    t3 = _final(h)
    t3["duracion_nominal_sem"] = t3["episodio_id"].map({1: 10, 2: 12})                               # shortened for the 2023 admissions
    mat = pd.DataFrame(columns=["anio", "sem", "cod_programa", "persona_key"])
    c = QO.conocido_en(t3, TRASLADOS, h, "202110")
    assert QT.entradas_backtest(t3, TRASLADOS, TITULOS, mat, "202110", conocido=c)["duracion_nominal_sem"] == {"100": 12}


def test_facts_of_other_data_are_refused():
    h = _hechos({1: ("201910", SIGUE), 2: ("201910", SIGUE)})
    t3 = _final(h)
    with pytest.raises(ValueError, match="same data"):
        QO.conocido_en(t3, TRASLADOS, {**h, "episodios": h["episodios"][h["episodios"]["episodio_id"] == 1]}, "202110")


# ------------------------------------------------------------------------------------------------------ in the document
@pytest.fixture(scope="module")
def entradas():
    historias, i = {}, 0
    for anio in range(2015, 2027):
        adm, hasta = f"{anio}10", base_ordinal("202610") - base_ordinal(f"{anio}10") + 1
        for k in range(8):
            i += 1
            s = {0: {**_seguidos(1, 10), 11: EGRESA}, 1: {**_seguidos(1, 2), 3: SALE}, 2: {**_seguidos(1, 2), 3: SALE, **_seguidos(6, 20)}}.get(k, _seguidos(1, 20))
            historias[i] = (adm, {j: e for j, e in s.items() if j <= hasta})
    h = _hechos(historias)
    t3 = _final(h)
    mat = h["estados"][h["estados"]["cod_estado"] == MATRICULADO]
    mat = pd.DataFrame({"persona_key": mat["persona_key"], "cod_programa": "100", "anio": mat["periodo"].str[:4].astype(int), "sem": mat["periodo"].str[4:]})
    dic = pd.DataFrame({"nombre_programa": ["ICI"], "facultad_nombre": ["Ingeniería"], "sede": ["2"]}, index=["100"])
    return {"t3": t3, "traslados": TRASLADOS, "titulos": TITULOS, "matricula": mat, "programas": dic, "especialidad": {}, "admision": {}, "hechos": h}


def _sin(entradas, clave):
    return {k: v for k, v in entradas.items() if k != clave}


def test_the_projection_inputs_do_not_change(entradas):
    con, sin = QD.construir_con(entradas, None), QD.construir_con(_sin(entradas, "hechos"), None)
    assert con["programas"] == sin["programas"] and con["historia"] == sin["historia"]
    assert con["meta"]["huella"] == sin["meta"]["huella"]


def test_every_origin_starts_from_what_was_on_record(entradas):
    con, sin = QD.construir_con(entradas, None), QD.construir_con(_sin(entradas, "hechos"), None)
    n = lambda o: sum(r["n"] for r in o["programas"]["100"]["stock_inicial"])                          # noqa: E731
    for a, b in zip(con["backtest"]["origenes"], sin["backtest"]["origenes"]):
        assert a["conocido_en_origen"] is True and b["conocido_en_origen"] is False
        assert a["observado"] == b["observado"] and a["ingresos_reales"] == b["ingresos_reales"]        # what happened is the same
        assert n(b) - n(a) == 2                          # who left at slot 3 and returned at slot 6: the cohorts at slots 3 and 5 of the origin
        assert a["programas"]["100"]["matriculados"]["corte"] == b["programas"]["100"]["matriculados"]["corte"]


def test_the_enrolled_shares_of_an_origin_use_its_own_counts(entradas):
    conteo = QM.conteos_de(entradas)
    assert set(conteo["origenes"]) == set(QT.ORIGENES)
    assert all(c["corte"] <= o for o, x in conteo["origenes"].items() for c in x["cortes"])
    doc = QD.construir_con({k: v for k, v in entradas.items() if k not in ("especialidad", "admision")}, None)
    with pytest.raises(ValueError, match="as known at 202010"):
        QM.aplicar(doc, {"cortes": conteo["cortes"]})
