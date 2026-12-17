// Tests of the reading sentences above each DAI Quantum chart (pure functions, synthetic numbers only).
import assert from "node:assert/strict";
import { describe, it } from "node:test";

import type { Banda, FilaCohorte, Flujo, IngresoPagador, ResultadoFinanzas, Serie } from "../quantum";
import { fraseFlujos, fraseIngresos, fraseMatricula, lecturaCohortes, notaBandaAngosta, tituloCohortes } from "../quantumLectura";

const banda = (e: number, d = 0): Banda => ({ esperado: e, p5: e - d, p50: e, p95: e + d, extrapolado: false });
const bandas = (xs: number[], d = 0) => xs.map((x) => banda(x, d));
const serie = (m: number[], extra: Partial<Serie> = {}): Serie => ({
  matricula_activa: bandas(m, 100), ingresos: bandas(m.map(() => 0)), traslados_entrantes: bandas(m.map(() => 0)), egresos: bandas(m.map(() => 0)),
  titulados: null, cambio_programa: bandas(m.map(() => 0)), eliminacion: bandas(m.map(() => 0)), dejo_ucn: bandas(m.map(() => 0)), ...extra,
});

describe("fraseMatricula", () => {
  const anios = [2026, 2027, 2036];
  it("with a change: scenario total, difference with the base and with the first year", () => {
    const f = fraseMatricula({ anios, base: serie([11000, 12000, 12918.4]), escenario: serie([11000, 12500, 14200.2]) });
    assert.equal(f.principal, "En 2036 habría 14.200 estudiantes con su escenario: 1.282 más que en la base y 3.200 más que en 2026.");
    assert.equal(f.rango, "La zona sombreada es el rango probable: en 2036, entre 14.100 y 14.300.");
  });
  it("without any change it speaks of «todo sigue como hoy»", () => {
    const s = serie([12143, 12500, 12918.4]);
    assert.equal(fraseMatricula({ anios, base: s, escenario: s }).principal, "Si todo sigue como hoy, habría 12.918 estudiantes en 2036, 775 más que en 2026.");
  });
  it("says menos when it goes down and lo mismo when it does not move", () => {
    const b = serie([1000, 1000, 1000]);
    assert.equal(fraseMatricula({ anios, base: b, escenario: serie([1000, 900, 800]) }).principal, "En 2036 habría 800 estudiantes con su escenario: 200 menos que en la base y 200 menos que en 2026.");
    assert.equal(fraseMatricula({ anios, base: b, escenario: b }).principal, "Si todo sigue como hoy, habría 1.000 estudiantes en 2036, lo mismo que en 2026.");
    assert.equal(fraseMatricula({ anios, base: b, escenario: serie([1000, 1100, 1000]) }).principal, "En 2036 habría 1.000 estudiantes con su escenario: lo mismo que en la base y lo mismo que en 2026.");
  });
  it("a single year has nothing to compare with the first year, and 1 is singular", () => {
    const f = fraseMatricula({ anios: [2026], base: serie([1]), escenario: serie([1]) });
    assert.equal(f.principal, "Si todo sigue como hoy, habría 1 estudiante en 2026.");
  });
  it("leaves out the range when it has no width", () => {
    const s: Serie = { ...serie([5, 6]), matricula_activa: bandas([5, 6], 0) };
    assert.equal(fraseMatricula({ anios: [2026, 2027], base: s, escenario: s }).rango, null);
  });
});

