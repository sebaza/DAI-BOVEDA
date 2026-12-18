"""Response models of the DAI Quantum API: field allow-lists.

Every response is built explicitly from these models (never ``**dict`` from the data package), so a column added to the mart cannot leak. All
figures are aggregates over a scope (program-level aggregates are the finest, as in DAI Neural, D122): no stock by (program, slot), no
``alfa`` and no per-person row is declared anywhere here.
"""
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field, model_serializer

from app.services.simulador.quantum.palancas import Afecta, Alcance, Aplicacion, TipoPalanca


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


class ComponenteCosto(BaseModel):
    """Expected annual direct cost of one component (``planta``, ``honorarios`` or ``otros``) in the view scope, by year (``anios`` order)."""

    componente: Literal["planta", "honorarios", "otros"]
    etiqueta: str
    base: list[float]
    escenario: list[float]


class FilaMargenUnidad(BaseModel):
    """Expected direct cost, margin and research of a faculty or program of the view scope in the last projected year: the same rows, in the same
    order and with the same codes as ``ResultadoFinanzas.unidades``. ``investigacion_*`` is ``None`` when the cost document does not say."""

    tipo: Literal["facultad", "carrera"]
    codigo: str
    nombre: str
    facultad: str
    costo_base: float
    costo_escenario: float
    margen_base: float
    margen_escenario: float
    investigacion_base: float | None = None
    investigacion_escenario: float | None = None


class ResultadoMargen(BaseModel):
    """Teaching margin of a run (D142): tuition income minus the direct cost of the academic units, in pesos of the cost document. Local only: the
    cost document never travels in the published package unless it is asked for. Bands are per year (``anios`` order) and come from the cost and
    the margin of EACH realization over the view scope (the margin is income - cost within a realization, never a subtraction of percentiles).

    ``investigacion_*`` is the expected research per year, an "of which" INSIDE planta (``None`` when the document does not say). The interface
    shows the "margin without research" as income - (cost - research); it is not a field. ``carreras_sin_datos`` are the programs of the view that
    borrow a faculty or UCN rate and have projected students; ``peso_costos_ajenos`` their share (0-1) of the expected base cost of the scope in the
    last year (``None`` when there are none or the total is not positive). ``no_asignado`` (only in the whole-UCN view): the direct cost the document
    keeps outside the programs, by bucket."""

    version_costos: str
    anio_costos: int
    nota: str
    rango: Literal["solo_monte_carlo"] = "solo_monte_carlo"
    costo_base: list[Banda]
    costo_escenario: list[Banda]
    costo_diferencia: list[Banda]
    margen_base: list[Banda]
    margen_escenario: list[Banda]
    margen_diferencia: list[Banda]
    componentes: list[ComponenteCosto]
    investigacion_base: list[float] | None = None
    investigacion_escenario: list[float] | None = None
    unidades: list[FilaMargenUnidad]
    carreras_sin_datos: list[str] = Field(default_factory=list)
    peso_costos_ajenos: float | None = None
    no_asignado: dict[str, float] | None = None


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
    # Share (0-1) of the scope's expected BASE revenue of the last projected year (the ``unidades`` rows) that comes from programs with projected
    # students but no amounts of their own (``finanzas_sin_datos``: they got the faculty or UCN mean). ``None`` when there are none or the total is 0.
    peso_montos_ajenos: float | None = None
    # D142: teaching margin; only when the cost document is loaded (``None`` otherwise, and then nothing else of the run changes).
    margen: ResultadoMargen | None = None


class FilaRadiografia(BaseModel):
    """One semester since entry (``semestre`` = ``j``) of the normalized cohort of the view scope. Rates are conditional on being at risk at the start of ``j``, in
    the order of ``ResultadoRadiografia.desenlaces`` (``sigue`` = 1 - their sum). ``siguen_*`` are the people of the cohort at risk at the start of
    ``j`` (those who continue up to ``j``); ``salidas_*`` the exits of semester ``j`` by outcome. ``n_riesgo`` is the historical number of people at
    risk used to estimate the rates (sum over the scope; ``None`` when the data version does not carry it) and ``pocos_casos`` flags fewer than 10
    (D122). ``saturada``: a lever scaled the rates of ``j`` up to a bound."""

    semestre: int
    n_riesgo: int | None = None
    pocos_casos: bool = False
    palancas: list[str]
    saturada: bool = False
    tasas_base: list[float]
    tasas_escenario: list[float]
    siguen_base: float
    siguen_escenario: float
    siguen_p5: float
    siguen_p95: float
    salidas_base: list[float]
    salidas_escenario: list[float]


