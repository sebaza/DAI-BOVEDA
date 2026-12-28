"""DB-free core of DAI Quantum: pure functions over an ``Insumos`` container (data version, package, D131 vacancy steps, finance document and
backtest). Nothing here imports SQLAlchemy, the settings, the auth schemas or the repository, so the very same module runs in the browser
(Pyodide, numpy + pydantic only) and in the API (``servicio`` loads the ``Insumos`` from the database and delegates here).

``ejecutar`` runs base and scenario with the same seed (common random numbers, one set of parameter draws), aggregates the view scope, widens
the bands with the backtest and builds the allow-listed response. In-memory caches per process: engine runs by their inputs, results by their
fingerprint; engine runs are serialized by a process-wide lock. Audit, SQL and the saved scenarios stay in ``servicio``.
"""
from __future__ import annotations

import csv
import hashlib
import io
import json
import threading
from dataclasses import dataclass, replace
from datetime import date
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, Tuple, get_args

import numpy as np

from app.services.simulador.quantum import datos, historia as modulo_historia, mezcla, radiografia, validacion as modulo_validacion
from app.services.simulador.quantum import costos as modulo_costos
from app.services.simulador.quantum import salud as modulo_salud
from app.services.simulador.quantum import finanzas as modulo_finanzas
from app.services.simulador.quantum.datos import CacheVersiones
from app.services.simulador.quantum.costos import Costos
from app.services.simulador.quantum.finanzas import AjustesFinanzas, Finanzas
from app.services.simulador.quantum.identidad import huella, huella_d131
from app.services.simulador.quantum.motor import VERSION_MOTOR, Ajustes, agregar, proyectar, semestres_del_horizonte, sortear_tasas
from app.services.simulador.quantum.palancas import (
    _EFECTO, _anios_proyectados, _UNIDADES, CON_AFECTA, CON_SUPUESTO, CONTABLES, CONTABLES_COSTO, CONTABLES_INGRESO, CONTABLES_INSTITUCION, RANGOS, Alcance, TipoPalanca, ErrorPalanca, Escenario, Palanca, _con_tramo, _indices, _tramo,
    limite_absoluto, metrica_base, parte_eliminacion, resolver, titulacion_base, validar)
from app.services.simulador.quantum.schemas import (
    Banda, BaseQuantum, CarreraCampus, CatalogoPrograma, ComponenteCosto, ContribucionVariable, FilaCohorte, FilaIngresoUnidad, FilaMargenUnidad, Flujo, HistoricoPalanca, IngresoPagador,
    DocentesCampus, FilaDocentes, InfoCostosCampus, Metricas, OrigenValidado, PalancaDescriptor, ReferenciaCrecimiento, UnidadCampus,
    FilaBarrido, GrupoBarrido, PuertaValidacion, PuntoHistorico, PuntoOficial, ResultadoBarrido, ResultadoCampus, ResultadoEjecucion, ResultadoFinanzas, ResultadoMargen, ResultadoSalud,
    Serie, SerieValidada,
    SolicitudBarrido, Validacion)


# Reference with intake growth (D149): total growth of the yearly intake, reached in ``ANIO_CRECIMIENTO`` and linear from the first projected year.
PCT_CRECIMIENTO = 8.0
ANIO_CRECIMIENTO = 2041

SERIES = ("matricula_activa", "ingresos", "traslados_entrantes", "egresos", "titulados", "cambio_programa", "eliminacion", "dejo_ucn")
FLUJOS = ("ingresos", "traslados_entrantes", "egresos", "cambio_programa", "eliminacion", "dejo_ucn")
HORIZONTES = [1, 3, 5, 10, 15]
UMBRAL_TITULACION = 0.80
MOTIVO_TITULACION = ("Los titulados no se pueden medir en este alcance (menos del 80 % de los egresados enlaza con un título): "
                     "la variable de titulación no se puede aplicar.")

SUPUESTOS = [
    "Las tasas de egreso, cambio de programa y salida se estiman con los últimos cinco años cerrados y se suponen estables durante todo el horizonte.",
    "Las tasas de egreso dan más peso a los años recientes (vida media de 2 años) y dejan fuera el último periodo de la ventana, cuyo registro de egresos aún está incompleto.",
    "La matrícula activa de cada año cuenta a las personas matriculadas en el primer semestre (AAAA10), incluidas las que ya egresaron y siguen matriculadas, y no cuenta las interrupciones; se supone que esas proporciones siguen como en los tres últimos años. No es la cifra oficial.",
    "Los ingresos de cada año repiten los de la última cohorte observada, salvo que una variable los modifique: la base no proyecta crecimiento de ingresos y la referencia con crecimiento es solo una ilustración.",
    "Los egresos anteriores al corte no se convierten en titulados, así que la titulación de los primeros años proyectados queda subestimada.",
    "Una carrera nueva, sin datos hasta su plazo de egreso, usa desde ahí las tasas de las carreras con historia de su facultad (o de igual duración en la UCN).",
    "El año de corte solo tiene su segundo semestre proyectado: sus flujos son de medio año. Los demás años suman sus dos semestres.",
]
SUPUESTO_VACANTES = "La curva de matrícula esperada por tramo de vacantes (D131) se supone estable después de 2027."
SUPUESTO_TRAYECTORIA_VACANTES = ("Quienes entran por vacantes adicionales siguen la trayectoria que D131 predice para ellos (postulantes de la lista de "
                                 "espera, admisión 2026); su validación es débil: ninguna carrera llega a 30 personas en ese grupo.")
SUPUESTO_SOLO_MONTE_CARLO = ("El rango de titulados, ingresos y traslados entrantes es solo el de la simulación (Monte Carlo): esas series no se "
                             "validaron con años pasados. Los rangos de matrícula, egresos y salidas se comparan con años pasados y se "
                             "ensanchan cuando la simulación resultó demasiado estrecha.")
SUPUESTO_INGRESOS = ("El ingreso de cada año es la matrícula activa proyectada (primer semestre) por el monto anual facturado por estudiante de {anio}, "
                     "repartido por quién paga. Es monto facturado, no recaudado, en pesos de {anio} sin ajuste por inflación. El rango de ingresos "
                     "es solo el de la simulación (Monte Carlo): no se validó con años pasados.")
SUPUESTO_CONTABLE = "Las variables de arancel, cobertura de gratuidad y becas propias son reglas contables: no cambian la matrícula ni los flujos."
SUPUESTO_CONTABLE_COSTO = ("Las variables de planta académica y honorarios por hora son reglas contables del costo: no cambian la matrícula ni los flujos. "
                           "El costo directo se reparte según los ramos que toma cada carrera y solo los honorarios siguen a la matrícula.")
SUPUESTO_SALUD = ("La salud financiera de toda la UCN usa los montos de la planilla «Análisis de Ingresos y Costos» del año de referencia, en pesos de ese año "
                  "sin inflación: el arancel se ajusta para que ese año coincida con la planilla y el AFD, el FBD, el postgrado y los costos centrales "
                  "se mantienen constantes salvo que una variable los mueva. Ni el AFD ni el FBD responden a la matrícula del modelo.")
SUPUESTO_EFECTO = ("El efecto de las variables de retención, salida posterior, egreso oportuno y titulación es un supuesto del escenario: "
                   "no se midió una intervención equivalente.")



