// «DAI Simulador», parte 1 (vacantes de admisión): tipos del documento y suma de los tramos que elige la persona. Funciones puras, sin red.
// Los tipos espejan backend/app/services/simulador/schemas.py. Cada tramo es un INCREMENTO de 5 personas: «+10» suma los tramos +5 y +10.
// Los rangos se combinan como en DAI Neural (D129): los errores de nivel se suman linealmente y el muestreo en cuadratura.

export interface SimCantidad {
  /** Cambio esperado (con signo) de este tramo y año. */
  esperado: number;
  var_muestreo: number;
  /** Semiancho del error de nivel (D129); null = sin rango validado. */
  semiancho: number | null;
  sin_rango: boolean;
  rango_extrapolado: boolean;
}
export interface SimAnio { anio: number; siguen: SimCantidad; egresados: SimCantidad; salidas: SimCantidad }
export interface SimPerfil { ponderado_medio: number | null; tipo_colegio: Record<string, number> }
export interface SimTramo {
  delta: number;
  n: number;
  n_traslado: number;
  /** Vacantes del tramo que no se llenarían porque no quedan postulantes suficientes (0 si se llena). */
  vacantes_sin_llenar: number;
  extrapolado: boolean;
  anios: SimAnio[];
  perfil: SimPerfil | null;
}
export interface SimPrograma {
  cod_programa: string;
  nombre: string;
  facultad: string;
  duracion_nominal_sem: number;
  base_matriculados: number;
  base_ponderado_medio: number | null;
  nota: string | null;
  tramos: SimTramo[];
}
export interface SimuladorVacantes {
  disponible: boolean;
  version: number | null;
  pool: string | null;
  tramo: number | null;
  anio_ingreso_simulado: number | null;
  aviso_validacion: boolean;
  supuestos: string[];
  programas: SimPrograma[];
  notas: string[];
}

/** Vacantes que mueve la persona por carrera: código de programa -> cambio (múltiplo de 5, de −30 a +30; 0 o ausente = sin cambio). */
export type Seleccion = Record<string, number>;

export const TRAMO = 5;
export const MAX_TRAMOS = 6;
export const Z95 = 1.96;
export const RANGO_SIN_VALIDAR = "sin rango validado";
export const CANTIDADES = ["siguen", "egresados", "salidas"] as const;
export type Cantidad = (typeof CANTIDADES)[number];

export interface CifraAnio {
  esperado: number;
  /** Suma lineal de los semianchos de nivel; null si algún tramo elegido no tiene escala. */
  semiancho: number | null;
  muestreo: number;
  lo: number | null;
  hi: number | null;
  sinRango: boolean;
  rangoExtrapolado: boolean;
}
export type FilaAnio = { anio: number } & Record<Cantidad, CifraAnio>;

export interface ResultadoPrograma {
  cod_programa: string;
  nombre: string;
  facultad: string;
  /** Lo que pidió la persona y lo que se aplicó (se detiene en los tramos que existen). */
  delta: number;
  deltaAplicado: number;
  tope: boolean;
  pasos: number[];
  base_matriculados: number;
  base_ponderado_medio: number | null;
  /** Adicionales que ya estaban matriculados en otra carrera UCN: suman aquí, no en la facultad ni en la UCN. */
  nTraslado: number;
  /** Vacantes que no se llenarían en los tramos aplicados: no quedan postulantes suficientes en la lista. */
  vacantesSinLlenar: number;
  extrapolado: boolean;
  /** Perfil acumulado hasta el último tramo aplicado (null bajo 10 personas). */
  perfil: SimPerfil | null;
  filas: FilaAnio[];
}
export interface ResultadoNivel { filas: FilaAnio[] }
export interface ResultadoSimulacion {
  programas: ResultadoPrograma[];
  facultades: ({ facultad: string; base: number } & ResultadoNivel)[];
  ucn: ResultadoNivel;
  base: { ucn: number; facultades: Record<string, number> };
  extrapolado: boolean;
  rangoExtrapolado: boolean;
  sinRango: boolean;
  avisoValidacion: boolean;
  nTrasladoTotal: number;
  notas: { cod_programa: string; nombre: string; nota: string }[];
}

