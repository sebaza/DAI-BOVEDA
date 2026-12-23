"""Quantum Core, task 3: the versioned aggregate document ``artefactos/quantum_tasas.json`` (the input of the cohort-component simulator).

``python -m evaluation.quantum_documento`` reads the dev database (``DEV_*`` variables, read-only here), assembles the rates, the initial stock,
the entrants, the destinations, the graduation lags, the yearly series and the backtest inputs of ``evaluation.quantum_tasas`` and writes the JSON
(gitignored, AGGREGATES ONLY: no person key, no episode id). ``python -m tools.exportar_resumen_modelos`` then loads it into
``neural_mart.quantum_tasas`` (migration 042, INSERT-only versions). Nothing after ``CORTE`` is read.

The document also carries the yearly history aggregate (D139, row ``historia``). ``--solo-historia VERSION`` computes only that aggregate and adds
or replaces its row in an existing version (the one write of this module; the rates of the version are not touched).
``--solo-oficial VERSION`` does the same for the official UCN total (D149, ``meta.oficial_ucn``), from ``artefactos/oficial_sies.json``.
"""
from __future__ import annotations

import argparse
import sys
import time
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional

import pandas as pd

from evaluation import facultades as FA
from evaluation import quantum_matricula as QM
from evaluation import quantum_origen as QO
from evaluation import quantum_tasas as QT
from evaluation import vista_historica as VH
from evaluation.grupos_facultad import poner_facultad
from pipelines.marts import quantum_tasas as MQ

RAIZ = Path(__file__).resolve().parents[1]
ANIO_DESDE, ANIO_HASTA = 2016, int(QT.CORTE[:4])
FECHA_LIMITE = date(int(QT.CORTE[:4]), 7, 31)          # the last day of the semester ``CORTE`` (titles are dated by day)

# Derived Q_T3: plus the person key (titles without an episode match by person and program code) and the exit type (the backtest censoring
# needs it: an explicit exit is knowable in its own period, an absence exit one period later), bounded at CORTE.
_PREFIJO_T3 = "SELECT s.persona_key, s.episodio_id, s.episodio_especialidad_id, s.salida_tipo,"


def derivar_q_t3(base: str) -> str:
    """``base`` (``vista_historica.Q_T3``) with the person key, the specialty episode and the exit type selected and the admission bound ``<= CORTE`` appended;
    ``RuntimeError`` if the text no longer has the shape this patch relies on."""
    if not base.rstrip().endswith("WHERE s.k = 0") or "SELECT s.episodio_id," not in base:
        raise RuntimeError("vista_historica.Q_T3 changed: update the derived Q_T3 of quantum_documento")
    derivada = base.replace("SELECT s.episodio_id,", _PREFIJO_T3, 1) + "  AND s.periodo_admision <= %s\n"
    if _PREFIJO_T3 not in derivada or derivada == base:
        raise RuntimeError("the derived Q_T3 of quantum_documento does not select the person key, the specialty episode and the exit type")
    return derivada


Q_T3 = derivar_q_t3(VH.Q_T3)
Q_TRASLADOS = """
SELECT origen_episodio_id, destino_episodio_id, cod_programa_origen, cod_programa_destino, primer_periodo_destino, cuenta_abandono
FROM neural_mart.programa_traslados WHERE primer_periodo_destino <= %s
"""
Q_TITULOS = """
SELECT persona_key, codigo_carrera, episodio_id, fecha_titulacion FROM neural_core.titulacion
WHERE fecha_titulacion IS NOT NULL AND fecha_titulacion <= %s
"""