# ------------------------------------------------------------------------------------------------------ D131 snapshots
def _instantanea(esc: Escenario, vacantes: Mapping[str, List[dict]], motor) -> Dict[str, List[dict]]:
    """D131 steps the ``vacantes`` levers of ``esc`` use, by program (``{}`` without such levers); ``esc`` is assumed validated. A step keeps its
    curve (``mezcla.compactar``: ``n`` and the yearly outcomes) when it has one: the run of a saved scenario needs it (D138)."""
    salida: Dict[str, List[dict]] = {}
    for lever in esc.palancas:
        if lever.tipo != "vacantes":
            continue
        for i in _indices(lever.alcance, motor, "palancas"):
            cod = motor.programas[i]
            tramo = _tramo(dict(vacantes), cod, lever.valor)
            if tramo is None:
                continue
            fila = {"delta": float(tramo["delta"]), "vacantes_sin_llenar": float(tramo.get("vacantes_sin_llenar") or 0.0),
                    **(mezcla.acumulado(vacantes.get(cod), lever.valor) or {})}
            if fila not in salida.setdefault(cod, []):
                salida[cod].append(fila)
    return {c: sorted(v, key=lambda t: t["delta"]) for c, v in sorted(salida.items())}


def _como_vacantes(instantanea: Optional[Mapping[str, Sequence[Any]]]) -> Optional[Dict[str, List[dict]]]:
    """A stored snapshot (``TramoD131`` models or dicts) in the shape of ``_vacantes``."""
    if instantanea is None:
        return None
    return {str(c): [t.model_dump() if hasattr(t, "model_dump") else dict(t) for t in tramos] for c, tramos in instantanea.items()}


# ------------------------------------------------------------------------------------------------------ inputs
@dataclass(frozen=True, eq=False)
class Insumos:
    """Everything one run needs, already loaded: ``version_datos`` of the package, the ``paquete``, the D131 vacancy steps by program code
    (``{}`` when the mart of the simulator was not exported), the finance document aligned to the programs (``None`` without finance data) and
    the backtest of the package (``validacion.cargar_backtest``) and, optionally, the cost document. ``bt`` may be ``None`` only for ``base`` (which does not read it); ``ejecutar``
    and ``validacion`` need it."""

    version_datos: str
    paquete: datos.Paquete
    vacantes: Dict[str, List[dict]]
    fin: Optional[Finanzas]
    bt: Optional[dict]
    # Direct teaching cost aligned to the programs (``None`` without a cost document).
    costos: Optional[Costos] = None

    def backtest(self) -> dict:
        if self.bt is None:
            raise ValueError("these inputs carry no backtest")
        return self.bt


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
    ens = modulo_validacion.ensanchar(
        {"p5": np.array([b.p5 for b in bandas[1:]]), "p50": np.array([b.p50 for b in bandas[1:]]), "p95": np.array([b.p95 for b in bandas[1:]]),
         "cobertura": cobertura}, escala, m[0, 1:])
    for i, b in enumerate(bandas[1:]):
        bandas[i + 1] = Banda(esperado=b.esperado, p5=float(ens["p5"][i]), p50=b.p50, p95=float(ens["p95"][i]), extrapolado=bool(ens["extrapolado"][i]))
    return bandas, ens["rango"] == "ensanchado_backtest"


def _banda_ucn(proy, bt: Mapping[str, Any]) -> modulo_salud.BandaMatricula:
    """``(expected, p5, p95)`` by year of the active enrolment of the WHOLE UCN, widened with the backtest exactly as the served series are."""
    m = proy.matricula_activa.sum(-1)  # (R + 1, A)
    medidas = _medidas(bt, Alcance(tipo="ucn", valores=[]))
    bandas = _ensanchadas(m, *medidas["matricula_activa"])[0] if "matricula_activa" in medidas else _bandas(m)
    return tuple(np.array([getattr(b, c) for b in bandas]) for c in ("esperado", "p5", "p95"))  # type: ignore[return-value]


def _ambito(alcance: Alcance) -> str:
    """Backtest scope that matches the view: a single faculty or program has its own scale, anything else uses the UCN one."""
    if alcance.tipo == "facultad" and len(alcance.valores) == 1:
        return f"facultad:{alcance.valores[0]}"
    if alcance.tipo == "carreras" and len(alcance.valores) == 1:
        return f"programa:{alcance.valores[0]}"
    return modulo_validacion.UCN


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
        escala = por_ambito.get(_ambito(alcance)) or por_ambito.get(modulo_validacion.UCN) or {}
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
    for x in (ajustes.ingresos, ajustes.mult) + (() if ajustes.titulacion is None else (ajustes.titulacion,)):
        x = np.ascontiguousarray(x, dtype=float)
        h.update(repr(x.shape).encode())
        h.update(x.tobytes())
    return h.hexdigest()


def _proyeccion(paquete: datos.Paquete, version: str, ajustes: Ajustes, esc: Escenario, cancelada: Callable[[], bool], *, guardar: bool = True):
    """Engine run of ``ajustes`` (cached); misses run under the process-wide lock and reuse the seed's parameter draws. ``guardar=False`` (the
    sweep's one-off group runs) neither reads nor fills the projection cache, so dozens of them do not push the base out of it."""
    semestres, r, semilla = semestres_del_horizonte(esc.horizonte_anios), esc.realizaciones, esc.semilla
    clave = (version, VERSION_MOTOR, semestres, r, semilla, _firma(ajustes))
    proy = _en_cache(_PROYECCIONES, clave, paquete.motor) if guardar else None
    if proy is not None:
        return proy
    with _CANDADO:
        proy = _en_cache(_PROYECCIONES, clave, paquete.motor) if guardar else None  # computed meanwhile by the run this one waited for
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
        if guardar:
            _PROYECCIONES.poner(clave, ((paquete.motor,), proy))
    return proy


def _referencia_crecimiento(paquete: datos.Paquete, ajustes_base: Ajustes, esc: Escenario, idx: np.ndarray, cancelada: Callable[[], bool]
                            ) -> Optional[ReferenciaCrecimiento]:
    """Expected enrolment and entrants of the view scope when the base intake of each projected year ``y`` is multiplied by
    ``1 + PCT_CRECIMIENTO % * (y - cut) / (ANIO_CRECIMIENTO - cut)`` (flat after ``ANIO_CRECIMIENTO``): the same expected row as the ``matricula_nueva``
    lever (gradual up to that year), but fixed (no levers, whatever the horizon) and without bands. Zero realizations: deterministic and cheap, so it
    is neither cached nor kept in ``_PROYECCIONES``. ``None`` when the scope has no base entrants."""
    if not np.asarray(paquete.ingresos_base, dtype=float)[idx].sum() > 0:
        return None
    anios = _anios_proyectados(paquete.motor, esc)
    corte, tramo = anios[0] - 1, max(ANIO_CRECIMIENTO - anios[0] + 1, 1)
    factor = np.array([1.0] + [1.0 + PCT_CRECIMIENTO / 100.0 * min(y - corte, tramo) / tramo for y in anios])
    ajustes = replace(ajustes_base, ingresos=np.asarray(ajustes_base.ingresos, dtype=float) * factor[:, None])
    with _CANDADO:
        if cancelada():
            raise EjecucionCancelada()
        proy = proyectar(paquete.motor, ajustes, semestres_del_horizonte(esc.horizonte_anios), 0, esc.semilla, semestral=False)
    agg = agregar(proy, idx)
    return ReferenciaCrecimiento(pct=PCT_CRECIMIENTO, desde=corte, hasta=ANIO_CRECIMIENTO, ingresos=[float(v) for v in agg["ingresos"][0]],
                                 matricula_activa=[float(v) for v in agg["matricula_activa"][0]])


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
def ejecutar(insumos: Insumos, esc: Escenario, *, vacantes_d131: Optional[Mapping[str, List[dict]]] = None, d131_vigente: bool = False,
             cancelada: Callable[[], bool] = _nunca) -> ResultadoEjecucion:
    """Runs ``esc`` on ``insumos`` with the D131 steps ``vacantes_d131`` (a saved snapshot; ``None``: ``insumos.vacantes``; ``d131_vigente`` flags
    a saved scenario without snapshot that uses the live ones). ``ErrorPalanca`` before any work is done; ``EjecucionCancelada`` when
    ``cancelada()`` says the client is gone (checked before computing and before returning).

    The result is cached by its fingerprint (``huella``: scenario, data and engine versions, D131 inputs, finance version) and the very objects
    it was computed from. Engine runs are cached by their inputs, so a lever edit reuses the base projection and a change of view scope only
    aggregates. ``version_vigente`` is always ``True`` here: the caller that knows the current version overrides it."""
    usada, paquete, fin, bt, costos = insumos.version_datos, insumos.paquete, insumos.fin, insumos.backtest(), insumos.costos
    motor = paquete.motor
    vacantes = dict(vacantes_d131) if vacantes_d131 is not None else dict(insumos.vacantes)
    ajustes, avisos_palancas = resolver(esc, motor, vacantes, paquete.ingresos_base, historia=paquete.historia)
    modulo_finanzas.validar_finanzas(esc, motor, fin, costos)
    d131 = huella_d131(_instantanea(esc, vacantes, motor))
    firma = huella(esc, usada, d131, fin.version if fin is not None else None, costos.version if costos is not None else None)
    clave = (firma, bool(d131_vigente))
    resultado = _en_cache(_RESULTADOS, clave, paquete, bt, fin, costos)
    if resultado is None:
        resultado = _calcular(esc, usada, paquete, bt, vacantes, ajustes, avisos_palancas, d131, d131_vigente, cancelada, fin, costos)
        _RESULTADOS.poner(clave, ((paquete, bt, fin, costos), resultado))
    if cancelada():
        raise EjecucionCancelada()
    return resultado


