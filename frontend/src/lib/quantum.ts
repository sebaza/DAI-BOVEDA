// DAI Quantum: tipos (espejo de backend/app/services/simulador/quantum/schemas.py y palancas.py), formatos y escenario por defecto. Sin React ni DOM.
import { QUANTUM_TEXTOS } from "./quantumTextos";

// ---- Escenario (cuerpo de POST/PUT, espejo de palancas.py) ----
export type TipoAlcance = "ucn" | "sede" | "facultad" | "carreras";
export interface Alcance { tipo: TipoAlcance; valores: string[] }
export type TipoPalanca = "matricula_nueva" | "vacantes" | "retencion_primer_anio" | "salida_posterior" | "egreso_oportuno" | "titulacion" | "arancel" | "cobertura_gratuidad" | "becas_propias" | "planta_academica" | "honorarios_hora" | "afd" | "fbd";
/** Palancas de costo (D142): planta académica y honorarios por hora; solo existen con datos de ingresos y de costos (`costos_disponible`) y rigen para la UCN, una sede o una facultad, nunca para carreras sueltas. */
export const PALANCAS_DE_COSTO: readonly TipoPalanca[] = ["planta_academica", "honorarios_hora"];
/** Aportes del Estado (D151): AFD y FBD, en % del monto de la planilla de ingresos y costos. Son montos de toda la universidad: rigen solo para toda la UCN y existen con datos de ingresos, de costos y de los totales de la planilla. */
export const PALANCAS_DE_ESTADO: readonly TipoPalanca[] = ["afd", "fbd"];
/** Variables que conservan su destino al cambiar la vista (nunca se convierten en las carreras de la vista, que el motor rechaza): las de costo y las del Estado. */
export const PALANCAS_DE_DESTINO_FIJO: readonly TipoPalanca[] = [...PALANCAS_DE_COSTO, ...PALANCAS_DE_ESTADO];
/** Palancas contables: no cambian la matrícula; solo existen cuando hay datos de ingresos cargados (`finanzas_disponible`); las de costo, además, con costos; las del Estado, además, con los totales de la planilla. */
export const PALANCAS_CONTABLES: readonly TipoPalanca[] = ["arancel", "cobertura_gratuidad", "becas_propias", ...PALANCAS_DE_COSTO, ...PALANCAS_DE_ESTADO];
export type UnidadPalanca = "absoluto" | "porcentaje" | "pp" | "personas";
export interface Aplicacion { modo: "inmediata" | "desde" | "gradual"; desde?: number | null; hasta?: number | null }
/** Valor histórico de la variable en cada carrera del alcance (D139): el mejor año, el peor año o el promedio de los últimos años; no incluye 2020–2021. */
export type ReferenciaHistorica = "mejor" | "peor" | "reciente";
export const REFERENCIAS_HISTORICAS: readonly ReferenciaHistorica[] = ["mejor", "peor", "reciente"];
/** Qué salida mueve Retención de primer año o Salida posterior (D141): las dos (por defecto), solo la eliminación académica o solo el abandono. */
export type AfectaA = "ambas" | "eliminacion" | "abandono";
export const AFECTA_A: readonly AfectaA[] = ["ambas", "eliminacion", "abandono"];
/** Con `referencia`, el servidor ignora `valor` (se envía 0). Solo retención de primer año y salida posterior la admiten, y solo con `afecta` «ambas». `afecta` no viaja cuando es «ambas». */
export interface Palanca { tipo: TipoPalanca; alcance: Alcance; valor: number; unidad: UnidadPalanca; aplicacion: Aplicacion; referencia?: ReferenciaHistorica; afecta?: AfectaA }
export type Horizonte = 1 | 3 | 5 | 10 | 15;
/** D144: cómo se creó un escenario a partir de texto. Solo un registro: no entra en el cálculo ni en la huella de las cifras. */
export type OrigenSugerencia = "dicho" | "supuesto";
export interface SugerenciaOrigen { tipo: string; alcance: Alcance; valor: number; unidad: string; aplicacion: Aplicacion; origen: OrigenSugerencia; frase: string; porque: string; alternativa?: string | null }
export interface SinVariableTexto { frase: string; motivo: string }
export interface OrigenTexto { textos: string[]; sugerencias: SugerenciaOrigen[]; sin_variable: SinVariableTexto[]; modelo?: string | null }
export interface Escenario {
  nombre: string;
  alcance_vista: Alcance;
  horizonte_anios: Horizonte;
  palancas: Palanca[];
  semilla: number;
  realizaciones: number;
  /** Solo si el escenario se creó desde texto; ausente en los demás (así su huella no cambia). */
  origen_texto?: OrigenTexto;
}

