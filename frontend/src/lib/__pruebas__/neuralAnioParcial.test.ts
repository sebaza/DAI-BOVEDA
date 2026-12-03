// Tests for the partial-year labelling of the «Histórico» yearly blocks: 2026 is shown with its 1st semester only and never gets a rate.
import assert from "node:assert/strict";
import { describe, it } from "node:test";

import { anioParcialDe, cambioReglamentoEliminacion, etiquetaAnio, rangoAnios, tasaDelAnio } from "../neuralAnioParcial";

describe("cambioReglamentoEliminacion", () => {
  it("marks 2024 as the transition to the 2024 regulation and 2025 on as the new regime; earlier years have no notice (D130)", () => {
    assert.equal(cambioReglamentoEliminacion(2023), null);
    assert.equal(cambioReglamentoEliminacion(2016), null);
    assert.equal(cambioReglamentoEliminacion(2024), "transicion");
    assert.equal(cambioReglamentoEliminacion(2025), "nuevo");
    assert.equal(cambioReglamentoEliminacion(2026), "nuevo");
  });
});

describe("etiquetaAnio", () => {
  it("labels a full year with its number and a partial one with its closed semesters", () => {
    assert.equal(etiquetaAnio(2025), "2025");
    assert.equal(etiquetaAnio(2025, false), "2025");
    assert.equal(etiquetaAnio(2026, true), "2026 (solo 1.er semestre)");
  });
});

describe("rangoAnios", () => {
  it("names the partial last year inside the range", () => {
    assert.equal(rangoAnios([2016, 2026], 2026), "2016 a 2026 (2026 solo 1.er semestre)");
  });
  it("keeps the plain range when the last year is complete or there is no partial year", () => {
    assert.equal(rangoAnios([2016, 2025], null), "2016 a 2025");
    assert.equal(rangoAnios([2016, 2025], 2026), "2016 a 2025");
    assert.equal(rangoAnios(null, null), "—");
  });
});

describe("anioParcialDe", () => {
  it("is the partial year of the rows, or null without one", () => {
    assert.equal(anioParcialDe([{ anio: 2025, parcial: false }, { anio: 2026, parcial: true }]), 2026);
    assert.equal(anioParcialDe([{ anio: 2025 }, { anio: 2026, parcial: false }]), null);
    assert.equal(anioParcialDe(undefined), null);
  });
});

describe("tasaDelAnio", () => {
  it("never draws a rate for a partial year, even if the document carried one", () => {
    assert.equal(tasaDelAnio({ anio: 2026, parcial: true, pct: 0.01 }), null);
    assert.equal(tasaDelAnio({ anio: 2025, parcial: false, pct: 0.0123 }), 0.0123);
    assert.equal(tasaDelAnio({ anio: 2024, pct: null }), null);
  });
});
