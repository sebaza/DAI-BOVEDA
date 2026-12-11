// Tests of the scenario summary of ajustes: chips, programs reached, picker marks, confirmations and multi-select helpers (pure functions).
import assert from "node:assert/strict";
import { describe, it } from "node:test";

import type { Alcance, CatalogoPrograma, FilaIngresoUnidad, PalancaDescriptor } from "../quantum";
import { agregarAjuste, cambiarAjuste, type ContextoAjustes } from "../quantumAjustes";
import {
  abreviarFacultad, acortar, gruposDeFichas, esNombreSugerido, nombreSugerido, nombreUnico, ajustesDeFila, alternarGrupo, estadoGrupo, fichasAjustes, lineaResumen, mapaAlcanzados, marcarVisibles, marcasDelSelector, textoCambioAjuste,
} from "../quantumAjustesVista";
import { alcanceDe, alcanceDeValores, aniosProyectados, estadosIniciales, type EstadoPalanca } from "../quantumPalancas";

const desc = (tipo: string, unidades: string[], extra: Partial<PalancaDescriptor> = {}): PalancaDescriptor => ({ tipo, unidades, minimo: null, maximo: null, supuesto_efecto: false, pasos: null, carreras: null, absoluto_maximo: null, ...extra });
const prog = (cod: string, facultad: string): CatalogoPrograma => ({ cod_programa: cod, nombre: `Carrera ${cod}`, facultad, sede: "S", duracion_nominal_sem: 10, fuente: null });
const CAT = [prog("E1", "Facultad de Educación"), prog("E2", "Facultad de Educación"), prog("I1", "Escuela de Ingeniería"), prog("D1", "Facultad de Derecho")];
const UCN = alcanceDe("ucn", "");
const CTX: ContextoAjustes = { catalogo: CAT, vista: UCN, anios: aniosProyectados(2026, 5) };
const EDU: Alcance = { tipo: "facultad", valores: ["Facultad de Educación"] };
const inicial = () => estadosIniciales([desc("matricula_nueva", ["absoluto", "porcentaje"]), desc("vacantes", ["personas"]), desc("retencion_primer_anio", ["pp"]), desc("arancel", ["porcentaje"])], true);
const con = (e: EstadoPalanca[], tipo: string, parche: Partial<EstadoPalanca>) => e.map((x) => (x.tipo === tipo ? { ...x, ...parche } : x));
const extra = (e: EstadoPalanca[], tipo: string, destino: Alcance, parche: Record<string, unknown>) => {
  const a = agregarAjuste(e, tipo as never, destino);
  return cambiarAjuste(a, tipo as never, a.find((x) => x.tipo === tipo)!.extras!.at(-1)!.id, parche);
};

