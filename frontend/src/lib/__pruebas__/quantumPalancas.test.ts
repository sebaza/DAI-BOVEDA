// Tests of the lever form logic of DAI Quantum (pure functions).
import assert from "node:assert/strict";
import { describe, it } from "node:test";

import type { CatalogoPrograma, PalancaDescriptor } from "../quantum";
import {
  aniosProyectados, ajustarAnio, alcanceDe, alcanceDeLaPalanca, codigosDelAlcance, construirEscenario, desdeEscenario, esGrupal, estadosIniciales, huellaCalculo,
  bloqueoIngreso, configDeslizador, huellaCompleta, indiceTramo, limitesValor, palancasDelError, pasosDelAlcance, textoLectura, tramosVacantes, valorDeTramo, valorDeslizador, valorNumerico,
} from "../quantumPalancas";

const desc = (tipo: string, unidades: string[], extra: Partial<PalancaDescriptor> = {}): PalancaDescriptor => ({ tipo, unidades, minimo: null, maximo: null, supuesto_efecto: false, pasos: null, carreras: null, absoluto_maximo: null, ...extra });
const DESCRIPTORES = [
  desc("matricula_nueva", ["absoluto", "porcentaje"]), desc("vacantes", ["personas"]), desc("retencion_primer_anio", ["pp"]),
  desc("salida_posterior", ["porcentaje"]), desc("egreso_oportuno", ["pp"]),
];
const ANIOS = aniosProyectados(2026, 10);
const UCN = alcanceDe("ucn", "");
const prog = (cod: string, facultad: string, sede: string): CatalogoPrograma => ({ cod_programa: cod, nombre: cod, facultad, sede, duracion_nominal_sem: 10, fuente: null });

describe("palancas contables", () => {
  const CONTABLES = [desc("arancel", ["porcentaje"], { minimo: -30, maximo: 30 }), desc("cobertura_gratuidad", ["pp"], { minimo: -20, maximo: 20 }),
    desc("becas_propias", ["porcentaje"], { minimo: -50, maximo: 50 })];
  it("are absent from the form when the backend does not offer them (finanzas_disponible false)", () => {
    assert.deepEqual(estadosIniciales(DESCRIPTORES).map((e) => e.tipo), ["matricula_nueva", "vacantes", "retencion_primer_anio", "salida_posterior", "egreso_oportuno"]);
  });
  it("are listed after the others, in a fixed order, when offered", () => {
    const e = estadosIniciales([...CONTABLES.slice().reverse(), ...DESCRIPTORES]);
    assert.deepEqual(e.slice(5).map((x) => x.tipo), ["arancel", "cobertura_gratuidad", "becas_propias"]);
    assert.deepEqual(e.slice(5).map((x) => x.unidad), ["porcentaje", "pp", "porcentaje"]);
  });
  it("bound their fields by the range of the lever", () => {
    assert.deepEqual(limitesValor(CONTABLES[0], "porcentaje"), { min: -30, max: 30 });
    assert.deepEqual(limitesValor(CONTABLES[1], "pp"), { min: -20, max: 20 });
    assert.deepEqual(limitesValor(CONTABLES[2], "porcentaje"), { min: -50, max: 50 });
  });
  it("serializes cobertura_gratuidad with unit pp and the other two in %", () => {
    const estados = estadosIniciales([...DESCRIPTORES, ...CONTABLES]).map((e) => (e.tipo === "cobertura_gratuidad" ? { ...e, valor: "5" } : e.tipo === "arancel" ? { ...e, valor: "-10,5" } : e));
    const esc = construirEscenario({ nombre: "x", alcance: UCN, horizonte: 10, estados, aniosProyectados: ANIOS });
    assert.deepEqual(esc.palancas.map((p) => [p.tipo, p.valor, p.unidad]), [["arancel", -10.5, "porcentaje"], ["cobertura_gratuidad", 5, "pp"]]);
  });
  it("reads them back from a saved scenario, or marks it as not editable when they are not offered", () => {
    const estados = estadosIniciales([...DESCRIPTORES, ...CONTABLES]).map((e) => (e.tipo === "becas_propias" ? { ...e, valor: "20" } : e));
    const esc = construirEscenario({ nombre: "x", alcance: UCN, horizonte: 10, estados, aniosProyectados: ANIOS });
    const con = desdeEscenario(esc, [...DESCRIPTORES, ...CONTABLES]);
    assert.equal(con.exacto, true);
    assert.equal(con.estados.find((e) => e.tipo === "becas_propias")?.valor, "20");
    assert.equal(desdeEscenario(esc, DESCRIPTORES).exacto, false);
  });
  it("points a 422 at the lever the message names, and the missing-data error stays general", () => {
    assert.deepEqual(palancasDelError("palancas", "El valor de «arancel» debe estar entre -30 y 30.", ["arancel", "becas_propias"]), ["arancel"]);
    assert.deepEqual(palancasDelError("palancas", "No hay datos de ingresos cargados.", ["arancel"]), []);
  });
});

