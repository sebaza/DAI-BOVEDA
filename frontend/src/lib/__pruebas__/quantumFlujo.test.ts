// Tests of the pure helpers of the DAI Quantum revenue flow (billed tariff -> destinations) and of the «composition of the billed tuition (%)» strip.
import assert from "node:assert/strict";
import { describe, it } from "node:test";

import type { FilaRadiografiaIngresos, RadiografiaIngresos } from "../quantum";
import { FONDO, PALETA } from "../paleta";
import { COLOR_PAGADOR } from "../quantumGraficos";
import { DISENO_FLUJO, MINIMO_CAMBIO_FLUJO, colorTexto, construirFlujo, envolverTexto, geometriaFlujo, leyendaFlujo, composicionArancel, tablaFlujo, textoAriaComposicion, textoAriaFlujo } from "../quantumFlujo";

const PAG = ["gratuidad", "cae", "fscu", "becas_externas", "otros_beneficios", "saldo"];
const NP = ["gratuidad_ucn", "rebaja_gratuidad", "becas_internas", "posicionamiento", "decil"];
const nombre = (p: string): string => p.toUpperCase();
const fila = (semestre: number, extra: Partial<FilaRadiografiaIngresos> = {}): FilaRadiografiaIngresos => ({
  semestre, ingreso_base: [60, 10, 0, 0, 0, 30], ingreso_escenario: [60, 10, 0, 0, 0, 30], no_percibido_base: [20, 10, 5, 0.5, 0.4], no_percibido_escenario: [20, 10, 5, 0.5, 0.4],
  ingreso_p5: 95, ingreso_p95: 105, ingreso_escenario_total: 100, ...extra,
});
const rad = (filas: FilaRadiografiaIngresos[]): RadiografiaIngresos => ({
  unidad: "M$ de 2024, facturado", pagadores_ingreso: PAG, pagadores_no_percibido: NP, filas,
  totales: { ingreso_total: { base: 200, escenario: 200 }, no_percibido_total: { base: 72, escenario: 72 }, ingreso_por_semestre_matriculado: { base: 1, escenario: 1 }, por_pagador: {} },
  avisos: [],
});
const suma = (xs: readonly number[]): number => xs.reduce((a, b) => a + b, 0);
const ANCHOS = [440, 455, 560, 700];

describe("construirFlujo", () => {
  const f = construirFlujo(rad([fila(1), fila(2)]), nombre);
  it("orders the destinations and hides those that are 0 in both base and scenario", () => {
    assert.deepEqual(f.destinos.map((d) => d.id), ["gratuidad", "saldo", "cae", "noPercibido"]);
  });
  it("sums the semesters and groups the 5 not-received items in one destination", () => {
    const np = f.destinos.find((d) => d.id === "noPercibido")!;
    assert.ok(Math.abs(np.escenario - 2 * 35.9) < 1e-9);
    assert.equal(np.miembros?.length, 5);
    assert.ok(Math.abs(suma(np.miembros!.map((m) => m.escenario)) - np.escenario) < 1e-9);
  });
  it("billed = sum of every destination, for base and scenario", () => {
    assert.ok(Math.abs(f.facturadoEscenario - suma(f.destinos.map((d) => d.escenario))) < 1e-9);
    assert.ok(Math.abs(f.facturadoBase - suma(f.destinos.map((d) => d.base))) < 1e-9);
    assert.ok(Math.abs(f.facturadoEscenario - 271.8) < 1e-9);
  });
  it("base == scenario means no deltas and no label", () => {
    assert.equal(f.hayCambios, false);
    for (const d of f.destinos) { assert.equal(d.delta, 0); assert.equal(d.cambia, false); assert.equal(d.etiquetaDelta, null); }
  });
  it("a change of at least 0,05 M$ gets a label and a sign; a smaller one does not", () => {
    const g = construirFlujo(rad([fila(1, { ingreso_escenario: [64, 10, 0, 0, 0, 30.04] })]), nombre);
    const gr = g.destinos.find((d) => d.id === "gratuidad")!;
    const sa = g.destinos.find((d) => d.id === "saldo")!;
    assert.equal(gr.cambia, true);
    assert.match(gr.etiquetaDelta ?? "", /^\+4 M\$/);
    assert.ok(Math.abs(sa.delta) < MINIMO_CAMBIO_FLUJO);
    assert.equal(sa.etiquetaDelta, null);
    assert.equal(g.hayCambios, true);
  });
  it("a destination that exists only in the base stays visible", () => {
    const g = construirFlujo(rad([fila(1, { ingreso_escenario: [60, 0, 0, 0, 0, 40] })]), nombre);
    assert.ok(g.destinos.some((d) => d.id === "cae" && d.escenario === 0 && d.base === 10));
  });
  it("uses the payer colours and an own tone for what is not received", () => {
    for (const d of f.destinos.filter((x) => x.id !== "noPercibido")) assert.equal(d.color, COLOR_PAGADOR[d.id]);
    assert.ok(!Object.values(COLOR_PAGADOR).includes(f.destinos.at(-1)!.color));
  });
  it("is empty when there is no billing", () => {
    const g = construirFlujo(rad([fila(1, { ingreso_base: [0, 0, 0, 0, 0, 0], ingreso_escenario: [0, 0, 0, 0, 0, 0], no_percibido_base: [0, 0, 0, 0, 0], no_percibido_escenario: [0, 0, 0, 0, 0] })]), nombre);
    assert.equal(g.destinos.length, 0);
  });
});

