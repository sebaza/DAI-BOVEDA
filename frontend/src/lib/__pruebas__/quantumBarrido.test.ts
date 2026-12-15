// Tests of the sweep ("Comparar dónde rinde") logic: request, batch runner, sorting and adding a row to the scenario (pure functions).
import assert from "node:assert/strict";
import { describe, it } from "node:test";

import type { CatalogoPrograma, FilaBarrido, ResultadoBarrido, SolicitudBarrido } from "../quantum";
import { alcanceDe, estadosIniciales, aniosProyectados } from "../quantumPalancas";
import { agregarAjuste, agregarAjusteConValor } from "../quantumAjustes";
import {
  VARIABLES_COMPARABLES, celdaBarrido, correrBarrido, destinoDeFila, ordenarFilas, razonNoAgregar, hayIngresos, hayMargen, textoProgreso, type ParamsBarrido,
} from "../quantumBarrido";

const fila = (grupo: string, extra: Partial<FilaBarrido> = {}): FilaBarrido => ({
  grupo, nombre: grupo, facultad: "F", n_carreras: 1, ingresos_base: 100, motivo: null, delta_matricula: 1, delta_egresos: 1, delta_ingreso: null,
  por100_matricula: 1, por100_egresos: 1, por100_ingreso: null, avisos: [], ...extra,
});
const CLAVES = ["A", "B", "C", "D", "E", "F", "G"];
const todos = CLAVES.map((g) => ({ grupo: g, nombre: g, facultad: "F", n_carreras: 1 }));
const resultado = (filas: FilaBarrido[]): ResultadoBarrido => ({
  version_datos: "v1", version_vigente: true, version_motor: "1.6.0", semilla: 1, realizaciones: 100, horizonte_anios: 5, anios: [2027, 2028, 2029, 2030, 2031], anio_final: 2031,
  agrupar_por: "facultad", grupos_todos: todos, filas,
});
const BASE: Omit<SolicitudBarrido, "grupos"> = {
  alcance_vista: alcanceDe("ucn", ""), horizonte_anios: 5, agrupar_por: "facultad", realizaciones: 100, semilla: 7,
  palanca: { tipo: "retencion_primer_anio", valor: 2, unidad: "pp", aplicacion: { modo: "inmediata", desde: null, hasta: null } },
};
const simulado = () => {
  const llamadas: (string[] | null | undefined)[] = [];
  const pedir: ParamsBarrido["pedir"] = async (s) => {
    llamadas.push(s.grupos);
    const claves = s.grupos ?? CLAVES;
    return { ...resultado(claves.map((g, i) => fila(g, { por100_matricula: i }))), grupos_todos: todos };
  };
  return { llamadas, pedir };
};

describe("correrBarrido", () => {
  it("asks for the groups with an empty list, then runs batches in canonical order and assembles the rows", async () => {
    const { llamadas, pedir } = simulado();
    const progreso: [number, number][] = [];
    const r = await correrBarrido({ pedir, base: BASE, tamanoLote: 3, alProgreso: (h, t) => progreso.push([h, t]) });
    assert.deepEqual(llamadas, [[], ["A", "B", "C"], ["D", "E", "F"], ["G"]]);
    assert.deepEqual(r.filas.map((f) => f.grupo), CLAVES);
    assert.equal(r.grupos_todos.length, 7);
    assert.deepEqual(progreso, [[0, 7], [3, 7], [6, 7], [7, 7]]);
  });
  it("runs a single full call when there is no batch size (HTTP)", async () => {
    const { llamadas, pedir } = simulado();
    const progreso: [number, number][] = [];
    const r = await correrBarrido({ pedir, base: BASE, tamanoLote: null, alProgreso: (h, t) => progreso.push([h, t]) });
    assert.deepEqual(llamadas, [null]);
    assert.equal(r.filas.length, 7);
    assert.deepEqual(progreso.at(-1), [7, 7]);
  });
  it("stops between batches when cancelled and throws an AbortError", async () => {
    const { llamadas, pedir } = simulado();
    const ctrl = new AbortController();
    const p = correrBarrido({ pedir, base: BASE, tamanoLote: 2, signal: ctrl.signal, alProgreso: (h) => { if (h === 2) ctrl.abort(); } });
    await assert.rejects(p, (e: unknown) => e instanceof DOMException && e.name === "AbortError");
    assert.deepEqual(llamadas, [[], ["A", "B"]]);
  });
  it("returns an empty result without batches when the view has no groups", async () => {
    const pedir: ParamsBarrido["pedir"] = async () => ({ ...resultado([]), grupos_todos: [] });
    const r = await correrBarrido({ pedir, base: BASE, tamanoLote: 4 });
    assert.deepEqual(r.filas, []);
  });
  it("propagates a request error", async () => {
    await assert.rejects(correrBarrido({ pedir: async () => { throw new Error("422"); }, base: BASE, tamanoLote: 4 }), /422/);
  });
});

