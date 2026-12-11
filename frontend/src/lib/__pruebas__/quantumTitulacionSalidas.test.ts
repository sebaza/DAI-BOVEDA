// Tests of D141 in the frontend: «Afecta a» (exit type) in retention and later exit, and the titulación lever (pure functions).
import assert from "node:assert/strict";
import { describe, it } from "node:test";

import type { CatalogoPrograma, FilaBarrido, PalancaDescriptor } from "../quantum";
import { agregarAjusteConValor, cambiarAjuste, reubicarAjustes, avisoSuperposicion, type ContextoAjustes } from "../quantumAjustes";
import { fichasAjustes, lineaResumen, nombreSugerido, textoCambioAjuste } from "../quantumAjustesVista";
import { construirPlantilla, VARIABLES_COMPARABLES, celdaBarrido, hayTitulados, ordenInicial, ordenarFilas } from "../quantumBarrido";
import {
  ORDEN_PALANCAS, alcanceDe, aniosProyectados, construirEscenario, desdeEscenario, estadosIniciales, estaActiva, huellaCalculo, ID_PRINCIPAL, parteEliminacionTexto, textoTasaResultante, todosLosAjustes,
  type EstadoPalanca,
} from "../quantumPalancas";
import { GRUPOS_PALANCAS } from "../quantumTablero";

const desc = (tipo: string, unidades: string[], extra: Partial<PalancaDescriptor> = {}): PalancaDescriptor => ({ tipo, unidades, minimo: null, maximo: null, supuesto_efecto: false, pasos: null, carreras: null, absoluto_maximo: null, ...extra });
const DESCRIPTORES = [
  desc("retencion_primer_anio", ["pp"], { minimo: -20, maximo: 20, base: 80, parte_eliminacion: 0.4 }), desc("salida_posterior", ["porcentaje"], { minimo: -50, maximo: 50 }),
  desc("egreso_oportuno", ["pp"]), desc("titulacion", ["pp"], { minimo: -20, maximo: 20, base: 62.5, supuesto_efecto: true, medible: true }),
];
const prog = (cod: string, facultad: string): CatalogoPrograma => ({ cod_programa: cod, nombre: `Carrera ${cod}`, facultad, sede: "S", duracion_nominal_sem: 10, fuente: null });
const CAT = [prog("E1", "Facultad de Educación"), prog("I1", "Escuela de Ingeniería")];
const UCN = alcanceDe("ucn", "");
const ANIOS = aniosProyectados(2026, 5);
const CTX: ContextoAjustes = { catalogo: CAT, vista: UCN, anios: ANIOS };
const inicial = () => estadosIniciales(DESCRIPTORES, true);
const con = (e: EstadoPalanca[], tipo: string, parche: Partial<EstadoPalanca>) => e.map((x) => (x.tipo === tipo ? { ...x, ...parche } : x));
const esc = (estados: EstadoPalanca[]) => construirEscenario({ nombre: "x", alcance: UCN, horizonte: 5, estados, aniosProyectados: ANIOS });

describe("titulación en el formulario", () => {
  it("goes after egreso oportuno, in the tasas group, with unit pp", () => {
    assert.ok(ORDEN_PALANCAS.indexOf("titulacion") === ORDEN_PALANCAS.indexOf("egreso_oportuno") + 1);
    assert.deepEqual(GRUPOS_PALANCAS.find((g) => g.id === "tasas")!.tipos, ["retencion_primer_anio", "salida_posterior", "egreso_oportuno", "titulacion"]);
    const t = inicial().find((e) => e.tipo === "titulacion")!;
    assert.equal(t.unidad, "pp");
  });
  it("is active with a non-zero value and goes out as pp", () => {
    const e = con(inicial(), "titulacion", { valor: "5" });
    assert.ok(estaActiva(e.find((x) => x.tipo === "titulacion")!));
    assert.deepEqual(esc(e).palancas.map((p) => [p.tipo, p.valor, p.unidad]), [["titulacion", 5, "pp"]]);
  });
  it("shows the resulting share in percent, clipped to 0..100", () => {
    const d = DESCRIPTORES[3];
    assert.equal(textoTasaResultante(d, 5, "UCN"), "UCN: 62,5 % → 67,5 %");
    assert.equal(textoTasaResultante(d, 20, "UCN"), "UCN: 62,5 % → 82,5 %");
    assert.equal(textoTasaResultante({ ...d, base: 95 }, 20, "UCN"), "UCN: 95 % → 100 %");
  });
  it("summary line says how many of 100 graduates get a title, with the explanation as detail", () => {
    const d = DESCRIPTORES[3];
    const l = lineaResumen({ d, dv: d, valor: 0, unidad: "pp", referencia: null, limites: { min: -20, max: 20 }, nombreAlcance: "UCN" });
    assert.match(l.texto, /^De cada 100 egresados, 62,5 se titulan\./);
    assert.match(l.texto, /rango ±20 puntos/);
    assert.match(l.detalle, /Mueve solo los titulados/);
    const l2 = lineaResumen({ d, dv: d, valor: 5, unidad: "pp", referencia: null, limites: null, nombreAlcance: "UCN" });
    assert.match(l2.texto, /^De cada 100 egresados, 62,5 → 67,5 se titulan\./);
  });
  it("a chip and the suggested name use the short name «Titulación»", () => {
    const e = con(inicial(), "titulacion", { valor: "5" });
    assert.equal(fichasAjustes(e, CTX)[0].texto, "Titulación +5 puntos · UCN");
    assert.equal(nombreSugerido(e, CTX, "Escenario"), "Titulación +5 · UCN");
  });
  it("its superposition says the points add up", () => {
    let e = con(inicial(), "titulacion", { valor: "5" });
    e = agregarAjusteConValor(e, "titulacion", { tipo: "carreras", valores: ["E1"] }, { valor: "3" });
    assert.match(avisoSuperposicion(e, "titulacion", CTX) ?? "", /se suman/);
  });
});