// ---- Asistente de texto (D144, espejo de sugerencias.py) ----
export type CodigoProblema = "fuera_de_rango" | "no_aplicable";
/** Una variable que la IA propone mover. `valor` ya viene en la unidad de la variable (un cambio relativo ya está convertido a puntos con la base del alcance). */
export interface SugerenciaTexto {
  id: string; tipo: TipoPalanca; origen: OrigenSugerencia; frase: string; porque: string; alternativa: string | null;
  valor: number; unidad: UnidadPalanca; alcance: Alcance; aplicacion: Aplicacion;
  valor_pedido: number | null; relativo: boolean;
  /** Tasa del alcance en %, y la que resultaría con `valor`; `null` si la variable no es una tasa. */
  base: number | null; resultante: number | null;
  problema: string | null; codigo_problema: CodigoProblema | null;
  carreras: number | null; con_historia: boolean;
}
export interface PropuestaTexto { nombre: string; resumen: string; sugerencias: SugerenciaTexto[]; sin_variable: SinVariableTexto[]; conflicto: string | null; modelo: string | null }
export interface SolicitudAsistente { texto: string; alcance_vista: Alcance; horizonte_anios: Horizonte; textos_previos: string[]; propuesta: PropuestaTexto | null }

/** Matrícula esperada e ingreso por arancel de una carrera, por año (orden de `anios`); el ingreso es `null` sin datos de ingresos. */
export interface CarreraCampus { codigo: string; nombre: string; matricula_base: number[]; matricula_escenario: number[]; ingreso_base?: number[] | null; ingreso_escenario?: number[] | null; costo_base?: number[] | null; costo_escenario?: number[] | null; investigacion_base?: number[] | null; investigacion_escenario?: number[] | null }
/** Estudiantes y JCE de planta por año de una fila de `DocentesCampus`: lo que la vista Campus une a cada unidad para mostrar estudiantes por profesor. */
export type PlantaCampus = Pick<FilaDocentes, "matricula_base" | "matricula_escenario" | "jce_base" | "jce_escenario">;
/** Unidad académica (sede + facultad): las mismas series, sumadas. Una misma facultad en dos sedes son dos unidades. `depende`: solo en la vista por unidad (`verCampus`), la facultad a la que pertenece. `planta`: no viene del motor; la pone `conPlanta`. */
export interface UnidadCampus { sede: string; facultad: string; depende?: string; matricula_base: number[]; matricula_escenario: number[]; ingreso_base?: number[] | null; ingreso_escenario?: number[] | null; costo_base?: number[] | null; costo_escenario?: number[] | null; investigacion_base?: number[] | null; investigacion_escenario?: number[] | null; planta?: PlantaCampus; carreras: CarreraCampus[] }
/** Todas las carreras del motor, sea cual sea el alcance de la vista (el mapa muestra siempre la universidad completa). */
/** Origen de las series de costo docente directo: versión, año base (pesos de ese año) y carreras con alumnos proyectados que usan un promedio por estudiante. */
export interface InfoCostosCampus { version_costos: string; anio_base: number; anio_costos: number; carreras_sin_datos: string[] }
/** Una fila del indicador de estudiantes por profesor de planta (D158): la UCN, una sede o un par sede-facultad, con estudiantes y jornadas completas equivalentes (JCE) de planta por año (orden de `anios`). */
export interface FilaDocentes { nivel: "ucn" | "sede" | "facultad"; sede: string; facultad: string; matricula_base: number[]; matricula_escenario: number[]; jce_base: number[]; jce_escenario: number[] }
/** Planta del documento de costos: año de la nómina y de los pesos del reparto, personas y JCE de planta y de honorarios, las filas y, por sede, los JCE del año de corte sin asignar a carreras. */
export interface DocentesCampus { anio: number; anio_pesos: number; personas: number; jce: number; personas_hora: number; jce_hora: number; filas: FilaDocentes[]; sin_asignar: Record<string, number> }
export interface ResultadoCampus { unidades: UnidadCampus[]; costos?: InfoCostosCampus | null; docentes?: DocentesCampus | null }
// ---- Resultado (espejo de schemas.py) ----
export type RangoSerie = "monte_carlo" | "ensanchado_backtest" | "solo_monte_carlo";
export interface Banda { esperado: number; p5: number; p50: number; p95: number; extrapolado: boolean }
export interface Serie {
  matricula_activa: Banda[];
  ingresos: Banda[];
  traslados_entrantes: Banda[];
  egresos: Banda[];
  /** `null` cuando la titulación no es medible para el alcance. */
  titulados: Banda[] | null;
  cambio_programa: Banda[];
  eliminacion: Banda[];
  dejo_ucn: Banda[];
}
/** Flujos esperados de un año proyectado: `previo` (matrícula que viene del año anterior) + entradas − salidas = `siguen`. */
export interface Flujo {
  anio: number;
  previo: number;
  ingresos: number;
  traslados_entrantes: number;
  egresos: number;
  cambio_programa: number;
  eliminacion: number;
  dejo_ucn: number;
  siguen: number;
}
/** Monto esperado de un pagador por año (orden de `anios`); `ingreso` es lo que la UCN percibe y `no_percibido` lo facturado que deja de percibir. */
export interface IngresoPagador { pagador: string; etiqueta: string; tipo: "ingreso" | "no_percibido"; base: number[]; escenario: number[] }
/** Ingreso esperado de una facultad o carrera del alcance en el último año proyectado. */
export interface FilaIngresoUnidad { tipo: "facultad" | "carrera"; codigo: string; nombre: string; facultad: string; base: number; escenario: number }
/** Costo directo esperado de un componente por año (orden de `anios`); `investigacion` no es un componente: es una parte de `planta`. */
export interface ComponenteCosto { componente: "planta" | "honorarios" | "otros"; etiqueta: string; base: number[]; escenario: number[] }
/** Costo, margen e investigación de una facultad o carrera en el último año proyectado: las mismas filas y el mismo orden que `ResultadoFinanzas.unidades`. */
export interface FilaMargenUnidad {
  tipo: "facultad" | "carrera"; codigo: string; nombre: string; facultad: string;
  costo_base: number; costo_escenario: number; margen_base: number; margen_escenario: number;
  /** `null` (o ausente) cuando el documento de costos no la informa. */
  investigacion_base?: number | null; investigacion_escenario?: number | null;
}
/** Margen de docencia (D142): ingreso por arancel menos costo directo de las unidades académicas, en pesos del documento de costos; solo local, salvo que se publique con costos. */
export interface ResultadoMargen {
  version_costos: string;
  anio_costos: number;
  nota: string;
  rango: "solo_monte_carlo";
  costo_base: Banda[]; costo_escenario: Banda[]; costo_diferencia: Banda[];
  margen_base: Banda[]; margen_escenario: Banda[]; margen_diferencia: Banda[];
  componentes: ComponenteCosto[];
  /** Esperado por año, dentro de la planta; `null` (o ausente) si el documento no la informa. */
  investigacion_base?: number[] | null; investigacion_escenario?: number[] | null;
  unidades: FilaMargenUnidad[];
  /** Carreras de la vista que toman la tasa de su facultad o de la UCN, y su parte (0 a 1) del costo base esperado del último año. */
  carreras_sin_datos?: string[];
  peso_costos_ajenos?: number | null;
  /** Solo en la vista UCN: costo directo que el documento deja fuera de las carreras, por grupo (`comunes`, `sin_repartir`, `fuera_del_modelo`). */
  no_asignado?: Record<string, number> | null;
}
/** Capa de ingresos por arancel: monto facturado (no recaudado) en pesos del año base, con rango solo de la simulación (Monte Carlo). */
export interface ResultadoFinanzas {
  version_finanzas: string;
  anio_base: number;
  nota: string;
  rango: "solo_monte_carlo";
  ingreso_base: Banda[];
  ingreso_escenario: Banda[];
  ingreso_diferencia: Banda[];
  no_percibido_base: number[];
  no_percibido_escenario: number[];
  por_pagador: IngresoPagador[];
  unidades: FilaIngresoUnidad[];
  conciliacion: Record<string, number>;
  /** Parte (0 a 1) del ingreso base esperado del último año proyectado que viene de carreras vigentes sin montos propios (`finanzas_sin_datos`); `null` si no hay. */
  peso_montos_ajenos?: number | null;
  /** D142: margen de docencia; `null` o ausente sin datos de costos (motor anterior o paquete sin costos): entonces nada del margen se muestra. */
  margen?: ResultadoMargen | null;
}
/** Un semestre desde el ingreso `j` (`semestre`) de la cohorte normalizada. Las tasas son condicionales a estar en riesgo al inicio de `j`, en el orden de
 * `ResultadoRadiografia.desenlaces`; `sigue` = 1 − su suma. `siguen_*` son las personas de la cohorte en riesgo al inicio de `j`; `salidas_*`, las salidas de
 * ese semestre por desenlace. `n_riesgo` es el histórico de personas en riesgo con que se estimó la tasa (`null` si la versión de datos no lo trae). */
