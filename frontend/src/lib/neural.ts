// Cliente tipado de DAI Neural (/neural/*). Modo local: token de la sesión de la Bóveda. Modo Pages: respuestas precalculadas de wh-api con el token del PIN.
// Los tipos espejan backend/app/services/neural/schemas.py. Solo agregados: el módulo no consulta registros de personas.
import { API_PAGES_URL, limpiarToken, obtenerToken } from "./accesoPages";
import { API_BASE_URL as API_LOCAL_URL, SESSION_TOKEN_STORAGE_KEY } from "./sesionClaves";

// Build-time switch (see docs/github-pages.md). Declared in-file, with the literal
// `process.env.NEXT_PUBLIC_MODO`, so the bundler folds it and drops the dead branches.
const MODO_PAGES = process.env.NEXT_PUBLIC_MODO === "pages";

// Modo Pages: datos desde wh-api con el token del PIN (sessionStorage), sin cookies.
const API_BASE_URL = MODO_PAGES ? API_PAGES_URL : API_LOCAL_URL;

/** Error de una respuesta no exitosa, con mensaje ya apto para mostrar (sin datos de personas). */
export class NeuralError extends Error {
  readonly status: number;
  constructor(status: number, message: string) {
    super(message);
    this.name = "NeuralError";
    this.status = status;
  }
}

/** 403 `aceptacion_requerida`: falta aceptar la versión vigente de la declaración de confidencialidad. */
export class AceptacionRequerida extends NeuralError {
  readonly version: string;
  constructor(version: string) {
    super(403, "Debes aceptar la declaración de confidencialidad para ver DAI Neural.");
    this.name = "AceptacionRequerida";
    this.version = version;
  }
}

/** True when the error comes from an aborted request (not a real failure). */
export function esCancelacion(e: unknown): boolean {
  return e instanceof DOMException && e.name === "AbortError";
}

export function authHeaders(): Headers {
  const headers = new Headers();
  if (typeof window !== "undefined") {
    const token = MODO_PAGES ? obtenerToken() : window.localStorage.getItem(SESSION_TOKEN_STORAGE_KEY);
    if (token) headers.set("Authorization", `Bearer ${token}`);
  }
  return headers;
}

async function leerDetalle(res: Response): Promise<unknown> {
  try {
    return ((await res.json()) as { detail?: unknown }).detail;
  } catch {
    return null;
  }
}

function detalleFijo(detail: unknown): string | null {
  return typeof detail === "string" && detail.length <= 200 ? detail : null;
}

function aceptacionRequerida(detail: unknown): AceptacionRequerida | null {
  if (typeof detail !== "object" || detail === null) return null;
  const d = detail as { codigo?: unknown; version?: unknown };
  if (d.codigo !== "aceptacion_requerida") return null;
  return new AceptacionRequerida(typeof d.version === "string" ? d.version : "");
}

/** `modulo` es el nombre que ven las personas en los mensajes (DAI Neural por defecto; DAI Simulador para el simulador y Quantum). */
export async function errorDeRespuesta(res: Response, modulo = "DAI Neural"): Promise<NeuralError> {
  const detail = await leerDetalle(res);
  const detalle = detalleFijo(detail);
  // Modo Pages: un 401 es token vencido o revocado; se borra y reaparece la pantalla del PIN.
  // Un 403 (p. ej. wh-api aún sin /neural) no cierra la sesión: se informa en Neural y el Termómetro sigue.
  if (MODO_PAGES && res.status === 401) {
    limpiarToken();
    return new NeuralError(401, "Su acceso venció. Ingrese el PIN nuevamente.");
  }
  switch (res.status) {
    case 401:
      return new NeuralError(401, "Su sesión venció. Vuelva a ingresar.");
    case 403:
      return aceptacionRequerida(detail) ?? new NeuralError(403, `Su cuenta no tiene acceso a ${modulo}.`);
    case 404:
      // Modo Pages: «Esta combinación no está publicada…» viene en el detalle del servidor.
      return new NeuralError(404, (MODO_PAGES ? detalle : null) ?? "No se encontró lo solicitado.");
    case 409:
      return new NeuralError(409, "La declaración cambió. Recargue la página para ver la versión vigente.");
    case 422:
      return new NeuralError(422, "La solicitud no es válida.");
    case 503:
      // «(marts)» is developer wording that the local server adds to its detail.
      return new NeuralError(503, detalle?.replace(" (marts)", "") ?? `Por ahora no se pueden mostrar los datos de ${modulo}. Inténtelo más tarde.`);
    default:
      return new NeuralError(res.status, "No se pudo completar la consulta. Inténtelo nuevamente.");
  }
}

export async function getJson<T>(path: string, signal?: AbortSignal, modulo = "DAI Neural"): Promise<T> {
  const res = await fetch(`${API_BASE_URL}${path}`, { headers: authHeaders(), cache: "no-store", signal, credentials: MODO_PAGES ? "omit" : undefined });
  if (!res.ok) throw await errorDeRespuesta(res, modulo);
  return res.json() as Promise<T>;
}

// ---- Tipos (espejo de schemas.py) ----
export interface EstadisticaComparacion {
  n_episodios: number;
  n_activos: number;
  n_promedio: number;
  /** n < 10 (lo calcula el servidor): se muestra con la marca «pocos casos». */
  pocos_casos: boolean;
  creditos_p25: number | null;
  creditos_p50: number | null;
  creditos_p75: number | null;
  promedio_p25: number | null;
  promedio_p50: number | null;
  promedio_p75: number | null;
}

export interface ProgramaResumen {
  cod_programa: string;
  nombre_programa: string | null;
  n_episodios: number;
  primera_cohorte: string | null;
  ultima_cohorte: string | null;
}

