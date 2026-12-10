// Lógica pura de la «radiografía» de DAI Quantum: escalas, barras, etiquetas y diferencias de la cohorte normalizada. Sin React ni DOM.
import type { FilaRadiografia, ResultadoRadiografia } from "./quantum";
import { formatoCifra, formatoDiferencia } from "./quantum";
import { PALETA } from "./paleta";
import { QUANTUM_TEXTOS } from "./quantumTextos";

const TX = QUANTUM_TEXTOS.radiografia;

/** Orden fijo de los desenlaces de salida (el mismo del backend); «sigue» es el complemento. */
export const DESENLACES = ["egreso", "cambio_programa", "eliminacion", "dejo_ucn"] as const;
export type Desenlace = (typeof DESENLACES)[number];
export const COLOR_DESENLACE: Record<Desenlace, string> = {
  egreso: PALETA.serie3,
  cambio_programa: PALETA.azulClaro,
  eliminacion: PALETA.adverso,
  dejo_ucn: PALETA.tierraClara,
};

/** Medidas del dibujo en unidades del `viewBox`. */
export const DISENO = { colAncho: 34, margenIzq: 48, margenDer: 10, margenSup: 28, altoArriba: 110, altoEtiquetas: 32, altoAbajo: 54, margenInf: 26 } as const;

/**
 * Dónde van los títulos de los ejes: «arriba» sobre la marca máxima y «abajo» en el margen inferior, bajo la marca más baja. Ninguno comparte fila con las marcas
 * ni con los números de semestre. `x` es el borde izquierdo del texto.
 */
export function ubicacionEjes(g: Pick<Geometria, "alto">): { arriba: { x: number; y: number }; abajo: { x: number; y: number } } {
  return { arriba: { x: 4, y: 12 }, abajo: { x: 4, y: g.alto - 6 } };
}

// ---- Leyenda compacta (a lo más dos filas) ----
export interface ItemLeyenda { id: string; texto: string; muestra: "relleno" | "base" | "banda" | "franja" | "marca"; color?: string }

/** Fila 1: quienes siguen y los cuatro desenlaces; fila 2: base, rango, semestre de palanca y —solo si hay semestres con pocos casos— su marca. */
export function leyendaMotor(hayPocos: boolean): ItemLeyenda[][] {
  const L = TX.leyenda;
  return [
    [{ id: "siguen", texto: L.siguen, muestra: "relleno", color: PALETA.azul }, ...DESENLACES.map((d): ItemLeyenda => ({ id: d, texto: etiquetaDesenlace(d), muestra: "relleno", color: COLOR_DESENLACE[d] }))],
    [
      { id: "base", texto: L.base, muestra: "base" }, { id: "banda", texto: L.bandaCorta, muestra: "banda" }, { id: "palanca", texto: L.palanca, muestra: "franja", color: PALETA.alertaBaja },
      ...(hayPocos ? [{ id: "pocos", texto: L.pocos, muestra: "marca" as const }] : []),
    ],
  ];
}
export const FRACCION_BARRA = 0.64;

/** Máximo «redondo» (1, 2, 5 o 10 por una potencia de 10) que cubre `v`; 1 si `v` no es positivo. */
export function maximoRedondo(v: number): number {
  if (!Number.isFinite(v) || v <= 0) return 1;
  const potencia = 10 ** Math.floor(Math.log10(v));
  const m = v / potencia;
  const paso = m <= 1 + 1e-9 ? 1 : m <= 2 ? 2 : m <= 5 ? 5 : 10;
  return paso * potencia;
}

/** Función valor → largo en píxeles para un dominio `[0, maximo]` dibujado en `alto` píxeles. */
export function escalaLineal(maximo: number, alto: number): (v: number) => number {
  return (v) => (maximo > 0 && Number.isFinite(v) ? (Math.min(Math.max(v, 0), maximo) / maximo) * alto : 0);
}