export interface FilaRadiografia {
  semestre: number;
  n_riesgo: number | null;
  pocos_casos: boolean;
  palancas: string[];
  saturada: boolean;
  tasas_base: number[];
  tasas_escenario: number[];
  siguen_base: number;
  siguen_escenario: number;
  siguen_p5: number;
  siguen_p95: number;
  salidas_base: number[];
  salidas_escenario: number[];
}
export interface TotalRadiografia { base: number; escenario: number }
export interface TotalesRadiografia {
  egresan: TotalRadiografia;
  salen_ucn: TotalRadiografia;
  cambian_programa: TotalRadiografia;
  /** Suma de `siguen` sobre los semestres: lo que alimenta los ingresos por arancel. */
  semestres_matriculados: TotalRadiografia;
}
/** Ingreso de un semestre `j` desde el ingreso de la cohorte normalizada, en M$: por pagador de ingreso y por pagador no percibido (el orden de
 * `RadiografiaIngresos.pagadores_*`). `ingreso_p5` / `ingreso_p95`: rango 5–95 % del total del escenario (solo incertidumbre de las tasas). */
export interface FilaRadiografiaIngresos {
  semestre: number;
  ingreso_base: number[];
  ingreso_escenario: number[];
  no_percibido_base: number[];
  no_percibido_escenario: number[];
  ingreso_p5: number;
  ingreso_p95: number;
  ingreso_escenario_total: number;
}
export interface TotalesRadiografiaIngresos {
  ingreso_total: TotalRadiografia;
  no_percibido_total: TotalRadiografia;
  ingreso_por_semestre_matriculado: TotalRadiografia;
  por_pagador: Record<string, TotalRadiografia>;
}
/** Cómo se forma el ingreso por arancel de la misma cohorte: personas que siguen × monto anual facturado por estudiante ÷ 2. Monto facturado, no recaudado. */
export interface RadiografiaIngresos {
  /** «M$ de 2024, facturado». */
  unidad: string;
  pagadores_ingreso: string[];
  pagadores_no_percibido: string[];
  filas: FilaRadiografiaIngresos[];
  totales: TotalesRadiografiaIngresos;
  /** `monto_constante_por_semestre`, `montos_de_facultad`, `cambio_programa_sale_de_la_vista`. */
  avisos: string[];
}
/** Cómo opera el motor en el alcance, en el último año proyectado (palancas ya aplicadas), con las tasas reales de la versión de datos. */
export interface ResultadoRadiografia {
  anio_referencia: number;
  desenlaces: string[];
  tamano_cohorte_base: number;
  tamano_cohorte_escenario: number;
  /** Tamaño real de esa misma cohorte: los ingresos base proyectados para `anio_referencia` en el alcance. Todo lo que cuenta personas o pesos es lineal en la cohorte:
   * multiplicarlo por `ingresos_reales_base / tamano_cohorte_base` da la radiografía a tamaño real (sigue siendo UNA cohorte, no la matrícula). */
  ingresos_reales_base: number;
  carreras: number;
  carreras_facultad: number;
  /** Solo cuando el alcance es exactamente una carrera. */
  duracion_nominal: number | null;
  filas: FilaRadiografia[];
  totales: TotalesRadiografia;
  /** Quienes siguen matriculados después del último semestre `J` (la cola). */
  restan_base: number;
  restan_escenario: number;
  /** Palancas de ingreso (`matricula_nueva`, `vacantes`) que cambian el tamaño de la cohorte en el alcance. */
  palancas_ingreso: string[];
  rango: "solo_incertidumbre_tasas";
  /** `cambio_programa_sale_de_la_vista`, `tasas_de_facultad`, `palanca_saturada`, `pocos_casos`. */
  avisos: string[];
  /** `null` (o ausente) cuando no hay datos de ingresos cargados. */
  ingresos?: RadiografiaIngresos | null;
}
/** Por cohorte de ingreso y año: activos, egresos y titulados esperados (`null` antes de que ingrese; `titulados` es `null` si la titulación no es medible). */
export interface FilaCohorte { cohorte: number; activos: (number | null)[]; egresos: (number | null)[]; titulados: (number | null)[] | null }
export type MedidaCohorte = "activos" | "egresos" | "titulados";
/** Efecto esperado de un tipo de variable por sí solo contra la base (D150), alineado con `anios`; el dinero en pesos. `titulados` es `null` si no se pueden medir; el dinero, sin datos de ingresos (y el margen, sin costos). */
export interface ContribucionVariable {
  tipo: string;
  matricula: number[];
  ingresos: number[];
  egresos: number[];
  salidas: number[];
  titulados?: number[] | null;
  ingreso?: number[] | null;
  no_percibido?: number[] | null;
  margen?: number[] | null;
  /** D151: cambio del resultado de TODA la UCN (nunca limitado a la vista), con el último año de referencia; `null` o ausente sin `salud`. */
  resultado?: number[] | null;
  /** D152: el mismo cambio con cada año de referencia, en el orden de `salud.referencias`. */
  resultado_por_referencia?: number[][] | null;
}
/** Un año de la planilla «Análisis de Ingresos y Costos» sumada sobre toda la UCN (pesos de ese año). */
export interface FilaHistoriaSalud { anio: number; aranceles_pregrado: number; aranceles_postgrado: number; afd: number; fbd: number; otros_ingresos: number; ingresos: number; costos: number; resultado: number }
/** Base o escenario de un año de referencia, alineado con `anios` (pesos del año de referencia). `estado`: lo que depende del Estado (parte con gratuidad del arancel + AFD + FBD). El rango recoge solo el error de la matrícula. */
export interface LadoSalud { arancel: number[]; afd: number[]; fbd: number[]; ingresos: number[]; costos: number[]; resultado: number[]; resultado_p5: number[]; resultado_p95: number[]; estado: number[] }
/** La salud de toda la UCN calculada con los montos de la planilla de `anio`; `matricula` es la matrícula de la UCN de ese año; `postgrado_otros` es constante. */
export interface ReferenciaSalud { anio: number; matricula: number; postgrado_otros: number; base: LadoSalud; escenario: LadoSalud }
/** Salud financiera de toda la UCN (D151), independiente del alcance de la vista; las referencias van en orden de año. */
export interface ResultadoSalud { historia: FilaHistoriaSalud[]; referencias: ReferenciaSalud[]; nota: string }
export interface ResultadoEjecucion {
  version_datos: string;
  version_vigente: boolean;
  version_motor: string;
  semilla: number;
  realizaciones: number;
  horizonte_anios: number;
  anios: number[];
  /** Semestres proyectados de cada año: el de corte solo tiene AAAA20 (flujos de medio año); cada año proyectado tiene AAAA10 y AAAA20. */
  periodos_por_anio: string[][];
  base: Serie;
  escenario: Serie;
  diferencia: Serie;
  diferencia_pct: (number | null)[];
  acumulado: Record<string, number>;
  flujos: Flujo[];
  cohortes: FilaCohorte[];
  rango: "monte_carlo" | "ensanchado_backtest";
  /** Por indicador: ensanchado con su error de validación, rango de simulación validado, o solo simulación (sin validar). */
  rangos: Partial<Record<keyof Serie, RangoSerie>>;
  /** Huella de los tramos de vacantes (D131) que usó la ejecución. */
  huella_d131: string;
  titulacion_medible: boolean;
  avisos: string[];
  supuestos: string[];
  aviso_validacion: boolean;
  /** `null` cuando no hay datos de ingresos cargados. */
  finanzas: ResultadoFinanzas | null;
  /** `null` (o ausente) cuando el alcance no tiene ingresos base. */
  radiografia?: ResultadoRadiografia | null;
  /** Matrícula e ingreso esperados por unidad y carrera de toda la universidad; ausente en respuestas antiguas. */
  campus?: ResultadoCampus | null;
  /** Base con el ingreso creciendo de a poco (D149); `null` (o ausente en respuestas y paquetes antiguos) cuando el alcance no tiene ingresos base. */
  referencia_crecimiento?: ReferenciaCrecimiento | null;
  /** Por qué cambian las cifras (D150): el aporte de cada tipo de variable por separado; `null` sin variables y ausente en respuestas y paquetes antiguos. */
  contribuciones?: ContribucionVariable[] | null;
  /** Salud financiera de toda la UCN (D151): `null` o ausente sin datos de costos con los totales de la planilla (versiones y paquetes anteriores). */
  salud?: ResultadoSalud | null;
}
export interface CatalogoPrograma { cod_programa: string; nombre: string | null; facultad: string | null; sede: string | null; duracion_nominal_sem: number | null; fuente: string | null }
export interface PalancaDescriptor {
  tipo: string;
  unidades: string[];
  minimo: number | null;
  maximo: number | null;
  supuesto_efecto: boolean;
  /** Pasos de vacantes por carrera (solo `vacantes`). */
  pasos: Record<string, number[]> | null;
  /** Cambios de vacantes que tiene al menos una carrera del alcance (se aplican a las que los tienen y se omiten en el resto); `null` si ninguna tiene tramos. */
  pasos_alcance?: number[] | null;
  /** Carreras del alcance a las que llega la palanca (cada una recibe el valor completo). */
  carreras: number | null;
  /** Solo `matricula_nueva`: tope por carrera en personas (50 % de los ingresos base de la carrera con menos ingresos del alcance). */
  absoluto_maximo: number | null;
  /** Tasa actual del alcance, en %: retención y egreso; en `salida_posterior`, la tasa de salida por semestre. `null` sin dato. */
  base?: number | null;
  /** Lo observado en la variable (D139); `null` si no aplica o el paquete no trae historia. */
  historico?: HistoricoPalanca | null;
  /** D141, solo retención de primer año y salida posterior: parte (0 a 1) de las salidas que es eliminación académica en el alcance; `null` sin dato. */
  parte_eliminacion?: number | null;
  /** D141, solo `titulacion`: `false` si los titulados no se pueden medir en el alcance (menos del 80 % de los egresos se enlaza a un título); entonces el servidor deja fuera la variable y avisa. */
  medible?: boolean | null;
}
/** Franja observada de una variable, en su unidad (puntos o %): un valor por año y las referencias del alcance (promedio ponderado por ingresantes). */
export interface HistoricoPalanca {
  minimo: number;
  maximo: number;
  desde: number;
  hasta: number;
  anios: { anio: number; valor: number; pandemia: boolean }[];
  poco_firme: boolean;
  /** `null` en egreso oportuno (sin referencias). */
  referencias: Record<ReferenciaHistorica, number> | null;
}
export interface PuntoHistorico {
  anio: number;
  matricula_activa: number | null;
  ingresos: number | null;
  traslados_entrantes: number | null;
  egresos: number | null;
  titulados: number | null;
  cambio_programa: number | null;
  eliminacion: number | null;
  dejo_ucn: number | null;
}
/** `completo`: la cifra es el total; `false` si suma solo las carreras que tienen cifra oficial propia (ausente en un paquete anterior a D149). */
export interface PuntoOficial { anio: number; matricula_oficial: number; programas: number; completo?: boolean }
/** D149: matrícula activa e ingresos esperados si el ingreso anual sube de a poco (`pct` %, hasta el año `hasta`) desde el año de corte `desde`; en el orden de `anios`, sin rango. Una ilustración, no un pronóstico. */
export interface ReferenciaCrecimiento { pct: number; desde: number; hasta: number; ingresos: number[]; matricula_activa: number[] }
export interface BaseQuantum {
  version_datos: string;
  catalogo: CatalogoPrograma[];
  palancas: PalancaDescriptor[];
  historico: PuntoHistorico[];
  oficial: PuntoOficial[];
  interrupcion_pct: number | null;
  horizontes: number[];
  /** Hay datos de ingresos cargados: solo entonces se ofrecen las palancas contables y la ejecución trae `finanzas`. */
  finanzas_disponible: boolean;
  /** D142: hay datos de costos además de ingresos: solo entonces se ofrecen las variables de planta y honorarios y la ejecución trae `finanzas.margen`. Ausente en un motor anterior. */
  costos_disponible?: boolean;
}
export interface EscenarioGuardado {
  id: string;
  nombre: string;
  descripcion: string | null;
  autor_correo: string;
  creado: string;
  modificado: string;
  archivado: boolean;
  escenario: Escenario;
  version_datos: string;
  version_motor: string;
  origen_id: string | null;
  /** Tramos D131 que usa el escenario guardado (copia fija); `null` si se guardó antes de conservarlos. */
  vacantes_d131: Record<string, TramoD131Guardado[]> | null;
}
/** Tramo D131 de un escenario guardado: `n` y `anios` (la trayectoria de quienes entran por ese tramo, D138) faltan si se guardó antes de conservarla. */
export interface TramoD131Guardado { delta: number; vacantes_sin_llenar: number; n?: number; anios?: { anio: number; siguen: number; egresados: number; salidas: number }[] }
export interface Metricas { wape: number | null; mae: number | null; sesgo: number | null; cobertura_90: number | null }
export interface SerieValidada {
  anios: number[];
  observado: (number | null)[];
  esperado: number[];
  p5: number[];
  p50: number[];
  p95: number[];
  persistencia: (number | null)[] | null;
  tendencia: (number | null)[] | null;
  motor: Metricas;
  base_persistencia: Metricas | null;
  base_tendencia: Metricas | null;
}
export interface OrigenValidado { origen: string; poblacion_truncada: boolean; ventana_corta: boolean; horizontes: number[]; ucn: Record<string, SerieValidada> }
export interface PuertaValidacion { origen: string; gana: boolean | null; series: Record<string, Record<string, number | null>> }
export interface Validacion {
  version_datos: string;
  aviso_validacion: boolean;
  gana_a_persistencia: boolean | null;
  gate: PuertaValidacion;
  cobertura_ucn: Record<string, number>;
  cobertura_ucn_ensanchada: Record<string, number>;
  escala_relativa_ucn: Record<string, number>;
  origenes: OrigenValidado[];
}
export type FormatoExportacion = "csv" | "json";

