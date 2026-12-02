"""Response models of the Neural API.

They are an allow-list: ``response_model`` drops every field not declared here, so a column added to a query can
never leak by accident. There is no RUT, name, teacher key or person-level row in any model. Nothing is hidden by size:
every group is served as stored, and a group of fewer than ``POCOS_CASOS`` people carries ``pocos_casos = True``.
"""
from __future__ import annotations

from datetime import datetime
from typing import Any, ClassVar

from pydantic import BaseModel, model_validator

from app.services.neural.rules import pocos_casos


class ConPocosCasos(BaseModel):
    """A row (or block) about a group of people: ``pocos_casos`` is computed from its size, whatever the document carried."""

    _clave_n: ClassVar[str] = "n"
    pocos_casos: bool = False

    @model_validator(mode="before")
    @classmethod
    def _marcar(cls, datos: Any) -> Any:
        if isinstance(datos, dict):
            return {**datos, "pocos_casos": pocos_casos(datos.get(cls._clave_n))}
        return datos


# --------------------------------------------------------------------------- #
# Percentile statistics shared by the cohort and program series
# --------------------------------------------------------------------------- #
class EstadisticaComparacion(ConPocosCasos):
    _clave_n: ClassVar[str] = "n_episodios"
    n_episodios: int
    n_activos: int
    n_promedio: int
    creditos_p25: float | None = None
    creditos_p50: float | None = None
    creditos_p75: float | None = None
    promedio_p25: float | None = None
    promedio_p50: float | None = None
    promedio_p75: float | None = None


# --------------------------------------------------------------------------- #
# Programs and cohorts
# --------------------------------------------------------------------------- #
class ProgramaResumen(BaseModel):
    cod_programa: str
    nombre_programa: str | None = None
    n_episodios: int
    primera_cohorte: str | None = None
    ultima_cohorte: str | None = None


class CohorteResultado(ConPocosCasos):
    _clave_n: ClassVar[str] = "n_ingreso"
    cohorte: str
    n_ingreso: int
    duracion: int | None = None
    duracion_anios: int | None = None
    censurado_d: bool
    censurado_d1: bool
    censurado_d2: bool
    titulados_d: int | None = None
    titulados_d1: int | None = None
    titulados_d2: int | None = None
    censurado_retencion: bool
    n_retencion_obs: int | None = None
    n_retenidos: int | None = None


class CohorteSemestre(EstadisticaComparacion):
    cohorte: str
    semestre_k: int


class ProgramaSemestre(EstadisticaComparacion):
    semestre_k: int


class CohortesPrograma(BaseModel):
    cod_programa: str
    nombre_programa: str | None = None
    resultados: list[CohorteResultado]
    semestres_por_cohorte: list[CohorteSemestre]
    semestres_programa: list[ProgramaSemestre]
    notas: list[str]


# --------------------------------------------------------------------------- #
# Quality
# --------------------------------------------------------------------------- #
class CargaFuente(BaseModel):
    fuente: str
    carga_wh: datetime | None = None
    filas_origen: int | None = None
    filas_insertadas: int | None = None
    terminado_en: datetime | None = None
    estado: str


class ChequeoFallido(BaseModel):
    chequeo: str
    valor_esperado: str | None = None
    valor_obtenido: str | None = None
    explicacion: str | None = None


class ResumenAuditoria(BaseModel):
    total: int
    ok: int
    fallidos: list[ChequeoFallido]


class ConstruccionMart(BaseModel):
    mart: str
    filas: int
    construido_en: datetime
    periodo_maximo: str | None = None


class Calidad(BaseModel):
    cargas: list[CargaFuente]
    auditoria: ResumenAuditoria
    marts: list[ConstruccionMart]
    cobertura: list[str]


# --------------------------------------------------------------------------- #
# Transfers between programs (P61): aggregates only; every count is served, small ones marked «pocos casos»
# --------------------------------------------------------------------------- #
class TipoTraslado(ConPocosCasos):
    tipo: str
    etiqueta: str
    descripcion: str
    cuenta_abandono: bool
    n: int


class TrasladoAnio(ConPocosCasos):
    anio: int
    tipo: str
    n: int


class FlujoTraslado(ConPocosCasos):
    cod_origen: str
    nombre_origen: str | None = None
    cod_destino: str
    nombre_destino: str | None = None
    n: int
    tipo_principal: str | None = None


class BalancePrograma(BaseModel):
    cod_programa: str
    nombre_programa: str | None = None
    ganados_total: int
    perdidos_total: int
    neto_total: int
    ganados_sin_eleccion: int
    perdidos_sin_eleccion: int
    neto_sin_eleccion: int


class FiltrosTraslado(BaseModel):
    anio_desde: int | None = None
    anio_hasta: int | None = None
    tipo: str | None = None
    solo_abandono: bool = False
    facultad: str | None = None


class RangoAnios(BaseModel):
    desde: int | None = None
    hasta: int | None = None


class InternosFacultad(ConPocosCasos):
    """Moves between two programs of the same faculty: they are in the summary once and listed apart here."""
    n: int
    flujos: list[FlujoTraslado]


class BalanceFacultad(BaseModel):
    """What the faculty gained from other faculties, lost to them, and the net; moves inside it are not in these figures."""
    facultad: str
    ganados_total: int
    perdidos_total: int
    neto_total: int
    ganados_sin_eleccion: int
    perdidos_sin_eleccion: int
    neto_sin_eleccion: int
    internos: InternosFacultad


