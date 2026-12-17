// Tests of the view logic of DAI Quantum: timeline, avisos placement and data-table rows.
import assert from "node:assert/strict";
import { describe, it } from "node:test";

import type { Banda, EscenarioGuardado, PuntoHistorico, ResultadoEjecucion, Serie } from "../quantum";
import { QUANTUM_TEXTOS } from "../quantumTextos";
import {
  anioVigente, avisoMotorGuardado, avisoVersionGuardado, etiquetaAnio, filasTablaMatricula, intervaloMs, moverAnio, puedeModificar, rangoFirmado, rangosPorSerie, repartirAvisos,
  textoAcumulado, textoInterrupcion,
} from "../quantumVista";

describe("línea de tiempo", () => {
  const anios = [2026, 2027, 2028, 2029];
  it("moves one computed year at a time and stops at the ends", () => {
    assert.equal(moverAnio(anios, 2027, 1), 2028);
    assert.equal(moverAnio(anios, 2027, -1), 2026);
    assert.equal(moverAnio(anios, 2029, 1), 2029);
    assert.equal(moverAnio(anios, 2026, -1), 2026);
  });
  it("never lands on a year that was not computed", () => {
    assert.equal(moverAnio(anios, 2040, 1), 2029);
    assert.equal(anioVigente(anios, 2040), 2029);
    assert.equal(anioVigente(anios, 2028), 2028);
    assert.equal(anioVigente([], 2028), null);
  });
  it("plays faster at higher speed", () => {
    assert.ok(intervaloMs(2) < intervaloMs(1) && intervaloMs(1) < intervaloMs(0.5));
  });
});

describe("avisos", () => {
  it("sends saturated levers to the levers and titulación to its figure", () => {
    const r = repartirAvisos({ avisos: ["matricula_no_oficial", "titulacion_no_medible", "saturada:C1", "supuesto_efecto"], aviso_validacion: false });
    assert.deepEqual(r.saturadas, ["saturada:C1"]);
    assert.equal(r.titulacionNoMedible, true);
    assert.deepEqual(r.generales, ["matricula_no_oficial", "supuesto_efecto"]);
  });
  it("adds the validation warning from its flag once", () => {
    assert.deepEqual(repartirAvisos({ avisos: [], aviso_validacion: true }).generales, ["aviso_validacion"]);
    assert.deepEqual(repartirAvisos({ avisos: ["aviso_validacion"], aviso_validacion: true }).generales, ["aviso_validacion"]);
  });
});

const banda = (e: number, d = 10): Banda => ({ esperado: e, p5: e - d, p50: e, p95: e + d, extrapolado: false });
const serie = (xs: number[]): Serie => {
  const ceros = xs.map(() => banda(0));
  return { matricula_activa: xs.map((x) => banda(x)), ingresos: ceros, traslados_entrantes: ceros, egresos: ceros, titulados: null, cambio_programa: ceros, eliminacion: ceros, dejo_ucn: ceros };
};
const hist = (anio: number, m: number | null): PuntoHistorico => ({ anio, matricula_activa: m, ingresos: null, traslados_entrantes: null, egresos: null, titulados: null, cambio_programa: null, eliminacion: null, dejo_ucn: null });

describe("tabla de matrícula", () => {
  const r = { anios: [2026, 2027], base: serie([1000, 1010]), escenario: serie([1000, 1060]), diferencia: serie([0, 50]) } as unknown as ResultadoEjecucion;
  it("has one row per year, history and projection, in text", () => {
    const filas = filasTablaMatricula([hist(2025, 990), hist(2026, 1000)], r);
    assert.deepEqual(filas.map((f) => f[0]), ["2025", "2026", "2027"]);
    assert.deepEqual(filas[0], ["2025", "990", "—", "—", "—", "—", "—"]);
    assert.deepEqual(filas[2], ["2027", "—", "—", "1.010", "1.060", "1.050 a 1.070", "+50"]);
  });
  it("shows the official (SIES) figure next to the history, never in projected years", () => {
    const filas = filasTablaMatricula([hist(2025, 990), hist(2026, 1000)], r, [{ anio: 2025, matricula_oficial: 1100, programas: 3 }]);
    assert.deepEqual(filas[0], ["2025", "990", "1.100", "—", "—", "—", "—"]);
    assert.equal(filas[1][2], "—");
  });
  it("formats a signed range", () => {
    assert.equal(rangoFirmado(250, 580), "[+250 … +580]");
    assert.equal(rangoFirmado(-20, 30), "[−20 … +30]");
  });
});

