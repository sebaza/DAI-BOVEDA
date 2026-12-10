// Pruebas del estado de preparación del motor (pasos de la carga y almacén observable).
import assert from "node:assert/strict";
import { describe, it } from "node:test";

import { crearAlmacenMotor, ESTADO_MOTOR_INICIAL, reducirEstadoMotor } from "../quantumMotorEstado";

describe("reducirEstadoMotor", () => {
  it("collects steps once and in protocol order regardless of arrival order", () => {
    let e = reducirEstadoMotor(ESTADO_MOTOR_INICIAL, { tipo: "inicia" });
    e = reducirEstadoMotor(e, { tipo: "paso", paso: "bibliotecas" });
    e = reducirEstadoMotor(e, { tipo: "paso", paso: "paquete" });
    const mismo = reducirEstadoMotor(e, { tipo: "paso", paso: "paquete" });
    assert.equal(mismo, e);
    assert.deepEqual(e.hechos, ["paquete", "bibliotecas"]);
    assert.equal(e.fase, "cargando");
  });
  it("marks ready with every step done, and keeps the steps already done on failure", () => {
    const listo = reducirEstadoMotor(ESTADO_MOTOR_INICIAL, { tipo: "listo" });
    assert.equal(listo.fase, "listo");
    assert.equal(listo.hechos.length, 5);
    const f = reducirEstadoMotor(reducirEstadoMotor(reducirEstadoMotor(ESTADO_MOTOR_INICIAL, { tipo: "inicia" }), { tipo: "paso", paso: "motor" }), { tipo: "falla", mensaje: "x" });
    assert.deepEqual([f.fase, f.error, f.hechos.slice()], ["error", "x", ["motor"]]);
  });
});

describe("crearAlmacenMotor", () => {
  it("notifies subscribers only when the state changes and stops after unsubscribing", () => {
    const a = crearAlmacenMotor();
    let n = 0;
    const baja = a.suscribir(() => { n++; });
    a.publicar({ tipo: "inicia" });
    a.publicar({ tipo: "paso", paso: "motor" });
    a.publicar({ tipo: "paso", paso: "motor" });
    assert.equal(n, 2);
    baja();
    a.publicar({ tipo: "listo" });
    assert.equal(n, 2);
  });
});
