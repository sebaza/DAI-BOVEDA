// Lógica pura de «Salud financiera de la UCN» (D151): con `r.salud` (el resultado de toda la UCN calculado con los montos de dos años de referencia de la
// planilla «Análisis de Ingresos y Costos») arma la frase principal, la advertencia de sensibilidad, las tarjetas y las filas de la tabla. Solo usa el
// resultado `r`, nunca los controles. Los montos llegan en pesos; aquí se muestran en millones de pesos (M$). Sin React ni DOM.
import type { FilaHistoriaSalud, ReferenciaSalud, ResultadoEjecucion, ResultadoSalud } from "./quantum";
import { formatoCifra, formatoDiferencia, formatoDiferenciaMillones, formatoPorcentaje } from "./quantum";
import { QUANTUM_TEXTOS } from "./quantumTextos";

const TX = QUANTUM_TEXTOS.salud;
const poner = (t: string, v: Record<string, string>): string => Object.entries(v).reduce((a, [k, x]) => a.split(`{${k}}`).join(x), t);
/** Millones de pesos sin decimales y con signo menos tipográfico («−1.235»): a la escala de toda la UCN la decimal no informa. */
export const enMillones = (pesos: number): string => formatoCifra(Math.round(pesos / 1e6));
/** Base y escenario iguales al redondear a una decimal de M$. */
const igual = (b: number, e: number): boolean => Math.round(e / 1e5) === Math.round(b / 1e5);

/** El año de referencia que se muestra: el elegido si existe; si no, el más reciente de la planilla (las referencias vienen en orden de año). */
export function referenciaElegida(s: ResultadoSalud, anio: number | null): ReferenciaSalud {
  return s.referencias.find((r) => r.anio === anio) ?? s.referencias[s.referencias.length - 1];
}

/** Hay algo que mostrar: el resultado trae al menos una referencia. */
export const haySalud = (r: Pick<ResultadoEjecucion, "salud">): r is { salud: ResultadoSalud } => !!r.salud && r.salud.referencias.length > 0;

/** The scenario result of year `u` is a surplus with one reference year and a deficit with another. */
export const signoDepende = (s: ResultadoSalud, u: number): boolean => s.referencias.some((r) => r.escenario.resultado[u] < 0) && s.referencias.some((r) => r.escenario.resultado[u] > 0);

const palabra = (v: number): string => (v < 0 ? TX.palabras.deficit : TX.palabras.superavit);
/** «superávit de 1.200 M$» / «déficit de 300 M$» (la cifra va sin signo: el signo lo dice la palabra). */
const conPalabra = (pesos: number): string => poner(TX.base, { palabra: palabra(pesos), x: enMillones(Math.abs(pesos)) });

/** Frase principal del último año: resultado del escenario con su palabra, el de la base y el rango según la matrícula; sin diferencia, solo la base. */
export function fraseLider(ref: ReferenciaSalud, anios: readonly number[]): string {
  const u = anios.length - 1;
  const e = ref.escenario;
  const principal = poner(igual(ref.base.resultado[u], e.resultado[u]) ? TX.liderBase : TX.lider, { anio: String(anios[u]), palabra: palabra(e.resultado[u]), x: enMillones(Math.abs(e.resultado[u])), base: conPalabra(ref.base.resultado[u]) });
  return `${principal} ${poner(TX.rango, { p5: enMillones(e.resultado_p5[u]), p95: enMillones(e.resultado_p95[u]) })}`;
}

/**
 * Aclaración del gráfico: las líneas de la planilla y las proyectadas no se unen porque son cosas distintas (cifras contables hasta el último año de la planilla;
 * desde el año de corte, una estimación con los montos del año de referencia y la matrícula proyectada). `null` sin planilla o si la proyección empieza dentro de sus años.
 */
