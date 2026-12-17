// Tests of the «Finanzas» tab (D152): the chain from tuition income to the UCN result, the faculty table, the waterfall split and the texts, with synthetic
// amounts only (never real UCN figures).
import assert from "node:assert/strict";
import { describe, it } from "node:test";

import type { LadoSalud, ReferenciaSalud, ResultadoCampus, ResultadoEjecucion, UnidadCampus } from "../quantum";
import { altoCadena, barrasCadena, opcionCadena, tramosCadena, tramosCambio } from "../quantumGraficos";
import { cadena, fraseCadena, fraseCambio, hayCambioFacultades, tablaCadena, tablaFacultades, type Cadena } from "../quantumCadena";
import { QUANTUM_TEXTOS } from "../quantumTextos";
import { margenEn } from "../campusUnidades";

const M = 1e6;
const TX = QUANTUM_TEXTOS.finanzas;
type Serie = number[];
const m = (...v: number[]): Serie => v.map((x) => x * M);

function unidad(sede: string, facultad: string, o: { ib: Serie; ie: Serie; cb: Serie; ce: Serie; vb?: Serie | null; ve?: Serie | null }): UnidadCampus {
  return {
    sede, facultad, matricula_base: [100, 100], matricula_escenario: [100, 100], ingreso_base: o.ib, ingreso_escenario: o.ie, costo_base: o.cb, costo_escenario: o.ce,
    investigacion_base: o.vb === undefined ? m(10, 10) : o.vb, investigacion_escenario: o.ve === undefined ? m(10, 10) : o.ve, carreras: [],
  };
}
const campusDe = (unidades: UnidadCampus[], costos = true): ResultadoCampus => ({ unidades, costos: costos ? { version_costos: "c", anio_base: 2024, anio_costos: 2024, carreras_sin_datos: [] } : null });
// Facultad de Humanidades is in the two campuses and one unit has an empty campus name: the whole UCN counts all of them.
const UNIDADES = (): UnidadCampus[] => [
  unidad("Antofagasta", "Facultad de Humanidades", { ib: m(1000, 1100), ie: m(1000, 1200), cb: m(600, 650), ce: m(600, 700), vb: m(100, 100), ve: m(100, 100) }),
  unidad("Coquimbo", "Facultad de Humanidades", { ib: m(200, 200), ie: m(200, 220), cb: m(150, 150), ce: m(150, 160) }),
  unidad("", "Facultad Nueva", { ib: m(300, 300), ie: m(300, 300), cb: m(250, 260), ce: m(250, 260), vb: m(20, 20), ve: m(20, 20) }),
];
/** A side of the planilla: the result is income minus costs, as the engine does. */
const lado = (arancel: Serie, costos: Serie, afd = m(2000, 2000), fbd = m(500, 500), post = 1500 * M): LadoSalud => {
  const ingresos = arancel.map((a, i) => a + afd[i] + fbd[i] + post);
  const resultado = ingresos.map((x, i) => x - costos[i]);
  return { arancel, afd, fbd, ingresos, costos, resultado, resultado_p5: resultado.map((v) => v - 50 * M), resultado_p95: resultado.map((v) => v + 50 * M), estado: m(4000, 4000) };
};
const REF = (anio = 2025, postgrado = 1500): ReferenciaSalud => ({
  anio, matricula: 1000, postgrado_otros: postgrado * M,
  base: lado(m(1700, 1750), m(4000, 4100), m(2000, 2000), m(500, 500), postgrado * M), escenario: lado(m(1700, 1900), m(4000, 4150), m(2000, 2100), m(500, 450), postgrado * M),
});
const R = (campus: ResultadoCampus | undefined | null) => ({ campus: campus ?? undefined, salud: null }) as Pick<ResultadoEjecucion, "campus" | "salud">;
const paso = (c: Cadena, id: string) => c.pasos.find((p) => p.id === id)!;
/** Income plus every moving step must land on the result. */
const cierre = (c: Cadena, k: "base" | "escenario"): number => c.pasos.filter((p) => p.tipo === "cambio").reduce((a, p) => a + p[k], c.pasos[0][k]) - c.pasos[c.pasos.length - 1][k];

