// Pruebas del cliente del motor en el navegador con un worker falso: arranque, respuestas, errores de palanca, cancelación y reintento.
import assert from "node:assert/strict";
import { describe, it } from "node:test";

import { esCancelacion, NeuralError } from "../neural";
import { ErrorValidacion } from "../quantumErrores";
import { ClienteMotor, type WorkerLike } from "../quantumMotorCliente";
import { almacenMotor, crearAlmacenMotor } from "../quantumMotorEstado";
import type { MensajeAlWorker, MensajeDelWorker } from "../quantumMotorProtocolo";

class WorkerFalso implements WorkerLike {
  onmessage: WorkerLike["onmessage"] = null;
  onerror: WorkerLike["onerror"] = null;
  enviados: MensajeAlWorker[] = [];
  terminado = false;
  /** Responde solo (como un worker listo) a cada petición con `responder`. */
  autoListo = true;
  responder: ((m: Extract<MensajeAlWorker, { tipo: "peticion" }>) => MensajeDelWorker) | null = null;
  postMessage(m: MensajeAlWorker) {
    this.enviados.push(m);
    if (m.tipo === "paquete" && this.autoListo) queueMicrotask(() => this.emitir({ tipo: "listo", versiones: { datos: "d1", motor: "m1" } }));
    if (m.tipo === "peticion" && this.responder) { const r = this.responder(m); queueMicrotask(() => this.emitir(r)); }
  }
  terminate() { this.terminado = true; }
  emitir(m: MensajeDelWorker) { this.onmessage?.({ data: m }); }
  get peticiones() { return this.enviados.filter((m) => m.tipo === "peticion"); }
}

function armar(paquete: () => Promise<string> = async () => "{}") {
  const workers: WorkerFalso[] = [];
  const almacen = crearAlmacenMotor();
  const cliente = new ClienteMotor({
    crearWorker: () => { const w = new WorkerFalso(); workers.push(w); return w; },
    cargarPaquete: paquete, urlFuentes: "/quantum-py/", urlPyodide: "https://cdn/x/", publicar: almacen.publicar,
  });
  return { cliente, workers, almacen };
}
const eco = (m: { peticion: { id: number; tipo: string; carga?: unknown } }): MensajeDelWorker => ({ tipo: "respuesta", respuesta: { id: m.peticion.id, ok: true, datos: { tipo: m.peticion.tipo, carga: m.peticion.carga } } });