DEFINICIONES = [
    "La población es el pregrado de DAI Neural: los episodios de programa de pregrado con ingreso hasta el periodo de corte.",
    "Cada episodio termina en una de cinco clases: egreso, cambio de programa, eliminación académica, salida de la UCN o sigue en el programa.",
    "Un traslado cuenta como cambio de programa solo cuando el modelo de traslados lo marca como pérdida para el programa de origen.",
    "Las tasas usan una ventana de 10 periodos regulares cerrados (5 años); la separación entre eliminación y salida de la UCN usa una ventana que termina en 2024, porque el estado de eliminación de los últimos semestres está incompleto.",
    "Las tasas se contraen hacia las de su facultad con un peso previo de 30 personas; un semestre tiene tasas propias solo si hay al menos 30 personas en riesgo.",
    "La matrícula activa anual es el stock al primer semestre (AAAA10) después de que entra la nueva cohorte; los flujos del año suman ambos semestres.",
    "Las cohortes nuevas entran solo en AAAA10, en el primer semestre de la carrera.",
    "Los ingresos de un año x son las admisiones de x10 más las de (x−1)20; se excluyen los destinos de traslados contados como pérdida.",
    "Las interrupciones (episodios abiertos sin matrícula en el corte) forman parte del stock inicial y se informan aparte como proporción del stock.",
    "La matrícula activa de Neural no es la cifra oficial: la cifra oficial (SIES) se cuenta de otra forma y se muestra solo como referencia.",
]
SUPUESTOS = [
    "Se supone que las tasas de los últimos 5 años se mantienen en el horizonte proyectado.",
    "Las tasas de egreso dan más peso a los años recientes (vida media de 2 años) y dejan fuera el último periodo de la ventana, cuyo registro de egresos aún está incompleto.",
    "Se supone que los traslados se reparten entre programas de destino como en la ventana de tasas.",
    "Se supone que el rezago entre egreso y titulación es el observado entre los egresos ya enlazados a un título.",
    "En el backtest, cada origen usa solo los estados y títulos de periodos hasta su fecha: quien figuraba como salida cuenta como salida aunque después haya vuelto, una salida por ausencia se conoce solo tras un periodo regular sin matrícula, y un traslado solo si su primer periodo de destino no es posterior al origen.",
    "Los ingresos futuros no se proyectan: el simulador los recibe como supuesto o como palanca.",
]


# ------------------------------------------------------------------------------------------------------ helpers
def version_datos(ahora: Optional[datetime] = None) -> str:
    """``"q"`` + UTC timestamp ``YYYYMMDDHHMM``."""
    return "q" + (ahora or datetime.now(timezone.utc)).strftime("%Y%m%d%H%M")


def oficial_de(doc: Optional[Mapping[str, Any]], cod_programa: str, desde: int = ANIO_DESDE, hasta: int = ANIO_HASTA) -> List[Dict[str, Any]]:
    """Official enrollment ``[{"anio", "matricula_oficial"}]`` of a program with its own SIES figure (``[]`` otherwise)."""
    if not doc:
        return []
    anios = (doc.get("indicadores", {}).get("matricula_pregrado", {}) or {}).get(str(cod_programa)) or {}
    return [{"anio": int(a), "matricula_oficial": int(v["denominador"])} for a, v in sorted(anios.items(), key=lambda kv: int(kv[0]))
            if v.get("nivel") == "programa" and v.get("denominador") is not None and desde <= int(a) <= hasta]


def oficial_ucn(doc: Optional[Mapping[str, Any]]) -> Dict[int, int]:
    """Official UCN-wide enrollment by year (the SUM of every SIES group, mapped or not)."""
    anios = ((doc or {}).get("indicadores", {}).get("matricula_pregrado", {}) or {}).get(VH.UCN) or {}
    return {int(a): int(v["denominador"]) for a, v in anios.items() if v.get("denominador") is not None}


def oficial_ucn_anual(doc: Optional[Mapping[str, Any]], desde: int = ANIO_DESDE, hasta: int = ANIO_HASTA) -> List[Dict[str, Any]]:
    """``[{"anio", "matricula_oficial"}]`` of the official UCN total (``oficial_ucn``) between ``desde`` and ``hasta`` (``[]`` without the document)."""
    return [{"anio": a, "matricula_oficial": v} for a, v in sorted(oficial_ucn(doc).items()) if desde <= a <= hasta]


def acotar_cambio_programa(t3: pd.DataFrame, traslados: pd.DataFrame) -> pd.DataFrame:
    """``t3`` with ``cambio_programa`` checked against ``traslados`` bounded at ``CORTE`` (``primer_periodo_destino <= CORTE``, applied here as well
    as in the query): true only when the origin episode, or its specialty episode, has a ``cuenta_abandono`` transfer there (the flag of
    ``Q_T3`` also sees transfers after ``CORTE``)."""
    if len(traslados) and "primer_periodo_destino" in traslados:
        traslados = traslados[traslados["primer_periodo_destino"] <= QT.CORTE]
    origenes = set(traslados.loc[traslados["cuenta_abandono"].astype(bool), "origen_episodio_id"]) if len(traslados) else set()
    esp = t3["episodio_especialidad_id"] if "episodio_especialidad_id" in t3 else pd.Series(None, index=t3.index, dtype=object)
    return t3.assign(cambio_programa=t3["episodio_id"].isin(origenes) | esp.isin(origenes))


