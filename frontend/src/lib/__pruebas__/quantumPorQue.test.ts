// Tests of «Por qué cambia» (D150): the lead sentence, the table of contributions and the steps of each variable, all from the result itself.
import assert from "node:assert/strict";
import { describe, it } from "node:test";

import type { Banda, ContribucionVariable, ResultadoEjecucion, ResultadoSalud, Serie } from "../quantum";
import { bloquesPorQue, frasePrincipal, porQue, tablaAportes, tipoAbierto, totales } from "../quantumPorQue";
import { QUANTUM_TEXTOS } from "../quantumTextos";

const ANIOS = [2026, 2027, 2028, 2029];
const banda = (v: number): Banda => ({ esperado: v, p5: v, p50: v, p95: v, extrapolado: false });
const lista = (vs: number[]): Banda[] => vs.map(banda);
const serie = (m: number[], e: number[]): Serie => ({ matricula_activa: lista(m), egresos: lista(e), ingresos: lista(m), traslados_entrantes: lista(m), titulados: lista(e), cambio_programa: lista(e), eliminacion: lista(e), dejo_ucn: lista(e) }) as unknown as Serie;
const ceros = [0, 0, 0, 0];
const k = (tipo: string, parte: Partial<ContribucionVariable> = {}): ContribucionVariable => ({ tipo, matricula: ceros, ingresos: ceros, egresos: ceros, salidas: ceros, titulados: ceros, ingreso: null, no_percibido: null, margen: null, ...parte });

/** A result whose scenario − base is `dm` per year of enrolment, `de` per year of egresses and, when `dinero`, `di` / `dg` pesos of income / margin in each year. */
function resultado(o: { dm?: number[]; de?: number[]; contribuciones?: ContribucionVariable[] | null; dinero?: { di: number[]; dg?: number[] } } = {}): ResultadoEjecucion {
  const dm = o.dm ?? ceros, de = o.de ?? ceros;
  const base = [1000, 1000, 1000, 1000];
  const fin = o.dinero ? (() => {
    const ib = [5e9, 5e9, 5e9, 5e9];
    const ie = ib.map((v, i) => v + o.dinero!.di[i]);
    const mb = [2e9, 2e9, 2e9, 2e9];
    const me = o.dinero.dg ? mb.map((v, i) => v + o.dinero!.dg![i]) : null;
    return { ingreso_base: lista(ib), ingreso_escenario: lista(ie), no_percibido_base: ib, no_percibido_escenario: ib,
      margen: me ? { margen_base: lista(mb), margen_escenario: lista(me) } : null };
  })() : null;
  return {
    anios: ANIOS, base: serie(base, [100, 100, 100, 100]), escenario: serie(base.map((v, i) => v + dm[i]), [100, 100, 100, 100].map((v, i) => v + de[i])),
    finanzas: fin, contribuciones: o.contribuciones === undefined ? null : o.contribuciones,
  } as unknown as ResultadoEjecucion;
}
const TX = QUANTUM_TEXTOS.porQue;

describe("frase principal", () => {
  it("states the net change of the last year with its percentage", () => {
    assert.equal(frasePrincipal(resultado({ dm: [0, 50, 100, 129] })), "En 2029 habría 129 estudiantes más que en la base (+12,9 %).");
    assert.equal(frasePrincipal(resultado({ dm: [0, -50, -100, -1] })), "En 2029 habría 1 estudiante menos que en la base (−0,1 %).");
  });
  it("says so and gives the income or the margin when the enrolment does not change", () => {
    const f = frasePrincipal(resultado({ dinero: { di: [0, 0, 0, 12.34e6], dg: [0, 0, 0, -4.5e6] } }));
    assert.equal(f, "En 2029 la matrícula no cambia, pero el ingreso por arancel sube 12,3 M$ y el margen de docencia baja 4,5 M$.");
  });
  it("falls back to the titles and then to nothing", () => {
    const r = resultado({ contribuciones: [k("titulacion")] });
    r.escenario.titulados = lista([100, 110, 110, 110]);
    assert.match(frasePrincipal(r) ?? "", /la matrícula no cambia, pero entre 2027 y 2029 habría 30 titulados más\.$/);
    assert.equal(frasePrincipal(resultado()), null);
  });
});