// ---- Escenario por defecto ----
export const REALIZACIONES_POR_DEFECTO = 500;
export const NOMBRE_ESCENARIO_BASE = "Escenario sin cambios";

/** Escenario sin palancas: reproduce la línea base. La semilla es fija para que dos ejecuciones iguales den lo mismo. */
export function escenarioBase(alcance: Alcance, horizonte: number): Escenario {
  return {
    nombre: NOMBRE_ESCENARIO_BASE,
    alcance_vista: { tipo: alcance.tipo, valores: [...alcance.valores] },
    horizonte_anios: horizonte as Horizonte,
    palancas: [],
    semilla: 1,
    realizaciones: REALIZACIONES_POR_DEFECTO,
  };
}

// ---- Formatos (coma decimal, punto de miles; el menos tipográfico, como textoCambio de simulador.ts) ----
const MENOS = "−";

/** Número sin signo con coma decimal y punto de miles; `fijos` conserva los ceros decimales. */
function numeroAbs(abs: number, decimales: number, fijos: boolean): string {
  const [ent, dec = ""] = abs.toFixed(decimales).split(".");
  const miles = ent.replace(/\B(?=(\d{3})+(?!\d))/g, ".");
  const resto = fijos ? dec : dec.replace(/0+$/, "");
  return resto ? `${miles},${resto}` : miles;
}

