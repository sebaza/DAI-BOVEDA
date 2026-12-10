"""Orchestration of the DAI Quantum API: load a data version, validate and resolve the scenario, run base and scenario with the same seed
(common random numbers, one set of parameter draws), aggregate the view scope, widen the bands with the backtest, audit (fail closed) and build
the allow-listed response. In-memory caches per process (no shared infrastructure): engine runs by their inputs, results by their fingerprint
(audited at every delivery); engine runs are serialized by a process-wide lock.

Nothing here touches SQL directly: the mart goes through ``datos`` and the D131 vacancy steps through ``repository.simulador_vacantes``.
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import threading
from datetime import date
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, Tuple
from uuid import UUID

import numpy as np

from app.schemas import AuthUser
from app.services.simulador import repository as lectura
from app.services.simulador.quantum import datos, escenarios, radiografia, validacion
from app.services.simulador.quantum import finanzas as modulo_finanzas
from app.services.simulador.quantum.datos import CacheVersiones
from app.services.simulador.quantum.escenarios import EscenarioGuardado, NoEncontrado, huella, huella_d131
from app.services.simulador.quantum.motor import VERSION_MOTOR, Ajustes, agregar, proyectar, semestres_del_horizonte, sortear_tasas
from app.services.simulador.quantum.finanzas import AjustesFinanzas, Finanzas
from app.services.simulador.quantum.palancas import (
    _EFECTO, _UNIDADES, CONTABLES, RANGOS, Alcance, ErrorPalanca, Escenario, _indices, _tramo, limite_absoluto, resolver, validar)
from app.services.simulador.quantum.schemas import (
    Banda, BaseQuantum, CatalogoPrograma, FilaCohorte, FilaIngresoUnidad, Flujo, IngresoPagador, Metricas, OrigenValidado, PalancaDescriptor,
    PuertaValidacion, PuntoHistorico, PuntoOficial, ResultadoEjecucion, ResultadoFinanzas, Serie, SerieValidada, Validacion)

SERIES = ("matricula_activa", "ingresos", "traslados_entrantes", "egresos", "titulados", "cambio_programa", "eliminacion", "dejo_ucn")
FLUJOS = ("ingresos", "traslados_entrantes", "egresos", "cambio_programa", "eliminacion", "dejo_ucn")
HORIZONTES = [1, 3, 5, 10, 15]
UMBRAL_TITULACION = 0.80
SUFIJO_COPIA = " (copia)"
MAX_NOMBRE = 120

SUPUESTOS = [
    "Las tasas de egreso, cambio de programa y salida se estiman con los últimos cinco años cerrados y se suponen estables durante todo el horizonte.",
    "Las tasas de egreso dan más peso a los años recientes (vida media de 2 años) y dejan fuera el último periodo de la ventana, cuyo registro de egresos aún está incompleto.",
    "La matrícula activa de cada año corresponde al primer semestre (AAAA10) y sigue las definiciones de DAI Neural; no es la cifra oficial.",
    "Los ingresos de cada año repiten los de la última cohorte observada, salvo que una palanca los modifique.",
    "Los egresos anteriores al corte no se convierten en titulados, así que la titulación de los primeros años proyectados queda subestimada.",
    "El año de corte solo tiene su segundo semestre proyectado: sus flujos son de medio año. Los demás años suman sus dos semestres.",
]
SUPUESTO_VACANTES = "La curva de matrícula esperada por tramo de vacantes (D131) se supone estable después de 2027."
SUPUESTO_SOLO_MONTE_CARLO = ("El rango de titulados, ingresos y traslados entrantes es solo el de la simulación (Monte Carlo): esas series no se "
                             "validaron con años pasados. Los rangos de matrícula, egresos y salidas se comparan con años pasados y se "
                             "ensanchan cuando la simulación resultó demasiado estrecha.")
SUPUESTO_INGRESOS = ("El ingreso de cada año es la matrícula activa proyectada (primer semestre) por el monto anual facturado por estudiante de {anio}, "
                     "repartido por quién paga. Es monto facturado, no recaudado, en pesos de {anio} sin ajuste por inflación. El rango de ingresos "
                     "es solo el de la simulación (Monte Carlo): no se validó con años pasados.")
SUPUESTO_CONTABLE = "Las palancas de arancel, cobertura de gratuidad y becas propias son reglas contables: no cambian la matrícula ni los flujos."
SUPUESTO_EFECTO = ("El efecto de las palancas de retención, salida posterior y egreso oportuno es un supuesto del escenario: "
                   "no se midió una intervención equivalente.")


# ------------------------------------------------------------------------------------------------------ loading
def _vacantes(conn) -> Dict[str, List[dict]]:
    """D131 steps by program code (``{}`` when the mart of the simulator was not exported)."""
    doc = lectura.simulador_vacantes(conn)
    return {str(p["cod_programa"]): list(p.get("tramos") or []) for p in (doc or {}).get("programas", [])}


def _instantanea(esc: Escenario, vacantes: Mapping[str, List[dict]], motor) -> Dict[str, List[dict]]:
    """D131 steps the ``vacantes`` levers of ``esc`` use, by program (``{}`` without such levers); ``esc`` is assumed validated."""
    salida: Dict[str, List[dict]] = {}
    for lever in esc.palancas:
        if lever.tipo != "vacantes":
            continue
        for i in _indices(lever.alcance, motor, "palancas"):
            cod = motor.programas[i]
            tramo = _tramo(dict(vacantes), cod, lever.valor)
            if tramo is None:
                continue
            fila = {"delta": float(tramo["delta"]), "vacantes_sin_llenar": float(tramo.get("vacantes_sin_llenar") or 0.0)}
            if fila not in salida.setdefault(cod, []):
                salida[cod].append(fila)
    return {c: sorted(v, key=lambda t: t["delta"]) for c, v in sorted(salida.items())}


def _como_vacantes(instantanea: Optional[Mapping[str, Sequence[Any]]]) -> Optional[Dict[str, List[dict]]]:
    """A stored snapshot (``TramoD131`` models or dicts) in the shape of ``_vacantes``."""
    if instantanea is None:
        return None
    return {str(c): [t.model_dump() if hasattr(t, "model_dump") else dict(t) for t in tramos] for c, tramos in instantanea.items()}


def _mezcla(guardada: Optional[Mapping[str, List[dict]]], vivas: Mapping[str, List[dict]]) -> Dict[str, List[dict]]:
    """Live D131 steps overridden by the stored ones (same program and change of vacancies): an edit keeps the inputs of the steps it kept."""
    salida = {c: list(t) for c, t in vivas.items()}
    for cod, tramos in (guardada or {}).items():
        deltas = {float(t["delta"]) for t in tramos}
        salida[cod] = [t for t in salida.get(cod, []) if float(t.get("delta", np.nan)) not in deltas] + list(tramos)
    return salida


def _cargar(conn, version: Optional[str]) -> Tuple[str, str, datos.Paquete]:
    """``(version used, current version, package)``; ``VersionNoEncontrada`` when either does not exist."""
    vigente = datos.version_vigente(conn)
    usada = version or vigente
    return usada, vigente, datos.cargar(conn, usada)


# ------------------------------------------------------------------------------------------------------ bands
def _bandas(m: np.ndarray) -> List[Banda]:
    """Bands of a ``(R+1, A)`` array: row 0 is the expectation, rows 1.. the realizations."""
    esperado = m[0]
    if m.shape[0] > 1:
        p5, p50, p95 = np.percentile(m[1:], [5, 50, 95], axis=0)
    else:
        p5 = p50 = p95 = esperado
    return [Banda(esperado=float(e), p5=float(a), p50=float(b), p95=float(c)) for e, a, b, c in zip(esperado, p5, p50, p95)]


def _ensanchadas(m: np.ndarray, escala: Mapping[int, float], cobertura: Mapping[int, float]) -> Tuple[List[Banda], bool]:
    """Bands of one series widened where its UCN backtest coverage is below 80 % (projected years only); returns them and whether any was widened."""
    bandas = _bandas(m)
    if len(bandas) < 2 or not escala or not cobertura:
        return bandas, False
    ens = validacion.ensanchar(
        {"p5": np.array([b.p5 for b in bandas[1:]]), "p50": np.array([b.p50 for b in bandas[1:]]), "p95": np.array([b.p95 for b in bandas[1:]]),
         "cobertura": cobertura}, escala, m[0, 1:])
    for i, b in enumerate(bandas[1:]):
        bandas[i + 1] = Banda(esperado=b.esperado, p5=float(ens["p5"][i]), p50=b.p50, p95=float(ens["p95"][i]), extrapolado=bool(ens["extrapolado"][i]))
    return bandas, ens["rango"] == "ensanchado_backtest"


def _ambito(alcance: Alcance) -> str:
    """Backtest scope that matches the view: a single faculty or program has its own scale, anything else uses the UCN one."""
    if alcance.tipo == "facultad" and len(alcance.valores) == 1:
        return f"facultad:{alcance.valores[0]}"
    if alcance.tipo == "carreras" and len(alcance.valores) == 1:
        return f"programa:{alcance.valores[0]}"
    return validacion.UCN


# Backtest series whose error widens each served series (exits share the ``salidas`` measure); the other series are Monte Carlo only.
FUENTE_BACKTEST = {"matricula_activa": "matricula_activa", "egresos": "egresos", "cambio_programa": "salidas", "eliminacion": "salidas",
                   "dejo_ucn": "salidas"}
Medidas = Dict[str, Tuple[Dict[int, float], Dict[int, float]]]


def _medidas(bt: Mapping[str, Any], alcance: Alcance) -> Medidas:
    """``{served series: (relative scale by horizon, UCN coverage by horizon)}`` for the view scope (its own scale when the backtest measured it,
    else the UCN one). A backtest without per-series measures only widens the stock."""
    escalas = bt.get("escala_relativa_series") or {"matricula_activa": bt.get("escala_relativa") or {}}
    coberturas = bt.get("cobertura_ucn_series") or {"matricula_activa": bt.get("cobertura_ucn") or {}}
    salida: Medidas = {}
    for serie, fuente in FUENTE_BACKTEST.items():
        por_ambito = escalas.get(fuente) or {}
        escala = por_ambito.get(_ambito(alcance)) or por_ambito.get(validacion.UCN) or {}
        cobertura = coberturas.get(fuente) or {}
        if escala and cobertura:
            salida[serie] = ({int(h): float(v) for h, v in escala.items()}, {int(h): float(v) for h, v in cobertura.items()})
    return salida


# ------------------------------------------------------------------------------------------------------ run
def _titulacion_medible(proy, motor, idx: np.ndarray) -> bool:
    """Weighted share of egresses that get a title in the scope (weights: expected base egresses over the horizon) reaches 80 %."""
    peso = proy.egresos[0][:, idx].sum(0)
    prop = np.asarray(motor.prop_titulo)[idx]
    media = float(np.average(prop, weights=peso)) if peso.sum() > 0 else float(prop.mean())
    return media >= UMBRAL_TITULACION


def _serie(agg: Mapping[str, np.ndarray], medible: bool, medidas: Medidas) -> Tuple[Serie, Dict[str, str]]:
    """Bands of every series and, per series, ``ensanchado_backtest`` (widened with its own backtest error), ``monte_carlo`` (validated by the
    backtest, no widening needed) or ``solo_monte_carlo`` (not validated with past years)."""
    campos: Dict[str, Any] = {}
    rangos: Dict[str, str] = {}
    for nombre in SERIES:
        if nombre == "titulados" and not medible:
            campos[nombre] = None
            rangos[nombre] = "solo_monte_carlo"
        elif nombre in medidas:
            campos[nombre], ensanchada = _ensanchadas(agg[nombre], *medidas[nombre])
            rangos[nombre] = "ensanchado_backtest" if ensanchada else "monte_carlo"
        else:
            campos[nombre] = _bandas(agg[nombre])
            rangos[nombre] = "solo_monte_carlo"
    return Serie(**campos), rangos


def _diferencia(b: Mapping[str, np.ndarray], e: Mapping[str, np.ndarray], medible: bool) -> Serie:
    return Serie(**{n: (None if n == "titulados" and not medible else _bandas(e[n] - b[n])) for n in SERIES})


def _flujos(agg: Mapping[str, np.ndarray], stock_sem: np.ndarray, anios: Sequence[int]) -> List[Flujo]:
    """Expected flows of the projected years (Sankey). ``stock_sem`` is the expected stock of the scope carried into each semester (``S + 1``
    entries, the last one after the last semester). Year ``a`` covers semesters ``2a - 1`` (AAAA10) and ``2a`` (AAAA20; the last projected year
    too, so ``stock_sem`` has ``2 * len(anios)`` entries): ``previo`` is the stock carried into AAAA10 before the new cohort enters and
    ``siguen`` the stock after AAAA20, so ``previo + entries - exits = siguen`` and ``siguen`` of a year is ``previo`` of the next."""
    esperado = {n: agg[n][0] for n in FLUJOS}
    if len(stock_sem) != 2 * len(anios):
        raise ValueError(f"stock_sem must have {2 * len(anios)} entries (every projected year with both semesters), got {len(stock_sem)}")
    salida = []
    for a in range(1, len(anios)):
        salida.append(Flujo(anio=anios[a], previo=float(max(stock_sem[2 * a - 1], 0.0)), siguen=float(max(stock_sem[2 * a + 1], 0.0)),
                            **{n: float(esperado[n][a]) for n in FLUJOS}))
    return salida


def _cohortes(agg: Mapping[str, np.ndarray], cohortes_anios: Sequence[int], anios: Sequence[int], medible: bool) -> List[FilaCohorte]:
    """Expected actives, egresses and titles (``None`` when graduation is not measurable) of each entry cohort per year; ``None`` before the
    cohort enters. Cohorts with nothing in the horizon are left out."""
    def fila(nombre: str, c: int, anio_c: int) -> List[Optional[float]]:
        return [None if anio_c > y else float(v) for v, y in zip(agg[nombre][c], anios)]

    filas = []
    for c, anio_c in enumerate(cohortes_anios):
        activos, egresos = fila("cohortes_activos", c, anio_c), fila("cohortes_egresos", c, anio_c)
        titulados = fila("cohortes_titulados", c, anio_c) if medible else None
        if any(v for v in activos + egresos + (titulados or [])):
            filas.append(FilaCohorte(cohorte=int(anio_c), activos=activos, egresos=egresos, titulados=titulados))
    return filas


# ------------------------------------------------------------------------------------------------------ caches and the engine lock
class EjecucionCancelada(Exception):
    """The client went away before the run was delivered: nothing more is computed for it and nothing is audited."""


# One engine run at a time in the process: each run already spreads its realizations over ``QUANTUM_HILOS`` threads, so concurrent runs (fast
# edits, other users) would only fight for the same cores. Cache hits never take it.
_CANDADO = threading.Lock()
# Values are ``(owners, value)``: a hit counts only for the very objects it was computed from (a loaded data version is immutable and cached by
# ``datos.cargar``, so in production the same version is the same object; a reloaded or replaced package never reuses a stale entry).
_PROYECCIONES = CacheVersiones(3)  # (version, engine, S, R, seed, sha256 of the Ajustes) -> Proyeccion (~30 MB at UCN, H=10, R=500)
_TASAS = CacheVersiones(2)  # (version, R, seed) -> parameter draws shared by base and scenario (~25 MB at UCN, R=500)
_RESULTADOS = CacheVersiones(64)  # (huella, d131_vigente) -> ResultadoEjecucion (audited again at every delivery)


def limpiar_caches() -> None:
    for cache in (_PROYECCIONES, _TASAS, _RESULTADOS):
        cache.limpiar()


def _en_cache(cache: CacheVersiones, clave, *duenos):
    valor = cache.buscar(clave)
    if valor is not None and len(valor[0]) == len(duenos) and all(a is b for a, b in zip(valor[0], duenos)):
        return valor[1]
    return None


def _firma(ajustes: Ajustes) -> str:
    h = hashlib.sha256()
    for x in (ajustes.ingresos, ajustes.mult):
        x = np.ascontiguousarray(x, dtype=float)
        h.update(repr(x.shape).encode())
        h.update(x.tobytes())
    return h.hexdigest()


def _proyeccion(paquete: datos.Paquete, version: str, ajustes: Ajustes, esc: Escenario, cancelada: Callable[[], bool]):
    """Engine run of ``ajustes`` (cached); misses run under the process-wide lock and reuse the seed's parameter draws."""
    semestres, r, semilla = semestres_del_horizonte(esc.horizonte_anios), esc.realizaciones, esc.semilla
    clave = (version, VERSION_MOTOR, semestres, r, semilla, _firma(ajustes))
    proy = _en_cache(_PROYECCIONES, clave, paquete.motor)
    if proy is not None:
        return proy
    with _CANDADO:
        proy = _en_cache(_PROYECCIONES, clave, paquete.motor)  # computed meanwhile by the run this one waited for
        if proy is not None:
            return proy
        if cancelada():
            raise EjecucionCancelada()
        clave_tasas = (version, r, semilla)
        tasas = _en_cache(_TASAS, clave_tasas, paquete.motor)
        if tasas is None:
            tasas = sortear_tasas(paquete.motor, r, semilla)
            _TASAS.poner(clave_tasas, ((paquete.motor,), tasas))
        proy = proyectar(paquete.motor, ajustes, semestres, r, semilla, semestral="esperanza", tasas=tasas)
        _PROYECCIONES.poner(clave, ((paquete.motor,), proy))
    return proy