class ResumenTraslados(BaseModel):
    facultad: str | None = None
    balance_facultad: BalanceFacultad | None = None
    filtros: FiltrosTraslado
    anios_disponibles: RangoAnios
    total: int
    ambiguos_excluidos: int
    por_tipo: list[TipoTraslado]
    por_anio: list[TrasladoAnio]
    flujos: list[FlujoTraslado]
    balance: list[BalancePrograma]
    notas: list[str]


class TipoConteo(ConPocosCasos):
    tipo: str
    etiqueta: str
    n: int


class ProgramaContraparte(ConPocosCasos):
    cod_programa: str
    nombre_programa: str | None = None
    n: int


class BalanceAnio(BaseModel):
    anio: int
    ganados: int
    perdidos: int
    neto: int


class TrasladosPrograma(BaseModel):
    cod_programa: str
    nombre_programa: str | None = None
    filtros: FiltrosTraslado
    balance: BalancePrograma
    entradas_por_tipo: list[TipoConteo]
    salidas_por_tipo: list[TipoConteo]
    origenes: list[ProgramaContraparte]
    destinos: list[ProgramaContraparte]
    por_anio: list[BalanceAnio]
    notas: list[str]


# --------------------------------------------------------------------------- #
# Models: benchmark aggregates only (no individual prediction exists in the API)
# --------------------------------------------------------------------------- #
class MetricaModelo(BaseModel):
    valor: float | None = None
    ic_inf: float | None = None
    ic_sup: float | None = None


class ModeloResultado(BaseModel):
    tarea: str
    corte_k: int
    modelo: str
    nombre: str
    familia: str
    escalon: int
    escalon_nombre: str
    n_evaluacion: int | None = None
    metricas: dict[str, MetricaModelo]


class ComparacionModelos(BaseModel):
    tarea: str
    corte_k: int
    modelo_a: str
    modelo_b: str
    metrica: str
    delta: float | None = None
    ic_inf: float | None = None
    ic_sup: float | None = None
    veredicto: str


class ParametroModelo(BaseModel):
    tarea: str
    corte_k: int
    modelo: str
    clave: str
    valor_num: float | None = None
    valor_texto: str | None = None


class TitularModelos(BaseModel):
    tarea: str
    orden: int
    clave: str
    texto: str


class ComparacionReentrenamiento(BaseModel):
    """One metric of a task before and after a retraining, with its 95 % interval; aggregates only."""

    tarea: str
    k: int | None = None
    modelo_antes: str
    modelo_despues: str
    metrica: str
    antes: float | None = None
    despues: float | None = None
    ic_lo: float | None = None
    ic_hi: float | None = None


class ResumenModelos(BaseModel):
    disponible: bool
    generado_en: datetime | None = None
    aviso: str
    modelos: list[ModeloResultado]
    comparaciones: list[ComparacionModelos]
    arquitectura: list[ParametroModelo]
    titulares: list[TitularModelos]
    notas: list[str]
    comparacion_reentrenamiento: list[ComparacionReentrenamiento] | None = None     # optional: absent until a retraining is adopted


class NodoMallaEjemplo(BaseModel):
    codigo: str
    nombre: str | None = None
    semestre: int
    creditos: float | None = None


class AristaMallaEjemplo(BaseModel):
    desde: str
    hacia: str


class MallaEjemplo(BaseModel):
    cod_programa: str | None = None
    nombre_programa: str | None = None
    catalogo: str | None = None
    semestre_max: int
    nodos: list[NodoMallaEjemplo]
    aristas: list[AristaMallaEjemplo]
    notas: list[str]


# --------------------------------------------------------------------------- #
# Models: per-task pages (T1-T6). Aggregates only: metrics, calibration deciles and group rates, never a person.
# --------------------------------------------------------------------------- #
class FichaTarea(BaseModel):
    tarea: str
    orden: int
    nombre: str
    pregunta: str
    poblacion: str
    evento: str
    estado: str
    estado_etiqueta: str
    veredicto_redes: str
    metrica_titular: str
    metrica_secundaria: str | None = None


class ModeloDestacado(BaseModel):
    modelo: str
    nombre: str
    metrica: MetricaModelo
    metrica_secundaria: MetricaModelo | None = None


class TarjetaTarea(BaseModel):
    tarea: str
    orden: int
    nombre: str
    pregunta: str
    evento: str
    estado: str
    estado_etiqueta: str
    veredicto_redes: str
    metrica: str
    metrica_secundaria: str | None = None
    variante: str
    corte_k: int
    etiqueta_vista: str
    concluyente: bool
    conservado: ModeloDestacado | None = None
    referencia: ModeloDestacado | None = None
    n_prueba: int | None = None
    tasa_prueba: float | None = None


class ResumenTareas(BaseModel):
    disponible: bool
    generado_en: datetime | None = None
    aviso: str
    tareas: list[TarjetaTarea]
    notas: list[str]


class NotaTarea(BaseModel):
    tipo: str
    orden: int
    texto: str


class VistaTarea(BaseModel):
    variante: str
    corte_k: int
    etiqueta: str
    principal: bool
    conservado_modelo: str | None = None
    referencia_modelo: str | None = None
    metrica_titular: str
    metrica_secundaria: str | None = None
    concluyente: bool
    pronostico_agregado: str
    nota: str | None = None


