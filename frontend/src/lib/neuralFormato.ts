// Formatos de tabla compartidos (sin React ni DOM). Un año nunca lleva separador de miles: «2016», no «2.016».

/** Encabezados de columna cuyos números son años o períodos, no cantidades. */
const COLUMNA_ANIO = /^(año|generación|cohorte|período|periodo)(\s|$)/i;

export const esColumnaAnio = (encabezado: string): boolean => COLUMNA_ANIO.test(encabezado.trim());

/** Un número de una columna de años se escribe tal cual; cualquier otro, con el formato que reciba (`otro`). */
export function celdaConAnio(v: string | number | null | undefined, anio: boolean, otro: (v: string | number | null | undefined) => string): string {
  return anio && typeof v === "number" && Number.isInteger(v) ? String(v) : otro(v);
}

/** «1 caso», «2 casos»: a count with its noun. */
export const contar = (n: number, singular: string, plural: string): string => `${n.toLocaleString("es-CL")} ${n === 1 ? singular : plural}`;

/** Target of an arrow, Home or End key in a list of `n` options; `null` for any other key. */
export function indiceConFlecha(tecla: string, i: number, n: number): number | null {
  if (tecla === "ArrowRight" || tecla === "ArrowDown") return (i + 1) % n;
  if (tecla === "ArrowLeft" || tecla === "ArrowUp") return (i - 1 + n) % n;
  if (tecla === "Home") return 0;
  if (tecla === "End") return n - 1;
  return null;
}

/** Lower case, no accents, trimmed: «Ingeniería » and «ingenieria» are the same search. */
export function normalizarBusqueda(texto: string): string {
  return texto.normalize("NFD").replace(/[\u0300-\u036f]/g, "").toLowerCase().trim();
}
