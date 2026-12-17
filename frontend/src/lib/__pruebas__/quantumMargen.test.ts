// Tests of the pure arithmetic of the teaching margin (D142, stage 3): research apart, rows by measure, cost components and notes. Synthetic amounts only.
import assert from "node:assert/strict";
import { describe, it } from "node:test";

import type { Banda, ComponenteCosto, FilaIngresoUnidad, FilaMargenUnidad, ResultadoFinanzas, ResultadoMargen } from "../quantum";
import { filasComponentes, filasMedida, hayMargen, investigacionConocida, lecturaMargen, notasMargen, sinInvestigacionActiva, textoDiferenciaMillones } from "../quantumMargen";

const M = 1e6;
const banda = (esperado: number, ancho = 0): Banda => ({ esperado, p5: esperado - ancho, p50: esperado, p95: esperado + ancho, extrapolado: false });
const bandas = (xs: number[], ancho = 0): Banda[] => xs.map((x) => banda(x, ancho));
const comp = (componente: ComponenteCosto["componente"], base: number[], escenario: number[]): ComponenteCosto => ({ componente, etiqueta: componente, base, escenario });
const unidad = (tipo: "facultad" | "carrera", codigo: string, facultad: string, extra: Partial<FilaMargenUnidad> = {}): FilaMargenUnidad => ({
  tipo, codigo, nombre: codigo, facultad, costo_base: 60 * M, costo_escenario: 66 * M, margen_base: 40 * M, margen_escenario: 44 * M, investigacion_base: 10 * M, investigacion_escenario: 11 * M, ...extra,
});

const margen = (extra: Partial<ResultadoMargen> = {}): ResultadoMargen => ({
  version_costos: "c", anio_costos: 2024, nota: "Nota del costo.", rango: "solo_monte_carlo",
  costo_base: bandas([80 * M, 90 * M, 100 * M], 4 * M), costo_escenario: bandas([80 * M, 92 * M, 104 * M], 4 * M), costo_diferencia: bandas([0, 2 * M, 4 * M], 1 * M),
  margen_base: bandas([100 * M, 110 * M, 120 * M], 10 * M), margen_escenario: bandas([100 * M, 115 * M, 150 * M], 10 * M), margen_diferencia: bandas([0, 5 * M, 30 * M], 5 * M),
  componentes: [comp("planta", [50 * M, 55 * M, 60 * M], [50 * M, 56 * M, 62 * M]), comp("honorarios", [10 * M, 12 * M, 14 * M], [10 * M, 12 * M, 15 * M]), comp("otros", [20 * M, 23 * M, 26 * M], [20 * M, 24 * M, 27 * M])],
  investigacion_base: [20 * M, 20 * M, 20 * M], investigacion_escenario: [20 * M, 21 * M, 22 * M],
  unidades: [unidad("facultad", "F1", "F1"), unidad("carrera", "C1", "F1", { costo_escenario: 63 * M, margen_escenario: 47 * M }), unidad("facultad", "F2", "F2", { investigacion_base: null, investigacion_escenario: null }),
    unidad("carrera", "C2", "F2", { investigacion_base: null, investigacion_escenario: null })],
  carreras_sin_datos: [], peso_costos_ajenos: null, no_asignado: null, ...extra,
});
const ingreso = (tipo: "facultad" | "carrera", codigo: string, facultad: string): FilaIngresoUnidad => ({ tipo, codigo, nombre: codigo, facultad, base: 100 * M, escenario: 110 * M });
const fin = (m: ResultadoMargen | null | undefined): ResultadoFinanzas => ({
  version_finanzas: "f", anio_base: 2024, nota: "", rango: "solo_monte_carlo", ingreso_base: [], ingreso_escenario: [], ingreso_diferencia: [], no_percibido_base: [], no_percibido_escenario: [],
  por_pagador: [], unidades: [ingreso("facultad", "F1", "F1"), ingreso("carrera", "C1", "F1")], conciliacion: {}, ...(m === undefined ? {} : { margen: m }),
});

