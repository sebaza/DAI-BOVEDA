// Pruebas de «Qué cambia con el escenario» (D153): el cambio por año de cada paso de la cadena frente a la base, el efecto de cada variable sobre el resultado de la
// UCN, las frases, las tablas y las opciones de los dos gráficos. Solo cifras sintéticas (nunca cifras reales de la UCN).
import assert from "node:assert/strict";
import { describe, it } from "node:test";

import type { ContribucionVariable, LadoSalud, ReferenciaSalud, ResultadoCampus, ResultadoEjecucion, UnidadCampus } from "../quantum";
import { cadena } from "../quantumCadena";
import { COLOR_PASO, altoAportes, altoAportesPar, altoGrafico, opcionAportes, opcionVariacion } from "../quantumGraficos";
import { aportesResultado, fraseAportes, fraseVariacion, notaSinEfecto, tablaAportesResultado, tablaVariacion, variacionAnual, type AportesResultado, type Variacion } from "../quantumVariacion";
import { QUANTUM_TEXTOS } from "../quantumTextos";

const M = 1e6;
const m = (...v: number[]): number[] => v.map((x) => x * M);
const ANIOS = [2026, 2027];

function unidad(sede: string, facultad: string, o: { ib: number[]; ie: number[]; cb: number[]; ce: number[]; vb?: number[]; ve?: number[] }): UnidadCampus {
  return {
    sede, facultad, matricula_base: [100, 100], matricula_escenario: [100, 100], ingreso_base: o.ib, ingreso_escenario: o.ie, costo_base: o.cb, costo_escenario: o.ce,
    investigacion_base: o.vb ?? m(10, 10), investigacion_escenario: o.ve ?? m(10, 10), carreras: [],
  };
}
const campusDe = (unidades: UnidadCampus[]): ResultadoCampus => ({ unidades, costos: { version_costos: "c", anio_base: 2024, anio_costos: 2024, carreras_sin_datos: [] } });
const UNIDADES = (investigacionEscenario = m(100, 100)): UnidadCampus[] => [
  unidad("Antofagasta", "Facultad de Humanidades", { ib: m(1000, 1100), ie: m(1000, 1200), cb: m(600, 650), ce: m(600, 700), vb: m(100, 100), ve: investigacionEscenario }),
  unidad("Coquimbo", "Facultad de Humanidades", { ib: m(200, 200), ie: m(200, 220), cb: m(150, 150), ce: m(150, 160) }),
  unidad("", "Facultad Nueva", { ib: m(300, 300), ie: m(300, 300), cb: m(250, 260), ce: m(250, 260), vb: m(20, 20), ve: m(20, 20) }),
];
// Una universidad donde el escenario no mueve nada en las unidades: solo puede cambiar lo que venga de la referencia.
const CAMPUS_IGUAL = campusDe([unidad("Antofagasta", "Facultad A", { ib: m(1000, 1000), ie: m(1000, 1000), cb: m(600, 600), ce: m(600, 600) })]);
const lado = (arancel: number[], costos: number[], afd = m(2000, 2000), fbd = m(500, 500), post = 1500 * M): LadoSalud => {
  const ingresos = arancel.map((a, i) => a + afd[i] + fbd[i] + post);
  const resultado = ingresos.map((x, i) => x - costos[i]);
  return { arancel, afd, fbd, ingresos, costos, resultado, resultado_p5: resultado.map((v) => v - 50 * M), resultado_p95: resultado.map((v) => v + 50 * M), estado: m(4000, 4000) };
};
const REF = (anio = 2025): ReferenciaSalud => ({
  anio, matricula: 1000, postgrado_otros: 1500 * M,
  base: lado(m(1700, 1750), m(4000, 4100)), escenario: lado(m(1700, 1900), m(4000, 4150), m(2000, 2100), m(500, 450)),
});
const REF_IGUAL = (): ReferenciaSalud => ({ ...REF(), escenario: REF().base });
const CAMPUS = campusDe(UNIDADES());
const R = (ref: ReferenciaSalud[] = [REF(2024), REF(2025)], contribuciones: ContribucionVariable[] = []) =>
  ({ campus: CAMPUS, salud: { historia: [], referencias: ref, nota: "" }, contribuciones }) as unknown as Pick<ResultadoEjecucion, "campus" | "salud" | "contribuciones">;