export interface CohorteResultado {
  cohorte: string;
  n_ingreso: number;
  pocos_casos: boolean;
  duracion: number | null;
  duracion_anios: number | null;
  censurado_d: boolean;
  censurado_d1: boolean;
  censurado_d2: boolean;
  titulados_d: number | null;
  titulados_d1: number | null;
  titulados_d2: number | null;
  censurado_retencion: boolean;
  n_retencion_obs: number | null;
  n_retenidos: number | null;
}

export interface CohorteSemestre extends EstadisticaComparacion { cohorte: string; semestre_k: number }
export interface ProgramaSemestre extends EstadisticaComparacion { semestre_k: number }

export interface CohortesPrograma {
  cod_programa: string;
  nombre_programa: string | null;
  resultados: CohorteResultado[];
  semestres_por_cohorte: CohorteSemestre[];
  semestres_programa: ProgramaSemestre[];
  notas: string[];
}

export interface CargaFuente {
  fuente: string;
  carga_wh: string | null;
  filas_origen: number | null;
  filas_insertadas: number | null;
  terminado_en: string | null;
  estado: string;
}

export interface ChequeoFallido {
  chequeo: string;
  valor_esperado: string | null;
  valor_obtenido: string | null;
  explicacion: string | null;
}

export interface ConstruccionMart {
  mart: string;
  filas: number;
  construido_en: string;
  periodo_maximo: string | null;
}

export interface Calidad {
  cargas: CargaFuente[];
  auditoria: { total: number; ok: number; fallidos: ChequeoFallido[] };
  marts: ConstruccionMart[];
  cobertura: string[];
}


// ---- Traslados entre programas (P61): solo agregados; todo se entrega y los grupos de menos de 10 llevan pocos_casos ----
export type TipoTraslado =
  | "eleccion_especialidad" | "cambio_ciclo" | "continuacion_estudios" | "cambio_carrera" | "traslado_sede" | "traslado_otro";
export interface TipoTrasladoResumen { tipo: TipoTraslado; etiqueta: string; descripcion: string; cuenta_abandono: boolean; n: number; pocos_casos: boolean }
export interface TrasladoAnio { anio: number; tipo: TipoTraslado; n: number; pocos_casos: boolean }
export interface FlujoTraslado { cod_origen: string; nombre_origen: string | null; cod_destino: string; nombre_destino: string | null; n: number; tipo_principal: TipoTraslado | null; pocos_casos: boolean }
export interface BalancePrograma {
  cod_programa: string; nombre_programa: string | null;
  ganados_total: number; perdidos_total: number; neto_total: number;
  ganados_sin_eleccion: number; perdidos_sin_eleccion: number; neto_sin_eleccion: number;
}
export interface FiltrosTraslado { anio_desde: number | null; anio_hasta: number | null; tipo: TipoTraslado | null; solo_abandono: boolean; facultad?: string | null }
/** Traslados entre dos programas de la misma facultad: entran una vez en el resumen y se listan aparte. */
export interface InternosFacultad { n: number; pocos_casos: boolean; flujos: FlujoTraslado[] }
/** Lo que la facultad ganó de otras facultades, perdió hacia ellas y el neto; los traslados internos no entran en estas cifras. */
export interface BalanceFacultad {
  facultad: string;
  ganados_total: number; perdidos_total: number; neto_total: number;
  ganados_sin_eleccion: number; perdidos_sin_eleccion: number; neto_sin_eleccion: number;
  internos: InternosFacultad;
}
export interface ResumenTraslados {
  /** Con una facultad: los traslados que salen de ella o llegan a ella. Sin ella: toda la UCN. */
  facultad?: string | null;
  balance_facultad?: BalanceFacultad | null;
  filtros: FiltrosTraslado;
  anios_disponibles: { desde: number | null; hasta: number | null };
  total: number; ambiguos_excluidos: number;
  por_tipo: TipoTrasladoResumen[]; por_anio: TrasladoAnio[]; flujos: FlujoTraslado[];
  balance: BalancePrograma[]; notas: string[];
}
export interface TipoConteo { tipo: TipoTraslado; etiqueta: string; n: number; pocos_casos: boolean }
export interface ProgramaContraparte { cod_programa: string; nombre_programa: string | null; n: number; pocos_casos: boolean }
export interface BalanceAnio { anio: number; ganados: number; perdidos: number; neto: number }
export interface TrasladosPrograma {
  cod_programa: string; nombre_programa: string | null; filtros: FiltrosTraslado; balance: BalancePrograma;
  entradas_por_tipo: TipoConteo[]; salidas_por_tipo: TipoConteo[]; origenes: ProgramaContraparte[]; destinos: ProgramaContraparte[];
  por_anio: BalanceAnio[]; notas: string[];
}
export interface ParamsTraslados { anioDesde?: number | null; anioHasta?: number | null; tipo?: TipoTraslado | null; soloAbandono?: boolean; facultad?: string | null }

