// Frases de lectura de DAI Quantum: una oración sobre cada gráfico que dice, con las cifras del resultado, lo que el gráfico muestra. Funciones puras, sin React ni DOM.
// Nunca inventan una cifra: si el resultado no trae el dato (la base de un año, un pagador), la parte de la frase que lo usaría no se escribe. Los textos están en `quantumTextos.ts`.
import type { Alcance, Banda, FilaCohorte, MedidaCohorte, ResultadoEjecucion, ResultadoFinanzas, Serie } from "./quantum";
import { formatoCifra, formatoPorcentaje } from "./quantum";
import { totalesPagadores } from "./quantumGraficos";
import { QUANTUM_TEXTOS } from "./quantumTextos";
import { UNIDAD_ALCANCE } from "./quantumVista";

const TX = QUANTUM_TEXTOS.lectura;
const poner = (plantilla: string, valores: Record<string, string>): string => plantilla.replace(/\{(\w+)\}/g, (_, k: string) => valores[k] ?? `{${k}}`);
const entero = (n: number): string => formatoCifra(Math.round(n));

/** «1.282 más», «775 menos» o «lo mismo» según la diferencia ya redondeada a personas. */
function comparar(dif: number): string {
  const T = TX.matricula;
  return dif > 0 ? poner(T.mas, { n: formatoCifra(dif) }) : dif < 0 ? poner(T.menos, { n: formatoCifra(-dif) }) : T.igual;
}
const estudiantes = (n: number): string => (n === 1 ? TX.matricula.estudiante : poner(TX.matricula.estudiantes, { n: formatoCifra(n) }));

// ---- Matrícula activa por año ----
/**
 * Frase sobre el gráfico de matrícula: el último año con el escenario frente a la base y frente al primer año (el de corte), o «si todo sigue como hoy» cuando
 * el escenario no cambia nada. `rango`: el rango probable de ese año (`null` si no tiene ancho). Con un solo año no hay con qué comparar.
 */
export function fraseMatricula(r: Pick<ResultadoEjecucion, "anios" | "base" | "escenario">): { principal: string; rango: string | null } {
  const T = TX.matricula;
  const u = r.anios.length - 1;
  const anio = String(r.anios[u]);
  const b = r.base.matricula_activa;
  const e = r.escenario.matricula_activa;
  const hayCambio = e.some((x, i) => b[i] !== undefined && Math.round(x.esperado) !== Math.round(b[i].esperado));
  const total = Math.round(e[u]?.esperado ?? 0);
  const inicio = u > 0 && b[0] ? Math.round(b[0].esperado) : null;
  const vsInicio = (plantilla: string): string => (inicio === null ? "" : poner(plantilla, { x: comparar(total - inicio), inicio: String(r.anios[0]) }));
  const principal = hayCambio
    ? poner(T.conCambio, { anio, total: estudiantes(total), vsBase: comparar(total - Math.round(b[u]?.esperado ?? total)), vsInicio: vsInicio(T.vsInicioCon) })
    : poner(T.sinCambio, { anio, total: estudiantes(total), vsInicio: vsInicio(T.vsInicioSin) });
  const [p5, p95] = [Math.round(e[u]?.p5 ?? 0), Math.round(e[u]?.p95 ?? 0)];
  return { principal, rango: p95 > p5 ? poner(T.rango, { anio, p5: formatoCifra(p5), p95: formatoCifra(p95) }) : null };
}

/** Primer año (desde el sexto) en que el medio ancho relativo del rango baja un 20 % o más respecto del año anterior. */
const DESDE_INDICE = 5;
const CAIDA_MINIMA = 0.2;

/**
 * Nota para cuando el rango se angosta en los años lejanos: no es que el futuro sea más seguro, es que hay pocos casos pasados para medir el error. `null` si no
 * se angosta de golpe (por 20 % o más de un año al siguiente, desde el sexto) o si el nivel es cero y el ancho relativo no se puede medir.
 */
export function notaBandaAngosta(bandas: readonly Pick<Banda, "esperado" | "p5" | "p95">[], anios: readonly number[]): string | null {
  const relativo = (b: Pick<Banda, "esperado" | "p5" | "p95">): number | null => (b.esperado > 0 ? (b.p95 - b.p5) / 2 / b.esperado : null);
  for (let i = DESDE_INDICE; i < Math.min(bandas.length, anios.length); i++) {
    const [antes, ahora] = [relativo(bandas[i - 1]), relativo(bandas[i])];
    if (antes !== null && ahora !== null && antes > 0 && ahora <= antes * (1 - CAIDA_MINIMA)) return poner(TX.bandaAngosta, { anio: String(anios[i]) });
  }
  return null;
}

// ---- Ingreso por arancel según quién paga ----
/** Monto de M$ de una frase: desde 10.000 va sin decimal, que ahí no informa y alarga la cifra. */
const monto = (millones: number): string => formatoCifra(Math.abs(millones) >= 10_000 ? Math.round(millones) : millones);
/** Dos montos distintos a la precisión con que se muestran (una decimal de M$). */
const distintos = (a: number, b: number): boolean => Math.abs(a - b) >= 0.05;

