import assert from "node:assert/strict";
import { test } from "node:test";

import type { HistoricoVista } from "../neural";
import type { SintesisResponse } from "../percepcion";
import { cifraNeural, cifraSimulador, cifraTermometro, fechaGuion } from "../recibidorCifras";

const sintesis = (indice: number | null, n = 1234, hay = true) =>
  ({
    hay_datos: hay,
    periodo: { desde: "2026-09-29", hasta: "2026-12-27", dias: 90 },
    global: { n_comentarios: n, indice },
  }) as unknown as SintesisResponse;

const fila = (cohorte: number, numerador: number, oficial = true) => ({
  cohorte,
  siguieron_2do_anio: { numerador, denominador: 1000 },
  retencion_oficial: oficial ? { numerador, denominador: 1000 } : null,
});
const historico = (filas: unknown[], corte = "202520") => ({ generaciones: { horizonte_sem: 14, corte, filas } }) as unknown as HistoricoVista;

test("fecha dd-mm-aaaa desde una fecha o un instante ISO", () => {
  assert.equal(fechaGuion("2026-12-27"), "27-12-2026");
  assert.equal(fechaGuion("2026-12-27T10:00:00Z"), "27-12-2026");
  assert.equal(fechaGuion("ayer"), null);
  assert.equal(fechaGuion(undefined), null);
});

test("Termómetro: índice es-CL con su lectura, comentarios y fecha de datos", () => {
  assert.deepEqual(cifraTermometro(sintesis(68.14)), {
    titulo: "Índice de percepción (0 a 100)",
    valor: "68,1",
    contexto: `Favorable · ${(1234).toLocaleString("es-CL")} comentarios en los últimos 90 días`,
    fecha: "Datos hasta el 27-12-2026",
  });
});

test("Termómetro: sin datos o sin índice no hay cifra", () => {
  assert.equal(cifraTermometro(sintesis(68, 10, false)), null);
  assert.equal(cifraTermometro(sintesis(null)), null);
  assert.equal(cifraTermometro({} as SintesisResponse), null);
});

test("Neural: retención de la última generación y cambio en puntos", () => {
  assert.deepEqual(cifraNeural(historico([fila(2023, 831), fila(2024, 843)])), {
    titulo: "Retención de 1.er año · generación 2024",
    valor: "84,3\u00a0%",
    contexto: "+1,2 puntos frente a la generación 2023",
    fecha: "Datos hasta el 2.º semestre 2025",
  });
});

test("Neural: la última generación es la que tiene cifra de Neural y de SIES", () => {
  const c = cifraNeural(historico([fila(2022, 850), fila(2023, 840), fila(2024, 900, false)]));
  assert.equal(c?.titulo, "Retención de 1.er año · generación 2023");
  assert.equal(c?.contexto, "-1,0 punto frente a la generación 2022");
});

test("Neural: sin generación anterior o sin cambio", () => {
  assert.equal(cifraNeural(historico([fila(2024, 843)]))?.contexto, null);
  assert.equal(cifraNeural(historico([fila(2023, 843), fila(2024, 843)]))?.contexto, "Igual que la generación 2023");
  assert.equal(cifraNeural(historico([])), null);
  assert.equal(cifraNeural({} as HistoricoVista), null);
});

test("Simulador: solo la fecha de publicación, nunca una cifra", () => {
  assert.deepEqual(cifraSimulador({ publicado_en: "2026-12-20T10:00:00Z" }), { titulo: null, valor: null, contexto: null, fecha: "Datos publicados el 20-12-2026" });
  assert.equal(cifraSimulador({ publicado_en: "" }), null);
});
