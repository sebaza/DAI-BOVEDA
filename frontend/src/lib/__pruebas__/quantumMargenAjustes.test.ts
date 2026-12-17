// Tests of the cost levers (planta académica, honorarios por hora) of DAI Quantum (D142): the form, the scope changes (D140), saved scenarios and what is sent to the engine.
import assert from "node:assert/strict";
import { describe, it } from "node:test";

import type { Alcance, CatalogoPrograma, Escenario, PalancaDescriptor } from "../quantum";
import { PALANCAS_CONTABLES, PALANCAS_DE_COSTO, PALANCAS_DE_ESTADO } from "../quantum";
import { reubicarAjustes, sumaFueraDeRango, type ContextoAjustes } from "../quantumAjustes";
import { fichasAjustes, nombreSugerido, textoCambioAjuste } from "../quantumAjustesVista";
import {
  ORDEN_PALANCAS, alcanceDe, aniosProyectados, construirEscenario, desdeEscenario, estadosIniciales, huellaCalculo, variableOfrecida, todosLosAjustes, type EstadoPalanca,
} from "../quantumPalancas";
import { resumenAjustes } from "../quantumAjustes";
import { QUANTUM_TEXTOS } from "../quantumTextos";

const desc = (tipo: string, unidades: string[], extra: Partial<PalancaDescriptor> = {}): PalancaDescriptor => ({ tipo, unidades, minimo: null, maximo: null, supuesto_efecto: false, pasos: null, carreras: null, absoluto_maximo: null, ...extra });
const BASICAS = [desc("matricula_nueva", ["absoluto", "porcentaje"]), desc("retencion_primer_anio", ["pp"], { minimo: -20, maximo: 20 }), desc("arancel", ["porcentaje"], { minimo: -30, maximo: 30 })];
const COSTOS = [desc("planta_academica", ["porcentaje"], { minimo: -20, maximo: 20 }), desc("honorarios_hora", ["porcentaje"], { minimo: -50, maximo: 50 })];
const prog = (cod: string, facultad: string, sede: string): CatalogoPrograma => ({ cod_programa: cod, nombre: `Carrera ${cod}`, facultad, sede, duracion_nominal_sem: 10, fuente: null });
const CATALOGO = [prog("M1", "Facultad de Medicina", "Coquimbo"), prog("M2", "Facultad de Medicina", "Coquimbo"), prog("I1", "Escuela de Ingeniería", "Coquimbo"), prog("D1", "Facultad de Derecho", "Antofagasta")];
const ANIOS = aniosProyectados(2026, 5);
const UCN = alcanceDe("ucn", "");
const MEDICINA = alcanceDe("facultad", "Facultad de Medicina");
const INGENIERIA = alcanceDe("facultad", "Escuela de Ingeniería");
const CARRERA = alcanceDe("carreras", "M1");
const SEDE = alcanceDe("sede", "Coquimbo");
const ctx = (vista: Alcance): ContextoAjustes => ({ catalogo: CATALOGO, vista, anios: ANIOS });
const inicial = () => estadosIniciales([...BASICAS, ...COSTOS], true);
const con = (estados: EstadoPalanca[], tipo: string, parche: Partial<EstadoPalanca>) => estados.map((e) => (e.tipo === tipo ? { ...e, ...parche } : e));
const escenario = (estados: readonly EstadoPalanca[], vista: Alcance): Escenario => construirEscenario({ nombre: "x", alcance: vista, horizonte: 5, estados, aniosProyectados: ANIOS, catalogo: CATALOGO });
const palancaDe = (esc: Escenario, tipo: string) => esc.palancas.find((p) => p.tipo === tipo)!;
const valoresDe = (a: Alcance) => [...a.valores];