export function notaEstimacion(historia: readonly Pick<FilaHistoriaSalud, "anio">[], anios: readonly number[], ref: Pick<ReferenciaSalud, "anio">): string | null {
  const ultimo = Math.max(...historia.map((h) => h.anio));
  if (historia.length === 0 || anios.length === 0 || anios[0] <= ultimo) return null;
  return poner(TX.grafico.estimacion, { ultimo: String(ultimo), corte: String(anios[0]), ref: String(ref.anio) });
}

/** La advertencia que siempre se ve: cuánto cambia el resultado según el año de referencia; con signos distintos, o con un rango que cruza el cero, dice que no es un pronóstico. */
export function fraseSensibilidad(s: ResultadoSalud, anios: readonly number[]): { texto: string; aviso: string | null } {
  const u = anios.length - 1;
  const valores = s.referencias.map((r) => r.escenario.resultado[u]);
  const [r1, r2] = s.referencias;
  const texto = r2
    ? poner(TX.sensibilidad, { r1: String(r1.anio), a: enMillones(valores[0]), r2: String(r2.anio), b: enMillones(valores[1]) })
    : poner(TX.sensibilidadUna, { r1: String(r1.anio), a: enMillones(valores[0]) });
  const signosDistintos = valores.some((v) => Math.sign(v) !== Math.sign(valores[0]));
  const cruzaCero = s.referencias.some((r) => r.escenario.resultado_p5[u] < 0 && r.escenario.resultado_p95[u] > 0);
  return { texto, aviso: signosDistintos || cruzaCero ? TX.noPronostico : null };
}

export interface TarjetaSalud { id: "resultado" | "ingresos" | "costos" | "estado"; etiqueta: string; valor: string; detalle: string; ayuda?: string }

/** Cuatro tarjetas del último año: base → escenario con su diferencia (el resultado, sin porcentaje: es un saldo y puede ser negativo). «Depende del Estado» es la parte del ingreso (gratuidad, AFD y FBD) en porcentaje. */
export function tarjetas(ref: ReferenciaSalud, anios: readonly number[]): TarjetaSalud[] {
  const u = anios.length - 1;
  const anio = String(anios[u]);
  const T = TX.tarjetas;
  const dinero = (id: "resultado" | "ingresos" | "costos", etiqueta: string): TarjetaSalud => {
    const b = ref.base[id][u];
    const e = ref.escenario[id][u];
    const sin = igual(b, e);
    return { id, etiqueta: poner(etiqueta, { anio }), valor: `${enMillones(e)} M$`, detalle: `${poner(T.base, { base: `${enMillones(b)} M$` })} · ${sin ? T.sinCambio : poner(T.diferencia, { dif: id === "resultado" ? `${formatoDiferencia((e - b) / 1e6, null)} M$` : formatoDiferenciaMillones(b / 1e6, e / 1e6) })}` };
  };
  const parte = (l: ReferenciaSalud["base"]): number => (l.ingresos[u] > 0 ? l.estado[u] / l.ingresos[u] : 0);
  const pb = parte(ref.base);
  const pe = parte(ref.escenario);
  return [
    dinero("resultado", T.resultado), dinero("ingresos", T.ingresos), dinero("costos", T.costos),
    { id: "estado", etiqueta: poner(T.estado, { anio }), valor: formatoPorcentaje(pe), ayuda: T.estadoAyuda,
      detalle: `${T.estadoPartes} · ${poner(T.base, { base: formatoPorcentaje(pb) })} · ${formatoPorcentaje(pe) === formatoPorcentaje(pb) ? T.sinCambio : poner(T.diferencia, { dif: `${formatoDiferencia(Math.round((pe - pb) * 1000) / 10, null)} pp` })}` },
  ];
}

/** Resultado de un año de la planilla (ingresos − costos), en pesos. */
export const resultadoPlanilla = (f: FilaHistoriaSalud): number => f.ingresos - f.costos;

export interface TablaSalud { columnas: string[]; filas: string[][] }