const contrib = (tipo: string, resultado: number[], porReferencia?: number[][]): ContribucionVariable => ({
  tipo, matricula: [0, 0], ingresos: [0, 0], egresos: [0, 0], salidas: [0, 0], resultado, resultado_por_referencia: porReferencia ?? null,
});
const suma = (xs: number[]): number => xs.reduce((a, b) => a + b, 0);
const ids = (v: Variacion): string[] => v.series.map((s) => s.id);

describe("cambio por año frente a la base", () => {
  it("lista el ingreso y cada paso que cambia, y las series suman el cambio neto en cada año", () => {
    const v = variacionAnual(R(), REF(2025), ANIOS, false)!;
    assert.deepEqual(ids(v), ["ingreso", "costo", "ajuste", "afd", "fbd", "centrales"]);
    assert.deepEqual(v.anios, ANIOS);
    v.anios.forEach((_, i) => assert.ok(Math.abs(suma(v.series.map((s) => s.valores[i])) - v.neto[i]) < 1e-3, `año ${i}`));
    assert.equal(v.neto[0], 0);
    assert.equal(v.neto[1], 150 * M);
    assert.equal(v.hayCambio, true);
  });
  it("da el cambio de cada paso en pesos con el signo de su efecto: un costo mayor es negativo", () => {
    const v = variacionAnual(R(), REF(2025), ANIOS, false)!;
    const de = (id: string) => v.series.find((s) => s.id === id)!.valores;
    assert.equal(de("ingreso")[1], 120 * M);
    assert.equal(de("costo")[1], -60 * M);
    assert.equal(de("afd")[1], 100 * M);
    assert.equal(de("fbd")[1], -50 * M);
    assert.equal(de("costo")[0], 0);
  });
  it("descarta las series iguales en todos los años (el postgrado y lo que no se mueve) y los márgenes, que no son pasos que cambian", () => {
    const v = variacionAnual(R(), REF(2025), ANIOS, false)!;
    for (const fuera of ["postgrado", "margen", "resultado"]) assert.ok(!ids(v).includes(fuera), fuera);
    const soloAfd = variacionAnual({ ...R(), campus: CAMPUS_IGUAL }, { ...REF(), escenario: lado(m(1700, 1750), m(4000, 4100), m(2000, 2100), m(500, 500)) }, ANIOS, false)!;
    assert.deepEqual(ids(soloAfd), ["afd"]);
  });
  it("con la investigación aparte usa el costo sin investigación y deja la investigación solo si cambia", () => {
    const igual = variacionAnual(R(), REF(2025), ANIOS, true)!;
    assert.ok(ids(igual).includes("costoSin") && !ids(igual).includes("costo") && !ids(igual).includes("investigacion"));
    const cambia = variacionAnual({ ...R(), campus: campusDe(UNIDADES(m(100, 120))) }, REF(2025), ANIOS, true)!;
    assert.ok(ids(cambia).includes("investigacion"));
    assert.equal(cambia.series.find((s) => s.id === "investigacion")!.valores[1], -20 * M);
    assert.ok(Math.abs(suma(cambia.series.map((s) => s.valores[1])) - cambia.neto[1]) < 1e-3);
    assert.equal(cambia.aparte, true);
  });
  it("es null si falta algún año, el campus, los costos o la referencia: nunca un cambio parcial", () => {
    assert.equal(variacionAnual(R(), REF(2025), [2026, 2027, 2028], false), null);
    assert.equal(variacionAnual({ ...R(), campus: undefined }, REF(2025), ANIOS, false), null);
    assert.equal(variacionAnual(R(), undefined as unknown as ReferenciaSalud, ANIOS, false), null);
    assert.equal(variacionAnual(R(), REF(2025), [], false), null);
  });
  it("sin diferencias no hay series ni cambio", () => {
    const v = variacionAnual({ ...R(), campus: CAMPUS_IGUAL }, REF_IGUAL(), ANIOS, false);
    assert.equal(v!.hayCambio, false);
    assert.deepEqual(v!.series, []);
    assert.deepEqual(v!.neto, [0, 0]);
  });
  it("su cambio neto es el de la cadena de cada año", () => {
    const v = variacionAnual(R(), REF(2025), ANIOS, false)!;
    ANIOS.forEach((_, i) => {
      const c = cadena(R(), REF(2025), i, false)!;
      assert.equal(v.neto[i], c.resultado.escenario - c.resultado.base);
    });
  });
});

