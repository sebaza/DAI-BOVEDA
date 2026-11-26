"""Schema of the «Histórico» view: the new blocks are additive and an old document still validates (no database)."""
from __future__ import annotations

from app.services.neural import schemas

CUADRE = {
    "indicador": "retencion_1er_anio", "fuente": "SIES (dai_indicadores.mv_retencion_carrera)", "periodo": "cohortes 2015 a 2019",
    "nivel_oficial": "ucn", "oficial": {"numerador": 8318, "denominador": 10258, "pct": 0.81},
    "neural": {"numerador": 11690, "denominador": 12653, "pct": 0.92},
    "diferencia": [{"concepto": "reingreso_otra_carrera", "etiqueta": "Reingresos", "n": -2185},
                   {"concepto": "otra_diferencia", "etiqueta": "Otras diferencias de registro", "n": -210}]}
EMBUDO = {"egresados": 4753, "matriculados": 1620, "cambio_programa": 1657, "dejaron_ucn": 1837, "eliminados": 2786,
          "sin_informacion": 0}


def _documento_antiguo() -> dict:
    """What Pages serves today: none of the fields of this change."""
    return {
        "disponible": True, "filtro": "Toda la UCN", "filtros": ["Toda la UCN"], "cohortes": {"semestres": [2015, 2020]},
        "semestres": {"n": 100, "bajas": 40, "bajas_primer_anio": 20, "pct_bajas_primer_anio": 0.5, "pct_bajas": 0.4,
                      "filas": [{"semestre": 1, "dejan": 10, "eliminados": 2, "pct_dejan": 0.1, "pct_eliminados": 0.02}]},
        "siguieron": {"n": 50, "siguieron": 45, "esperados": 44.0, "pct_siguieron": 0.9, "pct_esperado": 0.88, "diferencia": 1.0},
        "por_facultad": [],
        "eliminados": {"totales": [{"anio": 2025, "eliminados": 629}], "anios": [], "anio_reglamento": 2025,
                       "clave": {"anio": 2025, "eliminados": 629}},
        "causales_programa": {"desde": "201610", "hasta": "202520", "nivel": "facultad", "filas": []},
        "tiempo_egreso": {"regla_duracion": "regla", "filas": [
            {"cod_programa": "P1", "programa": "Uno", "n": 30, "duracion_nominal_sem": 8, "pct_a_tiempo": 0.5}]},
        "aviso": "aviso", "notas": []}


def test_documento_antiguo_sigue_valido():
    v = schemas.HistoricoVista.model_validate(_documento_antiguo())
    assert v.trayectoria is None and v.horizonte_sem is None
    assert v.eliminados.por_anio == [] and v.eliminados.anio_resumen is None
    assert v.siguieron.cuadre == [] and v.siguieron.sin_facultad is None
    assert v.semestres.filas[0].cambio_programa is None and v.semestres.filas[0].dejan_ucn is None
    assert v.tiempo_egreso.filas[0].fuera_horizonte == [] and v.tiempo_egreso.filas[0].a_tiempo is None
    assert v.tiempo_egreso.sin_duracion is None and v.tiempo_egreso.horizonte_sem is None


