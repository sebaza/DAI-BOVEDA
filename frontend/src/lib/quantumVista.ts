// Lógica pura de la vista de DAI Quantum: línea de tiempo, reparto de avisos y filas de las tablas de datos. Sin React ni DOM.
import type { EscenarioGuardado, PuntoHistorico, PuntoOficial, ResultadoEjecucion, Serie } from "./quantum";
import { formatoCifra, formatoDiferencia } from "./quantum";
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

/** Una fila por año (histórico y proyectado): lo mismo que dibuja el gráfico, en texto, con la cifra oficial (SIES) junto al histórico. */
export function filasTablaMatricula(historico: readonly PuntoHistorico[], r: ResultadoEjecucion, oficial: readonly PuntoOficial[] = []): string[][] {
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
    if (i < 0) return [String(anio), historicoTxt, oficialTxt, T, T, T, T];
    const e = r.escenario.matricula_activa[i];
    const d = r.diferencia.matricula_activa[i];
    return [String(anio), historicoTxt, oficialTxt, formatoCifra(r.base.matricula_activa[i].esperado), formatoCifra(e.esperado), `${formatoCifra(e.p5)} a ${formatoCifra(e.p95)}`, firmado(d.esperado)];
  });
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