def _tasas_de_la_semilla(paquete: datos.Paquete, version: str, esc: Escenario) -> np.ndarray:
    """The parameter draws the run of ``esc`` used (cached by ``_proyeccion``); drawn again, bitwise the same, when the cache no longer holds them."""
    clave = (version, esc.realizaciones, esc.semilla)
    tasas = _en_cache(_TASAS, clave, paquete.motor)
    if tasas is None:
        with _CANDADO:
            tasas = sortear_tasas(paquete.motor, esc.realizaciones, esc.semilla)
            _TASAS.poner(clave, ((paquete.motor,), tasas))
    return tasas


def _nunca() -> bool:
    return False


# ------------------------------------------------------------------------------------------------------ run
def ejecutar(esc: Escenario, version: Optional[str], usuario: AuthUser, conn, escenario_id: Optional[UUID] = None, *,
             vacantes_d131: Optional[Mapping[str, List[dict]]] = None, d131_vigente: bool = False,
             cancelada: Callable[[], bool] = _nunca) -> ResultadoEjecucion:
    """Runs ``esc`` on ``version`` (``None``: the current one) with the D131 steps ``vacantes_d131`` (a saved snapshot; ``None``: the live
    mart; ``d131_vigente`` flags a saved scenario without snapshot that uses it). ``ErrorPalanca`` / ``VersionNoEncontrada`` before any work is
    done; ``AuditoriaFallida`` when the run could not be audited (nothing is returned then); ``EjecucionCancelada`` when ``cancelada()`` says
    the client is gone (checked before computing and before delivering; a cancelled run is not audited).

    The result is cached by its fingerprint (``huella``: scenario, data and engine versions, D131 inputs) and every delivery, cached or not,
    is audited. Engine runs are cached by their inputs, so a lever edit reuses the base projection and a change of view scope only aggregates."""
    usada, vigente, paquete = _cargar(conn, version)
    motor = paquete.motor
    vacantes = dict(vacantes_d131) if vacantes_d131 is not None else _vacantes(conn)
    ajustes, avisos_palancas = resolver(esc, motor, vacantes, paquete.ingresos_base)
    fin = datos.cargar_finanzas(conn, motor)
    modulo_finanzas.validar_finanzas(esc, motor, fin)
    d131 = huella_d131(_instantanea(esc, vacantes, motor))
    firma = huella(esc, usada, d131, fin.version if fin is not None else None)
    bt = validacion.cargar_backtest(usada, paquete)
    clave = (firma, bool(d131_vigente))
    resultado = _en_cache(_RESULTADOS, clave, paquete, bt, fin)
    if resultado is None:
        resultado = _calcular(esc, usada, paquete, bt, vacantes, ajustes, avisos_palancas, d131, d131_vigente, cancelada, fin)
        _RESULTADOS.poner(clave, ((paquete, bt, fin), resultado))
    if cancelada():
        raise EjecucionCancelada()
    resultado = resultado.model_copy(update={"version_vigente": usada == vigente})
    escenarios.get_repository().auditar(usuario.email, firma, usada, escenario_id)  # fail closed: raises before anything is returned
    return resultado


