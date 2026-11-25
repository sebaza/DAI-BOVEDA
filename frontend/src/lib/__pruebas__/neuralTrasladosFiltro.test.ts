// Tests for the pure «Traslados» filter decision: which sections filter, which hide while a program is chosen.
import assert from "node:assert/strict";
import { describe, it } from "node:test";

import type { FlujoTraslado } from "../neural";
import { flujosDelPrograma, modoSeccionTraslados, totalDeFlujos } from "../neuralTrasladosFiltro";

const flujo = (o: string, d: string, n: number): FlujoTraslado => ({
  cod_origen: o, nombre_origen: null, cod_destino: d, nombre_destino: null, n, tipo_principal: null, pocos_casos: n < 10,
});

describe("modoSeccionTraslados", () => {
  it("leaves every section whole without a chosen program (the faculty is filtered by the server)", () => {
    for (const s of ["indicadores", "tipos", "flujos", "porAnio", "balance"] as const) {
      assert.equal(modoSeccionTraslados(s, null), "completa");
    }
  });
  it("filters the flows and hides the sections without a per-program breakdown", () => {
    assert.equal(modoSeccionTraslados("flujos", "P1"), "filtrada");
    for (const s of ["indicadores", "tipos", "porAnio", "balance"] as const) {
      assert.equal(modoSeccionTraslados(s, "P1"), "oculta");
    }
  });
});

describe("flujosDelPrograma", () => {
  const todos = [flujo("A", "B", 30), flujo("B", "C", 12), flujo("C", "D", 5)];
  it("keeps only flows leaving or reaching the program, in the original order", () => {
    assert.deepEqual(flujosDelPrograma(todos, "B").map((f) => `${f.cod_origen}>${f.cod_destino}`), ["A>B", "B>C"]);
  });
  it("returns an empty list when the program has no flows", () => {
    assert.deepEqual(flujosDelPrograma(todos, "Z"), []);
  });
  it("adds up the people of a flow list", () => {
    assert.equal(totalDeFlujos(flujosDelPrograma(todos, "B")), 42);
  });
});
