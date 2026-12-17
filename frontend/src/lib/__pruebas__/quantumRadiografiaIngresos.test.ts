// Tests of the pure helpers of the DAI Quantum revenue radiography (stacked bars by payer, tiles, caption, accessible tables).
import assert from "node:assert/strict";
import { describe, it } from "node:test";

import type { FilaRadiografiaIngresos, RadiografiaIngresos } from "../quantum";
import { COLOR_PAGADOR } from "../quantumGraficos";
import { DISENO, anchoColumna } from "../quantumRadiografia";
import {
  apilarPagadores, geometriaIngresos, leyendaIngresos, tablaIngresos, tablaNoPercibido, tarjetasIngresos, textoAriaIngresos, textoPieIngresos, textosAvisosIngresos, fraseIngresos, lineaIngresos,
} from "../quantumRadiografiaIngresos";
import { escalaLineal } from "../quantumRadiografia";

const PAG = ["gratuidad", "cae", "fscu", "becas_externas", "otros_beneficios", "saldo"];
const NP = ["gratuidad_ucn", "rebaja_gratuidad", "becas_internas", "posicionamiento", "decil"];
const nombre = (p: string): string => p.toUpperCase();
const fila = (semestre: number, extra: Partial<FilaRadiografiaIngresos> = {}): FilaRadiografiaIngresos => ({
  semestre, ingreso_base: [60, 10, 0, 0, 0, 30], ingreso_escenario: [60, 10, 0, 0, 0, 30], no_percibido_base: [5, 0, 0, 0, 0], no_percibido_escenario: [5, 0, 0, 0, 0],
  ingreso_p5: 95, ingreso_p95: 105, ingreso_escenario_total: 100, ...extra,
});
const rad = (filas: FilaRadiografiaIngresos[], extra: Partial<RadiografiaIngresos> = {}): RadiografiaIngresos => ({
  unidad: "M$ de 2024, facturado", pagadores_ingreso: PAG, pagadores_no_percibido: NP, filas,
  totales: {
    ingreso_total: { base: 1000, escenario: 1100 }, no_percibido_total: { base: 50, escenario: 40 }, ingreso_por_semestre_matriculado: { base: 20, escenario: 20 },
    por_pagador: { gratuidad: { base: 600, escenario: 600 }, cae: { base: 100, escenario: 120 }, fscu: { base: 0, escenario: 0 }, becas_externas: { base: 0, escenario: 0 },
      otros_beneficios: { base: 0, escenario: 0 }, saldo: { base: 300, escenario: 380 } },
  },
  avisos: ["monto_constante_por_semestre", "cambio_programa_sale_de_la_vista"], ...extra,
});

describe("apilar por pagador", () => {
  it("stacks in payer order, skipping empty values, upwards or downwards", () => {
    const e = escalaLineal(100, 100);
    const arriba = apilarPagadores(PAG, [20, 0, 30, 0, 0, 10], e, 200, -1);
    assert.deepEqual(arriba.map((s) => s.pagador), ["gratuidad", "fscu", "saldo"]);
    assert.deepEqual(arriba.map((s) => [s.y, s.alto]), [[180, 20], [150, 30], [140, 10]]);
    const abajo = apilarPagadores(NP, [10, 5], escalaLineal(20, 100), 50);
    assert.deepEqual(abajo.map((s) => [s.pagador, s.y, s.alto]), [["gratuidad_ucn", 50, 50], ["rebaja_gratuidad", 100, 25]]);
  });
});

describe("geometria de ingresos", () => {
  const filas = [fila(1), fila(2, { ingreso_escenario: [90, 20, 0, 0, 0, 40], ingreso_p5: 140, ingreso_p95: 170, ingreso_escenario_total: 150, no_percibido_escenario: [0, 8, 0, 0, 0] })];
  const g = geometriaIngresos(rad(filas));
  it("has one column per semester and the same measures as the engine radiography", () => {
    assert.equal(g.columnas.length, 2);
    assert.equal(g.ancho, DISENO.margenIzq + 2 * DISENO.colAncho + DISENO.margenDer);
    assert.equal(g.alto, DISENO.margenSup + DISENO.altoArriba + DISENO.altoEtiquetas + DISENO.altoAbajo + DISENO.margenInf);
    assert.equal(geometriaIngresos(rad(filas), 30).ancho, DISENO.margenIzq + 2 * 30 + DISENO.margenDer);
  });
  it("uses a round maximum above the largest total or whisker, and the scenario stack adds up to its height", () => {
    assert.equal(g.maxArriba, 200);
    const c = g.columnas[1];
    const alto = c.arriba.segmentos.reduce((a, s) => a + s.alto, 0);
    assert.ok(Math.abs(alto - (150 / 200) * DISENO.altoArriba) < 1e-9);
    assert.ok(Math.abs(c.arriba.yP5 - (g.ejeArriba - (140 / 200) * DISENO.altoArriba)) < 1e-9);
    assert.ok(c.arriba.yP95 < c.arriba.yP5);
  });
  it("draws what is not received downwards from the axis with its own scale and the base outline", () => {
    assert.equal(g.maxAbajo, 8);
    const c = g.columnas[0];
    assert.deepEqual(c.abajo.segmentos.map((s) => s.pagador), ["gratuidad_ucn"]);
    assert.equal(c.abajo.segmentos[0].y, g.inicioAbajo);
    assert.ok(Math.abs(c.abajo.altoBase - (5 / 8) * DISENO.altoAbajo) < 1e-9);
  });
  it("is safe with all zeros", () => {
    const z = geometriaIngresos(rad([fila(1, { ingreso_base: [0, 0, 0, 0, 0, 0], ingreso_escenario: [0, 0, 0, 0, 0, 0], no_percibido_base: [0, 0, 0, 0, 0], no_percibido_escenario: [0, 0, 0, 0, 0],
      ingreso_p5: 0, ingreso_p95: 0, ingreso_escenario_total: 0 })]));
    assert.equal(z.columnas[0].arriba.segmentos.length, 0);
    assert.equal(z.maxArriba, 1);
  });
});

