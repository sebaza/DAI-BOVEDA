// Pestaña «Cohortes»: ayudantes puros del gráfico «Pasó / se espera», su resumen en palabras y el panel de reprobación por tipo de ramo (sin React ni DOM).
// Todo sale de cifras que el servidor ya trae (`generaciones`, la proyección y la distribución de plazos de egreso); aquí solo se ponen en una misma base.
// Reglas fijas: lo habitual es la mediana de las generaciones CERRADAS del programa (mínimo 3, si no no hay marca) y «similar» es una diferencia de hasta
// `UMBRAL_SIMILAR` (2 puntos porcentuales). Nunca hay cifras por estudiante.
import type { HistGeneracionFila, HistHabitualALaFecha, HistTiempo, HistoricoVista, ProyeccionVista } from "./neural";
import { PASO_ESPERA_TEXTOS as TX, llenar, periodoLegible } from "./neuralLenguaSimple";

/** Diferencia (en proporción, 0,02 = 2 puntos porcentuales) hasta la cual algo se dice «similar» a lo habitual. */
export const UMBRAL_SIMILAR = 0.02;
/** Generaciones cerradas que hacen falta para decir qué es «lo habitual» de un programa. */
export const MIN_CERRADAS = 3;
/** Un grupo con menos inscripciones evaluadas que esto lleva la marca «pocos casos». */
export const MIN_EVALUADAS = 10;
/** Semestres regulares que forman el primer año. */
export const SEMESTRES_PRIMER_ANIO = 2;

const coma = (v: number, dec = 1) => v.toLocaleString("es-CL", { minimumFractionDigits: dec, maximumFractionDigits: dec });
const ent = (v: number) => Math.round(v).toLocaleString("es-CL");
const pc = (v: number) => `${coma(v * 100)} %`;
const acotar = (v: number) => Math.max(0, Math.min(1, v));
const redondear = (v: number) => Math.round(v * 1e9) / 1e9;

export function mediana(valores: readonly number[]): number {
  const s = [...valores].sort((a, b) => a - b);
  const m = Math.floor(s.length / 2);
  return s.length % 2 === 1 ? s[m] : (s[m - 1] + s[m]) / 2;
}

/** La mediana de las cifras de las generaciones cerradas; `null` con menos de `MIN_CERRADAS` cifras (sin marca). */
export function valorHabitual(valores: readonly (number | null | undefined)[]): number | null {
  const ok = valores.filter((v): v is number => v != null && Number.isFinite(v));
  return ok.length >= MIN_CERRADAS ? redondear(mediana(ok)) : null;
}

export type Comparacion = "mas" | "similar" | "menos";

/** «Más», «similar» o «menos» que lo habitual; «similar» es una diferencia de hasta `UMBRAL_SIMILAR`. */
export function clasificar(valor: number, habitual: number | null): Comparacion | null {
  if (habitual == null) return null;
  const d = valor - habitual;
  return Math.abs(d) <= UMBRAL_SIMILAR + 1e-9 ? "similar" : d > 0 ? "mas" : "menos";
}

export type IdFila = "t1" | "t1_espera" | "t2" | "t3_horizonte" | "t3_hasta" | "t3_nominal" | "t3_mas2" | "t4" | "t5" | "t5_espera";
/** `lo` y `hi` son `null` cuando algún grupo proyectado no tiene un rango validado: queda solo el punto. */
export interface RangoEsperado { lo: number | null; hi: number | null; punto: number }

