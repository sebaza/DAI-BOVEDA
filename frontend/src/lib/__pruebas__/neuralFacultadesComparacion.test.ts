// Tests for the filter of the «Modelo por facultad» comparison table.
import assert from "node:assert/strict";
import { describe, it } from "node:test";

import { filtrarComparacion } from "../neuralFacultadesComparacion";

const filas = [
  { etiqueta: "Ingeniería Civil (8616)", facultad: "Facultad de Ingeniería" },
  { etiqueta: "Enfermería (7001)", facultad: "Facultad de Medicina" },
];

describe("filtrarComparacion", () => {
  it("ignores accents and case", () => {
    assert.deepEqual(filtrarComparacion(filas, null, "ingenieria CIVIL"), [filas[0]]);
  });
  it("narrows to the chosen faculty", () => {
    assert.deepEqual(filtrarComparacion(filas, "Facultad de Medicina", ""), [filas[1]]);
  });
  it("shows everything without a filter", () => {
    assert.equal(filtrarComparacion(filas, null, " ").length, 2);
  });
});
