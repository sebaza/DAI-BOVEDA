"""Scenario schema and levers of DAI Quantum: validation and translation of a user scenario into the engine's ``Ajustes``.

Calendar: the cut is ``AAAA10`` (year ``y0``); a horizon of ``H`` years gives ``S = 2H + 1`` semesters (``semestres_del_horizonte``) ordered
``y0 20, (y0+1) 10, (y0+1) 20, ..., (y0+H) 10, (y0+H) 20`` and ``A = H + 1`` years: every projected year holds both of its semesters.
Semester ``s`` belongs to year ``y0 + (s + 1) // 2``; the semester ``y0 20`` belongs to the cut year and no lever touches it.
Projected years are ``y0 + 1 ... y0 + H``. ``ingresos[a]`` is the cohort entering in year ``y0 + a`` (``ingresos[0]`` is unused by the engine).

Timing of a lever in a projected year ``y``: ``inmediata`` is in full from ``y0 + 1`` on; ``desde`` is in full from year ``desde``; ``gradual`` is
the fraction ``(y - desde + 1) / (hasta - desde + 1)`` for ``desde <= y <= hasta`` and in full after ``hasta``. Rate levers apply to both semesters
of an affected year; intake levers to the cohort entering in that year.

Rate levers scale only ``eliminacion`` + ``dejo_ucn`` (``retencion_primer_anio`` at slots 1-2, ``salida_posterior`` at slots >= 3) or only
``egreso`` (``egreso_oportuno`` at slots >= duracion_nominal - 1); ``cambio_programa`` is never touched. The two ``pp`` levers solve, per program
and per distinct year fraction, the factor ``f`` in ``[0, 20]`` by bisection on the base Dirichlet means so that the fresh-cohort retention (or
timely graduation) moves by the target; a target out of reach uses the closest bound and reports ``saturada:<cod>``.
"""
from __future__ import annotations

from typing import Dict, List, Literal, Sequence, Tuple

import numpy as np
from pydantic import BaseModel, Field

from .motor import Ajustes, DatosMotor, semestres_del_horizonte

TipoPalanca = Literal["matricula_nueva", "vacantes", "retencion_primer_anio", "salida_posterior", "egreso_oportuno", "arancel",
                      "cobertura_gratuidad", "becas_propias"]

# Allowed value of each lever that has a numeric range; ``vacantes`` only accepts the steps present in D131 for the program. The absolute
# intake lever (``matricula_nueva`` in ``absoluto``) adds its value to EACH program of the group with base entrants, bounded per program by
# ``TOPE_ABSOLUTO`` of that program's base entrants (see ``limite_absoluto``).
RANGOS: Dict[str, Tuple[float, float]] = {
    "matricula_nueva": (-50.0, 50.0), "salida_posterior": (-50.0, 50.0),
    "retencion_primer_anio": (-20.0, 20.0), "egreso_oportuno": (-20.0, 20.0),
    "arancel": (-30.0, 30.0), "cobertura_gratuidad": (-20.0, 20.0), "becas_propias": (-50.0, 50.0)}
_UNIDADES: Dict[str, Tuple[str, ...]] = {
    "matricula_nueva": ("absoluto", "porcentaje"), "vacantes": ("personas",), "retencion_primer_anio": ("pp",),
    "salida_posterior": ("porcentaje",), "egreso_oportuno": ("pp",), "arancel": ("porcentaje",), "cobertura_gratuidad": ("pp",),
    "becas_propias": ("porcentaje",)}
_EFECTO = ("retencion_primer_anio", "salida_posterior", "egreso_oportuno")
# Accounting levers of the revenue layer (``finanzas``): they never reach ``Ajustes`` nor the stock; they need the finance mart (stage 1).
CONTABLES = ("arancel", "cobertura_gratuidad", "becas_propias")
TOPE_ABSOLUTO = 0.5
MAX_PALANCAS = 50
MAX_SEMILLA = 2 ** 63 - 1
TOPE_REALIZACIONES_UCN = 1000
TOPE_REALIZACIONES = 2000
_F_MIN, _F_MAX = 0.0, 20.0
_TOLERANCIA = 1e-4 / 100.0  # 1e-4 percentage points, as a fraction
_ITERACIONES = 60
_EVENTOS_SALIDA = (2, 3)  # eliminacion, dejo_ucn
_EVENTOS_EGRESO = (0,)


class ErrorPalanca(Exception):
    """A scenario or lever that cannot be applied; ``mensaje`` is neutral Spanish shown to the user (HTTP 422)."""

    def __init__(self, campo: str, mensaje: str):
        super().__init__(f"{campo}: {mensaje}")
        self.campo = campo
        self.mensaje = mensaje


