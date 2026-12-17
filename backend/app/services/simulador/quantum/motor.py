"""Cohort-component enrollment engine of DAI Quantum: pure numpy, no I/O, no SQL.

State: ``stock[p, j - 1]`` is the number of people of program ``p`` at risk in slot ``j`` at the start of the semester after the cut. The cut
must be an ``AAAA10`` period, so the first projected semester is ``AAAA20``. A horizon of ``H`` years runs ``semestres_del_horizonte(H) = 2H + 1``
semesters (``AAAA20`` of the cut year, then both semesters of each projected year), so only the cut year is partial. One step is one semester:

1. in an ``AAAA10`` semester the new cohort ``ingresos[a]`` enters slot 1 (``ingresos[0]`` is never used: that cohort is already in the stock);
2. the people of each slot split into the five ``EVENTOS`` with that slot's probabilities, after the lever multipliers;
3. survivors move to ``j + 1``; the last slot is the tail and keeps its survivors;
4. ``cambio_programa`` events are split with ``destinos``: the in-scope part is at risk in slot 1 of the destination from the next semester on,
   the last column (out of scope) leaves the system.

Annual figures: the stock of year ``a`` is taken right after the step of ``a``10 (for the cut year, the initial stock). ``matricula_activa[a]``
is the ENROLLMENT of ``a``10 when the data version describes it (``DatosMotor.matriculados``, D157; see ``Matriculados``), else that stock; the
enrollment is read from the stock and the egresses and never changes them, so the flows still close on the stock. The flows of a year
add up its two semesters and are dated by the semester of the event; an incoming transfer carries the date of its outgoing leg, so the transfers
inside any scope net to zero within each year. Transfer flows are kept only on the edges of ``destinos`` (its non-zero entries). Titles convert
egresses with the program's lag distribution and linked share, in expectation, and are never taken from the stock again.

Entry cohorts (expectation only): the year of a person's slot-1 semester, where an ``AAAA20`` semester belongs to cohort ``AAAA+1``. The same
rule places the cut stock, the new cohorts (``AAAA10`` -> ``AAAA``) and the transferees (their slot-1 semester is the arrival semester).

Index 0 of every output is the deterministic expectation (Dirichlet means, real-valued stocks, no rounding); indices ``1..R`` are Monte Carlo
realizations. ``SeedSequence(semilla)`` spawns two streams: parameter draws (one Dirichlet row per realization, program and slot, drawn up front
and independent of the stocks and of the levers, so two scenarios run with the same seed share them: common random numbers) and process draws
(multinomial events on integer stocks, stochastic rounding of fractional entrants, multinomial split of transferees). Realizations run in fixed
blocks of ``_BLOQUE``, each with its own child of the process stream, on a thread pool of ``QUANTUM_HILOS`` threads (default
``min(8, cpu_count)``; numpy releases the GIL while drawing): the result depends only on the inputs and the seed, never on the number of threads.
"""
from __future__ import annotations

import os
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from typing import Callable, Dict, List, Literal, Optional, Sequence, Tuple, Union

import numpy as np

VERSION_MOTOR = "1.10.0"
EVENTOS = ("egreso", "cambio_programa", "eliminacion", "dejo_ucn", "sigue")
_EGRESO, _CAMBIO, _ELIMINACION, _DEJO, _SIGUE = range(5)
_FLUJOS = ("ingresos", "traslados_entrantes", "egresos", "cambio_programa", "eliminacion", "dejo_ucn")
_SERIES = ("matricula_activa", "ingresos", "traslados_entrantes", "egresos", "titulados", "cambio_programa", "eliminacion", "dejo_ucn")
_COHORTES = ("cohortes_activos", "cohortes_egresos", "cohortes_titulados")
_BLOQUE = 16  # realizations per block; part of the random stream layout, so changing it changes the draws of a seed
_BLOQUE_PARAMETROS = 64  # realizations per batch of parameter draws (bounds the peak memory; the stream is consumed in the same order)


