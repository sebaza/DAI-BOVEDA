// Lógica pura del tablero «Escenarios»: tarjetas del resumen, avisos repetidos por carrera agrupados, filtro de la tabla por facultad y carrera y grupos de
// palancas. Sin React ni DOM.
import type { CatalogoPrograma, FilaIngresoUnidad, ResultadoEjecucion, TipoPalanca } from "./quantum";
import { formatoCifra, formatoDiferencia, formatoDiferenciaMillones, formatoPorcentaje } from "./quantum";
import { lecturaMargen, sinInvestigacionActiva, textoDiferenciaMillones } from "./quantumMargen";
import { haySalud, referenciaElegida } from "./quantumSalud";
import { QUANTUM_TEXTOS } from "./quantumTextos";

const TX = QUANTUM_TEXTOS.tablero;
const suma = (xs: readonly number[]): number => xs.reduce((a, b) => a + b, 0);

// ---- Resumen (siempre arriba de los resultados) ----
export interface TarjetaKpi {
  id: "matricula" | "egresos" | "titulados" | "ingreso" | "margen" | "resultadoUcn" | "noPercibido"; etiqueta: string; base: string; escenario: string; diferencia: string;
  /** Una frase aparte bajo la diferencia (la investigación del escenario, en el margen sin investigación). */
  nota?: string;
}

/**
 * Columnas de la fila de tarjetas desde 1280 px, para que la última fila no quede con huecos: 6 tarjetas en 3 columnas; 7 (con titulación y resultado de la UCN)
 * en 4 columnas con la última a doble ancho (4 + 2 + 1 + 1 sin huecos).
 */
export const columnasResumen = (n: number): "xl:grid-cols-3" | "xl:grid-cols-4" | "xl:grid-cols-5" | "xl:grid-cols-4 xl:[&>:last-child]:col-span-2" =>
  (n >= 7 ? "xl:grid-cols-4 xl:[&>:last-child]:col-span-2" : n >= 6 ? "xl:grid-cols-3" : n > 4 ? "xl:grid-cols-5" : "xl:grid-cols-4");

const cifra = (base: number, escenario: number) => ({ base: formatoCifra(base), escenario: formatoCifra(escenario), diferencia: formatoDiferencia(escenario - base, base === 0 ? null : ((escenario - base) / base) * 100) });
/** Montos de una tarjeta en M$: desde 10.000 van sin decimal, que ahí no informa y parte la cifra en dos líneas. */
const montosTarjeta = (base: number, escenario: number): { base: string; escenario: string } => {
  const f = Math.max(Math.abs(base), Math.abs(escenario)) >= 10_000 ? Math.round : (x: number) => x;
  return { base: formatoCifra(f(base)), escenario: formatoCifra(f(escenario)) };
};
const millones = (basePesos: number, escenarioPesos: number) => ({
  ...montosTarjeta(basePesos / 1e6, escenarioPesos / 1e6), diferencia: formatoDiferenciaMillones(basePesos / 1e6, escenarioPesos / 1e6),
});

/**
 * Matrícula del último año, egresos acumulados (el año de corte es de medio año y no se acumula), y —solo con datos de ingresos— el ingreso por arancel y lo
 * no percibido del último año, cada uno de la base al escenario con su diferencia. Todo sale de la respuesta; nada se recalcula.
 */
/** `titulados`: add the accumulated-titles tile (D141, while the Titulación variable is active), only when titles are measurable. */
/** `referencia`: el año de referencia de la planilla elegido en «Finanzas» para la tarjeta «Resultado UCN»; sin él, el más reciente. */
export function tarjetasKpi(r: Pick<ResultadoEjecucion, "anios" | "base" | "escenario" | "finanzas"> & Partial<Pick<ResultadoEjecucion, "salud">>, opciones: { titulados?: boolean; sinInvestigacion?: boolean; referencia?: number | null } = {}): TarjetaKpi[] {
  const R = TX.resumen;
  const u = r.anios.length - 1;
  const anio = r.anios[u];
  const desde = r.anios.length > 1 ? 1 : 0;
  const periodo = (t: string) => t.replace("{desde}", String(r.anios[desde])).replace("{hasta}", String(anio));
  const acumulado = (bandas: readonly { esperado: number }[]) => suma(bandas.slice(desde).map((b) => b.esperado));
  const tarjetas: TarjetaKpi[] = [
    { id: "matricula", etiqueta: R.matricula.replace("{anio}", String(anio)), ...cifra(r.base.matricula_activa[u].esperado, r.escenario.matricula_activa[u].esperado) },
    { id: "egresos", etiqueta: periodo(R.egresos), ...cifra(acumulado(r.base.egresos), acumulado(r.escenario.egresos)) },
  ];
  if (opciones.titulados && r.base.titulados && r.escenario.titulados) {
    tarjetas.push({ id: "titulados", etiqueta: periodo(R.titulados), ...cifra(acumulado(r.base.titulados), acumulado(r.escenario.titulados)) });
  }
  const f = r.finanzas;
  if (f) {
    tarjetas.push({ id: "ingreso", etiqueta: R.ingreso.replace("{anio}", String(anio)), ...millones(f.ingreso_base[u].esperado, f.ingreso_escenario[u].esperado) });
    if (f.margen) tarjetas.push(tarjetaMargen(f.margen, u, anio, sinInvestigacionActiva(!!opciones.sinInvestigacion, f.margen)));
  }
  const resultadoUcn = tarjetaResultadoUcn(r, u, anio, opciones.referencia ?? null);
  if (resultadoUcn) tarjetas.push(resultadoUcn);
  if (f) {
    tarjetas.push(
      { id: "noPercibido", etiqueta: R.noPercibido.replace("{anio}", String(anio)), ...millones(f.no_percibido_base[u], f.no_percibido_escenario[u]) },
    );
  }
  return tarjetas;
}

