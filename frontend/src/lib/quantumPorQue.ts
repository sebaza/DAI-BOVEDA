// Lógica pura de «Por qué cambia» (D150): con las cifras de la propia corrida (el aporte de cada tipo de variable por separado, `contribuciones`, y la
// diferencia total escenario − base) arma la frase principal, la tabla de aportes y los pasos de cada variable. Solo usa el resultado `r` (nunca los controles,
// que pueden ir adelante mientras se recalcula) y no imprime el valor de la variable. Sin React ni DOM.
import type { ContribucionVariable, ResultadoEjecucion, TipoPalanca } from "./quantum";
import { PALANCAS_DE_ESTADO, formatoCifra, formatoDiferencia, formatoPorcentajeFirmado } from "./quantum";
import { QUANTUM_TEXTOS } from "./quantumTextos";

const TX = QUANTUM_TEXTOS.porQue;
const NOMBRES = QUANTUM_TEXTOS.palancas.nombres as Record<string, string>;
const suma = (xs: readonly number[]): number => xs.reduce((a, b) => a + b, 0);

type Unidad = keyof typeof TX.unidades;
const esDelEstado = (tipo: string): boolean => PALANCAS_DE_ESTADO.includes(tipo as TipoPalanca);

// ---- Redondeo y formato ----
/** Personas: se redondean a enteros. */
const personas = (n: number): number => Math.round(n);
/** Millones de pesos con una decimal; desde 10.000 M$ sin decimal (como las tarjetas del resumen). */
const millones = (pesos: number): number => { const m = pesos / 1e6; return Math.abs(m) >= 10_000 ? Math.round(m) : Math.round(m * 10) / 10; };
const esCeroPersonas = (n: number): boolean => personas(n) === 0;
const esCeroDinero = (pesos: number): boolean => millones(pesos) === 0;

/** «1.290», «1» (sin signo). */
const entero = (n: number): string => formatoCifra(Math.abs(personas(n)));
/** «+1.290» / «−3» / «0». */
const enteroFirmado = (n: number): string => formatoDiferencia(personas(n), null);
/** «+45,2 M$» / «−3 M$». */
const dineroFirmado = (pesos: number): string => `${formatoDiferencia(millones(pesos), null)} M$`;
/** «sube 45,2 M$» / «baja 3 M$», para las frases. */
const dineroMovido = (pesos: number): string => `${pesos > 0 ? TX.palabras.sube : TX.palabras.baja} ${formatoCifra(Math.abs(millones(pesos)))} M$`;
/** «1 estudiante más» / «1.290 estudiantes menos»; `null` si redondea a cero. */
function masMenos(n: number, unidad: Unidad): string | null {
  const p = personas(n);
  if (p === 0) return null;
  const [uno, varios] = TX.unidades[unidad];
  return `${formatoCifra(Math.abs(p))} ${Math.abs(p) === 1 ? uno : varios} ${p > 0 ? TX.palabras.mas : TX.palabras.menos}`;
}
/** «+120 ingresos» / «−1 egreso» / «0 egresos»: cifra firmada con su sustantivo. */
function firmado(n: number, unidad: Unidad): string {
  const p = personas(n);
  const [uno, varios] = TX.unidades[unidad];
  return `${formatoDiferencia(p, null)} ${Math.abs(p) === 1 ? uno : varios}`;
}
const poner = (t: string, v: Record<string, string>): string => Object.entries(v).reduce((a, [k, x]) => a.split(`{${k}}`).join(x), t);

// ---- Cifras de una corrida ----
interface Contexto {
  /** Índice del último año y del primero proyectado (el año de corte no se acumula, como en las tarjetas). */
  u: number;
  desde: number;
  anio: number;
  primero: number;
  conIngreso: boolean;
  conMargen: boolean;
  /** D151: hay salud de la UCN y alguna variable del Estado (AFD o FBD) entre los aportes: solo entonces el resultado de la UCN entra en las frases. */
  conEstado: boolean;
}
type EntradaContexto = Pick<ResultadoEjecucion, "anios" | "finanzas" | "salud" | "contribuciones">;
function contexto(r: EntradaContexto): Contexto {
  const u = r.anios.length - 1;
  const desde = r.anios.length > 1 ? 1 : 0;
  return { u, desde, anio: r.anios[u], primero: r.anios[desde], conIngreso: !!r.finanzas, conMargen: !!r.finanzas?.margen, conEstado: !!r.salud?.referencias.length && !!r.contribuciones?.some((k) => esDelEstado(k.tipo)) };
}