describe("the chain from income to the UCN result", () => {
  const campus = campusDe(UNIDADES());
  it("lists the steps in reading order with income first and the result last", () => {
    const c = cadena(R(campus), REF(), 1, false)!;
    assert.deepEqual(c.pasos.map((p) => p.id), ["ingreso", "costo", "margen", "ajuste", "afd", "fbd", "postgrado", "centrales", "resultado"]);
    assert.deepEqual(c.pasos.map((p) => p.tipo), ["total", "cambio", "subtotal", "cambio", "cambio", "cambio", "cambio", "cambio", "total"]);
    assert.equal(c.aparte, false);
  });
  it("sums the whole UCN, including the faculty of both campuses and the unit with an empty campus", () => {
    const c = cadena(R(campus), REF(), 1, false)!;
    assert.equal(paso(c, "ingreso").base, 1600 * M);
    assert.equal(paso(c, "ingreso").escenario, 1720 * M);
    assert.equal(paso(c, "costo").base, -1060 * M);
    assert.equal(paso(c, "costo").escenario, -1120 * M);
    assert.equal(paso(c, "margen").base, 540 * M);
    assert.equal(paso(c, "margen").escenario, 600 * M);
  });
  it("reconciles the billed income with the planilla, adds the State funds and takes out the central costs", () => {
    const c = cadena(R(campus), REF(), 1, false)!;
    assert.equal(paso(c, "ajuste").base, 1750 * M - 1600 * M);
    assert.equal(paso(c, "ajuste").escenario, 1900 * M - 1720 * M);
    assert.equal(paso(c, "afd").escenario, 2100 * M);
    assert.equal(paso(c, "fbd").escenario, 450 * M);
    assert.equal(paso(c, "postgrado").base, 1500 * M);
    assert.equal(paso(c, "centrales").base, -(4100 * M - 1060 * M));
    assert.equal(paso(c, "centrales").escenario, -(4150 * M - 1120 * M));
  });
  it("closes exactly for base and scenario, both references and every year", () => {
    for (const ref of [REF(2024, 1200), REF(2025, 1500)]) {
      for (const i of [0, 1]) {
        for (const aparte of [false, true]) {
          const c = cadena(R(campus), ref, i, aparte)!;
          assert.ok(Math.abs(cierre(c, "base")) < 1e-3, `base ${ref.anio} ${i} ${aparte}`);
          assert.ok(Math.abs(cierre(c, "escenario")) < 1e-3, `escenario ${ref.anio} ${i} ${aparte}`);
          assert.equal(c.pasos[c.pasos.length - 1].base, ref.base.resultado[i]);
          assert.equal(c.pasos[c.pasos.length - 1].escenario, ref.escenario.resultado[i]);
        }
      }
    }
  });
  it("with research apart: costs without research, «margen sin investigación» and a research step right after it", () => {
    const c = cadena(R(campus), REF(), 1, true)!;
    assert.equal(c.aparte, true);
    assert.deepEqual(c.pasos.map((p) => p.id), ["ingreso", "costoSin", "margenSin", "investigacion", "ajuste", "afd", "fbd", "postgrado", "centrales", "resultado"]);
    assert.equal(paso(c, "investigacion").base, -(100 + 10 + 20) * M);
    assert.equal(paso(c, "costoSin").base, -(1060 - 130) * M);
    assert.equal(paso(c, "margenSin").base, (1600 - 930) * M);
    // The central-cost step is the same with or without the switch: the research stays inside the direct cost.
    assert.equal(paso(c, "centrales").base, paso(cadena(R(campus), REF(), 1, false)!, "centrales").base);
  });
  it("its margin is the one the KPI card shows for the whole UCN (the sum of the units' margins)", () => {
    for (const aparte of [false, true]) {
      const c = cadena(R(campus), REF(), 1, aparte)!;
      const unidades = campus.unidades.map((u) => margenEn(u, 1, aparte)!);
      assert.ok(Math.abs(c.margen.base - unidades.reduce((a, x) => a + x.margen.base, 0)) < 1e-3);
      assert.ok(Math.abs(c.margen.escenario - unidades.reduce((a, x) => a + x.margen.escenario, 0)) < 1e-3);
    }
  });
  it("ignores the switch when the research is not known for every unit", () => {
    const sin = campusDe([...UNIDADES().slice(0, 2), unidad("", "Facultad Nueva", { ib: m(300, 300), ie: m(300, 300), cb: m(250, 260), ce: m(250, 260), vb: null, ve: null })]);
    const c = cadena(R(sin), REF(), 1, true)!;
    assert.equal(c.aparte, false);
    assert.ok(c.pasos.some((p) => p.id === "margen"));
  });
  it("is null without data: no campus, no costs, a unit without costs, a year out of range", () => {
    assert.equal(cadena(R(null), REF(), 1, false), null);
    assert.equal(cadena(R(campusDe(UNIDADES(), false)), REF(), 1, false), null);
    assert.equal(cadena(R(campusDe([])), REF(), 1, false), null);
    const rota = campusDe([...UNIDADES(), { ...unidad("", "X", { ib: m(1, 1), ie: m(1, 1), cb: m(1, 1), ce: m(1, 1) }), costo_base: null, costo_escenario: null }]);
    assert.equal(cadena(R(rota), REF(), 1, false), null);
    assert.equal(cadena(R(campus), REF(), 5, false), null);
    assert.equal(cadena(R(campus), undefined as unknown as ReferenciaSalud, 1, false), null);
  });
});

