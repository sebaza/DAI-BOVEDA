// Vista «Campus» de DAI Quantum (D143), parte pura: qué edificios del modelo 3D corresponden a cada unidad académica (sede + facultad), valores por año,
// alto de las columnas y color según el cambio. Sin DOM ni three.js, para poder probarla.
import type { ResultadoCampus, UnidadCampus } from "./quantum";

export const SEDES_CAMPUS = ["Antofagasta", "Coquimbo"] as const;
export type SedeCampus = (typeof SEDES_CAMPUS)[number];
/** `margen`: ingreso por arancel y costo directo de docencia, lado a lado; su valor es la resta. */
export type MedidaCampus = "alumnos" | "ingresos" | "margen";
/** Lo que trae el resultado por unidad y carrera. */
type SerieCampus = "alumnos" | "ingresos" | "costos" | "investigacion";

/** `ancla`: edificio sobre el que se apoya la columna; `edificios`: los que se destacan (ids de OpenStreetMap, los de `extras.osm` del modelo). */
export interface UbicacionUnidad { corto: string; ancla: string; edificios: readonly string[]; referencial?: boolean }

/**
 * Unidad -> edificios. Sale de los nombres de los edificios en OpenStreetMap, no de un registro de uso de espacios. `referencial`: la unidad no tiene un edificio
 * con su nombre (Ciencias se ubica en departamentos; Educación Coquimbo, junto a las salas de clases, sin destacar ese edificio). La DAI debe confirmarlas.
 * Los institutos de Ciencias Religiosas no tienen columna: casi no tienen estudiantes de pregrado y solo aparecen en la tabla.
 */
export const UBICACIONES: Readonly<Record<string, UbicacionUnidad>> = {
  "Antofagasta|Escuela de Arquitectura": { corto: "Arquitectura", ancla: "way/112710554", edificios: ["way/112710554", "way/112710526", "way/310306631"] },
  "Antofagasta|Facultad de Ciencias": { corto: "Ciencias", ancla: "way/112710523", edificios: ["way/112710523", "way/112710556", "way/180067160"], referencial: true },
  "Antofagasta|Facultad de Ciencias Jurídicas": { corto: "Derecho", ancla: "way/183042359", edificios: ["way/183042359"] },
  "Antofagasta|Facultad de Ciencias de Ingeniería y Construcción": { corto: "Ing. y Construcción", ancla: "way/309970695", edificios: ["way/309970695", "way/112710574"] },
  "Antofagasta|Facultad de Economía y Administración": { corto: "Economía", ancla: "way/183042360", edificios: ["way/183042360", "way/183042363"] },
  "Antofagasta|Facultad de Educación": { corto: "Educación", ancla: "way/1337564107", edificios: ["way/1337564107"] },
  "Antofagasta|Facultad de Humanidades": { corto: "Humanidades", ancla: "way/183042364", edificios: ["way/183042364", "way/183042355", "way/183042361"] },
  "Antofagasta|Facultad de Ingeniería y Ciencias Geológicas": {
    corto: "Ing. y Cs. Geológicas", ancla: "way/112710550",
    edificios: ["way/112710550", "way/212785487", "way/310306622", "way/496531983", "way/1340326653", "way/1340326656"],
  },
  "Coquimbo|Escuela de Ciencias Empresariales": { corto: "Cs. Empresariales", ancla: "way/371485424", edificios: ["way/371485424"] },
  "Coquimbo|Escuela de Educación Coquimbo": { corto: "Educación", ancla: "way/371485432", edificios: [], referencial: true },
  "Coquimbo|Escuela de Ingeniería": { corto: "Ingeniería", ancla: "relation/9565610", edificios: ["relation/9565610"] },
  "Coquimbo|Facultad de Ciencias Jurídicas": { corto: "Derecho", ancla: "way/372503370", edificios: ["way/372503370"] },
  "Coquimbo|Facultad de Ciencias del Mar": { corto: "Cs. del Mar", ancla: "way/371258224", edificios: ["way/371258224"] },
  "Coquimbo|Facultad de Medicina": { corto: "Medicina", ancla: "relation/9556879", edificios: ["relation/9556879"] },
};

