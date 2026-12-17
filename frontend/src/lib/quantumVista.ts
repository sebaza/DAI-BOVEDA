// Lógica pura de la vista de DAI Quantum: línea de tiempo, reparto de avisos y filas de las tablas de datos. Sin React ni DOM.
import type { Alcance, EscenarioGuardado, Flujo, PuntoHistorico, PuntoOficial, ResultadoEjecucion, Serie } from "./quantum";
import { formatoCifra, formatoDiferencia } from "./quantum";
import { NODOS_SANKEY } from "./quantumGraficos";
import { QUANTUM_TEXTOS } from "./quantumTextos";

// ---- Línea de tiempo: solo se mueve entre años ya calculados ----
export const VELOCIDADES = [0.5, 1, 2] as const;
export type Velocidad = (typeof VELOCIDADES)[number];
const PASO_BASE_MS = 1500;
export const intervaloMs = (v: number): number => Math.round(PASO_BASE_MS / v);

/** El mismo año si sigue entre los calculados; si no, el último. `null` sin años. */
export function anioVigente(anios: readonly number[], actual: number | null): number | null {
  if (anios.length === 0) return null;
  return actual !== null && anios.includes(actual) ? actual : anios[anios.length - 1];
}

/** Año contiguo calculado (`paso` ±1); en los extremos se queda donde está. */
export function moverAnio(anios: readonly number[], actual: number, paso: -1 | 1): number {
  const i = anios.indexOf(actual);
  if (i < 0) return anioVigente(anios, null) ?? actual;
  return anios[Math.min(Math.max(i + paso, 0), anios.length - 1)];
}

// ---- Avisos junto a la cifra que califican ----
export interface AvisosRepartidos {
  /** `saturada:<cod>`: califican las palancas. */
  saturadas: string[];
  /** La titulación no se mide: el aviso va junto a la cifra de titulados. */
  titulacionNoMedible: boolean;
  /** El resto va junto al gráfico y al impacto. */
  generales: string[];
}

export function repartirAvisos(r: Pick<ResultadoEjecucion, "avisos" | "aviso_validacion">): AvisosRepartidos {
  const saturadas = r.avisos.filter((a) => a.startsWith("saturada:"));
  const generales = r.avisos.filter((a) => !a.startsWith("saturada:") && a !== "titulacion_no_medible");
  if (r.aviso_validacion && !generales.includes("aviso_validacion")) generales.push("aviso_validacion");
  return { saturadas, titulacionNoMedible: r.avisos.includes("titulacion_no_medible"), generales };
}

// ---- Rango de cada indicador ----
const ORDEN_SERIES: readonly (keyof Serie)[] = ["matricula_activa", "ingresos", "traslados_entrantes", "egresos", "titulados", "cambio_programa", "eliminacion", "dejo_ucn"];

/** Qué significa el rango de cada indicador servido (en orden fijo); omite los que el resultado no describe. */
export function rangosPorSerie(r: Pick<ResultadoEjecucion, "rangos">): { serie: keyof Serie; nombre: string; texto: string }[] {
  return ORDEN_SERIES.flatMap((serie) => {
    const rango = r.rangos[serie];
    return rango ? [{ serie, nombre: QUANTUM_TEXTOS.series[serie], texto: QUANTUM_TEXTOS.rangos[rango] }] : [];
  });
}

// ---- Tabla de datos del gráfico de matrícula ----
const firmado = (n: number): string => formatoDiferencia(n, null);

/** La referencia con crecimiento (D149) cuando viene alineada con los años del resultado; `null` si no (resultados y paquetes antiguos). */
function referenciaAlineada(r: Pick<ResultadoEjecucion, "anios" | "referencia_crecimiento">) {
  const ref = r.referencia_crecimiento;
  return ref && ref.matricula_activa.length === r.anios.length && ref.ingresos.length === r.anios.length ? ref : null;
}

/** Encabezados de la tabla de matrícula: la columna de la referencia con crecimiento solo existe cuando el resultado la trae. */
export function columnasTablaMatricula(r: Pick<ResultadoEjecucion, "anios" | "referencia_crecimiento">): string[] {
  const C = QUANTUM_TEXTOS.resultados.columnas;
  return [C.anio, C.historico, C.oficial, C.base, ...(referenciaAlineada(r) ? [C.conCrecimiento] : []), C.escenario, C.rango, C.diferencia];
}

