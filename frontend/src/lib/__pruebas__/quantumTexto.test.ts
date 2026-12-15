// Tests of the text-to-scenario logic of DAI Quantum (D144): from the assistant's proposal to the form state, with edits and revalidation.
import assert from "node:assert/strict";
import { describe, it } from "node:test";

import type { CatalogoPrograma, PalancaDescriptor, PropuestaTexto, SugerenciaTexto } from "../quantum";
import { aniosProyectados, construirEscenario, desdeEscenario, huellaCalculo, huellaCompleta } from "../quantumPalancas";
import {
  MAX_TEXTOS, alternarMarca, armarDesdePropuesta, editarValor, estadoInicial, etiquetaAlcanceSugerencia, etiquetaMomento, evaluar, grupos, lineaRelativo, lineaResultado,
  propuestaParaSeguir, puedeSeguir, seleccionadas, ultimosTextos, valorTexto,
} from "../quantumTexto";

const d = (tipo: string, unidades: string[], extra: Partial<PalancaDescriptor> = {}): PalancaDescriptor => ({ tipo, unidades, minimo: null, maximo: null, supuesto_efecto: false, pasos: null, carreras: null, absoluto_maximo: null, ...extra });
const DESC = [
  d("matricula_nueva", ["absoluto", "porcentaje"], { minimo: -50, maximo: 50, absoluto_maximo: 40 }), d("vacantes", ["personas"]),
  d("retencion_primer_anio", ["pp"], { minimo: -20, maximo: 20 }), d("salida_posterior", ["porcentaje"], { minimo: -50, maximo: 50 }),
  d("arancel", ["porcentaje"], { minimo: -30, maximo: 30 }), d("cobertura_gratuidad", ["pp"], { minimo: -20, maximo: 20 }),
];
const UCN = { tipo: "ucn" as const, valores: [] as string[] };
const AP = { modo: "inmediata" as const, desde: null, hasta: null };
const sug = (id: string, extra: Partial<SugerenciaTexto> = {}): SugerenciaTexto => ({
  id, tipo: "arancel", origen: "supuesto", frase: "sube el arancel", porque: "porque sí", alternativa: null, valor: 5, unidad: "porcentaje", alcance: UCN, aplicacion: AP,
  valor_pedido: 5, relativo: false, base: null, resultante: null, problema: null, codigo_problema: null, carreras: null, con_historia: true, ...extra,
});
const prop = (sugerencias: SugerenciaTexto[], extra: Partial<PropuestaTexto> = {}): PropuestaTexto => ({ nombre: "Propuesta", resumen: "r", sugerencias, sin_variable: [], conflicto: null, modelo: "m", ...extra });
const CON_PROBLEMA = { problema: "Fuera de rango.", codigo_problema: "fuera_de_rango" as const };
const prog = (cod: string, nombre: string): CatalogoPrograma => ({ cod_programa: cod, nombre, facultad: "F", sede: "S", duracion_nominal_sem: 10, fuente: null });

describe("estadoInicial", () => {
  it("checks a suggestion only when it has no problem and shows its value with a decimal comma", () => {
    const e = estadoInicial(prop([sug("a", { valor: -14.9, unidad: "pp", tipo: "retencion_primer_anio" }), sug("b", CON_PROBLEMA)]));
    assert.deepEqual(e.sugerencias.map((s) => [s.id, s.marcada, s.textoValor]), [["a", true, "-14,9"], ["b", false, "5"]]);
  });
});

