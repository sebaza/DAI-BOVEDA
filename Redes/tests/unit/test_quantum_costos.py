"""Quantum cost layer (D142, stage 1): R101 parsing, department-to-program allocation, reconciliation, gates and the mart rows.

Every figure here is synthetic: the repository is public, so no real cost per unit may appear.
"""
import contextlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path

import pytest

from evaluation import quantum_costos as QC
from evaluation import quantum_costos_cruce as CR
from pipelines.extract.sources import is_forbidden_column

AHORA = datetime(2026, 12, 15, 9, 5, tzinfo=timezone.utc)
RAIZ = Path(__file__).resolve().parents[2]
FUENTES = RAIZ / "artefactos" / "quantum_fuentes"
COMP = ("planta", "honorarios", "otros")

# Synthetic world: two faculties with programs A, B (F1) and C (F2); X is outside the model (postgraduate or discontinued).
F1, F2, F3 = "Facultad Uno", "Facultad Dos", "Facultad Tres"
FAC = {"A": F1, "B": F1, "C": F2, "Z": F3}          # Z belongs to a faculty but is not a Quantum program
QUANTUM = ["A", "B", "C"]

CRUCE = {"depto mat": (F1, "Departamento Mat"), "depto mat nocturno": (F1, "Departamento Mat"), "depto lab": (F2, "Departamento Lab")}
SIN_CRUCE = {"sindepto": "sin departamento", "programa x": "no es un departamento"}


def costo(unidad, seccion, planta=0.0, honorarios=0.0, otros=0.0, anio=2024):
    return {"anio": anio, "unidad": unidad, "seccion": seccion, "planta": float(planta), "honorarios": float(honorarios),
            "otros": float(otros), "total": float(planta + honorarios + otros)}


def ins(cod, depto, anio=2024, n=10, intentos=20, creditos=100.0, con=None):
    return {"cod_carrera": cod, "departamento": depto, "anio": str(anio), "n_estudiantes": n, "n_intentos": intentos,
            "creditos": creditos, "n_con_creditos": intentos if con is None else con}


def mat(cod, n, anio=2024):
    return {"cod_carrera": cod, "anio": str(anio), "n_estudiantes": n}


def reparto(costos, inscripciones, matricula=None, anio=2024, **kw):
    matricula = matricula if matricula is not None else [mat("A", 60), mat("B", 40), mat("C", 50)]
    return QC.repartir(costos, inscripciones, matricula, kw.pop("fac", FAC), kw.pop("quantum", QUANTUM), anio,
                       cruce=kw.pop("cruce", CRUCE), sin_cruce=kw.pop("sin_cruce", SIN_CRUCE), **kw)


def total_componente(r, c):
    return sum(p[c] for p in r["programas"].values()) + sum(b[c] for b in r["buckets"].values())


def mundo_completo():
    """Every bucket populated: a service department, a pooled one, an office, a faculty without model programs, a museum, a common cost."""
    costos = [
        costo(F1, "Departamento Mat", planta=1000, honorarios=200, otros=50),
        costo(F2, "Departamento Lab", planta=600, honorarios=60, otros=-30),
        costo(F1, F1, planta=300, honorarios=0, otros=90),
        costo(F3, F3, planta=77, honorarios=7, otros=1),
        costo("Museo", "Museo", planta=40, honorarios=4, otros=4),
        costo("Rectoría", "Unidades de Apoyo Rectoría", planta=500, honorarios=50, otros=5),
        costo("Vicerrectoría Académica", "Dirección General de Pregrado", planta=70, honorarios=7, otros=7),
    ]
    inscripciones = [ins("A", "Depto Mat", creditos=100), ins("B", "DEPTO  MAT.", creditos=50), ins("C", "Depto Mat Nocturno", creditos=50),
                     ins("X", "Depto Mat", creditos=100), ins("A", "Depto Lab", creditos=30), ins("C", "Depto Lab", creditos=90),
                     ins("A", None, creditos=40), ins("A", "Depto Raro", creditos=10), ins("B", "SINDEPTO", creditos=10)]
    return costos, inscripciones


# ------------------------------------------------------------------------------------------------------ cruce
def test_normalizar_strips_accents_case_dots_and_spaces():
    assert CR.normalizar("  Depto.  De  Química ") == "depto de quimica"
    assert CR.normalizar("Escuela De Prev. De R. Y MA") == "escuela de prev de r y ma"
    assert CR.normalizar("DEPTO DE QUIMICA") == CR.normalizar("Depto. De Química")


def test_cruce_and_unmapped_are_disjoint_and_normalized():
    assert set(CR.CRUCE).isdisjoint(CR.SIN_CRUCE)
    for k in list(CR.CRUCE) + list(CR.SIN_CRUCE):
        assert k == CR.normalizar(k)
    assert all(CR.SIN_CRUCE[k] for k in CR.SIN_CRUCE)             # every unmapped name carries a reason
    assert CR.REVISAR <= set(CR.CRUCE)
    assert {"sindepto", "otras unidades antofagasta", "programa delta", "dir gral de pregrado"} <= set(CR.SIN_CRUCE)
    assert "escuela de ingles" in CR.REVISAR


def test_cruce_covers_exactly_47_names():
    assert len(CR.CRUCE) + len(CR.SIN_CRUCE) == 47


def test_every_banner_name_is_mapped_or_unmapped():
    fuente = FUENTES / "q01_resultados.txt"
    if not fuente.exists():
        pytest.skip("local source artefact absent")
    nombres = CR.nombres_banner(fuente.read_text(encoding="utf-8"))
    assert len(nombres) == 47
    desconocidos = [n for n in nombres if n not in CR.CRUCE and n not in CR.SIN_CRUCE]
    assert desconocidos == []


