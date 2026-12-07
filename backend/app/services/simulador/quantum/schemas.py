"""Response models of the DAI Quantum API: field allow-lists.

Every response is built explicitly from these models (never ``**dict`` from the data package), so a column added to the mart cannot leak. All
figures are aggregates over a scope (program-level aggregates are the finest, as in DAI Neural, D122): no stock by (program, slot), no
``alfa`` and no per-person row is declared anywhere here.
"""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel


class Banda(BaseModel):
    """Expected value and the 5 / 50 / 95 percentiles of one year; ``extrapolado``: the widening borrowed a horizon the backtest did not measure."""

    esperado: float
    p5: float
    p50: float
    p95: float
    extrapolado: bool = False


class Serie(BaseModel):
    """One band per year (``anios`` order). ``titulados`` is ``None`` when graduation is not measurable for the scope."""

    matricula_activa: list[Banda]
    ingresos: list[Banda]
    traslados_entrantes: list[Banda]
    egresos: list[Banda]
    titulados: list[Banda] | None = None
    cambio_programa: list[Banda]
    eliminacion: list[Banda]
    dejo_ucn: list[Banda]


class Flujo(BaseModel):
    """Expected flows of one projected year (Sankey): ``previo`` = stock carried into AAAA10 before the new cohort, ``siguen`` = stock after the
    year's last projected semester; ``previo`` + entries - exits = ``siguen``."""

    anio: int
    previo: float
    ingresos: float
    traslados_entrantes: float
    egresos: float
    cambio_programa: float
    eliminacion: float
    dejo_ucn: float
    siguen: float


class FilaCohorte(BaseModel):
    """Expected active people, egresses and titles of one entry cohort per year (``None`` before the cohort enters); ``titulados`` is ``None``
    when graduation is not measurable for the scope."""

    cohorte: int
    activos: list[float | None]
    egresos: list[float | None]
    titulados: list[float | None] | None = None


class IngresoPagador(BaseModel):
    """Expected annual amount of one payer in the view scope, by year (``anios`` order): ``ingreso`` payers are income, ``no_percibido`` ones are
    billed amounts the UCN forgoes."""

    pagador: str
    etiqueta: str
    tipo: Literal["ingreso", "no_percibido"]
    base: list[float]
    escenario: list[float]


class FilaIngresoUnidad(BaseModel):
    """Expected income of a faculty or program of the view scope in the last projected year."""

    tipo: Literal["facultad", "carrera"]
    codigo: str
    nombre: str
    facultad: str
    base: float
    escenario: float


class ResultadoFinanzas(BaseModel):
    """Revenue layer of a run (billed, not collected; pesos of ``anio_base``). Bands are per year (``anios`` order) and come from the sum of each
    realization over the view scope, never from adding percentiles; they are Monte Carlo only (``rango``), with no backtest widening."""

    version_finanzas: str
    anio_base: int
    nota: str
    rango: Literal["solo_monte_carlo"] = "solo_monte_carlo"
    ingreso_base: list[Banda]
    ingreso_escenario: list[Banda]
    ingreso_diferencia: list[Banda]
    no_percibido_base: list[float]
    no_percibido_escenario: list[float]
    por_pagador: list[IngresoPagador]
    unidades: list[FilaIngresoUnidad]
    # Whole-UCN base-year reconciliation (pesos): ``total_fuente_anio_base`` is the income of ``meta.totales`` and ``total_reconstruido_anio_base``
    # the sum over the aligned programs of students x mean income per student.
    conciliacion: dict[str, float]


