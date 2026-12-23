"""Groups the small counts of the DAI Simulador package before it is published ("otros"). Pure functions, no database, no I/O.

Only the published copy goes through here; the local Boveda is untouched. No direct count of 1 to 9 people (``MINIMO``) is left:

1. Blocks no screen reads are dropped: backtest inputs, full series, per-program / per-faculty validation, exits and egresses by year, the profile
   of the vacancy steps and the retired Vacantes answer.
2. A program with 1..9 people TODAY (enrolment or intake) joins others of its faculty and sede as «Otras carreras».
3. A semester with 1..9 people is added to the nearest semester of the same program: program totals do not change.
4. A past year with 1..9 people in a program is added to the largest program of the same faculty and sede: yearly totals do not change.
5. Sample sizes are rounded to tens.

Rates and shares are published as they are, so the projections barely move. This reduces the direct exposure of small groups; it is NOT a full
anonymisation: exact rates may allow estimates. The package stays behind the PIN.

A vacancy step (``delta`` and its curve) is a hypothetical change of 5 places chosen in the screen, not a count of enrolled students: it stays.

``conteos_chicos`` is the gate the publisher runs on the final documents.
"""
from __future__ import annotations

import dataclasses
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Mapping, Sequence, Tuple

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.services.simulador.quantum import historia as modulo_historia  # noqa: E402
from app.services.simulador.quantum import serializacion  # noqa: E402
from app.services.simulador.quantum.nucleo import Insumos  # noqa: E402

MINIMO = 10
REGLA = 1                      # version of the rule, stored in the package
PREVIA = 30.0                  # pseudo-people of the faculty prior inside ``alfa`` (``M_CONTRACCION`` in Redes)
SUPUESTO = ("En esta publicación, los conteos de menos de 10 estudiantes se suman a otros: por eso algunas carreras aparecen como «Otras carreras» y "
            "las cifras por carrera pueden diferir levemente de las internas. Reduce la exposición directa; no es una anonimización completa.")
CAMPOS_TRAMO = ("delta", "n", "extrapolado", "vacantes_sin_llenar")
CAMPOS_HISTORIA = ("anio", "n", "n_riesgo", "retencion", "egreso_oportuno", "tasa")
_EPS = 1e-6


def chico(x: Any) -> Any:
    """True for 1..9 people (a true zero is allowed)."""
    v = np.abs(np.asarray(x, dtype=float))
    return (v > _EPS) & (v < MINIMO - _EPS)


# ------------------------------------------------------------------------------------------------------ generic pieces
def plegar(valores: np.ndarray) -> np.ndarray:
    """Adds every 1..9 cell of a row to the nearest non-empty cell (the higher one on a tie), smallest first, until none is left or only one is."""
    v = np.array(valores, dtype=float)
    while True:
        chicas = np.flatnonzero(chico(v))
        if chicas.size == 0:
            return v
        i = int(chicas[np.argmin(v[chicas])])
        otras = np.setdiff1d(np.flatnonzero(v > _EPS), [i])
        if otras.size == 0:
            return v
        k = int(min(otras, key=lambda o: (abs(o - i), -o)))
        v[k], v[i] = v[k] + v[i], 0.0


# ------------------------------------------------------------------------------------------------------ small programs
def _totales(p) -> np.ndarray:
    """``(P, 3)`` people of every program today: by semester, enrolled and intake."""
    m = p.motor
    return np.stack([m.stock.sum(1), m.matriculados.corte, np.asarray(p.ingresos_base, dtype=float)], axis=1)


