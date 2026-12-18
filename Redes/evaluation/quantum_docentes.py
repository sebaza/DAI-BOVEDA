"""Quantum staff layer (D158): students per permanent professor, in full-time equivalents (JCE).

Two modes, both aggregates only (the repository is public: no person, no unit amount, no staff file is ever written to a tracked file):

* ``--extraer RUTA.xlsx`` reads the academic-staff sheet of the SIES consolidated workbook (standard library only) and writes the untracked
  ``artefactos/quantum_docentes.json``: totals, JCE per sede and JCE per (cost unit, cost section). ``rut`` is only used to count distinct
  people in memory.
* ``--cargar [VERSION]`` allocates that JCE to programs with ``quantum_costos.repartir`` (the same credit weights as the cost layer, used with the
  staff as pseudo cost rows) and INSERTS the cost document of ``VERSION`` (default: the latest) as a NEW version carrying ``jce`` per program
  and ``meta.docentes``. The old version is never touched. It reads the dev database and is run by the user, never by the writer.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import zipfile
import xml.etree.ElementTree as ET
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

from evaluation import quantum_costos as QC
from evaluation import quantum_costos_cruce as CR

RAIZ = Path(__file__).resolve().parents[1]
ARTEFACTO = RAIZ / "artefactos" / "quantum_docentes.json"
HOJA = "academicos_f"
COLUMNAS = ("sede", "rut", "unidad", "tipo_contrato", "jce", "year")
PLANTA = frozenset({"INDEFINIDO", "PLAZO FIJO"})
HORA = frozenset({"HONORARIO"})
SEDES = ("Antofagasta", "Coquimbo")
SEDE_DE = {"antofagasta": "Antofagasta", "san pedro de atacama": "Antofagasta", "coquimbo": "Coquimbo"}
ANIO_PESOS = 2025                    # last complete year of the credit weights, closest to the staff year
MIN_ASIGNADO = 0.80                  # share of the JCE that must land on programs, else nothing is written
TOLERANCIA = 1e-6
NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
NS_REL = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"


# ------------------------------------------------------------------------------------------------------ xlsx reader
def _columna(ref: str) -> int:
    n = 0
    for ch in re.match(r"[A-Z]+", ref).group(0):
        n = n * 26 + ord(ch) - 64
    return n - 1


def _texto_celda(c: ET.Element, compartidas: Sequence[str]) -> Optional[str]:
    t = c.get("t")
    if t == "inlineStr":
        return "".join(x.text or "" for x in c.iter(NS + "t"))
    v = c.find(NS + "v")
    if v is None or v.text is None:
        return None
    if t == "s":
        return compartidas[int(v.text)]
    return v.text


def filas_hoja(ruta: Path, hoja: str = HOJA) -> List[Dict[str, Optional[str]]]:
    """Rows of one sheet as ``{header: text}`` (shared strings, inline strings, formula strings and numbers; columns located by header)."""
    with zipfile.ZipFile(ruta) as z:
        libro = ET.fromstring(z.read("xl/workbook.xml"))
        rel_id = next((s.get(NS_REL + "id") for s in libro.iter(NS + "sheet") if s.get("name") == hoja), None)
        if rel_id is None:
            raise ValueError(f"sheet {hoja!r} not found")
        rels = ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))
        destino = next(r.get("Target") for r in rels if r.get("Id") == rel_id)
        destino = destino.lstrip("/") if destino.startswith("/") else "xl/" + destino
        compartidas: List[str] = []
        if "xl/sharedStrings.xml" in z.namelist():
            for si in ET.fromstring(z.read("xl/sharedStrings.xml")).iter(NS + "si"):
                compartidas.append("".join(t.text or "" for t in si.iter(NS + "t")))
        cabecera: Dict[int, str] = {}
        out: List[Dict[str, Optional[str]]] = []
        for _, el in ET.iterparse(z.open(destino)):
            if el.tag != NS + "row":
                continue
            valores = {_columna(c.get("r")): _texto_celda(c, compartidas) for c in el if c.get("r")}
            if not cabecera:
                cabecera = {i: (v or "").strip() for i, v in valores.items()}
            else:
                out.append({cabecera[i]: v for i, v in valores.items() if i in cabecera})
            el.clear()
    return out


# ------------------------------------------------------------------------------------------------------ unit table
def _u(f: str) -> Tuple[str, str]:
    return (f, f)


# SIES unit name (normalized) -> (cost unit, cost section) as ``quantum_costos_cruce`` writes them, so ``repartir`` classifies it.
# Entries are reviewable; a unit with permanent staff that is not here is an error naming it.
UNIDADES: Dict[str, Tuple[str, str]] = {
    "centro de biotecnologia": _u("Centro de Biotecnología"),
    "departamento ingenieria quimica y de medio ambiente": CR.CRUCE["depto de ing quimica"],
    "departamento ciencias geologicas": CR.CRUCE["depto de ciencias geologicas"],
    "departamento gestion de la construccion": CR.CRUCE["depto de g de la construc"],
    "departamento ingenieria civil": CR.CRUCE["depto de ingenieria civil"],
    "departamento ingenieria metalurgica y minas": CR.CRUCE["depto de ing met y minas"],
    "departamento de administracion": CR.CRUCE["departamento administracion"],
    "departamento de auditoria contabilidad y control de gestion": CR.CRUCE["depto aud cont y c de g"],
    "departamento de ciencias farmaceuticas": CR.CRUCE["depto de c farmaceuticas"],
    "departamento de economia": CR.CRUCE["depto de economia"],
    "departamento de fisica": CR.CRUCE["departamento de fisica"],
    "departamento de ingenieria industrial": CR.CRUCE["depto de ing industrial"],
    "departamento de ingenieria de sistemas y computacion": CR.CRUCE["depto de ing de sist y com"],
    "departamento de matematicas": CR.CRUCE["depto de matematicas"],
    "departamento de quimica": CR.CRUCE["depto de quimica"],
    "departamento de teologia antofagasta": CR.CRUCE["depto de teologia afta"],
    "escuela de educacion": CR.CRUCE["escuela de educacion"],
    "escuela de arquitectura": CR.CRUCE["escuela de arquitectura"],
    "escuela de derecho antofagasta": CR.CRUCE["escuela de derecho antofagasta"],
    "escuela de lenguas y literatura": CR.CRUCE["escuela de ingles"],
    "escuela de periodismo": CR.CRUCE["escuela de periodismo"],
    "escuela de psicologia": CR.CRUCE["escuela de psicologia"],
    "instituto de astronomia": _u("Instituto de Astronomía"),
    "departamento biologia marina": CR.CRUCE["depto de biologia marina"],
    "departamento de acuicultura": CR.CRUCE["depto de acuicultura"],
    "departamento de ciencias biomedicas": CR.CRUCE["depto de ciencias biomedicas"],
    "departamento de clinicas": CR.CRUCE["depto de clinicas"],
    "departamento de ensenanza de las ciencias basicas": CR.CRUCE["depto ens cs basicas"],
    "departamento de salud publica": CR.CRUCE["depto de salud publica"],
    "departamento de teologia coquimbo": CR.CRUCE["depto de teologia cqbo"],
    "escuela de ciencias empresariales": CR.CRUCE["escuela de cs empresariales"],
    "escuela de derecho coquimbo": CR.CRUCE["escuela de derecho coquimbo"],
    "escuela de educacion coquimbo": CR.CRUCE["escuela de educacion coquimbo"],
    "escuela de ingenieria": CR.CRUCE["escuela de ingenieria"],
    "escuela de prevencion de riesgo y medio ambiente": CR.CRUCE["escuela de prev de r y ma"],
    "instituto de ciencias religiosas y filosofia": _u(CR.ICRF),
    "laboratorio de idiomas": _u("Laboratorio de Idiomas"),
    "oficina educacion medica": _u(CR.FMEDICINA),
    "secretaria de pregado y estudiantil de sede": _u("Secretaría de Pregrado y Estudiantil de Sede"),
    "instituto investigaciones arqueologicas y museo": _u("Instituto de Investigaciones Arqueológicas y Museo"),
}
FACULTADES = {CR.normalizar(f): f for f in (CR.FCIENCIAS, CR.FCIC, CR.FMAR, CR.FJURIDICAS, CR.FEA, CR.FEDUCACION, CR.FHUMANIDADES, CR.FICG, CR.FMEDICINA)}
# Institute of Public Policies: one cost pair per sede.
IPP = {"antofagasta": CR.IPP_A, "coquimbo": CR.IPP_C}


def _sede(valor: Optional[str]) -> str:
    sede = SEDE_DE.get(CR.normalizar(valor or ""))
    if sede is None:
        raise ValueError(f"unknown sede {valor!r}")
    return sede


def clasificar(unidad: str, sede: str) -> Tuple[str, str]:
    """Cost ``(unidad, seccion)`` of a SIES unit name; ``ValueError`` naming the unit when it is not in the table."""
    k = CR.normalizar(unidad)
    if k in UNIDADES:
        return UNIDADES[k]
    if k in FACULTADES:
        return _u(FACULTADES[k])
    if k == "instituto de politicas publicas":
        return _u(IPP[CR.normalizar(sede)])
    raise ValueError(f"unit {unidad!r} (sede {sede}) has permanent staff but is not mapped in UNIDADES")


# ------------------------------------------------------------------------------------------------------ extraction
def _numero(texto: Optional[str]) -> float:
    try:
        return float(str(texto).replace(",", ".")) if texto not in (None, "") else 0.0
    except ValueError:
        return 0.0


def extraer(filas: Iterable[Mapping[str, Optional[str]]]) -> Dict[str, Any]:
    """Aggregate the staff rows: people and JCE of planta and hourly staff, JCE per sede and per cost (unit, section).

    Planta is ``INDEFINIDO`` or ``PLAZO FIJO``; hourly is ``HONORARIO``; an empty contract (scholarship holders) is excluded and counted.
    Units with only hourly staff need no mapping. The year is the latest one in the rows (they are not mixed).
    """
    anios = set()
    personas, personas_hora = set(), set()
    jce = jce_hora = 0.0
    excluidas = 0
    por_sede: Dict[str, float] = defaultdict(float)
    por_seccion: Dict[Tuple[str, str, str], float] = defaultdict(float)
    for f in filas:
        contrato = (f.get("tipo_contrato") or "").strip().upper()
        if f.get("year"):
            anios.add(int(float(f["year"])))
        if contrato in PLANTA:
            sede = _sede(f.get("sede"))
            j = _numero(f.get("jce"))
            personas.add(f.get("rut") or id(f))
            jce += j
            por_sede[sede] += j
            unidad, seccion = clasificar(f.get("unidad") or "", sede)
            por_seccion[(unidad, seccion, sede)] += j
        elif contrato in HORA:
            personas_hora.add(f.get("rut") or id(f))
            jce_hora += _numero(f.get("jce"))
        else:
            excluidas += 1
    if len(anios) != 1:
        raise ValueError(f"the staff rows must belong to one year, found {sorted(anios)}")
    return {"anio": anios.pop(), "personas": len(personas), "jce": jce, "personas_hora": len(personas_hora), "jce_hora": jce_hora,
            "excluidas": excluidas, "por_sede": {s: por_sede.get(s, 0.0) for s in SEDES},
            "secciones": [{"unidad": u, "seccion": s, "sede": sd, "jce": v} for (u, s, sd), v in sorted(por_seccion.items())]}


def resumen_extraccion(d: Mapping[str, Any]) -> str:
    """Totals only, never rows."""
    sedes = ", ".join(f"{s} {v:.1f}" for s, v in d["por_sede"].items())
    return (f"docentes {d['anio']}: planta {d['personas']} personas, {d['jce']:.1f} JCE ({sedes}); honorarios {d['personas_hora']} personas, "
            f"{d['jce_hora']:.1f} JCE; {d['excluidas']} filas sin contrato excluidas.")


# ------------------------------------------------------------------------------------------------------ allocation (pure)
def costos_de_docentes(d: Mapping[str, Any], anio_costos: int) -> List[Dict[str, Any]]:
    """The staff as pseudo cost rows for ``repartir``: ``planta`` is the JCE, the other parts are 0."""
    return [{"anio": anio_costos, "unidad": s["unidad"], "seccion": s["seccion"], "planta": float(s["jce"]), "honorarios": 0.0, "otros": 0.0,
             "investigacion": 0.0, "total": float(s["jce"])} for s in d["secciones"]]


def asignar(d: Mapping[str, Any], inscripciones: Sequence[Mapping[str, Any]], matricula: Sequence[Mapping[str, Any]],
            facultad_por_programa: Mapping[str, str], programas: Sequence[str], anio_pesos: int = ANIO_PESOS,
            anio_costos: int = QC.ANIO_BASE) -> Dict[str, Any]:
    """Allocate the JCE with the cost layer's credit weights. Returns ``jce`` per program, ``buckets``, ``total`` and ``asignado``.

    Raises ``ValueError`` when programs + buckets do not add up to the source JCE or less than ``MIN_ASIGNADO`` of it lands on programs.
    """
    r = QC.repartir(costos_de_docentes(d, anio_costos), inscripciones, matricula, facultad_por_programa, programas, anio_pesos, anio_costos)
    jce = {cod: float(v["planta"]) for cod, v in r["programas"].items()}
    buckets = {b: float(v["planta"]) for b, v in r["buckets"].items()}
    total = float(sum(float(s["jce"]) for s in d["secciones"]))
    asignado = sum(jce.values())
    if abs(asignado + sum(buckets.values()) - total) > TOLERANCIA:
        raise ValueError("the allocated JCE and the buckets do not add up to the source JCE")
    if total <= 0 or asignado < MIN_ASIGNADO * total:
        raise ValueError(f"only {100 * asignado / total if total else 0:.1f} % of the JCE lands on programs (minimum {100 * MIN_ASIGNADO:.0f} %)")
    return {"jce": jce, "buckets": buckets, "total": total, "asignado": asignado}


def aplicar(doc: Mapping[str, Any], d: Mapping[str, Any], asig: Mapping[str, Any], anio_pesos: int = ANIO_PESOS, ahora: Optional[datetime] = None) -> Dict[str, Any]:
    """The cost document with ``jce`` on each program row and ``meta.docentes``; the rest is copied unchanged and under a new ``version_datos``."""
    from evaluation.quantum_documento import version_datos

    meta = dict(doc["meta"])
    meta["version_datos"] = version_datos(ahora or datetime.now(timezone.utc))
    meta["docentes"] = {"anio": int(d["anio"]), "anio_pesos": int(anio_pesos), "personas": int(d["personas"]), "jce": float(d["jce"]),
                        "personas_hora": int(d["personas_hora"]), "jce_hora": float(d["jce_hora"]),
                        "por_sede": {s: float(d["por_sede"][s]) for s in SEDES}}
    programas = [{**dict(p), "jce": float(asig["jce"].get(str(p["cod_programa"]), 0.0))} for p in doc.get("programas", [])]
    return {"meta": meta, "programas": programas}


def informe(doc: Mapping[str, Any], asig: Mapping[str, Any]) -> str:
    """JCE per faculty and the unallocated JCE; never per person."""
    por_fac: Dict[str, float] = defaultdict(float)
    for p in doc["programas"]:
        por_fac[str(p["facultad"])] += float(p["jce"])
    lineas = [f"version {doc['meta']['version_datos']}"] + [f"  {f}: {v:.1f} JCE" for f, v in sorted(por_fac.items())]
    lineas.append(f"  sin asignar a carreras: {asig['total'] - asig['asignado']:.1f} JCE de {asig['total']:.1f}")
    return "\n".join(lineas)


# ------------------------------------------------------------------------------------------------------ CLI
def leer_documento(conn, version: str = "", mart_schema: str = "neural_mart") -> Dict[str, Any]:
    """``{"meta", "programas"}`` of a cost version (``""``: the latest)."""
    from pipelines.marts import quantum_costos as MC

    usada = version or MC.ultima_version(conn, mart_schema)
    with conn.cursor() as cur:
        cur.execute(f"SELECT cod_programa, contenido FROM {mart_schema}.quantum_costos WHERE version_datos = %s ORDER BY cod_programa", (usada,))
        filas = cur.fetchall()
    meta = None
    programas: List[Dict[str, Any]] = []
    for cod, contenido in filas:
        valor = contenido if isinstance(contenido, dict) else json.loads(contenido)
        if cod == MC.CLAVE_META:
            meta = valor
        else:
            programas.append(valor)
    if meta is None:
        raise ValueError(f"version {usada!r} has no meta row")
    return {"meta": meta, "programas": programas}


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--extraer", type=Path, metavar="RUTA.xlsx", help="read the staff workbook and write the aggregate artefact (no database)")
    parser.add_argument("--cargar", nargs="?", const="", default=None, metavar="VERSION",
                        help="insert a NEW cost version with the staff allocated to programs (without a value: from the latest version)")
    parser.add_argument("--out", type=Path, default=ARTEFACTO)
    args = parser.parse_args(argv)
    try:
        if args.extraer is not None:
            d = extraer(filas_hoja(args.extraer))
            args.out.parent.mkdir(parents=True, exist_ok=True)
            args.out.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
            print(resumen_extraccion(d))
            return 0
        if args.cargar is None:
            parser.error("use --extraer RUTA.xlsx or --cargar [VERSION]")
        from evaluation.quantum_finanzas import _programas_de_tasas
        from pipelines.common.db import dev_connection
        from pipelines.marts import quantum_costos as MC
        from psycopg.rows import dict_row

        d = json.loads(args.out.read_text(encoding="utf-8"))
        with dev_connection() as dev:
            doc = leer_documento(dev, args.cargar)
            facultades, programas = _programas_de_tasas(dev)
            with dev.cursor(row_factory=dict_row) as cur:
                cur.execute(QC.sql_inscripciones())
                inscripciones = list(cur.fetchall())
                cur.execute(QC.sql_matricula())
                matricula = list(cur.fetchall())
        fac = {str(p["cod_programa"]): str(p["facultad"]) for p in doc["programas"]} or facultades
        asig = asignar(d, inscripciones, matricula, fac, [str(p["cod_programa"]) for p in doc["programas"]])
        nuevo = aplicar(doc, d, asig)
        with dev_connection() as dev:
            MC.escribir(dev, nuevo)
        print(informe(nuevo, asig))
        print("Reinicie el backend local: guarda en memoria cada versión.")
    except Exception as exc:  # no secrets in these messages
        print(f"ERROR: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
