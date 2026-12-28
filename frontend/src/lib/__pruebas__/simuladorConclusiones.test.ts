// Tests of the one-sentence conclusion of each tab of DAI Simulador (synthetic figures only).
import assert from "node:assert/strict";
import { describe, it } from "node:test";

import type { Banda, ResultadoCampus, ResultadoEjecucion, ResultadoSalud, Serie } from "../quantum";
import { conclusionCampus, conclusionEscenarios, conclusionFinanzas, hayEscenario } from "../simuladorConclusiones";

const banda = (esperado: number, d = 0): Banda => ({ esperado, p5: esperado - d, p50: esperado, p95: esperado + d, extrapolado: false });
const serie = (m: number[], d = 0) => ({ matricula_activa: m.map((x) => banda(x, d)) }) as unknown as Serie;
const res = (base: number[], esc: number[], d = 0, extra: Partial<ResultadoEjecucion> = {}) =>
  ({ anios: [2026, 2036], base: serie(base, d), escenario: serie(esc, d), finanzas: null, ...extra }) as unknown as ResultadoEjecucion;
const M = 1e6;
const ref = (anio: number, base: number, esc: number) => ({ anio, base: { resultado: [0, base * M] }, escenario: { resultado: [0, esc * M] } });
const conSalud = (referencias: ReturnType<typeof ref>[], esc = [100, 100]) => res([100, 100], esc, 0, { salud: { historia: [], nota: "", referencias } as unknown as ResultadoSalud });

describe("conclusión de Escenarios", () => {
  it("without changes compares with the first year and gives the probable range", () => {
    assert.equal(conclusionEscenarios(res([12159, 12910], [12159, 12910], 100), null),
      "Si todo sigue como hoy, en 2036 habría 12.910 estudiantes, 751 más que en 2026 (rango probable: 12.810 a 13.010).");
  });
  it("with a scenario compares with the base and names the scope", () => {
    assert.equal(conclusionEscenarios(res([100, 200], [100, 190]), "Ciencias"), "Con su escenario, en 2036 habría 190 estudiantes en Ciencias, 10 menos que en la base.");
  });
  it("a scenario that only moves money says the enrollment is the same", () => {
    const r = res([100, 200], [100, 200], 0, { contribuciones: [{}] as never });
    assert.equal(hayEscenario(r), true);
    assert.equal(conclusionEscenarios(r, null), "Con su escenario, en 2036 habría 200 estudiantes, los mismos que en la base.");
  });
});

describe("conclusión de Finanzas", () => {
  it("states the UCN result with its reference year", () => {
    assert.equal(conclusionFinanzas(conSalud([ref(2025, 500, 500)]), null), "Si todo sigue como hoy, en 2036 la UCN tendría un superávit de 500 M$, con los montos de 2025.");
  });
  it("with a scenario compares with the base", () => {
    assert.equal(conclusionFinanzas(conSalud([ref(2025, -20, 30)], [100, 110]), null),
      "Con su escenario, en 2036 la UCN tendría un superávit de 30 M$ (en la base, déficit de 20 M$), con los montos de 2025.");
  });
  it("gives both figures when the sign depends on the reference year", () => {
    assert.equal(conclusionFinanzas(conSalud([ref(2024, -3134, -3134), ref(2025, 3923, 3923)]), 2025),
      "Si todo sigue como hoy, en 2036 el resultado de la UCN sería un déficit de 3.134 M$ con los montos de 2024 y un superávit de 3.923 M$ con los de 2025: el signo depende del año de referencia.");
  });
  it("is silent without financial figures", () => {
    assert.equal(conclusionFinanzas(res([1, 1], [1, 1]), null), null);
  });
});

describe("conclusión de Campus", () => {
  const unidad = (sede: string, b: number, e: number) => ({ sede, facultad: "F", matricula_base: [b], matricula_escenario: [e], carreras: [] });
  const campus = { unidades: [unidad("Antofagasta", 9000, 9000), unidad("Coquimbo", 3000, 3000)] } as unknown as ResultadoCampus;
  it("says how many students each site has", () => {
    assert.equal(conclusionCampus(campus, 2036, 0, false), "Si todo sigue como hoy, en 2036 habría 9.000 estudiantes en Antofagasta y 3.000 en Coquimbo.");
  });
  it("with a scenario compares each site with the base", () => {
    const c = { unidades: [unidad("Antofagasta", 9000, 9100), unidad("Coquimbo", 3000, 3000)] } as unknown as ResultadoCampus;
    assert.equal(conclusionCampus(c, 2036, 0, true), "Con su escenario, en 2036 habría 9.100 estudiantes en Antofagasta (100 más que en la base) y 3.000 en Coquimbo (los mismos que en la base).");
  });
  it("is silent without units", () => {
    assert.equal(conclusionCampus({ unidades: [] } as unknown as ResultadoCampus, 2036, 0, false), null);
  });
});