def semestres_del_horizonte(horizonte_anios: int) -> int:
    """Semesters projected for a horizon of ``horizonte_anios`` years after an ``AAAA10`` cut: the cut year's ``AAAA20`` and the ``AAAA10`` and
    ``AAAA20`` of each projected year, so every projected year adds up its two semesters (the cut year has only one)."""
    return 2 * int(horizonte_anios) + 1


def _hilos() -> int:
    """Threads for the Monte Carlo blocks: ``QUANTUM_HILOS`` if it is a positive integer, else ``min(8, cpu_count)``."""
    try:
        valor = int(os.environ.get("QUANTUM_HILOS", ""))
    except ValueError:
        valor = 0
    return valor if valor >= 1 else max(1, min(8, os.cpu_count() or 1))
_SOLO_SIGUE = np.array([0.0, 0.0, 0.0, 0.0, 1.0])


GRUPOS_SLOT = (2, 4)  # enrolled shares by completed slots: 1-2, 3-4 and 5 or more


@dataclass(frozen=True, eq=False)
class Matriculados:
    """Who is enrolled in an ``AAAA10`` semester (D157), given the stock and the egresses. The stock holds open episodes: some are interrupted
    (not enrolled), a Plan Comun episode is enrolled under its specialty, and whoever egressed (complete curriculum) can stay enrolled until the
    degree exam without being in the stock. Enrollment of program ``d`` in year ``a``::

        sum_g stock[d, g] * en_carrera[d, g]  +  sum_e stock[otra_par[e, 0], g] * otra_parte[e, g]   (otra_par[e, 1] == d)
        + sum_l egresses[d, l semesters before] * permanencia[d, l]  +  fuera[d] * permanencia_fuera ** a

    ``g`` are the groups of ``GRUPOS_SLOT``. Transferees moved in that same semester are left out (they start in the next one and were counted in
    their origin). The cut year is not estimated: it is ``corte``, the enrollment on record."""

    corte: np.ndarray  # (P,) enrolled at the cut
    en_carrera: np.ndarray  # (P, G) share of the stock enrolled under its own code (with those who leave during the semester)
    otra_par: np.ndarray  # (E, 2) int: program of the episode, program of the enrollment
    otra_parte: np.ndarray  # (E, G)
    permanencia: np.ndarray  # (P, L) share still enrolled ``l`` semesters after the egress (0 past L)
    previos: np.ndarray  # (N, 4): program, entry cohort, lag at the cut, people who egressed up to the cut
    fuera: np.ndarray  # (P,) enrolled at the cut outside the modelled population (entered before 2015, mostly)
    permanencia_fuera: float  # yearly share of them still enrolled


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
    # Descriptive inputs of the radiography (never used by the engine): raw people at risk per slot (zero past the program's own ``j_max``; the
    # last own slot holds the pooled tail), own ``j_max`` and the rate source (``"propia"`` / ``"facultad"``). ``None`` when not available.
    n_riesgo: Optional[np.ndarray] = None  # (P, J)
    j_max: Optional[np.ndarray] = None  # (P,) int
    fuente: Optional[Tuple[str, ...]] = None
    matriculados: Optional[Matriculados] = None  # ``None`` (data versions before D157): the enrollment is the stock


@dataclass(frozen=True, eq=False)
class Ajustes:
    """Scenario inputs: ``ingresos[a, p]`` entrants of each projected year (``anios`` order; the cut year is unused) and ``mult[s, p, j, k]``
    multipliers of the four events of each projected semester (the ``sigue`` column is ignored and recomputed). ``titulacion[s, p]`` (optional,
    percentage points): added to ``prop_titulo[p]`` for the egresses of semester ``s`` (the share is clipped to ``[0, 1]``); it only moves the
    titles, never the stock nor the flows. ``None`` is the same as all zeros."""

    ingresos: np.ndarray  # (A, P)
    mult: np.ndarray  # (S, P, J, 5)
    titulacion: Optional[np.ndarray] = None  # (S, P) pp


