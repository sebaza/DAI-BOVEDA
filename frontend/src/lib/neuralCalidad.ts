// «Calidad de los datos»: the plain sentence that opens the tab, built only from the check counts.
export function resumenChequeos(ok: number, total: number, fallidos: readonly { explicacion: string | null }[]): string {
  const n = (v: number) => v.toLocaleString("es-CL");
  const base = `Los datos pasaron ${n(ok)} de ${n(total)} chequeos automáticos`;
  if (fallidos.length === 0) return `${base}: no se encontró ninguna diferencia que deba tener en cuenta al leer las cifras.`;
  const diferencias = `${n(fallidos.length)} ${fallidos.length === 1 ? "diferencia" : "diferencias"}`;
  const sin = fallidos.filter((f) => !f.explicacion).length;
  if (sin === 0) {
    return `${base}. Hay ${diferencias}, con explicación registrada: son casos conocidos de los registros. Las cifras se pueden usar; en grupos pequeños, léalas con cuidado.`;
  }
  return `${base}. Hay ${diferencias} y ${n(sin)} de ellas todavía no ${sin === 1 ? "tiene" : "tienen"} explicación: antes de citar una cifra muy precisa, consulte a la DAI.`;
}