/** Una fila del gráfico, todo en proporción de su base (0 a 1). */
export interface FilaPaso {
  id: IdFila;
  etiqueta: string;
  /** «ingresos» o «inscripciones de ramos»: cada porcentaje dice de qué sale. */
  baseTexto: string;
  base: number;
  observado: number | null;
  /** Numerador del observado (personas o inscripciones). */
  observadoN: number | null;
  esperado: RangoEsperado | null;
  /** Lo esperado por el modelo, en cantidad (valor más probable). */
  esperadoN: number | null;
  habitual: number | null;
  /** Cuántas generaciones cerradas respaldan lo habitual. */
  nCerradas: number;
  /** Si lo observado ya es la cifra final de la generación (se puede comparar con lo habitual). */
  observadoCompleto: boolean;
  /** Si lo esperado se puede comparar con lo habitual (la eliminación se proyecta solo para una ventana corta). */
  esperadoComparable: boolean;
  /** Aclaración que se repite en el tooltip y en la tabla. */
  nota: string | null;
  /** Nombre dentro de las frases del resumen cuando no es el de `TX.corto[id]` (p. ej. la reprobación de solo el 1.er semestre). */
  corto: string | null;
  /** Fila que todavía no puede haber ocurrido: faltan tantos semestres de seguimiento. No lleva cifra ni se compara con lo habitual. */
  aunNo: { faltan: number } | null;
  /** Si lo habitual se midió al mismo número de semestres desde el ingreso que lleva la generación en curso, cuántos son; nulo si es la cifra de las cerradas completas. */
  habitualSemestres: number | null;
}

/** El primer año de la generación solo está observado en parte (un semestre): `periodo` es el último semestre contado, «1.er semestre 2026». */
export function parcialPrimerAnio(fila: HistGeneracionFila): { periodo: string } | null {
  const r = fila.reprobacion_primer_anio;
  if (!r || r.semestres_contados == null || r.semestres_contados >= SEMESTRES_PRIMER_ANIO || fila.reprobacion_primer_anio_motivo === "pandemia_parcial") return null;
  return { periodo: r.hasta ? periodoLegible(r.hasta) : TX.primerSemestre };
}

/** La generación que se muestra al abrir «Cohortes»: la más reciente que ya completó los dos semestres regulares de su primer año (no la que acaba de ingresar); si
 *  ninguna lo hizo, la más reciente. `opciones` va de la más reciente a la más antigua. */
export function generacionPorDefecto(opciones: readonly string[], filas: readonly HistGeneracionFila[] | undefined): string | null {
  const completa = opciones.find((o) => (filas ?? []).some((f) => String(f.cohorte) === o && f.semestres_observados >= SEMESTRES_PRIMER_ANIO));
  return completa ?? opciones[0] ?? null;
}

/** Por qué una generación no tiene proyección, con lo que dice el propio documento: la primera generación proyectada (`desde`). `null` si no hace falta decirlo. */
export function motivoSinProyeccion(fila: HistGeneracionFila, proy: ProyeccionVista | null): string | null {
  if (fila.estado !== "en_curso" || !proy?.disponible) return null;
  const cohortes = [proy.continuidad, proy.eliminacion, proy.egreso].flatMap((b) => (b?.por_cohorte ?? []).map((c) => Number(c.cohorte))).filter(Number.isFinite);
  if (cohortes.length === 0 || cohortes.includes(fila.cohorte)) return null;
  const desde = Math.min(...cohortes);
  return fila.cohorte < desde ? llenar(TX.motivoSinProyeccion, { desde: String(desde) }) : null;
}

/** «Lo habitual» de una fila escrito: con el punto de medición cuando es el de una generación en curso («en los primeros 3 semestres»). */
export function textoHabitual(f: FilaPaso, valor: string): string {
  if (f.habitualSemestres == null) return llenar(TX.basicasHabitual, { valor });
  return llenar(f.habitualSemestres === 1 ? TX.habitualPunto1 : TX.habitualPunto, { sem: String(f.habitualSemestres), valor });
}

/** Las generaciones cerradas con las que se compara, SIN la elegida: lo habitual no debe incluir a la que se está mirando. */
const cerradas = (filas: readonly HistGeneracionFila[], elegida: number) => filas.filter((f) => f.estado === "cerrada" && f.n > 0 && f.cohorte !== elegida);
const delaGen = <T extends { cohorte: number | string }>(xs: readonly T[] | null | undefined, c: number): T[] => (xs ?? []).filter((x) => String(x.cohorte) === String(c));