class TotalRadiografia(BaseModel):
    base: float
    escenario: float


class TotalesRadiografia(BaseModel):
    """Totals of the normalized cohort over ``j = 1..J``: ``semestres_matriculados`` is the sum of ``siguen`` (what feeds tuition revenue)."""

    egresan: TotalRadiografia
    salen_ucn: TotalRadiografia
    cambian_programa: TotalRadiografia
    semestres_matriculados: TotalRadiografia


class FilaRadiografiaIngresos(BaseModel):
    """Revenue of semester ``semestre`` of the normalized cohort, in M$ of the reference year: ``ingreso_*`` by payer in
    ``RadiografiaIngresos.pagadores_ingreso`` order, ``no_percibido_*`` by payer in ``pagadores_no_percibido`` order. ``ingreso_escenario_total`` is
    the sum of ``ingreso_escenario``; ``ingreso_p5`` / ``ingreso_p95`` its 5-95 % band over the run's parameter draws (no process noise)."""

    semestre: int
    ingreso_base: list[float]
    ingreso_escenario: list[float]
    no_percibido_base: list[float]
    no_percibido_escenario: list[float]
    ingreso_p5: float
    ingreso_p95: float
    ingreso_escenario_total: float


class TotalesRadiografiaIngresos(BaseModel):
    """Totals of the cohort over ``j = 1..J`` (M$). ``por_pagador`` is income by payer (``pagadores_ingreso``); ``ingreso_por_semestre_matriculado``
    is the income total over ``TotalesRadiografia.semestres_matriculados``."""

    ingreso_total: TotalRadiografia
    no_percibido_total: TotalRadiografia
    ingreso_por_semestre_matriculado: TotalRadiografia
    por_pagador: dict[str, TotalRadiografia]


class RadiografiaIngresos(BaseModel):
    """How tuition revenue builds up for the same normalized cohort of the engine radiography, base against scenario: in each semester since entry,
    people who continue times the annual billed amount per student of the program (reference year) over two, by payer. Billed, not collected.
    The amount per student does not vary with the semester (``monto_constante_por_semestre``)."""

    unidad: str
    pagadores_ingreso: list[str]
    pagadores_no_percibido: list[str]
    filas: list[FilaRadiografiaIngresos]
    totales: TotalesRadiografiaIngresos
    avisos: list[str]


class ResultadoRadiografia(BaseModel):
    """How the cohort engine operates in the view scope at the last projected year (``anio_referencia``, levers fully applied). Aggregates only:
    group rates are weighted by the base entrants share of each program; the cohort has ``tamano_cohorte_base`` base entrants (split by that share)
    and ``tamano_cohorte_escenario`` in the scenario (each program scaled by its scenario / base entrants). Programs without base entrants are left
    out. Changes of program leave this single-cohort view (in the full engine they re-enter at the destination). ``restan_*`` are those still
    enrolled after ``J`` (the tail). The band is the 5-95 % of ``siguen_escenario`` over the run's parameter draws only (no process noise)."""

    anio_referencia: int
    desenlaces: list[str]
    tamano_cohorte_base: float
    tamano_cohorte_escenario: float
    # Real size of the same cohort: the base entrants of the scope projected for ``anio_referencia`` (sum over the programs with base entrants).
    # Everything that counts people or money is linear in the cohort, so multiplying it by ``ingresos_reales_base / tamano_cohorte_base`` shows
    # the radiography at real size. It is still ONE entering cohort, not the enrolled stock.
    ingresos_reales_base: float
    carreras: int
    carreras_facultad: int
    duracion_nominal: float | None = None
    filas: list[FilaRadiografia]
    totales: TotalesRadiografia
    restan_base: float
    restan_escenario: float
    palancas_ingreso: list[str]
    rango: Literal["solo_incertidumbre_tasas"] = "solo_incertidumbre_tasas"
    avisos: list[str]
    # Revenue of the same cohort; ``None`` when the finance mart is not loaded.
    ingresos: RadiografiaIngresos | None = None


class CarreraCampus(BaseModel):
    """Expected students and tuition income of one program by year (``anios`` order); income is ``None`` when no finance data is loaded."""

    codigo: str
    nombre: str
    matricula_base: list[float]
    matricula_escenario: list[float]
    ingreso_base: list[float] | None = None
    ingreso_escenario: list[float] | None = None
    # Direct teaching cost by year (``anios`` order); ``None`` when no cost document is loaded.
    costo_base: list[float] | None = None
    costo_escenario: list[float] | None = None
    # The research part INSIDE the cost (never added to it); ``None`` when the cost document does not say.
    investigacion_base: list[float] | None = None
    investigacion_escenario: list[float] | None = None


