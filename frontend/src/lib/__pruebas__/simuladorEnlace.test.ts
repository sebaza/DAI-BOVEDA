// Tests of the URL state of DAI Simulador: tab, scope and horizon.
import assert from "node:assert/strict";
import { describe, it } from "node:test";

import type { CatalogoPrograma } from "../quantum";
import { ENLACE_INICIAL, escribirEnlace, leerEnlace, leerVista } from "../simuladorEnlace";

const prog = (cod: string, facultad: string, sede: string): CatalogoPrograma => ({ cod_programa: cod, nombre: cod, facultad, sede, duracion_nominal_sem: 10, fuente: null });
const CATALOGO = [prog("A1", "Ciencias", "Antofagasta"), prog("B2", "Medicina, Salud & Vida", "Coquimbo")];
const HORIZONTES = [5, 10, 15];
const leer = (q: string) => leerEnlace(q, CATALOGO, HORIZONTES);

describe("enlace del simulador", () => {
  it("omits every default", () => {
    assert.equal(escribirEnlace(ENLACE_INICIAL), "");
    assert.deepEqual(leer(""), ENLACE_INICIAL);
  });
  it("round trips tab, scope with several values and horizon", () => {
    const e = { vista: "finanzas" as const, tipo: "facultad" as const, valores: ["Ciencias", "Medicina, Salud & Vida"], horizonte: 5 };
    assert.deepEqual(leer(escribirEnlace(e)), e);
    assert.equal(leerVista(escribirEnlace(e)), "finanzas");
  });
  it("leaves out a scope that has no value yet", () => {
    assert.equal(escribirEnlace({ ...ENLACE_INICIAL, tipo: "carreras" }), "");
  });
  it("ignores invalid values", () => {
    assert.deepEqual(leer("?vista=otra&alcance=planeta&valor=X&horizonte=7"), ENLACE_INICIAL);
    assert.deepEqual(leer("?alcance=carreras&valor=ZZ"), ENLACE_INICIAL);
    assert.deepEqual(leer("?alcance=carreras&valor=ZZ&valor=A1&valor=A1").valores, ["A1"]);
    assert.deepEqual(leer("?alcance=sede&valor=Antofagasta&valor=Coquimbo").valores, ["Antofagasta"]);
    assert.deepEqual(leer("?alcance=sede&valor=Ciencias"), ENLACE_INICIAL);
  });
});