describe("ordenarFilas", () => {
  const filas = [fila("A", { por100_matricula: 2 }), fila("B", { por100_matricula: 5 }), fila("C", { motivo: "sin_tramo_vacantes", por100_matricula: null }), fila("D", { por100_matricula: 3 })];
  it("sorts descending by a numeric column, with rows that have a reason always last", () => {
    assert.deepEqual(ordenarFilas(filas, "por100_matricula", "desc").map((f) => f.grupo), ["B", "D", "A", "C"]);
    assert.deepEqual(ordenarFilas(filas, "por100_matricula", "asc").map((f) => f.grupo), ["A", "D", "B", "C"]);
  });
  it("puts null figures last and keeps the canonical order on ties", () => {
    const f = [fila("A", { delta_ingreso: null }), fila("B", { delta_ingreso: 4 }), fila("C", { delta_ingreso: 4 })];
    assert.deepEqual(ordenarFilas(f, "delta_ingreso", "desc").map((x) => x.grupo), ["B", "C", "A"]);
  });
  it("sorts by name", () => {
    assert.deepEqual(ordenarFilas([fila("b"), fila("a")], "nombre", "asc").map((f) => f.grupo), ["a", "b"]);
  });
});

describe("tabla", () => {
  it("shows the arancel columns only when some row has revenue figures", () => {
    assert.equal(hayIngresos([fila("A"), fila("B")]), false);
    assert.equal(hayIngresos([fila("A"), fila("B", { delta_ingreso: 3 })]), true);
  });
  it("offers only the levers the sweep accepts", () => {
    assert.deepEqual([...VARIABLES_COMPARABLES], ["matricula_nueva", "vacantes", "retencion_primer_anio", "salida_posterior", "egreso_oportuno", "titulacion"]);
  });
  it("progress text", () => {
    assert.equal(textoProgreso(3, 7), "3 de 7 grupos");
  });
});

