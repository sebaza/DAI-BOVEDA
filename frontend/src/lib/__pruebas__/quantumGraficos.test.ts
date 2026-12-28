// Tests of the chart options of DAI Quantum (pure functions: data -> option).
import assert from "node:assert/strict";
import { describe, it } from "node:test";

import type { Banda, FilaCohorte, Flujo, IngresoPagador, PuntoHistorico, RadiografiaIngresos, ResultadoFinanzas, Serie } from "../quantum";
import { construirFlujo } from "../quantumFlujo";
import { QUANTUM_TEXTOS } from "../quantumTextos";
import { ANCHO_POR_DEFECTO, NODOS_SANKEY, altoGrafico, arribaLeyenda, filasLeyenda, opcionCohortes, opcionIngresos, opcionMatricula, opcionSankey } from "../quantumGraficos";

const banda = (e: number, d = 10): Banda => ({ esperado: e, p5: e - d, p50: e, p95: e + d, extrapolado: false });
const bandas = (xs: number[]) => xs.map((x) => banda(x));
const serie = (xs: number[]): Serie => ({
  matricula_activa: bandas(xs), ingresos: bandas(xs.map(() => 0)), traslados_entrantes: bandas(xs.map(() => 0)), egresos: bandas(xs.map(() => 0)),
  titulados: null, cambio_programa: bandas(xs.map(() => 0)), eliminacion: bandas(xs.map(() => 0)), dejo_ucn: bandas(xs.map(() => 0)),
});
const hist = (anio: number, m: number): PuntoHistorico => ({
  anio, matricula_activa: m, ingresos: null, traslados_entrantes: null, egresos: null, titulados: null, cambio_programa: null, eliminacion: null, dejo_ucn: null,
});

type S = { name?: string; type: string; stack?: string; data: unknown[]; lineStyle?: { type?: string; color?: string; opacity?: number }; areaStyle?: { opacity?: number } };