const conSigno = (v: number, texto: string, explicito: boolean): string => {
  if (/^0(,0*)?$/.test(texto)) return texto;
  return v < 0 ? `${MENOS}${texto}` : explicito ? `+${texto}` : texto;
};

/** «12.345,6»: una decimal como máximo; sin decimales cuando es entero. */
export function formatoCifra(n: number): string {
  return conSigno(n, numeroAbs(Math.abs(n), 1, false), false);
}

/** Una parte (0 a 1) como porcentaje con una decimal y coma decimal: «1,6 %». */
export function formatoPorcentaje(parte: number): string {
  return `${numeroAbs(parte * 100, 1, true)} %`;
}

/** Pesos en millones con coma decimal: «12.345,6 M$». */
export function formatoMillones(pesos: number): string {
  return `${formatoCifra(pesos / 1e6)} M$`;
}

/** «31,0»: una decimal fija y coma decimal. */
export function formatoUnDecimal(n: number): string {
  return conSigno(n, numeroAbs(Math.abs(n), 1, true), false);
}

/** «+3,2» / «−0,4»: una decimal fija con signo (sin signo si redondea a cero). */
export function formatoUnDecimalFirmado(n: number): string {
  return conSigno(n, numeroAbs(Math.abs(n), 1, true), true);
}

