// «Traslados»: what each section does once a program is chosen. A faculty is filtered by the server (`facultad`), so every
// section already follows it. A program is not: the published summary is whole-UCN, so only the flows (they carry origin and
// destination codes) can be narrowed to it; the other sections have no per-program breakdown and are hidden instead of
// showing whole-UCN figures under a filter. The program's own detail panel covers its balance, types and years.
import type { FlujoTraslado } from "./neural";

export type SeccionTraslados = "indicadores" | "tipos" | "flujos" | "porAnio" | "balance";
export type ModoSeccion = "completa" | "filtrada" | "oculta";

export function modoSeccionTraslados(seccion: SeccionTraslados, programa: string | null): ModoSeccion {
  if (programa === null) return "completa";
  return seccion === "flujos" ? "filtrada" : "oculta";
}

/** Flows that leave or reach the program, keeping the server's order (largest first). */
export function flujosDelPrograma(flujos: readonly FlujoTraslado[], programa: string): FlujoTraslado[] {
  return flujos.filter((f) => f.cod_origen === programa || f.cod_destino === programa);
}

export function totalDeFlujos(flujos: readonly FlujoTraslado[]): number {
  return flujos.reduce((s, f) => s + f.n, 0);
}

/** The server texts still say «abandono»: readers see that the person leaves the programme of origin. */
export const sinAbandono = (texto: string): string => texto.replace(/abandono del (?:programa de )?origen/g, "salida del programa de origen");