type Identidad = Pick<UnidadCampus, "sede" | "facultad">;
/** La misma facultad existe en las dos sedes (Ciencias Jurídicas): la unidad es siempre el par. */
export const claveUnidad = (u: Identidad): string => `${u.sede}|${u.facultad}`;
export const ubicacionDe = (u: Identidad): UbicacionUnidad | null => UBICACIONES[claveUnidad(u)] ?? null;
export const nombreCorto = (u: Identidad): string => ubicacionDe(u)?.corto ?? u.facultad;

// ---- Valores ----
export interface ValorCampus { base: number; escenario: number; diferencia: number; pct: number | null }
type Series = Pick<UnidadCampus, "matricula_base" | "matricula_escenario" | "ingreso_base" | "ingreso_escenario" | "costo_base" | "costo_escenario" | "investigacion_base" | "investigacion_escenario">;

const seriesDe = (s: Series, serie: SerieCampus): readonly [readonly number[], readonly number[]] | null => {
  const [b, e] = {
    alumnos: [s.matricula_base, s.matricula_escenario], ingresos: [s.ingreso_base, s.ingreso_escenario],
    costos: [s.costo_base, s.costo_escenario], investigacion: [s.investigacion_base, s.investigacion_escenario],
  }[serie];
  return b && e ? [b, e] : null;
};
const comparar = (base: number, escenario: number): ValorCampus => ({ base, escenario, diferencia: escenario - base, pct: base > 0 ? ((escenario - base) / base) * 100 : null });

/** Valor de una unidad o carrera en el año de posición `i`; `null` si no hay datos de esa serie o de ese año. */
export function valorEn(s: Series, serie: SerieCampus, i: number): ValorCampus | null {
  const par = seriesDe(s, serie);
  if (!par || par[0][i] === undefined || par[1][i] === undefined) return null;
  return comparar(par[0][i], par[1][i]);
}

const sumar = (valores: readonly ValorCampus[]): ValorCampus => comparar(valores.reduce((a, v) => a + v.base, 0), valores.reduce((a, v) => a + v.escenario, 0));
/** Una sede o varias: el total de las dos se pide con `SEDES_CAMPUS`. */
const unidadesDe = (campus: ResultadoCampus, sedes: string | readonly string[]): UnidadCampus[] => campus.unidades.filter((u) => [sedes].flat().includes(u.sede));
export function totalSede(campus: ResultadoCampus, sedes: string | readonly string[], serie: SerieCampus, i: number): ValorCampus | null {
  const valores = unidadesDe(campus, sedes).map((u) => valorEn(u, serie, i)).filter((v) => v !== null);
  return valores.length === 0 ? null : sumar(valores);
}

export const tieneIngresos = (campus: ResultadoCampus): boolean => campus.unidades.some((u) => seriesDe(u, "ingresos") !== null);

// ---- Ingreso, costo directo y margen ----
/**
 * `margen.pct` siempre es `null`: un porcentaje sobre un margen pequeño o negativo no dice nada. `investigacion` solo viene al verla aparte: entonces
 * `costo` y `margen` ya no la incluyen.
 */
export interface MargenCampus { ingreso: ValorCampus; costo: ValorCampus; investigacion: ValorCampus | null; margen: ValorCampus }
const restar = (ingreso: ValorCampus, costo: ValorCampus, investigacion: ValorCampus | null): MargenCampus => ({
  ingreso, costo, investigacion, margen: { ...comparar(ingreso.base - costo.base, ingreso.escenario - costo.escenario), pct: null },
});

/** Margen = ingreso por arancel facturado − costo directo de docencia; `null` si falta una serie o el año. La investigación es parte del costo: `aparte` la saca de él. */
export function margenEn(s: Series, i: number, aparte = false): MargenCampus | null {
  const ingreso = valorEn(s, "ingresos", i);
  const costo = valorEn(s, "costos", i);
  if (!ingreso || !costo) return null;
  if (!aparte) return restar(ingreso, costo, null);
  const inv = valorEn(s, "investigacion", i);
  return inv && restar(ingreso, comparar(costo.base - inv.base, costo.escenario - inv.escenario), inv);
}

