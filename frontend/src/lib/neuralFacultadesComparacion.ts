// «Modelo por facultad»: filter of the comparison table (faculty of the current selection and a search that ignores accents).
import { normalizarBusqueda } from "./neuralFormato";

export function filtrarComparacion<T extends { etiqueta: string; facultad: string | null }>(filas: readonly T[], facultad: string | null, texto: string): T[] {
  const q = normalizarBusqueda(texto);
  return filas.filter((f) => (!facultad || f.facultad === facultad) && (!q || normalizarBusqueda(f.etiqueta).includes(q)));
}