describe("estado y escenario", () => {
  it("starts with the five levers at 0 in their first unit", () => {
    const e = estadosIniciales(DESCRIPTORES);
    assert.deepEqual(e.map((x) => x.tipo), ["matricula_nueva", "vacantes", "retencion_primer_anio", "salida_posterior", "egreso_oportuno"]);
    assert.ok(e.every((x) => x.valor === "0"));
    assert.equal(e[0].unidad, "absoluto");
  });
  it("defaults the intake lever to % for a group scope and to persons for one program", () => {
    assert.equal(estadosIniciales(DESCRIPTORES, true)[0].unidad, "porcentaje");
    assert.equal(estadosIniciales(DESCRIPTORES, false)[0].unidad, "absoluto");
    assert.equal(esGrupal(UCN), true);
    assert.equal(esGrupal(alcanceDe("facultad", "Ingenieria")), true);
    assert.equal(esGrupal(alcanceDe("carreras", "A")), false);
  });
  it("tells how many programs a group lever reaches, each with the full value", () => {
    const d = desc("matricula_nueva", ["absoluto", "porcentaje"], { carreras: 12 });
    assert.equal(alcanceDeLaPalanca(d, true), "12 carreras · por carrera");
    assert.equal(alcanceDeLaPalanca({ ...d, carreras: 1 }, true), "1 carrera");
    assert.equal(alcanceDeLaPalanca(d, false), null);
    assert.equal(alcanceDeLaPalanca(desc("vacantes", ["personas"]), true), null);
  });
  it("bounds the absolute intake per program and the % levers by their range", () => {
    const d = desc("matricula_nueva", ["absoluto", "porcentaje"], { minimo: -50, maximo: 50, absoluto_maximo: 1.5 });
    assert.deepEqual(limitesValor(d, "absoluto"), { min: -1.5, max: 1.5 });
    assert.deepEqual(limitesValor(d, "porcentaje"), { min: -50, max: 50 });
    assert.equal(limitesValor({ ...d, absoluto_maximo: null }, "absoluto"), null);
  });
  it("sends no levers when every value is 0 (the base scenario)", () => {
    const esc = construirEscenario({ nombre: "x", alcance: UCN, horizonte: 10, estados: estadosIniciales(DESCRIPTORES), aniosProyectados: ANIOS });
    assert.deepEqual(esc.palancas, []);
  });
  it("builds a lever over the view scope with its unit and timing", () => {
    const estados = estadosIniciales(DESCRIPTORES).map((e) => (e.tipo === "matricula_nueva" ? { ...e, valor: "10", unidad: "porcentaje" as const, modo: "desde" as const, desde: 2027 } : e));
    const esc = construirEscenario({ nombre: " Mi escenario ", alcance: alcanceDe("carreras", "C1"), horizonte: 10, estados, aniosProyectados: ANIOS });
    assert.equal(esc.nombre, "Mi escenario");
    assert.deepEqual(esc.palancas, [{ tipo: "matricula_nueva", alcance: { tipo: "carreras", valores: ["C1"] }, valor: 10, unidad: "porcentaje", aplicacion: { modo: "desde", desde: 2027, hasta: null } }]);
  });
  it("keeps the years inside the projected ones and 'hasta' after 'desde'", () => {
    const estados = estadosIniciales(DESCRIPTORES).map((e) => (e.tipo === "retencion_primer_anio" ? { ...e, valor: "3", modo: "gradual" as const, desde: 2040, hasta: 2020 } : e));
    const ap = construirEscenario({ nombre: "x", alcance: UCN, horizonte: 3, estados, aniosProyectados: aniosProyectados(2026, 3) }).palancas[0].aplicacion;
    assert.deepEqual(ap, { modo: "gradual", desde: 2029, hasta: 2029 });
    assert.equal(ajustarAnio(null, ANIOS), 2027);
  });
  it("reads decimal commas and treats junk as 0", () => {
    assert.equal(valorNumerico("2,5"), 2.5);
    assert.equal(valorNumerico("-3"), -3);
    assert.equal(valorNumerico(""), 0);
    assert.equal(valorNumerico("abc"), 0);
  });
  it("falls back to a title when the name is empty", () => {
    assert.equal(construirEscenario({ nombre: "  ", alcance: UCN, horizonte: 5, estados: [], aniosProyectados: [] }).nombre, "Escenario");
  });
});

