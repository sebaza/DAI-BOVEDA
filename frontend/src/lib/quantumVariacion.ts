// Lógica pura de «Qué cambia con el escenario» (D153): solo la DIFERENCIA entre el escenario y la base, que en la cascada de montos completos (de 0 a decenas de miles
// de M$) no se alcanza a ver. Dos lecturas: el cambio por año de cada paso de la cadena de «Finanzas» (cuándo se nota) y el efecto de cada variable sobre el
// resultado de toda la UCN en un año (cuál lo mueve). Usa solo el resultado `r` y el año de referencia elegido; los montos llegan en pesos. Sin React ni DOM.
import type { ReferenciaSalud, ResultadoEjecucion } from "./quantum";
import { formatoCifra, formatoDiferencia } from "./quantum";
import { cadena, igualEnMillones, nombreCortoPaso, type IdPaso } from "./quantumCadena";
import { QUANTUM_TEXTOS } from "./quantumTextos";

const TX = QUANTUM_TEXTOS.finanzas.variacion;
const NOMBRES = QUANTUM_TEXTOS.palancas.nombres as Record<string, string>;
const poner = (t: string, v: Record<string, string>): string => Object.entries(v).reduce((a, [k, x]) => a.split(`{${k}}`).join(x), t);
const suma = (xs: readonly number[]): number => xs.reduce((a, b) => a + b, 0);

/** Un monto redondea a cero a una decimal de M$. */
const esCero = (pesos: number): boolean => igualEnMillones(0, pesos);
/** Millones de pesos: una decimal bajo 10 M$ (un cambio pequeño no se pierde) y enteros desde ahí. */
const enMillones = (pesos: number): number => { const x = pesos / 1e6; return Math.abs(x) >= 10 ? Math.round(x) : Math.round(x * 10) / 10; };
/** «+120» / «−60» / «0»: el monto con signo explícito, sin unidad. */
export const montoVariacion = (pesos: number): string => formatoDiferencia(enMillones(pesos), null);
/** «120» / «0,4»: el monto sin signo (el signo lo dice la palabra de la frase). */
const montoSinSigno = (pesos: number): string => formatoCifra(Math.abs(enMillones(pesos)));

// ---- Cambio por año ----
export interface SerieVariacion { id: IdPaso; /** Escenario menos base de cada año, en pesos (un costo mayor da un valor negativo). */ valores: number[] }
export interface Variacion {
  anios: number[];
  /** El ingreso y cada paso que suma o resta, sin los que son iguales en todos los años. */
  series: SerieVariacion[];
  /** Cambio del resultado de la UCN de cada año, en pesos: las series suman esto. */
  neto: number[];
  /** Alguna serie o el neto cambian de forma visible en algún año. */
  hayCambio: boolean;
  aparte: boolean;
}

/**
 * El cambio de cada paso de la cadena (escenario − base) en todos los años. `null` si a algún año le falta algo (la cadena de ese año es `null`): nunca un cambio
 * parcial. Las series que no cambian en ningún año (a una decimal de M$) no se incluyen; el resto suma, año por año, el cambio neto del resultado de la UCN.
 */
export function variacionAnual(r: Pick<ResultadoEjecucion, "campus">, ref: ReferenciaSalud | undefined, anios: readonly number[], aparte: boolean): Variacion | null {
  if (anios.length === 0) return null;
  const cadenas = anios.map((_, i) => cadena(r, ref, i, aparte));
  if (cadenas.some((c) => c === null)) return null;
  const cs = cadenas as NonNullable<(typeof cadenas)[number]>[];
  const series: SerieVariacion[] = [];
  cs[0].pasos.forEach((p, k) => {
    if (p.tipo === "subtotal" || (p.tipo === "total" && p.id !== "ingreso")) return;
    if (cs.every((c) => igualEnMillones(c.pasos[k].base, c.pasos[k].escenario))) return;
    series.push({ id: p.id, valores: cs.map((c) => c.pasos[k].escenario - c.pasos[k].base) });
  });
  const neto = cs.map((c) => c.resultado.escenario - c.resultado.base);
  return { anios: [...anios], series, neto, hayCambio: series.length > 0 || neto.some((x) => !esCero(x)), aparte: cs[0].aparte };
}

/**
 * Una frase con cuándo se nota la diferencia: el primer año con cambio visible del resultado y el último año. No dice que crece si se achica, se mantiene o cambia
 * de signo. `null` si nada cambia.
 */
export function fraseVariacion(v: Variacion): string | null {
  if (!v.hayCambio) return null;
  const F = TX.anual.frases;
  const primero = v.neto.findIndex((x) => !esCero(x));
  if (primero < 0) return F.compensa;
  const ultimo = v.neto.length - 1;
  const a = v.neto[primero];
  const b = v.neto[ultimo];
  if (primero === ultimo) return poner(F.unAnio, { a: montoVariacion(a), anio: String(v.anios[primero]) });
  const datos = { a: montoVariacion(a), b: montoVariacion(b), anio1: String(v.anios[primero]), anio2: String(v.anios[ultimo]) };
  if (enMillones(a) === enMillones(b)) return poner(F.igual, datos);
  if (Math.sign(a) !== Math.sign(b) && !esCero(b)) return poner(F.cambia, datos);
  return poner(Math.abs(enMillones(b)) > Math.abs(enMillones(a)) ? F.crece : F.baja, datos);
}