class ParticionTarea(BaseModel):
    variante: str
    corte_k: int
    particion: str
    n: int
    eventos: int | None = None
    tasa: float | None = None
    tasa_inf: float | None = None
    tasa_sup: float | None = None


class ModeloTarea(BaseModel):
    variante: str
    corte_k: int
    modelo: str
    nombre: str
    familia: str
    escalon: int
    escalon_nombre: str
    n_evaluacion: int | None = None
    conservado: bool
    metricas: dict[str, MetricaModelo]


class ComparacionTarea(BaseModel):
    variante: str
    corte_k: int
    modelo_a: str
    modelo_b: str
    metrica: str
    delta: float | None = None
    ic_inf: float | None = None
    ic_sup: float | None = None
    veredicto: str


class CalibracionTarea(ConPocosCasos):
    variante: str
    corte_k: int
    modelo: str
    decil: int
    n: int
    riesgo_medio: float | None = None
    tasa_observada: float | None = None


class DetalleTarea(BaseModel):
    tarea: FichaTarea
    aviso: str
    notas: list[NotaTarea]
    vistas: list[VistaTarea]
    particiones: list[ParticionTarea]
    modelos: list[ModeloTarea]
    comparaciones: list[ComparacionTarea]
    calibracion: list[CalibracionTarea]


class GrupoTarea(ConPocosCasos):
    """One group of a task view, as stored. The ``*_lo`` / ``*_hi`` pairs are its 95 % intervals; T6 rows add up the
    validation and test units and carry the expected risk of the kept model."""

    categoria: str
    grupo: str
    nombre: str
    facultad: str | None = None
    n: int
    eventos: int | None = None
    observada: float | None = None
    obs_inf: float | None = None
    obs_sup: float | None = None
    esperada: float | None = None
    esp_inf: float | None = None
    esp_sup: float | None = None
    referencia: float | None = None
    ap: float | None = None
    roc_auc: float | None = None
    ap_lo: float | None = None
    ap_hi: float | None = None
    auc_lo: float | None = None
    auc_hi: float | None = None
    tasa_lo: float | None = None
    tasa_hi: float | None = None
    esperado_lo: float | None = None
    esperado_hi: float | None = None


class ResumenGrupoTarea(BaseModel):
    categoria: str
    grupos_total: int | None = None
    mae_modelo: float | None = None
    mae_base: float | None = None
    spearman: float | None = None


class GruposTarea(BaseModel):
    tarea: str
    nivel: str
    variante: str
    corte_k: int
    evento: str
    pronostico_agregado: str
    grupos: list[GrupoTarea]
    resumen: list[ResumenGrupoTarea]
    notas: list[str]


# --------------------------------------------------------------------------- #
# Model shown with a conclusion (shared by the blocks of both views and by the cohorts of the projection)
# --------------------------------------------------------------------------- #
class ModeloVisible(BaseModel):
    """The kept model behind a block or a cohort: task, model, cut, partition and whether it is an expectation or a projection."""

    tarea: str
    tarea_nombre: str
    modelo: str
    modelo_nombre: str
    k: int
    corte: str
    particion: str
    tipo: str


def _modelo_o_nada(v: Any) -> ModeloVisible | None:
    """The label of a model, or ``None`` when ``v`` is not one: a bare code (documents exported before the labels existed) or a
    partial or malformed dict. It never raises: an unreadable label must not turn into a 500."""
    if isinstance(v, ModeloVisible):
        return v
    if isinstance(v, dict):
        try:
            return ModeloVisible.model_validate(v)
        except ValueError:
            return None
    return None


def _etiquetas_de(datos: dict) -> dict:
    """``modelo`` and ``modelos`` of a raw block, readable ones only, plus ``modelo_no_identificado``: True when the document
    carried a model that could not be read. The UI then shows no label at all (never «Dato observado», which is for blocks that
    genuinely have no model)."""
    bruto = datos.get("modelo")
    modelo = _modelo_o_nada(bruto)
    brutos = datos.get("modelos")
    modelos = [m for m in (_modelo_o_nada(x) for x in brutos) if m is not None] if isinstance(brutos, list) else None
    perdido = (bruto is not None and modelo is None) or (isinstance(brutos, list) and len(modelos or []) < len(brutos))
    return {**datos, "modelo": modelo, "modelos": modelos, "modelo_no_identificado": perdido}


class ConModelo(BaseModel):
    """A block with its model label. ``modelo`` is ``None`` for observed data (no model) and when ``modelos`` lists several."""

    modelo: ModeloVisible | None = None
    modelos: list[ModeloVisible] | None = None
    modelo_no_identificado: bool = False    # the document carried a model that cannot be read: no label, not «Dato observado»

    @model_validator(mode="before")
    @classmethod
    def _etiquetas(cls, datos: Any) -> Any:
        return _etiquetas_de(datos) if isinstance(datos, dict) else datos


def _mapa_modelos(datos: Any) -> Any:
    """``modelos`` of a view (block name -> label or list of labels): unreadable labels become ``None`` / are dropped."""
    if not isinstance(datos, dict) or not isinstance(datos.get("modelos"), dict):
        return datos
    limpio = {}
    for bloque, v in datos["modelos"].items():
        limpio[bloque] = [m for m in (_modelo_o_nada(x) for x in v) if m is not None] if isinstance(v, list) else _modelo_o_nada(v)
    return {**datos, "modelos": limpio}