describe("opcionMatricula", () => {
  const h = [hist(2023, 900), hist(2024, 950)];
  it("draws the official (SIES) figure as points on the history years only", () => {
    const o = opcionMatricula(h, serie([950, 960, 970]), serie([950, 1000, 1100]), [2024, 2025, 2026], [{ anio: 2023, matricula_oficial: 1000, programas: 2 }]) as { series: S[] };
    const oficial = o.series.find((s) => s.name === "Oficial (SIES)") as S;
    assert.deepEqual(oficial.data, [1000, null, null, null]);
  });
  const op = opcionMatricula(h, serie([950, 960, 970]), serie([950, 1000, 1100]), [2024, 2025, 2026]) as { series: S[]; xAxis: { data: string[] } };
  const por = (n: string) => op.series.find((s) => s.name === n) as S;

  it("spans history and projected years on one axis", () => {
    assert.deepEqual(op.xAxis.data, ["2023", "2024", "2025", "2026"]);
  });
  it("draws history solid, base dashed, scenario with a band", () => {
    const historico = por("Histórico");
    assert.equal(historico.lineStyle?.type ?? "solid", "solid");
    assert.deepEqual(historico.data, [900, 950, null, null]);
    assert.equal(por("Base").lineStyle?.type, "dashed");
    assert.deepEqual(por("Base").data, [null, 950, 960, 970]);
    assert.deepEqual(por("Escenario").data, [null, 950, 1000, 1100]);
    assert.notEqual(por("Escenario").lineStyle?.type, "dashed");
  });
  it("draws the 5-95 band as two stacked areas (invisible floor + visible width)", () => {
    const suelo = op.series.find((s) => s.name === "Rango probable (suelo)") as S;
    const ancho = op.series.find((s) => s.name === "Rango probable") as S;
    assert.equal(suelo.stack, ancho.stack);
    assert.equal(suelo.type, "line");
    assert.deepEqual(suelo.data, [null, 940, 990, 1090]);
    assert.deepEqual(ancho.data, [null, 20, 20, 20]);
    assert.ok((ancho.areaStyle?.opacity ?? 0) > 0);
    assert.equal(suelo.areaStyle?.opacity, 0);
  });
  type Leyenda = { legend: { data: { name: string; icon?: string }[] }; grid: { top: number }; series: (S & { itemStyle?: { color?: string } })[] };
  const ley = opcionMatricula(h, serie([950, 960, 970]), serie([950, 1000, 1100]), [2024, 2025, 2026], [{ anio: 2023, matricula_oficial: 1000, programas: 2 }]) as unknown as Leyenda;
  const icono = (n: string) => ley.legend.data.find((d) => d.name === n)?.icon;
  it("legend icons show the line style itself: solid, dashed, diamond", () => {
    assert.equal(icono("Histórico"), icono("Escenario"));
    assert.notEqual(icono("Base"), icono("Escenario"));
    assert.match(icono("Base") ?? "", /^path:/);
    assert.equal(icono("Oficial (SIES)"), "diamond");
  });
  it("the band legend swatch uses the band colour", () => {
    const ancho = ley.series.find((s) => s.name === "Rango probable")!;
    assert.equal(ancho.itemStyle?.color, (ancho.areaStyle as { color?: string }).color);
  });
  it("leaves room for the legend rows that fit the default width", () => assert.ok(ley.grid.top >= 30));

  describe("reference with intake growth (D149)", () => {
    const ref = { pct: 8, desde: 2024, hasta: 2041, ingresos: [100, 101, 102], matricula_activa: [950, 975, 990] };
    const con = opcionMatricula(h, serie([950, 960, 970]), serie([950, 1000, 1100]), [2024, 2025, 2026], [], ref) as unknown as Leyenda & { tooltip: unknown };
    const linea = con.series.find((s) => s.name === "Con más matrícula nueva") as S & { itemStyle?: { color?: string }; showSymbol?: boolean };
    it("draws a dotted line from the first projected year (the cut year is not plotted twice), with its own colour and legend entry", () => {
      assert.deepEqual(linea.data, [null, null, 975, 990]);
      assert.equal(linea.lineStyle?.type, "dotted");
      assert.equal(linea.showSymbol, false);
      const colores = con.series.filter((s) => s.name !== linea.name).map((s) => s.lineStyle?.color);
      assert.ok(!colores.includes(linea.lineStyle?.color));
      const entrada = con.legend.data.find((d) => d.name === "Con más matrícula nueva");
      assert.ok(entrada && /^path:/.test(entrada.icon ?? ""));
      assert.notEqual(entrada?.icon, con.legend.data.find((d) => d.name === "Base")?.icon);
    });
    it("is left out, with its legend entry, when the result has none (older packages)", () => {
      for (const sin of [undefined, null]) {
        const o = opcionMatricula(h, serie([950, 960, 970]), serie([950, 1000, 1100]), [2024, 2025, 2026], [], sin) as unknown as Leyenda;
        assert.ok(!o.series.some((s) => s.name === "Con más matrícula nueva") && !o.legend.data.some((d) => d.name === "Con más matrícula nueva"));
      }
    });
  });
});

const cerca = (a: number, b: number) => assert.ok(Math.abs(a - b) < 1e-9, `${a} != ${b}`);

type Op = { series: { type: string; data: { name: string }[]; links: { source: string; target: string; value: number }[] }[] };

