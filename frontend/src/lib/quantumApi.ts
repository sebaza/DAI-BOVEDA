// Cliente de DAI Quantum (/simulador/quantum/*). Reutiliza el transporte de DAI Neural (token de la sesión, errores con mensaje apto para mostrar).
// Quantum no se publica en modo Pages: siempre usa la API local.
import { authHeaders, errorDeRespuesta as errorBase, getJson as getJsonBase, NeuralError } from "./neural";
import type { BaseQuantum, Escenario, EscenarioGuardado, FormatoExportacion, ResultadoEjecucion, TipoAlcance, Validacion } from "./quantum";
import { API_BASE_URL } from "./sesionClaves";

const Q = "/simulador/quantum";
// Los errores compartidos con Neural nombran el módulo correcto.
const MODULO = "DAI Simulador";
const errorDeRespuesta = (res: Response) => errorBase(res, MODULO);
const getJson = <T,>(path: string, signal?: AbortSignal) => getJsonBase<T>(path, signal, MODULO);

/** 422 del backend (`{detail: {campo, mensaje}}`): el mensaje ya está redactado para el usuario y `campo` dice qué parte del escenario lo causó. */
export class ErrorValidacion extends NeuralError {
  readonly campo: string;
  constructor(campo: string, mensaje: string) {
    super(422, mensaje);
    this.name = "ErrorValidacion";
    this.campo = campo;
  }
}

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

export const quantumApi = {
  base: (tipo: TipoAlcance, valor: string, signal?: AbortSignal) =>
    getJson<BaseQuantum>(`${Q}/base?tipo=${encodeURIComponent(tipo)}&valor=${encodeURIComponent(valor)}`, signal),
  /** Ejecuta un escenario sin guardarlo, sobre la versión de datos vigente (el backend no recibe otra versión en esta ruta). */
  ejecutar: (esc: Escenario, signal?: AbortSignal) => enviarJson<ResultadoEjecucion>(`${Q}/ejecutar`, "POST", esc, signal),
  /** Ejecuta un escenario guardado con su propia versión de datos (`version_vigente` dice si sigue siendo la vigente). */
  ejecutarGuardado: (id: string, signal?: AbortSignal) => getJson<ResultadoEjecucion>(`${Q}/escenarios/${encodeURIComponent(id)}/ejecutar`, signal),
  listar: (signal?: AbortSignal) => getJson<EscenarioGuardado[]>(`${Q}/escenarios`, signal),
  guardar: (esc: Escenario) => enviarJson<EscenarioGuardado>(`${Q}/escenarios`, "POST", esc),
  actualizar: (id: string, esc: Escenario) => enviarJson<EscenarioGuardado>(`${Q}/escenarios/${encodeURIComponent(id)}`, "PUT", esc),
  duplicar: (id: string) => enviarJson<EscenarioGuardado>(`${Q}/escenarios/${encodeURIComponent(id)}/duplicar`, "POST", {}),
  archivar: (id: string) => enviarSinRespuesta(`${Q}/escenarios/${encodeURIComponent(id)}/archivar`),
  /** Ruta de descarga del escenario guardado; la descarga debe pedirse con el token de la sesión (ver `descargarExportacion`). */
  exportarUrl: (id: string, formato: FormatoExportacion) => `${API_BASE_URL}${Q}/escenarios/${encodeURIComponent(id)}/exportar?formato=${formato}`,
  validacion: (signal?: AbortSignal) => getJson<Validacion>(`${Q}/validacion`, signal),
};

// ---- Descarga de exportaciones ----
// La ruta de exportación exige el token de la sesión: un enlace directo respondería 401. Se pide con fetch, se arma un Blob y se descarga con un
// enlace temporal que se revoca después. El entorno es inyectable para probar sin navegador.
export interface EntornoDescarga {
  pedir: (url: string, init: RequestInit) => Promise<Response>;
  crearUrl: (blob: Blob) => string;
  revocarUrl: (url: string) => void;
  guardar: (url: string, nombre: string) => void;
}

const ESPERA_REVOCAR_MS = 1000;

export function entornoNavegador(): EntornoDescarga {
  return {
    pedir: (url, init) => fetch(url, init),
    crearUrl: (blob) => URL.createObjectURL(blob),
    // Se revoca tras una pausa: algunos navegadores aún leen el Blob justo después del clic.
    revocarUrl: (url) => { window.setTimeout(() => URL.revokeObjectURL(url), ESPERA_REVOCAR_MS); },
    guardar: (url, nombre) => {
      const a = document.createElement("a");
      a.href = url;
      a.download = nombre;
      document.body.appendChild(a);
      a.click();
      a.remove();
    },
  };
}

export const nombreExportacion = (id: string, formato: FormatoExportacion): string => `quantum_${id}.${formato}`;

/** Descarga la exportación de un escenario guardado con el token de la sesión; los errores salen como `NeuralError` (403, 404, 503...). */
export async function descargarExportacion(id: string, formato: FormatoExportacion, entorno: EntornoDescarga = entornoNavegador()): Promise<void> {
  const res = await entorno.pedir(quantumApi.exportarUrl(id, formato), { headers: authHeaders(), cache: "no-store" });
  if (!res.ok) throw await errorDeRespuesta(res);
  const url = entorno.crearUrl(await res.blob());
  try {
    entorno.guardar(url, nombreExportacion(id, formato));
  } finally {
    entorno.revocarUrl(url);
  }
}