class ProgramaFiltro(BaseModel):
    codigo: str
    nombre: str


class FacultadFiltro(BaseModel):
    """A filter of the cascade: «Toda la UCN» (no programs) or a faculty with the programs that can be picked under it."""

    facultad: str
    programas: list[ProgramaFiltro]


class ProgramaElegido(ProgramaFiltro):
    facultad: str


# --------------------------------------------------------------------------- #
# View "Lo que pasó" (historic results as numbers of students; aggregates, every cell served as stored)
# --------------------------------------------------------------------------- #
class HistCifraCuadre(BaseModel):
    """One side of a reconciliation line. A count-only indicator (enrollment) has ``numerador`` and ``pct`` empty."""

    numerador: int | None = None
    denominador: int | None = None
    pct: float | None = None


class HistDiferencia(BaseModel):
    """One named piece of the gap between the official figure and Neural's; ``n`` is signed and the last row closes the sum."""

    concepto: str
    etiqueta: str
    n: int


class HistNumDen(BaseModel):
    """A count over a base, for one cohort."""

    numerador: int
    denominador: int


class HistCuadreCohorte(BaseModel):
    """One cohort of a reconciliation line: the official figure (empty when the source has none for it) and Neural's."""

    cohorte: int
    oficial: HistNumDen | None = None
    neural: HistNumDen


class HistCuadre(BaseModel):
    """The official (SIES) figure next to Neural's, with the named pieces of the difference. ``oficial`` is empty when the
    official source has no figure for this filter or period; ``nivel_oficial`` says how fine that source is."""

    indicador: str
    fuente: str
    periodo: str
    nivel_oficial: str | None = None
    oficial: HistCifraCuadre | None = None
    neural: HistCifraCuadre
    diferencia: list[HistDiferencia] = []
    por_cohorte: list[HistCuadreCohorte] = []


class HistEmbudo(BaseModel):
    """Where the entries of the trajectory stand at the close of the horizon; the six parts add up to ``HistTrayectoria.n``."""

    egresados: int
    matriculados: int
    cambio_programa: int
    dejaron_ucn: int
    eliminados: int
    sin_informacion: int


class HistPrimerAnio(BaseModel):
    dejaron: int
    cambio_programa: int
    dejaron_ucn: int
    eliminados: int
    # `dejaron` = `no_siguieron` (N menos los retenidos); cambio/dejaron_ucn/eliminados son solo salidas registradas y no suman `dejaron`
    no_siguieron: int | None = None
    con_salida_registrada: int | None = None
    sin_salida_registrada: int | None = None


class HistTrayectoria(ConModelo, ConPocosCasos):
    horizonte_sem: int
    cohortes: list[int]
    n: int
    embudo: HistEmbudo
    primer_anio: HistPrimerAnio
    cuadre: list[HistCuadre] = []


class HistGeneracionResultado(BaseModel):
    """Counts of one cohort. A closed cohort uses the six parts of the funnel (``matriculados``, ``sin_informacion``); a cohort still
    being followed uses, instead of both, three parts for who has no graduation, exit or change yet: ``matriculado_en_plazo`` (enrolled
    in 2026-1, within the nominal duration plus 2 semesters), ``matriculado_sobre_plazo`` (enrolled, beyond that) and
    ``sin_matricula_actual`` (not enrolled in 2026-1). Every key is optional so one allow-list serves both; the parts add up to ``n``."""

    egresados: int
    matriculados: int | None = None
    cambio_programa: int
    dejaron_ucn: int
    eliminados: int
    sin_informacion: int | None = None
    matriculado_en_plazo: int | None = None
    matriculado_sobre_plazo: int | None = None
    sin_matricula_actual: int | None = None


class HistReprobacionPrimerAnio(BaseModel):
    """Observed course failure of the first year of a cohort: evaluated ATTEMPTS (course enrolments, not students) of its first
    regular semesters; ``semestres_contados`` is 1 or 2 (a semester of the pandemic or not yet closed is not counted)."""

    reprobados: int
    evaluados: int
    semestres_contados: int | None = None
    hasta: str | None = None                   # last period counted («202610»); names the observed period of an incomplete first year


class HistFamiliaBasica(BaseModel):
    """Course failure of one basic-science family in the first year of a cohort: ATTEMPTS (course enrolments), not students."""

    reprobados: int
    evaluados: int


class HistRamosBasicosPrimerAnio(BaseModel):
    """The first-year failure split by family (mathematics, physics, chemistry); a family without evaluated attempts is ``None``."""

    mat: HistFamiliaBasica | None = None
    fis: HistFamiliaBasica | None = None
    qui: HistFamiliaBasica | None = None


class HistDepartamentoPrimerAnio(BaseModel):
    """Course failure of one teaching department (or the folded «Otros departamentos» line, ``cod_depto`` ``None``) within a course type
    in the first year of a cohort: ATTEMPTS (course enrolments), not students."""

    grupo: str                                 # «profesional», «basicas», «general» or «otras»
    cod_depto: str | None = None
    nombre: str
    reprobados: int
    evaluados: int