def grupos_de_carreras(p) -> List[List[int]]:
    """The programs of each «otros» group. A group grows with the smallest program of its faculty and sede until no total is 1..9; when the faculty
    runs out, it joins the smallest group of the sede (or the smallest program, if there is no group)."""
    m, t = p.motor, _totales(p)
    chicas = [i for i in range(len(t)) if chico(t[i]).any()]
    clave = list(zip(m.facultad, m.sede))
    grupos: List[List[int]] = []
    sueltas: List[List[int]] = []

    def tam(g: Sequence[int]) -> float:
        return float(t[list(g)].sum(0).max())

    for k in sorted({clave[i] for i in chicas}):
        g = [i for i in chicas if clave[i] == k]
        while chico(t[g].sum(0)).any():
            cand = [i for i in range(len(t)) if i not in g and clave[i] == k and t[i].any()]
            if not cand:
                break
            g.append(min(cand, key=lambda i: (t[i].max(), i)))
        (sueltas if chico(t[g].sum(0)).any() else grupos).append(g)
    for g in sueltas:
        sede = m.sede[g[0]]
        usadas = {i for x in (*grupos, *sueltas) for i in x}
        while chico(t[g].sum(0)).any():
            vecinos = [x for x in grupos if m.sede[x[0]] == sede]
            libres = [i for i in range(len(t)) if m.sede[i] == sede and i not in usadas and t[i].any()]
            if vecinos:
                otro = min(vecinos, key=lambda x: (tam(x), x))
                grupos.remove(otro)
                g += otro
            elif libres:
                g.append(min(libres, key=lambda i: (t[i].max(), i)))
                usadas.add(g[-1])
            else:
                break
        grupos.append(g)
    return sorted(sorted(g) for g in grupos)


def _prom(x: np.ndarray, w: np.ndarray) -> np.ndarray:
    return np.average(x, axis=0, weights=w if w.sum() > 0 else None)