describe("huellas", () => {
  const estados = estadosIniciales(DESCRIPTORES).map((e) => (e.tipo === "salida_posterior" ? { ...e, valor: "5" } : e));
  const a = construirEscenario({ nombre: "A", alcance: UCN, horizonte: 10, estados, aniosProyectados: ANIOS });
  it("the name does not change the calculation print but changes the full one", () => {
    const b = { ...a, nombre: "B" };
    assert.equal(huellaCalculo(a), huellaCalculo(b));
    assert.notEqual(huellaCompleta(a), huellaCompleta(b));
  });
  it("treats null and missing timing years the same", () => {
    const b = { ...a, palancas: a.palancas.map((p) => ({ ...p, aplicacion: { modo: p.aplicacion.modo } })) };
    assert.equal(huellaCalculo(a), huellaCalculo(b));
  });
  it("a changed value changes the calculation print", () => {
    assert.notEqual(huellaCalculo(a), huellaCalculo({ ...a, palancas: a.palancas.map((p) => ({ ...p, valor: 6 })) }));
  });
});

describe("desdeEscenario", () => {
  it("round-trips a scenario built by the form", () => {
    const estados = estadosIniciales(DESCRIPTORES).map((e) => (e.tipo === "egreso_oportuno" ? { ...e, valor: "2", modo: "gradual" as const, desde: 2028, hasta: 2030 } : e));
    const esc = construirEscenario({ nombre: "x", alcance: UCN, horizonte: 10, estados, aniosProyectados: ANIOS });
    const { estados: vuelta, exacto } = desdeEscenario(esc, DESCRIPTORES);
    assert.equal(exacto, true);
    assert.equal(huellaCalculo(construirEscenario({ nombre: "x", alcance: UCN, horizonte: 10, estados: vuelta, aniosProyectados: ANIOS })), huellaCalculo(esc));
  });
  it("flags levers the form cannot represent", () => {
    const base = construirEscenario({ nombre: "x", alcance: UCN, horizonte: 10, estados: [], aniosProyectados: ANIOS });
    const otro = { tipo: "salida_posterior" as const, alcance: alcanceDe("sede", "Coquimbo"), valor: 5, unidad: "porcentaje" as const, aplicacion: { modo: "inmediata" as const } };
    assert.equal(desdeEscenario({ ...base, palancas: [otro] }, DESCRIPTORES).exacto, false);
    const igual = { ...otro, alcance: UCN };
    assert.equal(desdeEscenario({ ...base, palancas: [igual, igual] }, DESCRIPTORES).exacto, false);
  });
});

describe("alcance y vacantes", () => {
  const catalogo = [prog("A", "Ingeniería", "Antofagasta"), prog("B", "Ingeniería", "Coquimbo"), prog("C", "Salud", "Coquimbo")];
  it("lists the programs of each scope", () => {
    assert.deepEqual(codigosDelAlcance(catalogo, UCN), ["A", "B", "C"]);
    assert.deepEqual(codigosDelAlcance(catalogo, alcanceDe("sede", "Coquimbo")), ["B", "C"]);
    assert.deepEqual(codigosDelAlcance(catalogo, alcanceDe("facultad", "Ingeniería")), ["A", "B"]);
    assert.deepEqual(codigosDelAlcance(catalogo, alcanceDe("carreras", "C")), ["C"]);
  });
  it("offers the vacancy steps of at least one program of the scope, without the 0 and sorted", () => {
    assert.deepEqual(pasosDelAlcance([10, 0, -5, 5]), [-5, 5, 10]);
    assert.equal(pasosDelAlcance([0]), null);
    assert.equal(pasosDelAlcance([]), null);
    assert.equal(pasosDelAlcance(null), null);
    assert.equal(pasosDelAlcance(undefined), null);
  });
});

describe("errores 422 junto a su palanca", () => {
  const activas = ["matricula_nueva", "vacantes", "salida_posterior"] as const;
  it("matches the lever named in the message", () => {
    assert.deepEqual(palancasDelError("palancas", "El valor de «salida_posterior» debe estar entre -50 y 50.", activas), ["salida_posterior"]);
  });
  it("marks both levers of an intake conflict", () => {
    assert.deepEqual(palancasDelError("palancas", "La carrera C1 tiene vacantes y matrícula nueva en 2027; use solo una de las dos.", activas), ["matricula_nueva", "vacantes"]);
  });
  it("marks vacancies when the program has no steps", () => {
    assert.deepEqual(palancasDelError("palancas", "La carrera X no tiene tramos de vacantes disponibles.", activas), ["vacantes"]);
  });
  it("marks vacancies when no program of the scope has the step", () => {
    assert.deepEqual(palancasDelError("palancas", "Ninguna carrera del alcance tiene un tramo de vacantes con variación 7.", activas), ["vacantes"]);
  });
  it("has no lever for other fields or unmatched messages (general message)", () => {
    assert.deepEqual(palancasDelError("realizaciones", "El número de realizaciones debe estar entre 1 y 1000.", activas), []);
    assert.deepEqual(palancasDelError("palancas", "El año «desde» debe estar entre 2027 y 2036.", activas), []);
  });
});

