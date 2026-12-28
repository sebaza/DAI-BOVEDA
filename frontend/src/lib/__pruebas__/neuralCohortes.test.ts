// Pruebas de las funciones puras de «Cohortes»: `npm run test:lib` (node:test sobre la salida compilada; sin dependencias nuevas).
import assert from "node:assert/strict";
import { describe, it } from "node:test";

import type { HistDepartamentoPrimerAnio, HistGeneracionFila, HistRamosPorTipoPrimerAnio, HistTiempo, ProyeccionVista } from "../neural";
import {
  MIN_CERRADAS, UMBRAL_SIMILAR, clasificar, generacionPorDefecto, motivoSinProyeccion, parcialPrimerAnio, textoAunNo, textoHabitual, departamentosPorTipo, familiasBasicas, geometriaFila, ramosPorTipo, textoEsperado, filasPaso, mediana, resumenGeneracion, titularEnCurso, valorHabitual,
} from "../neuralCohortes";
import { celdaConAnio, esColumnaAnio } from "../neuralFormato";
import { HISTORICO_TEXTOS, PASO_ESPERA_TEXTOS, corteEnPalabras } from "../neuralLenguaSimple";
import { brechaGeneral, explicacionBrecha, lineasAparteAnio, ramoMasReprobado } from "../neuralHistoricoResumen";
import { generacionesDelBloque, notaListaDeFacultades, quienesSeCuentan, quienesSeCuentanUmbral, textoCorteK } from "../neuralProyeccionPoblacion";

const cerrada = (cohorte: number, o: Partial<HistGeneracionFila> & { egr?: number; eli?: number; cam?: number; sig?: number; rep?: [number, number] } = {}): HistGeneracionFila => ({
  cohorte, n: 100, pocos_casos: false, estado: "cerrada", semestres_observados: 14,
  resultado: { egresados: o.egr ?? 50, matriculados: 5, cambio_programa: o.cam ?? 10, dejaron_ucn: 15, eliminados: o.eli ?? 20, sin_informacion: 0 },
  siguieron_2do_anio: { numerador: o.sig ?? 80, denominador: 100 },
  reprobacion_primer_anio: o.rep ? { reprobados: o.rep[0], evaluados: o.rep[1], semestres_contados: 2 } : null,
  ...(o.ramos_basicos_primer_anio !== undefined ? { ramos_basicos_primer_anio: o.ramos_basicos_primer_anio } : {}),
  ...(o.ramos_por_tipo_primer_anio !== undefined ? { ramos_por_tipo_primer_anio: o.ramos_por_tipo_primer_anio } : {}),
});
const enCurso = (cohorte: number, o: Partial<HistGeneracionFila> = {}): HistGeneracionFila => ({
  cohorte, n: 200, pocos_casos: false, estado: "en_curso", semestres_observados: 3,
  resultado: { egresados: 0, cambio_programa: 10, dejaron_ucn: 30, eliminados: 20, matriculado_en_plazo: 100, matriculado_sobre_plazo: 10, sin_matricula_actual: 30 },
  siguieron_2do_anio: null, reprobacion_primer_anio: null, ...o,
});
const hist = [cerrada(2015, { sig: 78 }), cerrada(2016, { sig: 80 }), cerrada(2017, { sig: 82 }), cerrada(2018, { sig: 90 })];
const rango = (esperados: number, lo: number, hi: number) => ({ esperados, lo, hi });
const proy = (extra: Record<string, unknown>): ProyeccionVista => ({
  disponible: true, filtro: "Toda la UCN", filtros: [], corte: "202520", sin_proyeccion: null, continuidad: null, eliminacion: null, egreso: null, umbral: null, aviso: "", notas: [], ...extra,
} as unknown as ProyeccionVista);

describe("mediana y habitual", () => {
  it("la mediana es el valor central o el promedio de los dos centrales", () => {
    assert.equal(mediana([3, 1, 2]), 2);
    assert.equal(mediana([4, 1, 3, 2]), 2.5);
  });
  it("el habitual exige al menos 3 generaciones cerradas con valor; con menos no hay marca", () => {
    assert.equal(MIN_CERRADAS, 3);
    assert.equal(valorHabitual([0.8, 0.9]), null);
    assert.equal(valorHabitual([0.8, 0.9, 0.7]), 0.8);
    assert.equal(valorHabitual([0.8, null, 0.9, undefined]), null);
  });
});

describe("clasificar frente a lo habitual", () => {
  it("usa un umbral fijo de 2 puntos porcentuales para «similar»", () => {
    assert.equal(UMBRAL_SIMILAR, 0.02);
    assert.equal(clasificar(0.31, 0.3), "similar");
    assert.equal(clasificar(0.28, 0.3), "similar");
    assert.equal(clasificar(0.33, 0.3), "mas");
    assert.equal(clasificar(0.27, 0.3), "menos");
    assert.equal(clasificar(0.3, null), null);
  });
});