export interface TablaVariacion { columnas: string[]; filas: string[][] }
/** Los datos del gráfico en tabla: una fila por año, una columna por serie y el cambio neto, en M$ con signo. */
export function tablaVariacion(v: Variacion): TablaVariacion {
  const T = TX.anual.columnas;
  return {
    columnas: [T.anio, ...v.series.map((s) => nombreCortoPaso(s.id)), T.neto],
    filas: v.anios.map((a, i) => [String(a), ...v.series.map((s) => montoVariacion(s.valores[i])), montoVariacion(v.neto[i])]),
  };
}

// ---- Qué variable mueve el resultado ----
export interface AporteVariable { tipo: string; nombre: string; /** En pesos, con el signo de su efecto sobre el resultado de la UCN. */ valor: number }
export interface AportesResultado {
  /** Las variables con efecto visible, de mayor a menor efecto absoluto. */
  variables: AporteVariable[];
  /** Los nombres de las variables que no cambian el resultado (redondean a cero a una decimal de M$). */
  sinEfecto: string[];
  /** Total menos la suma de las partes, en pesos; `null` si redondea a cero. */
  combinacion: number | null;
  /** Cambio del resultado de la UCN en ese año: el mismo neto del cambio por año. */
  total: number;
  /** Hay algo que dibujar: el total o alguna variable o la combinación cambian de forma visible. */
  hayEfecto: boolean;
}

/**
 * El efecto de cada variable sobre el resultado de la UCN en la posición de año `i`, con el año de referencia ELEGIDO (nunca mezcla años de referencia): el de
 * `resultado_por_referencia` de ese año y, si la respuesta no lo trae, `resultado` solo cuando la elegida es la última referencia. `null` si falta algo.
 */
export function aportesResultado(r: Pick<ResultadoEjecucion, "salud" | "contribuciones">, ref: ReferenciaSalud, i: number): AportesResultado | null {
  const ks = r.contribuciones ?? [];
  const referencias = r.salud?.referencias ?? [];
  const j = referencias.findIndex((x) => x.anio === ref.anio);
  if (ks.length === 0 || j < 0 || !Number.isFinite(ref.base.resultado[i]) || !Number.isFinite(ref.escenario.resultado[i])) return null;
  const partes: AporteVariable[] = [];
  for (const k of ks) {
    const serie = k.resultado_por_referencia?.[j] ?? (j === referencias.length - 1 ? k.resultado : null);
    const valor = serie?.[i];
    if (valor === undefined || !Number.isFinite(valor)) return null;
    partes.push({ tipo: k.tipo, nombre: NOMBRES[k.tipo] ?? k.tipo, valor });
  }
  const total = ref.escenario.resultado[i] - ref.base.resultado[i];
  const resto = total - suma(partes.map((p) => p.valor));
  const variables = partes.filter((p) => !esCero(p.valor)).sort((a, b) => Math.abs(b.valor) - Math.abs(a.valor));
  const combinacion = esCero(resto) ? null : resto;
  return { variables, sinEfecto: partes.filter((p) => esCero(p.valor)).map((p) => p.nombre), combinacion, total, hayEfecto: variables.length > 0 || combinacion !== null || !esCero(total) };
}

/** «No cambian el resultado en 2027: A y B.»; `null` si todas las variables lo mueven. */
export function notaSinEfecto(a: AportesResultado, anio: number): string | null {
  if (a.sinEfecto.length === 0) return null;
  return poner(TX.aportes.sinEfecto, { anio: String(anio), nombres: a.sinEfecto.join(", ") });
}

/** La frase del año: cuánto cambia el resultado y qué variable suma más y cuál resta más (con una sola de las dos, solo esa). */
export function fraseAportes(a: AportesResultado, anio: number): string {
  const F = TX.aportes.frases;
  const datos = { anio: String(anio) };
  if (!a.hayEfecto) return poner(F.sinCambio, datos);
  if (esCero(a.total)) return poner(F.compensa, datos);
  const principal = poner(a.total > 0 ? F.sube : F.baja, { ...datos, x: montoSinSigno(a.total) });
  const mas = a.variables.find((x) => x.valor > 0);
  const menos = a.variables.find((x) => x.valor < 0);
  if (mas && menos) return principal + poner(F.ambas, { nombreSuma: mas.nombre, valorSuma: montoVariacion(mas.valor), nombreResta: menos.nombre, valorResta: montoVariacion(menos.valor) });
  if (mas) return principal + poner(F.suma, { nombre: mas.nombre, valor: montoVariacion(mas.valor) });
  if (menos) return principal + poner(F.resta, { nombre: menos.nombre, valor: montoVariacion(menos.valor) });
  return principal;
}

/** Los datos del gráfico en tabla: las variables, «Efecto de combinarlas» (si se ve) y el total, en M$ con signo. */
export function tablaAportesResultado(a: AportesResultado): TablaVariacion {
  const T = TX.aportes;
  return {
    columnas: [T.columnas.variable, T.columnas.efecto],
    filas: [
      ...a.variables.map((x) => [x.nombre, montoVariacion(x.valor)]),
      ...(a.combinacion === null ? [] : [[T.combinar, montoVariacion(a.combinacion)]]),
      [T.total, montoVariacion(a.total)],
    ],
  };
}