describe("the two cost levers in the form", () => {
  it("come after the income levers, in a fixed order, and are accounting levers", () => {
    assert.deepEqual(ORDEN_PALANCAS.slice(-7), ["arancel", "cobertura_gratuidad", "becas_propias", "planta_academica", "honorarios_hora", "afd", "fbd"]);
    assert.deepEqual(PALANCAS_DE_COSTO, ["planta_academica", "honorarios_hora"]);
    for (const t of PALANCAS_DE_COSTO) assert.ok(PALANCAS_CONTABLES.includes(t));
  });
  it("are absent when the descriptor does not offer them (no costs) and start in % at 0", () => {
    assert.deepEqual(estadosIniciales(BASICAS).map((e) => e.tipo), ["matricula_nueva", "retencion_primer_anio", "arancel"]);
    const e = inicial().filter((x) => PALANCAS_DE_COSTO.includes(x.tipo));
    assert.deepEqual(e.map((x) => [x.tipo, x.valor, x.unidad]), [["planta_academica", "0", "porcentaje"], ["honorarios_hora", "0", "porcentaje"]]);
  });
  it("have names, short names and help text", () => {
    const P = QUANTUM_TEXTOS.palancas;
    assert.equal(P.nombres.planta_academica, "Planta académica");
    assert.equal(P.nombres.honorarios_hora, "Honorarios por hora");
    assert.equal(P.nombresCortos.planta_academica, "Planta");
    assert.equal(P.nombresCortos.honorarios_hora, "Honorarios");
    assert.match(P.costos.ayuda.planta_academica, /investigación/);
    assert.match(P.costos.ayuda.planta_academica, /a mano/);
    assert.match(P.costos.ayuda.honorarios_hora, /siguen a la matrícula/);
    assert.match(P.costos.ayuda.honorarios_hora, /precio/);
  });
  it("keep the sum of their adjustments inside the range like the other accounting levers", () => {
    const e = con(inicial(), "planta_academica", { valor: "15", extras: [{ id: "a1", destino: MEDICINA, valor: "10", unidad: "porcentaje", modo: "inmediata", desde: null, hasta: null, referencia: null }] });
    const r = sumaFueraDeRango(e, "planta_academica", ctx(UCN), COSTOS[0]);
    assert.ok(r);
    assert.equal(r!.carreras, 2);
  });
});

describe("which cost levers the panel offers in a view", () => {
  it("offers a cost lever only when the descriptor of the view carries it", () => {
    assert.equal(variableOfrecida("planta_academica", UCN, COSTOS), true);
    assert.equal(variableOfrecida("honorarios_hora", MEDICINA, COSTOS), true);
    assert.equal(variableOfrecida("planta_academica", CARRERA, BASICAS), false);
    assert.equal(variableOfrecida("planta_academica", UCN, BASICAS), false);
  });
  it("while the view descriptors load, a carreras view hides them and the others keep them", () => {
    assert.equal(variableOfrecida("planta_academica", CARRERA, null), false);
    assert.equal(variableOfrecida("planta_academica", UCN, null), true);
    assert.equal(variableOfrecida("honorarios_hora", SEDE, null), true);
  });
  it("never hides the other levers", () => {
    assert.equal(variableOfrecida("arancel", CARRERA, BASICAS), true);
    assert.equal(variableOfrecida("retencion_primer_anio", CARRERA, null), true);
  });
});