def test_every_mapped_target_exists_in_r101():
    fuente = FUENTES / "q02_resultados.txt"
    if not fuente.exists():
        pytest.skip("local source artefact absent")
    existentes = {(CR.normalizar(c["unidad"]), CR.normalizar(c["seccion"])) for c in QC.leer_costos(fuente.read_text(encoding="utf-8"))
                  if c["anio"] == 2024}
    faltan = [k for k, (u, s) in CR.CRUCE.items() if (CR.normalizar(u), CR.normalizar(s)) not in existentes]
    assert faltan == []


# ------------------------------------------------------------------------------------------------------ leer_costos
def texto_r101(filas, extra=""):
    cab = ["anio_info", "unidad_analisis", "seccion_analisis", "cod_unidad_organica", "aranceles_pregrado", "aranceles_postgrado", "afd", "fbd",
           "total_ingresos", "rentas_docencia", "rentas_investigacion", "rentas_sin_distribuir", "honorarios_con_estudiantes",
           "honorarios_sin_estudiantes", "honorarios_sin_distribuir", "gastos_funcionamiento", "gastos_alumnos", "gastos_bienestar",
           "total_costos", "margen", "fuente"]
    out = ["R100 | otro bloque", "a\tb", "1\t2", "", "R101 | resumen", "\t".join(cab)]
    for f in filas:
        v = {c: "0" for c in cab}
        v.update({"anio_info": "2024", "unidad_analisis": "U", "seccion_analisis": "S", "cod_unidad_organica": "[NULL]", "fuente": "x", **f})
        out.append("\t".join(str(v[c]) for c in cab))
    out.append(extra)
    return "\n".join(out)


def test_leer_costos_splits_components_and_keeps_negative_otros():
    t = texto_r101([{"unidad_analisis": "Facultad Uno", "seccion_analisis": "Dep", "rentas_docencia": "10", "rentas_investigacion": "[NULL]",
                     "rentas_sin_distribuir": "5", "honorarios_con_estudiantes": "3", "honorarios_sin_estudiantes": "2",
                     "honorarios_sin_distribuir": "[NULL]", "gastos_funcionamiento": "4", "total_costos": "20"}])
    (c,) = QC.leer_costos(t)
    assert c["anio"] == 2024 and c["unidad"] == "Facultad Uno" and c["seccion"] == "Dep"
    assert (c["planta"], c["honorarios"], c["otros"], c["total"]) == (15, 5, 0, 20)
    assert c["planta"] + c["honorarios"] + c["otros"] == c["total"]
    (n,) = QC.leer_costos(texto_r101([{"rentas_docencia": "10", "total_costos": "4"}]))
    assert n["otros"] == -6


def test_leer_costos_stops_at_the_first_row_with_another_column_count():
    t = texto_r101([{"anio_info": "2023"}, {"anio_info": "2024"}], extra="E\tuna jornada\tdato")
    assert [c["anio"] for c in QC.leer_costos(t)] == [2023, 2024]


def test_leer_costos_without_block_raises():
    with pytest.raises(ValueError, match="R101"):
        QC.leer_costos("nada\naqui")


def test_leer_costos_real_artefact_has_63_rows_per_year_that_add_up():
    fuente = FUENTES / "q02_resultados.txt"
    if not fuente.exists():
        pytest.skip("local source artefact absent")
    filas = QC.leer_costos(fuente.read_text(encoding="utf-8"))
    for anio in (2023, 2024, 2025):
        assert sum(1 for f in filas if f["anio"] == anio) == 63
    assert all(abs(f["planta"] + f["honorarios"] + f["otros"] - f["total"]) < 1e-6 for f in filas)


# ------------------------------------------------------------------------------------------------------ repartir
def test_service_department_cost_moves_to_the_faculties_that_use_it():
    costos = [costo(F1, "Departamento Mat", planta=1000, honorarios=100, otros=10)]
    r = reparto(costos, [ins("A", "Depto Mat", creditos=60), ins("C", "Depto Mat", creditos=40)])
    assert r["programas"]["A"]["planta"] == pytest.approx(600) and r["programas"]["C"]["planta"] == pytest.approx(400)
    assert r["programas"]["C"]["honorarios"] == pytest.approx(40) and r["programas"]["B"]["planta"] == 0
    assert r["secciones"][0]["clase"] == "docente"


def test_identity_holds_with_every_bucket_populated():
    costos, inscripciones = mundo_completo()
    r = reparto(costos, inscripciones)
    for c in COMP:
        assert total_componente(r, c) == pytest.approx(sum(f[c] for f in costos), abs=1)
        assert r["fuente"][c] == pytest.approx(sum(f[c] for f in costos))
    for nombre in ("fuera_del_modelo", "sin_repartir", "comunes"):
        assert r["buckets"][nombre]["planta"] > 0, nombre
    assert r["buckets"]["comunes"]["planta"] == pytest.approx(570)
    assert r["buckets"]["sin_repartir"]["planta"] == pytest.approx(77 + 40)       # office with no model programs + museum
    clases = {s["seccion"]: s["clase"] for s in r["secciones"]}
    assert clases == {"Departamento Mat": "docente", "Departamento Lab": "docente", F1: "oficina", F3: "oficina", "Museo": "sin_docencia",
                      "Unidades de Apoyo Rectoría": "comun", "Dirección General de Pregrado": "comun"}


def test_pooled_departments_share_one_cost_section():
    costos = [costo(F1, "Departamento Mat", planta=1000)]
    r = reparto(costos, [ins("A", "Depto Mat", creditos=100), ins("B", "Depto Mat Nocturno", creditos=300)])
    assert r["programas"]["A"]["planta"] == pytest.approx(250) and r["programas"]["B"]["planta"] == pytest.approx(750)


