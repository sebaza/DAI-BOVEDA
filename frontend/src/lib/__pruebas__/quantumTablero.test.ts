// Tests of the pure helpers of the «Escenarios» board: KPI strip, grouping of repeated notices, top-N filter of the units table, lever groups.
import assert from "node:assert/strict";
import { describe, it } from "node:test";

import type { Banda, FilaIngresoUnidad, ResultadoFinanzas, Serie } from "../quantum";
import { GRUPOS_PALANCAS, textoRielActivas, agruparAvisos, contextoAvisos, separarNotas, filtrarUnidades, tarjetasKpi } from "../quantumTablero";
import { ORDEN_PALANCAS } from "../quantumPalancas";

const banda = (esperado: number): Banda => ({ esperado, p5: esperado, p50: esperado, p95: esperado, extrapolado: false });
const serie = (matricula: number[], egresos: number[]): Serie => ({
  matricula_activa: matricula.map(banda), ingresos: [], traslados_entrantes: [], egresos: egresos.map(banda), titulados: null, cambio_programa: [], eliminacion: [], dejo_ucn: [],
});
const fin = (extra: Partial<ResultadoFinanzas> = {}): ResultadoFinanzas => ({
  version_finanzas: "f", anio_base: 2024, nota: "", rango: "solo_monte_carlo", ingreso_base: [1e9, 2e9, 3e9].map(banda), ingreso_escenario: [1e9, 2e9, 3.3e9].map(banda),
  ingreso_diferencia: [], no_percibido_base: [0, 0, 100e6], no_percibido_escenario: [0, 0, 90e6], por_pagador: [], unidades: [], conciliacion: {}, ...extra,
});
const r = (finanzas: ResultadoFinanzas | null) => ({
  anios: [2026, 2027, 2028], base: serie([1000, 1010, 1020], [10, 100, 110]), escenario: serie([1000, 1020, 1071], [10, 100, 121]), finanzas,
});

describe("tarjetas KPI", () => {
  it("shows enrollment of the last year and accumulated graduates (the cut year is half a year and is not accumulated), base to scenario", () => {
    const t = tarjetasKpi(r(null));
    assert.deepEqual(t.map((x) => x.id), ["matricula", "egresos"]);
    assert.equal(t[0].etiqueta, "Matrícula 2028");
    assert.equal(t[0].base, "1.020");
    assert.equal(t[0].escenario, "1.071");
    assert.equal(t[0].diferencia, "+51 (+5,0 %)");
    assert.equal(t[1].etiqueta, "Egresos acumulados 2027–2028");
    assert.equal(t[1].base, "210");
    assert.equal(t[1].escenario, "221");
    assert.equal(t[1].diferencia, "+11 (+5,2 %)");
  });
  it("adds accumulated titles after egresses only when asked and measurable", () => {
    const conTit = (s: Serie, xs: number[]): Serie => ({ ...s, titulados: xs.map(banda) });
    const rt = { ...r(null), base: conTit(r(null).base, [5, 80, 90]), escenario: conTit(r(null).escenario, [5, 85, 99]) };
    assert.deepEqual(tarjetasKpi(rt).map((x) => x.id), ["matricula", "egresos"]);
    const t = tarjetasKpi(rt, { titulados: true });
    assert.deepEqual(t.map((x) => x.id), ["matricula", "egresos", "titulados"]);
    assert.equal(t[2].etiqueta, "Titulados acumulados 2027–2028");
    assert.equal(t[2].base, "170");
    assert.equal(t[2].escenario, "184");
    assert.deepEqual(tarjetasKpi(r(null), { titulados: true }).map((x) => x.id), ["matricula", "egresos"]);   // not measurable: no tile
  });
  it("adds the two finance tiles in M$ only when there is a finance block", () => {
    const t = tarjetasKpi(r(fin()));
    assert.deepEqual(t.map((x) => x.id), ["matricula", "egresos", "ingreso", "noPercibido"]);
    assert.equal(t[2].etiqueta, "Ingreso por arancel 2028");
    assert.equal(t[2].base, "3.000");
    assert.equal(t[2].escenario, "3.300");
    assert.equal(t[2].diferencia, "+300 M$ (+10,0 %)");
    assert.equal(t[3].base, "100");
    assert.equal(t[3].diferencia, "−10 M$ (−10,0 %)");
  });
  it("has no percentage when the base is zero and handles a single projected year", () => {
    const t = tarjetasKpi({ ...r(fin({ no_percibido_base: [0], no_percibido_escenario: [5e6] })), anios: [2026] });
    assert.equal(t[3].diferencia, "+5 M$");
  });
});