describe("opcionSankey", () => {
  it("names the centre node for what it adds up: everybody who goes through the year", () => {
    assert.equal(NODOS_SANKEY.matricula, "Personas que pasan en el año");
  });
  // previo + entradas − salidas = siguen (880 + 340 − 220 = 1000), como lo sirve el backend.
  const flujo: Flujo = { anio: 2027, previo: 880, ingresos: 300, traslados_entrantes: 40, egresos: 120, cambio_programa: 30, eliminacion: 50, dejo_ucn: 20, siguen: 1000 };
  const op = opcionSankey(flujo) as Op;
  const { links, data } = op.series[0];
  const valor = (s: string, t: string) => links.find((l) => l.source === s && l.target === t)?.value;

  it("is a sankey series", () => assert.equal(op.series[0].type, "sankey"));
  it("every link is a served Flujo field, through a hub node", () => {
    const names = new Set(data.map((n) => n.name));
    for (const l of links) { assert.ok(names.has(l.source) && names.has(l.target)); assert.ok(l.source === "matricula" || l.target === "matricula", "link must touch the hub"); }
    assert.equal(links.length, 8);
    assert.equal(valor("previo", "matricula"), flujo.previo);
    assert.equal(valor("ingresos", "matricula"), flujo.ingresos);
    assert.equal(valor("traslados", "matricula"), flujo.traslados_entrantes);
    assert.equal(valor("matricula", "egresos"), flujo.egresos);
    assert.equal(valor("matricula", "cambio_programa"), flujo.cambio_programa);
    assert.equal(valor("matricula", "eliminacion"), flujo.eliminacion);
    assert.equal(valor("matricula", "dejo_ucn"), flujo.dejo_ucn);
    assert.equal(valor("matricula", "siguen"), flujo.siguen);
  });
  it("sankey nodes conserve: hub inflow equals hub outflow", () => {
    const entra = links.filter((l) => l.target === "matricula").reduce((s, l) => s + l.value, 0);
    const sale = links.filter((l) => l.source === "matricula").reduce((s, l) => s + l.value, 0);
    cerca(entra, sale);
  });
  it("skips zero-valued links", () => {
    const o = opcionSankey({ ...flujo, traslados_entrantes: 0, dejo_ucn: 0 }) as Op;
    assert.ok(o.series[0].links.every((l) => l.value > 0));
  });
  it("keeps every node in a fixed order, year after year (no relayout)", () => {
    const s = op.series[0] as unknown as { layoutIterations: number; nodeGap: number };
    assert.equal(s.layoutIterations, 0);
    assert.ok(s.nodeGap >= 16, "small nodes need room for their labels");
    const orden = ["previo", "ingresos", "traslados", "matricula", "siguen", "egresos", "dejo_ucn", "eliminacion", "cambio_programa"];
    assert.deepEqual(data.map((n) => n.name), orden);
    const otro = opcionSankey({ ...flujo, egresos: 900, siguen: 220 }) as Op;
    assert.deepEqual(otro.series[0].data.map((n) => n.name), orden);
  });
  it("labels each node with its count", () => {
    const nodo = (op.series[0].data as unknown as { name: string; label: { formatter: string } }[]).find((n) => n.name === "siguen");
    assert.equal(nodo?.label.formatter, `${NODOS_SANKEY.siguen} · 1.000`);
  });
  it("shows a small but nonzero flow as <1, never as 0", () => {
    const o = opcionSankey({ ...flujo, cambio_programa: 0.2, siguen: 1029.8 }) as unknown as { series: { data: { name: string; label: { formatter: string } }[] }[] };
    assert.equal(o.series[0].data.find((n) => n.name === "cambio_programa")?.label.formatter, `${NODOS_SANKEY.cambio_programa} · <1`);
  });
  it("labels the prior stock as served, not estimated", () => {
    const nodo = (op.series[0].data as unknown as { name: string; label: { formatter: string } }[]).find((n) => n.name === "previo");
    assert.ok(nodo?.label.formatter.startsWith(NODOS_SANKEY.previo));
    assert.doesNotMatch(NODOS_SANKEY.previo, /estimad/);
  });
});

describe("opcionCohortes", () => {
  const filas: FilaCohorte[] = [
    { cohorte: 2024, activos: [100, 80, 60], egresos: [0, 5, 20], titulados: [0, 1, 9] },
    { cohorte: 2026, activos: [null, null, 120], egresos: [null, null, 0], titulados: [null, null, 0] },
  ];
  const op = opcionCohortes(filas, [2024, 2025, 2026]) as { series: { type: string; data: (number | null)[][] }[]; xAxis: { data: string[] }; yAxis: { data: string[] } };

  it("is a heatmap with year and cohort axes", () => {
    assert.equal(op.series[0].type, "heatmap");
    assert.deepEqual(op.xAxis.data, ["2024", "2025", "2026"]);
    assert.deepEqual(op.yAxis.data, ["2024", "2026"]);
  });
  it("switches between actives, egresses and titles", () => {
    const eg = opcionCohortes(filas, [2024, 2025, 2026], "egresos") as { series: { data: number[][] }[]; tooltip: { formatter: (p: unknown) => string } };
    assert.deepEqual(eg.series[0].data, [[0, 0, 0], [1, 0, 5], [2, 0, 20], [2, 1, 0]]);
    assert.match(eg.tooltip.formatter({ data: [2, 0, 20] }), /egres/);
    const ti = opcionCohortes(filas, [2024, 2025, 2026], "titulados") as { series: { data: number[][] }[] };
    assert.deepEqual(ti.series[0].data.find((d) => d[0] === 2 && d[1] === 0), [2, 0, 9]);
    const sinTit = opcionCohortes([{ ...filas[0], titulados: null }], [2024, 2025, 2026], "titulados") as { series: { data: number[][] }[] };
    assert.deepEqual(sinTit.series[0].data, []);
  });
  it("cohort heatmap leaves null cells empty, never zero", () => {
    const data = op.series[0].data;
    assert.equal(data.length, 4);
    assert.ok(data.every((d) => typeof d[2] === "number" && d[2] > 0));
    assert.ok(!data.some((d) => d[0] === 0 && d[1] === 1));
  });
});