def test_office_goes_to_its_faculty_programs_by_enrolment():
    costos = [costo(F1, F1, planta=1000, otros=100)]
    r = reparto(costos, [])
    assert r["programas"]["A"]["planta"] == pytest.approx(600) and r["programas"]["B"]["planta"] == pytest.approx(400)
    assert r["programas"]["C"]["planta"] == 0 and r["buckets"]["sin_repartir"]["planta"] == 0
    assert r["programas"]["A"]["otros"] == pytest.approx(60)


def test_office_without_model_programs_or_enrolment_is_left_unallocated():
    costos = [costo(F3, F3, planta=10), costo(F1, F1, planta=20)]
    r = reparto(costos, [], matricula=[mat("C", 5)])
    assert r["buckets"]["sin_repartir"]["planta"] == pytest.approx(30)


def test_office_whose_faculty_is_not_among_the_model_faculties_is_not_an_office():
    r = reparto([costo("Centro Raro", "Centro Raro", planta=9)], [])
    assert r["secciones"][0]["clase"] == "sin_docencia" and r["buckets"]["sin_repartir"]["planta"] == pytest.approx(9)


def test_programs_outside_the_model_take_their_share_into_their_own_bucket():
    costos = [costo(F1, "Departamento Mat", planta=1000)]
    r = reparto(costos, [ins("A", "Depto Mat", creditos=100), ins("X", "Depto Mat", creditos=300)])
    assert r["programas"]["A"]["planta"] == pytest.approx(250)           # not inflated by the share of X
    assert r["buckets"]["fuera_del_modelo"]["planta"] == pytest.approx(750)
    assert "X" not in r["programas"]


def test_missing_credits_use_the_department_mean_per_attempt():
    # Department mean = 100 credits over 10 attempts with credits = 10; B has 10 attempts without credits -> weight 100.
    r = reparto([costo(F1, "Departamento Mat", planta=1000)],
               [ins("A", "Depto Mat", intentos=10, creditos=100, con=10), ins("B", "Depto Mat", intentos=10, creditos=0, con=0)])
    assert r["programas"]["A"]["planta"] == pytest.approx(500) and r["programas"]["B"]["planta"] == pytest.approx(500)


def test_department_without_any_credit_counts_one_per_attempt():
    r = reparto([costo(F1, "Departamento Mat", planta=900)],
               [ins("A", "Depto Mat", intentos=10, creditos=0, con=0), ins("B", "Depto Mat", intentos=20, creditos=0, con=0)])
    assert r["programas"]["A"]["planta"] == pytest.approx(300) and r["programas"]["B"]["planta"] == pytest.approx(600)


def test_suppressed_cells_simply_do_not_weigh_and_a_program_without_weight_has_no_data():
    r = reparto([costo(F1, "Departamento Mat", planta=1000)], [ins("A", "Depto Mat", creditos=100)])      # B and C: cell suppressed upstream
    assert r["programas"]["A"]["planta"] == pytest.approx(1000)
    assert r["pesos_programa"]["B"] == 0 and r["pesos_programa"]["A"] > 0


def test_section_without_weight_in_the_year_falls_back_to_office_or_unallocated():
    costos = [costo(F1, "Departamento Mat", planta=100), costo("Otra Unidad", "Departamento Mat 2", planta=50)]
    r = reparto(costos, [ins("A", "Depto Mat", anio=2023)])                     # weights exist only in 2023
    assert r["secciones"][0]["clase"] == "oficina" and r["secciones"][1]["clase"] == "sin_docencia"
    assert r["programas"]["A"]["planta"] == pytest.approx(60) and r["buckets"]["sin_repartir"]["planta"] == pytest.approx(50)


def test_unknown_department_names_are_reported_not_guessed():
    costos, inscripciones = mundo_completo()
    cob = reparto(costos, inscripciones)["cobertura"]
    assert cob["desconocidos"] == {"Depto Raro": 20}
    assert cob["intentos_total"] == 9 * 20
    assert cob["intentos_sin_seccion"] == 20 and cob["intentos_sin_cruce"] == 20
    assert cob["intentos_cruzados"] == 6 * 20
    assert cob["intentos_cruzados"] + cob["intentos_sin_seccion"] + cob["intentos_sin_cruce"] + sum(cob["desconocidos"].values()) == cob["intentos_total"]


def test_mapped_targets_without_a_cost_row_are_listed():
    cob = reparto([costo(F1, "Departamento Mat", planta=1)], [ins("A", "Depto Lab")])["cobertura"]
    assert cob["destinos_sin_costo"] == [f"{F2} / Departamento Lab"]


def test_negative_otros_is_kept_and_the_identity_still_holds():
    costos = [costo(F1, "Departamento Mat", planta=100, otros=-40)]
    r = reparto(costos, [ins("A", "Depto Mat", creditos=50), ins("B", "Depto Mat", creditos=50)])
    assert r["programas"]["A"]["otros"] == pytest.approx(-20)
    assert total_componente(r, "otros") == pytest.approx(-40)


def test_only_the_cost_year_is_allocated_and_the_weight_year_is_selectable():
    costos = [costo(F1, "Departamento Mat", planta=100, anio=2024), costo(F1, "Departamento Mat", planta=999, anio=2023)]
    ins_ = [ins("A", "Depto Mat", anio=2024, creditos=10), ins("B", "Depto Mat", anio=2024, creditos=10),
            ins("A", "Depto Mat", anio=2025, creditos=30), ins("B", "Depto Mat", anio=2025, creditos=10)]
    assert reparto(costos, ins_, anio=2024)["programas"]["A"]["planta"] == pytest.approx(50)
    assert reparto(costos, ins_, anio=2025)["programas"]["A"]["planta"] == pytest.approx(75)