/** Suma los grupos proyectados de una generación (cada corte es un grupo distinto de personas) sobre la base de sus ingresos. */
function sumarRango(grupos: readonly { esperados: number; lo: number | null; hi: number | null }[], yaOcurrido: number, base: number): { rango: RangoEsperado; n: number } | null {
  if (grupos.length === 0 || base <= 0) return null;
  const s = (k: "esperados" | "lo" | "hi") => grupos.reduce((a, g) => a + (g[k] as number), 0);
  const conRango = grupos.every((g) => g.lo != null && g.hi != null);
  return {
    rango: {
      lo: conRango ? redondear(acotar((yaOcurrido + s("lo")) / base)) : null, hi: conRango ? redondear(acotar((yaOcurrido + s("hi")) / base)) : null,
      punto: redondear(acotar((yaOcurrido + s("esperados")) / base)),
    },
    n: yaOcurrido + s("esperados"),
  };
}

/** Lo habitual de los hitos de egreso: la distribución de plazos del programa (generaciones cerradas), con sus propios conteos. */
function habitualHitos(tiempo: HistTiempo | null | undefined, cerr: number): { nominal: number | null; mas2: number | null } {
  const filas = tiempo?.filas ?? [];
  const n = filas.reduce((a, f) => a + (f.n ?? 0), 0);
  if (cerr < MIN_CERRADAS || n <= 0) return { nominal: null, mas2: null };
  const cuenta = (f: HistTiempo["filas"][number], k: "a_tiempo" | "mas_1" | "mas_2", p: "pct_a_tiempo" | "pct_mas_1" | "pct_mas_2") => f[k] ?? (f[p] != null ? f[p]! * f.n : 0);
  const a = filas.reduce((s, f) => s + cuenta(f, "a_tiempo", "pct_a_tiempo"), 0);
  const m1 = filas.reduce((s, f) => s + cuenta(f, "mas_1", "pct_mas_1"), 0);
  const m2 = filas.reduce((s, f) => s + cuenta(f, "mas_2", "pct_mas_2"), 0);
  return { nominal: redondear(a / n), mas2: redondear((a + m1 + m2) / n) };
}

