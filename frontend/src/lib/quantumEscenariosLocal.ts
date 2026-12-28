// Escenarios guardados en el navegador (D137, DAI Quantum en Pages): sin servidor, en localStorage, con la misma forma que `EscenarioGuardado` del backend.
// Puro: el almacenamiento, el reloj y los ids se inyectan para probarlo. Solo guarda el escenario (palancas y alcance), nunca resultados ni datos de personas.
import { NeuralError } from "./neural";
import type { Escenario, EscenarioGuardado } from "./quantum";
import { ErrorValidacion } from "./quantumErrores";

export const CLAVE_ESCENARIOS = "boveda-dai-quantum-escenarios-v1";
export const AUTOR_NAVEGADOR = "Este navegador";
export const FORMATO_ARCHIVO = "dai-quantum-escenarios";
export const VERSION_ARCHIVO = 1;
const SUFIJO_COPIA = " (copia)";
const MAX_NOMBRE = 120;
/** Tope de escenarios por navegador (localStorage tiene unos 5 MB y cada escenario pesa pocos KB). */
export const MAX_ESCENARIOS = 200;

export const MENSAJES_LOCAL = {
  sinAlmacen: "No se pudo guardar en este navegador (el almacenamiento está lleno o bloqueado).",
  noExiste: "El escenario no existe en este navegador.",
  lleno: `Este navegador ya guarda ${MAX_ESCENARIOS} escenarios. Archive alguno para guardar otro.`,
  archivoInvalido: "El archivo no es una exportación de escenarios de DAI Simulador.",
  archivoNuevo: "El archivo fue creado con una versión más nueva de DAI Simulador y no se puede importar.",
} as const;

export interface Almacen { getItem(clave: string): string | null; setItem(clave: string, valor: string): void }
export interface EntornoLocal {
  almacen: Almacen;
  ahora: () => Date;
  nuevoId: () => string;
  /** Versiones del paquete de datos y del motor cargados (se anotan en cada escenario que se guarda). */
  versiones: () => { datos: string; motor: string };
}
export type Versiones = ReturnType<EntornoLocal["versiones"]>;

const esObjeto = (x: unknown): x is Record<string, unknown> => typeof x === "object" && x !== null && !Array.isArray(x);

/** Un registro leído del almacenamiento solo vale si tiene la forma mínima que la interfaz usa; el resto se ignora (nunca rompe la pantalla). */
export function esGuardado(x: unknown): x is EscenarioGuardado {
  if (!esObjeto(x) || typeof x.id !== "string" || typeof x.nombre !== "string" || typeof x.modificado !== "string" || typeof x.creado !== "string") return false;
  const e = x.escenario;
  return esObjeto(e) && typeof e.nombre === "string" && esObjeto(e.alcance_vista) && Array.isArray(e.palancas) && typeof e.horizonte_anios === "number";
}

function leer(almacen: Almacen): EscenarioGuardado[] {
  try {
    const raw = almacen.getItem(CLAVE_ESCENARIOS);
    const datos: unknown = raw ? JSON.parse(raw) : [];
    return Array.isArray(datos) ? datos.filter(esGuardado) : [];
  } catch {
    return [];
  }
}

function escribir(almacen: Almacen, lista: EscenarioGuardado[]): void {
  try {
    almacen.setItem(CLAVE_ESCENARIOS, JSON.stringify(lista));
  } catch {
    throw new NeuralError(500, MENSAJES_LOCAL.sinAlmacen);
  }
}

/** Más recientes primero (como el backend). */
export function listar(env: Pick<EntornoLocal, "almacen">): EscenarioGuardado[] {
  return leer(env.almacen).sort((a, b) => (a.modificado < b.modificado ? 1 : a.modificado > b.modificado ? -1 : 0));
}

export function obtener(env: Pick<EntornoLocal, "almacen">, id: string): EscenarioGuardado | null {
  return leer(env.almacen).find((g) => g.id === id) ?? null;
}

function requerir(lista: EscenarioGuardado[], id: string): EscenarioGuardado {
  const g = lista.find((x) => x.id === id);
  if (!g) throw new ErrorValidacion("", MENSAJES_LOCAL.noExiste);
  return g;
}

const nombreValido = (e: Escenario): string => e.nombre.trim().slice(0, MAX_NOMBRE);

