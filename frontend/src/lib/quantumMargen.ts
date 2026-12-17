// Aritmética pura del margen de docencia de DAI Quantum (D142, etapa 3): «ver la investigación aparte», filas por facultad y carrera según la medida, componentes del
// costo y notas. Una sola fuente para la tarjeta, la tabla y las cifras. Sin React ni DOM. Montos en pesos del documento de costos.
import type { FilaIngresoUnidad, ResultadoFinanzas, ResultadoMargen } from "./quantum";
import { formatoDiferencia, formatoMillones, formatoPorcentaje } from "./quantum";
import { QUANTUM_TEXTOS } from "./quantumTextos";

const TXN = QUANTUM_TEXTOS.margen.notas;

/** La respuesta trae margen: un motor anterior o un paquete sin costos no lo trae, y entonces no se muestra nada de él. */
export const hayMargen = (f: Pick<ResultadoFinanzas, "margen"> | null | undefined): boolean => !!f?.margen;

/** La investigación se conoce cuando el documento informa su esperado de la base y del escenario. */
export const investigacionConocida = (m: ResultadoMargen | null | undefined): boolean => !!m && m.investigacion_base != null && m.investigacion_escenario != null;

/** «Ver investigación aparte» solo cuenta si se pidió y la investigación se conoce. */
export const sinInvestigacionActiva = (pedida: boolean, m: ResultadoMargen | null | undefined): boolean => pedida && investigacionConocida(m);

/**
 * Margen de un año (`indice` en el orden de `anios`). Con la investigación aparte, margen + investigación (ingreso − (costo − investigación)), que se
 * calcula con los esperados: no hay rango, porque la investigación solo tiene su valor esperado. Sin ella, lo que entrega el servidor con sus rangos.
 */
export interface LecturaMargen {
  base: number;
  escenario: number;
  diferencia: number;
  /** [p5, p95] de la base, del escenario y de su diferencia; `null` con la investigación aparte. */
  rangos: { base: [number, number]; escenario: [number, number]; diferencia: [number, number] } | null;
  /** Investigación esperada del escenario en ese año; solo con la investigación aparte. */
  investigacionEscenario: number | null;
}

export function lecturaMargen(m: ResultadoMargen, indice: number, aparte: boolean): LecturaMargen {
  const b = m.margen_base[indice];
  const e = m.margen_escenario[indice];
  const d = m.margen_diferencia[indice];
  if (aparte && investigacionConocida(m)) {
    const invB = m.investigacion_base![indice];
    const invE = m.investigacion_escenario![indice];
    return { base: b.esperado + invB, escenario: e.esperado + invE, diferencia: e.esperado + invE - (b.esperado + invB), rangos: null, investigacionEscenario: invE };
  }
  return {
    base: b.esperado, escenario: e.esperado, diferencia: d.esperado, investigacionEscenario: null,
    rangos: { base: [b.p5, b.p95], escenario: [e.p5, e.p95], diferencia: [d.p5, d.p95] },
  };
}

/** Diferencia en M$ de dos montos en pesos, con el porcentaje solo sobre una base positiva (sobre una base negativa o cero el porcentaje engaña): «+10 M$ (+10,0 %)». */
export function textoDiferenciaMillones(basePesos: number, escenarioPesos: number): string {
  const [base, escenario] = [basePesos / 1e6, escenarioPesos / 1e6];
  const d = escenario - base;
  return formatoDiferencia(d, base > 0 ? (d / base) * 100 : null).replace(/^([^ ]+)/, "$1 M$");
}

// ---- Filas de la tabla «Por facultad y carrera» ----
export type MedidaUnidades = "ingreso" | "costo" | "margen";
/** La tabla muestra un nivel a la vez: nunca facultades y carreras en la misma lista (sumarlas contaría dos veces lo mismo). */
export type NivelUnidades = "facultades" | "carreras";
/** Una fila de la tabla en su medida: `base` y `escenario` ya son de esa medida; `investigacion` es la del escenario (`null` si no se informa). */
export type FilaMedida = FilaIngresoUnidad & { investigacion?: number | null };

