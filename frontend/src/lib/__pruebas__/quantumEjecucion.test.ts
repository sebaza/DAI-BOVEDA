// Tests of the execution state of DAI Quantum: which response may update the view, and the API error -> message mapping.
import assert from "node:assert/strict";
import { describe, it } from "node:test";

import { NeuralError } from "../neural";
import type { ResultadoEjecucion } from "../quantum";
import { ErrorValidacion } from "../quantumApi";
import { ejecucionInicial, falloBaseVisible, falloDe, reducirEjecucion } from "../quantumEjecucion";
import { QUANTUM_TEXTOS } from "../quantumTextos";

const res = (version: string) => ({ version_datos: version }) as unknown as ResultadoEjecucion;

describe("falloDe", () => {
  it("keeps status and message of API errors (401, 403, 404)", () => {
    for (const status of [401, 403, 404]) {
      const f = falloDe(new NeuralError(status, "msg"));
      assert.deepEqual(f, { mensaje: "msg", status, campo: null, titulo: null });
    }
  });
  it("keeps the field of a 422", () => {
    assert.deepEqual(falloDe(new ErrorValidacion("palancas", "m")), { mensaje: "m", status: 422, campo: "palancas", titulo: null });
  });
  it("a 503 while running a scenario means the audit failed, with its own title", () => {
    const f = falloDe(new NeuralError(503, "no configurado"), true);
    assert.equal(f.mensaje, QUANTUM_TEXTOS.pagina.auditoria);
    assert.equal(f.titulo, QUANTUM_TEXTOS.pagina.auditoriaTitulo);
  });
  it("a 503 that is not an execution keeps the server message and no custom title", () => {
    const f = falloDe(new NeuralError(503, "sin datos"));
    assert.equal(f.mensaje, "sin datos");
    assert.equal(f.titulo, null);
  });
  it("a network failure has no status and the connection copy", () => {
    assert.deepEqual(falloDe(new TypeError("fetch failed")), { mensaje: QUANTUM_TEXTOS.pagina.sinConexion, status: null, campo: null, titulo: null });
  });
});

describe("reducirEjecucion", () => {
  const inicio = ejecucionInicial("ucn|");
  it("applies the response of the latest request", () => {
    const e = reducirEjecucion(reducirEjecucion(inicio, { tipo: "inicia", id: 1 }), { tipo: "ok", id: 1, resultado: res("a"), alcance: "ucn|" });
    assert.equal(e.fase, "ok");
    assert.equal(e.resultado?.version_datos, "a");
  });
  it("a stale response never overwrites a newer one", () => {
    let e = reducirEjecucion(inicio, { tipo: "inicia", id: 1 });
    e = reducirEjecucion(e, { tipo: "inicia", id: 2 });
    e = reducirEjecucion(e, { tipo: "ok", id: 2, resultado: res("nueva"), alcance: "ucn|" });
    e = reducirEjecucion(e, { tipo: "ok", id: 1, resultado: res("vieja"), alcance: "ucn|" });
    assert.equal(e.resultado?.version_datos, "nueva");
  });
  it("a stale response is discarded while the newer request is still in flight", () => {
    let e = reducirEjecucion(inicio, { tipo: "inicia", id: 1 });
    e = reducirEjecucion(e, { tipo: "inicia", id: 2 });
    e = reducirEjecucion(e, { tipo: "ok", id: 1, resultado: res("vieja"), alcance: "ucn|" });
    assert.equal(e.fase, "cargando");
    assert.equal(e.resultado, null);
  });
  it("a stale error is discarded", () => {
    let e = reducirEjecucion(inicio, { tipo: "inicia", id: 1 });
    e = reducirEjecucion(e, { tipo: "inicia", id: 2 });
    e = reducirEjecucion(e, { tipo: "falla", id: 1, error: new NeuralError(500, "x"), alcance: "ucn|" });
    assert.equal(e.fase, "cargando");
  });
  it("an abort is not surfaced as an error", () => {
    const e0 = reducirEjecucion(inicio, { tipo: "inicia", id: 1 });
    const e = reducirEjecucion(e0, { tipo: "falla", id: 1, error: new DOMException("abortado", "AbortError"), alcance: "ucn|" });
    assert.equal(e, e0);
  });
  it("an error clears the result so old figures are never shown as fresh", () => {
    let e = reducirEjecucion(reducirEjecucion(inicio, { tipo: "inicia", id: 1 }), { tipo: "ok", id: 1, resultado: res("a"), alcance: "ucn|" });
    e = reducirEjecucion(e, { tipo: "inicia", id: 2 });
    assert.equal(e.resultado?.version_datos, "a");      // kept (dimmed by the view) only while in flight
    e = reducirEjecucion(e, { tipo: "falla", id: 2, error: new NeuralError(503, "x"), alcance: "ucn|" });
    assert.equal(e.fase, "error");
    assert.equal(e.resultado, null);
    assert.equal(e.fallo?.titulo, QUANTUM_TEXTOS.pagina.auditoriaTitulo);
  });
});

describe("falloBaseVisible", () => {
  const fallo = { mensaje: "x", status: 500, campo: null, titulo: null };
  const deA = { clave: "sede|A", fallo };
  it("shows the error only for the scope it belongs to", () => {
    assert.equal(falloBaseVisible(deA, "sede|A", true, false), fallo);
  });
  it("hides an error of scope A after switching to B, even if B has its base", () => {
    assert.equal(falloBaseVisible(deA, "ucn|", true, true), null);
    assert.equal(falloBaseVisible(deA, "sede|B", true, false), null);
  });
  it("shows it again (retryable) on returning to A while A still has no base, not once A has it", () => {
    assert.equal(falloBaseVisible(deA, "sede|A", true, false), fallo);
    assert.equal(falloBaseVisible(deA, "sede|A", true, true), null);
  });
  it("shows no error for an incomplete scope", () => {
    assert.equal(falloBaseVisible({ clave: "sede|", fallo }, "sede|", false, false), null);
  });
  it("shows nothing without an error", () => {
    assert.equal(falloBaseVisible(null, "ucn|", true, false), null);
  });
});