describe("notaBandaAngosta", () => {
  const anios = [2026, 2027, 2028, 2029, 2030, 2031, 2032, 2033];
  const ancho = (d: number[]): Banda[] => d.map((x) => ({ esperado: 1000, p5: 1000 - x, p50: 1000, p95: 1000 + x, extrapolado: false }));
  it("notes the first year, from the sixth on, where the relative half-width falls by 20 % or more", () => {
    const n = notaBandaAngosta(ancho([0, 10, 20, 30, 40, 50, 30, 20]), anios);
    assert.equal(n, "Desde 2032 el rango se angosta porque para plazos tan largos hay muy pocos casos pasados con qué medir el error, no porque el futuro lejano sea más seguro.");
  });
  it("ignores small drops and drops in the first years", () => {
    assert.equal(notaBandaAngosta(ancho([0, 10, 20, 30, 40, 50, 45, 42]), anios), null);
    assert.equal(notaBandaAngosta(ancho([0, 50, 20, 30, 40, 50, 55, 60]), anios), null);
  });
  it("is null with a band that never narrows, with empty data or with a zero level", () => {
    assert.equal(notaBandaAngosta(ancho([1, 2, 3, 4, 5, 6, 7, 8]), anios), null);
    assert.equal(notaBandaAngosta([], []), null);
    assert.equal(notaBandaAngosta(bandas([0, 0, 0, 0, 0, 0, 0, 0], 5), anios), null);
  });
});

describe("fraseIngresos", () => {
  const pag = (p: string, base: number[], escenario: number[]): IngresoPagador => ({ pagador: p, etiqueta: p, tipo: "ingreso", base, escenario });
  const fin = (escenarioGratuidad: number[]): ResultadoFinanzas => ({
    version_finanzas: "f", anio_base: 2024, nota: "", rango: "solo_monte_carlo", ingreso_base: [], ingreso_escenario: [], ingreso_diferencia: [], no_percibido_base: [], no_percibido_escenario: [],
    por_pagador: [pag("gratuidad", [30e6, 40e6], [30e6, escenarioGratuidad[1]]), pag("saldo", [60e6, 60e6], [60e6, 70e6]), { pagador: "gratuidad_ucn", etiqueta: "x", tipo: "no_percibido", base: [1, 1], escenario: [1, 1] }],
    unidades: [], conciliacion: {},
  });
  it("scenario view: total, difference with the base and the share the State pays", () => {
    assert.equal(fraseIngresos(fin([0, 50e6]), [2026, 2027], "escenario"), "En 2027 se facturarían 120 M$: 20 M$ más que en la base. El Estado, con la gratuidad, paga el 41,7 %.");
  });
  it("says menos on a drop, and lo mismo when the scenario equals the base", () => {
    const menos = fin([0, 40e6]);
    menos.por_pagador[1].escenario = [60e6, 50e6];
    assert.equal(fraseIngresos(menos, [2026, 2027], "escenario"), "En 2027 se facturarían 90 M$: 10 M$ menos que en la base. El Estado, con la gratuidad, paga el 44,4 %.");
    const igual = fin([0, 40e6]);
    igual.por_pagador[1].escenario = [60e6, 60e6];
    assert.equal(fraseIngresos(igual, [2026, 2027], "escenario"), "En 2027 se facturarían 100 M$, lo mismo que en la base. El Estado, con la gratuidad, paga el 40,0 %.");
  });
  it("base view does not compare", () => {
    assert.equal(fraseIngresos(fin([0, 50e6]), [2026, 2027], "base"), "En 2027 se facturarían 100 M$ con la base. El Estado, con la gratuidad, paga el 40,0 %.");
  });
  it("skips the State sentence without a gratuidad payer or with a zero total, and is null without payers", () => {
    const sinGratuidad = fin([0, 50e6]);
    sinGratuidad.por_pagador = sinGratuidad.por_pagador.filter((p) => p.pagador !== "gratuidad");
    assert.equal(fraseIngresos(sinGratuidad, [2026, 2027], "base"), "En 2027 se facturarían 60 M$ con la base.");
    const vacio = fin([0, 0]);
    vacio.por_pagador = [];
    assert.equal(fraseIngresos(vacio, [2026, 2027], "base"), null);
    assert.equal(fraseIngresos(fin([0, 0]), [], "base"), null);
  });
});

