// DAI Simulador — direct link to a view: tab, scope (type and values) and horizon travel in the query string
// (?vista=&alcance=&valor=&valor=&horizonte=). Variables do not travel. Defaults are omitted and invalid values ignored. No React.
import type { CatalogoPrograma, TipoAlcance } from "./quantum";

export type VistaEnlace = "escenarios" | "finanzas" | "campus";
export interface EnlaceSimulador { vista: VistaEnlace; tipo: TipoAlcance; valores: string[]; horizonte: number }

export const ENLACE_INICIAL: EnlaceSimulador = { vista: "escenarios", tipo: "ucn", valores: [], horizonte: 10 };
const VISTAS: readonly VistaEnlace[] = ["escenarios", "finanzas", "campus"];
const TIPOS: readonly TipoAlcance[] = ["sede", "facultad", "carreras"];
const CAMPOS = { sede: "sede", facultad: "facultad", carreras: "cod_programa" } as const;

export function leerVista(search: string): VistaEnlace {
  const v = new URLSearchParams(search).get("vista");
  return VISTAS.find((x) => x === v) ?? ENLACE_INICIAL.vista;
}

/** Reads the link against the catalog and horizons on offer; a scope without any known value falls back to the whole UCN. */
export function leerEnlace(search: string, catalogo: readonly CatalogoPrograma[], horizontes: readonly number[]): EnlaceSimulador {
  const p = new URLSearchParams(search);
  const h = Number(p.get("horizonte"));
  const tipo = TIPOS.find((t) => t === p.get("alcance"));
  let valores: string[] = [];
  if (tipo && tipo !== "ucn") {
    const conocidos = new Set(catalogo.map((c) => c[CAMPOS[tipo]]));
    valores = [...new Set(p.getAll("valor"))].filter((v) => conocidos.has(v));
    // The site selector takes a single value.
    if (tipo === "sede") valores = valores.slice(0, 1);
  }
  return {
    vista: leerVista(search),
    tipo: tipo && valores.length > 0 ? tipo : "ucn",
    valores,
    horizonte: horizontes.includes(h) ? h : ENLACE_INICIAL.horizonte,
  };
}

export function escribirEnlace(e: EnlaceSimulador): string {
  const p = new URLSearchParams();
  if (e.vista !== ENLACE_INICIAL.vista) p.set("vista", e.vista);
  if (e.tipo !== "ucn" && e.valores.length > 0) {
    p.set("alcance", e.tipo);
    for (const v of e.valores) p.append("valor", v);
  }
  if (e.horizonte !== ENLACE_INICIAL.horizonte) p.set("horizonte", String(e.horizonte));
  const qs = p.toString();
  return qs ? `?${qs}` : "";
}