def test_trayectoria_y_campos_nuevos_se_sirven():
    doc = _documento_antiguo()
    doc["horizonte_sem"] = 14
    doc["trayectoria"] = {"horizonte_sem": 14, "cohortes": [2015, 2019], "n": 12653, "embudo": EMBUDO,
                          "primer_anio": {"dejaron": 1361, "cambio_programa": 398, "dejaron_ucn": 900, "eliminados": 63},
                          "cuadre": [CUADRE]}
    doc["siguieron"]["sin_facultad"] = 0
    doc["siguieron"]["cuadre"] = [CUADRE]
    doc["eliminados"]["por_anio"] = [{
        "anio": 2025, "eliminados": 629, "matriculados": 11598, "pct": 0.054, "fuente_matriculados": "banner",
        "causales": [{"grupo": "tercera", "etiqueta": "3.a oportunidad", "n": 629}],
        "cuadre": {**CUADRE, "indicador": "matricula_pregrado", "oficial": {"numerador": None, "denominador": 11645, "pct": None},
                   "neural": {"numerador": None, "denominador": 11598, "pct": None}}}]
    doc["eliminados"]["anio_resumen"] = 2025
    doc["causales_programa"]["anios"] = [{"anio": 2025, "total": 629, "filas": [{"programa": "Uno", "total": 629}]}]
    doc["tiempo_egreso"].update({"horizonte_sem": 14, "n": 12653, "egresados": 4753, "sin_duracion": {"n": 0, "egresados": 0}})
    doc["tiempo_egreso"]["filas"][0].update({"egresados": 20, "a_tiempo": 15, "mas_1": 3, "mas_2": None, "despues": 2,
                                             "fuera_horizonte": ["mas_2"]})
    doc["primer_semestre"] = {"n": 4934, "n_total": 4934, "sin_ramos": 0, "nota_asociacion": True, "filas": []}
    doc["semestres"]["filas"][0].update({"cambio_programa": 3, "dejan_ucn": 7})
    j = schemas.HistoricoVista.model_validate(doc).model_dump()
    assert j["horizonte_sem"] == 14
    assert sum(j["trayectoria"]["embudo"].values()) == j["trayectoria"]["n"]
    assert j["trayectoria"]["cuadre"][0]["diferencia"][-1]["concepto"] == "otra_diferencia"
    assert j["eliminados"]["por_anio"][0]["cuadre"]["oficial"]["numerador"] is None
    assert j["eliminados"]["por_anio"][0]["causales"][0]["n"] == 629
    assert j["causales_programa"]["anios"][0]["filas"][0]["total"] == 629
    assert j["tiempo_egreso"]["filas"][0]["fuera_horizonte"] == ["mas_2"]
    assert j["tiempo_egreso"]["sin_duracion"] == {"n": 0, "egresados": 0}
    assert j["primer_semestre"]["sin_ramos"] == 0 and j["semestres"]["filas"][0]["dejan_ucn"] == 7


def test_eliminados_academicos_sirven_volvieron_y_lo_que_va_aparte():
    doc = _documento_antiguo()
    doc["eliminados"]["por_anio"] = [{
        "anio": 2024, "eliminados": 500, "matriculados": 11000, "pct": 0.045, "fuente_matriculados": "banner",
        "causales": [{"grupo": "tercera", "etiqueta": "3.a oportunidad", "n": 500}], "volvieron": 40,
        "administrativos": 70, "administrativos_causales": [{"grupo": "no_inscribe", "etiqueta": "No inscribe asignaturas", "n": 70}],
        "otras": 3}]
    doc["causales_programa"]["anios"] = [{"anio": 2024, "total": 500, "filas": [{
        "programa": "Uno", "total": 500, "aparte": [{"grupo": "no_inscribe", "etiqueta": "No inscribe asignaturas", "n": 70}]}]}]
    j = schemas.HistoricoVista.model_validate(doc).model_dump()
    a = j["eliminados"]["por_anio"][0]
    assert (a["volvieron"], a["administrativos"], a["otras"]) == (40, 70, 3) and a["administrativos_causales"][0]["n"] == 70
    assert j["causales_programa"]["anios"][0]["filas"][0]["aparte"][0]["grupo"] == "no_inscribe"
    antiguo = schemas.HistoricoVista.model_validate(_documento_antiguo()).model_dump()
    assert antiguo["eliminados"]["por_anio"] == []


def test_primer_anio_y_medida_de_semestres_se_sirven():
    doc = _documento_antiguo()
    doc["semestres"]["medida"] = "salida_registrada"
    doc["trayectoria"] = {"horizonte_sem": 14, "cohortes": [2015, 2019], "n": 12653, "embudo": EMBUDO,
                          "primer_anio": {"dejaron": 2052, "cambio_programa": 398, "dejaron_ucn": 900, "eliminados": 63,
                                          "no_siguieron": 2052, "con_salida_registrada": 972, "sin_salida_registrada": 1080}}
    j = schemas.HistoricoVista.model_validate(doc).model_dump()
    p = j["trayectoria"]["primer_anio"]
    assert p["no_siguieron"] == 2052 == p["con_salida_registrada"] + p["sin_salida_registrada"]
    assert j["semestres"]["medida"] == "salida_registrada"
    assert schemas.HistoricoVista.model_validate(_documento_antiguo()).semestres.medida is None


