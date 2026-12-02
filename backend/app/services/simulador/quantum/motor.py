"""Cohort-component enrollment engine of DAI Quantum: pure numpy, no I/O, no SQL.

State: ``stock[p, j - 1]`` is the number of people of program ``p`` at risk in slot ``j`` at the start of the semester after the cut. The cut
must be an ``AAAA10`` period, so the first projected semester is ``AAAA20``. One step is one semester:

1. in an ``AAAA10`` semester the new cohort ``ingresos[a]`` enters slot 1 (``ingresos[0]`` is never used: that cohort is already in the stock);
2. the people of each slot split into the five ``EVENTOS`` with that slot's probabilities, after the lever multipliers;
3. survivors move to ``j + 1``; the last slot is the tail and keeps its survivors;
4. ``cambio_programa`` events are split with ``destinos``: the in-scope part is at risk in slot 1 of the destination from the next semester on,
   the last column (out of scope) leaves the system.

Annual figures: ``matricula_activa[a]`` is the stock right after the step of ``a``10 (for the cut year, the initial stock). The flows of a year
add up its two semesters and are dated by the semester of the event; an incoming transfer carries the date of its outgoing leg, so the transfers
inside any scope net to zero within each year. Titles convert egresses with the program's lag distribution and linked share, in expectation,
and are never taken from the stock again.

Index 0 of every output is the deterministic expectation (Dirichlet means, real-valued stocks, no rounding); indices ``1..R`` are Monte Carlo
realizations. ``SeedSequence(semilla)`` spawns two streams: parameter draws (one Dirichlet row per realization, program and slot, drawn up front
and independent of the stocks and of the levers, so two scenarios run with the same seed share them: common random numbers) and process draws
(multinomial events on integer stocks, stochastic rounding of fractional entrants, multinomial split of transferees). Realizations run in fixed
blocks of ``_BLOQUE``, each with its own child of the process stream, on a thread pool (numpy releases the GIL while drawing): the result
depends only on the inputs and the seed, never on the number of threads.
"""
from __future__ import annotations

import os
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Callable, Dict, List, Optional, Sequence, Tuple

import numpy as np

VERSION_MOTOR = "1.0.0"
EVENTOS = ("egreso", "cambio_programa", "eliminacion", "dejo_ucn", "sigue")
_EGRESO, _CAMBIO, _ELIMINACION, _DEJO, _SIGUE = range(5)
_FLUJOS = ("ingresos", "traslados_entrantes", "egresos", "cambio_programa", "eliminacion", "dejo_ucn")
_SERIES = ("matricula_activa", "ingresos", "traslados_entrantes", "egresos", "titulados", "cambio_programa", "eliminacion", "dejo_ucn")
_BLOQUE = 16  # realizations per block; part of the random stream layout, so changing it changes the draws of a seed
_HILOS = max(1, min(8, os.cpu_count() or 1))
_SOLO_SIGUE = np.array([0.0, 0.0, 0.0, 0.0, 1.0])


@dataclass(frozen=True, eq=False)
class DatosMotor:
    """Engine inputs of one data version. ``alfa`` rows past a program's ``j_max`` repeat its tail row; ``destinos`` rows add up to 1 (last
    column = out of scope; an all-zero row means every transfer leaves the scope); ``rezago[p, l]`` is the share of titles ``l`` semesters after
    the egress and ``prop_titulo[p]`` the share of egresses that get a title."""

    programas: Tuple[str, ...]
    facultad: Tuple[str, ...]
    sede: Tuple[str, ...]
    duracion_nominal: np.ndarray  # (P,)
    alfa: np.ndarray  # (P, J, 5), EVENTOS order
    stock: np.ndarray  # (P, J)
    destinos: np.ndarray  # (P, P + 1)
    rezago: np.ndarray  # (P, L)
    prop_titulo: np.ndarray  # (P,)
    corte: str


@dataclass(frozen=True, eq=False)
class Ajustes:
    """Scenario inputs: ``ingresos[a, p]`` entrants of each projected year (``anios`` order; the cut year is unused) and ``mult[s, p, j, k]``
    multipliers of the four events of each projected semester (the ``sigue`` column is ignored and recomputed)."""

    ingresos: np.ndarray  # (A, P)
    mult: np.ndarray  # (S, P, J, 5)