describe("«Afecta a»", () => {
  const conAfecta = (afecta: "eliminacion" | "abandono" | "ambas", tipo = "retencion_primer_anio") => con(inicial(), tipo, { valor: "3", afecta });
  it("is left out of the payload when «ambas» (the fingerprint of old scenarios does not change)", () => {
    const sin = esc(con(inicial(), "retencion_primer_anio", { valor: "3" }));
    const ambas = esc(conAfecta("ambas"));
    assert.deepEqual(Object.keys(ambas.palancas[0]), Object.keys(sin.palancas[0]));
    assert.equal("afecta" in ambas.palancas[0], false);
    assert.equal(huellaCalculo(sin), huellaCalculo(ambas));
  });
  it("goes out when it is not «ambas» and changes the fingerprint", () => {
    const p = esc(conAfecta("eliminacion")).palancas[0];
    assert.equal(p.afecta, "eliminacion");
    assert.notEqual(huellaCalculo(esc(conAfecta("eliminacion"))), huellaCalculo(esc(conAfecta("abandono"))));
    assert.notEqual(huellaCalculo(esc(conAfecta("eliminacion"))), huellaCalculo(esc(conAfecta("ambas"))));
  });
  it("is only sent on retention and later exit", () => {
    assert.equal("afecta" in esc(con(inicial(), "egreso_oportuno", { valor: "3", afecta: "abandono" })).palancas[0], false);
  });
  it("round-trips through a saved scenario, in the principal and in the extras", () => {
    let e = conAfecta("abandono", "salida_posterior");
    e = agregarAjusteConValor(e, "retencion_primer_anio", { tipo: "facultad", valores: ["Facultad de Educación"] }, { valor: "2", afecta: "eliminacion" });
    const escenario = esc(e);
    const { estados, exacto } = desdeEscenario(escenario, DESCRIPTORES);
    assert.ok(exacto);
    assert.equal(estados.find((x) => x.tipo === "salida_posterior")!.afecta, "abandono");
    assert.equal(estados.find((x) => x.tipo === "retencion_primer_anio")!.extras![0].afecta, "eliminacion");
    assert.equal(huellaCalculo(esc(estados)), huellaCalculo(escenario));
  });
  it("choosing something other than «ambas» resets the historical reference; the old scenario loads as «ambas»", () => {
    const e = cambiarAjuste(con(inicial(), "retencion_primer_anio", { referencia: "mejor" }), "retencion_primer_anio", ID_PRINCIPAL, { afecta: "abandono" });
    assert.equal(e.find((x) => x.tipo === "retencion_primer_anio")!.referencia, null);
    const viejo = desdeEscenario(esc(con(inicial(), "retencion_primer_anio", { valor: "3" })), DESCRIPTORES).estados.find((x) => x.tipo === "retencion_primer_anio")!;
    assert.ok((viejo.afecta ?? "ambas") === "ambas");
  });
  it("the per-carrera memory keeps it: moves with the ajuste and comes back with it", () => {
    const vistaA = { tipo: "carreras" as const, valores: ["E1"] };
    const vistaB = { tipo: "carreras" as const, valores: ["I1"] };
    const e = conAfecta("eliminacion");
    const r = reubicarAjustes(e, CAT, vistaA, vistaB);
    const ret = r.estados.find((x) => x.tipo === "retencion_primer_anio")!;
    assert.ok((ret.afecta ?? "ambas") === "ambas");
    assert.equal(ret.valor, "0");
    assert.equal(ret.extras![0].afecta, "eliminacion");
    const vuelta = reubicarAjustes(r.estados, CAT, vistaB, vistaA).estados.find((x) => x.tipo === "retencion_primer_anio")!;
    assert.equal(vuelta.afecta, "eliminacion");
    assert.equal(vuelta.valor, "3");
  });
  it("chips and the suggested name show the exit type when it is not «ambas»", () => {
    const e = conAfecta("eliminacion");
    assert.equal(fichasAjustes(e, CTX)[0].texto, "Retención +3 puntos (eliminación) · UCN");
    assert.equal(fichasAjustes(conAfecta("abandono"), CTX)[0].texto, "Retención +3 puntos (abandono) · UCN");
    assert.equal(fichasAjustes(conAfecta("ambas"), CTX)[0].texto, "Retención +3 puntos · UCN");
    assert.equal(nombreSugerido(e, CTX, "Escenario"), "Retención +3 (eliminación) · UCN");
    assert.match(fichasAjustes(e, CTX)[0].titulo, /Retención de primer año \+3 puntos \(eliminación\)/);
    assert.match(textoCambioAjuste("agregado", "retencion_primer_anio", { valor: "3", unidad: "pp", afecta: "abandono" }, null, CTX), /Retención \+3 puntos \(abandono\)/);
    assert.equal(todosLosAjustes(e).length, 4);
  });
  it("the line under the slider hides the observed band when it is not «ambas»", () => {
    const h = { minimo: -2, maximo: 3, desde: 2015, hasta: 2025, anios: [], poco_firme: false, referencias: null };
    const d = { ...DESCRIPTORES[0], historico: h };
    const base = { d, dv: d, valor: 3, unidad: "pp" as const, referencia: null, limites: { min: -20, max: 20 }, nombreAlcance: "UCN" };
    assert.match(lineaResumen(base).texto, /observado/);
    const l = lineaResumen({ ...base, afecta: "eliminacion" });
    assert.doesNotMatch(l.texto, /observado/);
    assert.doesNotMatch(l.detalle, /Observado/);
  });
  it("tells the share of exits that is academic elimination, hidden when unknown", () => {
    assert.equal(parteEliminacionTexto(DESCRIPTORES[0]), "Eliminación académica: 40 % de las salidas");
    assert.equal(parteEliminacionTexto(desc("retencion_primer_anio", ["pp"], { parte_eliminacion: 0.123 })), "Eliminación académica: 12,3 % de las salidas");
    assert.equal(parteEliminacionTexto(desc("retencion_primer_anio", ["pp"], { parte_eliminacion: null })), null);
    assert.equal(parteEliminacionTexto(desc("retencion_primer_anio", ["pp"])), null);
  });
});

