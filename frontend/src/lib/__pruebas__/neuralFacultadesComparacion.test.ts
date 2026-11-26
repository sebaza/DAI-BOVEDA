// Tests for the pure decision of the «Modelo por facultad» comparison table: shown only for the whole UCN.
import assert from "node:assert/strict";
import { describe, it } from "node:test";

import { mostrarComparacion } from "../neuralFacultadesComparacion";

describe("mostrarComparacion", () => {
  it("shows the comparison for the whole UCN at faculty level", () => {
    assert.equal(mostrarComparacion({ nivel: "facultad", facultad: "Toda la UCN", programa: null }), true);
    assert.equal(mostrarComparacion({ nivel: "facultad", facultad: null, programa: null }), true);
  });
  it("hides it while a faculty is selected", () => {
    assert.equal(mostrarComparacion({ nivel: "facultad", facultad: "Facultad de Ciencias", programa: null }), false);
  });
  it("hides it while a program is selected, whatever the faculty", () => {
    assert.equal(mostrarComparacion({ nivel: "programa", facultad: "Toda la UCN", programa: "8616" }), false);
    assert.equal(mostrarComparacion({ nivel: "facultad", facultad: "Toda la UCN", programa: "8616" }), false);
  });
  it("hides it at program level even before a program is chosen (the tab then opens one)", () => {
    assert.equal(mostrarComparacion({ nivel: "programa", facultad: "Toda la UCN", programa: null }), false);
  });
});