# ------------------------------------------------------------------------------------------------------ documento
def test_armar_documento_per_program_with_source_and_meta():
    costos, inscripciones = mundo_completo()
    r = reparto(costos, inscripciones)
    d = QC.armar_documento(r, [mat("A", 60), mat("B", 40), mat("C", 50), mat("A", 55, 2023)], FAC, QUANTUM, AHORA)
    assert d["meta"]["version_datos"] == "q202612150905" and d["meta"]["anio_base"] == 2024
    assert [p["cod_programa"] for p in d["programas"]] == ["A", "B", "C"]
    a = next(p for p in d["programas"] if p["cod_programa"] == "A")
    assert a["facultad"] == F1 and a["n_base"] == 60 and a["fuente"] == "programa"
    assert {"planta", "honorarios", "otros"} <= set(a)
    assert set(d["meta"]["buckets"]) == {"fuera_del_modelo", "sin_repartir", "comunes"}
    assert d["meta"]["totales"]["planta"] == pytest.approx(sum(f["planta"] for f in costos))
    assert d["meta"]["supuestos"] and d["meta"]["programas_sin_datos"] == []
    from pipelines.marts.quantum_tasas import claves_de_persona
    assert claves_de_persona(d) == []


def test_program_without_weight_is_marked_sin_datos_with_zero_amounts():
    r = reparto([costo(F1, "Departamento Mat", planta=1000)], [ins("A", "Depto Mat")])
    d = QC.armar_documento(r, [mat("A", 60)], FAC, QUANTUM, AHORA)
    c = next(p for p in d["programas"] if p["cod_programa"] == "C")
    assert c["fuente"] == "sin_datos" and (c["planta"], c["honorarios"], c["otros"]) == (0, 0, 0) and c["n_base"] == 0
    assert d["meta"]["programas_sin_datos"] == ["B", "C"]


# ------------------------------------------------------------------------------------------------------ gates and report
def repartos_estables():
    costos = [costo(F1, "Departamento Mat", planta=1000), costo(F2, "Departamento Lab", planta=500)]
    ins_ = [ins("A", "Depto Mat", anio=a, creditos=50) for a in (2023, 2024, 2025)] + \
           [ins("C", "Depto Mat", anio=a, creditos=50) for a in (2023, 2024, 2025)] + \
           [ins("C", "Depto Lab", anio=a, creditos=10) for a in (2023, 2024, 2025)]
    return {a: reparto(costos, ins_, anio=a) for a in (2023, 2024, 2025)}, costos


def test_gates_pass_on_a_clean_stable_allocation():
    repartos, _ = repartos_estables()
    pasa, motivos = QC.veredicto(repartos, FAC)
    assert pasa and motivos == []


def test_gate_fails_when_more_than_five_percent_is_unallocated():
    costos = [costo(F1, "Departamento Mat", planta=900), costo("Museo", "Museo", planta=100)]
    r = reparto(costos, [ins("A", "Depto Mat")])
    pasa, motivos = QC.veredicto({2024: r}, FAC)
    assert not pasa and any("sin repartir" in m for m in motivos)


def test_unallocated_ratio_leaves_out_common_costs():
    costos = [costo(F1, "Departamento Mat", planta=1000), costo("Museo", "Museo", planta=10), costo("Rectoría", "Unidades de Apoyo Rectoría", planta=5000)]
    pasa, _ = QC.veredicto({2024: reparto(costos, [ins("A", "Depto Mat")])}, FAC)
    assert pasa


def test_gate_fails_when_a_faculty_moves_more_than_ten_percent_between_weight_years():
    costos = [costo(F1, "Departamento Mat", planta=1000)]
    ins_ = [ins("A", "Depto Mat", anio=2024, creditos=50), ins("C", "Depto Mat", anio=2024, creditos=50),
            ins("A", "Depto Mat", anio=2023, creditos=90), ins("C", "Depto Mat", anio=2023, creditos=10),
            ins("A", "Depto Mat", anio=2025, creditos=50), ins("C", "Depto Mat", anio=2025, creditos=50)]
    repartos = {a: reparto(costos, ins_, anio=a) for a in (2023, 2024, 2025)}
    pasa, motivos = QC.veredicto(repartos, FAC)
    assert not pasa and any("estabilidad" in m for m in motivos)
    assert QC.estabilidad(repartos, FAC)[F1] == pytest.approx(0.8)


def test_gate_fails_when_the_identity_is_broken():
    repartos, _ = repartos_estables()
    repartos[2024]["programas"]["A"]["planta"] += 5
    pasa, motivos = QC.veredicto(repartos, FAC)
    assert not pasa and any("conciliacion" in m for m in motivos)


def test_report_states_the_final_line_and_the_sections():
    repartos, costos = repartos_estables()
    doc = QC.armar_documento(repartos[2024], [mat("A", 60), mat("C", 50)], FAC, QUANTUM, AHORA)
    texto = QC.informe(repartos, doc, FAC, costos, cruce=CRUCE)
    assert texto.rstrip().splitlines()[-1] == "ETAPA 1: PASA" or texto.rstrip().splitlines()[-1].startswith("ETAPA 1: REVISAR")
    for titulo in ("CONCILIACION", "COBERTURA", "SIN REPARTIR", "ESTABILIDAD", "POR FACULTAD", "PARES A REVISAR", "PROGRAMAS SIN DATOS"):
        assert titulo in texto, titulo