def juntar_carreras(ins: Insumos, grupos: Sequence[Sequence[int]]) -> Insumos:
    """The inputs with every group turned into one program ``otrasNN``. Counts and amounts add up; rates are averaged by people."""
    if not grupos:
        return ins
    p, m, q = ins.paquete, ins.paquete.motor, ins.paquete.motor.matriculados
    n = len(m.programas)
    en_grupo = {i for g in grupos for i in g}
    filas: List[List[int]] = [[i] for i in range(n) if i not in en_grupo] + [list(g) for g in grupos]
    nueva = np.zeros(n, dtype=np.int64)
    for k, g in enumerate(filas):
        nueva[g] = k
    t = _totales(p)
    mayor = [max(g, key=lambda i: (t[i].max(), -i)) for g in filas]
    solos = n - len(en_grupo)
    codigos = tuple(m.programas[g[0]] if k < solos else f"otras{k - solos + 1:02d}" for k, g in enumerate(filas))
    peso = m.stock.sum(1) + np.asarray(p.ingresos_base, dtype=float) + 1e-3
    cambios = peso * (m.alfa[:, :, 1] / m.alfa.sum(-1)).mean(1)

    def suma(x): return np.stack([np.asarray(x, dtype=float)[g].sum(0) for g in filas])
    def media(x, w=peso): return np.stack([_prom(np.asarray(x, dtype=float)[g], np.asarray(w)[g]) for g in filas])
    def del_mayor(x): return np.stack([np.asarray(x)[i] for i in mayor])

    dest = np.zeros((n, len(filas) + 1))
    for d in range(n):
        dest[:, nueva[d]] += m.destinos[:, d]
    dest[:, -1] += m.destinos[:, -1]
    pares: Dict[Tuple[int, int], np.ndarray] = {}
    for (o, d), parte in zip(q.otra_par, q.otra_parte):
        g = filas[nueva[o]]
        cl = (int(nueva[o]), int(nueva[d]))
        pares[cl] = pares.get(cl, 0) + parte * peso[o] / peso[g].sum()
    previos = q.previos.copy()
    if len(previos):
        previos[:, 0] = nueva[previos[:, 0].astype(np.int64)]
    matriculados = dataclasses.replace(
        q, corte=suma(q.corte), en_carrera=media(q.en_carrera), otra_par=np.array(sorted(pares), dtype=np.int64).reshape(-1, 2),
        otra_parte=np.array([pares[c] for c in sorted(pares)], dtype=float).reshape(-1, q.otra_parte.shape[1]), permanencia=media(q.permanencia),
        previos=previos, fuera=suma(q.fuera))
    motor = dataclasses.replace(
        m, programas=codigos, facultad=tuple(m.facultad[i] for i in mayor), sede=tuple(m.sede[i] for i in mayor), duracion_nominal=del_mayor(m.duracion_nominal),
        alfa=media(m.alfa), stock=suma(m.stock), destinos=media(dest, cambios), rezago=media(m.rezago), prop_titulo=media(m.prop_titulo),
        n_riesgo=suma(m.n_riesgo), j_max=del_mayor(m.j_max), fuente=tuple(m.fuente[i] for i in mayor), matriculados=matriculados)

    def por_anio(origen: Mapping[str, List[dict]], campos: Sequence[str]) -> Dict[str, List[dict]]:
        salida = {}
        for k, g in enumerate(filas):
            if k < solos:
                salida[codigos[k]] = origen.get(codigos[k]) or []
                continue
            acum: Dict[int, dict] = {}
            for i in g:
                for f in origen.get(m.programas[i]) or []:
                    fila = acum.setdefault(int(f["anio"]), {"anio": int(f["anio"])})
                    for c in campos:
                        if f.get(c) is not None:
                            fila[c] = fila.get(c, 0) + f[c]
            salida[codigos[k]] = [acum[a] for a in sorted(acum)]
        return salida

    catalogo = []
    for k, g in enumerate(filas):
        c = dict(p.catalogo[mayor[k]])
        if k >= solos:
            c.update(cod_programa=codigos[k], nombre=f"OTRAS CARRERAS · {m.facultad[mayor[k]]} · {m.sede[mayor[k]]}")
        catalogo.append(c)
    interrupcion = {}
    for k, g in enumerate(filas):
        con = [i for i in g if m.programas[i] in p.interrupcion]
        if con:
            interrupcion[codigos[k]] = float(_prom(np.array([p.interrupcion[m.programas[i]] for i in con]), m.stock.sum(1)[con]))
    paquete = dataclasses.replace(
        p, motor=motor, catalogo=catalogo, ingresos_base=suma(p.ingresos_base), serie=por_anio(p.serie, ("matricula_activa", "ingresos")),
        oficial=por_anio(p.oficial, ("matricula_oficial",)), interrupcion=interrupcion,
        serie_completa={})
    fuera = {m.programas[i] for i in en_grupo}
    if p.historia:
        paquete = dataclasses.replace(paquete, historia={**p.historia, "programas": {c: v for c, v in p.historia["programas"].items() if c not in fuera}})

    fin = ins.fin
    if fin is not None:
        alumnos = np.asarray(fin.n if fin.n is not None else peso, dtype=float)
        w = np.where(alumnos > 0, alumnos, 1e-3)
        con_n, sin_n = w * fin.prop_gratuidad + 1e-9, w * (1 - fin.prop_gratuidad) + 1e-9
        sin_datos = {a.split(":", 1)[1] for a in fin.avisos if a.startswith("finanzas_sin_datos:")}
        avisos = [a for a in fin.avisos if a.split(":", 1)[-1] not in fuera]
        avisos += [f"finanzas_sin_datos:{codigos[solos + k]}" for k, g in enumerate(grupos) if all(m.programas[i] in sin_datos for i in g)]
        fin = dataclasses.replace(fin, programas=codigos, prop_gratuidad=media(fin.prop_gratuidad, w), con=media(fin.con, con_n), sin=media(fin.sin, sin_n),
                                  avisos=tuple(avisos), n=None if fin.n is None else suma(fin.n))
    cos = ins.costos
    if cos is not None:
        est = np.asarray(q.corte, dtype=float) + 1e-3
        cambios_c: Dict[str, Any] = {k: suma(getattr(cos, k)) for k in ("planta", "otros", "investigacion", "jce") if getattr(cos, k) is not None}
        cambios_c.update({k: media(getattr(cos, k), est) for k in ("planta_por_est", "otros_por_est", "honorarios_por_est", "investigacion_por_est")
                          if getattr(cos, k) is not None})
        faltan = [c for c in cos.sin_datos if c not in fuera] + [codigos[solos + k] for k, g in enumerate(grupos) if all(m.programas[i] in cos.sin_datos for i in g)]
        cos = dataclasses.replace(cos, programas=codigos, sin_datos=tuple(faltan), **cambios_c)
    return dataclasses.replace(ins, paquete=paquete, fin=fin, costos=cos, vacantes={c: v for c, v in ins.vacantes.items() if c not in fuera})