describe("totales y tabla", () => {
  const r = resultado({
    dm: [0, 40, 80, 120], de: [0, 1, 2, 3],
    contribuciones: [k("matricula_nueva", { matricula: [0, 30, 70, 100], egresos: [0, 1, 1, 2] }), k("retencion_primer_anio", { matricula: [0, 20, 40, 60], egresos: [0, 0, 1, 2] })],
  });
  it("matches the summary cards: last-year enrolment and egresses accumulated over the projected years", () => {
    const t = totales(r);
    assert.equal(t.matricula, 120);
    assert.equal(t.egresos, 6);
  });
  it("shows each variable, the combination effect and the total", () => {
    const t = tablaAportes(r)!;
    assert.deepEqual(t.columnas.map((c) => c.texto), ["Matrícula 2029", "Egresos acumulados"]);
    assert.deepEqual(t.filas.map((f) => f.etiqueta), ["Matrícula nueva", "Retención de primer año", "Efecto de combinarlas", "Total"]);
    assert.deepEqual(t.filas[0].celdas, ["+100", "+4"]);
    assert.deepEqual(t.filas[2].celdas, ["−40", "−1"]);
    assert.deepEqual(t.filas[3].celdas, ["+120", "+6"]);
    assert.equal(t.hayCombinacion, true);
  });
  it("omits the combination row when the parts add up to the total", () => {
    const sumaExacta = resultado({ dm: [0, 50, 110, 160], de: [0, 1, 2, 4], contribuciones: [k("matricula_nueva", { matricula: [0, 30, 70, 100], egresos: [0, 1, 1, 2] }), k("retencion_primer_anio", { matricula: [0, 20, 40, 60], egresos: [0, 0, 1, 2] })] });
    const t = tablaAportes(sumaExacta)!;
    assert.deepEqual(t.filas.map((f) => f.tipo), ["variable", "variable", "total"]);
    assert.equal(t.hayCombinacion, false);
  });
  it("adds income and margin columns only when every variable has them, in M$", () => {
    const con = resultado({
      dm: [0, 0, 0, 0], dinero: { di: [0, 0, 0, 30e6], dg: [0, 0, 0, 10e6] },
      contribuciones: [k("arancel", { ingreso: [0, 0, 0, 20e6], margen: [0, 0, 0, 20e6] }), k("planta_academica", { ingreso: ceros, margen: [0, 0, 0, -5e6] })],
    });
    const t = tablaAportes(con)!;
    assert.deepEqual(t.columnas.map((c) => c.id), ["matricula", "egresos", "ingreso", "margen"]);
    assert.deepEqual(t.filas[0].celdas, ["0", "0", "+20 M$", "+20 M$"]);
    assert.deepEqual(t.filas.at(-1)!.celdas.slice(2), ["+30 M$", "+10 M$"]);
    const sinMargen = tablaAportes(resultado({ dinero: { di: ceros }, contribuciones: [k("arancel", { ingreso: ceros }), k("becas_propias", { ingreso: ceros })] }))!;
    assert.deepEqual(sinMargen.columnas.map((c) => c.id), ["matricula", "egresos", "ingreso"]);
  });
  it("is not offered with a single variable type", () => {
    assert.equal(tablaAportes(resultado({ contribuciones: [k("matricula_nueva")] })), null);
  });
});