describe("filas del gráfico", () => {
  it("T1 observado: ingresos como base y habitual = mediana de las cerradas (sin generaciones suficientes, sin marca)", () => {
    const f = filasPaso(cerrada(2018, { sig: 90 }), hist, null, null);
    const t1 = f.find((x) => x.id === "t1")!;
    assert.equal(t1.observado, 0.9);
    assert.equal(t1.base, 100);
    assert.equal(t1.habitual, 0.8); // mediana de 2015-2017: la elegida (2018) no cuenta
    assert.equal(filasPaso(cerrada(2018), hist.slice(0, 2), null, null).find((x) => x.id === "t1")!.habitual, null);
  });

  it("T2 usa inscripciones de ramos como base, la dice en la fila y no tiene esperado", () => {
    const g = [cerrada(2015, { rep: [10, 100] }), cerrada(2016, { rep: [20, 100] }), cerrada(2017, { rep: [30, 100] }), cerrada(2018, { rep: [25, 100] })];
    const t2 = filasPaso(g[3], g, null, null).find((x) => x.id === "t2")!;
    assert.equal(t2.observado, 0.25);
    assert.equal(t2.baseTexto, "inscripciones de ramos");
    assert.equal(t2.esperado, null);
    assert.equal(t2.habitual, 0.2); // 2015-2017
  });

  it("T3 con proyección: lo ya egresado es su propia fila y los hitos son solo esperado = (ya egresados + esperados entre los vigentes) / ingresos", () => {
    const f = enCurso(2024, { resultado: { egresados: 10, cambio_programa: 0, dejaron_ucn: 0, eliminados: 0, matriculado_en_plazo: 150, matriculado_sobre_plazo: 10, sin_matricula_actual: 30 } });
    const p = proy({ egreso: { por_cohorte: [{ cohorte: 2024, n: 150, corte: "202520", nominal: { ...rango(30, 20, 40), desde: "202620", hasta: "202710" }, nominal_mas_2: { ...rango(50, 40, 60), desde: "202620", hasta: "202810" } }] } });
    const filas = filasPaso(f, hist, p, null);
    assert.equal(filas.find((x) => x.id === "t3_hasta")!.observado, 0.05);
    const nom = filas.find((x) => x.id === "t3_nominal")!;
    assert.equal(nom.observado, null);
    assert.deepEqual(nom.esperado, { lo: 0.15, hi: 0.25, punto: 0.2 });
    assert.deepEqual(filas.find((x) => x.id === "t3_mas2")!.esperado, { lo: 0.25, hi: 0.35, punto: 0.3 });
    assert.equal(filas.some((x) => x.id === "t3_horizonte"), false);
  });

  it("T3 sin proyección es una sola fila con el egreso del seguimiento", () => {
    const filas = filasPaso(cerrada(2018), hist, null, null);
    assert.equal(filas.filter((x) => x.id.startsWith("t3")).length, 1);
    assert.equal(filas.find((x) => x.id === "t3_horizonte")!.observado, 0.5);
  });

  it("T3 con proyección: el habitual de los hitos sale de la distribución de plazos del programa", () => {
    const tiempo = { filas: [{ n: 100, a_tiempo: 20, mas_1: 10, mas_2: 5 }, { n: 100, a_tiempo: 30, mas_1: 10, mas_2: 5 }] } as unknown as HistTiempo;
    const f = enCurso(2024);
    const p = proy({ egreso: { por_cohorte: [{ cohorte: 2024, n: 150, corte: "202520", nominal: { ...rango(30, 20, 40), desde: "a", hasta: "b" }, nominal_mas_2: { ...rango(50, 40, 60), desde: "a", hasta: "b" } }] } });
    const filas = filasPaso(f, hist, p, tiempo);
    assert.equal(filas.find((x) => x.id === "t3_nominal")!.habitual, 0.25);
    assert.equal(filas.find((x) => x.id === "t3_mas2")!.habitual, 0.4);
  });

  it("T4 y T5 de una cerrada llevan su habitual; sin proyección no hay fila esperada", () => {
    const f = cerrada(2018);
    const sin = filasPaso(f, hist, null, null);
    assert.equal(sin.some((x) => x.id === "t5_espera"), false);
    assert.equal(sin.find((x) => x.id === "t4")!.habitual, 0.1);
    assert.equal(sin.find((x) => x.id === "t5")!.habitual, 0.2);
  });

  it("una generación en curso se compara al MISMO número de semestres, no con el horizonte completo de las cerradas", () => {
    const f = enCurso(2026, { semestres_observados: 1, habitual_a_la_fecha: { semestres: 1, n_cerradas: 5, egresados: 0, cambio_programa: 0.01, dejaron_ucn: 0.02, eliminados: 0.03 } });
    const filas = filasPaso(f, hist, null, null);
    const t5 = filas.find((x) => x.id === "t5")!;
    assert.equal(t5.habitual, 0.03);                       // not 0,2 (the closed generations at 7 years)
    assert.equal(t5.habitualSemestres, 1);
    assert.equal(t5.nCerradas, 5);
    assert.equal(filas.find((x) => x.id === "t4")!.habitual, 0.01);
    assert.equal(filas.find((x) => x.id === "t3_hasta")!.habitual, 0);
    assert.equal(textoHabitual(t5, "3,0 %"), "Lo habitual en el 1.er semestre: 3,0 %");
    assert.equal(textoHabitual({ ...t5, habitualSemestres: 3 }, "3,0 %"), "Lo habitual en los primeros 3 semestres: 3,0 %");
    assert.equal(textoHabitual({ ...t5, habitualSemestres: null }, "20,0 %"), "Lo habitual: 20,0 %");
  });

  it("una generación en curso sin el dato del habitual a la fecha no se compara (nunca con el horizonte completo)", () => {
    const filas = filasPaso(enCurso(2024), hist, null, null);
    assert.equal(filas.find((x) => x.id === "t5")!.habitual, null);
    assert.equal(filas.find((x) => x.id === "t4")!.habitual, null);
  });

  it("en curso y sin proyección: el egreso a 7 años aún no se puede saber (sin 0 %, sin habitual) y lo ya egresado es otra fila", () => {
    const f = enCurso(2023, { semestres_observados: 6, habitual_a_la_fecha: { semestres: 6, n_cerradas: 4, egresados: 0, eliminados: 0.1 } });
    const filas = filasPaso(f, hist, null, null);
    const h = filas.find((x) => x.id === "t3_horizonte")!;
    assert.deepEqual(h.aunNo, { faltan: 8 });
    assert.equal(h.observado, null);
    assert.equal(h.habitual, null);
    assert.equal(filas.find((x) => x.id === "t3_hasta")!.observado, 0);
    assert.equal(textoAunNo(8), "Aún no se puede saber (faltan 8 semestres)");
    assert.equal(textoAunNo(1), "Aún no se puede saber (falta 1 semestre)");
    assert.doesNotMatch(resumenGeneracion(f, filas).join(" "), /Egreso dentro de 7 años/);
  });

  it("una generación cerrada no lleva filas «aún no»", () => {
    assert.equal(filasPaso(cerrada(2018), hist, null, null).some((x) => x.aunNo != null), false);
  });

  it("reprobación con un solo semestre observado: se rotula como parcial con su período y se compara con el 1.er semestre de las cerradas", () => {
    const sem = (r: number, e: number) => ({ reprobados: r, evaluados: e, semestres_contados: 1, hasta: "202110" });
    const g = [2015, 2016, 2017].map((c, i) => ({ ...cerrada(c, { rep: [20 + i * 10, 100] }), reprobacion_primer_semestre: sem(5 + i, 100) }));
    const f = enCurso(2026, { reprobacion_primer_anio: { reprobados: 10, evaluados: 100, semestres_contados: 1, hasta: "202610" }, reprobacion_primer_semestre: sem(10, 100) });
    assert.deepEqual(parcialPrimerAnio(f), { periodo: "1.er semestre 2026" });
    const t2 = filasPaso(f, g, null, null).find((x) => x.id === "t2")!;
    assert.match(t2.etiqueta, /solo el 1\.er semestre 2026/);
    assert.equal(t2.habitual, 0.06);                      // median of 5, 6, 7 % (the first semester), NOT 30 % of the full year
    assert.match(t2.nota ?? "", /1\.er semestre 2026/);
    assert.equal(t2.corto, "Reprobación de ramos del 1.er semestre");
    // a complete first year keeps the full-year comparison
    const completa = enCurso(2025, { reprobacion_primer_anio: { reprobados: 30, evaluados: 100, semestres_contados: 2, hasta: "202610" } });
    assert.equal(parcialPrimerAnio(completa), null);
    assert.equal(filasPaso(completa, g, null, null).find((x) => x.id === "t2")!.habitual, 0.3);
    assert.equal(parcialPrimerAnio({ ...f, reprobacion_primer_anio_motivo: "pandemia_parcial" }), null);
  });

  it("ciencias básicas de un primer año parcial se comparan con el 1.er semestre", () => {
    const sem = { mat: { reprobados: 10, evaluados: 100 }, fis: null, qui: null };
    const anio = { mat: { reprobados: 40, evaluados: 100 }, fis: null, qui: null };
    const g = [2015, 2016, 2017].map((c) => ({ ...cerrada(c, { ramos_basicos_primer_anio: anio }), ramos_basicos_primer_semestre: sem }));
    const f = enCurso(2026, {
      reprobacion_primer_anio: { reprobados: 1, evaluados: 10, semestres_contados: 1, hasta: "202610" },
      ramos_basicos_primer_anio: { mat: { reprobados: 2, evaluados: 20 }, fis: null, qui: null },
    });
    assert.ok(Math.abs((familiasBasicas(f, g)![0].habitual ?? 0) - 0.1) < 1e-9);
    const completa = enCurso(2025, { reprobacion_primer_anio: { reprobados: 1, evaluados: 10, semestres_contados: 2 }, ramos_basicos_primer_anio: { mat: { reprobados: 2, evaluados: 20 }, fis: null, qui: null } });
    assert.ok(Math.abs((familiasBasicas(completa, g)![0].habitual ?? 0) - 0.4) < 1e-9);
  });

  it("T5: lo ya eliminado y lo esperado hasta un período son filas distintas; lo esperado no se compara", () => {
    const f = enCurso(2024);
    const p = proy({ eliminacion: { por_cohorte: [{ cohorte: 2024, n: 150, corte: "202520", horizonte: "202710", ...rango(15, 10, 20) }] } });
    const filas = filasPaso(f, hist, p, null);
    const obs = filas.find((x) => x.id === "t5")!;
    assert.equal(obs.esperado, null);
    assert.equal(obs.observado, 0.1);
    const esp = filas.find((x) => x.id === "t5_espera")!;
    assert.equal(esp.observado, null);
    assert.deepEqual(esp.esperado, { lo: 0.15, hi: 0.2, punto: 0.175 });
    assert.match(esp.etiqueta, /hasta/);
    assert.equal(esp.esperadoComparable, false);
  });

  it("T1: lo observado (siguieron al 2.º año) y lo esperado (otro período) son dos filas, la esperada con su período y sin habitual", () => {
    const f = { ...cerrada(2025), estado: "en_curso" as const };
    const p = proy({ continuidad: { por_cohorte: [{ cohorte: 2025, n: 90, corte: "202520", horizonte: "202710", ...rango(70, 60, 80) }] } });
    const filas = filasPaso({ ...f, n: 100 }, hist, p, null);
    const obs = filas.find((x) => x.id === "t1")!;
    assert.equal(obs.esperado, null);
    assert.equal(obs.observado, 0.8);
    const esp = filas.find((x) => x.id === "t1_espera")!;
    assert.equal(esp.observado, null);
    assert.deepEqual(esp.esperado, { lo: 0.6, hi: 0.8, punto: 0.7 });
    assert.equal(esp.habitual, null);
    assert.match(esp.etiqueta, /Seguirán matriculados en /);
  });

  it("T1 esperado = continuidad esperada / ingresos, limitado a 100 %", () => {
    const f = enCurso(2025, { n: 100 });
    const p = proy({ continuidad: { por_cohorte: [{ cohorte: 2025, n: 90, corte: "202520", ...rango(150, 60, 190) }] } });
    const esp = filasPaso(f, hist, p, null).find((x) => x.id === "t1_espera")!;
    assert.deepEqual(esp.esperado, { lo: 0.6, hi: 1, punto: 1 });
    assert.equal(filasPaso(f, hist, p, null).find((x) => x.id === "t1"), undefined);
  });

  it("suma los grupos de una misma generación y descarta las proyecciones de otra", () => {
    const f = enCurso(2025, { n: 100 });
    const p = proy({ continuidad: { por_cohorte: [
      { cohorte: 2025, n: 40, corte: "202510", ...rango(30, 25, 35) }, { cohorte: 2025, n: 30, corte: "202520", ...rango(20, 15, 25) }, { cohorte: 2024, n: 99, corte: "202510", ...rango(90, 80, 95) }] } });
    assert.deepEqual(filasPaso(f, hist, p, null).find((x) => x.id === "t1_espera")!.esperado, { lo: 0.4, hi: 0.6, punto: 0.5 });
  });
});