/** Una fila por año (histórico y proyectado): lo mismo que dibuja el gráfico, en texto, con la cifra oficial (SIES) junto al histórico y, si existe, la referencia con crecimiento (vacía en el año de corte, como en el gráfico). */
export function filasTablaMatricula(historico: readonly PuntoHistorico[], r: ResultadoEjecucion, oficial: readonly PuntoOficial[] = []): string[][] {
  const ref = referenciaAlineada(r);
  const T = QUANTUM_TEXTOS.flujos.sinDato;
  const hist = new Map(historico.map((h) => [h.anio, h.matricula_activa]));
  const sies = new Map(oficial.map((o) => [o.anio, o.matricula_oficial]));
  const anios = [...new Set([...historico.map((h) => h.anio), ...r.anios])].sort((a, b) => a - b);
  return anios.map((anio) => {
    const i = r.anios.indexOf(anio);
    const h = hist.get(anio);
    const o = sies.get(anio);
    const historicoTxt = h == null ? T : formatoCifra(h);
    const oficialTxt = o == null ? T : formatoCifra(o);
    const conCrecimiento = ref ? [i > 0 ? formatoCifra(ref.matricula_activa[i]) : T] : [];
    if (i < 0) return [String(anio), historicoTxt, oficialTxt, T, ...conCrecimiento.map(() => T), T, T, T];
    const e = r.escenario.matricula_activa[i];
    const d = r.diferencia.matricula_activa[i];
    return [String(anio), historicoTxt, oficialTxt, formatoCifra(r.base.matricula_activa[i].esperado), ...conCrecimiento, formatoCifra(e.esperado), `${formatoCifra(e.p5)} a ${formatoCifra(e.p95)}`, firmado(d.esperado)];
  });
}

const entero = (n: number): string => formatoCifra(Math.round(n));

/**
 * Frase bajo el gráfico de matrícula (D149): el último año calculado con la base (ingresos constantes) y con la referencia de crecimiento, armada con los
 * datos del resultado. `null` sin referencia. Es una ilustración: la base no proyecta crecimiento.
 */
export function textoReferenciaCrecimiento(r: Pick<ResultadoEjecucion, "anios" | "base" | "referencia_crecimiento">): string | null {
  const ref = referenciaAlineada(r);
  const i = r.anios.length - 1;
  if (!ref || i < 1 || !r.base.matricula_activa[i]) return null;
  return QUANTUM_TEXTOS.resultados.referenciaCrecimiento
    .replace("{anio}", String(r.anios[i])).replace("{base}", entero(r.base.matricula_activa[i].esperado))
    .replace("{con}", entero(ref.matricula_activa[i])).replace("{pct}", formatoCifra(ref.pct)).replace("{hasta}", String(ref.hasta));
}

/** Qué es la «Base» del gráfico de matrícula, siempre a la vista: cada año ingresan tantos estudiantes nuevos como en el año de corte (el primero calculado). */
export const textoBaseSignifica = (anios: readonly number[]): string => QUANTUM_TEXTOS.resultados.baseSignifica.replace("{corte}", String(anios[0] ?? ""));

// ---- Gráfico de flujos: el centro cuenta a todas las personas que pasan por el año, no solo a quienes siguen activas ----
/** Quienes pasan por el año: los que vienen del año anterior más los ingresos y los traslados entrantes (el nodo central del Sankey). */
export const totalPasanEnElAnio = (f: Pick<Flujo, "previo" | "ingresos" | "traslados_entrantes">): number => f.previo + f.ingresos + f.traslados_entrantes;

export const UNIDAD_ALCANCE = (a: Alcance | undefined): string => {
  const U = QUANTUM_TEXTOS.flujos.unidades;
  if (!a || a.tipo === "ucn") return U.ucn;
  if (a.valores.length === 1) return a.tipo === "carreras" ? U.carrera : U[a.tipo];
  return { sede: U.sedes, facultad: U.facultades, carreras: U.carreras }[a.tipo];
};

/** «14.270 personas pasan por la UCN en 2039. La matrícula activa del otro gráfico es 12.923…»: `null` en un año sin flujos (el de corte) o sin su matrícula. */
export function textoPasanEnElAnio(r: Pick<ResultadoEjecucion, "anios" | "flujos" | "escenario">, anio: number, alcance?: Alcance): string | null {
  const flujo = r.flujos.find((f) => f.anio === anio);
  const activa = r.escenario.matricula_activa[r.anios.indexOf(anio)];
  if (!flujo || !activa) return null;
  return QUANTUM_TEXTOS.flujos.pasanTexto.replace("{pasan}", entero(totalPasanEnElAnio(flujo))).replace("{unidad}", UNIDAD_ALCANCE(alcance))
    .replace("{anio}", String(anio)).replace("{activas}", entero(activa.esperado));
}

