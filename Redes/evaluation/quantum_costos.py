"""Quantum cost layer (D142, stage 1): direct teaching cost per program, the document of ``neural_mart.quantum_costos``.

The cost of each academic unit (block R101 of the cost source, already aggregated by unit) is split into ``planta``, ``honorarios`` and ``otros``
and allocated to the programs whose students take the unit's courses (credits per program and Banner department, ``sql_inscripciones``).
Rectoria and the vice-rectories are common costs; faculty offices go to their faculty's programs by enrolment; units without courses stay
unallocated. ``repartir`` is pure: its reconciliation identity (programs + out-of-model + unallocated + common = source) is exact.
``python -m evaluation.quantum_costos`` reads only the dev database and is run by the controller, never by the writer.
"""
from __future__ import annotations

import argparse
import sys
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

from evaluation import quantum_costos_cruce as CR
from evaluation.quantum_documento import version_datos

RAIZ = Path(__file__).resolve().parents[1]
FUENTE_POR_DEFECTO = RAIZ / "artefactos" / "quantum_fuentes" / "q02_resultados.txt"
ANIO_BASE = 2024
ANIOS_PESOS = (2023, 2024, 2025)
MIN_CELDA = 5
COMPONENTES = ("planta", "honorarios", "otros")   # they add up to the cost
INVESTIGACION = "investigacion"                      # part OF planta, carried along so it can be shown apart; never added to the total
PARTES = COMPONENTES + (INVESTIGACION,)
BUCKETS = ("fuera_del_modelo", "sin_repartir", "comunes")
TOLERANCIA_PESOS = 1.0
UMBRAL_SIN_REPARTIR = 0.05
UMBRAL_ESTABILIDAD = 0.10
UMBRAL_FUERA_DEL_MODELO = 0.20   # above it the program codes probably do not match
UMBRAL_COBERTURA = 0.80
UMBRAL_DESCONOCIDOS = 0.01

SUPUESTOS = [
    "Los costos son los de la fuente de ingresos y costos 2024, en pesos; planta suma las tres rentas, honorarios las tres columnas de honorarios y otros es el resto.",
    "La investigación es la parte de planta que la fuente registra como rentas de investigación: ya está incluida en planta y se informa aparte; las rentas sin distribuir pueden contener más.",
    "Las rentas sin distribuir se tratan como planta; falta confirmar que correspondan a académicos que hacen docencia.",
    "El peso de cada carrera en un departamento son sus créditos inscritos en el año; sin créditos se usa el promedio por inscripción del departamento.",
    "Las celdas con menos de 5 estudiantes se suprimen y no pesan en el reparto.",
    "Las convalidaciones no se cuentan porque nadie las dictó.",
    "La matrícula base es la del documento de ingresos: incluye a quienes pagan arancel sin tomar ramos.",
]


# ------------------------------------------------------------------------------------------------------ R101
def _numero(valor: str) -> float:
    valor = valor.strip()
    return 0.0 if valor in ("", "[NULL]") else float(valor)


def _filas_r101(texto: str, requeridas: Sequence[str]) -> List[Dict[str, str]]:
    """Raw rows (column -> text) of block ``R101 |`` (tab separated, header on the next line, until the first line with another column count).
    ``ValueError`` when the block or any of the ``requeridas`` columns is missing."""
    lineas = texto.splitlines()
    inicio = next((i for i, l in enumerate(lineas) if l.startswith("R101 |")), None)
    if inicio is None or inicio + 1 >= len(lineas):
        raise ValueError("block R101 not found in the cost source")
    cabecera = lineas[inicio + 1].split("\t")
    faltan = [c for c in requeridas if c not in cabecera]
    if faltan:
        raise ValueError(f"R101 lacks the columns: {', '.join(faltan)}")
    out: List[Dict[str, str]] = []
    for linea in lineas[inicio + 2:]:
        partes = linea.split("\t")
        if len(partes) != len(cabecera):
            break
        out.append(dict(zip(cabecera, partes)))
    return out