def test_puente_de_siguieron_se_sirve_y_es_opcional():
    doc = _documento_antiguo()
    assert schemas.HistoricoVista.model_validate(doc).siguieron.puente is None
    doc["siguieron"]["puente"] = {"entradas": 5143, "salieron_primer_semestre": 162, "sin_t1_otro": 47, "base_modelo": 4934, "rut": "1-9"}
    p = schemas.HistoricoVista.model_validate(doc).model_dump()["siguieron"]["puente"]
    assert p["entradas"] - p["salieron_primer_semestre"] - p["sin_t1_otro"] == p["base_modelo"]
    assert "rut" not in p


def test_campos_nuevos_pasan_y_los_desconocidos_no():
    doc = _documento_antiguo()
    doc["trayectoria"] = {"horizonte_sem": 14, "cohortes": [2015, 2019], "n": 100, "embudo": {**EMBUDO, "rut": "1-9"},
                          "primer_anio": {"dejaron": 1, "cambio_programa": 0, "dejaron_ucn": 1, "eliminados": 0},
                          "cuadre": [{**CUADRE, "rut": "1-9", "diferencia": [{"concepto": "x", "etiqueta": "x", "n": 1, "rut": "1-9"}]}]}
    j = schemas.HistoricoVista.model_validate(doc).model_dump()
    assert j["trayectoria"]["embudo"]["egresados"] == 4753
    assert "rut" not in j["trayectoria"]["embudo"]
    assert "rut" not in j["trayectoria"]["cuadre"][0] and "rut" not in j["trayectoria"]["cuadre"][0]["diferencia"][0]
    doc["trayectoria"]["cuadre"][0]["por_cohorte"] = [
        {"cohorte": 2015, "oficial": {"numerador": 5, "denominador": 6}, "neural": {"numerador": 7, "denominador": 8, "rut": "1-9"}, "rut": "1-9"}]
    fila = schemas.HistoricoVista.model_validate(doc).model_dump()["trayectoria"]["cuadre"][0]["por_cohorte"][0]
    assert "rut" not in fila and "rut" not in fila["neural"]


def test_por_cohorte_y_sede_pasan():
    doc = _documento_antiguo()
    doc["trayectoria"] = {"horizonte_sem": 14, "cohortes": [2015, 2019], "n": 100, "embudo": EMBUDO,
                          "primer_anio": {"dejaron": 1, "cambio_programa": 0, "dejaron_ucn": 1, "eliminados": 0},
                          "cuadre": [{**CUADRE, "por_cohorte": [
                              {"cohorte": 2015, "oficial": {"numerador": 5, "denominador": 6}, "neural": {"numerador": 7, "denominador": 8}},
                              {"cohorte": 2016, "oficial": None, "neural": {"numerador": 0, "denominador": 0}}]}]}
    doc["tiempo_egreso"]["filas"][0]["sede"] = "Coquimbo"
    j = schemas.HistoricoVista.model_validate(doc).model_dump()
    pc = j["trayectoria"]["cuadre"][0]["por_cohorte"]
    assert pc[0] == {"cohorte": 2015, "oficial": {"numerador": 5, "denominador": 6}, "neural": {"numerador": 7, "denominador": 8}}
    assert pc[1]["oficial"] is None and pc[1]["neural"] == {"numerador": 0, "denominador": 0}
    assert j["tiempo_egreso"]["filas"][0]["sede"] == "Coquimbo"
    assert schemas.HistoricoVista.model_validate(_documento_antiguo()).tiempo_egreso.filas[0].sede is None