describe("the lead sentences", () => {
  const anio = 2036;
  it("says the margin and the result with the scenario figures", () => {
    const c = cadena(R(campusDe(UNIDADES())), REF(), 1, false)!;
    assert.equal(fraseCadena(c, anio), "En 2036, de 1.720 M$ de ingreso por arancel queda un margen de docencia de 600 M$; al sumar los aportes del Estado y restar los costos centrales, la UCN termina con un superávit de 1.800 M$.");
  });
  it("speaks of a deficit and of a negative margin without a double minus", () => {
    const duro = campusDe([unidad("Antofagasta", "F", { ib: m(100, 100), ie: m(100, 100), cb: m(100, 160), ce: m(100, 160), vb: m(10, 10), ve: m(10, 10) })]);
    const ref = { ...REF(), escenario: lado(m(100, 100), m(4000, 5000)) };
    const f = fraseCadena(cadena(R(duro), ref, 1, false)!, anio);
    assert.match(f, /queda un margen de docencia negativo de 60 M\$;/);
    assert.match(f, /termina con un déficit de 900 M\$\.$/);
    assert.doesNotMatch(f, /−/);
  });
  it("with research apart it says «sin investigación» and that research is taken out next", () => {
    const f = fraseCadena(cadena(R(campusDe(UNIDADES())), REF(), 1, true)!, anio);
    assert.match(f, /queda un margen sin investigación de 730 M\$;/);
    assert.match(f, /al restar la investigación \(130 M\$\) y los costos centrales y sumar los aportes del Estado, la UCN termina con /);
  });
  it("says how much the margin and the result move against the base, and nothing when nothing moves", () => {
    const c = cadena(R(campusDe(UNIDADES())), REF(), 1, false)!;
    assert.equal(fraseCambio(c), "Frente a la base, el margen de docencia sube 60 M$ y el resultado de la UCN sube 150 M$.");
    const igual = cadena(R(campusDe(UNIDADES())), { ...REF(), escenario: REF().base }, 1, false)!;
    const sinCambio = { ...igual, pasos: igual.pasos.map((p) => ({ ...p, escenario: p.base })), margen: igual.margen, resultado: igual.resultado };
    assert.equal(fraseCambio({ ...sinCambio, margen: { base: 5, escenario: 5 }, resultado: { base: 7, escenario: 7 } }), null);
  });
  it("says «baja» and «no cambia» when only one of them moves", () => {
    const c = cadena(R(campusDe(UNIDADES())), REF(), 1, false)!;
    const f = fraseCambio({ ...c, margen: { base: 600 * M, escenario: 600 * M }, resultado: { base: 500 * M, escenario: 380.4 * M } });
    assert.equal(f, "Frente a la base, el margen de docencia no cambia y el resultado de la UCN baja 119,6 M$.");
  });
});