describe("evaluar", () => {
  it("accepts a valid value and rejects 0 and non numeric text", () => {
    const [s] = estadoInicial(prop([sug("a")])).sugerencias;
    assert.equal(evaluar(s, DESC).aplicable, true);
    assert.equal(evaluar({ ...s, textoValor: "0" }, DESC).aplicable, false);
    assert.equal(evaluar({ ...s, textoValor: "" }, DESC).aplicable, false);
    assert.equal(evaluar({ ...s, textoValor: "abc" }, DESC).aplicable, false);
    assert.equal(evaluar({ ...s, textoValor: "3,5" }, DESC).valor, 3.5);
  });
  it("makes an out-of-range suggestion applicable once the value is inside the range, and checks it", () => {
    let p = estadoInicial(prop([sug("a", { valor: 45, ...CON_PROBLEMA })]));
    assert.equal(evaluar(p.sugerencias[0], DESC).aplicable, false);
    assert.equal(evaluar(p.sugerencias[0], DESC).problema, "El valor debe estar entre −30 y 30 %.");
    p = editarValor(p, "a", "25", DESC);
    assert.equal(evaluar(p.sugerencias[0], DESC).aplicable, true);
    assert.equal(p.sugerencias[0].marcada, true);
    p = editarValor(p, "a", "31", DESC);
    assert.equal(evaluar(p.sugerencias[0], DESC).aplicable, false);
    assert.equal(p.sugerencias[0].marcada, false);
  });
  it("rejects a value that goes outside the range after an edit even if the server accepted the original", () => {
    const p = editarValor(estadoInicial(prop([sug("a")])), "a", "40", DESC);
    assert.equal(evaluar(p.sugerencias[0], DESC).aplicable, false);
  });
  it("never lets a not-applicable suggestion be checked, whatever its value", () => {
    let p = estadoInicial(prop([sug("a", { problema: "No existe.", codigo_problema: "no_aplicable" })]));
    p = editarValor(p, "a", "3", DESC);
    assert.equal(evaluar(p.sugerencias[0], DESC).aplicable, false);
    assert.equal(alternarMarca(p, "a", DESC).sugerencias[0].marcada, false);
  });
  it("does not check the range of vacantes nor of matricula_nueva in persons: the engine validates", () => {
    const v = estadoInicial(prop([sug("v", { tipo: "vacantes", unidad: "personas", valor: 5 }), sug("m", { tipo: "matricula_nueva", unidad: "absoluto", valor: 500 })]));
    assert.equal(evaluar(v.sugerencias[0], DESC).aplicable, true);
    assert.equal(evaluar({ ...v.sugerencias[1], textoValor: "500" }, DESC).aplicable, true);
  });
  it("keeps an out-of-range vacantes/persons suggestion out until its value is edited", () => {
    const p = estadoInicial(prop([sug("m", { tipo: "matricula_nueva", unidad: "absoluto", valor: 500, ...CON_PROBLEMA })]));
    assert.equal(evaluar(p.sugerencias[0], DESC).aplicable, false);
    assert.equal(evaluar(editarValor(p, "m", "20", DESC).sugerencias[0], DESC).aplicable, true);
  });
  it("is not applicable when the variable is not offered by this data version", () => {
    const [s] = estadoInicial(prop([sug("p", { tipo: "planta_academica" })])).sugerencias;
    assert.equal(evaluar(s, DESC).aplicable, false);
  });
  it("recomputes the result locally: points are clipped to 0..100, salida multiplies, others keep the server's", () => {
    const pp = estadoInicial(prop([sug("a", { tipo: "retencion_primer_anio", unidad: "pp", valor: -5, base: 49.7, resultante: 44.7 })])).sugerencias[0];
    assert.equal(evaluar({ ...pp, textoValor: "-10" }, DESC).resultante, 39.7);
    assert.equal(evaluar({ ...pp, textoValor: "20" }, DESC).resultante, 69.7);
    const alta = { ...pp, base: 95, textoValor: "20" };
    assert.equal(evaluar(alta, DESC).resultante, 100);
    const sal = estadoInicial(prop([sug("s", { tipo: "salida_posterior", valor: -20, base: 5, resultante: 4 })])).sugerencias[0];
    assert.equal(evaluar({ ...sal, textoValor: "10" }, DESC).resultante, 5.5);
    const otra = estadoInicial(prop([sug("o", { base: null, resultante: null })])).sugerencias[0];
    assert.equal(evaluar(otra, DESC).resultante, null);
  });
});