describe("fraseFlujos", () => {
  const flujo: Flujo = { anio: 2027, previo: 900, ingresos: 300, traslados_entrantes: 10, egresos: 120, cambio_programa: 30, eliminacion: 50, dejo_ucn: 20, siguen: 990 };
  const base = serie([1000, 1000, 1000], { ingresos: bandas([0, 280, 300]), egresos: bandas([0, 120, 100]) });
  const esc = serie([1000, 1100, 1100], { ingresos: bandas([0, 300, 310]), egresos: bandas([0, 120, 100]) });
  const r = { anios: [2026, 2027, 2028], flujos: [flujo], base, escenario: esc };
  it("gives the main numbers of the year and the difference with the base where the base exists", () => {
    assert.equal(fraseFlujos(r, 2027), "En 2027 ingresan 300 estudiantes nuevos a la UCN, egresan 120 y siguen estudiando 990. Frente a la base: 20 estudiantes nuevos más.");
  });
  it("never says la UCN when the scope is smaller", () => {
    assert.match(fraseFlujos(r, 2027, { tipo: "facultad", valores: ["F"] }) ?? "", /a la facultad,/);
    assert.match(fraseFlujos(r, 2027, { tipo: "carreras", valores: ["a", "b"] }) ?? "", /a las carreras elegidas,/);
    assert.ok(!/la UCN/.test(fraseFlujos(r, 2027, { tipo: "sede", valores: ["S"] }) ?? ""));
  });
  it("says it is the same as the base when nothing moves, and lists menos", () => {
    const igual = { ...r, escenario: base };
    assert.match(fraseFlujos(igual, 2027) ?? "", / Es lo mismo que en la base\.$/);
    const menos = { ...r, escenario: serie([1000, 1100, 1100], { ingresos: bandas([0, 280, 300]), egresos: bandas([0, 119, 100]) }) };
    assert.match(fraseFlujos(menos, 2027) ?? "", /Frente a la base: 1 egreso menos\.$/);
  });
  it("does not invent a difference when the base has no value for that year", () => {
    const sinBase = { ...r, base: { ...base, ingresos: [], egresos: [] } };
    assert.equal(fraseFlujos(sinBase, 2027), "En 2027 ingresan 300 estudiantes nuevos a la UCN, egresan 120 y siguen estudiando 990.");
  });
  it("is null for a year without flows (the cut year)", () => assert.equal(fraseFlujos(r, 2026), null));
});

describe("cohorts reading", () => {
  const filas: FilaCohorte[] = [
    { cohorte: 2024, activos: [100, 80, 60], egresos: [0, 5, 20], titulados: [0, 1, 9] },
    { cohorte: 2026, activos: [null, null, 120], egresos: [null, null, 0], titulados: null },
  ];
  it("titles by measure", () => {
    assert.equal(tituloCohortes("activos"), "Cuántos quedan de cada generación");
    assert.equal(tituloCohortes("egresos"), "Cuántos egresaron de cada generación");
    assert.equal(tituloCohortes("titulados"), "Cuántos se titularon de cada generación");
  });
  it("explains how to read it, with a real example from the data and the colour scale in words", () => {
    const l = lecturaCohortes(filas, [2024, 2025, 2026], "activos");
    assert.equal(l.como, "Cada fila es una generación, según el año en que ingresó. Siga la fila hacia la derecha para ver cuántas personas siguen cada año: mientras más clara la celda, más personas.");
    assert.equal(l.ejemplo, "Por ejemplo, la generación que ingresó en 2024 tiene 100 personas activas en 2024 y 60 en 2026.");
  });
  it("adapts to egresados and titulados, and has no example when no row has two values", () => {
    assert.match(lecturaCohortes(filas, [2024, 2025, 2026], "egresos").como, /cuántos egresados hay cada año: mientras más clara la celda, más egresados\.$/);
    assert.match(lecturaCohortes(filas, [2024, 2025, 2026], "titulados").ejemplo ?? "", /0 titulados en 2024 y 9 en 2026/);
    assert.equal(lecturaCohortes([filas[1]], [2024, 2025, 2026], "activos").ejemplo, null);
    assert.equal(lecturaCohortes([], [2024], "activos").ejemplo, null);
  });
});