def _entero(v: Any) -> Optional[int]:
    return None if v is None or pd.isna(v) else int(v)


# ------------------------------------------------------------------------------------------------------ database
def cargar_entradas(conn) -> Dict[str, Any]:
    """The inputs of the document, every query bounded at ``CORTE``: ``t3`` (with ``facultad``), ``traslados``, ``titulos``, ``matricula``,
    ``programas`` (the program dictionary) and ``hechos`` (states and titles, only for what each backtest origin knew)."""
    programas = FA.cargar_programas(conn)
    t3 = poner_facultad(VH._leer(conn, Q_T3, (QT.CORTE, QT.CORTE, QT.CORTE)), programas)
    t3["cod_programa"] = t3["cod_programa"].astype(str)
    for col in ("cambio_programa", "reingreso", "matriculado_actual"):
        t3[col] = t3[col].astype(bool)
    traslados = VH._leer(conn, Q_TRASLADOS, (QT.CORTE,))
    return {"programas": programas, "t3": VH.con_eliminado_academico(acotar_cambio_programa(t3, traslados)),
            "traslados": traslados,
            "titulos": VH._leer(conn, Q_TITULOS, (FECHA_LIMITE,)),
            "matricula": VH._leer(conn, VH.Q_MATRICULA, (ANIO_DESDE, ANIO_HASTA, QT.CORTE)), **QM.cargar_enlaces(conn),
            "hechos": QO.cargar_hechos(conn, QT.CORTE, FECHA_LIMITE)}


# ------------------------------------------------------------------------------------------------------ yearly history (D139)
def historia_de(t3: pd.DataFrame) -> Dict[str, Any]:
    """The yearly history aggregate (``QT.historia``) of ``t3``: the same exposure rows and classes as the rates, from ``PRIMER_PERIODO`` to
    ``CORTE``, pooled over ``VENTANA`` for the comparison and without the incomplete last period in the egreso. Aggregates only."""
    expo = QT.exposicion(t3, QT.PRIMER_PERIODO, QT.CORTE)
    duracion = {str(c): _entero(v) for c, v in t3.groupby("cod_programa")["duracion_nominal_sem"].first().items()}
    return QT.historia(expo, duracion, ventana=QT.VENTANA, hasta=QT.CORTE, ultimo_periodo=QT.periodo_incompleto(QT.CORTE))


def reemplazar_historia(conn, version_datos: str, entradas: Mapping[str, Any]) -> Dict[str, int]:
    """Computes the history from ``entradas`` (``cargar_entradas``) and adds or replaces ONLY the ``historia`` row of the existing
    ``version_datos`` (``MQ.reemplazar_historia``); the rates of that version are not recomputed nor touched."""
    historia = historia_de(entradas["t3"])
    if MQ.claves_de_persona(historia):
        raise ValueError("the history holds person-level keys")
    return MQ.reemplazar_historia(conn, version_datos, historia)


def reemplazar_oficial(conn, version_datos: str, oficial: Optional[Mapping[str, Any]]) -> Dict[str, int]:
    """Adds or replaces ONLY ``oficial_ucn`` inside the ``meta`` row of the existing ``version_datos`` (``MQ.reemplazar_oficial_ucn``) from the
    official document; nothing else of the version is recomputed nor touched. ``ValueError`` without official UCN figures."""
    cifras = oficial_ucn_anual(oficial)
    if not cifras:
        raise ValueError("artefactos/oficial_sies.json is missing or has no UCN total (run python -m evaluation.vista_oficial first)")
    return MQ.reemplazar_oficial_ucn(conn, version_datos, cifras)