@dataclass(eq=False)
class Proyeccion:
    """Projection by year and program; index 0 of the realization axis is the expectation. ``flujo_traslados[r, a, e]`` is the transfer flow
    on edge ``aristas[e] = (origin p, destination d)`` (``d == P``: out of scope). ``cohortes_activos``, ``cohortes_egresos`` and
    ``cohortes_titulados`` ``[c, a, p]`` (expectation only) are the enrollment, egresses and titles of entry cohort ``cohortes_anios[c]`` in
    calendar year ``anios[a]``. ``saturada[p]``: a lever pushed some event row of ``p`` above 1 in the expectation and it was rescaled.
    ``semestral`` (on request) holds the per-semester stock carried into each semester (before that semester's entrants), ``(R+1, S+1, P)``
    (the last entry is the stock after the last semester), and the per-semester flows, ``(R+1, S, P)``; with ``semestral="esperanza"`` only
    the expectation row is kept (first axis of length 1)."""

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
    flujo_traslados: np.ndarray  # (R+1, A, E)
    aristas: np.ndarray  # (E, 2) int
    cohortes_activos: np.ndarray  # (C, A, P)
    cohortes_egresos: np.ndarray  # (C, A, P)
    cohortes_titulados: np.ndarray  # (C, A, P)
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
    cohorte_llegada: np.ndarray  # (S,) cohort index of the transferees moved in each semester (they arrive in the next one)


def _calendario(corte: str, semestres: int, j: int) -> _Calendario:
    """Semester ordinals: ``2 * AAAA`` for ``AAAA10`` and ``2 * AAAA + 1`` for ``AAAA20``. Slot ``j`` at risk in the first projected semester
    had its slot-1 period ``j - 1`` semesters earlier (the cut period minus ``j - 2``); an ``AAAA20`` slot-1 period belongs to cohort ``AAAA+1``.
    Transferees moved in semester ``s`` have their slot 1 in ``s + 1`` and follow the same rule."""
    y0 = int(corte[:4])
    ords = 2 * y0 + 1 + np.arange(semestres)
    anio = ords // 2
    anios = list(range(y0, int(anio[-1]) + 1))
    def cohorte(ordinal: np.ndarray) -> np.ndarray:
        return ordinal // 2 + ordinal % 2

    entrada_slot = cohorte(2 * y0 + 2 - np.arange(1, j + 1))
    llegada = cohorte(ords + 1)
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


def _entero(nombre: str, valor, minimo: int) -> int:
    """``valor`` as an ``int`` (a whole float such as ``2.0`` is accepted); anything else raises ``ValueError``."""
    if isinstance(valor, (bool, np.bool_)) or not isinstance(valor, (int, float, np.integer, np.floating)):
        raise ValueError(f"{nombre} must be an integer, got {valor!r}")
    if not np.isfinite(valor) or int(valor) != valor or valor < minimo:
        raise ValueError(f"{nombre} must be an integer >= {minimo}, got {valor!r}")
    return int(valor)


def _validar(datos: DatosMotor, ajustes: Ajustes, semestres, realizaciones, semilla):
    semestres = _entero("semestres", semestres, 1)
    realizaciones = _entero("realizaciones", realizaciones, 0)
    semilla = _entero("semilla", semilla, 0)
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
    cal = _calendario(corte, semestres, j)
    ingresos = _arreglo("ingresos", ajustes.ingresos, (len(cal.anios), p))
    mult = _arreglo("mult", ajustes.mult, (semestres, p, j, 5))
    if ajustes.titulacion is not None:  # the share of each egress semester: ``prop_titulo`` plus the adjustment, in [0, 1]
        ajuste = np.asarray(ajustes.titulacion, dtype=float)
        if ajuste.shape != (semestres, p) or not np.all(np.isfinite(ajuste)):
            raise ValueError(f"titulacion must be a finite array of shape {(semestres, p)}, got {ajuste.shape}")
        prop_titulo = np.clip(prop_titulo[None, :] + ajuste / 100.0, 0.0, 1.0)
    total = destinos.sum(1, keepdims=True)
    fuera = np.zeros(p + 1)
    fuera[-1] = 1.0
    destinos = np.where(total > 0, destinos / np.where(total > 0, total, 1.0), fuera)
    return semestres, realizaciones, semilla, cal, stock, alfa, destinos, rezago, prop_titulo, ingresos, mult