/** Cambio de cada cifra entre el escenario y la base, tal como lo muestran las tarjetas: matrícula e ingreso del último año, flujos acumulados. */
export interface Totales { matricula: number; egresos: number; titulados: number | null; ingreso: number | null; margen: number | null; resultado: number | null }
export function totales(r: Pick<ResultadoEjecucion, "anios" | "base" | "escenario" | "finanzas"> & Partial<Pick<ResultadoEjecucion, "salud" | "contribuciones">>): Totales {
  const c = contexto(r);
  const acum = (bandas: readonly { esperado: number }[]) => suma(bandas.slice(c.desde).map((b) => b.esperado));
  const f = r.finanzas;
  // El resultado de toda la UCN, con el último año de referencia (el mismo de `contribuciones[].resultado`).
  const ref = r.salud?.referencias[r.salud.referencias.length - 1];
  return {
    matricula: r.escenario.matricula_activa[c.u].esperado - r.base.matricula_activa[c.u].esperado,
    egresos: acum(r.escenario.egresos) - acum(r.base.egresos),
    titulados: r.base.titulados && r.escenario.titulados ? acum(r.escenario.titulados) - acum(r.base.titulados) : null,
    ingreso: f ? f.ingreso_escenario[c.u].esperado - f.ingreso_base[c.u].esperado : null,
    margen: f?.margen ? f.margen.margen_escenario[c.u].esperado - f.margen.margen_base[c.u].esperado : null,
    resultado: ref ? ref.escenario.resultado[c.u] - ref.base.resultado[c.u] : null,
  };
}

/** Las mismas cifras para el aporte de una variable. */
function cifrasDe(k: ContribucionVariable, c: Contexto) {
  const acum = (xs: readonly number[]) => suma(xs.slice(c.desde));
  return {
    matricula: k.matricula[c.u], egresos: acum(k.egresos), titulados: k.titulados ? acum(k.titulados) : null, ingresos: acum(k.ingresos), salidas: acum(k.salidas),
    ingreso: k.ingreso ? k.ingreso[c.u] : null, noPercibido: k.no_percibido ? k.no_percibido[c.u] : null, margen: k.margen ? k.margen[c.u] : null,
    resultado: k.resultado ? k.resultado[c.u] : null,
  };
}

/** El resultado de la UCN cambia de forma visible y cuenta en las frases (solo con variables del Estado entre los aportes: el resto se lee en la vista). */
const cambiaResultado = (t: Totales, c: Contexto): boolean => c.conEstado && t.resultado !== null && !esCeroDinero(t.resultado);

/** Hay alguna diferencia visible (en personas o en M$) entre el escenario y la base. */
const hayCambio = (t: Totales, c: Contexto): boolean =>
  !esCeroPersonas(t.matricula) || !esCeroPersonas(t.egresos) || (t.titulados !== null && !esCeroPersonas(t.titulados)) || (t.ingreso !== null && !esCeroDinero(t.ingreso)) || (t.margen !== null && !esCeroDinero(t.margen)) || cambiaResultado(t, c);

/** La variable no mueve nada en este alcance: ninguna serie pasa de 0 en ningún año (ni en personas ni en M$). AFD y FBD mueven el resultado de toda la UCN, que cuenta. */
function sinEfecto(k: ContribucionVariable): boolean {
  const gente = [k.matricula, k.ingresos, k.egresos, k.salidas, ...(k.titulados ? [k.titulados] : [])];
  const dinero = [...(k.ingreso ? [k.ingreso] : []), ...(k.no_percibido ? [k.no_percibido] : []), ...(k.margen ? [k.margen] : []), ...(k.resultado && esDelEstado(k.tipo) ? [k.resultado] : [])];
  return gente.every((xs) => xs.every(esCeroPersonas)) && dinero.every((xs) => xs.every(esCeroDinero));
}

