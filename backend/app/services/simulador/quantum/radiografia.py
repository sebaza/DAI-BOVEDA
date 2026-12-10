"""Radiography of the engine (D135): how the cohort engine operates in the view scope, with the real rates of the data version, base against scenario.

Pure numpy, no I/O. It reads the same inputs as a run (``DatosMotor``, the ``Ajustes`` of base and scenario and the parameter draws of the seed) and
adds nothing to the engine: the projection is untouched. Everything is evaluated at the reference year, the LAST projected year of the horizon, where
the levers are fully applied (its last semester carries the multipliers):

* group rates per semester since entry ``j``: the conditional rates of each program, averaged with the share of the program in the base entrants of
  the scope (never with the stock);
* a normalized cohort: 100 base entrants split by that share; each program runs its own rates (expected values, Dirichlet means) through
  ``j = 1..J`` and the programs are summed. The scenario cohort of a program is scaled by its scenario / base entrants, so the intake levers show up.
  Changes of program leave the view (in the engine they re-enter at the destination);
* the 5-95 % band of the people who continue, from the parameter draws the run already made (parameter uncertainty only, no process noise).

Revenue (``ingresos``, only with the finance mart): the same cohort, each program with its own path and its own annual billed amount per student
by payer (reference year, ``finanzas.montos_por_estudiante``). Revenue of semester ``j`` = people who continue in ``j`` x amount / 2, in M$ (millions
of CLP of the base year of the finance mart), billed not collected. The amount does not vary with ``j``.

Aggregates only: nothing per person and nothing per program is returned.
"""
from __future__ import annotations

from typing import Collection, List, Optional, Tuple

import numpy as np

from .finanzas import PAGADORES_INGRESO, PAGADORES_NO_PERCIBIDO
from .motor import Ajustes, DatosMotor, _medias, _tasas_semestre
from .palancas import _EFECTO, Escenario, _anios_proyectados, _fracciones, _indices, _mascara_slots
from .schemas import (
    FilaRadiografia, FilaRadiografiaIngresos, RadiografiaIngresos, ResultadoRadiografia, TotalesRadiografia, TotalesRadiografiaIngresos,
    TotalRadiografia)

DESENLACES = ["egreso", "cambio_programa", "eliminacion", "dejo_ucn"]
TAMANO_COHORTE = 100.0
UNIDAD_INGRESOS = "M$ de {anio}, facturado"
UMBRAL_POCOS_CASOS = 10  # D122: fewer people at risk than this are flagged
_INGRESO = ("matricula_nueva", "vacantes")
K_INGRESO = len(PAGADORES_INGRESO)
MILLON = 1e6
SEMESTRES_POR_ANIO = 2.0