class HistRamosPorTipoPrimerAnio(BaseModel):
    """The first-year failure split by course type relative to the program; a type without evaluated attempts is ``None``.
    ``departamentos`` lists the departments of each type (aggregates only)."""

    profesional: HistFamiliaBasica | None = None
    basicas: HistFamiliaBasica | None = None
    general: HistFamiliaBasica | None = None
    otras: HistFamiliaBasica | None = None
    departamentos: list[HistDepartamentoPrimerAnio] = []


class HistHabitualALaFecha(BaseModel):
    """The usual of a cohort still in progress, measured at the same number of semesters since entry (median of the closed cohorts
    of the program without the selected one); a figure is ``None`` with fewer than 3 closed cohorts."""

    semestres: int
    n_cerradas: int
    egresados: float | None = None
    cambio_programa: float | None = None
    dejaron_ucn: float | None = None
    eliminados: float | None = None


class HistGeneracionFila(ConPocosCasos):
    """One entry cohort of a filter. ``pocos_casos`` is a mark, never a filter; ``siguieron_2do_anio`` is empty until the second
    year of the cohort has been observed. ``reprobacion_primer_anio`` is empty (with its ``_motivo``: «pandemia», «sin_observar»
    or «sin_notas») when the first year cannot be observed; both default to ``None`` so older documents still validate."""

    cohorte: int
    n: int
    estado: str                                # «cerrada» or «en_curso»
    semestres_observados: int
    resultado: HistGeneracionResultado
    siguieron_2do_anio: HistNumDen | None = None
    retencion_oficial: HistNumDen | None = None      # SIES first-year retention of the cohort for the same filter; ``None`` without a figure
    reprobacion_primer_anio: HistReprobacionPrimerAnio | None = None
    reprobacion_primer_anio_motivo: str | None = None
    ramos_basicos_primer_anio: HistRamosBasicosPrimerAnio | None = None      # optional: absent in older documents
    ramos_por_tipo_primer_anio: HistRamosPorTipoPrimerAnio | None = None     # optional: absent in older documents
    # the same first-year figures over the FIRST semester only: the usual of a cohort whose first year is still incomplete
    reprobacion_primer_semestre: HistReprobacionPrimerAnio | None = None
    ramos_basicos_primer_semestre: HistRamosBasicosPrimerAnio | None = None
    ramos_por_tipo_primer_semestre: HistRamosPorTipoPrimerAnio | None = None
    habitual_a_la_fecha: HistHabitualALaFecha | None = None                    # only for a cohort in progress


class HistGeneraciones(BaseModel):
    horizonte_sem: int
    corte: str
    filas: list[HistGeneracionFila]


class HistSemestre(BaseModel):
    """One row of the by-semester series. Its percentages are shares of the whole cohort (``HistSemestres.n``), so the
    «pocos casos» mark is the parent's (``HistSemestres.pocos_casos``) and every row inherits it."""

    semestre: int
    dejan: int | None = None
    cambio_programa: int | None = None
    dejan_ucn: int | None = None
    eliminados: int | None = None
    pct_dejan: float | None = None
    pct_cambio_programa: float | None = None
    pct_dejan_ucn: float | None = None
    pct_eliminados: float | None = None


class HistSemestres(ConModelo, ConPocosCasos):
    n: int
    medida: str | None = None
    bajas: int | None = None
    bajas_primer_anio: int | None = None
    pct_bajas_primer_anio: float | None = None
    pct_bajas: float | None = None
    filas: list[HistSemestre]


class HistPuente(BaseModel):
    """From the entries the SIES rule looks at to the students the model looks at: entradas - salieron_primer_semestre - sin_t1_otro = base_modelo
    (``sin_t1_otro`` can be negative)."""

    entradas: int
    salieron_primer_semestre: int
    sin_t1_otro: int
    base_modelo: int


class HistSiguieron(ConModelo, ConPocosCasos):
    n: int
    siguieron: int
    esperados: float
    pct_siguieron: float
    pct_esperado: float
    diferencia: float
    sin_facultad: int | None = None
    puente: HistPuente | None = None
    cuadre: list[HistCuadre] = []


class HistPuntoFacultad(ConPocosCasos):
    facultad: str
    n: int
    pct_siguieron: float
    pct_esperado: float


class HistAnio(ConPocosCasos):
    anio: int
    n: int
    eliminados: int
    tasa: float
    parcial: bool
    esperados: float | None = None
    tasa_esperada: float | None = None


class HistClave(BaseModel):
    anio: int
    eliminados: int


class HistTotalAnio(BaseModel):
    anio: int
    eliminados: int
    parcial: bool = False


class HistCausal(BaseModel):
    grupo: str
    etiqueta: str
    n: int | None = None
    pct: float | None = None


class HistCausales(BaseModel):
    total: int
    filas: list[HistCausal]


class HistEliminadoAnio(ConPocosCasos):
    """One calendar year of the section «Por año calendario»: people whose first ACADEMIC elimination falls in that year (each
    person once), the undergraduate enrollment it is read against, and the year's academic causales (they add up to
    ``eliminados``). ``volvieron`` is the part of them enrolled again the next year; ``administrativos`` (closures of the
    administrative kind) and ``otras`` are persons counted apart, never inside the rate."""

    _clave_n: ClassVar[str] = "eliminados"
    anio: int
    eliminados: int
    matriculados: int | None = None
    pct: float | None = None
    fuente_matriculados: str | None = None
    causales: list[HistCausalPrograma] = []
    volvieron: int | None = None
    administrativos: int = 0
    administrativos_causales: list[HistCausalPrograma] = []
    otras: int = 0
    cuadre: HistCuadre | None = None
    # A partial year (2026: only its 1st semester is closed) carries its counts without a rate (``pct`` None) and says why.
    parcial: bool = False
    periodos_cerrados: list[str] = []
    sin_tasa: str | None = None