/**
 * Las filas de la tabla en la medida y el nivel elegidos (solo facultades o solo carreras, para las tres medidas). «Ingreso» devuelve las filas del servidor sin tocarlas.
 * «Costo» y «Margen» salen de `margen.unidades` (mismo orden y mismos códigos). Con la investigación aparte el costo la resta y el margen la suma; una fila sin
 * investigación queda igual.
 */
export function filasMedida(fin: ResultadoFinanzas, medida: MedidaUnidades, opciones: { aparte: boolean; nivel: NivelUnidades }): FilaMedida[] {
  const tipo = opciones.nivel === "carreras" ? "carrera" : "facultad";
  if (medida === "ingreso") return fin.unidades.filter((u) => u.tipo === tipo);
  const m = fin.margen;
  if (!m) return [];
  const aparte = opciones.aparte && investigacionConocida(m);
  return m.unidades
    .filter((u) => u.tipo === tipo)
    .map((u) => {
      const invB = aparte ? (u.investigacion_base ?? 0) : 0;
      const invE = aparte ? (u.investigacion_escenario ?? 0) : 0;
      const [base, escenario] = medida === "costo" ? [u.costo_base - invB, u.costo_escenario - invE] : [u.margen_base + invB, u.margen_escenario + invE];
      return { tipo: u.tipo, codigo: u.codigo, nombre: u.nombre, facultad: u.facultad, base, escenario, investigacion: u.investigacion_escenario ?? null };
    });
}

// ---- Componentes del costo del último año ----
export interface FilaComponente { id: "planta" | "investigacion" | "honorarios" | "otros" | "total"; base: number; escenario: number }

/** Planta, «de la cual, investigación» (si se informa), honorarios, otros y el total. La investigación es parte de la planta: no se suma de nuevo al total. */
export function filasComponentes(m: ResultadoMargen, indice: number): FilaComponente[] {
  const de = (k: "planta" | "honorarios" | "otros"): FilaComponente => {
    const c = m.componentes.find((x) => x.componente === k);
    return { id: k, base: c?.base[indice] ?? 0, escenario: c?.escenario[indice] ?? 0 };
  };
  const planta = de("planta");
  const honorarios = de("honorarios");
  const otros = de("otros");
  const investigacion: FilaComponente[] = investigacionConocida(m) ? [{ id: "investigacion", base: m.investigacion_base![indice], escenario: m.investigacion_escenario![indice] }] : [];
  return [planta, ...investigacion, honorarios, otros, { id: "total", base: planta.base + honorarios.base + otros.base, escenario: planta.escenario + honorarios.escenario + otros.escenario }];
}

// ---- Notas ----
/** Año en que se comparó el arancel de la planilla de costos con el ingreso facturado; con otro documento la nota del nivel no vale y no se muestra. */
const ANIO_BRECHA_MEDIDA = 2024;
const ORDEN_NO_ASIGNADO = ["comunes", "sin_repartir", "fuera_del_modelo"] as const;

/** Lo que el margen deja fuera y cómo leerlo; en orden: alcance, honorarios, montos sin asignar (vista UCN), carreras con costo ajeno y, con la investigación aparte, su carácter de mínimo y la falta de rango. La nota del nivel solo va con los costos del año en que se midió. */
export function notasMargen(m: ResultadoMargen, opciones: { aparte: boolean }): string[] {
  const notas: string[] = [TXN.alcance, TXN.honorarios];
  if (m.anio_costos === ANIO_BRECHA_MEDIDA) notas.push(TXN.nivel);
  const lista = ORDEN_NO_ASIGNADO.filter((k) => m.no_asignado?.[k] != null).map((k) => `${TXN.grupos[k]} ${formatoMillones(m.no_asignado![k])}`);
  if (lista.length > 0) notas.push(TXN.noAsignado.replace("{lista}", lista.join("; ")));
  if (m.peso_costos_ajenos != null) {
    const n = m.carreras_sin_datos?.length ?? 0;
    notas.push((n === 1 ? TXN.ajenosUna : TXN.ajenosVarias).replace("{n}", String(n)).replace("{pct}", formatoPorcentaje(m.peso_costos_ajenos)));
  }
  if (opciones.aparte) notas.push(TXN.investigacionMinima, TXN.sinRango);
  return notas;
}
