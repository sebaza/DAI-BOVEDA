// Tests of the per-destination adjustments (ajustes) of DAI Quantum: state, scenario round trip, destination rules (pure functions).
import assert from "node:assert/strict";
import { describe, it } from "node:test";

import type { Alcance, CatalogoPrograma, PalancaDescriptor } from "../quantum";
import {
  agregarAjuste, aniosEnVigor, avisoSuperposicion, bloqueoIngreso, cambiarAjuste, carrerasPorFacultad, claveDestino, destinoValido, etiquetaDestino, facultadesDelAlcance, parametrosBaseVista, claveVista, alcanceCompleto,
  filtrarCarreras, MAX_AJUSTES, puedeAgregarAjuste, quitarAjuste, totalAjustes, reubicarAjustes, resumenAjustes, sumaFueraDeRango, textoBloqueo, type ContextoAjustes,
} from "../quantumAjustes";
import { ID_PRINCIPAL, alcanceDeValores, destinoEfectivo, aniosProyectados, alcanceDe, construirEscenario, desdeEscenario, estadosIniciales, huellaCalculo, todosLosAjustes, type EstadoPalanca } from "../quantumPalancas";

const desc = (tipo: string, unidades: string[], extra: Partial<PalancaDescriptor> = {}): PalancaDescriptor => ({ tipo, unidades, minimo: null, maximo: null, supuesto_efecto: false, pasos: null, carreras: null, absoluto_maximo: null, ...extra });
const DESCRIPTORES = [
  desc("matricula_nueva", ["absoluto", "porcentaje"]), desc("vacantes", ["personas"]), desc("retencion_primer_anio", ["pp"], { minimo: -20, maximo: 20 }),
  desc("salida_posterior", ["porcentaje"]), desc("egreso_oportuno", ["pp"]), desc("arancel", ["porcentaje"], { minimo: -30, maximo: 30 }),
];
const prog = (cod: string, facultad: string | null, sede: string): CatalogoPrograma => ({ cod_programa: cod, nombre: `Carrera ${cod}`, facultad, sede, duracion_nominal_sem: 10, fuente: null });
const CATALOGO = [
  prog("M1", "Facultad de Medicina", "Coquimbo"), prog("M2", "Facultad de Medicina", "Coquimbo"), prog("I1", "Escuela de Ingeniería", "Coquimbo"),
  prog("I2", "Escuela de Ingeniería", "Antofagasta"), prog("D1", "Facultad de Derecho", "Antofagasta"),
];
const ANIOS = aniosProyectados(2026, 5); // 2027..2031
const UCN = alcanceDe("ucn", "");
const MEDICINA = { tipo: "facultad" as const, valores: ["Facultad de Medicina"] };
const INGENIERIA = { tipo: "facultad" as const, valores: ["Escuela de Ingeniería"] };
const CTX: ContextoAjustes = { catalogo: CATALOGO, vista: UCN, anios: ANIOS };
const inicial = () => estadosIniciales(DESCRIPTORES, true);
const con = (estados: EstadoPalanca[], tipo: string, parche: Partial<EstadoPalanca>) => estados.map((e) => (e.tipo === tipo ? { ...e, ...parche } : e));
const ajuste = (estados: EstadoPalanca[], tipo: string, destino: Alcance, parche: Record<string, unknown> = {}) => {
  const e0 = agregarAjuste(estados, tipo as never, destino);
  const id = e0.find((e) => e.tipo === tipo)!.extras!.at(-1)!.id;
  return cambiarAjuste(e0, tipo as never, id, parche);
};