describe("agregar al escenario", () => {
  const prog = (cod: string, facultad: string): CatalogoPrograma => ({ cod_programa: cod, nombre: cod, facultad, sede: "S", duracion_nominal_sem: 10, fuente: null });
  const CAT = [prog("M1", "Medicina"), prog("I1", "Ingeniería")];
  const ctx = { catalogo: CAT, vista: alcanceDe("ucn", ""), anios: aniosProyectados(2026, 5) };
  const desc = (tipo: string) => ({ tipo, unidades: ["pp"], minimo: null, maximo: null, supuesto_efecto: false, pasos: null, carreras: null, absoluto_maximo: null });
  const inicial = () => estadosIniciales(["matricula_nueva", "vacantes", "retencion_primer_anio"].map(desc), true);
  it("builds the destination of a row from the grouping", () => {
    assert.deepEqual(destinoDeFila(fila("Medicina"), "facultad"), { tipo: "facultad", valores: ["Medicina"] });
    assert.deepEqual(destinoDeFila(fila("M1"), "carrera"), { tipo: "carreras", valores: ["M1"] });
  });
  it("can be added when nothing prevents it", () => {
    assert.equal(razonNoAgregar(inicial(), "retencion_primer_anio", { tipo: "facultad", valores: ["Medicina"] }, ctx), null);
  });
  it("is blocked by an active matricula nueva on the same programs, with the reason", () => {
    const e = inicial().map((x) => (x.tipo === "matricula_nueva" ? { ...x, valor: "5" } : x));
    assert.match(razonNoAgregar(e, "vacantes", { tipo: "facultad", valores: ["Medicina"] }, ctx)!, /^Bloqueada por matrícula nueva/);
  });
  it("is not blocked on other programs", () => {
    const e = agregarAjuste(inicial(), "matricula_nueva", { tipo: "facultad", valores: ["Ingeniería"] }).map((x) => (x.tipo === "matricula_nueva" ? { ...x, extras: x.extras!.map((a) => ({ ...a, valor: "5" })) } : x));
    assert.equal(razonNoAgregar(e, "vacantes", { tipo: "facultad", valores: ["Medicina"] }, ctx), null);
  });
  it("adds the tested value as an extra ajuste with the destination", () => {
    const e = agregarAjusteConValor(inicial(), "retencion_primer_anio", { tipo: "facultad", valores: ["Medicina"] }, { valor: "2", unidad: "pp", referencia: null });
    const x = e.find((v) => v.tipo === "retencion_primer_anio")!.extras![0];
    assert.deepEqual([x.valor, x.unidad, x.destino.valores], ["2", "pp", ["Medicina"]]);
  });
  it("is blocked at the engine limit", () => {
    let e = inicial();
    for (let i = 0; i < 60; i++) e = agregarAjuste(e, "retencion_primer_anio", { tipo: "facultad", valores: ["Medicina"] });
    assert.match(razonNoAgregar(e, "retencion_primer_anio", { tipo: "facultad", valores: ["Medicina"] }, ctx)!, /máximo de 50 ajustes/);
  });
});

describe("celdaBarrido", () => {
  it("shows revenue in M$ (the engine returns pesos) and the rest as signed figures", () => {
    const f = fila("G", { delta_matricula: 61.0028, delta_ingreso: 273_692_092.15, por100_ingreso: 94_052_265.3, por100_matricula: 21 });
    assert.equal(celdaBarrido(f, "delta_ingreso"), "+273,7");
    assert.equal(celdaBarrido(f, "por100_ingreso"), "+94,1");
    assert.equal(celdaBarrido(f, "delta_matricula"), "+61");
    assert.equal(celdaBarrido(fila("H", { delta_ingreso: null }), "delta_ingreso"), "—");
  });
});

describe("columna Margen (D142)", () => {
  it("shows the margin column only when some row has delta_margen, and not for an older engine without the field", () => {
    assert.equal(hayMargen([fila("A"), fila("B")]), false);
    assert.equal(hayMargen([fila("A", { delta_margen: null }), fila("B", { delta_margen: undefined })]), false);
    assert.equal(hayMargen([fila("A"), fila("B", { delta_margen: 0 })]), true);
    assert.equal(hayMargen([fila("A", { delta_margen: -4e6 })]), true);
  });
  it("formats the cells like the income one (pesos from the engine, shown in M$), with a dash when a row has none", () => {
    assert.equal(celdaBarrido(fila("A", { delta_margen: 273_700_000 }), "delta_margen"), "+273,7");
    assert.equal(celdaBarrido(fila("A", { delta_margen: -12_000_000 }), "delta_margen"), "−12");
    assert.equal(celdaBarrido(fila("A", { delta_margen: null }), "delta_margen"), "—");
    assert.equal(celdaBarrido(fila("A"), "delta_margen"), "—");
  });
  it("sorts by the margin column with the rows without it at the end, in both directions", () => {
    const filas = [fila("a", { delta_margen: 5 }), fila("b", { delta_margen: null }), fila("c", { delta_margen: 9 }), fila("d", { delta_margen: 1, motivo: "sin_ingresos_base" })];
    assert.deepEqual(ordenarFilas(filas, "delta_margen", "desc").map((f) => f.grupo), ["c", "a", "b", "d"]);
    assert.deepEqual(ordenarFilas(filas, "delta_margen", "asc").map((f) => f.grupo), ["a", "c", "b", "d"]);
  });
});
