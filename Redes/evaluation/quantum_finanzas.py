"""Quantum revenue layer (stage 1): the program x year tuition aggregate by payer, the document of ``neural_mart.quantum_finanzas``.

``sql_agregado`` is the only warehouse query (aggregates only, cells under 5 students suppressed). ``armar_documento`` turns its rows into the
versioned document (per program and year: mean amount per student and payer, with and without gratuidad, plus the shares of each group) and
``conciliar`` rebuilds the source totals from it. ``python -m evaluation.quantum_finanzas`` is run by the controller, never by the writer.
"""
from __future__ import annotations

import argparse
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

from evaluation.quantum_documento import version_datos

RAIZ = Path(__file__).resolve().parents[1]
ANIO_BASE = 2024
ANIO_DESDE = 2017
MIN_CELDA = 5
PAGADORES_INGRESO = ("gratuidad", "cae", "fscu", "becas_externas", "otros_beneficios", "saldo")
PAGADORES_NO_PERCIBIDO = ("gratuidad_ucn", "rebaja_gratuidad", "becas_internas", "posicionamiento", "decil")
PAGADORES = PAGADORES_INGRESO + PAGADORES_NO_PERCIBIDO

# Source column of each payer; ``otros_beneficios`` is the residual of ``total_beneficios`` over the 9 benefit columns.
_COLUMNA = {"gratuidad": "gratuidad", "cae": "rebaja_cae", "fscu": "rebaja_fscu", "becas_externas": "rebaja_becas_externas",
            "saldo": "saldo_por_pagar", "gratuidad_ucn": "gratuidad_ucn", "rebaja_gratuidad": "rebaja_gratuidad",
            "becas_internas": "rebaja_becas_internas", "posicionamiento": "rebaja_posicionamiento", "decil": "rebaja_decil"}
_NUEVE_BENEFICIOS = ("rebaja_gratuidad", "gratuidad", "gratuidad_ucn", "rebaja_posicionamiento", "rebaja_decil", "rebaja_becas_externas",
                     "rebaja_becas_internas", "rebaja_cae", "rebaja_fscu")

SUPUESTOS = [
    "P-A: la rebaja asociada a gratuidad se trata como un monto que la UCN deja de percibir; falta confirmar quién la financia y a quién corresponde.",
    "P-B: el monto de total_beneficios que ninguna columna explica se trata como beca externa, probablemente del Mineduc; falta confirmarlo.",
]


def _coalesce(col: str) -> str:
    return f"coalesce({col}, 0)"


def sql_agregado() -> str:
    """The single warehouse SELECT: sums per payer by program, year and gratuidad, cells under ``MIN_CELDA`` students suppressed."""
    nueve = " + ".join(_coalesce(c) for c in _NUEVE_BENEFICIOS)
    sumas = []
    for pagador in PAGADORES:
        if pagador == "otros_beneficios":
            expr = f"sum({_coalesce('total_beneficios')} - ({nueve}))"
        else:
            expr = f"sum({_coalesce(_COLUMNA[pagador])})"
        sumas.append(f"       {expr} AS {pagador}")
    return (
        "SELECT codcarrera::text AS codcarrera, year::text AS year, (coalesce(gratuidad, 0) > 0) AS con_gratuidad,\n"
        "       count(*) AS n,\n" + ",\n".join(sumas) + ",\n"
        f"       sum({_coalesce('total_deuda_aranceles')}) AS arancel,\n"
        f"       sum(({_coalesce('rebaja_cae')} > 0)::int) AS n_cae,\n"
        f"       sum(({_coalesce('rebaja_fscu')} > 0)::int) AS n_fscu\n"
        "FROM banner.reportes_deudas\n"
        f"WHERE year::text BETWEEN '{ANIO_DESDE}' AND '{ANIO_BASE}'\n"
        "GROUP BY codcarrera::text, year::text, (coalesce(gratuidad, 0) > 0)\n"
        f"HAVING count(*) >= {MIN_CELDA}\n"
        "ORDER BY 1, 2, 3"
    )


# ------------------------------------------------------------------------------------------------------ accumulation
def _vacio() -> Dict[str, float]:
    return {"n": 0.0, "arancel": 0.0, "n_cae": 0.0, "n_fscu": 0.0, **{p: 0.0 for p in PAGADORES}}


def _sumar(acc: Dict[str, float], fila: Mapping[str, Any]) -> None:
    for k in acc:
        acc[k] += float(fila.get(k) or 0)