describe("state operations", () => {
  it("adds an extra ajuste to one variable, with its own id and destination, starting inactive", () => {
    const e = agregarAjuste(inicial(), "retencion_primer_anio", MEDICINA);
    const r = e.find((x) => x.tipo === "retencion_primer_anio")!;
    assert.equal(r.extras?.length, 1);
    assert.deepEqual(r.extras![0].destino, MEDICINA);
    assert.equal(r.extras![0].valor, "0");
    assert.equal(r.extras![0].unidad, r.unidad);
    assert.notEqual(r.extras![0].id, ID_PRINCIPAL);
  });
  it("gives different ids to different ajustes", () => {
    const e = agregarAjuste(agregarAjuste(inicial(), "arancel", MEDICINA), "salida_posterior", INGENIERIA);
    const ids = todosLosAjustes(e).filter((a) => a.id !== ID_PRINCIPAL).map((a) => a.id);
    assert.equal(ids.length, 2);
    assert.equal(new Set(ids).size, ids.length);
  });
  it("edits the main ajuste with the principal id and an extra with its own", () => {
    let e = agregarAjuste(inicial(), "arancel", MEDICINA);
    const id = e.find((x) => x.tipo === "arancel")!.extras![0].id;
    e = cambiarAjuste(cambiarAjuste(e, "arancel", ID_PRINCIPAL, { valor: "5" }), "arancel", id, { valor: "-3" });
    const a = e.find((x) => x.tipo === "arancel")!;
    assert.equal(a.valor, "5");
    assert.equal(a.extras![0].valor, "-3");
  });
  it("removes an extra ajuste", () => {
    let e = agregarAjuste(inicial(), "arancel", MEDICINA);
    e = quitarAjuste(e, "arancel", e.find((x) => x.tipo === "arancel")!.extras![0].id);
    assert.deepEqual(e.find((x) => x.tipo === "arancel")!.extras ?? [], []);
  });
  it("changing the destination of a vacantes ajuste resets its value (the steps belong to the destination)", () => {
    let e = ajuste(inicial(), "vacantes", MEDICINA, { valor: "10" });
    const id = e.find((x) => x.tipo === "vacantes")!.extras![0].id;
    e = cambiarAjuste(e, "vacantes", id, { destino: INGENIERIA });
    assert.equal(e.find((x) => x.tipo === "vacantes")!.extras![0].valor, "0");
    e = ajuste(inicial(), "arancel", MEDICINA, { valor: "10" });
    e = cambiarAjuste(e, "arancel", e.find((x) => x.tipo === "arancel")!.extras![0].id, { destino: INGENIERIA });
    assert.equal(e.find((x) => x.tipo === "arancel")!.extras![0].valor, "10");
  });
  it("stops adding at the engine limit of 50 ajustes", () => {
    let e = inicial();
    assert.equal(puedeAgregarAjuste(e), true);
    while (puedeAgregarAjuste(e)) e = agregarAjuste(e, "arancel", MEDICINA);
    assert.equal(totalAjustes(e), MAX_AJUSTES);
    assert.equal(agregarAjuste(e, "arancel", MEDICINA), e);
  });
});