def test_report_final_line_lists_the_reasons_on_failure():
    costos = [costo(F1, "Departamento Mat", planta=900), costo("Museo", "Museo", planta=100)]
    r = reparto(costos, [ins("A", "Depto Mat")])
    doc = QC.armar_documento(r, [mat("A", 60)], FAC, QUANTUM, AHORA)
    ultima = QC.informe({2024: r}, doc, FAC, costos, cruce=CRUCE).rstrip().splitlines()[-1]
    assert ultima.startswith("ETAPA 1: REVISAR (") and "sin repartir" in ultima


def test_report_prints_unknown_department_names_and_review_pairs():
    costos, inscripciones = mundo_completo()
    r = reparto(costos, inscripciones)
    doc = QC.armar_documento(r, [mat("A", 60)], FAC, QUANTUM, AHORA)
    texto = QC.informe({2024: r}, doc, FAC, costos, cruce=CRUCE, revisar={"depto lab"})
    assert "Depto Raro" in texto and "depto lab" in texto


# ------------------------------------------------------------------------------------------------------ SQL
def test_sql_inscripciones_returns_aggregates_only():
    sql = QC.sql_inscripciones()
    low = sql.lower()
    antes_from = low.split("\nfrom", 1)[0]
    for ident in re.findall(r"[a-z_]+", low):
        assert not is_forbidden_column(ident), ident
    # the person key appears only inside count(distinct ...); it is never selected or grouped
    assert re.findall(r"persona_key", antes_from) == ["persona_key"]
    assert "count(distinct ia.persona_key)" in antes_from
    assert "persona_key" not in low.split("group by", 1)[1].split("having", 1)[0]
    assert "rut" not in re.findall(r"[a-z_]+", low)


def test_sql_inscripciones_filters_joins_and_suppresses():
    low = QC.sql_inscripciones().lower()
    assert "left join neural_core.seccion" in low and "s.periodo = ia.periodo and s.nrc = ia.nrc" in low
    assert "resultado_tipo not in ('convalidacion')" in low
    assert "having count(distinct ia.persona_key) >= 5" in low
    assert "left(ia.periodo, 4)" in low and "'2023'" in low and "'2025'" in low
    assert "creditos > 0" in low and "btrim(s.departamento)" in low
    assert re.match(r"\s*select", low) and not re.search(r"\b(insert|update|delete|drop|truncate|alter)\b", low)


def test_sql_matricula_counts_distinct_students_with_suppression():
    low = QC.sql_matricula().lower()
    assert "count(distinct ia.persona_key)" in low and "having count(distinct ia.persona_key) >= 5" in low
    assert "resultado_tipo not in ('convalidacion')" in low and "group by" in low
    assert re.findall(r"persona_key", low.split("\nfrom", 1)[0]) == ["persona_key"]
    assert "persona_key" not in low.split("group by", 1)[1].split("having", 1)[0]


# ------------------------------------------------------------------------------------------------------ mart
from pipelines.marts import quantum_costos as MC
from pipelines.migrate import validate_sql

SQL_044 = RAIZ / "sql" / "core" / "044_quantum_costos.sql"


class FakeConn:
    def __init__(self, existentes=()):
        self.sql, self.rows, self.existentes, self.en_transaccion, self.params = [], [], set(existentes), 0, []

    @contextlib.contextmanager
    def transaction(self):
        self.en_transaccion += 1
        yield

    def cursor(self):
        conn = self

        class Cur:
            ultimo = None

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def execute(self, sql, params=None):
                conn.sql.append(sql)
                conn.params.append(params)
                self.ultimo = params

            def fetchone(self):
                return (1,) if self.ultimo and self.ultimo[0] in conn.existentes else None

            def executemany(self, sql, rows):
                conn.sql.append(sql)
                conn.rows.extend(rows)

        return Cur()


def doc_mart():
    costos, inscripciones = mundo_completo()
    return QC.armar_documento(reparto(costos, inscripciones), [mat("A", 60), mat("B", 40), mat("C", 50)], FAC, QUANTUM, AHORA)


def test_ddl_044_passes_validate_sql_and_is_insert_only():
    texto = SQL_044.read_text(encoding="utf-8")
    validate_sql(texto, "044_quantum_costos.sql")
    assert "neural_mart.quantum_costos" in texto and "IF NOT EXISTS" in texto and "PRIMARY KEY (version_datos, cod_programa)" in texto
    low = texto.lower()
    assert "persona_key" not in low and not re.search(r"rut", low) and "delete" not in low and "drop" not in low


def test_filas_meta_first_then_sorted_programs():
    filas = MC.filas(doc_mart())
    assert [f[1] for f in filas] == ["meta", "A", "B", "C"]
    assert {f[0] for f in filas} == {"q202612150905"}
    assert json.loads(filas[0][3])["anio_base"] == 2024 and filas[0][2] == "Toda la UCN"
    assert filas[1][2] == F1


def test_escribir_inserts_in_one_transaction_without_deleting():
    c = FakeConn()
    assert MC.escribir(c, doc_mart()) == {"quantum_costos": 4}
    assert c.en_transaccion == 1 and len(c.rows) == 4
    assert c.sql[-1].lstrip().startswith("INSERT INTO neural_mart.quantum_costos")
    assert not any(w in s.upper() for s in c.sql for w in ("DELETE", "UPDATE", "TRUNCATE", "DROP"))


def test_escribir_refuses_existing_version():
    c = FakeConn(existentes=["q202612150905"])
    with pytest.raises(ValueError, match="q202612150905"):
        MC.escribir(c, doc_mart())
    assert c.rows == []


