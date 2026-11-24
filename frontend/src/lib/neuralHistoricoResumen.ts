// «Histórico»: ayudantes puros de las cinco secciones (sin React ni DOM). Ordenan los datos que ya trae el servidor y arman las líneas de cuadre con la
// cifra oficial; no calculan cifras nuevas. Todo campo nuevo del documento es opcional: ante un documento antiguo cada ayudante devuelve su caso vacío.
import type {
  HistCifraCuadre, HistCuadre, HistCuadreCohorte, HistEliminadoAnio, HistEliminados, HistEmbudo, HistNumDen, HistSiguieron, HistTiempoFila, HistTrayectoria,
} from "./neural";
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

/** Un escalón del puente de SIES a Neural: el inicio, un tramo con signo (positivo: Neural cuenta más; negativo: SIES cuenta más) o el fin. */
export type PasoPuente = { clave: string; etiqueta: string; n: number; tipo: "inicio" | "tramo" | "fin" };

/** El puente entre la cifra oficial y la de Neural: parte del denominador de SIES, suma cada diferencia distinta de 0 (en el orden del documento, con el signo invertido
 *  respecto de `diferencia`, que es SIES menos Neural) y llega al denominador de Neural. Sin cifra oficial no hay puente. */
export function pasosPuente(c: HistCuadre): PasoPuente[] | null {
  if (!c.oficial || c.oficial.denominador == null) return null;
  const t = TX.secciones.cuadre;
  const tramos = (c.diferencia ?? []).filter((f) => f.n !== 0).map((f): PasoPuente => ({
    clave: f.concepto, etiqueta: f.etiqueta || t.conceptos[f.concepto] || f.concepto, n: -f.n, tipo: "tramo",
  }));
  return [
    { clave: "inicio", etiqueta: t.puente.inicio, n: c.oficial.denominador, tipo: "inicio" },
    ...tramos,
    { clave: "fin", etiqueta: t.puente.fin, n: c.neural.denominador ?? 0, tipo: "fin" },
  ];
}

/** El puente del modelo: entradas, menos los que salieron en el 1.er semestre, menos (o más, si es negativo) los sin 1.er semestre por otra causa (se omite si es 0), hasta la base. */
export function pasosPuenteModelo(p: NonNullable<HistSiguieron["puente"]>): PasoPuente[] {
  const t = TX.secciones.cuadre.puente.modelo;
  const pasos: PasoPuente[] = [
    { clave: "entradas", etiqueta: t.entradas, n: p.entradas, tipo: "inicio" },
    { clave: "salieron_primer_semestre", etiqueta: t.salieronPrimerSemestre, n: -p.salieron_primer_semestre, tipo: "tramo" },
  ];
  if (p.sin_t1_otro !== 0) pasos.push({ clave: "sin_t1_otro", etiqueta: t.otro, n: -p.sin_t1_otro, tipo: "tramo" });
  pasos.push({ clave: "base_modelo", etiqueta: t.base, n: p.base_modelo, tipo: "fin" });
  return pasos;
}

/** Un bloque de cohortes con su retención de 1.er año, cohorte por cohorte. */
export type TramoCohortes = { desde: number; hasta: number; puntos: HistCuadreCohorte[] };

/** La retención de 1.er año por cohorte de cada bloque (trayectoria y «siguieron»), el más antiguo primero; se omiten los bloques sin cohortes. El titular es el último tramo. */
export function retencionPorTramo(t?: HistTrayectoria | null, s?: HistSiguieron | null): TramoCohortes[] {
  const tramos: TramoCohortes[] = [];
  for (const cuadres of [t?.cuadre, s?.cuadre]) {
    const puntos = cuadres?.find((c) => c.indicador === "retencion_1er_anio")?.por_cohorte;
    if (!puntos || puntos.length === 0) continue;
    const cohortes = puntos.map((p) => p.cohorte);
    tramos.push({ desde: Math.min(...cohortes), hasta: Math.max(...cohortes), puntos });
  }
  return tramos.sort((a, b) => a.desde - b.desde);
}

/** La proporción de un numerador sobre su denominador (de 0 a 1); 0 de 0 es 0, nunca NaN. */
export function pctDe(n: HistNumDen): number {
  return n.denominador > 0 ? n.numerador / n.denominador : 0;
}

/** El nombre de cada programa por su código: el programa solo, o con « · sede» cuando otra fila comparte el mismo nombre de programa. */
export function nombresConSede(filas: readonly HistTiempoFila[]): Map<string, string> {
  const repetidos = new Map<string, number>();
  for (const f of filas) repetidos.set(f.programa, (repetidos.get(f.programa) ?? 0) + 1);
  return new Map(filas.map((f) => [f.cod_programa, (repetidos.get(f.programa) ?? 0) > 1 && f.sede ? `${f.programa} · ${f.sede}` : f.programa]));
}