def _calcular(esc: Escenario, usada: str, paquete: datos.Paquete, bt: Mapping[str, Any], vacantes: Mapping[str, List[dict]], ajustes: Ajustes,
              avisos_palancas: Sequence[str], d131: str, d131_vigente: bool, cancelada: Callable[[], bool],
              fin: Optional[Finanzas] = None, costos: Optional[Costos] = None) -> ResultadoEjecucion:
    motor = paquete.motor
    ajustes_base, _ = resolver(esc.model_copy(update={"palancas": []}), motor, dict(vacantes), paquete.ingresos_base, historia=paquete.historia)
    proy_b = _proyeccion(paquete, usada, ajustes_base, esc, cancelada)
    idx = _indices(esc.alcance_vista, motor, "alcance_vista")
    medible = _titulacion_medible(proy_b, motor, idx)
    # Titles that cannot be measured in this view: the lever is left out here (with a notice) instead of rejecting the other levers with it
    titulacion_omitida = not medible and any(p.tipo == "titulacion" for p in esc.palancas)
    if titulacion_omitida:
        esc = esc.model_copy(update={"palancas": [p for p in esc.palancas if p.tipo != "titulacion"]})
        ajustes, avisos_palancas = resolver(esc, motor, dict(vacantes), paquete.ingresos_base, historia=paquete.historia)
    proy_e = _proyeccion(paquete, usada, ajustes, esc, cancelada) if esc.palancas else proy_b

    agg_b, agg_e = agregar(proy_b, idx), agregar(proy_e, idx)
    medidas = _medidas(bt, esc.alcance_vista)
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
    if titulacion_omitida:
        avisos.append("titulacion_omitida")
    if rango == "ensanchado_backtest":
        avisos.append("ensanchado_backtest")
    if any(b.extrapolado for serie in (base, escenario) for n in SERIES for b in (getattr(serie, n) or [])):
        avisos.append("extrapolado")
    vista = {motor.programas[i] for i in idx}  # the notices of the programs a lever skipped are only for the programs of the view
    avisos += [a for a in avisos_palancas if a not in avisos and (not a.startswith("vacantes_omitida:") or a.split(":", 1)[1] in vista)]
    finanzas = None
    montos_b = montos_e = None
    salud = base_salud = None
    if fin is not None:
        montos_b, montos_e, _ = _montos(esc, motor, fin)
        finanzas, avisos_fin = _finanzas(esc, motor, paquete, fin, proy_b, proy_e, idx, anios, costos)
        avisos += [a for a in avisos_fin if a not in avisos]
        salud, base_salud = _salud(esc, motor, paquete, fin, costos, bt, proy_b, proy_e, montos_b, montos_e)
        if salud is None and modulo_finanzas.usa_institucion(esc):  # totals without any usable reference year: AFD / FBD would silently do nothing
            raise ErrorPalanca("palancas", modulo_finanzas.SIN_INSTITUCIONAL)
    codigos = {motor.programas[i] for i in idx}
    usa_vacantes = any(p.tipo == "vacantes" for p in esc.palancas)
    # The radiography reads one multiplier per ``j`` of the reference year; the D138 mixture belongs to a cohort, so it is read from the run without it
    ajustes_rad, avisos_rad = resolver(esc, motor, dict(vacantes), paquete.ingresos_base, con_mezcla=False, historia=paquete.historia) if usa_vacantes else (ajustes, avisos_palancas)
    radiografia_ = radiografia.calcular(
        motor, ajustes_base, ajustes_rad, idx, esc, _tasas_de_la_semilla(paquete, usada, esc),
        saturadas={a.split(":", 1)[1] for a in avisos_rad if a.startswith("saturada:")} & codigos,
        montos_base=None if montos_b is None else montos_b[-1], montos_escenario=None if montos_e is None else montos_e[-1],
        anio_montos=fin.anio_base if fin is not None else 2024,
        programas_con_montos_ajenos=set() if fin is None else {a.split(":", 1)[1] for a in fin.avisos if a.startswith("finanzas_sin_datos:")})
    if d131_vigente and usa_vacantes:
        avisos.append("vacantes_d131_vigente")
    supuestos = list(SUPUESTOS) + [SUPUESTO_SOLO_MONTE_CARLO]
    if usa_vacantes:
        supuestos.append(SUPUESTO_VACANTES)
        supuestos.append(SUPUESTO_TRAYECTORIA_VACANTES)
    if any(p.tipo in CON_SUPUESTO for p in esc.palancas):
        supuestos.append(SUPUESTO_EFECTO)
    if fin is not None:
        supuestos.append(SUPUESTO_INGRESOS.format(anio=fin.anio_base))
        if any(p.tipo in CONTABLES_INGRESO for p in esc.palancas):
            supuestos.append(SUPUESTO_CONTABLE)
        if modulo_finanzas.usa_costos(esc):
            supuestos.append(SUPUESTO_CONTABLE_COSTO)
        if salud is not None:
            supuestos.append(SUPUESTO_SALUD)

    return ResultadoEjecucion(
        version_datos=usada, version_vigente=True, version_motor=VERSION_MOTOR, semilla=esc.semilla, realizaciones=esc.realizaciones,
        horizonte_anios=esc.horizonte_anios, anios=anios, base=base, escenario=escenario, diferencia=_diferencia(agg_b, agg_e, medible),
        diferencia_pct=pct, acumulado=acumulado, flujos=_flujos(agg_e, proy_e.semestral["stock"][0][:, idx].sum(-1), anios),
        cohortes=_cohortes(agg_e, proy_e.cohortes_anios, anios, medible), rango=rango, rangos=rangos, huella_d131=d131, titulacion_medible=medible,
        periodos_por_anio=[por_anio.get(a, []) for a in anios], avisos=avisos, supuestos=supuestos, aviso_validacion=modulo_validacion.aviso_validacion(bt),
        finanzas=finanzas, radiografia=radiografia_, campus=_campus(esc, motor, paquete, fin, proy_b, proy_e, montos_b, montos_e, costos),
        referencia_crecimiento=_referencia_crecimiento(paquete, ajustes_base, esc, idx, cancelada),
        contribuciones=_contribuciones(esc, paquete, vacantes, ajustes_base, proy_b, proy_e, idx, medible, fin, costos, cancelada, salud, base_salud),
        salud=salud)