describe("scenario round trip", () => {
  it("emits one palanca per active ajuste, each with its own scope", () => {
    let e = con(inicial(), "retencion_primer_anio", { valor: "2" });
    e = ajuste(e, "retencion_primer_anio", MEDICINA, { valor: "5" });
    e = ajuste(e, "retencion_primer_anio", INGENIERIA, { valor: "0" });
    const esc = construirEscenario({ nombre: "x", alcance: UCN, horizonte: 5, estados: e, aniosProyectados: ANIOS });
    assert.deepEqual(esc.palancas.map((p) => [p.tipo, p.alcance.tipo, p.alcance.valores, p.valor]), [
      ["retencion_primer_anio", "ucn", [], 2], ["retencion_primer_anio", "facultad", ["Facultad de Medicina"], 5],
    ]);
  });
  it("emits an extra ajuste even when the main one is at 0", () => {
    const e = ajuste(inicial(), "arancel", MEDICINA, { valor: "4" });
    const esc = construirEscenario({ nombre: "x", alcance: UCN, horizonte: 5, estados: e, aniosProyectados: ANIOS });
    assert.equal(esc.palancas.length, 1);
    assert.deepEqual(esc.palancas[0].alcance, MEDICINA);
  });
  it("keeps the timing and reference of each ajuste", () => {
    const e = ajuste(inicial(), "retencion_primer_anio", MEDICINA, { referencia: "mejor", modo: "desde", desde: 2029 });
    const [p] = construirEscenario({ nombre: "x", alcance: UCN, horizonte: 5, estados: e, aniosProyectados: ANIOS }).palancas;
    assert.equal(p.referencia, "mejor");
    assert.equal(p.valor, 0);
    assert.deepEqual(p.aplicacion, { modo: "desde", desde: 2029, hasta: null });
  });
  it("loads mixed scopes into ajustes and stays exact", () => {
    let e = con(inicial(), "salida_posterior", { valor: "3" });
    e = ajuste(e, "salida_posterior", MEDICINA, { valor: "7" });
    e = ajuste(e, "arancel", { tipo: "carreras", valores: ["I1", "I2"] }, { valor: "-2" });
    const esc = construirEscenario({ nombre: "x", alcance: UCN, horizonte: 5, estados: e, aniosProyectados: ANIOS });
    const { estados, exacto } = desdeEscenario(JSON.parse(JSON.stringify(esc)), DESCRIPTORES);
    assert.equal(exacto, true);
    assert.equal(estados.find((x) => x.tipo === "salida_posterior")!.valor, "3");
    assert.deepEqual(estados.find((x) => x.tipo === "salida_posterior")!.extras!.map((a) => [a.destino, a.valor]), [[MEDICINA, "7"]]);
    assert.equal(estados.find((x) => x.tipo === "arancel")!.valor, "0");
    assert.deepEqual(estados.find((x) => x.tipo === "arancel")!.extras![0].destino, { tipo: "carreras", valores: ["I1", "I2"] });
    assert.equal(huellaCalculo(construirEscenario({ nombre: "x", alcance: UCN, horizonte: 5, estados, aniosProyectados: ANIOS })), huellaCalculo(esc));
  });
  it("loads two palancas of the same scope as a main plus an extra", () => {
    const base = construirEscenario({ nombre: "x", alcance: UCN, horizonte: 5, estados: [], aniosProyectados: ANIOS });
    const p = { tipo: "salida_posterior" as const, alcance: UCN, valor: 5, unidad: "porcentaje" as const, aplicacion: { modo: "inmediata" as const } };
    const { estados, exacto } = desdeEscenario({ ...base, palancas: [p, { ...p, valor: 6 }] }, DESCRIPTORES);
    assert.equal(exacto, true);
    assert.equal(estados.find((x) => x.tipo === "salida_posterior")!.extras!.length, 1);
  });
  it("the fingerprint does not depend on the order of the palancas", () => {
    const e = ajuste(con(inicial(), "arancel", { valor: "1" }), "arancel", MEDICINA, { valor: "2" });
    const esc = construirEscenario({ nombre: "x", alcance: UCN, horizonte: 5, estados: e, aniosProyectados: ANIOS });
    assert.equal(huellaCalculo(esc), huellaCalculo({ ...esc, palancas: [...esc.palancas].reverse() }));
  });
  it("a destination changes the fingerprint", () => {
    const a = ajuste(inicial(), "arancel", MEDICINA, { valor: "2" });
    const b = ajuste(inicial(), "arancel", INGENIERIA, { valor: "2" });
    const f = (e: EstadoPalanca[]) => huellaCalculo(construirEscenario({ nombre: "x", alcance: UCN, horizonte: 5, estados: e, aniosProyectados: ANIOS }));
    assert.notEqual(f(a), f(b));
  });
  it("an old saved scenario (one palanca per variable, view scope) still loads with no extras", () => {
    const old = construirEscenario({ nombre: "x", alcance: UCN, horizonte: 5, estados: con(inicial(), "egreso_oportuno", { valor: "2" }), aniosProyectados: ANIOS });
    const { estados, exacto } = desdeEscenario(old, DESCRIPTORES);
    assert.equal(exacto, true);
    assert.equal(estados.every((e) => (e.extras ?? []).length === 0), true);
  });
  it("still flags a variable the form does not offer", () => {
    const base = construirEscenario({ nombre: "x", alcance: UCN, horizonte: 5, estados: [], aniosProyectados: ANIOS });
    const p = { tipo: "becas_propias" as const, alcance: UCN, valor: 5, unidad: "porcentaje" as const, aplicacion: { modo: "inmediata" as const } };
    assert.equal(desdeEscenario({ ...base, palancas: [p] }, DESCRIPTORES).exacto, false);
  });
});

