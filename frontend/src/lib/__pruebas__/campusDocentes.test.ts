// Tests of the students-per-professor indicator of the «Campus» view (D158): ratio, rows for a year, order and the reading sentence. Invented figures.
import assert from "node:assert/strict";
import { describe, it } from "node:test";

import { detalleDocentes, etiquetaRazon, textoCambioRazon, facultadesOrdenadas, filaDe, fraseDocentes, hayCambio, hayDocentes, razon, razonesEn, textoDiferencia, textoRazon } from "../campusDocentes";
import type { DocentesCampus, FilaDocentes } from "../quantum";

const ANIOS = [2026, 2027, 2028];
const fila = (nivel: FilaDocentes["nivel"], sede: string, facultad: string, mb: number[], me: number[], jb: number[], je: number[] = jb): FilaDocentes =>
  ({ nivel, sede, facultad, matricula_base: mb, matricula_escenario: me, jce_base: jb, jce_escenario: je });
const docentes = (filas: FilaDocentes[]): DocentesCampus => ({ anio: 2026, anio_pesos: 2025, personas: 40, jce: 36, personas_hora: 12, jce_hora: 4.5, filas, sin_asignar: { Antofagasta: 4 } });
// UCN: 20 students per JCE at the cut, 22 and 24 later; the scenario gives 1 more student per JCE in the last year.
const UCN = fila("ucn", "", "", [200, 220, 240], [200, 220, 252], [10, 10, 10]);
const SEDE_A = fila("sede", "Antofagasta", "", [100, 110, 120], [100, 110, 120], [4, 4, 4]);

describe("razon", () => {
  it("divides students by JCE and gives null without JCE or with a number that is not one", () => {
    assert.equal(razon(30, 10), 3);
    assert.equal(razon(30, 0), null);
    assert.equal(razon(Number.NaN, 10), null);
    assert.equal(razon(undefined, 10), null);
    assert.equal(razon(-1, 10), null);
    assert.equal(razon(0, 10), 0);
  });
});

describe("razonesEn", () => {
  it("reads base, scenario, cut year and their difference at the year index", () => {
    const r = razonesEn(UCN, 2);
    assert.deepEqual([r.corte, r.base, r.escenario], [20, 24, 25.2]);
    assert.ok(Math.abs(r.diferencia! - 1.2) < 1e-9);
    assert.deepEqual([r.estudiantes, r.jce], [252, 10]);
  });
  it("gives null when the year is outside the series", () => {
    const r = razonesEn(UCN, 7);
    assert.deepEqual([r.base, r.escenario, r.diferencia], [null, null, null]);
  });
});

describe("facultadesOrdenadas", () => {
  it("keeps only faculties, sorted by the scenario ratio from the highest, rows without ratio last and ties by name", () => {
    const d = docentes([UCN, SEDE_A,
      fila("facultad", "Coquimbo", "Medicina", [60, 60, 60], [60, 60, 60], [4, 4, 4]),
      fila("facultad", "Antofagasta", "Ciencias", [80, 80, 80], [80, 80, 80], [2, 2, 2]),
      fila("facultad", "Antofagasta", "Educación", [30, 30, 30], [30, 30, 30], [0, 0, 0]),
      fila("facultad", "Coquimbo", "Ciencias", [30, 30, 30], [30, 30, 30], [2, 2, 2])]);
    assert.deepEqual(facultadesOrdenadas(d, 1).map((r) => `${r.fila.sede}|${r.fila.facultad}`),
      ["Antofagasta|Ciencias", "Coquimbo|Ciencias", "Coquimbo|Medicina", "Antofagasta|Educación"]);
  });
});

describe("filaDe y hayDocentes", () => {
  it("finds the UCN and a sede and says whether there is anything to show", () => {
    const d = docentes([UCN, SEDE_A]);
    assert.equal(filaDe(d, "ucn"), UCN);
    assert.equal(filaDe(d, "sede", "Antofagasta"), SEDE_A);
    assert.equal(filaDe(d, "sede", "Coquimbo"), null);
    assert.equal(hayDocentes(d), true);
    assert.equal(hayDocentes(null), false);
    assert.equal(hayDocentes(docentes([SEDE_A])), false);
    assert.equal(hayDocentes(docentes([fila("ucn", "", "", [1], [1], [0])])), false);
  });
});