/** Resultado de toda la UCN del último año (D152) con los montos del año de referencia elegido; es un saldo, así que la diferencia va sin porcentaje. `null` sin la salud financiera. */
function tarjetaResultadoUcn(r: Partial<Pick<ResultadoEjecucion, "salud">>, u: number, anio: number, referencia: number | null): TarjetaKpi | null {
  if (!haySalud(r)) return null;
  const ref = referenciaElegida(r.salud, referencia);
  const [b, e] = [ref.base.resultado[u], ref.escenario.resultado[u]];
  if (b === undefined || e === undefined) return null;
  return {
    id: "resultadoUcn", etiqueta: TX.resumen.resultadoUcn.replace("{anio}", String(anio)), ...montosTarjeta(b / 1e6, e / 1e6),
    diferencia: `${formatoDiferencia((e - b) / 1e6, null)} M$`, nota: TX.resumen.resultadoUcnNota.replace("{ref}", String(ref.anio)),
  };
}

/** Margen de docencia del último año (D142). El porcentaje solo se muestra con una base positiva: sobre una base negativa o cero engaña. */
function tarjetaMargen(m: NonNullable<ResultadoEjecucion["finanzas"]>["margen"] & object, u: number, anio: number, aparte: boolean): TarjetaKpi {
  const TXM = QUANTUM_TEXTOS.margen;
  const l = lecturaMargen(m, u, aparte);
  const [base, escenario] = [l.base / 1e6, l.escenario / 1e6];
  const diferencia = textoDiferenciaMillones(l.base, l.escenario);
  return {
    id: "margen", etiqueta: (aparte ? TXM.tarjetaSin : TXM.tarjeta).replace("{anio}", String(anio)), ...montosTarjeta(base, escenario), diferencia,
    ...(l.investigacionEscenario === null ? {} : { nota: TXM.investigacionEn.replace("{x}", formatoCifra(l.investigacionEscenario / 1e6)) }),
  };
}

// ---- Avisos repetidos por carrera ----
export interface GrupoAviso { clave: "finanzas_sin_datos" | "cobertura_recortada" | "saturada" | "vacantes_omitida" | "referencia_sin_historia"; codigos: string[]; texto: string; explicacion: string; lista: string[] }
const CLAVES_AGRUPADAS = ["finanzas_sin_datos", "cobertura_recortada", "saturada", "vacantes_omitida", "referencia_sin_historia"] as const;

/** Lo que enriquece los avisos: el peso de los montos ajenos (parte 0 a 1, del servidor), el año al que se refiere y los nombres de las carreras por código. */
export interface ContextoAvisos { pesoMontosAjenos?: number | null; anio?: number | null; nombres?: ReadonlyMap<string, string | null> }

/**
 * Separa los avisos `<clave>:<carrera>` (uno por carrera) de los demás: cada clave pasa a un solo grupo con sus carreras ordenadas y sin repetir (`lista`:
 * «nombre (código)» cuando se conoce el nombre). Con `pesoMontosAjenos` y `anio`, el aviso de montos de facultad dice cuánto del ingreso representa.
 */
