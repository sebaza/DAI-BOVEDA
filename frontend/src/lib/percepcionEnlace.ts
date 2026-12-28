// Termómetro — the view and the global filter travel in the page address (?vista=&sub=&rango=…), like neuralEnlace.ts.
// No React, so local and Pages share it. Tab ids are not listed here: the panel says which ones the person may see.
import type { Filtro } from "./percepcion";

export interface EnlacePercepcion {
  vista: string | null;
  sub: string | null;
  /** Days of the range, or "todo". `null` = default. */
  rango: number | "todo" | null;
  sede: string | null;
  facultad: string | null;
  departamento: string | null;
  tema: string | null;
  desde: string | null;
  hasta: string | null;
}

export const VACIO: EnlacePercepcion = {
  vista: null, sub: null, rango: null, sede: null, facultad: null, departamento: null, tema: null, desde: null, hasta: null,
};

const CLAVES = Object.keys(VACIO) as (keyof EnlacePercepcion)[];
const DIAS_MAX = 36500;
/** Same steps the range select offers; any other number would not match an option. */
const RANGOS = [7, 14, 30, 60, 90, 180, 365, 730];

function fechaValida(v: string | null): string | null {
  if (!v || !/^\d{4}-\d{2}-\d{2}$/.test(v)) return null;
  const d = new Date(`${v}T00:00:00Z`);
  return !Number.isNaN(d.getTime()) && d.toISOString().slice(0, 10) === v ? v : null;
}

function rangoValido(v: string | null): number | "todo" | null {
  if (v === "todo") return "todo";
  return RANGOS.find((n) => String(n) === v) ?? null;
}

/** Reads from `location.search`. Missing, empty or invalid values are `null`. */
export function leerEnlace(search: string): EnlacePercepcion {
  const p = new URLSearchParams(search);
  const texto = (k: string) => {
    const v = p.get(k)?.trim();
    return v && v.length <= 120 ? v : null;
  };
  let desde = fechaValida(texto("desde"));
  let hasta = fechaValida(texto("hasta"));
  if (desde && hasta && desde > hasta) desde = hasta = null;
  return {
    vista: texto("vista"),
    sub: texto("sub"),
    rango: rangoValido(texto("rango")),
    sede: texto("sede"),
    facultad: texto("facultad"),
    departamento: texto("departamento"),
    tema: texto("tema"),
    desde,
    hasta,
  };
}

/** Fixed order, without `null` fields; `""` when nothing is left. */
export function escribirEnlace(e: EnlacePercepcion): string {
  const p = new URLSearchParams();
  for (const k of CLAVES) {
    const v = e[k];
    if (v !== null) p.set(k, String(v));
  }
  const qs = p.toString();
  return qs ? `?${qs}` : "";
}

/** `maximo` = days of the whole history, `null` while unknown. */
export function rangoAEnlace(dias: number, porDefecto: number, maximo: number | null): number | "todo" | null {
  if (dias >= DIAS_MAX || (maximo !== null && dias >= maximo && dias !== porDefecto)) return "todo";
  return dias === porDefecto ? null : dias;
}

export function vistaPermitida<T extends string>(pedida: string | null, visibles: readonly T[]): T | "resumen" {
  return visibles.find((v) => v === pedida) ?? "resumen";
}

/** First id is the default. */
export function subValida<T extends string>(pedida: string | null, ids: readonly T[]): T {
  return ids.find((v) => v === pedida) ?? ids[0];
}

/** Drops the filter values that do not exist; returns the same object when nothing changes. */
export function depurarFiltro(
  f: Filtro,
  o: { sedes: string[]; facultades: string[]; departamentos: string[]; temas: { tema: string }[] },
): Filtro {
  const malos = [
    ["sede", f.sede, o.sedes],
    ["facultad", f.facultad, o.facultades],
    ["departamento", f.departamento, o.departamentos],
    ["tema", f.tema, o.temas.map((t) => t.tema)],
  ] as const;
  const fuera = malos.filter(([, valor, lista]) => valor && !lista.includes(valor));
  if (!fuera.length) return f;
  const limpio = { ...f };
  for (const [clave] of fuera) delete limpio[clave];
  return limpio;
}