/** Las filas del gráfico de una generación: observado, esperado (solo donde hay proyección) y lo habitual, todos sobre la misma base. */
export function filasPaso(fila: HistGeneracionFila, todas: readonly HistGeneracionFila[], proy: ProyeccionVista | null, tiempo: HistTiempo | null | undefined, anios = "7"): FilaPaso[] {
  const cerr = cerradas(todas, fila.cohorte);
  const n = fila.n;
  const r = fila.resultado;
  const ing = TX.baseIngresos;
  const final = fila.estado === "cerrada";
  const habitualDe = (f: (x: HistGeneracionFila) => number | null | undefined) => valorHabitual(cerr.map(f));
  const conteoCerr = (f: (x: HistGeneracionFila) => number | null | undefined) => cerr.filter((x) => f(x) != null).length;
  const base = (id: IdFila, etiqueta: string, p: Partial<FilaPaso>): FilaPaso => ({
    id, etiqueta, baseTexto: ing, base: n, observado: null, observadoN: null, esperado: null, esperadoN: null, habitual: null, nCerradas: 0,
    observadoCompleto: final, esperadoComparable: true, nota: null, corto: null, aunNo: null, habitualSemestres: null, ...p,
  });
  // a generation in progress is compared at the SAME number of semesters since entry (computed with the closed generations), never with their full horizon
  const hf: HistHabitualALaFecha | null = final ? null : fila.habitual_a_la_fecha ?? null;
  const aFecha = (k: "egresados" | "cambio_programa" | "dejaron_ucn" | "eliminados"): Partial<FilaPaso> => (final
    ? { habitual: habitualDe((x) => de(x.resultado[k], x.n)), nCerradas: cerr.length, observadoCompleto: true }
    : { habitual: hf?.[k] ?? null, nCerradas: hf?.n_cerradas ?? 0, observadoCompleto: true, habitualSemestres: hf?.[k] != null ? hf.semestres : null });
  const de = (a: number | null | undefined, b: number) => (a == null || b <= 0 ? null : redondear(a / b));
  const filas: FilaPaso[] = [];

  // T1: seguir matriculado el año siguiente
  const sig = fila.siguieron_2do_anio;
  const t1 = proy?.disponible ? sumarRango(delaGen(proy.continuidad?.por_cohorte, fila.cohorte), 0, n) : null;
  // lo observado (siguió al 2.º año) y lo esperado (sigue matriculado en OTRO período) son hechos distintos: dos filas, cada una con su período, y no se comparan entre sí
  filas.push(base("t1", TX.filas.t1, {
    observado: sig ? de(sig.numerador, sig.denominador) : null, observadoN: sig?.numerador ?? null, base: sig?.denominador ?? n, observadoCompleto: true,
    habitual: habitualDe((x) => (x.siguieron_2do_anio ? de(x.siguieron_2do_anio.numerador, x.siguieron_2do_anio.denominador) : null)),
    nCerradas: conteoCerr((x) => x.siguieron_2do_anio?.numerador),
  }));
  if (t1) {
    const horizontes = delaGen(proy?.continuidad?.por_cohorte, fila.cohorte).flatMap((g) => (g.horizonte ? [g.horizonte] : [])).sort();
    filas.push(base("t1_espera", horizontes.length ? llenar(TX.filas.t1Espera, { periodo: periodoLegible(horizontes[0]) }) : TX.filas.t1EsperaSinPeriodo, {
      esperado: t1.rango, esperadoN: t1.n, esperadoComparable: false, nota: TX.notaOtroPeriodo,
    }));
  }

  // T2: reprobación de ramos del primer año (la base son inscripciones de ramos)
  const rep = fila.reprobacion_primer_anio;
  const parcial = parcialPrimerAnio(fila);
  // a first year observed only in part is compared with the FIRST semester of the closed generations, never with their full year
  const reprDe = (x: HistGeneracionFila) => (parcial ? x.reprobacion_primer_semestre : x.reprobacion_primer_anio);
  filas.push(base("t2", parcial ? llenar(TX.filas.t2Parcial, { periodo: parcial.periodo }) : TX.filas.t2, {
    baseTexto: TX.baseInscripciones, base: rep?.evaluados ?? 0, observado: rep ? de(rep.reprobados, rep.evaluados) : null, observadoN: rep?.reprobados ?? null, observadoCompleto: true,
    habitual: habitualDe((x) => { const r = reprDe(x); return r ? de(r.reprobados, r.evaluados) : null; }),
    nCerradas: conteoCerr((x) => reprDe(x)?.reprobados),
    corto: parcial ? TX.cortoT2Parcial : null, nota: parcial ? llenar(TX.notaT2Parcial, { periodo: parcial.periodo }) : null,
  }));

  // T3: egreso. Con proyección, los dos hitos con (ya egresados + esperados entre los vigentes) / ingresos; sin ella, el egreso del seguimiento.
  const egr = de(r.egresados, n);
  const gruposEgreso = proy?.disponible ? delaGen(proy.egreso?.por_cohorte, fila.cohorte) : [];
  const hito = (h: "nominal" | "nominal_mas_2") => sumarRango(gruposEgreso.flatMap((g) => (g[h] ? [g[h]!] : [])), r.egresados, n);
  const nom = hito("nominal");
  const mas2 = hito("nominal_mas_2");
  const hab = habitualHitos(tiempo, cerr.length);
  const horizonteSem = Math.round(Number(anios) * 2);
  if (nom || mas2) {
    filas.push(base("t3_hasta", TX.filas.t3Hasta, { observado: egr, observadoN: r.egresados, ...aFecha("egresados") }));
    filas.push(base("t3_nominal", TX.filas.t3Nominal, { esperado: nom?.rango ?? null, esperadoN: nom?.n ?? null, habitual: hab.nominal, nCerradas: cerr.length, nota: TX.notaEgresoHito }));
    filas.push(base("t3_mas2", TX.filas.t3Mas2, { esperado: mas2?.rango ?? null, esperadoN: mas2?.n ?? null, habitual: hab.mas2, nCerradas: cerr.length, nota: TX.notaEgresoHito }));
  } else if (final) {
    filas.push(base("t3_horizonte", llenar(TX.filas.t3Horizonte, { anios }), {
      observado: egr, observadoN: r.egresados, habitual: habitualDe((x) => de(x.resultado.egresados, x.n)), nCerradas: cerr.length,
    }));
  } else {
    // in progress and without a projection: what has happened so far, and the horizon row that cannot be known yet (no 0 % without a figure)
    filas.push(base("t3_hasta", TX.filas.t3Hasta, { observado: egr, observadoN: r.egresados, ...aFecha("egresados") }));
    const faltan = Math.max(1, horizonteSem - fila.semestres_observados);
    filas.push(base("t3_horizonte", llenar(TX.filas.t3Horizonte, { anios }), { aunNo: { faltan }, observadoCompleto: false }));
  }

  // T4: cambio de carrera o sede (solo observado)
  filas.push(base("t4", TX.filas.t4, { observado: de(r.cambio_programa, n), observadoN: r.cambio_programa, ...aFecha("cambio_programa") }));

  // T5: eliminación; lo esperado cubre solo una ventana corta, así que no se compara con lo habitual
  const elim = proy?.disponible ? sumarRango(delaGen(proy.eliminacion?.por_cohorte, fila.cohorte), r.eliminados, n) : null;
  filas.push(base("t5", final ? TX.filas.t5 : TX.filas.t5Hasta, {
    observado: de(r.eliminados, n), observadoN: r.eliminados, ...aFecha("eliminados"),
  }));
  if (elim) {
    const horizontes = delaGen(proy?.eliminacion?.por_cohorte, fila.cohorte).flatMap((g) => (g.horizonte ? [g.horizonte] : [])).sort();
    filas.push(base("t5_espera", horizontes.length ? llenar(TX.filas.t5Espera, { periodo: periodoLegible(horizontes[horizontes.length - 1]) }) : TX.filas.t5EsperaSinPeriodo, {
      esperado: elim.rango, esperadoN: elim.n, esperadoComparable: false, nota: TX.notaEliminacion,
    }));
  }
  return filas.filter((f) => f.observado != null || f.esperado != null || f.aunNo != null);
}