describe("scope changes with an active cost lever (D140)", () => {
  const conPlanta = (e: EstadoPalanca[]) => con(e, "planta_academica", { valor: "10" });
  it("UCN → facultad → carrera → UCN: kept as an extra with its scope, listed, sent with UCN scope in the carreras view, and back as the main ajuste", () => {
    const e1 = reubicarAjustes(conPlanta(inicial()), CATALOGO, UCN, MEDICINA).estados;
    const p1 = e1.find((e) => e.tipo === "planta_academica")!;
    assert.equal(p1.valor, "0");
    assert.deepEqual(p1.extras!.map((x) => [x.destino.tipo, x.valor]), [["ucn", "10"]]);

    const e2 = reubicarAjustes(e1, CATALOGO, MEDICINA, CARRERA).estados;
    // listed among the active changes in the carreras view
    assert.equal(fichasAjustes(e2, ctx(CARRERA)).filter((f) => f.tipo === "planta_academica").length, 1);
    assert.equal(resumenAjustes(e2, CATALOGO).filter((f) => f.tipo === "planta_academica").length, 1);
    // sent to the engine with the UCN scope, never as carreras
    const esc2 = escenario(e2, CARRERA);
    const p2 = palancaDe(esc2, "planta_academica");
    assert.equal(p2.alcance.tipo, "ucn");
    assert.equal(p2.valor, 10);
    assert.equal(esc2.alcance_vista.tipo, "carreras");

    const e3 = reubicarAjustes(e2, CATALOGO, CARRERA, UCN).estados;
    const p3 = e3.find((e) => e.tipo === "planta_academica")!;
    assert.equal(p3.valor, "10");
    assert.deepEqual(p3.extras ?? [], []);
    assert.equal(palancaDe(escenario(e3, UCN), "planta_academica").alcance.tipo, "ucn");
  });
  it("facultad → carrera of that faculty: the lever keeps the faculty as its scope (the engine rejects carreras)", () => {
    const e1 = reubicarAjustes(conPlanta(inicial()), CATALOGO, MEDICINA, CARRERA).estados;
    const esc = escenario(e1, CARRERA);
    const p = palancaDe(esc, "planta_academica");
    assert.equal(p.alcance.tipo, "facultad");
    assert.deepEqual(valoresDe(p.alcance), ["Facultad de Medicina"]);
    assert.equal(fichasAjustes(e1, ctx(CARRERA)).filter((f) => f.tipo === "planta_academica").length, 1);
  });
  it("the same state with another lever still turns the faculty into the programs of the view", () => {
    const e1 = reubicarAjustes(con(inicial(), "arancel", { valor: "5" }), CATALOGO, MEDICINA, CARRERA).estados;
    const p = palancaDe(escenario(e1, CARRERA), "arancel");
    assert.equal(p.alcance.tipo, "carreras");
    assert.deepEqual(valoresDe(p.alcance), ["M1"]);
  });
  it("sede → carrera and sede → facultad keep the sede; facultad → sede and facultad → UCN keep the faculty", () => {
    const eSede = reubicarAjustes(conPlanta(inicial()), CATALOGO, SEDE, CARRERA).estados;
    assert.deepEqual([palancaDe(escenario(eSede, CARRERA), "planta_academica").alcance.tipo, palancaDe(escenario(eSede, CARRERA), "planta_academica").alcance.valores], ["sede", ["Coquimbo"]]);
    const eFac = reubicarAjustes(conPlanta(inicial()), CATALOGO, MEDICINA, SEDE).estados;
    const pFac = palancaDe(escenario(eFac, SEDE), "planta_academica");
    assert.equal(pFac.alcance.tipo, "facultad");
    assert.deepEqual(valoresDe(pFac.alcance), ["Facultad de Medicina"]);
    const pUcn = palancaDe(escenario(eFac, UCN), "planta_academica");
    assert.equal(pUcn.alcance.tipo, "facultad");
  });
  it("facultad A → facultad B → facultad A shows A's value again as the main ajuste", () => {
    const e1 = reubicarAjustes(conPlanta(inicial()), CATALOGO, MEDICINA, INGENIERIA).estados;
    const e2 = reubicarAjustes(e1, CATALOGO, INGENIERIA, MEDICINA).estados;
    assert.equal(e2.find((e) => e.tipo === "planta_academica")!.valor, "10");
    assert.deepEqual(e2.find((e) => e.tipo === "planta_academica")!.extras ?? [], []);
  });
  it("the main ajuste of a view is sent with the scope of the view", () => {
    const p = palancaDe(escenario(conPlanta(inicial()), MEDICINA), "planta_academica");
    assert.equal(p.alcance.tipo, "facultad");
  });
  it("names and chips of the cost levers work like the others", () => {
    const e = reubicarAjustes(conPlanta(inicial()), CATALOGO, MEDICINA, CARRERA).estados;
    assert.match(nombreSugerido(e, ctx(CARRERA), "Mi escenario"), /^Planta \+10/);
    assert.match(textoCambioAjuste("agregado", "honorarios_hora", { valor: "-5", unidad: "porcentaje" }, null, ctx(CARRERA)), /Honorarios −5 %/);
  });
});