def _medias(acc: Mapping[str, float]) -> Tuple[Dict[str, float], float]:
    n = acc["n"]
    if n <= 0:
        return {p: 0.0 for p in PAGADORES}, 0.0
    return {p: acc[p] / n for p in PAGADORES}, acc["arancel"] / n


def _proporcion(a: float, b: float) -> Optional[float]:
    return a / b if b > 0 else None


def armar_documento(filas: List[Dict[str, Any]], facultad_por_programa: Dict[str, str], programas_quantum: List[str], ahora: datetime) -> Dict[str, Any]:
    """``{"meta", "programas"}``: one entry per Quantum program and year (every year seen in ``filas``).

    A missing cell (a program that is absent, new or suppressed) takes the n-weighted mean of its faculty's cells of that year and group, else the
    UCN mean; ``fuente_con`` / ``fuente_sin`` say which.
    """
    celdas: Dict[Tuple[str, int, bool], Dict[str, float]] = {}
    por_facultad: Dict[Tuple[str, int, bool], Dict[str, float]] = {}
    ucn: Dict[Tuple[int, bool], Dict[str, float]] = {}
    totales: Dict[int, Dict[str, float]] = {}
    for f in filas:
        cod, anio, con = str(f["codcarrera"]), int(f["year"]), bool(f["con_gratuidad"])
        _sumar(celdas.setdefault((cod, anio, con), _vacio()), f)
        fac = facultad_por_programa.get(cod)
        if fac is not None:
            _sumar(por_facultad.setdefault((fac, anio, con), _vacio()), f)
        _sumar(ucn.setdefault((anio, con), _vacio()), f)
        _sumar(totales.setdefault(anio, _vacio()), f)
    anios = sorted(totales)

    def elegir(cod: str, fac: str, anio: int, con: bool) -> Tuple[Dict[str, float], float, str]:
        for acc, fuente in ((celdas.get((cod, anio, con)), "programa"), (por_facultad.get((fac, anio, con)), "facultad"), (ucn.get((anio, con)), "ucn")):
            if acc is not None and acc["n"] > 0:
                medias, arancel = _medias(acc)
                return medias, arancel, fuente
        medias, arancel = _medias(_vacio())
        return medias, arancel, "ucn"

    def comparten(cod: str, fac: str, anio: int, campo: str) -> float:
        """Share of ``campo`` ('n_con' style numerator) of the program, else of its faculty, else of the UCN (0 without data)."""
        propio = [celdas.get((cod, anio, True)), celdas.get((cod, anio, False))]
        fuentes = [propio,
                   [por_facultad.get((fac, anio, True)), por_facultad.get((fac, anio, False))],
                   [ucn.get((anio, True)), ucn.get((anio, False))]]
        for con_, sin_ in fuentes:
            con_ = con_ or _vacio()
            sin_ = sin_ or _vacio()
            total = con_["n"] + sin_["n"]
            if total > 0:
                numerador = con_["n"] if campo == "gratuidad" else con_[campo] + sin_[campo]
                return numerador / total
        return 0.0

    programas = []
    for cod in sorted({str(c) for c in programas_quantum}):
        fac = facultad_por_programa.get(cod, "")
        entradas = []
        for anio in anios:
            con_m, arancel_con, f_con = elegir(cod, fac, anio, True)
            sin_m, arancel_sin, f_sin = elegir(cod, fac, anio, False)
            n_con = int((celdas.get((cod, anio, True)) or _vacio())["n"])
            n_sin = int((celdas.get((cod, anio, False)) or _vacio())["n"])
            entradas.append({
                "anio": anio, "n": n_con + n_sin, "n_con": n_con, "n_sin": n_sin,
                "prop_gratuidad": comparten(cod, fac, anio, "gratuidad"),
                "prop_cae": comparten(cod, fac, anio, "n_cae"),
                "prop_fscu": comparten(cod, fac, anio, "n_fscu"),
                "con_gratuidad": con_m, "sin_gratuidad": sin_m, "arancel_con": arancel_con, "arancel_sin": arancel_sin,
                "fuente_con": f_con, "fuente_sin": f_sin})
        programas.append({"cod_programa": cod, "facultad": fac, "anios": entradas})

    meta = {"version_datos": version_datos(ahora), "anio_base": ANIO_BASE,
            "pagadores_ingreso": list(PAGADORES_INGRESO), "pagadores_no_percibido": list(PAGADORES_NO_PERCIBIDO),
            "totales": {str(a): {"n": int(t["n"]), "arancel": t["arancel"], **{p: t[p] for p in PAGADORES}} for a, t in sorted(totales.items())},
            "supuestos": list(SUPUESTOS)}
    return {"meta": meta, "programas": programas}


