// Tests of the pure helpers of the DAI Quantum radiography (scales, bars, labels, deltas, accessible tables).
import assert from "node:assert/strict";
import { describe, it } from "node:test";

import type { FilaRadiografia, ResultadoRadiografia } from "../quantum";
import {
  DESENLACES, DISENO, apilar, escalaLineal, geometria, listaPalancas, maximoRedondo, porcentaje, tablaPersonas, tablaTasas, tarjetasTotales, textoAria,
  textoCola, textoPie, textosAvisos, leyendaMotor, ubicacionEjes, lineaCifras, signoDiferencia, tablaTotales,
} from "../quantumRadiografia";

const fila = (semestre: number, extra: Partial<FilaRadiografia> = {}): FilaRadiografia => ({
  semestre, n_riesgo: 500, pocos_casos: false, palancas: [], saturada: false,
  tasas_base: [0.1, 0.02, 0.05, 0.03], tasas_escenario: [0.1, 0.02, 0.04, 0.03],
  siguen_base: 100, siguen_escenario: 100, siguen_p5: 100, siguen_p95: 100, salidas_base: [10, 2, 5, 3], salidas_escenario: [10, 2, 4, 3], ...extra,
});
const radiografia = (filas: FilaRadiografia[], extra: Partial<ResultadoRadiografia> = {}): ResultadoRadiografia => ({
  anio_referencia: 2031, desenlaces: [...DESENLACES], tamano_cohorte_base: 100, tamano_cohorte_escenario: 100, carreras: 3, carreras_facultad: 0, duracion_nominal: null,
  filas, totales: {
    egresan: { base: 38.2, escenario: 40.1 }, salen_ucn: { base: 20, escenario: 18 }, cambian_programa: { base: 0, escenario: 0 },
    semestres_matriculados: { base: 600, escenario: 630 },
  },
  restan_base: 0, restan_escenario: 0, palancas_ingreso: [], rango: "solo_incertidumbre_tasas", avisos: ["cambio_programa_sale_de_la_vista"], ...extra,
});

describe("escalas", () => {
  it("rounds the maximum up to 1, 2, 5 or 10 times a power of ten", () => {
    assert.equal(maximoRedondo(87), 100);
    assert.equal(maximoRedondo(100), 100);
    assert.equal(maximoRedondo(120), 200);
    assert.equal(maximoRedondo(30), 50);
    assert.equal(maximoRedondo(0.7), 1);
    assert.equal(maximoRedondo(0), 1);
    assert.equal(maximoRedondo(Number.NaN), 1);
  });
  it("is linear, clipped to the domain and safe with an empty domain", () => {
    const e = escalaLineal(200, 100);
    assert.equal(e(0), 0);
    assert.equal(e(100), 50);
    assert.equal(e(300), 100);
    assert.equal(e(-5), 0);
    assert.equal(escalaLineal(0, 100)(5), 0);
  });
  it("stacks the outcomes in the fixed order, skipping empty ones, downwards or upwards", () => {
    const e = escalaLineal(10, 100);
    const abajo = apilar([2, 0, 3, 1], e, 50);
    assert.deepEqual(abajo.map((s) => s.desenlace), ["egreso", "eliminacion", "dejo_ucn"]);
    assert.deepEqual(abajo.map((s) => [s.y, s.alto]), [[50, 20], [70, 30], [100, 10]]);
    const arriba = apilar([2, 0, 3, 1], e, 200, -1);
    assert.deepEqual(arriba.map((s) => [s.y, s.alto]), [[180, 20], [150, 30], [140, 10]]);
  });
});

