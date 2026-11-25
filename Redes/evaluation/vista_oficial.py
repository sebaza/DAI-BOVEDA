"""Official SIES figures (``dai_indicadores``, read-only) to reconcile the view "Lo que pasó" with what the DAI publishes.

``python -m evaluation.vista_oficial`` writes ``artefactos/oficial_sies.json`` (gitignored, AGGREGATES ONLY). It needs the read-only
warehouse connection (``WH_*``) and the dev database (``DEV_*``, program dictionary) and prints counts only.

The findings behind every constant below are in ``docs/superpowers/specs/2026-11-23-dai-indicadores-hallazgos.md``:

* "Toda la UCN" is the SUM of every undergraduate UCN row (``cod_inst = '91'``, ``nivel_global = 'Pregrado'``) of the ``*_carrera``
  views, programs without a Banner mapping included. ``mv_retencion_inst`` is NOT used (it mixes levels).
* Program mapping: ``common.programa_catalogos_d`` (``cod_banner``, ``codigo_sies`` = ``I91S{sede}C{carrera}J..V..``). The key against
  the SIES views is ``(carrera, region)`` with sede S1 and S3 = Antofagasta and S2 = Coquimbo. A SIES group may serve several Neural
  programs (jornada and version are fused in SIES): a Neural program has its own official figure only when its group is not shared;
  a group shared inside one faculty counts for that faculty; a group shared across faculties counts only for "Toda la UCN".
* Matrícula indicators carry the count in ``denominador`` and ``numerador`` is ``None`` (there is no rate).
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import date
from pathlib import Path
from typing import Any, Dict, Iterable, List, Mapping, Optional, Sequence, Tuple

import pandas as pd

RAIZ = Path(__file__).resolve().parents[1]
UCN = "Toda la UCN"
HALLAZGOS = "docs/superpowers/specs/2026-11-23-dai-indicadores-hallazgos.md"

INDICADORES = ("matricula_1er_anio", "matricula_pregrado", "retencion_1er_anio", "titulacion_oportuna")
# Decisions of the findings file (section "Decisiones para las tareas 2-5"; matricula_1er_anio shares the granularity of matricula_pregrado).
NIVEL = {"retencion_1er_anio": "programa", "matricula_pregrado": "programa", "titulacion_oportuna": "programa",
         "matricula_1er_anio": "programa"}
PLAZO_TITULACION_SEM = 2          # findings: SIES counts anio_tit <= cohorte + dur_anios, i.e. the formal duration plus 2 semesters
DENOMINADOR_ELIMINADOS = "banner"  # findings: 20 of 98 programs unmapped and SIES counts person-program; Banner (persons) at every level

VISTA = {"retencion_1er_anio": "mv_retencion_carrera", "matricula_1er_anio": "mv_matricula_carrera",
         "matricula_pregrado": "mv_matricula_carrera", "titulacion_oportuna": "mv_titulacion_oportuna_carrera"}
ETIQUETAS = {"salieron_primer_semestre": "Estudiantes que salieron en el 1.er semestre",
             "doble_programa": "Personas matriculadas en dos programas",
             "solo_segundo_semestre": "Personas que se matricularon solo en el 2.º semestre (SIES mide el 1.º)",
             "eliminados_sin_matricula": "Personas eliminadas en el año sin matrícula registrada en él",
             "definicion_distinta": "SIES cuenta titulación; Neural mide egreso",
             "programa_fuera_del_indicador": "Ingresos en carreras que SIES no incluye en este indicador",
             "programas_sin_cifra_oficial": "Ingresos en carreras sin cifra SIES propia (sin código o compartidas)",
             "reingreso_otra_carrera": "Ingresos de personas que ya habían ingresado a otra carrera de la UCN",
             "otra_diferencia": "Otras diferencias de registro"}

# One row per (period, SIES group): sums every row of the group (jornada / version / sede variants fused). Aggregates only.
_FILTRO = "cod_inst = '91' AND nivel_global = 'Pregrado'"
Q_RETENCION = f"""
SELECT cohorte AS periodo, cod_carrera::text AS cod_carrera, region_sede, sum(retenidos_1) AS numerador, sum(cohorte_n) AS denominador
FROM dai_indicadores.mv_retencion_carrera WHERE {_FILTRO} GROUP BY 1, 2, 3
"""
Q_MATRICULA = f"""
SELECT cat_periodo AS periodo, cod_carrera::text AS cod_carrera, region_sede, sum(matriculados) AS matriculados,
       sum(matricula_primer_anio) AS primer_anio
