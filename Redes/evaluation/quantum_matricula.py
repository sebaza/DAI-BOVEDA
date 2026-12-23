"""Quantum Core: who of the modelled population is enrolled at each ``AAAA10`` cut, as aggregate counts.

The stock of ``quantum_tasas`` is not the enrollment: it holds open episodes that are not enrolled (interruptions) and leaves out people who
completed their curriculum (``egreso``) and stay enrolled until the degree exam, as in Derecho. A Plan Comun episode joined to its Ingenieria
Civil specialty (``episodio_especialidad_id``, D47) keeps the Plan Comun code in T3 while the person is enrolled under the specialty code.

``conteos`` assigns every enrollment (person, program) of a cut to at most one episode, in this order: open episode, egress, exit. What is left is
enrolled outside the T3 population. AGGREGATES ONLY: no person key nor episode id leaves this module.

``estimar`` turns the counts into the ``matriculados`` block the engine reads (D157, ``motor.Matriculados``) and ``aplicar`` puts it in a Quantum
document, where ``matricula_activa`` becomes the enrollment on record (the same count as the DAI Business Intelligence at 30 April).

``python -m evaluation.quantum_matricula`` reads the dev database (``DEV_*`` variables, no writes) and writes ``artefactos/quantum_matricula.json``.
``--cargar VERSION`` takes that file and an existing version of ``neural_mart.quantum_tasas`` and INSERTS the corrected document as a new version:
the rates, the history and the official figures are the ones of ``VERSION``, which is never touched.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np
import pandas as pd

from evaluation import quantum_origen as QO
from evaluation import quantum_tasas as QT
from pipelines.marts import quantum_tasas as MQ
from pipelines.marts.rules import base_ordinal

RAIZ = Path(__file__).resolve().parents[1]
CORTES = tuple(f"{a}10" for a in range(2018, int(QT.CORTE[:4]) + 1))
TOPE_AUSENCIA = 4                                  # semesters without enrollment are pooled from here on
NUNCA = -1                                         # no enrollment on record up to the cut
ABIERTO, EGRESADO, SALIDA = "abierto", "egresado", "salida"
_ORDEN = {ABIERTO: 0, EGRESADO: 1, SALIDA: 2}
CORTES_ESTIMACION = 3                              # the enrolled shares use the last cuts up to the one that is projected
GRUPOS_SLOT = (2, 4)                               # completed slots 1-2, 3-4 and 5 or more (``motor.GRUPOS_SLOT``; a test compares them)
REZAGO_MAX = 24                                    # semesters after the egress with a share of their own (none is enrolled later)
PERMANENCIA_FUERA = 0.6                            # yearly share still enrolled of those outside the population (0.45-0.82 in 2022-2026)
UNIDOS = frozenset({"8633", "8643"})               # Plan Comun: enrolled under the specialty from the second year (``rules_t3``)

Q_ESPECIALIDAD = """
SELECT s.episodio_id, e.cod_programa AS cod_especialidad FROM neural_mart.snapshot_t3 s
JOIN neural_core.episodio_programa e ON e.episodio_id = s.episodio_especialidad_id WHERE s.k = 0
"""
Q_ADMISION = """
SELECT ep.persona_key, ep.cod_programa, min(ep.periodo_admision) AS primera_admision FROM neural_core.episodio_programa ep
JOIN neural_core.programa p ON p.cod_programa = ep.cod_programa
WHERE p.id_nivel = 1 AND ep.cod_admision NOT IN ('IN', 'PE', 'IE') GROUP BY 1, 2
"""


def _estado(causa: pd.Series, fin: pd.Series, o: int) -> np.ndarray:
    ocurrido = fin <= o
    return np.select([ocurrido & (causa == 1), ocurrido & (causa == 2)], [EGRESADO, SALIDA], ABIERTO)


def _episodios(t3: pd.DataFrame, traslados: pd.DataFrame, especialidad: Mapping[Any, str], corte: str) -> pd.DataFrame:
    """One row per episode admitted by ``corte``: program, specialty program, slot, state as knowable at ``corte`` and state in hindsight."""
    o = base_ordinal(corte)
    d = QT.censurar_en(t3, traslados, corte)
    base = d["periodo_admision"].map(base_ordinal).astype(int)
    fin = base + d["tiempo"].astype(int) - 1
    final = t3.loc[d.index]
    fin_final = base + final["tiempo"].astype(int) - 1
    return pd.DataFrame({
        "persona": d["persona_key"], "cod": d["cod_programa"].astype(str), "esp": d["episodio_id"].map(especialidad),
        "base": base, "j": o - base + 1, "fin": fin, "estado": _estado(d["causa"], fin, o), "final": _estado(final["causa"], fin_final, o)})


def _buscar(ep: pd.DataFrame, pares: set) -> np.ndarray:
    """Program code under which each episode is enrolled (own code first, then the specialty), ``""`` when it is not."""
    return np.array([c if (q, c) in pares else (e if isinstance(e, str) and (q, e) in pares else "")
                     for q, c, e in zip(ep["persona"], ep["cod"], ep["esp"])], dtype=object)


def _filas(d: pd.DataFrame, claves: List[str]) -> List[Dict[str, Any]]:
    if d.empty:
        return []

    def valor(x: Any) -> Any:
        return None if x is None or x != x else (x.item() if hasattr(x, "item") else x)

    return [dict(zip(claves, map(valor, k)), n=int(n)) for k, n in d.groupby(claves, dropna=False).size().items()]


def conteos_corte(t3: pd.DataFrame, traslados: pd.DataFrame, matricula: pd.DataFrame, especialidad: Mapping[Any, str],
                  admision: Mapping[Tuple[Any, str], str], corte: str, ultimo: str = QT.CORTE) -> Dict[str, Any]:
    """The aggregate counts of one cut. ``matricula`` holds ``persona_key``, ``cod_programa``, ``anio`` and ``sem``; ``despues`` is the enrollment
    one year later (``None`` when that cut is after ``ultimo``)."""
    o = base_ordinal(corte)
    m = pd.DataFrame({"persona": matricula["persona_key"], "cod": matricula["cod_programa"].astype(str),
                      "ord": 2 * matricula["anio"].astype(int) + (matricula["sem"].astype(str) == "20").astype(int)})
    en = lambda x: set(zip(*m.loc[m["ord"] == x, ["persona", "cod"]].values.T)) if (m["ord"] == x).any() else set()
    ahora, luego = en(o), en(o + 2)
    ep = _episodios(t3, traslados, especialidad, corte)
    ep["cod_matricula"] = _buscar(ep, ahora)
    # one enrollment belongs to one episode: open first, then egress, then exit; among equals the latest admission
    ep = ep.assign(_r=ep["estado"].map(_ORDEN)).sort_values(["_r", "base"], ascending=[True, False], kind="stable")
    repetida = (ep["cod_matricula"] != "") & ep.duplicated(["persona", "cod_matricula"])
    ep.loc[repetida, "cod_matricula"] = ""
    ep["despues"] = (_buscar(ep, luego) != "") if o + 2 <= base_ordinal(ultimo) else None
    previa = m[m["ord"] <= o].groupby(["persona", "cod"])["ord"].max()
    u = pd.concat([pd.Series(previa.reindex(pd.MultiIndex.from_arrays([ep["persona"], ep[c].astype(object)])).to_numpy(), index=ep.index)
                   for c in ("cod", "esp")], axis=1).max(axis=1)
    ep["ausencia"] = (o - u).clip(upper=TOPE_AUSENCIA).where(u.notna(), NUNCA).astype(int)
    ep["rezago"] = o - ep["fin"]
    ep["cohorte"] = ep["base"] // 2 + ep["base"] % 2
    tomadas = set(zip(ep.loc[ep["cod_matricula"] != "", "persona"], ep.loc[ep["cod_matricula"] != "", "cod_matricula"]))
    fuera = [(c, str(admision.get((q, c), ""))[:4]) for q, c in ahora - tomadas]
    return {
        "corte": corte, "matricula": len(ahora),
        "stock": _filas(ep[ep["estado"] == ABIERTO], ["cod", "j", "final", "cod_matricula", "ausencia", "despues"]),
        "egresados": _filas(ep[ep["estado"] == EGRESADO], ["cod", "cohorte", "rezago", "cod_matricula", "despues"]),
        "salidas": _filas(ep[(ep["estado"] == SALIDA) & (ep["cod_matricula"] != "")], ["cod", "rezago", "cod_matricula", "despues"]),
        "fuera": _filas(pd.DataFrame(fuera, columns=["cod", "admision"]), ["cod", "admision"])}


def conteos(t3: pd.DataFrame, traslados: pd.DataFrame, matricula: pd.DataFrame, especialidad: Mapping[Any, str],
            admision: Mapping[Tuple[Any, str], str], cortes: Sequence[str] = CORTES) -> Dict[str, Any]:
    return {"cortes": [conteos_corte(t3, traslados, matricula, especialidad, admision, c) for c in cortes]}


def cargar_enlaces(conn) -> Dict[str, Any]:
    """The two lookups of ``conteos``: specialty program of each Plan Comun episode and first admission of each (person, program)."""
    from evaluation.vista_historica import _leer

    esp, adm = _leer(conn, Q_ESPECIALIDAD), _leer(conn, Q_ADMISION)
    return {"especialidad": dict(zip(esp["episodio_id"], esp["cod_especialidad"].astype(str))),
            "admision": {(q, str(c)): a for q, c, a in zip(adm["persona_key"], adm["cod_programa"], adm["primera_admision"])}}


def conteos_de(entradas: Mapping[str, Any], conocidos: Optional[Mapping[str, pd.DataFrame]] = None) -> Dict[str, Any]:
    """``conteos`` of the inputs of ``quantum_documento.cargar_entradas``. ``origenes`` holds, per backtest origin, the last cuts up to it counted
    on the episodes as known at that origin (``conocidos``, computed here when missing): the production counts know who came back later."""
    traslados, matricula, especialidad, admision = (entradas[k] for k in ("traslados", "matricula", "especialidad", "admision"))
    conocidos = QO.conocidos(entradas, QT.ORIGENES) if conocidos is None else conocidos
    doc = conteos(entradas["t3"], traslados, matricula, especialidad, admision)
    return {**doc, "origenes": {o: {"cortes": [conteos_corte(d, traslados, matricula, especialidad, admision, c, ultimo=o)
                                               for c in [c for c in CORTES if c <= o][-CORTES_ESTIMACION:]]} for o, d in conocidos.items()}}


def leer_version(conn, version: str, mart_schema: str = "neural_mart") -> Dict[str, Any]:
    """The document of a stored version (the inverse of ``MQ.filas``); ``ValueError`` when it does not exist."""
    with conn.cursor() as cur:
        cur.execute(f"SELECT cod_programa, contenido FROM {mart_schema}.quantum_tasas WHERE version_datos = %s", (version,))
        filas = {str(c): (json.loads(d) if isinstance(d, str) else d) for c, d in cur.fetchall()}
    if MQ.CLAVE_META not in filas:
        raise ValueError(f"version_datos {version!r} does not exist in {mart_schema}.quantum_tasas")
    doc = {"meta": filas.pop(MQ.CLAVE_META), "backtest": filas.pop(MQ.CLAVE_BACKTEST)}
    historia = filas.pop(MQ.CLAVE_HISTORIA, None)
    return {**doc, **({} if historia is None else {"historia": historia}), "programas": [filas[c] for c in sorted(filas)]}


def _grupo(j: int) -> int:
    return sum(j > g for g in GRUPOS_SLOT)


def estimar(doc: Mapping[str, Any], corte: str, facultad: Mapping[str, str]) -> Dict[str, Dict[str, Any]]:
    """The ``matriculados`` block of every program of ``facultad`` at ``corte``, only with cuts up to it. The shares are pooled over the last
    ``CORTES_ESTIMACION`` cuts and shrunk with ``QT.M_CONTRACCION`` pseudo-people: the share enrolled toward the UCN, the permanence after the
    egress toward the faculty (Derecho is alone in its own). Plan Comun keeps its own shares, split by program of enrollment."""
    por_corte = {c["corte"]: c for c in doc["cortes"]}
    if corte not in por_corte:
        raise ValueError(f"no enrollment counts for {corte}")
    cods = sorted(facultad)
    i_de, p, g, m = {c: i for i, c in enumerate(cods)}, len(cods), len(GRUPOS_SLOT) + 1, QT.M_CONTRACCION
    stock, propia, salidas = np.zeros((p, g)), np.zeros((p, g)), np.zeros(p)
    otra: Dict[Tuple[int, str], np.ndarray] = {}
    egresos, quedan = np.zeros((p, REZAGO_MAX)), np.zeros((p, REZAGO_MAX))
    for c in sorted(k for k in por_corte if k <= corte)[-CORTES_ESTIMACION:]:
        for r in por_corte[c]["stock"]:
            i = i_de.get(r["cod"])
            if i is None:
                continue
            stock[i, _grupo(r["j"])] += r["n"]
            if r["cod_matricula"] == r["cod"]:
                propia[i, _grupo(r["j"])] += r["n"]
            elif r["cod_matricula"]:
                otra.setdefault((i, r["cod_matricula"]), np.zeros(g))[_grupo(r["j"])] += r["n"]
        for r in por_corte[c]["salidas"]:
            if r["cod_matricula"] in i_de:
                salidas[i_de[r["cod_matricula"]]] += r["n"]
        for r in por_corte[c]["egresados"]:
            if r["cod"] in i_de and r["rezago"] < REZAGO_MAX:
                egresos[i_de[r["cod"]], r["rezago"]] += r["n"]
                quedan[i_de[r["cod"]], r["rezago"]] += r["n"] if r["cod_matricula"] else 0
    div = lambda a, b: np.divide(a, b, out=np.zeros(np.broadcast_shapes(np.shape(a), np.shape(b))), where=np.asarray(b) > 0)
    unido = np.array([c in UNIDOS for c in cods])
    ucn = div(propia[~unido].sum(0), stock[~unido].sum(0))
    # whoever leaves during the semester was enrolled at 30 April: a share of the stock, as the engine measures it after the exits
    parte_salida = (salidas + m * div(salidas.sum(), stock.sum())) / (stock.sum(1) + m)
    en_carrera = np.where(unido[:, None], div(propia, stock), (propia + m * ucn) / (stock + m) + parte_salida[:, None])
    permanencia = np.zeros((p, REZAGO_MAX))
    facultades = np.array([facultad[c] for c in cods], dtype=object)
    for f in set(facultades):
        s = facultades == f
        permanencia[s] = (quedan[s] + m * div(quedan[s].sum(0), egresos[s].sum(0))) / (egresos[s] + m)
    hoy = por_corte[corte]
    n_hoy = {c: 0 for c in cods}
    for filas in (hoy["stock"], hoy["egresados"], hoy["salidas"]):
        for r in filas:
            if r["cod_matricula"] in n_hoy:
                n_hoy[r["cod_matricula"]] += r["n"]
    fuera = {c: sum(r["n"] for r in hoy["fuera"] if r["cod"] == c) for c in cods}
    previos: Dict[str, Dict[Tuple[int, int], int]] = {c: {} for c in cods}
    for r in hoy["egresados"]:
        if r["cod"] in previos and r["rezago"] < REZAGO_MAX:
            clave = (r["cohorte"], r["rezago"])
            previos[r["cod"]][clave] = previos[r["cod"]].get(clave, 0) + r["n"]
    redondo = lambda x: [round(float(v), 6) for v in x]
    return {c: {"corte": n_hoy[c] + fuera[c], "en_carrera": redondo(en_carrera[i]),
                "en_otra": {d: redondo(div(n, stock[i])) for (k, d), n in sorted(otra.items()) if k == i},
                "permanencia_egreso": redondo(permanencia[i]),
                "egresados": [{"cohorte": a, "rezago": b, "n": n} for (a, b), n in sorted(previos[c].items())],
                "fuera": fuera[c], "permanencia_fuera": PERMANENCIA_FUERA} for c, i in i_de.items()}


def _interrupcion(doc: Mapping[str, Any], corte: str) -> Dict[str, float]:
    """Per program, the share of the stock at ``corte`` that is not enrolled under any code."""
    total: Dict[str, int] = {}
    sin: Dict[str, int] = {}
    for r in next(c for c in doc["cortes"] if c["corte"] == corte)["stock"]:
        total[r["cod"]] = total.get(r["cod"], 0) + r["n"]
        sin[r["cod"]] = sin.get(r["cod"], 0) + (0 if r["cod_matricula"] else r["n"])
    return {c: sin[c] / n for c, n in total.items()}


def _a_matricula(filas: List[Dict[str, Any]], matricula: Mapping[int, int]) -> List[Dict[str, Any]]:
    """The yearly rows with ``matricula_activa`` = enrollment on record; the stock stays in ``en_curso``."""
    return [{**r, "en_curso": r.get("en_curso", r["matricula_activa"]), "matricula_activa": int(matricula.get(int(r["anio"]), 0))} for r in filas]


def aplicar(doc: Mapping[str, Any], conteo: Mapping[str, Any]) -> Dict[str, Any]:
    """``doc`` (a Quantum document) with the ``matriculados`` block in every program and backtest origin, and the enrollment on record as
    ``matricula_activa`` of the history and of what the backtest compares. Nothing else changes; the fingerprint is recomputed. An origin built
    with what was known at its date (``conocido_en_origen``) takes the counts of that same date; an older one keeps the counts it was built with."""
    corte = doc["meta"]["corte"]
    bloques = estimar(conteo, corte, {p["cod_programa"]: str(p["facultad"]) for p in doc["programas"]})
    interrupcion = _interrupcion(conteo, corte)
    registro = {p["cod_programa"]: {int(r["anio"]): int(r["matricula_banner"]) for r in p["serie"]} for p in doc["programas"]}
    programas = []
    for p in doc["programas"]:
        cod = p["cod_programa"]
        if p["serie"] and registro[cod].get(int(corte[:4]), 0) != bloques[cod]["corte"]:
            raise ValueError(f"{cod}: the counts ({bloques[cod]['corte']}) are not the enrollment of the document; run both on the same data")
        programas.append({**p, "matriculados": bloques[cod], "interrupcion_pct": interrupcion.get(cod), "serie": _a_matricula(p["serie"], registro[cod])})
    origenes = []
    for o in doc["backtest"]["origenes"]:
        if o.get("conocido_en_origen") and o["origen"] not in conteo.get("origenes", {}):
            raise ValueError(f"no enrollment counts as known at {o['origen']}: run python -m evaluation.quantum_matricula again")
        propio = conteo["origenes"][o["origen"]] if o.get("conocido_en_origen") else conteo
        de = estimar(propio, o["origen"], {c: str(e.get("facultad")) for c, e in o["programas"].items()})
        origenes.append({**o, "programas": {c: {**e, "matriculados": de[c]} for c, e in o["programas"].items()},
                         "observado": {c: _a_matricula(f, registro.get(c, {})) for c, f in o["observado"].items()}})
    meta = {**doc["meta"], "huella": MQ.huella(programas), "definiciones": _definiciones(doc["meta"]["definiciones"])}
    return {**doc, "meta": meta, "programas": programas, "backtest": {**doc["backtest"], "origenes": origenes}}


def _definiciones(definiciones: Sequence[str]) -> List[str]:
    """The definitions with the three that D157 replaces (matched by how they start), in the same order."""
    nuevas = {
        "La matrícula activa anual": "La matrícula activa anual son las personas con matrícula vigente en el primer semestre (AAAA10), la misma cuenta que el Business Intelligence de la DAI al 30 de abril; los flujos del año suman ambos semestres.",
        "Las interrupciones": "Las interrupciones (estudios abiertos sin matrícula en el corte) no cuentan como matrícula; quien ya egresó y sigue matriculado, como en Derecho antes del examen de grado, sí cuenta. Una persona de Plan Común cuenta en la carrera donde está matriculada.",
        "La matrícula activa de Neural no": "La matrícula activa no es la cifra oficial: la cifra oficial (SIES) pasa por la revisión del Ministerio y difiere en unas pocas personas; se muestra como referencia.",
    }
    return [next((n for k, n in nuevas.items() if d.startswith(k)), d) for d in definiciones]


def informe(doc: Mapping[str, Any]) -> str:
    lineas = ["corte   matricula  stock  matriculado(otro cod)  sin matricula  vuelve_un_anio  egresados  salidas  fuera  suma_ok"]
    for c in doc["cortes"]:
        s = c["stock"]
        n = lambda filas, f=lambda r: True: sum(r["n"] for r in filas if f(r))
        sin = n(s, lambda r: not r["cod_matricula"])
        eg = n(c["egresados"], lambda r: r["cod_matricula"])
        mat, otro = n(s) - sin, n(s, lambda r: r["cod_matricula"] and r["cod_matricula"] != r["cod"])
        suma = mat + eg + n(c["salidas"]) + n(c["fuera"])
        lineas.append(f"{c['corte']} {c['matricula']:>9,} {n(s):>7,} {mat:>9,} ({otro}) {sin:>12,} "
                      f"{n(s, lambda r: not r['cod_matricula'] and r['despues'] is True):>12,} {eg:>13,} {n(c['salidas']):>8,} {n(c['fuera']):>6,}  {suma == c['matricula']}")
    return "\n".join(lineas)


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--artefactos", type=Path, default=RAIZ / "artefactos")
    parser.add_argument("--cargar", metavar="VERSION_DATOS", default=None,
                        help="applies artefactos/quantum_matricula.json to this version of neural_mart.quantum_tasas and inserts the result as a new version")
    args = parser.parse_args(argv)
    try:
        from evaluation import quantum_documento as QD
        from pipelines.common.db import dev_connection

        if args.cargar:
            conteo = json.loads((args.artefactos / "quantum_matricula.json").read_text(encoding="utf-8"))
            with dev_connection() as conn:
                doc = aplicar(leer_version(conn, args.cargar), conteo)
                doc["meta"]["version_datos"] = QD.version_datos()
                filas = MQ.escribir(conn, doc)["quantum_tasas"]
            print(f"version {doc['meta']['version_datos']} cargada desde {args.cargar}: {filas} filas, matricula "
                  f"{sum(p['matriculados']['corte'] for p in doc['programas']):,}. Reinicie el backend local.")
            return 0
        with dev_connection() as conn:
            conn.read_only = True
            doc = conteos_de(QD.cargar_entradas(conn))
        args.artefactos.mkdir(parents=True, exist_ok=True)
        (args.artefactos / "quantum_matricula.json").write_text(json.dumps(doc, ensure_ascii=False), encoding="utf-8")
        print(informe(doc))
    except Exception as exc:  # no secrets in these messages
        print(f"ERROR: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
