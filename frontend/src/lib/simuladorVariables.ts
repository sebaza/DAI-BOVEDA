// Which variables DAI Simulador shows: all by default; the person may hide the ones they do not need.
import type { TipoPalanca } from "./quantum";

export const CLAVE_OCULTAS = "boveda-simulador-ocultas";

/** Reads the stored list; anything unreadable or unknown is ignored, so a variable is never lost to a bad value. */
export function leerOcultas(crudo: string | null, conocidas: readonly TipoPalanca[]): TipoPalanca[] {
  if (!crudo) return [];
  try {
    const v: unknown = JSON.parse(crudo);
    return Array.isArray(v) ? conocidas.filter((t) => v.includes(t)) : [];
  } catch {
    return [];
  }
}

/** A variable in use is always shown: hiding it would hide a change that moves the figures. */
export const variableVisible = (tipo: TipoPalanca, ocultas: readonly TipoPalanca[], enUso: boolean): boolean => enUso || !ocultas.includes(tipo);

export function marcarVariable(ocultas: readonly TipoPalanca[], tipo: TipoPalanca, mostrar: boolean): TipoPalanca[] {
  const resto = ocultas.filter((t) => t !== tipo);
  return mostrar ? resto : [...resto, tipo];
}

/** Drops the ones now in use, so a variable does not vanish again while it is being edited. Same array when nothing changes. */
export function sinLasEnUso(ocultas: readonly TipoPalanca[], enUso: readonly TipoPalanca[]): readonly TipoPalanca[] {
  return ocultas.some((t) => enUso.includes(t)) ? ocultas.filter((t) => !enUso.includes(t)) : ocultas;
}