def test_pocos_casos_en_trayectoria_y_en_anio():
    t = schemas.HistTrayectoria.model_validate({"horizonte_sem": 14, "cohortes": [2019, 2019], "n": 8, "embudo": EMBUDO,
                                                "primer_anio": {"dejaron": 0, "cambio_programa": 0, "dejaron_ucn": 0, "eliminados": 0}})
    assert t.pocos_casos is True and t.cuadre == []
    assert schemas.HistEliminadoAnio.model_validate({"anio": 2025, "eliminados": 7}).pocos_casos is True
    assert schemas.HistEliminadoAnio.model_validate({"anio": 2025, "eliminados": 10}).pocos_casos is False


def _generaciones() -> dict:
    return {"horizonte_sem": 14, "corte": "202520", "filas": [
        {"cohorte": 2018, "n": 40, "pocos_casos": False, "estado": "cerrada", "semestres_observados": 14,
         "resultado": {"egresados": 20, "matriculados": 5, "cambio_programa": 4, "dejaron_ucn": 6, "eliminados": 4, "sin_informacion": 1},
         "siguieron_2do_anio": {"numerador": 35, "denominador": 40}},
        {"cohorte": 2024, "n": 6, "pocos_casos": False, "estado": "en_curso", "semestres_observados": 1,
         "resultado": {"egresados": 0, "cambio_programa": 1, "dejaron_ucn": 0, "eliminados": 0, "matriculado_en_plazo": 2, "matriculado_sobre_plazo": 1, "sin_matricula_actual": 2},
         "siguieron_2do_anio": None}]}


def test_generaciones_es_aditivo_y_un_documento_antiguo_sigue_valido():
    assert schemas.HistoricoVista.model_validate(_documento_antiguo()).generaciones is None
    doc = _documento_antiguo()
    doc["generaciones"] = _generaciones()
    j = schemas.HistoricoVista.model_validate(doc).model_dump()["generaciones"]
    assert j["corte"] == "202520" and [f["cohorte"] for f in j["filas"]] == [2018, 2024]
    cerrada, curso = j["filas"]
    assert sum(v for v in cerrada["resultado"].values() if v is not None) == cerrada["n"] and cerrada["pocos_casos"] is False
    assert curso["pocos_casos"] is True                                  # computed from n, whatever the document carried
    assert curso["siguieron_2do_anio"] is None and cerrada["siguieron_2do_anio"] == {"numerador": 35, "denominador": 40}
    assert sum(v for v in curso["resultado"].values() if v is not None) == curso["n"]


def test_generaciones_descarta_los_campos_que_no_estan_en_la_lista_permitida():
    doc = _documento_antiguo()
    g = _generaciones()
    g["filas"][0]["rut"] = "1-9"
    g["filas"][0]["resultado"]["persona_key"] = "x"
    g["filas"][0]["esperados"] = 3.2
    doc["generaciones"] = g
    j = schemas.HistoricoVista.model_validate(doc).model_dump()["generaciones"]["filas"][0]
    assert "rut" not in j and "esperados" not in j and "persona_key" not in j["resultado"]


def test_generaciones_reprobacion_primer_anio_es_opcional_y_conserva_solo_sus_campos():
    doc = _documento_antiguo()
    g = _generaciones()                                                  # rows without the field (older document) stay valid
    g["filas"][0]["reprobacion_primer_anio"] = {"reprobados": 120, "evaluados": 800, "semestres_contados": 2, "persona_key": "x"}
    g["filas"][1]["reprobacion_primer_anio"] = None
    g["filas"][1]["reprobacion_primer_anio_motivo"] = "pandemia"
    doc["generaciones"] = g
    cerrada, curso = schemas.HistoricoVista.model_validate(doc).model_dump()["generaciones"]["filas"]
    assert cerrada["reprobacion_primer_anio"] == {"reprobados": 120, "evaluados": 800, "semestres_contados": 2, "hasta": None}
    assert cerrada["reprobacion_primer_anio_motivo"] is None
    assert curso["reprobacion_primer_anio"] is None and curso["reprobacion_primer_anio_motivo"] == "pandemia"
    antiguo = _documento_antiguo()
    antiguo["generaciones"] = _generaciones()
    fila = schemas.HistoricoVista.model_validate(antiguo).model_dump()["generaciones"]["filas"][0]
    assert fila["reprobacion_primer_anio"] is None and fila["reprobacion_primer_anio_motivo"] is None