describe("«Comparar dónde rinde» con titulación y «Afecta a»", () => {
  const fila = (grupo: string, extra: Partial<FilaBarrido> = {}): FilaBarrido => ({
    grupo, nombre: grupo, facultad: "F", n_carreras: 1, ingresos_base: 100, motivo: null, delta_matricula: 0, delta_egresos: 0, delta_ingreso: null, delta_titulados: null,
    por100_matricula: 0, por100_egresos: 0, por100_ingreso: null, avisos: [], ...extra,
  });
  it("offers titulación", () => assert.ok(VARIABLES_COMPARABLES.includes("titulacion")));
  it("builds the template with afecta only when it applies and is not «ambas»", () => {
    const base = { valor: 2, unidad: "pp" as const, referencia: "" as const };
    assert.equal("afecta" in construirPlantilla({ ...base, tipo: "retencion_primer_anio", afecta: "ambas" }), false);
    assert.equal(construirPlantilla({ ...base, tipo: "retencion_primer_anio", afecta: "abandono" }).afecta, "abandono");
    assert.equal(construirPlantilla({ ...base, tipo: "salida_posterior", afecta: "eliminacion" }).afecta, "eliminacion");
    assert.equal("afecta" in construirPlantilla({ ...base, tipo: "titulacion", afecta: "abandono" }), false);
    assert.equal("referencia" in construirPlantilla({ ...base, tipo: "retencion_primer_anio", referencia: "mejor" }), true);
    assert.equal("referencia" in construirPlantilla({ ...base, tipo: "retencion_primer_anio", afecta: "abandono", referencia: "mejor" }), false);
  });
  it("shows the Titulados column only for a titulación sweep, formatted like egresos, and sorts by it", () => {
    const filas = [fila("A", { delta_titulados: 1.5 }), fila("B", { delta_titulados: 4 }), fila("C", { delta_titulados: null, motivo: "sin_ingresos_base" })];
    assert.ok(hayTitulados(filas));
    assert.ok(!hayTitulados([fila("A"), fila("B")]));
    assert.equal(celdaBarrido(filas[0], "delta_titulados"), celdaBarrido({ ...filas[0], delta_egresos: 1.5 }, "delta_egresos"));
    assert.equal(celdaBarrido(fila("Z"), "delta_titulados"), "—");
    assert.deepEqual(ordenarFilas(filas, "delta_titulados", "desc").map((f) => f.grupo), ["B", "A", "C"]);
    assert.deepEqual(ordenInicial(filas), { columna: "delta_titulados", direccion: "desc" });
    assert.deepEqual(ordenInicial([fila("A")]), { columna: "por100_matricula", direccion: "desc" });
  });
});
