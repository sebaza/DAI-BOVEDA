// Tests of the chart options of DAI Quantum (pure functions: data -> option).
import assert from "node:assert/strict";
import { describe, it } from "node:test";

import type { Banda, FilaCohorte, Flujo, IngresoPagador, PuntoHistorico, ResultadoFinanzas, Serie } from "../quantum";
import { NODOS_SANKEY, opcionCohortes, opcionIngresos, opcionMatricula, opcionSankey } from "../quantumGraficos";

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
    const oficial = o.series.find((s) => s.name === "Cifra oficial (SIES)") as S;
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
    assert.equal(por("Base (ingresos constantes)").lineStyle?.type, "dashed");
    assert.deepEqual(por("Base (ingresos constantes)").data, [null, 950, 960, 970]);
    assert.deepEqual(por("Escenario").data, [null, 950, 1000, 1100]);
    assert.notEqual(por("Escenario").lineStyle?.type, "dashed");
  });
  it("draws the 5-95 band as two stacked areas (invisible floor + visible width)", () => {
    const suelo = op.series.find((s) => s.name === "Banda 5–95 % (suelo)") as S;
    const ancho = op.series.find((s) => s.name === "Banda 5–95 %") as S;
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
    assert.notEqual(icono("Base (ingresos constantes)"), icono("Escenario"));
    assert.match(icono("Base (ingresos constantes)") ?? "", /^path:/);
    assert.equal(icono("Cifra oficial (SIES)"), "diamond");
  });
  it("the band legend swatch uses the band colour", () => {
    const ancho = ley.series.find((s) => s.name === "Banda 5–95 %")!;
    assert.equal(ancho.itemStyle?.color, (ancho.areaStyle as { color?: string }).color);
  });
  it("leaves room for a legend that wraps to two rows", () => assert.ok(ley.grid.top >= 56));

  describe("reference with intake growth (D149)", () => {
    const ref = { pct: 8, desde: 2024, hasta: 2041, ingresos: [100, 101, 102], matricula_activa: [950, 975, 990] };
    const con = opcionMatricula(h, serie([950, 960, 970]), serie([950, 1000, 1100]), [2024, 2025, 2026], [], ref) as unknown as Leyenda & { tooltip: unknown };
    const linea = con.series.find((s) => s.name === "Con crecimiento de ingresos") as S & { itemStyle?: { color?: string }; showSymbol?: boolean };
    it("draws a dotted line from the first projected year (the cut year is not plotted twice), with its own colour and legend entry", () => {
      assert.deepEqual(linea.data, [null, null, 975, 990]);
      assert.equal(linea.lineStyle?.type, "dotted");
      assert.equal(linea.showSymbol, false);
      const colores = con.series.filter((s) => s.name !== linea.name).map((s) => s.lineStyle?.color);
      assert.ok(!colores.includes(linea.lineStyle?.color));
      const entrada = con.legend.data.find((d) => d.name === "Con crecimiento de ingresos");
      assert.ok(entrada && /^path:/.test(entrada.icon ?? ""));
      assert.notEqual(entrada?.icon, con.legend.data.find((d) => d.name === "Base (ingresos constantes)")?.icon);
    });
    it("is left out, with its legend entry, when the result has none (older packages)", () => {
      for (const sin of [undefined, null]) {
        const o = opcionMatricula(h, serie([950, 960, 970]), serie([950, 1000, 1100]), [2024, 2025, 2026], [], sin) as unknown as Leyenda;
        assert.ok(!o.series.some((s) => s.name === "Con crecimiento de ingresos") && !o.legend.data.some((d) => d.name === "Con crecimiento de ingresos"));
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
    assert.deepEqual(op.series.map((s) => s.name), ["Gratuidad (Estado)", "CAE", "FSCU", "Becas externas", "Otros beneficios sin desglose", "Pago del estudiante"]);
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