describe("opcionIngresos", () => {
  const PAGADORES = ["gratuidad", "cae", "fscu", "becas_externas", "otros_beneficios", "saldo"];
  const NO_PERCIBIDOS = ["gratuidad_ucn", "rebaja_gratuidad", "becas_internas", "posicionamiento", "decil"];
  const pagador = (p: string, tipo: IngresoPagador["tipo"], base: number[], escenario: number[]): IngresoPagador => ({ pagador: p, etiqueta: `E-${p}`, tipo, base, escenario });
  const fin: ResultadoFinanzas = {
    version_finanzas: "f1", anio_base: 2024, nota: "Monto facturado, no recaudado.", rango: "solo_monte_carlo",
    ingreso_base: bandas([10, 20]), ingreso_escenario: bandas([10, 21]), ingreso_diferencia: bandas([0, 1]), no_percibido_base: [1, 1], no_percibido_escenario: [1, 2],
    por_pagador: [
      ...PAGADORES.map((p, i) => pagador(p, "ingreso", [(i + 1) * 1e6, (i + 1) * 2e6], [(i + 1) * 1.5e6, (i + 1) * 3e6])),
      ...NO_PERCIBIDOS.map((p) => pagador(p, "no_percibido", [5, 5], [6, 6])),
    ],
    unidades: [], conciliacion: {},
  };
  const op = opcionIngresos(fin, [2026, 2027], "base") as { series: { name: string; type: string; stack: string; data: number[] }[]; xAxis: { data: string[] }; legend: { data: string[] } };
  it("builds one stacked series per income payer, in the fixed order", () => {
    assert.equal(op.series.length, 6);
    assert.deepEqual(op.series.map((s) => s.name), ["Estado (gratuidad)", "CAE", "FSCU", "Becas externas", "Otros beneficios", "Estudiante y familia"]);
    assert.deepEqual(op.legend.data, op.series.map((s) => s.name));
    assert.ok(op.series.every((s) => s.stack === "ingreso" && s.type === "line"));
    assert.deepEqual(op.xAxis.data, ["2026", "2027"]);
  });
  it("shows millions of pesos and never stacks what the UCN forgoes", () => {
    assert.deepEqual(op.series[0].data, [1, 2]);
    assert.deepEqual(op.series[5].data, [6, 12]);
    assert.ok(!op.series.some((s) => /gratuidad_ucn|Brecha/.test(s.name)));
  });
  it("switches between the base and the scenario", () => {
    const e = opcionIngresos(fin, [2026, 2027], "escenario") as { series: { data: number[] }[] };
    assert.deepEqual(e.series[0].data, [1.5, 3]);
  });
});