describe("escenarios guardados", () => {
  const g = { autor_correo: "autora@ucn.cl" } as EscenarioGuardado;
  it("only the author or an administrator may archive or edit", () => {
    assert.equal(puedeModificar(g, { email: "Autora@UCN.cl ", is_admin: false }), true);
    assert.equal(puedeModificar(g, { email: "otra@ucn.cl", is_admin: true }), true);
    assert.equal(puedeModificar(g, { email: "otra@ucn.cl", is_admin: false }), false);
    assert.equal(puedeModificar(g, null), false);
  });
});

describe("años parciales", () => {
  it("labels only the cut year, whose flows cover one projected semester; the last projected year is a full year", () => {
    assert.equal(etiquetaAnio(2026, ["202620"]), "2026 (solo 2.º semestre)");
    assert.equal(etiquetaAnio(2036, ["203610", "203620"]), "2036");
    assert.equal(etiquetaAnio(2027, ["202710", "202720"]), "2027");
    assert.equal(etiquetaAnio(2027, undefined), "2027");
  });
  it("the cumulative label spans the full projected years with no half-year note", () => {
    assert.equal(textoAcumulado([2026, 2027, 2028, 2036]), "Acumulado 2027–2036");
    assert.equal(textoAcumulado([2026, 2027]), "Acumulado 2027–2027");
    assert.equal("acumuladoParcial" in QUANTUM_TEXTOS.flujos, false);
  });
});

describe("versión de un escenario guardado", () => {
  const g = { version_datos: "v1" } as EscenarioGuardado;
  it("warns while editing that the preview uses the current version but saving keeps the stored one", () => {
    const editando = avisoVersionGuardado(g, "v2", false);
    assert.ok(editando?.includes("v1") && editando.includes("v2"));
    assert.equal(editando, QUANTUM_TEXTOS.filtros.editandoVersionAnterior.split("{guardada}").join("v1").replace("{vigente}", "v2"));
  });
  it("says the saved run uses its own older version, and nothing when versions match", () => {
    assert.equal(avisoVersionGuardado(g, "v2", true), QUANTUM_TEXTOS.filtros.versionAnterior.replace("{version}", "v2"));
    assert.equal(avisoVersionGuardado(g, "v1", false), null);
    assert.equal(avisoVersionGuardado(null, "v2", false), null);
    // Con el motor en el navegador, un escenario de otra versión se calcula con la vigente: el aviso lo dice en vez de hablar de «una versión anterior».
    const enNavegador = avisoVersionGuardado(g, "v2", true, true);
    assert.match(enNavegador ?? "", /solo tiene la vigente \(v2\)/);
    assert.match(enNavegador ?? "", new RegExp(g.version_datos));
    assert.equal(avisoVersionGuardado(g, "v2", false, true), avisoVersionGuardado(g, "v2", false));
  });
  it("warns when the saved scenario's engine version differs from the one that computed the result", () => {
    const viejo = { version_motor: "1.1.0" } as EscenarioGuardado;
    const aviso = avisoMotorGuardado(viejo, { version_motor: "1.2.0" });
    assert.equal(aviso, QUANTUM_TEXTOS.filtros.motorAnterior.split("{guardada}").join("1.1.0").replace("{vigente}", "1.2.0"));
    assert.ok(aviso?.includes("1.1.0") && aviso.includes("1.2.0"));
    assert.equal(avisoMotorGuardado({ version_motor: "1.2.0" } as EscenarioGuardado, { version_motor: "1.2.0" }), null);
    assert.equal(avisoMotorGuardado(null, { version_motor: "1.2.0" }), null);
    assert.equal(avisoMotorGuardado(viejo, null), null);
  });
});

describe("interrupción", () => {
  it("states the share on interruption as part of the active enrollment", () => {
    assert.match(textoInterrupcion(3.04) ?? "", /3,0 %/);
    assert.equal(textoInterrupcion(null), null);
  });
});