describe("deslizadores", () => {
  it("take the range and step from the same limits as the numeric field", () => {
    assert.deepEqual(configDeslizador({ min: -30, max: 30 }, "porcentaje"), { min: -30, max: 30, paso: 1, cero: 0.5 });
    assert.deepEqual(configDeslizador({ min: -10, max: 10 }, "pp"), { min: -10, max: 10, paso: 0.5, cero: 0.5 });
    assert.deepEqual(configDeslizador({ min: -20, max: 60 }, "absoluto"), { min: -20, max: 60, paso: 1, cero: 0.25 });
  });
  it("have no slider without limits or with an empty range, and put the zero tick at an end when 0 is not inside", () => {
    assert.equal(configDeslizador(null, "pp"), null);
    assert.equal(configDeslizador({ min: 5, max: 5 }, "pp"), null);
    assert.equal(configDeslizador({ min: 0, max: 40 }, "porcentaje")?.cero, 0);
    assert.equal(configDeslizador({ min: -40, max: 0 }, "porcentaje")?.cero, 1);
  });
  it("show the field text clamped to the range, and 0 when it is not a number", () => {
    const c = configDeslizador({ min: -10, max: 10 }, "pp")!;
    assert.equal(valorDeslizador("3,5", c), 3.5);
    assert.equal(valorDeslizador("40", c), 10);
    assert.equal(valorDeslizador("-40", c), -10);
    assert.equal(valorDeslizador("", c), 0);
    assert.equal(valorDeslizador("abc", c), 0);
  });
  it("read the value with sign and unit", () => {
    assert.equal(textoLectura(3, "porcentaje"), "+3 %");
    assert.equal(textoLectura(-1.5, "pp"), "−1,5 puntos");
    assert.equal(textoLectura(0, "absoluto"), "0 personas");
    assert.equal(textoLectura(20, "absoluto"), "+20 personas");
  });
  it("map the vacancy steps to a slider over their index, with 0 in its place", () => {
    const t = tramosVacantes([10, -5, 5, -10, 0]);
    assert.deepEqual(t, [-10, -5, 0, 5, 10]);
    assert.deepEqual(tramosVacantes([5, 10]), [0, 5, 10]);
    assert.equal(indiceTramo("5", t), 3);
    assert.equal(indiceTramo("0", t), 2);
    assert.equal(indiceTramo("7", t), 2);
    assert.equal(indiceTramo("", t), 2);
    assert.equal(valorDeTramo(0, t), "-10");
    assert.equal(valorDeTramo(2, t), "0");
    assert.equal(valorDeTramo(99, t), "10");
    assert.equal(valorDeTramo(-3, t), "-10");
  });
});

describe("bloqueoIngreso", () => {
  const est = (tipo: string, valor: string) => ({ tipo, valor, unidad: "porcentaje", aplicacion: { modo: "inmediata" } }) as unknown as Parameters<typeof bloqueoIngreso>[0][number];
  it("locks vacantes while matricula_nueva is active, and the other way round", () => {
    const estados = [est("matricula_nueva", "10"), est("vacantes", "0")];
    assert.equal(bloqueoIngreso(estados, "vacantes"), "matricula_nueva");
    assert.equal(bloqueoIngreso(estados, "matricula_nueva"), null);
    assert.equal(bloqueoIngreso([est("matricula_nueva", "0"), est("vacantes", "5")], "matricula_nueva"), "vacantes");
  });
  it("locks nothing when neither or both are active, or for other variables", () => {
    assert.equal(bloqueoIngreso([est("matricula_nueva", "0"), est("vacantes", "0")], "vacantes"), null);
    const ambas = [est("matricula_nueva", "10"), est("vacantes", "5")];
    assert.equal(bloqueoIngreso(ambas, "vacantes"), null);
    assert.equal(bloqueoIngreso(ambas, "matricula_nueva"), null);
    assert.equal(bloqueoIngreso([est("matricula_nueva", "10")], "retencion_primer_anio"), null);
  });
});