/** Una fila proyectada solo es «más» o «menos» que lo habitual si lo habitual queda FUERA de su rango; dentro (o sin rango) no se distingue. */
type ComparacionFila = Comparacion | "indistinto";

/** Una fila se compara con lo habitual por lo esperado (si lo hay y es comparable) o por lo observado cuando ya es la cifra final. */
function valorComparable(f: FilaPaso): { valor: number; esperado: boolean } | null {
  if (f.esperado && f.esperadoComparable) return { valor: f.esperado.punto, esperado: true };
  if (f.observado != null && f.observadoCompleto) return { valor: f.observado, esperado: false };
  return null;
}

/** Lo que ya pasó con una generación en curso: personas que dejaron, cambiaron o fueron eliminadas, de sus ingresos (nunca la parte «sin cierre»). */
export function titularEnCurso(f: HistGeneracionFila): string {
  const r = f.resultado;
  const p = (a: number) => (f.n > 0 ? pc(a / f.n) : "—");
  return llenar(TX.titularEnCurso, {
    n: ent(f.n), dejaron: ent(r.dejaron_ucn), pDejaron: p(r.dejaron_ucn), cambiaron: ent(r.cambio_programa), pCambiaron: p(r.cambio_programa),
    eliminados: ent(r.eliminados), pEliminados: p(r.eliminados),
  });
}