def leer_costos(texto: str) -> List[Dict[str, Any]]:
    """Rows of block ``R101 |`` (tab separated, header on the next line, until the first line with another column count).

    Per row: ``anio``, ``unidad``, ``seccion``, ``planta`` (the three ``rentas_*``), ``honorarios`` (the three ``honorarios_*``), ``otros``
    (``total_costos`` minus the two, kept even when negative), ``investigacion`` (the part of ``planta`` the source books as research),
    ``total`` and ``aranceles_pregrado``. ``[NULL]`` counts as 0.
    """
    requeridas = ("anio_info", "unidad_analisis", "seccion_analisis", "rentas_docencia", "rentas_investigacion", "rentas_sin_distribuir",
                  "honorarios_con_estudiantes", "honorarios_sin_estudiantes", "honorarios_sin_distribuir", "total_costos", "aranceles_pregrado")
    out: List[Dict[str, Any]] = []
    for fila in _filas_r101(texto, requeridas):
        def n(col: str) -> float:
            return _numero(fila[col])

        planta = n("rentas_docencia") + n("rentas_investigacion") + n("rentas_sin_distribuir")
        honorarios = n("honorarios_con_estudiantes") + n("honorarios_sin_estudiantes") + n("honorarios_sin_distribuir")
        total = n("total_costos")
        out.append({"anio": int(fila["anio_info"]), "unidad": fila["unidad_analisis"].strip(),
                    "seccion": fila["seccion_analisis"].strip(), "planta": planta, "honorarios": honorarios,
                    INVESTIGACION: n("rentas_investigacion"),
                    "otros": total - planta - honorarios, "total": total, "aranceles_pregrado": n("aranceles_pregrado")})
    return out


CAMPOS_INSTITUCIONAL = ("anio", "aranceles_pregrado", "aranceles_postgrado", "afd", "fbd", "otros_ingresos", "ingresos", "costos", "honorarios")


def leer_institucional(texto: str) -> List[Dict[str, Any]]:
    """Institution totals (D151) of block ``R101 |``: one row per year, sorted, adding EVERY unit of the block.

    Per row: ``anio``, ``aranceles_pregrado``, ``aranceles_postgrado``, ``afd``, ``fbd``, ``otros_ingresos`` (``total_ingresos`` minus those four,
    kept even when negative), ``ingresos`` (``total_ingresos``), ``costos`` (``total_costos``) and ``honorarios`` (the three ``honorarios_*``).
    ``[NULL]`` counts as 0; a missing column is a ``ValueError``. These are amounts of the whole university: the document is aggregate only."""
    requeridas = ("anio_info", "aranceles_pregrado", "aranceles_postgrado", "afd", "fbd", "total_ingresos", "honorarios_con_estudiantes",
                  "honorarios_sin_estudiantes", "honorarios_sin_distribuir", "total_costos")
    por_anio: Dict[int, Dict[str, float]] = {}
    for fila in _filas_r101(texto, requeridas):
        def n(col: str) -> float:
            return _numero(fila[col])

        acum = por_anio.setdefault(int(fila["anio_info"]), {c: 0.0 for c in CAMPOS_INSTITUCIONAL[1:]})
        acum["aranceles_pregrado"] += n("aranceles_pregrado")
        acum["aranceles_postgrado"] += n("aranceles_postgrado")
        acum["afd"] += n("afd")
        acum["fbd"] += n("fbd")
        acum["otros_ingresos"] += n("total_ingresos") - n("aranceles_pregrado") - n("aranceles_postgrado") - n("afd") - n("fbd")
        acum["ingresos"] += n("total_ingresos")
        acum["costos"] += n("total_costos")
        acum["honorarios"] += n("honorarios_con_estudiantes") + n("honorarios_sin_estudiantes") + n("honorarios_sin_distribuir")
    return [{"anio": a, **v} for a, v in sorted(por_anio.items())]


# ------------------------------------------------------------------------------------------------------ SQL (read-only, aggregates only)
_BASE = ("FROM neural_core.intento_asignatura ia\n"
         "LEFT JOIN neural_core.seccion s ON s.periodo = ia.periodo AND s.nrc = ia.nrc\n"
         "WHERE left(ia.periodo, 4) BETWEEN '2023' AND '2025'\n"
         "  AND ia.resultado_tipo NOT IN ('convalidacion')\n")


def sql_inscripciones() -> str:
    """The one read-only SELECT of the allocation weights: per program, department and year, students, attempts and credits.

    The department comes from a LEFT JOIN on the section, so attempts without a section show up as a NULL department (needed for coverage).
    Cells under ``MIN_CELDA`` students are suppressed; no person key leaves the query.
    """
    return ("SELECT ia.cod_carrera::text AS cod_carrera, nullif(btrim(s.departamento), '') AS departamento, left(ia.periodo, 4) AS anio,\n"
            "       count(DISTINCT ia.persona_key) AS n_estudiantes,\n"
            "       count(*) AS n_intentos,\n"
            "       coalesce(sum(ia.creditos) FILTER (WHERE ia.creditos > 0), 0) AS creditos,\n"
            "       count(*) FILTER (WHERE ia.creditos > 0) AS n_con_creditos\n"
            + _BASE +
            "GROUP BY ia.cod_carrera::text, nullif(btrim(s.departamento), ''), left(ia.periodo, 4)\n"
            f"HAVING count(DISTINCT ia.persona_key) >= {MIN_CELDA}\n"
            "ORDER BY 1, 2, 3")


