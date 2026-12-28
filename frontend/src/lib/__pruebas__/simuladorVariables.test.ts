// Variables shown by DAI Simulador: `npm run test:lib`.
import assert from "node:assert/strict";
import { describe, it } from "node:test";

import { leerOcultas, marcarVariable, sinLasEnUso, variableVisible } from "../simuladorVariables";

const conocidas = ["vacantes", "arancel", "afd"] as const;

describe("variable visibility", () => {
  it("shows everything when nothing usable is stored", () => {
    for (const crudo of [null, "", "no-json", "{}", '["otra"]']) assert.deepEqual(leerOcultas(crudo, conocidas), [], String(crudo));
    assert.deepEqual(leerOcultas('["afd","otra"]', conocidas), ["afd"]);
  });
  it("always shows a variable in use", () => {
    assert.equal(variableVisible("afd", ["afd"], false), false);
    assert.equal(variableVisible("afd", ["afd"], true), true);
  });
  it("hides, shows again and forgets the ones in use", () => {
    assert.deepEqual(marcarVariable([], "afd", false), ["afd"]);
    assert.deepEqual(marcarVariable(["afd", "arancel"], "afd", true), ["arancel"]);
    const ocultas = ["afd", "arancel"] as const;
    assert.deepEqual(sinLasEnUso(ocultas, ["afd"]), ["arancel"]);
    assert.equal(sinLasEnUso(ocultas, ["vacantes"]), ocultas);
  });
});