describe("chips", () => {
  it("abbreviates «Facultad» only", () => {
    assert.equal(abreviarFacultad("Facultad de Educación"), "Fac. de Educación");
    assert.equal(abreviarFacultad("Escuela de Ingeniería"), "Escuela de Ingeniería");
  });
  it("one short chip per active ajuste, with the destination and the number of carreras of a facultad", () => {
    let e = con(inicial(), "vacantes", { valor: "5" });
    e = extra(e, "retencion_primer_anio", EDU, { valor: "5" });
    const f = fichasAjustes(e, CTX);
    assert.deepEqual(f.map((x) => x.texto), ["Vacantes +5 · UCN", "Retención +5 puntos · Fac. de Educación (2)"]);
    assert.equal(f[1].titulo, "Retención de primer año +5 puntos · Facultad de Educación (2 carreras)");
    assert.equal(f[0].id, "principal");
    assert.notEqual(f[1].id, "principal");
  });
  it("does not repeat the count in the title when the label already says it, but adds it to a facultad name", () => {
    const f = fichasAjustes(extra(inicial(), "retencion_primer_anio", EDU, { valor: "5" }), CTX)[0];
    assert.equal(f.titulo, "Retención de primer año +5 puntos · Facultad de Educación (2 carreras)");
    const e = extra(inicial(), "retencion_primer_anio", { tipo: "carreras", valores: ["E1", "I1"] }, { valor: "5" });
    assert.equal(fichasAjustes(e, CTX)[0].titulo, "Retención de primer año +5 puntos · 2 carreras");
    const sede: Alcance = { tipo: "sede", valores: ["S"] };
    const e2 = extra(inicial(), "arancel", sede, { valor: "2" });
    assert.doesNotMatch(fichasAjustes(e2, CTX)[0].titulo, /\(\d+ carreras\) \(/);
  });
  it("shows a reference in place of the value, and skips inactive ajustes", () => {
    let e = extra(inicial(), "retencion_primer_anio", { tipo: "carreras", valores: ["E1", "I1"] }, { referencia: "mejor" });
    e = extra(e, "arancel", EDU, { valor: "0" });
    assert.deepEqual(fichasAjustes(e, CTX).map((x) => x.texto), ["Retención: mejor año de cada carrera · 2 carreras"]);
    assert.deepEqual(fichasAjustes(inicial(), CTX), []);
  });
});

describe("programs reached by ajustes", () => {
  it("maps each program to the ajustes that reach it; the main one reaches all of the view", () => {
    const e = extra(con(inicial(), "arancel", { valor: "3" }), "retencion_primer_anio", EDU, { valor: "5" });
    const m = mapaAlcanzados(e, CTX);
    assert.deepEqual(m.get("E1")!.length, 2);
    assert.deepEqual(m.get("I1")!.length, 1);
  });
  it("answers per table row: a carrera by code, a facultad when any of its programs is reached", () => {
    const m = mapaAlcanzados(extra(inicial(), "retencion_primer_anio", EDU, { valor: "5" }), CTX);
    const fila = (tipo: "facultad" | "carrera", codigo: string, nombre: string): FilaIngresoUnidad => ({ tipo, codigo, nombre, facultad: tipo === "facultad" ? nombre : "Facultad de Educación", base: 1, escenario: 1 });
    assert.equal(ajustesDeFila(fila("carrera", "E2", "x"), m, CAT).length, 1);
    assert.equal(ajustesDeFila(fila("carrera", "I1", "x"), m, CAT).length, 0);
    assert.equal(ajustesDeFila(fila("facultad", "Facultad de Educación", "Facultad de Educación"), m, CAT).length, 1);
    assert.equal(ajustesDeFila(fila("facultad", "Facultad de Derecho", "Facultad de Derecho"), m, CAT).length, 0);
  });
});

describe("marks in the picker", () => {
  it("marks the programs and faculties that already have an extra ajuste of that variable, except the one being edited", () => {
    let e = extra(inicial(), "retencion_primer_anio", EDU, { valor: "5" });
    e = extra(e, "arancel", { tipo: "carreras", valores: ["D1"] }, { valor: "5" });
    const m = marcasDelSelector(e, "retencion_primer_anio", CTX, null);
    assert.deepEqual([...m.carreras].sort(), ["E1", "E2"]);
    assert.deepEqual([...m.facultades], ["Facultad de Educación"]);
    const id = e.find((x) => x.tipo === "retencion_primer_anio")!.extras![0].id;
    assert.equal(marcasDelSelector(e, "retencion_primer_anio", CTX, id).carreras.size, 0);
  });
});

describe("confirmation text", () => {
  it("says what was added, with value and destination", () => {
    assert.equal(textoCambioAjuste("agregado", "retencion_primer_anio", { valor: "5", unidad: "pp" }, EDU, CTX), "Agregado: Retención +5 puntos en Fac. de Educación (2 carreras).");
  });
  it("omits the value of an ajuste that is still at 0", () => {
    assert.equal(textoCambioAjuste("agregado", "retencion_primer_anio", { valor: "0", unidad: "pp" }, EDU, CTX), "Agregado: Retención en Fac. de Educación (2 carreras).");
  });
  it("covers removal, a destination change and the main ajuste", () => {
    assert.equal(textoCambioAjuste("quitado", "vacantes", { valor: "5", unidad: "personas" }, null, CTX), "Quitado: Vacantes +5 en UCN.");
    assert.match(textoCambioAjuste("destino", "arancel", { valor: "2", unidad: "porcentaje" }, { tipo: "carreras", valores: ["E1"] }, CTX), /^Destino cambiado: Arancel \+2 % en Carrera E1\.$/);
  });
});

describe("line under the slider", () => {
  const d = desc("retencion_primer_anio", ["pp"], { minimo: -20, maximo: 20, base: 93, historico: { desde: 2015, hasta: 2025, minimo: -2.4, maximo: 2.7, poco_firme: false } as never });
  it("joins the rate, the observed band and the range in one line", () => {
    const l = lineaResumen({ d, dv: d, valor: 5, unidad: "pp", referencia: null, limites: { min: -20, max: 20 }, nombreAlcance: "UCN" });
    assert.equal(l.texto, "UCN 93 % → 98 % · observado −2,4 a +2,7 · rango ±20 puntos");
    assert.match(l.detalle, /Observado 2015–2025/);
    assert.match(l.detalle, /Rango: −20 a 20 puntos/);
  });
  it("shortens a long scope name in the line and keeps it whole in the detail", () => {
    const largo = "LICENCIATURA EN FÍSICA CON MENCIÓN EN ASTRONOMÍA · Antofagasta";
    const l = lineaResumen({ d, dv: d, valor: 5, unidad: "pp", referencia: null, limites: { min: -20, max: 20 }, nombreAlcance: largo });
    assert.ok(l.texto.startsWith("LICENCIATURA EN FÍSICA CON…"));
    assert.ok(l.detalle.startsWith(largo));
  });
  it("uses an asymmetric range and the per-carrera note for people", () => {
    const l = lineaResumen({ d: desc("matricula_nueva", ["absoluto"]), dv: desc("matricula_nueva", ["absoluto"]), valor: 0, unidad: "absoluto", referencia: null, limites: { min: -3, max: 7 }, nombreAlcance: "UCN" });
    assert.equal(l.texto, "rango −3 a 7 personas por carrera");
  });
  it("is empty when there is nothing to say (vacantes)", () => {
    assert.equal(lineaResumen({ d: desc("vacantes", ["personas"]), dv: desc("vacantes", ["personas"]), valor: 0, unidad: "personas", referencia: null, limites: null, nombreAlcance: "UCN" }).texto, "");
  });
});

describe("multi-select helpers", () => {
  const grupo = { facultad: "F", carreras: [{ cod: "a", nombre: "A" }, { cod: "b", nombre: "B" }] };
  it("reports the tri-state of a group", () => {
    assert.equal(estadoGrupo(grupo, new Set()), "ninguna");
    assert.equal(estadoGrupo(grupo, new Set(["a"])), "algunas");
    assert.equal(estadoGrupo(grupo, new Set(["a", "b", "z"])), "todas");
  });
  it("toggles a whole group without touching the rest of the selection", () => {
    assert.deepEqual([...alternarGrupo(new Set(["z"]), grupo, true)].sort(), ["a", "b", "z"]);
    assert.deepEqual([...alternarGrupo(new Set(["a", "b", "z"]), grupo, false)], ["z"]);
  });
  it("marks all the visible programs and keeps the rest", () => {
    assert.deepEqual([...marcarVisibles(new Set(["z"]), [grupo])].sort(), ["a", "b", "z"]);
  });
});

describe("suggested scenario name", () => {
  const NOM = "Mi escenario";
  it("falls back to the default when nothing is active", () => {
    assert.equal(nombreSugerido(inicial(), CTX, NOM), NOM);
  });
  it("builds it from the active variables and the view", () => {
    const e = con(inicial(), "retencion_primer_anio", { valor: "5" });
    assert.equal(nombreSugerido(e, CTX, NOM), "Retención +5 · UCN");
    const e2 = con(con(inicial(), "retencion_primer_anio", { valor: "5" }), "vacantes", { valor: "5" });
    assert.equal(nombreSugerido(e2, CTX, NOM), "Vacantes +5, Retención +5 · UCN");
  });
  it("names the view by its size when it has several carreras", () => {
    const vista = alcanceDeValores("carreras", ["E1", "E2", "I1"]);
    assert.equal(nombreSugerido(con(inicial(), "retencion_primer_anio", { valor: "5" }), { ...CTX, vista }, NOM), "Retención +5 · 3 carreras");
  });
  it("shows a reference and the destination of an extra ajuste", () => {
    const e = extra(inicial(), "retencion_primer_anio", EDU, { referencia: "mejor" });
    assert.equal(nombreSugerido(e, CTX, NOM), "Retención mejor año · Fac. de Educación");
  });
  it("names each variable once and counts the carreras when changes point to several places", () => {
    const vista = alcanceDeValores("carreras", ["E1", "I1"]);
    const A: Alcance = { tipo: "carreras", valores: ["E1"] };
    const B: Alcance = { tipo: "carreras", valores: ["I1"] };
    const distintos = extra(extra(inicial(), "retencion_primer_anio", A, { valor: "6" }), "retencion_primer_anio", B, { valor: "3" });
    assert.equal(nombreSugerido(distintos, { ...CTX, vista }, NOM), "Retención · 2 carreras");
    const iguales = extra(extra(inicial(), "retencion_primer_anio", A, { valor: "5" }), "retencion_primer_anio", B, { valor: "5" });
    assert.equal(nombreSugerido(iguales, { ...CTX, vista }, NOM), "Retención +5 · 2 carreras");
  });
  it("is capped at 60 characters", () => {
    let e = inicial();
    for (const t of ["matricula_nueva", "vacantes", "retencion_primer_anio", "arancel"]) e = con(e, t, { valor: "12.5" });
    const n = nombreSugerido(extra(e, "retencion_primer_anio", EDU, { valor: "5" }), CTX, NOM);
    assert.ok(n.length <= 60);
    assert.ok(n.endsWith("…"));
  });
});

describe("automatic scenario name", () => {
  it("treats the suggestion, with or without a (n) suffix, as automatic", () => {
    assert.equal(esNombreSugerido("Retención +5 · 2 carreras", "Retención +5 · 2 carreras"), true);
    assert.equal(esNombreSugerido(" Retención +5 · 2 carreras (3) ", "Retención +5 · 2 carreras"), true);
  });
  it("treats any other name as the user's own", () => {
    assert.equal(esNombreSugerido("Plan Coquimbo", "Retención +5 · 2 carreras"), false);
    assert.equal(esNombreSugerido("Retención +5 · 2 carreras extra", "Retención +5 · 2 carreras"), false);
  });
});

describe("unique scenario name", () => {
  it("keeps a free name", () => {
    assert.equal(nombreUnico("Retención +5", ["Otro"]), "Retención +5");
  });
  it("appends (2), (3)… when the name is taken, ignoring case and spaces", () => {
    assert.equal(nombreUnico("Retención +5", ["retención +5 "]), "Retención +5 (2)");
    assert.equal(nombreUnico("Retención +5", ["Retención +5", "Retención +5 (2)"]), "Retención +5 (3)");
  });
  it("continues a numbered name instead of stacking suffixes", () => {
    assert.equal(nombreUnico("Retención +5 (2)", ["Retención +5", "Retención +5 (2)"]), "Retención +5 (3)");
  });
  it("respects the maximum length of a name", () => {
    const largo = "x".repeat(120);
    const n = nombreUnico(largo, [largo]);
    assert.ok(n.length <= 120);
    assert.ok(n.endsWith(" (2)"));
  });
});

describe("chips grouped by destination", () => {
  it("shortens long names, keeping the start, with an ellipsis", () => {
    assert.equal(acortar("Corta", 20), "Corta");
    const largo = "LICENCIATURA EN FÍSICA CON MENCIÓN EN ASTRONOMÍA · Antofagasta";
    assert.equal(acortar(largo, 30).length, 30);
    assert.ok(acortar(largo, 30).endsWith("…"));
    assert.equal(acortar("Facultad de Educación", 30), "Fac. de Educación");
  });
  it("groups the ajustes by destination: one line per destination, with the main ones under the view", () => {
    let e = con(con(inicial(), "retencion_primer_anio", { valor: "6" }), "vacantes", { valor: "5" });
    e = extra(e, "arancel", EDU, { valor: "2" });
    e = extra(e, "retencion_primer_anio", EDU, { valor: "1" });
    const g = gruposDeFichas(fichasAjustes(e, CTX));
    assert.deepEqual(g.map((x) => x.etiqueta), ["UCN", "Fac. de Educación"]);
    assert.deepEqual(g[0].fichas.map((f) => f.cuerpo), ["Vacantes +5", "Retención +6 puntos"]);
    assert.deepEqual(g[1].fichas.map((f) => f.cuerpo), ["Retención +1 punto".replace("punto", "puntos"), "Arancel +2 %"]);
    assert.equal(g[1].titulo, "Facultad de Educación (2 carreras)");
  });
  it("merges a main ajuste and an extra whose destination is the view itself", () => {
    const vista = alcanceDeValores("carreras", ["E1"]);
    const ctx = { ...CTX, vista };
    let e = con(inicial(), "arancel", { valor: "2" });
    e = extra(e, "retencion_primer_anio", { tipo: "carreras", valores: ["E1"] }, { valor: "1" });
    assert.equal(gruposDeFichas(fichasAjustes(e, ctx)).length, 1);
  });
  it("marks the groups that fall outside the current view", () => {
    const vista = alcanceDeValores("carreras", ["D1"]);
    const e = extra(inicial(), "arancel", EDU, { valor: "2" });
    const g = gruposDeFichas(fichasAjustes(e, { ...CTX, vista }));
    assert.equal(g[0].fuera, true);
    assert.equal(gruposDeFichas(fichasAjustes(e, CTX))[0].fuera, false);
  });
  it("a main ajuste is never outside the view", () => {
    const e = con(inicial(), "arancel", { valor: "2" });
    assert.equal(gruposDeFichas(fichasAjustes(e, CTX))[0].fuera, false);
  });
});