// ---- Modelos: métricas agregadas de los benchmarks (jamás predicciones individuales) ----
export type TareaModelo = "t1" | "t2" | "t3";
export interface MetricaModelo { valor: number | null; ic_inf: number | null; ic_sup: number | null }
export interface ModeloResultado {
  tarea: TareaId; corte_k: number; modelo: string; nombre: string; familia: string;
  escalon: number; escalon_nombre: string; n_evaluacion: number | null; metricas: Record<string, MetricaModelo>;
}
export type Veredicto = "mejora" | "sin_diferencia" | "empeora";
export interface ComparacionModelos {
  tarea: TareaModelo; corte_k: number; modelo_a: string; modelo_b: string; metrica: string;
  delta: number | null; ic_inf: number | null; ic_sup: number | null; veredicto: Veredicto;
}
export interface ParametroModelo { tarea: TareaModelo; corte_k: number; modelo: string; clave: string; valor_num: number | null; valor_texto: string | null }
export interface TitularModelos { tarea: TareaModelo; orden: number; clave: string; texto: string }
/** Una métrica de una tarea antes y después de un reentrenamiento, con su intervalo del 95 %. */
export interface ComparacionReentrenamiento {
  tarea: string; k: number | null; modelo_antes: string; modelo_despues: string; metrica: string;
  antes: number | null; despues: number | null; ic_lo: number | null; ic_hi: number | null;
}
export interface ResumenModelos {
  disponible: boolean; generado_en: string | null; aviso: string; modelos: ModeloResultado[];
  comparaciones: ComparacionModelos[]; arquitectura: ParametroModelo[]; titulares: TitularModelos[]; notas: string[];
  /** Solo cuando hay un reentrenamiento adoptado; ausente o nulo mientras tanto (no se dibuja nada). */
  comparacion_reentrenamiento?: ComparacionReentrenamiento[] | null;
}

// ---- Modelos por tarea (T1-T6): una página por tarea, siempre agregados ----
export type TareaId = "t1" | "t2" | "t3" | "t4" | "t5" | "t6";
export type EstadoTarea = "completo" | "exploratorio" | "dato_en_revision";
export type PronosticoAgregado = "confiable" | "descriptivo" | "no_confiable" | "no_disponible";
export type NivelGrupo = "programa" | "facultad" | "nivel_postgrado" | "sexo" | "via" | "tipo_colegio";
export interface FichaTarea {
  tarea: TareaId; orden: number; nombre: string; pregunta: string; poblacion: string; evento: string;
  estado: EstadoTarea; estado_etiqueta: string; veredicto_redes: string; metrica_titular: string; metrica_secundaria: string | null;
}
export interface ModeloDestacado { modelo: string; nombre: string; metrica: MetricaModelo; metrica_secundaria: MetricaModelo | null }
export interface TarjetaTarea {
  tarea: TareaId; orden: number; nombre: string; pregunta: string; evento: string; estado: EstadoTarea; estado_etiqueta: string;
  veredicto_redes: string; metrica: string; metrica_secundaria: string | null; variante: string; corte_k: number; etiqueta_vista: string;
  concluyente: boolean; conservado: ModeloDestacado | null; referencia: ModeloDestacado | null; n_prueba: number | null; tasa_prueba: number | null;
}
export interface ResumenTareas { disponible: boolean; generado_en: string | null; aviso: string; tareas: TarjetaTarea[]; notas: string[] }
export interface NotaTarea { tipo: "dato" | "pendiente" | "limite"; orden: number; texto: string }
export interface VistaTarea {
  variante: string; corte_k: number; etiqueta: string; principal: boolean; conservado_modelo: string | null; referencia_modelo: string | null;
  metrica_titular: string; metrica_secundaria: string | null; concluyente: boolean; pronostico_agregado: PronosticoAgregado; nota: string | null;
}
export interface ParticionTarea {
  variante: string; corte_k: number; particion: string; n: number; eventos: number | null; tasa: number | null;
  tasa_inf: number | null; tasa_sup: number | null;
}
export interface ModeloTarea {
  variante: string; corte_k: number; modelo: string; nombre: string; familia: string; escalon: number; escalon_nombre: string;
  n_evaluacion: number | null; conservado: boolean; metricas: Record<string, MetricaModelo>;
}
export interface ComparacionTarea {
  variante: string; corte_k: number; modelo_a: string; modelo_b: string; metrica: string;
  delta: number | null; ic_inf: number | null; ic_sup: number | null; veredicto: Veredicto;
}
export interface CalibracionTarea {
  variante: string; corte_k: number; modelo: string; decil: number; n: number; pocos_casos: boolean; riesgo_medio: number | null; tasa_observada: number | null;
}
export interface DetalleTarea {
  tarea: FichaTarea; aviso: string; notas: NotaTarea[]; vistas: VistaTarea[]; particiones: ParticionTarea[];
  modelos: ModeloTarea[]; comparaciones: ComparacionTarea[]; calibracion: CalibracionTarea[];
}
export interface GrupoTarea {
  categoria: string; grupo: string; nombre: string; facultad: string | null; n: number; eventos: number | null;
  observada: number | null; obs_inf: number | null; obs_sup: number | null; esperada: number | null; esp_inf: number | null;
  esp_sup: number | null; referencia: number | null; ap: number | null; roc_auc: number | null;
  /** Intervalos de 95 % (nulos cuando no se pueden calcular). */
  ap_lo: number | null; ap_hi: number | null; auc_lo: number | null; auc_hi: number | null;
  tasa_lo: number | null; tasa_hi: number | null; esperado_lo: number | null; esperado_hi: number | null;
  /** n < 10 (lo calcula el servidor). */
  pocos_casos: boolean;
}
export interface ResumenGrupoTarea {
  categoria: string; grupos_total: number | null; mae_modelo: number | null; mae_base: number | null; spearman: number | null;
}
export interface GruposTarea {
  tarea: TareaId; nivel: NivelGrupo; variante: string; corte_k: number; evento: string; pronostico_agregado: PronosticoAgregado;
  grupos: GrupoTarea[]; resumen: ResumenGrupoTarea[]; notas: string[];
}

export interface NodoMallaEjemplo { codigo: string; nombre: string | null; semestre: number; creditos: number | null }
export interface MallaEjemplo {
  cod_programa: string | null; nombre_programa: string | null; catalogo: string | null; semestre_max: number;
  nodos: NodoMallaEjemplo[]; aristas: { desde: string; hacia: string }[]; notas: string[];
}

/** Filtro de las dos vistas: una facultad o un programa, nunca ambos (el servidor responde 422); sin ninguno, toda la UCN. */
export interface FiltroVista { facultad: string | null; programa: string | null }

