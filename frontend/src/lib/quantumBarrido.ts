// Lógica pura de «Comparar dónde rinde» (D140 B): la fila de resultados, el corredor por lotes, el orden de la tabla y cómo pasa una fila al escenario. Sin React ni DOM.
import type { AfectaA, Alcance, AgruparPor, FilaBarrido, PlantillaBarrido, ReferenciaHistorica, ResultadoBarrido, SolicitudBarrido, TipoPalanca, UnidadPalanca } from "./quantum";
import { formatoDiferencia } from "./quantum";
import { QUANTUM_TEXTOS } from "./quantumTextos";
import { MAX_AJUSTES, agregarAjuste, bloqueoIngreso, puedeAgregarAjuste, textoBloqueo, type ContextoAjustes } from "./quantumAjustes";
import { afectaEnviada, type EstadoPalanca } from "./quantumPalancas";

const TX = QUANTUM_TEXTOS.comparar;

/** Las variables que cambian la matrícula; las contables (arancel, gratuidad, becas) el motor las rechaza en un barrido. */
export const VARIABLES_COMPARABLES: readonly TipoPalanca[] = ["matricula_nueva", "vacantes", "retencion_primer_anio", "salida_posterior", "egreso_oportuno", "titulacion"];
/** Grupos por lote con el motor en el navegador: cada lote deja respirar al worker y permite cancelar entre uno y otro. */
export const GRUPOS_POR_LOTE_NAVEGADOR = 4;
/** Realizaciones por precisión. */
export const PRECISIONES = { rapida: 50, normal: 100, alta: 200 } as const;
export type Precision = keyof typeof PRECISIONES;

export const textoProgreso = (hechos: number, total: number): string => TX.progreso.replace("{hechos}", String(hechos)).replace("{total}", String(total));

export interface ParamsBarrido {
  pedir: (s: SolicitudBarrido, signal?: AbortSignal) => Promise<ResultadoBarrido>;
  base: Omit<SolicitudBarrido, "grupos">;
  /** Grupos por lote; `null`: una sola llamada con todos (servidor). */
  tamanoLote: number | null;
  signal?: AbortSignal;
  alProgreso?: (hechos: number, total: number) => void;
}

const cancelacion = () => new DOMException("Comparación cancelada.", "AbortError");

/**
 * Corre el barrido: primero pide los grupos (`grupos: []`, sin calcular nada) y luego los pide por lotes en el orden canónico, de modo que las filas
 * juntas son las de una sola llamada. La cancelación se revisa antes de cada lote y termina con un `AbortError`.
 */
export async function correrBarrido(p: ParamsBarrido): Promise<ResultadoBarrido> {
  const { pedir, base, tamanoLote, signal, alProgreso } = p;
  if (signal?.aborted) throw cancelacion();
  if (tamanoLote === null) {
    const r = await pedir({ ...base, grupos: null }, signal);
    alProgreso?.(r.filas.length, r.grupos_todos.length);
    return r;
  }
  const inicio = await pedir({ ...base, grupos: [] }, signal);
  const claves = inicio.grupos_todos.map((g) => g.grupo);
  alProgreso?.(0, claves.length);
  const filas: FilaBarrido[] = [];
  for (let i = 0; i < claves.length; i += Math.max(1, tamanoLote)) {
    if (signal?.aborted) throw cancelacion();
    const lote = claves.slice(i, i + Math.max(1, tamanoLote));
    filas.push(...(await pedir({ ...base, grupos: lote }, signal)).filas);
    alProgreso?.(filas.length, claves.length);
  }
  return { ...inicio, filas };
}

export type ColumnaBarrido = "nombre" | "n_carreras" | "ingresos_base" | "delta_matricula" | "delta_egresos" | "delta_titulados" | "delta_ingreso" | "delta_margen" | "por100_matricula" | "por100_egresos" | "por100_ingreso";
export const ORDEN_INICIAL: { columna: ColumnaBarrido; direccion: "asc" | "desc" } = { columna: "por100_matricula", direccion: "desc" };

/** Un barrido de titulación no mueve la matrícula: parte ordenado por los titulados. */
export const ordenInicial = (filas: readonly FilaBarrido[]): typeof ORDEN_INICIAL => (hayTitulados(filas) ? { columna: "delta_titulados", direccion: "desc" } : ORDEN_INICIAL);