def _calcular(esc: Escenario, usada: str, paquete: datos.Paquete, bt: Mapping[str, Any], vacantes: Mapping[str, List[dict]], ajustes: Ajustes,
              avisos_palancas: Sequence[str], d131: str, d131_vigente: bool, cancelada: Callable[[], bool],
              fin: Optional[Finanzas] = None) -> ResultadoEjecucion:
    motor = paquete.motor
    ajustes_base, _ = resolver(esc.model_copy(update={"palancas": []}), motor, dict(vacantes), paquete.ingresos_base)
    proy_b = _proyeccion(paquete, usada, ajustes_base, esc, cancelada)
    proy_e = _proyeccion(paquete, usada, ajustes, esc, cancelada) if esc.palancas else proy_b

    idx = _indices(esc.alcance_vista, motor, "alcance_vista")
    agg_b, agg_e = agregar(proy_b, idx), agregar(proy_e, idx)
    medidas = _medidas(bt, esc.alcance_vista)
    medible = _titulacion_medible(proy_b, motor, idx)
    base, rangos_b = _serie(agg_b, medible, medidas)
    escenario, rangos_e = _serie(agg_e, medible, medidas)
    rangos = {n: "ensanchado_backtest" if "ensanchado_backtest" in (rangos_b[n], rangos_e[n]) else rangos_b[n] for n in SERIES}
    rango = "ensanchado_backtest" if "ensanchado_backtest" in rangos.values() else "monte_carlo"

    anios = list(proy_b.anios)
    por_anio: Dict[int, List[str]] = {}
    for periodo in proy_b.periodos:
        por_anio.setdefault(int(periodo[:4]), []).append(periodo)
    b0, e0 = agg_b["matricula_activa"][0], agg_e["matricula_activa"][0]
    pct = [float((e - b) / b * 100.0) if b else None for b, e in zip(b0, e0)]
    acumulado = {n: float((agg_e[n][0] - agg_b[n][0])[1:].sum()) for n in FLUJOS + (("titulados",) if medible else ())}

    avisos = ["matricula_no_oficial"]
    if not medible:
        avisos.append("titulacion_no_medible")
    if rango == "ensanchado_backtest":
        avisos.append("ensanchado_backtest")
    if any(b.extrapolado for serie in (base, escenario) for n in SERIES for b in (getattr(serie, n) or [])):
        avisos.append("extrapolado")
    avisos += [a for a in avisos_palancas if a not in avisos]
    finanzas = None
    montos_b = montos_e = None
    if fin is not None:
        montos_b, montos_e, _ = _montos(esc, motor, fin)
        finanzas, avisos_fin = _finanzas(esc, motor, paquete, fin, proy_b, proy_e, idx, anios)
        avisos += [a for a in avisos_fin if a not in avisos]
    codigos = {motor.programas[i] for i in idx}
    radiografia_ = radiografia.calcular(
        motor, ajustes_base, ajustes, idx, esc, _tasas_de_la_semilla(paquete, usada, esc),
        saturadas={a.split(":", 1)[1] for a in avisos_palancas if a.startswith("saturada:")} & codigos,
        montos_base=None if montos_b is None else montos_b[-1], montos_escenario=None if montos_e is None else montos_e[-1],
        anio_montos=fin.anio_base if fin is not None else 2024,
        programas_con_montos_ajenos=set() if fin is None else {a.split(":", 1)[1] for a in fin.avisos if a.startswith("finanzas_sin_datos:")})
    usa_vacantes = any(p.tipo == "vacantes" for p in esc.palancas)
    if d131_vigente and usa_vacantes:
        avisos.append("vacantes_d131_vigente")
    supuestos = list(SUPUESTOS) + [SUPUESTO_SOLO_MONTE_CARLO]
    if usa_vacantes:
        supuestos.append(SUPUESTO_VACANTES)
    if any(p.tipo in _EFECTO for p in esc.palancas):
        supuestos.append(SUPUESTO_EFECTO)
    if fin is not None:
        supuestos.append(SUPUESTO_INGRESOS.format(anio=fin.anio_base))
        if modulo_finanzas.usa_finanzas(esc):
            supuestos.append(SUPUESTO_CONTABLE)

    return ResultadoEjecucion(
        version_datos=usada, version_vigente=True, version_motor=VERSION_MOTOR, semilla=esc.semilla, realizaciones=esc.realizaciones,
        horizonte_anios=esc.horizonte_anios, anios=anios, base=base, escenario=escenario, diferencia=_diferencia(agg_b, agg_e, medible),
        diferencia_pct=pct, acumulado=acumulado, flujos=_flujos(agg_e, proy_e.semestral["stock"][0][:, idx].sum(-1), anios),
        cohortes=_cohortes(agg_e, proy_e.cohortes_anios, anios, medible), rango=rango, rangos=rangos, huella_d131=d131, titulacion_medible=medible,
        periodos_por_anio=[por_anio.get(a, []) for a in anios], avisos=avisos, supuestos=supuestos, aviso_validacion=validacion.aviso_validacion(bt),
        finanzas=finanzas, radiografia=radiografia_)


