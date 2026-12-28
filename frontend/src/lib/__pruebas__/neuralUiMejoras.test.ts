// Tests of the pure decisions behind the Neural interface improvements (formats, navigation, colours, key figures).
import assert from "node:assert/strict";
import { describe, it } from "node:test";

import { leerEnlace, escribirEnlace } from "../neuralEnlace";
import { resumenChequeos } from "../neuralCalidad";
import { contar, indiceConFlecha } from "../neuralFormato";
import { sinAbandono } from "../neuralTrasladosFiltro";
import { opcionRangos } from "../neuralGraficosProyeccion";
import { SECCIONES, masDeLoEsperado } from "../neuralHistoricoResumen";
import { COLORES_EMBUDO, COLORES_SEMESTRES } from "../paletaHistorico";

describe("section in the link", () => {
  it("round-trips a section", () => {
    const e = { vista: null, seccion: "anio", facultad: "Facultad de Ciencias", programa: null };
    assert.deepEqual(leerEnlace(escribirEnlace(e)), e);
  });
  it("omits the defaults", () => {
    assert.equal(escribirEnlace({ vista: "historico", seccion: "resumen", facultad: null, programa: null }), "");
  });
  it("drops the section outside Histórico", () => {
    assert.equal(escribirEnlace({ vista: "cohortes", seccion: "anio", facultad: null, programa: null }), "?vista=cohortes");
  });
  it("opens with Resumen first", () => {
    assert.equal(SECCIONES[0], "resumen");
    assert.equal(SECCIONES.length, 6);
  });
});

describe("plurals and segmented control keys", () => {
  it("uses the singular only for one", () => {
    assert.equal(contar(1, "caso", "casos"), "1 caso");
    assert.equal(contar(0, "caso", "casos"), "0 casos");
    assert.equal(contar(1234, "caso", "casos"), "1.234 casos");
  });
  it("moves with arrows, wrapping, and with Home and End", () => {
    assert.equal(indiceConFlecha("ArrowRight", 2, 3), 0);
    assert.equal(indiceConFlecha("ArrowLeft", 0, 3), 2);
    assert.equal(indiceConFlecha("ArrowDown", 0, 3), 1);
    assert.equal(indiceConFlecha("Home", 2, 3), 0);
    assert.equal(indiceConFlecha("End", 0, 3), 2);
    assert.equal(indiceConFlecha("a", 0, 3), null);
  });
});

describe("key figures", () => {
  it("counts every group clearly above the expected, not the plotted rows", () => {
    assert.equal(masDeLoEsperado([{ lo: 3 }, { lo: -1 }, { lo: 0 }, { lo: 0.5 }]), 2);
  });
  it("never lets the percentage axis pass 100 %", () => {
    const g = opcionRangos([{ etiqueta: "a", n: 10, esperados: 10, lo: 9, hi: 10 }], 600, "#000", "x");
    assert.equal((g.option.xAxis as { max: number }).max, 1);
  });
});

describe("data quality sentence", () => {
  it("says there is nothing to watch without differences", () => {
    assert.match(resumenChequeos(5, 5, []), /ninguna diferencia/);
  });
  it("says the differences are explained", () => {
    assert.match(resumenChequeos(4, 5, [{ explicacion: "x" }]), /1 diferencia, con explicación registrada/);
  });
  it("warns about unexplained differences", () => {
    assert.match(resumenChequeos(3, 5, [{ explicacion: "x" }, { explicacion: null }]), /1 de ellas todavía no tiene explicación/);
  });
});

describe("one colour per outcome", () => {
  it("keeps the validated colours in the funnel and the semester bars", () => {
    assert.equal(COLORES_EMBUDO.egresados, "#199e70");
    assert.equal(COLORES_EMBUDO.matriculados, "#3987e5");
    assert.equal(COLORES_EMBUDO.cambio_programa, "#c98500");
    assert.equal(COLORES_EMBUDO.dejaron_ucn, "#9085e9");
    assert.equal(COLORES_EMBUDO.eliminados, "#d95926");
    assert.deepEqual(COLORES_SEMESTRES, { cambio: "#c98500", dejaUcn: "#9085e9", eliminado: "#d95926" });
  });
});

describe("transfers wording", () => {
  it("replaces «abandono» in the server texts", () => {
    assert.equal(sinAbandono("Cuenta como abandono del origen."), "Cuenta como salida del programa de origen.");
    assert.equal(sinAbandono("Otros traslados cuentan como abandono del programa de origen."), "Otros traslados cuentan como salida del programa de origen.");
  });
});