def test_escribir_refuses_person_keys():
    sucio = doc_mart()
    sucio["programas"][0]["detalle"] = [{"persona_key": "x"}]
    c = FakeConn()
    with pytest.raises(ValueError, match="persona_key"):
        MC.escribir(c, sucio)
    assert c.rows == []


def test_escribir_rejects_schema_outside_allowlist():
    c = FakeConn()
    with pytest.raises(ValueError):
        MC.escribir(c, doc_mart(), mart_schema="public")
    assert c.sql == [] and c.en_transaccion == 0


def test_existe_reports_a_written_version():
    assert MC.existe(FakeConn(existentes=["q202612150905"]), doc_mart()) is True
    assert MC.existe(FakeConn(), doc_mart()) is False


# ------------------------------------------------------------------------------------------------------ CLI
def test_cli_refuses_to_write_when_the_report_fails_without_forzar(tmp_path):
    assert QC.puede_escribir(True, forzar=False) is True
    assert QC.puede_escribir(False, forzar=False) is False
    assert QC.puede_escribir(False, forzar=True) is True


# ------------------------------------------------------------------------------------------------------ gates against a false PASS
def test_gate_fails_when_program_codes_do_not_match_the_model():
    costos = [costo(F1, "Departamento Mat", planta=1000)]
    repartos = {a: reparto(costos, [ins("0A", "Depto Mat", anio=a)], anio=a) for a in (2023, 2024, 2025)}
    pasa, motivos = QC.veredicto(repartos, FAC)
    assert not pasa and any("fuera del modelo" in m for m in motivos)


def test_gate_fails_when_few_attempts_find_a_department():
    costos = [costo(F1, "Departamento Mat", planta=1000)]
    pasa, motivos = QC.veredicto({2024: reparto(costos, [ins("A", "Depto Mat", intentos=50), ins("A", None, intentos=50)])}, FAC)
    assert not pasa and any("cobertura" in m for m in motivos)


def test_gate_fails_when_unknown_department_names_weigh():
    costos = [costo(F1, "Departamento Mat", planta=1000)]
    pasa, motivos = QC.veredicto({2024: reparto(costos, [ins("A", "Depto Mat", intentos=95), ins("A", "Depto Nuevo", intentos=5)])}, FAC)
    assert not pasa and any("desconocido" in m for m in motivos)


def test_document_keeps_the_office_cost_of_a_program_without_data():
    costos = [costo(F1, "Departamento Mat", planta=900), costo(F1, "Decanato", planta=100)]
    matricula = [mat("A", 50), mat("B", 50)]
    r = reparto(costos, [ins("A", "Depto Mat")], matricula)
    doc = QC.armar_documento(r, matricula, FAC, QUANTUM, AHORA)
    b = next(p for p in doc["programas"] if p["cod_programa"] == "B")
    assert b["fuente"] == "sin_datos" and b["planta"] == 0
    assert doc["meta"]["buckets"]["sin_repartir"]["planta"] == pytest.approx(50)
    total = sum(p["planta"] for p in doc["programas"]) + sum(v["planta"] for v in doc["meta"]["buckets"].values())
    assert total == pytest.approx(doc["meta"]["totales"]["planta"])


# ------------------------------------------------------------------------------------------------------ found with the first real report
class _CursorTasas:
    """Answers the two queries of ``_programas_de_tasas``; the exclusion list travels in the SQL or in the parameters, so both are applied."""
    FILAS = [("meta", "Toda la UCN"), ("backtest", "Toda la UCN"), ("historia", "Toda la UCN"), ("8001", F1)]

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def execute(self, sql, params=()):
        self._texto = sql + " " + repr(params)

    def fetchone(self):
        return ("q1",)

    def fetchall(self):
        return [f for f in self.FILAS if f"'{f[0]}'" not in self._texto]


class _ConexionTasas:
    def cursor(self):
        return _CursorTasas()


def test_the_history_row_of_the_rates_is_not_a_program():
    from evaluation.quantum_finanzas import _programas_de_tasas
    facultades, programas = _programas_de_tasas(_ConexionTasas())
    assert programas == ["8001"] and facultades == {"8001": F1}


def test_report_lists_every_section_left_unallocated_including_offices():
    costos, inscripciones = mundo_completo()
    repartos = {2024: reparto(costos, inscripciones)}
    doc = QC.armar_documento(repartos[2024], [mat("A", 60), mat("B", 40), mat("C", 50)], FAC, QUANTUM, AHORA)
    texto = QC.informe(repartos, doc, FAC, costos, cruce=CRUCE, revisar=[])
    bloque = texto.split("SIN REPARTIR")[1].split("ESTABILIDAD")[0]
    assert "Museo / Museo" in bloque and f"{F3} / {F3}" in bloque
    assert f"{F1} / {F1}" not in bloque      # an office that did reach its programs


def test_program_stability_sees_what_the_faculty_figure_hides():
    costos = [costo(F1, "Departamento Mat", planta=1000)]
    filas = [ins("A", "Depto Mat", creditos=50), ins("B", "Depto Mat", creditos=50),
             ins("A", "Depto Mat", anio=2025, creditos=75), ins("B", "Depto Mat", anio=2025, creditos=25)]
    repartos = {a: reparto(costos, filas, anio=a) for a in (2024, 2025)}
    assert QC.estabilidad(repartos, FAC)[F1] == pytest.approx(0.0)
    assert QC.estabilidad_programas(repartos) == {"A": pytest.approx(0.5), "B": pytest.approx(0.5)}
    doc = QC.armar_documento(repartos[2024], [], FAC, QUANTUM, AHORA)
    texto = QC.informe(repartos, doc, FAC, costos, cruce=CRUCE, revisar=[])
    assert "POR CARRERA" in texto and "A: 50.0%" in texto


