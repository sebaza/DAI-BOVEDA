// Estado de la ejecución de DAI Quantum (funciones puras que el contenedor usa con useReducer) y mapeo de errores de la API a mensajes. Sin React ni DOM.
import { NeuralError, esCancelacion } from "./neural";
import type { ResultadoEjecucion } from "./quantum";
import { ErrorValidacion } from "./quantumApi";
import { QUANTUM_TEXTOS } from "./quantumTextos";

/** Error listo para mostrar. `titulo`: encabezado propio cuando el genérico del estado HTTP confundiría (503 de auditoría). */
export interface Fallo { mensaje: string; status: number | null; campo: string | null; titulo: string | null }

/** `ejecuta`: la acción corre un escenario, así que un 503 significa que no se pudo auditar y no hay resultado. */
export function falloDe(e: unknown, ejecuta = false): Fallo {
  if (e instanceof ErrorValidacion) return { mensaje: e.message, status: 422, campo: e.campo, titulo: null };
  if (e instanceof NeuralError) {
    const auditoria = ejecuta && e.status === 503;
    return { mensaje: auditoria ? QUANTUM_TEXTOS.pagina.auditoria : e.message, status: e.status, campo: null, titulo: auditoria ? QUANTUM_TEXTOS.pagina.auditoriaTitulo : null };
  }
  return { mensaje: QUANTUM_TEXTOS.pagina.sinConexion, status: null, campo: null, titulo: null };
}

/** `alcance`: clave del alcance para el que se pidió el resultado (no se muestra con los datos de otro). `ultimo`: id de la petición vigente. */
export interface Ejecucion {
  fase: "cargando" | "ok" | "error";
  resultado: ResultadoEjecucion | null;
  fallo: Fallo | null;
  alcance: string;
  ultimo: number;
}

export type EventoEjecucion =
  | { tipo: "inicia"; id: number }
  | { tipo: "ok"; id: number; resultado: ResultadoEjecucion; alcance: string }
  | { tipo: "falla"; id: number; error: unknown; alcance: string };

export const ejecucionInicial = (alcance: string): Ejecucion => ({ fase: "cargando", resultado: null, fallo: null, alcance, ultimo: 0 });

/**
 * Solo la última petición iniciada puede cambiar la vista: la respuesta (o el error) de una anterior se descarta, y una cancelación no es un error.
 * Un error deja `resultado` en null: nunca quedan cifras viejas haciéndose pasar por nuevas. Mientras se calcula se conserva el resultado anterior
 * (la vista lo atenúa y lo rotula).
 */
export function reducirEjecucion(e: Ejecucion, ev: EventoEjecucion): Ejecucion {
  if (ev.tipo === "inicia") return { ...e, fase: "cargando", fallo: null, ultimo: ev.id };
  if (ev.id !== e.ultimo) return e;
  if (ev.tipo === "ok") return { ...e, fase: "ok", resultado: ev.resultado, fallo: null, alcance: ev.alcance };
  if (esCancelacion(ev.error)) return e;
  return { ...e, fase: "error", resultado: null, fallo: falloDe(ev.error, true), alcance: ev.alcance };
}

/** Error de la carga de datos de un alcance, atado a la clave de ese alcance. */
export interface FalloBase { clave: string; fallo: Fallo }

/** El error de base visible para el alcance actual: ninguno si el alcance está incompleto, si ya tiene su base o si el error es de otro alcance. */
export function falloBaseVisible(f: FalloBase | null, claveAlcance: string, alcanceCompleto: boolean, baseCargada: boolean): Fallo | null {
  return f !== null && alcanceCompleto && !baseCargada && f.clave === claveAlcance ? f.fallo : null;
}