describe("the faculty table", () => {
  const campus = campusDe(UNIDADES());
  it("merges the same faculty of both campuses and sorts by the scenario margin, highest first", () => {
    const t = tablaFacultades(campus, 1, false)!;
    assert.deepEqual(t.filas.map((f) => f.facultad), ["Facultad de Humanidades", "Facultad Nueva"]);
    const h = t.filas[0];
    assert.equal(h.ingreso!.escenario, 1420 * M);
    assert.equal(h.costo!.escenario, 860 * M);
    assert.equal(h.margen!.escenario, 560 * M);
    assert.equal(h.cambio, (560 - 500) * M);
  });
  it("has a total equal to the chain's income, cost and margin", () => {
    for (const aparte of [false, true]) {
      const t = tablaFacultades(campus, 1, aparte)!;
      const c = cadena(R(campus), REF(), 1, aparte)!;
      const costo = c.pasos[1];
      assert.ok(Math.abs(t.total!.ingreso.escenario - c.pasos[0].escenario) < 1e-3);
      assert.ok(Math.abs(t.total!.costo.escenario + costo.escenario) < 1e-3);
      assert.ok(Math.abs(t.total!.margen.escenario - c.margen.escenario) < 1e-3);
      assert.ok(Math.abs(t.total!.margen.base - c.margen.base) < 1e-3);
      assert.ok(Math.abs(t.filas.reduce((a, f) => a + f.margen!.escenario, 0) - t.total!.margen.escenario) < 1e-3);
    }
  });
  it("respects the research switch", () => {
    const t = tablaFacultades(campus, 1, true)!;
    const h = t.filas.find((f) => f.facultad === "Facultad de Humanidades")!;
    assert.equal(h.costo!.escenario, (860 - 110) * M);
    assert.equal(h.margen!.escenario, (1420 - 750) * M);
  });
  it("marks the faculties the Campus map can show", () => {
    const t = tablaFacultades(campus, 1, false)!;
    assert.equal(t.filas.find((f) => f.facultad === "Facultad Nueva")!.enCampus, false);
    const conMapa = campusDe([unidad("Antofagasta", "Facultad de Humanidades", { ib: m(1, 1), ie: m(1, 1), cb: m(1, 1), ce: m(1, 1) })]);
    assert.equal(tablaFacultades(conMapa, 1, false)!.filas[0].enCampus, true);
  });
  it("shows an unknown faculty without numbers, last, and gives no total", () => {
    const rota = { ...unidad("", "Facultad Rota", { ib: m(1, 1), ie: m(1, 1), cb: m(1, 1), ce: m(1, 1) }), costo_base: null, costo_escenario: null };
    const t = tablaFacultades(campusDe([...UNIDADES(), rota]), 1, false)!;
    const f = t.filas[t.filas.length - 1];
    assert.equal(f.facultad, "Facultad Rota");
    assert.equal(f.costo, null);
    assert.equal(f.margen, null);
    assert.equal(f.cambio, null);
    assert.equal(t.total, null);
  });
  it("is null without costs", () => {
    assert.equal(tablaFacultades(campusDe(UNIDADES(), false), 1, false), null);
  });
});

describe("the data table of the chart", () => {
  it("has one row per step with base, scenario and difference", () => {
    const t = tablaCadena(cadena(R(campusDe(UNIDADES())), REF(), 1, false)!);
    assert.deepEqual(t.columnas, ["Paso", "Base (M$)", "Escenario (M$)", "Diferencia (M$)"]);
    assert.equal(t.filas.length, 9);
    assert.deepEqual(t.filas[0], ["Ingreso por arancel", "1.600", "1.720", "+120"]);
    assert.deepEqual(t.filas[1], ["Costo directo de las carreras", "−1.060", "−1.120", "−60"]);
  });
});

describe("the change drawn against its own base bar (D156)", () => {
  it("adds beyond the end of the base bar when the step grows, whatever its direction", () => {
    assert.deepEqual(tramosCambio(0, 100, 130), { agrega: [100, 130], quita: null });
    assert.deepEqual(tramosCambio(100, 40, 25), { agrega: [40, 25], quita: null });
    assert.deepEqual(tramosCambio(0, -30, -50), { agrega: [-30, -50], quita: null });
  });
  it("takes away from the end of the base bar when the step shrinks", () => {
    assert.deepEqual(tramosCambio(0, 100, 80), { agrega: null, quita: [100, 80] });
    assert.deepEqual(tramosCambio(100, 40, 60), { agrega: null, quita: [40, 60] });
  });
  it("takes the whole base bar away and adds on the other side when the step changes sign", () => {
    assert.deepEqual(tramosCambio(0, -30, 20), { agrega: [0, 20], quita: [-30, 0] });
    assert.deepEqual(tramosCambio(0, 30, -20), { agrega: [0, -20], quita: [30, 0] });
  });
  it("only adds when the base is zero", () => {
    assert.deepEqual(tramosCambio(50, 50, 70), { agrega: [50, 70], quita: null });
  });
});