// ---- Frase principal ----
/** «En 2036 habría 1.290 estudiantes más que en la base (+10,0 %).»; si la matrícula no cambia, dice qué otra cifra cambia (ingreso, margen, titulados). `null` sin diferencias. */
export function frasePrincipal(r: Pick<ResultadoEjecucion, "anios" | "base" | "escenario" | "finanzas"> & Partial<Pick<ResultadoEjecucion, "salud" | "contribuciones">>): string | null {
  const c = contexto(r);
  const t = totales(r);
  const L = TX.lider;
  const base = r.base.matricula_activa[c.u].esperado;
  const cifra = masMenos(t.matricula, "estudiante");
  if (cifra) {
    return base === 0 ? poner(L.estudiantesSinPct, { anio: String(c.anio), cifra }) : poner(L.estudiantes, { anio: String(c.anio), cifra, pct: formatoPorcentajeFirmado((t.matricula / base) * 100) });
  }
  if (!hayCambio(t, c)) return null;
  const partes: string[] = [];
  const verbo = (x: number) => (x > 0 ? TX.palabras.sube : TX.palabras.baja);
  if (t.ingreso !== null && !esCeroDinero(t.ingreso)) partes.push(poner(L.ingreso, { verbo: verbo(t.ingreso), monto: `${formatoCifra(Math.abs(millones(t.ingreso)))} M$` }));
  if (t.margen !== null && !esCeroDinero(t.margen)) partes.push(poner(L.margen, { verbo: verbo(t.margen), monto: `${formatoCifra(Math.abs(millones(t.margen)))} M$` }));
  if (cambiaResultado(t, c)) partes.push(poner(L.resultado, { verbo: verbo(t.resultado as number), monto: `${formatoCifra(Math.abs(millones(t.resultado as number)))} M$` }));
  if (partes.length > 0) return poner(L.conDinero, { anio: String(c.anio), partes: partes.join(L.y) });
  const titulos = t.titulados === null ? null : masMenos(t.titulados, "titulado");
  if (titulos) return poner(L.conTitulos, { anio: String(c.anio), desde: String(c.primero), hasta: String(c.anio), cifra: titulos });
  return poner(L.sinMatricula, { anio: String(c.anio) });
}

// ---- Tabla de aportes ----
export type ColumnaPorQue = "matricula" | "egresos" | "ingreso" | "margen" | "resultado";
export interface FilaAporte { clave: string; tipo: "variable" | "combinacion" | "total"; etiqueta: string; celdas: string[] }
export interface TablaAportes { columnas: { id: ColumnaPorQue; texto: string }[]; filas: FilaAporte[]; hayCombinacion: boolean }