describe("geometriaFlujo", () => {
  const f = construirFlujo(rad([fila(1), fila(2)]), nombre);
  it("node heights are proportional to the scenario and add up to the source node", () => {
    for (const ancho of ANCHOS) {
      const g = geometriaFlujo(f, ancho);
      const grandes = g.nodos.filter((n) => !n.minimo);
      const k = grandes[0].alto / f.destinos.find((d) => d.id === grandes[0].id)!.escenario;
      for (const n of grandes) assert.ok(Math.abs(n.alto / f.destinos.find((d) => d.id === n.id)!.escenario - k) < 1e-9);
      assert.ok(Math.abs(suma(g.nodos.map((n) => n.alto)) - g.origen.alto) < 1e-9);
    }
  });
  it("fits the requested height and the right nodes never overlap", () => {
    const g = geometriaFlujo(f, 455);
    assert.ok(g.alto <= DISENO_FLUJO.alto);
    g.nodos.forEach((n, i) => {
      assert.ok(n.y >= 0 && n.y + n.alto <= g.alto);
      if (i > 0) assert.ok(n.y >= g.nodos[i - 1].y + g.nodos[i - 1].alto + DISENO_FLUJO.huecoNodos - 1e-9);
    });
  });
  it("base == scenario: the base tick coincides with the bottom of each node", () => {
    const g = geometriaFlujo(f, 455);
    for (const n of g.nodos) assert.ok(Math.abs(n.yBase - (n.y + n.alto)) < 1e-9);
    assert.ok(g.etiquetas.every((e) => e.delta === null));
  });
  it("with a change the tick moves away from the bottom, up when the scenario grows", () => {
    const g = geometriaFlujo(construirFlujo(rad([fila(1, { ingreso_escenario: [90, 10, 0, 0, 0, 30] })]), nombre), 455);
    const n = g.nodos.find((x) => x.id === "gratuidad")!;
    assert.ok(n.yBase < n.y + n.alto - 1);
  });
  it("tiny destinations (< 1,5 % of billed) get at least 2 px", () => {
    const chico = construirFlujo(rad([fila(1, { ingreso_base: [60, 0.2, 0, 0, 0, 30], ingreso_escenario: [60, 0.2, 0, 0, 0, 30] })]), nombre);
    const g = geometriaFlujo(chico, 455);
    const n = g.nodos.find((x) => x.id === "cae")!;
    assert.equal(n.minimo, true);
    assert.ok(n.alto >= DISENO_FLUJO.altoMinimo);
    assert.ok(g.cintas.find((c) => c.id === "cae")!.alto >= DISENO_FLUJO.altoMinimo);
  });
  it("one ribbon per destination, as a cubic Bézier, in the colour of the destination", () => {
    const g = geometriaFlujo(f, 455);
    assert.equal(g.cintas.length, f.destinos.length);
    for (const c of g.cintas) { assert.match(c.d, /^M[^C]+C[^L]+L[^C]+C[^Z]+Z$/); assert.equal(c.color, f.destinos.find((d) => d.id === c.id)!.color); }
  });
  it("hides nothing that is visible and keeps the label order", () => {
    const g = geometriaFlujo(f, 455);
    assert.deepEqual(g.nodos.map((n) => n.id), f.destinos.map((d) => d.id));
    assert.deepEqual(g.etiquetas.flatMap((e) => e.ids), f.destinos.map((d) => d.id));
  });
  it("labels never overlap: at least 14 px between them, for every width and many tiny destinations", () => {
    const muchos = construirFlujo(rad([fila(1, {
      ingreso_base: [50, 1.2, 1.1, 1, 1.3, 40], ingreso_escenario: [50, 1.4, 1.0, 1.2, 1.1, 40],
      no_percibido_base: [1, 1, 0.9, 0.8, 0.7], no_percibido_escenario: [1.1, 0.9, 1, 0.8, 0.6],
    })]), nombre);
    for (const flujo of [f, muchos]) for (const ancho of ANCHOS) {
      const g = geometriaFlujo(flujo, ancho);
      g.etiquetas.forEach((e, i) => {
        assert.ok(e.y - e.alto / 2 >= -1e-9 && e.y + e.alto / 2 <= g.alto + 1e-9);
        if (i === 0) return;
        const p = g.etiquetas[i - 1];
        assert.ok(e.y - p.y >= 14, `gap ${e.y - p.y}`);
        assert.ok(e.y - p.y >= (e.alto + p.alto) / 2 - 1e-9, "blocks overlap");
      });
    }
  });
  it("merges colliding small labels into «Otros (n)» and still lists every destination", () => {
    const muchos = construirFlujo(rad([fila(1, {
      ingreso_base: [50, 1.2, 1.1, 1, 1.3, 40], ingreso_escenario: [50, 1.4, 1.0, 1.2, 1.1, 40],
      no_percibido_base: [1, 1, 0.9, 0.8, 0.7], no_percibido_escenario: [1.1, 0.9, 1, 0.8, 0.6],
    })]), nombre);
    const g = geometriaFlujo(muchos, 455);
    const otros = g.etiquetas.filter((e) => e.agrupada);
    assert.ok(otros.length >= 1);
    for (const e of otros) {
      const cortos = e.ids.map((id) => muchos.destinos.find((d) => d.id === id)!.corto).join(" + ");
      assert.ok(e.nombre === cortos || e.nombre === `Otros (${e.ids.length})`, e.nombre);
      assert.ok(e.ids.length >= 2);
    }
    assert.equal(g.etiquetas.flatMap((e) => e.ids).length, muchos.destinos.length);
    assert.ok(g.etiquetas.length < muchos.destinos.length);
  });
  it("grouped labels name their members and are never repeated (real UCN proportions)", () => {
    const real = construirFlujo(rad([fila(1, {
      ingreso_base: [1008.4, 79.8, 91.9, 0.2, 159.3, 722.2], ingreso_escenario: [1008.4, 79.8, 91.9, 0.2, 159.3, 722.2],
      no_percibido_base: [213.3, 64.3, 34.1, 3.7, 1.3], no_percibido_escenario: [213.3, 64.3, 34.1, 3.7, 1.3],
    })]), nombre);
    for (const ancho of [440, 455, 560, 700]) {
      const nombres = geometriaFlujo(real, ancho).etiquetas.map((e) => e.nombre);
      assert.equal(new Set(nombres).size, nombres.length, `${ancho}: ${nombres.join(" | ")}`);
    }
    const agrupadas = geometriaFlujo(real, 455).etiquetas.filter((e) => e.agrupada);
    for (const e of agrupadas) assert.doesNotMatch(e.nombre, /^Otros \(/, e.nombre);
  });
  it("big, separated destinations keep their own label with the scenario amount", () => {
    const g = geometriaFlujo(f, 455);
    const e = g.etiquetas.find((x) => x.ids[0] === "gratuidad")!;
    assert.equal(e.agrupada, false);
    assert.equal(e.nombre, "GRATUIDAD");
    assert.match(e.monto, /^120 M\$$/);
  });
  it("the source node carries the scenario total and the base only when it differs", () => {
    assert.equal(geometriaFlujo(f, 455).origen.base, null);
    const g = geometriaFlujo(construirFlujo(rad([fila(1, { ingreso_escenario: [90, 10, 0, 0, 0, 30] })]), nombre), 455);
    assert.ok(g.origen.base !== null);
  });
  it("never goes under the minimum width", () => {
    assert.equal(geometriaFlujo(f, 100).ancho, DISENO_FLUJO.anchoMinimo);
  });
  it("is empty without destinations", () => {
    const g = geometriaFlujo({ unidad: "", facturadoBase: 0, facturadoEscenario: 0, destinos: [], hayCambios: false }, 455);
    assert.deepEqual([g.nodos.length, g.cintas.length, g.etiquetas.length], [0, 0, 0]);
  });
});

describe("composicionArancel", () => {
  it("shares add up to 100 by largest remainder, for base and scenario", () => {
    const f = construirFlujo(rad([fila(1, { ingreso_escenario: [61.3, 9.1, 0, 0, 0, 31.7] })]), nombre);
    const p = composicionArancel(f, 455);
    assert.equal(suma(p.escenario.map((s) => s.parte)), 100);
    assert.equal(suma(p.base.map((s) => s.parte)), 100);
  });
  it("breaks the ties of 33,33 / 33,33 / 33,34 giving the extra point to the largest remainder", () => {
    const f = construirFlujo(rad([fila(1, {
      ingreso_base: [100 / 3, 0, 0, 0, 0, 100 / 3], ingreso_escenario: [100 / 3, 0, 0, 0, 0, 100 / 3 + 0.01], no_percibido_base: [100 / 3, 0, 0, 0, 0], no_percibido_escenario: [100 / 3 - 0.01, 0, 0, 0, 0],
    })]), nombre);
    const partes = composicionArancel(f, 455).escenario.map((s) => s.parte);
    assert.equal(suma(partes), 100);
    assert.deepEqual([...partes].sort(), [33, 33, 34]);
  });
  it("the same order and colours as the flow", () => {
    const f = construirFlujo(rad([fila(1)]), nombre);
    const p = composicionArancel(f, 455);
    assert.deepEqual(p.escenario.map((s) => s.id), f.destinos.map((d) => d.id));
    assert.deepEqual(p.escenario.map((s) => s.color), f.destinos.map((d) => d.color));
  });
  it("shows the base bar only when some share differs by 0,5 points or more", () => {
    const igual = composicionArancel(construirFlujo(rad([fila(1)]), nombre), 455);
    assert.equal(igual.mostrarBase, false);
    const poco = composicionArancel(construirFlujo(rad([fila(1, { ingreso_escenario: [60.3, 10, 0, 0, 0, 30] })]), nombre), 455);
    assert.equal(poco.mostrarBase, false);
    const mucho = composicionArancel(construirFlujo(rad([fila(1, { ingreso_escenario: [70, 10, 0, 0, 0, 30] })]), nombre), 455);
    assert.equal(mucho.mostrarBase, true);
  });
  it("puts a label inside only the segments wide enough and the rest in a single line", () => {
    const f = construirFlujo(rad([fila(1, { ingreso_base: [60, 3, 0, 0, 0, 30], ingreso_escenario: [60, 3, 0, 0, 0, 30] })]), nombre);
    const p = composicionArancel(f, 455);
    const dentro = p.escenario.filter((s) => s.dentro);
    const fuera = p.escenario.filter((s) => !s.dentro);
    assert.ok(dentro.length >= 2 && fuera.length >= 1);
    assert.ok(dentro.every((s) => s.ancho >= s.corto.length * 6 + 8));
    assert.ok(p.resto.startsWith(fuera[0].corto));
    assert.ok(!dentro.some((s) => p.resto.includes(s.corto)));
    assert.ok(p.resto.includes(" · ") || fuera.length === 1);
  });
  it("labels read «Nombre 43 %», with «<1 %» for a share that rounds to 0", () => {
    const p = composicionArancel(construirFlujo(rad([fila(1)]), nombre), 700);
    assert.match(p.escenario[0].texto, /^.+ \d+ %$/);
    assert.ok(!p.escenario.some((s) => s.texto.includes("$")));
    const f = construirFlujo(rad([fila(1, { ingreso_base: [60, 0.1, 0, 0, 0, 30], ingreso_escenario: [60, 0.1, 0, 0, 0, 30] })]), nombre);
    assert.ok(composicionArancel(f, 700).escenario.some((s) => /<1 %$/.test(s.texto)));
  });
  it("words the strip title and aria as a composition in percent", () => {
    const p = composicionArancel(construirFlujo(rad([fila(1)]), nombre), 700);
    assert.match(textoAriaComposicion(p), /^Composición del arancel facturado del escenario, en porcentaje: .+ \d+ %/);
  });
  it("is empty without destinations", () => {
    const p = composicionArancel({ unidad: "", facturadoBase: 0, facturadoEscenario: 0, destinos: [], hayCambios: false }, 455);
    assert.deepEqual([p.escenario.length, p.mostrarBase, p.resto], [0, false, ""]);
  });
});

describe("flujo en modo porcentaje", () => {
  const f = construirFlujo(rad([fila(1, { ingreso_escenario: [70, 10, 0, 0, 0, 30] })]), nombre, "porcentaje");
  it("labels the unit, the billed amount, each destination and the differences in percent and points", () => {
    assert.equal(f.unidad, "% del arancel facturado de la base (no recaudado)");
    const g = geometriaFlujo(f, 560);
    assert.match(g.origen.monto, /^[\d.,]+ %$/);
    assert.match(g.origen.base ?? "", /^[\d.,]+ %$/);
    assert.equal(f.destinos[0].etiquetaDelta, "+10 puntos");
    assert.ok(g.etiquetas.every((e) => !e.monto.includes("M$") && (e.delta === null || e.delta.endsWith(" puntos"))));
  });
  it("keeps the table in percent with differences in points", () => {
    const t = tablaFlujo(f);
    assert.equal(t.filas[0][1], "135,9 %");
    assert.ok(t.filas[1][3].startsWith("+10 puntos"));
  });
});

describe("tablaFlujo y textos", () => {
  const f = construirFlujo(rad([fila(1, { ingreso_escenario: [70, 10, 0, 0, 0, 30] })]), nombre);
  const t = tablaFlujo(f);
  it("lists billed, every destination and the 5 not-received items apart, with base, scenario and difference", () => {
    assert.equal(t.columnas.length, 4);
    assert.equal(t.filas.length, 1 + f.destinos.length + 5);
    assert.ok(t.filas.every((x) => x.length === 4));
    assert.ok(t.filas[1][3].startsWith("+10 M$"));
  });
  it("describes the figure for assistive technology", () => {
    assert.match(textoAriaFlujo(f), /4 destinos/);
  });
});

describe("leyendaFlujo, envolverTexto y colorTexto", () => {
  const f = construirFlujo(rad([fila(1)]), nombre);
  it("legend: one swatch per destination and the dashed base mark last", () => {
    const filas = leyendaFlujo(f);
    assert.equal(filas.length, 1);
    const items = filas[0].items;
    assert.deepEqual(items.slice(0, -1).map((i) => i.id), f.destinos.map((d) => d.id));
    assert.equal(items.at(-1)?.muestra, "base");
  });
  it("wraps words without cutting them", () => {
    assert.deepEqual(envolverTexto("M$ de 2024, facturado (no recaudado)", 14), ["M$ de 2024,", "facturado (no", "recaudado)"]);
    assert.deepEqual(envolverTexto("FSCU", 14), ["FSCU"]);
  });
  it("picks a readable text colour for every segment colour", () => {
    for (const c of f.destinos.map((d) => d.color)) {
      const t = colorTexto(c);
      assert.ok(t === PALETA.fg || t === FONDO);
    }
    assert.equal(colorTexto("#ffffff"), FONDO);
    assert.equal(colorTexto("#000000"), PALETA.fg);
  });
});
