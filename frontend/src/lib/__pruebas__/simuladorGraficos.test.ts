// Tests of the chart option and the exact copy of the vacancy simulator page.
import assert from "node:assert/strict";
import { describe, it } from "node:test";

import type { CifraAnio, FilaAnio } from "../simulador";
import { opcionSimulacion, hayBanda } from "../simuladorGraficos";
import { SIMULADOR_TEXTOS as TX, llenarTexto } from "../simuladorTextos";

const cifra = (esperado: number, sinRango = false): CifraAnio => ({
  esperado, semiancho: sinRango ? null : 0.5, muestreo: 0.3, lo: sinRango ? null : esperado - 1, hi: sinRango ? null : esperado + 1, sinRango, rangoExtrapolado: false,
});
const fila = (anio: number, v: number, sinRango = false): FilaAnio => ({ anio, siguen: cifra(v, sinRango), egresados: cifra(0), salidas: cifra(0) });

describe("opcionSimulacion", () => {
  it("draws the expected line and a band when every year has a range", () => {
    const filas = [fila(2027, 1), fila(2028, 2), fila(2029, 1.5)];
    const { option } = opcionSimulacion(filas, 800);
    const series = option.series as { type: string; data: unknown[] }[];
    assert.deepEqual(series.map((s) => s.type), ["line", "custom"]);
    assert.deepEqual(series[0].data, [1, 2, 1.5]);
    assert.deepEqual((option.xAxis as { data: string[] }).data, ["2027", "2028", "2029"]);
  });
  it("never draws a band where a year has no validated range", () => {
    const filas = [fila(2027, 1), fila(2028, 2, true)];
    assert.equal(hayBanda(filas), false);
    const series = opcionSimulacion(filas, 800).option.series as { type: string }[];
    assert.deepEqual(series.map((s) => s.type), ["line"]);
  });
  it("has no band without years", () => {
    assert.equal(hayBanda([]), false);
  });
  it("the tooltip names the year, the signed change and the range or its absence", () => {
    const filas = [fila(2027, 1.5), fila(2028, -2, true)];
    const f = (opcionSimulacion(filas, 800).option.tooltip as { formatter: (p: unknown) => string }).formatter;
    assert.match(f([{ dataIndex: 0 }]), /2027[\s\S]*\+1,5[\s\S]*entre/);
    assert.match(f([{ dataIndex: 1 }]), /−2,0[\s\S]*sin rango validado/);
  });
  it("uses axis labels of 13 px at least", () => {
    const o = opcionSimulacion([fila(2027, 1)], 300).option as { xAxis: { axisLabel: { fontSize: number } }; yAxis: { axisLabel: { fontSize: number } } };
    assert.ok(o.xAxis.axisLabel.fontSize >= 13 && o.yAxis.axisLabel.fontSize >= 13);
  });
});

describe("page copy", () => {
  it("keeps the exact approved sentences", () => {
    assert.equal(TX.titulo, "Simulador de vacantes");
    assert.equal(TX.intro, "Elija carreras y cambie sus vacantes de la admisión 2027. Las cifras muestran la diferencia respecto de mantener las vacantes de 2026.");
    assert.equal(TX.quienes, "Los estudiantes adicionales son los siguientes postulantes de 2026 que no se matricularon en esa carrera, por puntaje, considerando que solo una parte de los llamados acepta; al reducir vacantes salen los matriculados regulares de menor puntaje.");
    assert.equal(TX.limites, "No considera la capacidad de la carrera (secciones, docentes, salas) ni el efecto en otras carreras. El modelo se entrenó con estudiantes que se matricularon; para quienes no lo hicieron es una aproximación.");
    assert.equal(TX.extrapolado, "Parte de la simulación supone más llamados de los que la carrera ha hecho antes; esa parte es menos segura.");
    assert.equal(TX.avisoValidacion, "En generaciones pasadas, el modelo se equivocó más de lo esperado con los admitidos por lista de espera. Use estas cifras como orientación.");
    assert.equal(TX.sinPostulantes, "Sin postulantes suficientes para simular más vacantes.");
  });
  it("fills the unfilled-vacancies sentence", () => {
    assert.equal(llenarTexto(TX.sinLlenar, { n: "2,5" }), "2,5 vacantes no se llenarían: no quedan postulantes suficientes en la lista.");
  });
  it("fills the transfers sentence", () => {
    assert.equal(llenarTexto(TX.traslados, { n: 3 }), "3 de los adicionales ya estaban matriculados en otra carrera de la UCN: suman en esta carrera, pero no en el total de la universidad.");
  });
});
