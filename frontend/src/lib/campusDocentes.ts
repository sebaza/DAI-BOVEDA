// Indicador «Estudiantes por profesor de planta» de la vista Campus (D158), parte pura: razón estudiantes / JCE por año, filas ordenadas y frase de lectura.
// Es un indicador: no mueve ninguna cifra del modelo. La planta viene del documento de costos y solo cambia si se mueve «Planta académica».
import { formatoPorcentajeFirmado, formatoUnDecimal, formatoUnDecimalFirmado, type DocentesCampus, type FilaDocentes } from "./quantum";
import { QUANTUM_TEXTOS } from "./quantumTextos";

const TX = QUANTUM_TEXTOS.campus.docentes;
/** Cambio menor que esto (media décima) se lee como «sin cambio»: es lo que la cifra, con una decimal, ya no distingue. */
const MINIMO = 0.05;

/** Estudiantes por jornada completa equivalente; `null` sin jornadas o con una cifra que no es un número. */
export const razon = (estudiantes: number | undefined, jce: number | undefined): number | null =>
  estudiantes !== undefined && jce !== undefined && Number.isFinite(estudiantes) && Number.isFinite(jce) && jce > 0 && estudiantes >= 0 ? estudiantes / jce : null;

export interface RazonDocentes {
  fila: FilaDocentes;
  /** Estudiantes y JCE del escenario en el año. */
  estudiantes: number; jce: number;
  /** Razón del año de corte (la base: nada la mueve), de la base y del escenario en el año; la diferencia es escenario menos base. */
  corte: number | null; base: number | null; escenario: number | null; diferencia: number | null;
}

/** Las cifras de una fila en el año de índice `i` (0 es el año de corte). */
export function razonesEn(fila: FilaDocentes, i: number): RazonDocentes {
  const base = razon(fila.matricula_base[i], fila.jce_base[i]);
  const escenario = razon(fila.matricula_escenario[i], fila.jce_escenario[i]);
  return {
    fila, estudiantes: fila.matricula_escenario[i] ?? 0, jce: fila.jce_escenario[i] ?? 0,
    corte: razon(fila.matricula_base[0], fila.jce_base[0]), base, escenario, diferencia: base === null || escenario === null ? null : escenario - base,
  };
}

/** Las facultades de mayor a menor razón del escenario (las que no tienen razón al final), con sede y nombre como desempate. */
export function facultadesOrdenadas(d: DocentesCampus, i: number): RazonDocentes[] {
  return d.filas.filter((f) => f.nivel === "facultad").map((f) => razonesEn(f, i)).sort((a, b) =>
    (b.escenario ?? -Infinity) - (a.escenario ?? -Infinity) || a.fila.facultad.localeCompare(b.fila.facultad, "es") || a.fila.sede.localeCompare(b.fila.sede, "es"));
}

/** La fila de la UCN o la de una sede; `null` si el documento no la trae. */
export const filaDe = (d: DocentesCampus, nivel: "ucn" | "sede", sede = ""): FilaDocentes | null => d.filas.find((f) => f.nivel === nivel && f.sede === sede) ?? null;

const comparar = (diferencia: number, que: string): string => {
  const texto = formatoUnDecimalFirmado(Math.abs(diferencia)).replace(/^\+/, "");
  return Math.abs(diferencia) < MINIMO ? TX.igual.replace("{que}", que) : TX[diferencia > 0 ? "mas" : "menos"].replace("{dif}", texto).replace("{que}", que);
};

/** La frase que abre el indicador: la cifra de la UCN en el año y su cambio frente al corte y, con variables activas, frente a la base. `null` sin cifra. */
export function fraseDocentes(d: DocentesCampus, i: number, anios: readonly number[]): string | null {
  const ucn = filaDe(d, "ucn");
  const r = ucn ? razonesEn(ucn, i) : null;
  if (!r || r.escenario === null) return null;
  const valor = formatoUnDecimal(r.escenario);
  if (i === 0) return TX.fraseCorte.replace("{anio}", String(anios[i])).replace("{valor}", valor);
  const frente = r.corte === null ? "" : `, ${comparar(r.escenario - r.corte, TX.queCorte.replace("{corte}", String(anios[0])))}`;
  const base = r.diferencia === null || Math.abs(r.diferencia) < MINIMO ? "" : ` ${TX.frenteBase.replace("{cambio}", comparar(r.diferencia, TX.queBase))}`;
  return `${TX.frase.replace("{anio}", String(anios[i])).replace("{valor}", valor)}${frente}.${base}`;
}

/** Línea de detalle de una cifra: «Base 29,5 · en 2026: 27,8» (sin la base si es igual; sin nada en el año de corte). */
export function detalleDocentes(r: RazonDocentes, i: number, anioCorte: number): string | null {
  if (i === 0 || r.corte === null) return null;
  const conBase = r.diferencia !== null && Math.abs(r.diferencia) >= MINIMO && r.base !== null;
  return [conBase ? TX.detalleBase.replace("{base}", formatoUnDecimal(r.base!)) : null, TX.detalleCorte.replace("{corte}", String(anioCorte)).replace("{valor}", formatoUnDecimal(r.corte))]
    .filter((x) => x !== null).join(" · ");
}

/** Cifra con una decimal o la raya cuando no hay razón. */
export const textoRazon = (v: number | null): string => (v === null ? "—" : formatoUnDecimal(v));
/** Diferencia con signo y una decimal o la raya. */
export const textoDiferencia = (v: number | null): string => (v === null ? "—" : formatoUnDecimalFirmado(v));

/** Alguna fila cambia frente a la base (lo que se ve con una decimal): solo entonces la tabla separa base, escenario y diferencia. */
export const hayCambio = (filas: readonly RazonDocentes[]): boolean => filas.some((r) => r.diferencia !== null && Math.abs(r.diferencia) >= MINIMO);

/** Una cifra de estudiantes por profesor en el mapa: «29,5», o «32,4 · +9,8 %» si cambia frente a la base (sin ruido cuando la décima no lo distingue). */
export const etiquetaRazon = (v: { escenario: number; diferencia: number; pct: number | null }): string =>
  v.pct === null || Math.abs(v.diferencia) < MINIMO ? formatoUnDecimal(v.escenario) : `${formatoUnDecimal(v.escenario)} · ${formatoPorcentajeFirmado(v.pct)}`;
/** Cambio frente a la base con signo y una decimal, más el porcentaje si lo hay; «sin cambio» si la décima no lo distingue. */
export const textoCambioRazon = (v: { diferencia: number; pct: number | null }): string =>
  Math.abs(v.diferencia) < MINIMO ? QUANTUM_TEXTOS.campus.margen.sinCambio : `${formatoUnDecimalFirmado(v.diferencia)}${v.pct === null ? "" : ` (${formatoPorcentajeFirmado(v.pct)})`}`;

/** Hay algo que mostrar: el documento trae la fila de la UCN con al menos una cifra. */
export const hayDocentes = (d: DocentesCampus | null | undefined): d is DocentesCampus => {
  const ucn = d ? filaDe(d, "ucn") : null;
  return ucn !== null && ucn.jce_base.some((v) => v > 0);
};
