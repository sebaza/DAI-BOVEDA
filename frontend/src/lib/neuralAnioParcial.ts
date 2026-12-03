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

/** The undergraduate regulation of 2024 (Decreto 64/2024) took effect in June 2024; 2024-2 and 2025-1 are the transition and the new elimination rules count from 2025-2. */
export const ANIO_TRANSICION_REGLAMENTO = 2024;
export const ANIO_REGLAMENTO_NUEVO = 2025;

export type CambioReglamento = "transicion" | "nuevo";

/** Which notice a year's academic-elimination figure needs next to it: 2024 is the transition (almost none were recorded while the change was applied), 2025 on follows the new rules; earlier years have none. */
export function cambioReglamentoEliminacion(anio: number): CambioReglamento | null {
  if (anio >= ANIO_REGLAMENTO_NUEVO) return "nuevo";
  return anio === ANIO_TRANSICION_REGLAMENTO ? "transicion" : null;
}

/** La tasa que se puede dibujar de un año: nunca la de un año parcial. */
export function tasaDelAnio(f: FilaAnio & { pct?: number | null }): number | null {
  return f.parcial ? null : f.pct ?? null;
}