describe("legend space (never over the plot)", () => {
  const nombres = ["Histórico", "Oficial (SIES)", "Base", "Con más matrícula nueva", "Escenario", "Rango probable"];
  it("counts the rows from the names and the available width", () => {
    assert.equal(filasLeyenda([], 600), 0);
    assert.equal(filasLeyenda(["Base"], 300), 1);
    assert.equal(filasLeyenda(nombres, 1200), 1);
    assert.ok(filasLeyenda(nombres, 640) >= 2);
    assert.ok(filasLeyenda(nombres, 290) >= 3);
  });
  it("more width never needs more rows, and a longer name never needs fewer", () => {
    for (const ancho of [290, 360, 480, 640, 900]) assert.ok(filasLeyenda(nombres, ancho) >= filasLeyenda(nombres, ancho + 100));
    assert.ok(filasLeyenda([...nombres, "Una entrada de leyenda larguísima"], 360) >= filasLeyenda(nombres, 360));
  });
  it("a name wider than the whole width still takes one row of its own, never loops", () => {
    assert.equal(filasLeyenda(["x".repeat(200)], 100), 1);
    assert.equal(filasLeyenda(["x".repeat(200), "y".repeat(200)], 100), 2);
  });
  it("the top offset grows with the rows and the chart grows with it, so the plot keeps its height", () => {
    const [angosto, ancho] = [arribaLeyenda(nombres, 290), arribaLeyenda(nombres, 1200)];
    assert.ok(angosto > ancho);
    assert.ok(arribaLeyenda(nombres, 290, { extra: 24 }) === angosto + 24);
    const opcion = (top: number) => ({ grid: { top } });
    assert.equal(altoGrafico(opcion(angosto), 230) - altoGrafico(opcion(ancho), 230), angosto - ancho);
    assert.ok(altoGrafico(opcion(ancho), 230) >= 230 + ancho);
  });
  it("no width (0 or unknown) uses a sensible desktop default", () => {
    assert.equal(arribaLeyenda(nombres, 0), arribaLeyenda(nombres, ANCHO_POR_DEFECTO));
    assert.equal(arribaLeyenda(nombres), arribaLeyenda(nombres, ANCHO_POR_DEFECTO));
  });
});

describe("charts reserve their legend by width", () => {
  type L = { grid: { top: number }; legend: { top: number; data: { name: string }[] } };
  const h = [hist(2023, 900), hist(2024, 950)];
  const m = (ancho?: number) => opcionMatricula(h, serie([950, 960, 970]), serie([950, 1000, 1100]), [2024, 2025, 2026], [{ anio: 2023, matricula_oficial: 1000, programas: 2 }], { pct: 8, desde: 2024, hasta: 2041, ingresos: [1, 1, 1], matricula_activa: [950, 975, 990] }, ancho) as unknown as L;
  it("matrícula: the plot starts below every legend row at 390 px and does not waste space on desktop", () => {
    const [chico, grande] = [m(290), m(1100)];
    assert.ok(chico.grid.top > grande.grid.top);
    assert.ok(chico.grid.top >= arribaLeyenda(chico.legend.data.map((d) => d.name), 290));
    assert.equal(grande.grid.top, arribaLeyenda(grande.legend.data.map((d) => d.name), 1100, { extra: 24 }));
  });
  it("matrícula: the Y axis says what it counts", () => assert.equal((m(900) as unknown as { yAxis: { name: string } }).yAxis.name, "Estudiantes"));
  it("matrícula legend uses the plain names", () => {
    assert.deepEqual(m(900).legend.data.map((d) => d.name), ["Histórico", "Oficial (SIES)", "Base", "Con más matrícula nueva", "Escenario", "Rango probable"]);
  });
});