/** «+10,0 %» / «−4,0 %»: un porcentaje con signo y una decimal (sin signo si redondea a cero). */
export function formatoPorcentajeFirmado(pct: number): string {
  return `${conSigno(pct, numeroAbs(Math.abs(pct), 1, true), true)} %`;
}

/** «+412 (+3,1 %)»; sin porcentaje cuando no está definido. */
export function formatoDiferencia(abs: number, pct: number | null): string {
  const principal = conSigno(abs, numeroAbs(Math.abs(abs), 1, false), true);
  if (pct === null) return principal;
  return `${principal} (${conSigno(pct, numeroAbs(Math.abs(pct), 1, true), true)} %)`;
}

// ---- Avisos ----
export const AVISOS_CONOCIDOS = ["matricula_no_oficial", "titulacion_no_medible", "titulacion_omitida", "ensanchado_backtest", "extrapolado", "aviso_validacion", "supuesto_efecto", "vacantes_d131_vigente", "vacantes_sin_trayectoria", "contable_sin_efecto_matricula"] as const;
const PREFIJO_SATURADA = "saturada:";
/** Avisos que llevan el código de la carrera: `finanzas_sin_datos:`, `cobertura_recortada:` y `vacantes_omitida:` (`<cod>`). */
const PREFIJOS_CON_CARRERA: readonly (readonly [string, "finanzasSinDatos" | "coberturaRecortada" | "vacantesOmitida" | "referenciaSinHistoria"])[] = [["finanzas_sin_datos:", "finanzasSinDatos"], ["cobertura_recortada:", "coberturaRecortada"], ["vacantes_omitida:", "vacantesOmitida"], ["referencia_sin_historia:", "referenciaSinHistoria"]];
const PREFIJO_FUERA_DE_LO_OBSERVADO = "fuera_de_lo_observado:";
/** Años de la franja observada por variable, para nombrarlos en el aviso de un valor fuera de lo observado. */
export type BandasObservadas = Readonly<Record<string, { desde: number; hasta: number }>>;

