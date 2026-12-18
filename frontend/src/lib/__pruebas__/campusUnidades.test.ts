// Tests of the pure helpers of the «Campus» view: unit -> building table, values per year, one height scale for everything, colour by change.
import assert from "node:assert/strict";
import { describe, it } from "node:test";

import {
  ALTO_MAXIMO, BANDA_NEUTRA, COLOR_BAJA, COLOR_COSTO, COLOR_INGRESO, COLOR_INVESTIGACION, COLOR_NEUTRO, COLOR_SUBE, SEDES_CAMPUS, UBICACIONES, UBICACIONES_UNIDADES, altoColumna, carrerasSinCosto, claveUnidad, colorCambio, filasCampus,
  conPlanta, marcasDeSede, margenEn, maximoEscala, nombreCorto, ordenarPorMargen, tieneCostos, tieneIngresos, tieneInvestigacion, totalDocentes, totalMargen, totalSede, ubicacionDe, valorEn,
} from "../campusUnidades";
import type { DocentesCampus, FilaDocentes, ResultadoCampus, UnidadCampus } from "../quantum";

const unidad = (sede: string, facultad: string, base: number[], escenario: number[], ingresos: [number[], number[]] | null = null): UnidadCampus => ({
  sede, facultad, matricula_base: base, matricula_escenario: escenario, ingreso_base: ingresos?.[0] ?? null, ingreso_escenario: ingresos?.[1] ?? null, carreras: [],
});
const JURIDICAS = "Facultad de Ciencias Jurídicas";
const campus: ResultadoCampus = {
  unidades: [
    unidad("Antofagasta", JURIDICAS, [500, 500], [500, 550], [[1e9, 1e9], [1e9, 1.1e9]]),
    unidad("Antofagasta", "Instituto de Ciencias Religiosas y Filosofía", [0, 0], [0, 0], [[0, 0], [0, 0]]),
    unidad("Coquimbo", JURIDICAS, [600, 400], [600, 800], [[2e9, 1e9], [2e9, 4e9]]),
    unidad("Coquimbo", "Facultad Nueva", [10, 10], [10, 5], [[1e6, 1e6], [1e6, 1e6]]),
  ],
};

describe("unit locations", () => {
  it("keeps the same faculty of the two campuses apart", () => {
    const a = ubicacionDe(campus.unidades[0]);
    const c = ubicacionDe(campus.unidades[2]);
    assert.ok(a && c);
    assert.notEqual(a.ancla, c.ancla);
    assert.notEqual(claveUnidad(campus.unidades[0]), claveUnidad(campus.unidades[2]));
  });
  it("has no location for the institutes nor for an unknown unit", () => {
    assert.equal(ubicacionDe(campus.unidades[1]), null);
    assert.equal(ubicacionDe(campus.unidades[3]), null);
    assert.equal(nombreCorto(campus.unidades[3]), "Facultad Nueva");
  });
  it("marks exactly the two units whose place is only a reference", () => {
    const ref = Object.entries(UBICACIONES).filter(([, u]) => u.referencial).map(([k]) => k).sort();
    assert.deepEqual(ref, ["Antofagasta|Facultad de Ciencias", "Coquimbo|Escuela de Educación Coquimbo"]);
  });
  it("never gives one building to two units, and does not colour the borrowed anchor of Educación Coquimbo", () => {
    const todos = Object.values(UBICACIONES).flatMap((u) => u.edificios);
    assert.equal(new Set(todos).size, todos.length);
    const ed = UBICACIONES["Coquimbo|Escuela de Educación Coquimbo"];
    assert.deepEqual(ed.edificios, []);
    assert.ok(!todos.includes(ed.ancla));
    for (const [k, u] of Object.entries(UBICACIONES)) if (u !== ed) assert.ok(u.edificios.includes(u.ancla), k);
  });
});

describe("unit level locations", () => {
  it("never colours one building for two units of the same campus level", () => {
    const todos = Object.values(UBICACIONES_UNIDADES).flatMap((u) => u.edificios);
    assert.equal(new Set(todos).size, todos.length);
  });
  it("says what each column is in its short name", () => {
    for (const u of [...Object.values(UBICACIONES), ...Object.values(UBICACIONES_UNIDADES)]) assert.match(u.corto, /^(Fac|Esc|Depto)\. |^Plan Común/);
  });
  it("does not repeat a key of the faculty table", () => {
    for (const k of Object.keys(UBICACIONES_UNIDADES)) assert.ok(!(k in UBICACIONES), k);
  });
});

