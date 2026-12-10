// Cliente del motor de DAI Quantum en el navegador (D137): habla con el Web Worker (Pyodide) con el protocolo de quantumMotorProtocolo.
// El worker y la descarga del paquete se inyectan para probarlo sin navegador. Una cancelación de la página (AbortSignal) rechaza con
// `AbortError`, igual que `fetch`, que es lo que la interfaz ya tolera.
import { NeuralError } from "./neural";
import { ErrorValidacion } from "./quantumErrores";
import type { EventoMotor } from "./quantumMotorEstado";
import type { ErrorMotor, MensajeAlWorker, MensajeDelWorker, Peticion, TipoPeticion } from "./quantumMotorProtocolo";

export interface WorkerLike {
  postMessage(m: MensajeAlWorker): void;
  terminate(): void;
  onmessage: ((e: { data: MensajeDelWorker }) => void) | null;
  onerror: ((e: unknown) => void) | null;
}

export interface OpcionesCliente {
  crearWorker: () => WorkerLike;
  /** Descarga el paquete de datos (texto JSON) con el token de la sesión. Sus errores salen tal cual (401, 403, 404...). */
  cargarPaquete: () => Promise<string>;
  urlFuentes: string;
  urlPyodide: string;
  publicar?: (ev: EventoMotor) => void;
}

const MENSAJE_NO_ARRANCA = "No se pudo preparar el motor de cálculo en su navegador. Recargue la página e intente nuevamente.";

const cancelacion = () => new DOMException("Petición cancelada.", "AbortError");

/** Error del motor como lo ve la interfaz: una palanca inválida es un 422 con su campo (como el del backend); lo demás, un error con mensaje apto para mostrar. */
export function errorDeMotor(e: ErrorMotor): Error {
  if (e.codigo === "cancelada") return cancelacion();
  if (e.codigo === "palanca") return new ErrorValidacion(e.campo ?? "", e.mensaje);
  return new NeuralError(500, e.mensaje);
}

interface Pendiente { resolve: (v: unknown) => void; reject: (e: unknown) => void }

export class ClienteMotor {
  private worker: WorkerLike | null = null;
  private inicio: Promise<void> | null = null;
  private pendientes = new Map<number, Pendiente>();
  private contador = 0;
  private versionesCargadas: { datos: string; motor: string } | null = null;
  private alIniciar: { ok: () => void; falla: (e: unknown) => void } | null = null;

  constructor(private readonly op: OpcionesCliente) {}

  /** Arranca el worker una sola vez (y de nuevo tras un fallo, para «Reintentar»). */
  private asegurar(): Promise<void> {
    if (this.inicio) return this.inicio;
    const publicar = this.op.publicar ?? (() => undefined);
    publicar({ tipo: "inicia" });
    const p = new Promise<void>((resolve, reject) => {
      const w = this.op.crearWorker();
      this.worker = w;
      this.alIniciar = { ok: resolve, falla: reject };
      w.onmessage = (e) => this.alRecibir(e.data);
      w.onerror = () => this.fallarTodo(new NeuralError(500, MENSAJE_NO_ARRANCA));
      w.postMessage({ tipo: "iniciar", urlFuentes: this.op.urlFuentes, urlPyodide: this.op.urlPyodide });
      this.op.cargarPaquete().then(
        (paqueteJson) => {
          if (this.worker === w) w.postMessage({ tipo: "paquete", paqueteJson });
          publicar({ tipo: "paso", paso: "paquete" });
        },
        (e: unknown) => this.fallarTodo(e),
      );
    });
    this.inicio = p;
    p.catch(() => undefined);
    return p;
  }

  private fallarTodo(error: unknown) {
    const mensaje = error instanceof Error && error.message ? error.message : MENSAJE_NO_ARRANCA;
    this.op.publicar?.({ tipo: "falla", mensaje });
    this.worker?.terminate();
    this.worker = null;
    this.inicio = null;
    this.alIniciar?.falla(error);
    this.alIniciar = null;
    const pend = [...this.pendientes.values()];
    this.pendientes.clear();
    for (const p of pend) p.reject(error);
  }

  private alRecibir(m: MensajeDelWorker) {
    if (m.tipo === "progreso") this.op.publicar?.({ tipo: "paso", paso: m.paso });
    else if (m.tipo === "listo") {
      this.versionesCargadas = m.versiones;
      this.op.publicar?.({ tipo: "listo" });
      this.alIniciar?.ok();
      this.alIniciar = null;
    } else if (m.tipo === "fallo_inicio") this.fallarTodo(errorDeMotor(m.error));
    else {
      const p = this.pendientes.get(m.respuesta.id);
      if (!p) return; // ya cancelada por la página
      this.pendientes.delete(m.respuesta.id);
      if (m.respuesta.ok) p.resolve(m.respuesta.datos);
      else p.reject(errorDeMotor(m.respuesta.error));
    }
  }

  /** Versiones de datos y de motor del paquete cargado (arranca el motor si aún no lo está). */
  async versiones(signal?: AbortSignal): Promise<{ datos: string; motor: string }> {
    if (signal?.aborted) throw cancelacion();
    await this.asegurar();
    if (!this.versionesCargadas) throw new NeuralError(500, MENSAJE_NO_ARRANCA);
    return this.versionesCargadas;
  }

  async solicitar<T>(tipo: TipoPeticion, carga?: unknown, signal?: AbortSignal): Promise<T> {
    if (signal?.aborted) throw cancelacion();
    // Aborta también mientras el motor aún se prepara.
    const aborto = signal ? new Promise<never>((_, rechazar) => signal.addEventListener("abort", () => rechazar(cancelacion()), { once: true })) : null;
    await (aborto ? Promise.race([this.asegurar(), aborto]) : this.asegurar());
    if (signal?.aborted || !this.worker) throw cancelacion();
    const id = ++this.contador;
    const peticion: Peticion = { id, tipo, carga };
    const w = this.worker;
    return new Promise<T>((resolve, reject) => {
      this.pendientes.set(id, { resolve: resolve as (v: unknown) => void, reject });
      signal?.addEventListener("abort", () => {
        if (!this.pendientes.delete(id)) return;
        w.postMessage({ tipo: "cancelar", id });
        reject(cancelacion());
      }, { once: true });
      w.postMessage({ tipo: "peticion", peticion });
    });
  }
}