function paramsFiltro(f: FiltroVista): string {
  if (f.programa) return `?programa=${encodeURIComponent(f.programa)}`;
  return f.facultad ? `?facultad=${encodeURIComponent(f.facultad)}` : "";
}

function paramsTraslados(p: ParamsTraslados): string {
  const q = new URLSearchParams();
  if (p.anioDesde != null) q.set("anio_desde", String(p.anioDesde));
  if (p.anioHasta != null) q.set("anio_hasta", String(p.anioHasta));
  if (p.tipo) q.set("tipo", p.tipo);
  if (p.soloAbandono) q.set("solo_abandono", "true");
  if (p.facultad) q.set("facultad", p.facultad);
  const s = q.toString();
  return s ? "?" + s : "";
}

/** Estado de la declaración de confidencialidad (espejo de AceptacionEstado en schemas.py). */
export interface EstadoAceptacion {
  version: string; texto: string; aceptada: boolean;
}

/** Fecha de la última publicación al sitio (solo modo Pages); `respuestas` no se usa aquí. */
export interface PublicacionNeural {
  publicado_en: string;
}

async function postAceptacion(version: string): Promise<void> {
  // Modo Pages: la aceptación no se registra en el servidor (solo lectura); nunca se envía un POST.
  if (MODO_PAGES) return;
  const headers = authHeaders();
  headers.set("Content-Type", "application/json");
  const res = await fetch(`${API_BASE_URL}/neural/aceptacion`, {
    method: "POST", headers, cache: "no-store", body: JSON.stringify({ version }),
  });
  if (!res.ok) throw await errorDeRespuesta(res);
}

// ---- Endpoints ----
export const neuralApi = {
  aceptacion: (signal?: AbortSignal) => getJson<EstadoAceptacion>("/neural/aceptacion", signal),
  aceptar: (version: string) => postAceptacion(version),
  publicacion: (signal?: AbortSignal) => getJson<PublicacionNeural>("/neural/publicacion", signal),
  programas: (signal?: AbortSignal) => getJson<ProgramaResumen[]>("/neural/programas", signal),
  cohortes: (cod: string, signal?: AbortSignal) =>
    getJson<CohortesPrograma>(`/neural/programa/${encodeURIComponent(cod)}/cohortes`, signal),
  calidad: (signal?: AbortSignal) => getJson<Calidad>("/neural/calidad", signal),
  trasladosResumen: (p: ParamsTraslados, signal?: AbortSignal) =>
    getJson<ResumenTraslados>(`/neural/traslados/resumen${paramsTraslados(p)}`, signal),
  trasladosPrograma: (cod: string, p: ParamsTraslados, signal?: AbortSignal) =>
    getJson<TrasladosPrograma>(`/neural/traslados/programa/${encodeURIComponent(cod)}${paramsTraslados(p)}`, signal),
  mallaEjemplo: (cod: string | null, semestreMax: number, signal?: AbortSignal) =>
    getJson<MallaEjemplo>(`/neural/modelos/malla-ejemplo?semestre_max=${semestreMax}${cod ? `&cod_programa=${encodeURIComponent(cod)}` : ""}`, signal),
  historico: (filtro: FiltroVista, signal?: AbortSignal) => getJson<HistoricoVista>(`/neural/historico${paramsFiltro(filtro)}`, signal),
  proyeccion: (filtro: FiltroVista, signal?: AbortSignal) => getJson<ProyeccionVista>(`/neural/proyeccion${paramsFiltro(filtro)}`, signal),
  modelosResumen: (signal?: AbortSignal) => getJson<ResumenModelos>("/neural/modelos/resumen", signal),
  modelosTareas: (signal?: AbortSignal) => getJson<ResumenTareas>("/neural/modelos/tareas", signal),
  modelosTarea: (tarea: TareaId, signal?: AbortSignal) => getJson<DetalleTarea>(`/neural/modelos/tarea/${tarea}`, signal),
  modelosGrupos: (tarea: TareaId, nivel: NivelGrupo, variante: string, corte: number, signal?: AbortSignal) =>
    getJson<GruposTarea>(
      `/neural/modelos/tarea/${tarea}/grupos?nivel=${nivel}&variante=${encodeURIComponent(variante)}&corte=${corte}`, signal),
};

// ---- Modelo visible y filtro en cascada (espejo de ModeloVisible, ConModelo y FacultadFiltro en schemas.py) ----
/** El modelo conservado detrás de un bloque o de una cohorte. `tipo` es «esperado» o «proyeccion»; `corte` ya viene en español («1.er semestre»). */
export interface ModeloVisible {
  tarea: string; tarea_nombre: string; modelo: string; modelo_nombre: string; k: number; corte: string; particion: string; tipo: string;
}
/** Un bloque con su etiqueta: `modelo` nulo sin `modelos` es un dato observado; nulo con `modelos` es un bloque de varios modelos.
 *  `modelo_no_identificado`: el documento traía un modelo que no se pudo leer; no se muestra ninguna etiqueta (y menos «Dato observado»). */
export interface ConModelo { modelo?: ModeloVisible | null; modelos?: ModeloVisible[] | null; modelo_no_identificado?: boolean }
export interface ProgramaFiltro { codigo: string; nombre: string }
export interface FacultadFiltro { facultad: string; programas: ProgramaFiltro[] }
export interface ProgramaElegido extends ProgramaFiltro { facultad: string }

