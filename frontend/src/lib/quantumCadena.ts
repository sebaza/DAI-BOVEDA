// Lógica pura de la pestaña «Finanzas» (D152): la cadena que une el ingreso por arancel, el margen de docencia y el resultado de toda la UCN, la tabla por
// facultad y las frases. Usa solo el resultado `r`: la suma de TODAS las unidades de `r.campus` (sea cual sea el alcance de la vista) y el año de referencia
// elegido de `r.salud`. Los montos llegan en pesos. Sin React ni DOM.
import { facultadesElegibles } from "./campusNiveles";
import { margenEn, tieneCostos, tieneInvestigacion } from "./campusUnidades";
import type { LadoSalud, ReferenciaSalud, ResultadoCampus, ResultadoEjecucion } from "./quantum";
import { formatoCifra, formatoDiferencia } from "./quantum";
import { enMillones } from "./quantumSalud";
import { QUANTUM_TEXTOS } from "./quantumTextos";

const TX = QUANTUM_TEXTOS.finanzas;
const poner = (t: string, v: Record<string, string>): string => Object.entries(v).reduce((a, [k, x]) => a.split(`{${k}}`).join(x), t);

export type IdPaso = "ingreso" | "costo" | "costoSin" | "margen" | "margenSin" | "investigacion" | "ajuste" | "afd" | "fbd" | "postgrado" | "centrales" | "resultado";
/** `total` y `subtotal` son niveles (la barra va desde el cero); `cambio` suma o resta al nivel corriente (los que restan van con signo negativo). */
export type TipoPaso = "total" | "subtotal" | "cambio";
export interface Lado { base: number; escenario: number }
export interface PasoCadena extends Lado { id: IdPaso; tipo: TipoPaso }
export interface Cadena {
  /** La investigación se ve aparte (solo si se pidió y se conoce en todas las unidades). */
  aparte: boolean;
  pasos: PasoCadena[];
  /** Ingreso por arancel facturado, costo directo que se muestra (sin investigación si va aparte), margen y resultado de la UCN, en pesos. */
  ingreso: Lado; costo: Lado; margen: Lado; resultado: Lado;
}

const dos = (f: (k: keyof Lado) => number): Lado => ({ base: f("base"), escenario: f("escenario") });

interface Sumas { ingreso: Lado; costo: Lado; investigacion: Lado | null; margen: Lado }
/** Suma de todas las unidades, también las de sede vacía; `null` si a alguna le falta el ingreso, el costo o (con la investigación aparte) la investigación. */
function sumar(campus: ResultadoCampus, i: number, aparte: boolean): Sumas | null {
  if (campus.unidades.length === 0) return null;
  const s = { ib: 0, ie: 0, cb: 0, ce: 0, vb: 0, ve: 0 };
  for (const u of campus.unidades) {
    const x = margenEn(u, i, aparte);
    if (!x) return null;
    s.ib += x.ingreso.base; s.ie += x.ingreso.escenario; s.cb += x.costo.base; s.ce += x.costo.escenario;
    s.vb += x.investigacion?.base ?? 0; s.ve += x.investigacion?.escenario ?? 0;
  }
  const ingreso = { base: s.ib, escenario: s.ie };
  const costo = { base: s.cb, escenario: s.ce };
  return { ingreso, costo, investigacion: aparte ? { base: s.vb, escenario: s.ve } : null, margen: { base: s.ib - s.cb, escenario: s.ie - s.ce } };
}

/** La investigación se ve aparte solo si se pidió y todas las unidades con costo la informan. */
const verAparte = (campus: ResultadoCampus, pedida: boolean): boolean => pedida && tieneInvestigacion(campus);

const enRango = (l: LadoSalud, i: number): boolean => [l.arancel, l.afd, l.fbd, l.costos, l.resultado].every((v) => Number.isFinite(v[i]));

/**
 * Los pasos del ingreso por arancel al resultado de la UCN del año de posición `i`, base y escenario. `null` si falta algo (sin campus ni costos, una unidad sin
 * costo, un año que la referencia no trae): nunca una cadena parcial. Cierra: ingreso + todos los pasos que suman o restan = resultado.
 */