export interface Segmento { desenlace: Desenlace; valor: number; y: number; alto: number }

/** Apila los desenlaces desde `origen` (hacia abajo con `sentido` = 1, hacia arriba con −1); un valor sin largo no deja segmento. */
export function apilar(valores: readonly number[], escala: (v: number) => number, origen: number, sentido: 1 | -1 = 1): Segmento[] {
  const salida: Segmento[] = [];
  let acumulado = 0;
  DESENLACES.forEach((desenlace, i) => {
    const valor = valores[i] ?? 0;
    const alto = escala(valor);
    if (alto <= 0) return;
    salida.push({ desenlace, valor, alto, y: sentido === 1 ? origen + acumulado : origen - acumulado - alto });
    acumulado += alto;
  });
  return salida;
}

const suma = (xs: readonly number[]): number => xs.reduce((a, b) => a + b, 0);

export interface ColumnaDibujo {
  semestre: number;
  /** Borde izquierdo de la columna, centro y borde izquierdo de la barra. */
  x: number;
  centro: number;
  xBarra: number;
  anchoBarra: number;
  /** Barras de arriba: escenario relleno, base punteada y bigote 5–95 % (coordenadas `y` del lienzo). */
  arriba: { yEscenario: number; altoEscenario: number; yBase: number; altoBase: number; yP5: number; yP95: number };
  /** Salidas apiladas del escenario y contorno de la base (abajo). */
  abajo: { escenario: Segmento[]; yBase: number; altoBase: number };
  accion: boolean;
  pocos: boolean;
  saturada: boolean;
  palancas: string[];
}
export interface Marca { valor: number; y: number }
export interface Geometria {
  ancho: number;
  alto: number;
  ejeArriba: number;
  inicioAbajo: number;
  maxArriba: number;
  maxAbajo: number;
  marcasArriba: Marca[];
  marcasAbajo: Marca[];
  columnas: ColumnaDibujo[];
}

/** Ancho de columna que llena `ancho` px con `n` semestres, entre 18 y 48 (sin medir todavía —`ancho` 0— se usa el ancho de diseño). */
export function anchoColumna(ancho: number, n: number): number {
  if (!(ancho > 0) || n <= 0) return DISENO.colAncho;
  return Math.min(48, Math.max(18, (ancho - DISENO.margenIzq - DISENO.margenDer) / n));
}

/** Posiciones de todo lo que se dibuja; una columna por semestre `j`. Arriba y abajo tienen escalas distintas (las salidas son pocas frente a quienes siguen). */
export function geometria(rad: Pick<ResultadoRadiografia, "filas">, colAncho: number = DISENO.colAncho): Geometria {
  const d = { ...DISENO, colAncho };
  const filas = rad.filas;
  const maxArriba = maximoRedondo(Math.max(0, ...filas.flatMap((f) => [f.siguen_base, f.siguen_escenario, f.siguen_p95])));
  const maxAbajo = maximoRedondo(Math.max(0, ...filas.flatMap((f) => [suma(f.salidas_base), suma(f.salidas_escenario)])));
  const arriba = escalaLineal(maxArriba, d.altoArriba);
  const abajo = escalaLineal(maxAbajo, d.altoAbajo);
  const ejeArriba = d.margenSup + d.altoArriba;
  const inicioAbajo = ejeArriba + d.altoEtiquetas;
  const anchoBarra = d.colAncho * FRACCION_BARRA;
  const columnas = filas.map((f, i): ColumnaDibujo => {
    const x = d.margenIzq + i * d.colAncho;
    const altoEsc = arriba(f.siguen_escenario);
    const altoBase = arriba(f.siguen_base);
    return {
      semestre: f.semestre, x, centro: x + d.colAncho / 2, xBarra: x + (d.colAncho - anchoBarra) / 2, anchoBarra,
      arriba: { yEscenario: ejeArriba - altoEsc, altoEscenario: altoEsc, yBase: ejeArriba - altoBase, altoBase, yP5: ejeArriba - arriba(f.siguen_p5), yP95: ejeArriba - arriba(f.siguen_p95) },
      abajo: { escenario: apilar(f.salidas_escenario, abajo, inicioAbajo), yBase: inicioAbajo, altoBase: abajo(suma(f.salidas_base)) },
      accion: f.palancas.length > 0, pocos: f.pocos_casos, saturada: f.saturada, palancas: f.palancas,
    };
  });
  return {
    ancho: d.margenIzq + filas.length * d.colAncho + d.margenDer,
    alto: inicioAbajo + d.altoAbajo + d.margenInf,
    ejeArriba, inicioAbajo, maxArriba, maxAbajo,
    marcasArriba: [0, maxArriba / 2, maxArriba].map((valor) => ({ valor, y: ejeArriba - arriba(valor) })),
    marcasAbajo: [0, maxAbajo / 2, maxAbajo].map((valor) => ({ valor, y: inicioAbajo + abajo(valor) })),
    columnas,
  };
}

