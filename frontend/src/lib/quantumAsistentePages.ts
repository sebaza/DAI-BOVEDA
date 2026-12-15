// Asistente de texto de DAI Quantum en GitHub Pages (D144): el navegador arma con el motor (Pyodide) la parte de datos del mensaje, `wh-api` (que guarda
// la clave de IA y las instrucciones) llama al servicio y el motor valida la respuesta. Aparte de quantumNavegador.ts para poder probarlo sin worker ni DOM.
//
//   GET  /simulador/quantum/asistente           -> { disponible, version_datos, historia_finanzas }   (cualquier falla: no disponible, sin error visible)
//   POST /simulador/quantum/asistente/consulta  -> { respuesta, modelo }   (422, 409, 429 y 503 con un `detail` en español)
import { authHeaders, errorDeRespuesta, NeuralError } from "./neural";
import type { PropuestaTexto, SolicitudAsistente } from "./quantum";
import { ErrorValidacion } from "./quantumErrores";
import { QUANTUM_TEXTOS } from "./quantumTextos";

const RUTA = "/simulador/quantum/asistente";
const MODULO = "DAI Simulador";
/** Largo máximo de un `detail` del servidor que se muestra tal cual (el mismo tope que los 422 de Quantum). */
const MAX_DETALLE = 300;
const TX = QUANTUM_TEXTOS.texto.errores;

/** La parte del motor que usa el asistente (la implementa `ClienteMotor`). Con `signal`, cancelar rechaza con `AbortError`. */
export interface MotorAsistente {
  solicitar<T>(tipo: "asistente_mensaje" | "asistente_propuesta", carga: unknown, signal?: AbortSignal): Promise<T>;
}

export interface DependenciasAsistente {
  motor: () => MotorAsistente;
  /** Origen de la API de Pages (sin barra final). */
  base: string;
  /** Solo el modo Pages (`NEXT_PUBLIC_MODO === "pages"`): con el indicador de pruebas del motor en local no hay `wh-api` ni esta ruta. */
  habilitado: boolean;
  /** Para las pruebas; por defecto, `fetch` global. */
  pedir?: typeof fetch;
}

interface Contexto { version_datos: string; historia_finanzas: unknown }
interface RespuestaConsulta { respuesta: unknown; modelo: unknown }
interface Mensaje { version_datos: string; mensaje: unknown }

const cancelacion = () => new DOMException("Petición cancelada.", "AbortError");

/** El `detail` del servidor cuando es un texto corto (los mensajes en español de wh-api); `null` si no lo es. */
async function detalleCorto(res: Response): Promise<string | null> {
  try {
    const d = ((await res.clone().json()) as { detail?: unknown }).detail;
    return typeof d === "string" && d.trim() !== "" && d.length <= MAX_DETALLE ? d : null;
  } catch {
    return null;
  }
}

async function errorValidacion(res: Response): Promise<ErrorValidacion | null> {
  try {
    const d = ((await res.clone().json()) as { detail?: { campo?: unknown; mensaje?: unknown } }).detail;
    if (typeof d?.mensaje !== "string" || d.mensaje === "" || d.mensaje.length > MAX_DETALLE) return null;
    return new ErrorValidacion(typeof d.campo === "string" ? d.campo : "", d.mensaje);
  } catch {
    return null;
  }
}

export function crearAsistente(dep: DependenciasAsistente) {
  const pedir = (url: string, init: RequestInit) => (dep.pedir ?? fetch)(url, init);
  let contexto: Contexto | null = null;

  /** Lee la disponibilidad y guarda la versión de datos y la historia de finanzas. Sin errores visibles: devuelve `null` ante cualquier falla. */
  async function leerContexto(signal?: AbortSignal): Promise<Contexto | null> {
    if (!dep.habilitado) return null;
    try {
      // Sin `errorDeRespuesta`: un 401 aquí no debe cerrar la sesión ni borrar el token (las demás consultas de la página ya lo hacen cuando corresponde).
      const res = await pedir(`${dep.base}${RUTA}`, { headers: authHeaders(), cache: "no-store", credentials: "omit", signal });
      if (!res.ok) return null;
      const d = (await res.json()) as { disponible?: unknown; version_datos?: unknown; historia_finanzas?: unknown };
      return d.disponible === true && typeof d.version_datos === "string" && d.version_datos !== ""
        ? { version_datos: d.version_datos, historia_finanzas: d.historia_finanzas ?? null }
        : null;
    } catch {
      return null;
    }
  }

  async function disponible(signal?: AbortSignal): Promise<boolean> {
    contexto = await leerContexto(signal);
    return contexto !== null;
  }

  /** Errores de la consulta como los espera la interfaz: 422 con el mensaje del servidor, 401 como sesión vencida y 409, 429 y 503 con su texto. */
  async function errorDeConsulta(res: Response): Promise<Error> {
    if (res.status === 422) return (await errorValidacion(res)) ?? (await errorDeRespuesta(res, MODULO));
    if (res.status === 409) {
      contexto = null;
      return new NeuralError(409, TX.versionCambio);
    }
    if (res.status === 429) return new NeuralError(429, (await detalleCorto(res)) ?? TX.limite);
    if (res.status === 503) return new NeuralError(503, (await detalleCorto(res)) ?? TX.noDisponible);
    return errorDeRespuesta(res, MODULO);
  }

  async function sugerir(solicitud: SolicitudAsistente, signal?: AbortSignal): Promise<PropuestaTexto> {
    if (!dep.habilitado) throw new NeuralError(503, TX.noDisponible);
    if (signal?.aborted) throw cancelacion();
    const ctx = contexto ?? (await leerContexto(signal));
    if (signal?.aborted) throw cancelacion();
    if (!ctx) throw new NeuralError(503, TX.noDisponible);
    contexto = ctx;
    const motor = dep.motor();
    const armado = await motor.solicitar<Mensaje>("asistente_mensaje", { solicitud, historia_finanzas: ctx.historia_finanzas }, signal);
    // El motor y el servidor deben hablar de la misma versión de datos: si no, se avisa antes de pagar una consulta que no se podría validar.
    if (armado.version_datos !== ctx.version_datos) {
      contexto = null;
      throw new NeuralError(409, TX.versionCambio);
    }
    const headers = authHeaders();
    headers.set("Content-Type", "application/json");
    const res = await pedir(`${dep.base}${RUTA}/consulta`, {
      method: "POST", headers, cache: "no-store", credentials: "omit", signal,
      body: JSON.stringify({ version_datos: armado.version_datos, mensaje: armado.mensaje }),
    });
    if (!res.ok) throw await errorDeConsulta(res);
    let cuerpo: RespuestaConsulta;
    try {
      cuerpo = (await res.json()) as RespuestaConsulta;
    } catch {
      throw new NeuralError(503, TX.noDisponible);
    }
    return motor.solicitar<PropuestaTexto>("asistente_propuesta", {
      solicitud, historia_finanzas: ctx.historia_finanzas, respuesta: cuerpo.respuesta, modelo: typeof cuerpo.modelo === "string" ? cuerpo.modelo : null,
    }, signal);
  }

  return { disponible, sugerir };
}