describe("paleta de pagadores", () => {
  it("gives every payer of the response a colour and the income payers distinct ones", () => {
    for (const p of [...PAG, ...NP]) assert.ok(COLOR_PAGADOR[p], p);
    assert.equal(new Set(PAG.map((p) => COLOR_PAGADOR[p])).size, PAG.length);
  });
});

describe("ancho de columna", () => {
  it("fills the container within bounds and falls back before measuring", () => {
    assert.equal(anchoColumna(0, 8), DISENO.colAncho);
    assert.equal(anchoColumna(400, 8), (400 - DISENO.margenIzq - DISENO.margenDer) / 8);
    assert.equal(anchoColumna(3000, 4), 48);
    assert.equal(anchoColumna(200, 20), 12);
  });
});

describe("tarjetas", () => {
  const t = tarjetasIngresos(rad([fila(1)]), nombre, "reales");
  it("shows every amount as a percentage and every difference in points in «porcentaje»", () => {
    const p = tarjetasIngresos(rad([fila(1)]), nombre, "porcentaje");
    assert.deepEqual([p[0].base, p[0].escenario, p[0].diferencia], ["1.000 %", "1.100 %", "+100 puntos"]);
    assert.equal(p[2].diferencia, "−10 puntos");
    assert.equal(p[1].base, "60 %");
  });
  it("has the four tiles in order, each base to scenario with a signed delta", () => {
    assert.deepEqual(t.map((x) => x.id), ["ingreso", "quienPaga", "noPercibido", "porSemestre"]);
    assert.equal(t[0].base, "1.000 M$");
    assert.equal(t[0].escenario, "1.100 M$");
    assert.match(t[0].diferencia, /^\+100 M\$ \(\+10,0 %\)$/);
    assert.match(t[2].diferencia, /^−10 M\$ \(−20,0 %\)$/);
    assert.match(t[3].diferencia, /^0 M\$ \(0(,0)? %\)$/);
  });
  it("gives the share of who pays a visible subject: «Paga el Estado (gratuidad)»", () => {
    assert.equal(t[1].etiqueta, "Paga el Estado (gratuidad)");
    const otro = tarjetasIngresos(rad([fila(1)], { totales: { ...rad([]).totales, por_pagador: { ...rad([]).totales.por_pagador, saldo: { base: 900, escenario: 990 } } } }), nombre, "reales");
    assert.equal(otro[1].etiqueta, "Paga el estudiante y su familia");
    const raro = tarjetasIngresos(rad([fila(1)], { pagadores_ingreso: ["otro"], totales: { ...rad([]).totales, por_pagador: { otro: { base: 5, escenario: 6 } } } }), nombre, "reales");
    assert.equal(raro[1].etiqueta, "Paga OTRO");
  });
  it("names the largest payer with its share of the income in both cases", () => {
    assert.equal(t[1].base, "60 %");
    assert.equal(t[1].escenario, "54,5 %");
    assert.match(t[1].detalle ?? "", /GRATUIDAD/);
    assert.match(t[1].diferencia, /puntos/);
  });
  it("shows a dash when there is no income", () => {
    const sin = tarjetasIngresos(rad([fila(1)], { totales: { ...rad([]).totales, ingreso_total: { base: 0, escenario: 0 } } }), nombre);
    assert.equal(sin[1].base, "—");
    assert.equal(sin[0].diferencia, "0 M$");
  });
});

describe("textos", () => {
  it("builds the caption with the unit, the year of the amounts and the reference year", () => {
    const pie = textoPieIngresos(rad([]), 2031);
    assert.match(pie, /^Cohorte expresada como porcentaje de los ingresos base del año de referencia · montos como porcentaje del arancel facturado de la base \(no recaudado\) · año de referencia 2031/);
    assert.match(textoPieIngresos(rad([]), 2031, "reales", 3215), /M\$ de 2024, monto facturado/);
  });
  it("describes the chart for assistive technology and keeps only known notices", () => {
    assert.match(textoAriaIngresos(rad([fila(1), fila(2)])), /1 a 2/);
    assert.equal(textosAvisosIngresos(["monto_constante_por_semestre", "desconocido", "montos_de_facultad"]).length, 2);
  });
});