// ---- «Histórico» (espejo de HistoricoVista en schemas.py): todas las cifras; los bloques de menos de 10 llevan pocos_casos ----
/** Un lado de una línea de cuadre. En un indicador de solo conteo (matrícula) `numerador` y `pct` vienen vacíos: se imprime solo el conteo. */
export interface HistCifraCuadre { numerador?: number | null; denominador?: number | null; pct?: number | null }
/** Una pieza con nombre de la diferencia entre la cifra oficial y la de Neural. `n` lleva signo (negativo: Neural cuenta más que SIES) y la última fila cierra la suma. */
export interface HistDiferencia { concepto: string; etiqueta: string; n: number }
/** La cifra oficial (SIES) junto a la de Neural. `oficial` vacío: SIES no tiene cifra para este filtro o período; `nivel_oficial` dice hasta qué nivel llega la fuente. */
export interface HistCuadre {
  indicador: string; fuente: string; periodo: string; nivel_oficial?: string | null;
  oficial?: HistCifraCuadre | null; neural: HistCifraCuadre; diferencia?: HistDiferencia[];
  /** Solo en la retención de 1.er año: la cifra de cada cohorte, de la más antigua a la más nueva. */
  por_cohorte?: HistCuadreCohorte[];
}
/** Un numerador y su denominador. */
export interface HistNumDen { numerador: number; denominador: number }
/** La retención de una cohorte: la oficial (vacía si SIES no la publica) y la de Neural (puede ser 0 de 0). */
export interface HistCuadreCohorte { cohorte: number; oficial?: HistNumDen | null; neural: HistNumDen }
/** Dónde queda cada ingreso al cierre del horizonte; las seis partes suman `HistTrayectoria.n`. */
export interface HistEmbudo { egresados: number; matriculados: number; cambio_programa: number; dejaron_ucn: number; eliminados: number; sin_informacion: number }
/** `dejaron` = `no_siguieron` (los ingresos menos los retenidos). `cambio_programa`, `dejaron_ucn` y `eliminados` son solo salidas registradas y NO suman `dejaron`. */
export interface HistPrimerAnio {
  dejaron: number; cambio_programa: number; dejaron_ucn: number; eliminados: number;
  no_siguieron?: number | null; con_salida_registrada?: number | null; sin_salida_registrada?: number | null;
}
export interface HistTrayectoria extends ConModelo {
  horizonte_sem: number; cohortes: number[]; n: number; pocos_casos: boolean; embudo: HistEmbudo; primer_anio: HistPrimerAnio; cuadre?: HistCuadre[];
}
/** Resultado de una generación. Cerrada: las seis partes del embudo (con `matriculados` y `sin_informacion`). En curso: sin esas dos, con las tres partes de quien aún no tiene egreso, salida ni cambio:
 *  matriculado dentro del plazo, matriculado sobre el plazo de titulación y sin matrícula en el corte. Suman `HistGeneracionFila.n`. */
