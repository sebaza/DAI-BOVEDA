import assert from "node:assert/strict";
import { test } from "node:test";

import { depurarFiltro, escribirEnlace, leerEnlace, rangoAEnlace, subValida, vistaPermitida, VACIO } from "../percepcionEnlace";

test("ida y vuelta con orden fijo y sin los campos vacíos", () => {
  const e = { ...VACIO, vista: "comparar", sub: "temas", rango: 30, sede: "Coquimbo", desde: "2026-01-01" };
  const q = escribirEnlace(e);
  assert.equal(q, "?vista=comparar&sub=temas&rango=30&sede=Coquimbo&desde=2026-01-01");
  assert.deepEqual(leerEnlace(q), e);
  assert.equal(escribirEnlace(VACIO), "");
});

test("los valores inválidos se ignoran", () => {
  assert.deepEqual(leerEnlace("?rango=abc&desde=2026-13-40&hasta=ayer&sede=%20&otra=1"), VACIO);
  assert.equal(leerEnlace("?rango=-5").rango, null);
  assert.equal(leerEnlace("?rango=999999").rango, null);
  assert.equal(leerEnlace("?rango=45").rango, null);
  assert.equal(leerEnlace("?rango=todo").rango, "todo");
  const cruzado = leerEnlace("?desde=2026-05-01&hasta=2026-01-01");
  assert.equal(cruzado.desde, null);
  assert.equal(cruzado.hasta, null);
});

test("el rango por defecto se omite y el máximo se escribe como «todo»", () => {
  assert.equal(rangoAEnlace(90, 90, 1700), null);
  assert.equal(rangoAEnlace(30, 90, 1700), 30);
  assert.equal(rangoAEnlace(1700, 90, 1700), "todo");
  assert.equal(rangoAEnlace(36500, 90, null), "todo");
});

test("una pestaña que la persona no puede ver cae en Resumen", () => {
  assert.equal(vistaPermitida("simulacion", ["resumen", "alertas"]), "resumen");
  assert.equal(vistaPermitida("alertas", ["resumen", "alertas"]), "alertas");
  assert.equal(vistaPermitida(null, ["resumen"]), "resumen");
  assert.equal(subValida("temas", ["estado", "temas"]), "temas");
  assert.equal(subValida("otra", ["estado", "temas"]), "estado");
});

test("los filtros que no existen en las opciones se descartan", () => {
  const filtro = { dias: 90, pesoLikes: 1, vidaMedia: 30, sede: "Coquimbo", facultad: "Inventada", tema: "academico" };
  const opciones = { sedes: ["Coquimbo"], facultades: ["Derecho"], departamentos: [], temas: [{ tema: "academico" }] };
  assert.deepEqual(depurarFiltro(filtro, opciones), { dias: 90, pesoLikes: 1, vidaMedia: 30, sede: "Coquimbo", tema: "academico" });
  const limpio = { dias: 90, pesoLikes: 1, vidaMedia: 30 };
  assert.equal(depurarFiltro(limpio, opciones), limpio);
});