describe("tablas accesibles", () => {
  const r = rad([fila(1), fila(2, { ingreso_escenario: [90, 20, 0, 0, 0, 40], ingreso_escenario_total: 150 })]);
  it("shows income by payer (base to scenario), the total and the band, one row per semester", () => {
    const t = tablaIngresos(r, nombre);
    assert.equal(t.columnas[0], "Semestre");
    assert.deepEqual(t.columnas.slice(1, 7), PAG.map(nombre));
    assert.equal(t.filas.length, 2);
    assert.equal(t.filas[1][1], "60 → 90");
    assert.equal(t.filas[1][t.columnas.length - 2], "100 → 150");
    assert.equal(t.filas[1][t.columnas.length - 1], "95 a 105");
  });
  it("shows what is not received by payer with its total", () => {
    const t = tablaNoPercibido(r, nombre);
    assert.deepEqual(t.columnas.slice(1, 6), NP.map(nombre));
    assert.equal(t.filas[0][1], "5 → 5");
    assert.equal(t.filas[0][t.columnas.length - 1], "5 → 5");
  });
});

describe("leyendaIngresos", () => {
  it("has one row for who pays (with the base/band item at its end) and one for what is not received, without payers that never have a value", () => {
    const l = leyendaIngresos(rad([fila(1)]), nombre);
    assert.equal(l.length, 2);
    assert.equal(l[0].titulo, "Ingreso");
    assert.deepEqual(l[0].items.map((i) => i.id), ["gratuidad", "cae", "saldo", "baseBanda"]);
    assert.equal(l[0].items[0].texto, "GRATUIDAD");
    assert.equal(l[0].items[3].texto, "Base y rango 5–95 %");
    assert.equal(l[1].titulo, "No percibido");
    assert.deepEqual(l[1].items.map((i) => i.id), ["gratuidad_ucn"]);
  });
  it("drops the not-received row when nothing is left unreceived", () => {
    const l = leyendaIngresos(rad([fila(1, { no_percibido_escenario: [0, 0, 0, 0, 0] })]), nombre);
    assert.equal(l.length, 1);
  });
});

describe("textos por modo de cohorte", () => {
  it("names the real-size cohort in the caption and the aria text", () => {
    const pie = textoPieIngresos({ unidad: "M$ de 2024, facturado" }, 2031, "reales", 3215);
    assert.match(pie, /^Cohorte de 3\.215 ingresos proyectados para 2031 · M\$ de 2024, monto facturado \(no recaudado\) · año de referencia 2031/);
    assert.ok(textoAriaIngresos({ filas: [fila(1)] }, "reales", 2031, 3215).includes("cohorte de 3.215 ingresos proyectados para 2031"));
    assert.ok(textoAriaIngresos({ filas: [fila(1)] }).includes("cohorte expresada como porcentaje de los ingresos base del año de referencia"));
  });
});

describe("fraseIngresos: una frase sobre el dibujo", () => {
  const con = (ing: [number, number], np: [number, number]) => rad([fila(1)], { totales: { ...rad([]).totales, ingreso_total: { base: ing[0], escenario: ing[1] }, no_percibido_total: { base: np[0], escenario: np[1] } } });
  it("says what is billed to the whole generation, what the UCN registers as income and what it stops receiving, billed and not collected", () => {
    assert.equal(fraseIngresos(con([1000, 1000], [50, 50]), "reales"),
      "En toda su carrera se le facturan 1.050 M$. La UCN registra como ingreso 1.000 M$ y deja de percibir 50 M$.");
  });
  it("adds the base figures in a short sentence only when something changes", () => {
    assert.equal(fraseIngresos(con([1000, 1100], [50, 40]), "reales"),
      "En toda su carrera se le facturan 1.140 M$. La UCN registra como ingreso 1.100 M$ y deja de percibir 40 M$. Con la base: 1.050 M$ facturados, 1.000 M$ de ingreso y 50 M$ que la UCN deja de percibir.");
  });
  it("reads in percent of what the base bills, with the base as 100 %", () => {
    assert.equal(fraseIngresos(con([90, 99], [10, 9.6]), "porcentaje"),
      "Si lo que la base factura a esta generación es 100 %, el escenario le factura 108,6 %. La UCN registra como ingreso 99 % y deja de percibir 9,6 %. Con la base: 100 % facturados, 90 % de ingreso y 10 % que la UCN deja de percibir.");
  });
  it("is null when nothing is billed", () => {
    assert.equal(fraseIngresos(con([0, 0], [0, 0]), "reales"), null);
  });
});

describe("lineaIngresos: solo lo que la frase no dice", () => {
  it("keeps who pays and the income per enrolled semester", () => {
    const l = lineaIngresos(tarjetasIngresos(rad([fila(1)]), nombre, "reales"));
    assert.deepEqual(l.map((i) => i.id), ["quienPaga", "porSemestre"]);
    assert.equal(l[0].etiqueta, "Paga el Estado (gratuidad)");
    assert.equal(l[0].base, "60 %");
  });
});
