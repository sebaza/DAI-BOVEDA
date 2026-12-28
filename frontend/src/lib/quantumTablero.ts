// Lógica pura del tablero «Escenarios»: tarjetas del resumen, avisos repetidos por carrera agrupados, filtro de la tabla por facultad y carrera y grupos de
// palancas. Sin React ni DOM.
import type { CatalogoPrograma, FilaIngresoUnidad, ResultadoEjecucion, TipoPalanca } from "./quantum";
import { formatoCifra, formatoDiferencia, formatoDiferenciaMillones, formatoPorcentaje } from "./quantum";
import { lecturaMargen, sinInvestigacionActiva, textoDiferenciaMillones } from "./quantumMargen";
import { haySalud, referenciaElegida, signoDepende } from "./quantumSalud";
import { QUANTUM_TEXTOS } from "./quantumTextos";

const TX = QUANTUM_TEXTOS.tablero;
const suma = (xs: readonly number[]): number => xs.reduce((a, b) => a + b, 0);

// ---- Resumen (siempre arriba de los resultados) ----
export interface TarjetaKpi {
  id: "matricula" | "egresos" | "titulados" | "ingreso" | "margen" | "resultadoUcn" | "noPercibido"; etiqueta: string; base: string; escenario: string;
  /** «+1.282 (+9,9 %) frente a la base», o «Sin cambio» cuando el escenario no se distingue de la base. */
  diferencia: string;
  /** Escenario y base muestran la misma cifra: la tarjeta la dice una sola vez, como «Base», con «Sin cambio». */
  sinCambio: boolean;
  /** `"M$"` en las tarjetas de dinero; `null` en las de personas. */
  unidad: "M$" | null;
  /** «En 2026: 12.143»: el nivel del primer año (el de corte), solo en las tarjetas de un año; las acumuladas no lo llevan, ni un horizonte de un solo año. */
  corte?: string;
  /** Una frase aparte bajo la diferencia (la investigación del escenario, en el margen sin investigación). */
  nota?: string;
  /** Más líneas, tenues: «Con montos de 2024: 120 M$» en el Resultado UCN, que cambia mucho con el año de referencia. */
  extra?: string[];
  /** Result by reference year, shown with equal weight when the sign changes from one to another. */
  porReferencia?: ({ rotulo: string } & Cifras)[];
  alerta?: string;
}
type Cifras = { base: string; escenario: string; diferencia: string };

/**
 * Columnas de la fila de tarjetas desde 1280 px, para que la última fila no quede con huecos: 6 tarjetas en 3 columnas; 7 (con titulación y resultado de la UCN)
 * en 4 columnas con la última a doble ancho (4 + 2 + 1 + 1 sin huecos).
 */
export const columnasResumen = (n: number): "xl:grid-cols-3" | "xl:grid-cols-4" | "xl:grid-cols-5" | "xl:grid-cols-4 xl:[&>:last-child]:col-span-2" =>
  (n >= 7 ? "xl:grid-cols-4 xl:[&>:last-child]:col-span-2" : n >= 6 ? "xl:grid-cols-3" : n > 4 ? "xl:grid-cols-5" : "xl:grid-cols-4");

/** Personas: siempre enteras; la diferencia sale de las cifras que se ven, y su porcentaje de las exactas. */
const cifra = (base: number, escenario: number): Cifras => ({
  base: formatoCifra(Math.round(base)), escenario: formatoCifra(Math.round(escenario)),
  diferencia: formatoDiferencia(Math.round(escenario) - Math.round(base), base === 0 ? null : ((escenario - base) / base) * 100),
});
/** Un monto de una tarjeta en M$ como se muestra: desde 10.000 va sin decimal. */
const textoMonto = (millones: number): string => formatoCifra(Math.abs(millones) >= 10_000 ? Math.round(millones) : millones);
/** Completa una tarjeta: la diferencia dicha «frente a la base» (o «Sin cambio» si se ve la misma cifra), la unidad y el nivel del primer año. `corte`: ese nivel en las unidades de la tarjeta; `null` si no aplica. */
function armar(id: TarjetaKpi["id"], etiqueta: string, c: Cifras, o: { dinero: boolean; corte: number | null; nota?: string; extra?: string[] }, anioCorte: number): TarjetaKpi {
  const sinCambio = c.base === c.escenario;
  const unidad = o.dinero ? " M$" : "";
  return {
    id, etiqueta, base: c.base, escenario: c.escenario, sinCambio, unidad: o.dinero ? "M$" : null,
    diferencia: sinCambio ? TX.resumen.sinCambio : TX.resumen.frenteBase.replace("{dif}", c.diferencia),
    ...(o.corte === null ? {} : { corte: TX.resumen.enCorte.replace("{anio}", String(anioCorte)).replace("{x}", (o.dinero ? textoMonto(o.corte) : formatoCifra(Math.round(o.corte))) + unidad) }),
    ...(o.nota ? { nota: o.nota } : {}), ...(o.extra && o.extra.length > 0 ? { extra: o.extra } : {}),
  };
}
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
  // El nivel del primer año solo se agrega en las tarjetas de un año y cuando hay más de un año (con uno solo repetiría la cifra de la tarjeta).
  const corte = (valor: number | undefined): number | null => (u > 0 && valor !== undefined ? valor : null);
  const anioCorte = r.anios[0];
  const tarjetas: TarjetaKpi[] = [
    armar("matricula", R.matricula.replace("{anio}", String(anio)), cifra(r.base.matricula_activa[u].esperado, r.escenario.matricula_activa[u].esperado), { dinero: false, corte: corte(r.base.matricula_activa[0]?.esperado) }, anioCorte),
    armar("egresos", periodo(R.egresos), cifra(acumulado(r.base.egresos), acumulado(r.escenario.egresos)), { dinero: false, corte: null }, anioCorte),
  ];
  if (opciones.titulados && r.base.titulados && r.escenario.titulados) {
    tarjetas.push(armar("titulados", periodo(R.titulados), cifra(acumulado(r.base.titulados), acumulado(r.escenario.titulados)), { dinero: false, corte: null }, anioCorte));
  }
  const f = r.finanzas;
  if (f) {
    tarjetas.push(armar("ingreso", R.ingreso.replace("{anio}", String(anio)), millones(f.ingreso_base[u].esperado, f.ingreso_escenario[u].esperado), { dinero: true, corte: corte(f.ingreso_base[0]?.esperado === undefined ? undefined : f.ingreso_base[0].esperado / 1e6) }, anioCorte));
    if (f.margen) tarjetas.push(tarjetaMargen(f.margen, u, anio, sinInvestigacionActiva(!!opciones.sinInvestigacion, f.margen), anioCorte));
  }
  const resultadoUcn = tarjetaResultadoUcn(r, u, anio, opciones.referencia ?? null, anioCorte);
  if (resultadoUcn) tarjetas.push(resultadoUcn);
  if (f) {
    tarjetas.push(armar("noPercibido", R.noPercibido.replace("{anio}", String(anio)), millones(f.no_percibido_base[u], f.no_percibido_escenario[u]), { dinero: true, corte: corte(f.no_percibido_base[0] === undefined ? undefined : f.no_percibido_base[0] / 1e6) }, anioCorte));
  }
  return tarjetas;
}

