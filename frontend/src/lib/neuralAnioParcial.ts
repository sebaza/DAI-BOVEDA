// «Histórico»: el último año calendario (2026) trae solo su 1.er semestre cerrado. Estos ayudantes puros lo rotulan y garantizan que nunca se lea como un año completo
// (sin tasa ni variación respecto de otros años).
export const TEXTO_ANIO_PARCIAL = "solo 1.er semestre";

interface FilaAnio { anio: number; parcial?: boolean | null }

/** «2025» para un año completo; «2026 (solo 1.er semestre)» para el parcial. */
export function etiquetaAnio(anio: number, parcial?: boolean | null): string {
  return parcial ? `${anio} (${TEXTO_ANIO_PARCIAL})` : String(anio);
}

/** El año parcial de un conjunto de filas por año, o `null` si todas son completas (o no hay filas). */
export function anioParcialDe(filas: readonly FilaAnio[] | null | undefined): number | null {
  return filas?.find((f) => f.parcial)?.anio ?? null;
}

/** «2016 a 2026 (2026 solo 1.er semestre)»: el rango de años del bloque, nombrando el año parcial cuando es el último. */
export function rangoAnios(rango: readonly number[] | null | undefined, anioParcial: number | null): string {
  if (!rango || rango.length < 2) return "—";
  const base = `${rango[0]} a ${rango[1]}`;
  return anioParcial != null && rango[1] === anioParcial ? `${base} (${anioParcial} ${TEXTO_ANIO_PARCIAL})` : base;
}

/** First calendar year whose academic eliminations are under-recorded: the `E` states drop from 2024-2 on while administrative closures keep their level (P75, pending DAI check in Banner). */
export const ANIO_DESDE_REGISTRO_INCOMPLETO = 2024;

/** True when a year's academic-elimination count is known to be incomplete, so the page must say so next to the figure. */
export function registroEliminacionIncompleto(anio: number): boolean {
  return anio >= ANIO_DESDE_REGISTRO_INCOMPLETO;
}

/** La tasa que se puede dibujar de un año: nunca la de un año parcial. */
export function tasaDelAnio(f: FilaAnio & { pct?: number | null }): number | null {
  return f.parcial ? null : f.pct ?? null;
}