describe("agruparAvisos", () => {
  it("keeps unique notices as they are and groups the ones repeated per program, with the codes sorted", () => {
    const g = agruparAvisos(["matricula_no_oficial", "finanzas_sin_datos:B2", "finanzas_sin_datos:A1", "cobertura_recortada:C3", "extrapolado"]);
    assert.deepEqual(g.sueltos, ["matricula_no_oficial", "extrapolado"]);
    assert.deepEqual(g.grupos.map((x) => [x.clave, x.codigos]), [["finanzas_sin_datos", ["A1", "B2"]], ["cobertura_recortada", ["C3"]]]);
    assert.equal(g.grupos[0].texto, "2 carreras con montos de facultad o UCN");
    assert.equal(g.grupos[1].texto, "1 carrera con la cobertura de gratuidad limitada a 0–100 %");
  });
  it("groups the programs the vacancy lever skipped, with their own text", () => {
    const g = agruparAvisos(["vacantes_omitida:8193", "vacantes_omitida:8273"], { nombres: new Map([["8193", "Ing. Civil"]]) });
    assert.deepEqual(g.sueltos, []);
    assert.equal(g.grupos[0].clave, "vacantes_omitida");
    assert.equal(g.grupos[0].texto, "2 carreras sin tramo de vacantes para esta variación");
    assert.equal(agruparAvisos(["vacantes_omitida:8193"]).grupos[0].texto, "1 carrera sin tramo de vacantes para esta variación");
    assert.equal(g.grupos[0].explicacion, "No tienen tramos de vacantes de D131 para esa variación (sin postulantes en lista de espera o sin admisión regular); sus ingresos no cambian.");
    assert.deepEqual(g.grupos[0].lista, ["Ing. Civil (8193)", "8273"]);
  });
  it("groups the saturation notices too and drops duplicates", () => {
    const g = agruparAvisos(["saturada:X", "saturada:X", "saturada:Y"]);
    assert.deepEqual(g.sueltos, []);
    assert.deepEqual(g.grupos[0].codigos, ["X", "Y"]);
    assert.match(g.grupos[0].texto, /^2 carreras donde/);
  });
  it("adds the weight of the borrowed amounts to the chip and the explanation, and lists «name (code)»", () => {
    const g = agruparAvisos(["finanzas_sin_datos:8273", "finanzas_sin_datos:8193", "cobertura_recortada:8273"], {
      pesoMontosAjenos: 0.0161, anio: 2036, nombres: new Map([["8273", "Ing. Civil en Construcción"]]),
    });
    const f = g.grupos[0];
    assert.equal(f.texto, "2 carreras con montos de facultad o UCN · 1,6 % del ingreso");
    assert.match(f.explicacion, /^Carreras nuevas o con grupos muy pequeños: los datos de deudas llegan hasta 2024, así que se usó el promedio de su facultad o de la UCN\. Pesan 1,6 % del ingreso por arancel de 2036 en este alcance\.$/);
    assert.deepEqual(f.lista, ["8193", "Ing. Civil en Construcción (8273)"]);
    assert.equal(g.grupos[1].texto, "1 carrera con la cobertura de gratuidad limitada a 0–100 %");  // the weight belongs to the revenue group only
    assert.deepEqual(g.grupos[1].lista, ["Ing. Civil en Construcción (8273)"]);
  });
  it("omits the weight when it is null, absent or the year is unknown", () => {
    for (const ctx of [{ pesoMontosAjenos: null, anio: 2036 }, {}, { pesoMontosAjenos: 0.02, anio: null }]) {
      const f = agruparAvisos(["finanzas_sin_datos:A1"], ctx).grupos[0];
      assert.equal(f.texto, "1 carrera con montos de facultad o UCN");
      assert.ok(!/Pesan?/.test(f.explicacion));
    }
  });
  it("uses the singular verb when one program carries the weight", () => {
    const f = agruparAvisos(["finanzas_sin_datos:8273"], { pesoMontosAjenos: 0.279, anio: 2036 }).grupos[0];
    assert.equal(f.texto, "1 carrera con montos de facultad o UCN · 27,9 % del ingreso");
    assert.match(f.explicacion, / Pesa 27,9 % del ingreso por arancel de 2036 en este alcance\.$/);
  });
  it("builds the context from the run: weight, last projected year and catalog names", () => {
    const cat = [{ cod_programa: "A1", nombre: "Carrera A1", facultad: null, sede: null, duracion_nominal_sem: null, fuente: null }];
    const c = contextoAvisos({ anios: [2026, 2036], finanzas: { ...fin(), peso_montos_ajenos: 0.05 } }, cat);
    assert.equal(c.pesoMontosAjenos, 0.05);
    assert.equal(c.anio, 2036);
    assert.equal(c.nombres?.get("A1"), "Carrera A1");
    assert.deepEqual([contextoAvisos(null, []).pesoMontosAjenos, contextoAvisos(null, []).anio], [null, null]);
  });
  it("is empty without notices", () => {
    assert.deepEqual(agruparAvisos([]), { sueltos: [], grupos: [] });
  });
});