/** Texto en español de un código de aviso; `saturada:<cod>` lleva el código de la carrera. */
export function textoAviso(codigo: string, bandas?: BandasObservadas): string {
  const A = QUANTUM_TEXTOS.avisos;
  if (codigo.startsWith(PREFIJO_FUERA_DE_LO_OBSERVADO)) {
    const tipo = codigo.slice(PREFIJO_FUERA_DE_LO_OBSERVADO.length);
    const variable = (QUANTUM_TEXTOS.palancas.nombres as Record<string, string>)[tipo] ?? tipo;
    const b = bandas?.[tipo];
    return (b ? A.fueraDeLoObservadoAnios.replace("{desde}", String(b.desde)).replace("{hasta}", String(b.hasta)) : A.fueraDeLoObservado).replace("{variable}", variable);
  }
  if (codigo.startsWith(PREFIJO_SATURADA)) return A.saturada.replace("{cod}", codigo.slice(PREFIJO_SATURADA.length));
  for (const [prefijo, clave] of PREFIJOS_CON_CARRERA) if (codigo.startsWith(prefijo)) return A[clave].replace("{cod}", codigo.slice(prefijo.length));
  return (A as Record<string, string>)[codigo] ?? A.desconocido;
}

/** Diferencia con signo de dos montos YA en millones de pesos, con el porcentaje sobre la base: «+1,5 M$ (+3,1 %)». */
export function formatoDiferenciaMillones(base: number, escenario: number): string {
  const d = escenario - base;
  // Sobre una base en cero o negativa (un déficit) el porcentaje no se puede leer.
  return formatoDiferencia(d, base <= 0 ? null : (d / base) * 100).replace(/^([^ ]+)/, "$1 M$");
}