def _medias(alfa: np.ndarray) -> np.ndarray:
    """Dirichlet means; an all-zero row stays (``sigue`` = 1)."""
    total = alfa.sum(-1, keepdims=True)
    return np.where(total > 0, alfa / np.where(total > 0, total, 1.0), _SOLO_SIGUE)


def _sortear_parametros(alfa: np.ndarray, realizaciones: int, rng: np.random.Generator) -> np.ndarray:
    """``(R, P, J, 5)`` Dirichlet(``alfa``) draws as normalized gamma draws, in batches of ``_BLOQUE_PARAMETROS`` realizations normalized in
    place (the peak is the output plus one batch); a row whose draws are all zero keeps its mean."""
    salida = np.empty((realizaciones,) + alfa.shape)
    medias = _medias(alfa)
    for inicio in range(0, realizaciones, _BLOQUE_PARAMETROS):
        lote = salida[inicio:inicio + _BLOQUE_PARAMETROS]
        lote[...] = rng.standard_gamma(np.broadcast_to(alfa, lote.shape))
        total = lote.sum(-1, keepdims=True)
        np.divide(lote, total, out=lote, where=total > 0)
        vacias = total[..., 0] == 0
        if vacias.any():
            lote[vacias] = np.broadcast_to(medias, lote.shape)[vacias]
    return salida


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
                 destinos: np.ndarray, aristas: np.ndarray, sorteo, salida: Dict[str, np.ndarray],
                 semestral: Optional[Dict[str, np.ndarray]], cohortes: Optional[Dict[str, np.ndarray]],
                 matriculados: Optional[Matriculados] = None) -> np.ndarray:
    """Runs every semester on ``x``. Monte Carlo: ``x`` is ``(b, P, J)`` (one row per realization). Expectation: ``x`` is ``(C, P, J)`` (one row
    per entry cohort; ``cohortes`` receives ``activos`` ``(C, A, P)`` and ``egresos_sem`` ``(C, S, P)``) and the other outputs are summed over
    cohorts. ``salida`` and ``semestral`` are views of the output rows of this batch. Rates are recomputed only in the semesters where
    ``cambia_mult``. Returns the programs with a rescaled row."""
    p = destinos.shape[0]
    reducir: Callable[[np.ndarray], np.ndarray] = (lambda a: a.sum(0, keepdims=True)) if cohortes is not None else (lambda a: a)
    filas = 1 if cohortes is not None else x.shape[0]
    saturada = np.zeros(p, dtype=bool)

    def lugar(c: int) -> slice:
        return slice(c, c + 1) if cohortes is not None else slice(None)

    def medir(a: int) -> None:
        por_programa = x.sum(-1) if matriculados is None else _matricula_del_stock(x, matriculados)
        salida["matricula_activa"][:, a] = reducir(por_programa)
        if cohortes is not None:
            cohortes["activos"][:, a] = por_programa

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
        por_fila = eventos.sum(-2)  # (rows, P, 5)
        por_programa = reducir(por_fila)  # (filas, P, 5)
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
        salida["flujo_traslados"][:, a] += traslados[..., aristas[:, 0], aristas[:, 1]]
        salida["egresos_sem"][:, s] = por_programa[..., _EGRESO]
        if cohortes is not None:
            cohortes["egresos_sem"][:, s] = por_fila[..., _EGRESO]
        if cal.es_10[s]:
            medir(a)
    if semestral is not None:
        semestral["stock"][:, -1] = reducir(x.sum(-1))
    return saturada