describe("efecto de cada variable sobre el resultado", () => {
  const TODAS = [
    contrib("afd", m(0, 100), [m(0, 80), m(0, 100)]), contrib("fbd", m(0, -50), [m(0, -40), m(0, -50)]),
    contrib("arancel", m(0, 60), [m(0, 55), m(0, 60)]), contrib("planta_academica", m(0, 0.02), [m(0, 0.01), m(0, 0.02)]),
  ];
  it("usa el efecto del año de referencia elegido y ordena por tamaño, de mayor a menor", () => {
    const a = aportesResultado(R(undefined, TODAS), REF(2025), 1)!;
    assert.deepEqual(a.variables.map((x) => x.nombre), ["Aporte Fiscal Directo (AFD)", "Arancel", "Fondo Basal por Desempeño (FBD)"]);
    assert.deepEqual(a.variables.map((x) => x.valor), [100 * M, 60 * M, -50 * M]);
    const otra = aportesResultado(R(undefined, TODAS), REF(2024), 1)!;
    assert.deepEqual(otra.variables.map((x) => x.valor), [80 * M, 55 * M, -40 * M]);
  });
  it("calcula el efecto de combinarlas como el total menos la suma de las partes", () => {
    const a = aportesResultado(R(undefined, TODAS), REF(2025), 1)!;
    assert.equal(a.total, 150 * M);
    assert.ok(Math.abs(a.combinacion! - (150 * M - (100 + 60 - 50 + 0.02) * M)) < 1e-3);
    assert.ok(Math.abs(suma(a.variables.map((x) => x.valor)) + a.combinacion! - a.total) < 0.05 * M);
  });
  it("no muestra la combinación si redondea a cero a una decimal de M$", () => {
    const exactas = [contrib("afd", m(0, 100), [m(0, 100), m(0, 100)]), contrib("fbd", m(0, 50), [m(0, 50), m(0, 50)])];
    const a = aportesResultado(R(undefined, exactas), REF(2025), 1)!;
    assert.equal(a.combinacion, null);
  });
  it("nombra aparte las variables que redondean a cero y no las dibuja", () => {
    const a = aportesResultado(R(undefined, TODAS), REF(2025), 1)!;
    assert.deepEqual(a.sinEfecto, ["Planta académica"]);
    assert.equal(notaSinEfecto(a, 2027), "No cambian el resultado en 2027: Planta académica.");
    assert.equal(notaSinEfecto({ ...a, sinEfecto: [] }, 2027), null);
  });
  it("su total es el cambio neto del cambio por año del mismo año", () => {
    const v = variacionAnual(R(), REF(2025), ANIOS, false)!;
    ANIOS.forEach((_, i) => assert.equal(aportesResultado(R(undefined, TODAS), REF(2025), i)!.total, v.neto[i]));
  });
  it("con un año de referencia que no es el último exige el efecto por referencia: nunca mezcla años", () => {
    const sinPorReferencia = [contrib("afd", m(0, 100)), contrib("fbd", m(0, -50))];
    assert.equal(aportesResultado(R(undefined, sinPorReferencia), REF(2024), 1), null);
    assert.ok(aportesResultado(R(undefined, sinPorReferencia), REF(2025), 1) !== null);
    const mezcla = [contrib("afd", m(0, 100), [m(0, 80), m(0, 100)]), contrib("fbd", m(0, -50))];
    assert.equal(aportesResultado(R(undefined, mezcla), REF(2024), 1), null);
  });
  it("es null sin aportes, sin salud, con una referencia ajena o con un año que falta", () => {
    assert.equal(aportesResultado(R(undefined, []), REF(2025), 1), null);
    assert.equal(aportesResultado({ ...R(undefined, TODAS), contribuciones: undefined }, REF(2025), 1), null);
    assert.equal(aportesResultado({ ...R(undefined, TODAS), salud: null }, REF(2025), 1), null);
    assert.equal(aportesResultado(R(undefined, TODAS), REF(1999), 1), null);
    assert.equal(aportesResultado(R(undefined, TODAS), REF(2025), 7), null);
  });
  it("sin ningún efecto visible lo dice: no hay barras que dibujar", () => {
    const quietas = [contrib("afd", m(0, 0), [m(0, 0), m(0, 0)]), contrib("fbd", m(0, 0), [m(0, 0), m(0, 0)])];
    const a = aportesResultado(R(undefined, quietas), REF_IGUAL(), 1)!;
    assert.equal(a.hayEfecto, false);
    assert.deepEqual(a.variables, []);
    assert.deepEqual(a.sinEfecto, ["Aporte Fiscal Directo (AFD)", "Fondo Basal por Desempeño (FBD)"]);
  });
});