describe("opcionIngresos: base total, unit and legend space", () => {
  const pagador = (p: string, base: number[], escenario: number[]): IngresoPagador => ({ pagador: p, etiqueta: p, tipo: "ingreso", base, escenario });
  const mk = (escenario: number[]): ResultadoFinanzas => ({
    version_finanzas: "f", anio_base: 2024, nota: "", rango: "solo_monte_carlo", ingreso_base: [], ingreso_escenario: [], ingreso_diferencia: [], no_percibido_base: [], no_percibido_escenario: [],
    por_pagador: [pagador("gratuidad", [10e6, 20e6], escenario), pagador("saldo", [30e6, 30e6], [30e6, 30e6])], unidades: [], conciliacion: {},
  });
  type O = { series: { name: string; type: string; stack?: string; data: number[]; smooth?: boolean; lineStyle?: { type?: string } }[]; legend: { data: (string | { name: string })[] }; yAxis: { name: string }; grid: { top: number } };
  const nom = (d: string | { name: string }): string => (typeof d === "string" ? d : d.name);
  it("scenario view draws the base total as a dashed unstacked line when it differs visibly", () => {
    const o = opcionIngresos(mk([10e6, 30e6]), [2026, 2027], "escenario") as unknown as O;
    const total = o.series.find((s) => s.name === "Total de la base")!;
    assert.deepEqual(total.data, [40, 50]);
    assert.equal(total.stack, undefined);
    assert.equal(total.lineStyle?.type, "dashed");
    assert.equal(total.smooth, false);
    assert.ok(o.legend.data.some((d) => nom(d) === "Total de la base"));
  });
  it("leaves it out in the base view and when the totals are the same to the eye", () => {
    assert.ok(!(opcionIngresos(mk([10e6, 30e6]), [2026, 2027], "base") as unknown as O).series.some((s) => s.name === "Total de la base"));
    assert.ok(!(opcionIngresos(mk([10e6, 20e6]), [2026, 2027], "escenario") as unknown as O).series.some((s) => s.name === "Total de la base"));
    assert.ok(!(opcionIngresos(mk([10e6, 20.01e6]), [2026, 2027], "escenario") as unknown as O).series.some((s) => s.name === "Total de la base"));
  });
  it("the axis unit is M$ and the plot starts below the legend and the axis name", () => {
    const [a, b] = [opcionIngresos(mk([10e6, 30e6]), [2026, 2027], "escenario", 290) as unknown as O, opcionIngresos(mk([10e6, 30e6]), [2026, 2027], "escenario", 1100) as unknown as O];
    assert.equal(a.yAxis.name, "M$");
    assert.ok(a.grid.top >= arribaLeyenda(a.legend.data.map(nom), 290, { icono: 25, hueco: 10, extra: 24 }));
    assert.ok(a.grid.top > b.grid.top);
  });
});

describe("opcionCohortes: axes and colour scale", () => {
  const filas: FilaCohorte[] = [{ cohorte: 2024, activos: [100, 80, 60], egresos: [0, 5, 20], titulados: null }];
  type O = { xAxis: { name: string }; yAxis: { name: string }; grid: { top: number }; visualMap: { top: number | string; text: string[]; max: number } };
  it("names both axes", () => {
    const o = opcionCohortes(filas, [2024, 2025, 2026]) as unknown as O;
    assert.equal(o.xAxis.name, "Año");
    assert.equal(o.yAxis.name, "Año de ingreso");
  });
  it("shows 0 and the maximum with its unit at the top, before the matrix", () => {
    const o = opcionCohortes(filas, [2024, 2025, 2026], "activos", 900) as unknown as O;
    assert.equal(o.visualMap.top, 0);
    assert.deepEqual(o.visualMap.text, ["100 personas activas", "0"]);
    assert.ok(o.grid.top >= 44);
    assert.deepEqual((opcionCohortes(filas, [2024, 2025, 2026], "egresos", 900) as unknown as O).visualMap.text, ["20 egresados", "0"]);
  });
  it("on a narrow chart the numbers go without the unit (it is in the reading line)", () => {
    assert.deepEqual((opcionCohortes(filas, [2024, 2025, 2026], "activos", 290) as unknown as O).visualMap.text, ["100", "0"]);
  });
});

