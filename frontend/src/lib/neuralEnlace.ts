// DAI Neural — enlace directo a una vista: la pestaña, la sección del Histórico y la población elegida viajan en la dirección de la
// página (?vista=&seccion=&facultad=&programa=). La facultad va por su nombre y el programa por su código; la pestaña decide después,
// con su propia lista, si los reconoce. Sin dependencias de React para que sirva igual en la Bóveda local y en Pages.

export interface EnlaceNeural {
  vista: string | null;
  seccion: string | null;
  facultad: string | null;
  programa: string | null;
}

const CLAVES = ["vista", "seccion", "facultad", "programa"] as const;

/** Lee la vista desde `location.search` («?vista=…» o vacío). Un parámetro vacío o ausente es `null`. */
export function leerEnlace(search: string): EnlaceNeural {
  const p = new URLSearchParams(search);
  const valor = (k: (typeof CLAVES)[number]) => {
    const v = p.get(k)?.trim();
    return v ? v : null;
  };
  return { vista: valor("vista"), seccion: valor("seccion"), facultad: valor("facultad"), programa: valor("programa") };
}

/** Builds the query in a fixed order; `null` fields and defaults (tab «historico», section «resumen») are left out. */
export function escribirEnlace(e: EnlaceNeural): string {
  const vista = e.vista === "historico" ? null : e.vista;
  const limpio: EnlaceNeural = { ...e, vista, seccion: vista !== null || e.seccion === "resumen" ? null : e.seccion };
  const p = new URLSearchParams();
  for (const k of CLAVES) {
    const v = limpio[k];
    if (v) p.set(k, v);
  }
  const qs = p.toString();
  return qs ? `?${qs}` : "";
}