describe("bloques por variable", () => {
  it("explains a growing intake with the figures of the run", () => {
    const r = resultado({ dm: [0, 10, 60, 120], contribuciones: [k("matricula_nueva", { matricula: [0, 10, 60, 120], ingresos: [0, 10, 20, 30], egresos: [0, 0, 5, 20], salidas: [0, 0, 3, 8] })] });
    const b = bloquesPorQue(r)[0];
    assert.equal(b.nombre, "Matrícula nueva");
    assert.equal(b.pasos[0], "Entre 2027 y 2029 ingresan 60 personas más.");
    assert.equal(b.pasos[1], "Cada cohorte se suma a las anteriores, por eso el efecto crece con los años: 10 estudiantes más en 2027 y 120 estudiantes más en 2029.");
    assert.equal(b.pasos[2], "No todas siguen matriculadas en 2029: con las mismas tasas de la base, 25 egresan y 11 dejan la UCN en ese periodo (incluye el segundo semestre de 2029, posterior a la medición de la matrícula).");
    assert.equal(b.pasos.length, 3);
    assert.equal(b.supone, TX.supone.matricula_nueva);
    assert.equal(b.efecto, "+120 estudiantes en 2029");
  });
  it("uses the net sign of the figures, not the direction of the slider", () => {
    const r = resultado({ contribuciones: [k("matricula_nueva", { matricula: [0, -10, -40, -90], ingresos: [0, -10, -20, -30], egresos: [0, 0, -5, -20], salidas: [0, 0, -3, -8] })] });
    const b = bloquesPorQue(r)[0];
    assert.equal(b.pasos[0], "Entre 2027 y 2029 ingresan 60 personas menos.");
    assert.match(b.pasos[2], /^También bajan los egresos \(−25\) y las salidas \(−11\), porque hay menos estudiantes\.$/);
    assert.equal(b.efecto, "−90 estudiantes en 2029");
  });
  it("says «crece» only when the effect grows, and a single year of effect reads as a comparison", () => {
    const b = bloquesPorQue(resultado({ contribuciones: [k("matricula_nueva", { matricula: [0, 0, 0, 40], ingresos: [0, 0.2, 0.1, 0], egresos: [0, 0, 0, 1], salidas: [0, 0, 0, 0] })] }))[0];
    assert.equal(b.pasos.some((p) => p.includes("crece")), false);
    assert.ok(b.pasos.includes("Cada cohorte se suma a las anteriores: en 2029 hay 40 estudiantes más que en la base."));
    assert.ok(b.pasos.includes("No todas siguen matriculadas en 2029: con las mismas tasas de la base, 1 egresa en ese periodo (incluye el segundo semestre de 2029, posterior a la medición de la matrícula)."));
  });
  it("explains the retention and the early-graduation variables without assuming the direction", () => {
    const ret = bloquesPorQue(resultado({ contribuciones: [k("retencion_primer_anio", { matricula: [0, 5, 15, 30], salidas: [0, -5, -10, -15], egresos: [0, 0, 4, 10] })] }))[0];
    assert.equal(ret.pasos[0], "Cambia cuántas personas salen de la UCN en los dos primeros semestres. Sumando todos los semestres, entre 2027 y 2029 hay 30 salidas menos.");
    assert.match(ret.pasos[1], /^Quien no sale sigue matriculado los años siguientes, así que el efecto se acumula: 5 estudiantes más en 2027 y 30 estudiantes más en 2029\.$/);
    assert.equal(ret.pasos[2], "Parte de quienes no salen llega al final de la carrera: 14 egresos más.");
    const eg = bloquesPorQue(resultado({ contribuciones: [k("egreso_oportuno", { matricula: [0, -5, -15, -30], egresos: [0, 10, 20, 30] })] }))[0];
    assert.equal(eg.pasos[0], "Cambia cuántas personas egresan dentro del plazo: 60 egresos más entre 2027 y 2029.");
    assert.equal(eg.pasos[1], "La matrícula baja (−30) porque quienes egresan antes dejan de estar matriculados. No significa que se pierdan estudiantes.");
  });
  it("titles change only the titles", () => {
    const b = bloquesPorQue(resultado({ contribuciones: [k("titulacion", { titulados: [0, 2, 3, 5] })] }))[0];
    assert.equal(b.pasos[0], "Cambia qué parte de quienes egresan obtiene el título: 10 titulados más entre 2027 y 2029.");
    assert.equal(b.pasos[1], TX.pasos.titulacionNoCambia);
    assert.equal(b.efecto, "+10 titulados acumulados");
  });
  it("describes the accounting variables with income, unpaid amounts and margin", () => {
    const r = resultado({
      dinero: { di: ceros, dg: ceros },
      contribuciones: [k("arancel", { ingreso: [0, 0, 0, 8e6], no_percibido: [0, 0, 0, 2e6], margen: [0, 0, 0, 8e6] }), k("planta_academica", { ingreso: ceros, margen: [0, 0, 0, -7.5e6] })],
    });
    const [arancel, planta] = bloquesPorQue(r);
    assert.deepEqual(arancel.pasos, [TX.pasos.arancel, "El ingreso por arancel de 2029 sube 8 M$.",
      "A quienes tienen gratuidad el Estado les paga el arancel regulado: en ellos la diferencia no llega como ingreso y lo no percibido sube 2 M$."]);
    assert.deepEqual(planta.pasos, [TX.pasos.planta, "El margen de docencia de 2029 baja 7,5 M$, con la investigación incluida en el costo de planta."]);
    assert.equal(planta.efecto, "−7,5 M$ de margen");
  });
  it("adds the income and margin step to the variables that move the enrolment", () => {
    const r = resultado({ dinero: { di: ceros, dg: ceros }, contribuciones: [k("matricula_nueva", { matricula: [0, 10, 20, 30], ingresos: [0, 5, 5, 5], ingreso: [0, 0, 0, 12e6], margen: [0, 0, 0, 4e6] })] });
    const pasos = bloquesPorQue(r)[0].pasos;
    assert.equal(pasos.at(-1), "Con esa matrícula, el ingreso por arancel de 2029 sube 12 M$ y el margen de docencia sube 4 M$, porque solo los honorarios por hora siguen a la matrícula.");
  });
  it("marks a variable that moves nothing in this view", () => {
    const b = bloquesPorQue(resultado({ contribuciones: [k("matricula_nueva", { matricula: [0, 0.1, -0.2, 0.3] })] }))[0];
    assert.equal(b.sinEfecto, true);
    assert.equal(b.efecto, "No cambia las cifras del alcance que está viendo.");
    assert.deepEqual(b.pasos, []);
  });
  it("always carries the «qué supone» line and uses only the names of the result", () => {
    for (const tipo of ["matricula_nueva", "vacantes", "retencion_primer_anio", "salida_posterior", "egreso_oportuno", "titulacion", "arancel", "cobertura_gratuidad", "becas_propias", "planta_academica", "honorarios_hora"]) {
      const b = bloquesPorQue(resultado({ contribuciones: [k(tipo, { matricula: [0, 3, 6, 9], ingresos: [0, 3, 3, 3], titulados: [0, 3, 3, 3], ingreso: [0, 0, 0, 3e6], no_percibido: [0, 0, 0, 1e6], margen: [0, 0, 0, 2e6] })] }))[0];
      assert.ok(b.supone.length > 10, tipo);
      assert.ok(b.pasos.length >= 1 && b.pasos.length <= 4, `${tipo}: ${b.pasos.length}`);
      assert.doesNotMatch(b.pasos.join(" "), /\{|\}|undefined|NaN/, tipo);
    }
  });
});

