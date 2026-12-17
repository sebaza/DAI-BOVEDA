// Tests of the pure helpers of the DAI Quantum radiography (scales, bars, labels, deltas, accessible tables).
import assert from "node:assert/strict";
import { describe, it } from "node:test";

import type { FilaRadiografia, FilaRadiografiaIngresos, ResultadoRadiografia } from "../quantum";
import {
  DESENLACES, DISENO, apilar, escalaLineal, geometria, listaPalancas, maximoRedondo, porcentaje, tablaPersonas, tablaTasas, tarjetasTotales, textoAria,
  textoCola, textoPie, textosAvisos, diferenciaPersonas, marcaEje, cifraMonto, diferenciaMonto, leyendaMotor, ubicacionEjes, lineaCifras, signoDiferencia, tablaTotales, escalarRadiografia, descripcionCohorte, cifraPersonas,
  anchoColumna, rotuloSemestre, introRecorrido, fraseMotor, lineaMotor, tituloEje,
} from "../quantumRadiografia";

const fila = (semestre: number, extra: Partial<FilaRadiografia> = {}): FilaRadiografia => ({
  semestre, n_riesgo: 500, pocos_casos: false, palancas: [], saturada: false,
  tasas_base: [0.1, 0.02, 0.05, 0.03], tasas_escenario: [0.1, 0.02, 0.04, 0.03],
  siguen_base: 100, siguen_escenario: 100, siguen_p5: 100, siguen_p95: 100, salidas_base: [10, 2, 5, 3], salidas_escenario: [10, 2, 4, 3], ...extra,
});
const radiografia = (filas: FilaRadiografia[], extra: Partial<ResultadoRadiografia> = {}): ResultadoRadiografia => ({
  anio_referencia: 2031, desenlaces: [...DESENLACES], tamano_cohorte_base: 100, tamano_cohorte_escenario: 100, ingresos_reales_base: 100, carreras: 3, carreras_facultad: 0, duracion_nominal: null,
  filas, totales: {
    egresan: { base: 38.2, escenario: 40.1 }, salen_ucn: { base: 20, escenario: 18 }, cambian_programa: { base: 0, escenario: 0 },
    semestres_matriculados: { base: 600, escenario: 630 },
  },
  restan_base: 0, restan_escenario: 0, palancas_ingreso: [], rango: "solo_incertidumbre_tasas", avisos: ["cambio_programa_sale_de_la_vista"], ...extra,
});

