// Tests of the vacancy simulator («DAI Simulador»): how the steps of 5 chosen on the page add up, per program, faculty and the whole UCN.
import assert from "node:assert/strict";
import { describe, it } from "node:test";

import {
  RANGO_SIN_VALIDAR, aniosDe, combinarTramos, pasosDisponibles, textoRango,
  type SimCantidad, type SimPrograma, type SimTramo, type SimuladorVacantes,
} from "../simulador";

const cant = (esperado: number, semiancho: number | null = 0.4, varMuestreo = 0.25, extra: Partial<SimCantidad> = {}): SimCantidad => ({
  esperado, var_muestreo: varMuestreo, semiancho, sin_rango: semiancho === null, rango_extrapolado: false, ...extra,
});
const tramo = (delta: number, base: number, o: Partial<Omit<SimTramo, "anios">> & { semi?: number | null; years?: number[] } = {}): SimTramo => ({
  delta, n: o.n ?? 5, n_traslado: o.n_traslado ?? 0, vacantes_sin_llenar: o.vacantes_sin_llenar ?? 0, extrapolado: o.extrapolado ?? false, perfil: o.perfil ?? null,
  anios: (o.years ?? [2027, 2028]).map((anio) => ({
    anio, siguen: cant(base, o.semi === undefined ? 0.4 : o.semi), egresados: cant(base / 10, 0.1), salidas: cant(base / 5, 0.2),
  })),
});
const programa = (cod: string, facultad: string, tramos: SimTramo[], extra: Partial<SimPrograma> = {}): SimPrograma => ({
  cod_programa: cod, nombre: `Carrera ${cod}`, facultad, duracion_nominal_sem: 10, base_matriculados: 20, base_ponderado_medio: 700, nota: null, tramos, ...extra,
});
const datos = (programas: SimPrograma[], aviso = false): SimuladorVacantes => ({
  disponible: true, version: 1, pool: "2026", tramo: 5, anio_ingreso_simulado: 2027, aviso_validacion: aviso, supuestos: [], programas, notas: [],
});

const A = programa("A", "Ingeniería", [tramo(-5, -4), tramo(-10, -3), tramo(5, 1, { n_traslado: 2 }), tramo(10, 0.5), tramo(15, 0.25)]);
const B = programa("B", "Ingeniería", [tramo(5, 2), tramo(10, 1)]);
const C = programa("C", "Derecho", [tramo(5, 3, { n_traslado: 5 })]);
const D = datos([A, B, C]);

const fila = (r: ReturnType<typeof combinarTramos>["programas"][number], anio: number) => r.filas.find((f) => f.anio === anio)!;

describe("combinarTramos: one program", () => {
  it("+10 adds the two first positive steps", () => {
    const r = combinarTramos(D, { A: 10 });
    const p = r.programas[0];
    assert.deepEqual(p.pasos, [5, 10]);
    assert.equal(fila(p, 2027).siguen.esperado, 1.5);
    assert.ok(Math.abs(fila(p, 2027).egresados.esperado - 0.15) < 1e-12);
  });
  it("adds the half-widths linearly and the sampling variance in quadrature", () => {
    const f = fila(combinarTramos(D, { A: 10 }).programas[0], 2027).siguen;
    assert.ok(Math.abs((f.semiancho ?? NaN) - 0.8) < 1e-12);
    assert.ok(Math.abs(f.muestreo - Math.sqrt(0.5)) < 1e-12);
    const amplitud = Math.sqrt(0.8 ** 2 + (1.96 * Math.sqrt(0.5)) ** 2);
    assert.ok(Math.abs((f.lo ?? NaN) - (1.5 - amplitud)) < 1e-9 && Math.abs((f.hi ?? NaN) - (1.5 + amplitud)) < 1e-9);
  });
  it("a negative delta takes the removal steps and keeps their sign", () => {
    const p = combinarTramos(D, { A: -10 }).programas[0];
    assert.deepEqual(p.pasos, [-5, -10]);
    assert.equal(fila(p, 2027).siguen.esperado, -7);
  });
  it("a delta larger than the steps that exist stops there and says so, never below zero", () => {
    const p = combinarTramos(D, { A: -30 }).programas[0];
    assert.deepEqual(p.pasos, [-5, -10]);
    assert.equal(p.deltaAplicado, -10);
    assert.equal(p.tope, true);
    assert.equal(combinarTramos(D, { A: 10 }).programas[0].tope, false);
  });
  it("ignores a program with no delta and keeps the order of the document", () => {
    const r = combinarTramos(D, { B: 5, A: 0, C: 5 });
    assert.deepEqual(r.programas.map((p) => p.cod_programa), ["B", "C"]);
  });
  it("keeps the transfers of the program and the cumulative profile of its last step", () => {
    const perfil = { ponderado_medio: 690, tipo_colegio: { H1: 1 } };
    const con = programa("P", "Ingeniería", [tramo(5, 1, { n_traslado: 2 }), tramo(10, 1, { n_traslado: 1, perfil })]);
    const p = combinarTramos(datos([con]), { P: 10 }).programas[0];
    assert.equal(p.nTraslado, 3);
    assert.deepEqual(p.perfil, perfil);
  });
});

