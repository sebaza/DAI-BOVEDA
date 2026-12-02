// Cliente de DAI Quantum (/simulador/quantum/*). Reutiliza el transporte de DAI Neural (token de la sesión, errores con mensaje apto para mostrar).
// Quantum no se publica en modo Pages: siempre usa la API local.
import { authHeaders, errorDeRespuesta, getJson, NeuralError } from "./neural";
import type { BaseQuantum, Escenario, EscenarioGuardado, FormatoExportacion, ResultadoEjecucion, TipoAlcance, Validacion } from "./quantum";
import { API_BASE_URL } from "./sesionClaves";

const Q = "/simulador/quantum";

/** 422 del backend: `{detail: {campo, mensaje}}`, con el mensaje ya redactado para el usuario. */
async function mensajeDeValidacion(res: Response): Promise<string | null> {
  try {
    const detalle = ((await res.clone().json()) as { detail?: { mensaje?: unknown } }).detail;
    return typeof detalle?.mensaje === "string" && detalle.mensaje.length <= 300 ? detalle.mensaje : null;
  } catch {
    return null;
  }
}

/** POST/PUT con cuerpo JSON (el Escenario va sin envoltorio); mismos encabezados y errores que `getJson`. */
export async function enviarJson<T>(path: string, metodo: "POST" | "PUT", cuerpo: unknown): Promise<T> {
  const headers = authHeaders();
  headers.set("Content-Type", "application/json");
  const res = await fetch(`${API_BASE_URL}${path}`, { method: metodo, headers, body: JSON.stringify(cuerpo), cache: "no-store" });
  if (!res.ok) {
    const mensaje = res.status === 422 ? await mensajeDeValidacion(res) : null;
    throw mensaje ? new NeuralError(422, mensaje) : await errorDeRespuesta(res);
  }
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
  ejecutar: (esc: Escenario) => enviarJson<ResultadoEjecucion>(`${Q}/ejecutar`, "POST", esc),
  /** Ejecuta un escenario guardado con su propia versión de datos (`version_vigente` dice si sigue siendo la vigente). */
  ejecutarGuardado: (id: string, signal?: AbortSignal) => getJson<ResultadoEjecucion>(`${Q}/escenarios/${encodeURIComponent(id)}/ejecutar`, signal),
  listar: (signal?: AbortSignal) => getJson<EscenarioGuardado[]>(`${Q}/escenarios`, signal),
  guardar: (esc: Escenario) => enviarJson<EscenarioGuardado>(`${Q}/escenarios`, "POST", esc),
  actualizar: (id: string, esc: Escenario) => enviarJson<EscenarioGuardado>(`${Q}/escenarios/${encodeURIComponent(id)}`, "PUT", esc),
  duplicar: (id: string) => enviarJson<EscenarioGuardado>(`${Q}/escenarios/${encodeURIComponent(id)}/duplicar`, "POST", {}),
  archivar: (id: string) => enviarSinRespuesta(`${Q}/escenarios/${encodeURIComponent(id)}/archivar`),
  /** Ruta de descarga del escenario guardado; la descarga debe pedirse con el token de la sesión. */
  exportarUrl: (id: string, formato: FormatoExportacion) => `${API_BASE_URL}${Q}/escenarios/${encodeURIComponent(id)}/exportar?formato=${formato}`,
  validacion: (signal?: AbortSignal) => getJson<Validacion>(`${Q}/validacion`, signal),
};