const minuscula = (t: string): string => t.charAt(0).toLowerCase() + t.slice(1);

/** «88 % (entre 83 y 92)»: el valor más probable y el rango esperado de una fila, en puntos porcentuales enteros; `null` sin lo esperado. */
export function textoEsperado(f: FilaPaso): string | null {
  if (!f.esperado) return null;
  const e = (v: number) => Math.round(v * 100).toLocaleString("es-CL");
  if (f.esperado.lo == null || f.esperado.hi == null) return `${e(f.esperado.punto)} % (${TX.sinRango})`;
  return `${e(f.esperado.punto)} % (entre ${e(f.esperado.lo)} y ${e(f.esperado.hi)})`;
}

/** Posición de lo dibujado en la pista de una fila, en % del ancho (0 a 100): barra, rango esperado, punto más probable y marca de lo habitual. */
export function geometriaFila(f: FilaPaso): { barra: number | null; rango: { desde: number; ancho: number } | null; punto: number | null; habitual: number | null } {
  const p = (v: number) => Math.max(0, Math.min(1, v)) * 100;
  return {
    barra: f.observado == null ? null : p(f.observado),
    rango: f.esperado && f.esperado.lo != null && f.esperado.hi != null ? { desde: p(f.esperado.lo), ancho: Math.max(0.8, p(f.esperado.hi) - p(f.esperado.lo)) } : null,
    punto: f.esperado ? p(f.esperado.punto) : null,
    habitual: f.habitual == null ? null : p(f.habitual),
  };
}

/** El resumen, en a lo más 3 frases cortas y con reglas fijas sobre las mismas cifras del gráfico: la primera nombra las (a lo más) dos filas que más se apartan de lo
 *  habitual (más allá de `UMBRAL_SIMILAR`), con las dos cifras; la segunda, si hace falta, agrupa en una cláusula las filas similares o sin referencia. Lo ya ocurrido de una
 *  generación en curso va aparte, en `titularEnCurso`. */
export function resumenGeneracion(f: HistGeneracionFila, filas: readonly FilaPaso[]): string[] {
  const comparadas = filas.flatMap((x) => {
    const v = valorComparable(x);
    let c: ComparacionFila | null = v && x.habitual != null ? clasificar(v.valor, x.habitual) : null;
    if (c && v?.esperado && x.esperado && x.habitual != null && (x.esperado.lo == null || x.esperado.hi == null || (x.esperado.lo <= x.habitual && x.habitual <= x.esperado.hi))) c = "indistinto";
    return v && c && x.habitual != null ? [{ cmp: c, id: x.id, nombre: x.corto ?? TX.corto[x.id], valor: v.valor, habitual: x.habitual, esperado: v.esperado }] : [];
  });
  const sinProyeccion = f.estado === "en_curso" && !filas.some((x) => x.esperado);
  if (comparadas.length === 0) return [TX.sinHabitual, ...(sinProyeccion ? [TX.sinProyeccion] : [])];
  const dif = comparadas.filter((x) => x.cmp !== "similar" && x.cmp !== "indistinto").sort((a, b) => Math.abs(b.valor - b.habitual) - Math.abs(a.valor - a.habitual)).slice(0, 2);
  const frase = (x: (typeof dif)[number]) => {
    const cmp = TX.comparacion[x.cmp as "mas" | "menos"];
    const plazo = x.esperado ? TX.esperadoPlazo[x.id] : undefined;
    return plazo
      ? llenar(TX.diferenciaEsperado, { cmp, plazo, valor: pc(x.valor), habitual: pc(x.habitual) })
      : llenar(TX.diferencia, { nombre: x.nombre, esperado: x.esperado ? TX.sufijoEsperado : "", cmp, valor: pc(x.valor), habitual: pc(x.habitual) });
  };
  const frases: string[] = [];
  if (dif.length > 0) frases.push(`${dif.map(frase).join("; ")}.`);
  const nombre = (x: { nombre: string; esperado: boolean }) => minuscula(x.nombre) + (x.esperado ? TX.sufijoEsperado : "");
  const similares = comparadas.filter((x) => x.cmp === "similar").map(nombre);
  const indistintas = comparadas.filter((x) => x.cmp === "indistinto").map(nombre);
  const sinRef = filas.filter((x) => x.habitual == null && valorComparable(x) != null).map((x) => minuscula(x.corto ?? TX.corto[x.id]));
  const clausulas = [...(similares.length ? [llenar(TX.similaresClausula, { filas: similares.join(", ") })] : []),
    ...(indistintas.length ? [llenar(TX.indistintoClausula, { filas: indistintas.join(", ") })] : []), ...(sinRef.length ? [llenar(TX.sinReferenciaClausula, { filas: sinRef.join(", ") })] : [])];
  if (clausulas.length) {
    const t = clausulas.join("; ");
    frases.push(`${t.charAt(0).toUpperCase()}${t.slice(1)}.`);   // its own sentence: starts with a capital
  }
  if (frases.length < 3 && sinProyeccion) frases.push(TX.sinProyeccion);
  return frases;
}