def sql_matricula() -> str:
    """Distinct students per program and year, from the same filtered table and with the same suppression."""
    return ("SELECT ia.cod_carrera::text AS cod_carrera, left(ia.periodo, 4) AS anio, count(DISTINCT ia.persona_key) AS n_estudiantes\n"
            + _BASE +
            "GROUP BY ia.cod_carrera::text, left(ia.periodo, 4)\n"
            f"HAVING count(DISTINCT ia.persona_key) >= {MIN_CELDA}\n"
            "ORDER BY 1, 2")


def sql_matricula_ingresos() -> str:
    """Students per program of one year (parameter) in the latest revenue document: the enrolment its amounts per student divide by."""
    return ("SELECT f.cod_programa, (a->>'n')::float AS n\n"
            "FROM neural_mart.quantum_finanzas f, jsonb_array_elements(f.contenido->'anios') a\n"
            "WHERE f.version_datos = (SELECT version_datos FROM neural_mart.quantum_finanzas WHERE cod_programa = 'meta'\n"
            "                         ORDER BY creado DESC, version_datos DESC LIMIT 1)\n"
            "  AND f.cod_programa <> 'meta' AND (a->>'anio')::int = %s")


# ------------------------------------------------------------------------------------------------------ allocation
def _vacio() -> Dict[str, float]:
    return {c: 0.0 for c in PARTES}


def _es_comun(unidad: str) -> bool:
    n = CR.normalizar(unidad)
    return n == "rectoria" or n.startswith("vicerrectoria")


def _total(partes: Mapping[str, float]) -> float:
    return sum(partes[c] for c in COMPONENTES)


