// «Histórico»: ayudantes puros de las cinco secciones (sin React ni DOM). Ordenan los datos que ya trae el servidor y arman las líneas de cuadre con la
// cifra oficial; no calculan cifras nuevas. Todo campo nuevo del documento es opcional: ante un documento antiguo cada ayudante devuelve su caso vacío.
import type {
  HistCifraCuadre, HistCuadre, HistCuadreCohorte, HistEliminadoAnio, HistEliminados, HistEmbudo, HistEsperadoTotal, HistGeneraciones, HistNumDen, HistRamoFila, HistRamos,
  HistSiguieron, HistTiempoFila, HistTrayectoria,
} from "./neural";
import { HISTORICO_TEXTOS as TX, llenar } from "./neuralLenguaSimple";

export type SeccionHistorico = "resumen" | "trayectoria" | "reciente" | "anio" | "asignaturas" | "modelo";
/** Las secciones, en el orden de la pestaña; la primera es la que abre. */
export const SECCIONES: readonly SeccionHistorico[] = ["resumen", "trayectoria", "reciente", "anio", "asignaturas", "modelo"];

/** Groups clearly above what the model anticipated: the whole range of the excess is over zero. */
export const masDeLoEsperado = (filas: readonly { lo: number }[]): number => filas.filter((f) => f.lo > 0).length;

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

/** Primera generación de la serie continua de la retención (la de la sección 1 del histórico). */
export const PRIMERA_GENERACION_RETENCION = 2015;
/** Generaciones de la pandemia (docencia remota): se dibujan como banda, no como hueco. */
export const GENERACIONES_PANDEMIA: readonly [number, number] = [2020, 2021];

/** La serie continua de retención de 1.er año por generación desde 2015: Neural (`siguieron_2do_anio`) y SIES (`retencion_oficial`), una sola fuente por cifra.
 *  Se omiten las generaciones cuyo segundo año aún no se observa. Vacía si el documento no trae `generaciones` (documento antiguo). */
export function retencionDesdeGeneraciones(g?: HistGeneraciones | null): HistCuadreCohorte[] {
  return (g?.filas ?? []).flatMap((f) => (f.cohorte >= PRIMERA_GENERACION_RETENCION && f.siguieron_2do_anio
    ? [{ cohorte: f.cohorte, neural: f.siguieron_2do_anio, oficial: f.retencion_oficial ?? null }] : []));
}

/** La generación más reciente con cifra de Neural y de SIES (denominadores mayores que 0), o `null`. */
export function ultimaConAmbas(serie: readonly HistCuadreCohorte[]): HistCuadreCohorte | null {
  const ok = serie.filter((p) => p.neural.denominador > 0 && p.oficial != null && p.oficial.denominador > 0);
  return ok.length > 0 ? ok.reduce((a, b) => (b.cohorte > a.cohorte ? b : a)) : null;
}

/** La proporción de un numerador sobre su denominador (de 0 a 1); 0 de 0 es 0, nunca NaN. */
export function pctDe(n: HistNumDen): number {
  return n.denominador > 0 ? n.numerador / n.denominador : 0;
}

/** El nombre de cada programa por su código: el programa solo, o con « · sede» siempre que la fila trae la sede (varios programas comparten nombre en sedes distintas). */
export function nombresConSede(filas: readonly HistTiempoFila[]): Map<string, string> {
  return new Map(filas.map((f) => [f.cod_programa, f.sede ? `${f.programa} · ${f.sede}` : f.programa]));
}


/** Inscripciones evaluadas que hacen falta para que un ramo entre al orden por porcentaje (el mismo número que publica el documento). */
export const MIN_INTENTOS_TASA = 100;

/** El titular de «¿Cuál es el ramo más reprobado?»: el ramo con MÁS reprobaciones y, aparte, el de mayor porcentaje entre los que tienen al menos `minimo` inscripciones
 *  evaluadas (nunca uno con menos, aunque un documento antiguo lo traiga primero). `null` sin ramos. */
