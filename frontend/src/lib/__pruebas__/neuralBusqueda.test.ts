// Search box and Cohortes list filtering: `npm run test:lib`.
import assert from "node:assert/strict";
import { describe, it } from "node:test";

import { UCN, buscarEnJerarquia, filtrarProgramas } from "../neuralBusqueda";

const jerarquia = [
  { facultad: UCN, programas: [] },
  { facultad: "Facultad de Economía", programas: [{ codigo: "8326", nombre: "INGENIERÍA COMERCIAL · Coquimbo" }] },
  { facultad: "Facultad de Ciencias", programas: [{ codigo: "8100", nombre: "Geología" }, { codigo: "8101", nombre: "Física" }] },
];
const codigos = (r: ReturnType<typeof filtrarProgramas>) => r?.grupos.flatMap((f) => f.programas.map((p) => p.codigo));

describe("search", () => {
  it("ignores punctuation in the text and in the names", () => {
    for (const texto of ["INGENIERÍA COMERCIAL · Coquimbo (8326)", "(8326)", "comercial, coquimbo"]) {
      assert.equal(buscarEnJerarquia(jerarquia, texto).total, 1, texto);
    }
  });
  it("counts the minimum length without punctuation", () => {
    assert.equal(buscarEnJerarquia(jerarquia, "(8").total, 0);
    assert.equal(filtrarProgramas(jerarquia, "g."), null);
  });
  it("keeps only programmes, grouped by faculty", () => {
    assert.deepEqual(codigos(filtrarProgramas(jerarquia, "geologia")), ["8100"]);
    const porFacultad = filtrarProgramas(jerarquia, "ciencias");
    assert.deepEqual(codigos(porFacultad), ["8100", "8101"]);
    assert.equal(porFacultad?.total, 2);
    assert.deepEqual(filtrarProgramas(jerarquia, "derecho"), { grupos: [], total: 0 });
  });
});