def repartir(costos: Iterable[Mapping[str, Any]], inscripciones: Iterable[Mapping[str, Any]], matricula: Iterable[Mapping[str, Any]],
             facultad_por_programa: Mapping[str, str], programas_quantum: Iterable[str], anio_pesos: int, anio_costos: int = ANIO_BASE,
             cruce: Optional[Mapping[str, Tuple[str, str]]] = None, sin_cruce: Optional[Iterable[str]] = None) -> Dict[str, Any]:
    """Allocate the ``anio_costos`` costs to the programs with the weights of ``anio_pesos``.

    Each cost section is ``comun`` (Rectoria or a vice-rectory), ``docente`` (a Banner department maps to it and it has weight that year),
    ``oficina`` (its unit is one of the model's faculties) or ``sin_docencia``. Returns ``programas`` (per Quantum program), ``buckets``
    (``fuera_del_modelo``, ``sin_repartir``, ``comunes``), ``fuente`` (source totals), ``secciones``, ``pesos_programa`` and ``cobertura``.
    Programs + buckets add up to the source totals for each component.
    """
    cruce = CR.CRUCE if cruce is None else cruce
    sin_cruce = set(CR.SIN_CRUCE if sin_cruce is None else sin_cruce)
    quantum = {str(c) for c in programas_quantum}
    facultades = {CR.normalizar(f) for f in facultad_por_programa.values() if f}
    destino = {CR.normalizar(k): (CR.normalizar(u), CR.normalizar(s)) for k, (u, s) in cruce.items()}
    original = {(CR.normalizar(u), CR.normalizar(s)): (u, s) for u, s in cruce.values()}
    anio = str(anio_pesos)

    celdas = [f for f in inscripciones if str(f["anio"]) == anio]
    credito: Dict[str, float] = defaultdict(float)
    con_credito: Dict[str, float] = defaultdict(float)
    for f in celdas:
        if f.get("departamento"):
            k = CR.normalizar(f["departamento"])
            credito[k] += float(f["creditos"] or 0)
            con_credito[k] += float(f["n_con_creditos"] or 0)

    pesos: Dict[Tuple[str, str], Dict[str, float]] = defaultdict(lambda: defaultdict(float))
    cob = {"anio_pesos": int(anio_pesos), "intentos_total": 0, "intentos_cruzados": 0, "intentos_sin_cruce": 0, "intentos_sin_seccion": 0,
           "desconocidos": {}, "destinos_sin_costo": []}
    vistos: Dict[str, str] = {}
    for f in celdas:
        intentos = float(f["n_intentos"] or 0)
        cob["intentos_total"] += int(intentos)
        dep = f.get("departamento")
        if not dep:
            cob["intentos_sin_seccion"] += int(intentos)
            continue
        k = CR.normalizar(dep)
        if k in destino:
            media = credito[k] / con_credito[k] if con_credito[k] > 0 else 1.0
            peso = float(f["creditos"] or 0) + (intentos - float(f["n_con_creditos"] or 0)) * media
            pesos[destino[k]][str(f["cod_carrera"])] += peso
            cob["intentos_cruzados"] += int(intentos)
        elif k in sin_cruce:
            cob["intentos_sin_cruce"] += int(intentos)
        else:
            nombre = vistos.setdefault(k, str(dep).strip())
            cob["desconocidos"][nombre] = cob["desconocidos"].get(nombre, 0) + int(intentos)

    secciones_costo = [c for c in costos if int(c["anio"]) == int(anio_costos)]
    claves_costo = {(CR.normalizar(c["unidad"]), CR.normalizar(c["seccion"])) for c in secciones_costo}
    cob["destinos_sin_costo"] = sorted(" / ".join(original[k]) for k in pesos if k not in claves_costo)

    matriculados: Dict[str, float] = defaultdict(float)
    for m in matricula:
        if str(m["anio"]) == anio:
            matriculados[str(m["cod_carrera"])] += float(m["n_estudiantes"] or 0)
    por_facultad: Dict[str, List[str]] = defaultdict(list)
    for cod in quantum:
        fac = facultad_por_programa.get(cod)
        if fac:
            por_facultad[CR.normalizar(fac)].append(cod)

    programas = {cod: _vacio() for cod in sorted(quantum)}
    buckets = {b: _vacio() for b in BUCKETS}
    fuente = _vacio()
    pesos_programa = {cod: 0.0 for cod in programas}
    secciones: List[Dict[str, Any]] = []

    def dar(destino_: Dict[str, float], c: Mapping[str, Any], fraccion: float) -> None:
        for comp in PARTES:
            destino_[comp] += float(c.get(comp) or 0.0) * fraccion

    for c in secciones_costo:
        clave = (CR.normalizar(c["unidad"]), CR.normalizar(c["seccion"]))
        for comp in PARTES:
            fuente[comp] += float(c.get(comp) or 0.0)
        peso_total = sum(pesos.get(clave, {}).values())
        repartida = True
        if _es_comun(c["unidad"]):
            clase = "comun"
            dar(buckets["comunes"], c, 1.0)
        elif peso_total > 0:
            clase = "docente"
            for cod, w in pesos[clave].items():
                dar(programas[cod] if cod in programas else buckets["fuera_del_modelo"], c, w / peso_total)
                if cod in pesos_programa:
                    pesos_programa[cod] += w
        elif clave[0] in facultades:
            clase = "oficina"
            propios = por_facultad.get(clave[0], [])
            matr = sum(matriculados[cod] for cod in propios)
            if matr > 0:
                for cod in propios:
                    dar(programas[cod], c, matriculados[cod] / matr)
            else:
                dar(buckets["sin_repartir"], c, 1.0)
                repartida = False
        else:
            clase = "sin_docencia"
            dar(buckets["sin_repartir"], c, 1.0)
            repartida = False
        secciones.append({"unidad": c["unidad"], "seccion": c["seccion"], "clase": clase, "repartida": repartida,
                          **{comp: float(c[comp]) for comp in COMPONENTES}, "total": sum(float(c[comp]) for comp in COMPONENTES)})
    return {"anio_pesos": int(anio_pesos), "anio_costos": int(anio_costos), "programas": programas, "buckets": buckets, "fuente": fuente,
            "secciones": secciones, "pesos_programa": pesos_programa, "cobertura": cob}