# ------------------------------------------------------------------------------------------------------ document
def _origen(e: Mapping[str, Any], conocido: bool = False) -> Dict[str, Any]:
    """One backtest origin in the shape of the document (``observado`` keeps the active enrollment, the egresses and the sum of the exits).
    ``conocido``: its inputs come from ``quantum_origen.conocido_en``, not from the final episodes."""
    cods = sorted(set(e["tasas"]) | set(e["stock"]))
    programas = {c: {"tasas": e["tasas"].get(c), "stock_inicial": e["stock"].get(c, []), "destinos": e["destinos"].get(c, {}),
                     "titulacion": e["titulacion"].get(c), "facultad": e["facultad"].get(c),
                     "duracion_nominal_sem": e.get("duracion_nominal_sem", {}).get(c)} for c in cods}
    observado = {c: [{"anio": r["anio"], "matricula_activa": r["matricula_activa"], "egresos": r["egresos"],
                      "salidas": r["cambio_programa"] + r["eliminacion"] + r["dejo_ucn"]} for r in filas]
                 for c, filas in e["observado"].items()}
    return {"origen": e["origen"], "ventana_corta": bool(e["ventana_corta"]), "conocido_en_origen": conocido, "programas": programas,
            "ingresos_reales": e["ingresos_reales"], "observado": observado}


def construir_con(entradas: Mapping[str, Any], oficial: Optional[Mapping[str, Any]], ahora: Optional[datetime] = None) -> Dict[str, Any]:
    """The document from the loaded inputs (no I/O)."""
    t3, traslados, titulos, matricula, dic = (entradas[k] for k in ("t3", "traslados", "titulos", "matricula", "programas"))
    expo, expo_causa = QT.exposicion(t3, *QT.VENTANA), QT.exposicion(t3, QT.VENTANA[0], QT.CAUSA_HASTA)
    tasas = QT.tasas(expo, expo_causa, ultimo_periodo=QT.periodo_incompleto(QT.VENTANA[1]))
    stock, interr = QT.stock_inicial(t3, QT.CORTE), QT.interrupcion(t3, QT.CORTE)
    entrantes = QT.ingresos(t3, traslados, ANIO_HASTA)
    dest = QT.destinos(traslados, *QT.VENTANA, t3["cod_programa"].astype(str).unique())
    tit = QT.titulacion(t3, titulos, hasta=QT.CORTE)
    serie = QT.serie(t3, matricula, traslados, ANIO_DESDE, ANIO_HASTA)
    fila = t3.groupby("cod_programa").first()
    programas: List[Dict[str, Any]] = []
    for cod in sorted(set(tasas) | set(stock)):
        t = fila.loc[cod]
        en_dic = cod in dic.index
        nombre = FA.nombre_con_sede(dic.loc[cod, "nombre_programa"], dic.loc[cod, "sede"]) if en_dic else str(t["programa"])
        programas.append({
            "cod_programa": cod, "nombre": nombre, "facultad": str(t["facultad"]),
            "sede": FA.SEDES.get(str(dic.loc[cod, "sede"]).strip()) if en_dic else None,
            "duracion_nominal_sem": _entero(t["duracion_nominal_sem"]), "tasas": tasas.get(cod), "stock_inicial": stock.get(cod, []),
            "interrupcion_pct": interr.get(cod), "ingresos_base": int(entrantes.get(cod, 0)), "destinos": dest.get(cod, {}),
            "titulacion": tit.get(cod), "serie": serie.get(cod, []), "oficial": oficial_de(oficial, cod)})
    conocidos = QO.conocidos(entradas, QT.ORIGENES)
    origenes = [_origen(QT.entradas_backtest(t3, traslados, titulos, matricula, o, conocido=conocidos.get(o)), o in conocidos) for o in QT.ORIGENES]
    meta = {"version_datos": version_datos(ahora), "corte": QT.CORTE, "ventana": list(QT.VENTANA), "causa_hasta": QT.CAUSA_HASTA,
            "m": QT.M_CONTRACCION, "min_riesgo": QT.MIN_RIESGO, "huella": MQ.huella(programas),
            "definiciones": DEFINICIONES, "supuestos": SUPUESTOS}
    if oficial_ucn_anual(oficial):  # D149: the institution total, which the sum of the programs with their own SIES figure does not give
        meta["oficial_ucn"] = oficial_ucn_anual(oficial)
    doc = {"meta": meta, "programas": programas, "backtest": {"origenes": origenes}, "historia": historia_de(t3)}
    if "especialidad" in entradas:  # D157: the enrollment on record instead of the stock of open episodes
        doc = QM.aplicar(doc, QM.conteos_de(entradas, conocidos))
    prohibidas = sorted(set(MQ.claves_de_persona(doc)))
    if prohibidas:
        raise ValueError(f"the document holds person-level keys: {', '.join(prohibidas)}")
    return doc