class UnidadCampus(BaseModel):
    """Academic unit (campus + faculty): the same four series as its programs, summed. The pair is the key, so one faculty name in two campuses
    gives two units. An empty campus stays ``""``."""

    sede: str
    facultad: str
    matricula_base: list[float]
    matricula_escenario: list[float]
    ingreso_base: list[float] | None = None
    ingreso_escenario: list[float] | None = None
    costo_base: list[float] | None = None
    costo_escenario: list[float] | None = None
    investigacion_base: list[float] | None = None
    investigacion_escenario: list[float] | None = None
    carreras: list[CarreraCampus]


class InfoCostosCampus(BaseModel):
    """Provenance of the cost series: the cost version, the base year of its students, the year of its amounts (annual
    pesos of ``anio_costos``, no inflation adjustment) and the programs that have projected students but borrow a per-student cost rate from their faculty, else from the UCN."""

    version_costos: str
    anio_base: int
    anio_costos: int
    carreras_sin_datos: list[str]


class FilaDocentes(BaseModel):
    """One row of the students-per-professor indicator (D158): the whole UCN, a sede or a (sede, faculty) pair, with the yearly students and the
    permanent staff in full-time equivalents (JCE) of the base and the scenario (aligned with ``ResultadoEjecucion.anios``)."""

    nivel: Literal["ucn", "sede", "facultad"]
    sede: str
    facultad: str
    matricula_base: list[float]
    matricula_escenario: list[float]
    jce_base: list[float]
    jce_escenario: list[float]


class DocentesCampus(BaseModel):
    """Permanent staff of the cost document: the year of the staff list and of the credit weights that allocated it, the people and JCE of planta
    and of hourly teachers (those two are not in any ratio), the rows, and per sede the cut-year JCE not allocated to its programs."""

    anio: int
    anio_pesos: int
    personas: int
    jce: float
    personas_hora: int
    jce_hora: float
    filas: list[FilaDocentes]
    sin_asignar: dict[str, float]


class ResultadoCampus(BaseModel):
    """Expectation row (no bands) of every program of the engine, whatever the view scope: the campus map always shows the whole university."""

    unidades: list[UnidadCampus]
    costos: InfoCostosCampus | None = None
    docentes: DocentesCampus | None = None


class ReferenciaCrecimiento(BaseModel):
    """Illustration (never a forecast): expected enrolment and entrants of the view scope if the yearly intake grew ``pct`` % from the cut year
    to ``hasta`` (linear, flat after) while everything else stays as in the base. Aligned with ``anios``; expectation only, no band."""

    pct: float
    desde: int
    hasta: int
    ingresos: list[float]
    matricula_activa: list[float]


class ContribucionVariable(BaseModel):
    """Expected change against the base when ONLY the levers of one ``tipo`` act (all of that type together), over the view scope (D150). Every
    list is aligned with ``anios`` and holds expectation figures (no band): ``matricula`` is the active enrolment, ``ingresos`` the entrants,
    ``egresos`` the graduations and ``salidas`` the exits (``eliminacion`` + ``dejo_ucn``). ``titulados`` is ``None`` when titles are not measurable
    in the scope; the money lists (pesos) are ``None`` without finance data and ``margen`` also without cost data. Isolated runs do not add up to the
    result of the whole scenario: the levers act on each other."""

    tipo: str
    matricula: list[float]
    ingresos: list[float]
    egresos: list[float]
    salidas: list[float]
    titulados: list[float] | None = None
    ingreso: list[float] | None = None
    no_percibido: list[float] | None = None
    margen: list[float] | None = None
    # D151: change of the result of the WHOLE UCN (financial health, last reference year of the planilla); ``None`` without ``salud``. Unlike the other
    # money lists it is never limited to the view scope.
    resultado: list[float] | None = None
    # D152: the same change at each reference year, in the order of ``salud.referencias`` (the last list equals ``resultado``).
    resultado_por_referencia: list[list[float]] | None = None


class FilaHistoriaSalud(BaseModel):
    """One year of the planilla «Análisis de Ingresos y Costos» added over the whole UCN (pesos of that year)."""

    anio: int
    aranceles_pregrado: float
    aranceles_postgrado: float
    afd: float
    fbd: float
    otros_ingresos: float
    ingresos: float
    costos: float
    resultado: float