describe("rango de cada indicador", () => {
  it("describes every served series in a fixed order, with titles labeled as Monte Carlo only", () => {
    const filas = rangosPorSerie({
      rangos: { matricula_activa: "monte_carlo", egresos: "ensanchado_backtest", cambio_programa: "ensanchado_backtest", eliminacion: "ensanchado_backtest",
        dejo_ucn: "ensanchado_backtest", ingresos: "solo_monte_carlo", traslados_entrantes: "solo_monte_carlo", titulados: "solo_monte_carlo" },
    });
    assert.deepEqual(filas.map((f) => f.serie), ["matricula_activa", "ingresos", "traslados_entrantes", "egresos", "titulados", "cambio_programa", "eliminacion", "dejo_ucn"]);
    const por = Object.fromEntries(filas.map((f) => [f.serie, f]));
    assert.equal(por.titulados.texto, QUANTUM_TEXTOS.rangos.solo_monte_carlo);
    assert.equal(por.egresos.texto, QUANTUM_TEXTOS.rangos.ensanchado_backtest);
    assert.equal(por.matricula_activa.texto, QUANTUM_TEXTOS.rangos.monte_carlo);
    assert.equal(por.titulados.nombre, QUANTUM_TEXTOS.series.titulados);
  });
  it("skips series the result does not describe", () => {
    assert.deepEqual(rangosPorSerie({ rangos: { matricula_activa: "monte_carlo" } }).map((f) => f.serie), ["matricula_activa"]);
  });
});

// ---- D149: reference with intake growth, people going through the year, official figure note ----
import type { Flujo } from "../quantum";
import { filasTablaFlujo, columnasTablaMatricula, oficialIncompleto, textoPasanEnElAnio, textoBaseSignifica, textoReferenciaCrecimiento, totalPasanEnElAnio } from "../quantumVista";

describe("referencia con crecimiento de ingresos", () => {
  const ref = { pct: 8, desde: 2026, hasta: 2041, ingresos: [2686, 2700, 2900], matricula_activa: [12143, 12500, 13431] };
  const r = { anios: [2026, 2027, 2036], base: serie([12143, 12300, 12918.4]), escenario: serie([12143, 12300, 12918.4]), diferencia: serie([0, 0, 0]),
              referencia_crecimiento: ref } as unknown as ResultadoEjecucion;
  r.base.ingresos = r.base.ingresos.map((b) => ({ ...b, esperado: 2686 }));
  it("says both figures of the last year, built from the data and flagged as an illustration", () => {
    assert.equal(textoReferenciaCrecimiento(r),
      "Con más matrícula nueva: la base, pero con los estudiantes nuevos subiendo de a poco hasta un 8 % más en 2041. En 2036 serían 13.431 en vez de 12.918. Es una ilustración, no un pronóstico.");
    const otra = { ...r, base: serie([1, 2, 3000]), referencia_crecimiento: { ...ref, matricula_activa: [1, 2, 3300], ingresos: [1, 2, 3], hasta: 2030, pct: 5.5 } } as unknown as ResultadoEjecucion;
    assert.match(textoReferenciaCrecimiento(otra) ?? "", /5,5 % más en 2030\. En 2036 serían 3\.300 en vez de 3\.000\./);
  });
  it("is null without a reference or when it does not line up with the years", () => {
    assert.equal(textoReferenciaCrecimiento({ ...r, referencia_crecimiento: null } as ResultadoEjecucion), null);
    assert.equal(textoReferenciaCrecimiento({ ...r, referencia_crecimiento: undefined } as ResultadoEjecucion), null);
    assert.equal(textoReferenciaCrecimiento({ ...r, referencia_crecimiento: { ...ref, matricula_activa: [1] } } as ResultadoEjecucion), null);
  });
  it("adds its column to the table only when the reference exists, and leaves the cut year empty like the chart", () => {
    const con = filasTablaMatricula([hist(2026, 12143)], r);
    assert.equal(columnasTablaMatricula(r).length, con[0].length);
    assert.deepEqual(columnasTablaMatricula(r).slice(3, 6), ["Base", "Con más matrícula nueva", "Escenario"]);
    assert.equal(textoBaseSignifica([2026, 2036]), "Base: cada año ingresan tantos estudiantes nuevos como en 2026, el año de corte.");
    assert.ok(!/ingresos/.test(textoBaseSignifica([2026]) + textoReferenciaCrecimiento(r)), "«ingresos» is ambiguous: it says matrícula nueva");
    assert.deepEqual(con.map((f) => f[4]), ["—", "12.500", "13.431"]);
    const sin = { ...r, referencia_crecimiento: null } as ResultadoEjecucion;
    assert.equal(columnasTablaMatricula(sin).length, 7);
    assert.equal(filasTablaMatricula([hist(2026, 1)], sin)[0].length, 7);
  });
});

