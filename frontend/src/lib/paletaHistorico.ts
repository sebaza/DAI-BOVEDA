// «Histórico»: colores de las gráficas nuevas (tema oscuro, superficie #20242a). Los cinco categóricos pasaron el validador de paleta sobre #20242a; los cuatro tonos ordinales son una rampa (el validador categórico no aplica) y todos llegan a 3:1 contra la superficie y se oscurecen en orden.
// las asignaciones de abajo también, leídas en el orden en que se dibujan (el validador mide los vecinos).
import type { HistEmbudo, HistGeneracionResultado } from "./neural";
import { PALETA } from "./paleta";

/** Azul, naranja, aqua, amarillo, magenta. */
export const CATEGORICO = ["#3987e5", "#d95926", "#199e70", "#c98500", "#d55181"] as const;
/** Azul ordinal: a tiempo → después. */
export const TRAMOS_TIEMPO = ["#a9cbf4", "#78aaec", "#4a8be2", "#2670c4"] as const;

export const COLOR_NEURAL: string = CATEGORICO[0];
export const COLOR_SIES: string = CATEGORICO[1];

/** Orden de la barra: egresados, matriculados, cambio de programa, dejaron la UCN, eliminados. Los vecinos pasan el validador (matriculados y dejaron cambian de ficha
 *  respecto del reparto por orden para que naranja no quede junto a magenta ni a amarillo). */
export const COLORES_EMBUDO: Record<keyof HistEmbudo, string> = {
  egresados: CATEGORICO[0],
  matriculados: CATEGORICO[4],
  cambio_programa: CATEGORICO[3],
  dejaron_ucn: CATEGORICO[2],
  eliminados: CATEGORICO[1],
  sin_informacion: PALETA.neutro,
};

/** Las tres partes de quien aún no tiene egreso, salida ni cambio (generaciones en curso): tonos neutros de la paleta (claro, medio, oscuro), sin color de acento, porque ninguna es un resultado todavía. */
const NEUTROS_EN_CURSO: Record<"matriculado_en_plazo" | "matriculado_sobre_plazo" | "sin_matricula_actual", string> = {
  matriculado_en_plazo: PALETA.muted,
  matriculado_sobre_plazo: PALETA.neutro,
  sin_matricula_actual: "#6B7079", // 3.1:1 on the #20242a surface (the line tone #343A42 was 1.4:1, invisible)
};

/** Color de cada parte del resultado de una generación: las del embudo usan el de la portada; las tres en curso y «sin información» van en neutros. */
export function colorParteGeneracion(k: keyof HistGeneracionResultado): string {
  if (k === "sin_informacion") return PALETA.neutro;
  return k in NEUTROS_EN_CURSO ? NEUTROS_EN_CURSO[k as keyof typeof NEUTROS_EN_CURSO] : COLORES_EMBUDO[k as keyof HistEmbudo];
}

/** Orden de la leyenda: cambio de programa, deja la UCN, eliminado. Mismos colores que en el embudo. */
export const COLORES_SEMESTRES = {
  cambio: CATEGORICO[3],
  dejaUcn: CATEGORICO[2],
  eliminado: CATEGORICO[1],
} as const;