describe("values of a year", () => {
  it("gives base, scenario, difference and percentage", () => {
    assert.deepEqual(valorEn(campus.unidades[0], "alumnos", 1), { base: 500, escenario: 550, diferencia: 50, pct: 10 });
    assert.equal(valorEn(campus.unidades[0], "ingresos", 1)?.base, 1e9);
  });
  it("has no percentage over a zero base and no value without income data or outside the years", () => {
    assert.equal(valorEn(campus.unidades[1], "alumnos", 0)?.pct, null);
    assert.equal(valorEn(unidad("Coquimbo", "X", [1], [1]), "ingresos", 0), null);
    assert.equal(valorEn(campus.unidades[0], "alumnos", 9), null);
  });
  it("adds up one campus", () => {
    assert.deepEqual(totalSede(campus, "Coquimbo", "alumnos", 1), { base: 410, escenario: 805, diferencia: 395, pct: (395 / 410) * 100 });
    assert.equal(totalSede({ unidades: [unidad("Coquimbo", "X", [1], [1])] }, "Coquimbo", "ingresos", 0), null);
  });
  it("offers income only when some unit has it", () => {
    assert.equal(tieneIngresos(campus), true);
    assert.equal(tieneIngresos({ unidades: [unidad("Coquimbo", "X", [1], [1])] }), false);
  });
});

describe("column height", () => {
  it("uses one scale: the largest value of both campuses, all years, base and scenario", () => {
    assert.equal(maximoEscala(campus, "alumnos"), 800);
    assert.equal(maximoEscala(campus, "ingresos"), 4e9);
    assert.equal(maximoEscala({ unidades: [] }, "alumnos"), 0);
  });
  it("is proportional from zero", () => {
    assert.equal(altoColumna(800, 800), ALTO_MAXIMO);
    assert.equal(altoColumna(200, 800), ALTO_MAXIMO / 4);
    assert.equal(altoColumna(0, 800), 0);
    assert.equal(altoColumna(5, 0), 0);
  });
});

