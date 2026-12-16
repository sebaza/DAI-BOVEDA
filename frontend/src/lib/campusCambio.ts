// Cómo se dice un cambio de margen en la vista «Campus»: monto y porcentaje, con flecha, signo y color. Lo usan el mapa, la lista, el total y las tablas.
import type { ValorCampus } from "./campusUnidades";
import { formatoCifra, formatoDiferencia } from "./quantum";

/** Tonos de texto del cambio: más claros que los de las columnas, para leerse sobre el fondo oscuro. */
const TONO_SUBE = "#8cc1f2";
const TONO_BAJA = "#f3a071";
/** «▲ +120 M$ (+4,2 %)»; `null` si no hay cambio al redondear. La flecha y el signo lo dicen sin depender del color. Sin decimales en el mapa y en la lista. */
export function cambioMargen(v: ValorCampus, entero = false): { texto: string; corto: string; color: string } | null {
  const millones = entero ? Math.round(v.diferencia / 1e6) : Math.round(v.diferencia / 1e5) / 10;
  if (millones === 0) return null;
  const flecha = millones > 0 ? "▲" : "▼";
  const monto = `${formatoDiferencia(millones, null)}\u00a0M$`;
  const pct = v.pct === null ? null : textoPct(v.pct);
  return { texto: `${flecha} ${monto}${pct ? ` (${pct})` : ""}`, corto: `${flecha} ${pct ?? monto}`, color: millones > 0 ? TONO_SUBE : TONO_BAJA };
}
export const textoPct = (pct: number): string => {
  const p = Math.round(pct * 10) / 10;
  return `${p > 0 ? "+" : p < 0 ? "−" : ""}${formatoCifra(Math.abs(p))}\u00a0%`;
};