describe("qué bloque va abierto", () => {
  it("opens the last moved type when it is among the contributions, else the first", () => {
    assert.equal(tipoAbierto(["matricula_nueva", "arancel"], "arancel"), "arancel");
    assert.equal(tipoAbierto(["matricula_nueva", "arancel"], "vacantes"), "matricula_nueva");
    assert.equal(tipoAbierto(["matricula_nueva", "arancel"], null), "matricula_nueva");
    assert.equal(tipoAbierto([], "arancel"), null);
  });
});

describe("la sección completa", () => {
  it("without variables and without differences invites the person to move one", () => {
    const p = porQue(resultado(), null);
    assert.equal(p.sinVariables, true);
    assert.equal(p.frase, null);
    assert.deepEqual(p.bloques, []);
  });
  it("an older result without contributions but with differences shows only the lead sentence", () => {
    const p = porQue(resultado({ dm: [0, 5, 5, 5] }), "arancel");
    assert.equal(p.sinVariables, false);
    assert.match(p.frase ?? "", /^En 2029 habría 5 estudiantes más/);
    assert.equal(p.tabla, null);
    assert.deepEqual(p.bloques, []);
  });
  it("an empty list of contributions behaves like an older result", () => {
    assert.equal(porQue(resultado({ contribuciones: [] }), null).sinVariables, true);
  });
  it("with variables that change nothing keeps the blocks and says so in the lead", () => {
    const p = porQue(resultado({ contribuciones: [k("matricula_nueva")] }), "matricula_nueva");
    assert.equal(p.frase, TX.sinEfectoTotal);
    assert.equal(p.bloques[0].sinEfecto, true);
    assert.equal(p.abierto, "matricula_nueva");
  });
});