describe("resumen de a lo más 3 frases", () => {
  const tiempo = { filas: [{ n: 100, a_tiempo: 20, mas_1: 10, mas_2: 5 }, { n: 100, a_tiempo: 30, mas_1: 10, mas_2: 5 }] } as unknown as HistTiempo; // usual: 25 % (oficial), 40 % (+2)
  const egresoEsperado = (e1: number, e2: number) => proy({ egreso: { por_cohorte: [{ cohorte: 2025, n: 90, corte: "202520", nominal: { ...rango(e1, e1, e1), desde: "a", hasta: "b" }, nominal_mas_2: { ...rango(e2, e2, e2), desde: "a", hasta: "b" } }] } });

  it("abre con lo que se aparta de lo habitual, con las dos cifras", () => {
    const f = enCurso(2025, { n: 100, resultado: { egresados: 0, cambio_programa: 5, dejaron_ucn: 10, eliminados: 2, matriculado_en_plazo: 60, matriculado_sobre_plazo: 3, sin_matricula_actual: 20 } });
    const s = resumenGeneracion(f, filasPaso(f, hist, egresoEsperado(10, 60), tiempo));
    assert.ok(s.length >= 1 && s.length <= 3);
    assert.match(s[0], /Se espera que egrese menos que lo habitual dentro de la duración oficial: 10,0 % frente a 25,0 %/);
    assert.match(s[0], /Se espera que egrese más que lo habitual dentro de la duración oficial más 2 semestres: 60,0 % frente a 40,0 %/);
  });

  it("una fila esperada solo es «más» o «menos» si lo habitual queda fuera de su rango; dentro, o sin rango, no se distingue", () => {
    const f = enCurso(2025, { n: 100 });
    const con = (lo: number | null, hi: number | null) => proy({ egreso: { por_cohorte: [{ cohorte: 2025, n: 90, corte: "202520",
      nominal: { esperados: 50, lo: null, hi: null, desde: "a", hasta: "b" }, nominal_mas_2: { esperados: 60, lo, hi, desde: "a", hasta: "b" } }] } });
    const dentro = resumenGeneracion(f, filasPaso(f, hist, con(0.18 * 90, 0.82 * 90), tiempo)).join(" ");
    assert.doesNotMatch(dentro, /más que lo habitual dentro de la duración oficial más 2 semestres/);
    assert.match(dentro, /No se distingue de lo habitual: .*2 semestres más/);
    assert.doesNotMatch(dentro, /Similar a lo habitual: .*2 semestres más/);
    const sinRango = resumenGeneracion(f, filasPaso(f, hist, con(null, null), tiempo)).join(" ");
    assert.doesNotMatch(sinRango, /más que lo habitual/);
    assert.match(sinRango, /No se distingue de lo habitual/);
    const fuera = resumenGeneracion(f, filasPaso(f, hist, con(0.55 * 90, 0.65 * 90), tiempo)).join(" ");
    assert.match(fuera, /egrese más que lo habitual dentro de la duración oficial más 2 semestres/);
  });

  it("lo similar va en una sola cláusula", () => {
    const f = enCurso(2025, { n: 100 });
    const s = resumenGeneracion(f, filasPaso(f, hist, egresoEsperado(26, 41), tiempo));
    assert.equal(s.filter((x) => /similar/i.test(x)).length, 1);
    assert.match(s.join(" "), /Similar a lo habitual: egreso dentro de la duración oficial \(esperado\), egreso con 2 semestres más \(esperado\)/);
  });

  it("nunca compara lo observado con lo esperado de otro período: la fila esperada de continuidad no entra en el resumen", () => {
    const f = { ...cerrada(2025, { sig: 95 }), estado: "en_curso" as const };
    const p = proy({ continuidad: { por_cohorte: [{ cohorte: 2025, n: 90, corte: "202520", horizonte: "202710", ...rango(50, 40, 60) }] } });
    const s = resumenGeneracion(f, filasPaso(f, hist, p, null)).join(" ");
    assert.doesNotMatch(s, /50,0 %/);
    assert.match(s, /Seguir matriculados el año siguiente|Siguieron al 2\.º año/);
  });

  it("nunca pasa de 3 frases aunque difieran muchas filas", () => {
    const f = cerrada(2018, { egr: 90, eli: 1, cam: 1, sig: 20, rep: [90, 100] });
    const g = [cerrada(2015, { rep: [10, 100] }), cerrada(2016, { rep: [10, 100] }), cerrada(2017, { rep: [10, 100] }), f];
    assert.ok(resumenGeneracion(f, filasPaso(f, g, null, null)).length <= 3);
  });

  it("sin generaciones cerradas suficientes lo dice y no inventa comparación", () => {
    const f = enCurso(2025);
    const s = resumenGeneracion(f, filasPaso(f, [cerrada(2018)], null, null));
    assert.match(s.join(" "), /al menos 3 generaciones cerradas/);
    assert.doesNotMatch(s.join(" "), /más que lo habitual|menos que lo habitual/);
  });

  it("una generación cerrada compara su observado final con lo habitual, con ambas cifras", () => {
    const f = cerrada(2018, { egr: 60 });
    const g = [cerrada(2015, { egr: 50 }), cerrada(2016, { egr: 50 }), cerrada(2017, { egr: 50 }), f];
    assert.match(resumenGeneracion(f, filasPaso(f, g, null, null))[0], /Egreso, más que lo habitual: 60,0 % frente a 50,0 %/);
  });
});