describe("destinations", () => {
  it("lists the faculties and units inside the view scope", () => {
    assert.deepEqual(facultadesDelAlcance(CATALOGO, UCN), ["Escuela de Ingeniería", "Facultad de Derecho", "Facultad de Medicina"]);
    assert.deepEqual(facultadesDelAlcance(CATALOGO, alcanceDe("sede", "Coquimbo")), ["Escuela de Ingeniería", "Facultad de Medicina"]);
    assert.deepEqual(facultadesDelAlcance(CATALOGO, alcanceDe("carreras", "D1")), ["Facultad de Derecho"]);
  });
  it("groups the programs of the view scope by faculty", () => {
    const g = carrerasPorFacultad(CATALOGO, alcanceDe("sede", "Antofagasta"));
    assert.deepEqual(g.map((x) => [x.facultad, x.carreras.map((c) => c.cod)]), [["Escuela de Ingeniería", ["I2"]], ["Facultad de Derecho", ["D1"]]]);
  });
  it("puts programs without a faculty in their own group", () => {
    const g = carrerasPorFacultad([...CATALOGO, prog("X1", null, "Coquimbo")], UCN);
    assert.equal(g.at(-1)!.carreras[0].cod, "X1");
  });
  it("searches programs by name or code, ignoring case and accents", () => {
    const g = carrerasPorFacultad([prog("M1", "Facultad de Medicina", "C"), { ...prog("E1", "Escuela de Ingeniería", "C"), nombre: "Ingeniería Civil" }], UCN);
    assert.deepEqual(filtrarCarreras(g, "ingenieria").map((x) => x.facultad), ["Escuela de Ingeniería"]);
    assert.deepEqual(filtrarCarreras(g, "m1").map((x) => x.carreras[0].cod), ["M1"]);
    assert.equal(filtrarCarreras(g, "  ").length, 2);
    assert.equal(filtrarCarreras(g, "zzz").length, 0);
  });
  it("a destination must be a non-empty faculty or program list", () => {
    assert.equal(destinoValido(MEDICINA), true);
    assert.equal(destinoValido({ tipo: "carreras", valores: [] }), false);
    assert.equal(destinoValido({ tipo: "facultad", valores: [] }), false);
    assert.equal(destinoValido(null), false);
  });
  it("labels the destination compactly", () => {
    assert.equal(etiquetaDestino(null, CATALOGO), "Todo el alcance");
    assert.equal(etiquetaDestino(MEDICINA, CATALOGO), "Facultad de Medicina");
    assert.equal(etiquetaDestino({ tipo: "facultad", valores: ["Facultad de Medicina", "Facultad de Derecho"] }, CATALOGO), "2 facultades");
    assert.equal(etiquetaDestino({ tipo: "carreras", valores: ["M1", "M2", "I1"] }, CATALOGO), "3 carreras");
    assert.equal(etiquetaDestino({ tipo: "carreras", valores: ["M1"] }, CATALOGO), "Carrera M1");
  });
  it("keys a scope the same way whatever the order of its values", () => {
    assert.equal(claveDestino({ tipo: "carreras", valores: ["b", "a"] }), claveDestino({ tipo: "carreras", valores: ["a", "b"] }));
    assert.notEqual(claveDestino(MEDICINA), claveDestino(INGENIERIA));
  });
});

describe("application years", () => {
  it("inmediata covers all years; desde and gradual run from their start year to the end", () => {
    assert.deepEqual(aniosEnVigor({ modo: "inmediata", desde: null, hasta: null }, ANIOS), ANIOS);
    assert.deepEqual(aniosEnVigor({ modo: "desde", desde: 2030, hasta: null }, ANIOS), [2030, 2031]);
    assert.deepEqual(aniosEnVigor({ modo: "gradual", desde: 2029, hasta: 2030 }, ANIOS), [2029, 2030, 2031]);
  });
});

describe("bloqueoIngreso per program and year", () => {
  const nueva = (estados: EstadoPalanca[], destino: Alcance, parche: Record<string, unknown>) => ajuste(estados, "matricula_nueva", destino, parche);
  const idDe = (e: EstadoPalanca[], tipo: string) => e.find((x) => x.tipo === tipo)!.extras!.at(-1)!.id;

  it("locks a vacantes ajuste when an active matricula nueva ajuste covers one of its programs in the same years", () => {
    const e = nueva(inicial(), MEDICINA, { valor: "10" });
    const e2 = agregarAjuste(e, "vacantes", { tipo: "carreras", valores: ["M1", "I1"] });
    const b = bloqueoIngreso(e2, "vacantes", idDe(e2, "vacantes"), CTX);
    assert.equal(b?.tipo, "matricula_nueva");
    assert.deepEqual(b?.destino, MEDICINA);
  });
  it("does not lock ajustes of different programs", () => {
    const e = nueva(inicial(), MEDICINA, { valor: "10" });
    const e2 = agregarAjuste(e, "vacantes", INGENIERIA);
    assert.equal(bloqueoIngreso(e2, "vacantes", idDe(e2, "vacantes"), CTX), null);
  });
  it("a later start year does not unlock: desde and gradual stay in force until the end of the horizon, so the years always meet", () => {
    const e = nueva(inicial(), MEDICINA, { valor: "10", modo: "desde", desde: 2031 });
    const e2 = agregarAjuste(e, "vacantes", MEDICINA);
    const id = idDe(e2, "vacantes");
    assert.equal(bloqueoIngreso(cambiarAjuste(e2, "vacantes", id, { modo: "desde", desde: 2027 }), "vacantes", id, CTX)?.tipo, "matricula_nueva");
  });
  it("the main ajuste (view scope) is locked by an active extra of the other variable that shares programs", () => {
    const e = nueva(inicial(), MEDICINA, { valor: "10" });
    assert.equal(bloqueoIngreso(e, "vacantes", ID_PRINCIPAL, CTX)?.tipo, "matricula_nueva");
    const sinCruce = bloqueoIngreso(e, "vacantes", ID_PRINCIPAL, { ...CTX, vista: { tipo: "facultad", valores: ["Facultad de Derecho"] } });
    assert.equal(sinCruce, null);
  });
  it("locks nothing when both are already active (so it can be fixed), or for other variables", () => {
    let e = con(inicial(), "vacantes", { valor: "5" });
    e = con(e, "matricula_nueva", { valor: "10" });
    assert.equal(bloqueoIngreso(e, "vacantes", ID_PRINCIPAL, CTX), null);
    assert.equal(bloqueoIngreso(e, "matricula_nueva", ID_PRINCIPAL, CTX), null);
    assert.equal(bloqueoIngreso(e, "retencion_primer_anio", ID_PRINCIPAL, CTX), null);
  });
  it("a reference counts as active", () => {
    const e = con(inicial(), "matricula_nueva", { valor: "0", referencia: "mejor" });
    assert.equal(bloqueoIngreso(e, "vacantes", ID_PRINCIPAL, CTX)?.tipo, "matricula_nueva");
  });
});

