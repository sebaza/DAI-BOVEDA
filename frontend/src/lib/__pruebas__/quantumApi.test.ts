// Tests of the Quantum API client: authenticated export download (Blob + revoked object URL) and 422 errors with their field.
import assert from "node:assert/strict";
import { afterEach, describe, it } from "node:test";

import { NeuralError } from "../neural";
import { asistenteDisponible, descargarExportacion, enviarJson, ErrorValidacion, nombreExportacion, sugerirDesdeTexto, type EntornoDescarga } from "../quantumApi";

const global = globalThis as unknown as { window?: unknown; fetch: typeof fetch };
const fetchOriginal = global.fetch;
afterEach(() => { delete global.window; global.fetch = fetchOriginal; });

function conSesion(token: string) {
  global.window = { localStorage: { getItem: () => token } };
}

function entornoFalso(respuesta: Response) {
  const llamadas: { url: string; auth: string | null }[] = [];
  const eventos: string[] = [];
  const entorno: EntornoDescarga = {
    pedir: async (url, init) => { llamadas.push({ url, auth: new Headers(init.headers).get("Authorization") }); return respuesta; },
    crearUrl: () => { eventos.push("crear"); return "blob:fake"; },
    revocarUrl: (u) => { eventos.push(`revocar:${u}`); },
    guardar: (u, nombre) => { eventos.push(`guardar:${u}:${nombre}`); },
  };
  return { entorno, llamadas, eventos };
}

describe("descargarExportacion", () => {
  it("asks with the session token, saves a Blob download and revokes the object URL", async () => {
    conSesion("tok-123");
    const { entorno, llamadas, eventos } = entornoFalso(new Response("a,b\n1,2\n", { status: 200 }));
    await descargarExportacion("abc", "csv", entorno);
    assert.equal(llamadas.length, 1);
    assert.match(llamadas[0].url, /\/simulador\/quantum\/escenarios\/abc\/exportar\?formato=csv$/);
    assert.equal(llamadas[0].auth, "Bearer tok-123");
    assert.deepEqual(eventos, ["crear", `guardar:blob:fake:${nombreExportacion("abc", "csv")}`, "revocar:blob:fake"]);
  });
  it("throws the API error and never creates a download when the response is not ok", async () => {
    conSesion("tok");
    const { entorno, eventos } = entornoFalso(new Response(JSON.stringify({ detail: "x" }), { status: 401 }));
    await assert.rejects(() => descargarExportacion("abc", "json", entorno), (e: unknown) => e instanceof NeuralError && e.status === 401);
    assert.deepEqual(eventos, []);
  });
  it("revokes the URL even if saving fails", async () => {
    conSesion("tok");
    const { entorno, eventos } = entornoFalso(new Response("{}", { status: 200 }));
    entorno.guardar = () => { throw new Error("sin DOM"); };
    await assert.rejects(() => descargarExportacion("abc", "json", entorno), /sin DOM/);
    assert.deepEqual(eventos, ["crear", "revocar:blob:fake"]);
  });
});

describe("422 con campo", () => {
  it("keeps the field and the message of {detail: {campo, mensaje}}", async () => {
    conSesion("tok");
    global.fetch = (async () => new Response(JSON.stringify({ detail: { campo: "palancas", mensaje: "El valor de «salida_posterior» no es válido." } }), { status: 422 })) as typeof fetch;
    await assert.rejects(
      () => enviarJson("/x", "POST", {}),
      (e: unknown) => e instanceof ErrorValidacion && e.status === 422 && e.campo === "palancas" && e.message.includes("salida_posterior"),
    );
  });
  it("falls back to the generic 422 when the body has no usable detail", async () => {
    conSesion("tok");
    global.fetch = (async () => new Response("no json", { status: 422 })) as typeof fetch;
    await assert.rejects(() => enviarJson("/x", "POST", {}), (e: unknown) => e instanceof NeuralError && !(e instanceof ErrorValidacion) && e.status === 422);
  });
  it("passes the abort signal to fetch", async () => {
    conSesion("tok");
    let visto: AbortSignal | null | undefined;
    global.fetch = (async (_u: unknown, init?: RequestInit) => { visto = init?.signal; return new Response("{}", { status: 200 }); }) as typeof fetch;
    const ctrl = new AbortController();
    await enviarJson("/x", "POST", {}, ctrl.signal);
    assert.equal(visto, ctrl.signal);
  });
});

describe("asistente de texto (D144)", () => {
  it("asks GET /simulador/quantum/asistente and returns its `disponible`", async () => {
    conSesion("tok");
    const urls: string[] = [];
    global.fetch = (async (u: unknown) => { urls.push(String(u)); return new Response(JSON.stringify({ disponible: true }), { status: 200 }); }) as typeof fetch;
    assert.equal(await asistenteDisponible(), true);
    assert.match(urls[0], /\/simulador\/quantum\/asistente$/);
    global.fetch = (async () => new Response(JSON.stringify({ disponible: false }), { status: 200 })) as typeof fetch;
    assert.equal(await asistenteDisponible(), false);
  });
  it("counts any failure as not available, silently", async () => {
    conSesion("tok");
    global.fetch = (async () => new Response(JSON.stringify({ detail: "x" }), { status: 503 })) as typeof fetch;
    assert.equal(await asistenteDisponible(), false);
    global.fetch = (async () => { throw new TypeError("red"); }) as typeof fetch;
    assert.equal(await asistenteDisponible(), false);
    global.fetch = (async () => new Response("no json", { status: 200 })) as typeof fetch;
    assert.equal(await asistenteDisponible(), false);
  });
  it("posts the request as JSON and returns the proposal; a 422 keeps its field", async () => {
    conSesion("tok");
    let cuerpo = "";
    let metodo = "";
    global.fetch = (async (_u: unknown, init?: RequestInit) => { cuerpo = String(init?.body); metodo = String(init?.method); return new Response(JSON.stringify({ nombre: "n", resumen: "", sugerencias: [], sin_variable: [], conflicto: null, modelo: null }), { status: 200 }); }) as typeof fetch;
    const solicitud = { texto: "hola", alcance_vista: { tipo: "ucn" as const, valores: [] }, horizonte_anios: 10 as const, textos_previos: [], propuesta: null };
    assert.equal((await sugerirDesdeTexto(solicitud)).nombre, "n");
    assert.equal(metodo, "POST");
    assert.equal(JSON.parse(cuerpo).texto, "hola");
    global.fetch = (async () => new Response(JSON.stringify({ detail: { campo: "texto", mensaje: "Demasiado largo." } }), { status: 422 })) as typeof fetch;
    await assert.rejects(() => sugerirDesdeTexto(solicitud), (e: unknown) => e instanceof ErrorValidacion && e.campo === "texto");
  });
});