def _salud(esc: Escenario, motor, paquete: datos.Paquete, fin: Finanzas, costos: Optional[Costos], bt: Mapping[str, Any], proy_b, proy_e, montos_b, montos_e
           ) -> Tuple[Optional[ResultadoSalud], Optional[modulo_salud.BaseSalud]]:
    """Financial health of the whole UCN (D151, ``salud``), never limited to the view scope: it needs the cost document with its institutional totals;
    ``(None, None)`` without them or without a valid reference. The scenario carries its cost levers and the AFD / FBD percentages."""
    base = modulo_salud.preparar(paquete, fin, costos, proy_b.matricula_activa[0], montos_b)
    if base is None:
        return None, None
    aj = modulo_costos.resolver_costos(esc, motor)
    afd_pct, fbd_pct = modulo_finanzas.resolver_institucion(esc, motor)
    resultado = modulo_salud.calcular(base, costos, proy_b.matricula_activa[0], proy_e.matricula_activa[0], montos_b, montos_e, aj.planta_pct,
                                      aj.honorarios_pct, afd_pct, fbd_pct, _banda_ucn(proy_b, bt), _banda_ucn(proy_e, bt))
    return resultado, (None if resultado is None else base)


def _contribuciones(esc: Escenario, paquete: datos.Paquete, vacantes: Mapping[str, List[dict]], ajustes_base: Ajustes, proy_b, proy_e, idx: np.ndarray,
                    medible: bool, fin: Optional[Finanzas], costos: Optional[Costos], cancelada: Callable[[], bool],
                    salud: Optional[ResultadoSalud] = None, base_salud: Optional[modulo_salud.BaseSalud] = None) -> Optional[List[ContribucionVariable]]:
    """Why the figures change (D150): for each lever type of ``esc`` (all its levers together, in the order of ``TipoPalanca``) the expected change
    against the base over the view scope when ONLY that type acts. Expectation only (zero realizations, deterministic and cheap): the runs are
    neither cached nor kept in ``_PROYECCIONES``. Accounting levers never move the stock, so they reuse the base run; with a single type the run of
    the scenario itself is reused, so its figures equal the result's difference. Money: the amounts of the sub-scenario times the expected stock of
    its run; cost as ``_margen`` (the fee follows that run's enrolment, the fixed parts the base's, the type's cost levers). ``resultado`` (D151) is the
    change of the result of the WHOLE UCN (``modulo_salud.evaluar`` at the last reference year of ``salud``; ``None`` without it), never limited to the
    view scope, and ``resultado_por_referencia`` (D152) the same at every reference of ``salud``, in its order. ``None`` without levers."""
    if not esc.palancas:
        return None
    motor = paquete.motor
    idx = np.unique(np.asarray(idx, dtype=np.int64))
    tipos = [t for t in get_args(TipoPalanca) if any(p.tipo == t for p in esc.palancas)]
    agg_b = agregar(proy_b, idx)
    mat_b = proy_b.matricula_activa[0]

    def dinero(sub: Escenario, mat: np.ndarray) -> Dict[str, Optional[np.ndarray]]:
        """Income, unpaid and margin of the view scope for the stock ``mat`` ``(A, P)`` under the accounting levers of ``sub``."""
        _, montos, _ = _montos(sub, motor, fin)
        k = fin.n_ingreso
        ingreso = (mat[:, idx] * montos[:, idx, :k].sum(-1)).sum(-1)
        no_percibido = (mat[:, idx] * montos[:, idx, k:].sum(-1)).sum(-1)
        margen = None
        if costos is not None:
            aj = modulo_costos.resolver_costos(sub, motor)
            margen = ingreso - modulo_costos.costo(costos, mat, mat_b, aj.planta_pct, aj.honorarios_pct)[:, idx].sum(-1)
        return {"ingreso": ingreso, "no_percibido": no_percibido, "margen": margen}

    if fin is not None:
        base_dinero = dinero(esc.model_copy(update={"palancas": []}), mat_b)
    refs = [] if salud is None or base_salud is None else [next(b for b in base_salud.referencias if b.anio == r.anio) for r in salud.referencias]

    def resultado_ucn(sub: Escenario, mat: np.ndarray) -> List[np.ndarray]:
        """Result of the whole UCN by year at each reference of ``refs`` for the stock ``mat`` under the accounting levers of ``sub`` (amounts, cost
        levers, AFD and FBD)."""
        _, montos, _ = _montos(sub, motor, fin)
        aj = modulo_costos.resolver_costos(sub, motor)
        afd, fbd = modulo_finanzas.resolver_institucion(sub, motor)
        return [modulo_salud.evaluar(base_salud, ref, costos, mat, mat_b, montos, aj.planta_pct, aj.honorarios_pct, afd, fbd)["resultado"] for ref in refs]

    base_resultado = [] if not refs else resultado_ucn(esc.model_copy(update={"palancas": []}), mat_b)
    salida: List[ContribucionVariable] = []
    for tipo in tipos:
        sub = esc.model_copy(update={"palancas": [p for p in esc.palancas if p.tipo == tipo]})
        if tipo in CONTABLES:
            proy = proy_b
        elif len(tipos) == 1:
            proy = proy_e
        else:
            ajustes, _ = resolver(sub, motor, dict(vacantes), paquete.ingresos_base, historia=paquete.historia)
            with _CANDADO:
                if cancelada():
                    raise EjecucionCancelada()
                proy = proyectar(motor, ajustes, semestres_del_horizonte(esc.horizonte_anios), 0, esc.semilla, semestral=False)
        agg = agregar(proy, idx)
        delta = lambda nombre: agg[nombre][0] - agg_b[nombre][0]
        lista = lambda v: None if v is None else [float(x) for x in v]
        campos: Dict[str, Optional[List[float]]] = {"ingreso": None, "no_percibido": None, "margen": None}
        if fin is not None:
            d = dinero(sub, proy.matricula_activa[0])
            campos.update({n: lista(None if d[n] is None else d[n] - base_dinero[n]) for n in ("ingreso", "no_percibido", "margen")})
        por_ref = None if not refs else [lista(e - b) for e, b in zip(resultado_ucn(sub, proy.matricula_activa[0]), base_resultado)]
        salida.append(ContribucionVariable(
            tipo=tipo, matricula=lista(delta("matricula_activa")), ingresos=lista(delta("ingresos")), egresos=lista(delta("egresos")),
            salidas=lista(delta("eliminacion") + delta("dejo_ucn")), titulados=lista(delta("titulados")) if medible else None, resultado=por_ref[-1] if por_ref else None,
            resultado_por_referencia=por_ref, **campos))
    return salida