describe("titular de una generación en curso", () => {
  it("muestra lo ya observado (dejaron, cambiaron, eliminados) y no la parte sin cierre", () => {
    const t = titularEnCurso(enCurso(2025, { n: 200 }));
    assert.match(t, /de 200 ingresos/);
    assert.match(t, /30 dejaron la UCN \(15,0 %\)/);
    assert.match(t, /10 se cambiaron/);
    assert.match(t, /20 fueron eliminados/);
    assert.doesNotMatch(t, /sin cierre/i);
  });
});

describe("ciencias básicas del primer año", () => {
  const fam = (m: [number, number] | null, f: [number, number] | null, q: [number, number] | null) => ({
    mat: m ? { reprobados: m[0], evaluados: m[1] } : null, fis: f ? { reprobados: f[0], evaluados: f[1] } : null, qui: q ? { reprobados: q[0], evaluados: q[1] } : null,
  });
  const g = [
    cerrada(2015, { ramos_basicos_primer_anio: fam([20, 100], [10, 100], [30, 100]) }), cerrada(2016, { ramos_basicos_primer_anio: fam([30, 100], [20, 100], [30, 100]) }),
    cerrada(2017, { ramos_basicos_primer_anio: fam([40, 100], [30, 100], [30, 100]) }), cerrada(2018, { ramos_basicos_primer_anio: fam([35, 100], [5, 8], null) }),
  ];
  it("por familia: porcentaje de la generación, conteos, habitual y «pocos casos» bajo 10 evaluados", () => {
    const r = familiasBasicas(g[3], g)!;
    assert.deepEqual(r.map((x) => x.id), ["mat", "fis"]);
    assert.equal(r[0].pct, 0.35);
    assert.ok(Math.abs((r[0].habitual ?? 0) - 0.3) < 1e-9); // sin la elegida
    assert.equal(r[0].pocosCasos, false);
    assert.equal(r[1].pocosCasos, true);
    assert.equal(r[1].reprobados, 5);
    assert.equal(r[1].evaluados, 8);
  });
  it("se oculta cuando el dato no existe", () => {
    assert.equal(familiasBasicas(cerrada(2018), g), null);
    assert.equal(familiasBasicas(cerrada(2018, { ramos_basicos_primer_anio: fam(null, null, null) }), g), null);
  });
});