// ---------------------------------------------------------------------------
// Ciencias básicas del primer año
// ---------------------------------------------------------------------------
export type FamiliaId = "mat" | "fis" | "qui";
export interface FamiliaBasica {
  id: FamiliaId; nombre: string; reprobados: number; evaluados: number; pct: number; habitual: number | null; nCerradas: number; pocosCasos: boolean;
}
const FAMILIAS: readonly FamiliaId[] = ["mat", "fis", "qui"];

/** La reprobación del primer año en matemática, física y química: la de la generación frente a la mediana de las cerradas. `null` (el panel no se dibuja) sin dato. */
export function familiasBasicas(fila: HistGeneracionFila, todas: readonly HistGeneracionFila[]): FamiliaBasica[] | null {
  const dato = fila.ramos_basicos_primer_anio;
  if (!dato) return null;
  const parcial = parcialPrimerAnio(fila) != null;       // a first year seen in part is compared with the first semester of the closed generations
  const cerr = cerradas(todas, fila.cohorte);
  const filas = FAMILIAS.flatMap((id) => {
    const v = dato[id];
    if (!v || v.evaluados <= 0) return [];
    const serie = cerr.flatMap((x) => {
      const w = (parcial ? x.ramos_basicos_primer_semestre : x.ramos_basicos_primer_anio)?.[id];
      return w && w.evaluados > 0 ? [redondear(w.reprobados / w.evaluados)] : [];
    });
    return [{
      id, nombre: TX.familias[id], reprobados: v.reprobados, evaluados: v.evaluados, pct: redondear(v.reprobados / v.evaluados),
      habitual: valorHabitual(serie), nCerradas: serie.length, pocosCasos: v.evaluados < MIN_EVALUADAS,
    }];
  });
  return filas.length > 0 ? filas : null;
}

// ---------------------------------------------------------------------------
// Reprobación del primer año por tipo de ramo respecto de la carrera
// ---------------------------------------------------------------------------
export type TipoId = "profesional" | "basicas" | "general" | "otras";
const TIPOS: readonly TipoId[] = ["profesional", "basicas", "general", "otras"];
export interface TipoRamo {
  id: TipoId; nombre: string;
  /** Con 0 inscripciones evaluadas la fila se dibuja sin cifra (`pct` nulo). */
  reprobados: number; evaluados: number; pct: number | null; habitual: number | null; nCerradas: number; pocosCasos: boolean;
  /** Solo en «Ciencias básicas»: la apertura en matemática, física y química (vacía en los demás tipos o sin ese dato). */
  familias: SubFilaBasica[];
}
/** Una fila de la apertura de ciencias básicas: una disciplina o «otros» (lo que las tres no cubren, p. ej. estadística en Ciencias Básicas). */
export type SubFilaBasica = Omit<FamiliaBasica, "id"> & { id: FamiliaId | "otros" };