/** Tabla «Cuánto aporta cada variable por separado»; `null` con menos de dos tipos de variable. La fila «Total» es la de las tarjetas (escenario − base); «Efecto de combinarlas» es el total menos la suma de las partes y solo aparece si alguna celda no redondea a cero. */
export function tablaAportes(r: ResultadoEjecucion): TablaAportes | null {
  const ks = r.contribuciones ?? [];
  if (ks.length < 2) return null;
  const c = contexto(r);
  const t = totales(r);
  const partes = ks.map((k) => ({ k, f: cifrasDe(k, c) }));
  const A = TX.tabla;
  type Def = { id: ColumnaPorQue; texto: string; dinero: boolean; valor: (f: ReturnType<typeof cifrasDe>) => number; total: number };
  const defs: Def[] = [
    { id: "matricula", texto: poner(A.matricula, { anio: String(c.anio) }), dinero: false, valor: (f) => f.matricula, total: t.matricula },
    { id: "egresos", texto: A.egresos, dinero: false, valor: (f) => f.egresos, total: t.egresos },
  ];
  if (c.conIngreso && t.ingreso !== null && partes.every((p) => p.f.ingreso !== null)) defs.push({ id: "ingreso", texto: poner(A.ingreso, { anio: String(c.anio) }), dinero: true, valor: (f) => f.ingreso ?? 0, total: t.ingreso });
  if (c.conMargen && t.margen !== null && partes.every((p) => p.f.margen !== null)) defs.push({ id: "margen", texto: poner(A.margen, { anio: String(c.anio) }), dinero: true, valor: (f) => f.margen ?? 0, total: t.margen });
  // D151: el resultado de toda la UCN (con el último año de referencia) cuando todos los aportes lo traen.
  if (t.resultado !== null && partes.every((p) => p.f.resultado !== null)) defs.push({ id: "resultado", texto: poner(A.resultado, { anio: String(c.anio) }), dinero: true, valor: (f) => f.resultado ?? 0, total: t.resultado });
  const texto = (d: Def, v: number) => (d.dinero ? dineroFirmado(v) : enteroFirmado(v));
  const combinado = defs.map((d) => d.total - suma(partes.map((p) => d.valor(p.f))));
  const hayCombinacion = defs.some((d, i) => (d.dinero ? !esCeroDinero(combinado[i]) : !esCeroPersonas(combinado[i])));
  const filas: FilaAporte[] = partes.map((p) => ({ clave: p.k.tipo, tipo: "variable", etiqueta: NOMBRES[p.k.tipo] ?? p.k.tipo, celdas: defs.map((d) => texto(d, d.valor(p.f))) }));
  if (hayCombinacion) filas.push({ clave: "combinacion", tipo: "combinacion", etiqueta: A.combinar, celdas: defs.map((d, i) => texto(d, combinado[i])) });
  filas.push({ clave: "total", tipo: "total", etiqueta: A.total, celdas: defs.map((d) => texto(d, d.total)) });
  return { columnas: defs.map((d) => ({ id: d.id, texto: d.texto })), filas, hayCombinacion };
}

// ---- Bloques por variable ----
export interface BloqueVariable { tipo: string; nombre: string; efecto: string; sinEfecto: boolean; pasos: string[]; supone: string }

const GRUPO_SUPONE: Record<string, keyof typeof TX.supone> = {
  matricula_nueva: "matricula_nueva", vacantes: "vacantes", retencion_primer_anio: "tasas", salida_posterior: "tasas", egreso_oportuno: "tasas", titulacion: "titulacion",
  arancel: "arancel", cobertura_gratuidad: "cobertura_gratuidad", becas_propias: "becas_propias", planta_academica: "costo", honorarios_hora: "costo", afd: "estado", fbd: "estado",
};

/** Efecto corto de una variable, para su título: «+1.290 estudiantes en 2036 · +45,2 M$ de ingreso». */
function efectoCorto(f: ReturnType<typeof cifrasDe>, c: Contexto, tipo: string): string {
  const B = TX.bloque;
  const partes: string[] = [];
  if (!esCeroPersonas(f.matricula)) partes.push(poner(B.estudiantes, { cifra: firmado(f.matricula, "estudiante"), anio: String(c.anio) }));
  else if (f.titulados !== null && !esCeroPersonas(f.titulados)) partes.push(poner(B.titulados, { cifra: enteroFirmado(f.titulados) }));
  else if (!esCeroPersonas(f.egresos)) partes.push(firmado(f.egresos, "egreso"));
  if (f.ingreso !== null && !esCeroDinero(f.ingreso)) partes.push(poner(B.ingreso, { cifra: dineroFirmado(f.ingreso) }));
  else if (f.margen !== null && !esCeroDinero(f.margen)) partes.push(poner(B.margen, { cifra: dineroFirmado(f.margen) }));
  if (esDelEstado(tipo) && f.resultado !== null && !esCeroDinero(f.resultado)) partes.push(poner(B.resultado, { cifra: dineroFirmado(f.resultado) }));
  return partes.length > 0 ? partes.join(B.efectoSep) : poner(B.minimo, { anio: String(c.anio) });
}