/**
 * Frase sobre el gráfico de ingreso por arancel en el último año: lo que se facturaría con la vista elegida, en el escenario frente a la base, y la parte que paga
 * el Estado con la gratuidad. `null` sin pagadores de ingreso o sin años.
 */
export function fraseIngresos(fin: Pick<ResultadoFinanzas, "por_pagador">, anios: readonly number[], vista: "base" | "escenario"): string | null {
  const T = TX.ingresos;
  const u = anios.length - 1;
  if (u < 0 || !fin.por_pagador.some((p) => p.tipo === "ingreso")) return null;
  const anio = String(anios[u]);
  const actual = totalesPagadores(fin, u, vista);
  const base = totalesPagadores(fin, u, "base");
  const total = monto(actual.total);
  const principal = vista === "base" ? poner(T.vistaBase, { anio, total })
    : !distintos(actual.total, base.total) ? poner(T.igualBase, { anio, total })
    : poner(T.conCambio, { anio, total, dif: monto(Math.abs(actual.total - base.total)), sentido: actual.total > base.total ? T.mas : T.menos });
  const estado = actual.gratuidad !== null && actual.total > 0 ? poner(T.estado, { pct: formatoPorcentaje(actual.gratuidad / actual.total) }) : "";
  return principal + estado;
}

// ---- Flujos del año ----
const serieBase = (s: Serie, campo: "ingresos" | "egresos", i: number): number | null => s[campo][i]?.esperado ?? null;

/**
 * Frase sobre el Sankey del año: cuántos estudiantes nuevos entran, cuántos egresan y cuántos siguen, y la diferencia con la base en lo que la base trae (nuevos y
 * egresos). `null` en un año sin flujos (el de corte). Dice «la UCN» solo cuando el alcance es toda la UCN.
 */
export function fraseFlujos(r: Pick<ResultadoEjecucion, "anios" | "flujos" | "base" | "escenario">, anio: number, alcance?: Alcance): string | null {
  const T = TX.flujos;
  const f = r.flujos.find((x) => x.anio === anio);
  if (!f) return null;
  const i = r.anios.indexOf(anio);
  const plural = (n: number, uno: string, varios: string): string => (Math.round(n) === 1 ? uno : poner(varios, { n: entero(n) }));
  const principal = poner(T.frase, { anio: String(anio), nuevos: plural(f.ingresos, T.nuevo, T.nuevos), unidad: UNIDAD_ALCANCE(alcance), egresos: entero(f.egresos), siguen: entero(f.siguen) });
  const partes: string[] = [];
  let hayBase = false;
  for (const [campo, uno, varios] of [["ingresos", T.nuevo, T.nuevos], ["egresos", T.egreso, T.egresos]] as const) {
    const [b, e] = [serieBase(r.base, campo, i), serieBase(r.escenario, campo, i)];
    if (i < 0 || b === null || e === null) continue;
    hayBase = true;
    const dif = Math.round(e) - Math.round(b);
    if (dif !== 0) partes.push(`${plural(Math.abs(dif), uno, varios)} ${dif > 0 ? T.mas : T.menos}`);
  }
  if (!hayBase) return principal;
  return principal + (partes.length === 0 ? T.igualBase : poner(T.frenteBase, { partes: partes.join(" y ") }));
}

// ---- Matriz de cohortes ----
export const tituloCohortes = (medida: MedidaCohorte): string => TX.cohortes.titulos[medida];

/** Años que recorre el ejemplo de la matriz de activos: lo bastante para que se note cuántos quedan. */
const ANIOS_EJEMPLO = 4;
/**
 * Cómo leer la matriz de cohortes: la explicación y un ejemplo real en personas enteras. El ejemplo es la generación que ingresó el primer año del gráfico (o, si no
 * tiene datos, la primera que los tenga): de ese año a cuatro años después en «activos»; hasta el último en egresados y titulados.
 */
export function lecturaCohortes(filas: readonly FilaCohorte[], anios: readonly number[], medida: MedidaCohorte): { como: string; ejemplo: string | null } {
  const T = TX.cohortes;
  const unidad = QUANTUM_TEXTOS.flujos.cohortesUnidad[medida];
  const valores = (f: FilaCohorte): { v: number; x: number }[] => (f[medida] ?? []).flatMap((v, x) => (v === null ? [] : [{ v, x }]));
  const sirve = (f: FilaCohorte): boolean => { const p = valores(f); return p.length >= 2 && p.some((q) => Math.round(q.v) > 0); };
  const fila = filas.find((f) => f.cohorte === anios[0] && sirve(f)) ?? filas.find(sirve);
  const p = fila ? valores(fila) : [];
  const fin = p[medida === "activos" ? Math.min(ANIOS_EJEMPLO, p.length - 1) : p.length - 1];
  const ejemplo = fila
    ? poner(T.ejemplo, { cohorte: String(fila.cohorte), a: `${entero(p[0].v)} ${unidad}`, anio1: String(anios[p[0].x]), b: entero(fin.v), anio2: String(anios[fin.x]) })
    : null;
  return { como: poner(T.como, { pregunta: T.preguntas[medida], gente: T.gente[medida] }), ejemplo };
}