export function agruparAvisos(avisos: readonly string[], contexto: ContextoAvisos = {}): { sueltos: string[]; grupos: GrupoAviso[] } {
  const sueltos: string[] = [];
  const porClave = new Map<GrupoAviso["clave"], Set<string>>();
  for (const a of avisos) {
    const clave = CLAVES_AGRUPADAS.find((c) => a.startsWith(`${c}:`));
    if (!clave) { if (!sueltos.includes(a)) sueltos.push(a); continue; }
    const set = porClave.get(clave) ?? new Set<string>();
    set.add(a.slice(clave.length + 1));
    porClave.set(clave, set);
  }
  const grupos = CLAVES_AGRUPADAS.filter((c) => porClave.has(c)).map((clave): GrupoAviso => {
    const codigos = [...(porClave.get(clave) as Set<string>)].sort((a, b) => a.localeCompare(b, "es", { numeric: true }));
    const T = TX.avisosAgrupados[clave];
    const peso = clave === "finanzas_sin_datos" ? contexto.pesoMontosAjenos : null;
    const conPeso = peso != null && contexto.anio != null;
    const pct = conPeso ? formatoPorcentaje(peso) : "";
    const texto = (codigos.length === 1 ? T.uno : T.varias).replace("{n}", String(codigos.length)) + (conPeso ? TX.avisosAgrupados.finanzas_sin_datos.peso.replace("{pct}", pct) : "");
    const explicacion = TX.avisosAgrupados.explica[clave] + (conPeso ? TX.avisosAgrupados.explica.finanzas_sin_datos_peso[codigos.length === 1 ? "uno" : "varias"].replace("{pct}", pct).replace("{anio}", String(contexto.anio)) : "");
    const lista = codigos.map((c) => { const n = contexto.nombres?.get(c); return n ? `${n} (${c})` : c; });
    return { clave, codigos, texto, explicacion, lista };
  });
  return { sueltos, grupos };
}

/** El contexto de los avisos de una ejecución: el peso de los montos ajenos del último año proyectado y los nombres del catálogo. */
export function contextoAvisos(r: Pick<ResultadoEjecucion, "anios" | "finanzas"> | null, catalogo: readonly CatalogoPrograma[]): ContextoAvisos {
  return { pesoMontosAjenos: r?.finanzas?.peso_montos_ajenos ?? null, anio: r && r.anios.length > 0 ? r.anios[r.anios.length - 1] : null, nombres: new Map(catalogo.map((c) => [c.cod_programa, c.nombre])) };
}

// ---- Notas del método ----
/** Avisos que solo informan cómo leer las cifras (nada que corregir): van plegados. El resto (validación, escenarios guardados, desconocidos) queda a la vista. */
const NOTAS_INFORMATIVAS: readonly string[] = ["matricula_no_oficial", "ensanchado_backtest", "extrapolado", "supuesto_efecto", "contable_sin_efecto_matricula"];

/** Separa, sin cambiar el orden, las notas informativas del método de los avisos que deben seguir visibles. */
export function separarNotas(avisos: readonly string[]): { notas: string[]; visibles: string[] } {
  return { notas: avisos.filter((a) => NOTAS_INFORMATIVAS.includes(a)), visibles: avisos.filter((a) => !NOTAS_INFORMATIVAS.includes(a)) };
}

// ---- Tabla por facultad y carrera ----
const plano = (t: string): string => t.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();
export const LIMITE_UNIDADES = 10;

/** Diferencia absoluta con la base; por debajo de `tolerancia` cuenta como 0 (ruido de coma flotante en costo y margen), así sin variables activas se conserva el orden recibido. */
const diferenciaAbs = (u: FilaIngresoUnidad, tolerancia: number): number => { const d = Math.abs(u.escenario - u.base); return d < tolerancia ? 0 : d; };

/**
 * Las filas que se muestran: las que coinciden con el texto (nombre, código o facultad, sin importar mayúsculas ni tildes), ordenadas por la diferencia absoluta
 * con la base (a igual diferencia, en el orden recibido) y, salvo que se pidan todas, solo las primeras `limite`. `total`: las que coinciden.
 */
export function filtrarUnidades<T extends FilaIngresoUnidad>(unidades: readonly T[], texto: string, verTodas: boolean, limite: number = LIMITE_UNIDADES, tolerancia = 0): { filas: T[]; total: number; hayMas: boolean } {
  const q = plano(texto.trim());
  const coinciden = unidades
    .map((u, i) => ({ u, i }))
    .filter(({ u }) => q === "" || [u.nombre, u.codigo, u.facultad].some((c) => plano(c).includes(q)))
    .sort((a, b) => diferenciaAbs(b.u, tolerancia) - diferenciaAbs(a.u, tolerancia) || a.i - b.i)
    .map(({ u }) => u);
  return { filas: verTodas ? coinciden : coinciden.slice(0, limite), total: coinciden.length, hayMas: coinciden.length > limite };
}

// ---- Palancas ----
/** Encabezado del riel: «Variables (ninguna activa)», «Variables (1 activa)», «Variables (3 activas)». */
export function textoRielActivas(n: number): string {
  const R = TX.riel;
  return `${R.abrir} (${n <= 0 ? R.ninguna : n === 1 ? R.activa : R.activas.replace("{n}", String(n))})`;
}

export const GRUPOS_PALANCAS: readonly { id: "matricula" | "tasas" | "finanzas" | "estado"; tipos: readonly TipoPalanca[] }[] = [
  { id: "matricula", tipos: ["matricula_nueva", "vacantes"] },
  { id: "tasas", tipos: ["retencion_primer_anio", "salida_posterior", "egreso_oportuno", "titulacion"] },
  { id: "finanzas", tipos: ["arancel", "cobertura_gratuidad", "becas_propias", "planta_academica", "honorarios_hora"] },
  { id: "estado", tipos: ["afd", "fbd"] },
];