// ---- Etiquetas ----
export const etiquetaDesenlace = (d: Desenlace): string => TX.desenlaces[d];
export const etiquetaPalanca = (tipo: string): string => (TX.palancas as Record<string, string>)[tipo] ?? tipo;
export const listaPalancas = (palancas: readonly string[]): string => (palancas.length ? palancas.map(etiquetaPalanca).join(", ") : TX.sinPalanca);

/** «35,2 %»: una tasa (0–1) en porcentaje, sin ceros decimales sobrantes. */
export const porcentaje = (tasa: number): string => `${formatoCifra(tasa * 100)} %`;

/** «Tasas reales de la versión de datos X; cohorte normalizada de 100 ingresos; año de referencia Y». */
export function textoPie(version: string, rad: Pick<ResultadoRadiografia, "anio_referencia">): string {
  return TX.pie.replace("{version}", version).replace("{anio}", String(rad.anio_referencia));
}

/** Textos de los avisos que trae la radiografía; los que no se conocen se omiten. */
export function textosAvisos(avisos: readonly string[]): string[] {
  const conocidos = TX.avisos as Record<string, string>;
  return avisos.filter((a) => a in conocidos).map((a) => conocidos[a]);
}

/** Texto alternativo corto del gráfico. */
export function textoAria(rad: Pick<ResultadoRadiografia, "filas">): string {
  return TX.aria.replace("{j}", String(rad.filas.length));
}

// ---- Totales ----
export interface TarjetaTotal { id: string; etiqueta: string; base: string; escenario: string; diferencia: string }
const TOTALES = ["egresan", "salen_ucn", "cambian_programa", "semestres_matriculados"] as const;

/** Las cuatro cifras de la cohorte: base → escenario y la diferencia con signo (y porcentaje si la base no es cero). */
export function tarjetasTotales(rad: Pick<ResultadoRadiografia, "totales">): TarjetaTotal[] {
  return TOTALES.map((id) => {
    const { base, escenario } = rad.totales[id];
    const dif = escenario - base;
    return { id, etiqueta: TX.metricas[id], base: formatoCifra(base), escenario: formatoCifra(escenario), diferencia: formatoDiferencia(dif, base === 0 ? null : (dif / base) * 100) };
  });
}

// ---- Tablas (alternativa accesible: los mismos números del dibujo) ----
export interface TablaTexto { columnas: string[]; filas: string[][] }
const flecha = (a: number, b: number): string => `${formatoCifra(a)} ${TX.flecha} ${formatoCifra(b)}`;
const flechaTasa = (a: number, b: number): string => `${porcentaje(a)} ${TX.flecha} ${porcentaje(b)}`;
const nRiesgo = (f: FilaRadiografia): string => (f.n_riesgo === null ? "—" : f.pocos_casos ? `${formatoCifra(f.n_riesgo)} (${TX.pocosMarca})` : formatoCifra(f.n_riesgo));