describe("opcionSankey at narrow widths", () => {
  const flujo: Flujo = { anio: 2027, previo: 880, ingresos: 300, traslados_entrantes: 40, egresos: 120, cambio_programa: 30, eliminacion: 50, dejo_ucn: 20, siguen: 1000 };
  type N = { name: string; depth: number; label: { formatter: string; position?: string; fontSize?: number } };
  type O = { series: { left: number; right: number; top: number; nodeGap: number; data: N[]; label: { fontSize: number } }[] };
  const [ancho, angosto] = [opcionSankey(flujo, 900) as unknown as O, opcionSankey(flujo, 290) as unknown as O];
  it("keeps the wide layout as it was", () => {
    assert.equal(ancho.series[0].right, 210);
    assert.equal(ancho.series[0].data.find((n) => n.name === "siguen")?.label.formatter, `${NODOS_SANKEY.siguen} · 1.000`);
    assert.equal(opcionSankey(flujo) && (opcionSankey(flujo) as unknown as O).series[0].right, 210);
  });
  it("at 290 px labels are two short lines, with their own margins and the centre label above the node", () => {
    const s = angosto.series[0];
    assert.ok(s.left + s.right <= 200, "the nodes keep room to be drawn");
    assert.ok(s.nodeGap >= 28, "two-line labels of small neighbouring nodes cannot touch");
    assert.ok(s.top >= 32, "room for the centre label above its node");
    for (const n of s.data) {
      const lineas = n.label.formatter.split("\n");
      assert.equal(lineas.length, 2, n.name);
      assert.ok(lineas.every((l) => l.length <= 16), `${n.name}: ${n.label.formatter}`);
    }
    assert.equal(s.data.find((n) => n.name === "matricula")?.label.position, "top");
    assert.equal(s.data.find((n) => n.name === "previo")?.label.position, "left");
    assert.equal(s.data.find((n) => n.name === "siguen")?.label.position, "right");
  });
  it("the narrow labels still show the count, and <1 for a small nonzero flow", () => {
    const o = opcionSankey({ ...flujo, cambio_programa: 0.2, siguen: 1029.8 }, 290) as unknown as O;
    assert.match(o.series[0].data.find((n) => n.name === "cambio_programa")!.label.formatter, /<1$/);
    assert.match(o.series[0].data.find((n) => n.name === "siguen")!.label.formatter, /1\.030$/);
  });
});

describe("same payer names and colours in the chart, its table and the income breakdown", () => {
  const NOMBRES = { gratuidad: "Estado (gratuidad)", saldo: "Estudiante y familia", cae: "CAE", fscu: "FSCU", becas_externas: "Becas externas", otros_beneficios: "Otros beneficios" };
  const ids = Object.keys(NOMBRES);
  const pagador = (p: string): IngresoPagador => ({ pagador: p, etiqueta: `Etiqueta del servidor de ${p}`, tipo: "ingreso", base: [1e6, 2e6], escenario: [1e6, 3e6] });
  const fin = { por_pagador: ids.map(pagador) } as unknown as ResultadoFinanzas;
  it("one source of names: the seven the interface uses", () => {
    assert.deepEqual(Object.fromEntries(ids.map((i) => [i, QUANTUM_TEXTOS.ingresos.pagadores[i as keyof typeof QUANTUM_TEXTOS.ingresos.pagadores]])), NOMBRES);
    assert.equal(QUANTUM_TEXTOS.ingresos.noPercibidoTotal, "No percibido por la UCN");
  });
  it("the chart names every series from it, never with the server's label", () => {
    const o = opcionIngresos(fin, [2026, 2027], "base") as { series: { name: string; itemStyle: { color: string } }[] };
    assert.deepEqual(o.series.map((s) => s.name), ids.map((i) => NOMBRES[i as keyof typeof NOMBRES]));
  });
  it("the income breakdown uses the same names and the same colours for the same payer", () => {
    const rad = {
      unidad: "M$ de 2024", pagadores_ingreso: ids, pagadores_no_percibido: ["gratuidad_ucn"],
      filas: [{ semestre: 1, ingreso_base: ids.map(() => 1e6), ingreso_escenario: ids.map(() => 2e6), no_percibido_base: [1e6], no_percibido_escenario: [1e6] }],
    } as unknown as RadiografiaIngresos;
    const nombre = (p: string): string => (QUANTUM_TEXTOS.ingresos.pagadores as Record<string, string>)[p] ?? p;
    const flujo = construirFlujo(rad, nombre);
    const o = opcionIngresos(fin, [2026, 2027], "base") as { series: { name: string; itemStyle: { color: string } }[] };
    for (const id of ids) {
      const d = flujo.destinos.find((x) => x.id === id)!;
      const s = o.series.find((x) => x.name === NOMBRES[id as keyof typeof NOMBRES])!;
      assert.equal(d.etiqueta, NOMBRES[id as keyof typeof NOMBRES]);
      assert.equal(d.color, s.itemStyle.color, id);
    }
    assert.equal(flujo.destinos.find((x) => x.id === "noPercibido")!.etiqueta, "No percibido por la UCN");
  });
});