describe("the waterfall bars of a chain", () => {
  const c = cadena(R(campusDe(UNIDADES())), REF(), 1, false)!;
  it("runs the level step by step: totals from zero, moving steps from the running level", () => {
    const b = barrasCadena(c.pasos, "escenario");
    assert.deepEqual(b[0], { desde: 0, hasta: 1720 });
    assert.deepEqual(b[1], { desde: 1720, hasta: 1720 - 1120 });
    assert.deepEqual(b[2], { desde: 0, hasta: 600 });
    assert.deepEqual(b[3], { desde: 600, hasta: 780 });
    assert.ok(Math.abs(b[b.length - 1].hasta - c.pasos[c.pasos.length - 1].escenario / M) < 1e-6);
  });
});

describe("the chart option", () => {
  type Serie = { name: string; type: string; data: number[][]; itemStyle?: { color?: string }; markLine?: { data: { xAxis: number }[] } };
  type Opcion = { yAxis: { inverse: boolean; data: string[] }; xAxis: { min: number; max: number }; series: Serie[]; legend: { data: string[] }; tooltip: { formatter: (p: unknown) => string } };
  const c = cadena(R(campusDe(UNIDADES())), REF(), 1, false)!;
  const op = (x: Cadena, ancho?: number) => opcionCadena(x, ancho) as unknown as Opcion;
  const T = TX.cadena;
  const igual = (): Cadena => {
    const x = cadena(R(campusDe(UNIDADES())), { ...REF(), escenario: REF().base }, 1, false)!;
    return { ...x, pasos: x.pasos.map((p) => ({ ...p, escenario: p.base + 0.04 * M })) };
  };
  it("draws the steps on the vertical axis in reading order, top to bottom", () => {
    const o = op(c);
    assert.equal(o.yAxis.inverse, true);
    assert.equal(o.yAxis.data[0], "Ingreso por arancel");
    assert.equal(o.yAxis.data[o.yAxis.data.length - 1], "Resultado UCN");
    assert.equal(o.yAxis.data.length, 9);
  });
  it("draws one base bar per step, and the change apart by its effect on the result", () => {
    const o = op(c);
    assert.deepEqual(o.legend.data, [T.base, T.mejora, T.empeora]);
    const base = o.series.find((s) => s.name === T.base)!;
    assert.equal(base.data.length, 9);
    assert.deepEqual(base.data[0], [0, 0, 1600]);
    assert.deepEqual(base.data[1], [1, 1600, 540]);
    // More income is good (blue, beyond the base bar); more cost is bad (orange, beyond the end of its bar).
    assert.deepEqual(o.series.find((s) => s.name === T.mejora)!.data.find((d) => d[0] === 0), [0, 1600, 1720, 0]);
    assert.deepEqual(o.series.find((s) => s.name === T.empeora)!.data.find((d) => d[0] === 1), [1, 540, 480, 0]);
  });
  it("flags what is taken away from the base bar", () => {
    // The FBD of the fixture falls from 500 to 450.
    const i = c.pasos.findIndex((p) => p.id === "fbd");
    const d = op(c).series.find((s) => s.name === T.empeora)!.data.find((x) => x[0] === i)!;
    assert.equal(d[3], 1);
    assert.ok(Math.abs(Math.abs(d[2] - d[1]) - 50) < 1e-6);
  });
  it("draws only the base when base and scenario are equal at one decimal", () => {
    const o = op(igual());
    assert.deepEqual(o.legend.data, [T.igual]);
    assert.equal(o.series.length, 1);
  });
  it("writes the sum next to each bar: base, change and scenario, and it adds up", () => {
    const t = tramosCadena(c);
    assert.deepEqual(t[0].rotulo, { base: "1.600", cambio: "+120", escenario: "1.720" });
    assert.deepEqual(t[1].rotulo, { base: "−1.060", cambio: "−60", escenario: "−1.120" });
    const fijo = t[c.pasos.findIndex((p) => p.id === "postgrado")];
    assert.equal(fijo.rotulo.cambio, null);
  });
  it("shows one decimal when the change is too small for whole M$", () => {
    const pasos = igual().pasos.map((p) => (p.id === "ingreso" ? { ...p, base: 100 * M, escenario: 100.3 * M } : p));
    assert.equal(tramosCadena({ ...c, pasos })[0].rotulo.cambio, "+0,3");
  });
  it("keeps every bar and every change inside the axis, also below zero", () => {
    const pasos: Cadena["pasos"] = [
      { id: "ingreso", tipo: "total", base: 20 * M, escenario: 25 * M }, { id: "centrales", tipo: "cambio", base: -50 * M, escenario: -60 * M }, { id: "resultado", tipo: "total", base: -30 * M, escenario: -35 * M },
    ];
    const o = op({ ...c, pasos });
    assert.equal(o.xAxis.min, -40);
    assert.equal(o.xAxis.max, 25);
  });
  it("marks the zero and describes the hovered step, not its neighbour", () => {
    const o = op(c);
    assert.deepEqual(o.series[0].markLine?.data, [{ xAxis: 0 }]);
    const texto = o.tooltip.formatter([{ dataIndex: 0, value: [2, 0, 540] }]);
    assert.match(texto, /Margen de docencia/);
    assert.match(texto, /Base: 540 M\$/);
  });
  it("needs taller rows when the sum goes in two lines on a narrow screen", () => {
    assert.ok(altoCadena(9, true, 320) > altoCadena(9, true, 900));
    assert.equal(altoCadena(9, false, 320), altoCadena(9, false, 900));
  });
});