def test_base_enrolment_is_the_one_of_the_revenue_when_it_is_known():
    """Income per student divides by the enrolment of the finance document; the fee must use the same one (Derecho pays without taking courses)."""
    costos, inscripciones = mundo_completo()
    matricula = [mat("A", 60), mat("B", 40), mat("C", 50)]
    d = QC.armar_documento(reparto(costos, inscripciones, matricula), matricula, FAC, QUANTUM, AHORA, matricula_ingresos={"A": 90, "B": 0})
    assert {p["cod_programa"]: p["n_base"] for p in d["programas"]} == {"A": 90, "B": 40, "C": 50}


def test_sql_matricula_ingresos_reads_the_latest_finance_version_only():
    sql = QC.sql_matricula_ingresos()
    assert sql.startswith("SELECT") and "neural_mart.quantum_finanzas" in sql and "cod_programa = 'meta'" in sql
    assert "ORDER BY creado DESC, version_datos DESC LIMIT 1" in sql and "(a->>'anio')::int = %s" in sql


# ------------------------------------------------------------------------------------------------------ research, identified inside planta
def test_leer_costos_identifies_the_research_salaries_inside_planta():
    (c,) = QC.leer_costos(texto_r101([{"rentas_docencia": "10", "rentas_investigacion": "7", "rentas_sin_distribuir": "5", "total_costos": "22"}]))
    assert c["planta"] == 22 and c["investigacion"] == 7 and c["otros"] == 0


def test_research_is_allocated_like_planta_and_never_added_twice():
    costos = [dict(costo(F1, "Departamento Mat", planta=1000, honorarios=100), investigacion=400.0),
              dict(costo("Rectoría", "Unidades de Apoyo Rectoría", planta=50), investigacion=5.0)]
    matricula = [mat("A", 60), mat("B", 40)]
    r = reparto(costos, [ins("A", "Depto Mat", creditos=75), ins("B", "Depto Mat", creditos=25)], matricula)
    d = QC.armar_documento(r, matricula, FAC, QUANTUM, AHORA)
    a, b, c = d["programas"]
    assert (a["planta"], a["investigacion"], a["honorarios"]) == (750, 300, 75) and b["investigacion"] == 100
    assert c["fuente"] == "sin_datos" and c["investigacion"] == 0
    assert d["meta"]["totales"]["investigacion"] == 405 and d["meta"]["buckets"]["comunes"]["investigacion"] == 5
    assert QC._total(r["fuente"]) == 1150                       # planta + honorarios + otros; research is already inside planta
    assert any("investigación" in s for s in d["meta"]["supuestos"])


def test_report_shows_the_research_share_by_faculty():
    costos = [dict(costo(F1, "Departamento Mat", planta=1_000_000_000), investigacion=250_000_000.0)]
    repartos = {2024: reparto(costos, [ins("A", "Depto Mat")])}
    doc = QC.armar_documento(repartos[2024], [mat("A", 60)], FAC, QUANTUM, AHORA)
    texto = QC.informe(repartos, doc, FAC, costos, cruce=CRUCE, revisar=[])
    assert "facultad | registrado | repartido | de lo repartido, investigación" in texto
    assert f"{F1} | 1,000.0 | 1,000.0 | 250.0" in texto


# ------------------------------------------------------------------------------------------------------ institutional totals (D151)
def fila_inst(anio=2024, **kw):
    base = {"anio": anio, "aranceles_pregrado": 1.0, "aranceles_postgrado": 0.0, "afd": 0.0, "fbd": 0.0, "otros_ingresos": 0.0, "ingresos": 1.0,
            "costos": 1.0, "honorarios": 0.0}
    return {**base, **kw}


def test_leer_institucional_sums_every_unit_by_year_and_splits_other_income():
    t = texto_r101([
        {"anio_info": "2023", "aranceles_pregrado": "100", "aranceles_postgrado": "10", "afd": "20", "fbd": "5", "total_ingresos": "150",
         "total_costos": "120", "honorarios_con_estudiantes": "4", "honorarios_sin_estudiantes": "1", "honorarios_sin_distribuir": "[NULL]"},
        {"anio_info": "2024", "unidad_analisis": "Facultad Uno", "aranceles_pregrado": "60", "aranceles_postgrado": "[NULL]", "afd": "7", "fbd": "3",
         "total_ingresos": "80", "total_costos": "50", "honorarios_con_estudiantes": "2"},
        {"anio_info": "2024", "unidad_analisis": "Facultad Dos", "aranceles_pregrado": "40", "aranceles_postgrado": "8", "afd": "1", "fbd": "0",
         "total_ingresos": "60", "total_costos": "30", "honorarios_sin_estudiantes": "3"}])
    a, b = QC.leer_institucional(t)
    assert (a["anio"], b["anio"]) == (2023, 2024)
    assert (a["aranceles_pregrado"], a["aranceles_postgrado"], a["afd"], a["fbd"], a["ingresos"], a["costos"], a["honorarios"]) == (100, 10, 20, 5, 150, 120, 5)
    assert a["otros_ingresos"] == 15
    assert (b["aranceles_pregrado"], b["aranceles_postgrado"], b["afd"], b["fbd"], b["ingresos"], b["costos"], b["honorarios"]) == (100, 8, 8, 3, 140, 80, 5)
    assert b["otros_ingresos"] == 140 - 100 - 8 - 8 - 3
    assert set(a) == {"anio", "aranceles_pregrado", "aranceles_postgrado", "afd", "fbd", "otros_ingresos", "ingresos", "costos", "honorarios"}


