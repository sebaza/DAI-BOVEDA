import assert from "node:assert/strict";
import { afterEach, test } from "node:test";

import { percepcionApi, type Filtro } from "../percepcion";

const fetchOriginal = globalThis.fetch;
afterEach(() => { globalThis.fetch = fetchOriginal; });

/** Captures the query string of the single request `llamar` sends. */
async function consultaDe(llamar: () => Promise<unknown>): Promise<{ ruta: string; q: URLSearchParams }> {
  const urls: string[] = [];
  globalThis.fetch = (async (u: unknown) => {
    urls.push(String(u));
    return new Response("{}", { status: 200, headers: { "Content-Type": "application/json" } });
  }) as typeof fetch;
  await llamar();
  assert.equal(urls.length, 1);
  const url = new URL(urls[0], "http://localhost");
  return { ruta: url.pathname, q: url.searchParams };
}

const FILTRO: Filtro = { dias: 365, pesoLikes: 0.5, vidaMedia: 30, sede: "Coquimbo", tema: "academico", fechaDesde: "2026-01-01", fechaHasta: "2026-06-30" };

test("el índice del Resumen promedia el rango elegido: sin recencia, con el resto del filtro intacto", async () => {
  const { ruta, q } = await consultaDe(() => percepcionApi.sintesisDelPeriodo(FILTRO));
  assert.ok(ruta.endsWith("/percepcion/sintesis"));
  assert.equal(q.get("vida_media"), "0");
  assert.deepEqual(
    Object.fromEntries([...q].filter(([k]) => k !== "vida_media")),
    { dias: "365", sede: "Coquimbo", tema: "academico", fecha_desde: "2026-01-01", fecha_hasta: "2026-06-30", peso_likes: "0.5", nivel: "facultad", orden: "peor" },
  );
  assert.equal(FILTRO.vidaMedia, 30, "no modifica el filtro compartido con las otras pestañas");
});

test("Comparar también promedia el rango elegido, sin recencia", async () => {
  const { q } = await consultaDe(() => percepcionApi.sintesisDelPeriodo(FILTRO, undefined, { nivel: "campus", orden: "volumen" }));
  assert.equal(q.get("nivel"), "campus");
  assert.equal(q.get("orden"), "volumen");
  assert.equal(q.get("vida_media"), "0");
});