describe("saved scenarios that hold a cost lever", () => {
  const guardado = (vista: Alcance, destino: Alcance, tipo = "planta_academica"): Escenario => ({
    nombre: "g", alcance_vista: vista, horizonte_anios: 5, semilla: 1, realizaciones: 500,
    palancas: [{ tipo: tipo as never, alcance: destino, valor: 8, unidad: "porcentaje", aplicacion: { modo: "inmediata", desde: null, hasta: null } }],
  });
  it("into its own view: the main ajuste, and rebuilding it gives the same scenario", () => {
    const g = guardado(MEDICINA, MEDICINA);
    const { estados, exacto } = desdeEscenario(g, [...BASICAS, ...COSTOS]);
    assert.equal(exacto, true);
    assert.equal(estados.find((e) => e.tipo === "planta_academica")!.valor, "8");
    assert.equal(huellaCalculo(escenario(estados, MEDICINA)), huellaCalculo({ ...g, nombre: "x" }));
  });
  it("a faculty lever saved in a carreras view: an extra that is rebuilt as saved (faculty scope, never carreras)", () => {
    const g = guardado(CARRERA, MEDICINA);
    const { estados, exacto } = desdeEscenario(g, [...BASICAS, ...COSTOS]);
    assert.equal(exacto, true);
    const planta = estados.find((e) => e.tipo === "planta_academica")!;
    assert.equal(planta.valor, "0");
    assert.equal(planta.extras!.length, 1);
    assert.equal(huellaCalculo(escenario(estados, CARRERA)), huellaCalculo({ ...g, nombre: "x" }));
    assert.equal(todosLosAjustes(estados).filter((a) => a.tipo === "planta_academica" && a.destino).length, 1);
  });
  it("a UCN lever saved in a faculty view and one saved in a sede view are rebuilt as saved", () => {
    for (const [vista, destino] of [[MEDICINA, UCN], [SEDE, UCN], [UCN, SEDE], [UCN, MEDICINA]] as [Alcance, Alcance][]) {
      const g = guardado(vista, destino, "honorarios_hora");
      const { estados, exacto } = desdeEscenario(g, [...BASICAS, ...COSTOS]);
      assert.equal(exacto, true);
      assert.equal(huellaCalculo(escenario(estados, vista)), huellaCalculo({ ...g, nombre: "x" }));
    }
  });
  it("without cost descriptors the screen cannot edit it and says so (not exact)", () => {
    assert.equal(desdeEscenario(guardado(UCN, UCN), BASICAS).exacto, false);
  });
});

