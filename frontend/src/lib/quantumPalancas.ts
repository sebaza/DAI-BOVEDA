// Lógica pura de las palancas de DAI Quantum: estado del formulario <-> Escenario del backend, alcance y errores 422. Sin React ni DOM.
import type { Alcance, Aplicacion, CatalogoPrograma, Escenario, PalancaDescriptor, TipoAlcance, TipoPalanca, UnidadPalanca } from "./quantum";
import { escenarioBase } from "./quantum";
import { QUANTUM_TEXTOS } from "./quantumTextos";

export const ORDEN_PALANCAS: readonly TipoPalanca[] = ["matricula_nueva", "vacantes", "retencion_primer_anio", "salida_posterior", "egreso_oportuno", "arancel", "cobertura_gratuidad", "becas_propias"];
export const NOMBRE_SIN_TITULO = "Escenario";
const MAX_NOMBRE = 120;

/** Lo que la persona edita de una palanca. `valor` es el texto del campo: vacío o 0 deja la palanca fuera del escenario. */
export interface EstadoPalanca {
  tipo: TipoPalanca;
  valor: string;
  unidad: UnidadPalanca;
  modo: Aplicacion["modo"];
  desde: number | null;
  hasta: number | null;
}

/** El alcance reúne más de una carrera: una palanca se aplica a cada carrera del grupo con el valor completo. */
export const esGrupal = (alcance: Alcance): boolean => alcance.tipo !== "carreras" || alcance.valores.length > 1;

/** Unidad inicial: en un grupo, la matrícula nueva parte en % (en personas se sumaría a cada carrera). */
export function unidadInicial(d: PalancaDescriptor, grupal: boolean): UnidadPalanca {
  return (d.tipo === "matricula_nueva" && grupal && d.unidades.includes("porcentaje") ? "porcentaje" : d.unidades[0]) as UnidadPalanca;
}

export function estadosIniciales(descriptores: readonly PalancaDescriptor[], grupal = false): EstadoPalanca[] {
  return ORDEN_PALANCAS.flatMap((tipo) => {
    const d = descriptores.find((x) => x.tipo === tipo);
    return d ? [{ tipo, valor: "0", unidad: unidadInicial(d, grupal), modo: "inmediata" as const, desde: null, hasta: null }] : [];
  });
}

/** «N carreras · por carrera» para una palanca sobre un grupo; `null` para una sola carrera o sin dato (vacantes van por tramo de cada carrera). */
export function alcanceDeLaPalanca(d: PalancaDescriptor, grupal: boolean): string | null {
  if (!grupal || d.carreras === null || d.tipo === "vacantes") return null;
  return d.carreras === 1 ? QUANTUM_TEXTOS.palancas.alcanceUna : QUANTUM_TEXTOS.palancas.alcanceGrupo.replace("{n}", String(d.carreras));
}

/** Límites del campo según la unidad: en personas, el tope por carrera del alcance; en las demás, el rango de la palanca. */
export function limitesValor(d: PalancaDescriptor, unidad: UnidadPalanca): { min: number; max: number } | null {
  if (unidad === "absoluto") return d.absoluto_maximo === null ? null : { min: -d.absoluto_maximo, max: d.absoluto_maximo };
  return d.minimo === null || d.maximo === null ? null : { min: d.minimo, max: d.maximo };
}

/** Número del campo (acepta coma decimal); lo que no es un número finito vale 0. */
export function valorNumerico(texto: string): number {
  const n = Number(texto.replace(",", ".").trim());
  return Number.isFinite(n) ? n : 0;
}

/** Año dentro de los proyectados; sin año, el primero. */
export function ajustarAnio(anio: number | null, anios: readonly number[]): number {
  if (anios.length === 0) return anio ?? 0;
  const [primero, ultimo] = [anios[0], anios[anios.length - 1]];
  return anio === null ? primero : Math.min(Math.max(anio, primero), ultimo);
}

/** Años proyectados: desde el año siguiente al de corte durante `horizonte` años. */
export function aniosProyectados(anioCorte: number | null, horizonte: number): number[] {
  return anioCorte === null ? [] : Array.from({ length: horizonte }, (_, i) => anioCorte + 1 + i);
}

export function alcanceDe(tipo: TipoAlcance, valor: string): Alcance {
  return { tipo, valores: tipo === "ucn" || valor === "" ? [] : [valor] };
}

/** Códigos de las carreras que cubre un alcance. */
export function codigosDelAlcance(catalogo: readonly CatalogoPrograma[], alcance: Alcance): string[] {
  const elegidos = new Set(alcance.valores);
  const incluye = (p: CatalogoPrograma): boolean =>
    alcance.tipo === "ucn" ? true
    : alcance.tipo === "sede" ? p.sede !== null && elegidos.has(p.sede)
    : alcance.tipo === "facultad" ? p.facultad !== null && elegidos.has(p.facultad)
    : elegidos.has(p.cod_programa);
  return catalogo.filter(incluye).map((p) => p.cod_programa);
}

