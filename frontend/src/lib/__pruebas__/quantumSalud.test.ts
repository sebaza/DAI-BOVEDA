// Tests of «Salud financiera de la UCN» (D151): the lead sentence, the always-visible sensitivity sentence, the tiles, the table and the chart option, with
// synthetic amounts only.
import assert from "node:assert/strict";
import { describe, it } from "node:test";

import type { LadoSalud, ReferenciaSalud, ResultadoEjecucion, ResultadoSalud } from "../quantum";
import { opcionIngresosCostos, opcionSalud } from "../quantumGraficos";
import { fraseIngresosCostos, fraseLider, fraseSensibilidad, haySalud, hayDiferenciaIngresosCostos, notaEstimacion, referenciaElegida, tablaIngresosCostos, tablaSalud, tarjetas } from "../quantumSalud";
import { QUANTUM_TEXTOS } from "../quantumTextos";

const ANIOS = [2026, 2027, 2028];
const M = 1e6;
const lado = (resultado: number[], extra: Partial<LadoSalud> = {}): LadoSalud => ({
  arancel: [9000 * M, 9100 * M, 9200 * M], afd: [2000 * M, 2000 * M, 2000 * M], fbd: [500 * M, 500 * M, 500 * M], ingresos: [13000 * M, 13100 * M, 13200 * M],
  costos: [13000 * M - resultado[0], 13100 * M - resultado[1], 13200 * M - resultado[2]], resultado,
  resultado_p5: resultado.map((v) => v - 100 * M), resultado_p95: resultado.map((v) => v + 80 * M), estado: [4000 * M, 4000 * M, 4100 * M], ...extra,
});
const ref = (anio: number, base: number[], esc: number[]): ReferenciaSalud => ({ anio, matricula: 12000, postgrado_otros: 1500 * M, base: lado(base.map((v) => v * M)), escenario: lado(esc.map((v) => v * M)) });
const historia = [2024, 2025].map((anio) => ({ anio, aranceles_pregrado: 8000 * M, aranceles_postgrado: 900 * M, afd: 2000 * M, fbd: 400 * M, otros_ingresos: 100 * M, ingresos: 11400 * M, costos: 11000 * M, resultado: 400 * M }));
const salud = (referencias: ReferenciaSalud[]): ResultadoSalud => ({ historia, referencias, nota: "x" });
const TX = QUANTUM_TEXTOS.salud;

