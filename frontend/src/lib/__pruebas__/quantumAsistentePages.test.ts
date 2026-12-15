// Pruebas del asistente de texto en Pages (D144): disponibilidad, consulta a wh-api con el motor del navegador y errores. Sin worker ni red: el motor y `fetch` son falsos.
import assert from "node:assert/strict";
import { afterEach, beforeEach, describe, it } from "node:test";

import type { PropuestaTexto, SolicitudAsistente } from "../quantum";
import type { DependenciasAsistente, MotorAsistente } from "../quantumAsistentePages";

// El modo Pages se lee al cargar los módulos: se fija antes de cargarlos (cada archivo de prueba corre en su propio proceso).
process.env.NEXT_PUBLIC_MODO = "pages";
process.env.NEXT_PUBLIC_API_BASE_URL = "https://wh.example/wh-api/v0";
/* eslint-disable @typescript-eslint/no-require-imports */
const { crearAsistente } = require("../quantumAsistentePages") as typeof import("../quantumAsistentePages");
const { NeuralError } = require("../neural") as typeof import("../neural");
const { ErrorValidacion } = require("../quantumErrores") as typeof import("../quantumErrores");
const { QUANTUM_TEXTOS } = require("../quantumTextos") as typeof import("../quantumTextos");
const { ACCESO_CAMBIO_EVENT } = require("../accesoPages") as typeof import("../accesoPages");
/* eslint-enable @typescript-eslint/no-require-imports */

const BASE = "https://wh.example/wh-api/v0";
const TX = QUANTUM_TEXTOS.texto.errores;
const global = globalThis as unknown as { window?: unknown };

const SOLICITUD: SolicitudAsistente = { texto: "Baja la gratuidad", alcance_vista: { tipo: "ucn", valores: [] }, horizonte_anios: 5, textos_previos: [], propuesta: null };
const HISTORIA = { anios: [{ anio: 2023, arancel_var_pct: 4, cobertura_pct: 40, cobertura_var_pp: 1.5 }] };
const MENSAJE = { texto_del_directivo: "Baja la gratuidad", textos_anteriores: [], vista: { horizonte_anios: 5 } };
const PROPUESTA = { nombre: "Menos gratuidad", resumen: "", sugerencias: [], sin_variable: [], conflicto: null, modelo: "claude-x" } as PropuestaTexto;
const DISPONIBLE = { disponible: true, version_datos: "q1", historia_finanzas: HISTORIA };

const json = (cuerpo: unknown, status = 200) => new Response(JSON.stringify(cuerpo), { status, headers: { "Content-Type": "application/json" } });

interface Llamada { url: string; init: RequestInit }
let almacen: Record<string, string>;
let eventos: string[];

beforeEach(() => {
  almacen = { "boveda-pages-token": "tok-pin", "boveda-pages-expira": String(Date.now() + 3_600_000) };
  eventos = [];
  global.window = {
    sessionStorage: { getItem: (k: string) => almacen[k] ?? null, removeItem: (k: string) => { delete almacen[k]; }, setItem: (k: string, v: string) => { almacen[k] = v; } },
    dispatchEvent: (e: Event) => { eventos.push(e.type); return true; },
  };
});
afterEach(() => { delete global.window; });

/** `respuestas`: lo que contesta cada llamada, en orden (una `Response`, un `Error` que se lanza o una función). */
function armar(respuestas: (Response | Error | ((i: RequestInit) => Promise<Response>))[], motor?: Partial<MotorAsistente> & { version?: string }) {
  const llamadas: Llamada[] = [];
  const pedidos: { tipo: string; carga: unknown }[] = [];
  const pedir = (async (url: string, init: RequestInit) => {
    llamadas.push({ url, init });
    const r = respuestas[llamadas.length - 1];
    if (r === undefined) throw new Error("llamada inesperada");
    if (r instanceof Error) throw r;
    return typeof r === "function" ? r(init) : r;
  }) as unknown as typeof fetch;
  const motorFalso: MotorAsistente = motor?.solicitar ? (motor as MotorAsistente) : {
    solicitar: async <T,>(tipo: string, carga: unknown) => {
      pedidos.push({ tipo, carga });
      return (tipo === "asistente_mensaje" ? { version_datos: motor?.version ?? "q1", mensaje: MENSAJE } : PROPUESTA) as T;
    },
  };
  const dep: DependenciasAsistente = { motor: () => motorFalso, base: BASE, habilitado: true, pedir };
  return { asistente: crearAsistente(dep), llamadas, pedidos };
}