describe("lock text", () => {
  it("names the ajuste that blocks, with its destination", () => {
    assert.equal(textoBloqueo({ tipo: "matricula_nueva", id: "a1", destino: MEDICINA }, "vacantes", CATALOGO),
      "Bloqueada por matrícula nueva · Facultad de Medicina: déjela en 0 para usar vacantes en esas carreras.");
    assert.match(textoBloqueo({ tipo: "vacantes", id: "principal", destino: null }, "matricula_nueva", CATALOGO)!, /^Bloqueada por vacantes · Todo el alcance: /);
    assert.equal(textoBloqueo(null, "vacantes", CATALOGO), null);
  });
});

describe("overlap notice", () => {
  it("counts the programs that receive two ajustes of the same rate variable", () => {
    let e = con(inicial(), "retencion_primer_anio", { valor: "2" });
    e = ajuste(e, "retencion_primer_anio", MEDICINA, { valor: "5" });
    assert.equal(avisoSuperposicion(e, "retencion_primer_anio", CTX), "2 carreras reciben dos ajustes de Retención de primer año: los factores se multiplican.");
  });
  it("uses the singular for one program", () => {
    let e = ajuste(inicial(), "salida_posterior", { tipo: "carreras", valores: ["M1", "I1"] }, { valor: "5" });
    e = ajuste(e, "salida_posterior", { tipo: "carreras", valores: ["M1"] }, { valor: "5" });
    assert.equal(avisoSuperposicion(e, "salida_posterior", CTX), "1 carrera recibe dos ajustes de Salida posterior: los factores se multiplican.");
  });
  it("is silent for disjoint destinations, inactive ajustes and non rate variables", () => {
    let e = ajuste(inicial(), "retencion_primer_anio", MEDICINA, { valor: "5" });
    e = ajuste(e, "retencion_primer_anio", INGENIERIA, { valor: "5" });
    assert.equal(avisoSuperposicion(e, "retencion_primer_anio", CTX), null);
    e = ajuste(con(inicial(), "retencion_primer_anio", { valor: "2" }), "retencion_primer_anio", MEDICINA, { valor: "0" });
    assert.equal(avisoSuperposicion(e, "retencion_primer_anio", CTX), null);
    e = ajuste(con(inicial(), "arancel", { valor: "2" }), "arancel", MEDICINA, { valor: "3" });
    assert.equal(avisoSuperposicion(e, "arancel", CTX), null);
  });
});

describe("accounting sums", () => {
  const arancel = DESCRIPTORES.find((d) => d.tipo === "arancel")!;
  it("reports the programs whose summed adjustments leave the range", () => {
    let e = con(inicial(), "arancel", { valor: "20" });
    e = ajuste(e, "arancel", MEDICINA, { valor: "15" });
    const r = sumaFueraDeRango(e, "arancel", CTX, arancel);
    assert.equal(r?.carreras, 2);
    assert.match(r!.mensaje, /^La suma de los ajustes de Arancel en 2 carreras queda fuera del rango de −30 a 30 %/);
  });
  it("is null when the sums fit, or when the years do not overlap", () => {
    let e = con(inicial(), "arancel", { valor: "20" });
    e = ajuste(e, "arancel", MEDICINA, { valor: "5" });
    assert.equal(sumaFueraDeRango(e, "arancel", CTX, arancel), null);
    e = con(inicial(), "arancel", { valor: "20", modo: "gradual", desde: 2027, hasta: 2031 });
    e = ajuste(e, "arancel", MEDICINA, { valor: "15", modo: "desde", desde: 2027 });
    // gradual fraction in 2027 is 1/5, so the sum stays inside the range in the early years but not at the end
    assert.equal(sumaFueraDeRango(e, "arancel", CTX, arancel)?.carreras, 2);
  });
});