describe("frases de «Qué cambia con el escenario»", () => {
  const V = (neto: number[], series = [{ id: "afd" as const, valores: neto }]): Variacion => ({ anios: [2026, 2027, 2028], series, neto: neto.map((x) => x * M), hayCambio: true, aparte: false });
  it("dice dónde parte la diferencia y a dónde llega cuando crece", () => {
    assert.equal(fraseVariacion(V([0, 120, 410])), "La diferencia del resultado de la UCN con la base parte en +120 M$ en 2027 y llega a +410 M$ en 2028.");
    assert.equal(fraseVariacion(V([0, -100, -300])), "La diferencia del resultado de la UCN con la base parte en −100 M$ en 2027 y llega a −300 M$ en 2028.");
  });
  it("no dice que crece si se achica, si se mantiene o si cambia de signo", () => {
    assert.equal(fraseVariacion(V([0, 400, 150])), "La diferencia del resultado de la UCN con la base es de +400 M$ en 2027 y se reduce a +150 M$ en 2028.");
    assert.equal(fraseVariacion(V([0, 100, 100])), "La diferencia del resultado de la UCN con la base es de +100 M$ desde 2027 hasta 2028.");
    assert.equal(fraseVariacion(V([0, 100, -50])), "La diferencia del resultado de la UCN con la base va de +100 M$ en 2027 a −50 M$ en 2028.");
  });
  it("maneja un solo año con cambio y los años sin cambio al final", () => {
    const uno: Variacion = { anios: [2026], series: [{ id: "afd", valores: [5 * M] }], neto: [5 * M], hayCambio: true, aparte: false };
    assert.equal(fraseVariacion(uno), "La diferencia del resultado de la UCN con la base es de +5 M$ en 2026.");
    assert.equal(fraseVariacion(V([0, 0, 90])), "La diferencia del resultado de la UCN con la base es de +90 M$ en 2028.");
  });
  it("sin cambio no hay frase, y si los pasos se compensan lo dice", () => {
    assert.equal(fraseVariacion({ ...V([0, 0, 0]), series: [], hayCambio: false }), null);
    const compensa = V([0, 0, 0], [{ id: "afd", valores: [0, 60, 80] }, { id: "fbd", valores: [0, -60, -80] }] as never);
    assert.match(fraseVariacion(compensa)!, /se compensan y el resultado de la UCN no cambia/);
  });
  it("la frase del año dice cuánto sube o baja el resultado y qué variable suma más y cuál resta más", () => {
    const a = aportesResultado(R(undefined, [contrib("afd", m(0, 100), [m(0, 100), m(0, 100)]), contrib("fbd", m(0, -50), [m(0, -50), m(0, -50)]), contrib("arancel", m(0, 60), [m(0, 60), m(0, 60)])]), REF(2025), 1)!;
    assert.equal(fraseAportes(a, 2027), "En 2027 el resultado de la UCN sube 150 M$ frente a la base. Lo que más suma es Aporte Fiscal Directo (AFD) (+100 M$) y lo que más resta es Fondo Basal por Desempeño (FBD) (−50 M$).");
  });
  it("tiene variantes con un solo signo, con un resultado que baja y con efectos que se compensan", () => {
    const base = { sinEfecto: [], combinacion: null, hayEfecto: true };
    const soloSuma: AportesResultado = { ...base, variables: [{ tipo: "afd", nombre: "AFD", valor: 80 * M }], total: 80 * M };
    assert.equal(fraseAportes(soloSuma, 2027), "En 2027 el resultado de la UCN sube 80 M$ frente a la base. Lo que más suma es AFD (+80 M$).");
    const soloResta: AportesResultado = { ...base, variables: [{ tipo: "fbd", nombre: "FBD", valor: -30 * M }], total: -30 * M };
    assert.equal(fraseAportes(soloResta, 2027), "En 2027 el resultado de la UCN baja 30 M$ frente a la base. Lo que más resta es FBD (−30 M$).");
    const compensa: AportesResultado = { ...base, variables: [{ tipo: "afd", nombre: "AFD", valor: 80 * M }, { tipo: "fbd", nombre: "FBD", valor: -80 * M }], total: 0 };
    assert.match(fraseAportes(compensa, 2027), /no cambia frente a la base: lo que unas variables suman, otras lo restan/);
    const nada: AportesResultado = { ...base, variables: [], total: 0, hayEfecto: false };
    assert.match(fraseAportes(nada, 2027), /En 2027 el resultado de la UCN no cambia frente a la base\. Elija otro año/);
  });
  it("no usa palabras de uso interno ni el guion largo como puntuación", () => {
    const todo = JSON.stringify(QUANTUM_TEXTOS.finanzas.variacion);
    assert.doesNotMatch(todo, /curacion|forzar|dev-login|accounts\.google\.com| — /i);
  });
});