describe("escalas", () => {
  it("rounds the maximum up to 1, 1.5, 2, 2.5, 3, 4, 5, 6, 8 or 10 times a power of ten", () => {
    assert.equal(maximoRedondo(87), 100);
    assert.equal(maximoRedondo(100), 100);
    assert.equal(maximoRedondo(120), 150);
    assert.equal(maximoRedondo(30), 30);
    assert.equal(maximoRedondo(2686), 3000);
    assert.equal(maximoRedondo(410), 500);
    assert.equal(maximoRedondo(0.7), 0.8);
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
    assert.equal(g.maxArriba, 150);
    const c = g.columnas[0];
    assert.ok(Math.abs(c.arriba.altoEscenario - (120 / 150) * DISENO.altoArriba) < 1e-9);
    assert.ok(Math.abs(c.arriba.altoBase - (100 / 150) * DISENO.altoArriba) < 1e-9);
    assert.ok(Math.abs(c.arriba.yEscenario + c.arriba.altoEscenario - g.ejeArriba) < 1e-9);
  });
  it("draws the whisker between p5 and p95, p95 above p5", () => {
    const c = g.columnas[1];
    assert.ok(c.arriba.yP95 < c.arriba.yP5);
    assert.ok(Math.abs(g.ejeArriba - c.arriba.yP5 - (50 / 150) * DISENO.altoArriba) < 1e-9);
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
    assert.deepEqual(g.marcasArriba.map((m) => m.valor), [0, 75, 150]);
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
  it("shows base, scenario and a signed difference in points, as percentages of the base entrants", () => {
    const t = tarjetasTotales(radiografia([fila(1)]));
    assert.deepEqual(t.map((x) => x.id), ["egresan", "salen_ucn", "cambian_programa", "semestres_matriculados"]);
    assert.deepEqual([t[0].base, t[0].escenario, t[0].diferencia], ["38,2 %", "40,1 %", "+1,9 puntos"]);
    assert.equal(t[1].diferencia, "−2 puntos");
    assert.equal(t[2].diferencia, "0 puntos");
    assert.deepEqual([t[3].base, t[3].escenario, t[3].diferencia], ["6 por ingreso", "6,3 por ingreso", "+0,3 por ingreso"]);
  });
  it("writes the caption with the data version and the reference year", () => {
    assert.equal(textoPie("q2026", { anio_referencia: 2031 }), "Tasas reales de la versión de datos q2026; cohorte expresada como porcentaje de los ingresos base del año de referencia; año de referencia 2031.");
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
    assert.deepEqual(t.filas[0].slice(0, 4), ["1", "500", "100 % → 100 %", "100 % a 100 %"]);
    assert.equal(t.filas[0][t.columnas.length - 1], "Retención de primer año");
    assert.equal(t.filas[0][6], "5 % → 4 %");
    assert.equal(tablaPersonas(rad, "reales").filas[0][6], "5 → 4");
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
  it("is compact (about 260 units) so both radiography charts fit in the first screen", () => {
    assert.ok(g.alto >= 240 && g.alto <= 265, `alto ${g.alto}`);
  });
  it("places the axis titles where no tick label, semester number or other title sits", () => {
    const e = ubicacionEjes(g);
    const caja = (y: number) => [y - 11, y + 4] as const; // box of a 13 px label with its baseline at y
    const choca = (a: readonly [number, number], b: readonly [number, number]) => a[0] < b[1] && b[0] < a[1];
    const marcas = [...g.marcasArriba, ...g.marcasAbajo].map((m) => caja(m.y + 4));
    const semestres = caja(e.semestres.y);
    for (const t of [e.arriba, e.abajo, e.tituloSemestre]) {
      assert.ok(t.y >= 11 && t.y <= g.alto, "inside the canvas");
      for (const m of marcas) assert.ok(!choca(caja(t.y), m), `title at ${t.y} overlaps a tick label`);
    }
    for (const t of [e.arriba, e.abajo]) assert.ok(!choca(caja(t.y), semestres), `title at ${t.y} overlaps the semester row`);
    assert.ok(!choca(caja(e.tituloSemestre.y), semestres), "semester title overlaps the semester numbers");
    assert.ok(e.tituloSemestre.y > e.semestres.y && e.tituloSemestre.y < g.inicioAbajo, "semester title sits under the numbers and above the lower chart");
  });
  it("titles the vertical axes with their unit: people or percent", () => {
    assert.equal(tituloEje("arriba", "reales"), "Siguen estudiando (personas)");
    assert.equal(tituloEje("abajo", "reales"), "Salen (personas)");
    assert.equal(tituloEje("arriba", "porcentaje"), "Siguen estudiando (%)");
    assert.equal(tituloEje("abajo", "porcentaje"), "Salen (%)");
  });
});

describe("leyendaMotor", () => {
  const todo = { palanca: true, rango: true, pocos: false };
  it("fits in two rows: who stays plus the four outcomes, then base, band and lever semester", () => {
    const l = leyendaMotor(todo);
    assert.equal(l.length, 2);
    assert.deepEqual(l[0].map((i) => i.id), ["siguen", ...DESENLACES]);
    assert.deepEqual(l[1].map((i) => i.id), ["base", "banda", "palanca"]);
  });
  it("adds the few-cases marker only when some semester has few cases", () => {
    assert.deepEqual(leyendaMotor({ ...todo, pocos: true })[1].map((i) => i.id), ["base", "banda", "palanca", "pocos"]);
  });
  it("shows the lever semester and the range only when something of them is drawn", () => {
    assert.deepEqual(leyendaMotor({ palanca: false, rango: false, pocos: false })[1].map((i) => i.id), ["base"]);
    assert.deepEqual(leyendaMotor({ palanca: true, rango: false, pocos: false })[1].map((i) => i.id), ["base", "palanca"]);
    assert.deepEqual(leyendaMotor({ palanca: false, rango: true, pocos: false })[1].map((i) => i.id), ["base", "banda"]);
  });
  it("names the dashed outline and keeps the band text short (the qualifier lives in the collapsible notes)", () => {
    assert.equal(leyendaMotor(todo)[1][0].texto, "Base (línea punteada)");
    assert.equal(leyendaMotor(todo)[1][1].texto, "Rango 5–95 %");
    assert.equal(leyendaMotor(todo)[0][0].texto, "Siguen estudiando (escenario)");
  });
});

describe("linea compacta de cifras", () => {
  const t = tarjetasTotales(radiografia([fila(1)]));
  const l = lineaCifras(t);
  it("keeps the label and base to scenario of each figure, one item per tile", () => {
    assert.deepEqual(l.map((i) => i.id), t.map((x) => x.id));
    assert.equal(l[0].etiqueta, "Egresan");
    assert.equal(l[0].base, "38,2 %");
    assert.equal(l[0].escenario, "40,1 %");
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
    assert.deepEqual(tabla.filas[0].slice(0, 3), ["Egresan", "38,2 %", "40,1 %"]);
  });
});

describe("modo de cohorte: porcentaje o ingresos reales", () => {
  const filaIng = (semestre: number): FilaRadiografiaIngresos => ({
    semestre, ingreso_base: [10, 20], ingreso_escenario: [11, 21], no_percibido_base: [1, 2], no_percibido_escenario: [1.5, 2.5], ingreso_p5: 30, ingreso_p95: 34, ingreso_escenario_total: 32,
  });
  const base = (): ResultadoRadiografia => radiografia([fila(1, { n_riesgo: 500, pocos_casos: false }), fila(2, { n_riesgo: 8, pocos_casos: true })], {
    tamano_cohorte_base: 100, tamano_cohorte_escenario: 110, ingresos_reales_base: 250, restan_base: 2, restan_escenario: 3,
    ingresos: {
      unidad: "M$ de 2024, facturado", pagadores_ingreso: ["gratuidad", "saldo"], pagadores_no_percibido: ["gratuidad_ucn", "rebaja_gratuidad"], filas: [filaIng(1), filaIng(2)],
      totales: {
        ingreso_total: { base: 60, escenario: 64 }, no_percibido_total: { base: 6, escenario: 8 }, ingreso_por_semestre_matriculado: { base: 0.3, escenario: 0.31 },
        por_pagador: { gratuidad: { base: 20, escenario: 22 }, saldo: { base: 40, escenario: 42 } },
      },
      avisos: ["monto_constante_por_semestre"],
    },
  });
  const F = 2.5;

  it("keeps people as they come in «porcentaje» when the cohort is normalized to 100 (49,7 is 49,7 %)", () => {
    const e = escalarRadiografia(base(), "porcentaje");
    assert.equal(e.tamano_cohorte_base, 100);
    assert.equal(e.tamano_cohorte_escenario, 110);
    assert.equal(e.restan_escenario, 3);
    assert.deepEqual(e.filas[0].salidas_escenario, [10, 2, 4, 3]);
    assert.deepEqual(e.totales.egresan, { base: 38.2, escenario: 40.1 });
  });
  it("scales people by 100 over the base cohort when it is not 100", () => {
    const e = escalarRadiografia({ ...base(), tamano_cohorte_base: 50, tamano_cohorte_escenario: 52 }, "porcentaje");
    assert.equal(e.tamano_cohorte_base, 100);
    assert.equal(e.tamano_cohorte_escenario, 104);
    assert.equal(e.filas[0].siguen_base, 200);
  });
  it("scales money so the billed tuition of the base is 100 % and the scenario sits on the same base", () => {
    const i = escalarRadiografia(base(), "porcentaje").ingresos!;
    const k = 100 / 66;
    assert.ok(Math.abs(i.totales.ingreso_total.base + i.totales.no_percibido_total.base - 100) < 1e-9);
    assert.ok(Math.abs(i.totales.ingreso_total.escenario - 64 * k) < 1e-9);
    assert.ok(Math.abs(i.filas[0].ingreso_escenario[0] - 11 * k) < 1e-9);
    // per enrolled semester is shown relative to the base (100 %)
    assert.ok(Math.abs(i.totales.ingreso_por_semestre_matriculado.base - 100) < 1e-9);
    assert.ok(Math.abs(i.totales.ingreso_por_semestre_matriculado.escenario - (0.31 / 0.3) * 100) < 1e-9);
  });
  it("does not mutate the input in «porcentaje»", () => {
    const r = base();
    escalarRadiografia(r, "porcentaje");
    assert.deepEqual(r, base());
  });
  it("formats people, differences, money and axis ticks in the mode", () => {
    assert.equal(cifraPersonas(49.7, "porcentaje"), "49,7 %");
    assert.equal(diferenciaPersonas(49.7, 52.2, "porcentaje"), "+2,5 puntos");
    assert.equal(diferenciaPersonas(52.2, 49.7, "porcentaje"), "−2,5 puntos");
    assert.equal(diferenciaPersonas(100, 105, "reales"), "+5 (+5,0 %)");
    assert.equal(marcaEje(50, "porcentaje"), "50 %");
    assert.equal(marcaEje(1500, "reales"), "1.500");
    assert.equal(cifraMonto(110, "porcentaje"), "110 %");
    assert.equal(cifraMonto(1234.5, "reales"), "1.234,5 M$");
    assert.equal(diferenciaMonto(100, 110, "porcentaje"), "+10 puntos");
    assert.equal(diferenciaMonto(100, 110, "reales"), "+10 M$ (+10,0 %)");
  });
  it("words the tail and the scenario size note in percent terms", () => {
    assert.equal(textoCola({ restan_base: 2, restan_escenario: 3.5 }, "porcentaje"), "Después del último semestre siguen matriculados el 2 % de los ingresos base en la base y el 3,5 % en el escenario.");
    assert.match(textoCola({ restan_base: 2, restan_escenario: 3.5 }, "reales")!, /siguen matriculados 2 en la base y 4 en el escenario/);
  });
  it("multiplies every linear field by real size / normalized size", () => {
    const r = base();
    const e = escalarRadiografia(r, "reales");
    assert.equal(e.tamano_cohorte_base, 250);
    assert.equal(e.tamano_cohorte_escenario, 110 * F);
    assert.equal(e.restan_base, 2 * F);
    assert.equal(e.restan_escenario, 3 * F);
    const f = e.filas[0];
    assert.deepEqual([f.siguen_base, f.siguen_escenario, f.siguen_p5, f.siguen_p95], [100 * F, 100 * F, 100 * F, 100 * F]);
    assert.deepEqual(f.salidas_base, [10 * F, 2 * F, 5 * F, 3 * F]);
    assert.deepEqual(f.salidas_escenario, [10 * F, 2 * F, 4 * F, 3 * F]);
    assert.deepEqual(e.totales.egresan, { base: 38.2 * F, escenario: 40.1 * F });
    assert.deepEqual(e.totales.semestres_matriculados, { base: 600 * F, escenario: 630 * F });
    const i = e.ingresos!;
    assert.deepEqual(i.filas[0].ingreso_base, [10 * F, 20 * F]);
    assert.deepEqual(i.filas[0].ingreso_escenario, [11 * F, 21 * F]);
    assert.deepEqual(i.filas[0].no_percibido_base, [1 * F, 2 * F]);
    assert.deepEqual(i.filas[0].no_percibido_escenario, [1.5 * F, 2.5 * F]);
    assert.deepEqual([i.filas[0].ingreso_p5, i.filas[0].ingreso_p95, i.filas[0].ingreso_escenario_total], [30 * F, 34 * F, 32 * F]);
    assert.deepEqual(i.totales.ingreso_total, { base: 60 * F, escenario: 64 * F });
    assert.deepEqual(i.totales.no_percibido_total, { base: 6 * F, escenario: 8 * F });
    assert.deepEqual(i.totales.por_pagador.saldo, { base: 40 * F, escenario: 42 * F });
  });
  it("leaves rates, historical counts, shares, ratios and labels untouched", () => {
    const e = escalarRadiografia(base(), "reales");
    const f = e.filas[1];
    assert.deepEqual(f.tasas_base, [0.1, 0.02, 0.05, 0.03]);
    assert.deepEqual(f.tasas_escenario, [0.1, 0.02, 0.04, 0.03]);
    assert.equal(f.n_riesgo, 8);
    assert.equal(f.pocos_casos, true);
    assert.equal(f.semestre, 2);
    assert.equal(e.anio_referencia, 2031);
    assert.equal(e.carreras, 3);
    assert.deepEqual(e.avisos, ["cambio_programa_sale_de_la_vista"]);
    // revenue per enrolled semester is a ratio: it does not change with the size of the cohort
    assert.deepEqual(e.ingresos!.totales.ingreso_por_semestre_matriculado, { base: 0.3, escenario: 0.31 });
    assert.deepEqual(e.ingresos!.pagadores_ingreso, ["gratuidad", "saldo"]);
    assert.equal(e.ingresos!.unidad, "M$ de 2024, facturado");
  });
  it("does not mutate the input and returns a new object", () => {
    const r = base();
    const e = escalarRadiografia(r, "reales");
    assert.deepEqual(r, base());
    assert.notEqual(e, r);
    assert.notEqual(e.filas[0].salidas_base, r.filas[0].salidas_base);
  });
  it("works without the revenue block", () => {
    const e = escalarRadiografia({ ...base(), ingresos: null }, "reales");
    assert.equal(e.ingresos, null);
    assert.equal(e.tamano_cohorte_base, 250);
  });
  it("returns it unscaled when the normalized cohort is empty or the real size is not usable", () => {
    const r = { ...base(), tamano_cohorte_base: 0 };
    assert.deepEqual(escalarRadiografia(r, "reales"), r);
    const s = { ...base(), ingresos_reales_base: Number.NaN };
    assert.deepEqual(escalarRadiografia(s, "reales"), s);
  });
  it("rounds people to whole numbers only in real mode", () => {
    assert.equal(cifraPersonas(1234.56, "reales"), "1.235");
    assert.equal(cifraPersonas(1234.56, "porcentaje"), "1.234,6 %");
    assert.equal(cifraPersonas(0.2, "reales"), "0");
  });
  it("describes the cohort for each mode", () => {
    assert.equal(descripcionCohorte("porcentaje", 100, 2031), "cohorte expresada como porcentaje de los ingresos base del año de referencia");
    assert.equal(descripcionCohorte("reales", 3215.4, 2031), "cohorte de 3.215 ingresos proyectados para 2031");
  });
  it("words the caption and the aria text by mode", () => {
    const r = escalarRadiografia(base(), "reales");
    assert.equal(textoPie("q2026", r, "reales"), "Tasas reales de la versión de datos q2026; cohorte de 250 ingresos proyectados para 2031; año de referencia 2031.");
    assert.ok(textoAria(r, "reales").includes("Cohorte de 250 ingresos proyectados para 2031"));
    assert.ok(textoAria(r, "porcentaje").includes("Cohorte expresada como porcentaje de los ingresos base del año de referencia"));
  });
  it("shows whole people in the totals in real mode", () => {
    const e = escalarRadiografia(base(), "reales");
    const t = tarjetasTotales(e, "reales");
    assert.equal(t[1].base, "50");
    assert.equal(t[3].escenario, "1.575");
    assert.equal(t[0].diferencia.replace(/ \(.*/, ""), "+5");
  });
});

describe("ancho estrecho (desde 290 px sin desplazamiento)", () => {
  const filasDe = (n: number) => Array.from({ length: n }, (_, i) => fila(i + 1));
  it("fits every card width from 290 px up for 8 to 18 semesters", () => {
    for (const ancho of [290, 300, 320, 360, 440, 560]) for (let n = 8; n <= 18; n++) {
      const g = geometria(radiografia(filasDe(n)), anchoColumna(ancho, n));
      assert.ok(g.ancho <= ancho + 1e-9, `${n} semesters at ${ancho}: ${g.ancho}`);
    }
  });
  it("keeps the column between 12 and 48 units and the design width before measuring", () => {
    assert.equal(anchoColumna(0, 8), DISENO.colAncho);
    assert.equal(anchoColumna(3000, 4), 48);
    assert.equal(anchoColumna(200, 40), 12);
  });
  it("writes every semester number when the columns are wide and every second one when they are narrow", () => {
    assert.deepEqual([1, 2, 3, 4].map((s) => rotuloSemestre(s, 34)), [true, true, true, true]);
    assert.deepEqual([1, 2, 3, 4].map((s) => rotuloSemestre(s, 16)), [true, false, true, false]);
    assert.equal(rotuloSemestre(2, 24), true);
    assert.equal(rotuloSemestre(2, 23.9), false);
  });
  it("flags a column whose range is drawn", () => {
    const g = geometria(radiografia([fila(1), fila(2, { siguen_p5: 60, siguen_p95: 140 })]));
    assert.deepEqual(g.columnas.map((c) => c.rango), [false, true]);
  });
});

describe("introRecorrido: qué siguen los dos gráficos", () => {
  const tam = (base: number, esc: number) => ({ anio_referencia: 2031, tamano_cohorte_base: base, tamano_cohorte_escenario: esc });
  it("says in a visible sentence that it is one generation and not the totals of a year", () => {
    assert.equal(introRecorrido(tam(2686, 2686), "reales"),
      "Estos dos gráficos siguen a una sola generación, las 2.686 personas que entrarían en 2031, durante toda su carrera. No son los totales de un año: por eso sus cifras no coinciden con las tarjetas de arriba.");
  });
  it("adds the size with the scenario only when it changes the size", () => {
    assert.match(introRecorrido(tam(2686, 2750), "reales"), /las 2\.686 personas que entrarían en 2031 \(2\.750 con su escenario\), durante toda su carrera\./);
    assert.ok(!introRecorrido(tam(2686, 2686.01), "reales").includes("con su escenario"));
  });
  it("adapts to percentages: the generation is 100 %", () => {
    const t = introRecorrido(tam(100, 100), "porcentaje");
    assert.match(t, /^Estos dos gráficos siguen a una sola generación, las personas que entrarían en 2031, que aquí valen 100 %\. /);
    assert.match(t, /No son los totales de un año: por eso sus cifras no coinciden con las tarjetas de arriba\.$/);
    assert.match(introRecorrido(tam(100, 102.4), "porcentaje"), /valen 100 % \(102,4 % con su escenario\)\./);
  });
});

describe("fraseMotor: una frase sobre el dibujo", () => {
  const tot = (e: [number, number], s: [number, number], c: [number, number]) => ({
    egresan: { base: e[0], escenario: e[1] }, salen_ucn: { base: s[0], escenario: s[1] }, cambian_programa: { base: c[0], escenario: c[1] }, semestres_matriculados: { base: 100, escenario: 100 },
  });
  const sin = radiografia([fila(1)], { tamano_cohorte_base: 2686, tamano_cohorte_escenario: 2686, totales: tot([1443, 1443], [962, 962], [240, 240]), restan_base: 41, restan_escenario: 41 });
  it("reads the people who come in, graduate, leave the UCN (elimination included) and change programme, with no comparison when nothing changes", () => {
    assert.equal(fraseMotor(sin, "reales"),
      "De las 2.686 personas que entran, 1.443 egresan (54 %), 962 salen de la UCN (eliminación incluida) y 240 cambian de programa. Después del último semestre siguen matriculadas 41.");
  });
  it("compares with the base in a short second sentence when the scenario moves the figures", () => {
    const con = radiografia([fila(1)], { tamano_cohorte_base: 2686, tamano_cohorte_escenario: 2750, totales: tot([1443, 1500], [962, 900], [240, 240]), restan_base: 41, restan_escenario: 41 });
    assert.equal(fraseMotor(con, "reales"),
      "De las 2.750 personas que entran, 1.500 egresan (55 %), 900 salen de la UCN (eliminación incluida) y 240 cambian de programa. Después del último semestre siguen matriculadas 41. Frente a la base: egresan 57 más, salen de la UCN 62 menos y cambian de programa lo mismo.");
  });
  it("omits the tail when nobody is left and never divides by an empty cohort", () => {
    const sinCola = radiografia([fila(1)], { tamano_cohorte_base: 100, tamano_cohorte_escenario: 100, totales: tot([50, 50], [30, 30], [20, 20]), restan_base: 0.2, restan_escenario: 0.2 });
    assert.ok(!fraseMotor(sinCola, "reales")!.includes("Después del último semestre"));
    assert.equal(fraseMotor(radiografia([fila(1)], { tamano_cohorte_base: 0, tamano_cohorte_escenario: 0 }), "reales"), null);
  });
  it("reads per 100 people in percentage mode, and says so when the scenario changes how many come in", () => {
    const p = radiografia([fila(1)], { tamano_cohorte_base: 100, tamano_cohorte_escenario: 100, totales: tot([53.7, 53.7], [35.8, 35.8], [8.9, 8.9]), restan_base: 1.5, restan_escenario: 1.5 });
    assert.equal(fraseMotor(p, "porcentaje"),
      "Por cada 100 personas que entran, egresan 53,7, salen de la UCN 35,8 (eliminación incluida) y cambian de programa 8,9. Después del último semestre siguen matriculadas 1,5.");
    const q = radiografia([fila(1)], { tamano_cohorte_base: 100, tamano_cohorte_escenario: 102.4, totales: tot([53.7, 56.1], [35.8, 36.2], [8.9, 8.9]), restan_base: 1.5, restan_escenario: 1.5 });
    assert.match(fraseMotor(q, "porcentaje")!, /^Con su escenario entran 102,4 por cada 100 de la base: egresan 56,1, salen de la UCN 36,2 \(eliminación incluida\) y cambian de programa 8,9\./);
    assert.match(fraseMotor(q, "porcentaje")!, /Frente a la base: egresan 2,4 más, salen de la UCN 0,4 más y cambian de programa lo mismo\.$/);
  });
});

describe("lineaMotor: solo lo que la frase no dice", () => {
  const r = radiografia([fila(1)]);
  it("keeps the enrolled semesters of the whole career, the figure that feeds the income", () => {
    const l = lineaMotor(r, "reales");
    assert.deepEqual(l.map((i) => i.id), ["semestres_matriculados"]);
    assert.equal(l[0].etiqueta, "Semestres matriculados en toda la carrera (alimentan el ingreso por arancel)");
  });
  it("writes the difference without a second pair of parentheses around the percentage", () => {
    const l = lineaMotor(r, "reales")[0];
    assert.match(l.diferencia ?? "", /^\+[\d.,]+ \(\+[\d.,]+ %\)$/);
  });
});