describe("summary of active ajustes", () => {
  it("lists each ajuste with its destination", () => {
    let e = con(inicial(), "retencion_primer_anio", { valor: "5" });
    e = ajuste(e, "retencion_primer_anio", MEDICINA, { valor: "5" });
    e = ajuste(e, "arancel", INGENIERIA, { referencia: null, valor: "-2" });
    const r = resumenAjustes(e, CATALOGO);
    assert.deepEqual(r.map((x) => x.texto), ["Retención de primer año +5 puntos", "Retención de primer año +5 puntos · Facultad de Medicina", "Arancel −2 % · Escuela de Ingeniería"]);
  });
  it("shows the reference in place of the value", () => {
    const e = ajuste(inicial(), "retencion_primer_anio", MEDICINA, { referencia: "mejor" });
    assert.deepEqual(resumenAjustes(e, CATALOGO).map((x) => x.texto), ["Retención de primer año: mejor año de cada carrera · Facultad de Medicina"]);
  });
});

describe("facultad destinations never reach programs outside the view", () => {
  const COQ = alcanceDe("sede", "Coquimbo");
  const ING_MED = { tipo: "facultad" as const, valores: ["Facultad de Medicina", "Escuela de Ingeniería"] };
  it("keeps a facultad destination in a UCN view", () => {
    assert.deepEqual(destinoEfectivo(ING_MED, CATALOGO, UCN), ING_MED);
  });
  it("turns it into the programs of those facultades that are inside a non-UCN view", () => {
    const d = destinoEfectivo(ING_MED, CATALOGO, COQ);
    assert.equal(d.tipo, "carreras");
    assert.deepEqual([...d.valores].sort(), ["I1", "M1", "M2"]);
  });
  it("sends carreras and sedes destinations unchanged", () => {
    const c = { tipo: "carreras" as const, valores: ["M1"] };
    assert.deepEqual(destinoEfectivo(c, CATALOGO, COQ), c);
  });
  it("falls back to program codes when a facultad name has a comma, even in a UCN view", () => {
    const cat = [prog("C1", "Facultad de Artes, Letras", "X"), prog("C2", "Facultad de Artes, Letras", "Y"), prog("C3", "Otra", "X")];
    assert.deepEqual(destinoEfectivo({ tipo: "facultad", valores: ["Facultad de Artes, Letras"] }, cat, UCN), { tipo: "carreras", valores: ["C1", "C2"] });
  });
  it("buildEscenario emits the converted destination, with a catalogue", () => {
    const e = ajuste(inicial(), "arancel", ING_MED, { valor: "4" });
    const esc = construirEscenario({ nombre: "x", alcance: COQ, horizonte: 5, estados: e, aniosProyectados: ANIOS, catalogo: CATALOGO });
    assert.equal(esc.palancas[0].alcance.tipo, "carreras");
    assert.deepEqual([...esc.palancas[0].alcance.valores].sort(), ["I1", "M1", "M2"]);
    const ucn = construirEscenario({ nombre: "x", alcance: UCN, horizonte: 5, estados: e, aniosProyectados: ANIOS, catalogo: CATALOGO });
    assert.equal(ucn.palancas[0].alcance.tipo, "facultad");
  });
  it("overlap and lock rules intersect with the view", () => {
    const ctx: ContextoAjustes = { ...CTX, vista: COQ };
    // Ingeniería destination reaches I1 (Coquimbo) and I2 (Antofagasta); only I1 is in view.
    let e = con(inicial(), "retencion_primer_anio", { valor: "2" });
    e = ajuste(e, "retencion_primer_anio", INGENIERIA, { valor: "3" });
    assert.equal(avisoSuperposicion(e, "retencion_primer_anio", ctx), "1 carrera recibe dos ajustes de Retención de primer año: los factores se multiplican.");
    const f = ajuste(inicial(), "matricula_nueva", { tipo: "facultad", valores: ["Facultad de Derecho"] }, { valor: "5" });
    assert.equal(bloqueoIngreso(f, "vacantes", ID_PRINCIPAL, { ...ctx, vista: COQ }), null);
  });
});