describe("combinarTramos: several programs", () => {
  it("two programs add up in the faculty and in the UCN", () => {
    const r = combinarTramos(D, { A: 5, B: 10 });
    const fac = r.facultades.find((f) => f.facultad === "Ingeniería")!;
    // A +5 = 1 (2 of 5 are transfers: ×0.6) and B +10 = 3 (no transfers)
    assert.ok(Math.abs(fac.filas.find((x) => x.anio === 2027)!.siguen.esperado - (0.6 + 3)) < 1e-12);
    assert.ok(Math.abs(r.ucn.filas.find((x) => x.anio === 2027)!.siguen.esperado - 3.6) < 1e-12);
    assert.equal(r.facultades.length, 1);
  });
  it("transfers count in their program but not in the faculty or the UCN", () => {
    const r = combinarTramos(D, { C: 5 });
    assert.equal(fila(r.programas[0], 2027).siguen.esperado, 3);
    assert.equal(r.ucn.filas.find((x) => x.anio === 2027)!.siguen.esperado, 0);                // all 5 of 5 were already UCN students
    assert.equal(r.programas[0].nTraslado, 5);
    assert.equal(r.nTrasladoTotal, 5);
  });
  it("a reduction is never scaled by transfers", () => {
    const r = combinarTramos(D, { A: -5 });
    assert.equal(r.ucn.filas.find((x) => x.anio === 2027)!.siguen.esperado, -4);
  });
  it("adds the base count of the selected programs only", () => {
    const r = combinarTramos(D, { A: 5, C: 5 });
    assert.equal(r.base.ucn, 40);
    assert.deepEqual(r.base.facultades, { Ingeniería: 20, Derecho: 20 });
  });
  it("a total stops at the last year every selected program has a value for", () => {
    const corto = programa("S", "Derecho", [tramo(5, 1, { years: [2027] })]);
    const r = combinarTramos(datos([A, corto]), { A: 5, S: 5 });
    assert.deepEqual(r.ucn.filas.map((f) => f.anio), [2027]);
    assert.deepEqual(aniosDe(r.programas[0]), [2027, 2028]);
  });
});

describe("combinarTramos: range, extrapolation and warnings", () => {
  it("a selected step without a scale gives «sin rango validado» for that quantity and the totals", () => {
    const sin = programa("N", "Derecho", [tramo(5, 1, { semi: null })]);
    const r = combinarTramos(datos([A, sin]), { A: 5, N: 5 });
    const f = fila(r.programas[1], 2027).siguen;
    assert.equal(f.sinRango, true);
    assert.equal(f.lo, null);
    assert.equal(f.hi, null);
    assert.equal(textoRango(f), RANGO_SIN_VALIDAR);
    assert.equal(r.ucn.filas[0].siguen.sinRango, true);
    assert.equal(fila(r.programas[0], 2027).siguen.sinRango, false);
    assert.equal(r.sinRango, true);
  });
  it("a range is written with the expected value and the bounds", () => {
    const f = fila(combinarTramos(D, { A: 5 }).programas[0], 2027).siguen;
    assert.match(textoRango(f), /^entre -?\d/);
  });
  it("flags extrapolated steps and range extrapolation", () => {
    const ex = programa("X", "Derecho", [tramo(5, 1, { extrapolado: true })]);
    assert.equal(combinarTramos(datos([ex]), { X: 5 }).extrapolado, true);
    assert.equal(combinarTramos(D, { A: 5 }).extrapolado, false);
  });
  it("carries the validation warning and the notes of the selected programs", () => {
    const sinPost = programa("Z", "Derecho", [tramo(-5, -1)], { nota: "sin_postulantes" });
    const r = combinarTramos(datos([A, sinPost], true), { A: 5, Z: -5 });
    assert.equal(r.avisoValidacion, true);
    assert.deepEqual(r.notas, [{ cod_programa: "Z", nombre: "Carrera Z", nota: "sin_postulantes" }]);
    assert.equal(combinarTramos(D, { A: 5 }).avisoValidacion, false);
  });
  it("adds up the vacancies that would not be filled over the applied steps and uses fractional n for the transfers share", () => {
    const corto = programa("S", "Derecho", [tramo(5, 1, { n: 4, vacantes_sin_llenar: 1, n_traslado: 1 }), tramo(10, 1, { n: 2, vacantes_sin_llenar: 3 })]);
    const r = combinarTramos(datos([corto]), { S: 10 });
    assert.equal(r.programas[0].vacantesSinLlenar, 4);
    assert.equal(combinarTramos(datos([corto]), { S: 5 }).programas[0].vacantesSinLlenar, 1);
    const u = combinarTramos(datos([corto]), { S: 5 }).ucn.filas[0].siguen.esperado;           // 1 * (1 - 1/4)
    assert.ok(Math.abs(u - 0.75) < 1e-9);
  });
  it("an empty selection gives empty totals", () => {
    const r = combinarTramos(D, {});
    assert.deepEqual([r.programas, r.facultades, r.ucn.filas], [[], [], []]);
  });
});

describe("pasosDisponibles", () => {
  it("lists the deltas the program really has, by side, in order of distance", () => {
    assert.deepEqual(pasosDisponibles(A), { negativos: [-5, -10], positivos: [5, 10, 15] });
    assert.deepEqual(pasosDisponibles(programa("Q", "Derecho", [])), { negativos: [], positivos: [] });
  });
});