describe("fraseDocentes", () => {
  it("only states the figure in the cut year", () => {
    assert.equal(fraseDocentes(docentes([UCN]), 0, ANIOS), "En 2026 hay 20,0 estudiantes por cada jornada de planta.");
  });
  it("compares with the cut year (more) and, with a scenario, with the base", () => {
    assert.equal(fraseDocentes(docentes([UCN]), 2, ANIOS),
      "En 2028 habría 25,2 estudiantes por cada jornada de planta, 5,2 más que en 2026. Con las variables elegidas, es 1,2 más que en la base.");
  });
  it("omits the base when there is no difference and says menos or igual by the data", () => {
    assert.equal(fraseDocentes(docentes([UCN]), 1, ANIOS), "En 2027 habría 22,0 estudiantes por cada jornada de planta, 2,0 más que en 2026.");
    const baja = fila("ucn", "", "", [200, 180, 200], [200, 180, 200], [10, 10, 10], [10, 10, 10]);
    assert.equal(fraseDocentes(docentes([baja]), 1, ANIOS), "En 2027 habría 18,0 estudiantes por cada jornada de planta, 2,0 menos que en 2026.");
    assert.equal(fraseDocentes(docentes([baja]), 2, ANIOS), "En 2028 habría 20,0 estudiantes por cada jornada de planta, igual que en 2026.");
  });
  it("says menos than the base when the scenario adds staff, and gives null without a UCN row or ratio", () => {
    const mas = fila("ucn", "", "", [200, 200, 200], [200, 200, 200], [10, 10, 10], [10, 10, 12.5]);
    assert.equal(fraseDocentes(docentes([mas]), 2, ANIOS), "En 2028 habría 16,0 estudiantes por cada jornada de planta, 4,0 menos que en 2026. Con las variables elegidas, es 4,0 menos que en la base.");
    assert.equal(fraseDocentes(docentes([SEDE_A]), 1, ANIOS), null);
    assert.equal(fraseDocentes(docentes([fila("ucn", "", "", [1], [1], [0])]), 0, [2026]), null);
  });
});

describe("hayCambio", () => {
  it("is true only when some row moves by at least half a tenth against the base", () => {
    assert.equal(hayCambio([razonesEn(SEDE_A, 2), razonesEn(UCN, 1)]), false);
    assert.equal(hayCambio([razonesEn(SEDE_A, 2), razonesEn(UCN, 2)]), true);
    assert.equal(hayCambio([]), false);
  });
});

describe("detalleDocentes y textos", () => {
  it("writes base and cut year, leaves the base out when equal and nothing in the cut year", () => {
    assert.equal(detalleDocentes(razonesEn(UCN, 2), 2, 2026), "Base 24,0 · en 2026: 20,0");
    assert.equal(detalleDocentes(razonesEn(UCN, 1), 1, 2026), "en 2026: 20,0");
    assert.equal(detalleDocentes(razonesEn(UCN, 0), 0, 2026), null);
  });
  it("shows one decimal with a decimal comma, a typographic minus and a dash without ratio", () => {
    assert.equal(textoRazon(31), "31,0");
    assert.equal(textoRazon(null), "—");
    assert.equal(textoDiferencia(3.24), "+3,2");
    assert.equal(textoDiferencia(-0.46), "−0,5");
    assert.equal(textoDiferencia(0.01), "0,0");
    assert.equal(textoDiferencia(null), "—");
  });
});

describe("textos de la razón en el mapa", () => {
  it("writes the value alone without a difference and with the percentage when there is one", () => {
    assert.equal(etiquetaRazon({ escenario: 29.5, diferencia: 0, pct: 0 }), "29,5");
    assert.equal(etiquetaRazon({ escenario: 29.52, diferencia: 0.04, pct: 0.1 }), "29,5");
    assert.equal(etiquetaRazon({ escenario: 32.4, diferencia: 2.9, pct: 9.8 }), "32,4 · +9,8 %");
    assert.equal(etiquetaRazon({ escenario: 27, diferencia: -3, pct: -10 }), "27,0 · −10,0 %");
    assert.equal(etiquetaRazon({ escenario: 27, diferencia: -3, pct: null }), "27,0");
  });
  it("writes the signed change with its percentage, or says there is none", () => {
    assert.equal(textoCambioRazon({ diferencia: 2.9, pct: 9.8 }), "+2,9 (+9,8 %)");
    assert.equal(textoCambioRazon({ diferencia: -3, pct: null }), "−3,0");
    assert.equal(textoCambioRazon({ diferencia: 0.01, pct: 0.03 }), "Sin cambio frente a la base");
  });
});