def _campus(esc: Escenario, motor, paquete: datos.Paquete, fin: Optional[Finanzas], proy_b, proy_e, montos_b, montos_e,
            costos: Optional[Costos] = None) -> ResultadoCampus:
    """Expected students and income of every program of the engine (never the view scope), grouped by (campus, faculty): expectation row only, like
    ``_finanzas``. Income is the stock times the sum of the income payers' amounts; ``None`` without finance data. Reuses the amounts of the run.
    Direct teaching cost (``costos``; ``None`` without a cost document): the fee follows each run's enrolment, the fixed parts the base run's, and
    the cost levers (D142) move only the scenario, as in ``_margen``: both views give the same totals."""
    mat_b, mat_e = proy_b.matricula_activa[0], proy_e.matricula_activa[0]  # (A, P)
    ing_b = ing_e = None
    if fin is not None:
        ing_b = mat_b * montos_b[:, :, :fin.n_ingreso].sum(-1)
        ing_e = mat_e * montos_e[:, :, :fin.n_ingreso].sum(-1)
    cos_b = cos_e = inv_b = inv_e = info = None
    if costos is not None:
        aj = modulo_costos.resolver_costos(esc, motor)
        cos_b, cos_e = modulo_costos.costo(costos, mat_b, mat_b), modulo_costos.costo(costos, mat_e, mat_b, aj.planta_pct, aj.honorarios_pct)
        inv_b, inv_e = modulo_costos.investigacion(costos, mat_b), modulo_costos.investigacion(costos, mat_b, aj.planta_pct)
        info = InfoCostosCampus(version_costos=costos.version, anio_base=costos.anio_base,
                                anio_costos=costos.anio_costos if costos.anio_costos is not None else costos.anio_base,
                                carreras_sin_datos=modulo_costos.sin_datos_con_matricula(costos, mat_b, mat_e))
    nombres = {c["cod_programa"]: c.get("nombre") for c in paquete.catalogo}
    lista = lambda m, i: None if m is None else [float(v) for v in m[:, i]]
    grupos: Dict[Tuple[str, str], List[int]] = {}
    for i in range(len(motor.programas)):
        grupos.setdefault((motor.sede[i] or "", motor.facultad[i]), []).append(i)
    unidades = []
    for (sede, facultad), miembros in sorted(grupos.items()):
        miembros = sorted(miembros, key=lambda i: motor.programas[i])
        carreras = [CarreraCampus(codigo=motor.programas[i], nombre=str(nombres.get(motor.programas[i]) or motor.programas[i]),
                                  matricula_base=lista(mat_b, i), matricula_escenario=lista(mat_e, i), ingreso_base=lista(ing_b, i),
                                  ingreso_escenario=lista(ing_e, i), costo_base=lista(cos_b, i), costo_escenario=lista(cos_e, i),
                                  investigacion_base=lista(inv_b, i), investigacion_escenario=lista(inv_e, i)) for i in miembros]
        suma = lambda campo: None if getattr(carreras[0], campo) is None else [float(v) for v in np.sum([getattr(c, campo) for c in carreras], axis=0)]
        unidades.append(UnidadCampus(sede=sede, facultad=facultad, carreras=carreras, **{c: suma(c) for c in (
            "matricula_base", "matricula_escenario", "ingreso_base", "ingreso_escenario", "costo_base", "costo_escenario",
            "investigacion_base", "investigacion_escenario")}))
    doc = None if costos is None else modulo_costos.docentes_campus(costos, motor.sede, motor.facultad, mat_b, mat_e, aj.planta_pct)
    docentes = None if doc is None else DocentesCampus(
        **{c: costos.docentes[c] for c in ("anio", "anio_pesos", "personas", "jce", "personas_hora", "jce_hora")},
        filas=[FilaDocentes(**f) for f in doc["filas"]], sin_asignar=doc["sin_asignar"])
    return ResultadoCampus(unidades=unidades, costos=info, docentes=docentes)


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
              anios: Sequence[int], costos: Optional[Costos] = None) -> Tuple[ResultadoFinanzas, List[str]]:
    """Revenue of base and scenario over the view scope: the stock of every realization times the amount per student of each payer. The accounting
    levers change the amounts, never the stock (``proy_e`` already is the stock of the scenario). Bands come from the per-realization totals. With
    a cost document (``costos``) the result also carries the teaching margin (``_margen``); without it ``margen`` is ``None``."""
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
    unidades = facultades + sorted(carreras, key=lambda c: (c.facultad, c.codigo))
    margen = None if costos is None else _margen(costos, esc, motor, proy_b, proy_e, idx, total_b, total_e, unidades)
    resultado = ResultadoFinanzas(
        version_finanzas=fin.version, anio_base=fin.anio_base, nota=f"Monto facturado, no recaudado. Pesos de {fin.anio_base} sin ajuste por inflación.",
        ingreso_base=_bandas(total_b), ingreso_escenario=_bandas(total_e), ingreso_diferencia=_bandas(total_e - total_b),
        no_percibido_base=[float(v) for v in esp_b[:, :, k:].sum((1, 2))], no_percibido_escenario=[float(v) for v in esp_e[:, :, k:].sum((1, 2))],
        por_pagador=por_pagador, unidades=unidades, conciliacion=conciliacion, peso_montos_ajenos=peso_ajenos, margen=margen)
    return resultado, _de_alcance(avisos_alcance, codigos)


ETIQUETAS_COSTO = {"planta": "Planta académica", "honorarios": "Honorarios por hora", "otros": "Otros gastos"}


def _margen(costos: Costos, esc: Escenario, motor, proy_b, proy_e, idx: np.ndarray, ingreso_b: np.ndarray, ingreso_e: np.ndarray,
            unidades: Sequence[FilaIngresoUnidad]) -> ResultadoMargen:
    """Teaching margin (D142) of the view scope ``idx`` (unique): the direct cost of every realization (``modulo_costos``: base and scenario enrolment,
    the cost levers applied to the scenario) against the income of that same realization (``ingreso_b`` / ``ingreso_e``, ``(R + 1, A)``, already
    computed by ``_finanzas``), so the margin is income - cost within each realization and its bands never come from subtracting percentiles. The
    unit rows follow ``unidades`` (the revenue rows) one by one. The "margin without research" is income - (cost - research) and is left to the
    interface."""
    aj = modulo_costos.resolver_costos(esc, motor)
    mat_b, mat_e = proy_b.matricula_activa, proy_e.matricula_activa  # (R + 1, A, P)
    comp_b = modulo_costos.componentes(costos, mat_b, mat_b)
    comp_e = modulo_costos.componentes(costos, mat_e, mat_b, aj.planta_pct, aj.honorarios_pct)

    def total(c: Mapping[str, np.ndarray]) -> np.ndarray:  # (R + 1, A)
        return sum(c[k][..., idx] for k in ETIQUETAS_COSTO).sum(-1)

    costo_b, costo_e = total(comp_b), total(comp_e)
    esperado_b, esperado_e = {k: v[0] for k, v in comp_b.items()}, {k: v[0] for k, v in comp_e.items()}  # (A, P): the expectation row
    por_programa_b, por_programa_e = sum(esperado_b.values())[-1], sum(esperado_e.values())[-1]  # (P,) last year
    inv_b = modulo_costos.investigacion(costos, mat_b[0])
    inv_e = modulo_costos.investigacion(costos, mat_b[0], aj.planta_pct)
    componentes = [ComponenteCosto(componente=k, etiqueta=etiqueta, base=[float(v) for v in esperado_b[k][:, idx].sum(-1)],
                                   escenario=[float(v) for v in esperado_e[k][:, idx].sum(-1)]) for k, etiqueta in ETIQUETAS_COSTO.items()]

    por_codigo = {c: i for i, c in enumerate(motor.programas)}
    filas: List[FilaMargenUnidad] = []
    for u in unidades:
        if u.tipo == "carrera":
            i = por_codigo[u.codigo]
            cb, ce = float(por_programa_b[i]), float(por_programa_e[i])
            ib = None if inv_b is None else float(inv_b[-1, i])
            ie = None if inv_e is None else float(inv_e[-1, i])
        else:
            propias = [por_codigo[c.codigo] for c in unidades if c.tipo == "carrera" and c.facultad == u.codigo]
            cb, ce = float(por_programa_b[propias].sum()), float(por_programa_e[propias].sum())
            ib = None if inv_b is None else float(inv_b[-1, propias].sum())
            ie = None if inv_e is None else float(inv_e[-1, propias].sum())
        filas.append(FilaMargenUnidad(tipo=u.tipo, codigo=u.codigo, nombre=u.nombre, facultad=u.facultad, costo_base=cb, costo_escenario=ce,
                                      margen_base=u.base - cb, margen_escenario=u.escenario - ce, investigacion_base=ib, investigacion_escenario=ie))

    vista = {motor.programas[i] for i in idx}
    sin_datos = [c for c in modulo_costos.sin_datos_con_matricula(costos, mat_b[0]) if c in vista]
    total_ultimo = float(por_programa_b[idx].sum())
    peso = float(sum(por_programa_b[por_codigo[c]] for c in sin_datos)) / total_ultimo if sin_datos and total_ultimo > 0 else None
    anio = costos.anio_costos if costos.anio_costos is not None else costos.anio_base
    return ResultadoMargen(
        version_costos=costos.version, anio_costos=int(anio),
        nota=f"Costo directo de {anio} repartido según los ramos que toma cada carrera. No incluye rectoría ni vicerrectorías.",
        costo_base=_bandas(costo_b), costo_escenario=_bandas(costo_e), costo_diferencia=_bandas(costo_e - costo_b),
        margen_base=_bandas(ingreso_b - costo_b), margen_escenario=_bandas(ingreso_e - costo_e), margen_diferencia=_bandas((ingreso_e - costo_e) - (ingreso_b - costo_b)),
        componentes=componentes, investigacion_base=None if inv_b is None else [float(v) for v in inv_b[:, idx].sum(-1)],
        investigacion_escenario=None if inv_e is None else [float(v) for v in inv_e[:, idx].sum(-1)], unidades=filas, carreras_sin_datos=sin_datos,
        peso_costos_ajenos=peso, no_asignado=dict(costos.no_asignado) if esc.alcance_vista.tipo == "ucn" and costos.no_asignado else None)