describe("when there is margin and when research is known", () => {
  it("hayMargen is false for an older engine (no field), for null and true only with the block", () => {
    assert.equal(hayMargen(fin(undefined)), false);
    assert.equal(hayMargen(fin(null)), false);
    assert.equal(hayMargen(null), false);
    assert.equal(hayMargen(fin(margen())), true);
  });
  it("research is known only when both expected series exist", () => {
    assert.equal(investigacionConocida(margen()), true);
    assert.equal(investigacionConocida(margen({ investigacion_base: null })), false);
    assert.equal(investigacionConocida(margen({ investigacion_escenario: null })), false);
    assert.equal(investigacionConocida(margen({ investigacion_base: undefined, investigacion_escenario: undefined })), false);
    assert.equal(investigacionConocida(null), false);
    assert.equal(investigacionConocida(undefined), false);
  });
  it("the switch only counts when research is known", () => {
    assert.equal(sinInvestigacionActiva(true, margen()), true);
    assert.equal(sinInvestigacionActiva(false, margen()), false);
    assert.equal(sinInvestigacionActiva(true, margen({ investigacion_base: null })), false);
    assert.equal(sinInvestigacionActiva(true, null), false);
  });
});

describe("lecturaMargen (the margin of one year)", () => {
  it("without the switch: expected values, difference and ranges as served", () => {
    const l = lecturaMargen(margen(), 2, false);
    assert.equal(l.base, 120 * M);
    assert.equal(l.escenario, 150 * M);
    assert.equal(l.diferencia, 30 * M);
    assert.deepEqual(l.rangos, { base: [110 * M, 130 * M], escenario: [140 * M, 160 * M], diferencia: [25 * M, 35 * M] });
    assert.equal(l.investigacionEscenario, null);
  });
  it("with the switch: margin plus research (income - (cost - research)), the research of the scenario, and no ranges", () => {
    const l = lecturaMargen(margen(), 2, true);
    assert.equal(l.base, 140 * M);
    assert.equal(l.escenario, 172 * M);
    assert.equal(l.diferencia, 32 * M);
    assert.equal(l.rangos, null);
    assert.equal(l.investigacionEscenario, 22 * M);
  });
  it("the switch without known research leaves the margin as it is", () => {
    const l = lecturaMargen(margen({ investigacion_base: null, investigacion_escenario: null }), 2, true);
    assert.equal(l.base, 120 * M);
    assert.notEqual(l.rangos, null);
    assert.equal(l.investigacionEscenario, null);
  });
});

describe("filasMedida (rows of the units table)", () => {
  it("income returns the served rows of the chosen level, untouched and in the received order", () => {
    const f = fin(margen());
    assert.deepEqual(filasMedida(f, "ingreso", { aparte: false, nivel: "facultades" }), [f.unidades[0]]);
    assert.deepEqual(filasMedida(f, "ingreso", { aparte: false, nivel: "carreras" }), [f.unidades[1]]);
  });
  it("never mixes faculties and programs in one list, for any of the three measures, in the received order", () => {
    const f = fin(margen());
    for (const medida of ["ingreso", "costo", "margen"] as const) {
      assert.ok(filasMedida(f, medida, { aparte: false, nivel: "facultades" }).every((x) => x.tipo === "facultad"), medida);
      assert.ok(filasMedida(f, medida, { aparte: false, nivel: "carreras" }).every((x) => x.tipo === "carrera"), medida);
    }
    assert.deepEqual(filasMedida(f, "costo", { aparte: false, nivel: "facultades" }).map((x) => x.codigo), ["F1", "F2"]);
    assert.deepEqual(filasMedida(f, "margen", { aparte: false, nivel: "carreras" }).map((x) => x.codigo), ["C1", "C2"]);
  });
  it("cost and margin use base and scenario of the cost document, with research as the scenario's figure", () => {
    const f = fin(margen());
    const [c] = filasMedida(f, "costo", { aparte: false, nivel: "facultades" });
    assert.equal(c.base, 60 * M);
    assert.equal(c.escenario, 66 * M);
    assert.equal(c.investigacion, 11 * M);
    const [g] = filasMedida(f, "margen", { aparte: false, nivel: "facultades" });
    assert.equal(g.base, 40 * M);
    assert.equal(g.escenario, 44 * M);
  });
  it("with research apart, cost drops it and margin adds it; a row without research stays as it is", () => {
    const f = fin(margen());
    const costo = filasMedida(f, "costo", { aparte: true, nivel: "facultades" });
    assert.deepEqual([costo[0].base, costo[0].escenario], [50 * M, 55 * M]);
    assert.deepEqual([costo[1].base, costo[1].escenario], [60 * M, 66 * M]);
    const mar = filasMedida(f, "margen", { aparte: true, nivel: "facultades" });
    assert.deepEqual([mar[0].base, mar[0].escenario], [50 * M, 55 * M]);
    assert.deepEqual([mar[1].base, mar[1].escenario], [40 * M, 44 * M]);
    assert.equal(mar[1].investigacion, null);
  });
  it("without a margin block there are no rows", () => {
    assert.deepEqual(filasMedida(fin(null), "costo", { aparte: false, nivel: "carreras" }), []);
  });
});