def _recorrer(h: np.ndarray, tamano: np.ndarray) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Runs cohorts of ``tamano`` ``(n,)`` through the rates ``h`` ``(..., n, J, 5)`` and sums the programs. Returns ``siguen`` ``(..., J)``
    (people at risk at the start of each ``j``), ``salidas`` ``(..., J, 4)`` (exits of each ``j``) and ``restan`` ``(...)`` (still enrolled after
    ``J``). One step per ``j``, vectorized over the leading axes."""
    j = h.shape[-2]
    vivo = np.broadcast_to(tamano, h.shape[:-2]).astype(float)
    siguen, salidas = [], []
    for k in range(j):
        siguen.append(vivo.sum(-1))
        salidas.append((vivo[..., None] * h[..., k, :4]).sum(-2))
        vivo = vivo * h[..., k, 4]
    return np.stack(siguen, axis=-1), np.stack(salidas, axis=-2), vivo.sum(-1)


def _siguen_programas(h: np.ndarray, tamano: np.ndarray) -> np.ndarray:
    """People at risk at the start of each ``j`` PER PROGRAM: cohorts ``tamano`` ``(n,)`` through ``h`` ``(..., n, J, 5)``; returns ``(..., n, J)``."""
    vivo = np.broadcast_to(tamano, h.shape[:-2]).astype(float)
    pasos = []
    for k in range(h.shape[-2]):
        pasos.append(vivo)
        vivo = vivo * h[..., k, 4]
    return np.stack(pasos, axis=-1)


def _ingresos(sig_b: np.ndarray, sig_e: np.ndarray, sig_r: Optional[np.ndarray], m_b: np.ndarray, m_e: np.ndarray, siguen_b: np.ndarray,
              siguen_e: np.ndarray, ajenos: bool, anio: int) -> RadiografiaIngresos:
    """Revenue of the cohort per semester. ``sig_*`` ``(n, J)`` people who continue by program, ``sig_r`` ``(R, n, J)`` those of the parameter draws
    (scenario cohort), ``m_*`` ``(n, K)`` annual billed amounts in CLP (income payers first), ``siguen_*`` ``(J,)`` the group totals."""
    k = K_INGRESO
    escala = SEMESTRES_POR_ANIO * MILLON
    ing_b, ing_e = np.einsum("nj,nk->jk", sig_b, m_b[:, :k]) / escala, np.einsum("nj,nk->jk", sig_e, m_e[:, :k]) / escala
    np_b, np_e = np.einsum("nj,nk->jk", sig_b, m_b[:, k:]) / escala, np.einsum("nj,nk->jk", sig_e, m_e[:, k:]) / escala
    total_e = ing_e.sum(-1)
    if sig_r is not None and sig_r.shape[0] > 0:
        p5, p95 = np.percentile(np.einsum("rnj,n->rj", sig_r, m_e[:, :k].sum(-1)) / escala, [5, 95], axis=0)
    else:
        p5 = p95 = total_e
    filas = [FilaRadiografiaIngresos(
        semestre=j + 1, ingreso_base=[float(v) for v in ing_b[j]], ingreso_escenario=[float(v) for v in ing_e[j]],
        no_percibido_base=[float(v) for v in np_b[j]], no_percibido_escenario=[float(v) for v in np_e[j]], ingreso_p5=float(p5[j]),
        ingreso_p95=float(p95[j]), ingreso_escenario_total=float(total_e[j])) for j in range(sig_b.shape[1])]
    tot_b, tot_e = float(ing_b.sum()), float(ing_e.sum())
    sem_b, sem_e = float(siguen_b.sum()), float(siguen_e.sum())
    totales = TotalesRadiografiaIngresos(
        ingreso_total=TotalRadiografia(base=tot_b, escenario=tot_e),
        no_percibido_total=TotalRadiografia(base=float(np_b.sum()), escenario=float(np_e.sum())),
        ingreso_por_semestre_matriculado=TotalRadiografia(base=tot_b / sem_b if sem_b > 0 else 0.0, escenario=tot_e / sem_e if sem_e > 0 else 0.0),
        por_pagador={pg: TotalRadiografia(base=float(ing_b[:, i].sum()), escenario=float(ing_e[:, i].sum())) for i, pg in enumerate(PAGADORES_INGRESO)})
    avisos = ["monto_constante_por_semestre", "cambio_programa_sale_de_la_vista"]
    if ajenos:
        avisos.insert(1, "montos_de_facultad")
    return RadiografiaIngresos(unidad=UNIDAD_INGRESOS.format(anio=anio), pagadores_ingreso=list(PAGADORES_INGRESO), pagadores_no_percibido=list(PAGADORES_NO_PERCIBIDO),
                               filas=filas, totales=totales, avisos=avisos)


def _palancas_por_j(esc: Escenario, motor: DatosMotor, sel: np.ndarray, j: int, saturadas: Collection[str]
                    ) -> Tuple[List[List[str]], np.ndarray, List[str]]:
    """Rate levers acting on each ``j`` (those that reach a program of ``sel`` and are in force in the reference year with a non-zero value), the
    ``j`` where a program with a saturation notice is touched, and the intake levers of the scope."""
    anios = _anios_proyectados(motor, esc)
    duracion = np.rint(np.asarray(motor.duracion_nominal, dtype=float)).astype(np.int64)
    j_total = np.asarray(motor.alfa).shape[1]
    por_j: List[set] = [set() for _ in range(j)]
    saturada = np.zeros(j, dtype=bool)
    ingreso: set = set()
    for lever in esc.palancas:
        if lever.tipo not in _EFECTO and lever.tipo not in _INGRESO:
            continue
        alcanzadas = np.intersect1d(_indices(lever.alcance, motor, "palancas"), sel)
        if alcanzadas.size == 0 or _fracciones(lever.aplicacion, anios)[-1] <= 0:
            continue
        if lever.tipo in _INGRESO:
            if lever.tipo == "vacantes" or lever.valor != 0:
                ingreso.add(lever.tipo)
            continue
        if lever.valor == 0 and lever.referencia is None:
            continue
        actua = _mascara_slots(lever.tipo, duracion[alcanzadas], j_total).any(0)[:j]
        sat = any(motor.programas[i] in saturadas for i in alcanzadas)
        for k in np.flatnonzero(actua):
            por_j[k].add(lever.tipo)
        saturada |= actua & sat
    return [[t for t in _EFECTO if t in conjunto] for conjunto in por_j], saturada, sorted(ingreso)


def calcular(motor: DatosMotor, base: Ajustes, escenario: Ajustes, idx, esc: Escenario, tasas: np.ndarray, *,
             saturadas: Collection[str] = (), montos_base: Optional[np.ndarray] = None, montos_escenario: Optional[np.ndarray] = None,
             programas_con_montos_ajenos: Collection[str] = (), anio_montos: int = 2024) -> Optional[ResultadoRadiografia]:
    """Radiography of the programs ``idx`` (the view scope). ``base`` / ``escenario`` are the resolved ``Ajustes`` of the two runs, ``tasas`` the
    ``(R, P, J, 5)`` parameter draws of the seed (``sortear_tasas``) and ``saturadas`` the program codes with a saturation notice. ``None`` when no
    program of the scope has base entrants in the reference year. ``montos_base`` / ``montos_escenario`` ``(P, K)``: annual billed CLP per student by
    payer of every program at the reference year (base with neutral accounting levers); both given adds ``ingresos``.
    ``programas_con_montos_ajenos``: program codes whose amounts are those of their faculty or the UCN; ``anio_montos``: year of the amounts."""
    idx = np.unique(np.asarray(idx, dtype=np.int64))
    entran_b, entran_e = np.asarray(base.ingresos, dtype=float)[-1][idx], np.asarray(escenario.ingresos, dtype=float)[-1][idx]
    con = entran_b > 0
    if not con.any():
        return None
    sel, entran_b, entran_e = idx[con], entran_b[con], entran_e[con]
    peso = entran_b / entran_b.sum()
    j_total = np.asarray(motor.alfa).shape[1]
    j = int(np.max(motor.j_max[sel])) if motor.j_max is not None else j_total
    j = max(1, min(j, j_total))

    medias = _medias(np.asarray(motor.alfa, dtype=float))[sel, :j]
    h_b, _ = _tasas_semestre(medias, np.asarray(base.mult)[-1][sel, :j])
    h_e, recortada = _tasas_semestre(medias, np.asarray(escenario.mult)[-1][sel, :j])
    tamano_b = TAMANO_COHORTE * peso
    tamano_e = tamano_b * entran_e / entran_b
    sig_b, sal_b, resto_b = _recorrer(h_b, tamano_b)
    sig_e, sal_e, resto_e = _recorrer(h_e, tamano_e)

    tasas = np.asarray(tasas, dtype=float)
    if tasas.shape[0] > 0:
        h_r, _ = _tasas_semestre(tasas[:, sel, :j], np.asarray(escenario.mult)[-1][sel, :j])
        sig_r, _, _ = _recorrer(h_r, tamano_e)
        p5, p95 = np.percentile(sig_r, [5, 95], axis=0)
        sig_r_prog = _siguen_programas(h_r, tamano_e) if montos_escenario is not None else None
    else:
        p5 = p95 = sig_e
        sig_r_prog = None

    tasa_b = np.einsum("n,njk->jk", peso, h_b[..., :4])
    tasa_e = np.einsum("n,njk->jk", peso, h_e[..., :4])
    n_riesgo = None if motor.n_riesgo is None else np.rint(np.asarray(motor.n_riesgo, dtype=float)[sel, :j].sum(0)).astype(np.int64)
    por_j, sat_palanca, palancas_ingreso = _palancas_por_j(esc, motor, sel, j, set(saturadas))
    saturada = sat_palanca | recortada.any(0)
    facultad = 0 if motor.fuente is None else sum(1 for i in sel if motor.fuente[i] == "facultad")

    filas = [FilaRadiografia(
        semestre=k + 1, n_riesgo=None if n_riesgo is None else int(n_riesgo[k]), pocos_casos=n_riesgo is not None and bool(n_riesgo[k] < UMBRAL_POCOS_CASOS),
        palancas=por_j[k], saturada=bool(saturada[k]), tasas_base=[float(v) for v in tasa_b[k]], tasas_escenario=[float(v) for v in tasa_e[k]],
        siguen_base=float(sig_b[k]), siguen_escenario=float(sig_e[k]), siguen_p5=float(p5[k]), siguen_p95=float(p95[k]),
        salidas_base=[float(v) for v in sal_b[k]], salidas_escenario=[float(v) for v in sal_e[k]]) for k in range(j)]

    def total(sal: np.ndarray, sig: np.ndarray) -> dict:
        return {"egresan": float(sal[:, 0].sum()), "salen_ucn": float(sal[:, 2:4].sum()), "cambian_programa": float(sal[:, 1].sum()),
                "semestres_matriculados": float(sig.sum())}

    tb, te = total(sal_b, sig_b), total(sal_e, sig_e)
    avisos = ["cambio_programa_sale_de_la_vista"]
    if facultad:
        avisos.append("tasas_de_facultad")
    if any(f.saturada for f in filas):
        avisos.append("palanca_saturada")
    if any(f.pocos_casos for f in filas):
        avisos.append("pocos_casos")
    ingresos = None
    if montos_base is not None and montos_escenario is not None:
        ajenos = any(motor.programas[i] in set(programas_con_montos_ajenos) for i in sel)
        ingresos = _ingresos(_siguen_programas(h_b, tamano_b), _siguen_programas(h_e, tamano_e), sig_r_prog, np.asarray(montos_base, dtype=float)[sel],
                             np.asarray(montos_escenario, dtype=float)[sel], sig_b, sig_e, ajenos, anio_montos)
    return ResultadoRadiografia(
        anio_referencia=int(str(motor.corte)[:4]) + esc.horizonte_anios, desenlaces=list(DESENLACES), tamano_cohorte_base=float(tamano_b.sum()),
        tamano_cohorte_escenario=float(tamano_e.sum()), ingresos_reales_base=float(entran_b.sum()), carreras=int(sel.size), carreras_facultad=int(facultad),
        duracion_nominal=float(motor.duracion_nominal[sel[0]]) if idx.size == 1 else None, filas=filas,
        totales=TotalesRadiografia(**{k: TotalRadiografia(base=tb[k], escenario=te[k]) for k in tb}),
        restan_base=float(resto_b), restan_escenario=float(resto_e), palancas_ingreso=palancas_ingreso, avisos=avisos,
        ingresos=ingresos)