/** Tabla de datos del Sankey: el total que pasa por el año, cada flujo y, al final, la matrícula activa (los matriculados del primer semestre). */
export function filasTablaFlujo(f: Flujo, matriculaActiva: number | null): string[][] {
  const N = NODOS_SANKEY;
  const filas: [string, number][] = [
    [N.matricula, totalPasanEnElAnio(f)], [N.previo, f.previo], [N.ingresos, f.ingresos], [N.traslados, f.traslados_entrantes], [N.egresos, f.egresos],
    [N.cambio_programa, f.cambio_programa], [N.eliminacion, f.eliminacion], [N.dejo_ucn, f.dejo_ucn], [N.siguen, f.siguen],
  ];
  return [...filas.map(([nombre, v]) => [nombre, formatoCifra(v)]),
    ...(matriculaActiva === null ? [] : [[QUANTUM_TEXTOS.flujos.filaMatriculaActiva, formatoCifra(matriculaActiva)]])];
}

// ---- Cifra oficial (SIES): total o suma parcial ----
/**
 * Los rombos son una suma parcial (solo las carreras con cifra oficial propia) y no el total. Un punto dice `completo === false`; un paquete anterior
 * no trae la marca: solo en la UCN completa se deduce, cuando suma menos carreras que las del catálogo.
 */
export function oficialIncompleto(oficial: readonly PuntoOficial[], alcance: Alcance | undefined, nCatalogo: number): boolean {
  return oficial.some((o) => (o.completo === undefined ? (alcance?.tipo ?? "ucn") === "ucn" && o.programas < nCatalogo : !o.completo));
}

/** «2026 (solo 2.º semestre)» cuando los flujos del año cubren un solo semestre proyectado: solo el año de corte (los años proyectados suman sus dos semestres). */
export function etiquetaAnio(anio: number, periodos: readonly string[] | undefined): string {
  if (!periodos || periodos.length !== 1) return String(anio);
  const F = QUANTUM_TEXTOS.flujos;
  const semestre = F.semestres[periodos[0].endsWith("10") ? "10" : "20"];
  return F.anioParcial.replace("{anio}", String(anio)).replace("{semestre}", semestre);
}

/** «Acumulado 2027–2036»: del primer año proyectado al último, todos con sus dos semestres (el año de corte no se acumula). */
export function textoAcumulado(anios: readonly number[]): string {
  const ultimo = anios[anios.length - 1];
  return QUANTUM_TEXTOS.resultados.acumulado.replace("{desde}", String(anios[1] ?? anios[0])).replace("{hasta}", String(ultimo));
}

/**
 * Aviso de versión de un escenario guardado: si se ejecuta tal como se guardó (`usaGuardado`) usa su versión anterior; si se está editando, la
 * vista previa usa la vigente pero al guardar (PUT) conserva la suya. `null` si no hay escenario guardado o las versiones coinciden.
 * `enNavegador`: el motor corre en el navegador, que solo tiene la versión vigente de los datos: un escenario guardado con otra se calcula siempre con la vigente.
 */
export function avisoVersionGuardado(g: Pick<EscenarioGuardado, "version_datos"> | null, versionVigente: string, usaGuardado: boolean, enNavegador = false): string | null {
  if (!g || g.version_datos === versionVigente) return null;
  const F = QUANTUM_TEXTOS.filtros;
  if (enNavegador && usaGuardado) return F.versionAnteriorNavegador.split("{guardada}").join(g.version_datos).replace("{vigente}", versionVigente);
  return usaGuardado ? F.versionAnterior.replace("{version}", versionVigente)
    : F.editandoVersionAnterior.split("{guardada}").join(g.version_datos).replace("{vigente}", versionVigente);
}

/**
 * Aviso de motor de un escenario guardado: el escenario conserva la `version_motor` con que se guardó, pero siempre se calcula con el motor
 * vigente (la del resultado). `null` sin escenario guardado, sin resultado o si las versiones coinciden.
 */
export function avisoMotorGuardado(g: Pick<EscenarioGuardado, "version_motor"> | null, r: Pick<ResultadoEjecucion, "version_motor"> | null): string | null {
  if (!g || !r || g.version_motor === r.version_motor) return null;
  return QUANTUM_TEXTOS.filtros.motorAnterior.split("{guardada}").join(g.version_motor).replace("{vigente}", r.version_motor);
}

/** Solo el autor (correo sin distinguir mayúsculas) o un administrador archiva o edita un escenario guardado; sin usuario, nadie. */
export function puedeModificar(g: Pick<EscenarioGuardado, "autor_correo">, usuario: { email: string; is_admin: boolean } | null): boolean {
  if (!usuario) return false;
  return usuario.is_admin || g.autor_correo.trim().toLowerCase() === usuario.email.trim().toLowerCase();
}

/** Frase sobre la proporción de la matrícula en interrupción (en %, del alcance); `null` si no se informa. */
export function textoInterrupcion(pct: number | null): string | null {
  return pct === null ? null : QUANTUM_TEXTOS.resultados.interrupcion.replace("{pct}", pct.toFixed(1).replace(".", ","));
}

/** Cifra firmada con su rango, p. ej. «[+250 … +580]». */
export const rangoFirmado = (p5: number, p95: number): string => `[${firmado(p5)} … ${firmado(p95)}]`;