class LadoSalud(BaseModel):
    """Base or scenario of one reference year, aligned with ``anios`` (expectation, pesos of the reference year without inflation). ``arancel`` is the
    tuition of all programs scaled so the reference year matches the planilla; ``estado`` is what depends on the State (gratuidad part of the tuition
    + AFD + FBD); ``resultado_p5`` / ``resultado_p95`` cover only the enrolment error (not amounts, costs or State funds)."""

    arancel: list[float]
    afd: list[float]
    fbd: list[float]
    ingresos: list[float]
    costos: list[float]
    resultado: list[float]
    resultado_p5: list[float]
    resultado_p95: list[float]
    estado: list[float]


class ReferenciaSalud(BaseModel):
    """The health of the whole UCN computed with the amounts of the planilla of ``anio``: ``matricula`` is the UCN enrolment of that year the tuition
    per student is taken from and ``postgrado_otros`` the constant postgraduate and other income."""

    anio: int
    matricula: float
    postgrado_otros: float
    base: LadoSalud
    escenario: LadoSalud


class ResultadoSalud(BaseModel):
    """Financial health of the whole UCN (D151), independent of the view scope. ``historia``: the planilla by year; ``referencias``: ascending by year
    (the last two years of the planilla with a UCN enrolment figure)."""

    historia: list[FilaHistoriaSalud]
    referencias: list[ReferenciaSalud]
    nota: str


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
    # How the engine operates in the view scope (rates of the data version, base against scenario); ``None`` when the scope has no base entrants.
    radiografia: ResultadoRadiografia | None = None
    # Expected students and income per unit and program over the whole university (independent of the view scope).
    campus: ResultadoCampus | None = None
    # Base with the intake growing linearly (D149); ``None`` when the scope has no base entrants. Optional output: older results lack it.
    referencia_crecimiento: ReferenciaCrecimiento | None = None
    # Why the figures change (D150): the effect of each lever type on its own, in the order of ``TipoPalanca``; ``None`` without levers. Optional output.
    contribuciones: list[ContribucionVariable] | None = None
    # Financial health of the whole UCN (D151): ``None`` without finance, costs or the institutional totals. Optional output.
    salud: ResultadoSalud | None = None


class CatalogoPrograma(BaseModel):
    cod_programa: str
    nombre: str | None = None
    facultad: str | None = None
    sede: str | None = None
    duracion_nominal_sem: float | None = None
    fuente: str | None = None


class AnioHistorico(BaseModel):
    """Deviation of one year from the pooled window measure, in the unit of the lever (pp or %); ``pandemia``: years 2020 and 2021."""

    anio: int
    valor: float
    pandemia: bool = False


class ReferenciasHistoricas(BaseModel):
    """Scope value (entrant-weighted mean of each program's own value) of the three references of a lever, in the lever's unit."""

    mejor: float
    peor: float
    reciente: float


class HistoricoPalanca(BaseModel):
    """What the UCN actually went through in the scope of an effect lever (D139): the band of the yearly deviations (``minimo`` / ``maximo`` over every
    year, pandemic ones included), the years themselves and, for the levers that have them, the references. ``poco_firme``: few mature cohorts
    (timely graduation)."""

    minimo: float
    maximo: float
    desde: int
    hasta: int
    anios: list[AnioHistorico]
    poco_firme: bool = False
    referencias: ReferenciasHistoricas | None = None


class PalancaDescriptor(BaseModel):
    """What the interface may offer for one lever in the requested scope; ``pasos`` (vacancy steps by program, only those that exist in D131)
    only for ``vacantes``, and ``pasos_alcance``: the changes available in at least one program of the scope (sorted; ``None`` when none has steps),
    which the lever applies to the programs that have them and skips in the rest. ``carreras``: programs the lever reaches (each one gets the full value); ``absoluto_maximo``: per-program bound of
    ``matricula_nueva`` in ``absoluto`` (50 % of the smallest base intake of the scope; programs without intake are not touched)."""

    tipo: str
    unidades: list[str]
    minimo: float | None = None
    maximo: float | None = None
    supuesto_efecto: bool
    pasos: dict[str, list[float]] | None = None
    pasos_alcance: list[float] | None = None
    carreras: int | None = None
    absoluto_maximo: float | None = None
    # D139, only ``retencion_primer_anio``, ``salida_posterior`` and ``egreso_oportuno``. ``base``: the scope's base value of what the lever moves, from
    # the engine's own rates weighted by base entrants (percent: retention and timely graduation; per-semester exit hazard in percent for
    # ``salida_posterior``). ``historico``: ``None`` when the data version carries no history.
    base: float | None = None
    historico: HistoricoPalanca | None = None
    # D141. ``parte_eliminacion`` (only ``retencion_primer_anio`` and ``salida_posterior``): share in [0, 1] of the exits (eliminacion + dejo_ucn) of
    # the scope that is academic elimination, over the slots the lever acts on, weighted by the people at risk (current stock times the mean event
    # rates). ``titulacion``: ``base`` is the percent of egresses that get a title, weighted by the expected base egresses of each program, and
    # ``medible`` says whether titles are measurable in the scope (weighted share >= 80 %); the lever needs it.
    parte_eliminacion: float | None = None
    medible: bool | None = None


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
    # ``False`` when the figure adds only the programs that have their own SIES figure (it is not the institution total).
    completo: bool = True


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
    # D142: whether the cost mart is loaded too (and finance): only then are the cost levers offered and ``ejecutar`` returns ``finanzas.margen``.
    costos_disponible: bool = False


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