def conciliar(doc: Mapping[str, Any]) -> Dict[int, Dict[str, Dict[str, float]]]:
    """Per year: ``{"reconstruido", "fuente"}``. ``reconstruido`` is ``n x mean`` summed over the program cells with ``fuente == "programa"``;
    ``fuente`` is ``meta.totales`` (every program of the warehouse, Quantum or not)."""
    out: Dict[int, Dict[str, Dict[str, float]]] = {}
    for anio, tot in doc["meta"]["totales"].items():
        out[int(anio)] = {"reconstruido": {"n": 0.0, "arancel": 0.0, **{p: 0.0 for p in PAGADORES}}, "fuente": dict(tot)}
    for p in doc["programas"]:
        for a in p["anios"]:
            rec = out.get(int(a["anio"]))
            if rec is None:
                continue
            r = rec["reconstruido"]
            for grupo, n_clave, arancel_clave, fuente in (("con_gratuidad", "n_con", "arancel_con", "fuente_con"),
                                                           ("sin_gratuidad", "n_sin", "arancel_sin", "fuente_sin")):
                if a[fuente] != "programa":
                    continue
                n = a[n_clave]
                r["n"] += n
                r["arancel"] += n * a[arancel_clave]
                for pagador in PAGADORES:
                    r[pagador] += n * a[grupo][pagador]
    return out


# ------------------------------------------------------------------------------------------------------ CLI (controller only)
def _programas_de_tasas(conn) -> Tuple[Dict[str, str], List[str]]:
    """``(facultad_por_programa, programas_quantum)`` of the latest ``neural_mart.quantum_tasas`` version (``meta``, ``backtest`` and ``historia`` excluded)."""
    with conn.cursor() as cur:
        cur.execute("SELECT version_datos FROM neural_mart.quantum_tasas ORDER BY creado DESC, version_datos DESC LIMIT 1")
        fila = cur.fetchone()
        if fila is None:
            raise RuntimeError("neural_mart.quantum_tasas has no version")
        cur.execute("SELECT cod_programa, facultad FROM neural_mart.quantum_tasas WHERE version_datos = %s AND cod_programa NOT IN ('meta', 'backtest', 'historia')",
                    (fila[0],))
        pares = [(str(c), str(f or "")) for c, f in cur.fetchall()]
    return dict(pares), sorted(c for c, _ in pares)


def _informe(rec: Mapping[int, Mapping[str, Mapping[str, float]]]) -> str:
    lineas = ["anio | n fuente | n reconstruido | arancel fuente (M$) | arancel reconstruido (M$) | ingreso fuente (M$) | no percibido fuente (M$)"]
    for anio in sorted(rec):
        f, r = rec[anio]["fuente"], rec[anio]["reconstruido"]
        ingreso = sum(f[p] for p in PAGADORES_INGRESO)
        lineas.append(f"{anio} | {int(f['n'])} | {int(r['n'])} | {f['arancel'] / 1e6:,.0f} | {r['arancel'] / 1e6:,.0f} | {ingreso / 1e6:,.0f} | "
                      f"{sum(f[p] for p in PAGADORES_NO_PERCIBIDO) / 1e6:,.0f}")
    return "\n".join(lineas)


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=RAIZ / "artefactos" / "quantum_finanzas.json")
    parser.add_argument("--escribir", action="store_true", help="INSERT the version into neural_mart.quantum_finanzas on the dev database")
    args = parser.parse_args(argv)
    try:
        from datetime import timezone

        from pipelines.common.db import dev_connection, warehouse_connection
        from pipelines.marts import quantum_finanzas as MF
        from pipelines.marts.quantum_tasas import a_json
        from psycopg.rows import dict_row

        with dev_connection() as dev:
            facultades, programas = _programas_de_tasas(dev)
        with warehouse_connection(statement_timeout_ms=300000) as wh:
            with wh.cursor(row_factory=dict_row) as cur:
                cur.execute(sql_agregado())
                filas = list(cur.fetchall())
        doc = armar_documento(filas, facultades, programas, datetime.now(timezone.utc))
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(a_json(doc), encoding="utf-8")
        print(_informe(conciliar(doc)))
        if args.escribir:
            with dev_connection() as dev:
                print(MF.escribir(dev, doc))
    except Exception as exc:  # no secrets in these messages
        print(f"ERROR: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