# ------------------------------------------------------------------------------------------------------ sweep (D140, part B)
REALIZACIONES_BARRIDO = (20, 500)
MAX_GRUPOS_BARRIDO = 100  # the 61 programs of the UCN fit with room to spare
# Messages of ``palancas.validar`` that mean "this scope cannot take the lever" (a group-level reason in a sweep, not an invalid request).
_INAPLICABLE = ("Ninguna carrera del alcance", "se suma a cada carrera y debe estar entre")


def _grupos_barrido(motor, idx: np.ndarray, agrupar_por: str, nombres: Mapping[str, Any]) -> List[Tuple[str, str, str, List[int]]]:
    """``(group, name, faculty, program indexes)`` of the programs ``idx``: faculties by name, or programs by faculty and then code."""
    if agrupar_por == "facultad":
        return [(f, f, f, [int(i) for i in idx if motor.facultad[i] == f]) for f in sorted({motor.facultad[i] for i in idx})]
    return [(motor.programas[i], str(nombres.get(motor.programas[i]) or motor.programas[i]), motor.facultad[i], [int(i)])
            for i in sorted((int(i) for i in idx), key=lambda i: (motor.facultad[i], motor.programas[i]))]


def _por_100(valor: Optional[float], ingresos: float) -> Optional[float]:
    return None if valor is None or ingresos <= 0 else float(valor) * 100.0 / ingresos


def barrido(insumos: Insumos, solicitud: SolicitudBarrido, *, cancelada: Callable[[], bool] = _nunca,
            progreso: Optional[Callable[[int, int], None]] = None) -> ResultadoBarrido:
    """Where does a lever pay off? Runs the lever of ``solicitud.palanca`` on each group (faculty or program) of the view scope, ALONE on the base
    (no other lever), and compares it with the base, aggregated over the whole view. Base and groups share the seed and its parameter draws
    (common random numbers), so the difference is stable with few realizations, and each group's figures are those of a full ``ejecutar`` with the
    lever scoped to the group's programs. The base projection is computed once (cached like ``ejecutar``'s); group runs are not cached.

    ``ErrorPalanca`` before any work for an invalid request (``ejecutar``'s messages); a group the lever cannot apply to is a row with ``motivo``
    and no figures. ``cancelada()`` is checked before every group (``EjecucionCancelada``); ``progreso(hechos, total)`` is called after each one.
    Needs no backtest: ``insumos.bt`` may be ``None``."""
    usada, paquete, fin = insumos.version_datos, insumos.paquete, insumos.fin
    motor, plantilla = paquete.motor, solicitud.palanca
    vacantes, base_ingresos = dict(insumos.vacantes), np.asarray(paquete.ingresos_base, dtype=float)
    minimo, maximo = REALIZACIONES_BARRIDO
    if not minimo <= solicitud.realizaciones <= maximo:
        raise ErrorPalanca("realizaciones", f"El número de realizaciones del barrido debe estar entre {minimo} y {maximo}.")
    if plantilla.tipo in CONTABLES:
        raise ErrorPalanca("palancas", f"La variable «{plantilla.tipo}» es una regla contable: no cambia la matrícula y no se puede comparar por grupos.")
    idx_vista = _indices(solicitud.alcance_vista, motor, "alcance_vista")
    nombres = {c["cod_programa"]: c.get("nombre") for c in paquete.catalogo}
    grupos = _grupos_barrido(motor, idx_vista, solicitud.agrupar_por, nombres)
    if len(grupos) > MAX_GRUPOS_BARRIDO:
        raise ErrorPalanca("agrupar_por", f"El barrido admite hasta {MAX_GRUPOS_BARRIDO} grupos y este alcance tiene {len(grupos)}: reduzca el alcance de la vista.")

    todos = [GrupoBarrido(grupo=g, nombre=n, facultad=f, n_carreras=len(i)) for g, n, f, i in grupos]
    if solicitud.grupos is not None:
        desconocidos = sorted(set(solicitud.grupos) - {g[0] for g in grupos})
        if desconocidos:
            raise ErrorPalanca("grupos", f"Los grupos no existen en el alcance de la vista: {', '.join(desconocidos)}.")
        pedidos = set(solicitud.grupos)
        grupos = [g for g in grupos if g[0] in pedidos]

    def palanca_de(indices: Sequence[int]) -> Palanca:
        return Palanca(tipo=plantilla.tipo, valor=plantilla.valor, unidad=plantilla.unidad, aplicacion=plantilla.aplicacion,
                       referencia=plantilla.referencia, afecta=plantilla.afecta, alcance=Alcance(tipo="carreras", valores=[motor.programas[i] for i in indices]))

    esc_base = Escenario(nombre="Barrido", alcance_vista=solicitud.alcance_vista, horizonte_anios=solicitud.horizonte_anios, palancas=[],
                         semilla=solicitud.semilla, realizaciones=solicitud.realizaciones)
    try:  # the template as a whole: what is wrong with the request itself (value, unit, timing, reference) fails here, once
        validar(esc_base.model_copy(update={"palancas": [palanca_de(idx_vista)]}), motor, vacantes, base_ingresos, historia=paquete.historia)
    except ErrorPalanca as exc:
        if not any(t in exc.mensaje for t in _INAPLICABLE):
            raise
    if not grupos:  # nothing to run (``grupos=[]``): the list of groups only
        y0 = int(str(motor.corte)[:4])
        anios = [y0 + a for a in range(solicitud.horizonte_anios + 1)]
        return ResultadoBarrido(version_datos=usada, version_vigente=True, version_motor=VERSION_MOTOR, semilla=solicitud.semilla,
                                realizaciones=solicitud.realizaciones, horizonte_anios=solicitud.horizonte_anios, anios=anios, anio_final=anios[-1],
                                agrupar_por=solicitud.agrupar_por, grupos_todos=todos, filas=[])
    ajustes_base, _ = resolver(esc_base, motor, vacantes, base_ingresos, historia=paquete.historia)
    proy_b = _proyeccion(paquete, usada, ajustes_base, esc_base, cancelada)
    idx = np.unique(np.asarray(idx_vista, dtype=np.int64))
    if plantilla.tipo == "titulacion" and not _titulacion_medible(proy_b, motor, idx):
        raise ErrorPalanca("palancas", MOTIVO_TITULACION)
    agg_b = agregar(proy_b, idx)
    montos = None
    if fin is not None:
        montos = _montos(esc_base, motor, fin)[0][:, idx, :fin.n_ingreso].sum(-1)  # (A, |idx|): annual billed amount per student, base rules

    def ingreso(proy) -> np.ndarray:  # expected revenue by year (the expectation row only)
        return (proy.matricula_activa[:1][..., idx] * montos[None]).sum(-1)[0]

    ingreso_b = ingreso(proy_b) if montos is not None else None
    costos = insumos.costos if montos is not None else None

    def costo_final(proy) -> float:  # expected direct cost of the view in the last year; borrowed fixed amounts follow the BASE enrolment
        return float(modulo_costos.costo(costos, proy.matricula_activa[0], proy_b.matricula_activa[0])[-1, idx].sum())

    costo_b = costo_final(proy_b) if costos is not None else None
    filas: List[FilaBarrido] = []
    for hechos, (grupo, nombre, facultad, indices) in enumerate(grupos, start=1):
        if cancelada():
            raise EjecucionCancelada()
        entrantes = float(base_ingresos[indices].sum())
        fila = dict(grupo=grupo, nombre=nombre, facultad=facultad, n_carreras=len(indices), ingresos_base=entrantes)
        motivo = None
        if plantilla.tipo == "vacantes" and _con_tramo(np.asarray(indices), motor, vacantes, plantilla.valor).size == 0:
            motivo = "sin_tramo_vacantes"
        elif plantilla.tipo in ("vacantes", "matricula_nueva") and entrantes <= 0:
            motivo = "sin_ingresos_base"
        elif plantilla.tipo == "matricula_nueva" and plantilla.unidad == "absoluto" and abs(plantilla.valor) > limite_absoluto(np.asarray(indices), base_ingresos)[0] + 1e-9:
            motivo = "fuera_de_tope"
        avisos: List[str] = []
        if motivo is None:
            esc_g = esc_base.model_copy(update={"palancas": [palanca_de(indices)]})
            ajustes, avisos = resolver(esc_g, motor, vacantes, base_ingresos, historia=paquete.historia)
            if {f"referencia_sin_historia:{motor.programas[i]}" for i in indices} <= set(avisos):
                motivo = "referencia_sin_historia"
        if motivo is not None:
            filas.append(FilaBarrido(**fila, motivo=motivo))
        else:
            proy = _proyeccion(paquete, usada, ajustes, esc_g, cancelada, guardar=False)
            agg = agregar(proy, idx)
            d_mat = float((agg["matricula_activa"][0] - agg_b["matricula_activa"][0])[-1])
            d_egr = float((agg["egresos"][0] - agg_b["egresos"][0])[1:].sum())
            d_ing = None if ingreso_b is None else float((ingreso(proy) - ingreso_b)[-1])
            d_tit = float((agg["titulados"][0] - agg_b["titulados"][0])[1:].sum()) if plantilla.tipo == "titulacion" else None
            d_mar = None if costo_b is None or d_ing is None else d_ing - (costo_final(proy) - costo_b)
            filas.append(FilaBarrido(**fila, delta_matricula=d_mat, delta_egresos=d_egr, delta_ingreso=d_ing, delta_margen=d_mar, delta_titulados=d_tit,
                                     por100_matricula=_por_100(d_mat, entrantes), por100_egresos=_por_100(d_egr, entrantes),
                                     por100_ingreso=_por_100(d_ing, entrantes), avisos=[a for a in avisos if a != "supuesto_efecto"]))
        if progreso is not None:
            progreso(hechos, len(grupos))
    if cancelada():
        raise EjecucionCancelada()
    anios = list(proy_b.anios)
    return ResultadoBarrido(version_datos=usada, version_vigente=True, version_motor=VERSION_MOTOR, semilla=solicitud.semilla,
                            realizaciones=solicitud.realizaciones, horizonte_anios=solicitud.horizonte_anios, anios=anios, anio_final=anios[-1],
                            agrupar_por=solicitud.agrupar_por, grupos_todos=todos, filas=filas)