# ------------------------------------------------------------------------------------------------------ document
def armar_documento(reparto: Mapping[str, Any], matricula: Iterable[Mapping[str, Any]], facultad_por_programa: Mapping[str, str],
                    programas_quantum: Iterable[str], ahora: datetime, anio_base: int = ANIO_BASE,
                    matricula_ingresos: Optional[Mapping[str, float]] = None,
                    institucional: Optional[Sequence[Mapping[str, Any]]] = None) -> Dict[str, Any]:
    """``{"meta", "programas"}``: per Quantum program planta/honorarios/otros of the base year, its base enrolment and where the figure comes from.

    A program with no weight in the base year keeps its amounts at 0, is marked ``sin_datos`` and is listed in ``meta`` (the engine falls back
    to its faculty later). Any office cost such a program had received goes to ``sin_repartir``, so the document still adds up to the source.
    ``n_base`` is the enrolment of the revenue document when it has one (students who pay without taking courses count there), else the students
    with courses. ``institucional`` (D151, ``leer_institucional``) adds ``meta.institucional = {"anios": [...]}``: the totals of the whole university.
    """
    buckets = {b: dict(v) for b, v in reparto["buckets"].items()}
    base = defaultdict(float)
    for m in matricula:
        if str(m["anio"]) == str(anio_base):
            base[str(m["cod_carrera"])] += float(m["n_estudiantes"] or 0)
    base.update({str(cod): float(n) for cod, n in (matricula_ingresos or {}).items() if n and float(n) > 0})
    programas: List[Dict[str, Any]] = []
    sin_datos: List[str] = []
    for cod in sorted({str(c) for c in programas_quantum}):
        con_datos = reparto["pesos_programa"].get(cod, 0.0) > 0
        montos = reparto["programas"].get(cod, _vacio()) if con_datos else _vacio()
        if not con_datos:
            sin_datos.append(cod)
            for c, v in reparto["programas"].get(cod, _vacio()).items():
                buckets["sin_repartir"][c] += v
        programas.append({"cod_programa": cod, "facultad": facultad_por_programa.get(cod, ""), **{c: montos[c] for c in PARTES},
                          "n_base": int(base.get(cod, 0)), "fuente": "programa" if con_datos else "sin_datos"})
    cob = reparto["cobertura"]
    meta = {"version_datos": version_datos(ahora), "anio_base": int(anio_base), "anio_costos": reparto["anio_costos"], "moneda": "pesos",
            "totales": dict(reparto["fuente"]), "buckets": buckets,
            "programas_sin_datos": sin_datos,
            "cobertura": {k: cob[k] for k in ("intentos_total", "intentos_cruzados", "intentos_sin_cruce", "intentos_sin_seccion")},
            "supuestos": list(SUPUESTOS)}
    if institucional:
        meta["institucional"] = {"anios": [dict(f) for f in institucional]}
    return {"meta": meta, "programas": programas}


# ------------------------------------------------------------------------------------------------------ gates and report
def _conciliacion(r: Mapping[str, Any]) -> Dict[str, Dict[str, float]]:
    out = {}
    for c in COMPONENTES:
        repartido = sum(p[c] for p in r["programas"].values()) + sum(b[c] for b in r["buckets"].values())
        out[c] = {"fuente": r["fuente"][c], "repartido": repartido, "diferencia": repartido - r["fuente"][c]}
    return out


def _costo_facultades(r: Mapping[str, Any], facultad_por_programa: Mapping[str, str],
                      medida: Callable[[Mapping[str, float]], float] = _total) -> Dict[str, float]:
    out = {f: 0.0 for f in sorted({f for f in facultad_por_programa.values() if f})}
    for cod, p in r["programas"].items():
        fac = facultad_por_programa.get(cod)
        if fac:
            out[fac] += medida(p)
    return out


def _razon_sin_repartir(r: Mapping[str, Any]) -> float:
    directo = _total(r["fuente"]) - _total(r["buckets"]["comunes"])
    return _total(r["buckets"]["sin_repartir"]) / directo if directo > 0 else 0.0


def _razon_fuera(r: Mapping[str, Any]) -> float:
    directo = _total(r["fuente"]) - _total(r["buckets"]["comunes"])
    return _total(r["buckets"]["fuera_del_modelo"]) / directo if directo > 0 else 0.0


def estabilidad(repartos: Mapping[int, Mapping[str, Any]], facultad_por_programa: Mapping[str, str], anio_base: int = ANIO_BASE) -> Dict[str, float]:
    """Per faculty, the largest relative change of its allocated cost when the weights come from another year instead of ``anio_base``."""
    base = _costo_facultades(repartos[anio_base], facultad_por_programa)
    cambio = {f: 0.0 for f, v in base.items() if v > 0}
    for anio, r in repartos.items():
        if anio == anio_base:
            continue
        otro = _costo_facultades(r, facultad_por_programa)
        for f in cambio:
            cambio[f] = max(cambio[f], abs(otro[f] - base[f]) / base[f])
    return cambio