FROM dai_indicadores.mv_matricula_carrera WHERE {_FILTRO} GROUP BY 1, 2, 3
"""
Q_TITULACION = f"""
SELECT cohorte AS periodo, cod_carrera::text AS cod_carrera, region_sede, sum(titulados_oportunos) AS numerador, sum(cohorte_n) AS denominador
FROM dai_indicadores.mv_titulacion_oportuna_carrera WHERE {_FILTRO} GROUP BY 1, 2, 3
"""
Q_MAPEO = "SELECT cod_banner::text, codigo_sies FROM common.programa_catalogos_d WHERE codigo_sies IS NOT NULL"
Q_PREGRADO = "SELECT cod_programa FROM neural_core.programa WHERE id_nivel = 1"

_CODIGO_SIES = re.compile(r"^I91S(\d+)C(\d+)J\w*V\w*$")
_REGION_POR_SEDE = {"1": "Antofagasta", "3": "Antofagasta", "2": "Coquimbo"}


def _entero(v: Any) -> Optional[int]:
    return None if v is None or (isinstance(v, float) and v != v) else int(v)


def clave_grupo(cod_carrera: Any, region: Any) -> str:
    """Key of a SIES group: the program code without leading zeros, then the region."""
    return f"{str(cod_carrera).strip().lstrip('0') or '0'}|{str(region).strip()}"


def mapeo_grupos(pares: Iterable[Tuple[Any, Any]]) -> Dict[str, str]:
    """``{cod_banner: grupo SIES}`` from ``(cod_banner, codigo_sies)`` pairs. A malformed code or an unknown sede is skipped, and a
    program that points to two different groups is left unmapped (it cannot be assigned without guessing)."""
    por_banner: Dict[str, set] = {}
    for banner, codigo in pares:
        m = _CODIGO_SIES.match(str(codigo).strip()) if codigo is not None else None
        if banner is None or m is None or m.group(1) not in _REGION_POR_SEDE:
            continue
        por_banner.setdefault(str(banner).strip(), set()).add(clave_grupo(m.group(2), _REGION_POR_SEDE[m.group(1)]))
    return {b: next(iter(g)) for b, g in por_banner.items() if len(g) == 1}


# --------------------------------------------------------------------------------------------------- warehouse
def _leer(wh, sql: str) -> List[Tuple]:
    with wh.cursor() as cur:
        cur.execute(sql)
        return cur.fetchall()


def leer_mapeo(wh) -> Dict[str, str]:
    return mapeo_grupos(_leer(wh, Q_MAPEO))


def _con_ucn(filas: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Adds the UCN row of every (indicator, period): the sum of ALL the SIES groups, mapped or not."""
    suma: Dict[Tuple[str, int], List[Optional[int]]] = {}
    for f in filas:
        s = suma.setdefault((f["indicador"], f["periodo"]), [None, None])
        for i, campo in enumerate(("numerador", "denominador")):
            if f[campo] is not None:
                s[i] = (s[i] or 0) + f[campo]
    return filas + [{"indicador": ind, "periodo": per, "nivel": "ucn", "clave": UCN, "numerador": a, "denominador": b}
                    for (ind, per), (a, b) in sorted(suma.items())]


