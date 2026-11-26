// «Trayectoria de una generación»: todas las generaciones de ingreso (sin filtrar por seguimiento completo), con las que siguen en curso marcadas.
// Una generación en curso se dibuja con lo observado hasta el corte: nunca se extrapola ni se rellena con ceros lo que aún no pasó. Funciones puras, sin React.
import type { HistGeneracionFila, HistGeneracionResultado } from "./neural";

export type ParteGeneracion = keyof HistGeneracionResultado;

/** Orden de las partes de una barra: primero lo que ya cerró, al final las tres de quien aún no tiene egreso, salida ni cambio (solo en las generaciones en curso): matriculado dentro del plazo, sobre el plazo y sin matrícula. */
export const ORDEN_PARTES: readonly ParteGeneracion[] = [
  "egresados", "matriculados", "cambio_programa", "dejaron_ucn", "eliminados", "sin_informacion",
  "matriculado_en_plazo", "matriculado_sobre_plazo", "sin_matricula_actual",
];

/** Todas las generaciones con ingresos, de la más antigua a la más nueva; no se descarta ninguna por tener poco seguimiento. */
export function filasTrayectoriaGeneraciones(filas: readonly HistGeneracionFila[]): HistGeneracionFila[] {
  return filas.filter((f) => f.n > 0).slice().sort((a, b) => a.cohorte - b.cohorte);
}

/** «2019» para una generación cerrada; «2022 (en curso)» para una cuyo seguimiento aún no termina. */
export function etiquetaGeneracion(f: Pick<HistGeneracionFila, "cohorte" | "estado">): string {
  return f.estado === "en_curso" ? `${f.cohorte} (en curso)` : String(f.cohorte);
}

/** Las partes que alguna de las generaciones tiene (con al menos un ingreso), en el orden de la barra. */
export function partesGeneraciones(filas: readonly HistGeneracionFila[]): ParteGeneracion[] {
  return ORDEN_PARTES.filter((k) => filas.some((f) => (f.resultado[k] ?? 0) > 0));
}

/** Hasta dónde llega la observación de una generación en curso; `null` si está cerrada. */
export function notaObservacionGeneracion(f: Pick<HistGeneracionFila, "estado" | "semestres_observados">): string | null {
  if (f.estado !== "en_curso") return null;
  const s = f.semestres_observados;
  return `en curso: se observaron ${s} ${s === 1 ? "semestre" : "semestres"} desde el ingreso`;
}
