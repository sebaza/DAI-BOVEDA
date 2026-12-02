// Tests of the chart options of DAI Quantum (pure functions: data -> option).
import assert from "node:assert/strict";
import { describe, it } from "node:test";

import type { Banda, FilaCohorte, Flujo, PuntoHistorico, Serie } from "../quantum";
import { opcionCohortes, opcionMatricula, opcionSankey } from "../quantumGraficos";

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
    const suelo = op.series.find((s) => s.name === "Banda 5–95 % (suelo)") as S;
    const ancho = op.series.find((s) => s.name === "Banda 5–95 %") as S;
    assert.equal(suelo.stack, ancho.stack);
    assert.equal(suelo.type, "line");
    assert.deepEqual(suelo.data, [null, 940, 990, 1090]);
    assert.deepEqual(ancho.data, [null, 20, 20, 20]);
    assert.ok((ancho.areaStyle?.opacity ?? 0) > 0);
    assert.equal(suelo.areaStyle?.opacity, 0);
  });
});

const cerca = (a: number, b: number) => assert.ok(Math.abs(a - b) < 1e-9, `${a} != ${b}`);

describe("opcionSankey", () => {
  const flujo: Flujo = { anio: 2027, ingresos: 300, traslados_entrantes: 40, egresos: 120, cambio_programa: 30, eliminacion: 50, dejo_ucn: 20, siguen: 1000 };
  const op = opcionSankey(flujo) as { series: { type: string; data: { name: string }[]; links: { source: string; target: string; value: number }[] }[] };
  const { links, data } = op.series[0];

  it("is a sankey series", () => assert.equal(op.series[0].type, "sankey"));
  it("sankey nodes conserve: inflow equals sum of outflows", () => {
    const names = new Set(data.map((n) => n.name));
    for (const l of links) { assert.ok(names.has(l.source), l.source); assert.ok(names.has(l.target), l.target); }
    const salida = (n: string) => links.filter((l) => l.source === n).reduce((s, l) => s + l.value, 0);
    const entrada = (n: string) => links.filter((l) => l.target === n).reduce((s, l) => s + l.value, 0);
    const origenes = ["previo", "ingresos", "traslados"];
    const destinos = ["egresos", "cambio_programa", "eliminacion", "dejo_ucn", "siguen"];
    cerca(origenes.reduce((s, n) => s + salida(n), 0), destinos.reduce((s, n) => s + entrada(n), 0));
    for (const n of origenes) cerca(salida(n), { previo: 880, ingresos: 300, traslados: 40 }[n] as number);
    for (const n of destinos) cerca(entrada(n), { egresos: 120, cambio_programa: 30, eliminacion: 50, dejo_ucn: 20, siguen: 1000 }[n] as number);
    // Prior stock (880) = exits + remaining - entries, derived because the Flujo does not carry it.
  });
  it("skips zero-valued links", () => {
    const o = opcionSankey({ ...flujo, traslados_entrantes: 0, dejo_ucn: 0 }) as typeof op;
    assert.ok(o.series[0].links.every((l) => l.value > 0));
  });
});

describe("opcionCohortes", () => {
  const filas: FilaCohorte[] = [{ cohorte: 2024, activos: [100, 80, 60] }, { cohorte: 2026, activos: [null, null, 120] }];
  const op = opcionCohortes(filas, [2024, 2025, 2026]) as { series: { type: string; data: (number | null)[][] }[]; xAxis: { data: string[] }; yAxis: { data: string[] } };

  it("is a heatmap with year and cohort axes", () => {
    assert.equal(op.series[0].type, "heatmap");
    assert.deepEqual(op.xAxis.data, ["2024", "2025", "2026"]);
    assert.deepEqual(op.yAxis.data, ["2024", "2026"]);
  });
  it("cohort heatmap leaves null cells empty, never zero", () => {
    const data = op.series[0].data;
    assert.equal(data.length, 4);
    assert.ok(data.every((d) => typeof d[2] === "number" && d[2] > 0));
    assert.ok(!data.some((d) => d[0] === 0 && d[1] === 1));
  });
});
