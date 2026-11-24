// «Histórico»: colores de las gráficas nuevas (tema oscuro, superficie #1B1C1F). Los cinco categóricos y los cuatro tonos ordinales pasaron el validador de paleta;
// las asignaciones de abajo también, leídas en el orden en que se dibujan (el validador mide los vecinos).
import type { HistEmbudo } from "./neural";
import { PALETA } from "./paleta";

/** Azul, naranja, aqua, amarillo, magenta. */
export const CATEGORICO = ["#3987e5", "#d95926", "#199e70", "#c98500", "#d55181"] as const;
/** Azul ordinal: a tiempo → después. */
export const TRAMOS_TIEMPO = ["#86b6ef", "#5598e7", "#2a78d6", "#1c5cab"] as const;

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