# ------------------------------------------------------------------------------------------------------ exports
def exportar_json(esc: Escenario, r: ResultadoEjecucion, vacantes_d131: Optional[Mapping[str, Sequence[Any]]] = None) -> str:
    """Reproducible document: same scenario, versions and seed give the same bytes (no execution date, no ``version_vigente``: it changes when a newer version is published). ``vacantes_d131`` is the D131 snapshot the run used (models or dicts), if any."""
    doc = {"escenario": esc.model_dump(mode="json"), "versiones": {"datos": r.version_datos, "motor": r.version_motor},
           "semilla": r.semilla, "vacantes_d131": _como_vacantes(vacantes_d131), "resultado": r.model_dump(mode="json", exclude={"version_vigente"})}
    return json.dumps(doc, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def _linea(texto: str) -> str:
    return " ".join(str(texto).split())


def exportar_csv(esc: Escenario, r: ResultadoEjecucion, hoy: Optional[date] = None) -> str:
    salida = io.StringIO()
    for linea in (f"escenario: {_linea(esc.nombre)}", f"version_datos: {r.version_datos}", f"version_motor: {r.version_motor}",
                  f"semilla: {r.semilla}", f"realizaciones: {r.realizaciones}", f"huella_d131: {r.huella_d131}",
                  f"fecha_ejecucion: {(hoy or date.today()).isoformat()}"):
        salida.write(f"# {linea}\n")
    if esc.origen_texto is not None:  # D144: say so in the export, with the texts and the assumptions the assistant made
        o = esc.origen_texto
        salida.write("# origen: creado desde texto con supuestos de IA\n")
        for texto in o.textos:
            salida.write(f"# texto: {_linea(texto)}\n")
        for sug in o.sugerencias:
            if sug.origen == "supuesto":
                salida.write(f"# supuesto: {_linea(sug.tipo)} {sug.valor:g} {_linea(sug.unidad)}: {_linea(sug.frase)} ({_linea(sug.porque)})\n")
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
        m = f.margen
        if m is not None:  # teaching margin (D142): direct cost and margin as bands, research (expectation only) when the document says it
            for indicador, base_, escenario_, dif_ in (("costo_directo", m.costo_base, m.costo_escenario, m.costo_diferencia),
                                                       ("margen_docencia", m.margen_base, m.margen_escenario, m.margen_diferencia)):
                for i, anio in enumerate(r.anios):
                    b, e, d = base_[i], escenario_[i], dif_[i]
                    w.writerow([anio, indicador, b.esperado, b.p5, b.p95, e.esperado, e.p5, e.p95, d.esperado, m.rango, f"{anio}10"])
            if m.investigacion_base is not None and m.investigacion_escenario is not None:
                for i, anio in enumerate(r.anios):
                    w.writerow([anio, "investigacion", m.investigacion_base[i], "", "", m.investigacion_escenario[i], "", "",
                                m.investigacion_escenario[i] - m.investigacion_base[i], m.rango, f"{anio}10"])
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


def _titulacion(p: datos.Paquete, idx: np.ndarray) -> Tuple[Optional[float], bool]:
    """``(base percent, measurable)`` of the ``titulacion`` descriptor in the programs ``idx``: the share of egresses that get a title, weighted by
    the expected base egresses (a 5-year run of the base, expectation only) of each program."""
    if idx.size == 0:
        return None, False
    ajustes = Ajustes(ingresos=np.tile(np.asarray(p.ingresos_base, dtype=float), (6, 1)),
                      mult=np.ones((semestres_del_horizonte(5),) + np.asarray(p.motor.alfa).shape[:2] + (5,)))
    proy = proyectar(p.motor, ajustes, semestres_del_horizonte(5), 0, 0)
    media = titulacion_base(p.motor, idx, proy.egresos[0][:, idx].sum(0))
    return (None if media is None else 100.0 * media), media is not None and media >= UMBRAL_TITULACION


def _efecto(p: datos.Paquete, idx: np.ndarray, tipo: str) -> Tuple[Optional[float], Optional[HistoricoPalanca]]:
    """``(base, history)`` of the descriptor of an effect lever in the programs ``idx`` (D139): the base value of what it moves, in percent, from
    the engine's own rates weighted by base entrants, and the observed band of the scope (``None`` when the data version has no history)."""
    if tipo not in modulo_historia.CON_HISTORIA:
        return None, None
    w = np.asarray(p.ingresos_base, dtype=float)[idx]
    valor = 100.0 * float(np.average(metrica_base(tipo, p.motor)[idx], weights=w if w.sum() > 0 else None))
    franja = modulo_historia.franja(p.historia, p.motor, p.ingresos_base, idx, tipo)
    return valor, HistoricoPalanca(**franja) if franja else None


def _ofrecida(tipo: str, fin: Optional[Finanzas], costos: Optional[Costos], alcance: Alcance) -> bool:
    """Whether the descriptor offers the lever ``tipo``: the accounting levers need finance, the cost ones also the cost document and a scope that is
    not a list of programs (an academic serves several of them), and AFD / FBD (D151) the institutional totals of the cost document and the whole UCN
    as the view scope (they are amounts of the whole university)."""
    if tipo in CONTABLES_COSTO:
        return fin is not None and costos is not None and alcance.tipo != "carreras"
    if tipo in CONTABLES_INSTITUCION:
        return fin is not None and costos is not None and costos.institucional is not None and alcance.tipo == "ucn"
    return fin is not None or tipo not in CONTABLES


def _oficial(p: datos.Paquete, alcance: Alcance, cods: Sequence[str]) -> List[PuntoOficial]:
    """Official enrolment points of the scope (years from ``historico_desde``). The whole UCN uses the institution total of the data version
    (``meta.oficial_ucn``, D149) when it has it, with ``programas`` still counting the programs with their own SIES figure. Otherwise the figure
    adds only the programs that have their own SIES figure and is flagged ``completo=False`` in a year in which some program of the scope with
    active enrolment lacks one: it is then a partial sum, not the total."""
    desde = p.historico_desde
    total = (p.meta or {}).get("oficial_ucn") if alcance.tipo == "ucn" else None
    anios = sorted({int(f["anio"]) for c in cods for f in p.oficial.get(c) or [] if int(f["anio"]) >= desde})
    por_anio = {a: [float(f["matricula_oficial"]) for c in cods for f in p.oficial.get(c) or [] if int(f["anio"]) == a] for a in anios}
    if total:
        oficiales = {int(f["anio"]): float(f["matricula_oficial"]) for f in total if int(f["anio"]) >= desde}
        return [PuntoOficial(anio=a, matricula_oficial=v, programas=len(por_anio.get(a, [])), completo=True) for a, v in sorted(oficiales.items())]
    con_cifra = {c: {int(f["anio"]) for f in p.oficial.get(c) or []} for c in cods}
    puntos = []
    for a in anios:
        faltan = any(float(f.get("matricula_activa") or 0) > 0 for c in cods if a not in con_cifra[c] for f in p.serie.get(c) or [] if int(f["anio"]) == a)
        puntos.append(PuntoOficial(anio=a, matricula_oficial=sum(por_anio[a]), programas=len(por_anio[a]), completo=not faltan))
    return puntos


def base(insumos: Insumos, tipo: str, valor: str) -> BaseQuantum:
    """Catalogue, levers, history and official figures of the data version of ``insumos``, for the scope ``tipo`` / ``valor`` (comma-separated)."""
    version, p, fin = insumos.version_datos, insumos.paquete, insumos.fin
    alcance = Alcance(tipo=tipo, valores=[v.strip() for v in valor.split(",") if v.strip()])  # type: ignore[arg-type]
    idx = _indices(alcance, p.motor, "alcance")
    cods = [p.motor.programas[i] for i in idx]
    vacantes = insumos.vacantes
    pasos = {c: sorted(float(t["delta"]) for t in vacantes[c]) for c in cods if vacantes.get(c)}
    pasos_alcance = sorted({d for c in pasos for d in pasos[c]}) or None
    tope, _ = limite_absoluto(idx, p.ingresos_base)
    con_ingresos = int((np.asarray(p.ingresos_base)[idx] > 0).sum())
    titulos = _titulacion(p, idx)
    palancas = [PalancaDescriptor(tipo=t, unidades=list(u), minimo=RANGOS.get(t, (None, None))[0], maximo=RANGOS.get(t, (None, None))[1],
                                  supuesto_efecto=t in CON_SUPUESTO, pasos=pasos if t == "vacantes" else None,
                                  pasos_alcance=pasos_alcance if t == "vacantes" else None,
                                  carreras=con_ingresos if t == "matricula_nueva" else len(idx),
                                  absoluto_maximo=tope if t == "matricula_nueva" else None,
                                  parte_eliminacion=parte_eliminacion(t, p.motor, idx) if t in CON_AFECTA else None,
                                  medible=titulos[1] if t == "titulacion" else None,
                                  **dict(zip(("base", "historico"), (titulos[0], None) if t == "titulacion" else _efecto(p, idx, t))))
               for t, u in _UNIDADES.items() if _ofrecida(t, fin, insumos.costos, alcance)]
    historico = [PuntoHistorico(**f) for f in _agregado_anual(p.serie, cods, p.historico_desde, list(PuntoHistorico.model_fields)[1:])]
    oficial = _oficial(p, alcance, cods)
    pesos = {c: float(p.motor.stock[i].sum()) for i, c in zip(idx, cods)}
    con_dato = [c for c in cods if c in p.interrupcion and pesos[c] > 0]
    interrupcion = float(np.average([p.interrupcion[c] for c in con_dato], weights=[pesos[c] for c in con_dato])) if con_dato else None
    catalogo = [CatalogoPrograma(**{k: f.get(k) for k in CatalogoPrograma.model_fields}) for f in p.catalogo]
    return BaseQuantum(version_datos=version, catalogo=catalogo, palancas=palancas, historico=historico, oficial=oficial,
                       interrupcion_pct=interrupcion, horizontes=list(HORIZONTES), finanzas_disponible=fin is not None,
                       costos_disponible=fin is not None and insumos.costos is not None)


def _metricas(m: Optional[Mapping[str, Any]]) -> Optional[Metricas]:
    return None if m is None else Metricas(**{k: m.get(k) for k in Metricas.model_fields})


def validacion(insumos: Insumos) -> Validacion:
    """Backtest of the data version of ``insumos``, UCN scope only."""
    version, bt = insumos.version_datos, insumos.backtest()
    origenes = []
    for o in bt.get("origenes") or []:
        series = {s: SerieValidada(**{**{k: m.get(k) for k in ("anios", "observado", "esperado", "p5", "p50", "p95", "persistencia", "tendencia")},
                                      "motor": _metricas(m["motor"]), "base_persistencia": _metricas(m.get("base_persistencia")),
                                      "base_tendencia": _metricas(m.get("base_tendencia"))})
                  for s, m in o["ambitos"][modulo_validacion.UCN].items()}
        origenes.append(OrigenValidado(origen=o["origen"], poblacion_truncada=o["poblacion_truncada"], ventana_corta=o["ventana_corta"],
                                       horizontes=o["horizontes"], ucn=series))
    gate = bt.get("gate") or {}
    return Validacion(
        version_datos=version, aviso_validacion=modulo_validacion.aviso_validacion(bt), gana_a_persistencia=bt.get("gana_a_persistencia"),
        gate=PuertaValidacion(origen=str(gate.get("origen", "")), gana=gate.get("gana"), series=gate.get("series") or {}),
        cobertura_ucn=bt.get("cobertura_ucn") or {}, cobertura_ucn_ensanchada=bt.get("cobertura_ucn_ensanchada") or {},
        escala_relativa_ucn=(bt.get("escala_relativa") or {}).get(modulo_validacion.UCN) or {}, origenes=origenes)
