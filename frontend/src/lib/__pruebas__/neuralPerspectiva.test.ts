// Tests for the yearly outlook of a cohort («Cohortes»): which entry belongs to the chosen cohort, the rows of the table and the stacked chart.
import assert from "node:assert/strict";
import { describe, it } from "node:test";

import type { ProyAnio, ProyPerspectivaCohorte, ProyeccionVista } from "../neural";
import { opcionPerspectiva } from "../neuralGraficosPerspectiva";
import { filasPerspectiva, hastaAnio, perspectivaDeGeneracion, totalesDelAnio } from "../neuralPerspectiva";

const est = (esperados: number, n: number) => ({ esperados, lo: Math.max(0, esperados - 5), hi: Math.min(n, esperados + 5) });
const anio = (a: number, egr: number, sal: number, n: number): ProyAnio => ({
  anio: a, periodo: `${a}20`, egresados: est(egr, n), salidas: est(sal, n), siguen: est(n - egr - sal, n),
});
const entrada = (cohorte: number, n: number, anios: ProyAnio[]): ProyPerspectivaCohorte => ({
  cohorte, n, k: 2, corte: "202610", ultimo_anio: anios[anios.length - 1]?.anio ?? null, modelo: null, modelo_no_identificado: false, pocos_casos: n < 10, anios,
});
const proy = (perspectiva: ProyPerspectivaCohorte[] | undefined, disponible = true): ProyeccionVista => ({
  disponible, filtro: "8616", filtros: [], corte: "202610", sin_proyeccion: null, continuidad: null, eliminacion: null, umbral: null, aviso: "", notas: [],
  egreso: perspectiva === undefined ? null : {
    n: 100, pocos_casos: false, regla: "", nominal: null, nominal_mas_2: null, ya_pasado_nominal: 0, ya_pasado_nominal_mas_2: 0, horizonte_truncado: 0,
    por_cohorte: [], modelo: null, horizonte_2027: null, perspectiva,
  },
});

const e2025 = entrada(2025, 200, [anio(2026, 1, 20, 200), anio(2027, 4, 35, 200), anio(2028, 20, 50, 200)]);

describe("perspectivaDeGeneracion", () => {
  it("returns the entry of the chosen cohort and nothing for another one", () => {
    const p = proy([e2025, entrada(2024, 150, [anio(2026, 1, 10, 150)])]);
    assert.equal(perspectivaDeGeneracion(p, 2025), e2025);
    assert.equal(perspectivaDeGeneracion(p, 2022), null);
  });
  it("is null while the projection is missing, unavailable, old (no outlook) or empty", () => {
    assert.equal(perspectivaDeGeneracion(null, 2025), null);
    assert.equal(perspectivaDeGeneracion(proy([e2025], false), 2025), null);
    assert.equal(perspectivaDeGeneracion(proy(undefined), 2025), null);
    assert.equal(perspectivaDeGeneracion(proy([entrada(2025, 0, [])]), 2025), null);
  });
});

describe("filasPerspectiva", () => {
  it("gives one row per year with the three groups and the share of the cohort", () => {
    const f = filasPerspectiva(e2025);
    assert.deepEqual(f.map((x) => x.anio), [2026, 2027, 2028]);
    assert.equal(f[1].egresados.esperados, 4);
    assert.equal(f[1].siguen.esperados, 161);
    assert.ok(Math.abs(f[1].egresados.parte + f[1].salidas.parte + f[1].siguen.parte - 1) < 1e-9);
    assert.equal(f[1].n, 200);
  });
  it("adds up to the cohort every year", () => {
    for (const f of filasPerspectiva(e2025)) assert.ok(Math.abs(f.egresados.esperados + f.salidas.esperados + f.siguen.esperados - 200) < 0.2);
  });
});

describe("totalesDelAnio and hastaAnio", () => {
  it("reads the end of one year, or null when the cohort stops before it", () => {
    assert.equal(totalesDelAnio(e2025, 2027)?.salidas.esperados, 35);
    assert.equal(totalesDelAnio(e2025, 2040), null);
  });
  it("names the last year the model predicts for the cohort", () => {
    assert.equal(hastaAnio(e2025), 2028);
    assert.equal(hastaAnio(entrada(2025, 5, [])), null);
  });
});

describe("opcionPerspectiva", () => {
  const g = opcionPerspectiva(filasPerspectiva(e2025), 600);
  const series = g.option.series as { name: string; stack: string; data: number[] }[];
  it("stacks graduated, left and still studying by year, as a share of the cohort", () => {
    assert.deepEqual(series.map((s) => s.name), ["Egresados", "Salidas", "Siguen estudiando"]);
    assert.ok(series.every((s) => s.stack === "total" && s.data.length === 3));
    for (let i = 0; i < 3; i++) assert.ok(Math.abs(series.reduce((a, s) => a + s.data[i], 0) - 1) < 1e-9);
  });
  it("shows the range of each group in the tooltip", () => {
    const tip = (g.option.tooltip as { formatter: (p: unknown) => string }).formatter([{ dataIndex: 1 }]);
    assert.match(tip, /2027/);
    assert.match(tip, /Egresados/);
    assert.match(tip, /entre 0 y 9/);
  });
  it("keeps the colours of the palette (all readable on the dark surface)", () => {
    const colores = series.map((s) => (s as unknown as { itemStyle: { color: string } }).itemStyle.color);
    assert.equal(new Set(colores).size, 3);
    assert.ok(colores.every((c) => /^#[0-9A-Fa-f]{6}$/.test(c)));
  });
});