class Alcance(BaseModel):
    tipo: Literal["ucn", "sede", "facultad", "carreras"]
    valores: List[str] = Field(default_factory=list)


class Aplicacion(BaseModel):
    modo: Literal["inmediata", "desde", "gradual"]
    desde: int | None = None
    hasta: int | None = None


class Palanca(BaseModel):
    tipo: TipoPalanca
    alcance: Alcance
    valor: float
    unidad: Literal["absoluto", "porcentaje", "pp", "personas"]
    aplicacion: Aplicacion


class Escenario(BaseModel):
    nombre: str = Field(min_length=1, max_length=120)
    alcance_vista: Alcance
    horizonte_anios: Literal[1, 3, 5, 10, 15]
    palancas: List[Palanca] = Field(default_factory=list, max_length=MAX_PALANCAS)
    semilla: int = Field(ge=0, le=MAX_SEMILLA)  # stored as a Postgres bigint
    realizaciones: int = 500  # bounded by ``validar`` (1 .. the cap of the view scope), with a field-level message


# --------------------------------------------------------------------------------------------------------------------------------------------
# Scope and timing
# --------------------------------------------------------------------------------------------------------------------------------------------

def _indices(alcance: Alcance, datos: DatosMotor, campo: str) -> np.ndarray:
    """Indices of the programs of a scope; unknown values and empty selections are errors."""
    if alcance.tipo == "ucn":
        return np.arange(len(datos.programas))
    if not alcance.valores:
        raise ErrorPalanca(campo, "El alcance debe indicar al menos un valor.")
    atributo = {"sede": datos.sede, "facultad": datos.facultad, "carreras": datos.programas}[alcance.tipo]
    conocidos = set(atributo)
    desconocidos = sorted(v for v in set(alcance.valores) if v not in conocidos)
    if desconocidos:
        nombre = {"sede": "La sede", "facultad": "La facultad", "carreras": "El código de carrera"}[alcance.tipo]
        raise ErrorPalanca(campo, f"{nombre} no existe: {', '.join(desconocidos)}.")
    elegidos = set(alcance.valores)
    return np.array([i for i, v in enumerate(atributo) if v in elegidos], dtype=np.int64)


def _anios_proyectados(datos: DatosMotor, esc: Escenario) -> List[int]:
    y0 = int(str(datos.corte)[:4])
    return [y0 + a for a in range(1, esc.horizonte_anios + 1)]


def _validar_aplicacion(ap: Aplicacion, anios: Sequence[int]) -> None:
    primero, ultimo = anios[0], anios[-1]

    def en_rango(valor: int | None, nombre: str) -> int:
        if valor is None:
            raise ErrorPalanca("palancas", f"La aplicación indicada requiere el año «{nombre}».")
        if not primero <= valor <= ultimo:
            raise ErrorPalanca("palancas", f"El año «{nombre}» debe estar entre {primero} y {ultimo}.")
        return valor

    if ap.modo == "desde":
        en_rango(ap.desde, "desde")
    elif ap.modo == "gradual":
        desde, hasta = en_rango(ap.desde, "desde"), en_rango(ap.hasta, "hasta")
        if hasta < desde:
            raise ErrorPalanca("palancas", "El año «hasta» no puede ser anterior al año «desde».")


def _fracciones(ap: Aplicacion, anios: Sequence[int]) -> np.ndarray:
    """Share of the lever in force in each projected year (``anios`` order); the timing is assumed validated."""
    fr = np.zeros(len(anios))
    for i, y in enumerate(anios):
        if ap.modo == "inmediata":
            fr[i] = 1.0
        elif ap.modo == "desde":
            fr[i] = 1.0 if y >= ap.desde else 0.0
        elif y < ap.desde:
            fr[i] = 0.0
        elif y > ap.hasta:
            fr[i] = 1.0
        else:
            fr[i] = (y - ap.desde + 1) / (ap.hasta - ap.desde + 1)
    return fr


def limite_absoluto(idx: np.ndarray, ingresos_base: np.ndarray) -> Tuple[float, int | None]:
    """``(bound, index of the program that sets it)`` of the absolute intake lever on the programs ``idx``: ``TOPE_ABSOLUTO`` times the smallest
    positive base intake (programs without intake are not touched); ``(0.0, None)`` when no program of ``idx`` has intake."""
    base = np.asarray(ingresos_base, dtype=float)[idx]
    con = np.flatnonzero(base > 0)
    if con.size == 0:
        return 0.0, None
    k = con[np.argmin(base[con])]
    return float(TOPE_ABSOLUTO * base[k]), int(idx[k])