/** Personas de la cohorte por semestre: en riesgo en el histórico, quienes siguen (base → escenario), su rango y las salidas de cada desenlace. */
export function tablaPersonas(rad: Pick<ResultadoRadiografia, "filas">): TablaTexto {
  const C = TX.columnas;
  return {
    columnas: [C.semestre, C.enRiesgo, C.siguen, C.rango, ...DESENLACES.map(etiquetaDesenlace), C.palancas],
    filas: rad.filas.map((f) => [
      String(f.semestre), nRiesgo(f), flecha(f.siguen_base, f.siguen_escenario), `${formatoCifra(f.siguen_p5)} a ${formatoCifra(f.siguen_p95)}`,
      ...DESENLACES.map((_, i) => flecha(f.salidas_base[i] ?? 0, f.salidas_escenario[i] ?? 0)), listaPalancas(f.palancas),
    ]),
  };
}

/** Tasas condicionales por semestre (base → escenario) de los cuatro desenlaces y la de quienes siguen (el complemento). */
export function tablaTasas(rad: Pick<ResultadoRadiografia, "filas">): TablaTexto {
  const sigue = (t: readonly number[]): number => Math.max(0, 1 - suma(t));
  return {
    columnas: [TX.columnas.semestre, ...DESENLACES.map(etiquetaDesenlace), TX.columnas.sigue],
    filas: rad.filas.map((f) => [
      String(f.semestre), ...DESENLACES.map((_, i) => flechaTasa(f.tasas_base[i] ?? 0, f.tasas_escenario[i] ?? 0)),
      flechaTasa(sigue(f.tasas_base), sigue(f.tasas_escenario)),
    ]),
  };
}

/** Frase de quienes quedan matriculados después del último semestre, o `null` si no queda nadie en ninguno de los dos casos. */
export function textoCola(rad: Pick<ResultadoRadiografia, "restan_base" | "restan_escenario">): string | null {
  if (rad.restan_base < 0.05 && rad.restan_escenario < 0.05) return null;
  return TX.colas.replace("{base}", formatoCifra(rad.restan_base)).replace("{escenario}", formatoCifra(rad.restan_escenario));
}

// ---- Línea compacta de cifras (en lugar de cuatro tarjetas) ----
export interface ItemLinea { id: string; etiqueta: string; base: string; escenario: string; /** Diferencia con signo; `null` cuando es 0. */ diferencia: string | null; signo: -1 | 0 | 1; ayuda?: string }

/** Signo de una diferencia ya formateada («+12 M$ (+3,1 %)», «−2», «0 M$»): el primer carácter; sin signo es 0. */
export function signoDiferencia(texto: string): -1 | 0 | 1 {
  return texto.startsWith("+") ? 1 : texto.startsWith("−") || texto.startsWith("-") ? -1 : 0;
}

/** Las cifras de una radiografía como una sola línea: «Egresan 49,7 → 49,7 · …», con la diferencia solo donde la hay. */
export function lineaCifras(tarjetas: readonly { id: string; etiqueta: string; base: string; escenario: string; diferencia: string; detalle?: string }[]): ItemLinea[] {
  return tarjetas.map((t) => {
    const signo = signoDiferencia(t.diferencia);
    return { id: t.id, etiqueta: t.etiqueta, base: t.base, escenario: t.escenario, diferencia: signo === 0 ? null : t.diferencia, signo, ...(t.detalle ? { ayuda: t.detalle } : {}) };
  });
}

/** Los totales de la cohorte (los de la línea de cifras) en una tabla: medida, base, escenario y diferencia. */
export function tablaTotales(rad: Pick<ResultadoRadiografia, "totales">): TablaTexto {
  const C = TX.columnasTotales;
  return { columnas: [C.medida, C.base, C.escenario, C.diferencia], filas: tarjetasTotales(rad).map((t) => [t.etiqueta, t.base, t.escenario, t.diferencia]) };
}