describe("reprobación del primer año por tipo de ramo", () => {
  type C = [number, number] | null;
  const tipos = (p: C, b: C, g: C, o: C, departamentos: HistDepartamentoPrimerAnio[] = []): HistRamosPorTipoPrimerAnio => {
    const c = (x: C) => (x ? { reprobados: x[0], evaluados: x[1] } : null);
    return { profesional: c(p), basicas: c(b), general: c(g), otras: c(o), departamentos };
  };
  const basicasFam = { mat: { reprobados: 30, evaluados: 80 }, fis: { reprobados: 20, evaluados: 60 }, qui: null };
  const g = [
    cerrada(2015, { ramos_por_tipo_primer_anio: tipos([10, 100], [30, 100], [5, 100], [20, 100]) }), cerrada(2016, { ramos_por_tipo_primer_anio: tipos([20, 100], [40, 100], [7, 100], [10, 100]) }),
    cerrada(2017, { ramos_por_tipo_primer_anio: tipos([30, 100], [50, 100], [9, 100], null) }),
    cerrada(2018, { ramos_por_tipo_primer_anio: tipos([15, 100], [60, 100], [4, 8], [3, 4]), ramos_basicos_primer_anio: basicasFam }),
    enCurso(2019, { ramos_por_tipo_primer_anio: tipos([99, 100], [99, 100], [99, 100], [99, 100]) }),
  ];
  it("son cuatro filas en el mismo orden, con nombres en español y el porcentaje de la generación", () => {
    const r = ramosPorTipo(g[3], g)!;
    assert.deepEqual(r.map((x) => x.id), ["profesional", "basicas", "general", "otras"]);
    assert.deepEqual(r.map((x) => x.nombre), ["Formación profesional", "Ciencias básicas", "Formación general", "Otras disciplinas"]);
    assert.equal(r[0].pct, 0.15);
    assert.equal(r[1].pct, 0.6);
    assert.equal(r[0].reprobados, 15);
    assert.equal(r[0].evaluados, 100);
  });
  it("lo habitual es la mediana de las cerradas del programa sin la elegida (mínimo 3) y no cuenta las generaciones en curso", () => {
    const r = ramosPorTipo(g[3], g)!;
    assert.ok(Math.abs((r[0].habitual ?? 0) - 0.2) < 1e-9);   // 0,10 / 0,20 / 0,30
    assert.ok(Math.abs((r[1].habitual ?? 0) - 0.4) < 1e-9);
    assert.equal(r[0].nCerradas, 3);
    assert.equal(r[3].habitual, null);                        // otras: solo 2 cerradas con cifra
    assert.equal(r[3].nCerradas, 2);
  });
  it("«pocos casos» bajo 10 inscripciones evaluadas", () => {
    const r = ramosPorTipo(g[3], g)!;
    assert.deepEqual(r.map((x) => x.pocosCasos), [false, false, true, true]);
  });
  it("un tipo sin inscripciones evaluadas queda como fila sin cifra, sin marca de pocos casos", () => {
    const r = ramosPorTipo(cerrada(2020, { ramos_por_tipo_primer_anio: tipos([5, 50], null, null, null) }), g)!;
    assert.equal(r.length, 4);
    assert.deepEqual([r[1].pct, r[1].evaluados, r[1].pocosCasos, r[1].habitual], [null, 0, false, null]);
  });
  it("bajo ciencias básicas va la apertura en matemática, física y química (los demás tipos no la llevan)", () => {
    const r = ramosPorTipo(g[3], g)!;
    assert.deepEqual(r[1].familias.map((x) => x.id), ["mat", "fis"]);
    assert.equal(r[1].familias[0].pct, 0.375);
    assert.deepEqual(r[0].familias, []);
    assert.deepEqual(ramosPorTipo(g[2], g)![1].familias, []);   // sin el dato de familias no hay apertura
  });
  it("lo que las tres disciplinas no cubren de ciencias básicas va en «Otros ramos de ciencias básicas», para que la apertura sume el total", () => {
    const f = cerrada(2021, { ramos_por_tipo_primer_anio: tipos([5, 50], [130, 620], null, null), ramos_basicos_primer_anio: { mat: { reprobados: 60, evaluados: 300 }, fis: { reprobados: 40, evaluados: 200 }, qui: { reprobados: 24, evaluados: 108 } } });
    const sub = ramosPorTipo(f, g)![1].familias;
    assert.deepEqual(sub.map((x) => x.id), ["mat", "fis", "qui", "otros"]);
    const otros = sub[3];
    assert.equal(otros.nombre, "Otros ramos de ciencias básicas");
    assert.deepEqual([otros.reprobados, otros.evaluados], [6, 12]);
    assert.equal(sub.reduce((a, x) => a + x.evaluados, 0), 620);
    assert.equal(sub.reduce((a, x) => a + x.reprobados, 0), 130);
    assert.equal(otros.habitual, null);
    assert.equal(otros.pocosCasos, false);
  });
  it("sin resto (o con un resto negativo por datos incoherentes) no hay fila de otros", () => {
    const f = cerrada(2021, { ramos_por_tipo_primer_anio: tipos(null, [100, 300], null, null), ramos_basicos_primer_anio: { mat: { reprobados: 60, evaluados: 300 }, fis: null, qui: null } });
    assert.deepEqual(ramosPorTipo(f, g)![1].familias.map((x) => x.id), ["mat"]);
    assert.deepEqual(ramosPorTipo(g[3], g)![1].familias.map((x) => x.id), ["mat", "fis"]);   // 140 de inscripciones en las disciplinas > 100 del tipo
  });
  it("se oculta cuando el dato no existe o todos los tipos vienen vacíos", () => {
    assert.equal(ramosPorTipo(cerrada(2018), g), null);
    assert.equal(ramosPorTipo(cerrada(2018, { ramos_por_tipo_primer_anio: null }), g), null);
    assert.equal(ramosPorTipo(cerrada(2018, { ramos_por_tipo_primer_anio: tipos(null, null, null, null) }), g), null);
  });
  it("los departamentos salen con nombre real, tipo en español y su porcentaje, en el orden que trae el servidor", () => {
    const d = [
      { grupo: "profesional", cod_depto: "ECIN", nombre: "Escuela de Ingeniería", reprobados: 30, evaluados: 200 },
      { grupo: "profesional", cod_depto: null, nombre: "Otros departamentos", reprobados: 1, evaluados: 7 },
      { grupo: "basicas", cod_depto: "DAMA", nombre: "Departamento de Matemáticas", reprobados: 60, evaluados: 100 },
    ] as HistDepartamentoPrimerAnio[];
    const f = cerrada(2021, { ramos_por_tipo_primer_anio: tipos([31, 207], [60, 100], null, null, d) });
    const r = departamentosPorTipo(f);
    assert.deepEqual(r.map((x) => [x.grupoNombre, x.nombre, x.reprobados, x.evaluados]), [
      ["Formación profesional", "Escuela de Ingeniería", 30, 200], ["Formación profesional", "Otros departamentos", 1, 7],
      ["Ciencias básicas", "Departamento de Matemáticas", 60, 100]]);
    assert.equal(r[0].pct, 0.15);
    assert.equal(r[2].pct, 0.6);
    assert.equal(r[1].codDepto, null);
    assert.deepEqual(departamentosPorTipo(cerrada(2021)), []);
  });
});