def _tramo(vacantes: Dict[str, List[dict]], cod: str, valor: float) -> dict | None:
    for tramo in vacantes.get(cod) or []:
        if abs(float(tramo.get("delta", np.nan)) - valor) < 1e-9:
            return tramo
    return None


# --------------------------------------------------------------------------------------------------------------------------------------------
# Validation
# --------------------------------------------------------------------------------------------------------------------------------------------

def validar(esc: Escenario, datos: DatosMotor, vacantes: Dict[str, List[dict]], ingresos_base: np.ndarray | None = None) -> None:
    """Raises ``ErrorPalanca`` for anything the engine should not be asked to run; returns ``None`` otherwise. ``ingresos_base`` (one entry per
    program) bounds the absolute intake lever; without it that bound is not checked."""
    tope = TOPE_REALIZACIONES_UCN if esc.alcance_vista.tipo == "ucn" else TOPE_REALIZACIONES
    if not 1 <= esc.realizaciones <= tope:
        raise ErrorPalanca("realizaciones", f"El número de realizaciones debe estar entre 1 y {tope} para este alcance.")
    _indices(esc.alcance_vista, datos, "alcance_vista")
    anios = _anios_proyectados(datos, esc)
    usos: Dict[Tuple[int, int], set] = {}  # (program, year) -> intake levers touching it
    for lever in esc.palancas:
        if lever.unidad not in _UNIDADES[lever.tipo]:
            permitidas = " o ".join(_UNIDADES[lever.tipo])
            raise ErrorPalanca("palancas", f"La palanca «{lever.tipo}» se expresa en {permitidas}, no en {lever.unidad}.")
        if not np.isfinite(lever.valor):
            raise ErrorPalanca("palancas", f"El valor de «{lever.tipo}» debe ser un número finito.")
        if lever.tipo in RANGOS and not (lever.tipo == "matricula_nueva" and lever.unidad == "absoluto"):
            minimo, maximo = RANGOS[lever.tipo]
            if not minimo <= lever.valor <= maximo:
                raise ErrorPalanca("palancas", f"El valor de «{lever.tipo}» debe estar entre {minimo:g} y {maximo:g}.")
        _validar_aplicacion(lever.aplicacion, anios)
        idx = _indices(lever.alcance, datos, "palancas")
        if lever.tipo == "matricula_nueva" and lever.unidad == "absoluto" and ingresos_base is not None:
            tope, quien = limite_absoluto(idx, ingresos_base)
            if quien is None:
                raise ErrorPalanca("palancas", "Ninguna carrera del alcance tiene ingresos base: «matricula_nueva» en personas no se puede aplicar.")
            if abs(lever.valor) > tope + 1e-9:
                raise ErrorPalanca("palancas", f"El valor de «matricula_nueva» en personas se suma a cada carrera y debe estar entre {-tope:g} y "
                                               f"{tope:g}: el 50 % de los ingresos base de la carrera {datos.programas[quien]}, la de menos ingresos "
                                               "del alcance.")
        if lever.tipo == "vacantes":
            for i in idx:
                cod = datos.programas[i]
                if not vacantes.get(cod):
                    raise ErrorPalanca("palancas", f"La carrera {cod} no tiene tramos de vacantes disponibles.")
                if _tramo(vacantes, cod, lever.valor) is None:
                    raise ErrorPalanca("palancas", f"La carrera {cod} no tiene un tramo de vacantes con variación {lever.valor:g}.")
        if lever.tipo in ("vacantes", "matricula_nueva"):
            fr = _fracciones(lever.aplicacion, anios)
            for i in idx:
                for k, y in enumerate(anios):
                    if fr[k] > 0:
                        usos.setdefault((int(i), y), set()).add(lever.tipo)
    for (i, y), tipos in sorted(usos.items()):
        if len(tipos) > 1:
            raise ErrorPalanca("palancas", f"La carrera {datos.programas[i]} tiene vacantes y matrícula nueva en {y}; use solo una de las dos.")


# --------------------------------------------------------------------------------------------------------------------------------------------
# Rate levers
# --------------------------------------------------------------------------------------------------------------------------------------------

def _medias(alfa: np.ndarray) -> np.ndarray:
    total = alfa.sum(-1, keepdims=True)
    solo_sigue = np.array([0.0, 0.0, 0.0, 0.0, 1.0])
    return np.where(total > 0, alfa / np.where(total > 0, total, 1.0), solo_sigue)