describe("colour by change", () => {
  const v = (base: number, escenario: number) => ({ base, escenario, diferencia: escenario - base, pct: base > 0 ? ((escenario - base) / base) * 100 : null });
  it("is neutral inside the dead band and saturates at both ends", () => {
    assert.equal(colorCambio(v(1000, 1000)), COLOR_NEUTRO);
    assert.equal(colorCambio(v(1000, 1000 + 10 * BANDA_NEUTRA * 0.9)), COLOR_NEUTRO);
    assert.equal(colorCambio(v(100, 150)), COLOR_SUBE);
    assert.equal(colorCambio(v(100, 50)), COLOR_BAJA);
  });
  it("gives intermediate colours between the neutral and the end, and full colour when the base is zero", () => {
    const medio = colorCambio(v(100, 105));
    assert.match(medio, /^#[0-9a-f]{6}$/);
    assert.ok(![COLOR_NEUTRO, COLOR_SUBE].includes(medio));
    assert.equal(colorCambio(v(0, 3)), COLOR_SUBE);
    assert.equal(colorCambio(v(0, 0)), COLOR_NEUTRO);
  });
});

describe("markers and table rows", () => {
  it("draws only located units of the chosen campus, and the table lists every unit of both", () => {
    const m = marcasDeSede(campus, "Coquimbo", "alumnos", 1);
    assert.deepEqual(m.map((x) => x.clave), [`Coquimbo|${JURIDICAS}`]);
    assert.equal(m[0].columnas.length, 1);
    assert.equal(m[0].columnas[0].alto, ALTO_MAXIMO);
    assert.equal(m[0].columnas[0].altoBase, ALTO_MAXIMO / 2);
    assert.equal(m[0].columnas[0].color, colorCambio(m[0].valor));
    assert.equal(m[0].tinte, m[0].columnas[0].color);
    const filas = filasCampus(campus, "alumnos", 1);
    assert.equal(filas.length, 4);
    assert.deepEqual(filas.filter((f) => !f.ubicada).map((f) => f.unidad.facultad), ["Instituto de Ciencias Religiosas y Filosofía", "Facultad Nueva"]);
  });
});

// Invented figures: income and direct cost in pesos.
const conCosto = (u: UnidadCampus, base: number[] | null, escenario: number[] | null): UnidadCampus => ({ ...u, costo_base: base, costo_escenario: escenario });
const costos = { version_costos: "prueba", anio_base: 2024, anio_costos: 2024, carreras_sin_datos: ["B"] };
const DERECHO = conCosto(unidad("Antofagasta", JURIDICAS, [500, 500], [500, 550], [[10e8, 10e8], [10e8, 12e8]]), [6e8, 6e8], [6e8, 7e8]);
const ARQUITECTURA = conCosto(unidad("Antofagasta", "Escuela de Arquitectura", [90, 90], [90, 60], [[4e8, 4e8], [4e8, 2e8]]), [3e8, 3e8], [3e8, 3e8]);
const EDUCACION = unidad("Antofagasta", "Facultad de Educación", [90, 90], [90, 90], [[9e8, 9e8], [9e8, 9e8]]);      // without cost series
const MAR = conCosto(unidad("Coquimbo", "Facultad de Ciencias del Mar", [80, 80], [80, 80], [[5e8, 5e8], [5e8, 5e8]]), [16e8, 2e8], [2e8, 2e8]);
const conCostos: ResultadoCampus = { unidades: [DERECHO, ARQUITECTURA, EDUCACION, MAR], costos };

describe("income, direct cost and margin", () => {
  it("is income minus cost in base and scenario, with its change over the base margin", () => {
    const m = margenEn(DERECHO, 1);
    assert.equal(m?.ingreso.escenario, 12e8);
    assert.equal(m?.costo.escenario, 7e8);
    assert.deepEqual(m?.margen, { base: 4e8, escenario: 5e8, diferencia: 1e8, pct: 25 });
  });
  it("keeps a negative margin and a negative cost", () => {
    assert.deepEqual(margenEn(ARQUITECTURA, 1)?.margen, { base: 1e8, escenario: -1e8, diferencia: -2e8, pct: null });
    assert.equal(margenEn(conCosto(DERECHO, [-1e8, -1e8], [-1e8, -1e8]), 0)?.margen.base, 11e8);
  });
  it("has no percentage when a margin is negative or the base margin is too small to compare with", () => {
    const pct = (ingresos: [number, number], costos: [number, number]) => margenEn(conCosto(unidad("Coquimbo", "X", [1], [1], [[ingresos[0]], [ingresos[1]]]), [costos[0]], [costos[1]]), 0)?.margen.pct;
    assert.equal(pct([100, 110], [60, 60]), 25);
    assert.equal(pct([100, 60], [60, 60]), -100);      // down to zero still reads well
    assert.equal(pct([100, 50], [60, 60]), null);      // turns negative
    assert.equal(pct([50, 100], [60, 60]), null);      // was negative
    assert.equal(pct([100, 110], [96, 96]), null);     // base margin under 5 % of the income
  });
  it("has no margin when either series or the year is missing", () => {
    assert.equal(margenEn(EDUCACION, 0), null);
    assert.equal(margenEn(conCosto(DERECHO, [1], null), 0), null);
    assert.equal(margenEn(conCosto(unidad("Coquimbo", "X", [1], [1]), [1], [1]), 0), null);
    assert.equal(margenEn(DERECHO, 9), null);
  });
  it("offers the measure only with cost data and some unit with both series", () => {
    assert.equal(tieneCostos(conCostos), true);
    assert.equal(tieneCostos({ ...conCostos, costos: null }), false);
    assert.equal(tieneCostos(campus), false);
    assert.equal(tieneCostos({ unidades: [EDUCACION], costos }), false);
  });
  it("adds up one campus with the units that have both figures, so income and cost cover the same units", () => {
    const t = totalMargen(conCostos, "Antofagasta", 1);
    assert.equal(t?.ingreso.escenario, 14e8);
    assert.equal(t?.costo.escenario, 10e8);
    assert.deepEqual(t?.margen, { base: 5e8, escenario: 4e8, diferencia: -1e8, pct: -20 });
    assert.equal(totalMargen(campus, "Antofagasta", 1), null);
  });
  it("uses one scale for income and cost over both campuses, all years, base and scenario", () => {
    assert.equal(maximoEscala(conCostos, "margen"), 16e8);
    assert.equal(maximoEscala(conCostos, "ingresos"), 12e8);
  });
  it("draws two columns per unit and tints the buildings only when the scenario margin is negative", () => {
    const m = marcasDeSede(conCostos, "Antofagasta", "margen", 1);
    assert.deepEqual(m.map((x) => x.ubicacion.corto), ["Fac. Cs. Jurídicas", "Esc. Arquitectura"]);
    assert.deepEqual(m[0].columnas, [
      { alto: altoColumna(12e8, 16e8), altoBase: altoColumna(10e8, 16e8), color: COLOR_INGRESO },
      { alto: altoColumna(7e8, 16e8), altoBase: altoColumna(6e8, 16e8), color: COLOR_COSTO },
    ]);
    assert.equal(m[0].tinte, COLOR_NEUTRO);
    assert.equal(m[1].tinte, COLOR_BAJA);
    assert.equal(m[1].valor.escenario, -1e8);
    assert.equal(m[1].margen?.costo.escenario, 3e8);
  });
  it("never draws a column below the ground", () => {
    const m = marcasDeSede({ unidades: [conCosto(DERECHO, [-1e8, -1e8], [-1e8, -1e8])], costos }, "Antofagasta", "margen", 0);
    assert.equal(m[0].columnas[1].alto, 0);
    assert.equal(m[0].columnas[1].altoBase, 0);
  });
  it("orders by scenario margin with the missing ones at the end", () => {
    const filas = [ARQUITECTURA, EDUCACION, MAR, DERECHO].map((u) => ({ u, margen: margenEn(u, 1) }));
    assert.deepEqual(ordenarPorMargen(filas).map((f) => f.u.facultad), [JURIDICAS, "Facultad de Ciencias del Mar", "Escuela de Arquitectura", "Facultad de Educación"]);
    assert.equal(filas[0].u, ARQUITECTURA);      // the input is not reordered
  });
  it("gives the table the margin of every unit, null where it is unknown", () => {
    const filas = filasCampus(conCostos, "margen", 1);
    assert.deepEqual(filas.map((f) => f.margen?.margen.escenario ?? null), [5e8, -1e8, null, 3e8]);
    assert.equal(filas[2].valor, null);
  });
  it("names the programs without their own cost, with the code when the program is not in the result", () => {
    const u: UnidadCampus = { ...DERECHO, carreras: [{ codigo: "B", nombre: "Derecho", matricula_base: [1], matricula_escenario: [1] }] };
    assert.deepEqual(carrerasSinCosto({ unidades: [u], costos: { ...costos, carreras_sin_datos: ["B", "Z"] } }), ["Derecho (B)", "Z"]);
    assert.deepEqual(carrerasSinCosto(campus), []);
  });
});

describe("both campuses together", () => {
  it("adds up the units of the two campuses, and only those", () => {
    const tercera = { unidades: [...campus.unidades, unidad("Otra", "X", [7, 7], [7, 7])] };
    const t = totalSede(tercera, SEDES_CAMPUS, "alumnos", 1);
    assert.equal(t?.base, 500 + 400 + 10);
    assert.equal(t?.escenario, 550 + 800 + 5);
    assert.equal(totalSede(tercera, [], "alumnos", 1), null);
  });
  it("adds up income, cost and margin of the two campuses", () => {
    const t = totalMargen(conCostos, SEDES_CAMPUS, 1);
    const [a, c] = SEDES_CAMPUS.map((s) => totalMargen(conCostos, s, 1));
    assert.equal(t?.margen.escenario, a!.margen.escenario + c!.margen.escenario);
    assert.equal(t?.costo.base, a!.costo.base + c!.costo.base);
  });
});

// Invented figures: research is a part OF the cost, never added to it.
const conInvestigacion = (u: UnidadCampus, v: number[] | null): UnidadCampus => ({ ...u, investigacion_base: v, investigacion_escenario: v });
const separable: ResultadoCampus = { unidades: [conInvestigacion(DERECHO, [1e8, 1e8]), conInvestigacion(ARQUITECTURA, [2e8, 2e8]), EDUCACION, conInvestigacion(MAR, [0, 0])], costos };

describe("research seen apart", () => {
  it("is offered only when every unit with cost says how much of it is research", () => {
    assert.equal(tieneInvestigacion(separable), true);
    assert.equal(tieneInvestigacion(conCostos), false);
    assert.equal(tieneInvestigacion({ ...separable, unidades: [...separable.unidades.slice(0, 3), MAR] }), false);
    assert.equal(tieneInvestigacion({ ...separable, costos: null }), false);
  });
  it("takes research out of the cost and of the margin, and shows it as its own figure", () => {
    const m = margenEn(separable.unidades[0], 1, true);
    assert.equal(m?.costo.escenario, 6e8);
    assert.equal(m?.investigacion?.escenario, 1e8);
    assert.deepEqual(m?.margen, { base: 5e8, escenario: 6e8, diferencia: 1e8, pct: 20 });
  });
  it("changes nothing while it is not asked for, and has no margin when the research is unknown", () => {
    const m = margenEn(separable.unidades[0], 1);
    assert.equal(m?.costo.escenario, 7e8);
    assert.equal(m?.investigacion, null);
    assert.equal(margenEn(DERECHO, 1, true), null);
  });
  it("keeps the total height of the cost column and cuts it where research begins", () => {
    const junto = marcasDeSede(separable, "Antofagasta", "margen", 1);
    const aparte = marcasDeSede(separable, "Antofagasta", "margen", 1, true);
    assert.equal(junto[0].columnas[1].corte, undefined);
    assert.equal(aparte[0].columnas[0].corte, undefined);
    assert.equal(aparte[0].columnas[1].alto, junto[0].columnas[1].alto);
    assert.equal(aparte[0].columnas[1].altoBase, junto[0].columnas[1].altoBase);
    assert.deepEqual(aparte[0].columnas[1].corte, { alto: altoColumna(6e8, 16e8), color: COLOR_INVESTIGACION });
  });
  it("tints, orders and totals with the margin without research", () => {
    const aparte = marcasDeSede(separable, "Antofagasta", "margen", 1, true);
    assert.equal(aparte[1].valor.escenario, 1e8);       // it was -1e8 with research inside
    assert.equal(aparte[1].tinte, COLOR_NEUTRO);
    const t = totalMargen(separable, "Antofagasta", 1, true);
    assert.equal(t?.investigacion?.escenario, 3e8);
    assert.equal(t?.costo.escenario, 7e8);
    assert.equal(t?.margen.escenario, 7e8);
    assert.deepEqual(filasCampus(separable, "margen", 1, true).map((f) => f.margen?.margen.escenario ?? null), [6e8, 1e8, null, 3e8]);
  });
  it("never cuts below the ground nor above the column", () => {
    const u = conInvestigacion(DERECHO, [9e8, 9e8]);
    const [m] = marcasDeSede({ unidades: [u], costos }, "Antofagasta", "margen", 1, true);
    assert.equal(m.columnas[1].corte?.alto, 0);
    const [n2] = marcasDeSede({ unidades: [conInvestigacion(DERECHO, [-1e8, -1e8])], costos }, "Antofagasta", "margen", 1, true);
    assert.equal(n2.columnas[1].corte?.alto, n2.columnas[1].alto);
  });
});

describe("students per professor on the map", () => {
  const fd = (nivel: FilaDocentes["nivel"], sede: string, facultad: string, mb: number[], me: number[], jb: number[], je: number[] = jb): FilaDocentes =>
    ({ nivel, sede, facultad, matricula_base: mb, matricula_escenario: me, jce_base: jb, jce_escenario: je });
  const DOC: DocentesCampus = {
    anio: 2026, anio_pesos: 2025, personas: 1, jce: 1, personas_hora: 1, jce_hora: 1, sin_asignar: {},
    filas: [
      fd("ucn", "", "", [1000, 1000], [1000, 1200], [40, 40]),
      fd("sede", "Antofagasta", "", [500, 500], [500, 600], [20, 20]),
      fd("sede", "Coquimbo", "", [500, 500], [500, 600], [20, 20]),
      fd("facultad", "Antofagasta", JURIDICAS, [300, 300], [300, 360], [10, 10]),
      fd("facultad", "Antofagasta", "Facultad de Humanidades", [200, 200], [200, 240], [5, 5]),
      fd("facultad", "Coquimbo", JURIDICAS, [100, 100], [100, 100], [0, 0]),
    ],
  };
  const unidades = ["Antofagasta|" + JURIDICAS, "Antofagasta|Facultad de Humanidades", "Coquimbo|" + JURIDICAS, "Coquimbo|Facultad de Medicina"].map((k) => {
    const [s, f] = k.split("|");
    return unidad(s, f, [100, 100], [100, 100]);
  });
  const conP: ResultadoCampus = conPlanta({ unidades, docentes: DOC });

  it("joins each unit with its faculty row and leaves the others without staff", () => {
    assert.ok(conP.unidades[0].planta);
    assert.equal(conP.unidades[3].planta, undefined);
    assert.equal(conP.docentes, DOC);
  });
  it("gives the ratio of base and scenario with its difference, and null without row or without JCE", () => {
    const v = valorEn(conP.unidades[0], "docentes", 1)!;
    assert.deepEqual([v.base, v.escenario], [30, 36]);
    assert.ok(Math.abs(v.diferencia - 6) < 1e-9 && Math.abs(v.pct! - 20) < 1e-9);
    assert.equal(valorEn(conP.unidades[2], "docentes", 1), null);
    assert.equal(valorEn(conP.unidades[3], "docentes", 1), null);
    assert.equal(valorEn(conP.unidades[0], "docentes", 9), null);
    assert.equal(valorEn(unidades[0], "docentes", 1), null);
  });
  it("uses the largest ratio of every unit, year, base and scenario as the one scale, never NaN", () => {
    assert.equal(maximoEscala(conP, "docentes"), 48);
    assert.equal(maximoEscala({ unidades }, "docentes"), 0);
    assert.equal(maximoEscala(conPlanta({ unidades, docentes: { ...DOC, filas: [fd("facultad", "Antofagasta", JURIDICAS, [5], [5], [0])] } }), "docentes"), 0);
  });
  it("draws one column per unit with a ratio and none for the rest", () => {
    assert.deepEqual(marcasDeSede(conP, "Antofagasta", "docentes", 1).map((m) => m.valor.escenario), [36, 48]);
    assert.deepEqual(marcasDeSede(conP, "Coquimbo", "docentes", 1), []);
    assert.equal(marcasDeSede(conP, "Antofagasta", "docentes", 1)[1].columnas[0].alto, ALTO_MAXIMO);
  });
  it("takes the campus total from its row and the two-campus total from the UCN row, which are not the mean of the units", () => {
    const sede = totalDocentes(conP, "Antofagasta", 1, false)!;
    assert.deepEqual([sede.base, sede.escenario], [25, 30]);
    const ucn = totalDocentes(conP, SEDES_CAMPUS, 1, false)!;
    assert.deepEqual([ucn.base, ucn.escenario], [25, 30]);
    assert.notEqual(sede.escenario, (36 + 48) / 2);
  });
  it("with a faculty filter divides the sum of students by the sum of JCE of its rows in the campuses", () => {
    const f = conPlanta({ unidades: unidades.filter((u) => u.facultad === JURIDICAS), docentes: DOC });
    const dos = totalDocentes(f, SEDES_CAMPUS, 1, true)!;
    assert.ok(Math.abs(dos.base - 40) < 1e-9 && Math.abs(dos.escenario - 46) < 1e-9);
    assert.ok(Math.abs(totalDocentes(f, "Antofagasta", 1, true)!.escenario - 36) < 1e-9);
    assert.equal(totalDocentes(f, "Coquimbo", 1, true), null);
  });
  it("has no total without staff", () => {
    assert.equal(totalDocentes({ unidades }, "Antofagasta", 1, false), null);
  });
  it("leaves students and margin untouched", () => {
    assert.equal(valorEn(conP.unidades[0], "alumnos", 1)!.escenario, 100);
    assert.equal(maximoEscala(conP, "alumnos"), 100);
    assert.equal(totalSede(conP, "Antofagasta", "alumnos", 1)!.escenario, 200);
  });
});