describe("lead sentence", () => {
  it("says surplus with the scenario figure, the base figure and the enrolment range of the last year", () => {
    const f = fraseLider(ref(2025, [100, 200, 300], [100, 250, 350]), ANIOS);
    assert.equal(f, "En 2028 la UCN tendría un superávit de 350 M$ con su escenario (superávit de 300 M$ en la base). Entre 250 y 430 M$ según la matrícula.");
  });
  it("says deficit by sign, with the figure without sign and the range with it", () => {
    const f = fraseLider(ref(2025, [-100, -200, -300], [-100, -250, -350]), ANIOS);
    assert.equal(f, "En 2028 la UCN tendría un déficit de 350 M$ con su escenario (déficit de 300 M$ en la base). Entre −450 y −270 M$ según la matrícula.");
  });
  it("speaks only of the base when the scenario does not change the result", () => {
    assert.equal(fraseLider(ref(2025, [0, 0, 300], [0, 0, 300]), ANIOS), "En 2028 la UCN tendría un superávit de 300 M$ en la base. Entre 200 y 380 M$ según la matrícula.");
  });
  it("shows whole millions", () => {
    assert.match(fraseLider(ref(2025, [0, 0, 300.4], [0, 0, 412.6]), ANIOS), /superávit de 413 M\$ con su escenario \(superávit de 300 M\$/);
  });
  it("can mix a deficit base with a surplus scenario", () => {
    assert.match(fraseLider(ref(2025, [0, 0, -40], [0, 0, 60]), ANIOS), /un superávit de 60 M\$ con su escenario \(déficit de 40 M\$ en la base\)/);
  });
});

describe("sensitivity sentence", () => {
  it("always gives the scenario figure of the last year with each reference year", () => {
    const s = salud([ref(2024, [0, 0, 0], [0, 0, 300]), ref(2025, [0, 0, 0], [0, 0, 500])]);
    const r = fraseSensibilidad(s, ANIOS);
    assert.equal(r.texto, "El resultado depende del año de referencia: con los montos de 2024 sería 300 M$; con los de 2025, 500 M$.");
    assert.equal(r.aviso, null);
  });
  it("warns that the sign is not a forecast when the signs differ", () => {
    const r = fraseSensibilidad(salud([ref(2024, [0, 0, 0], [0, 0, -300]), ref(2025, [0, 0, 0], [0, 0, 500])]), ANIOS);
    assert.equal(r.aviso, "No tome el signo como un pronóstico: use la diferencia entre escenarios.");
    assert.match(r.texto, /sería −300 M\$; con los de 2025, 500 M\$\.$/);
  });
  it("warns when the range crosses zero even if the signs agree", () => {
    const cruza = ref(2024, [0, 0, 0], [0, 0, 50]);   // p5 = −50, p95 = 130
    assert.equal(fraseSensibilidad(salud([cruza, ref(2025, [0, 0, 0], [0, 0, 500])]), ANIOS).aviso, TX.noPronostico);
  });
  it("still shows the sentence with a single reference year", () => {
    const r = fraseSensibilidad(salud([ref(2025, [0, 0, 0], [0, 0, 500])]), ANIOS);
    assert.equal(r.texto, "El resultado depende del año de referencia: con los montos de 2025 sería 500 M$.");
  });
});

describe("reference year", () => {
  const s = salud([ref(2024, [0, 0, 0], [0, 0, 1]), ref(2025, [0, 0, 0], [0, 0, 2])]);
  it("defaults to the latest year of the planilla and takes the chosen one", () => {
    assert.equal(referenciaElegida(s, null).anio, 2025);
    assert.equal(referenciaElegida(s, 2024).anio, 2024);
    assert.equal(referenciaElegida(s, 1999).anio, 2025);
  });
  it("is hidden without references or without the block", () => {
    assert.equal(haySalud({ salud: null } as ResultadoEjecucion), false);
    assert.equal(haySalud({} as ResultadoEjecucion), false);
    assert.equal(haySalud({ salud: salud([]) } as ResultadoEjecucion), false);
    assert.equal(haySalud({ salud: s } as ResultadoEjecucion), true);
  });
});

describe("tiles", () => {
  const t = tarjetas(ref(2025, [100, 200, 300], [100, 250, 400]), ANIOS);
  it("has the four tiles of the last year, base to scenario with the difference", () => {
    assert.deepEqual(t.map((x) => x.etiqueta), ["Resultado 2028", "Ingresos totales 2028", "Costos totales 2028", "Depende del Estado 2028"]);
    assert.equal(t[0].valor, "400 M$");
    assert.match(t[0].detalle, /^Base 300 M\$ · Diferencia \+100 M\$$/);
  });
  it("shows what depends on the State as a share of the income and says when nothing changes", () => {
    assert.equal(t[3].valor, "31,1 %");   // 4100 / 13200
    assert.equal(t[3].detalle, "Gratuidad, AFD y FBD · Base 31,1 % · Sin cambio");
    assert.ok(t[3].ayuda);
  });
  it("shows the change in percentage points when the share moves", () => {
    const r = ref(2025, [0, 0, 0], [0, 0, 0]);
    r.escenario = { ...r.escenario, estado: [4000 * M, 4000 * M, 4660 * M] };
    assert.match(tarjetas(r, ANIOS)[3].detalle, /Diferencia \+4,2 pp$/);
  });
});

describe("table", () => {
  const s = salud([ref(2025, [100, 200, 300], [100, 250, 400])]);
  const t = tablaSalud(s, s.referencias[0], ANIOS);
  it("labels the planilla rows and lists every projected year with its range", () => {
    assert.deepEqual(t.columnas, ["Año", "Aranceles", "AFD", "FBD", "Postgrado y otros", "Ingresos", "Costos", "Resultado base", "Resultado escenario", "Rango"]);
    assert.equal(t.filas.length, 2 + 3);
    assert.equal(t.filas[0][0], "2024 (planilla)");
    assert.equal(t.filas[0][7], "400");
    assert.equal(t.filas[0][9], "—");
    assert.deepEqual(t.filas[4].slice(0, 1).concat(t.filas[4].slice(7)), ["2028", "300", "400", "300 a 480"]);
    assert.ok(t.filas.every((f) => f.length === t.columnas.length));
  });
});

describe("chart", () => {
  const s = salud([ref(2025, [100, 200, 300], [100, 250, 400])]);
  const o = opcionSalud(s.historia, s.referencias[0], ANIOS) as { xAxis: { data: string[] }; series: { name: string; data: (number | null)[]; lineStyle?: { type?: string }; markLine?: { data: { yAxis: number }[] } }[] };
  it("draws the planilla as actual, the base dashed, the scenario solid with its band, and marks the zero", () => {
    assert.deepEqual(o.xAxis.data, ["2024", "2025", "2026", "2027", "2028"]);
    const por = (n: string) => o.series.find((x) => x.name === n)!;
    assert.deepEqual(por(TX.grafico.planilla).data, [400, 400, null, null, null]);
    assert.equal(por(TX.grafico.base).lineStyle?.type, "dashed");
    assert.deepEqual(por(TX.grafico.escenario).data, [null, null, 100, 250, 400]);
    assert.equal(por(TX.grafico.escenario).lineStyle?.type, "solid");
    assert.deepEqual(por(TX.grafico.escenario).markLine?.data, [{ yAxis: 0 }]);
    assert.deepEqual(por(TX.grafico.banda).data, [null, null, 180, 180, 180]);
    assert.deepEqual(por(`${TX.grafico.banda} (suelo)`).data, [null, null, 0, 150, 300]);
  });
  it("stacks the band over a negative floor (the default strategy only stacks values of the same sign)", () => {
    for (const n of [TX.grafico.banda, `${TX.grafico.banda} (suelo)`]) assert.equal((o.series.find((x) => x.name === n) as { stackStrategy?: string }).stackStrategy, "all");
  });
});

describe("texts", () => {
  it("keeps the section title and the reading notes the spec asks for", () => {
    assert.equal(TX.titulo, "Salud financiera de la UCN");
    assert.equal(TX.referencia.etiqueta, "Año de referencia");
    assert.match(TX.leerlo.items.join(" "), /sin inflación/);
    assert.match(TX.leerlo.items.join(" "), /no responden a la matrícula/);
    assert.match(TX.leerlo.items.join(" "), /Análisis de Ingresos y Costos/);
    assert.match(TX.leerlo.items.join(" "), /inversiones, deuda ni otros fondos/);
  });
});

describe("note about the sheet and the estimate", () => {
  it("says where the sheet figures end, where the estimate starts and why the lines do not join", () => {
    assert.equal(notaEstimacion(historia, ANIOS, ref(2025, [0, 0, 1], [0, 0, 1])),
      "Hasta 2025 son cifras de la planilla; desde 2026 es una estimación con los montos de 2025 y la matrícula proyectada. Por eso las líneas no se unen.");
  });
  it("is null without sheet years, and when the projection starts inside the sheet years (the lines would touch)", () => {
    assert.equal(notaEstimacion([], ANIOS, ref(2025, [0, 0, 1], [0, 0, 1])), null);
    assert.equal(notaEstimacion(historia, [2025, 2026], ref(2025, [0, 1], [0, 1])), null);
    assert.equal(notaEstimacion(historia, [], ref(2025, [0, 1], [0, 1])), null);
  });
  it("the chart legend leaves room by width, like the other charts", () => {
    const s = salud([ref(2025, [100, 200, 300], [100, 250, 400])]);
    const [angosto, ancho] = [opcionSalud(s.historia, s.referencias[0], ANIOS, 290) as { grid: { top: number } }, opcionSalud(s.historia, s.referencias[0], ANIOS, 1100) as { grid: { top: number } }];
    assert.ok(angosto.grid.top >= ancho.grid.top);
  });
});

// D155: «Ingresos y costos por año» (invented round figures only).
const conIngresos = (base: number[], esc: number[]): ReferenciaSalud => {
  const r = ref(2025, [100, 200, 300], [100, 200, 300]);
  const ing = (v: number[]) => v.map((x) => x * M);
  return { ...r, base: { ...r.base, ingresos: ing(base) }, escenario: { ...r.escenario, ingresos: ing(esc) } };
};

describe("income and costs: does it differ", () => {
  it("is false when base and scenario have the same income and costs", () => {
    assert.equal(hayDiferenciaIngresosCostos(ref(2025, [100, 200, 300], [100, 200, 300]), ANIOS), false);
  });
  it("is true when the costs differ in some year", () => {
    assert.equal(hayDiferenciaIngresosCostos(ref(2025, [100, 200, 300], [100, 250, 300]), ANIOS), true);
  });
  it("is true when the income differs in some year", () => {
    assert.equal(hayDiferenciaIngresosCostos(conIngresos([13000, 13100, 13200], [13000, 13100, 13500]), ANIOS), true);
  });
  it("ignores differences below one decimal of M$", () => {
    const r = ref(2025, [100, 200, 300], [100, 200, 300]);
    r.escenario = { ...r.escenario, ingresos: r.escenario.ingresos.map((v) => v + 0.04 * M) };
    assert.equal(hayDiferenciaIngresosCostos(r, ANIOS), false);
  });
});

describe("income and costs: reading sentence", () => {
  it("compares the first and the last projected year with the scenario figures", () => {
    assert.equal(
      fraseIngresosCostos(ref(2025, [100, 200, 300], [100, 250, 400]), ANIOS),
      "Con su escenario, en 2026 los ingresos serían 13.000 M$ y los costos 12.900 M$; en 2028, 13.200 M$ y 12.800 M$. La distancia entre las dos líneas es el resultado.",
    );
  });
  it("says «En la base» when nothing changes", () => {
    assert.match(fraseIngresosCostos(ref(2025, [100, 200, 300], [100, 200, 300]), ANIOS), /^En la base, en 2026 los ingresos serían 13\.000 M\$/);
  });
  it("gives a single year without repeating it", () => {
    assert.equal(
      fraseIngresosCostos(ref(2025, [100, 200, 300], [150, 250, 400]), [2026]),
      "Con su escenario, en 2026 los ingresos serían 13.000 M$ y los costos 12.850 M$. La distancia entre las dos líneas es el resultado.",
    );
  });
});

describe("income and costs: table", () => {
  const s = salud([ref(2025, [100, 200, 300], [100, 250, 400])]);
  const t = tablaIngresosCostos(s, s.referencias[0], ANIOS);
  it("has the six columns the spec asks for", () => {
    assert.deepEqual(t.columnas, ["Año", "Ingresos base", "Ingresos escenario", "Costos base", "Costos escenario", "Resultado escenario"]);
    assert.ok(t.filas.every((f) => f.length === t.columnas.length));
  });
  it("puts the planilla years in the scenario columns with a dash in the base ones", () => {
    assert.deepEqual(t.filas[0], ["2024 (planilla)", "—", "11.400", "—", "11.000", "400"]);
  });
  it("lists every projected year with base and scenario", () => {
    assert.equal(t.filas.length, 2 + 3);
    assert.deepEqual(t.filas[4], ["2028", "13.200", "13.200", "12.900", "12.800", "400"]);
  });
});

describe("income and costs: chart", () => {
  type Serie = { name: string; data: (number | null)[]; smooth?: boolean; lineStyle?: { type?: string; color?: string; width?: number } };
  type Opc = { xAxis: { data: string[] }; yAxis: { scale?: boolean }; legend: { data: { name: string }[] }; series: Serie[]; tooltip: { formatter: (p: { dataIndex: number }[]) => string }; grid: { top: number } };
  const s = salud([ref(2025, [100, 200, 300], [100, 250, 400])]);
  const o = opcionIngresosCostos(s.historia, s.referencias[0], ANIOS) as unknown as Opc;
  const T = TX.grafico.ingresosCostos;
  it("uses the planilla years and then the projected ones on the x axis, with one y axis that does not start at zero", () => {
    assert.deepEqual(o.xAxis.data, ["2024", "2025", "2026", "2027", "2028"]);
    assert.equal(o.yAxis.scale, true);
  });
  it("draws the planilla and the scenario as separate solid series of the same colour, never joined", () => {
    const ingresos = o.series.filter((x) => x.name === T.ingresos && x.lineStyle?.type === "solid");
    assert.equal(ingresos.length, 2);
    assert.deepEqual(ingresos[0].data, [11400, 11400, null, null, null]);
    assert.deepEqual(ingresos[1].data, [null, null, 13000, 13100, 13200]);
    assert.equal(ingresos[0].lineStyle?.color, ingresos[1].lineStyle?.color);
  });
  it("uses a different colour for the costs", () => {
    const [i, c] = [T.ingresos, T.costos].map((n) => o.series.find((x) => x.name === n)!.lineStyle?.color);
    assert.notEqual(i, c);
  });
  it("draws the base dashed and thinner when it differs, and names it in the legend", () => {
    const base = o.series.filter((x) => x.name === T.base);
    assert.equal(base.length, 2);
    assert.ok(base.every((b) => b.lineStyle?.type === "dashed" && (b.lineStyle?.width ?? 9) < 2.5));
    assert.deepEqual(o.legend.data.map((l) => l.name), [T.ingresos, T.costos, T.base]);
  });
  it("never smooths a line", () => {
    assert.ok(o.series.every((x) => x.smooth === false));
  });
  it("leaves the base out when it does not differ from the scenario", () => {
    const igual = salud([ref(2025, [100, 200, 300], [100, 200, 300])]);
    const p = opcionIngresosCostos(igual.historia, igual.referencias[0], ANIOS) as unknown as Opc;
    assert.equal(p.series.some((x) => x.name === T.base), false);
    assert.deepEqual(p.legend.data.map((l) => l.name), [T.ingresos, T.costos]);
  });
  it("the tooltip gives income, costs and result, with the base values when they differ", () => {
    const t = o.tooltip.formatter([{ dataIndex: 4 }]);
    assert.match(t, /2028/);
    assert.match(t, /13\.200 M\$/);
    assert.match(t, /12\.800 M\$/);
    assert.match(t, /400 M\$/);
    assert.match(t, /12\.900 M\$/);
    const sinBase = (opcionIngresosCostos(historia, ref(2025, [100, 200, 300], [100, 200, 300]), ANIOS) as unknown as Opc).tooltip.formatter([{ dataIndex: 4 }]);
    assert.doesNotMatch(sinBase, /base/i);
  });
  it("the legend leaves room by width", () => {
    const [angosto, ancho] = [opcionIngresosCostos(s.historia, s.referencias[0], ANIOS, 290) as unknown as Opc, opcionIngresosCostos(s.historia, s.referencias[0], ANIOS, 1100) as unknown as Opc];
    assert.ok(angosto.grid.top >= ancho.grid.top);
  });
});