def _de_alcance(avisos: Sequence[str], codigos: set) -> List[str]:
    """Finance notices ``<code>:<program>`` of the programs of the view scope only."""
    return [a for a in avisos if a.split(":", 1)[-1] in codigos]


def _montos(esc: Escenario, motor, fin: Finanzas) -> Tuple[np.ndarray, np.ndarray, List[str]]:
    """Annual amount per student by payer ``(A, P, K)`` of the base (neutral accounting levers) and of the scenario, and the scenario's notices."""
    aj = modulo_finanzas.resolver_finanzas(esc, motor)
    montos_b, _ = modulo_finanzas.montos_por_estudiante(fin, AjustesFinanzas.neutro(*aj.arancel_pct.shape))
    montos_e, avisos_e = modulo_finanzas.montos_por_estudiante(fin, aj)
    return montos_b, montos_e, avisos_e


def _finanzas(esc: Escenario, motor, paquete: datos.Paquete, fin: Finanzas, proy_b, proy_e, idx: np.ndarray,
              anios: Sequence[int]) -> Tuple[ResultadoFinanzas, List[str]]:
    """Revenue of base and scenario over the view scope: the stock of every realization times the amount per student of each payer. The accounting
    levers change the amounts, never the stock (``proy_e`` already is the stock of the scenario). Bands come from the per-realization totals."""
    idx = np.unique(np.asarray(idx, dtype=np.int64))
    montos_b, montos_e, avisos_e = _montos(esc, motor, fin)
    k = fin.n_ingreso
    mat_b, mat_e = proy_b.matricula_activa[..., idx], proy_e.matricula_activa[..., idx]
    total_b = (mat_b * montos_b[:, idx, :k].sum(-1)[None]).sum(-1)  # (R+1, A)
    total_e = (mat_e * montos_e[:, idx, :k].sum(-1)[None]).sum(-1)
    esp_b = modulo_finanzas.ingresos(mat_b[:1], montos_b[:, idx])[0]  # (A, |idx|, K): expectation row only
    esp_e = modulo_finanzas.ingresos(mat_e[:1], montos_e[:, idx])[0]

    por_pagador = [IngresoPagador(pagador=pg, etiqueta=modulo_finanzas.ETIQUETAS[pg], tipo="ingreso" if i < k else "no_percibido",
                                  base=[float(v) for v in esp_b[:, :, i].sum(-1)], escenario=[float(v) for v in esp_e[:, :, i].sum(-1)])
                   for i, pg in enumerate(fin.pagadores)]
    nombres = {c["cod_programa"]: c.get("nombre") for c in paquete.catalogo}
    carreras = [FilaIngresoUnidad(tipo="carrera", codigo=motor.programas[i], nombre=str(nombres.get(motor.programas[i]) or motor.programas[i]),
                                  facultad=motor.facultad[i], base=float(esp_b[-1, pos, :k].sum()), escenario=float(esp_e[-1, pos, :k].sum()))
                for pos, i in enumerate(idx)]
    facultades = []
    for fac in sorted({c.facultad for c in carreras}):
        propias = [c for c in carreras if c.facultad == fac]
        facultades.append(FilaIngresoUnidad(tipo="facultad", codigo=fac, nombre=fac, facultad=fac, base=sum(c.base for c in propias),
                                            escenario=sum(c.escenario for c in propias)))
    alumnos = np.zeros(len(motor.programas)) if fin.n is None else np.asarray(fin.n, dtype=float)
    conciliacion = {"total_fuente_anio_base": float(sum(float(fin.totales_fuente.get(pg) or 0.0) for pg in fin.pagadores[:k])),
                    "total_reconstruido_anio_base": float((alumnos[:, None] * montos_b[0, :, :k]).sum())}
    codigos = {motor.programas[i] for i in idx}
    # Only programs with projected students (expectation, base, any year) count as "in force": a closed program has no revenue, so the faculty/UCN
    # fallback changes nothing for it and flagging it would only add noise.
    vigentes = {motor.programas[i] for pos, i in enumerate(idx) if float(mat_b[0, :, pos].max()) > 0.0}
    sin_datos = {a.split(":", 1)[1] for a in fin.avisos if a.startswith("finanzas_sin_datos:")} & vigentes
    total_ultimo = sum(c.base for c in carreras)
    peso_ajenos = sum(c.base for c in carreras if c.codigo in sin_datos) / total_ultimo if sin_datos and total_ultimo > 0 else None
    avisos_alcance = [a for a in list(fin.avisos) + avisos_e if not a.startswith("finanzas_sin_datos:") or a.split(":", 1)[1] in vigentes]
    resultado = ResultadoFinanzas(
        version_finanzas=fin.version, anio_base=fin.anio_base, nota=f"Monto facturado, no recaudado. Pesos de {fin.anio_base} sin ajuste por inflación.",
        ingreso_base=_bandas(total_b), ingreso_escenario=_bandas(total_e), ingreso_diferencia=_bandas(total_e - total_b),
        no_percibido_base=[float(v) for v in esp_b[:, :, k:].sum((1, 2))], no_percibido_escenario=[float(v) for v in esp_e[:, :, k:].sum((1, 2))],
        por_pagador=por_pagador, unidades=facultades + sorted(carreras, key=lambda c: (c.facultad, c.codigo)), conciliacion=conciliacion,
        peso_montos_ajenos=peso_ajenos)
    return resultado, _de_alcance(avisos_alcance, codigos)