export interface HistGeneracionResultado {
  egresados: number; cambio_programa: number; dejaron_ucn: number; eliminados: number;
  matriculados?: number | null; sin_informacion?: number | null;
  matriculado_en_plazo?: number | null; matriculado_sobre_plazo?: number | null; sin_matricula_actual?: number | null;
}
/** Una cohorte de ingreso de un filtro. `pocos_casos` es una marca, nunca un filtro; `siguieron_2do_anio` es nulo mientras no se observe su segundo año. */
export interface HistGeneracionFila {
  cohorte: number; n: number; pocos_casos: boolean; estado: "cerrada" | "en_curso"; semestres_observados: number;
  resultado: HistGeneracionResultado; siguieron_2do_anio: HistNumDen | null;
  /** Retención oficial (SIES) de la cohorte para el mismo filtro; nula si SIES no tiene cifra. Puede existir aunque el cuadre de la sección la oculte (rango incompleto). */
  retencion_oficial?: HistNumDen | null;
  /** Reprobación observada del primer año: inscripciones de ramos (no estudiantes) de los primeros semestres regulares; `semestres_contados` 1 o 2. */
  reprobacion_primer_anio?: HistReprobacionPrimerAnio | null;
  /** Por qué no hay cifra cuando `reprobacion_primer_anio` es nulo: «pandemia» (no se registró), «sin_observar» o «sin_notas». */
  reprobacion_primer_anio_motivo?: "pandemia" | "pandemia_parcial" | "sin_observar" | "sin_notas" | null;
  /** Reprobación del primer año por familia de ciencias básicas (mismas reglas que `reprobacion_primer_anio`); ausente o nula sin el dato. */
  ramos_basicos_primer_anio?: HistRamosBasicosPrimerAnio | null;
  /** La misma ventana separada por tipo de ramo respecto de la carrera (profesional, ciencias básicas, formación general, otras disciplinas) y por departamento; ausente o nula sin el dato. */
  ramos_por_tipo_primer_anio?: HistRamosPorTipoPrimerAnio | null;
  /** Las mismas cifras del primer año pero solo del 1.er semestre: lo habitual de una generación cuyo primer año aún no termina. */
  reprobacion_primer_semestre?: HistReprobacionPrimerAnio | null;
  ramos_basicos_primer_semestre?: HistRamosBasicosPrimerAnio | null;
  ramos_por_tipo_primer_semestre?: HistRamosPorTipoPrimerAnio | null;
  /** Solo en una generación en curso: lo habitual al mismo número de semestres desde el ingreso. */
  habitual_a_la_fecha?: HistHabitualALaFecha | null;
}
/** Reprobación del primer año de una familia de ciencias básicas: inscripciones de ramos (no estudiantes); nula si la familia no tuvo inscripciones evaluadas. */
export interface HistFamiliaBasica { reprobados: number; evaluados: number }
/** La misma ventana del primer año separada por familia: matemática, física y química. Ausente en un documento antiguo. */
export interface HistRamosBasicosPrimerAnio { mat?: HistFamiliaBasica | null; fis?: HistFamiliaBasica | null; qui?: HistFamiliaBasica | null }
/** Un departamento (o la línea «Otros departamentos», con `cod_depto` nulo) dentro de un tipo de ramo: inscripciones de ramos del primer año, no estudiantes. */
export interface HistDepartamentoPrimerAnio { grupo: "profesional" | "basicas" | "general" | "otras"; cod_depto: string | null; nombre: string; reprobados: number; evaluados: number }
/** El primer año separado por tipo de ramo respecto de la carrera; un tipo sin inscripciones evaluadas es nulo. Las líneas de `departamentos` de un tipo suman el total de ese tipo. */
export interface HistRamosPorTipoPrimerAnio {
  profesional?: HistFamiliaBasica | null; basicas?: HistFamiliaBasica | null; general?: HistFamiliaBasica | null; otras?: HistFamiliaBasica | null;
  departamentos?: HistDepartamentoPrimerAnio[];
}
export interface HistReprobacionPrimerAnio {
  reprobados: number; evaluados: number; semestres_contados?: number | null;
  /** Último período contado («202610»): nombra el período observado de un primer año todavía incompleto. */
  hasta?: string | null;
}
/** Lo habitual de una generación en curso medido al MISMO número de semestres desde el ingreso (mediana de las cerradas del programa sin la elegida); una cifra es nula con menos de 3 cerradas. */
export interface HistHabitualALaFecha {
  semestres: number; n_cerradas: number;
  egresados?: number | null; cambio_programa?: number | null; dejaron_ucn?: number | null; eliminados?: number | null;
}
/** Una fila por cohorte de ingreso (de la más antigua a la más nueva); `corte` es el último período cerrado leído. */
export interface HistGeneraciones { horizonte_sem: number; corte: string; filas: HistGeneracionFila[] }
export interface HistSemestre {
  semestre: number; dejan: number | null; eliminados: number | null; pct_dejan: number | null; pct_eliminados: number | null;
  cambio_programa?: number | null; dejan_ucn?: number | null; pct_cambio_programa?: number | null; pct_dejan_ucn?: number | null;
}
export interface HistSemestres extends ConModelo {
  /** «salida_registrada»: cada baja está en el semestre en que se registró la salida definitiva. */
  medida?: string | null;
  n: number; pocos_casos: boolean; bajas: number | null; bajas_primer_anio: number | null; pct_bajas_primer_anio: number | null; pct_bajas: number | null;
  filas: HistSemestre[];
}
export interface HistSiguieron extends ConModelo {
  n: number; pocos_casos: boolean; siguieron: number; esperados: number; pct_siguieron: number; pct_esperado: number; diferencia: number;
  sin_facultad?: number | null; cuadre?: HistCuadre[];
  /** Del total que mira la regla SIES a los que terminaron el 1.er semestre (los que mira el modelo): entradas - salieron - sin_t1_otro = base_modelo; `sin_t1_otro` puede ser negativo. */
  puente?: { entradas: number; salieron_primer_semestre: number; sin_t1_otro: number; base_modelo: number } | null;
}
export interface HistPuntoFacultad { facultad: string; n: number; pocos_casos: boolean; pct_siguieron: number; pct_esperado: number }
export interface HistAnio {
  anio: number; n: number; pocos_casos: boolean; eliminados: number; tasa: number; parcial: boolean; esperados: number | null; tasa_esperada: number | null;
}
export interface HistCausal { grupo: string; etiqueta: string; n: number | null; pct: number | null }
/** Un año calendario: personas eliminadas ese año (cada una una vez), la matrícula de pregrado contra la que se leen y las causales (suman `eliminados`). */
export interface HistEliminadoAnio {
  anio: number; eliminados: number; pocos_casos: boolean; matriculados?: number | null; pct?: number | null; fuente_matriculados?: string | null;
  causales?: HistCausalPrograma[]; cuadre?: HistCuadre | null;
  /** De los eliminados académicos, cuántos se matricularon el año siguiente (null si ese año no está completo). */
  volvieron?: number | null;
  /** Personas con cierre administrativo (no inscribe, egresado sin titularse) o con otra causa ese año, aparte del porcentaje. */
  administrativos?: number; administrativos_causales?: HistCausalPrograma[]; otras?: number;
  /** Año con solo parte de sus semestres cerrados (2026: el 1.er): trae sus conteos, sin tasa (`pct` nulo) ni comparación con años completos. */
  parcial?: boolean; periodos_cerrados?: string[]; sin_tasa?: string | null;
}
export interface HistEliminados extends ConModelo {
  anios: HistAnio[]; anio_reglamento: number;
  por_anio?: HistEliminadoAnio[]; anio_resumen?: number | null;
  /** Total de eliminados de pregrado por año calendario (todas las cohortes). */
  totales: { anio: number; eliminados: number; parcial?: boolean }[];
  clave: { anio: number; eliminados: number } | null;
  causales: { total: number; filas: HistCausal[] } | null;
}
export interface HistAlcance extends ConModelo {
  n: number; pocos_casos: boolean; eventos: number; fraccion_apoyo: number; apoyados: number; alcanzados: number; pct_alcanzado: number;
  de_cada_10: number; al_azar_de_cada_10: number; curva: { apoyados: number; alcanzados: number }[];
}
export interface HistPerfilFila { grupo: string; etiqueta: string; n: number; pocos_casos: boolean; pct_siguieron: number | null; pct_esperado: number | null }
export interface HistPerfilDimension { dimension: string; filas: HistPerfilFila[] }
export interface HistPerfil extends ConModelo { n: number; pocos_casos: boolean; nota_asociacion: boolean; dimensiones: HistPerfilDimension[] }
export interface HistPrimerSemestreFila { reprobaciones: string; n: number; pocos_casos: boolean; pct_siguieron: number | null }
export interface HistPrimerSemestre extends ConModelo {
  n: number; pocos_casos: boolean; nota_asociacion: boolean; filas: HistPrimerSemestreFila[]; n_total?: number | null; sin_ramos?: number | null;
}
export interface HistRamoFila { codigo: string; nombre: string; depto: string | null; intentos: number; reprobados: number; tasa: number; lo: number | null; hi: number | null }
/** `por_tasa` solo trae ramos con al menos `minimo_intentos` inscripciones evaluadas, por porcentaje; `por_volumen`, todos por cantidad de reprobados. */
export interface HistRamos extends ConModelo { desde: string; hasta: string; por_tasa: HistRamoFila[]; por_volumen: HistRamoFila[]; minimo_intentos?: number | null }
export interface HistEsperadoCifras { intentos: number; observados: number; esperados: number; diferencia: number; lo: number; hi: number }
export interface HistEsperadoRamo extends HistEsperadoCifras { codigo: string; nombre: string }
export interface HistEsperadoDepto extends HistEsperadoCifras { depto: string; depto_desc: string }
/** Todos los ramos del período (no solo los listados): lo esperado y lo observado en general. */
export interface HistEsperadoTotal { intentos: number; observados: number; esperados: number }
export interface HistEsperadoVentana { desde: string; hasta: string; ramos: HistEsperadoRamo[]; deptos: HistEsperadoDepto[]; total?: HistEsperadoTotal | null }
export interface HistEsperado extends ConModelo { ventanas: Record<string, HistEsperadoVentana> }
export interface HistCuelloFila { codigo: string; nombre: string; reprobados: number; dependientes: number; impacto: number }
export interface HistCuellos extends ConModelo { filas: HistCuelloFila[] }
export interface HistSemestreMallaFila { semestre: number; intentos: number; reprobados: number | null; tasa: number | null }
export interface HistSemestreMalla extends ConModelo { filas: HistSemestreMallaFila[] }
export interface HistCausalPrograma { grupo: string; etiqueta: string; n: number }
export interface HistProgramaCausales { cod_programa: string | null; programa: string; total: number; pocos_casos: boolean; causales: HistCausalPrograma[] | null; aparte?: HistCausalPrograma[] | null }
export interface HistCausalesAnio { anio: number; total: number; filas: HistProgramaCausales[]; parcial?: boolean; periodos_cerrados?: string[] }
export interface HistCausalesPrograma extends ConModelo { desde: string; hasta: string; nivel: string; filas: HistProgramaCausales[]; anios?: HistCausalesAnio[] }
export type TramoTiempo = "a_tiempo" | "mas_1" | "mas_2";
export interface HistTiempoFila {
  cod_programa: string; programa: string; n: number; pocos_casos: boolean; duracion_nominal_sem: number;
  pct_a_tiempo: number | null; pct_mas_1: number | null; pct_mas_2: number | null;
  /** Sede del programa («Antofagasta», «Coquimbo»); vacío si no se informa. */
  sede?: string | null;
  egresados?: number | null; a_tiempo?: number | null; mas_1?: number | null; mas_2?: number | null; despues?: number | null; fuera_horizonte?: string[];
}
/** Un año de atraso de la distribución completa: solo cuentan los ingresos cuyo seguimiento cubre ese año entero (`observados`); `sin_seguimiento` aún no lo vive, y no es «no egresó». */
export interface HistAtrasoFila {
  anios: number; observados: number; egresados: number; hasta_aqui: number; pct: number | null; pct_acumulado: number | null;
  sin_seguimiento: number; cohortes?: number[] | null; pocos_casos: boolean;
}
/** Titulación oportuna: dentro de la duración nominal más 1 año (`plazo_sem` semestres). */
export interface HistAtrasoOportuna { plazo_sem: number; observados: number; egresados: number; pct: number | null; pocos_casos: boolean }
/** Distribución completa de los años de atraso de TODAS las generaciones, censurada por la derecha. */
export interface HistAtraso {
  regla: string; plazo_oportuna_sem: number; n: number; sin_duracion: number; cohortes?: number[] | null; filas: HistAtrasoFila[]; oportuna: HistAtrasoOportuna | null;
}
export interface HistTiempo extends ConModelo {
  regla_duracion: string; filas: HistTiempoFila[];
  horizonte_sem?: number | null; n?: number | null; egresados?: number | null; sin_duracion?: Record<string, number> | null;
  atraso?: HistAtraso | null;
}
export interface HistSenal { familia: string; etiqueta: string; peso_pct: number; caida_ap: number }
export interface HistSenalesTarea { tarea: string; k: number; modelo: string; n_muestra: number; senales: HistSenal[] }
export interface HistSenales extends ConModelo { aplica_a_poblacion?: boolean; tareas: HistSenalesTarea[] }
export interface HistEsperarComparacion {
  tarea: string; k_antes: number; k_despues: number; de_cada_10_antes: number | null; de_cada_10_despues: number | null;
}
export interface HistEsperar extends ConModelo { aplica_a_poblacion?: boolean; comparaciones: HistEsperarComparacion[]; nota_poblaciones: boolean }
export interface HistoricoVista {
  disponible: boolean; filtro: string; filtros: string[]; cohortes: Record<string, [number, number] | null>;
  /** Presente cuando el filtro es un programa. */
  programa?: ProgramaElegido | null;
  /** Las facultades con los programas que se pueden elegir en ESTA vista (la lista cambia entre Histórico y Proyecciones). */
  jerarquia?: FacultadFiltro[];
  modelos?: Record<string, ModeloVisible | ModeloVisible[] | null>;
  periodo_causales_desde: string | null; modelo_t1: string | null; modelo_t5: string | null;
  /** Semestres de seguimiento de la trayectoria (14); ausente en un documento antiguo. */
  horizonte_sem?: number | null;
  trayectoria?: HistTrayectoria | null;
  generaciones?: HistGeneraciones | null;
  semestres: HistSemestres | null; siguieron: HistSiguieron | null; por_facultad: HistPuntoFacultad[];
  eliminados: HistEliminados | null; alcance: HistAlcance | null;
  perfil_ingreso?: HistPerfil | null; primer_semestre?: HistPrimerSemestre | null; ramos_reprobados?: HistRamos | null;
  ramos_esperado?: HistEsperado | null; cuellos_botella?: HistCuellos | null; semestre_malla?: HistSemestreMalla | null;
  causales_programa?: HistCausalesPrograma | null; tiempo_egreso?: HistTiempo | null; senales?: HistSenales | null;
  esperar_semestre?: HistEsperar | null;
  aviso: string; notas: string[];
}