/** Los datos del gráfico en tabla: los años de la planilla (rotulados «planilla») y los proyectados del año de referencia elegido, con el rango de cada año. */
export function tablaSalud(s: ResultadoSalud, ref: ReferenciaSalud, anios: readonly number[]): TablaSalud {
  const C = TX.tabla.columnas;
  const m = enMillones;
  const historia = s.historia.map((f) => [
    poner(TX.tabla.planilla, { anio: String(f.anio) }), m(f.aranceles_pregrado), m(f.afd), m(f.fbd), m(f.aranceles_postgrado + f.otros_ingresos), m(f.ingresos), m(f.costos), m(resultadoPlanilla(f)), TX.tabla.sin, TX.tabla.sin,
  ]);
  const proyectadas = anios.map((a, i) => [
    String(a), m(ref.escenario.arancel[i]), m(ref.escenario.afd[i]), m(ref.escenario.fbd[i]), m(ref.postgrado_otros), m(ref.escenario.ingresos[i]), m(ref.escenario.costos[i]),
    m(ref.base.resultado[i]), m(ref.escenario.resultado[i]), `${m(ref.escenario.resultado_p5[i])} a ${m(ref.escenario.resultado_p95[i])}`,
  ]);
  return { columnas: [C.anio, C.aranceles, C.afd, C.fbd, C.postgrado, C.ingresos, C.costos, C.base, C.escenario, C.rango], filas: [...historia, ...proyectadas] };
}

// ---- «Ingresos y costos por año» (D155) ----
const TIC = TX.grafico.ingresosCostos;

/** La base y el escenario difieren en los ingresos o en los costos de algún año proyectado (a una decimal de M$): solo entonces se dibuja la base. */
export function hayDiferenciaIngresosCostos(ref: Pick<ReferenciaSalud, "base" | "escenario">, anios: readonly number[]): boolean {
  return anios.some((_, i) => !igual(ref.base.ingresos[i], ref.escenario.ingresos[i]) || !igual(ref.base.costos[i], ref.escenario.costos[i]));
}

/** La frase que se lee sobre el gráfico: ingresos y costos del primer y del último año proyectado (con su escenario o, si nada cambia, en la base). */
export function fraseIngresosCostos(ref: ReferenciaSalud, anios: readonly number[]): string {
  const lado = hayDiferenciaIngresosCostos(ref, anios) ? ref.escenario : ref.base;
  const quien = hayDiferenciaIngresosCostos(ref, anios) ? TIC.conEscenario : TIC.enLaBase;
  const u = anios.length - 1;
  const cifras = (i: number) => ({ x: enMillones(lado.ingresos[i]), y: enMillones(lado.costos[i]) });
  const [a, z] = [cifras(0), cifras(u)];
  const cuerpo = u === 0
    ? poner(TIC.fraseUnAnio, { quien, a1: String(anios[0]), x1: a.x, y1: a.y })
    : poner(TIC.frase, { quien, a1: String(anios[0]), x1: a.x, y1: a.y, a2: String(anios[u]), x2: z.x, y2: z.y });
  return `${cuerpo} ${TIC.cierre}`;
}

/** Los datos del gráfico en tabla: los años de la planilla (solo en las columnas del escenario) y los proyectados, con la base y el escenario de cada uno. */
export function tablaIngresosCostos(s: ResultadoSalud, ref: ReferenciaSalud, anios: readonly number[]): TablaSalud {
  const C = TIC.columnas;
  const m = enMillones;
  const historia = s.historia.map((f) => [poner(TX.tabla.planilla, { anio: String(f.anio) }), TX.tabla.sin, m(f.ingresos), TX.tabla.sin, m(f.costos), m(resultadoPlanilla(f))]);
  const proyectadas = anios.map((a, i) => [String(a), m(ref.base.ingresos[i]), m(ref.escenario.ingresos[i]), m(ref.base.costos[i]), m(ref.escenario.costos[i]), m(ref.escenario.resultado[i])]);
  return { columnas: [C.anio, C.ingresosBase, C.ingresosEscenario, C.costosBase, C.costosEscenario, C.resultado], filas: [...historia, ...proyectadas] };
}