describe("resumen: solo las dos mayores diferencias", () => {
  it("la primera frase trae a lo más dos filas, las de mayor diferencia, y las demás van en una cláusula", () => {
    const f = cerrada(2018, { egr: 90, eli: 50, cam: 12, sig: 40, rep: [90, 100] });
    const g = [cerrada(2015, { rep: [10, 100] }), cerrada(2016, { rep: [10, 100] }), cerrada(2017, { rep: [10, 100] }), f];
    const s = resumenGeneracion(f, filasPaso(f, g, null, null));
    assert.ok(s.length <= 3);
    assert.equal((s[0].match(/frente a/g) ?? []).length, 2);
    assert.match(s[0], /Reprobación de ramos del 1\.er año, más que lo habitual: 90,0 % frente a 10,0 %/);
    assert.match(s[0], /Siguieron al 2.º año, menos que lo habitual: 40,0 % frente a 80,0 %/);
    assert.ok(s.length === 1 || /Similar|Sin referencia|similar|sin referencia/.test(s[1]));
  });
});

describe("pista de una fila", () => {
  it("geometriaFila da barra, rango, punto y marca en porcentaje del ancho, con un rango mínimo visible", () => {
    const base = filasPaso(cerrada(2018), hist, null, null)[0];
    const g = geometriaFila({ ...base, observado: 0.04, habitual: 0.09, esperado: { lo: 0.1, hi: 0.1, punto: 0.1 } });
    assert.equal(g.barra, 4);
    assert.equal(g.habitual, 9);
    assert.equal(g.punto, 10);
    assert.equal(g.rango!.desde, 10);
    assert.ok(g.rango!.ancho >= 0.8);
    const vacia = geometriaFila({ ...base, observado: null, habitual: null, esperado: null });
    assert.deepEqual(vacia, { barra: null, rango: null, punto: null, habitual: null });
  });
  it("textoEsperado escribe el punto y el rango en puntos enteros", () => {
    const base = filasPaso(cerrada(2018), hist, null, null)[0];
    assert.equal(textoEsperado({ ...base, esperado: { lo: 0.83, hi: 0.92, punto: 0.88 } }), "88 % (entre 83 y 92)");
    assert.equal(textoEsperado({ ...base, esperado: null }), null);
  });
});