describe("multi-value view scope", () => {
  it("builds a view scope from several values, without empties or repeats; UCN never has values", () => {
    assert.deepEqual(alcanceDeValores("carreras", ["M1", "", "I1", "M1"]), { tipo: "carreras", valores: ["M1", "I1"] });
    assert.deepEqual(alcanceDeValores("ucn", ["x"]), { tipo: "ucn", valores: [] });
    assert.deepEqual(alcanceDeValores("facultad", []), { tipo: "facultad", valores: [] });
  });
  it("keeps the single-value builder", () => {
    assert.deepEqual(alcanceDe("sede", "Coquimbo"), { tipo: "sede", valores: ["Coquimbo"] });
  });
  it("keys a view the same way whatever the order", () => {
    assert.equal(claveVista(alcanceDeValores("carreras", ["b", "a"])), claveVista(alcanceDeValores("carreras", ["a", "b"])));
    assert.notEqual(claveVista(UCN), claveVista(alcanceDeValores("sede", ["a"])));
  });
  it("a view is complete with UCN or with at least one value", () => {
    assert.equal(alcanceCompleto(UCN), true);
    assert.equal(alcanceCompleto(alcanceDeValores("carreras", [])), false);
    assert.equal(alcanceCompleto(alcanceDeValores("carreras", ["M1"])), true);
  });
  it("sends base() the comma list, and the program codes when a facultad name has a comma", () => {
    assert.deepEqual(parametrosBaseVista(alcanceDeValores("carreras", ["M1", "I1"]), CATALOGO), { tipo: "carreras", valor: "M1,I1" });
    assert.deepEqual(parametrosBaseVista(alcanceDe("sede", "Coquimbo"), CATALOGO), { tipo: "sede", valor: "Coquimbo" });
    assert.deepEqual(parametrosBaseVista(UCN, CATALOGO), { tipo: "ucn", valor: "" });
    const cat = [prog("C1", "Artes, Letras", "X"), prog("C2", "Artes, Letras", "Y"), prog("C3", "Otra", "X")];
    assert.deepEqual(parametrosBaseVista({ tipo: "facultad", valores: ["Artes, Letras", "Otra"] }, cat), { tipo: "carreras", valor: "C1,C2,C3" });
  });
  it("a scenario saved with one value loads as a one-value view, and a multi-value one keeps all its values", () => {
    const esc = construirEscenario({ nombre: "x", alcance: alcanceDeValores("carreras", ["M1", "I1"]), horizonte: 5, estados: inicial(), aniosProyectados: ANIOS });
    assert.deepEqual(esc.alcance_vista.valores, ["M1", "I1"]);
    const { estados } = desdeEscenario(JSON.parse(JSON.stringify(esc)), DESCRIPTORES);
    assert.equal(estados.length > 0, true);
  });
});

