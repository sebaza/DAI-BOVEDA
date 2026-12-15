// Pruebas del protocolo del motor en el navegador: cola de «la última gana» y traducción de las respuestas de Python.
import assert from "node:assert/strict";
import { describe, it } from "node:test";

import { ColaMotor, MENSAJE_ERROR_MOTOR, respuestaCancelada, respuestaDePython, ULTIMA_GANA, urlFuentesQuantum, type Peticion } from "../quantumMotorProtocolo";

const p = (id: number, tipo: Peticion["tipo"]): Peticion => ({ id, tipo });

describe("ColaMotor", () => {
  it("only the newest pending ejecutar runs and the superseded ids are reported", () => {
    const c = new ColaMotor();
    assert.deepEqual(c.encolar(p(1, "ejecutar")), []);
    assert.deepEqual(c.encolar(p(2, "ejecutar")), [1]);
    assert.deepEqual(c.encolar(p(3, "ejecutar")), [2]);
    assert.equal(c.siguiente()?.id, 3);
    assert.equal(c.siguiente(), undefined);
  });
  it("supersedes per kind: a newer base does not drop an ejecutar", () => {
    const c = new ColaMotor();
    c.encolar(p(1, "ejecutar"));
    c.encolar(p(2, "base"));
    assert.deepEqual(c.encolar(p(3, "base")), [2]);
    assert.deepEqual([c.siguiente()?.id, c.siguiente()?.id], [1, 3]);
  });
  it("never drops exports or validation: they run in arrival order", () => {
    const c = new ColaMotor();
    for (const [i, t] of (["exportar_csv", "exportar_json", "exportar_csv", "validacion", "validacion"] as const).entries()) assert.deepEqual(c.encolar(p(i, t)), []);
    assert.equal(c.cantidad, 5);
    assert.deepEqual([0, 1, 2, 3, 4].map(() => c.siguiente()?.id), [0, 1, 2, 3, 4]);
  });
  it("cancel removes a pending request and says whether it was still pending", () => {
    const c = new ColaMotor();
    c.encolar(p(1, "ejecutar"));
    assert.equal(c.cancelar(1), true);
    assert.equal(c.cancelar(1), false);
    assert.equal(c.siguiente(), undefined);
  });
});

describe("ColaMotor y el asistente de texto", () => {
  it("never drops an assistant request: they are one-off actions, not «the last wins»", () => {
    const c = new ColaMotor();
    for (const [i, t] of (["asistente_mensaje", "asistente_propuesta", "asistente_mensaje", "asistente_propuesta"] as const).entries()) assert.deepEqual(c.encolar(p(i, t)), []);
    assert.equal(c.encolar(p(10, "ejecutar")).length, 0);
    assert.deepEqual([0, 1, 2, 3, 10].map(() => c.siguiente()?.id), [0, 1, 2, 3, 10]);
    assert.ok(!ULTIMA_GANA.has("asistente_mensaje") && !ULTIMA_GANA.has("asistente_propuesta"));
  });
});

describe("ColaMotor y el barrido", () => {
  it("never drops a pending barrido when a base or ejecutar arrives, nor when another barrido does", () => {
    const c = new ColaMotor();
    c.encolar(p(1, "barrido"));
    assert.deepEqual(c.encolar(p(2, "base")), []);
    assert.deepEqual(c.encolar(p(3, "ejecutar")), []);
    assert.deepEqual(c.encolar(p(4, "barrido")), []);
    assert.deepEqual(c.encolar(p(5, "base")), [2]);
    assert.deepEqual([1, 2, 3, 4].map(() => c.siguiente()?.id), [1, 3, 4, 5]);
  });
  it("a newer base or ejecutar is not dropped by a pending barrido either", () => {
    const c = new ColaMotor();
    c.encolar(p(1, "ejecutar"));
    assert.deepEqual(c.encolar(p(2, "barrido")), []);
    assert.deepEqual(c.encolar(p(3, "ejecutar")), [1]);
    assert.deepEqual([c.siguiente()?.id, c.siguiente()?.id], [2, 3]);
  });
  it("cancel removes a pending barrido batch by id", () => {
    const c = new ColaMotor();
    c.encolar(p(1, "barrido"));
    assert.equal(c.cancelar(1), true);
    assert.equal(c.cantidad, 0);
  });
});

describe("respuestaCancelada / respuestaDePython", () => {
  it("builds a cancellation response with the request id", () => {
    const r = respuestaCancelada(7);
    assert.equal(r.id, 7);
    assert.equal(r.ok, false);
    if (!r.ok) assert.equal(r.error.codigo, "cancelada");
  });
  it("passes the data of an ok response", () => {
    assert.deepEqual(respuestaDePython(1, '{"ok":true,"datos":{"x":1}}'), { id: 1, ok: true, datos: { x: 1 } });
  });
  it("keeps the lever error message and field (the same detail the backend sends in its 422)", () => {
    const r = respuestaDePython(2, '{"ok":false,"error":{"codigo":"palanca","campo":"palancas","mensaje":"El año debe estar entre 2026 y 2030."}}');
    assert.deepEqual(r, { id: 2, ok: false, error: { codigo: "palanca", mensaje: "El año debe estar entre 2026 y 2030.", campo: "palancas" } });
  });
  it("maps an incompatible package to its own code with the clear message", () => {
    const r = respuestaDePython(3, '{"ok":false,"error":{"codigo":"paquete","mensaje":""}}');
    assert.equal(r.ok, false);
    if (!r.ok) {
      assert.equal(r.error.codigo, "paquete");
      assert.equal(r.error.mensaje, "El paquete de datos no corresponde a esta versión del motor.");
    }
  });
  it("turns unreadable text or an unknown code into a generic engine error (never leaks a Python traceback)", () => {
    for (const t of ["", "Traceback (most recent call last)", '{"ok":false,"error":{"codigo":"zzz","mensaje":"Traceback..."}}'.replace("Traceback...", "")]) {
      const r = respuestaDePython(4, t);
      assert.equal(r.ok, false);
      if (!r.ok) {
        assert.equal(r.error.codigo, "motor");
        assert.equal(r.error.mensaje, MENSAJE_ERROR_MOTOR);
      }
    }
  });
});

describe("urlFuentesQuantum", () => {
  it("builds the sources URL with the Next basePath (public files do not get it automatically)", () => {
    assert.equal(urlFuentesQuantum("https://sitio.test", ""), "https://sitio.test/quantum-py/");
    assert.equal(urlFuentesQuantum("https://sitio.test/", "/boveda/"), "https://sitio.test/boveda/quantum-py/");
  });
});