describe("generación por defecto y motivo de la proyección", () => {
  const gen = (c: number, sem: number) => ({ ...enCurso(c), semestres_observados: sem });
  it("abre con la más reciente que completó los dos semestres de su primer año, no la que acaba de ingresar", () => {
    const filas = [cerrada(2018), gen(2025, 2), gen(2026, 1)];
    assert.equal(generacionPorDefecto(["2026", "2025", "2018"], filas), "2025");
    assert.equal(generacionPorDefecto(["2026"], [gen(2026, 1)]), "2026");        // none completed: the most recent
    assert.equal(generacionPorDefecto([], filas), null);
    assert.equal(generacionPorDefecto(["2027", "2025"], filas), "2025");            // an option without a row (the curve) is skipped
  });
  const p = proy({ continuidad: { por_cohorte: [{ cohorte: 2025, n: 1, corte: "202520", ...rango(1, 1, 1) }, { cohorte: 2026, n: 1, corte: "202610", ...rango(1, 1, 1) }] },
    eliminacion: { por_cohorte: [{ cohorte: 2024, n: 1, corte: "202520", horizonte: "202710", ...rango(1, 1, 1) }] } });
  it("dice por qué una generación anterior a las proyectadas no tiene proyección, con el año que trae el documento", () => {
    const m = motivoSinProyeccion(enCurso(2023), p);
    assert.match(m ?? "", /2024 en adelante/);
    assert.match(m ?? "", /1, 2 o 4 semestres/);
    assert.equal(motivoSinProyeccion(enCurso(2025), p), null);                      // has a projection
    assert.equal(motivoSinProyeccion(cerrada(2018), p), null);                      // closed: nothing to project
    assert.equal(motivoSinProyeccion(enCurso(2023), null), null);                   // no document, no claim
  });
});


describe("Proyecciones: a quiénes cuenta cada bloque", () => {
  const por = [{ cohorte: 2025, k: 2 }, { cohorte: 2026, k: 1 }, { cohorte: 2025, k: 2 }, { cohorte: "otras", k: null }] as never[];
  it("agrupa por generación (de la más antigua a la más nueva) con sus cortes, sin repetir", () => {
    assert.deepEqual(generacionesDelBloque(por), [{ cohorte: 2025, ks: [2] }, { cohorte: 2026, ks: [1] }]);
  });
  it("escribe el corte de cada generación y la primera generación proyectada", () => {
    assert.equal(textoCorteK(0), "al ingreso");
    assert.equal(textoCorteK(1), "tras el 1.er semestre");
    assert.equal(textoCorteK(4), "tras 4 semestres");
    const t = quienesSeCuentan(por, "202610");
    assert.match(t, /vigentes al cierre de 202610/);
    assert.match(t, /2025 \(corte tras 2 semestres\) y 2026 \(corte tras el 1\.er semestre\)/);
    assert.match(t, /anteriores a 2025/);
    assert.equal(quienesSeCuentan([], "202610"), "");
  });
  it("el umbral cuenta a todos los vigentes, de cualquier generación", () => {
    assert.match(quienesSeCuentanUmbral("202610"), /vigentes al cierre de 202610.*cualquier generación/);
  });
  it("explica por qué la lista de facultades es más corta solo si faltan", () => {
    assert.match(notaListaDeFacultades(["Toda la UCN", "Facultad de Ciencias"]) ?? "", /«Vicerrectoría Académica» y «Vicerrectoría de Sede»/);
    assert.match(notaListaDeFacultades(["Vicerrectoría Académica"]) ?? "", /«Vicerrectoría de Sede»/);
    assert.equal(notaListaDeFacultades(["Vicerrectoría Académica", "Vicerrectoría de Sede"]), null);
  });
});


describe("Histórico: ramos más reprobados y frente a lo esperado", () => {
  const fila = (codigo: string, intentos: number, reprobados: number) => ({ codigo, nombre: codigo, depto: "D", intentos, reprobados, tasa: reprobados / intentos, lo: null, hi: null });
  const b = (porTasa: ReturnType<typeof fila>[], porVolumen: ReturnType<typeof fila>[], minimo: number | null = 100) =>
    ({ desde: "202110", hasta: "202520", por_tasa: porTasa, por_volumen: porVolumen, minimo_intentos: minimo }) as never;
  it("abre con el ramo de más reprobados y, aparte, el de mayor porcentaje entre los de al menos 100 inscripciones", () => {
    const r = ramoMasReprobado(b([fila("T", 344, 247), fila("U", 150, 90)], [fila("C", 4138, 2168), fila("T", 344, 247)]))!;
    assert.equal(r.masReprobaciones.codigo, "C");
    assert.equal(r.mayorPorcentaje?.codigo, "T");
    assert.equal(r.minimo, 100);
  });
  it("un ramo con menos de 100 inscripciones nunca encabeza el porcentaje, aunque un documento antiguo lo traiga primero", () => {
    const r = ramoMasReprobado(b([fila("Algebra", 46, 38), fila("T", 344, 247), fila("U", 150, 90)], [fila("C", 4138, 2168)], null))!;
    assert.equal(r.mayorPorcentaje?.codigo, "T");
    assert.equal(r.minimo, 100);
    assert.equal(ramoMasReprobado(b([fila("A", 46, 38)], [fila("C", 100, 50)]))!.mayorPorcentaje, null);
  });
  it("sin ramos no hay titular", () => {
    assert.equal(ramoMasReprobado(null), null);
    assert.equal(ramoMasReprobado(b([], [])), null);
  });
  it("la brecha general compara lo esperado con lo observado de todos los ramos del período", () => {
    const g = brechaGeneral({ intentos: 13366, observados: 5046, esperados: 3235.6 })!;
    assert.equal(g.pctObservado, 5046 / 13366);
    assert.equal(g.pctEsperado, 3235.6 / 13366);
    assert.equal(g.subestima, true);
    assert.equal(brechaGeneral({ intentos: 100, observados: 10, esperados: 20 })!.subestima, false);
    assert.equal(brechaGeneral(null), null);
    assert.equal(brechaGeneral({ intentos: 0, observados: 0, esperados: 0 }), null);
  });
});