describe("personas que pasan por el año", () => {
  const flujo = { anio: 2039, previo: 11500, ingresos: 2686, traslados_entrantes: 84, egresos: 0, cambio_programa: 0, eliminacion: 0, dejo_ucn: 0, siguen: 12000 } as Flujo;
  const r = { anios: [2026, 2039], flujos: [flujo], escenario: serie([12000, 12923.2]) } as unknown as ResultadoEjecucion;
  it("adds up what comes in and says what the active enrolment counts", () => {
    assert.equal(totalPasanEnElAnio(flujo), 14270);
    assert.equal(textoPasanEnElAnio(r, 2039, { tipo: "ucn", valores: [] }),
      "14.270 personas pasan por la UCN en 2039. La matrícula activa del otro gráfico es 12.923: cuenta a quienes están matriculados en el primer semestre, incluidos egresados que siguen matriculados, y no cuenta las interrupciones de estudios.");
  });
  it("names the unit of the scope", () => {
    assert.match(textoPasanEnElAnio(r, 2039, { tipo: "facultad", valores: ["Ingeniería"] }) ?? "", /pasan por la facultad en 2039/);
    assert.match(textoPasanEnElAnio(r, 2039, { tipo: "sede", valores: ["Coquimbo"] }) ?? "", /pasan por la sede en 2039/);
    assert.match(textoPasanEnElAnio(r, 2039, { tipo: "facultad", valores: ["Ingeniería", "Ciencias"] }) ?? "", /pasan por las facultades elegidas en 2039/);
    assert.match(textoPasanEnElAnio(r, 2039, { tipo: "sede", valores: ["Coquimbo", "Antofagasta"] }) ?? "", /pasan por las sedes elegidas en 2039/);
    assert.match(textoPasanEnElAnio(r, 2039, { tipo: "carreras", valores: ["A"] }) ?? "", /pasan por la carrera en 2039/);
    assert.match(textoPasanEnElAnio(r, 2039, { tipo: "carreras", valores: ["A", "B"] }) ?? "", /pasan por las carreras elegidas en 2039/);
    assert.match(textoPasanEnElAnio(r, 2039) ?? "", /pasan por la UCN/);
  });
  it("is null for a year without flows (the cut year)", () => {
    assert.equal(textoPasanEnElAnio(r, 2026), null);
  });
  it("tabulates the total and the active enrolment next to the flows", () => {
    const filas = filasTablaFlujo(flujo, 12923.2);
    assert.deepEqual(filas[0], ["Personas que pasan en el año", "14.270"]);
    assert.deepEqual(filas[filas.length - 1], ["Matrícula activa en el primer semestre", "12.923,2"]);
    assert.ok(filas.some((f) => f[0] === "Vienen del año anterior" && f[1] === "11.500"));
  });
});

describe("nota de la cifra oficial", () => {
  const punto = (completo?: boolean, programas = 45) => ({ anio: 2026, matricula_oficial: 10900, programas, ...(completo === undefined ? {} : { completo }) });
  const ucn = { tipo: "ucn" as const, valores: [] };
  it("flags a partial sum when any visible point says it is not complete", () => {
    assert.equal(oficialIncompleto([punto(true), punto(false)], ucn, 61), true);
    assert.equal(oficialIncompleto([punto(true, 61)], ucn, 61), false);
    assert.equal(oficialIncompleto([punto(false)], { tipo: "carreras", valores: ["A"] }, 61), true);
  });
  it("an older package (no flag) counts as partial only for the whole UCN with fewer official programs than catalogued", () => {
    assert.equal(oficialIncompleto([punto(undefined, 45)], ucn, 61), true);
    assert.equal(oficialIncompleto([punto(undefined, 61)], ucn, 61), false);
    assert.equal(oficialIncompleto([punto(undefined, 3)], { tipo: "sede", valores: ["Coquimbo"] }, 61), false);
    assert.equal(oficialIncompleto([], ucn, 61), false);
  });
  it("the note says the diamonds add only the programs with their own SIES figure when they are partial", () => {
    const T = QUANTUM_TEXTOS.resultados;
    assert.match(T.oficialParcialNota, /solo las carreras que tienen cifra oficial \(SIES\) propia/);
    assert.match(T.oficialParcialNota, /no son el total/);
  });
});