/** La plantilla de la variable que se prueba en cada grupo. «Afecta a» solo viaja en retención y salida posterior, y no junto con una referencia histórica. */
export function construirPlantilla(p: { tipo: TipoPalanca; valor: number; unidad: UnidadPalanca; referencia: ReferenciaHistorica | ""; afecta?: AfectaA }): PlantillaBarrido {
  const afecta = afectaEnviada(p.tipo, p.afecta);
  const conReferencia = p.referencia !== "" && afecta.afecta === undefined;
  return {
    tipo: p.tipo, valor: conReferencia ? 0 : p.valor, unidad: p.unidad, aplicacion: { modo: "inmediata", desde: null, hasta: null },
    ...(conReferencia ? { referencia: p.referencia as ReferenciaHistorica } : {}), ...afecta,
  };
}

/** Ordena por una columna; las filas con motivo o sin la cifra van siempre al final, y los empates conservan el orden canónico. */
export function ordenarFilas(filas: readonly FilaBarrido[], columna: ColumnaBarrido, direccion: "asc" | "desc"): FilaBarrido[] {
  const signo = direccion === "asc" ? 1 : -1;
  const valor = (f: FilaBarrido): string | number | null => (f.motivo ? null : columna === "nombre" ? f.nombre : (f[columna] ?? null));
  return filas.map((f, i) => ({ f, i, v: valor(f) })).sort((a, b) => {
    if (a.v === null || b.v === null) return a.v === b.v ? a.i - b.i : a.v === null ? 1 : -1;
    const c = typeof a.v === "string" ? a.v.localeCompare(String(b.v), "es") : a.v - (b.v as number);
    return c !== 0 ? signo * c : a.i - b.i;
  }).map((x) => x.f);
}

/** La columna de ingreso por arancel solo se muestra si algún grupo trae la cifra. */
export const hayIngresos = (filas: readonly FilaBarrido[]): boolean => filas.some((f) => f.delta_ingreso !== null || f.por100_ingreso !== null);

/** La columna de margen (D142) solo se muestra si algún grupo trae la cifra: sin costos, o con un motor anterior, no existe. */
export const hayMargen = (filas: readonly FilaBarrido[]): boolean => filas.some((f) => f.delta_margen != null);

/** La columna de titulados solo se muestra en un barrido de titulación (las demás variables la dejan vacía). */
export const hayTitulados = (filas: readonly FilaBarrido[]): boolean => filas.some((f) => f.delta_titulados != null);

/** El destino de un ajuste para la fila: la facultad o la carrera del grupo. */
export const destinoDeFila = (f: Pick<FilaBarrido, "grupo">, agrupar: AgruparPor): Alcance => ({ tipo: agrupar === "facultad" ? "facultad" : "carreras", valores: [f.grupo] });

/** Por qué no se puede agregar el ajuste de una fila al escenario (cupo del motor o bloqueo entre vacantes y matrícula nueva), o `null`. */
export function razonNoAgregar(estados: readonly EstadoPalanca[], tipo: TipoPalanca, destino: Alcance, ctx: ContextoAjustes): string | null {
  const lista = [...estados];
  if (!puedeAgregarAjuste(lista)) return QUANTUM_TEXTOS.palancas.ajustes.limite.replace("{max}", String(MAX_AJUSTES));
  const con = agregarAjuste(lista, tipo, destino);
  const nuevo = con.find((e) => e.tipo === tipo)?.extras?.at(-1);
  return nuevo ? textoBloqueo(bloqueoIngreso(con, tipo, nuevo.id, ctx), tipo, ctx.catalogo) : null;
}



/** Cifra de una celda numérica de la tabla: diferencias con signo; el ingreso por arancel y el margen en M$ (el motor los entrega en pesos). */
export function celdaBarrido(f: FilaBarrido, columna: Exclude<ColumnaBarrido, "nombre">): string {
  const v = f[columna];
  if (v === null || v === undefined) return "—";
  const enMillones = columna === "delta_ingreso" || columna === "por100_ingreso" || columna === "delta_margen";
  return formatoDiferencia(enMillones ? v / 1e6 : v, null);
}