describe("selection and follow-up", () => {
  const p0 = estadoInicial(prop([sug("a"), sug("b", { tipo: "cobertura_gratuidad", unidad: "pp", valor: -3 }), sug("c", CON_PROBLEMA), sug("d")], { conflicto: "x" }));
  it("lists only the checked and applicable suggestions", () => {
    assert.deepEqual(seleccionadas(p0, DESC).map((s) => s.id), ["a", "b", "d"]);
    const q = alternarMarca(p0, "b", DESC);
    assert.deepEqual(seleccionadas(q, DESC).map((s) => s.id), ["a", "d"]);
    assert.deepEqual(seleccionadas(editarValor(q, "a", "0", DESC), DESC).map((s) => s.id), ["d"]);
  });
  it("sends back only what the user kept, with the edited values and no problem", () => {
    const q = editarValor(alternarMarca(p0, "d", DESC), "a", "7,5", DESC);
    const env = propuestaParaSeguir(q, DESC);
    assert.deepEqual(env.sugerencias.map((s) => [s.id, s.valor, s.problema, s.codigo_problema]), [["a", 7.5, null, null], ["b", -3, null, null]]);
    assert.equal(env.sugerencias[0].relativo, false);
    assert.equal(env.sugerencias[0].valor_pedido, null);
    assert.equal(env.nombre, "Propuesta");
    assert.equal(env.conflicto, "x");
  });
  it("keeps the relative interpretation of a value that was not edited", () => {
    const rel = estadoInicial(prop([sug("r", { tipo: "cobertura_gratuidad", unidad: "pp", valor: -14.9, valor_pedido: -30, relativo: true, base: 49.7, resultante: 34.8 })]));
    const env = propuestaParaSeguir(rel, DESC);
    assert.equal(env.sugerencias[0].relativo, true);
    assert.equal(env.sugerencias[0].valor_pedido, -30);
  });
  it("keeps the last 9 previous texts and asks to start over at 10", () => {
    const t = Array.from({ length: 12 }, (_, i) => `t${i}`);
    assert.deepEqual(ultimosTextos(t), t.slice(3));
    assert.deepEqual(ultimosTextos(["a"]), ["a"]);
    assert.equal(MAX_TEXTOS, 10);
    assert.equal(puedeSeguir(t.slice(0, 9)), true);
    assert.equal(puedeSeguir(t.slice(0, 10)), false);
  });
});

describe("armarDesdePropuesta", () => {
  const ANIOS = aniosProyectados(2026, 10);
  const vista = { alcance: UCN, horizonte: 10, anios: ANIOS };
  it("builds the form state from the checked suggestions: view scope -> main adjustment, other scopes -> additional adjustment", () => {
    const p = estadoInicial(prop([
      sug("a", { tipo: "arancel", valor: 8 }),
      sug("b", { tipo: "retencion_primer_anio", unidad: "pp", valor: 3, alcance: { tipo: "facultad", valores: ["Ingeniería"] }, aplicacion: { modo: "gradual", desde: 2026, hasta: 2028 } }),
      sug("c", { tipo: "cobertura_gratuidad", unidad: "pp", valor: -2, ...CON_PROBLEMA }),
    ]));
    const r = armarDesdePropuesta(p, DESC, vista, ["texto"]);
    assert.equal(r.cantidad, 2);
    const arancel = r.estados.find((e) => e.tipo === "arancel")!;
    assert.equal(arancel.valor, "8");
    assert.equal(arancel.extras, undefined);
    const ret = r.estados.find((e) => e.tipo === "retencion_primer_anio")!;
    assert.equal(ret.valor, "0");
    assert.deepEqual(ret.extras?.map((x) => [x.destino.tipo, x.destino.valores, x.valor, x.modo, x.desde, x.hasta]), [["facultad", ["Ingeniería"], "3", "gradual", 2026, 2028]]);
    assert.equal(r.estados.find((e) => e.tipo === "cobertura_gratuidad")!.valor, "0");
  });
  it("names the scenario with the proposal's name and builds origen_texto from the checked suggestions only, with their final values", () => {
    const p = editarValor(estadoInicial(prop([sug("a", { alternativa: "otra" }), sug("b", { tipo: "cobertura_gratuidad", unidad: "pp", valor: -3, origen: "dicho" }), sug("c", CON_PROBLEMA)],
      { sin_variable: [{ frase: "f", motivo: "m" }], modelo: "claude-x" })), "a", "6", DESC);
    const r = armarDesdePropuesta(alternarMarca(p, "b", DESC), DESC, vista, ["uno", "dos"]);
    assert.equal(r.nombre, "Propuesta");
    assert.deepEqual(r.origen, {
      textos: ["uno", "dos"],
      sugerencias: [{ tipo: "arancel", alcance: UCN, valor: 6, unidad: "porcentaje", aplicacion: AP, origen: "supuesto", frase: "sube el arancel", porque: "porque sí", alternativa: "otra" }],
      sin_variable: [{ frase: "f", motivo: "m" }], modelo: "claude-x",
    });
  });
  it("round-trips through construirEscenario with origen_texto without changing the calculation fingerprint", () => {
    const p = estadoInicial(prop([sug("a", { valor: 8 })]));
    const r = armarDesdePropuesta(p, DESC, vista, ["x"]);
    const params = { nombre: r.nombre, alcance: UCN, horizonte: 10, estados: r.estados, aniosProyectados: ANIOS };
    const sin = construirEscenario(params);
    const con = construirEscenario({ ...params, origenTexto: r.origen });
    assert.equal("origen_texto" in sin, false);
    assert.deepEqual(con.origen_texto, r.origen);
    assert.equal(huellaCalculo(sin), huellaCalculo(con));
    assert.notEqual(huellaCompleta(sin), huellaCompleta(con));
    assert.deepEqual(con.palancas.map((x) => [x.tipo, x.valor]), [["arancel", 8]]);
    assert.equal(desdeEscenario(con, DESC).exacto, true);
  });
  it("huellaCompleta ignores key order and null-vs-absent optional fields of origen_texto (a saved scenario must not look modified)", () => {
    const base = construirEscenario({ nombre: "n", alcance: UCN, horizonte: 10, estados: [], aniosProyectados: ANIOS });
    const a = { ...base, origen_texto: { textos: ["t"], sugerencias: [{ tipo: "arancel", alcance: UCN, valor: 1, unidad: "porcentaje", aplicacion: AP, origen: "dicho" as const, frase: "f", porque: "p", alternativa: null }], sin_variable: [], modelo: null } };
    const b = { ...base, origen_texto: { modelo: undefined, sin_variable: [], sugerencias: [{ porque: "p", frase: "f", origen: "dicho" as const, aplicacion: { hasta: null, modo: "inmediata" as const, desde: null }, unidad: "porcentaje", valor: 1, alcance: UCN, tipo: "arancel" }], textos: ["t"] } };
    assert.equal(huellaCompleta(a), huellaCompleta(b as unknown as typeof a));
  });
});

