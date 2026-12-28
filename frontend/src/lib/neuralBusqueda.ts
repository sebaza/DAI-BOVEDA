// Pure search over the «faculty → programme» hierarchy, shared by the floating search box and the Cohortes list.
import type { FacultadFiltro, ProgramaFiltro } from "./neural";
import { normalizarBusqueda } from "./neuralFormato";

export const UCN = "Toda la UCN";

/** Mínimo de letras para empezar a buscar y tope de opciones visibles (el resto se avisa, no se dibuja). */
export const BUSQUEDA_MINIMA = 2;
export const BUSQUEDA_LIMITE = 50;

export type OpcionBusqueda =
  | { tipo: "facultad"; facultad: string }
  | { tipo: "programa"; facultad: string; programa: ProgramaFiltro };

/** People paste labels such as «Nombre · Sede (8326)»: punctuation must not count, on either side. */
export const textoDeBusqueda = (texto: string): string =>
  normalizarBusqueda(texto).replace(/[·•()\[\]{},.;:\-–—_/\\|«»"'¿?¡!]+/g, " ").replace(/\s+/g, " ").trim();

/** Palabras de una búsqueda: «civil computacion» son dos, y deben aparecer todas (en cualquier orden). */
const palabrasDe = (q: string) => q.split(" ").filter(Boolean);
const contieneTodas = (texto: string, palabras: readonly string[]) => palabras.every((w) => texto.includes(w));

/**
 * Opciones que coinciden con el texto, en tres grupos: primero las facultades, luego los programas que coinciden por su propio nombre
 * o código, y al final los que coinciden solo por el nombre de su facultad. Con varias palabras basta que todas aparezcan, en
 * cualquier orden («civil computacion» encuentra «Ingeniería Civil en Computación e Informática»).
 * `total` cuenta todas las coincidencias; `opciones` trae como mucho `limite`. Con menos de dos letras no hay búsqueda.
 */
export function buscarEnJerarquia(
  jerarquia: readonly FacultadFiltro[] | null, texto: string, limite: number = BUSQUEDA_LIMITE,
): { opciones: OpcionBusqueda[]; total: number } {
  const q = textoDeBusqueda(texto);
  if (q.length < BUSQUEDA_MINIMA || jerarquia === null) return { opciones: [], total: 0 };
  const palabras = palabrasDe(q);
  const facultades: OpcionBusqueda[] = [];
  const porSuNombre: OpcionBusqueda[] = [];
  const porSuFacultad: OpcionBusqueda[] = [];
  for (const f of jerarquia) {
    if (f.facultad === UCN) continue;
    const nombreFacultad = textoDeBusqueda(f.facultad);
    if (contieneTodas(nombreFacultad, palabras)) facultades.push({ tipo: "facultad", facultad: f.facultad });
    for (const p of f.programas) {
      const propio = `${textoDeBusqueda(p.nombre)} ${textoDeBusqueda(p.codigo)}`;
      const opcion: OpcionBusqueda = { tipo: "programa", facultad: f.facultad, programa: p };
      if (contieneTodas(propio, palabras)) porSuNombre.push(opcion);
      else if (contieneTodas(`${propio} ${nombreFacultad}`, palabras)) porSuFacultad.push(opcion);
    }
  }
  const todas = [...facultades, ...porSuNombre, ...porSuFacultad];
  return { opciones: todas.slice(0, limite), total: todas.length };
}

/**
 * Keeps only the matching programmes, in the same faculty groups and order as the list on screen.
 * `null` while the text is too short to search: the caller shows its full list.
 */
export function filtrarProgramas(grupos: readonly FacultadFiltro[], texto: string): { grupos: FacultadFiltro[]; total: number } | null {
  if (textoDeBusqueda(texto).length < BUSQUEDA_MINIMA) return null;
  const coinciden = new Set(buscarEnJerarquia(grupos, texto, Number.POSITIVE_INFINITY).opciones
    .flatMap((o) => (o.tipo === "programa" ? [`${o.facultad}|${o.programa.codigo}`] : [])));
  const filtrados = grupos
    .map((f) => ({ ...f, programas: f.programas.filter((p) => coinciden.has(`${f.facultad}|${p.codigo}`)) }))
    .filter((f) => f.programas.length > 0);
  return { grupos: filtrados, total: coinciden.size };
}