@dataclass(eq=False)
class Proyeccion:
    """Projection by year and program; index 0 of the realization axis is the expectation. ``cohortes[c, a]`` (expectation only) is the active
    stock of entry cohort ``cohortes_anios[c]`` in year ``anios[a]``. ``saturada[p]``: a lever pushed some event row of ``p`` above 1 in the
    expectation and it was rescaled. ``semestral`` (on request) holds the per-semester stock carried into each semester, ``(R+1, S+1, P)``, and
    the per-semester flows, ``(R+1, S, P)``."""

    anios: List[int]
    periodos: List[str]
    matricula_activa: np.ndarray
    ingresos: np.ndarray
    traslados_entrantes: np.ndarray
    egresos: np.ndarray
    titulados: np.ndarray
    cambio_programa: np.ndarray
    eliminacion: np.ndarray
    dejo_ucn: np.ndarray
    flujo_traslados: np.ndarray  # (R+1, A, P, P+1) float32
    cohortes: np.ndarray
    cohortes_anios: List[int]
    saturada: np.ndarray
    semestral: Optional[Dict[str, np.ndarray]] = None


@dataclass(frozen=True)
class _Calendario:
    anios: List[int]
    periodos: List[str]
    anio_sem: np.ndarray  # (S,) year index of each semester
    es_10: np.ndarray  # (S,) the semester is AAAA10
    cohortes_anios: List[int]
    cohorte_slot: np.ndarray  # (J,) cohort index of each slot of the initial stock
    cohorte_ingreso: np.ndarray  # (A,) cohort index of each year's new cohort
    cohorte_llegada: np.ndarray  # (S,) cohort index of the transferees moved in each semester (they arrive the next one)


def _calendario(corte: str, semestres: int, j: int) -> _Calendario:
    """Semester ordinals: ``2 * AAAA`` for ``AAAA10`` and ``2 * AAAA + 1`` for ``AAAA20``. Slot ``j`` at risk in the first projected semester
    had its slot-1 period ``j - 1`` semesters earlier (the cut period minus ``j - 2``); an ``AAAA20`` slot-1 period belongs to cohort ``AAAA+1``.
    Transferees join the cohort of the calendar year of their arrival semester."""
    y0 = int(corte[:4])
    ords = 2 * y0 + 1 + np.arange(semestres)
    anio = ords // 2
    anios = list(range(y0, int(anio[-1]) + 1))
    entrada_slot = (2 * y0 + 2 - np.arange(1, j + 1))
    entrada_slot = entrada_slot // 2 + entrada_slot % 2
    llegada = (ords + 1) // 2
    primero = int(entrada_slot.min())
    ultimo = max(int(entrada_slot.max()), anios[-1], int(llegada.max()))
    return _Calendario(
        anios=anios, periodos=[f"{o // 2}{'20' if o % 2 else '10'}" for o in ords.tolist()], anio_sem=anio - y0, es_10=ords % 2 == 0,
        cohortes_anios=list(range(primero, ultimo + 1)), cohorte_slot=entrada_slot - primero,
        cohorte_ingreso=np.asarray(anios) - primero, cohorte_llegada=llegada - primero)


def _arreglo(nombre: str, valor, forma: Tuple[int, ...]) -> np.ndarray:
    x = np.asarray(valor, dtype=float)
    if x.shape != forma:
        raise ValueError(f"{nombre} must have shape {forma}, got {x.shape}")
    if not np.all(np.isfinite(x)) or np.any(x < 0):
        raise ValueError(f"{nombre} must be finite and non-negative")
    return x


