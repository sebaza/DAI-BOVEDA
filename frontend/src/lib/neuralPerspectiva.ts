// «Cohortes»: perspectiva año a año de los estudiantes actuales de una generación (funciones puras, sin React ni DOM).
// Los números vienen del servidor (`egreso.perspectiva`, modelo T3 de riesgos competitivos); aquí solo se eligen y se ponen en filas.
import type { ProyAnio, ProyPerspectivaCohorte, ProyRango, ProyeccionVista } from "./neural";

/** La perspectiva de la generación elegida; `null` si no hay proyección, es un documento anterior o la generación no tiene estudiantes proyectados. */
export function perspectivaDeGeneracion(proy: ProyeccionVista | null, cohorte: number): ProyPerspectivaCohorte | null {
  if (!proy?.disponible) return null;
  const e = (proy.egreso?.perspectiva ?? []).find((x) => Number(x.cohorte) === cohorte);
  return e && e.n > 0 && e.anios.length > 0 ? e : null;
}

/** Una cifra del año con su rango y su parte de la generación (de 0 a 1). */
export interface CifraAnio extends ProyRango { parte: number }
export interface FilaPerspectiva { anio: number; periodo: string; n: number; egresados: CifraAnio; salidas: CifraAnio; siguen: CifraAnio }

const cifra = (r: ProyRango, n: number): CifraAnio => ({ ...r, parte: n > 0 ? r.esperados / n : 0 });

/** Las filas de la tabla y del gráfico: un año por fila; los tres grupos suman la generación. */
export function filasPerspectiva(p: ProyPerspectivaCohorte): FilaPerspectiva[] {
  return p.anios.map((a) => ({
    anio: a.anio, periodo: a.periodo, n: p.n,
    egresados: cifra(a.egresados, p.n), salidas: cifra(a.salidas, p.n), siguen: cifra(a.siguen, p.n),
  }));
}

/** El cierre de un año de la generación; `null` si su modelo no llega tan lejos. */
export function totalesDelAnio(p: ProyPerspectivaCohorte, anio: number): ProyAnio | null {
  return p.anios.find((a) => a.anio === anio) ?? null;
}

/** El último año que predice el modelo para esta generación. */
export function hastaAnio(p: ProyPerspectivaCohorte): number | null {
  return p.anios.length ? p.anios[p.anios.length - 1].anio : null;
}
