// Protocolo entre la página y el Web Worker que corre el motor de DAI Quantum con Pyodide (D137), y la cola de peticiones del worker.
// Puro: sin DOM ni Pyodide, para poder probarlo. El worker (src/workers/quantumMotor.worker.ts) y el cliente (quantumMotorCliente.ts) lo comparten.

export type TipoPeticion = "base" | "ejecutar" | "barrido" | "validacion" | "exportar_csv" | "exportar_json" | "asistente_mensaje" | "asistente_propuesta";

/** `carga` según el tipo: base `{tipo, valor}`; ejecutar y exportar `{escenario, vacantes_d131?}`; barrido la `SolicitudBarrido`; validacion sin carga;
 *  asistente_mensaje `{solicitud, historia_finanzas}` (responde `{version_datos, mensaje}`); asistente_propuesta `{solicitud, historia_finanzas, respuesta, modelo}` (responde la `Propuesta`). */
export interface Peticion { id: number; tipo: TipoPeticion; carga?: unknown }

/** `cancelada`: la petición la reemplazó otra más nueva (o la página la canceló); `palanca`: `ErrorPalanca` del motor (el mensaje es el del 422 del backend); `paquete`: paquete de datos incompatible; `motor`: cualquier otro fallo. */
export type CodigoError = "cancelada" | "palanca" | "paquete" | "motor";
export interface ErrorMotor { codigo: CodigoError; mensaje: string; campo?: string }

export type Respuesta = { id: number; ok: true; datos: unknown } | { id: number; ok: false; error: ErrorMotor };

// ---- Carga del motor (pasos que ve la persona la primera vez) ----
export const PASOS_CARGA = ["paquete", "motor", "bibliotecas", "fuentes", "datos"] as const;
export type PasoCarga = (typeof PASOS_CARGA)[number];

export type MensajeAlWorker =
  | { tipo: "iniciar"; urlFuentes: string; urlPyodide: string }
  /** El paquete de datos (JSON de `GET /simulador/quantum/paquete`) lo baja la página, con el token de la sesión, mientras el worker prepara Pyodide. */
  | { tipo: "paquete"; paqueteJson: string }
  | { tipo: "peticion"; peticion: Peticion }
  | { tipo: "cancelar"; id: number };

export type MensajeDelWorker =
  | { tipo: "progreso"; paso: PasoCarga }
  /** `versiones`: las del paquete cargado, para rotular los escenarios que se guardan en el navegador. */
  | { tipo: "listo"; versiones: { datos: string; motor: string } }
  | { tipo: "fallo_inicio"; error: ErrorMotor }
  | { tipo: "respuesta"; respuesta: Respuesta };

/** URL (con barra final) de las fuentes Python que sirve el sitio (`public/quantum-py`), con el `basePath` de Next si lo hay (los archivos de `public` no lo reciben solos). */
export const urlFuentesQuantum = (origen: string, basePath: string): string => `${origen.replace(/\/+$/, "")}${basePath.trim().replace(/\/+$/, "")}/quantum-py/`;

export const MENSAJE_PAQUETE_INCOMPATIBLE = "El paquete de datos no corresponde a esta versión del motor.";
export const MENSAJE_ERROR_MOTOR = "El motor de proyección no pudo completar el cálculo.";
export const MENSAJE_CANCELADA = "La petición fue reemplazada por una más reciente.";

/** Peticiones en las que solo importa la más nueva (el usuario mueve palancas o cambia de alcance): las pendientes anteriores se descartan. Las exportaciones y los lotes del barrido («Comparar dónde rinde») son acciones puntuales: nunca se descartan, ni siquiera cuando llega una `base` o una `ejecutar` (por eso `barrido` no está aquí). */
export const ULTIMA_GANA: ReadonlySet<TipoPeticion> = new Set<TipoPeticion>(["base", "ejecutar"]);

/**
 * Cola de peticiones del worker. El cálculo en Python bloquea el hilo; al terminar cada trabajo el worker cede el turno para recibir lo que llegó y
 * solo entonces pide `siguiente()`: así, si llegaron varias `ejecutar` mientras se calculaba una, solo corre la más nueva.
 */
export class ColaMotor {
  private pendientes: Peticion[] = [];

  /** Encola `p`; devuelve los ids de las pendientes del mismo tipo que reemplaza (hay que rechazarlas con `cancelada`). */
  encolar(p: Peticion): number[] {
    let reemplazadas: number[] = [];
    if (ULTIMA_GANA.has(p.tipo)) {
      reemplazadas = this.pendientes.filter((q) => q.tipo === p.tipo).map((q) => q.id);
      this.pendientes = this.pendientes.filter((q) => q.tipo !== p.tipo);
    }
    this.pendientes.push(p);
    return reemplazadas;
  }

  /** La página canceló `id`: si aún estaba pendiente se retira y devuelve `true` (si ya corría, no se puede interrumpir y su respuesta se ignora). */
  cancelar(id: number): boolean {
    const n = this.pendientes.length;
    this.pendientes = this.pendientes.filter((q) => q.id !== id);
    return this.pendientes.length < n;
  }

  siguiente(): Peticion | undefined {
    return this.pendientes.shift();
  }

  get cantidad(): number {
    return this.pendientes.length;
  }
}

export const respuestaCancelada = (id: number): Respuesta => ({ id, ok: false, error: { codigo: "cancelada", mensaje: MENSAJE_CANCELADA } });

/** Convierte lo que devuelve la función `despachar` de Python (texto JSON `{ok, datos}` o `{ok: false, error}`) en una `Respuesta` tipada; lo ilegible es un error del motor. */
export function respuestaDePython(id: number, texto: string): Respuesta {
  try {
    const d = JSON.parse(texto) as { ok?: unknown; datos?: unknown; error?: { codigo?: unknown; mensaje?: unknown; campo?: unknown } };
    if (d.ok === true) return { id, ok: true, datos: d.datos };
    const e = d.error;
    const codigo: CodigoError = e?.codigo === "palanca" || e?.codigo === "paquete" ? e.codigo : "motor";
    const mensaje = typeof e?.mensaje === "string" && e.mensaje !== "" ? e.mensaje : codigo === "paquete" ? MENSAJE_PAQUETE_INCOMPATIBLE : MENSAJE_ERROR_MOTOR;
    return { id, ok: false, error: { codigo, mensaje, ...(typeof e?.campo === "string" ? { campo: e.campo } : {}) } };
  } catch {
    return { id, ok: false, error: { codigo: "motor", mensaje: MENSAJE_ERROR_MOTOR } };
  }
}