def leer_oficial(wh) -> List[Dict[str, Any]]:
    """Rows ``{indicador, periodo, nivel, clave, numerador, denominador}``: one per indicator, period and SIES group (``nivel`` =
    "programa", ``clave`` = ``"<carrera>|<region>"``) plus the UCN sum of every group (``nivel`` = "ucn")."""
    filas: List[Dict[str, Any]] = []
    for ind, sql in (("retencion_1er_anio", Q_RETENCION), ("titulacion_oportuna", Q_TITULACION)):
        for periodo, carrera, region, num, den in _leer(wh, sql):
            filas.append({"indicador": ind, "periodo": int(periodo), "nivel": "programa", "clave": clave_grupo(carrera, region),
                          "numerador": _entero(num), "denominador": _entero(den)})
    for periodo, carrera, region, matriculados, primer in _leer(wh, Q_MATRICULA):
        for ind, valor in (("matricula_pregrado", matriculados), ("matricula_1er_anio", primer)):
            filas.append({"indicador": ind, "periodo": int(periodo), "nivel": "programa", "clave": clave_grupo(carrera, region),
                          "numerador": None, "denominador": _entero(valor)})
    return _con_ucn(filas)


# ------------------------------------------------------------------------------------------------ aggregation
def _entrada(num: Optional[int], den: Optional[int], nivel: str) -> Dict[str, Any]:
    pct = None if num is None or not den else num / den
    return {"numerador": num, "denominador": den, "pct": pct, "nivel": nivel}


def _suma(filas: Iterable[Mapping[str, Any]]) -> Tuple[Optional[int], Optional[int]]:
    num = den = None
    for f in filas:
        if f["numerador"] is not None:
            num = (num or 0) + f["numerador"]
        if f["denominador"] is not None:
            den = (den or 0) + f["denominador"]
    return num, den


def _clasificar_grupos(programas: pd.DataFrame) -> Tuple[Dict[str, str], Dict[str, str], set, Dict[str, int]]:
    """``(propios, de_facultad, con_programa, conteos)``: ``propios`` is ``{grupo: cod_programa}`` for the groups that serve ONE Neural
    program; ``de_facultad`` is ``{grupo: facultad}`` for every group whose programs are all in one faculty (shared inside it or not);
    ``con_programa`` holds every group some Neural program points to; ``conteos`` are the program and group counts of ``sin_mapeo``."""
    grupos: Dict[str, List[str]] = {}
    sin_grupo = 0
    col = programas["grupo_sies"] if "grupo_sies" in programas else pd.Series(index=programas.index, dtype=object)
    for cod, g in col.items():
        if isinstance(g, str) and g:
            grupos.setdefault(g, []).append(str(cod))
        else:
            sin_grupo += 1
    fac = {str(c): v for c, v in programas["facultad_nombre"].items()}
    propios: Dict[str, str] = {}
    de_facultad: Dict[str, str] = {}
    compartidos = entre_facultades = 0
    for g, cods in grupos.items():
        facs = {fac[c] for c in cods}
        if len(cods) == 1:
            propios[g] = cods[0]
        else:
            compartidos += 1
            entre_facultades += len(facs) > 1
        if len(facs) == 1:
            de_facultad[g] = next(iter(facs))
    conteos = {"programas_sin_mapeo": sin_grupo, "grupos_compartidos": compartidos, "grupos_entre_facultades": entre_facultades}
    return propios, de_facultad, set(grupos), conteos


def programas_atribuidos(programas: pd.DataFrame) -> Dict[str, List[str]]:
    """``{facultad: [cod_programa]}``: the programs whose SIES group is summed in the figure of their faculty (own group, or a group
    shared only inside the faculty). The other programs of the faculty (no SIES code, or a group shared across faculties) are not in
    its official figure, so the reconciliation line names their entries."""
    _, de_facultad, _, _ = _clasificar_grupos(programas)
    out: Dict[str, List[str]] = {}
    col = programas["grupo_sies"] if "grupo_sies" in programas else pd.Series(dtype=object)
    for cod, g in col.items():
        if isinstance(g, str) and g in de_facultad:
            out.setdefault(de_facultad[g], []).append(str(cod))
    return {f: sorted(v) for f, v in sorted(out.items())}