describe("filasComponentes (cost components of the last year)", () => {
  it("lists planta, of which research, honorarios, otros and the total (research is never added again)", () => {
    const f = filasComponentes(margen(), 2);
    assert.deepEqual(f.map((x) => x.id), ["planta", "investigacion", "honorarios", "otros", "total"]);
    assert.deepEqual([f[0].base, f[0].escenario], [60 * M, 62 * M]);
    assert.deepEqual([f[1].base, f[1].escenario], [20 * M, 22 * M]);
    assert.deepEqual([f[4].base, f[4].escenario], [100 * M, 104 * M]);
  });
  it("omits the research row when it is unknown", () => {
    assert.deepEqual(filasComponentes(margen({ investigacion_base: null, investigacion_escenario: null }), 2).map((x) => x.id), ["planta", "honorarios", "otros", "total"]);
  });
  it("a missing component counts as zero", () => {
    const f = filasComponentes(margen({ componentes: [comp("planta", [1, 2, 3], [1, 2, 4])] }), 2);
    assert.deepEqual(f.map((x) => [x.id, x.base]), [["planta", 3], ["investigacion", 20 * M], ["honorarios", 0], ["otros", 0], ["total", 3]]);
  });
});

describe("notasMargen", () => {
  it("always says what the margin leaves out and that only fees follow enrolment", () => {
    const n = notasMargen(margen(), { aparte: false });
    assert.equal(n.length, 3);
    assert.match(n[0], /rectoría y vicerrectorías/);
    assert.match(n[0], /postgrado/);
    assert.match(n[0], /aportes del Estado/);
    assert.match(n[1], /honorarios/);
    assert.match(n[2], /facturado/);
  });
  it("warns that the level of the margin is high only for the cost year whose gap with the source was measured", () => {
    assert.ok(notasMargen(margen(), { aparte: false }).some((x) => /nivel del margen/.test(x)));
    assert.ok(!notasMargen(margen({ anio_costos: 2025 }), { aparte: false }).some((x) => /nivel del margen/.test(x)));
  });
  it("lists the amounts kept outside the programs (whole-UCN view), in M$", () => {
    const n = notasMargen(margen({ no_asignado: { comunes: 12.5 * M, sin_repartir: 3 * M } }), { aparte: false });
    const t = n.find((x) => x.includes("comunes"))!;
    assert.ok(t);
    assert.match(t, /comunes 12,5 M\$/);
    assert.match(t, /sin repartir 3 M\$/);
  });
  it("says how many programs borrow a faculty or UCN cost and how much they weigh, only when the share is known", () => {
    assert.equal(notasMargen(margen({ carreras_sin_datos: ["A"] }), { aparte: false }).length, 3);
    const uno = notasMargen(margen({ carreras_sin_datos: ["A"], peso_costos_ajenos: 0.034 }), { aparte: false });
    assert.match(uno[uno.length - 1], /1 carrera usa/);
    assert.match(uno[uno.length - 1], /3,4 %/);
    const varias = notasMargen(margen({ carreras_sin_datos: ["A", "B", "C"], peso_costos_ajenos: 0.12 }), { aparte: false });
    assert.match(varias[varias.length - 1], /3 carreras usan/);
  });
  it("with research apart, adds that only expected values are shown", () => {
    const sin = notasMargen(margen(), { aparte: false });
    const con = notasMargen(margen(), { aparte: true });
    assert.equal(con.length, sin.length + 2);
    assert.match(con[con.length - 2], /puede ser mayor/);
    assert.match(con[con.length - 1], /valores esperados/);
  });
});

describe("textoDiferenciaMillones", () => {
  it("gives the difference in M$ with the percentage only over a positive base", () => {
    assert.equal(textoDiferenciaMillones(100 * M, 110 * M), "+10 M$ (+10,0 %)");
    assert.equal(textoDiferenciaMillones(100 * M, 90 * M), "−10 M$ (−10,0 %)");
  });
  it("leaves the percentage out when the base is zero or negative, where it would mislead", () => {
    assert.equal(textoDiferenciaMillones(0, 5 * M), "+5 M$");
    assert.equal(textoDiferenciaMillones(-20 * M, -10 * M), "+10 M$");
    assert.equal(textoDiferenciaMillones(-20 * M, -30 * M), "−10 M$");
  });
});
