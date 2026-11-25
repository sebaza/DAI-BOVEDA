// «Histórico»: colores de las gráficas nuevas (tema oscuro, superficie #20242a). Los cinco categóricos pasaron el validador de paleta sobre #20242a; los cuatro tonos ordinales son una rampa (el validador categórico no aplica) y todos llegan a 3:1 contra la superficie y se oscurecen en orden.
// las asignaciones de abajo también, leídas en el orden en que se dibujan (el validador mide los vecinos).
import type { HistEmbudo } from "./neural";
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

/** Orden de la leyenda: cambio de programa, deja la UCN, eliminado. Mismos colores que en el embudo. */
export const COLORES_SEMESTRES = {
  cambio: CATEGORICO[3],
  dejaUcn: CATEGORICO[2],
  eliminado: CATEGORICO[1],
} as const;