describe("geometria", () => {
  const filas = [fila(1, { siguen_base: 100, siguen_escenario: 120, siguen_p5: 120, siguen_p95: 120, salidas_base: [0, 0, 8, 2], salidas_escenario: [0, 0, 10, 2], palancas: ["retencion_primer_anio"] }),
    fila(2, { siguen_base: 90, siguen_escenario: 60, siguen_p5: 50, siguen_p95: 70, pocos_casos: true })];
  const g = geometria(radiografia(filas));
  it("has one column per semester and the size follows them", () => {
    assert.equal(g.columnas.length, 2);
    assert.equal(g.ancho, DISENO.margenIzq + 2 * DISENO.colAncho + DISENO.margenDer);
    assert.deepEqual(g.columnas.map((c) => c.semestre), [1, 2]);
    assert.ok(g.columnas[1].x > g.columnas[0].x && g.columnas[0].centro > g.columnas[0].x);
  });
  it("scales the bars up with a rounded maximum that covers the scenario, the base and the whisker", () => {
    assert.equal(g.maxArriba, 200);
    const c = g.columnas[0];
    assert.ok(Math.abs(c.arriba.altoEscenario - (120 / 200) * DISENO.altoArriba) < 1e-9);
    assert.ok(Math.abs(c.arriba.altoBase - (100 / 200) * DISENO.altoArriba) < 1e-9);
    assert.ok(Math.abs(c.arriba.yEscenario + c.arriba.altoEscenario - g.ejeArriba) < 1e-9);
  });
  it("draws the whisker between p5 and p95, p95 above p5", () => {
    const c = g.columnas[1];
    assert.ok(c.arriba.yP95 < c.arriba.yP5);
    assert.ok(Math.abs(g.ejeArriba - c.arriba.yP5 - (50 / 200) * DISENO.altoArriba) < 1e-9);
  });
  it("stacks the scenario exits downwards from the region start with their own scale and outlines the base total", () => {
    assert.equal(g.maxAbajo, 20);
    const c = g.columnas[0];
    assert.deepEqual(c.abajo.escenario.map((s) => s.desenlace), ["eliminacion", "dejo_ucn"]);
    assert.equal(c.abajo.escenario[0].y, g.inicioAbajo);
    assert.ok(Math.abs(c.abajo.altoBase - (10 / 20) * DISENO.altoAbajo) < 1e-9);
    assert.ok(g.inicioAbajo > g.ejeArriba);
  });
  it("marks the semesters where a lever acts and the ones with few cases", () => {
    assert.deepEqual(g.columnas.map((c) => c.accion), [true, false]);
    assert.deepEqual(g.columnas.map((c) => c.pocos), [false, true]);
  });
  it("gives ticks at zero, half and the maximum", () => {
    assert.deepEqual(g.marcasArriba.map((m) => m.valor), [0, 100, 200]);
    assert.equal(g.marcasArriba[0].y, g.ejeArriba);
    assert.equal(g.marcasAbajo[0].y, g.inicioAbajo);
  });
  it("survives an empty cohort without NaN", () => {
    const vacia = geometria(radiografia([fila(1, { siguen_base: 0, siguen_escenario: 0, siguen_p5: 0, siguen_p95: 0, salidas_base: [0, 0, 0, 0], salidas_escenario: [0, 0, 0, 0] })]));
    for (const v of [vacia.ancho, vacia.alto, vacia.columnas[0].arriba.yEscenario, vacia.columnas[0].abajo.altoBase]) assert.ok(Number.isFinite(v));
    assert.equal(vacia.columnas[0].abajo.escenario.length, 0);
  });
});

describe("totales y etiquetas", () => {
  it("shows base, scenario and a signed difference with its percentage", () => {
    const t = tarjetasTotales(radiografia([fila(1)]));
    assert.deepEqual(t.map((x) => x.id), ["egresan", "salen_ucn", "cambian_programa", "semestres_matriculados"]);
    assert.deepEqual([t[0].base, t[0].escenario, t[0].diferencia], ["38,2", "40,1", "+1,9 (+5,0 %)"]);
    assert.equal(t[1].diferencia, "−2 (−10,0 %)");
    assert.equal(t[2].diferencia, "0");
    assert.equal(t[3].escenario, "630");
  });
  it("writes the caption with the data version and the reference year", () => {
    assert.equal(textoPie("q2026", { anio_referencia: 2031 }), "Tasas reales de la versión de datos q2026; cohorte normalizada de 100 ingresos; año de referencia 2031.");
  });
  it("labels the levers in Spanish and keeps unknown ones as they come", () => {
    assert.equal(listaPalancas(["retencion_primer_anio", "salida_posterior"]), "Retención de primer año, Salida en años posteriores");
    assert.equal(listaPalancas([]), "—");
    assert.equal(listaPalancas(["otra"]), "otra");
  });
  it("formats rates with a decimal comma and explains only known notices", () => {
    assert.equal(porcentaje(0.352), "35,2 %");
    assert.equal(porcentaje(0.1), "10 %");
    const textos = textosAvisos(["cambio_programa_sale_de_la_vista", "desconocido", "pocos_casos"]);
    assert.equal(textos.length, 2);
    assert.ok(textos[0].includes("cambia de programa"));
  });
  it("describes the chart for screen readers with the number of semesters", () => {
    assert.ok(textoAria(radiografia([fila(1), fila(2), fila(3)])).includes("de 1 a 3"));
  });
  it("mentions who is still enrolled after the last semester only when somebody is", () => {
    assert.equal(textoCola({ restan_base: 0, restan_escenario: 0 }), null);
    assert.ok(textoCola({ restan_base: 4.2, restan_escenario: 5 })?.includes("4,2"));
  });
});

