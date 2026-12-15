// Cliente de DAI Quantum (/simulador/quantum/*), con dos transportes que comparten firmas:
//  - HTTP (modo local): reutiliza el transporte de DAI Neural (token de la sesión, errores con mensaje apto para mostrar).
//  - Navegador (modo Pages, o NEXT_PUBLIC_QUANTUM_MOTOR=navegador para probarlo en local, D137): el mismo motor Python corre en un Web Worker con
//    Pyodide y los escenarios guardados viven en localStorage; ver quantumNavegador.ts. Se carga bajo demanda (import dinámico).
import { authHeaders, errorDeRespuesta as errorBase, getJson as getJsonBase } from "./neural";
import type { BaseQuantum, Escenario, EscenarioGuardado, FormatoExportacion, PropuestaTexto, ResultadoBarrido, ResultadoEjecucion, SolicitudAsistente, SolicitudBarrido, TipoAlcance, Validacion } from "./quantum";
import { entornoNavegador, nombreExportacion, type EntornoDescarga } from "./quantumDescarga";
import { ErrorValidacion } from "./quantumErrores";
import type { ResultadoImportacion } from "./quantumEscenariosLocal";
import { API_BASE_URL } from "./sesionClaves";

export { entornoNavegador, nombreExportacion, ErrorValidacion };
export type { EntornoDescarga };

const Q = "/simulador/quantum";
// Los errores compartidos con Neural nombran el módulo correcto.
const MODULO = "DAI Simulador";
const errorDeRespuesta = (res: Response) => errorBase(res, MODULO);
const getJson = <T,>(path: string, signal?: AbortSignal) => getJsonBase<T>(path, signal, MODULO);

/** Motor en el navegador: siempre en Pages; en local solo con el indicador de pruebas. Literales `process.env` para que el empaquetador los sustituya. */
export const USA_MOTOR_NAVEGADOR = process.env.NEXT_PUBLIC_MODO === "pages" || process.env.NEXT_PUBLIC_QUANTUM_MOTOR === "navegador";

async function errorDeValidacion(res: Response): Promise<ErrorValidacion | null> {
  try {
    const detalle = ((await res.clone().json()) as { detail?: { campo?: unknown; mensaje?: unknown } }).detail;
    if (typeof detalle?.mensaje !== "string" || detalle.mensaje.length > 300) return null;
    return new ErrorValidacion(typeof detalle.campo === "string" ? detalle.campo : "", detalle.mensaje);
  } catch {
    return null;
  }
}

/** POST/PUT con cuerpo JSON (el Escenario va sin envoltorio); mismos encabezados y errores que `getJson`. */
export async function enviarJson<T>(path: string, metodo: "POST" | "PUT", cuerpo: unknown, signal?: AbortSignal): Promise<T> {
  const headers = authHeaders();
  headers.set("Content-Type", "application/json");
  const res = await fetch(`${API_BASE_URL}${path}`, { method: metodo, headers, body: JSON.stringify(cuerpo), cache: "no-store", signal });
  if (!res.ok) throw (res.status === 422 ? await errorDeValidacion(res) : null) ?? (await errorDeRespuesta(res));
  return res.json() as Promise<T>;
}

/** POST sin cuerpo de respuesta (archivar responde 204). */
async function enviarSinRespuesta(path: string): Promise<void> {
  const res = await fetch(`${API_BASE_URL}${path}`, { method: "POST", headers: authHeaders(), cache: "no-store" });
  if (!res.ok) throw await errorDeRespuesta(res);
}

/** Lo que la interfaz usa de DAI Quantum; lo implementan el transporte HTTP y el del navegador. */
export interface TransporteQuantum {
  base(tipo: TipoAlcance, valor: string, signal?: AbortSignal): Promise<BaseQuantum>;
  /** Ejecuta un escenario sin guardarlo, sobre la versión de datos vigente (el backend no recibe otra versión en esta ruta). */
  ejecutar(esc: Escenario, signal?: AbortSignal): Promise<ResultadoEjecucion>;
  /** Ejecuta un escenario guardado con su propia versión de datos (`version_vigente` dice si sigue siendo la vigente). */
  ejecutarGuardado(id: string, signal?: AbortSignal): Promise<ResultadoEjecucion>;
  listar(signal?: AbortSignal): Promise<EscenarioGuardado[]>;
  guardar(esc: Escenario): Promise<EscenarioGuardado>;
  actualizar(id: string, esc: Escenario): Promise<EscenarioGuardado>;
  duplicar(id: string): Promise<EscenarioGuardado>;
  archivar(id: string): Promise<void>;
  validacion(signal?: AbortSignal): Promise<Validacion>;
  /** «Comparar dónde rinde»: una variable probada sola en cada grupo del alcance (o en los `grupos` pedidos) contra la base. */
  barrido(s: SolicitudBarrido, signal?: AbortSignal): Promise<ResultadoBarrido>;
}