interface Parte { c: SimCantidad; k: number }

/** Suma de partes (cada una con su factor): esperado y semiancho lineales, varianza de muestreo sumada y raíz. */
function cifra(partes: readonly Parte[]): CifraAnio {
  const esperado = partes.reduce((s, p) => s + p.k * p.c.esperado, 0);
  const sinRango = partes.some((p) => p.c.semiancho === null);
  const semiancho = sinRango ? null : partes.reduce((s, p) => s + p.k * (p.c.semiancho as number), 0);
  const muestreo = Math.sqrt(partes.reduce((s, p) => s + p.k * p.c.var_muestreo, 0));
  const amplitud = semiancho === null ? null : Math.hypot(semiancho, Z95 * muestreo);
  return {
    esperado, semiancho, muestreo, sinRango,
    lo: amplitud === null ? null : esperado - amplitud,
    hi: amplitud === null ? null : esperado + amplitud,
    rangoExtrapolado: partes.some((p) => p.c.rango_extrapolado),
  };
}

type PasoDeAnio = { anio: number; parte: Record<Cantidad, Parte> };

/** Años que tienen valor en TODOS los tramos dados (un total llega hasta el último año que todos tienen). */
function aniosComunes(listas: readonly (readonly SimAnio[])[]): number[] {
  if (listas.length === 0) return [];
  const comunes = listas.map((l) => new Set(l.map((a) => a.anio))).reduce((a, b) => new Set([...a].filter((x) => b.has(x))));
  return [...comunes].sort((a, b) => a - b);
}

function filasDe(tramos: readonly { anios: readonly SimAnio[]; k: number }[]): FilaAnio[] {
  return aniosComunes(tramos.map((t) => t.anios)).map((anio) => {
    const por = tramos.map((t) => ({ anio, parte: Object.fromEntries(
      CANTIDADES.map((q) => [q, { c: (t.anios.find((a) => a.anio === anio) as SimAnio)[q], k: t.k }])) as Record<Cantidad, Parte> } satisfies PasoDeAnio));
    return { anio, ...(Object.fromEntries(CANTIDADES.map((q) => [q, cifra(por.map((p) => p.parte[q]))])) as Record<Cantidad, CifraAnio>) };
  });
}

/** Tramos de un programa que cubre un cambio de `delta` vacantes: de ±5 hasta `delta`, solo los que el programa tiene. */
function tramosHasta(p: SimPrograma, delta: number): SimTramo[] {
  const signo = Math.sign(delta);
  return p.tramos.filter((t) => Math.sign(t.delta) === signo && Math.abs(t.delta) <= Math.abs(delta)).sort((a, b) => Math.abs(a.delta) - Math.abs(b.delta));
}

/** Los cambios que el programa realmente tiene, de menor a mayor distancia. */
export function pasosDisponibles(p: SimPrograma): { negativos: number[]; positivos: number[] } {
  const orden = (xs: number[]) => xs.sort((a, b) => Math.abs(a) - Math.abs(b));
  return { negativos: orden(p.tramos.filter((t) => t.delta < 0).map((t) => t.delta)), positivos: orden(p.tramos.filter((t) => t.delta > 0).map((t) => t.delta)) };
}

export function aniosDe(r: ResultadoPrograma): number[] {
  return r.filas.map((f) => f.anio);
}

/**
 * Suma los tramos elegidos. Por programa suma todos sus tramos hasta el cambio pedido (con los adicionales que ya estaban en otra carrera UCN
 * incluidos); en la facultad y en la UCN cada tramo cuenta solo la parte que no venía de otra carrera UCN (`1 − n_traslado / n`). Un total llega
 * hasta el último año en que todas las carreras elegidas tienen cifra. Nada se recorta por debajo de menos la base: el tope son los tramos que existen.
 */
