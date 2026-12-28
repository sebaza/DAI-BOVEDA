// Tests of the pure helpers of the «Escenarios» board: KPI strip, grouping of repeated notices, top-N filter of the units table, lever groups.
import assert from "node:assert/strict";
import { describe, it } from "node:test";

import type { Banda, FilaIngresoUnidad, ResultadoFinanzas, ResultadoSalud, Serie } from "../quantum";
import { GRUPOS_PALANCAS, columnasResumen, textoRielActivas, agruparAvisos, contextoAvisos, separarNotas, filtrarUnidades, tarjetasKpi } from "../quantumTablero";
import { ORDEN_PALANCAS } from "../quantumPalancas";
import { QUANTUM_TEXTOS } from "../quantumTextos";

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
    assert.equal(t[0].diferencia, "+51 (+5,0 %) frente a la base");
    assert.equal(t[1].etiqueta, "Egresos acumulados 2027–2028");
    assert.equal(t[1].base, "210");
    assert.equal(t[1].escenario, "221");
    assert.equal(t[1].diferencia, "+11 (+5,2 %) frente a la base");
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
    assert.equal(t[2].diferencia, "+300 M$ (+10,0 %) frente a la base");
    assert.equal(t[3].base, "100");
    assert.equal(t[3].diferencia, "−10 M$ (−10,0 %) frente a la base");
  });
  it("has no percentage when the base is zero and handles a single projected year", () => {
    const t = tarjetasKpi({ ...r(fin({ no_percibido_base: [0], no_percibido_escenario: [5e6] })), anios: [2026] });
    assert.equal(t[3].diferencia, "+5 M$ frente a la base");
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
    assert.deepEqual(GRUPOS_PALANCAS.map((g) => g.id), ["matricula", "tasas", "finanzas", "estado"]);
    assert.deepEqual(GRUPOS_PALANCAS[1].tipos, ["retencion_primer_anio", "salida_posterior", "egreso_oportuno", "titulacion"]);
    assert.deepEqual(GRUPOS_PALANCAS[2].tipos, ["arancel", "cobertura_gratuidad", "becas_propias", "planta_academica", "honorarios_hora"]);
    assert.deepEqual(GRUPOS_PALANCAS[3].tipos, ["afd", "fbd"]);
    assert.equal(QUANTUM_TEXTOS.tablero.riel.grupos.estado, "Aportes del Estado");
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

// ---- D142: margen de docencia ----
describe("tarjeta de margen de docencia", () => {
  const M = 1e6;
  const b = (e: number): Banda => banda(e);
  const mg = (base: number[], escenario: number[], inv?: [number[], number[]]) => ({
    version_costos: "c", anio_costos: 2024, nota: "", rango: "solo_monte_carlo" as const,
    costo_base: [], costo_escenario: [], costo_diferencia: [], margen_base: base.map(b), margen_escenario: escenario.map(b), margen_diferencia: base.map((x, i) => b(escenario[i] - x)),
    componentes: [], investigacion_base: inv ? inv[0] : null, investigacion_escenario: inv ? inv[1] : null, unidades: [],
  });
  const conMargen = (m: ReturnType<typeof mg> | null) => r(fin({ margen: m }));
  it("goes right after the income tile and before the unreceived one", () => {
    const t = tarjetasKpi(conMargen(mg([1 * M, 2 * M, 100 * M], [1 * M, 2 * M, 110 * M])));
    assert.deepEqual(t.map((x) => x.id), ["matricula", "egresos", "ingreso", "margen", "noPercibido"]);
    assert.equal(t[3].etiqueta, "Margen de docencia 2028");
    assert.equal(t[3].base, "100");
    assert.equal(t[3].escenario, "110");
    assert.equal(t[3].diferencia, "+10 M$ (+10,0 %) frente a la base");
    assert.equal(t[3].nota, undefined);
  });
  it("has no percentage when the base margin is zero or negative", () => {
    const neg = tarjetasKpi(conMargen(mg([0, 0, -20 * M], [0, 0, -10 * M])))[3];
    assert.equal(neg.base, "−20");
    assert.equal(neg.escenario, "−10");
    assert.equal(neg.diferencia, "+10 M$ frente a la base");
    assert.equal(tarjetasKpi(conMargen(mg([0, 0, 0], [0, 0, 5 * M])))[3].diferencia, "+5 M$ frente a la base");
  });
  it("is absent without a margin block (older engine, package without costs) and keeps the earlier tiles intact", () => {
    for (const f of [fin(), fin({ margen: null })]) {
      assert.deepEqual(tarjetasKpi(r(f)).map((x) => x.id), ["matricula", "egresos", "ingreso", "noPercibido"]);
    }
    assert.deepEqual(tarjetasKpi(r(null)).map((x) => x.id), ["matricula", "egresos"]);
  });
  it("with research apart, says «sin investigación», adds the research and says how much it is in the scenario", () => {
    const m = mg([0, 0, 100 * M], [0, 0, 110 * M], [[20 * M, 20 * M, 20 * M], [20 * M, 20 * M, 22 * M]]);
    const t = tarjetasKpi(conMargen(m), { sinInvestigacion: true })[3];
    assert.equal(t.etiqueta, "Margen sin investigación 2028");
    assert.equal(t.base, "120");
    assert.equal(t.escenario, "132");
    assert.equal(t.diferencia, "+12 M$ (+10,0 %) frente a la base");
    assert.equal(t.nota, "investigación 22 M$ en el escenario");
  });
  it("ignores the switch when research is unknown", () => {
    const t = tarjetasKpi(conMargen(mg([0, 0, 100 * M], [0, 0, 110 * M])), { sinInvestigacion: true })[3];
    assert.equal(t.etiqueta, "Margen de docencia 2028");
    assert.equal(t.base, "100");
  });
  it("puts six tiles in one row group of three columns only when titles and margin are both there", () => {
    const rt = { ...conMargen(mg([0, 0, 1], [0, 0, 1])), base: { ...r(null).base, titulados: [5, 80, 90].map(banda) }, escenario: { ...r(null).escenario, titulados: [5, 85, 99].map(banda) } };
    assert.equal(tarjetasKpi(rt, { titulados: true }).length, 6);
    assert.equal(columnasResumen(6), "xl:grid-cols-3");
    assert.equal(columnasResumen(5), "xl:grid-cols-5");
    assert.equal(columnasResumen(4), "xl:grid-cols-4");
    assert.equal(columnasResumen(2), "xl:grid-cols-4");
  });
});

describe("tarjeta Resultado UCN (Finanzas)", () => {
  const M = 1e6;
  const lado = (resultado: number[]) => ({ resultado });
  const ref = (anio: number, base: number[], esc: number[]) => ({ anio, matricula: 1, postgrado_otros: 0, base: lado(base.map((v) => v * M)), escenario: lado(esc.map((v) => v * M)) });
  const conSalud = (referencias: ReturnType<typeof ref>[], extra = fin()) => ({ ...r(extra), salud: { historia: [], nota: "", referencias } as unknown as ResultadoSalud });
  const rs = conSalud([ref(2024, [0, 0, 100], [0, 0, 130]), ref(2025, [0, 0, 300], [0, 0, 250])]);
  it("shows the last year of the chosen reference, base to scenario, with the difference and no percentage, and says it is the whole UCN", () => {
    const t = tarjetasKpi(rs, { referencia: 2024 }).find((x) => x.id === "resultadoUcn")!;
    assert.equal(t.etiqueta, "Resultado UCN 2028");
    assert.equal(t.base, "100");
    assert.equal(t.escenario, "130");
    assert.equal(t.diferencia, "+30 M$ frente a la base");
    assert.equal(t.nota, "toda la UCN, montos de 2024");
  });
  it("uses the latest reference without a choice, and says deficit changes by sign only", () => {
    const t = tarjetasKpi(rs).find((x) => x.id === "resultadoUcn")!;
    assert.equal(t.escenario, "250");
    assert.equal(t.diferencia, "−50 M$ frente a la base");
    assert.equal(t.nota, "toda la UCN, montos de 2025");
    const neg = tarjetasKpi(conSalud([ref(2025, [0, 0, -20], [0, 0, -10])])).find((x) => x.id === "resultadoUcn")!;
    assert.deepEqual([neg.base, neg.escenario, neg.diferencia], ["−20", "−10", "+10 M$ frente a la base"]);
  });
  it("goes after the margin tile and before the unreceived one, and also without finanzas", () => {
    assert.deepEqual(tarjetasKpi(rs).map((x) => x.id), ["matricula", "egresos", "ingreso", "resultadoUcn", "noPercibido"]);
    assert.deepEqual(tarjetasKpi(conSalud([ref(2025, [0, 0, 1], [0, 0, 1])], null as unknown as ReturnType<typeof fin>)).map((x) => x.id), ["matricula", "egresos", "resultadoUcn"]);
  });
  it("is absent without the block, or with no reference", () => {
    assert.equal(tarjetasKpi(r(fin())).some((x) => x.id === "resultadoUcn"), false);
    assert.equal(tarjetasKpi(conSalud([])).some((x) => x.id === "resultadoUcn"), false);
  });
  it("makes seven tiles fill the grid: four columns with the last card double", () => {
    assert.equal(columnasResumen(7), "xl:grid-cols-4 xl:[&>:last-child]:col-span-2");
    assert.equal(columnasResumen(6), "xl:grid-cols-3");
    const base = conSalud([ref(2025, [0, 0, 1], [0, 0, 1])]);
    const rt = { ...base, base: { ...base.base, titulados: [5, 80, 90].map(banda) }, escenario: { ...base.escenario, titulados: [5, 85, 99].map(banda) } };
    assert.equal(tarjetasKpi(rt, { titulados: true }).length, 6);   // no margin block in this fixture
  });
});

describe("amounts of the summary cards", () => {
  it("drops the decimal from 10.000 M$ on, where it only widens the card, and keeps it below", () => {
    const de = (base: number, escenario: number) => tarjetasKpi({ anios: [2026, 2027, 2028], base: serie([1, 2, 3], [0, 1, 1]), escenario: serie([1, 2, 3], [0, 1, 1]),
      finanzas: fin({ ingreso_base: [0, 0, base].map(banda), ingreso_escenario: [0, 0, escenario].map(banda) }) }).find((t) => t.id === "ingreso")!;
    assert.deepEqual([de(58_880.2e6, 60_530.9e6).base, de(58_880.2e6, 60_530.9e6).escenario], ["58.880", "60.531"]);
    assert.deepEqual([de(2_615.8e6, 2_700.1e6).base, de(2_615.8e6, 2_700.1e6).escenario], ["2.615,8", "2.700,1"]);
  });
});

describe("filtrarUnidades with a tolerance (cost and margin tables)", () => {
  const u = (codigo: string, base: number, escenario: number): FilaIngresoUnidad => ({ tipo: "carrera", codigo, nombre: codigo, facultad: "F", base, escenario });
  it("keeps the received order when the differences are only floating point noise", () => {
    const filas = [u("A", 100, 100 + 1e-7), u("B", 100, 100), u("C", 100, 100 - 3e-8)];
    assert.deepEqual(filtrarUnidades(filas, "", false, 10).filas.map((x) => x.codigo), ["A", "C", "B"]);
    assert.deepEqual(filtrarUnidades(filas, "", false, 10, 0.5).filas.map((x) => x.codigo), ["A", "B", "C"]);
  });
  it("still orders real differences first and keeps the extra fields of the rows", () => {
    const filas = [{ ...u("A", 100, 100), investigacion: 7 }, { ...u("B", 100, 140), investigacion: 9 }];
    const r2 = filtrarUnidades(filas, "", false, 10, 0.5);
    assert.deepEqual(r2.filas.map((x) => [x.codigo, x.investigacion]), [["B", 9], ["A", 7]]);
  });
});

describe("summary cards: base vs scenario labels, the cut-year level and «sin cambio»", () => {
  const M = 1e6;
  it("shows people as whole numbers and the difference from the rounded figures", () => {
    const t = tarjetasKpi({ ...r(null), base: serie([12143, 12500, 12918.4], [10, 100, 110]), escenario: serie([12143, 12500, 14200.2], [10, 100, 121]) });
    assert.deepEqual([t[0].base, t[0].escenario, t[0].diferencia], ["12.918", "14.200", "+1.282 (+9,9 %) frente a la base"]);
    assert.equal(t[0].sinCambio, false);
    assert.equal(t[0].unidad, null);
  });
  it("adds the first year's level to the yearly-level cards and not to the accumulated ones", () => {
    const t = tarjetasKpi(r(fin()));
    assert.equal(t.find((x) => x.id === "matricula")!.corte, "En 2026: 1.000");
    assert.equal(t.find((x) => x.id === "egresos")!.corte, undefined);
    assert.equal(t.find((x) => x.id === "ingreso")!.corte, "En 2026: 1.000 M$");
    assert.equal(t.find((x) => x.id === "noPercibido")!.corte, "En 2026: 0 M$");
    assert.equal(t.find((x) => x.id === "ingreso")!.unidad, "M$");
    const rt = { ...r(null), base: { ...r(null).base, titulados: [5, 80, 90].map(banda) }, escenario: { ...r(null).escenario, titulados: [5, 85, 99].map(banda) } };
    assert.equal(tarjetasKpi(rt, { titulados: true }).find((x) => x.id === "titulados")!.corte, undefined);
  });
  it("the margin and the result also carry the first year's level (base series, index 0)", () => {
    const m = { version_costos: "c", anio_costos: 2024, nota: "", rango: "solo_monte_carlo" as const, costo_base: [], costo_escenario: [], costo_diferencia: [], componentes: [], unidades: [],
      margen_base: [40 * M, 2 * M, 100 * M].map(banda), margen_escenario: [40 * M, 2 * M, 110 * M].map(banda), margen_diferencia: [0, 0, 10 * M].map(banda), investigacion_base: null, investigacion_escenario: null };
    assert.equal(tarjetasKpi(r(fin({ margen: m }))).find((x) => x.id === "margen")!.corte, "En 2026: 40 M$");
    const salud = { historia: [], nota: "", referencias: [{ anio: 2025, matricula: 1, postgrado_otros: 0, base: { resultado: [-7 * M, 0, 300 * M] }, escenario: { resultado: [-7 * M, 0, 250 * M] } }] } as unknown as ResultadoSalud;
    assert.equal(tarjetasKpi({ ...r(fin()), salud }).find((x) => x.id === "resultadoUcn")!.corte, "En 2026: −7 M$");
  });
  it("a single projected year has no first-year line (it would repeat the card)", () => {
    const t = tarjetasKpi({ ...r(fin()), anios: [2026], base: serie([1000], [0]), escenario: serie([1000], [0]), finanzas: fin({ ingreso_base: [1e9].map(banda), ingreso_escenario: [1e9].map(banda), no_percibido_base: [0], no_percibido_escenario: [0] }) });
    assert.ok(t.every((x) => x.corte === undefined));
  });
  it("when the scenario equals the base it says so once: same figure, «Sin cambio», no difference", () => {
    const s = serie([1000, 1010, 1020], [10, 100, 110]);
    const t = tarjetasKpi({ ...r(fin({ ingreso_escenario: [1e9, 2e9, 3e9].map(banda), no_percibido_escenario: [0, 0, 100e6] })), base: s, escenario: s });
    assert.ok(t.every((x) => x.sinCambio && x.diferencia === "Sin cambio" && x.base === x.escenario));
    assert.equal(t.find((x) => x.id === "matricula")!.corte, "En 2026: 1.000");
  });
  it("Resultado UCN gives every reference year the same weight when the sign depends on it", () => {
    const ref = (anio: number, v: number) => ({ anio, matricula: 1, postgrado_otros: 0, base: { resultado: [0, 0, v * M] }, escenario: { resultado: [0, 0, v * M] } });
    const salud = { historia: [], nota: "", referencias: [ref(2024, -100), ref(2025, 200)] } as unknown as ResultadoSalud;
    const t = tarjetasKpi({ ...r(fin()), salud }).find((x) => x.id === "resultadoUcn")!;
    assert.equal(t.alerta, "El signo depende del año de referencia");
    assert.deepEqual(t.porReferencia!.map((x) => [x.rotulo, x.escenario]), [["toda la UCN, montos de 2024", "−100"], ["toda la UCN, montos de 2025", "200"]]);
    assert.equal(t.extra, undefined);
  });
  it("Resultado UCN lists the result with the other reference years, so the sign swings are visible", () => {
    const ref = (anio: number, base: number[], esc: number[]) => ({ anio, matricula: 1, postgrado_otros: 0, base: { resultado: base.map((v) => v * M) }, escenario: { resultado: esc.map((v) => v * M) } });
    const salud = { historia: [], nota: "", referencias: [ref(2024, [0, 0, 100], [0, 0, 130]), ref(2025, [0, 0, 300], [0, 0, 250]), ref(2026, [0, 0, -5], [0, 0, 1])] } as unknown as ResultadoSalud;
    const t = tarjetasKpi({ ...r(fin()), salud }, { referencia: 2025 }).find((x) => x.id === "resultadoUcn")!;
    assert.equal(t.nota, "toda la UCN, montos de 2025");
    assert.deepEqual(t.extra, ["Con montos de 2024: 130 M$", "Con montos de 2026: 1 M$"]);
    assert.equal(tarjetasKpi({ ...r(fin()), salud: { ...salud, referencias: [ref(2025, [0, 0, 300], [0, 0, 250])] as unknown as ResultadoSalud["referencias"] } }).find((x) => x.id === "resultadoUcn")!.extra, undefined);
  });
});