# ------------------------------------------------------------------------------------------------------ engine inputs
def _previos(q, facultad: Sequence[str], corte: int, duracion: np.ndarray) -> np.ndarray:
    """People who egressed before the cut by program and lag (the entry cohort becomes the nominal one). A program with 1..9 joins the largest one of
    its faculty, else of the UCN."""
    p, largo = len(facultad), int(q.previos[:, 2].max()) + 1 if len(q.previos) else 1
    tabla = np.zeros((p, largo))
    np.add.at(tabla, (q.previos[:, 0].astype(np.int64), q.previos[:, 2].astype(np.int64)), q.previos[:, 3])
    tabla = _mudar_filas(tabla, facultad)
    filas = []
    for i in range(p):
        v = plegar(tabla[i])
        filas += [(i, corte - round((float(duracion[i]) + int(r)) / 2), int(r), float(v[r])) for r in np.flatnonzero(v > _EPS)]
    return np.array(filas, dtype=float).reshape(-1, 4)


def _mudar_filas(tabla: np.ndarray, facultad: Sequence[str]) -> np.ndarray:
    """Rows that add up to 1..9 move to the largest row of the faculty, else of the UCN."""
    t, fac = np.array(tabla, dtype=float), np.asarray(facultad)
    for i in np.flatnonzero(chico(t.reshape(len(t), -1).sum(1))):
        tam = t.reshape(len(t), -1).sum(1)
        cand = [k for k in np.flatnonzero(fac == fac[i]) if k != i and tam[k] >= MINIMO] or [k for k in range(len(t)) if k != i and tam[k] >= MINIMO]
        if cand:
            k = max(cand, key=lambda x: (tam[x], -x))
            t[k], t[i] = t[k] + t[i], 0.0
    quedan = np.flatnonzero(chico(t.reshape(len(t), -1).sum(1)))
    if quedan.size:  # no row was large enough: they stay together if they reach MINIMO, else they are left out
        junta = t[quedan].sum(0)
        t[quedan] = 0.0
        if junta.sum() >= MINIMO:
            t[quedan[0]] = junta
    return t


def _motor(p, resumen: Dict[str, int]):
    m, q = p.motor, p.motor.matriculados
    stock = np.asarray(m.stock, dtype=float)
    previos = _previos(q, m.facultad, int(m.corte[:4]), m.duracion_nominal)
    resumen["semestres"] = int(chico(stock).sum())
    resumen["previos"] = int(chico(q.previos[:, 3]).sum())
    alfa = np.asarray(m.alfa, dtype=float)
    total = alfa.sum(-1, keepdims=True)
    redondo = PREVIA + MINIMO * np.rint(np.maximum(total - PREVIA, 0.0) / MINIMO)
    return dataclasses.replace(
        m, stock=np.stack([plegar(f) for f in stock]), alfa=np.where(total > 0, alfa / np.where(total > 0, total, 1.0) * redondo, alfa),
        n_riesgo=np.stack([MINIMO * np.floor(plegar(f) / MINIMO) for f in np.asarray(m.n_riesgo, dtype=float)]),
        matriculados=dataclasses.replace(q, previos=previos, fuera=_mudar_filas(np.asarray(q.fuera, dtype=float)[:, None], m.facultad)[:, 0]))


def _por_anio(origen: Mapping[str, Sequence[Mapping[str, Any]]], campo: str, p) -> Dict[str, Dict[int, float]]:
    """``{program: {year: people}}`` with every 1..9 moved to the largest program of its faculty and sede that year (else of the faculty, else of the
    UCN). The program loses that year instead of showing a false zero."""
    m = p.motor
    valores = {c: {int(f["anio"]): f[campo] for f in origen.get(c) or [] if f.get(campo) is not None} for c in origen}
    donde = {c: (f, s) for c, f, s in zip(m.programas, m.facultad, m.sede)}
    for a in sorted({a for v in valores.values() for a in v}):
        while True:
            chicas = [c for c in sorted(valores) if a in valores[c] and bool(chico(valores[c][a]))]
            otras = [c for c in sorted(valores) if chicas and c != chicas[0] and valores[c].get(a)]
            if not chicas:
                break
            c = chicas[0]
            if otras:
                cerca = [o for o in otras if donde.get(o) == donde.get(c)] or [o for o in otras if donde.get(o, ("",))[0] == donde.get(c, (None,))[0]] or otras
                valores[max(cerca, key=lambda o: (valores[o][a], o))][a] += valores[c][a]
            del valores[c][a]
    return valores


