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

The extras of a ``vacantes`` lever follow D131's own trajectory (D138): once every rate lever has written its multipliers, ``mezcla.aplicar`` mixes
that curve into the cohort they join as one more multiplier on ``mult`` (composed last, on top of the other levers). A step without a curve (a
scenario saved before D138) leaves its extras on the program's mean rates and reports ``vacantes_sin_trayectoria``.
"""
from __future__ import annotations

from typing import Annotated, Any, Dict, List, Literal, Mapping, Sequence, Tuple

import numpy as np
from pydantic import BaseModel, Field, StringConstraints, model_serializer

from . import historia as modulo_historia
from . import mezcla
from .motor import Ajustes, DatosMotor, semestres_del_horizonte

TipoPalanca = Literal["matricula_nueva", "vacantes", "retencion_primer_anio", "salida_posterior", "egreso_oportuno", "arancel",
                      "cobertura_gratuidad", "becas_propias", "titulacion", "planta_academica", "honorarios_hora", "afd", "fbd"]

# Allowed value of each lever that has a numeric range; ``vacantes`` only accepts the steps present in D131 for the program. The absolute
# intake lever (``matricula_nueva`` in ``absoluto``) adds its value to EACH program of the group with base entrants, bounded per program by
# ``TOPE_ABSOLUTO`` of that program's base entrants (see ``limite_absoluto``).
RANGOS: Dict[str, Tuple[float, float]] = {
    "matricula_nueva": (-50.0, 50.0), "salida_posterior": (-50.0, 50.0),
    "retencion_primer_anio": (-20.0, 20.0), "egreso_oportuno": (-20.0, 20.0),
    "arancel": (-30.0, 30.0), "cobertura_gratuidad": (-20.0, 20.0), "becas_propias": (-50.0, 50.0),
    "titulacion": (-20.0, 20.0), "planta_academica": (-20.0, 20.0), "honorarios_hora": (-50.0, 50.0),
    "afd": (-50.0, 50.0), "fbd": (-50.0, 50.0)}
_UNIDADES: Dict[str, Tuple[str, ...]] = {
    "matricula_nueva": ("absoluto", "porcentaje"), "vacantes": ("personas",), "retencion_primer_anio": ("pp",),
    "salida_posterior": ("porcentaje",), "egreso_oportuno": ("pp",), "arancel": ("porcentaje",), "cobertura_gratuidad": ("pp",),
    "becas_propias": ("porcentaje",), "titulacion": ("pp",), "planta_academica": ("porcentaje",),
    "honorarios_hora": ("porcentaje",), "afd": ("porcentaje",), "fbd": ("porcentaje",)}
_EFECTO = ("retencion_primer_anio", "salida_posterior", "egreso_oportuno")
# Levers whose effect is an assumption of the scenario: the rate levers plus ``titulacion`` (D141), which moves only the titles.
CON_SUPUESTO = _EFECTO + ("titulacion",)
# D141: levers that can act on one exit only, and the events each choice of ``afecta`` moves.
CON_AFECTA = ("retencion_primer_anio", "salida_posterior")
_EVENTOS_AFECTA = {"ambas": (2, 3), "eliminacion": (2,), "abandono": (3,)}
Afecta = Literal["ambas", "eliminacion", "abandono"]
# Accounting levers of the revenue layer (``finanzas``): they never reach ``Ajustes`` nor the stock; they need the finance mart (stage 1).
CONTABLES_INGRESO = ("arancel", "cobertura_gratuidad", "becas_propias")
# D142: accounting levers of the cost layer (``costos``). They need the finance mart AND the cost mart, and never apply to single programs: an
# academic serves several programs, so their scope is the UCN, a sede or a faculty.
CONTABLES_COSTO = ("planta_academica", "honorarios_hora")
# D151: accounting levers of the State contributions (AFD and FBD, % of the amount of the planilla). They are amounts of the whole university, so their
# scope is the UCN only; they need the finance mart, the cost mart AND its institutional totals (``Costos.institucional``).
CONTABLES_INSTITUCION = ("afd", "fbd")
# Every accounting lever: the engine skips them all, they never reach ``Ajustes`` nor the stock, and the sweep refuses them.
CONTABLES = CONTABLES_INGRESO + CONTABLES_COSTO + CONTABLES_INSTITUCION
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
    """A lever. ``referencia`` (D139, only ``retencion_primer_anio`` and ``salida_posterior``) replaces ``valor``, which is then ignored: each program
    of the scope takes its own best year, worst year or recent average of the data version's history. Left out of the dump when ``None``, so a
    scenario without it keeps its fingerprint and its stored form. ``afecta`` (D141, only those two levers) picks the exits the lever moves:
    ``ambas`` (eliminacion + dejo_ucn, the default and the only value that is dumped nowhere), ``eliminacion`` or ``abandono`` (dejo_ucn)."""

    tipo: TipoPalanca
    alcance: Alcance
    valor: float
    unidad: Literal["absoluto", "porcentaje", "pp", "personas"]
    aplicacion: Aplicacion
    referencia: Literal["mejor", "peor", "reciente"] | None = None
    afecta: Afecta = "ambas"

    @model_serializer(mode="wrap")
    def _sin_campos_vacios(self, siguiente: Any) -> dict:
        doc = siguiente(self)
        if doc.get("referencia") is None:
            doc.pop("referencia", None)
        if doc.get("afecta") == "ambas":
            doc.pop("afecta", None)
        return doc


class SugerenciaOrigen(BaseModel):
    """One suggestion the text assistant (D144) made for a scenario created from text: the lever it proposed, whether the user said it (``dicho``)
    or the assistant assumed it (``supuesto``), the phrase it came from and why. Only a record: it never reaches the engine."""

    tipo: str = Field(max_length=40)
    alcance: Alcance
    valor: float
    unidad: str = Field(max_length=20)
    aplicacion: Aplicacion
    origen: Literal["dicho", "supuesto"]
    frase: str = Field(max_length=300)
    porque: str = Field(max_length=400)
    alternativa: str | None = Field(default=None, max_length=400)


class SinVariableOrigen(BaseModel):
    """A phrase of the text the assistant could not tie to any lever, with the reason."""

    frase: str = Field(max_length=300)
    motivo: str = Field(max_length=300)


class OrigenTexto(BaseModel):
    """D144: how a scenario was created from text (the texts, the suggestions and what stayed without a lever). It is not part of the fingerprint nor
    of the computation."""

    textos: List[Annotated[str, StringConstraints(max_length=1000)]] = Field(min_length=1, max_length=10)
    sugerencias: List[SugerenciaOrigen] = Field(default_factory=list, max_length=50)
    sin_variable: List[SinVariableOrigen] = Field(default_factory=list, max_length=20)
    modelo: str | None = Field(default=None, max_length=80)


class Escenario(BaseModel):
    """``origen_texto`` (D144, optional) is left out of the dump when ``None``, so a scenario without it keeps its stored form and its fingerprint."""

    nombre: str = Field(min_length=1, max_length=120)
    alcance_vista: Alcance
    horizonte_anios: Literal[1, 3, 5, 10, 15]
    palancas: List[Palanca] = Field(default_factory=list, max_length=MAX_PALANCAS)
    semilla: int = Field(ge=0, le=MAX_SEMILLA)  # stored as a Postgres bigint
    realizaciones: int = 500  # bounded by ``validar`` (1 .. the cap of the view scope), with a field-level message
    origen_texto: OrigenTexto | None = None

    @model_serializer(mode="wrap")
    def _sin_origen_vacio(self, siguiente: Any) -> dict:
        doc = siguiente(self)
        if doc.get("origen_texto") is None:
            doc.pop("origen_texto", None)
        return doc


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


def _con_tramo(idx: np.ndarray, datos: DatosMotor, vacantes: Dict[str, List[dict]], valor: float) -> np.ndarray:
    """The programs of ``idx`` that have a D131 step with change ``valor``: the ones a ``vacantes`` lever can move."""
    return np.array([i for i in idx if _tramo(vacantes, datos.programas[i], valor) is not None], dtype=np.int64)


# --------------------------------------------------------------------------------------------------------------------------------------------
# Validation
# --------------------------------------------------------------------------------------------------------------------------------------------

def validar(esc: Escenario, datos: DatosMotor, vacantes: Dict[str, List[dict]], ingresos_base: np.ndarray | None = None, *,
            historia: Mapping[str, Any] | None = None) -> None:
    """Raises ``ErrorPalanca`` for anything the engine should not be asked to run; returns ``None`` otherwise. ``ingresos_base`` (one entry per
    program) bounds the absolute intake lever; without it that bound is not checked. ``historia`` (the yearly history of the data version) is
    needed by the levers with a ``referencia``."""
    tope = TOPE_REALIZACIONES_UCN if esc.alcance_vista.tipo == "ucn" else TOPE_REALIZACIONES
    if not 1 <= esc.realizaciones <= tope:
        raise ErrorPalanca("realizaciones", f"El número de realizaciones debe estar entre 1 y {tope} para este alcance.")
    _indices(esc.alcance_vista, datos, "alcance_vista")
    anios = _anios_proyectados(datos, esc)
    usos: Dict[Tuple[int, int], set] = {}  # (program, year) -> intake levers touching it
    for lever in esc.palancas:
        if lever.unidad not in _UNIDADES[lever.tipo]:
            permitidas = " o ".join(_UNIDADES[lever.tipo])
            raise ErrorPalanca("palancas", f"La variable «{lever.tipo}» se expresa en {permitidas}, no en {lever.unidad}.")
        if lever.afecta != "ambas":
            if lever.tipo not in CON_AFECTA:
                raise ErrorPalanca("palancas", f"La opción «afecta a» solo se puede usar en retención de primer año y salida posterior, no en «{lever.tipo}».")
            if lever.referencia is not None:
                raise ErrorPalanca("palancas", "La referencia histórica guarda las dos salidas juntas: solo se puede usar con «afecta a» ambas.")
        if lever.referencia is not None:
            if lever.tipo not in modulo_historia.CON_REFERENCIA:
                raise ErrorPalanca("palancas", f"La referencia histórica solo se puede usar en retención de primer año y salida posterior, no en «{lever.tipo}».")
            if not historia:
                raise ErrorPalanca("palancas", "Esta versión de datos no trae historia anual: no se puede usar una referencia histórica "
                                               "(mejor año, peor año o promedio reciente).")
        elif not np.isfinite(lever.valor):
            raise ErrorPalanca("palancas", f"El valor de «{lever.tipo}» debe ser un número finito.")
        if lever.referencia is None and lever.tipo in RANGOS and not (lever.tipo == "matricula_nueva" and lever.unidad == "absoluto"):
            minimo, maximo = RANGOS[lever.tipo]
            if not minimo <= lever.valor <= maximo:
                raise ErrorPalanca("palancas", f"El valor de «{lever.tipo}» debe estar entre {minimo:g} y {maximo:g}.")
        if lever.tipo in CONTABLES_COSTO and lever.alcance.tipo == "carreras":
            raise ErrorPalanca("palancas", f"La variable «{lever.tipo}» no se puede aplicar a carreras sueltas: un académico atiende a varias carreras, "
                                           "así que rige para toda la UCN, una sede o una facultad.")
        if lever.tipo in CONTABLES_INSTITUCION and lever.alcance.tipo != "ucn":
            raise ErrorPalanca("palancas", f"La variable «{lever.tipo}» es un monto de toda la universidad: solo se puede aplicar a toda la UCN.")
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
            # Programs without a D131 step for this change are skipped (see ``resolver``); the lever is invalid only when none can move.
            idx = _con_tramo(idx, datos, vacantes, lever.valor)
            if idx.size == 0:
                raise ErrorPalanca("palancas", f"Ninguna carrera del alcance tiene un tramo de vacantes con variación {lever.valor:g}.")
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


def _eventos_de(tipo: str, afecta: str = "ambas") -> Tuple[int, ...]:
    """Events a lever of ``tipo`` scales: the chosen exits for the two exit levers (D141), egreso for the timely-graduation lever."""
    return _EVENTOS_EGRESO if tipo == "egreso_oportuno" else _EVENTOS_AFECTA[afecta]


def _curva(tipo: str, medias: np.ndarray, tope: np.ndarray, duracion: np.ndarray, f: np.ndarray,
           eventos: Tuple[int, ...] | None = None) -> np.ndarray:
    """Cumulative incidence (competing risks) of a fresh cohort under factor ``f`` per program: exits (eliminacion + dejo_ucn) over slots 1-2 for
    the retention lever, egreso up to slot ``duracion + 2`` for the timely-graduation lever. Increasing in ``f``. ``eventos``: the events ``f``
    scales (default: those of the type); what is accumulated stays the whole measure, so a lever on one exit still moves total retention."""
    n, j = medias.shape[:2]
    slots = 2 if tipo == "retencion_primer_anio" else int(duracion.max()) + 2
    aplica_slot = _mascara_slots(tipo, duracion, j)
    medidos = list(_EVENTOS_SALIDA if tipo == "retencion_primer_anio" else _EVENTOS_EGRESO)
    escalados = list(_eventos_de(tipo) if eventos is None else eventos)
    vivo, acumulado = np.ones(n), np.zeros(n)
    for k in range(slots):
        jj = min(k, j - 1)
        ev = medias[:, jj, :4].copy()
        fe = np.where(aplica_slot[:, jj], np.minimum(f, tope[:, jj]), 1.0)
        ev[:, escalados] *= fe[:, None]
        en_riesgo = vivo if tipo == "retencion_primer_anio" else vivo * (k + 1 <= duracion + 2)
        acumulado += en_riesgo * ev[:, medidos].sum(-1)
        vivo = vivo * np.clip(1.0 - ev.sum(-1), 0.0, 1.0)
    return acumulado


def _resolver_f(tipo: str, medias: np.ndarray, tope: np.ndarray, duracion: np.ndarray,
                objetivo_pp: float | np.ndarray, eventos: Tuple[int, ...] | None = None) -> Tuple[np.ndarray, np.ndarray]:
    """Factor ``f`` per program, applied to ``eventos`` (default: those of the type), that moves retention (or timely graduation) by
    ``objetivo_pp`` percentage points (one number for every program, or one per program), and which programs saturated. A program with a target
    of 0 keeps ``f = 1``."""
    n = medias.shape[0]
    objetivo = np.broadcast_to(np.asarray(objetivo_pp, dtype=float), (n,))
    cero = objetivo == 0.0
    if cero.all():
        return np.ones(n), np.zeros(n, dtype=bool)
    base = _curva(tipo, medias, tope, duracion, np.ones(n), eventos)
    meta = base - objetivo / 100.0 if tipo == "retencion_primer_anio" else base + objetivo / 100.0
    en_cero = _curva(tipo, medias, tope, duracion, np.full(n, _F_MIN), eventos)
    en_tope = _curva(tipo, medias, tope, duracion, np.full(n, _F_MAX), eventos)
    bajo, alto = np.full(n, _F_MIN), np.full(n, _F_MAX)
    for _ in range(_ITERACIONES):
        medio = (bajo + alto) / 2.0
        por_debajo = _curva(tipo, medias, tope, duracion, medio, eventos) < meta
        bajo = np.where(por_debajo, medio, bajo)
        alto = np.where(por_debajo, alto, medio)
    f = (bajo + alto) / 2.0
    f = np.where(meta <= en_cero + _TOLERANCIA, _F_MIN, np.where(meta >= en_tope - _TOLERANCIA, _F_MAX, f))
    saturada = (meta < en_cero - _TOLERANCIA) | (meta > en_tope + _TOLERANCIA)
    return np.where(cero, 1.0, f), saturada & ~cero


def _aplicar_factor(mult: np.ndarray, semestres: np.ndarray, indices: np.ndarray, tipo: str, factor: np.ndarray, medias: np.ndarray,
                    duracion: np.ndarray, eventos: Tuple[int, ...] | None = None) -> np.ndarray:
    """Multiplies the ``eventos`` (default: those of ``tipo``) of programs ``indices`` by ``factor`` (per program) in ``semestres``, clipped so
    that no mean row exceeds 1. Returns the programs where the clip was active."""
    eventos = _eventos_de(tipo) if eventos is None else eventos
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

def resolver(esc: Escenario, datos: DatosMotor, vacantes: Dict[str, List[dict]], ingresos_base: np.ndarray, *,
             con_mezcla: bool = True, historia: Mapping[str, Any] | None = None) -> Tuple[Ajustes, List[str]]:
    """Builds the engine ``Ajustes`` of a scenario (``ingresos`` ``(A, P)``, ``mult`` ``(S, P, J, 5)``) and the ``avisos`` codes. ``con_mezcla=False``
    leaves out the D138 trajectory of the extras of the ``vacantes`` levers (only their number changes): the radiography reads one multiplier per
    ``j`` of a year and the mixture belongs to a cohort.

    ``historia`` (D139): the yearly history of the data version. A lever with a ``referencia`` takes, per program, its best year, worst year or
    recent average (``historia.valores_por_programa``) instead of ``valor`` and applies it with the usual per-program mechanics; a program without a
    usable history is not moved and reports ``referencia_sin_historia:<cod>``. A manual value outside the observed range of the lever's scope
    reports ``fuera_de_lo_observado:<tipo>`` (never blocks)."""
    p_total, j_total = np.asarray(datos.stock).shape
    base = np.asarray(ingresos_base, dtype=float)
    if base.shape != (p_total,) or not np.all(np.isfinite(base)) or np.any(base < 0):
        raise ValueError(f"ingresos_base must be a non-negative array of shape ({p_total},)")
    validar(esc, datos, vacantes, base, historia=historia)
    anios = _anios_proyectados(datos, esc)
    y0, semestres = anios[0] - 1, semestres_del_horizonte(esc.horizonte_anios)
    anio_semestre = np.array([y0 + (s + 1) // 2 for s in range(semestres)])
    ingresos = np.tile(base, (len(anios) + 1, 1))
    cambio = np.zeros_like(ingresos)
    mult = np.ones((semestres, p_total, j_total, 5))
    medias = _medias(np.asarray(datos.alfa, dtype=float))
    duracion = np.rint(np.asarray(datos.duracion_nominal, dtype=float)).astype(np.int64)
    titulos = np.zeros((semestres, p_total))  # pp added to ``prop_titulo`` by semester of egress (D141)
    saturadas: set = set()
    omitidas: set = set()
    sin_historia: set = set()
    fuera: set = set()
    aportes: Dict[Tuple[int, int], List[Tuple[float, mezcla.CurvaD131 | None]]] = {}  # (year index, program) -> extras and the curve of each
    sin_trayectoria = False

    for lever in esc.palancas:
        if lever.tipo in CONTABLES:
            continue
        idx = _indices(lever.alcance, datos, "palancas")
        fr = _fracciones(lever.aplicacion, anios)
        if lever.tipo == "titulacion":  # only the titles move: the share applies to the egresses of the years the lever is in force
            for y, f in zip(anios, fr):
                if f > 0:
                    titulos[np.ix_(np.flatnonzero(anio_semestre == y), idx)] += lever.valor * f
            continue
        if lever.tipo in ("matricula_nueva", "vacantes"):
            for a, f in enumerate(fr, start=1):
                if f == 0:
                    continue
                if lever.tipo == "matricula_nueva":
                    por_carrera = np.where(base[idx] > 0, lever.valor, 0.0) if lever.unidad == "absoluto" else base[idx] * lever.valor / 100.0
                    cambio[a, idx] += por_carrera * f
                else:
                    for i in _con_tramo(idx, datos, vacantes, lever.valor):
                        tramo = _tramo(vacantes, datos.programas[i], lever.valor)
                        extras = (lever.valor - float(tramo.get("vacantes_sin_llenar") or 0.0)) * f
                        cambio[a, i] += extras
                        if abs(extras) > 1e-12 and con_mezcla:
                            curva = mezcla.curva_de_tramo(mezcla.acumulado(vacantes.get(datos.programas[i]), lever.valor) or {})
                            sin_trayectoria |= curva is None
                            aportes.setdefault((a, int(i)), []).append((extras, curva))
            if lever.tipo == "vacantes":  # programs with intake but no step for this change do not move: say which ones
                con_tramo = set(_con_tramo(idx, datos, vacantes, lever.valor).tolist())
                omitidas.update(datos.programas[i] for i in idx if int(i) not in con_tramo and base[i] > 0)
            continue
        if lever.referencia is not None:
            por_programa, faltan = modulo_historia.valores_por_programa(historia, datos, lever.tipo, lever.referencia)
            objetivo = por_programa[idx]
            sin_historia.update(datos.programas[i] for i in idx if datos.programas[i] in faltan)
        else:
            objetivo = np.full(len(idx), lever.valor)
            if lever.tipo in modulo_historia.CON_HISTORIA and lever.valor != 0 and lever.afecta == "ambas":
                banda = modulo_historia.franja(historia, datos, base, idx, lever.tipo)
                if banda is not None and not banda["minimo"] - 1e-9 <= lever.valor <= banda["maximo"] + 1e-9:
                    fuera.add(lever.tipo)
        eventos = _eventos_de(lever.tipo, lever.afecta)
        for fraccion in np.unique(fr[fr > 0]):
            sems = np.flatnonzero(np.isin(anio_semestre, [y for y, f in zip(anios, fr) if f == fraccion]))
            if lever.tipo == "salida_posterior":
                factor = 1.0 + objetivo * fraccion / 100.0
                recortada = _aplicar_factor(mult, sems, idx, lever.tipo, factor, medias, duracion, eventos)
                alcanzada = recortada
            else:
                tope = _tope_factor(medias[idx], eventos)
                factor, alcanzada = _resolver_f(lever.tipo, medias[idx], tope, duracion[idx], objetivo * fraccion, eventos)
                _aplicar_factor(mult, sems, idx, lever.tipo, factor, medias, duracion, eventos)  # clipped cells are already part of the solved curve
            saturadas.update(datos.programas[i] for i, marca in zip(idx, alcanzada) if marca)

    titulacion = None
    if any(lever.tipo == "titulacion" for lever in esc.palancas):
        titulacion = titulos
        crudo = np.asarray(datos.prop_titulo, dtype=float)[None, :] + titulos / 100.0  # levers that add up past 0 % or 100 % are clipped by the engine
        saturadas.update(datos.programas[i] for i in np.flatnonzero(np.any((titulos != 0) & ((crudo > 1.0 + 1e-9) | (crudo < -1e-9)), axis=0)))
    if aportes:  # last: the survival the mixture is built on already includes every other rate lever
        saturadas.update(datos.programas[i] for i in mezcla.aplicar(mult, medias, base, aportes))
    ingresos = np.maximum(ingresos + cambio, 0.0)
    avisos = ({f"saturada:{cod}" for cod in saturadas} | {f"vacantes_omitida:{cod}" for cod in omitidas}
              | {f"referencia_sin_historia:{cod}" for cod in sin_historia} | {f"fuera_de_lo_observado:{tipo}" for tipo in fuera})
    if sin_trayectoria:
        avisos.add("vacantes_sin_trayectoria")
    if any(lever.tipo in CON_SUPUESTO for lever in esc.palancas):
        avisos.add("supuesto_efecto")
    if any(lever.tipo in CONTABLES for lever in esc.palancas):
        avisos.add("contable_sin_efecto_matricula")
    return Ajustes(ingresos=ingresos, mult=mult, titulacion=titulacion), sorted(avisos)


# --------------------------------------------------------------------------------------------------------------------------------------------
# Base values of the effect levers (descriptor)
# --------------------------------------------------------------------------------------------------------------------------------------------

def metrica_base(tipo: str, datos: DatosMotor) -> np.ndarray:
    """Base value, per program, of the measure ``tipo`` moves, from the engine's own expected rates (``f = 1``), as a fraction: the fresh cohort's
    retention over slots 1-2 (``retencion_primer_anio``), its cumulative egreso up to ``duracion + 2`` (``egreso_oportuno``) and, for
    ``salida_posterior``, the per-semester exit hazard (eliminacion + dejo_ucn) over slots 3 to ``duracion + 2``, weighted by the expected people at
    risk of each slot."""
    medias = _medias(np.asarray(datos.alfa, dtype=float))
    n, j = medias.shape[:2]
    duracion = np.rint(np.asarray(datos.duracion_nominal, dtype=float)).astype(np.int64)
    if tipo == "retencion_primer_anio":
        return 1.0 - _curva(tipo, medias, _tope_factor(medias, _EVENTOS_SALIDA), duracion, np.ones(n))
    if tipo == "egreso_oportuno":
        return _curva(tipo, medias, _tope_factor(medias, _EVENTOS_EGRESO), duracion, np.ones(n))
    horizonte = np.where(duracion > 0, duracion + 2, j)  # last slot number counted
    vivo, num, den = np.ones(n), np.zeros(n), np.zeros(n)
    for k in range(int(horizonte.max())):
        ev = medias[:, min(k, j - 1), :4]
        dentro = (k >= 2) & (k + 1 <= horizonte)
        num += np.where(dentro, vivo * (ev[:, 2] + ev[:, 3]), 0.0)
        den += np.where(dentro, vivo, 0.0)
        vivo = vivo * np.clip(1.0 - ev.sum(-1), 0.0, 1.0)
    return np.where(den > 0, num / np.where(den > 0, den, 1.0), 0.0)


def parte_eliminacion(tipo: str, datos: DatosMotor, idx: np.ndarray) -> float | None:
    """Share, in ``[0, 1]``, of the exits (eliminacion + dejo_ucn) of the programs ``idx`` that is academic elimination, over the slots lever
    ``tipo`` acts on (``retencion_primer_anio`` or ``salida_posterior``). Weighted by the people at risk: the expected exits of each slot are the
    current stock times the mean event rates, so the figure is ``sum(stock * eliminacion) / sum(stock * (eliminacion + dejo_ucn))``. ``None``
    when the scope has no expected exits in those slots."""
    medias = _medias(np.asarray(datos.alfa, dtype=float))[np.asarray(idx, dtype=np.int64)]
    stock = np.asarray(datos.stock, dtype=float)[np.asarray(idx, dtype=np.int64)]
    duracion = np.rint(np.asarray(datos.duracion_nominal, dtype=float)).astype(np.int64)[np.asarray(idx, dtype=np.int64)]
    aplica = _mascara_slots(tipo, duracion, medias.shape[1])
    elim = float((stock * medias[..., 2] * aplica).sum())
    total = elim + float((stock * medias[..., 3] * aplica).sum())
    return elim / total if total > 0 else None


def titulacion_base(datos: DatosMotor, idx: np.ndarray, pesos: np.ndarray) -> float | None:
    """Share, in ``[0, 1]``, of the egresses of the programs ``idx`` that get a title: ``prop_titulo`` weighted by ``pesos`` (expected egresses of
    each program of ``idx``; plain mean if they add up to 0). ``None`` for an empty scope."""
    prop = np.asarray(datos.prop_titulo, dtype=float)[np.asarray(idx, dtype=np.int64)]
    if prop.size == 0:
        return None
    pesos = np.asarray(pesos, dtype=float)
    return float(np.average(prop, weights=pesos if pesos.sum() > 0 else None))