describe("display helpers", () => {
  const [rel] = estadoInicial(prop([sug("r", { tipo: "cobertura_gratuidad", unidad: "pp", valor: -14.9, valor_pedido: -30, relativo: true, base: 49.7, resultante: 34.8 })])).sugerencias;
  it("labels the value, the result and the relative reading", () => {
    assert.equal(valorTexto(rel, -14.9), "−14,9 puntos");
    assert.equal(lineaResultado(rel, evaluar(rel, DESC)), "49,7 % → 34,8 %");
    assert.equal(lineaRelativo(rel, evaluar(rel, DESC)), "−30 % de 49,7 % = −14,9 puntos");
    assert.equal(lineaRelativo({ ...rel, textoValor: "-10" }, evaluar({ ...rel, textoValor: "-10" }, DESC)), null);
    assert.equal(lineaResultado({ ...rel, base: null }, evaluar({ ...rel, base: null }, DESC)), null);
  });
  it("labels the timing", () => {
    assert.equal(etiquetaMomento(AP), "Todo el horizonte");
    assert.equal(etiquetaMomento({ modo: "desde", desde: 2026, hasta: null }), "Desde 2026");
    assert.equal(etiquetaMomento({ modo: "gradual", desde: 2026, hasta: 2028 }), "Gradual, 2026 a 2028");
  });
  it("labels the scope, with up to 6 carreras by name and then «y N más»", () => {
    const cat = Array.from({ length: 9 }, (_, i) => prog(`c${i}`, `Carrera ${i}`));
    assert.equal(etiquetaAlcanceSugerencia(UCN, cat), "UCN");
    assert.equal(etiquetaAlcanceSugerencia({ tipo: "carreras", valores: ["c1"] }, cat), "Carrera 1");
    assert.equal(etiquetaAlcanceSugerencia({ tipo: "carreras", valores: ["c0", "c1"] }, cat), "Carrera 0, Carrera 1");
    assert.equal(etiquetaAlcanceSugerencia({ tipo: "carreras", valores: cat.map((c) => c.cod_programa) }, cat), "Carrera 0, Carrera 1, Carrera 2, Carrera 3, Carrera 4, Carrera 5 y 3 más");
    assert.equal(etiquetaAlcanceSugerencia({ tipo: "facultad", valores: ["Ingeniería"] }, cat), "Ingeniería");
  });
  it("splits dicho and supuesto keeping the order", () => {
    const p = estadoInicial(prop([sug("a", { origen: "supuesto" }), sug("b", { origen: "dicho" }), sug("c", { origen: "supuesto" })]));
    const g = grupos(p);
    assert.deepEqual(g.dicho.map((s) => s.id), ["b"]);
    assert.deepEqual(g.supuesto.map((s) => s.id), ["a", "c"]);
  });
});
