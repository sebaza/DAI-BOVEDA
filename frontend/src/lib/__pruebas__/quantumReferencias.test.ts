// Tests of the historical references and observed band of the levers (D139, pure functions).
import assert from "node:assert/strict";
import { describe, it } from "node:test";

import type { CatalogoPrograma, HistoricoPalanca, PalancaDescriptor } from "../quantum";
import {
  alcanceDe, aniosProyectados, bandaObservada, configDeslizador, construirEscenario, desdeEscenario, estaActiva, estadosIniciales, etiquetaAlcance, huellaCalculo,
  opcionesReferencia, textoBandaObservada, textoLectura, textoPromedioReferencia, textoReferenciaActiva, textoTasaResultante, tasaResultante,
} from "../quantumPalancas";

const historico = (extra: Partial<HistoricoPalanca> = {}): HistoricoPalanca => ({
  minimo: -4, maximo: 3, desde: 2015, hasta: 2025, anios: [], poco_firme: false, referencias: { mejor: 2.1, peor: -3.4, reciente: 0.5 }, ...extra,
});
const desc = (tipo: string, unidades: string[], extra: Partial<PalancaDescriptor> = {}): PalancaDescriptor => ({ tipo, unidades, minimo: null, maximo: null, supuesto_efecto: false, pasos: null, carreras: null, absoluto_maximo: null, ...extra });
const RET = desc("retencion_primer_anio", ["pp"], { minimo: -10, maximo: 10, base: 81, historico: historico() });
const SAL = desc("salida_posterior", ["porcentaje"], { minimo: -50, maximo: 50, base: 3.2, historico: historico({ minimo: -20, maximo: 15, referencias: { mejor: -12, peor: 9, reciente: -2 } }) });
const EGR = desc("egreso_oportuno", ["pp"], { minimo: -10, maximo: 10, base: 40, historico: historico({ poco_firme: true, referencias: null }) });
const DESCRIPTORES = [desc("matricula_nueva", ["absoluto", "porcentaje"]), desc("vacantes", ["personas"]), RET, SAL, EGR];
const ANIOS = aniosProyectados(2026, 10);
const UCN = alcanceDe("ucn", "");
const con = (tipo: string, parche: Record<string, unknown>) => estadosIniciales(DESCRIPTORES).map((e) => (e.tipo === tipo ? { ...e, ...parche } : e));

describe("referencia en el escenario", () => {
  it("sends valor 0 and the reference, and counts the lever as active", () => {
    const estados = con("retencion_primer_anio", { referencia: "mejor", valor: "5" });
    const esc = construirEscenario({ nombre: "x", alcance: UCN, horizonte: 10, estados, aniosProyectados: ANIOS });
    assert.equal(esc.palancas.length, 1);
    assert.equal(esc.palancas[0].referencia, "mejor");
    assert.equal(esc.palancas[0].valor, 0);
  });
  it("omits the key when there is no reference", () => {
    const esc = construirEscenario({ nombre: "x", alcance: UCN, horizonte: 10, estados: con("retencion_primer_anio", { valor: "3" }), aniosProyectados: ANIOS });
    assert.equal("referencia" in esc.palancas[0], false);
    assert.equal(esc.palancas[0].valor, 3);
  });
  it("round-trips through a saved scenario", () => {
    const esc = construirEscenario({ nombre: "x", alcance: UCN, horizonte: 10, estados: con("salida_posterior", { referencia: "peor" }), aniosProyectados: ANIOS });
    const { estados, exacto } = desdeEscenario(JSON.parse(JSON.stringify(esc)), DESCRIPTORES);
    assert.equal(exacto, true);
    const e = estados.find((x) => x.tipo === "salida_posterior")!;
    assert.equal(e.referencia, "peor");
    assert.equal(e.valor, "0");
    assert.equal(estados.find((x) => x.tipo === "retencion_primer_anio")!.referencia ?? null, null);
  });
  it("changes the calculation fingerprint", () => {
    const base = construirEscenario({ nombre: "x", alcance: UCN, horizonte: 10, estados: con("retencion_primer_anio", { referencia: "mejor" }), aniosProyectados: ANIOS });
    const otra = construirEscenario({ nombre: "x", alcance: UCN, horizonte: 10, estados: con("retencion_primer_anio", { referencia: "peor" }), aniosProyectados: ANIOS });
    assert.notEqual(huellaCalculo(base), huellaCalculo(otra));
  });
  it("estaActiva: a value or a reference", () => {
    assert.equal(estaActiva({ valor: "0" }), false);
    assert.equal(estaActiva({ valor: "2" }), true);
    assert.equal(estaActiva({ valor: "0", referencia: "reciente" }), true);
    assert.equal(estaActiva({ valor: "0", referencia: null }), false);
  });
  it("reads the active reference", () => {
    assert.equal(textoReferenciaActiva("retencion_primer_anio", "mejor"), "Retención de primer año: mejor año de cada carrera");
    assert.equal(textoReferenciaActiva("salida_posterior", "peor"), "Salida posterior: peor año de cada carrera");
    assert.equal(textoReferenciaActiva("salida_posterior", "reciente"), "Salida posterior: promedio de los últimos 3 años");
  });
  it("offers Manual and the three references, excluding the pandemic", () => {
    const o = opcionesReferencia();
    assert.deepEqual(o.map((x) => x.valor), ["", "mejor", "peor", "reciente"]);
    assert.deepEqual(o.map((x) => x.texto), ["Manual", "Mejor año de cada carrera", "Peor año de cada carrera", "Promedio de los últimos 3 años"]);
  });
});