describe("efectos muy pequeños y signos mixtos", () => {
  it("names a tiny effect instead of leaving it blank or denying it", () => {
    const p = porQue(resultado({ dm: [0, 0.1, 0.2, 0.3], contribuciones: [k("retencion_primer_anio", { matricula: [0, 0.1, 0.2, 0.3], salidas: [0, -1, -1, -1], egresos: [0, 0, 0, 0.2] })] }), null);
    assert.equal(p.bloques[0].efecto, "efecto menor a un estudiante en 2029");
    assert.equal(p.frase, "En 2029 la diferencia con la base es menor a un estudiante.");
  });
  it("keeps the no-effect sentence when nothing moves at all", () => {
    assert.equal(porQue(resultado({ contribuciones: [k("matricula_nueva")] }), null).frase, TX.sinEfectoTotal);
  });
  it("never says the effect grows when it changes sign", () => {
    const [b] = bloquesPorQue(resultado({ dm: [0, 10, 5, -40], contribuciones: [k("matricula_nueva", { matricula: [0, 10, 5, -40], ingresos: [0, 10, -5, -45] })] }));
    assert.ok(b.pasos.includes("Cada cohorte se suma a las anteriores: en 2029 hay 40 estudiantes menos que en la base."));
    assert.ok(!b.pasos.some((s) => s.includes("crece")));
  });
});

// ---- D151: AFD and FBD and the result of the whole UCN ----
const M = 1e6;
/** `salud` whose last reference moves the result of the UCN by `d` pesos in each year (scenario − base). */
const conSalud = (r: ResultadoEjecucion, d: number[]): ResultadoEjecucion => {
  const lado = (v: number[]) => ({ resultado: v });
  r.salud = { historia: [], nota: "", referencias: [{ anio: 2025, matricula: 1, postgrado_otros: 0, base: lado([0, 0, 0, 0]), escenario: lado(d) }] } as unknown as ResultadoSalud;
  return r;
};