def _validar(datos: DatosMotor, ajustes: Ajustes, semestres: int, realizaciones: int):
    if int(semestres) != semestres or semestres < 1:
        raise ValueError("semestres must be a positive integer")
    if int(realizaciones) != realizaciones or realizaciones < 0:
        raise ValueError("realizaciones must be a non-negative integer")
    corte = str(datos.corte)
    if len(corte) != 6 or not corte.isdigit() or not corte.endswith("10"):
        raise ValueError(f"corte must be an AAAA10 period, got {corte!r}")
    stock = np.asarray(datos.stock, dtype=float)
    if stock.ndim != 2 or 0 in stock.shape:
        raise ValueError("stock must be a non-empty (P, J) array")
    p, j = stock.shape
    for nombre in ("programas", "facultad", "sede"):
        if len(getattr(datos, nombre)) != p:
            raise ValueError(f"{nombre} must have {p} entries")
    stock = _arreglo("stock", stock, (p, j))
    _arreglo("duracion_nominal", datos.duracion_nominal, (p,))
    alfa = _arreglo("alfa", datos.alfa, (p, j, 5))
    destinos = _arreglo("destinos", datos.destinos, (p, p + 1))
    rezago = np.asarray(datos.rezago, dtype=float)
    rezago = _arreglo("rezago", rezago, (p, rezago.shape[-1] if rezago.ndim == 2 else -1))
    if np.any(rezago.sum(1) > 1.0 + 1e-9):
        raise ValueError("rezago rows must add up to at most 1")
    prop_titulo = _arreglo("prop_titulo", datos.prop_titulo, (p,))
    if np.any(prop_titulo > 1.0):
        raise ValueError("prop_titulo must be in [0, 1]")
    cal = _calendario(corte, int(semestres), j)
    ingresos = _arreglo("ingresos", ajustes.ingresos, (len(cal.anios), p))
    mult = _arreglo("mult", ajustes.mult, (int(semestres), p, j, 5))
    total = destinos.sum(1, keepdims=True)
    fuera = np.zeros(p + 1)
    fuera[-1] = 1.0
    destinos = np.where(total > 0, destinos / np.where(total > 0, total, 1.0), fuera)
    return cal, stock, alfa, destinos, rezago, prop_titulo, ingresos, mult


def _medias(alfa: np.ndarray) -> np.ndarray:
    """Dirichlet means; an all-zero row stays (``sigue`` = 1)."""
    total = alfa.sum(-1, keepdims=True)
    return np.where(total > 0, alfa / np.where(total > 0, total, 1.0), _SOLO_SIGUE)


def _sortear_parametros(alfa: np.ndarray, realizaciones: int, rng: np.random.Generator) -> np.ndarray:
    """``(R, P, J, 5)`` Dirichlet(``alfa``) draws as normalized gamma draws; a row whose draws are all zero keeps its mean."""
    g = rng.standard_gamma(np.broadcast_to(alfa, (realizaciones,) + alfa.shape))
    total = g.sum(-1, keepdims=True)
    return np.where(total > 0, g / np.where(total > 0, total, 1.0), _medias(alfa))