# ------------------------------------------------------------------------------------------------------ saved scenarios
def _guardado(id: UUID, usuario: AuthUser) -> EscenarioGuardado:
    g = escenarios.get_repository().obtener(id, usuario.email, usuario.is_admin)
    if g is None:
        raise NoEncontrado("El escenario no existe.")
    return g


def guardar(esc: Escenario, usuario: AuthUser, conn) -> EscenarioGuardado:
    """Saves ``esc`` on the current data version after validating it, with a snapshot of the D131 steps its vacancy levers use."""
    version, _, paquete = _cargar(conn, None)
    vivas = _vacantes(conn)
    validar(esc, paquete.motor, vivas, paquete.ingresos_base)
    modulo_finanzas.validar_finanzas(esc, paquete.motor, datos.cargar_finanzas(conn, paquete.motor))
    return escenarios.get_repository().crear(esc, usuario.email, version, VERSION_MOTOR, vacantes_d131=_instantanea(esc, vivas, paquete.motor))


def actualizar(id: UUID, esc: Escenario, usuario: AuthUser, conn) -> EscenarioGuardado:
    """Edits a scenario; it keeps its stored data and engine versions, so it is validated against that data version. The D131 snapshot keeps the
    stored steps still in use and takes new ones from the live mart."""
    g = _guardado(id, usuario)
    paquete = datos.cargar(conn, g.version_datos)
    motor = paquete.motor
    vacantes = _mezcla(_como_vacantes(g.vacantes_d131), _vacantes(conn))
    validar(esc, motor, vacantes, paquete.ingresos_base)
    modulo_finanzas.validar_finanzas(esc, motor, datos.cargar_finanzas(conn, motor))
    return escenarios.get_repository().actualizar(id, esc, usuario.email, usuario.is_admin, vacantes_d131=_instantanea(esc, vacantes, motor))