const http = {
  base: (tipo: TipoAlcance, valor: string, signal?: AbortSignal) =>
    getJson<BaseQuantum>(`${Q}/base?tipo=${encodeURIComponent(tipo)}&valor=${encodeURIComponent(valor)}`, signal),
  ejecutar: (esc: Escenario, signal?: AbortSignal) => enviarJson<ResultadoEjecucion>(`${Q}/ejecutar`, "POST", esc, signal),
  ejecutarGuardado: (id: string, signal?: AbortSignal) => getJson<ResultadoEjecucion>(`${Q}/escenarios/${encodeURIComponent(id)}/ejecutar`, signal),
  listar: (signal?: AbortSignal) => getJson<EscenarioGuardado[]>(`${Q}/escenarios`, signal),
  guardar: (esc: Escenario) => enviarJson<EscenarioGuardado>(`${Q}/escenarios`, "POST", esc),
  actualizar: (id: string, esc: Escenario) => enviarJson<EscenarioGuardado>(`${Q}/escenarios/${encodeURIComponent(id)}`, "PUT", esc),
  duplicar: (id: string) => enviarJson<EscenarioGuardado>(`${Q}/escenarios/${encodeURIComponent(id)}/duplicar`, "POST", {}),
  archivar: (id: string) => enviarSinRespuesta(`${Q}/escenarios/${encodeURIComponent(id)}/archivar`),
  validacion: (signal?: AbortSignal) => getJson<Validacion>(`${Q}/validacion`, signal),
  barrido: (s: SolicitudBarrido, signal?: AbortSignal) => enviarJson<ResultadoBarrido>(`${Q}/barrido`, "POST", s, signal),
} satisfies TransporteQuantum;

/** El transporte del navegador, cargado bajo demanda: en local no se baja ni se ejecuta salvo con el indicador de pruebas. */
function cargarNavegador() {
  return import("./quantumNavegador");
}
const por = <A extends unknown[], R>(local: (...a: A) => Promise<R>, nav: (t: TransporteQuantum) => (...a: A) => Promise<R>) =>
  (...a: A): Promise<R> => (USA_MOTOR_NAVEGADOR ? cargarNavegador().then((m) => nav(m.transporteNavegador)(...a)) : local(...a));

export const quantumApi: TransporteQuantum & { exportarUrl: (id: string, formato: FormatoExportacion) => string } = {
  base: por(http.base, (t) => t.base),
  ejecutar: por(http.ejecutar, (t) => t.ejecutar),
  ejecutarGuardado: por(http.ejecutarGuardado, (t) => t.ejecutarGuardado),
  listar: por(http.listar, (t) => t.listar),
  guardar: por(http.guardar, (t) => t.guardar),
  actualizar: por(http.actualizar, (t) => t.actualizar),
  duplicar: por(http.duplicar, (t) => t.duplicar),
  archivar: por(http.archivar, (t) => t.archivar),
  validacion: por(http.validacion, (t) => t.validacion),
  barrido: por(http.barrido, (t) => t.barrido),
  /** Ruta de descarga del escenario guardado en el servidor; la descarga debe pedirse con el token de la sesión (ver `descargarExportacion`). Solo transporte HTTP. */
  exportarUrl: (id, formato) => `${API_BASE_URL}${Q}/escenarios/${encodeURIComponent(id)}/exportar?formato=${formato}`,
};

/** Descarga la exportación de un escenario guardado; los errores salen como `NeuralError` (403, 404, 503...). En el navegador se arma allí mismo, sin servidor. */
export async function descargarExportacion(id: string, formato: FormatoExportacion, entorno: EntornoDescarga = entornoNavegador()): Promise<void> {
  if (USA_MOTOR_NAVEGADOR) return (await cargarNavegador()).descargarExportacion(id, formato, entorno);
  // La ruta de exportación exige el token de la sesión: un enlace directo respondería 401. Se pide con fetch, se arma un Blob y se descarga con un
  // enlace temporal que se revoca después.
  const res = await entorno.pedir(quantumApi.exportarUrl(id, formato), { headers: authHeaders(), cache: "no-store" });
  if (!res.ok) throw await errorDeRespuesta(res);
  const url = entorno.crearUrl(await res.blob());
  try {
    entorno.guardar(url, nombreExportacion(id, formato));
  } finally {
    entorno.revocarUrl(url);
  }
}

/** Compartir escenarios entre navegadores (solo con el motor en el navegador): descarga un archivo JSON con los escenarios guardados. */
export async function exportarEscenariosLocales(entorno: EntornoDescarga = entornoNavegador()): Promise<void> {
  return (await cargarNavegador()).exportarEscenarios(entorno);
}
/** Suma los escenarios de un archivo exportado por otro navegador (solo con el motor en el navegador). */
export async function importarEscenariosLocales(texto: string): Promise<ResultadoImportacion> {
  return (await cargarNavegador()).importarEscenarios(texto);
}

// ---- Asistente de texto (D144) ----
/** ¿Hay un servicio de IA configurado? Local: la ruta de FastAPI. Pages: `wh-api` con el token del PIN (ver quantumAsistentePages.ts). Cualquier falla también es «no disponible», sin error en la página. */
export async function asistenteDisponible(signal?: AbortSignal): Promise<boolean> {
  try {
    if (USA_MOTOR_NAVEGADOR) return await (await cargarNavegador()).asistenteDisponible(signal);
    return (await getJson<{ disponible?: unknown }>(`${Q}/asistente`, signal)).disponible === true;
  } catch {
    return false;
  }
}

/** Pide a la IA qué variables mover para un texto (y la propuesta vigente, si se sigue conversando). No guarda nada ni cambia el escenario en edición. */
export async function sugerirDesdeTexto(solicitud: SolicitudAsistente, signal?: AbortSignal): Promise<PropuestaTexto> {
  if (USA_MOTOR_NAVEGADOR) return (await cargarNavegador()).sugerirDesdeTexto(solicitud, signal);
  return enviarJson<PropuestaTexto>(`${Q}/asistente`, "POST", solicitud, signal);
}