describe("ClienteMotor", () => {
  it("starts one worker, sends the package and resolves the request with the response data", async () => {
    const { cliente, workers, almacen } = armar(async () => '{"formato":1}');
    const r = cliente.solicitar<{ tipo: string }>("base", { tipo: "ucn", valor: "" });
    await new Promise((res) => setTimeout(res, 0));
    workers[0].responder = eco;
    const r2 = cliente.solicitar<{ tipo: string }>("validacion");
    assert.equal((await r2).tipo, "validacion");
    assert.equal(workers.length, 1);
    assert.deepEqual(workers[0].enviados.slice(0, 2), [{ tipo: "iniciar", urlFuentes: "/quantum-py/", urlPyodide: "https://cdn/x/" }, { tipo: "paquete", paqueteJson: '{"formato":1}' }]);
    assert.equal(almacen.leer().fase, "listo");
    assert.deepEqual(await cliente.versiones(), { datos: "d1", motor: "m1" });
    workers[0].emitir({ tipo: "respuesta", respuesta: { id: 1, ok: true, datos: { tipo: "base" } } });
    assert.equal((await r).tipo, "base");
  });

  it("turns a lever error into an ErrorValidacion (422 with its field), like the backend", async () => {
    const { cliente, workers } = armar();
    const p = cliente.solicitar("ejecutar", { escenario: {} });
    await new Promise((res) => setTimeout(res, 0));
    workers[0].responder = (m) => ({ tipo: "respuesta", respuesta: { id: m.peticion.id, ok: false, error: { codigo: "palanca", campo: "palancas", mensaje: "Valor fuera de rango." } } });
    const q = cliente.solicitar("ejecutar", { escenario: {} });
    await assert.rejects(q, (e: unknown) => e instanceof ErrorValidacion && e.status === 422 && e.campo === "palancas" && e.message === "Valor fuera de rango.");
    workers[0].emitir({ tipo: "respuesta", respuesta: { id: 1, ok: true, datos: null } });
    await p;
  });

  it("rejects with AbortError (what the UI tolerates) when the page aborts, and tells the worker", async () => {
    const { cliente, workers } = armar();
    await (async () => { const c = cliente.solicitar("validacion"); await new Promise((res) => setTimeout(res, 0)); workers[0].emitir({ tipo: "respuesta", respuesta: { id: 1, ok: true, datos: 1 } }); await c; })();
    const ctrl = new AbortController();
    const p = cliente.solicitar("ejecutar", {}, ctrl.signal);
    await new Promise((res) => setTimeout(res, 0));
    ctrl.abort();
    await assert.rejects(p, (e: unknown) => esCancelacion(e));
    assert.deepEqual(workers[0].enviados.filter((m) => m.tipo === "cancelar"), [{ tipo: "cancelar", id: 2 }]);
  });

  it("a response of a request the page already cancelled is ignored", async () => {
    const { cliente, workers } = armar();
    const ctrl = new AbortController();
    const p = cliente.solicitar("ejecutar", {}, ctrl.signal);
    await new Promise((res) => setTimeout(res, 0));
    ctrl.abort();
    await assert.rejects(p, esCancelacion);
    assert.doesNotThrow(() => workers[0].emitir({ tipo: "respuesta", respuesta: { id: 1, ok: true, datos: 1 } }));
  });

  it("maps a superseded request (cancelada from the worker) to AbortError", async () => {
    const { cliente, workers } = armar();
    const p = cliente.solicitar("ejecutar", {});
    await new Promise((res) => setTimeout(res, 0));
    workers[0].emitir({ tipo: "respuesta", respuesta: { id: 1, ok: false, error: { codigo: "cancelada", mensaje: "x" } } });
    await assert.rejects(p, esCancelacion);
  });

  it("an aborted signal never starts the engine", async () => {
    const { cliente, workers } = armar();
    const ctrl = new AbortController();
    ctrl.abort();
    await assert.rejects(cliente.solicitar("base", {}, ctrl.signal), esCancelacion);
    assert.equal(workers.length, 0);
  });

  it("a package download failure rejects with that error, stops the worker and allows a retry with a new worker", async () => {
    let intento = 0;
    const { cliente, workers, almacen } = armar(async () => { if (++intento === 1) throw new NeuralError(403, "Tu cuenta no tiene acceso a DAI Simulador."); return "{}"; });
    await assert.rejects(cliente.solicitar("base", {}), (e: unknown) => e instanceof NeuralError && e.status === 403);
    assert.equal(workers[0].terminado, true);
    assert.equal(almacen.leer().fase, "error");
    const p = cliente.solicitar("validacion");
    await new Promise((res) => setTimeout(res, 0));
    assert.equal(workers.length, 2);
    workers[1].emitir({ tipo: "respuesta", respuesta: { id: 1, ok: true, datos: 5 } });
    assert.equal(await p, 5);
  });

  it("an incompatible package at start shows the clear message and fails the pending requests", async () => {
    const { cliente, workers } = armar();
    const p = cliente.solicitar("base", {});
    workers[0].postMessage = () => undefined;
    await new Promise((res) => setTimeout(res, 0));
    workers[0].emitir({ tipo: "fallo_inicio", error: { codigo: "paquete", mensaje: "El paquete de datos no corresponde a esta versión del motor." } });
    await assert.rejects(p, (e: unknown) => e instanceof NeuralError && e.message === "El paquete de datos no corresponde a esta versión del motor.");
  });

  it("publishes the load steps in order", async () => {
    const { cliente, workers, almacen } = armar();
    void cliente.solicitar("base", {}).catch(() => undefined);
    workers[0].autoListo = false;
    await new Promise((res) => setTimeout(res, 0));
    workers[0].emitir({ tipo: "progreso", paso: "motor" });
    assert.deepEqual(almacen.leer().hechos.slice(), ["paquete", "motor"]);
    assert.equal(almacen.leer().fase, "cargando");
    assert.equal(almacenMotor.leer().fase, "inactivo");
  });
});