describe("tablas accesibles", () => {
  const rad = radiografia([fila(1, { palancas: ["retencion_primer_anio"] }), fila(2, { n_riesgo: 8, pocos_casos: true }), fila(3, { n_riesgo: null })]);
  it("lists the people of each semester with the same numbers as the bars", () => {
    const t = tablaPersonas(rad);
    assert.equal(t.filas.length, 3);
    assert.ok(t.filas.every((f) => f.length === t.columnas.length));
    assert.deepEqual(t.filas[0].slice(0, 4), ["1", "500", "100 → 100", "100 a 100"]);
    assert.equal(t.filas[0][t.columnas.length - 1], "Retención de primer año");
    assert.equal(t.filas[0][6], "5 → 4");
  });
  it("marks few cases and missing risk counts", () => {
    const t = tablaPersonas(rad);
    assert.equal(t.filas[1][1], "8 (menos de 10)");
    assert.equal(t.filas[2][1], "—");
  });
  it("lists the rates of the four outcomes and the complement", () => {
    const t = tablaTasas(rad);
    assert.equal(t.columnas.length, 6);
    assert.deepEqual(t.filas[0], ["1", "10 % → 10 %", "2 % → 2 %", "5 % → 4 %", "3 % → 3 %", "80 % → 81 %"]);
  });
});

describe("tamaño del dibujo y títulos de los ejes", () => {
  const g = geometria(radiografia([fila(1), fila(2, { siguen_escenario: 60, salidas_escenario: [20, 5, 5, 10] })]));
  it("is compact (about 250 units) so both radiography charts fit in the first screen", () => {
    assert.ok(g.alto >= 240 && g.alto <= 260, `alto ${g.alto}`);
  });
  it("places the axis titles where no tick label or semester number sits", () => {
    const e = ubicacionEjes(g);
    const caja = (y: number) => [y - 11, y + 4] as const; // box of a 13 px label with its baseline at y
    const choca = (a: readonly [number, number], b: readonly [number, number]) => a[0] < b[1] && b[0] < a[1];
    const marcas = [...g.marcasArriba, ...g.marcasAbajo].map((m) => caja(m.y + 4));
    const semestres = caja(g.ejeArriba + 18);
    for (const t of [e.arriba, e.abajo]) {
      assert.ok(t.y >= 11 && t.y <= g.alto, "inside the canvas");
      for (const m of marcas) assert.ok(!choca(caja(t.y), m), `title at ${t.y} overlaps a tick label`);
      assert.ok(!choca(caja(t.y), semestres), `title at ${t.y} overlaps the semester row`);
    }
  });
});

describe("leyendaMotor", () => {
  it("fits in two rows: who stays plus the four outcomes, then base, band and lever semester", () => {
    const l = leyendaMotor(false);
    assert.equal(l.length, 2);
    assert.deepEqual(l[0].map((i) => i.id), ["siguen", ...DESENLACES]);
    assert.deepEqual(l[1].map((i) => i.id), ["base", "banda", "palanca"]);
  });
  it("adds the few-cases marker only when some semester has few cases", () => {
    assert.deepEqual(leyendaMotor(true)[1].map((i) => i.id), ["base", "banda", "palanca", "pocos"]);
  });
  it("keeps the band text short (the qualifier lives in the collapsible notes)", () => {
    assert.equal(leyendaMotor(false)[1][1].texto, "Rango 5–95 %");
  });
});

describe("linea compacta de cifras", () => {
  const t = tarjetasTotales(radiografia([fila(1)]));
  const l = lineaCifras(t);
  it("keeps the label and base to scenario of each figure, one item per tile", () => {
    assert.deepEqual(l.map((i) => i.id), t.map((x) => x.id));
    assert.equal(l[0].etiqueta, "Egresan");
    assert.equal(l[0].base, "38,2");
    assert.equal(l[0].escenario, "40,1");
  });
  it("carries the delta only when it is not zero, with its sign", () => {
    assert.equal(l[0].signo, 1);
    assert.match(l[0].diferencia ?? "", /^\+1,9/);
    assert.equal(l[1].signo, -1);
    assert.match(l[1].diferencia ?? "", /^−2/);
    assert.equal(l[2].signo, 0);
    assert.equal(l[2].diferencia, null);
  });
  it("reads the sign of a formatted difference", () => {
    assert.equal(signoDiferencia("+100 M$ (+10,0 %)"), 1);
    assert.equal(signoDiferencia("−10 M$ (−20,0 %)"), -1);
    assert.equal(signoDiferencia("0 M$ (0,0 %)"), 0);
    assert.equal(signoDiferencia("0"), 0);
    assert.equal(signoDiferencia("—"), 0);
  });
  it("lists the same totals in an accessible table", () => {
    const tabla = tablaTotales(radiografia([fila(1)]));
    assert.equal(tabla.filas.length, 4);
    assert.ok(tabla.filas.every((f) => f.length === tabla.columnas.length));
    assert.deepEqual(tabla.filas[0].slice(0, 3), ["Egresan", "38,2", "40,1"]);
  });
});
