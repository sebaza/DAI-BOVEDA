// «Histórico»: ayudantes puros de las cinco secciones (sin React ni DOM). Ordenan los datos que ya trae el servidor y arman las líneas de cuadre con la
// cifra oficial; no calculan cifras nuevas. Todo campo nuevo del documento es opcional: ante un documento antiguo cada ayudante devuelve su caso vacío.
import type { HistCifraCuadre, HistCuadre, HistEliminadoAnio, HistEliminados, HistEmbudo, HistTrayectoria } from "./neural";
import { HISTORICO_TEXTOS as TX, llenar } from "./neuralLenguaSimple";

export type SeccionHistorico = "trayectoria" | "reciente" | "anio" | "asignaturas" | "modelo";
/** Las secciones, en el orden de la pestaña. */
export const SECCIONES: readonly SeccionHistorico[] = ["trayectoria", "reciente", "anio", "asignaturas", "modelo"];

// Formato es-CL sin importar el componente de interfaz (arrastraría React): mismas reglas que `entero` y `pct` de NeuralUI.
const entero = (v: number | null | undefined): string => (v == null ? "—" : v.toLocaleString("es-CL"));
const pct = (v: number | null | undefined, dec = 1): string =>
  v == null ? "—" : `${(v * 100).toLocaleString("es-CL", { minimumFractionDigits: dec, maximumFractionDigits: dec })} %`;
/** Con signo explícito en los positivos («+162»), para que un lector distinga lo que se cuenta de más aquí (negativo) de lo que cuenta de más SIES (positivo). */
const conSigno = (v: number): string => (v > 0 ? `+${entero(v)}` : entero(v));

const ORDEN_EMBUDO: readonly (keyof HistEmbudo)[] = ["egresados", "matriculados", "cambio_programa", "dejaron_ucn", "eliminados", "sin_informacion"];

/** Las partes del embudo en su orden, con su porcentaje del total. `sin_informacion` se omite cuando es 0; la suma de `n` es `t.n`. */
export function partesEmbudo(t: HistTrayectoria): { clave: keyof HistEmbudo; n: number; pct: number }[] {
  return ORDEN_EMBUDO.filter((clave) => clave !== "sin_informacion" || t.embudo.sin_informacion > 0).map((clave) => ({
    clave, n: t.embudo[clave], pct: t.n > 0 ? t.embudo[clave] / t.n : 0,
  }));
}

/** La fila de `por_anio` del año del resumen (`anio_resumen`), o nada si el documento no la trae. */
export function resumenAnio(e: HistEliminados | null | undefined): HistEliminadoAnio | null {
  if (!e || e.anio_resumen == null) return null;
  return e.por_anio?.find((f) => f.anio === e.anio_resumen) ?? null;
}

/** Las líneas de un cuadre: la cifra oficial, la de Neural («Aquí: …») y la diferencia con cada causa y su signo (en el orden del documento; las de 0 no se listan).
 *  Sin cifra oficial: una sola línea que lo dice («solo para toda la UCN» si la fuente solo llega a ese nivel y el filtro es otro). Nunca 0 ni una línea oculta. */
export function lineasCuadre(c: HistCuadre, esUcn: boolean): string[] {
  const t = TX.secciones.cuadre;
  if (c.nivel_oficial === "ucn" && !esUcn) return [t.soloUcn];
  if (!c.oficial) return [t.sinOficial];
  const indicador = t.indicadores[c.indicador] ?? c.indicador;
  const datos = { fuente: c.fuente, indicador, periodo: c.periodo };
  const oficial = llenar(llenarLado(c.oficial, t.oficial, t.oficialConteo), datos);
  const aqui = llenarLado(c.neural, t.aqui, t.aquiConteo);
  const lineas = [oficial, aqui, lineaDiferencia(c)];
  if (c.indicador === "titulacion_oportuna") lineas.push(t.notaTitulacion);
  return lineas;
}

/** Sustituye los números de un lado en la plantilla y deja `{fuente}`, `{indicador}` y `{periodo}` para el que la llama. */
function llenarLado(cifra: HistCifraCuadre, conNumerador: string, soloConteo: string): string {
  const unidad = TX.secciones.cuadre.unidadConteo;
  const plantilla = cifra.numerador == null ? soloConteo : conNumerador;
  return plantilla
    .replace("{num}", entero(cifra.numerador)).replace("{den}", entero(cifra.denominador)).replace("{pct}", pct(cifra.pct)).replace("{unidad}", unidad);
}

function lineaDiferencia(c: HistCuadre): string {
  const t = TX.secciones.cuadre;
  const filas = (c.diferencia ?? []).filter((f) => f.n !== 0);
  const d = (c.diferencia ?? []).reduce((s, f) => s + f.n, 0);
  const sies = c.oficial?.denominador;
  const aqui = c.neural.denominador;
  if (filas.length === 0 && d === 0) return llenar(t.coinciden, { den: entero(aqui) });
  const detalle = filas.length
    ? filas.map((f) => `${f.etiqueta || t.conceptos[f.concepto] || f.concepto}: ${conSigno(f.n)}`).join("; ")
    : t.sinCausas;
  return llenar(t.diferencia, { d: conSigno(d), sies: entero(sies), aqui: entero(aqui), detalle, signo: t.signo });
}