describe("tasa resultante", () => {
  it("adds points to the retention and clamps to 0-100", () => {
    assert.equal(tasaResultante(RET, 5), 86);
    assert.equal(tasaResultante(RET, 30), 100);
    assert.equal(tasaResultante(RET, -90), 0);
  });
  it("scales the exit hazard multiplicatively", () => {
    assert.ok(Math.abs(tasaResultante(SAL, -6.25)! - 3.0) < 1e-9);
    assert.equal(tasaResultante(SAL, -100), 0);
  });
  it("is null without a base", () => {
    assert.equal(tasaResultante(desc("matricula_nueva", ["absoluto"]), 5), null);
    assert.equal(tasaResultante({ ...RET, base: null }, 5), null);
  });
  it("writes the reading with the scope label", () => {
    assert.equal(textoTasaResultante(RET, 5, "UCN"), "UCN: 81 % → 86 %");
    assert.equal(textoTasaResultante(RET, 0, "UCN"), "UCN: 81 %");
    assert.equal(textoTasaResultante(SAL, -6.25, "UCN"), "UCN: 3,2 % → 3,0 % por semestre");
    assert.equal(textoTasaResultante(SAL, 0, "UCN"), "UCN: 3,2 % por semestre");
    assert.equal(textoTasaResultante({ ...RET, base: null }, 5, "UCN"), null);
  });
  it("writes the scope average of a reference", () => {
    assert.equal(textoPromedioReferencia(RET, "mejor", "UCN"), "En el alcance, en promedio: +2,1 puntos (UCN: 81 % → 83,1 %)");
    assert.equal(textoPromedioReferencia(SAL, "mejor", "UCN"), "En el alcance, en promedio: −12 % (UCN: 3,2 % → 2,8 % por semestre)");
    assert.equal(textoPromedioReferencia({ ...RET, base: null }, "peor", "UCN"), "En el alcance, en promedio: −3,4 puntos");
    assert.equal(textoPromedioReferencia({ ...RET, historico: null }, "peor", "UCN"), null);
  });
});

describe("franja observada del deslizador", () => {
  const cfg = configDeslizador({ min: -10, max: 10 }, "pp")!;
  it("uses the same math as the zero mark: fractions of the range", () => {
    const b = bandaObservada(historico(), cfg)!;
    assert.ok(Math.abs(b.izquierda - 0.3) < 1e-9);
    assert.ok(Math.abs(b.ancho - 0.35) < 1e-9);
  });
  it("is clipped to the slider range", () => {
    const b = bandaObservada(historico({ minimo: -20, maximo: 3 }), cfg)!;
    assert.equal(b.izquierda, 0);
    assert.ok(Math.abs(b.ancho - 0.65) < 1e-9);
    assert.equal(bandaObservada(historico({ minimo: 12, maximo: 15 }), cfg), null);
  });
  it("is null without history or slider", () => {
    assert.equal(bandaObservada(null, cfg), null);
    assert.equal(bandaObservada(historico(), null), null);
  });
  it("captions the observed years and band", () => {
    assert.equal(textoBandaObservada(historico(), "pp"), "Observado 2015–2025: de −4 a +3 puntos");
    assert.equal(textoBandaObservada(historico({ minimo: -20, maximo: 15 }), "porcentaje"), "Observado 2015–2025: de −20 a +15 %");
    assert.equal(textoBandaObservada(historico({ poco_firme: true }), "pp"), "Observado 2015–2025: de −4 a +3 puntos (poco firme: pocos años con datos completos)");
  });
});

describe("etiqueta del alcance", () => {
  const cat: CatalogoPrograma[] = [{ cod_programa: "8616", nombre: "Ingeniería Civil", facultad: "Ingeniería", sede: "Antofagasta", duracion_nominal_sem: 10, fuente: null }];
  it("names the scope", () => {
    assert.equal(etiquetaAlcance(UCN, cat), "UCN");
    assert.equal(etiquetaAlcance(alcanceDe("facultad", "Ingeniería"), cat), "Ingeniería");
    assert.equal(etiquetaAlcance(alcanceDe("carreras", "8616"), cat), "Ingeniería Civil");
    assert.equal(etiquetaAlcance(alcanceDe("carreras", "9999"), cat), "9999");
    assert.equal(etiquetaAlcance({ tipo: "carreras", valores: ["8616", "9999"] }, cat), "2 carreras");
    assert.equal(etiquetaAlcance({ tipo: "sede", valores: ["A", "B"] }, cat), "2 sedes");
  });
  it("keeps textoLectura as before", () => {
    assert.equal(textoLectura(3, "pp"), "+3 puntos");
  });
});