/** Resultado de toda la UCN del último año (D152) con los montos del año de referencia elegido; es un saldo, así que la diferencia va sin porcentaje. `null` sin la salud financiera. */
function tarjetaResultadoUcn(r: Partial<Pick<ResultadoEjecucion, "salud">>, u: number, anio: number, referencia: number | null, anioCorte: number): TarjetaKpi | null {
  if (!haySalud(r)) return null;
  const ref = referenciaElegida(r.salud, referencia);
  const [b, e] = [ref.base.resultado[u], ref.escenario.resultado[u]];
  if (b === undefined || e === undefined) return null;
  // El signo cambia mucho con el año de referencia: las demás referencias van a la vista, con el resultado del escenario de cada una.
  const otras = r.salud.referencias.filter((x) => x !== ref && x.escenario.resultado[u] !== undefined)
    .map((x) => TX.resumen.otraReferencia.replace("{ref}", String(x.anio)).replace("{x}", textoMonto(x.escenario.resultado[u] / 1e6)));
  const etiqueta = TX.resumen.resultadoUcn.replace("{anio}", String(anio));
  if (signoDepende(r.salud, u)) {
    const porReferencia = r.salud.referencias.map((x) => {
      const [xb, xe] = [x.base.resultado[u], x.escenario.resultado[u]];
      return { rotulo: TX.resumen.resultadoUcnNota.replace("{ref}", String(x.anio)), ...montosTarjeta(xb / 1e6, xe / 1e6), diferencia: `${formatoDiferencia((xe - xb) / 1e6, null)} M$` };
    });
    const sinCambio = porReferencia.every((x) => x.base === x.escenario);
    return {
      id: "resultadoUcn", etiqueta, ...porReferencia[r.salud.referencias.indexOf(ref)], unidad: "M$", sinCambio,
      porReferencia: porReferencia.map((x) => ({ ...x, diferencia: x.base === x.escenario ? TX.resumen.sinCambio : TX.resumen.frenteBase.replace("{dif}", x.diferencia) })),
      alerta: TX.resumen.signo,
    };
  }
  const inicio = ref.base.resultado[0];
  return armar("resultadoUcn", etiqueta,
    { ...montosTarjeta(b / 1e6, e / 1e6), diferencia: `${formatoDiferencia((e - b) / 1e6, null)} M$` },
    { dinero: true, corte: u > 0 && inicio !== undefined ? inicio / 1e6 : null, nota: TX.resumen.resultadoUcnNota.replace("{ref}", String(ref.anio)), extra: otras }, anioCorte);
}

/** Margen de docencia del último año (D142). El porcentaje solo se muestra con una base positiva: sobre una base negativa o cero engaña. */
function tarjetaMargen(m: NonNullable<ResultadoEjecucion["finanzas"]>["margen"] & object, u: number, anio: number, aparte: boolean, anioCorte: number): TarjetaKpi {
  const TXM = QUANTUM_TEXTOS.margen;
  const l = lecturaMargen(m, u, aparte);
  const [base, escenario] = [l.base / 1e6, l.escenario / 1e6];
  const diferencia = textoDiferenciaMillones(l.base, l.escenario);
  const inicio = u > 0 && m.margen_base[0] ? lecturaMargen(m, 0, aparte).base / 1e6 : null;
  return armar("margen", (aparte ? TXM.tarjetaSin : TXM.tarjeta).replace("{anio}", String(anio)), { ...montosTarjeta(base, escenario), diferencia },
    { dinero: true, corte: inicio, ...(l.investigacionEscenario === null ? {} : { nota: TXM.investigacionEn.replace("{x}", formatoCifra(l.investigacionEscenario / 1e6)) }) }, anioCorte);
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