/** Paso final de las variables de dinero que no mueven la matrícula: lo que hacen al resultado de toda la UCN (con el último año de referencia); `null` sin salud. */
function pasoResultado(f: ReturnType<typeof cifrasDe>, c: Contexto): string | null {
  if (f.resultado === null || esCeroDinero(f.resultado)) return null;
  return poner(TX.pasos.resultadoUcn, { hasta: String(c.anio), resultado: dineroMovido(f.resultado) });
}

/** El año del primer efecto de la matrícula (el primero proyectado en que redondea a algo) y su cifra. */
function primerEfecto(k: ContribucionVariable, c: Contexto, anios: readonly number[]): { anio: number; valor: number } | null {
  for (let i = c.desde; i <= c.u; i++) if (!esCeroPersonas(k.matricula[i])) return { anio: anios[i], valor: k.matricula[i] };
  return null;
}

/** «120 estudiantes más en 2027 y 1.290 estudiantes más en 2036» (la matrícula se acumula) o, si hay un solo año con efecto, «en 2036 hay 1.290 estudiantes más que en la base». */
function acumulacion(plantilla: "acumula" | "seAcumula", k: ContribucionVariable, c: Contexto, anios: readonly number[]): string | null {
  const ultimo = masMenos(k.matricula[c.u], "estudiante");
  const primero = primerEfecto(k, c, anios);
  if (!ultimo || !primero) return null;
  const P = TX.pasos;
  if (primero.anio !== c.anio && Math.sign(k.matricula[c.u]) === Math.sign(primero.valor) && Math.abs(k.matricula[c.u]) > Math.abs(primero.valor)) {
    return poner(P[plantilla], { primero: masMenos(primero.valor, "estudiante") ?? "", anioPrimero: String(primero.anio), ultimo, hasta: String(c.anio) });
  }
  return poner(plantilla === "acumula" ? P.acumulaUno : P.seAcumulaUno, { ultimo, hasta: String(c.anio) });
}

/** Último paso de las variables que mueven la matrícula: lo que eso hace al ingreso y, con costos, al margen. */
function pasoIngreso(f: ReturnType<typeof cifrasDe>, c: Contexto): string | null {
  if (f.ingreso === null || esCeroDinero(f.ingreso)) return null;
  const P = TX.pasos;
  const margen = f.margen !== null && !esCeroDinero(f.margen) ? poner(P.ingresoMargen, { margen: dineroMovido(f.margen) }) : "";
  return `${poner(P.ingresoMatricula, { hasta: String(c.anio), ingreso: dineroMovido(f.ingreso) })}${margen}.`;
}

