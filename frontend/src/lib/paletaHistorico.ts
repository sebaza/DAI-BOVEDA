// Neural chart colours (dark theme, surface #20242a). One colour per outcome in every chart. The five outcome colours passed the
// palette validator on #20242a, colour-blind safe, in this order: graduated, enrolled, changed programme, left UCN, eliminated.
import type { HistEmbudo, HistGeneracionResultado, TareaId } from "./neural";
import { PALETA } from "./paleta";

export const COLOR_EGRESADOS = "#199e70";
export const COLOR_MATRICULADOS = "#3987e5";
export const COLOR_CAMBIO = "#c98500";
export const COLOR_DEJARON = "#9085e9";
export const COLOR_ELIMINADOS = "#d95926";
/** Failed courses: not one of the five outcomes, so it has its own colour. */
export const COLOR_REPROBACION = "#d55181";

/** Ordinal green ramp for graduation timing: on time → later. */
export const TRAMOS_TIEMPO = ["#b3e8d4", "#74ceac", "#35b287", "#1b8a63"] as const;

export const COLOR_NEURAL: string = COLOR_MATRICULADOS;
/** The official SIES series: neutral and dashed, so it is not read as an outcome. */
export const COLOR_SIES: string = PALETA.fg;

/** Colour of the event each model task is about. */
export const COLOR_TAREA: Record<TareaId, string> = {
  t1: COLOR_DEJARON, t2: COLOR_REPROBACION, t3: COLOR_EGRESADOS, t4: COLOR_CAMBIO, t5: COLOR_ELIMINADOS, t6: PALETA.azulClaro,
};

/** Bar order: graduated, enrolled, changed programme, left UCN, eliminated. */
export const COLORES_EMBUDO: Record<keyof HistEmbudo, string> = {
  egresados: COLOR_EGRESADOS,
  matriculados: COLOR_MATRICULADOS,
  cambio_programa: COLOR_CAMBIO,
  dejaron_ucn: COLOR_DEJARON,
  eliminados: COLOR_ELIMINADOS,
  sin_informacion: PALETA.neutro,
};

/** Generations still in progress: three neutral tones, because none of them is an outcome yet (a second blue read as «siguen matriculados»). */
const EN_CURSO: Record<"matriculado_en_plazo" | "matriculado_sobre_plazo" | "sin_matricula_actual", string> = {
  matriculado_en_plazo: PALETA.muted,
  matriculado_sobre_plazo: PALETA.neutro,
  sin_matricula_actual: "#6B7079", // 3.1:1 on the #20242a surface (the line tone #343A42 was 1.4:1, invisible)
};

/** Colour of each part of a generation's result: the funnel parts use the funnel colours. */
export function colorParteGeneracion(k: keyof HistGeneracionResultado): string {
  if (k === "sin_informacion") return PALETA.neutro;
  return k in EN_CURSO ? EN_CURSO[k as keyof typeof EN_CURSO] : COLORES_EMBUDO[k as keyof HistEmbudo];
}

/** Legend order: changed programme, left UCN, eliminated. Same colours as the funnel. */
export const COLORES_SEMESTRES = {
  cambio: COLOR_CAMBIO,
  dejaUcn: COLOR_DEJARON,
  eliminado: COLOR_ELIMINADOS,
} as const;