class HistEliminados(ConModelo):
    totales: list[HistTotalAnio] = []
    anios: list[HistAnio]
    anio_reglamento: int
    clave: HistClave | None = None
    causales: HistCausales | None = None
    por_anio: list[HistEliminadoAnio] = []
    anio_resumen: int | None = None


class HistPuntoCurva(BaseModel):
    apoyados: float
    alcanzados: float


class HistAlcance(ConModelo, ConPocosCasos):
    n: int
    eventos: int
    fraccion_apoyo: float
    apoyados: int
    alcanzados: int
    pct_alcanzado: float
    de_cada_10: float
    al_azar_de_cada_10: float
    curva: list[HistPuntoCurva]


class HistPerfilFila(ConPocosCasos):
    grupo: str
    etiqueta: str
    n: int
    pct_siguieron: float | None = None
    pct_esperado: float | None = None


class HistPerfilDimension(BaseModel):
    dimension: str
    filas: list[HistPerfilFila]


class HistPerfil(ConModelo, ConPocosCasos):
    n: int
    nota_asociacion: bool
    dimensiones: list[HistPerfilDimension]


class HistPrimerSemestreFila(ConPocosCasos):
    reprobaciones: str
    n: int
    pct_siguieron: float | None = None


class HistPrimerSemestre(ConModelo, ConPocosCasos):
    n: int
    n_total: int | None = None
    sin_ramos: int | None = None
    nota_asociacion: bool
    filas: list[HistPrimerSemestreFila]


class HistRamoFila(BaseModel):
    codigo: str
    nombre: str
    depto: str | None = None
    intentos: int
    reprobados: int
    tasa: float
    lo: float | None = None
    hi: float | None = None


class HistRamos(ConModelo):
    desde: str
    hasta: str
    por_tasa: list[HistRamoFila]               # only the courses with at least ``minimo_intentos`` evaluated enrolments, by failure percentage
    por_volumen: list[HistRamoFila]
    minimo_intentos: int | None = None         # optional: absent in older documents


class HistEsperadoCifras(BaseModel):
    intentos: int
    observados: int
    esperados: float
    diferencia: float
    lo: float
    hi: float


class HistEsperadoRamo(HistEsperadoCifras):
    codigo: str
    nombre: str


class HistEsperadoDepto(HistEsperadoCifras):
    depto: str
    depto_desc: str


class HistEsperadoTotal(BaseModel):
    """Every course of the window (not only the listed ones): the overall gap between expected and observed failures."""

    intentos: int
    observados: int
    esperados: float


class HistEsperadoVentana(BaseModel):
    desde: str
    hasta: str
    ramos: list[HistEsperadoRamo]
    deptos: list[HistEsperadoDepto]
    total: HistEsperadoTotal | None = None     # optional: absent in older documents


class HistEsperado(ConModelo):
    ventanas: dict[str, HistEsperadoVentana]


class HistCuelloFila(BaseModel):
    codigo: str
    nombre: str
    reprobados: int
    dependientes: int
    impacto: int


class HistCuellos(ConModelo):
    filas: list[HistCuelloFila]


class HistSemestreMallaFila(BaseModel):
    semestre: int
    intentos: int
    reprobados: int | None = None
    tasa: float | None = None


class HistSemestreMalla(ConModelo):
    filas: list[HistSemestreMallaFila]


class HistCausalPrograma(BaseModel):
    grupo: str
    etiqueta: str
    n: int


class HistProgramaCausales(ConPocosCasos):
    _clave_n: ClassVar[str] = "total"
    cod_programa: str | None = None
    programa: str
    total: int
    causales: list[HistCausalPrograma] | None = None
    aparte: list[HistCausalPrograma] | None = None


class HistCausalesAnio(BaseModel):
    anio: int
    total: int
    parcial: bool = False
    periodos_cerrados: list[str] = []
    filas: list[HistProgramaCausales]


class HistCausalesPrograma(ConModelo):
    desde: str
    hasta: str
    nivel: str
    filas: list[HistProgramaCausales]
    anios: list[HistCausalesAnio] = []


class HistTiempoFila(ConPocosCasos):
    cod_programa: str
    programa: str
    n: int
    duracion_nominal_sem: int
    sede: str | None = None
    egresados: int | None = None
    a_tiempo: int | None = None
    mas_1: int | None = None
    mas_2: int | None = None
    despues: int | None = None
    fuera_horizonte: list[str] = []
    pct_a_tiempo: float | None = None
    pct_mas_1: float | None = None
    pct_mas_2: float | None = None


class HistAtrasoFila(ConPocosCasos):
    """One year of delay of the right-censored distribution: only the episodes whose follow-up covers that whole year are ``observados``;
    ``sin_seguimiento`` are the ones that do not live it yet (neither graduated nor "not graduated"). ``pocos_casos`` follows ``observados``."""

    _clave_n: ClassVar[str] = "observados"
    anios: int
    observados: int
    egresados: int
    hasta_aqui: int
    pct: float | None = None
    pct_acumulado: float | None = None
    sin_seguimiento: int = 0
    cohortes: list[int] | None = None


