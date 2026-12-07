// DAI Quantum: tipos (espejo de backend/app/services/simulador/quantum/schemas.py y palancas.py), formatos y escenario por defecto. Sin React ni DOM.
import { QUANTUM_TEXTOS } from "./quantumTextos";

// ---- Escenario (cuerpo de POST/PUT, espejo de palancas.py) ----
export type TipoAlcance = "ucn" | "sede" | "facultad" | "carreras";
export interface Alcance { tipo: TipoAlcance; valores: string[] }
export type TipoPalanca = "matricula_nueva" | "vacantes" | "retencion_primer_anio" | "salida_posterior" | "egreso_oportuno" | "arancel" | "cobertura_gratuidad" | "becas_propias";
/** Palancas contables de los ingresos: no cambian la matrícula; solo existen cuando hay datos de ingresos cargados (`finanzas_disponible`). */
export const PALANCAS_CONTABLES: readonly TipoPalanca[] = ["arancel", "cobertura_gratuidad", "becas_propias"];
export type UnidadPalanca = "absoluto" | "porcentaje" | "pp" | "personas";
export interface Aplicacion { modo: "inmediata" | "desde" | "gradual"; desde?: number | null; hasta?: number | null }
export interface Palanca { tipo: TipoPalanca; alcance: Alcance; valor: number; unidad: UnidadPalanca; aplicacion: Aplicacion }
export type Horizonte = 1 | 3 | 5 | 10 | 15;
export interface Escenario {
  nombre: string;
  alcance_vista: Alcance;
  horizonte_anios: Horizonte;
  palancas: Palanca[];
  semilla: number;
  realizaciones: number;
}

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
}
/** Por cohorte de ingreso y año: activos, egresos y titulados esperados (`null` antes de que ingrese; `titulados` es `null` si la titulación no es medible). */
export interface FilaCohorte { cohorte: number; activos: (number | null)[]; egresos: (number | null)[]; titulados: (number | null)[] | null }
export type MedidaCohorte = "activos" | "egresos" | "titulados";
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
  /** Carreras del alcance a las que llega la palanca (cada una recibe el valor completo). */
  carreras: number | null;
  /** Solo `matricula_nueva`: tope por carrera en personas (50 % de los ingresos base de la carrera con menos ingresos del alcance). */
  absoluto_maximo: number | null;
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
export interface PuntoOficial { anio: number; matricula_oficial: number; programas: number }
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
  vacantes_d131: Record<string, { delta: number; vacantes_sin_llenar: number }[]> | null;
}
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

/** Pesos en millones con coma decimal: «12.345,6 M$». */
export function formatoMillones(pesos: number): string {
  return `${formatoCifra(pesos / 1e6)} M$`;
}

/** «+412 (+3,1 %)»; sin porcentaje cuando no está definido. */
export function formatoDiferencia(abs: number, pct: number | null): string {
  const principal = conSigno(abs, numeroAbs(Math.abs(abs), 1, false), true);
  if (pct === null) return principal;
  return `${principal} (${conSigno(pct, numeroAbs(Math.abs(pct), 1, true), true)} %)`;
}

// ---- Avisos ----
export const AVISOS_CONOCIDOS = ["matricula_no_oficial", "titulacion_no_medible", "ensanchado_backtest", "extrapolado", "aviso_validacion", "supuesto_efecto", "vacantes_d131_vigente", "contable_sin_efecto_matricula"] as const;
const PREFIJO_SATURADA = "saturada:";
/** Avisos de ingresos que llevan el código de la carrera: `finanzas_sin_datos:<cod>` y `cobertura_recortada:<cod>`. */
const PREFIJOS_CON_CARRERA: readonly (readonly [string, "finanzasSinDatos" | "coberturaRecortada"])[] = [["finanzas_sin_datos:", "finanzasSinDatos"], ["cobertura_recortada:", "coberturaRecortada"]];

/** Texto en español de un código de aviso; `saturada:<cod>` lleva el código de la carrera. */
export function textoAviso(codigo: string): string {
  const A = QUANTUM_TEXTOS.avisos;
  if (codigo.startsWith(PREFIJO_SATURADA)) return A.saturada.replace("{cod}", codigo.slice(PREFIJO_SATURADA.length));
  for (const [prefijo, clave] of PREFIJOS_CON_CARRERA) if (codigo.startsWith(prefijo)) return A[clave].replace("{cod}", codigo.slice(prefijo.length));
  return (A as Record<string, string>)[codigo] ?? A.desconocido;
}