def estabilidad_programas(repartos: Mapping[int, Mapping[str, Any]], anio_base: int = ANIO_BASE) -> Dict[str, float]:
    """Per program with cost in the base year, the largest relative change of its cost with the weights of another year. Informative, not a
    gate: it tells how far the figures by program can be trusted, which the figure by faculty hides."""
    base = {cod: _total(p) for cod, p in repartos[anio_base]["programas"].items()}
    return {cod: max((abs(_total(r["programas"][cod]) - v) / v for a, r in repartos.items() if a != anio_base), default=0.0)
            for cod, v in base.items() if v > 0}


def veredicto(repartos: Mapping[int, Mapping[str, Any]], facultad_por_programa: Mapping[str, str], anio_base: int = ANIO_BASE) -> Tuple[bool, List[str]]:
    """``(pasa, motivos)`` of the gates: exact reconciliation, at most 5 % of the direct cost unallocated, at most 10 % change by faculty, and three
    against a false pass (codes or names that do not match): cost outside the model, attempts with a mapped department and unknown names."""
    r = repartos[anio_base]
    motivos: List[str] = []
    for c, v in _conciliacion(r).items():
        if abs(v["diferencia"]) > TOLERANCIA_PESOS:
            motivos.append(f"conciliacion de {c} con diferencia de {v['diferencia']:,.0f} pesos")
    razon = _razon_sin_repartir(r)
    if razon > UMBRAL_SIN_REPARTIR:
        motivos.append(f"{razon:.1%} del costo directo queda sin repartir (máximo {UMBRAL_SIN_REPARTIR:.0%})")
    fuera = _razon_fuera(r)
    if fuera > UMBRAL_FUERA_DEL_MODELO:
        motivos.append(f"{fuera:.1%} del costo directo queda fuera del modelo (máximo {UMBRAL_FUERA_DEL_MODELO:.0%}); revise los códigos de carrera")
    cob = r["cobertura"]
    total = cob["intentos_total"]
    cubierto = cob["intentos_cruzados"] / total if total else 0.0
    if cubierto < UMBRAL_COBERTURA:
        motivos.append(f"cobertura: solo {cubierto:.1%} de las inscripciones tiene departamento cruzado (mínimo {UMBRAL_COBERTURA:.0%})")
    desconocidos = sum(cob["desconocidos"].values()) / total if total else 0.0
    if desconocidos > UMBRAL_DESCONOCIDOS:
        motivos.append(f"{desconocidos:.1%} de las inscripciones tiene un departamento desconocido (máximo {UMBRAL_DESCONOCIDOS:.0%})")
    cambios = estabilidad(repartos, facultad_por_programa, anio_base)
    peor = max(cambios.values(), default=0.0)
    if peor > UMBRAL_ESTABILIDAD:
        motivos.append(f"estabilidad: una facultad cambia {peor:.1%} según el año de los pesos (máximo {UMBRAL_ESTABILIDAD:.0%})")
    return (not motivos), motivos


def _mm(valor: float) -> str:
    return f"{valor / 1e6:,.1f}"


