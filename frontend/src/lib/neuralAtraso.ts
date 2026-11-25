// Distribución completa del atraso al egreso (años de atraso 0, 1, 2, 3…), censurada por la derecha. Funciones puras, sin React: el servidor ya trae los conteos.
import type { HistAtraso, HistAtrasoFila } from "./neural";

export interface FilaAtraso {
  anios: number; etiqueta: string; observados: number; egresados: number; hastaAqui: number; pct: number | null; pctAcumulado: number | null;
  sinSeguimiento: number; cohortes: readonly number[] | null; pocos: boolean;
}

/** «Sin atraso», «1 año de atraso», «2 años de atraso»… */
export function etiquetaAtraso(anios: number): string {
  return anios === 0 ? "Sin atraso" : `${anios} ${anios === 1 ? "año" : "años"} de atraso`;
}

const aFila = (f: HistAtrasoFila): FilaAtraso => ({
  anios: f.anios, etiqueta: etiquetaAtraso(f.anios), observados: f.observados, egresados: f.egresados, hastaAqui: f.hasta_aqui, pct: f.pct,
  pctAcumulado: f.pct_acumulado, sinSeguimiento: f.sin_seguimiento, cohortes: f.cohortes ?? null, pocos: f.pocos_casos,
});

/** Una fila por año de atraso, del 0 hasta donde llega el seguimiento; vacío si el documento no trae la distribución. */
export function filasAtraso(a: HistAtraso | null | undefined): FilaAtraso[] {
  return (a?.filas ?? []).map(aFila);
}

/** Titulación oportuna (duración nominal más 1 año): egresados dentro del plazo entre los ingresos cuyo seguimiento lo cubre; `null` si ninguno lo cubre. */
export function resumenOportuna(a: HistAtraso | null | undefined): { egresados: number; observados: number; pct: number | null; pocos: boolean } | null {
  const o = a?.oportuna;
  return o ? { egresados: o.egresados, observados: o.observados, pct: o.pct, pocos: o.pocos_casos } : null;
}

export const textoOportuna = (): string => "Egreso dentro de la duración nominal más 1 año (2 semestres más).";

/** Qué generaciones entran en un año de atraso: solo las que ya lo vivieron completo. */
export function cobertura(f: Pick<FilaAtraso, "cohortes">): string {
  const c = f.cohortes;
  if (!c || c.length === 0) return "—";
  return c[0] === c[c.length - 1] ? `Generación ${c[0]}` : `Generaciones ${c[0]} a ${c[c.length - 1]}`;
}
