// Pruebas del almacén de escenarios del navegador (localStorage inyectado): ciclo guardar/editar/duplicar/archivar, datos corruptos y exportar/importar.
import assert from "node:assert/strict";
import { describe, it } from "node:test";

import { NeuralError } from "../neural";
import type { Escenario } from "../quantum";
import { ErrorValidacion } from "../quantumErrores";
import {
  actualizar, archivar, AUTOR_NAVEGADOR, CLAVE_ESCENARIOS, duplicar, exportarArchivo, guardar, importarArchivo, listar, MAX_ESCENARIOS, obtener, type EntornoLocal,
} from "../quantumEscenariosLocal";

const esc = (nombre: string): Escenario => ({ nombre, alcance_vista: { tipo: "ucn", valores: [] }, horizonte_anios: 10, palancas: [], semilla: 1, realizaciones: 500 });

function entorno(inicial?: string) {
  const datos = new Map<string, string>(inicial === undefined ? [] : [[CLAVE_ESCENARIOS, inicial]]);
  let n = 0;
  let t = Date.UTC(2026, 0, 1);
  const env: EntornoLocal & { falla: boolean; datos: Map<string, string> } = {
    datos, falla: false,
    almacen: { getItem: (k) => datos.get(k) ?? null, setItem: (k, v) => { if (env.falla) throw new Error("QuotaExceededError"); datos.set(k, v); } },
    ahora: () => new Date((t += 1000)),
    nuevoId: () => `id-${++n}`,
    versiones: () => ({ datos: "v-datos", motor: "v-motor" }),
  };
  return env;
}

describe("guardar / listar / obtener", () => {
  it("saves with the shape of the backend record, the browser as author and the loaded versions", () => {
    const env = entorno();
    const g = guardar(env, esc("  Mi plan  "));
    assert.equal(g.id, "id-1");
    assert.equal(g.nombre, "Mi plan");
    assert.equal(g.autor_correo, AUTOR_NAVEGADOR);
    assert.deepEqual([g.version_datos, g.version_motor, g.archivado, g.origen_id, g.vacantes_d131, g.descripcion], ["v-datos", "v-motor", false, null, null, null]);
    assert.deepEqual(obtener(env, "id-1"), g);
    assert.equal(obtener(env, "otro"), null);
  });
  it("lists the most recently modified first", () => {
    const env = entorno();
    guardar(env, esc("a"));
    guardar(env, esc("b"));
    actualizar(env, "id-1", esc("a2"));
    assert.deepEqual(listar(env).map((g) => g.nombre), ["a2", "b"]);
  });
  it("reports the browser storage failure with a clear message", () => {
    const env = entorno();
    env.falla = true;
    assert.throws(() => guardar(env, esc("x")), (e: unknown) => e instanceof NeuralError && /almacenamiento/.test(e.message));
  });
  it("caps the number of saved scenarios", () => {
    const env = entorno();
    for (let i = 0; i < MAX_ESCENARIOS; i++) guardar(env, esc(`e${i}`));
    assert.throws(() => guardar(env, esc("uno más")), ErrorValidacion);
  });
});

describe("actualizar / duplicar / archivar", () => {
  it("update keeps the versions the scenario was saved with and changes name, scenario and date", () => {
    const env = entorno();
    const g = guardar(env, esc("a"));
    env.versiones = () => ({ datos: "nuevo", motor: "nuevo" });
    const u = actualizar(env, g.id, esc("b"));
    assert.deepEqual([u.nombre, u.escenario.nombre, u.version_datos, u.version_motor, u.creado], ["b", "b", "v-datos", "v-motor", g.creado]);
    assert.ok(u.modificado > g.modificado);
  });
  it("duplicate creates a linked copy with the current versions and the suffix, and never overflows the name limit", () => {
    const env = entorno();
    const g = guardar(env, esc("x".repeat(120)));
    env.versiones = () => ({ datos: "nuevo", motor: "m2" });
    const c = duplicar(env, g.id);
    assert.equal(c.origen_id, g.id);
    assert.equal(c.nombre.length, 120);
    assert.ok(c.nombre.endsWith(" (copia)"));
    assert.deepEqual([c.version_datos, c.version_motor], ["nuevo", "m2"]);
    assert.equal(listar(env).length, 2);
    assert.equal(obtener(env, c.id)?.origen_id, g.id);
  });
  it("archive flags the scenario (the list still returns it: the screen filters)", () => {
    const env = entorno();
    const g = guardar(env, esc("a"));
    archivar(env, g.id);
    assert.equal(obtener(env, g.id)?.archivado, true);
  });
  it("editing, duplicating or archiving a missing scenario is a validation error", () => {
    const env = entorno();
    for (const f of [() => actualizar(env, "no", esc("a")), () => duplicar(env, "no"), () => archivar(env, "no")]) assert.throws(f, ErrorValidacion);
  });
});

describe("datos corruptos", () => {
  it("unreadable storage or entries without the minimum shape are ignored, never thrown", () => {
    assert.deepEqual(listar(entorno("{no es json")), []);
    assert.deepEqual(listar(entorno('{"a":1}')), []);
    assert.deepEqual(listar(entorno('[1,"x",{"id":"a"},null]')), []);
  });
});

describe("exportar / importar", () => {
  it("round trip: a file exported from one browser imports into another, without archived ones", () => {
    const a = entorno();
    guardar(a, esc("uno"));
    const dos = guardar(a, esc("dos"));
    archivar(a, dos.id);
    const archivo = exportarArchivo(a);
    const b = entorno();
    assert.deepEqual(importarArchivo(b, archivo), { nuevos: 1, actualizados: 0, omitidos: 0 });
    assert.deepEqual(listar(b).map((g) => g.nombre), ["uno"]);
  });
  it("an existing id is replaced only by a newer record; the rest is skipped and counted", () => {
    const a = entorno();
    const g = guardar(a, esc("v1"));
    const archivoViejo = exportarArchivo(a);
    actualizar(a, g.id, esc("v2"));
    assert.deepEqual(importarArchivo(a, archivoViejo), { nuevos: 0, actualizados: 0, omitidos: 1 });
    assert.equal(obtener(a, g.id)?.nombre, "v2");
    const b = entorno();
    importarArchivo(b, archivoViejo);
    assert.deepEqual(importarArchivo(b, exportarArchivo(a)), { nuevos: 0, actualizados: 1, omitidos: 0 });
    assert.equal(obtener(b, g.id)?.nombre, "v2");
  });
  it("omits malformed entries of an otherwise valid file", () => {
    const env = entorno();
    const doc = JSON.stringify({ formato: "dai-quantum-escenarios", version: 1, exportado: "x", escenarios: [{ id: "solo" }, 3] });
    assert.deepEqual(importarArchivo(env, doc), { nuevos: 0, actualizados: 0, omitidos: 2 });
  });
  it("rejects anything that is not an export of this module, and files from a newer version", () => {
    const env = entorno();
    for (const t of ["", "[]", "{}", '{"formato":"otro","version":1,"escenarios":[]}']) assert.throws(() => importarArchivo(env, t), (e: unknown) => e instanceof ErrorValidacion && /no es una exportación/.test(e.message));
    assert.throws(() => importarArchivo(env, '{"formato":"dai-quantum-escenarios","version":2,"escenarios":[]}'), (e: unknown) => e instanceof ErrorValidacion && /más nueva/.test(e.message));
  });
});