def test_leer_institucional_requires_its_columns_and_the_block():
    with pytest.raises(ValueError, match="R101"):
        QC.leer_institucional("nada")
    t = texto_r101([{"anio_info": "2024"}]).replace("\tafd\t", "\tafd_x\t")
    with pytest.raises(ValueError, match="afd"):
        QC.leer_institucional(t)


def test_leer_costos_keeps_its_output_after_sharing_the_block_parser():
    (c,) = QC.leer_costos(texto_r101([{"rentas_docencia": "10", "total_costos": "20", "aranceles_pregrado": "7"}]))
    assert c["planta"] == 10 and c["otros"] == 10 and c["aranceles_pregrado"] == 7
    assert list(c) == ["anio", "unidad", "seccion", "planta", "honorarios", "investigacion", "otros", "total", "aranceles_pregrado"]


def test_armar_documento_adds_institucional_only_when_given():
    assert "institucional" not in doc_mart()["meta"]
    inst = QC.leer_institucional(texto_r101([{"anio_info": "2024", "aranceles_pregrado": "5", "total_ingresos": "9", "total_costos": "4"}]))
    costos, inscripciones = mundo_completo()
    con = QC.armar_documento(reparto(costos, inscripciones), [mat("A", 60)], FAC, QUANTUM, AHORA, institucional=inst)
    assert con["meta"]["institucional"] == {"anios": inst}


def test_reemplazar_institucional_updates_only_that_key_of_the_meta_row_and_is_idempotent():
    c = FakeConn(existentes=["q202612150905"])
    assert MC.reemplazar_institucional(c, "q202612150905", [fila_inst()]) == {"quantum_costos_institucional": 1}
    assert c.en_transaccion == 1 and c.rows == []
    sql = c.sql[-1].upper()
    assert "UPDATE NEURAL_MART.QUANTUM_COSTOS" in sql and "CONTENIDO || " in sql and "COD_PROGRAMA = %S" in sql
    parche, version, clave = json.loads(c.params[-1][0]), c.params[-1][1], c.params[-1][2]
    assert (version, clave) == ("q202612150905", "meta") and list(parche) == ["institucional"] and parche["institucional"]["anios"][0]["anio"] == 2024
    c2 = FakeConn(existentes=["q202612150905"])
    MC.reemplazar_institucional(c2, "q202612150905", [fila_inst()])
    assert c2.sql == c.sql and not any(w in " ".join(c.sql).upper() for w in ("DELETE", "TRUNCATE", "DROP", "INSERT"))


def test_reemplazar_institucional_validates():
    with pytest.raises(ValueError, match="q1"):
        MC.reemplazar_institucional(FakeConn(), "q1", [fila_inst()])
    with pytest.raises(ValueError):
        MC.reemplazar_institucional(FakeConn(existentes=["q1"]), "q1", [fila_inst()], mart_schema="public")
    for malo in ([], [{"anio": 2024}], [fila_inst(afd=float("nan"))], [fila_inst(afd="x")]):
        with pytest.raises(ValueError, match="institucional"):
            MC.reemplazar_institucional(FakeConn(existentes=["q1"]), "q1", malo)
    with pytest.raises(ValueError, match="rut"):
        MC.reemplazar_institucional(FakeConn(existentes=["q1"]), "q1", [fila_inst(rut=1)])


def test_solo_institucional_flag_and_latest_version_query():
    assert QC.leer_argumentos(["--solo-institucional", "q1"]).solo_institucional == "q1"
    assert QC.leer_argumentos(["--solo-institucional"]).solo_institucional == ""
    assert QC.leer_argumentos([]).solo_institucional is None
    sql = MC.sql_ultima_version().upper()
    assert "ORDER BY CREADO DESC, VERSION_DATOS DESC" in sql and "'META'" in sql and sql.lstrip().startswith("SELECT")
    assert "reinici" in QC.AYUDA_SOLO_INSTITUCIONAL


def test_solo_institucional_uses_the_given_version_and_prints_no_amounts(tmp_path):
    fuente = tmp_path / "r101.txt"
    fuente.write_text(texto_r101([{"anio_info": "2023", "aranceles_pregrado": "123456789", "total_ingresos": "987654321", "total_costos": "55"},
                                  {"anio_info": "2024", "aranceles_pregrado": "5", "total_ingresos": "9", "total_costos": "4"}]), encoding="utf-8")
    c = FakeConn(existentes=["q9"])
    version, anios = QC.solo_institucional(c, "q9", fuente)
    assert (version, anios) == ("q9", [2023, 2024]) and json.loads(c.params[-1][0])["institucional"]["anios"][0]["anio"] == 2023
    salida = QC.resumen_institucional(version, anios)
    assert "q9" in salida and "2023" in salida and "2024" in salida and "123456789" not in salida and "987654321" not in salida


def test_solo_institucional_without_version_takes_the_latest_meta_row(tmp_path):
    fuente = tmp_path / "r101.txt"
    fuente.write_text(texto_r101([{"anio_info": "2024"}]), encoding="utf-8")

    class Ultima(FakeConn):
        def cursor(self):
            cur = super().cursor()
            conn = self

            class Cur:
                def __enter__(self):
                    cur.__enter__()
                    return self

                def __exit__(self, *a):
                    return False

                def execute(self, sql, params=None):
                    conn.consultas = getattr(conn, "consultas", []) + [sql]
                    cur.execute(sql, params)

                def fetchone(self):
                    return ("q77",) if "ORDER BY creado DESC" in conn.consultas[-1] else cur.fetchone()

                def executemany(self, sql, rows):
                    cur.executemany(sql, rows)

            return Cur()

    c = Ultima(existentes=["q77"])
    assert QC.solo_institucional(c, "", fuente)[0] == "q77"
    assert c.params[-1][1] == "q77"
