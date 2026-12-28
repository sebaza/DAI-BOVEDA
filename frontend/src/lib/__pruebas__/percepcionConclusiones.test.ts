import assert from "node:assert/strict";
import { test } from "node:test";

import type { AnomaliaItem, SintesisArea, SintesisResponse } from "../percepcion";
import { conclusionAlertas, conclusionComparar, conclusionConversacion, conclusionResumen } from "../percepcionConclusiones";

const resumen = (global: Partial<NonNullable<SintesisResponse["global"]>>, hay = true) =>
  ({
    hay_datos: hay,
    n_min_evidencia: 30,
    global: hay
      ? { n_comentarios: 9924, indice: 68.1, distribucion: { positivo: 5866, neutral: 3211, negativo: 847 }, ...global }
      : null,
  }) as SintesisResponse;

test("Resumen: índice, lectura y reparto en una sola frase", () => {
  assert.equal(
    conclusionResumen(resumen({})),
    "En el período elegido la percepción es favorable: índice 68,1 de 100, con 9.924 comentarios (59,1\u00a0% positivos y 8,5\u00a0% negativos).",
  );
});

test("Resumen: sin datos, muestra chica o detalle oculto", () => {
  assert.equal(conclusionResumen(resumen({}, false)), "No hay comentarios para lo que eligió.");
  assert.equal(conclusionResumen(null), "No hay comentarios para lo que eligió.");
  assert.match(conclusionResumen(resumen({ n_comentarios: 12, indice: 40 })), /^Hay solo 12 comentarios: son muy pocos para sacar una conclusión/);
  assert.match(conclusionResumen(resumen({ n_comentarios: 3, indice: null, distribucion: null })), /^Hay solo 3 comentarios/);
  assert.equal(
    conclusionResumen(resumen({ n_comentarios: 1, indice: null, distribucion: null })),
    "Hay solo 1 comentario: es muy poco para sacar una conclusión.",
  );
});

const area = (nombre: string, indice: number | null, evidencia = true, extra: Partial<SintesisArea> = {}) =>
  ({ nombre, indice, evidencia_suficiente: evidencia, n_comentarios: 40, ...extra }) as SintesisArea;

test("Comparar: mejor y peor entre las áreas con muestra suficiente", () => {
  const areas = [area("Derecho", 55), area("Ciencias", 72.3), area("Chica", 10, false), area("Oculta", 5, true, { detalle_suprimido: true })];
  assert.equal(
    conclusionComparar(areas, "facultad", 30),
    "Entre las facultades con muestra suficiente, la mejor evaluada es Ciencias (72,3) y la peor es Derecho (55,0).",
  );
});

test("Comparar: una sola área o ninguna", () => {
  assert.equal(conclusionComparar([area("Derecho", 55)], "departamento", 30), "Solo Derecho tiene muestra suficiente (55,0): no hay otro departamento con el cual comparar.");
  assert.equal(conclusionComparar([area("Norte", 55, false)], "campus", 30), "Ninguna sede llega a los 30 comentarios, así que no se puede comparar.");
});

const anomalia = (fecha: string, severidad: number, fecha_fin?: string) => ({ fecha, fecha_fin, severidad }) as AnomaliaItem;

test("Alertas: cuántas quincenas y la más marcada", () => {
  assert.equal(
    conclusionAlertas({ anomalias: [anomalia("2025-03-03", 0.4), anomalia("2025-05-05", 0.9, "2025-05-18")], unidadSemanas: 2, nMenciones: 3 }),
    "En el período elegido, 2 quincenas se apartaron de lo habitual; la más marcada fue la del 05/05/2025 al 18/05/2025 (severidad alta). Además, 3 comentarios mencionan paro, toma u otros términos de conflicto.",
  );
});

test("Alertas: sin señales, unidad de una semana y datos que no cargaron", () => {
  assert.equal(
    conclusionAlertas({ anomalias: [], unidadSemanas: 2, nMenciones: 0 }),
    "En el período elegido ninguna quincena se apartó de lo habitual y no hay menciones de términos de conflicto.",
  );
  assert.equal(
    conclusionAlertas({ anomalias: [anomalia("2025-05-05", 0.6)], unidadSemanas: 1, nMenciones: null }),
    "En el período elegido, 1 semana se apartó de lo habitual; la más marcada fue la del 05/05/2025 (severidad media).",
  );
  assert.equal(conclusionAlertas({ anomalias: null, unidadSemanas: 2, nMenciones: null }), "No se pudieron revisar las alertas.");
});

test("Conversación: comentarios y emoción más frecuente", () => {
  const emociones = [
    { emocion: "sin_emocion", etiqueta: "Sin emoción", n: 60 },
    { emocion: "joy", etiqueta: "Alegría", n: 30 },
    { emocion: "anger", etiqueta: "Enojo", n: 10 },
  ];
  assert.equal(
    conclusionConversacion({ nComentarios: 100, emociones }),
    "Hay 100 comentarios en el período elegido; la emoción más frecuente es alegría (30\u00a0% de los comentarios).",
  );
  assert.equal(conclusionConversacion({ nComentarios: 0, emociones: [] }), "No hay comentarios para lo que eligió.");
  assert.equal(conclusionConversacion({ nComentarios: 4, emociones }), "Hay solo 4 comentarios en el período elegido: léalos uno a uno, no alcanzan para hablar de una tendencia.");
  assert.equal(conclusionConversacion({ nComentarios: 100, emociones: [] }), "Hay 100 comentarios en el período elegido.");
});