function pasosDe(k: ContribucionVariable, c: Contexto, anios: readonly number[]): string[] {
  const P = TX.pasos;
  const f = cifrasDe(k, c);
  const desde = String(c.primero);
  const hasta = String(c.anio);
  const pasos: (string | null)[] = [];
  const sube = personas(f.matricula) !== 0 ? f.matricula > 0 : f.ingresos > 0;
  const ingresos = masMenos(f.ingresos, "persona");
  const flujos = (): string | null => {
    if (esCeroPersonas(f.egresos) && esCeroPersonas(f.salidas)) return null;
    if (sube && f.egresos >= 0 && f.salidas >= 0) {
      const e = esCeroPersonas(f.egresos) ? null : personas(f.egresos) === 1 ? P.egresa : poner(P.egresan, { n: entero(f.egresos) });
      const s = esCeroPersonas(f.salidas) ? null : personas(f.salidas) === 1 ? P.sale : poner(P.salen, { n: entero(f.salidas) });
      return poner(P.noSiguen, { hasta, detalle: [e, s].filter(Boolean).join(TX.lider.y) });
    }
    if (!sube && f.egresos <= 0 && f.salidas <= 0) return poner(P.menosEstudiantes, { egresos: enteroFirmado(f.egresos), salidas: enteroFirmado(f.salidas) });
    return poner(P.cambianFlujos, { egresos: enteroFirmado(f.egresos), salidas: enteroFirmado(f.salidas) });
  };
  switch (k.tipo) {
    case "matricula_nueva":
      pasos.push(ingresos ? poner(P.ingresosCambian, { desde, hasta, cifra: ingresos }) : null, acumulacion("acumula", k, c, anios), flujos(), pasoIngreso(f, c));
      break;
    case "vacantes": {
      const neto = esCeroPersonas(f.ingresos) ? null : firmado(f.ingresos, "ingreso");
      pasos.push(neto ? poner(P.vacantesNeutroCifra, { cifra: neto, desde, hasta }) : P.vacantesNeutro, acumulacion("acumula", k, c, anios), P.vacantesTrayectoria, pasoIngreso(f, c));
      break;
    }
    case "retencion_primer_anio":
    case "salida_posterior": {
      const primera = k.tipo === "retencion_primer_anio";
      const cifra = masMenos(f.salidas, "salida");
      const llega = personas(f.salidas) < 0 && personas(f.egresos) > 0 ? P.llegaAlFinal : personas(f.salidas) > 0 && personas(f.egresos) < 0 ? P.noLlegaAlFinal : null;
      const egresos = masMenos(f.egresos, "egreso");
      pasos.push(
        cifra ? poner(primera ? P.retencion : P.posterior, { desde, hasta, cifra }) : primera ? P.retencionSinCifra : P.posteriorSinCifra, acumulacion("seAcumula", k, c, anios),
        egresos ? (llega ? poner(llega, { egresos }) : poner(P.egresosCambian, { egresos: enteroFirmado(f.egresos), desde, hasta })) : null, pasoIngreso(f, c));
      break;
    }
    case "egreso_oportuno": {
      const cifra = masMenos(f.egresos, "egreso");
      const m = enteroFirmado(f.matricula);
      pasos.push(cifra ? poner(P.oportuno, { cifra, desde, hasta }) : P.oportunoSinCifra,
        esCeroPersonas(f.matricula) ? null : personas(f.egresos) > 0 && f.matricula < 0 ? poner(P.matriculaBaja, { matricula: m }) : personas(f.egresos) < 0 && f.matricula > 0 ? poner(P.matriculaSube, { matricula: m }) : poner(P.matriculaCambia, { hasta, matricula: m }),
        pasoIngreso(f, c) );
      break;
    }
    case "titulacion": {
      const cifra = f.titulados === null ? null : masMenos(f.titulados, "titulado");
      pasos.push(cifra ? poner(P.titulacion, { desde, hasta, cifra }) : P.titulacionSinCifra, P.titulacionNoCambia);
      break;
    }
    case "arancel":
      pasos.push(P.arancel, f.ingreso !== null && !esCeroDinero(f.ingreso) ? poner(P.arancelIngreso, { hasta, ingreso: dineroMovido(f.ingreso) }) : null,
        f.noPercibido !== null && !esCeroDinero(f.noPercibido) ? poner(P.arancelGratuidad, { noPercibido: dineroMovido(f.noPercibido) }) : null, pasoResultado(f, c));
      break;
    case "cobertura_gratuidad":
    case "becas_propias": {
      const ing = f.ingreso !== null && !esCeroDinero(f.ingreso) ? dineroMovido(f.ingreso) : null;
      const np = f.noPercibido !== null && !esCeroDinero(f.noPercibido) ? dineroMovido(f.noPercibido) : null;
      const cobertura = k.tipo === "cobertura_gratuidad";
      pasos.push(cobertura ? P.cobertura : P.becas,
        ing ? poner(np ? (cobertura ? P.coberturaIngreso : P.becasIngreso) : (cobertura ? P.coberturaSoloIngreso : P.becasSoloIngreso), { hasta, ingreso: ing, noPercibido: np ?? "" }) : null);
      break;
    }
    case "planta_academica":
    case "honorarios_hora":
      pasos.push(k.tipo === "planta_academica" ? P.planta : P.honorarios, f.margen !== null && !esCeroDinero(f.margen) ? poner(k.tipo === "planta_academica" ? P.margenPlanta : P.margen, { hasta, margen: dineroMovido(f.margen) }) : null, pasoResultado(f, c));
      break;
    case "afd":
    case "fbd":
      pasos.push(P.estado, f.resultado !== null && !esCeroDinero(f.resultado) ? poner(P.estadoResultado, { hasta, resultado: dineroMovido(f.resultado) }) : null);
      break;
    default:
      break;
  }
  return pasos.filter((p): p is string => !!p);
}

