// Tests of the chart options of DAI Quantum (pure functions: data -> option).
import assert from "node:assert/strict";
import { describe, it } from "node:test";

import type { Banda, FilaCohorte, Flujo, PuntoHistorico, Serie } from "../quantum";
import { opcionCohortes, opcionMatricula, opcionSankey, previoDerivado } from "../quantumGraficos";
import { QUANTUM_TEXTOS } from "../quantumTextos";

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

type Op = { inconsistente: boolean; series: { type: string; data: { name: string }[]; links: { source: string; target: string; value: number }[] }[] };

describe("opcionSankey", () => {
  const flujo: Flujo = { anio: 2027, ingresos: 300, traslados_entrantes: 40, egresos: 120, cambio_programa: 30, eliminacion: 50, dejo_ucn: 20, siguen: 1000 };
  const op = opcionSankey(flujo) as Op;
  const { links, data } = op.series[0];
  const valor = (s: string, t: string) => links.find((l) => l.source === s && l.target === t)?.value;

  it("is a sankey series", () => assert.equal(op.series[0].type, "sankey"));
  it("every link is a served Flujo field (or the derived prior stock), through a hub node", () => {
    const names = new Set(data.map((n) => n.name));
    for (const l of links) { assert.ok(names.has(l.source) && names.has(l.target)); assert.ok(l.source === "matricula" || l.target === "matricula", "link must touch the hub"); }
    assert.equal(links.length, 8);
    assert.equal(valor("ingresos", "matricula"), flujo.ingresos);
    assert.equal(valor("traslados", "matricula"), flujo.traslados_entrantes);
    assert.equal(valor("previo", "matricula"), 880);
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
    assert.equal(op.inconsistente, false);
  });
  it("skips zero-valued links", () => {
    const o = opcionSankey({ ...flujo, traslados_entrantes: 0, dejo_ucn: 0 }) as Op;
    assert.ok(o.series[0].links.every((l) => l.value > 0));
  });
  it("flags a clamped prior stock instead of conserving silently", () => {
    // siguen was clipped at 0: prior = 10 + 0 - 300 - 40 < 0 is not recoverable.
    const recortado: Flujo = { ...flujo, egresos: 5, cambio_programa: 5, eliminacion: 0, dejo_ucn: 0, siguen: 0 };
    assert.deepEqual(previoDerivado(recortado), { valor: 0, inconsistente: true });
    const o = opcionSankey(recortado) as Op;
    assert.equal(o.inconsistente, true);
    const entra = o.series[0].links.filter((l) => l.target === "matricula").reduce((s, l) => s + l.value, 0);
    const sale = o.series[0].links.filter((l) => l.source === "matricula").reduce((s, l) => s + l.value, 0);
    assert.notEqual(entra, sale);
  });
  it("labels the prior stock as estimated and explains it in the tooltip", () => {
    const nodo = (op.series[0].data as unknown as { name: string; label: { formatter: string } }[]).find((n) => n.name === "previo");
    assert.match(nodo?.label.formatter ?? "", /estimada/);
    const tip = (opcionSankey(flujo) as unknown as { tooltip: { formatter: (p: unknown) => string } }).tooltip.formatter({ dataType: "node", data: { name: "previo" } });
    assert.ok(tip.includes(QUANTUM_TEXTOS.sankey.previoEstimado));
    const tipR = (opcionSankey({ ...flujo, siguen: 0, egresos: 0, cambio_programa: 0, eliminacion: 0, dejo_ucn: 0 }) as unknown as { tooltip: { formatter: (p: unknown) => string } }).tooltip.formatter({ dataType: "node", data: { name: "previo" } });
    assert.ok(tipR.includes(QUANTUM_TEXTOS.sankey.previoRecortado));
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