export function cadena(r: Pick<ResultadoEjecucion, "campus">, ref: ReferenciaSalud | undefined, i: number, aparte: boolean): Cadena | null {
  const campus = r.campus;
  if (!campus || !ref || !tieneCostos(campus) || !enRango(ref.base, i) || !enRango(ref.escenario, i)) return null;
  const ap = verAparte(campus, aparte);
  const s = sumar(campus, i, ap);
  if (!s) return null;
  const lado = (k: keyof Lado): LadoSalud => ref[k === "base" ? "base" : "escenario"];
  // El costo directo completo (con la investigación) es lo que ya cubre el costo de las carreras: lo demás de los costos de la planilla está fuera de ellas.
  const costoCompleto = dos((k) => s.costo[k] + (s.investigacion?.[k] ?? 0));
  const pasos: PasoCadena[] = [
    { id: "ingreso", tipo: "total", ...s.ingreso },
    { id: ap ? "costoSin" : "costo", tipo: "cambio", ...dos((k) => -s.costo[k]) },
    { id: ap ? "margenSin" : "margen", tipo: "subtotal", ...s.margen },
    ...(s.investigacion ? [{ id: "investigacion" as const, tipo: "cambio" as const, ...dos((k) => -s.investigacion![k]) }] : []),
    { id: "ajuste", tipo: "cambio", ...dos((k) => lado(k).arancel[i] - s.ingreso[k]) },
    { id: "afd", tipo: "cambio", ...dos((k) => lado(k).afd[i]) },
    { id: "fbd", tipo: "cambio", ...dos((k) => lado(k).fbd[i]) },
    { id: "postgrado", tipo: "cambio", ...dos(() => ref.postgrado_otros) },
    { id: "centrales", tipo: "cambio", ...dos((k) => -(lado(k).costos[i] - costoCompleto[k])) },
    { id: "resultado", tipo: "total", ...dos((k) => lado(k).resultado[i]) },
  ];
  return { aparte: ap, pasos, ingreso: s.ingreso, costo: s.costo, margen: s.margen, resultado: dos((k) => lado(k).resultado[i]) };
}

// ---- Frases ----
/** Base y escenario iguales al redondear a una decimal de M$. */
export const igualEnMillones = (b: number, e: number): boolean => Math.round(e / 1e5) === Math.round(b / 1e5);

/** La frase principal con las cifras del escenario: del ingreso queda el margen y, con el Estado y sin los costos centrales, el resultado de la UCN. */
export function fraseCadena(c: Cadena, anio: number): string {
  const L = TX.lider;
  const margen = c.margen.escenario;
  const textoMargen = poner((c.aparte ? (margen < 0 ? L.margenSinNeg : L.margenSinPos) : margen < 0 ? L.margenNeg : L.margenPos), { x: enMillones(Math.abs(margen)) });
  const res = c.resultado.escenario;
  const textoResultado = poner(res < 0 ? L.deficit : L.superavit, { x: enMillones(Math.abs(res)) });
  const inv = c.pasos.find((p) => p.id === "investigacion");
  const cifras = { anio: String(anio), ingreso: enMillones(c.ingreso.escenario), margen: textoMargen, resultado: textoResultado };
  return inv ? poner(L.fraseInvestigacion, { ...cifras, x: enMillones(Math.abs(inv.escenario)) }) : poner(L.frase, cifras);
}

const cambioTexto = (l: Lado): string => {
  const L = TX.lider;
  if (igualEnMillones(l.base, l.escenario)) return L.igual;
  const d = l.escenario - l.base;
  return poner(d > 0 ? L.sube : L.baja, { x: formatoCifra(Math.abs(d) / 1e6) });
};

/** Cuánto cambian el margen y el resultado frente a la base; `null` si ninguno cambia (a una decimal de M$). */
export function fraseCambio(c: Cadena): string | null {
  if (igualEnMillones(c.margen.base, c.margen.escenario) && igualEnMillones(c.resultado.base, c.resultado.escenario)) return null;
  const L = TX.lider;
  return poner(L.cambio, {
    margen: poner(c.aparte ? L.cambioMargenSin : L.cambioMargen, { c: cambioTexto(c.margen) }),
    resultado: poner(L.cambioResultado, { c: cambioTexto(c.resultado) }),
  });
}