/** Los cuatro tipos de ramo del primer año de la generación frente a lo habitual (mediana de las cerradas del programa sin la elegida, mínimo 3). `null` (el panel
 *  no se dibuja) si el dato no existe o ningún tipo tuvo inscripciones evaluadas. */
export function ramosPorTipo(fila: HistGeneracionFila, todas: readonly HistGeneracionFila[]): TipoRamo[] | null {
  const dato = fila.ramos_por_tipo_primer_anio;
  if (!dato || TIPOS.every((id) => !dato[id] || dato[id]!.evaluados <= 0)) return null;
  const cerr = cerradas(todas, fila.cohorte);
  const parcial = parcialPrimerAnio(fila) != null;
  const disciplinas: SubFilaBasica[] = familiasBasicas(fila, todas) ?? [];
  return TIPOS.map((id) => {
    const v = dato[id];
    const hay = !!v && v.evaluados > 0;
    const resto = id === "basicas" && hay && disciplinas.length > 0
      ? { reprobados: v!.reprobados - disciplinas.reduce((a, x) => a + x.reprobados, 0), evaluados: v!.evaluados - disciplinas.reduce((a, x) => a + x.evaluados, 0) } : null;
    const familias: SubFilaBasica[] = resto && resto.evaluados > 0 && resto.reprobados >= 0
      ? [...disciplinas, { id: "otros", nombre: TX.otrosBasicas, reprobados: resto.reprobados, evaluados: resto.evaluados, pct: redondear(resto.reprobados / resto.evaluados),
        habitual: null, nCerradas: 0, pocosCasos: resto.evaluados < MIN_EVALUADAS }]
      : disciplinas;
    const serie = cerr.flatMap((x) => {
      const w = (parcial ? x.ramos_por_tipo_primer_semestre : x.ramos_por_tipo_primer_anio)?.[id];
      return w && w.evaluados > 0 ? [redondear(w.reprobados / w.evaluados)] : [];
    });
    return {
      id, nombre: TX.tipos[id], reprobados: hay ? v!.reprobados : 0, evaluados: hay ? v!.evaluados : 0, pct: hay ? redondear(v!.reprobados / v!.evaluados) : null,
      habitual: hay ? valorHabitual(serie) : null, nCerradas: serie.length, pocosCasos: hay && v!.evaluados < MIN_EVALUADAS,
      familias: id === "basicas" ? familias : [],
    };
  });
}

export interface DepartamentoTipo {
  grupo: TipoId; grupoNombre: string; codDepto: string | null; nombre: string; reprobados: number; evaluados: number; pct: number;
}

/** Los departamentos de cada tipo con su nombre real, en el orden que trae el servidor (por tipo y de mayor a menor número de inscripciones; «Otros departamentos» al cierre). */
export function departamentosPorTipo(fila: HistGeneracionFila): DepartamentoTipo[] {
  return (fila.ramos_por_tipo_primer_anio?.departamentos ?? []).filter((d) => d.evaluados > 0).map((d) => ({
    grupo: d.grupo, grupoNombre: TX.tipos[d.grupo], codDepto: d.cod_depto, nombre: d.nombre, reprobados: d.reprobados, evaluados: d.evaluados,
    pct: redondear(d.reprobados / d.evaluados),
  }));
}

/** La parte de `HistoricoVista` que usa el panel de la generación (para tipar a quien lo arma). */
export type DatosGeneraciones = NonNullable<HistoricoVista["generaciones"]>;

/** «Aún no se puede saber (faltan N semestres)»: lo que se dice de una fila que todavía no puede haber ocurrido. */
export function textoAunNo(faltan: number): string {
  return faltan === 1 ? TX.aunNo1 : llenar(TX.aunNo, { faltan: String(faltan) });
}