describe("tablas de datos de los dos gráficos", () => {
  it("el cambio por año tiene una fila por año, una columna por serie y el cambio neto", () => {
    const v = variacionAnual(R(), REF(2025), ANIOS, false)!;
    const t = tablaVariacion(v);
    assert.deepEqual(t.columnas, ["Año", "Ingreso por arancel", "Costo directo", "Ajuste del arancel", "AFD", "FBD", "Costos centrales y comunes", "Cambio neto (M$)"]);
    assert.deepEqual(t.filas[0], ["2026", "0", "0", "0", "0", "0", "0", "0"]);
    assert.deepEqual(t.filas[1], ["2027", "+120", "−60", "+30", "+100", "−50", "+10", "+150"]);
  });
  it("el efecto por variable lista las variables, la combinación y el total", () => {
    const a = aportesResultado(R(undefined, [contrib("afd", m(0, 100), [m(0, 100), m(0, 100)]), contrib("fbd", m(0, -50), [m(0, -50), m(0, -50)])]), REF(2025), 1)!;
    const t = tablaAportesResultado(a);
    assert.deepEqual(t.columnas, ["Variable", "Efecto en el resultado (M$)"]);
    assert.deepEqual(t.filas, [["Aporte Fiscal Directo (AFD)", "+100"], ["Fondo Basal por Desempeño (FBD)", "−50"], ["Efecto de combinarlas", "+100"], ["Total", "+150"]]);
  });
});

describe("opción del gráfico «Cambio por año»", () => {
  type S = { name: string; type: string; stack?: string; data: number[]; itemStyle?: { color?: string }; markLine?: unknown };
  const v = variacionAnual(R(), REF(2025), ANIOS, false)!;
  const op = () => opcionVariacion(v, 2027) as { xAxis: { data: string[] }; series: S[]; legend: { data: { name: string }[] }; tooltip: { formatter: (p: unknown) => string }; grid: { top: number } };
  it("dibuja una barra apilada por serie y una línea para el cambio neto, en M$", () => {
    const o = op();
    const barras = o.series.filter((s) => s.type === "bar");
    assert.equal(barras.length, 6);
    assert.equal(new Set(barras.map((s) => s.stack)).size, 1);
    assert.deepEqual(o.xAxis.data, ["2026", "2027"]);
    assert.deepEqual(barras[0].data, [0, 120]);
    const linea = o.series.find((s) => s.type === "line")!;
    assert.deepEqual(linea.data, [0, 150]);
    assert.equal(linea.name, "Cambio neto del resultado");
  });
  it("el color sigue al paso, no a su posición, y se repite igual aunque falten otros pasos", () => {
    const barras = op().series.filter((s) => s.type === "bar");
    barras.forEach((s, k) => assert.equal(s.itemStyle?.color, COLOR_PASO[v.series[k].id]));
    const solo = variacionAnual({ ...R(), campus: CAMPUS_IGUAL }, { ...REF(), escenario: lado(m(1700, 1750), m(4000, 4100), m(2000, 2100), m(500, 500)) }, ANIOS, false)!;
    const o = opcionVariacion(solo, 2027) as { series: S[] };
    assert.equal(o.series.find((s) => s.type === "bar")!.itemStyle?.color, COLOR_PASO.afd);
    assert.equal(new Set(Object.values(COLOR_PASO).filter((c, k, t) => t.indexOf(c) === k)).size >= 7, true);
  });
  it("marca la línea del cero y agranda solo el punto del año elegido", () => {
    const linea = op().series.find((s) => s.type === "line")!;
    assert.ok(linea.markLine);
    const tam = (linea as unknown as { symbolSize: (x: unknown, p: { dataIndex: number }) => number }).symbolSize;
    assert.ok(tam(0, { dataIndex: 1 }) > tam(0, { dataIndex: 0 }));
  });
  it("la leyenda nombra cada serie y el cambio neto, y deja espacio arriba según las filas", () => {
    const o = op();
    assert.deepEqual(o.legend.data.map((x) => x.name), ["Ingreso por arancel", "Costo directo", "Ajuste del arancel", "AFD", "FBD", "Costos centrales y comunes", "Cambio neto del resultado"]);
    // En 390 px la leyenda ocupa varias filas y el área de dibujo empieza debajo; en escritorio reserva menos, sin dejar espacio vacío.
    const [angosto, ancho] = [opcionVariacion(v, 2027, 290) as { grid: { top: number } }, opcionVariacion(v, 2027, 1200) as { grid: { top: number } }];
    assert.ok(angosto.grid.top >= 12 + 4 * 22);
    assert.ok(ancho.grid.top < angosto.grid.top);
    assert.ok(altoGrafico(angosto, 230) > altoGrafico(ancho, 230));
  });
  it("el mensaje emergente lista cada serie con su signo y el cambio neto", () => {
    const texto = op().tooltip.formatter([{ dataIndex: 1, axisValueLabel: "2027" }]);
    for (const parte of ["2027", "Ingreso por arancel", "+120 M$", "Costo directo", "−60 M$", "Cambio neto del resultado", "+150 M$"]) assert.ok(texto.includes(parte), parte);
  });
});