class ResultadoEjecucion(BaseModel):
    version_datos: str
    version_vigente: bool
    version_motor: str
    semilla: int
    realizaciones: int
    horizonte_anios: int
    anios: list[int]
    # Projected semesters of each year (``anios`` order): the cut year has only AAAA20 (half-year flows); every projected year has AAAA10 and AAAA20.
    periodos_por_anio: list[list[str]]
    base: Serie
    escenario: Serie
    diferencia: Serie
    diferencia_pct: list[float | None]
    acumulado: dict[str, float]
    flujos: list[Flujo]
    cohortes: list[FilaCohorte]
    rango: Literal["monte_carlo", "ensanchado_backtest"]
    # Per series: widened with its own backtest error, validated Monte Carlo band, or Monte Carlo only (not validated with past years).
    rangos: dict[str, Literal["monte_carlo", "ensanchado_backtest", "solo_monte_carlo"]]
    # sha256 of the D131 vacancy steps the run used (constant when it used none): part of the audited fingerprint.
    huella_d131: str
    titulacion_medible: bool
    avisos: list[str]
    supuestos: list[str]
    aviso_validacion: bool
    # Revenue layer; ``None`` when no finance data is loaded (Quantum then works exactly as before).
    finanzas: ResultadoFinanzas | None = None


class CatalogoPrograma(BaseModel):
    cod_programa: str
    nombre: str | None = None
    facultad: str | None = None
    sede: str | None = None
    duracion_nominal_sem: float | None = None
    fuente: str | None = None


class PalancaDescriptor(BaseModel):
    """What the interface may offer for one lever in the requested scope; ``pasos`` (vacancy steps by program, only those that exist in D131)
    only for ``vacantes``. ``carreras``: programs the lever reaches (each one gets the full value); ``absoluto_maximo``: per-program bound of
    ``matricula_nueva`` in ``absoluto`` (50 % of the smallest base intake of the scope; programs without intake are not touched)."""

    tipo: str
    unidades: list[str]
    minimo: float | None = None
    maximo: float | None = None
    supuesto_efecto: bool
    pasos: dict[str, list[float]] | None = None
    carreras: int | None = None
    absoluto_maximo: float | None = None


class PuntoHistorico(BaseModel):
    anio: int
    matricula_activa: float | None = None
    ingresos: float | None = None
    traslados_entrantes: float | None = None
    egresos: float | None = None
    titulados: float | None = None
    cambio_programa: float | None = None
    eliminacion: float | None = None
    dejo_ucn: float | None = None


class PuntoOficial(BaseModel):
    anio: int
    matricula_oficial: float
    programas: int


class BaseQuantum(BaseModel):
    version_datos: str
    catalogo: list[CatalogoPrograma]
    palancas: list[PalancaDescriptor]
    historico: list[PuntoHistorico]
    oficial: list[PuntoOficial]
    interrupcion_pct: float | None = None
    horizontes: list[int]
    # Whether the finance mart is loaded: only then are the accounting levers offered and ``ejecutar`` returns ``finanzas``.
    finanzas_disponible: bool = False


# --------------------------------------------------------------------------- backtest (UCN scope only)
class Metricas(BaseModel):
    wape: float | None = None
    mae: float | None = None
    sesgo: float | None = None
    cobertura_90: float | None = None


class SerieValidada(BaseModel):
    anios: list[int]
    observado: list[float | None]
    esperado: list[float]
    p5: list[float]
    p50: list[float]
    p95: list[float]
    persistencia: list[float | None] | None = None
    tendencia: list[float | None] | None = None
    motor: Metricas
    base_persistencia: Metricas | None = None
    base_tendencia: Metricas | None = None


class OrigenValidado(BaseModel):
    origen: str
    poblacion_truncada: bool
    ventana_corta: bool
    horizontes: list[int]
    ucn: dict[str, SerieValidada]


class PuertaValidacion(BaseModel):
    origen: str
    gana: bool | None = None
    series: dict[str, dict[str, float | None]] = {}


class Validacion(BaseModel):
    version_datos: str
    aviso_validacion: bool
    gana_a_persistencia: bool | None = None
    gate: PuertaValidacion
    cobertura_ucn: dict[int, float]
    cobertura_ucn_ensanchada: dict[int, float]
    escala_relativa_ucn: dict[int, float]
    origenes: list[OrigenValidado]