# ---------------------------------------------------------------------------------------------------- sweep (D140, part B)
class PlantillaPalanca(BaseModel):
    """The lever a sweep tries on every group: a lever without scope (the group is the scope). A ``alcance`` sent along is ignored."""

    tipo: TipoPalanca
    valor: float
    unidad: Literal["absoluto", "porcentaje", "pp", "personas"]
    aplicacion: Aplicacion
    referencia: Literal["mejor", "peor", "reciente"] | None = None
    afecta: Afecta = "ambas"  # D141: only ``retencion_primer_anio`` and ``salida_posterior``; left out of the dump when ``ambas``
    alcance: Alcance | None = None

    @model_serializer(mode="wrap")
    def _sin_afecta_por_defecto(self, siguiente: Any) -> dict:
        doc = siguiente(self)
        if doc.get("afecta") == "ambas":
            doc.pop("afecta", None)
        return doc


class SolicitudBarrido(BaseModel):
    """``realizaciones`` is bounded by ``nucleo.barrido`` (``ErrorPalanca`` with a field-level message), like in a scenario."""

    alcance_vista: Alcance
    horizonte_anios: Literal[1, 3, 5, 10, 15]
    palanca: PlantillaPalanca
    agrupar_por: Literal["facultad", "carrera"]
    realizaciones: int = 100
    semilla: int = Field(ge=0, le=2 ** 63 - 1)
    # Only these groups run (faculty names or program codes, as ``agrupar_por`` says), in the canonical order; unknown keys are an error. ``None``:
    # all of them. ``[]`` runs nothing (not even the base) and only returns ``grupos_todos``. Batches give the rows of the full call.
    grupos: list[str] | None = None


class FilaBarrido(BaseModel):
    """One group of the sweep. The ``delta_*`` figures are expected values of the lever on the group against the base, aggregated over the
    whole view scope: stock of the last projected year, egresses added up over the horizon and tuition revenue of the last year (``None`` without
    finance data); ``delta_margen`` is that revenue change minus the change of the direct cost (D142; ``None`` without finance AND costs). ``por100_*`` are the same per 100 base entrants of the group (``None`` when it has none). A group the lever cannot apply to
    has ``motivo`` (``sin_tramo_vacantes``, ``sin_ingresos_base``, ``fuera_de_tope``, ``referencia_sin_historia``) and no figures."""

    grupo: str
    nombre: str
    facultad: str
    n_carreras: int
    ingresos_base: float
    motivo: str | None = None
    delta_matricula: float | None = None
    delta_egresos: float | None = None
    delta_ingreso: float | None = None
    delta_margen: float | None = None  # D142: delta_ingreso minus the cost change of the last year, over the view; ``None`` without finance AND costs
    delta_titulados: float | None = None  # D141: titles over the horizon against the base; only for the ``titulacion`` lever, ``None`` otherwise
    por100_matricula: float | None = None
    por100_egresos: float | None = None
    por100_ingreso: float | None = None
    avisos: list[str] = Field(default_factory=list)


class GrupoBarrido(BaseModel):
    grupo: str
    nombre: str
    facultad: str
    n_carreras: int


class ResultadoBarrido(BaseModel):
    version_datos: str
    version_vigente: bool
    version_motor: str
    semilla: int
    realizaciones: int
    horizonte_anios: int
    anios: list[int]
    anio_final: int
    agrupar_por: Literal["facultad", "carrera"]
    # Every group of the view in canonical order, even when ``solicitud.grupos`` ran only a subset (``filas`` follows the same order).
    grupos_todos: list[GrupoBarrido]
    filas: list[FilaBarrido]