const cabecera = (init: RequestInit, nombre: string) => new Headers(init.headers).get(nombre);

describe("asistenteDisponible (Pages)", () => {
  it("asks wh-api with the PIN token, without cookies or cache, and is true only for disponible === true with a version", async () => {
    const { asistente, llamadas } = armar([json(DISPONIBLE)]);
    assert.equal(await asistente.disponible(), true);
    assert.equal(llamadas[0].url, `${BASE}/simulador/quantum/asistente`);
    assert.equal(cabecera(llamadas[0].init, "Authorization"), "Bearer tok-pin");
    assert.equal(llamadas[0].init.credentials, "omit");
    assert.equal(llamadas[0].init.cache, "no-store");
    assert.equal(llamadas[0].init.method, undefined);
  });
  for (const [nombre, cuerpo] of [
    ["disponible false", { disponible: false }],
    ["disponible as a string", { disponible: "true", version_datos: "q1" }],
    ["no version", { disponible: true }],
    ["a numeric version", { disponible: true, version_datos: 3 }],
    ["an empty version", { disponible: true, version_datos: "" }],
    ["not an object", "hola"],
  ] as const) {
    it(`is false for ${nombre}`, async () => {
      assert.equal(await armar([json(cuerpo)]).asistente.disponible(), false);
    });
  }
  for (const status of [404, 403, 503, 500]) {
    it(`is false, silently, for a ${status}`, async () => {
      assert.equal(await armar([json({ detail: "x" }, status)]).asistente.disponible(), false);
      assert.equal(almacen["boveda-pages-token"], "tok-pin");
    });
  }
  it("a 401 is false and neither clears the token nor announces a change of access", async () => {
    assert.equal(await armar([json({ detail: "x" }, 401)]).asistente.disponible(), false);
    assert.equal(almacen["boveda-pages-token"], "tok-pin");
    assert.deepEqual(eventos, []);
  });
  it("a network failure and an unreadable body are false", async () => {
    assert.equal(await armar([new TypeError("Failed to fetch")]).asistente.disponible(), false);
    assert.equal(await armar([new Response("<html>", { status: 200 })]).asistente.disponible(), false);
  });
  it("an aborted request is false (the panel ignores it)", async () => {
    const c = new AbortController();
    const { asistente } = armar([async (init) => { c.abort(); if (init.signal?.aborted) throw new DOMException("x", "AbortError"); return json(DISPONIBLE); }]);
    assert.equal(await asistente.disponible(c.signal), false);
  });
  it("is false without any request when the mode is not Pages (local engine test flag)", async () => {
    const llamadas: string[] = [];
    const a = crearAsistente({ motor: () => { throw new Error("no"); }, base: BASE, habilitado: false, pedir: (async (u: string) => { llamadas.push(u); return json(DISPONIBLE); }) as unknown as typeof fetch });
    assert.equal(await a.disponible(), false);
    await assert.rejects(() => a.sugerir(SOLICITUD), (e: unknown) => e instanceof NeuralError && e.status === 503);
    assert.deepEqual(llamadas, []);
  });
});