def informe(repartos: Mapping[int, Mapping[str, Any]], doc: Mapping[str, Any], facultad_por_programa: Mapping[str, str],
            costos: Iterable[Mapping[str, Any]], cruce: Optional[Mapping[str, Tuple[str, str]]] = None, revisar: Optional[Iterable[str]] = None,
            anio_base: int = ANIO_BASE) -> str:
    """Plain-text allocation report for the user; its last line is ``ETAPA 1: PASA`` or ``ETAPA 1: REVISAR (reasons)``. Amounts in millions."""
    cruce = CR.CRUCE if cruce is None else cruce
    revisar = sorted(CR.REVISAR if revisar is None else revisar)
    r = repartos[anio_base]
    cob = r["cobertura"]
    pasa, motivos = veredicto(repartos, facultad_por_programa, anio_base)
    L: List[str] = [f"Margen de docencia, etapa 1: costo directo {r['anio_costos']} repartido con los pesos de {r['anio_pesos']} (montos en millones de pesos)", ""]

    L.append("CONCILIACION (programas + fuera del modelo + sin repartir + comunes = fuente)")
    for c, v in _conciliacion(r).items():
        L.append(f"  {c}: fuente {_mm(v['fuente'])} | repartido {_mm(v['repartido'])} | diferencia {v['diferencia']:,.2f} pesos")
    en_programas = sum(_total(p) for p in r["programas"].values())
    L.append(f"  en programas del modelo {_mm(en_programas)} | fuera del modelo {_mm(_total(r['buckets']['fuera_del_modelo']))} | "
             f"sin repartir {_mm(_total(r['buckets']['sin_repartir']))} | comunes {_mm(_total(r['buckets']['comunes']))}")

    total = cob["intentos_total"] or 1
    L += ["", f"COBERTURA (inscripciones de {cob['anio_pesos']}, {cob['intentos_total']:,} en total)",
          f"  con departamento cruzado: {cob['intentos_cruzados'] / total:.1%}",
          f"  sin sección o sin departamento: {cob['intentos_sin_seccion'] / total:.1%}",
          f"  con departamento sin cruce a propósito: {cob['intentos_sin_cruce'] / total:.1%}",
          f"  con departamento desconocido: {sum(cob['desconocidos'].values()) / total:.1%}"]
    for nombre, n in sorted(cob["desconocidos"].items(), key=lambda kv: -kv[1]):
        L.append(f"    desconocido: {nombre} ({n:,} inscripciones)")
    for d in cob["destinos_sin_costo"]:
        L.append(f"  cruce sin fila de costo: {d}")

    razon = _razon_sin_repartir(r)
    L += ["", "SIN REPARTIR (compuerta: hasta 5 % del costo directo, sin contar los comunes)",
          f"  {razon:.1%} del costo directo queda sin repartir: {'PASS' if razon <= UMBRAL_SIN_REPARTIR else 'REVISAR'}"]
    for s in sorted((s for s in r["secciones"] if not s["repartida"]), key=lambda s: -s["total"]):
        L.append(f"    {s['unidad']} / {s['seccion']}: {_mm(s['total'])}")

    L += ["", f"ESTABILIDAD (costo por facultad con los pesos de otros años frente a {anio_base}; compuerta 10 %)"]
    cambios = estabilidad(repartos, facultad_por_programa, anio_base)
    if len(repartos) < 2:
        L.append("  sin otros años para comparar")
    else:
        L.append(f"  años comparados: {', '.join(str(a) for a in sorted(repartos))}")
        for f, v in sorted(cambios.items(), key=lambda kv: -kv[1]):
            L.append(f"  {f}: {v:.1%}")
        peor = max(cambios.values(), default=0.0)
        L.append(f"  cambio máximo {peor:.1%}: {'PASS' if peor <= UMBRAL_ESTABILIDAD else 'REVISAR'}")
        por_programa = estabilidad_programas(repartos, anio_base)
        L.append(f"  POR CARRERA (informativo, no es compuerta): {sum(v > UMBRAL_ESTABILIDAD for v in por_programa.values())} de "
                 f"{len(por_programa)} cambian más de 10 %")
        for cod, v in sorted(por_programa.items(), key=lambda kv: -kv[1]):
            if v > UMBRAL_ESTABILIDAD:
                L.append(f"    {cod}: {v:.1%}")

    L += ["", "POR FACULTAD (costo directo según la unidad que lo registra frente al repartido a sus carreras)"]
    contabilizado: Dict[str, float] = defaultdict(float)
    for c in costos:
        if int(c["anio"]) == anio_base and not _es_comun(c["unidad"]):
            contabilizado[CR.normalizar(c["unidad"])] += float(c["total"])
    repartido = _costo_facultades(r, facultad_por_programa)
    investigacion = _costo_facultades(r, facultad_por_programa, lambda p: p[INVESTIGACION])
    L.append("  facultad | registrado | repartido | de lo repartido, investigación")
    for f in sorted(repartido):
        L.append(f"  {f} | {_mm(contabilizado.get(CR.normalizar(f), 0.0))} | {_mm(repartido[f])} | {_mm(investigacion[f])}")

    L += ["", "PARES A REVISAR (cruces plausibles pero no evidentes; ya se usan)"]
    for k in revisar:
        par = cruce.get(k)
        L.append(f"  {k} -> {par[0]} / {par[1]}" if par else f"  {k} (no está en el cruce)")
    if not revisar:
        L.append("  ninguno")

    sin_datos = doc["meta"]["programas_sin_datos"]
    L += ["", "PROGRAMAS SIN DATOS (sin peso en el año base; quedan en 0 y el motor usará su facultad)",
          f"  {', '.join(sin_datos) if sin_datos else 'ninguno'}", ""]
    L.append("ETAPA 1: PASA" if pasa else f"ETAPA 1: REVISAR ({'; '.join(motivos)})")
    return "\n".join(L)