def _matricula_del_stock(x: np.ndarray, m: Matriculados) -> np.ndarray:
    """``(n, P)`` enrolled people of the stock ``x`` ``(n, P, J)`` after an ``AAAA10`` step; index ``k`` holds who completed ``k`` slots and index
    0 the transferees that only start in the next semester."""
    a, b = GRUPOS_SLOT
    grupos = np.stack([x[..., 1:a + 1].sum(-1), x[..., a + 1:b + 1].sum(-1), x[..., b + 1:].sum(-1)], axis=-1)  # (n, P, G)
    total = (grupos * m.en_carrera).sum(-1)
    if len(m.otra_par):
        np.add.at(total, (slice(None), m.otra_par[:, 1]), (grupos[:, m.otra_par[:, 0]] * m.otra_parte).sum(-1))
    return total


def _sumar_egresados(matricula: np.ndarray, egresos_sem: np.ndarray, m: Matriculados, por_cohorte: Optional[Sequence[int]]) -> None:
    """Adds to ``matricula`` ``(n, A, P)`` the people who egressed and are still enrolled, and those outside the population; ``egresos_sem`` is
    ``(n, S, P)``. Semester ``s`` is ``2a - 1 - s`` semesters before ``a``10. ``por_cohorte``: the cohort years of the first axis (a cohort not
    in it goes to the nearest one); ``None``: every row holds the whole population."""
    semestres, largo, p = egresos_sem.shape[1], m.permanencia.shape[1], matricula.shape[2]
    programa, cohorte, rezago = (m.previos[:, i].astype(np.int64) for i in range(3))
    fila = None if por_cohorte is None else np.clip(cohorte - por_cohorte[0], 0, len(por_cohorte) - 1)
    for a in range(matricula.shape[1]):
        for s in range(max(0, 2 * a - largo), min(semestres, 2 * a)):
            matricula[:, a] += egresos_sem[:, s] * m.permanencia[:, 2 * a - 1 - s]
        vivos = rezago + 2 * a < largo
        quedan = m.previos[vivos, 3] * m.permanencia[programa[vivos], rezago[vivos] + 2 * a]
        ajenos = m.fuera * m.permanencia_fuera ** a
        if fila is None:
            matricula[:, a] += np.bincount(programa[vivos], weights=quedan, minlength=p) + ajenos
        else:
            np.add.at(matricula, (fila[vivos], a, programa[vivos]), quedan)
            matricula[0, a] += ajenos


def _fijar_corte(matricula: np.ndarray, corte: np.ndarray, por_cohorte: bool) -> None:
    """The cut year is the enrollment on record: every realization takes it and the cohorts share it in proportion to their estimate."""
    if not por_cohorte:
        matricula[:, 0] = corte
        return
    total = matricula[:, 0].sum(0)
    matricula[:, 0] *= np.where(total > 0, corte / np.where(total > 0, total, 1.0), 0.0)
    matricula[0, 0] += np.where(total > 0, 0.0, corte)


def _anual(por_semestre: np.ndarray, anio_sem: np.ndarray, anios: int) -> np.ndarray:
    salida = np.zeros((por_semestre.shape[0], anios) + por_semestre.shape[2:])
    for a in range(anios):
        salida[:, a] = por_semestre[:, anio_sem == a].sum(1)
    return salida


def _titulados(egresos_sem: np.ndarray, rezago: np.ndarray, prop_titulo: np.ndarray, cal: _Calendario) -> np.ndarray:
    """Expected titles by year of the title semester: egresses of semester ``s`` give ``rezago[p, l] * prop_titulo`` titles in ``s + l``;
    titles past the horizon are dropped. ``prop_titulo`` is ``(P,)`` or, when a scenario adjusts it, ``(S, P)`` by egress semester."""
    semestres = egresos_sem.shape[1]
    prop = np.broadcast_to(prop_titulo, (semestres, rezago.shape[0]))
    por_semestre = np.zeros_like(egresos_sem)
    for rezago_l in range(min(rezago.shape[1], semestres)):
        por_semestre[:, rezago_l:] += egresos_sem[:, :semestres - rezago_l] * (rezago[:, rezago_l] * prop[:semestres - rezago_l])
    return _anual(por_semestre, cal.anio_sem, len(cal.anios))