/** Cambios de vacantes (distintos de 0) que tienen todas las carreras del alcance; `null` si no hay ninguno para elegir. */
export function pasosComunes(pasos: Record<string, number[]> | null, codigos: readonly string[]): number[] | null {
  if (!pasos || codigos.length === 0) return null;
  const listas = codigos.map((c) => pasos[c] ?? []);
  const comunes = listas[0].filter((p) => p !== 0 && listas.every((l) => l.includes(p))).sort((a, b) => a - b);
  return comunes.length > 0 ? comunes : null;
}

function aplicacionDe(e: EstadoPalanca, anios: readonly number[]): Aplicacion {
  if (e.modo === "inmediata") return { modo: "inmediata", desde: null, hasta: null };
  const desde = ajustarAnio(e.desde, anios);
  if (e.modo === "desde") return { modo: "desde", desde, hasta: null };
  return { modo: "gradual", desde, hasta: Math.max(desde, ajustarAnio(e.hasta ?? anios[anios.length - 1] ?? null, anios)) };
}

export interface ParamsEscenario {
  nombre: string;
  alcance: Alcance;
  horizonte: number;
  estados: readonly EstadoPalanca[];
  aniosProyectados: readonly number[];
  semilla?: number;
  realizaciones?: number;
}

/** Escenario que se envía: solo las palancas con valor distinto de 0, todas sobre el alcance de la vista. */
export function construirEscenario(p: ParamsEscenario): Escenario {
  const base = escenarioBase(p.alcance, p.horizonte);
  return {
    ...base,
    nombre: p.nombre.trim().slice(0, MAX_NOMBRE) || NOMBRE_SIN_TITULO,
    semilla: p.semilla ?? base.semilla,
    realizaciones: p.realizaciones ?? base.realizaciones,
    palancas: p.estados
      .filter((e) => valorNumerico(e.valor) !== 0)
      .map((e) => ({ tipo: e.tipo, alcance: { tipo: p.alcance.tipo, valores: [...p.alcance.valores] }, valor: valorNumerico(e.valor), unidad: e.unidad, aplicacion: aplicacionDe(e, p.aniosProyectados) })),
  };
}

const normalizado = (esc: Escenario, conNombre: boolean) => JSON.stringify({
  nombre: conNombre ? esc.nombre : "",
  alcance: { tipo: esc.alcance_vista.tipo, valores: [...esc.alcance_vista.valores].sort() },
  horizonte: esc.horizonte_anios,
  semilla: esc.semilla,
  realizaciones: esc.realizaciones,
  palancas: esc.palancas.map((p) => ({
    tipo: p.tipo, alcance: { tipo: p.alcance.tipo, valores: [...p.alcance.valores].sort() }, valor: p.valor, unidad: p.unidad,
    aplicacion: { modo: p.aplicacion.modo, desde: p.aplicacion.desde ?? null, hasta: p.aplicacion.hasta ?? null },
  })),
});

/** Huella de lo que cambia las cifras (todo menos el nombre). */
export const huellaCalculo = (esc: Escenario): string => normalizado(esc, false);
/** Huella completa (con el nombre): decide si hay cambios por guardar. */
export const huellaCompleta = (esc: Escenario): string => normalizado(esc, true);

/** Formulario de un escenario guardado. `exacto` es falso si trae palancas que el formulario no puede representar (repetidas o sobre otro alcance). */
export function desdeEscenario(esc: Escenario, descriptores: readonly PalancaDescriptor[]): { estados: EstadoPalanca[]; exacto: boolean } {
  const estados = estadosIniciales(descriptores, esGrupal(esc.alcance_vista));
  const mismoAlcance = (a: Alcance) => a.tipo === esc.alcance_vista.tipo && [...a.valores].sort().join("\u0000") === [...esc.alcance_vista.valores].sort().join("\u0000");
  const puestas = new Set<TipoPalanca>();
  let exacto = true;
  for (const p of esc.palancas) {
    const i = estados.findIndex((e) => e.tipo === p.tipo);
    if (i < 0 || puestas.has(p.tipo) || !mismoAlcance(p.alcance)) { exacto = false; continue; }
    puestas.add(p.tipo);
    estados[i] = { ...estados[i], valor: String(p.valor), unidad: p.unidad, modo: p.aplicacion.modo, desde: p.aplicacion.desde ?? null, hasta: p.aplicacion.hasta ?? null };
  }
  return { estados, exacto };
}

/**
 * Palancas a las que corresponde un 422. El backend reporta `campo = "palancas"` para todas; el mensaje nombra la palanca entre «», o dice que
 * vacantes y matrícula nueva chocan. Lista vacía: el error no es de una palanca concreta y se muestra como mensaje general.
 */
export function palancasDelError(campo: string, mensaje: string, activas: readonly TipoPalanca[]): TipoPalanca[] {
  if (campo !== "palancas") return [];
  const nombradas = activas.filter((t) => mensaje.includes(`«${t}»`));
  if (nombradas.length > 0) return nombradas;
  if (/vacantes y matrícula nueva/.test(mensaje)) return activas.filter((t) => t === "vacantes" || t === "matricula_nueva");
  if (/vacantes/.test(mensaje)) return activas.filter((t) => t === "vacantes");
  return [];
}
