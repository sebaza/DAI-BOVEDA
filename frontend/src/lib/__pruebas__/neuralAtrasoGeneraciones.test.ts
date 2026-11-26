// Pruebas de las funciones puras de la trayectoria por generación (todas las generaciones, las que siguen en curso marcadas) y de la distribución del atraso al egreso.
import assert from "node:assert/strict";
import { describe, it } from "node:test";

import type { HistAtraso, HistGeneracionFila } from "../neural";
import { etiquetaGeneracion, filasTrayectoriaGeneraciones, notaObservacionGeneracion, partesGeneraciones } from "../neuralGeneraciones";
import { cobertura, etiquetaAtraso, filasAtraso, resumenOportuna, textoOportuna } from "../neuralAtraso";

const cerrada = (cohorte: number): HistGeneracionFila => ({
  cohorte, n: 100, pocos_casos: false, estado: "cerrada", semestres_observados: 14,
  resultado: { egresados: 50, matriculados: 5, cambio_programa: 10, dejaron_ucn: 15, eliminados: 20, sin_informacion: 0 }, siguieron_2do_anio: null,
});
const enCurso = (cohorte: number, sem: number): HistGeneracionFila => ({
  cohorte, n: 200, pocos_casos: false, estado: "en_curso", semestres_observados: sem,
  resultado: { egresados: 3, cambio_programa: 10, dejaron_ucn: 30, eliminados: 20, matriculado_en_plazo: 100, matriculado_sobre_plazo: 7, sin_matricula_actual: 30 }, siguieron_2do_anio: null,
});

describe("trayectoria de todas las generaciones", () => {
  it("conserva todas las generaciones, las cerradas y las en curso, de la más antigua a la más nueva", () => {
    const f = filasTrayectoriaGeneraciones([enCurso(2022, 8), cerrada(2019), cerrada(2018), enCurso(2026, 1)]);
    assert.deepEqual(f.map((x) => x.cohorte), [2018, 2019, 2022, 2026]);
  });
  it("no rellena con ceros: una generación sin ingresos no se dibuja", () => {
    assert.deepEqual(filasTrayectoriaGeneraciones([{ ...cerrada(2018), n: 0 }, cerrada(2019)]).map((x) => x.cohorte), [2019]);
  });
  it("marca «en curso» en la etiqueta y deja la cerrada sin marca", () => {
    assert.equal(etiquetaGeneracion(cerrada(2019)), "2019");
    assert.equal(etiquetaGeneracion(enCurso(2022, 8)), "2022 (en curso)");
  });
  it("las partes dibujadas son las que alguna generación tiene, con las tres de quien aún no cierra al final", () => {
    assert.deepEqual(partesGeneraciones([cerrada(2019)]), ["egresados", "matriculados", "cambio_programa", "dejaron_ucn", "eliminados"]);
    assert.deepEqual(partesGeneraciones([cerrada(2019), enCurso(2022, 8)]), ["egresados", "matriculados", "cambio_programa", "dejaron_ucn", "eliminados", "matriculado_en_plazo", "matriculado_sobre_plazo", "sin_matricula_actual"]);
  });
  it("dice hasta dónde llega la observación de una generación en curso, sin extrapolar", () => {
    assert.match(notaObservacionGeneracion(enCurso(2022, 8)) ?? "", /8 semestres/);
    assert.match(notaObservacionGeneracion(enCurso(2026, 1)) ?? "", /1 semestre\b/);
    assert.equal(notaObservacionGeneracion(cerrada(2019)), null);
  });
});

const atraso = (extra: Partial<HistAtraso> = {}): HistAtraso => ({
  regla: "x", plazo_oportuna_sem: 2, n: 120, sin_duracion: 0, cohortes: [2015, 2025],
  filas: [
    { anios: 0, observados: 120, egresados: 30, hasta_aqui: 30, pct: 0.25, pct_acumulado: 0.25, sin_seguimiento: 0, cohortes: [2015, 2025], pocos_casos: false },
    { anios: 1, observados: 100, egresados: 30, hasta_aqui: 55, pct: 0.3, pct_acumulado: 0.55, sin_seguimiento: 20, cohortes: [2015, 2024], pocos_casos: false },
    { anios: 2, observados: 8, egresados: 2, hasta_aqui: 5, pct: 0.25, pct_acumulado: 0.625, sin_seguimiento: 112, cohortes: [2015, 2015], pocos_casos: true },
  ],
  oportuna: { plazo_sem: 2, observados: 100, egresados: 55, pct: 0.55, pocos_casos: false },
  ...extra,
});

describe("distribución del atraso al egreso", () => {
  it("nombra cada año de atraso: sin atraso, 1 año, 2 años, 3 años…", () => {
    assert.deepEqual([0, 1, 2, 5].map(etiquetaAtraso), ["Sin atraso", "1 año de atraso", "2 años de atraso", "5 años de atraso"]);
  });
  it("lista todos los años con su base observada y deja explícito a quién no se cuenta", () => {
    const f = filasAtraso(atraso());
    assert.deepEqual(f.map((x) => x.etiqueta), ["Sin atraso", "1 año de atraso", "2 años de atraso"]);
    assert.equal(f[1].observados, 100);
    assert.equal(f[1].sinSeguimiento, 20);
    assert.equal(f[2].pocos, true);
  });
  it("sin distribución no hay filas", () => {
    assert.deepEqual(filasAtraso(null), []);
    assert.deepEqual(filasAtraso(undefined), []);
  });
  it("la titulación oportuna es la duración nominal más 1 año", () => {
    const r = resumenOportuna(atraso());
    assert.deepEqual(r && { e: r.egresados, o: r.observados, p: r.pct }, { e: 55, o: 100, p: 0.55 });
    assert.match(textoOportuna(), /más 1 año/);
    assert.equal(resumenOportuna(atraso({ oportuna: null })), null);
  });
  it("dice qué generaciones y qué cobertura tiene cada año", () => {
    const f = filasAtraso(atraso());
    assert.equal(cobertura(f[1]), "Generaciones 2015 a 2024");
    assert.equal(cobertura(f[2]), "Generación 2015");
  });
});