class HistAtrasoOportuna(ConPocosCasos):
    """Timely graduation: within the nominal duration plus one year (``plazo_sem`` semesters)."""

    _clave_n: ClassVar[str] = "observados"
    plazo_sem: int
    observados: int
    egresados: int
    pct: float | None = None


class HistAtraso(BaseModel):
    """The full distribution of the years of delay of EVERY cohort, right-censored (see ``vista_egreso.bloque_atraso``)."""

    regla: str
    plazo_oportuna_sem: int = 2
    n: int
    sin_duracion: int = 0
    cohortes: list[int] | None = None
    filas: list[HistAtrasoFila] = []
    oportuna: HistAtrasoOportuna | None = None


class HistTiempo(ConModelo):
    regla_duracion: str
    horizonte_sem: int | None = None
    n: int | None = None
    egresados: int | None = None
    sin_duracion: dict[str, int] | None = None
    filas: list[HistTiempoFila]
    atraso: HistAtraso | None = None


class HistSenal(BaseModel):
    familia: str
    etiqueta: str
    peso_pct: float
    caida_ap: float


class HistSenalesTarea(BaseModel):
    tarea: str
    k: int
    modelo: str
    n_muestra: int
    senales: list[HistSenal]


class HistSenales(ConModelo):
    aplica_a_poblacion: bool = False       # the signals describe the model, not the population picked in the filter
    tareas: list[HistSenalesTarea]


class HistEsperarComparacion(BaseModel):
    tarea: str
    k_antes: int
    k_despues: int
    de_cada_10_antes: float | None = None
    de_cada_10_despues: float | None = None


class HistEsperar(ConModelo):
    aplica_a_poblacion: bool = False       # the comparison describes the model, not the population picked in the filter
    comparaciones: list[HistEsperarComparacion]
    nota_poblaciones: bool


class HistoricoVista(BaseModel):
    disponible: bool
    filtro: str                                # the key served: «Toda la UCN», a faculty or a program code
    programa: ProgramaElegido | None = None    # set when the filter is a program
    filtros: list[str]                         # «Toda la UCN» and the faculties (unchanged)
    jerarquia: list[FacultadFiltro] = []       # the same filters as a cascade: faculties with their programs
    modelos: dict[str, ModeloVisible | list[ModeloVisible] | None] = {}   # model of every block, also of those that are lists

    @model_validator(mode="before")
    @classmethod
    def _modelos_legibles(cls, datos: Any) -> Any:
        return _mapa_modelos(datos)

    cohortes: dict[str, list[int] | None]
    periodo_causales_desde: str | None = None
    modelo_t1: str | None = None
    modelo_t5: str | None = None
    horizonte_sem: int | None = None
    trayectoria: HistTrayectoria | None = None
    generaciones: HistGeneraciones | None = None
    semestres: HistSemestres | None = None
    siguieron: HistSiguieron | None = None
    por_facultad: list[HistPuntoFacultad]
    eliminados: HistEliminados | None = None
    alcance: HistAlcance | None = None
    perfil_ingreso: HistPerfil | None = None
    primer_semestre: HistPrimerSemestre | None = None
    ramos_reprobados: HistRamos | None = None
    ramos_esperado: HistEsperado | None = None
    cuellos_botella: HistCuellos | None = None
    semestre_malla: HistSemestreMalla | None = None
    causales_programa: HistCausalesPrograma | None = None
    tiempo_egreso: HistTiempo | None = None
    senales: HistSenales | None = None
    esperar_semestre: HistEsperar | None = None
    aviso: str
    notas: list[str]


# --------------------------------------------------------------------------- #
# Tab "Lo que viene" (projection of the current students up to the close of the cut period; always a range)
# --------------------------------------------------------------------------- #
class ProyRango(BaseModel):
    """Expected count with its range. The range carries the error the model had in past generations (``generaciones`` of them); ``lo`` and ``hi``
    are ``None`` where no past generation can back one («sin rango validado»). ``rango_extrapolado``: the lead is beyond the follow-up of the
    history, so the widest scale observed for that quantity was used."""

    esperados: float
    lo: float | None = None
    hi: float | None = None
    generaciones: int | None = None
    rango_extrapolado: bool = False


class ProyHito(ProyRango):
    desde: str
    hasta: str


class ProyCohorte(ProyRango, ConPocosCasos):
    """One entry of ``por_cohorte``: a cohort. A document exported before the suppression was lifted may still carry an
    «otros» entry whose model, cut and horizon are ``None``; it is served as it is."""

    @model_validator(mode="before")
    @classmethod
    def _etiqueta(cls, datos: Any) -> Any:
        return _etiquetas_de({**datos, "modelos": None}) if isinstance(datos, dict) else datos

    cohorte: int | str
    k: int | None = None
    modelo: ModeloVisible | None = None
    modelo_no_identificado: bool = False
    corte: str | None = None
    horizonte: str | None = None
    horizonte_desde: str | None = None
    n: int
    sin_historial_beneficios: int | None = None


class ProyCohorteEgreso(ConPocosCasos):
    @model_validator(mode="before")
    @classmethod
    def _etiqueta(cls, datos: Any) -> Any:
        return _etiquetas_de({**datos, "modelos": None}) if isinstance(datos, dict) else datos

    cohorte: int | str
    k: int | None = None
    modelo: ModeloVisible | None = None
    modelo_no_identificado: bool = False
    corte: str | None = None
    horizonte: str | None = None
    n: int
    nominal: ProyHito | None = None
    nominal_mas_2: ProyHito | None = None


