// Tests of the module name in the shared API error messages (DAI Neural by default, DAI Simulador for the simulator and Quantum).
import assert from "node:assert/strict";
import { afterEach, describe, it } from "node:test";

import { errorDeRespuesta, getJson } from "../neural";
import { quantumApi } from "../quantumApi";
import { simuladorApi } from "../simuladorApi";

const global = globalThis as unknown as { window?: unknown; fetch: typeof fetch };
const fetchOriginal = global.fetch;
afterEach(() => { delete global.window; global.fetch = fetchOriginal; });

function respuesta(status: number, cuerpo: unknown = {}): Response {
  return new Response(JSON.stringify(cuerpo), { status });
}

describe("errorDeRespuesta: module name", () => {
  it("names DAI Neural by default (unchanged behaviour)", async () => {
    assert.equal((await errorDeRespuesta(respuesta(403, { detail: "x" }))).message, "Tu cuenta no tiene acceso a DAI Neural.");
    assert.match((await errorDeRespuesta(respuesta(503))).message, /DAI Neural/);
  });
  it("names the given module on 403 and on the 503 default", async () => {
    assert.equal((await errorDeRespuesta(respuesta(403, { detail: "x" }), "DAI Simulador")).message, "Tu cuenta no tiene acceso a DAI Simulador.");
    const m503 = (await errorDeRespuesta(respuesta(503), "DAI Simulador")).message;
    assert.match(m503, /DAI Simulador/);
    assert.doesNotMatch(m503, /Neural/);
  });
  it("still shows the server detail on 503", async () => {
    assert.equal((await errorDeRespuesta(respuesta(503, { detail: "Datos no publicados." }), "DAI Simulador")).message, "Datos no publicados.");
  });
});

describe("clients pass their module", () => {
  it("getJson forwards the module name", async () => {
    global.window = { localStorage: { getItem: () => "tok" } };
    global.fetch = (async () => respuesta(403, { detail: "x" })) as typeof fetch;
    await assert.rejects(() => getJson("/x", undefined, "DAI Simulador"), /DAI Simulador/);
  });
  it("simuladorApi and quantumApi say DAI Simulador on 403", async () => {
    global.window = { localStorage: { getItem: () => "tok" } };
    global.fetch = (async () => respuesta(403, { detail: "x" })) as typeof fetch;
    await assert.rejects(() => simuladorApi.vacantes(), /DAI Simulador/);
    await assert.rejects(() => quantumApi.listar(), /DAI Simulador/);
    await assert.rejects(() => quantumApi.guardar({} as never), /DAI Simulador/);
  });
});