describe("the State levers (AFD and FBD, D151) in the form", () => {
  const ESTADO = [desc("afd", ["porcentaje"], { minimo: -50, maximo: 50 }), desc("fbd", ["porcentaje"], { minimo: -50, maximo: 50 })];
  const inicialEstado = () => estadosIniciales([...BASICAS, ...COSTOS, ...ESTADO], true);
  const conAfd = (e: EstadoPalanca[]) => con(e, "afd", { valor: "10" });
  it("are accounting levers that come last, start in % at 0 and have names, short names and help", () => {
    assert.deepEqual(PALANCAS_DE_ESTADO, ["afd", "fbd"]);
    for (const t of PALANCAS_DE_ESTADO) assert.ok(PALANCAS_CONTABLES.includes(t));
    assert.deepEqual(inicialEstado().filter((x) => PALANCAS_DE_ESTADO.includes(x.tipo)).map((x) => [x.tipo, x.valor, x.unidad]), [["afd", "0", "porcentaje"], ["fbd", "0", "porcentaje"]]);
    const P = QUANTUM_TEXTOS.palancas;
    assert.equal(P.nombres.afd, "Aporte Fiscal Directo (AFD)");
    assert.equal(P.nombres.fbd, "Fondo Basal por Desempeño (FBD)");
    assert.equal(P.nombresCortos.afd, "AFD");
    assert.equal(P.nombresCortos.fbd, "FBD");
    assert.match(P.estado.ayuda.afd, /no cambia la matrícula/);
    assert.equal(P.estado.soloUcn, "AFD y FBD se fijan para toda la UCN.");
  });
  it("are offered only on the whole UCN, and only when the descriptor carries them", () => {
    assert.equal(variableOfrecida("afd", UCN, ESTADO), true);
    assert.equal(variableOfrecida("fbd", MEDICINA, [...COSTOS, ...ESTADO]), true);   // the server decides: it never sends them for another scope
    assert.equal(variableOfrecida("afd", UCN, BASICAS), false);
    assert.equal(variableOfrecida("afd", UCN, null), true);
    assert.equal(variableOfrecida("afd", SEDE, null), false);
    assert.equal(variableOfrecida("afd", CARRERA, null), false);
    assert.equal(variableOfrecida("arancel", CARRERA, BASICAS), true);
  });
  it("an adjustment made on the UCN stays active as a chip in a faculty view and is sent with the UCN scope, then returns as the main one", () => {
    const e1 = reubicarAjustes(conAfd(inicialEstado()), CATALOGO, UCN, MEDICINA).estados;
    const afd = e1.find((e) => e.tipo === "afd")!;
    assert.equal(afd.valor, "0");
    assert.deepEqual(afd.extras!.map((x) => [x.destino.tipo, x.valor]), [["ucn", "10"]]);
    assert.equal(fichasAjustes(e1, ctx(MEDICINA)).filter((f) => f.tipo === "afd").length, 1);
    assert.equal(resumenAjustes(e1, CATALOGO).filter((f) => f.tipo === "afd").length, 1);
    for (const vista of [MEDICINA, CARRERA, SEDE]) {
      const p = palancaDe(escenario(vista === MEDICINA ? e1 : reubicarAjustes(e1, CATALOGO, MEDICINA, vista).estados, vista), "afd");
      assert.equal(p.alcance.tipo, "ucn");
      assert.equal(p.valor, 10);
    }
    const e2 = reubicarAjustes(e1, CATALOGO, MEDICINA, UCN).estados;
    assert.equal(e2.find((e) => e.tipo === "afd")!.valor, "10");
    assert.deepEqual(e2.find((e) => e.tipo === "afd")!.extras ?? [], []);
  });
  it("keep the sum of their adjustments inside their range and are rebuilt from a saved scenario", () => {
    const e = con(inicialEstado(), "fbd", { valor: "40", extras: [{ id: "a1", destino: UCN, valor: "20", unidad: "porcentaje", modo: "inmediata", desde: null, hasta: null, referencia: null }] });
    assert.ok(sumaFueraDeRango(e, "fbd", ctx(UCN), ESTADO[1]));
    const g: Escenario = { nombre: "g", alcance_vista: UCN, horizonte_anios: 5, semilla: 1, realizaciones: 500, palancas: [{ tipo: "afd", alcance: UCN, valor: -7, unidad: "porcentaje", aplicacion: { modo: "inmediata", desde: null, hasta: null } }] };
    const { estados, exacto } = desdeEscenario(g, [...BASICAS, ...ESTADO]);
    assert.equal(exacto, true);
    assert.equal(estados.find((x) => x.tipo === "afd")!.valor, "-7");
    assert.equal(huellaCalculo(escenario(estados, UCN)), huellaCalculo({ ...g, nombre: "x" }));
    assert.equal(desdeEscenario(g, BASICAS).exacto, false);
  });
});