/** Un bloque por tipo de variable, en el orden de la respuesta. Los nombres y las cifras salen solo de `r`. */
export function bloquesPorQue(r: ResultadoEjecucion): BloqueVariable[] {
  const c = contexto(r);
  return (r.contribuciones ?? []).map((k) => {
    const nada = sinEfecto(k);
    return {
      tipo: k.tipo, nombre: NOMBRES[k.tipo] ?? k.tipo, sinEfecto: nada, efecto: nada ? TX.sinEfecto : efectoCorto(cifrasDe(k, c), c, k.tipo),
      pasos: nada ? [] : pasosDe(k, c, r.anios), supone: TX.supone[GRUPO_SUPONE[k.tipo] ?? "tasas"],
    };
  });
}

/** El bloque que va abierto: el de la última variable que movió la persona si está entre los aportes; si no, el primero. */
export function tipoAbierto(tipos: readonly string[], ultima: string | null): string | null {
  if (tipos.length === 0) return null;
  return ultima !== null && tipos.includes(ultima) ? ultima : tipos[0];
}

// ---- Todo junto ----
/**
 * El mismo resultado leído con el año de referencia elegido en «Finanzas» (D152): ese año queda como el último de `salud.referencias` y el aporte de cada variable
 * al resultado de la UCN es el de ese año. Sin año elegido, o si la respuesta no trae los aportes por referencia, queda el más reciente (la nota dice cuál se usó).
 */
export function conReferencia(r: ResultadoEjecucion, referencia: number | null): ResultadoEjecucion {
  const j = r.salud?.referencias.findIndex((x) => x.anio === referencia) ?? -1;
  if (!r.salud || j < 0 || !r.contribuciones?.every((k) => k.resultado_por_referencia?.[j])) return r;
  return {
    ...r, salud: { ...r.salud, referencias: r.salud.referencias.slice(0, j + 1) },
    contribuciones: r.contribuciones.map((k) => ({ ...k, resultado: k.resultado_por_referencia![j] })),
  };
}

export interface PorQue { frase: string | null; sinVariables: boolean; tabla: TablaAportes | null; bloques: BloqueVariable[]; abierto: string | null; notaResultado: string | null }

/**
 * Lo que muestra la sección. Sin aportes (sin variables o una respuesta antigua): solo la frase principal si hay diferencias y, si no, el aviso de que
 * se mueva una variable. Con aportes: frase, tabla (2 o más tipos) y un bloque por tipo.
 */
export function porQue(completo: ResultadoEjecucion, ultima: string | null, referencia: number | null = null): PorQue {
  const r = conReferencia(completo, referencia);
  const frase = frasePrincipal(r);
  const bloques = bloquesPorQue(r);
  if (bloques.length === 0) return { frase, sinVariables: frase === null, tabla: null, bloques, abierto: null, notaResultado: null };
  const minimo = bloques.some((b) => !b.sinEfecto) ? poner(TX.efectoMinimo, { anio: String(contexto(r).anio) }) : TX.sinEfectoTotal;
  const ref = r.salud?.referencias[r.salud.referencias.length - 1];
  const conResultado = !!ref && !!r.contribuciones?.some((k) => k.resultado?.some((v) => !esCeroDinero(v)));
  return { notaResultado: conResultado ? poner(TX.notaResultado, { anio: String(ref.anio) }) : null, frase: frase ?? minimo, sinVariables: false, tabla: tablaAportes(r), bloques, abierto: tipoAbierto(bloques.map((b) => b.tipo), ultima) };
}