describe("sugerirDesdeTexto (Pages)", () => {
  it("builds the message with the engine, posts exactly {version_datos, mensaje} and validates the answer with the engine", async () => {
    const { asistente, llamadas, pedidos } = armar([json(DISPONIBLE), json({ respuesta: { nombre: "x" }, modelo: "claude-x" })]);
    assert.equal(await asistente.disponible(), true);
    assert.deepEqual(await asistente.sugerir(SOLICITUD), PROPUESTA);
    assert.equal(llamadas.length, 2);
    assert.equal(llamadas[1].url, `${BASE}/simulador/quantum/asistente/consulta`);
    assert.equal(llamadas[1].init.method, "POST");
    assert.equal(cabecera(llamadas[1].init, "Authorization"), "Bearer tok-pin");
    assert.equal(cabecera(llamadas[1].init, "Content-Type"), "application/json");
    assert.equal(llamadas[1].init.credentials, "omit");
    assert.equal(llamadas[1].init.body, JSON.stringify({ version_datos: "q1", mensaje: MENSAJE }));
    assert.deepEqual(pedidos, [
      { tipo: "asistente_mensaje", carga: { solicitud: SOLICITUD, historia_finanzas: HISTORIA } },
      { tipo: "asistente_propuesta", carga: { solicitud: SOLICITUD, historia_finanzas: HISTORIA, respuesta: { nombre: "x" }, modelo: "claude-x" } },
    ]);
  });
  it("reads the context first when it has none, and a missing model name goes as null", async () => {
    const { asistente, llamadas, pedidos } = armar([json(DISPONIBLE), json({ respuesta: {} })]);
    await asistente.sugerir(SOLICITUD);
    assert.deepEqual(llamadas.map((l) => l.url.slice(BASE.length)), ["/simulador/quantum/asistente", "/simulador/quantum/asistente/consulta"]);
    assert.equal((pedidos[1].carga as { modelo: unknown }).modelo, null);
  });
  it("says it is unavailable (and asks nothing else) when the context cannot be read", async () => {
    const { asistente, llamadas, pedidos } = armar([json({ disponible: false })]);
    await assert.rejects(() => asistente.sugerir(SOLICITUD), (e: unknown) => e instanceof NeuralError && e.status === 503 && e.message === TX.noDisponible);
    assert.equal(llamadas.length, 1);
    assert.deepEqual(pedidos, []);
  });
  it("compares the engine's data version with the published one and stops before paying for the call", async () => {
    const { asistente, llamadas } = armar([json(DISPONIBLE)], { version: "q0" });
    await assert.rejects(() => asistente.sugerir(SOLICITUD), (e: unknown) => e instanceof NeuralError && e.status === 409 && e.message === TX.versionCambio);
    assert.equal(llamadas.length, 1);  // only the context: no POST
  });

  describe("errors", () => {
    const fallo = (status: number, cuerpo: unknown) => armar([json(DISPONIBLE), json(cuerpo, status)]).asistente;
    it("422 keeps the server's field and message", async () => {
      await assert.rejects(() => fallo(422, { detail: { campo: "texto", mensaje: "La IA no pudo trabajar con este texto." } }).sugerir(SOLICITUD),
        (e: unknown) => e instanceof ErrorValidacion && e.campo === "texto" && e.message === "La IA no pudo trabajar con este texto.");
    });
    it("422 without a usable detail is the generic invalid-request error", async () => {
      await assert.rejects(() => fallo(422, { detail: [{ loc: ["body"] }] }).sugerir(SOLICITUD), (e: unknown) => e instanceof NeuralError && e.status === 422 && !(e instanceof ErrorValidacion));
    });
    it("401 is the expired-session behaviour: the token is cleared and access is announced", async () => {
      await assert.rejects(() => fallo(401, { detail: "no" }).sugerir(SOLICITUD), (e: unknown) => e instanceof NeuralError && e.status === 401 && /venció/.test(e.message));
      assert.equal(almacen["boveda-pages-token"], undefined);
      assert.deepEqual(eventos, [ACCESO_CAMBIO_EVENT]);
    });
    it("403 is the no-access message of the module", async () => {
      await assert.rejects(() => fallo(403, { detail: "x" }).sugerir(SOLICITUD), (e: unknown) => e instanceof NeuralError && e.status === 403 && /DAI Simulador/.test(e.message));
    });
    it("409 says the data changed and the page must be reloaded (not the Neural declaration text)", async () => {
      await assert.rejects(() => fallo(409, { detail: "otra versión" }).sugerir(SOLICITUD),
        (e: unknown) => e instanceof NeuralError && e.status === 409 && e.message === TX.versionCambio && /Recargue/.test(e.message) && !/declaración/.test(e.message));
    });
    for (const [status, texto] of [[429, TX.limite], [503, TX.noDisponible]] as const) {
      it(`${status} shows the server's short Spanish detail`, async () => {
        await assert.rejects(() => fallo(status, { detail: "Mensaje del servidor." }).sugerir(SOLICITUD), (e: unknown) => e instanceof NeuralError && e.status === status && e.message === "Mensaje del servidor.");
      });
      it(`${status} falls back to its own text when the detail is missing, long or not a string`, async () => {
        for (const cuerpo of [{}, { detail: "x".repeat(301) }, { detail: { a: 1 } }, { detail: "" }]) {
          await assert.rejects(() => fallo(status, cuerpo).sugerir(SOLICITUD), (e: unknown) => e instanceof NeuralError && e.status === status && e.message === texto);
        }
      });
    }
    it("any other status is the generic error", async () => {
      await assert.rejects(() => fallo(502, "x").sugerir(SOLICITUD), (e: unknown) => e instanceof NeuralError && e.status === 502);
    });
    it("a network failure on the call is not a NeuralError (the panel shows its no-connection text)", async () => {
      const { asistente } = armar([json(DISPONIBLE), new TypeError("Failed to fetch")]);
      await assert.rejects(() => asistente.sugerir(SOLICITUD), (e: unknown) => e instanceof TypeError);
    });
    it("an unreadable 200 body is the unavailable error and the engine is not asked to validate it", async () => {
      const { asistente, pedidos } = armar([json(DISPONIBLE), new Response("<html>", { status: 200 })]);
      await assert.rejects(() => asistente.sugerir(SOLICITUD), (e: unknown) => e instanceof NeuralError && e.status === 503 && e.message === TX.noDisponible);
      assert.equal(pedidos.length, 1);
    });
    it("an engine error on the message (an invalid request) goes up untouched and nothing is posted", async () => {
      const llamadas: string[] = [];
      const motor: MotorAsistente = { solicitar: async () => { throw new ErrorValidacion("texto", "El texto debe tener entre 1 y 1000 caracteres."); } };
      const a = crearAsistente({ motor: () => motor, base: BASE, habilitado: true, pedir: (async (u: string) => { llamadas.push(u); return json(DISPONIBLE); }) as unknown as typeof fetch });
      await assert.rejects(() => a.sugerir(SOLICITUD), (e: unknown) => e instanceof ErrorValidacion && e.campo === "texto");
      assert.equal(llamadas.length, 1);
    });
  });

  describe("cancellation", () => {
    const esAbort = (e: unknown) => e instanceof DOMException && e.name === "AbortError";
    it("an already aborted signal does nothing", async () => {
      const c = new AbortController();
      c.abort();
      const { asistente, llamadas, pedidos } = armar([]);
      await assert.rejects(() => asistente.sugerir(SOLICITUD, c.signal), esAbort);
      assert.equal(llamadas.length + pedidos.length, 0);
    });
    it("aborting while the network call runs cancels it (the signal reaches fetch) and the engine is not asked for the proposal", async () => {
      const c = new AbortController();
      const { asistente, pedidos } = armar([json(DISPONIBLE), (init) => new Promise<Response>((_, rechazar) => {
        init.signal?.addEventListener("abort", () => rechazar(new DOMException("x", "AbortError")), { once: true });
        queueMicrotask(() => c.abort());
      })]);
      await assert.rejects(() => asistente.sugerir(SOLICITUD, c.signal), esAbort);
      assert.deepEqual(pedidos.map((p) => p.tipo), ["asistente_mensaje"]);
    });
    it("aborting while the engine validates cancels that step too (the signal reaches the engine)", async () => {
      const c = new AbortController();
      const senales: (AbortSignal | undefined)[] = [];
      const motor: MotorAsistente = {
        solicitar: async <T,>(tipo: string, _carga: unknown, signal?: AbortSignal) => {
          senales.push(signal);
          if (tipo === "asistente_mensaje") return { version_datos: "q1", mensaje: MENSAJE } as T;
          c.abort();
          throw new DOMException("x", "AbortError");
        },
      };
      const a = crearAsistente({ motor: () => motor, base: BASE, habilitado: true, pedir: (async (u: string) => (u.endsWith("/consulta") ? json({ respuesta: {}, modelo: "m" }) : json(DISPONIBLE))) as unknown as typeof fetch });
      await assert.rejects(() => a.sugerir(SOLICITUD, c.signal), esAbort);
      assert.deepEqual(senales, [c.signal, c.signal]);
    });
    it("aborting while the context is being read stops before the engine", async () => {
      const c = new AbortController();
      const { asistente, pedidos } = armar([async () => { c.abort(); return json(DISPONIBLE); }]);
      await assert.rejects(() => asistente.sugerir(SOLICITUD, c.signal), esAbort);
      assert.equal(pedidos.length, 0);
    });
  });
});