describe("texts of the tab", () => {
  it("names the tab, the details block and the notes the spec asks for", () => {
    assert.equal(QUANTUM_TEXTOS.pagina.pestanas.finanzas, "Finanzas");
    assert.equal(TX.cadena.pasosTitulo, "Qué es cada paso");
    assert.match(TX.cadena.pasos.ajuste.explica, /montos facturados de sus propios datos/);
    assert.match(TX.cadena.pasos.ajuste.explica, /concilia ambos/);
    for (const k of ["afd", "fbd", "centrales"] as const) assert.match(TX.cadena.pasos[k].explica, /no se reparten entre facultades porque no hay una regla oficial/);
    assert.equal(TX.facultades.verEnCampus, "Ver en Campus");
  });
  it("keeps every sentence free of instructions on how to load data", () => {
    assert.doesNotMatch(`${TX.sinSalud} ${TX.sinCadena}`, /cargu|publiqu|--con-costos|script/i);
  });
});

describe("the faculty table: does anything change", () => {
  const sinCambio = (): UnidadCampus[] => [unidad("Antofagasta", "Facultad A", { ib: m(100, 100), ie: m(100, 100), cb: m(60, 60), ce: m(60, 60) })];
  it("is false when base and scenario are the same in every row", () => {
    assert.equal(hayCambioFacultades(tablaFacultades(campusDe(sinCambio()), 1, false)!), false);
  });
  it("is true when some faculty has a different income, cost or margin", () => {
    assert.equal(hayCambioFacultades(tablaFacultades(campusDe(UNIDADES()), 1, false)!), true);
    const soloCosto = [unidad("Antofagasta", "Facultad A", { ib: m(100, 100), ie: m(100, 100), cb: m(60, 60), ce: m(60, 70) })];
    assert.equal(hayCambioFacultades(tablaFacultades(campusDe(soloCosto), 1, false)!), true);
  });
  it("ignores differences below one decimal of M$ and rows without figures", () => {
    const ruido = [unidad("Antofagasta", "Facultad A", { ib: m(100, 100), ie: [100 * M, 100 * M + 0.03 * M], cb: m(60, 60), ce: m(60, 60) })];
    assert.equal(hayCambioFacultades(tablaFacultades(campusDe(ruido), 1, false)!), false);
    const rota = { ...unidad("", "Facultad Rota", { ib: m(1, 1), ie: m(1, 5), cb: m(1, 1), ce: m(1, 1) }), costo_base: null, costo_escenario: null };
    assert.equal(hayCambioFacultades(tablaFacultades(campusDe([...sinCambio(), rota]), 1, false)!), false);
  });
});