/** Suma solo las unidades con las dos cifras: ingreso y costo cubren siempre las mismas unidades. */
export function totalMargen(campus: ResultadoCampus, sedes: string | readonly string[], i: number, aparte = false): MargenCampus | null {
  const valores = unidadesDe(campus, sedes).map((u) => margenEn(u, i, aparte)).filter((v) => v !== null);
  if (valores.length === 0) return null;
  return restar(sumar(valores.map((v) => v.ingreso)), sumar(valores.map((v) => v.costo)), aparte ? sumar(valores.map((v) => v.investigacion!)) : null);
}

export const tieneCostos = (campus: ResultadoCampus): boolean =>
  Boolean(campus.costos) && campus.unidades.some((u) => seriesDe(u, "ingresos") !== null && seriesDe(u, "costos") !== null);

/** Solo si todas las unidades con costo dicen cuánto es investigación: un documento antiguo no lo trae y eso es «desconocido», no cero. */
export const tieneInvestigacion = (campus: ResultadoCampus): boolean =>
  tieneCostos(campus) && campus.unidades.every((u) => seriesDe(u, "costos") === null || seriesDe(u, "investigacion") !== null);

/** De mayor a menor margen del escenario; lo que no tiene margen va al final. */
export const ordenarPorMargen = <T extends { margen: MargenCampus | null }>(filas: readonly T[]): T[] =>
  [...filas].sort((a, b) => (b.margen?.margen.escenario ?? -Infinity) - (a.margen?.margen.escenario ?? -Infinity) || 0);

/** Carreras sin costo propio (usan el costo por estudiante de su facultad): «Nombre (código)», o solo el código si no está en el resultado. */
export function carrerasSinCosto(campus: ResultadoCampus): string[] {
  const nombres = new Map(campus.unidades.flatMap((u) => u.carreras.map((c) => [c.codigo, c.nombre] as const)));
  return (campus.costos?.carreras_sin_datos ?? []).map((c) => (nombres.has(c) ? `${nombres.get(c)} (${c})` : c));
}

// ---- Columnas ----
/** Alto en metros del modelo de la columna más alta. */
export const ALTO_MAXIMO = 240;

/** Una sola escala por medida: el mayor valor de las dos sedes, todos los años, base y escenario. Así un alto significa lo mismo en toda la vista. Ingreso y costo la comparten. */
export function maximoEscala(campus: ResultadoCampus, medida: MedidaCampus): number {
  const series: readonly SerieCampus[] = medida === "margen" ? ["ingresos", "costos"] : [medida];
  return campus.unidades.flatMap((u) => series.map((s) => seriesDe(u, s))).reduce((m, par) => (par ? Math.max(m, ...par[0], ...par[1]) : m), 0);
}

export const altoColumna = (valor: number, maximo: number): number => (maximo > 0 ? (Math.max(0, valor) / maximo) * ALTO_MAXIMO : 0);

// ---- Color ----
/** Cambios menores que este porcentaje se ven neutros: son variaciones sin importancia práctica. */
export const BANDA_NEUTRA = 0.5;
/** Desde este porcentaje el color ya no se intensifica. */
export const CAMBIO_SATURA = 15;
export const COLOR_NEUTRO = "#c3c8cf";
export const COLOR_SUBE = "#3d8bd4";
export const COLOR_BAJA = "#d9601f";
/** Las dos columnas de «Ingreso y costo»: la identidad la da el color, no el cambio. */
export const COLOR_INGRESO = COLOR_SUBE;
export const COLOR_COSTO = "#d98b45";
/** Amarillo claro: se separa del cobre y del naranja por luminosidad, no solo por tono. */
export const COLOR_INVESTIGACION = "#f2dc74";

const canales = (hex: string): number[] => [1, 3, 5].map((k) => parseInt(hex.slice(k, k + 2), 16));
const mezclar = (a: string, b: string, t: number): string => {
  const [x, y] = [canales(a), canales(b)];
  return `#${x.map((v, k) => Math.round(v + (y[k] - v) * t).toString(16).padStart(2, "0")).join("")}`;
};