export function combinarTramos(datos: SimuladorVacantes, seleccion: Seleccion): ResultadoSimulacion {
  const programas: ResultadoPrograma[] = [];
  const aportes: { facultad: string; tramos: { anios: readonly SimAnio[]; k: number }[] }[] = [];
  const base = { ucn: 0, facultades: {} as Record<string, number> };
  const notas: ResultadoSimulacion["notas"] = [];
  for (const p of datos.programas) {
    const delta = seleccion[p.cod_programa] ?? 0;
    if (!delta) continue;
    const usados = tramosHasta(p, delta);
    if (usados.length === 0) continue;
    const ultimo = usados[usados.length - 1];
    programas.push({
      cod_programa: p.cod_programa, nombre: p.nombre, facultad: p.facultad, delta, deltaAplicado: ultimo.delta,
      tope: Math.abs(delta) > Math.abs(ultimo.delta), pasos: usados.map((t) => t.delta),
      base_matriculados: p.base_matriculados, base_ponderado_medio: p.base_ponderado_medio,
      nTraslado: usados.reduce((s, t) => s + t.n_traslado, 0), vacantesSinLlenar: usados.reduce((s, t) => s + (t.vacantes_sin_llenar ?? 0), 0), extrapolado: usados.some((t) => t.extrapolado), perfil: ultimo.perfil,
      filas: filasDe(usados.map((t) => ({ anios: t.anios, k: 1 }))),
    });
    aportes.push({ facultad: p.facultad, tramos: usados.map((t) => ({ anios: t.anios, k: 1 - t.n_traslado / t.n })) });
    base.ucn += p.base_matriculados;
    base.facultades[p.facultad] = (base.facultades[p.facultad] ?? 0) + p.base_matriculados;
    if (p.nota) notas.push({ cod_programa: p.cod_programa, nombre: p.nombre, nota: p.nota });
  }
  const nombres = [...new Set(aportes.map((a) => a.facultad))].sort((a, b) => a.localeCompare(b, "es"));
  const facultades = nombres.map((facultad) => ({
    facultad, base: base.facultades[facultad], filas: filasDe(aportes.filter((a) => a.facultad === facultad).flatMap((a) => a.tramos)),
  }));
  const ucn = { filas: filasDe(aportes.flatMap((a) => a.tramos)) };
  const celdas = programas.flatMap((p) => p.filas.flatMap((f) => CANTIDADES.map((q) => f[q])));
  return {
    programas, facultades, ucn, base, notas,
    extrapolado: programas.some((p) => p.extrapolado),
    rangoExtrapolado: celdas.some((c) => c.rangoExtrapolado),
    sinRango: celdas.some((c) => c.sinRango),
    avisoValidacion: datos.aviso_validacion,
    nTrasladoTotal: programas.reduce((s, p) => s + p.nTraslado, 0),
  };
}

const NUMERO = new Intl.NumberFormat("es-CL", { minimumFractionDigits: 1, maximumFractionDigits: 1 });
/** Cambio con signo explícito y una decimal: «+1,5», «−7,5». */
export const textoCambio = (v: number): string => (Math.abs(v) < 0.05 ? NUMERO.format(0) : `${v > 0 ? "+" : "−"}${NUMERO.format(Math.abs(v))}`);

/** «entre −0,4 y 0,5» o «sin rango validado». */
export function textoRango(c: Pick<CifraAnio, "lo" | "hi" | "sinRango">): string {
  if (c.sinRango || c.lo === null || c.hi === null) return RANGO_SIN_VALIDAR;
  const f = (v: number) => (Math.abs(v) < 0.05 ? NUMERO.format(0) : v < 0 ? `-${NUMERO.format(-v)}` : NUMERO.format(v));
  return `entre ${f(c.lo)} y ${f(c.hi)}`;
}
