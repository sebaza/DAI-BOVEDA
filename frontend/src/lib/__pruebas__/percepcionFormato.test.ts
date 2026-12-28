import assert from "node:assert/strict";
import { test } from "node:test";

import { conSigno, decimalesEsCL, lecturaIndice, nivelSeveridad, nro, num, pct } from "../percepcionFormato";

test("números en formato es-CL: coma decimal y punto de miles", () => {
  assert.equal(num(68.1), "68,1");
  assert.equal(num(68), "68,0");
  assert.equal(num(1234.567, 2), "1.234,57");
  assert.equal(num(null), "—");
  assert.equal(nro(9924), "9.924");
});

test("porcentaje con espacio duro y sin decimales sobrantes", () => {
  assert.equal(pct(59.1), "59,1\u00a0%");
  assert.equal(pct(59), "59\u00a0%");
  assert.equal(pct(null), "—");
});

test("signo explícito solo cuando es positivo", () => {
  assert.equal(conSigno(2.5), "+2,5");
  assert.equal(conSigno(-2.5), "-2,5");
  assert.equal(conSigno(0), "0,0");
});

test("los textos del servidor muestran coma decimal en porcentajes y puntos, sin tocar los miles", () => {
  assert.equal(decimalesEsCL("Hoy son 861 (8.7 %), +1.2 puntos."), "Hoy son 861 (8,7 %), +1,2 puntos.");
  assert.equal(decimalesEsCL("van de -8.5 a +7.0 puntos"), "van de -8,5 a +7,0 puntos");
  assert.equal(decimalesEsCL("9.924 comentarios"), "9.924 comentarios");
});

test("lectura del índice y nivel de severidad", () => {
  assert.equal(lecturaIndice(null), "Sin señal");
  assert.equal(lecturaIndice(68.1), "Favorable");
  assert.equal(lecturaIndice(45), "Bajo el neutro");
  assert.equal(nivelSeveridad(0.2), "baja");
  assert.equal(nivelSeveridad(0.5), "media");
  assert.equal(nivelSeveridad(0.8), "alta");
});