describe("aportes del Estado: AFD y FBD", () => {
  const dAfd = [0, 120 * M, 120 * M, 120 * M];
  const rAfd = () => conSalud(resultado({ contribuciones: [k("afd", { resultado: dAfd })] }), dAfd);
  it("opens with the lead sentence when only they move: the enrolment does not change but the result of the UCN does", () => {
    assert.equal(frasePrincipal(rAfd()), "En 2029 la matrícula no cambia, pero el resultado de la UCN sube 120 M$.");
    const baja = conSalud(resultado({ contribuciones: [k("fbd", { resultado: [0, -5 * M, -5 * M, -5 * M] })] }), [0, -5 * M, -5 * M, -5 * M]);
    assert.equal(frasePrincipal(baja), "En 2029 la matrícula no cambia, pero el resultado de la UCN baja 5 M$.");
  });
  it("is not called ineffective when its only effect is the result of the UCN, but is when even that is zero", () => {
    const [b] = bloquesPorQue(rAfd());
    assert.equal(b.sinEfecto, false);
    assert.equal(b.nombre, "Aporte Fiscal Directo (AFD)");
    assert.equal(b.efecto, "+120 M$ de resultado de la UCN");
    assert.deepEqual(b.pasos, ["Cambia un aporte del Estado para toda la UCN; no cambia la matrícula ni el ingreso por arancel.", "El resultado de la UCN de 2029 sube 120 M$."]);
    assert.equal(b.supone, "Que el aporte no responde a la matrícula ni a los indicadores de la UCN. El modelo no calcula cómo se asigna.");
    const [nada] = bloquesPorQue(conSalud(resultado({ contribuciones: [k("afd", { resultado: ceros })] }), ceros));
    assert.equal(nada.sinEfecto, true);
  });
  it("says which reference year the result of the UCN uses, only when it moves", () => {
    const r = rAfd();
    const anio = r.salud!.referencias[r.salud!.referencias.length - 1].anio;
    assert.match(porQue(r, null).notaResultado!, new RegExp(`usa los montos de ${anio} `));
    assert.equal(porQue(resultado({ contribuciones: [k("matricula_nueva")] }), null).notaResultado, null);
  });
  it("reads the result of the UCN with the reference year chosen in Finanzas: sentence, steps and note", () => {
    const r = rAfd();
    const ultima = r.salud!.referencias[0];
    const otra = [0, 80 * M, 80 * M, 80 * M];
    r.salud!.referencias = [{ ...ultima, anio: 2024, escenario: { ...ultima.escenario, resultado: otra } }, ultima];
    r.contribuciones![0].resultado_por_referencia = [otra, dAfd];
    const p = porQue(r, null, 2024);
    assert.equal(p.frase, "En 2029 la matrícula no cambia, pero el resultado de la UCN sube 80 M$.");
    assert.equal(p.bloques[0].efecto, "+80 M$ de resultado de la UCN");
    assert.match(p.notaResultado!, /usa los montos de 2024 /);
    for (const elegida of [2025, null, 1999]) {
      assert.match(porQue(r, null, elegida).frase!, /sube 120 M\$/);
      assert.match(porQue(r, null, elegida).notaResultado!, /usa los montos de 2025 /);
    }
    assert.equal(r.contribuciones![0].resultado, dAfd);   // the response itself is not touched
  });
  it("keeps the latest year, and says so, when the response has no contributions by reference", () => {
    const r = rAfd();
    r.salud!.referencias = [{ ...r.salud!.referencias[0], anio: 2024 }, r.salud!.referencias[0]];
    assert.match(porQue(r, null, 2024).notaResultado!, /usa los montos de 2025 /);
  });
  it("is the same in a narrower view: the result of the UCN is never limited to the view", () => {
    const [b] = bloquesPorQue(rAfd());   // the view data (income, margin, enrolment) is all zero, the UCN result is not
    assert.equal(b.sinEfecto, false);
    assert.equal(porQue(rAfd(), null).frase, "En 2029 la matrícula no cambia, pero el resultado de la UCN sube 120 M$.");
  });
  it("adds the column of the UCN result to the table, with the total of the last reference and the combination row", () => {
    const d = [0, 100 * M, 100 * M, 150 * M];
    const r = conSalud(resultado({ dm: [0, 40, 80, 120], contribuciones: [k("matricula_nueva", { matricula: [0, 40, 80, 120], resultado: [0, 30 * M, 60 * M, 90 * M] }), k("afd", { resultado: [0, 50 * M, 50 * M, 50 * M] })] }), d);
    const t = tablaAportes(r)!;
    assert.deepEqual(t.columnas.map((c) => c.texto), ["Matrícula 2029", "Egresos acumulados", "Resultado UCN 2029"]);
    assert.deepEqual(t.filas.map((f) => f.etiqueta), ["Matrícula nueva", "Aporte Fiscal Directo (AFD)", "Efecto de combinarlas", "Total"]);
    assert.equal(t.filas[0].celdas[2], "+90 M$");
    assert.equal(t.filas[1].celdas[2], "+50 M$");
    assert.equal(t.filas[2].celdas[2], "+10 M$");
    assert.equal(t.filas[3].celdas[2], "+150 M$");
  });
  it("leaves the table as it was when a contribution has no result (older answer)", () => {
    const r = conSalud(resultado({ dm: [0, 4, 8, 12], contribuciones: [k("matricula_nueva", { matricula: [0, 4, 8, 12] }), k("retencion_primer_anio", { matricula: [0, 4, 8, 12] })] }), [0, 0, 0, 0]);
    assert.deepEqual(tablaAportes(r)!.columnas.map((c) => c.id), ["matricula", "egresos"]);
  });
  it("keeps the old behaviour for the other types: the lead sentence reads the viewed scope, not the UCN result", () => {
    const r = conSalud(resultado({ contribuciones: [k("arancel", { resultado: [0, 9 * M, 9 * M, 9 * M] })] }), [0, 9 * M, 9 * M, 9 * M]);
    assert.equal(frasePrincipal(r), null);
    assert.equal(bloquesPorQue(r)[0].sinEfecto, true);
  });
  it("adds the result of the UCN as a last step to the planta, honorarios and arancel blocks when it moves", () => {
    const r = conSalud(resultado({ dinero: { di: [0, 0, 0, 7 * M], dg: [0, 0, 0, -3 * M] }, contribuciones: [k("planta_academica", { margen: [0, 0, 0, -3 * M], resultado: [0, 0, 0, -4 * M] }), k("arancel", { ingreso: [0, 0, 0, 7 * M], no_percibido: ceros, resultado: [0, 0, 0, 8 * M] })] }), [0, 0, 0, 4 * M]);
    const [planta, arancel] = bloquesPorQue(r);
    assert.equal(planta.pasos[planta.pasos.length - 1], "En toda la UCN, el resultado de 2029 baja 4 M$.");
    assert.equal(arancel.pasos[arancel.pasos.length - 1], "En toda la UCN, el resultado de 2029 sube 8 M$.");
    const sin = bloquesPorQue(resultado({ contribuciones: [k("planta_academica", { margen: [0, 0, 0, -3 * M] })] }))[0];
    assert.ok(!sin.pasos.some((t) => t.startsWith("En toda la UCN")));
  });
});