def _filas(columnas: Mapping[str, Dict[str, Dict[int, float]]]) -> Dict[str, List[dict]]:
    """Yearly rows by program out of ``{field: {program: {year: people}}}``."""
    cods = list(next(iter(columnas.values())))
    return {c: [{"anio": a, **{k: v[c][a] for k, v in columnas.items() if a in v[c]}} for a in sorted({a for v in columnas.values() for a in v[c]})] for c in cods}


# ------------------------------------------------------------------------------------------------------ history, vacancies, finance
def _historia(h: Mapping[str, Any], programas: Sequence[str]) -> Dict[str, Any]:
    """Yearly history with its rates. Years under the engine's own threshold (it skips them) are dropped and the sample size is published as that
    threshold."""
    minimo = modulo_historia.MIN_N

    def entidad(e: Mapping[str, Any]) -> Dict[str, Any]:
        def filas(nombre: str, tamano: str) -> List[dict]:
            return [{**{c: v for c, v in f.items() if c in CAMPOS_HISTORIA}, tamano: minimo} for f in e.get(nombre) or [] if float(f.get(tamano) or 0) >= minimo]
        return {"agrupada": {k: v for k, v in (e.get("agrupada") or {}).items() if k not in ("n", "n_riesgo")},
                "cohortes": filas("cohortes", "n"), "salida": filas("salida", "n_riesgo")}

    base = {k: v for k, v in h.items() if k not in ("programas", "facultades")}
    return {**base, "programas": {c: entidad(e) for c, e in h["programas"].items() if c in set(programas)},
            "facultades": {f: entidad(e) for f, e in h["facultades"].items()}}


def _vacantes(vacantes: Mapping[str, List[dict]]) -> Dict[str, List[dict]]:
    """Every step with only what the engine reads: the profile of the applicants and the sampling detail are dropped."""
    return {cod: [{**{k: t[k] for k in CAMPOS_TRAMO if k in t},
                   "anios": [{"anio": f["anio"], **{c: {"esperado": f[c]["esperado"]} for c in ("siguen", "egresados", "salidas")}} for f in t.get("anios") or []]}
                  for t in tramos] for cod, tramos in vacantes.items()}


def _finanzas(fin, facultad: Sequence[str]):
    """Mean amounts of a group (with / without gratuidad) of 1..9 students: those of its faculty, else of the UCN."""
    if fin is None or fin.n is None:
        return fin
    n = np.asarray(fin.n, dtype=float)
    fac = np.asarray(facultad)
    nuevos = {}
    for campo, tam in (("con", n * fin.prop_gratuidad), ("sin", n * (1 - fin.prop_gratuidad))):
        x = np.array(getattr(fin, campo), dtype=float)
        malas = (n > 0) & chico(np.rint(tam))
        for i in np.flatnonzero(malas):
            g = (fac == fac[i]) & ~malas & (tam >= MINIMO)
            g = g if g.any() else ~malas & (tam >= MINIMO)
            x[i] = np.average(getattr(fin, campo)[g], axis=0, weights=tam[g])
        nuevos[campo] = x
    return dataclasses.replace(fin, n=_mudar_filas(n[:, None], facultad)[:, 0], **nuevos)


def _validacion(bt: Mapping[str, Any] | None, quitadas: Sequence[str]) -> Dict[str, Any] | None:
    """Backtest: the detail of the UCN only; the relative errors that widen the ranges stay, without the programs that joined «otros»."""
    if bt is None:
        return None
    fuera = {f"programa:{c}" for c in quitadas}
    limpio = lambda d: {k: v for k, v in d.items() if k not in fuera}  # noqa: E731
    salida = {**bt, "origenes": [{**o, "ambitos": {"ucn": o["ambitos"]["ucn"]}} for o in bt.get("origenes") or []]}
    if bt.get("escala_relativa"):
        salida["escala_relativa"] = limpio(bt["escala_relativa"])
    if bt.get("escala_relativa_series"):
        salida["escala_relativa_series"] = {s: limpio(d) for s, d in bt["escala_relativa_series"].items()}
    return salida