def puede_escribir(pasa: bool, forzar: bool = False) -> bool:
    """Whether ``--escribir`` may INSERT: only when the report passes, or with ``--forzar``."""
    return bool(pasa or forzar)


# ------------------------------------------------------------------------------------------------------ CLI (controller only)
AYUDA_SOLO_INSTITUCIONAL = ("adds or replaces only the institution totals (meta.institucional, D151) in the meta row of an existing version of "
                            "neural_mart.quantum_costos, from --fuente (writes one row key, recomputes nothing); without a value it takes the latest version. "
                            "Restart the local backend afterwards (reiniciar el backend local): it caches each version")


def leer_argumentos(argv: Optional[Sequence[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--fuente", type=Path, default=FUENTE_POR_DEFECTO, help="R101 cost source (tab separated)")
    parser.add_argument("--out", type=Path, default=RAIZ / "artefactos" / "quantum_costos.json")
    parser.add_argument("--informe", type=Path, default=RAIZ / "artefactos" / "quantum_costos_informe.txt")
    parser.add_argument("--escribir", action="store_true", help="INSERT the version into neural_mart.quantum_costos on the dev database")
    parser.add_argument("--forzar", action="store_true", help="write even when the report does not pass")
    parser.add_argument("--solo-institucional", nargs="?", const="", default=None, metavar="VERSION", help=AYUDA_SOLO_INSTITUCIONAL)
    return parser.parse_args(argv)


def solo_institucional(conn, version: str, fuente: Path) -> Tuple[str, List[int]]:
    """Reads only the source file and updates ``meta.institucional`` of ``version`` (``""``: the latest version). Returns ``(version, years)``."""
    from pipelines.marts import quantum_costos as MC

    institucional = leer_institucional(fuente.read_text(encoding="utf-8"))
    usada = version or MC.ultima_version(conn)
    MC.reemplazar_institucional(conn, usada, institucional)
    return usada, [int(f["anio"]) for f in institucional]


def resumen_institucional(version: str, anios: Sequence[int]) -> str:
    """The line the command prints: version and years, never amounts."""
    return (f"institucional de {version}: {len(anios)} años ({', '.join(str(a) for a in anios)}) en la fila meta. "
            "Reinicie el backend local: guarda en memoria cada versión.")


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = leer_argumentos(argv)
    try:
        from datetime import timezone

        from evaluation.quantum_finanzas import _programas_de_tasas
        from pipelines.common.db import dev_connection
        from pipelines.marts import quantum_costos as MC
        from pipelines.marts.quantum_tasas import a_json
        from psycopg.rows import dict_row

        if args.solo_institucional is not None:
            with dev_connection() as dev:
                version, anios = solo_institucional(dev, args.solo_institucional, args.fuente)
            print(resumen_institucional(version, anios))
            return 0
        texto_fuente = args.fuente.read_text(encoding="utf-8")
        costos = leer_costos(texto_fuente)
        with dev_connection() as dev:
            facultades, programas = _programas_de_tasas(dev)
            with dev.cursor(row_factory=dict_row) as cur:
                cur.execute(sql_inscripciones())
                inscripciones = list(cur.fetchall())
                cur.execute(sql_matricula())
                matricula = list(cur.fetchall())
                cur.execute(sql_matricula_ingresos(), (ANIO_BASE,))
                matricula_ingresos = {str(f["cod_programa"]): float(f["n"] or 0) for f in cur.fetchall()}
        repartos = {a: repartir(costos, inscripciones, matricula, facultades, programas, a) for a in ANIOS_PESOS}
        doc = armar_documento(repartos[ANIO_BASE], matricula, facultades, programas, datetime.now(timezone.utc),
                              matricula_ingresos=matricula_ingresos, institucional=leer_institucional(texto_fuente))
        texto = informe(repartos, doc, facultades, costos)
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(a_json(doc), encoding="utf-8")
        args.informe.write_text(texto, encoding="utf-8")
        print(texto)
        if args.escribir:
            pasa, _ = veredicto(repartos, facultades)
            if not puede_escribir(pasa, args.forzar):
                print("NO SE ESCRIBIÓ: el informe no pasa; revise los motivos o repita con --forzar.", file=sys.stderr)
                return 2
            with dev_connection() as dev:
                print(MC.escribir(dev, doc))
    except Exception as exc:  # no secrets in these messages
        print(f"ERROR: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