def duplicar(id: UUID, usuario: AuthUser, conn) -> EscenarioGuardado:
    """Copy owned by the caller, on the CURRENT data and engine versions, linked to its origin; it keeps the D131 snapshot of the origin (a copy
    of a scenario saved without one takes it from the live mart when it can)."""
    g = _guardado(id, usuario)
    vigente = datos.version_vigente(conn)
    nombre = g.escenario.nombre[: MAX_NOMBRE - len(SUFIJO_COPIA)] + SUFIJO_COPIA
    instantanea = _como_vacantes(g.vacantes_d131)
    if instantanea is None:
        try:
            instantanea = _instantanea(g.escenario, _vacantes(conn), datos.cargar(conn, vigente).motor)
        except ErrorPalanca:
            instantanea = None  # a program of the origin no longer exists: the copy stays without snapshot
    return escenarios.get_repository().crear(g.escenario.model_copy(update={"nombre": nombre}), usuario.email, vigente, VERSION_MOTOR, origen_id=id,
                                             vacantes_d131=instantanea)


def ejecutar_guardado(id: UUID, usuario: AuthUser, conn, cancelada: Callable[[], bool] = _nunca) -> Tuple[EscenarioGuardado, ResultadoEjecucion]:
    """Runs a saved scenario on its OWN stored data version (``version_vigente`` of the result tells whether that is still the current one) and
    its own D131 snapshot (the live mart, with an aviso, for a scenario saved without one)."""
    g = _guardado(id, usuario)
    instantanea = _como_vacantes(g.vacantes_d131)
    return g, ejecutar(g.escenario, g.version_datos, usuario, conn, escenario_id=id, vacantes_d131=instantanea, d131_vigente=instantanea is None,
                       cancelada=cancelada)