class ProyAnio(BaseModel):
    """One calendar year of the outlook of a cohort: at the end of ``periodo`` (``AAAA20``), how many of its current students are expected to have
    graduated, to have left (elimination included) and to still be studying. The three expected counts add up to the cohort's ``n``."""

    anio: int
    periodo: str
    egresados: ProyRango
    salidas: ProyRango
    siguen: ProyRango


class ProyPerspectivaCohorte(ConPocosCasos):
    """Year-by-year outlook of the current students of one cohort (T3 competing risks), up to the last year its model predicts."""

    @model_validator(mode="before")
    @classmethod
    def _etiqueta(cls, datos: Any) -> Any:
        return _etiquetas_de({**datos, "modelos": None}) if isinstance(datos, dict) else datos

    cohorte: int
    n: int
    k: int | None = None
    corte: str | None = None
    ultimo_anio: int | None = None
    modelo: ModeloVisible | None = None
    modelo_no_identificado: bool = False
    anios: list[ProyAnio]


class ProyHorizonte(ConPocosCasos):
    """The whole block at the end of the projected year (2027): expected graduated, left and still studying."""

    periodo: str
    n: int
    egresados: ProyRango
    salidas: ProyRango
    siguen: ProyRango


class ProyContinuidad(ConModelo, ProyRango, ConPocosCasos):
    n: int
    por_cohorte: list[ProyCohorte]


class ProyEliminacion(ConModelo, ProyRango, ConPocosCasos):
    n: int
    por_cohorte: list[ProyCohorte]
    observados_hasta_hoy: int | None = None
    periodo_observado: str
    orientativo: bool


class ProyEgreso(ConModelo, ConPocosCasos):
    n: int
    regla: str
    nominal: ProyHito | None = None
    nominal_mas_2: ProyHito | None = None
    ya_pasado_nominal: int | None = None
    ya_pasado_nominal_mas_2: int | None = None
    horizonte_truncado: int | None = None
    por_cohorte: list[ProyCohorteEgreso]
    horizonte_2027: ProyHorizonte | None = None           # absent in a document exported before the 2027 horizon
    perspectiva: list[ProyPerspectivaCohorte] = []


class ProyUmbral(ConModelo, ConPocosCasos):
    """The four Art. 46 categories, always present in a current document (``None`` only in a stale one)."""

    n: int
    en_umbral: int | None = None
    a_1: int | None = None
    a_2: int | None = None
    lejos: int | None = None
    nota_p58: bool
    # Descriptive count beside the threshold: current students beyond the nominal duration + 2 years (not a model); absent in an older document.
    dispersion: int | None = None
    dispersion_sin_duracion: int | None = None
    # Letters a, b and c of Art. 46: students in the Art. 45 alert in the last closed semester (overlaps the categories) and the nearest letter
    # of each student; absent in a document exported before the 2024 regulation was read.
    alerta_art45: int | None = None
    letra_cercana: dict[str, int] | None = None


class ProySinProyeccion(BaseModel):
    n: int


class ProyErrorHistorico(BaseModel):
    """How the ranges of the projection are built: the method, the scope of each scale and the scales used with the cohorts they come from
    (aggregates; nothing per person). Free-form lists on purpose: the page only explains them."""

    version: int | None = None
    metodo: str | None = None
    alcance: dict[str, str] = {}
    cohortes: dict[str, Any] = {}
    escalas: dict[str, Any] | None = None


class ProyCeldaAjustada(BaseModel):
    tarea: str
    k: int
    causa: str | None = None


class ProyAjusteReglamento(BaseModel):
    """Which cells of the projection were shifted in level to the 2024 regulation (aggregates; absent in a document exported before it)."""

    celdas_adoptadas: list[ProyCeldaAjustada] = []
    celdas_evaluadas: int | None = None
    supuesto: str | None = None


class ProyeccionVista(BaseModel):
    disponible: bool
    filtro: str                                # the key served: «Toda la UCN», a faculty or a program code
    programa: ProgramaElegido | None = None    # set when the filter is a program
    filtros: list[str]                         # «Toda la UCN» and the faculties (unchanged)
    jerarquia: list[FacultadFiltro] = []       # the same filters as a cascade: faculties with their programs
    modelos: dict[str, ModeloVisible | list[ModeloVisible] | None] = {}

    @model_validator(mode="before")
    @classmethod
    def _modelos_legibles(cls, datos: Any) -> Any:
        return _mapa_modelos(datos)

    corte: str | None = None
    sin_proyeccion: ProySinProyeccion | None = None
    error_historico: ProyErrorHistorico | None = None
    ajuste_reglamento: ProyAjusteReglamento | None = None
    continuidad: ProyContinuidad | None = None
    eliminacion: ProyEliminacion | None = None
    egreso: ProyEgreso | None = None
    umbral: ProyUmbral | None = None
    aviso: str
    notas: list[str]


class AceptacionEstado(BaseModel):
    """Current confidentiality text, its version and whether the caller already accepted it."""

    version: str
    texto: str
    aceptada: bool


class AceptacionCuerpo(BaseModel):
    version: str