def programas_excluidos(filas: Sequence[Mapping[str, Any]], programas: pd.DataFrame) -> Dict[str, List[str]]:
    """``{indicador: [cod_programa]}``: Neural programs with a SIES group that has NO row at all in that indicator (SIES leaves the
    program out of it: e.g. the "Plan Común" and the Civil Engineering cycle are in the enrollment view but never in retention or
    graduation). Their entries are a named part of the gap, for the UCN and for any filter. A program without a SIES code is not here
    (that is ``sin_mapeo``)."""
    claves: Dict[str, set] = {}
    for f in filas:
        if f["nivel"] != "ucn":
            claves.setdefault(f["indicador"], set()).add(f["clave"])
    col = programas["grupo_sies"] if "grupo_sies" in programas else pd.Series(dtype=object)
    return {ind: sorted(str(c) for c, g in col.items() if isinstance(g, str) and g and g not in ks) for ind, ks in sorted(claves.items())}


def agregar_por_filtro(filas: Sequence[Mapping[str, Any]], programas: pd.DataFrame,
                       sin_mapeo: Optional[Dict[str, Dict[str, int]]] = None) -> Dict[str, Dict[str, Dict[str, Dict[str, Any]]]]:
    """``{indicador: {filtro: {periodo(str): {numerador, denominador, pct, nivel}}}}``.

    ``programas``: index ``cod_programa`` with ``facultad_nombre`` and ``grupo_sies`` (``"<carrera>|<region>"`` or empty). "Toda la UCN"
    is the UCN row of SIES, never a sum of the groups. A faculty is the sum of the SIES groups attributed to it. A program has its
    figure only when its group serves no other program. A group without a Neural program is in no filter. When ``sin_mapeo`` is given
    it receives, per indicator: ``grupos_sies_sin_programa``, ``programas_sin_mapeo``, ``grupos_compartidos``,
    ``grupos_entre_facultades``."""
    propios, de_facultad, con_programa, conteos = _clasificar_grupos(programas)
    por_ind: Dict[str, List[Mapping[str, Any]]] = {}
    for f in filas:
        por_ind.setdefault(f["indicador"], []).append(f)
    salida: Dict[str, Dict[str, Dict[str, Dict[str, Any]]]] = {}
    for ind, rows in por_ind.items():
        nivel = NIVEL.get(ind, "ucn")
        filtros: Dict[str, Dict[str, Dict[str, Any]]] = {}
        sin_programa = set()
        de_cada_facultad: Dict[Tuple[str, int], List[Mapping[str, Any]]] = {}
        for f in rows:
            periodo = str(f["periodo"])
            if f["nivel"] == "ucn":
                filtros.setdefault(UCN, {})[periodo] = _entrada(f["numerador"], f["denominador"], "ucn")
                continue
            g = f["clave"]
            if g not in con_programa:
                sin_programa.add(g)
                continue
            if nivel == "ucn":
                continue
            if g in de_facultad:
                de_cada_facultad.setdefault((de_facultad[g], f["periodo"]), []).append(f)
            if nivel == "programa" and g in propios:
                filtros.setdefault(propios[g], {})[periodo] = _entrada(f["numerador"], f["denominador"], "programa")
        for (fac, periodo), grupo in sorted(de_cada_facultad.items()):
            filtros.setdefault(fac, {})[str(periodo)] = _entrada(*_suma(grupo), "facultad")
        salida[ind] = filtros
        if sin_mapeo is not None:
            sin_mapeo[ind] = {"grupos_sies_sin_programa": len(sin_programa), **conteos}
    return salida


# ---------------------------------------------------------------------------------------------------- reconciliation
def _cifra(c: Optional[Mapping[str, Any]]) -> Optional[Dict[str, Any]]:
    if c is None:
        return None
    num, den = c.get("numerador"), c.get("denominador")
    pct = c.get("pct")
    if pct is None and num is not None and den:
        pct = num / den
    return {"numerador": num, "denominador": den, "pct": pct}