export function guardar(env: EntornoLocal, esc: Escenario): EscenarioGuardado {
  const lista = leer(env.almacen);
  if (lista.filter((g) => !g.archivado).length >= MAX_ESCENARIOS) throw new ErrorValidacion("", MENSAJES_LOCAL.lleno);
  const ahora = env.ahora().toISOString();
  const v = env.versiones();
  const g: EscenarioGuardado = {
    id: env.nuevoId(), nombre: nombreValido(esc), descripcion: null, autor_correo: AUTOR_NAVEGADOR, creado: ahora, modificado: ahora, archivado: false,
    escenario: esc, version_datos: v.datos, version_motor: v.motor, origen_id: null, vacantes_d131: null,
  };
  escribir(env.almacen, [...lista, g]);
  return g;
}

/** Cambia el escenario conservando las versiones con que se guardó (igual que el backend). */
export function actualizar(env: Pick<EntornoLocal, "almacen" | "ahora">, id: string, esc: Escenario): EscenarioGuardado {
  const lista = leer(env.almacen);
  const nuevo = { ...requerir(lista, id), nombre: nombreValido(esc), escenario: esc, modificado: env.ahora().toISOString() };
  escribir(env.almacen, lista.map((g) => (g.id === id ? nuevo : g)));
  return nuevo;
}

/** Copia con las versiones vigentes, enlazada a su origen. */
export function duplicar(env: EntornoLocal, id: string): EscenarioGuardado {
  const origen = requerir(leer(env.almacen), id);
  const copia = guardar(env, { ...origen.escenario, nombre: origen.escenario.nombre.slice(0, MAX_NOMBRE - SUFIJO_COPIA.length) + SUFIJO_COPIA });
  const conOrigen = { ...copia, origen_id: origen.id, vacantes_d131: origen.vacantes_d131 };
  escribir(env.almacen, leer(env.almacen).map((g) => (g.id === copia.id ? conOrigen : g)));
  return conOrigen;
}

export function archivar(env: Pick<EntornoLocal, "almacen" | "ahora">, id: string): void {
  const lista = leer(env.almacen);
  requerir(lista, id);
  escribir(env.almacen, lista.map((g) => (g.id === id ? { ...g, archivado: true, modificado: env.ahora().toISOString() } : g)));
}

// ---- Compartir entre navegadores: un archivo JSON con los escenarios ----
export interface ArchivoEscenarios { formato: typeof FORMATO_ARCHIVO; version: number; exportado: string; escenarios: EscenarioGuardado[] }

/** Texto JSON con los escenarios vigentes (no archivados) para que otra persona los importe. */
export function exportarArchivo(env: Pick<EntornoLocal, "almacen" | "ahora">): string {
  const doc: ArchivoEscenarios = { formato: FORMATO_ARCHIVO, version: VERSION_ARCHIVO, exportado: env.ahora().toISOString(), escenarios: listar(env).filter((g) => !g.archivado) };
  return JSON.stringify(doc, null, 1);
}

export interface ResultadoImportacion { nuevos: number; actualizados: number; omitidos: number }

/**
 * Suma los escenarios de un archivo exportado. Un id que ya existe se reemplaza solo si el del archivo es más reciente; lo que no tiene la forma
 * esperada se omite. Los escenarios importados se calculan con el motor y los datos vigentes (conservan las versiones con que se guardaron).
 */
export function importarArchivo(env: Pick<EntornoLocal, "almacen">, texto: string): ResultadoImportacion {
  let doc: unknown;
  try {
    doc = JSON.parse(texto);
  } catch {
    throw new ErrorValidacion("", MENSAJES_LOCAL.archivoInvalido);
  }
  if (!esObjeto(doc) || doc.formato !== FORMATO_ARCHIVO || !Array.isArray(doc.escenarios)) throw new ErrorValidacion("", MENSAJES_LOCAL.archivoInvalido);
  if (typeof doc.version !== "number" || doc.version > VERSION_ARCHIVO) throw new ErrorValidacion("", MENSAJES_LOCAL.archivoNuevo);
  const lista = leer(env.almacen);
  const res: ResultadoImportacion = { nuevos: 0, actualizados: 0, omitidos: 0 };
  for (const x of doc.escenarios) {
    if (!esGuardado(x)) { res.omitidos++; continue; }
    const i = lista.findIndex((g) => g.id === x.id);
    if (i < 0) {
      if (lista.filter((g) => !g.archivado).length >= MAX_ESCENARIOS) { res.omitidos++; continue; }
      lista.push({ ...x, archivado: false });
      res.nuevos++;
    } else if (x.modificado > lista[i].modificado) {
      lista[i] = { ...x, archivado: false };
      res.actualizados++;
    } else res.omitidos++;
  }
  if (res.nuevos + res.actualizados > 0) escribir(env.almacen, lista);
  return res;
}