def _tope_factor(medias: np.ndarray, eventos: Tuple[int, ...]) -> np.ndarray:
    """Largest factor on ``eventos`` that keeps each ``(p, j)`` row of event probabilities within 1 (``inf`` if the events are impossible)."""
    afectado = medias[..., list(eventos)].sum(-1)
    otros = medias[..., :4].sum(-1) - afectado
    holgura = np.clip(1.0 - otros, 0.0, None)
    with np.errstate(divide="ignore", invalid="ignore"):
        return np.where(afectado > 0, holgura / np.where(afectado > 0, afectado, 1.0), np.inf)


def _mascara_slots(tipo: str, duracion: np.ndarray, j: int) -> np.ndarray:
    """``(n, J)`` boolean: slots (0-based) where the lever applies for programs with nominal duration ``duracion`` (semesters)."""
    slot = np.arange(j)[None, :]
    if tipo == "retencion_primer_anio":
        return np.broadcast_to(slot < 2, (len(duracion), j))
    if tipo == "salida_posterior":
        return np.broadcast_to(slot >= 2, (len(duracion), j))
    return (slot >= (duracion[:, None] - 2)) | (slot == j - 1)  # slot number j + 1 >= duracion - 1; the tail slot stands for every later one


def _curva(tipo: str, medias: np.ndarray, tope: np.ndarray, duracion: np.ndarray, f: np.ndarray) -> np.ndarray:
    """Cumulative incidence (competing risks) of a fresh cohort under factor ``f`` per program: exits (eliminacion + dejo_ucn) over slots 1-2 for
    the retention lever, egreso up to slot ``duracion + 2`` for the timely-graduation lever. Increasing in ``f``."""
    n, j = medias.shape[:2]
    slots = 2 if tipo == "retencion_primer_anio" else int(duracion.max()) + 2
    aplica_slot = _mascara_slots(tipo, duracion, j)
    eventos = _EVENTOS_SALIDA if tipo == "retencion_primer_anio" else _EVENTOS_EGRESO
    vivo, acumulado = np.ones(n), np.zeros(n)
    for k in range(slots):
        jj = min(k, j - 1)
        ev = medias[:, jj, :4].copy()
        fe = np.where(aplica_slot[:, jj], np.minimum(f, tope[:, jj]), 1.0)
        ev[:, list(eventos)] *= fe[:, None]
        en_riesgo = vivo if tipo == "retencion_primer_anio" else vivo * (k + 1 <= duracion + 2)
        acumulado += en_riesgo * ev[:, list(eventos)].sum(-1)
        vivo = vivo * np.clip(1.0 - ev.sum(-1), 0.0, 1.0)
    return acumulado


def _resolver_f(tipo: str, medias: np.ndarray, tope: np.ndarray, duracion: np.ndarray, objetivo_pp: float) -> Tuple[np.ndarray, np.ndarray]:
    """Factor ``f`` per program that moves retention (or timely graduation) by ``objetivo_pp`` percentage points, and which programs saturated."""
    n = medias.shape[0]
    if objetivo_pp == 0.0:
        return np.ones(n), np.zeros(n, dtype=bool)
    base = _curva(tipo, medias, tope, duracion, np.ones(n))
    meta = base - objetivo_pp / 100.0 if tipo == "retencion_primer_anio" else base + objetivo_pp / 100.0
    en_cero = _curva(tipo, medias, tope, duracion, np.full(n, _F_MIN))
    en_tope = _curva(tipo, medias, tope, duracion, np.full(n, _F_MAX))
    bajo, alto = np.full(n, _F_MIN), np.full(n, _F_MAX)
    for _ in range(_ITERACIONES):
        medio = (bajo + alto) / 2.0
        por_debajo = _curva(tipo, medias, tope, duracion, medio) < meta
        bajo = np.where(por_debajo, medio, bajo)
        alto = np.where(por_debajo, alto, medio)
    f = (bajo + alto) / 2.0
    f = np.where(meta <= en_cero + _TOLERANCIA, _F_MIN, np.where(meta >= en_tope - _TOLERANCIA, _F_MAX, f))
    saturada = (meta < en_cero - _TOLERANCIA) | (meta > en_tope + _TOLERANCIA)
    return f, saturada


