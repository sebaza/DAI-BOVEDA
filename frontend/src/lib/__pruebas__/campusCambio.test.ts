// Tests of how a change of margin is worded: amount and percentage, arrow and sign, and nothing when it rounds to zero.
import assert from "node:assert/strict";
import { describe, it } from "node:test";

import { cambioMargen, textoPct } from "../campusCambio";

const v = (base: number, escenario: number, pct: number | null) => ({ base, escenario, diferencia: escenario - base, pct });
const llano = (t: string | undefined) => t?.replace(/\u00a0/g, " ");

describe("change of margin", () => {
  it("gives amount and percentage with arrow and sign", () => {
    assert.equal(llano(cambioMargen(v(100e6, 112.54e6, 12.54))?.texto), "▲ +12,5 M$ (+12,5 %)");
    assert.equal(llano(cambioMargen(v(100e6, 80e6, -20))?.texto), "▼ −20 M$ (−20 %)");
  });
  it("gives only the amount when the percentage would mislead", () => {
    const c = cambioMargen(v(-10e6, 20e6, null));
    assert.equal(llano(c?.texto), "▲ +30 M$");
    assert.equal(llano(c?.corto), "▲ +30 M$");
  });
  it("has a short form with the percentage alone", () => assert.equal(llano(cambioMargen(v(100e6, 80e6, -20))?.corto), "▼ −20 %"));
  it("says nothing when the change rounds to zero, in tenths or in whole millions", () => {
    assert.equal(cambioMargen(v(100e6, 100.04e6, 0.04)), null);
    assert.notEqual(cambioMargen(v(100e6, 100.4e6, 0.4)), null);
    assert.equal(cambioMargen(v(100e6, 100.4e6, 0.4), true), null);
  });
  it("tells a rise from a fall by colour", () => assert.notEqual(cambioMargen(v(1e8, 2e8, 100))?.color, cambioMargen(v(2e8, 1e8, -50))?.color));
  it("writes no sign on a zero percentage", () => assert.equal(llano(textoPct(-0.04)), "0 %"));
});