describe("opción del gráfico «Qué variable mueve el resultado»", () => {
  type D = { value: number; label: { position: string; formatter: string }; itemStyle: { color: string; opacity: number } };
  const a = aportesResultado(R(undefined, [contrib("afd", m(0, 100), [m(0, 100), m(0, 100)]), contrib("fbd", m(0, -50), [m(0, -50), m(0, -50)])]), REF(2025), 1)!;
  const op = (x: AportesResultado = a) => opcionAportes(x) as { yAxis: { data: string[]; inverse: boolean }; xAxis: { min: number; max: number }; series: { data: D[] }[]; grid: { left: number; right: number } };
  it("dibuja una fila por variable, la combinación y el total, de arriba abajo", () => {
    const o = op();
    assert.equal(o.yAxis.inverse, true);
    assert.deepEqual(o.yAxis.data, ["Aporte Fiscal Directo (AFD)", "Fondo Basal por Desempeño (FBD)", "Efecto de combinarlas", "Total"]);
    assert.deepEqual(o.series[0].data.map((d) => d.value), [100, -50, 100, 150]);
  });
  it("pone el monto firmado siempre a la derecha, también en las barras negativas: a la izquierda chocaría con los nombres en 390 px", () => {
    const d = op().series[0].data;
    assert.deepEqual(d.map((x) => x.label.position), ["right", "right", "right", "right"]);
    assert.deepEqual(d.map((x) => x.label.formatter), ["+100", "−50", "+100", "+150"]);
  });
  it("el eje va de la barra más baja a la más alta y deja a la derecha un margen fijo en px para los montos", () => {
    const o = op();
    assert.deepEqual([o.xAxis.min, o.xAxis.max], [-50, 150]);
    assert.ok(o.grid.right >= 60);
    const soloPositivos = op({ ...a, variables: [a.variables[0]], combinacion: null, total: 100 * M });
    assert.equal(soloPositivos.xAxis.min, 0);
    const soloNegativos = op({ ...a, variables: [a.variables[1]], combinacion: null, total: -50 * M });
    assert.deepEqual([soloNegativos.xAxis.min, soloNegativos.xAxis.max], [-50, 0]);
  });
  it("colorea por signo, con el total más intenso que las variables", () => {
    const d = op().series[0].data;
    assert.notEqual(d[0].itemStyle.color, d[1].itemStyle.color);
    assert.equal(d[0].itemStyle.color, d[3].itemStyle.color);
    assert.ok(d[3].itemStyle.opacity > d[0].itemStyle.opacity);
  });
  it("el alto crece con las filas", () => {
    assert.ok(altoAportes(8) > altoAportes(3));
    // D155: lado a lado no queda más bajo que el gráfico de al lado; apilado en una pantalla angosta, el suyo.
    assert.equal(altoAportesPar(2, 490), 310);
    assert.equal(altoAportesPar(2, 310), altoAportes(2));
    assert.equal(altoAportesPar(12, 490), altoAportes(12));
  });
});
