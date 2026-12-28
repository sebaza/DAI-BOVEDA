// Tests of the pure logic of DAI Quantum: scenario defaults, number formats and aviso copy.
import assert from "node:assert/strict";
import { describe, it } from "node:test";

import { escenarioBase, formatoPorcentaje, formatoCifra, formatoDiferencia, formatoMillones, textoAviso, AVISOS_CONOCIDOS } from "../quantum";
import { separarNotas } from "../quantumTablero";
import { QUANTUM_TEXTOS } from "../quantumTextos";

describe("formatoPorcentaje", () => {
  it("turns a share into a percentage with one decimal and decimal comma", () => {
    assert.equal(formatoPorcentaje(0.0161), "1,6 %");
    assert.equal(formatoPorcentaje(0.28), "28,0 %");
    assert.equal(formatoPorcentaje(0), "0,0 %");
  });
});

describe("number format", () => {
  it("uses decimal comma and thousands dot", () => {
    assert.equal(formatoCifra(12345.6), "12.345,6");
    assert.equal(formatoCifra(1234), "1.234");
    assert.equal(formatoCifra(412), "412");
    assert.equal(formatoCifra(-1500.25), "−1.500,3");
  });
  it("formatoDiferencia uses decimal comma and sign", () => {
    assert.equal(formatoDiferencia(412, 3.1), "+412 (+3,1 %)");
    assert.equal(formatoDiferencia(-1250, -2.04), "−1.250 (−2,0 %)");
    assert.equal(formatoDiferencia(0, 0), "0 (0,0 %)");
  });
  it("omits the percentage when it is not defined", () => {
    assert.equal(formatoDiferencia(12, null), "+12");
  });
});

describe("escenarioBase", () => {
  it("base scenario has no levers", () => {
    const esc = escenarioBase({ tipo: "facultad", valores: ["Ingeniería"] }, 5);
    assert.deepEqual(esc.palancas, []);
    assert.equal(esc.horizonte_anios, 5);
    assert.deepEqual(esc.alcance_vista, { tipo: "facultad", valores: ["Ingeniería"] });
    assert.equal(esc.realizaciones, 500);
    assert.ok(esc.nombre.length > 0 && Number.isInteger(esc.semilla));
  });
  it("does not share the scope object with the caller", () => {
    const alcance = { tipo: "carreras" as const, valores: ["1"] };
    const esc = escenarioBase(alcance, 1);
    alcance.valores.push("2");
    assert.deepEqual(esc.alcance_vista.valores, ["1"]);
  });
});

describe("avisos", () => {
  it("every aviso code has copy", () => {
    for (const cod of AVISOS_CONOCIDOS) assert.ok(textoAviso(cod).length > 10, cod);
  });
  it("uses the exact copy of the brief", () => {
    assert.equal(textoAviso("supuesto_efecto"), "El simulador no sabe qué acción logra este cambio: es un supuesto.");
    assert.equal(textoAviso("matricula_no_oficial"), "Matrícula según las definiciones de DAI Neural; no es la cifra oficial (SIES).");
  });
  it("handles the program-prefixed saturated code", () => {
    assert.match(textoAviso("saturada:2310"), /2310/);
    assert.equal(textoAviso("saturada:2310"), QUANTUM_TEXTOS.avisos.saturada.replace("{cod}", "2310"));
  });
  it("explains that a saved scenario without D131 snapshot uses the current vacancy steps", () => {
    assert.ok((AVISOS_CONOCIDOS as readonly string[]).includes("vacantes_d131_vigente"));
    assert.notEqual(textoAviso("vacantes_d131_vigente"), QUANTUM_TEXTOS.avisos.desconocido);
  });
  it("explains that a vacancy step saved before D138 carries no trajectory of its extras", () => {
    assert.ok((AVISOS_CONOCIDOS as readonly string[]).includes("vacantes_sin_trayectoria"));
    assert.notEqual(textoAviso("vacantes_sin_trayectoria"), QUANTUM_TEXTOS.avisos.desconocido);
    assert.match(textoAviso("vacantes_sin_trayectoria"), /tasas promedio/);
  });
  it("explains that titulación was left out where its titles cannot be measured and keeps that notice in sight", () => {
    assert.ok((AVISOS_CONOCIDOS as readonly string[]).includes("titulacion_omitida"));
    assert.match(textoAviso("titulacion_omitida"), /no se aplicó/);
    assert.deepEqual(separarNotas(["titulacion_omitida"]).visibles, ["titulacion_omitida"]);
  });
  it("explains the finance notices, with the program code where there is one", () => {
    assert.notEqual(textoAviso("contable_sin_efecto_matricula"), QUANTUM_TEXTOS.avisos.desconocido);
    assert.match(textoAviso("finanzas_sin_datos:8616"), /8616/);
    assert.match(textoAviso("cobertura_recortada:8616"), /8616/);
    assert.match(textoAviso("vacantes_omitida:8616"), /8616/);
    assert.notEqual(textoAviso("vacantes_omitida:8616"), QUANTUM_TEXTOS.avisos.desconocido);
    assert.notEqual(textoAviso("finanzas_sin_datos:8616"), QUANTUM_TEXTOS.avisos.desconocido);
  });
  it("formats pesos in millions with the comma decimal", () => {
    assert.equal(formatoMillones(12_345_600_000), "12.345,6 M$");
    assert.equal(formatoMillones(0), "0 M$");
    assert.equal(formatoMillones(-1_500_000), "−1,5 M$");
  });
  it("falls back to a neutral text for an unknown code", () => {
    assert.ok(textoAviso("otro").length > 0);
  });
});

describe("avisos de la referencia histórica (D139)", () => {
  it("explains a manual value outside the observed band, naming the variable", () => {
    assert.match(textoAviso("fuera_de_lo_observado:retencion_primer_anio"), /^Retención de primer año: el valor elegido está fuera de lo que la UCN ha mostrado/);
    assert.notEqual(textoAviso("fuera_de_lo_observado:salida_posterior"), QUANTUM_TEXTOS.avisos.desconocido);
  });
  it("names the years of the band when it is given", () => {
    assert.equal(
      textoAviso("fuera_de_lo_observado:retencion_primer_anio", { retencion_primer_anio: { desde: 2015, hasta: 2025 } }),
      "Retención de primer año: el valor elegido está fuera de lo que la UCN ha mostrado entre 2015 y 2025.",
    );
  });
  it("explains a program without usable years, with its code", () => {
    assert.match(textoAviso("referencia_sin_historia:8616"), /8616/);
    assert.notEqual(textoAviso("referencia_sin_historia:8616"), QUANTUM_TEXTOS.avisos.desconocido);
  });
});
