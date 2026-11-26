// «Modelo por facultad»: the table that compares every faculty (or program) only makes sense for the whole UCN. While a faculty or
// a program is selected the tab shows that group alone, so the comparison is hidden.
export const TODA_UCN = "Toda la UCN";

export interface EleccionFacultades { nivel: "facultad" | "programa"; facultad: string | null; programa: string | null }

export function mostrarComparacion(e: EleccionFacultades): boolean {
  if (e.programa !== null || e.nivel === "programa") return false;
  return e.facultad === null || e.facultad === TODA_UCN;
}