def _tasas_semestre(tasas: np.ndarray, mult: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    """Events times ``mult``; a row whose events exceed 1 is rescaled to add up to 1 (``sigue`` = 0). ``sigue`` is always ``1 - events``.
    Returns the rates and the rows that were rescaled."""
    eventos = tasas[..., :_SIGUE] * mult[..., :_SIGUE]
    total = eventos.sum(-1, keepdims=True)
    exceso = total > 1.0
    eventos = np.where(exceso, eventos / np.where(exceso, total, 1.0), eventos)
    sigue = np.clip(1.0 - eventos.sum(-1, keepdims=True), 0.0, 1.0)
    return np.concatenate([eventos, sigue], axis=-1), exceso[..., 0]


class _Esperanza:
    """Deterministic path: expected events, expected split of transferees, no rounding."""

    def entero(self, x: np.ndarray, forma: Tuple[int, ...]) -> np.ndarray:
        return np.broadcast_to(x, forma).astype(float)

    def eventos(self, x: np.ndarray, h: np.ndarray) -> np.ndarray:
        return x[..., None] * h

    def repartir(self, n: np.ndarray, destinos: np.ndarray) -> np.ndarray:
        return n[..., None] * destinos


class _Azar:
    """Monte Carlo path: integer stocks moved with multinomial draws from one process stream."""

    def __init__(self, rng: np.random.Generator):
        self.rng = rng

    def entero(self, x: np.ndarray, forma: Tuple[int, ...]) -> np.ndarray:
        base = np.floor(x)
        return (base + (self.rng.random(forma) < (x - base))).astype(np.int64)

    def eventos(self, x: np.ndarray, h: np.ndarray) -> np.ndarray:
        return self.rng.multinomial(x, h)

    def repartir(self, n: np.ndarray, destinos: np.ndarray) -> np.ndarray:
        return self.rng.multinomial(n, destinos)


def _trayectoria(x: np.ndarray, tasas: np.ndarray, cal: _Calendario, ingresos: np.ndarray, mult: np.ndarray, cambia_mult: np.ndarray,
                 destinos: np.ndarray, sorteo, salida: Dict[str, np.ndarray], semestral: Optional[Dict[str, np.ndarray]],
                 cohortes: Optional[np.ndarray]) -> np.ndarray:
    """Runs every semester on ``x``. Monte Carlo: ``x`` is ``(b, P, J)`` (one row per realization). Expectation: ``x`` is ``(C, P, J)`` (one row
    per entry cohort, filled in ``cohortes``) and outputs are summed over cohorts. ``salida`` and ``semestral`` are views of the output rows of
    this batch. Rates are recomputed only in the semesters where ``cambia_mult``. Returns the programs with a rescaled row."""
    p = destinos.shape[0]
    reducir: Callable[[np.ndarray], np.ndarray] = (lambda a: a.sum(0, keepdims=True)) if cohortes is not None else (lambda a: a)
    filas = 1 if cohortes is not None else x.shape[0]
    saturada = np.zeros(p, dtype=bool)

    def lugar(c: int) -> slice:
        return slice(c, c + 1) if cohortes is not None else slice(None)

    def medir(a: int) -> None:
        salida["matricula_activa"][:, a] = reducir(x.sum(-1))
        if cohortes is not None:
            cohortes[:, a] = x.sum((1, 2))

    medir(0)
    for s in range(len(cal.periodos)):
        a = int(cal.anio_sem[s])
        if semestral is not None:
            semestral["stock"][:, s] = reducir(x.sum(-1))
        if cal.es_10[s]:
            entran = sorteo.entero(ingresos[a], (filas, p))
            x[lugar(int(cal.cohorte_ingreso[a])), :, 0] += entran
            salida["ingresos"][:, a] += entran
            if semestral is not None:
                semestral["ingresos"][:, s] = entran
        if cambia_mult[s]:
            h, exceso = _tasas_semestre(tasas, mult[s])
            saturada |= exceso.any(axis=(0, 2))
        eventos = sorteo.eventos(x, h)  # (rows, P, J, 5)
        por_programa = reducir(eventos.sum(-2))  # (filas, P, 5)
        traslados = sorteo.repartir(por_programa[..., _CAMBIO], destinos)  # (filas, P, P + 1)
        llegan = traslados[..., :p].sum(-2)  # (filas, P)
        siguen = eventos[..., _SIGUE]
        x = np.zeros_like(x)
        x[..., 1:] = siguen[..., :-1]
        x[..., -1] += siguen[..., -1]
        x[lugar(int(cal.cohorte_llegada[s])), :, 0] += llegan
        flujos = {"traslados_entrantes": llegan, "egresos": por_programa[..., _EGRESO], "cambio_programa": por_programa[..., _CAMBIO],
                  "eliminacion": por_programa[..., _ELIMINACION], "dejo_ucn": por_programa[..., _DEJO]}
        for nombre, valor in flujos.items():
            salida[nombre][:, a] += valor
            if semestral is not None:
                semestral[nombre][:, s] = valor
        salida["flujo_traslados"][:, a] += traslados
        salida["egresos_sem"][:, s] = por_programa[..., _EGRESO]
        if cal.es_10[s]:
            medir(a)
    if semestral is not None:
        semestral["stock"][:, -1] = reducir(x.sum(-1))
    return saturada


def _anual(por_semestre: np.ndarray, anio_sem: np.ndarray, anios: int) -> np.ndarray:
    salida = np.zeros((por_semestre.shape[0], anios) + por_semestre.shape[2:])
    for a in range(anios):
        salida[:, a] = por_semestre[:, anio_sem == a].sum(1)
    return salida


def _titulados(egresos_sem: np.ndarray, rezago: np.ndarray, prop_titulo: np.ndarray, cal: _Calendario) -> np.ndarray:
    """Expected titles by year of the title semester: egresses of semester ``s`` give ``rezago[p, l] * prop_titulo[p]`` titles in ``s + l``;
    titles past the horizon are dropped."""
    semestres = egresos_sem.shape[1]
    peso = rezago * prop_titulo[:, None]
    por_semestre = np.zeros_like(egresos_sem)
    for rezago_l in range(min(peso.shape[1], semestres)):
        por_semestre[:, rezago_l:] += egresos_sem[:, :semestres - rezago_l] * peso[:, rezago_l]
    return _anual(por_semestre, cal.anio_sem, len(cal.anios))


def proyectar(datos: DatosMotor, ajustes: Ajustes, semestres: int, realizaciones: int, semilla: int, *,
              semestral: bool = False) -> Proyeccion:
    """Projects ``semestres`` semesters after the cut: the expectation (index 0) and ``realizaciones`` seeded Monte Carlo paths."""
    cal, stock, alfa, destinos, rezago, prop_titulo, ingresos, mult = _validar(datos, ajustes, semestres, realizaciones)
    p, j = stock.shape
    anios, filas = len(cal.anios), realizaciones + 1
    semilla_parametros, semilla_proceso = np.random.SeedSequence(semilla).spawn(2)
    tasas = _sortear_parametros(alfa, realizaciones, np.random.default_rng(semilla_parametros))

    salida = {nombre: np.zeros((filas, anios, p)) for nombre in ("matricula_activa",) + _FLUJOS}
    salida["flujo_traslados"] = np.zeros((filas, anios, p, p + 1), dtype=np.float32)
    salida["egresos_sem"] = np.zeros((filas, semestres, p))
    detalle = None
    if semestral:
        detalle = {nombre: np.zeros((filas, semestres, p)) for nombre in _FLUJOS}
        detalle["stock"] = np.zeros((filas, semestres + 1, p))

    def vista(d: Optional[Dict[str, np.ndarray]], filas_: slice) -> Optional[Dict[str, np.ndarray]]:
        return None if d is None else {k: v[filas_] for k, v in d.items()}

    cohortes = np.zeros((len(cal.cohortes_anios), anios))
    x = np.zeros((len(cal.cohortes_anios), p, j))
    x[cal.cohorte_slot, :, np.arange(j)] = stock.T
    cambia_mult = np.r_[True, np.any(mult[1:] != mult[:-1], axis=(1, 2, 3))]
    saturada = _trayectoria(x, _medias(alfa)[None], cal, ingresos, mult, cambia_mult, destinos, _Esperanza(), vista(salida, slice(0, 1)),
                            vista(detalle, slice(0, 1)), cohortes)

    bloques = [(inicio, min(inicio + _BLOQUE, realizaciones)) for inicio in range(0, realizaciones, _BLOQUE)]
    hijos = semilla_proceso.spawn(len(bloques)) if bloques else []

    def correr(bloque: Tuple[int, int], hijo: np.random.SeedSequence) -> None:
        inicio, fin = bloque
        sorteo = _Azar(np.random.default_rng(hijo))
        filas_ = slice(1 + inicio, 1 + fin)
        _trayectoria(sorteo.entero(stock, (fin - inicio, p, j)), tasas[inicio:fin], cal, ingresos, mult, cambia_mult, destinos, sorteo,
                     vista(salida, filas_), vista(detalle, filas_), None)

    if len(bloques) > 1 and _HILOS > 1:
        with ThreadPoolExecutor(max_workers=min(_HILOS, len(bloques))) as pool:
            list(pool.map(correr, bloques, hijos))
    else:
        for bloque, hijo in zip(bloques, hijos):
            correr(bloque, hijo)

    return Proyeccion(
        anios=list(cal.anios), periodos=list(cal.periodos), matricula_activa=salida["matricula_activa"], ingresos=salida["ingresos"],
        traslados_entrantes=salida["traslados_entrantes"], egresos=salida["egresos"],
        titulados=_titulados(salida["egresos_sem"], rezago, prop_titulo, cal), cambio_programa=salida["cambio_programa"],
        eliminacion=salida["eliminacion"], dejo_ucn=salida["dejo_ucn"], flujo_traslados=salida["flujo_traslados"], cohortes=cohortes,
        cohortes_anios=list(cal.cohortes_anios), saturada=saturada, semestral=detalle)


def agregar(proy: Proyeccion, idx: Sequence[int]) -> Dict[str, np.ndarray]:
    """``(R+1, A)`` series of the scope ``idx``. Transfers whose origin and destination are both in the scope are internal: they leave both
    ``cambio_programa`` and ``traslados_entrantes`` of the scope (clipped at 0 against float32 rounding of ``flujo_traslados``)."""
    idx = np.unique(np.asarray(list(idx), dtype=np.int64))
    salida = {nombre: getattr(proy, nombre)[..., idx].sum(-1) for nombre in _SERIES}
    interno = np.sum(proy.flujo_traslados[:, :, idx[:, None], idx[None, :]], axis=(-2, -1), dtype=np.float64)
    for nombre in ("cambio_programa", "traslados_entrantes"):
        salida[nombre] = np.maximum(salida[nombre] - interno, 0.0)
    return salida