// ---- «Proyecciones» (espejo de ProyeccionVista en schemas.py): proyección de los estudiantes actuales, siempre como rango ----
/** Lo esperado con su rango. `lo` y `hi` son `null` cuando ninguna generación pasada respalda un rango («sin rango validado»); `generaciones` son las generaciones
 *  pasadas de las que sale su error; `rango_extrapolado`: el plazo supera el seguimiento de la historia y se usó la mayor escala observada de esa cifra. */
export interface ProyRango { esperados: number; lo: number | null; hi: number | null; generaciones?: number | null; rango_extrapolado?: boolean }
/** Cómo se arman los rangos: método, alcance de cada escala y escalas usadas con las generaciones de las que salen (agregados). */
export interface ProyErrorHistorico { version?: number | null; metodo?: string | null; alcance?: Record<string, string>; cohortes?: Record<string, unknown>; escalas?: Record<string, unknown> | null }
export interface ProyHito extends ProyRango { desde: string; hasta: string }
export interface ProyCohorte extends ProyRango {
  cohorte: number | string; k: number | null; modelo: ModeloVisible | null; corte: string | null; horizonte: string | null;
  horizonte_desde?: string | null; n: number; pocos_casos: boolean; sin_historial_beneficios?: number | null;
}
export interface ProyCohorteEgreso {
  cohorte: number | string; k: number | null; modelo: ModeloVisible | null; corte: string | null; horizonte: string | null; n: number; pocos_casos: boolean;
  nominal: ProyHito | null; nominal_mas_2: ProyHito | null;
}
/** Un año calendario de la perspectiva de una generación: al cierre de `periodo` (`AAAA20`), cuántos de sus estudiantes actuales se espera que hayan egresado, salido (la eliminación incluida) o sigan estudiando. */
export interface ProyAnio { anio: number; periodo: string; egresados: ProyRango; salidas: ProyRango; siguen: ProyRango }
export interface ProyPerspectivaCohorte {
  cohorte: number; n: number; pocos_casos: boolean; k: number | null; corte: string | null; ultimo_anio: number | null;
  modelo: ModeloVisible | null; modelo_no_identificado: boolean; anios: ProyAnio[];
}
/** Todo el bloque al cierre de 2027 (`periodo` 202720). */
export interface ProyHorizonte { periodo: string; n: number; pocos_casos: boolean; egresados: ProyRango; salidas: ProyRango; siguen: ProyRango }
export interface ProyContinuidad extends ProyRango, ConModelo { n: number; pocos_casos: boolean; por_cohorte: ProyCohorte[] }
export interface ProyEliminacion extends ProyRango, ConModelo {
  n: number; pocos_casos: boolean; por_cohorte: ProyCohorte[]; observados_hasta_hoy: number | null; periodo_observado: string; orientativo: boolean;
}
export interface ProyEgreso extends ConModelo {
  n: number; pocos_casos: boolean; regla: string; nominal: ProyHito | null; nominal_mas_2: ProyHito | null;
  ya_pasado_nominal: number | null; ya_pasado_nominal_mas_2: number | null; horizonte_truncado: number | null;
  por_cohorte: ProyCohorteEgreso[];
  /** Ausentes en un documento exportado antes del horizonte 2027. */
  horizonte_2027?: ProyHorizonte | null; perspectiva?: ProyPerspectivaCohorte[];
}
export interface ProyUmbral extends ConModelo {
  n: number; pocos_casos: boolean; en_umbral: number | null; a_1: number | null; a_2: number | null; lejos: number | null;
  nota_p58: boolean;
  /** Estudiantes vigentes que llevan más que la duración nominal más 2 años desde el ingreso (conteo descriptivo, no un modelo); `dispersion_sin_duracion` no se pudieron evaluar. Ausente en un documento antiguo. */
  dispersion?: number | null; dispersion_sin_duracion?: number | null;
  /** Reglamento de 2024: estudiantes en alerta académica (Art. 45) en el último semestre cerrado (se superpone con las categorías) y la letra del Art. 46 más cercana de cada estudiante. Ausentes en un documento anterior. */
  alerta_art45?: number | null; letra_cercana?: { a: number; b: number; c: number } | null;
}
/** Qué celdas de la proyección se desplazaron de nivel al reglamento de 2024 (solo agregados). */
export interface ProyAjusteReglamento {
  celdas_adoptadas: { tarea: string; k: number; causa: string | null }[]; celdas_evaluadas?: number | null; supuesto?: string | null;
}
export interface ProyeccionVista {
  disponible: boolean; filtro: string; filtros: string[]; programa?: ProgramaElegido | null; jerarquia?: FacultadFiltro[];
  modelos?: Record<string, ModeloVisible | ModeloVisible[] | null>; corte: string | null; sin_proyeccion: { n: number } | null;
  error_historico?: ProyErrorHistorico | null;
  ajuste_reglamento?: ProyAjusteReglamento | null;
  continuidad: ProyContinuidad | null; eliminacion: ProyEliminacion | null; egreso: ProyEgreso | null; umbral: ProyUmbral | null;
  aviso: string; notas: string[];
}