def test_generaciones_retencion_oficial_es_opcional_y_se_conserva():
    base = _generaciones()
    assert all(f.get("retencion_oficial") is None for f in schemas.HistGeneraciones.model_validate(base).model_dump()["filas"])   # old document
    base["filas"][0]["retencion_oficial"] = {"numerador": 33, "denominador": 38}
    base["filas"][1]["retencion_oficial"] = None
    filas = schemas.HistGeneraciones.model_validate(base).model_dump()["filas"]
    assert filas[0]["retencion_oficial"] == {"numerador": 33, "denominador": 38} and filas[1]["retencion_oficial"] is None


def test_generaciones_ramos_basicos_primer_anio_es_opcional_y_conserva_solo_sus_campos():
    g = _generaciones()                                                  # rows without the field (older document) stay valid
    assert all(f["ramos_basicos_primer_anio"] is None for f in schemas.HistGeneraciones.model_validate(g).model_dump()["filas"])
    g["filas"][0]["ramos_basicos_primer_anio"] = {
        "mat": {"reprobados": 30, "evaluados": 120, "persona_key": "x"}, "fis": {"reprobados": 5, "evaluados": 40}, "qui": None,
        "dama": {"reprobados": 1, "evaluados": 1}}
    cerrada = schemas.HistGeneraciones.model_validate(g).model_dump()["filas"][0]["ramos_basicos_primer_anio"]
    assert cerrada == {"mat": {"reprobados": 30, "evaluados": 120}, "fis": {"reprobados": 5, "evaluados": 40}, "qui": None}


def test_generaciones_ramos_por_tipo_primer_anio_es_opcional_y_conserva_solo_sus_campos():
    g = _generaciones()                                                  # rows without the field (older document) stay valid
    assert all(f["ramos_por_tipo_primer_anio"] is None for f in schemas.HistGeneraciones.model_validate(g).model_dump()["filas"])
    g["filas"][0]["ramos_por_tipo_primer_anio"] = {
        "profesional": {"reprobados": 30, "evaluados": 220, "persona_key": "x"}, "basicas": {"reprobados": 40, "evaluados": 120},
        "general": None, "otras": {"reprobados": 1, "evaluados": 12}, "extra": 1,
        "departamentos": [{"grupo": "profesional", "cod_depto": "ECIN", "nombre": "Escuela de Ingeniería", "reprobados": 30,
                           "evaluados": 220, "persona_key": "x"},
                          {"grupo": "otras", "cod_depto": None, "nombre": "Otros departamentos", "reprobados": 1, "evaluados": 12}]}
    t = schemas.HistGeneraciones.model_validate(g).model_dump()["filas"][0]["ramos_por_tipo_primer_anio"]
    assert t == {"profesional": {"reprobados": 30, "evaluados": 220}, "basicas": {"reprobados": 40, "evaluados": 120}, "general": None,
                 "otras": {"reprobados": 1, "evaluados": 12},
                 "departamentos": [{"grupo": "profesional", "cod_depto": "ECIN", "nombre": "Escuela de Ingeniería", "reprobados": 30,
                                    "evaluados": 220},
                                   {"grupo": "otras", "cod_depto": None, "nombre": "Otros departamentos", "reprobados": 1, "evaluados": 12}]}


def test_resumen_modelos_comparacion_reentrenamiento_es_opcional_y_conserva_solo_sus_campos():
    base = {"disponible": True, "generado_en": None, "aviso": "a", "modelos": [], "comparaciones": [], "arquitectura": [],
            "titulares": [], "notas": []}
    assert schemas.ResumenModelos.model_validate(base).model_dump()["comparacion_reentrenamiento"] is None
    fila = {"tarea": "t1", "k": 1, "modelo_antes": "gru_seq", "modelo_despues": "gru_seq", "metrica": "ap", "antes": 0.34,
            "despues": 0.36, "ic_lo": 0.31, "ic_hi": 0.41, "persona_key": "x"}
    j = schemas.ResumenModelos.model_validate({**base, "comparacion_reentrenamiento": [fila]}).model_dump()
    assert j["comparacion_reentrenamiento"] == [{k: v for k, v in fila.items() if k != "persona_key"}]