const unidad = (codigo: string, nombre: string, base: number, escenario: number, tipo: "carrera" | "facultad" = "carrera", facultad = "Ingeniería"): FilaIngresoUnidad =>
  ({ tipo, codigo, nombre, facultad, base, escenario });
const unidades = [
  unidad("F1", "Ingeniería", 100, 100, "facultad"), unidad("C1", "Ingeniería Civil", 10, 12), unidad("C2", "Medicina", 20, 20, "carrera", "Ciencias"),
  unidad("C3", "Geología", 5, 1), unidad("C4", "Pedagogía", 7, 7, "carrera", "Educación"),
];

describe("filtrarUnidades", () => {
  it("orders by absolute difference with the base (stable on ties) and cuts at the limit unless everything is requested", () => {
    const corto = filtrarUnidades(unidades, "", false, 2);
    assert.deepEqual(corto.filas.map((u) => u.codigo), ["C3", "C1"]);
    assert.equal(corto.total, 5);
    assert.equal(corto.hayMas, true);
    const todas = filtrarUnidades(unidades, "", true, 2);
    assert.deepEqual(todas.filas.map((u) => u.codigo), ["C3", "C1", "F1", "C2", "C4"]);
    assert.equal(todas.hayMas, true);
  });
  it("filters by name, code or faculty ignoring case and accents, before cutting", () => {
    assert.deepEqual(filtrarUnidades(unidades, "INGENIERIA", false, 10).filas.map((u) => u.codigo), ["C3", "C1", "F1"]);
    assert.deepEqual(filtrarUnidades(unidades, "c4", false, 10).filas.map((u) => u.codigo), ["C4"]);
    assert.deepEqual(filtrarUnidades(unidades, "educacion", false, 10).filas.map((u) => u.codigo), ["C4"]);
    const nada = filtrarUnidades(unidades, "zzz", false, 10);
    assert.equal(nada.filas.length, 0);
    assert.equal(nada.total, 0);
    assert.equal(nada.hayMas, false);
  });
});

describe("grupos de palancas", () => {
  it("cover every lever exactly once, in the order of the form", () => {
    const todas = GRUPOS_PALANCAS.flatMap((g) => g.tipos);
    assert.deepEqual([...todas].sort(), [...ORDEN_PALANCAS].sort());
    assert.deepEqual(GRUPOS_PALANCAS.map((g) => g.id), ["matricula", "tasas", "finanzas"]);
    assert.deepEqual(GRUPOS_PALANCAS[1].tipos, ["retencion_primer_anio", "salida_posterior", "egreso_oportuno", "titulacion"]);
  });
});

describe("separarNotas", () => {
  it("collapses only the informational method notes and keeps what needs attention visible, in the received order", () => {
    const s = separarNotas(["matricula_no_oficial", "aviso_validacion", "ensanchado_backtest", "vacantes_d131_vigente", "extrapolado", "desconocido_x"]);
    assert.deepEqual(s.notas, ["matricula_no_oficial", "ensanchado_backtest", "extrapolado"]);
    assert.deepEqual(s.visibles, ["aviso_validacion", "vacantes_d131_vigente", "desconocido_x"]);
  });
  it("treats the assumption and accounting-rule notes as informational too and is empty without notices", () => {
    assert.deepEqual(separarNotas(["supuesto_efecto", "contable_sin_efecto_matricula"]).notas, ["supuesto_efecto", "contable_sin_efecto_matricula"]);
    assert.deepEqual(separarNotas([]), { notas: [], visibles: [] });
  });
});

describe("encabezado del riel de variables", () => {
  it("concuerda en número con la cantidad de variables activas", () => {
    assert.equal(textoRielActivas(0), "Variables (ninguna activa)");
    assert.equal(textoRielActivas(1), "Variables (1 activa)");
    assert.equal(textoRielActivas(3), "Variables (3 activas)");
  });
});

describe("aviso agrupado de la referencia histórica", () => {
  it("groups referencia_sin_historia by program, singular and plural", () => {
    const g = agruparAvisos(["referencia_sin_historia:8193", "referencia_sin_historia:8273", "referencia_sin_historia:8193"]);
    assert.equal(g.grupos[0].clave, "referencia_sin_historia");
    assert.deepEqual(g.grupos[0].codigos, ["8193", "8273"]);
    assert.equal(g.grupos[0].texto, "2 carreras sin años con datos suficientes: la referencia no las mueve");
    assert.equal(agruparAvisos(["referencia_sin_historia:8193"]).grupos[0].texto, "1 carrera sin años con datos suficientes: la referencia no la mueve");
    assert.deepEqual(agruparAvisos(["referencia_sin_historia:1"]).sueltos, []);
  });
});
