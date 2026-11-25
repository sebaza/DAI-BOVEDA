// Formatos de tabla compartidos (sin React ni DOM). Un año nunca lleva separador de miles: «2016», no «2.016».

/** Encabezados de columna cuyos números son años o períodos, no cantidades. */
const COLUMNA_ANIO = /^(año|generación|cohorte|período|periodo)(\s|$)/i;

export const esColumnaAnio = (encabezado: string): boolean => COLUMNA_ANIO.test(encabezado.trim());

/** Un número de una columna de años se escribe tal cual; cualquier otro, con el formato que reciba (`otro`). */
export function celdaConAnio(v: string | number | null | undefined, anio: boolean, otro: (v: string | number | null | undefined) => string): string {
  return anio && typeof v === "number" && Number.isInteger(v) ? String(v) : otro(v);
}