def test_generaciones_primer_semestre_y_habitual_a_la_fecha_son_opcionales_y_conservan_solo_sus_campos():
    g = _generaciones()
    g["filas"][0]["reprobacion_primer_anio"] = {"reprobados": 3, "evaluados": 30, "semestres_contados": 1, "hasta": "202610", "rut": "1-9"}
    g["filas"][0]["reprobacion_primer_semestre"] = {"reprobados": 3, "evaluados": 30, "semestres_contados": 1, "hasta": "202610"}
    g["filas"][0]["ramos_por_tipo_primer_semestre"] = {"basicas": {"reprobados": 1, "evaluados": 4}, "departamentos": []}
    g["filas"][0]["habitual_a_la_fecha"] = {"semestres": 1, "n_cerradas": 5, "eliminados": 0.02, "egresados": None, "nip": 1}
    doc = _documento_antiguo()
    doc["generaciones"] = g
    f0, f1 = schemas.HistoricoVista.model_validate(doc).model_dump()["generaciones"]["filas"]
    assert f0["reprobacion_primer_anio"]["hasta"] == "202610" and "rut" not in f0["reprobacion_primer_anio"]
    assert f0["reprobacion_primer_semestre"]["evaluados"] == 30
    assert f0["ramos_por_tipo_primer_semestre"]["basicas"] == {"reprobados": 1, "evaluados": 4}
    assert f0["habitual_a_la_fecha"] == {"semestres": 1, "n_cerradas": 5, "egresados": None, "cambio_programa": None, "dejaron_ucn": None, "eliminados": 0.02}
    assert f1["habitual_a_la_fecha"] is None and f1["reprobacion_primer_semestre"] is None


def test_generaciones_en_curso_publica_las_tres_partes_y_descarta_sin_cierre():
    doc = _documento_antiguo()
    g = _generaciones()
    g["filas"][1]["resultado"]["sin_cierre"] = 5                         # the removed key: not in the allow-list any more
    doc["generaciones"] = g
    curso = schemas.HistoricoVista.model_validate(doc).model_dump()["generaciones"]["filas"][1]["resultado"]
    assert (curso["matriculado_en_plazo"], curso["matriculado_sobre_plazo"], curso["sin_matricula_actual"]) == (2, 1, 2)
    assert "sin_cierre" not in curso


def test_anio_parcial_conserva_sus_marcas_y_un_documento_antiguo_sigue_valido():
    a = schemas.HistEliminadoAnio.model_validate({"anio": 2026, "eliminados": 12, "matriculados": 9000, "pct": None, "parcial": True,
                                                  "periodos_cerrados": ["202610"], "sin_tasa": "anio_parcial"}).model_dump()
    assert a["parcial"] is True and a["periodos_cerrados"] == ["202610"] and a["sin_tasa"] == "anio_parcial" and a["pct"] is None
    antiguo = schemas.HistEliminadoAnio.model_validate({"anio": 2025, "eliminados": 12}).model_dump()
    assert antiguo["parcial"] is False and antiguo["periodos_cerrados"] == [] and antiguo["sin_tasa"] is None
    assert schemas.HistTotalAnio.model_validate({"anio": 2026, "eliminados": 3, "parcial": True}).parcial is True
    assert schemas.HistTotalAnio.model_validate({"anio": 2025, "eliminados": 3}).parcial is False
    c = schemas.HistCausalesAnio.model_validate({"anio": 2026, "total": 3, "filas": [], "parcial": True, "periodos_cerrados": ["202610"]})
    assert c.parcial is True and c.periodos_cerrados == ["202610"]