# ------------------------------------------------------------------------------------------------------ public
def agrupar(ins: Insumos) -> Tuple[Insumos, Dict[str, int]]:
    """The inputs ready to be published and how much was grouped."""
    grupos = grupos_de_carreras(ins.paquete)
    resumen = {"carreras": sum(len(g) for g in grupos), "grupos": len(grupos)}
    quitadas = [ins.paquete.motor.programas[i] for g in grupos for i in g]
    ins = juntar_carreras(ins, grupos)
    p = ins.paquete
    motor = _motor(p, resumen)
    paquete = dataclasses.replace(
        p, meta={**p.meta, "supuestos": [*(p.meta.get("supuestos") or []), SUPUESTO]}, motor=motor, serie_completa={}, backtest={"origenes": []},
        serie=_filas({c: _por_anio(p.serie, c, p) for c in ("matricula_activa", "ingresos")}),
        oficial=_filas({"matricula_oficial": _por_anio(p.oficial, "matricula_oficial", p)}),
        historia=None if p.historia is None else _historia(p.historia, motor.programas))
    return dataclasses.replace(ins, paquete=paquete, fin=_finanzas(ins.fin, motor.facultad), vacantes=_vacantes(ins.vacantes),
                               bt=_validacion(ins.bt, quitadas)), resumen


def agrupar_paquete(cuerpo: bytes) -> Tuple[bytes, Dict[str, int]]:
    """The package body with its small counts grouped (same layout and engine, plus the ``agrupacion`` mark)."""
    doc = json.loads(cuerpo)
    ins, resumen = agrupar(serializacion.insumos_de_json(doc))
    nuevo = serializacion.insumos_a_json(ins, con_costos=doc.get("costos") is not None)
    nuevo["agrupacion"] = {"regla": REGLA, "minimo": MINIMO}
    return json.dumps(nuevo, allow_nan=False, ensure_ascii=False, separators=(",", ":")).encode("utf-8"), resumen


def vaciar_vacantes(cuerpo: bytes) -> bytes:
    """The retired Vacantes answer (no screen reads it) without its programs: they describe groups of 5 applicants."""
    doc = json.loads(cuerpo)
    return json.dumps({**{k: v for k, v in doc.items() if k != "programas"}, "programas": []}, ensure_ascii=False, separators=(",", ":")).encode("utf-8")


def conteos_chicos(doc: Mapping[str, Any]) -> List[str]:
    """What keeps a package document from being published: every place with a count of 1..9 people or with a block that should not be there."""
    if (doc.get("agrupacion") or {}).get("minimo") != MINIMO:
        return ["agrupacion"]
    ins = serializacion.insumos_de_json(dict(doc))
    p, m = ins.paquete, ins.paquete.motor
    q = m.matriculados
    malos = [n for n, x in (("stock", m.stock), ("stock_total", m.stock.sum(1)), ("n_riesgo", m.n_riesgo), ("corte", q.corte), ("previos", q.previos[:, 3]),
                            ("fuera", q.fuera), ("ingresos_base", p.ingresos_base), ("finanzas.n", [] if ins.fin is None or ins.fin.n is None else ins.fin.n))
             if bool(np.any(chico(x)))]
    for nombre, origen, campos in (("serie", p.serie, {"anio", "matricula_activa", "ingresos"}), ("oficial", p.oficial, {"anio", "matricula_oficial"})):
        for filas in origen.values():
            for f in filas:
                malos += [f"{nombre}.{c}" for c in f if c not in campos] + [f"{nombre}.{c}" for c in f if c != "anio" and f[c] is not None and bool(chico(f[c]))]
    malos += [f"vacantes.{c}" for t in ins.vacantes.values() for x in t for c in x if c not in (*CAMPOS_TRAMO, "anios")]
    malos += [n for n, x in (("serie_completa", p.serie_completa), ("backtest", p.backtest.get("origenes"))) if x]
    malos += ["backtest.ambitos" for o in (ins.bt or {}).get("origenes") or [] if set(o["ambitos"]) != {"ucn"}]
    for grupo in ("programas", "facultades"):
        for e in ((p.historia or {}).get(grupo) or {}).values():
            malos += ["historia.n" for f in (*e["cohortes"], *e["salida"]) if f.get("n", f.get("n_riesgo")) != modulo_historia.MIN_N]
            malos += [f"historia.{c}" for f in (*e["cohortes"], *e["salida"]) for c in f if c not in CAMPOS_HISTORIA]
            malos += ["historia.agrupada" for k in e["agrupada"] if k in ("n", "n_riesgo")]
    return sorted(set(malos))