export function ramoMasReprobado(b: HistRamos | null | undefined): { masReprobaciones: HistRamoFila; mayorPorcentaje: HistRamoFila | null; minimo: number } | null {
  const masReprobaciones = b?.por_volumen?.[0];
  if (!b || !masReprobaciones) return null;
  const minimo = b.minimo_intentos ?? MIN_INTENTOS_TASA;
  const mayorPorcentaje = [...(b.por_tasa ?? [])].filter((f) => f.intentos >= minimo).sort((x, y) => y.tasa - x.tasa || y.intentos - x.intentos)[0] ?? null;
  return { masReprobaciones, mayorPorcentaje, minimo };
}

/** La brecha general de un período: lo esperado y lo observado de TODOS los ramos (no solo los listados), y si el modelo subestima la reprobación. `null` sin inscripciones. */
export function brechaGeneral(t: HistEsperadoTotal | null | undefined): { pctObservado: number; pctEsperado: number; intentos: number; subestima: boolean } | null {
  if (!t || t.intentos <= 0) return null;
  return { pctObservado: t.observados / t.intentos, pctEsperado: t.esperados / t.intentos, intentos: t.intentos, subestima: t.observados > t.esperados };
}


/** Por qué Neural y SIES difieren en la retención del 1.er año, con las partes del propio cuadre: los ingresos que Neural cuenta de más (reingresos a otra carrera de la UCN y otras
 *  diferencias de registro) y cuántos de ellos siguieron matriculados. `null` sin cifra oficial o si Neural no cuenta más ingresos que SIES. Sin las partes, solo dice que las definiciones difieren. */
export function explicacionBrecha(c: HistCuadre | null | undefined): string | null {
  const o = c?.oficial, n = c?.neural;
  if (!c || !o || !n || o.denominador == null || n.denominador == null || n.denominador <= o.denominador) return null;
  const T = TX.secciones.cuadre.brecha;
  const mas = n.denominador - o.denominador;
  const parte = (concepto: string) => Math.abs((c.diferencia ?? []).find((d) => d.concepto === concepto)?.n ?? 0);
  const rein = parte("reingreso_otra_carrera");
  const otras = parte("otra_diferencia");
  const extraNum = (n.numerador ?? 0) - (o.numerador ?? 0);
  const siguieron = o.numerador != null && n.numerador != null && extraNum >= 0 && extraNum <= mas
    ? ` ${llenar(T.siguieron, { a: entero(extraNum), n: entero(mas), pct: pct(extraNum / mas) })}` : "";
  const cuerpo = rein > 0
    ? llenar(T.partes, { mas: entero(mas), rein: entero(rein), otras: entero(otras) })
    : llenar(T.sinPartes, { mas: entero(mas) });
  return `${cuerpo}${siguieron}`;
}

/** Lo que se informa junto a la cifra de eliminados académicos de un año, sin entrar en su porcentaje: cuántos de ellos volvieron a matricularse el año siguiente, los
 *  cierres administrativos (no inscribe, egresado sin titularse) y las personas con otra causa. Cada línea solo aparece si hay dato (nunca un 0 inventado). */
export function lineasAparteAnio(f: HistEliminadoAnio): string[] {
  const t = TX.eliminados;
  const lineas: string[] = [];
  if (f.volvieron != null && f.eliminados > 0) {
    lineas.push(llenar(t.volvieron, { n: entero(f.volvieron), pct: pct(f.volvieron / f.eliminados, 1), siguiente: String(f.anio + 1) }));
  }
  if ((f.administrativos ?? 0) > 0) lineas.push(llenar(t.aparte, { n: entero(f.administrativos), anio: String(f.anio) }));
  if ((f.otras ?? 0) > 0) lineas.push(llenar(t.aparteOtras, { n: entero(f.otras) }));
  return lineas;
}