// ---- Tabla del gráfico ----
export const nombrePaso = (id: IdPaso): string => TX.cadena.pasos[id].nombre;
export const nombreCortoPaso = (id: IdPaso): string => TX.cadena.pasos[id].corto;
/** Con signo explícito: un monto que suma lleva «+» y uno que resta, el menos tipográfico. */
export const montoFirmado = (pesos: number): string => {
  const v = Math.round(pesos / 1e6);
  return v > 0 ? `+${formatoCifra(v)}` : formatoCifra(v);
};
/** Un paso en la tabla y en la información emergente: los pasos que suman o restan, con signo; los totales, sin él. */
export const montoPaso = (p: PasoCadena, pesos: number): string => (p.tipo === "cambio" ? montoFirmado(pesos) : enMillones(pesos));
export const diferenciaMillones = (base: number, escenario: number): string => formatoDiferencia((escenario - base) / 1e6, null);

export interface TablaCadena { columnas: string[]; filas: string[][] }
export function tablaCadena(c: Cadena): TablaCadena {
  const T = TX.cadena.columnas;
  return {
    columnas: [T.paso, T.base, T.escenario, T.diferencia],
    filas: c.pasos.map((p) => [nombrePaso(p.id), montoPaso(p, p.base), montoPaso(p, p.escenario), diferenciaMillones(p.base, p.escenario)]),
  };
}

// ---- Tabla por facultad ----
const enPesosVisibles = (v: number): boolean => Math.round(v / 1e6) !== 0;
export interface FilaFacultad {
  facultad: string; ingreso: Lado | null; costo: Lado | null; margen: Lado | null;
  /** Margen del escenario menos el de la base, en pesos. */
  cambio: number | null;
  /** La facultad tiene lugar en el mapa de «Campus»: se puede abrir allí. */
  enCampus: boolean;
}
export interface TablaFacultades {
  filas: FilaFacultad[];
  /** `null` si el costo de alguna facultad se desconoce: no se finge un total. */
  total: { ingreso: Lado; costo: Lado; margen: Lado; cambio: number } | null;
}

/**
 * Una fila por facultad (la misma de las dos sedes se suma), con los valores del escenario y el cambio del margen frente a la base, de mayor a menor margen.
 * Una facultad sin costo conocido queda sin cifras y al final; una sin ingreso ni costo (redondean a 0 M$) no se lista.
 */
export function tablaFacultades(campus: ResultadoCampus | null | undefined, i: number, aparte: boolean): TablaFacultades | null {
  if (!campus || !tieneCostos(campus)) return null;
  const ap = verAparte(campus, aparte);
  const elegibles = new Set(facultadesElegibles(campus));
  const grupos = new Map<string, ResultadoCampus["unidades"]>();
  for (const u of campus.unidades) grupos.set(u.facultad, [...(grupos.get(u.facultad) ?? []), u]);
  const filas: FilaFacultad[] = [...grupos].map(([facultad, unidades]) => {
    const s = sumar({ ...campus, unidades }, i, ap);
    return { facultad, ingreso: s?.ingreso ?? null, costo: s?.costo ?? null, margen: s?.margen ?? null, cambio: s ? s.margen.escenario - s.margen.base : null, enCampus: elegibles.has(facultad) };
  });
  const visibles = filas.filter((f) => !f.margen || [f.ingreso, f.costo].some((l) => l && (enPesosVisibles(l.base) || enPesosVisibles(l.escenario))));
  visibles.sort((a, b) => (b.margen?.escenario ?? -Infinity) - (a.margen?.escenario ?? -Infinity) || a.facultad.localeCompare(b.facultad, "es"));
  const todo = sumar(campus, i, ap);
  return { filas: visibles, total: todo && filas.every((f) => f.margen) ? { ingreso: todo.ingreso, costo: todo.costo, margen: todo.margen, cambio: todo.margen.escenario - todo.margen.base } : null };
}

/**
 * Algo cambia en la tabla por facultad: en alguna fila (o en el total) el ingreso, el costo o el margen del escenario difieren de los de la base a más de una decimal
 * de M$. Las filas sin cifras no cuentan. Sin cambios, la tabla muestra una sola columna por medida.
 */
export function hayCambioFacultades(t: TablaFacultades): boolean {
  const lados = [...t.filas.flatMap((f) => [f.ingreso, f.costo, f.margen]), ...(t.total ? [t.total.ingreso, t.total.costo, t.total.margen] : [])];
  return lados.some((l) => l !== null && !igualEnMillones(l.base, l.escenario));
}