def construir(conn, artefactos: Path, entradas: Optional[Mapping[str, Any]] = None) -> Dict[str, Any]:
    """Document of the dev database; the official enrollment comes from ``artefactos/oficial_sies.json`` when present. ``entradas`` (the
    result of ``cargar_entradas``) can be passed when the caller needs the frames too."""
    from evaluation.vista_oficial import cargar_oficial

    return construir_con(entradas if entradas is not None else cargar_entradas(conn), cargar_oficial(artefactos))


# ------------------------------------------------------------------------------------------------------ report
def informe(doc: Mapping[str, Any], t3: pd.DataFrame, oficial: Optional[Mapping[str, Any]], n_bytes: int, segundos: float) -> str:
    """The sanity numbers of a run: UCN active enrollment next to the official figure, own-rate sources, UCN link share, size and time."""
    ucn = oficial_ucn(oficial)
    activa: Dict[int, int] = {}
    for p in doc["programas"]:
        for r in p["serie"]:
            activa[r["anio"]] = activa.get(r["anio"], 0) + r["matricula_activa"]
    lineas = ["anio  matricula_activa  oficial  brecha_%"]
    for a in sorted(activa):
        of = ucn.get(a)
        brecha = f"{(activa[a] - of) / of * 100:+.1f}" if of else "sin cifra oficial"
        lineas.append(f"{a}  {activa[a]:>15,}  {of if of is not None else '-':>7}  {brecha}")
    n_fac = sum(1 for p in doc["programas"] if (p["tasas"] or {}).get("fuente") == "facultad")
    eg = QT._perfil(t3).query("clase == 'egresado'").groupby("cod_programa").size()
    enlazados = sum(p["titulacion"]["proporcion_enlazada"] * eg.get(p["cod_programa"], 0) for p in doc["programas"] if p["titulacion"])
    lineas += [f"programas: {len(doc['programas'])}, con fuente = facultad: {n_fac}",
               f"proporcion_enlazada UCN: {enlazados / eg.sum():.4f} ({int(eg.sum())} egresos)" if eg.sum() else "proporcion_enlazada UCN: sin egresos",
               f"version_datos: {doc['meta']['version_datos']}  documento: {n_bytes:,} bytes  tiempo: {segundos:.1f} s"]
    return "\n".join(lineas)


def leer_argumentos(argv: Optional[List[str]] = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--artefactos", type=Path, default=RAIZ / "artefactos")
    parser.add_argument("--solo-historia", metavar="VERSION_DATOS", default=None,
                        help="adds or replaces only the yearly history row (D139) of an existing version of neural_mart.quantum_tasas "
                             "(reads the dev database, writes one row, does not recompute the rates nor write the JSON)")
    parser.add_argument("--solo-oficial", metavar="VERSION_DATOS", default=None,
                        help="adds or replaces only the official UCN total (oficial_ucn, D149) inside the meta row of an existing version of "
                             "neural_mart.quantum_tasas, from artefactos/oficial_sies.json (writes one row, recomputes nothing; restart the local "
                             "backend afterwards, it caches the version)")
    return parser.parse_args(argv)


def main(argv: Optional[List[str]] = None) -> int:
    args = leer_argumentos(argv)
    try:
        from evaluation.vista_oficial import cargar_oficial
        from pipelines.common.db import dev_connection

        if args.solo_historia:
            with dev_connection() as conn:
                cuentas = reemplazar_historia(conn, args.solo_historia, cargar_entradas(conn))
            print(f"historia de {args.solo_historia}: {cuentas['quantum_tasas_historia']} fila reemplazada")
            return 0
        if args.solo_oficial:
            with dev_connection() as conn:
                cuentas = reemplazar_oficial(conn, args.solo_oficial, cargar_oficial(args.artefactos))
            print(f"oficial_ucn de {args.solo_oficial}: {cuentas['quantum_tasas_oficial_ucn']} años en la fila meta")
            return 0
        t0 = time.perf_counter()
        oficial = cargar_oficial(args.artefactos)
        with dev_connection() as conn:
            entradas = cargar_entradas(conn)
            doc = construir(conn, args.artefactos, entradas)
        texto = MQ.a_json(doc)
        args.artefactos.mkdir(parents=True, exist_ok=True)
        (args.artefactos / "quantum_tasas.json").write_text(texto, encoding="utf-8")
        print(informe(doc, entradas["t3"], oficial, len(texto.encode("utf-8")), time.perf_counter() - t0))
    except Exception as exc:  # no secrets in these messages
        print(f"ERROR: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
