// Pestaña «Proyecciones»: la línea de cada bloque que dice a QUIÉNES cuenta (sin React ni DOM). Sale de las entradas `por_cohorte` del propio bloque:
// cada una trae su generación y el número de semestres (`k`) del corte con que el modelo la proyecta.
import type { ProyCohorte, ProyCohorteEgreso } from "./neural";
import { PROYECCION_TEXTOS, llenar } from "./neuralLenguaSimple";

const TX = PROYECCION_TEXTOS.quien;

type Entrada = Pick<ProyCohorte | ProyCohorteEgreso, "cohorte" | "k">;

/** «al ingreso», «tras el 1.er semestre» o «tras 4 semestres». */
export function textoCorteK(k: number): string {
  return k === 0 ? TX.alIngreso : k === 1 ? TX.trasUno : llenar(TX.trasVarios, { k: String(k) });
}

/** Las generaciones del bloque, de la más antigua a la más nueva, cada una con los cortes (`k`) distintos con que se proyecta. */
export function generacionesDelBloque(por: readonly Entrada[]): { cohorte: number; ks: number[] }[] {
  const m = new Map<number, Set<number>>();
  for (const e of por) {
    const c = Number(e.cohorte);
    if (!Number.isFinite(c)) continue;
    if (!m.has(c)) m.set(c, new Set());
    if (e.k != null) m.get(c)!.add(e.k);
  }
  return [...m.entries()].sort((a, b) => a[0] - b[0]).map(([cohorte, ks]) => ({ cohorte, ks: [...ks].sort((a, b) => a - b) }));
}

const unir = (xs: readonly string[]): string => (xs.length <= 1 ? (xs[0] ?? "") : `${xs.slice(0, -1).join(", ")} y ${xs[xs.length - 1]}`);

/** Quiénes cuenta un bloque proyectado: los estudiantes vigentes al cierre del corte de las generaciones que trae, con el corte de cada una, y por qué no entran las demás. */
export function quienesSeCuentan(por: readonly Entrada[], corte: string | null): string {
  const gens = generacionesDelBloque(por);
  if (gens.length === 0) return "";
  const lista = unir(gens.map((g) => (g.ks.length ? llenar(TX.generacion, { cohorte: String(g.cohorte), cortes: unir(g.ks.map(textoCorteK)) }) : String(g.cohorte))));
  const desde = gens[0].cohorte;
  return llenar(TX.proyectado, { vigentes: corte ? llenar(TX.vigentesAl, { corte }) : TX.vigentes, lista, desde: String(desde) });
}

/** Quiénes cuenta el bloque de umbral: todos los estudiantes vigentes, de cualquier generación. */
export function quienesSeCuentanUmbral(corte: string | null): string {
  return llenar(TX.umbral, { vigentes: corte ? llenar(TX.vigentesAl, { corte }) : TX.vigentes });
}

/** Facultades que Histórico, Cohortes y Traslados listan y esta pestaña no: agrupan programas de intercambio o sin estudiantes, que los modelos no proyectan. */
export const FACULTADES_SIN_PROYECCION: readonly string[] = ["Vicerrectoría Académica", "Vicerrectoría de Sede"];

/** La aclaración de por qué la lista de facultades de esta pestaña es más corta que la de las otras; `null` si la lista ya las trae todas. */
export function notaListaDeFacultades(facultades: readonly string[]): string | null {
  const faltan = FACULTADES_SIN_PROYECCION.filter((f) => !facultades.includes(f));
  return faltan.length === 0 ? null : llenar(TX.listasDistintas, { faltan: unir(faltan.map((f) => `«${f}»`)) });
}