# ------------------------------------------------------------------------------------------------------ exports
def exportar_json(g: EscenarioGuardado, r: ResultadoEjecucion) -> str:
    """Reproducible document: same scenario, versions and seed give the same bytes (no execution date, no ``version_vigente``: it changes when a newer version is published)."""
    doc = {"escenario": g.escenario.model_dump(mode="json"), "versiones": {"datos": r.version_datos, "motor": r.version_motor},
           "semilla": r.semilla, "vacantes_d131": _como_vacantes(g.vacantes_d131), "resultado": r.model_dump(mode="json", exclude={"version_vigente"})}
    return json.dumps(doc, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def _linea(texto: str) -> str:
    return " ".join(str(texto).split())


def exportar_csv(g: EscenarioGuardado, r: ResultadoEjecucion, hoy: Optional[date] = None) -> str:
    salida = io.StringIO()
    for linea in (f"escenario: {_linea(g.escenario.nombre)}", f"version_datos: {r.version_datos}", f"version_motor: {r.version_motor}",
                  f"semilla: {r.semilla}", f"realizaciones: {r.realizaciones}", f"huella_d131: {r.huella_d131}",
                  f"fecha_ejecucion: {(hoy or date.today()).isoformat()}"):
        salida.write(f"# {linea}\n")
    w = csv.writer(salida, lineterminator="\n")
    w.writerow(["anio", "indicador", "base_esperado", "base_p5", "base_p95", "escenario_esperado", "escenario_p5", "escenario_p95", "diferencia",
                "rango", "periodos"])
    for n in SERIES:
        b, e, d = getattr(r.base, n), getattr(r.escenario, n), getattr(r.diferencia, n)
        if b is None:
            continue
        for i, anio in enumerate(r.anios):
            # the stock is measured at AAAA10; a flow covers the projected semesters of its year (half a year only for the cut year)
            periodos = f"{anio}10" if n == "matricula_activa" else "+".join(r.periodos_por_anio[i])
            w.writerow([anio, n, b[i].esperado, b[i].p5, b[i].p95, e[i].esperado, e[i].p5, e[i].p95, d[i].esperado, r.rangos.get(n, ""), periodos])
    f = r.finanzas
    if f is not None:  # revenue: billed, in pesos of ``anio_base``, stock at AAAA10 times the annual amount per student
        for i, anio in enumerate(r.anios):
            b, e, d = f.ingreso_base[i], f.ingreso_escenario[i], f.ingreso_diferencia[i]
            w.writerow([anio, "ingreso_arancel", b.esperado, b.p5, b.p95, e.esperado, e.p5, e.p95, d.esperado, f.rango, f"{anio}10"])
        for pg in f.por_pagador:
            for i, anio in enumerate(r.anios):
                w.writerow([anio, f"{'ingreso' if pg.tipo == 'ingreso' else 'no_percibido'}_{pg.pagador}", pg.base[i], "", "", pg.escenario[i], "", "",
                            pg.escenario[i] - pg.base[i], f.rango, f"{anio}10"])
    return salida.getvalue()


# ------------------------------------------------------------------------------------------------------ base and validation
def _agregado_anual(series: Mapping[str, Sequence[Mapping[str, Any]]], cods: Sequence[str], desde: int, campos: Sequence[str]) -> List[dict]:
    por_anio: Dict[int, Dict[str, float]] = {}
    for c in cods:
        for fila in series.get(c) or []:
            if int(fila["anio"]) < desde:
                continue
            acum = por_anio.setdefault(int(fila["anio"]), {})
            for k in campos:
                if fila.get(k) is not None:
                    acum[k] = acum.get(k, 0.0) + float(fila[k])
    return [{"anio": a, **v} for a, v in sorted(por_anio.items())]


def base(conn, tipo: str, valor: str) -> BaseQuantum:
    """Catalogue, levers, history and official figures of the data version in force, for the scope ``tipo`` / ``valor`` (comma-separated)."""
    version, _, p = _cargar(conn, None)
    fin = datos.cargar_finanzas(conn, p.motor)
    alcance = Alcance(tipo=tipo, valores=[v.strip() for v in valor.split(",") if v.strip()])  # type: ignore[arg-type]
    idx = _indices(alcance, p.motor, "alcance")
    cods = [p.motor.programas[i] for i in idx]
    vacantes = _vacantes(conn)
    pasos = {c: sorted(float(t["delta"]) for t in vacantes[c]) for c in cods if vacantes.get(c)}
    tope, _ = limite_absoluto(idx, p.ingresos_base)
    con_ingresos = int((np.asarray(p.ingresos_base)[idx] > 0).sum())
    palancas = [PalancaDescriptor(tipo=t, unidades=list(u), minimo=RANGOS.get(t, (None, None))[0], maximo=RANGOS.get(t, (None, None))[1],
                                  supuesto_efecto=t in _EFECTO, pasos=pasos if t == "vacantes" else None,
                                  carreras=con_ingresos if t == "matricula_nueva" else len(idx),
                                  absoluto_maximo=tope if t == "matricula_nueva" else None)
               for t, u in _UNIDADES.items() if fin is not None or t not in CONTABLES]
    historico = [PuntoHistorico(**f) for f in _agregado_anual(p.serie, cods, p.historico_desde, list(PuntoHistorico.model_fields)[1:])]
    oficial = []
    for a in sorted({int(f["anio"]) for c in cods for f in p.oficial.get(c) or [] if int(f["anio"]) >= p.historico_desde}):
        cifras = [float(f["matricula_oficial"]) for c in cods for f in p.oficial.get(c) or [] if int(f["anio"]) == a]
        oficial.append(PuntoOficial(anio=a, matricula_oficial=sum(cifras), programas=len(cifras)))
    pesos = {c: float(p.motor.stock[i].sum()) for i, c in zip(idx, cods)}
    con_dato = [c for c in cods if c in p.interrupcion and pesos[c] > 0]
    interrupcion = float(np.average([p.interrupcion[c] for c in con_dato], weights=[pesos[c] for c in con_dato])) if con_dato else None
    catalogo = [CatalogoPrograma(**{k: f.get(k) for k in CatalogoPrograma.model_fields}) for f in p.catalogo]
    return BaseQuantum(version_datos=version, catalogo=catalogo, palancas=palancas, historico=historico, oficial=oficial,
                       interrupcion_pct=interrupcion, horizontes=list(HORIZONTES), finanzas_disponible=fin is not None)


def _metricas(m: Optional[Mapping[str, Any]]) -> Optional[Metricas]:
    return None if m is None else Metricas(**{k: m.get(k) for k in Metricas.model_fields})


def validacion_vigente(conn) -> Validacion:
    """Backtest of the current data version, UCN scope only (cached per version by ``validacion.cargar_backtest``)."""
    version, _, paquete = _cargar(conn, None)
    bt = validacion.cargar_backtest(version, paquete)
    origenes = []
    for o in bt.get("origenes") or []:
        series = {s: SerieValidada(**{**{k: m.get(k) for k in ("anios", "observado", "esperado", "p5", "p50", "p95", "persistencia", "tendencia")},
                                      "motor": _metricas(m["motor"]), "base_persistencia": _metricas(m.get("base_persistencia")),
                                      "base_tendencia": _metricas(m.get("base_tendencia"))})
                  for s, m in o["ambitos"][validacion.UCN].items()}
        origenes.append(OrigenValidado(origen=o["origen"], poblacion_truncada=o["poblacion_truncada"], ventana_corta=o["ventana_corta"],
                                       horizontes=o["horizontes"], ucn=series))
    gate = bt.get("gate") or {}
    return Validacion(
        version_datos=version, aviso_validacion=validacion.aviso_validacion(bt), gana_a_persistencia=bt.get("gana_a_persistencia"),
        gate=PuertaValidacion(origen=str(gate.get("origen", "")), gana=gate.get("gana"), series=gate.get("series") or {}),
        cobertura_ucn=bt.get("cobertura_ucn") or {}, cobertura_ucn_ensanchada=bt.get("cobertura_ucn_ensanchada") or {},
        escala_relativa_ucn=(bt.get("escala_relativa") or {}).get(validacion.UCN) or {}, origenes=origenes)