def sortear_tasas(datos: DatosMotor, realizaciones: int, semilla: int) -> np.ndarray:
    """The ``(R, P, J, 5)`` parameter draws ``proyectar`` makes for ``semilla`` (they depend only on ``alfa``, the count and the seed, never on
    the levers): pass them as ``tasas`` to run several scenarios of one seed without drawing them again."""
    realizaciones = _entero("realizaciones", realizaciones, 0)
    semilla_parametros, _ = np.random.SeedSequence(_entero("semilla", semilla, 0)).spawn(2)
    return _sortear_parametros(np.asarray(datos.alfa, dtype=float), realizaciones, np.random.default_rng(semilla_parametros))


def proyectar(datos: DatosMotor, ajustes: Ajustes, semestres: int, realizaciones: int, semilla: int, *,
              semestral: Union[bool, Literal["esperanza"]] = False, tasas: Optional[np.ndarray] = None) -> Proyeccion:
    """Projects ``semestres`` semesters after the cut: the expectation (index 0) and ``realizaciones`` seeded Monte Carlo paths. Whole floats
    (``2.0``) are accepted for the three counts; anything else that is not a non-negative integer raises ``ValueError``. ``semestral``: keep
    the per-semester detail for every row (``True``) or for the expectation only (``"esperanza"``); it never changes the draws. ``tasas``: the
    parameter draws of ``sortear_tasas(datos, realizaciones, semilla)`` (same result, bitwise; they are not drawn again)."""
    (semestres, realizaciones, semilla, cal, stock, alfa, destinos, rezago, prop_titulo, ingresos,
     mult) = _validar(datos, ajustes, semestres, realizaciones, semilla)
    p, j = stock.shape
    anios, filas, n_cohortes = len(cal.anios), realizaciones + 1, len(cal.cohortes_anios)
    aristas = np.argwhere(destinos > 0)  # (E, 2): origin, destination (P = out of scope), row-major order
    semilla_parametros, semilla_proceso = np.random.SeedSequence(semilla).spawn(2)
    if tasas is None:
        tasas = _sortear_parametros(alfa, realizaciones, np.random.default_rng(semilla_parametros))
    elif np.shape(tasas) != (realizaciones,) + alfa.shape:
        raise ValueError(f"tasas must have shape {(realizaciones,) + alfa.shape}, got {np.shape(tasas)}")

    salida = {nombre: np.zeros((filas, anios, p)) for nombre in ("matricula_activa",) + _FLUJOS}
    salida["flujo_traslados"] = np.zeros((filas, anios, len(aristas)))
    salida["egresos_sem"] = np.zeros((filas, semestres, p))
    detalle = None
    if semestral:
        filas_detalle = 1 if semestral == "esperanza" else filas
        detalle = {nombre: np.zeros((filas_detalle, semestres, p)) for nombre in _FLUJOS}
        detalle["stock"] = np.zeros((filas_detalle, semestres + 1, p))

    def vista(d: Optional[Dict[str, np.ndarray]], filas_: slice) -> Optional[Dict[str, np.ndarray]]:
        return None if d is None else {k: v[filas_] for k, v in d.items()}

    cohortes = {"activos": np.zeros((n_cohortes, anios, p)), "egresos_sem": np.zeros((n_cohortes, semestres, p))}
    x = np.zeros((n_cohortes, p, j))
    x[cal.cohorte_slot, :, np.arange(j)] = stock.T
    cambia_mult = np.r_[True, np.any(mult[1:] != mult[:-1], axis=(1, 2, 3))]
    saturada = _trayectoria(x, _medias(alfa)[None], cal, ingresos, mult, cambia_mult, destinos, aristas, _Esperanza(),
                            vista(salida, slice(0, 1)), vista(detalle, slice(0, 1)), cohortes, datos.matriculados)

    bloques = [(inicio, min(inicio + _BLOQUE, realizaciones)) for inicio in range(0, realizaciones, _BLOQUE)]
    hijos = semilla_proceso.spawn(len(bloques)) if bloques else []

    def correr(bloque: Tuple[int, int], hijo: np.random.SeedSequence) -> None:
        inicio, fin = bloque
        sorteo = _Azar(np.random.default_rng(hijo))
        filas_ = slice(1 + inicio, 1 + fin)
        _trayectoria(sorteo.entero(stock, (fin - inicio, p, j)), tasas[inicio:fin], cal, ingresos, mult, cambia_mult, destinos, aristas,
                     sorteo, vista(salida, filas_), None if semestral == "esperanza" else vista(detalle, filas_), None, datos.matriculados)

    hilos = min(_hilos(), len(bloques))
    if hilos > 1:
        with ThreadPoolExecutor(max_workers=hilos) as pool:
            list(pool.map(correr, bloques, hijos))
    else:
        for bloque, hijo in zip(bloques, hijos):
            correr(bloque, hijo)

    if datos.matriculados is not None:
        for matricula, egresos_sem, anios_cohorte in ((salida["matricula_activa"], salida["egresos_sem"], None),
                                                      (cohortes["activos"], cohortes["egresos_sem"], cal.cohortes_anios)):
            _sumar_egresados(matricula, egresos_sem, datos.matriculados, anios_cohorte)
            _fijar_corte(matricula, datos.matriculados.corte, anios_cohorte is not None)

    return Proyeccion(
        anios=list(cal.anios), periodos=list(cal.periodos), matricula_activa=salida["matricula_activa"], ingresos=salida["ingresos"],
        traslados_entrantes=salida["traslados_entrantes"], egresos=salida["egresos"],
        titulados=_titulados(salida["egresos_sem"], rezago, prop_titulo, cal), cambio_programa=salida["cambio_programa"],
        eliminacion=salida["eliminacion"], dejo_ucn=salida["dejo_ucn"], flujo_traslados=salida["flujo_traslados"], aristas=aristas,
        cohortes_activos=cohortes["activos"], cohortes_egresos=_anual(cohortes["egresos_sem"], cal.anio_sem, anios),
        cohortes_titulados=_titulados(cohortes["egresos_sem"], rezago, prop_titulo, cal), cohortes_anios=list(cal.cohortes_anios),
        saturada=saturada, semestral=detalle)


def agregar(proy: Proyeccion, idx: Sequence[int]) -> Dict[str, np.ndarray]:
    """Series of the scope ``idx``: ``(R+1, A)`` for the yearly series and ``(C, A)`` for the cohort outputs. Transfers on an edge whose origin
    and destination are both in the scope are internal: they leave both ``cambio_programa`` and ``traslados_entrantes`` of the scope (the
    difference is clipped at 0 against float rounding)."""
    n_programas = proy.matricula_activa.shape[-1]
    idx = np.unique(np.asarray(list(idx), dtype=np.int64))
    if idx.size and (idx[0] < 0 or idx[-1] >= n_programas):
        raise ValueError(f"program indexes must be in [0, {n_programas})")
    salida = {nombre: getattr(proy, nombre)[..., idx].sum(-1) for nombre in _SERIES + _COHORTES}
    internas = np.isin(proy.aristas[:, 0], idx) & np.isin(proy.aristas[:, 1], idx)
    interno = proy.flujo_traslados[..., internas].sum(-1)
    for nombre in ("cambio_programa", "traslados_entrantes"):
        salida[nombre] = np.maximum(salida[nombre] - interno, 0.0)
    return salida