describe("variables stay with the carreras they were set for", () => {
  const A = alcanceDe("carreras", "M1");
  const B = alcanceDe("carreras", "I1");
  const conPrincipal = (e: EstadoPalanca[]) => con(con(con(e, "retencion_primer_anio", { valor: "6" }), "matricula_nueva", { valor: "18", unidad: "porcentaje" }), "arancel", { valor: "0" });
  const activoPrincipal = (e: EstadoPalanca[], t: string) => e.find((x) => x.tipo === t)!;
  it("moves every active main ajuste to an extra with the old view as its destination, and resets the main one", () => {
    const { estados, movidos } = reubicarAjustes(conPrincipal(inicial()), CATALOGO, A, B);
    assert.equal(movidos, 2);
    const r = activoPrincipal(estados, "retencion_primer_anio");
    assert.equal(r.valor, "0");
    assert.equal(r.referencia ?? null, null);
    assert.deepEqual(r.extras!.map((x) => [x.destino, x.valor]), [[A, "6"]]);
    assert.equal(activoPrincipal(estados, "matricula_nueva").extras![0].unidad, "porcentaje");
    assert.equal((activoPrincipal(estados, "arancel").extras ?? []).length, 0);
  });
  it("moves a reference too", () => {
    const e = con(inicial(), "retencion_primer_anio", { referencia: "mejor" });
    const r = activoPrincipal(reubicarAjustes(e, CATALOGO, A, B).estados, "retencion_primer_anio");
    assert.equal(r.referencia ?? null, null);
    assert.equal(r.extras![0].referencia, "mejor");
  });
  it("A → B → A shows A's values again in the main ajuste", () => {
    const e1 = reubicarAjustes(conPrincipal(inicial()), CATALOGO, A, B).estados;
    const e2 = reubicarAjustes(e1, CATALOGO, B, A).estados;
    const r = activoPrincipal(e2, "retencion_primer_anio");
    assert.equal(r.valor, "6");
    assert.deepEqual(r.extras ?? [], []);
    assert.equal(activoPrincipal(e2, "matricula_nueva").valor, "18");
  });
  it("the same ids stay unique across variables", () => {
    const e = reubicarAjustes(conPrincipal(inicial()), CATALOGO, A, B).estados;
    const ids = todosLosAjustes(e).filter((x) => x.id !== ID_PRINCIPAL).map((x) => x.id);
    assert.equal(new Set(ids).size, ids.length);
  });
  it("promotes only one extra when several match, and keeps the others", () => {
    let e = ajuste(inicial(), "retencion_primer_anio", A, { valor: "1" });
    e = ajuste(e, "retencion_primer_anio", A, { valor: "2" });
    const r = activoPrincipal(reubicarAjustes(e, CATALOGO, B, A).estados, "retencion_primer_anio");
    assert.equal(r.valor, "1");
    assert.equal(r.extras!.length, 1);
  });
  it("matches a destination by type and set of values, whatever the order", () => {
    const AB = { tipo: "carreras" as const, valores: ["M1", "I1"] };
    const e = ajuste(inicial(), "arancel", { tipo: "carreras", valores: ["I1", "M1"] }, { valor: "3" });
    assert.equal(activoPrincipal(reubicarAjustes(e, CATALOGO, B, AB).estados, "arancel").valor, "3");
    const f = ajuste(inicial(), "arancel", MEDICINA, { valor: "3" });
    assert.equal(activoPrincipal(reubicarAjustes(f, CATALOGO, B, { tipo: "carreras", valores: ["M1", "M2"] }).estados, "arancel").valor, "0");
  });
  it("keeps extras that fall outside the new view", () => {
    const e = ajuste(inicial(), "arancel", MEDICINA, { valor: "3" });
    assert.equal(activoPrincipal(reubicarAjustes(e, CATALOGO, UCN, alcanceDe("carreras", "D1")).estados, "arancel").extras!.length, 1);
  });
  it("resets a vacantes ajuste whose destination is partly outside the new view, and keeps one fully inside or outside", () => {
    const parcial = ajuste(inicial(), "vacantes", MEDICINA, { valor: "10" });
    const sede = alcanceDe("sede", "Coquimbo");
    const dentro = reubicarAjustes(parcial, CATALOGO, UCN, sede).estados.find((x) => x.tipo === "vacantes")!;
    assert.equal(dentro.extras![0].valor, "10");
    const mitad = ajuste(inicial(), "vacantes", { tipo: "facultad", valores: ["Escuela de Ingeniería"] }, { valor: "10" });
    assert.equal(reubicarAjustes(mitad, CATALOGO, UCN, sede).estados.find((x) => x.tipo === "vacantes")!.extras![0].valor, "0");
    const fuera = reubicarAjustes(mitad, CATALOGO, UCN, alcanceDe("carreras", "D1")).estados.find((x) => x.tipo === "vacantes")!;
    assert.equal(fuera.extras![0].valor, "10");
  });
  it("moves the main vacantes from a UCN view to an extra for UCN, reset when the new view is narrower", () => {
    const e = con(inicial(), "vacantes", { valor: "5" });
    const r = reubicarAjustes(e, CATALOGO, UCN, A).estados.find((x) => x.tipo === "vacantes")!;
    assert.equal(r.valor, "0");
    assert.equal(r.extras![0].valor, "0");
  });
  it("does nothing when the view does not change", () => {
    const e = conPrincipal(inicial());
    const r = reubicarAjustes(e, CATALOGO, A, alcanceDeValores("carreras", ["M1"]));
    assert.equal(r.movidos, 0);
    assert.equal(r.estados, e);
  });
  it("sends an extra outside the view (as the facultad, since nothing of it is inside the view)", () => {
    const e = ajuste(inicial(), "arancel", MEDICINA, { valor: "3" });
    const esc = construirEscenario({ nombre: "x", alcance: alcanceDe("carreras", "D1"), horizonte: 5, estados: e, aniosProyectados: ANIOS, catalogo: CATALOGO });
    assert.deepEqual(esc.palancas[0].alcance, MEDICINA);
    assert.deepEqual(destinoEfectivo(MEDICINA, CATALOGO, alcanceDe("carreras", "D1")), MEDICINA);
  });
});