def cuadre(indicador: str, periodo: str, oficial: Optional[Mapping[str, Any]], neural: Mapping[str, Any],
           diferencia: Sequence[Mapping[str, Any]], nivel_oficial: Optional[str]) -> Dict[str, Any]:
    """The reconciliation line of one figure. With an official figure ``diferencia`` ends with ``otra_diferencia`` so that
    ``sum(n) == oficial.denominador - neural.denominador`` exactly (unless the definitions differ: ``definicion_distinta``).
    ``nivel_oficial`` is the level at which SIES has the figure ("ucn" also when the filter has none because the indicator only exists
    for the whole UCN), so the page can say "la cifra oficial existe solo para toda la UCN"; ``None`` when SIES has nothing."""
    of, ne = _cifra(oficial), _cifra(neural)
    filas = [{"concepto": d["concepto"], "etiqueta": d.get("etiqueta") or ETIQUETAS.get(d["concepto"], d["concepto"]), "n": int(d["n"])}
             for d in diferencia]
    if of is not None and of["denominador"] is not None and ne["denominador"] is not None \
            and not any(f["concepto"] == "definicion_distinta" for f in filas):
        resto = of["denominador"] - ne["denominador"] - sum(f["n"] for f in filas)
        filas.append({"concepto": "otra_diferencia", "etiqueta": ETIQUETAS["otra_diferencia"], "n": int(resto)})
    return {"indicador": indicador, "fuente": f"SIES (dai_indicadores.{VISTA[indicador]})", "periodo": periodo,
            "nivel_oficial": nivel_oficial, "oficial": of, "neural": ne, "diferencia": filas}


def cargar_oficial(artefactos: Path) -> Optional[Dict[str, Any]]:
    """The saved document, or ``None`` when ``oficial_sies.json`` does not exist."""
    ruta = Path(artefactos) / "oficial_sies.json"
    return json.loads(ruta.read_text(encoding="utf-8")) if ruta.exists() else None


# ------------------------------------------------------------------------------------------------------ document
def construir_documento(filas: Sequence[Mapping[str, Any]], programas: pd.DataFrame) -> Dict[str, Any]:
    sin: Dict[str, Dict[str, int]] = {}
    indicadores = agregar_por_filtro(filas, programas, sin)
    return {"generado": date.today().isoformat(), "fuente": HALLAZGOS, "niveles": dict(NIVEL),
            "plazo_titulacion_sem": PLAZO_TITULACION_SEM, "sin_mapeo": sin, "atribucion": programas_atribuidos(programas),
            "excluidos": programas_excluidos(filas, programas),
            "indicadores": indicadores}


def resumen(doc: Mapping[str, Any]) -> str:
    out = []
    for ind, filtros in doc["indicadores"].items():
        out.append(f"{ind}: {len(filtros)} filtros, sin_mapeo={doc['sin_mapeo'].get(ind)}")
    u = (doc["indicadores"].get("retencion_1er_anio") or {}).get(UCN, {}).get("2025")
    if u:
        out.append(f"retencion UCN 2025: {u['numerador']}/{u['denominador']}")
    return "\n".join(out)


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--artefactos", type=Path, default=RAIZ / "artefactos")
    args = parser.parse_args(argv)
    try:
        from evaluation import facultades as FA
        from pipelines.common.db import dev_connection, warehouse_connection

        with warehouse_connection() as wh:
            filas, mapeo = leer_oficial(wh), leer_mapeo(wh)
        with dev_connection() as dev:
            programas = FA.cargar_programas(dev)
            pregrado = {str(r[0]) for r in _leer(dev, Q_PREGRADO)}
        programas = programas.loc[[str(c) in pregrado for c in programas.index]].copy()
        programas["grupo_sies"] = [mapeo.get(str(c)) for c in programas.index]
        doc = construir_documento(filas, programas)
        args.artefactos.mkdir(parents=True, exist_ok=True)
        (args.artefactos / "oficial_sies.json").write_text(json.dumps(doc, ensure_ascii=False, allow_nan=False, indent=1), encoding="utf-8")
        print(resumen(doc))
    except Exception as exc:  # no secrets in these messages
        print(f"ERROR: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