def _aplicar_factor(mult: np.ndarray, semestres: np.ndarray, indices: np.ndarray, tipo: str, factor: np.ndarray, medias: np.ndarray,
                    duracion: np.ndarray) -> np.ndarray:
    """Multiplies the events of ``tipo`` of programs ``indices`` by ``factor`` (per program) in ``semestres``, clipped so that no mean row exceeds
    1. Returns the programs where the clip was active."""
    eventos = _EVENTOS_EGRESO if tipo == "egreso_oportuno" else _EVENTOS_SALIDA
    tope = _tope_factor(medias[indices], eventos)
    slots = _mascara_slots(tipo, duracion[indices], medias.shape[1])
    recortada = np.zeros(len(indices), dtype=bool)
    for pos, p in enumerate(indices):
        ids = np.flatnonzero(slots[pos])
        if ids.size == 0:
            continue
        efectivo = np.minimum(factor[pos], tope[pos, ids])
        recortada[pos] = bool(np.any(factor[pos] > tope[pos, ids] + 1e-12))
        mult[semestres[:, None, None], p, ids[None, :, None], np.array(eventos)[None, None, :]] *= efectivo[None, :, None]
    return recortada


# --------------------------------------------------------------------------------------------------------------------------------------------
# Resolution
# --------------------------------------------------------------------------------------------------------------------------------------------

def resolver(esc: Escenario, datos: DatosMotor, vacantes: Dict[str, List[dict]], ingresos_base: np.ndarray) -> Tuple[Ajustes, List[str]]:
    """Builds the engine ``Ajustes`` of a scenario (``ingresos`` ``(A, P)``, ``mult`` ``(S, P, J, 5)``) and the ``avisos`` codes."""
    p_total, j_total = np.asarray(datos.stock).shape
    base = np.asarray(ingresos_base, dtype=float)
    if base.shape != (p_total,) or not np.all(np.isfinite(base)) or np.any(base < 0):
        raise ValueError(f"ingresos_base must be a non-negative array of shape ({p_total},)")
    validar(esc, datos, vacantes, base)
    anios = _anios_proyectados(datos, esc)
    y0, semestres = anios[0] - 1, semestres_del_horizonte(esc.horizonte_anios)
    anio_semestre = np.array([y0 + (s + 1) // 2 for s in range(semestres)])
    ingresos = np.tile(base, (len(anios) + 1, 1))
    cambio = np.zeros_like(ingresos)
    mult = np.ones((semestres, p_total, j_total, 5))
    medias = _medias(np.asarray(datos.alfa, dtype=float))
    duracion = np.rint(np.asarray(datos.duracion_nominal, dtype=float)).astype(np.int64)
    saturadas: set = set()

    for lever in esc.palancas:
        if lever.tipo in CONTABLES:
            continue
        idx = _indices(lever.alcance, datos, "palancas")
        fr = _fracciones(lever.aplicacion, anios)
        if lever.tipo in ("matricula_nueva", "vacantes"):
            for a, f in enumerate(fr, start=1):
                if f == 0:
                    continue
                if lever.tipo == "matricula_nueva":
                    por_carrera = np.where(base[idx] > 0, lever.valor, 0.0) if lever.unidad == "absoluto" else base[idx] * lever.valor / 100.0
                    cambio[a, idx] += por_carrera * f
                else:
                    for i in idx:
                        tramo = _tramo(vacantes, datos.programas[i], lever.valor)
                        cambio[a, i] += (lever.valor - float(tramo.get("vacantes_sin_llenar") or 0.0)) * f
            continue
        for fraccion in np.unique(fr[fr > 0]):
            sems = np.flatnonzero(np.isin(anio_semestre, [y for y, f in zip(anios, fr) if f == fraccion]))
            if lever.tipo == "salida_posterior":
                factor = np.full(len(idx), 1.0 + lever.valor * fraccion / 100.0)
                recortada = _aplicar_factor(mult, sems, idx, lever.tipo, factor, medias, duracion)
                alcanzada = recortada
            else:
                tope = _tope_factor(medias[idx], _EVENTOS_SALIDA if lever.tipo == "retencion_primer_anio" else _EVENTOS_EGRESO)
                factor, alcanzada = _resolver_f(lever.tipo, medias[idx], tope, duracion[idx], lever.valor * fraccion)
                _aplicar_factor(mult, sems, idx, lever.tipo, factor, medias, duracion)  # clipped cells are already part of the solved curve
            saturadas.update(datos.programas[i] for i, marca in zip(idx, alcanzada) if marca)

    ingresos = np.maximum(ingresos + cambio, 0.0)
    avisos = {f"saturada:{cod}" for cod in saturadas}
    if any(lever.tipo in _EFECTO for lever in esc.palancas):
        avisos.add("supuesto_efecto")
    if any(lever.tipo in CONTABLES for lever in esc.palancas):
        avisos.add("contable_sin_efecto_matricula")
    return Ajustes(ingresos=ingresos, mult=mult), sorted(avisos)