/** Azul si la unidad gana frente a la base, naranja si pierde, gris claro si casi no cambia. El par azul-naranja se distingue con daltonismo. */
export function colorCambio(v: Pick<ValorCampus, "diferencia" | "pct">): string {
  const extremo = v.diferencia > 0 ? COLOR_SUBE : COLOR_BAJA;
  if (v.pct === null) return v.diferencia === 0 ? COLOR_NEUTRO : extremo;
  const p = Math.abs(v.pct);
  if (p < BANDA_NEUTRA) return COLOR_NEUTRO;
  // Parte en 35 %: un cambio pequeño pero real ya se distingue del neutro.
  return mezclar(COLOR_NEUTRO, extremo, Math.min(1, 0.35 + 0.65 * (p / CAMBIO_SATURA)));
}

// ---- Lo que se dibuja ----
/** `corte`: desde esa altura y hasta `alto`, la columna lleva otro color (la investigación dentro del costo). */
export interface ColumnaCampus { alto: number; altoBase: number; color: string; corte?: { alto: number; color: string } }
/** `valor`: la cifra de la medida (el margen en «margen»); `columnas`: una, o ingreso y costo; `tinte`: color de los edificios de la unidad. */
export interface MarcaCampus { clave: string; unidad: UnidadCampus; ubicacion: UbicacionUnidad; valor: ValorCampus; margen: MargenCampus | null; columnas: ColumnaCampus[]; tinte: string }

/** Columnas de una sede en un año: solo las unidades con ubicación y con datos de la medida. */
export function marcasDeSede(campus: ResultadoCampus, sede: string, medida: MedidaCampus, i: number, aparte = false): MarcaCampus[] {
  const maximo = maximoEscala(campus, medida);
  const columna = (v: ValorCampus, color: string): ColumnaCampus => ({ alto: altoColumna(v.escenario, maximo), altoBase: altoColumna(v.base, maximo), color });
  // El alto total del costo no cambia al ver la investigación aparte: solo se marca dónde empieza.
  const columnaCosto = (unidad: UnidadCampus, m: MargenCampus): ColumnaCampus => {
    const total = columna(valorEn(unidad, "costos", i)!, COLOR_COSTO);
    return m.investigacion ? { ...total, corte: { alto: Math.min(total.alto, altoColumna(m.costo.escenario, maximo)), color: COLOR_INVESTIGACION } } : total;
  };
  return campus.unidades.filter((u) => u.sede === sede).flatMap((unidad): MarcaCampus[] => {
    const ubicacion = ubicacionDe(unidad);
    if (!ubicacion) return [];
    const comun = { clave: claveUnidad(unidad), unidad, ubicacion };
    if (medida === "margen") {
      const m = margenEn(unidad, i, aparte);
      if (!m) return [];
      return [{ ...comun, valor: m.margen, margen: m, columnas: [columna(m.ingreso, COLOR_INGRESO), columnaCosto(unidad, m)], tinte: m.margen.escenario < 0 ? COLOR_BAJA : COLOR_NEUTRO }];
    }
    const valor = valorEn(unidad, medida, i);
    if (!valor) return [];
    const color = colorCambio(valor);
    return [{ ...comun, valor, margen: null, columnas: [columna(valor, color)], tinte: color }];
  });
}

export interface FilaCampus { clave: string; unidad: UnidadCampus; valor: ValorCampus | null; margen: MargenCampus | null; ubicada: boolean }
/** Filas de la tabla equivalente: todas las unidades de las dos sedes, también las que no están en el mapa. */
export const filasCampus = (campus: ResultadoCampus, medida: MedidaCampus, i: number, aparte = false): FilaCampus[] =>
  campus.unidades.map((unidad) => {
    const margen = medida === "margen" ? margenEn(unidad, i, aparte) : null;
    return { clave: claveUnidad(unidad), unidad, valor: medida === "margen" ? margen?.margen ?? null : valorEn(unidad, medida, i), margen, ubicada: ubicacionDe(unidad) !== null };
  });