// ---- «Comparar dónde rinde» (barrido, espejo de schemas.py) ----
/** La variable que se prueba en cada grupo: una palanca sin alcance (el grupo es el alcance). Solo las que cambian la matrícula. */
export interface PlantillaBarrido { tipo: TipoPalanca; valor: number; unidad: UnidadPalanca; aplicacion: Aplicacion; referencia?: ReferenciaHistorica; afecta?: AfectaA }
export type AgruparPor = "facultad" | "carrera";
export interface SolicitudBarrido {
  alcance_vista: Alcance;
  horizonte_anios: Horizonte;
  palanca: PlantillaBarrido;
  agrupar_por: AgruparPor;
  realizaciones: number;
  semilla: number;
  /** Solo estos grupos (en el orden canónico); `[]` no corre nada y devuelve `grupos_todos`; `null`, todos. */
  grupos?: string[] | null;
}
export type MotivoBarrido = "sin_tramo_vacantes" | "sin_ingresos_base" | "fuera_de_tope" | "referencia_sin_historia";
export interface FilaBarrido {
  grupo: string; nombre: string; facultad: string; n_carreras: number; ingresos_base: number;
  motivo: MotivoBarrido | string | null;
  delta_matricula: number | null; delta_egresos: number | null; delta_ingreso: number | null;
  /** D142: Δ ingreso menos Δ costo del último año sobre la vista; `null` o ausente sin ingresos o sin costos. */
  delta_margen?: number | null;
  /** Solo en un barrido de `titulacion`; `null` en las demás variables. */
  delta_titulados?: number | null;
  por100_matricula: number | null; por100_egresos: number | null; por100_ingreso: number | null;
  avisos: string[];
}
export interface GrupoBarrido { grupo: string; nombre: string; facultad: string; n_carreras: number }
export interface ResultadoBarrido {
  version_datos: string; version_vigente: boolean; version_motor: string; semilla: number; realizaciones: number; horizonte_anios: number;
  anios: number[]; anio_final: number; agrupar_por: AgruparPor; grupos_todos: GrupoBarrido[]; filas: FilaBarrido[];
}