describe("formatos y textos sueltos", () => {
  const miles = (v: string | number | null | undefined) => (typeof v === "number" ? v.toLocaleString("es-CL") : String(v ?? "—"));
  it("un año nunca lleva separador de miles y una cantidad sí", () => {
    assert.equal(celdaConAnio(2016, esColumnaAnio("Año"), miles), "2016");
    assert.equal(celdaConAnio(2016, esColumnaAnio("Generación"), miles), "2016");
    assert.equal(celdaConAnio(2016, esColumnaAnio("Cohorte"), miles), "2016");
    assert.equal(celdaConAnio(2016, esColumnaAnio("Ingresos"), miles), "2.016");
    assert.equal(celdaConAnio(12653, esColumnaAnio("Eliminados"), miles), "12.653");
    assert.equal(celdaConAnio("—", true, miles), "—");
    assert.equal(esColumnaAnio("Año calendario"), true);
    assert.equal(esColumnaAnio("Semestre desde el ingreso"), false);
  });
  it("el momento en que se mide se dice en palabras, sin «k =»", () => {
    assert.equal(corteEnPalabras("t1", 1), "Se mide al terminar el primer semestre");
    assert.equal(corteEnPalabras("t1", 2), "Se mide al terminar el primer año");
    assert.equal(corteEnPalabras("t3", 0), "Se mide al ingresar, antes de que haya notas");
    assert.equal(corteEnPalabras("t3", 4), "Se mide al terminar el segundo año");
    assert.equal(corteEnPalabras("t2", 1), "");
    assert.doesNotMatch(corteEnPalabras("t5", 2), /k =/);
  });
});


describe("Histórico: por qué Neural y SIES difieren en la retención", () => {
  const cuadre = {
    indicador: "retencion_1er_anio", fuente: "SIES", periodo: "cohortes 2015 a 2019", nivel_oficial: "ucn",
    oficial: { numerador: 8318, denominador: 10258, pct: 0.8109 }, neural: { numerador: 10601, denominador: 12653, pct: 0.8378 },
    diferencia: [{ concepto: "reingreso_otra_carrera", etiqueta: "x", n: -2185 }, { concepto: "otra_diferencia", etiqueta: "y", n: -210 }],
  } as never;
  it("dice cuántos ingresos más cuenta Neural, cuántos son reingresos y cuántos siguieron, con las cifras del cuadre", () => {
    const t = explicacionBrecha(cuadre)!;
    assert.match(t, /2\.395 ingresos más que SIES/);
    assert.match(t, /2\.185 son personas que ya habían ingresado a otra carrera de la UCN/);
    assert.match(t, /210 son otras diferencias de registro/);
    assert.match(t, /2\.283 de esos 2\.395 ingresos adicionales siguieron matriculados \(95,3 %\)/);
  });
  it("sin brecha o sin cifra oficial no dice nada", () => {
    assert.equal(explicacionBrecha({ ...(cuadre as object), oficial: null } as never), null);
    assert.equal(explicacionBrecha({ ...(cuadre as object), neural: { numerador: 8000, denominador: 10000, pct: 0.8 } } as never), null);
  });
  it("sin las partes del cuadre dice solo que las definiciones difieren", () => {
    const t = explicacionBrecha({ ...(cuadre as object), diferencia: [] } as never)!;
    assert.match(t, /2\.395 ingresos más que SIES/);
    assert.match(t, /definiciones/);
    assert.doesNotMatch(t, /otra carrera de la UCN/);
  });
});

describe("eliminados académicos por año: lo que se informa aparte", () => {
  const fila = { anio: 2024, eliminados: 500, pocos_casos: false, matriculados: 11000, pct: 0.045, volvieron: 40, administrativos: 70, otras: 3 } as never;
  it("dice cuántos volvieron y cuántos cierres administrativos quedan aparte, sin mezclarlos con el porcentaje", () => {
    const l = lineasAparteAnio(fila);
    assert.equal(l.length, 3);
    assert.match(l[0], /De ellas, 40 \(8,0 %\) volvieron a matricularse en 2025/);
    assert.match(l[1], /70 personas tuvieron un cierre administrativo en 2024/);
    assert.match(l[1], /no cuentan en el porcentaje/);
    assert.match(l[2], /3 quedaron con otra causa/);
  });
  it("sin volvieron (año siguiente sin cerrar) o sin cierres no inventa líneas ni ceros", () => {
    assert.deepEqual(lineasAparteAnio({ ...(fila as object), volvieron: null, administrativos: 0, otras: 0 } as never), []);
    assert.deepEqual(lineasAparteAnio({ anio: 2024, eliminados: 5, pocos_casos: true } as never), []);
  });
  it("sin eliminados no calcula el porcentaje de los que volvieron", () => {
    assert.equal(lineasAparteAnio({ anio: 2024, eliminados: 0, pocos_casos: true, volvieron: 0 } as never).length, 0);
  });
});

describe("eliminados: una sola definición académica en las pantallas", () => {
  it("«Cómo leerla» de la generación y la definición del embudo dicen que solo cuentan las eliminaciones académicas", () => {
    const frase = /solo las eliminaciones académicas.*cierres administrativos.*cuentan en «Dejaron la UCN»/;
    assert.ok(PASO_ESPERA_TEXTOS.comoLeerla.some((t: string) => frase.test(t)));
    assert.match(HISTORICO_TEXTOS.secciones.trayectoria.definicion, frase);
  });
});

describe("rangos sin respaldo («sin rango validado»)", () => {
  it("un grupo sin rango deja la tarjeta de la generación con el punto y sin rango, sin romper la suma", () => {
    const f = enCurso(2024, { resultado: { egresados: 10, cambio_programa: 0, dejaron_ucn: 0, eliminados: 0, matriculado_en_plazo: 150, matriculado_sobre_plazo: 10, sin_matricula_actual: 30 } });
    const p = proy({ egreso: { por_cohorte: [
      { cohorte: 2024, n: 100, corte: "202520", nominal: { ...rango(30, 20, 40), desde: "202620", hasta: "202710" }, nominal_mas_2: null },
      { cohorte: 2024, n: 50, corte: "202510", nominal: { esperados: 10, lo: null, hi: null, desde: "202620", hasta: "202710" }, nominal_mas_2: null }] } });
    const nom = filasPaso(f, hist, p, null).find((x) => x.id === "t3_nominal")!;
    assert.equal(nom.esperado!.lo, null);
    assert.equal(nom.esperado!.hi, null);
    assert.equal(nom.esperado!.punto, 0.25);
    assert.match(textoEsperado(nom)!, /sin rango validado/);
    assert.equal(geometriaFila(nom).rango, null);
    assert.notEqual(geometriaFila(nom).punto, null);
  });
});
