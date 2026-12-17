// Lógica pura de la «radiografía» de DAI Quantum: escalas, barras, etiquetas y diferencias de la cohorte (como porcentaje de los ingresos base o a su tamaño real). Sin React ni DOM.
import type { FilaRadiografia, FilaRadiografiaIngresos, RadiografiaIngresos, ResultadoRadiografia } from "./quantum";
import { formatoCifra, formatoDiferencia, formatoDiferenciaMillones } from "./quantum";
import { PALETA } from "./paleta";
import { QUANTUM_TEXTOS } from "./quantumTextos";

const TX = QUANTUM_TEXTOS.radiografia;

// ---- Modo de cohorte: porcentaje de los ingresos base o ingresos reales ----
/**
 * «porcentaje»: cada cantidad de personas es un porcentaje de los ingresos base del año de referencia (la cohorte normalizada de 100 ingresos del servidor se lee 1 a 1: 49,7 es
 * 49,7 %) y cada monto es un porcentaje del arancel facturado de la base (100 %); «reales»: la misma cohorte (los ingresos del año de referencia) a su tamaño proyectado, en M$.
 */
export type ModoCohorte = "porcentaje" | "reales";
export const MODO_COHORTE_INICIAL: ModoCohorte = "reales";

/** Personas: en «reales» sin decimales (miles con punto); en «porcentaje» un porcentaje de los ingresos base («49,7 %»). */
export const cifraPersonas = (n: number, modo: ModoCohorte): string => (modo === "reales" ? formatoCifra(Math.round(n)) : `${formatoCifra(n)} %`);

/** Diferencia de personas con signo: «+5 (+3,1 %)» en «reales» y «+2,5 puntos» (puntos porcentuales) en «porcentaje». */
export function diferenciaPersonas(base: number, escenario: number, modo: ModoCohorte): string {
  const dif = escenario - base;
  return modo === "reales" ? formatoDiferencia(Math.round(dif), base === 0 ? null : (dif / base) * 100) : `${formatoDiferencia(dif, null)} ${TX.pp}`;
}

/** Monto en el modo: «12,5 M$» en «reales»; «12,5 %» (del arancel facturado de la base) en «porcentaje». */
export const cifraMonto = (n: number, modo: ModoCohorte): string => `${formatoCifra(n)} ${modo === "reales" ? "M$" : "%"}`;

/** Una cifra de una tabla de montos: el número solo en «reales» (la unidad va en el título) y con «%» en «porcentaje». */
export const cifraTabla = (n: number, modo: ModoCohorte): string => (modo === "reales" ? formatoCifra(n) : `${formatoCifra(n)} %`);

/** Diferencia de dos montos con signo: «+1,5 M$ (+3,1 %)» en «reales»; «+1,5 puntos» en «porcentaje». */
export function diferenciaMonto(base: number, escenario: number, modo: ModoCohorte): string {
  return modo === "reales" ? formatoDiferenciaMillones(base, escenario) : `${formatoDiferencia(escenario - base, null)} ${TX.pp}`;
}

/** Marca de un eje: el número en «reales» y «50 %» en «porcentaje». */
export const marcaEje = (valor: number, modo: ModoCohorte): string => cifraTabla(valor, modo);

/** «cohorte expresada como porcentaje de los ingresos base del año de referencia» o «cohorte de 3.215 ingresos proyectados para 2031» (en minúscula, para frases). */
export function descripcionCohorte(modo: ModoCohorte, tamano: number, anio: number): string {
  return modo === "reales" ? TX.cohorte.reales.replace("{n}", cifraPersonas(tamano, "reales")).replace("{anio}", String(anio)) : TX.cohorte.porcentaje;
}

const mult = (xs: readonly number[], k: number): number[] => xs.map((x) => x * k);
const multTotal = (t: { base: number; escenario: number }, k: number): { base: number; escenario: number } => ({ base: t.base * k, escenario: t.escenario * k });

function escalarFilaIngresos(f: FilaRadiografiaIngresos, k: number): FilaRadiografiaIngresos {
  return {
    ...f, ingreso_base: mult(f.ingreso_base, k), ingreso_escenario: mult(f.ingreso_escenario, k), no_percibido_base: mult(f.no_percibido_base, k),
    no_percibido_escenario: mult(f.no_percibido_escenario, k), ingreso_p5: f.ingreso_p5 * k, ingreso_p95: f.ingreso_p95 * k, ingreso_escenario_total: f.ingreso_escenario_total * k,
  };
}

function escalarIngresos(r: RadiografiaIngresos, k: number, relativo: boolean): RadiografiaIngresos {
  const t = r.totales;
  const porSemestre = t.ingreso_por_semestre_matriculado;
  return {
    ...r, filas: r.filas.map((f) => escalarFilaIngresos(f, k)),
    totales: {
      ingreso_total: multTotal(t.ingreso_total, k), no_percibido_total: multTotal(t.no_percibido_total, k),
      // M$ por semestre matriculado es un cociente (pesos ÷ personas): no cambia con el tamaño de la cohorte. En «porcentaje» se da relativo a la base (100 %).
      ingreso_por_semestre_matriculado: relativo && porSemestre.base > 0 ? { base: 100, escenario: (porSemestre.escenario / porSemestre.base) * 100 } : { ...porSemestre },
      por_pagador: Object.fromEntries(Object.entries(t.por_pagador).map(([p, v]) => [p, multTotal(v, k)])),
    },
    avisos: [...r.avisos], pagadores_ingreso: [...r.pagadores_ingreso], pagadores_no_percibido: [...r.pagadores_no_percibido],
  };
}

/**
 * La radiografía a la escala del modo. «reales»: todo lo que cuenta personas o pesos (cohortes, quienes siguen y su rango, salidas, totales, quienes restan y los M$ del bloque
 * de ingresos) se multiplica por `ingresos_reales_base / tamano_cohorte_base`. «porcentaje»: las personas se multiplican por `100 / tamano_cohorte_base` (1 con la cohorte
 * normalizada de 100) y los montos por `100 / arancel facturado de la base`, de modo que la base queda en 100 %. Tasas, histórico en riesgo, avisos y cocientes quedan igual.
 * Sin cambio si la cohorte normalizada es 0 o el factor no es un número válido. No modifica la entrada.
 */
export function escalarRadiografia(rad: ResultadoRadiografia, modo: ModoCohorte): ResultadoRadiografia {
  const base = rad.tamano_cohorte_base;
  const usable = base > 0 && (modo === "porcentaje" || (Number.isFinite(rad.ingresos_reales_base) && rad.ingresos_reales_base >= 0));
  const k = !usable ? 1 : modo === "reales" ? rad.ingresos_reales_base / base : 100 / base;
  const t = rad.totales;
  const facturado = rad.ingresos ? rad.ingresos.totales.ingreso_total.base + rad.ingresos.totales.no_percibido_total.base : 0;
  const montoUsable = modo === "porcentaje" && usable && facturado > 0 && Number.isFinite(facturado);
  const kMonto = modo === "porcentaje" ? (montoUsable ? 100 / facturado : 1) : k;
  return {
    ...rad, tamano_cohorte_base: base * k, tamano_cohorte_escenario: rad.tamano_cohorte_escenario * k,
    restan_base: rad.restan_base * k, restan_escenario: rad.restan_escenario * k,
    desenlaces: [...rad.desenlaces], palancas_ingreso: [...rad.palancas_ingreso], avisos: [...rad.avisos],
    filas: rad.filas.map((f) => ({
      ...f, palancas: [...f.palancas], tasas_base: [...f.tasas_base], tasas_escenario: [...f.tasas_escenario],
      siguen_base: f.siguen_base * k, siguen_escenario: f.siguen_escenario * k, siguen_p5: f.siguen_p5 * k, siguen_p95: f.siguen_p95 * k,
      salidas_base: mult(f.salidas_base, k), salidas_escenario: mult(f.salidas_escenario, k),
    })),
    totales: {
      egresan: multTotal(t.egresan, k), salen_ucn: multTotal(t.salen_ucn, k), cambian_programa: multTotal(t.cambian_programa, k),
      semestres_matriculados: multTotal(t.semestres_matriculados, k),
    },
    ingresos: rad.ingresos ? escalarIngresos(rad.ingresos, kMonto, montoUsable) : rad.ingresos,
  };
}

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
export const DISENO = { colAncho: 34, margenIzq: 52, margenDer: 10, margenSup: 28, altoArriba: 100, altoEtiquetas: 50, altoAbajo: 54, margenInf: 26 } as const;

/**
 * Dónde van los textos de los ejes: «arriba» sobre la marca máxima y «abajo» en el margen inferior, bajo la marca más baja (`x` es el borde izquierdo del texto);
 * `semestres` es la fila de los números de semestre y `tituloSemestre` («Semestre desde el ingreso», centrado) va justo debajo, antes del gráfico de abajo.
 * Ninguno comparte fila con las marcas ni con otro texto.
 */
export function ubicacionEjes(g: Pick<Geometria, "alto" | "ejeArriba">): { arriba: { x: number; y: number }; abajo: { x: number; y: number }; semestres: { y: number }; tituloSemestre: { y: number } } {
  return { arriba: { x: 4, y: 12 }, abajo: { x: 4, y: g.alto - 6 }, semestres: { y: g.ejeArriba + 16 }, tituloSemestre: { y: g.ejeArriba + 34 } };
}

/** Título de un eje vertical con su unidad: personas en «reales» y porcentaje en «porcentaje». */
export const tituloEje = (eje: "arriba" | "abajo", modo: ModoCohorte): string => (eje === "arriba" ? TX.ejeArriba : TX.ejeAbajo)[modo];

// ---- Leyenda compacta (a lo más dos filas) ----
export interface ItemLeyenda { id: string; texto: string; muestra: "relleno" | "base" | "banda" | "franja" | "marca"; color?: string }

/** Qué marcas se dibujan de verdad: la leyenda solo nombra las que el lector puede ver. */
export interface MarcasDibujadas { palanca: boolean; rango: boolean; pocos: boolean }

/** Fila 1: quienes siguen y los cuatro desenlaces; fila 2: la base y, solo si se dibujan, el rango, el semestre de una variable y los semestres con pocos casos. */
export function leyendaMotor(m: MarcasDibujadas): ItemLeyenda[][] {
  const L = TX.leyenda;
  return [
    [{ id: "siguen", texto: L.siguen, muestra: "relleno", color: PALETA.azul }, ...DESENLACES.map((d): ItemLeyenda => ({ id: d, texto: etiquetaDesenlace(d), muestra: "relleno", color: COLOR_DESENLACE[d] }))],
    [
      { id: "base", texto: L.base, muestra: "base" },
      ...(m.rango ? [{ id: "banda", texto: L.bandaCorta, muestra: "banda" as const }] : []),
      ...(m.palanca ? [{ id: "palanca", texto: L.palanca, muestra: "franja" as const, color: PALETA.alertaBaja }] : []),
      ...(m.pocos ? [{ id: "pocos", texto: L.pocos, muestra: "marca" as const }] : []),
    ],
  ];
}
export const FRACCION_BARRA = 0.64;

const PASOS_EJE = [1, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10];

/** Máximo «redondo» (1, 1,5, 2, 2,5, 3, 4, 5, 6, 8 o 10 por una potencia de 10) que cubre `v`; 1 si `v` no es positivo. */
export function maximoRedondo(v: number): number {
  if (!Number.isFinite(v) || v <= 0) return 1;
  const potencia = 10 ** Math.floor(Math.log10(v));
  const m = v / potencia;
  // Fine steps so real-size cohorts (thousands) still fill the chart; their halves (the middle tick) stay readable.
  const paso = PASOS_EJE.find((p) => m <= p + 1e-9) ?? 10;
  return Number((paso * potencia).toPrecision(12));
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
  /** El rango 5–95 % tiene ancho y se dibuja. */
  rango: boolean;
  pocos: boolean;
  saturada: boolean;
  palancas: string[];
}
export interface Marca { valor: number; y: number }
export interface Geometria {
  ancho: number;
  /** Ancho de cada columna de semestre. */
  colAncho: number;
  alto: number;
  ejeArriba: number;
  inicioAbajo: number;
  maxArriba: number;
  maxAbajo: number;
  marcasArriba: Marca[];
  marcasAbajo: Marca[];
  columnas: ColumnaDibujo[];
}

/** Ancho de columna que llena `ancho` px con `n` semestres, entre 12 y 48 (sin medir todavía —`ancho` 0— se usa el ancho de diseño). Desde 290 px de dibujo y hasta 18 semestres no hace falta desplazarse. */
export function anchoColumna(ancho: number, n: number): number {
  if (!(ancho > 0) || n <= 0) return DISENO.colAncho;
  return Math.min(48, Math.max(12, (ancho - DISENO.margenIzq - DISENO.margenDer) / n));
}

/** Ancho de columna desde el cual se escriben todos los números de semestre; con columnas más angostas, uno de cada dos (los impares). */
export const COLUMNA_PARA_TODOS = 24;
export const rotuloSemestre = (semestre: number, colAncho: number): boolean => colAncho >= COLUMNA_PARA_TODOS || semestre % 2 === 1;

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
      accion: f.palancas.length > 0, rango: arriba(f.siguen_p95) - arriba(f.siguen_p5) > 0.5, pocos: f.pocos_casos, saturada: f.saturada, palancas: f.palancas,
    };
  });
  return {
    ancho: d.margenIzq + filas.length * d.colAncho + d.margenDer, colAncho,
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

/** «Tasas reales de la versión de datos X; cohorte como porcentaje de los ingresos base (o «de N ingresos proyectados para Y»); año de referencia Y». */
export function textoPie(version: string, rad: Pick<ResultadoRadiografia, "anio_referencia"> & Partial<Pick<ResultadoRadiografia, "tamano_cohorte_base">>, modo: ModoCohorte = "porcentaje"): string {
  const cohorte = descripcionCohorte(modo, rad.tamano_cohorte_base ?? 100, rad.anio_referencia);
  return TX.pie.replace("{version}", version).replace("{cohorte}", cohorte).replace("{anio}", String(rad.anio_referencia));
}

/** Texto que presenta la cohorte en la explicación de la radiografía del motor. */
export function textoSub(rad: Pick<ResultadoRadiografia, "anio_referencia" | "tamano_cohorte_base">, modo: ModoCohorte): string {
  return modo === "reales" ? TX.subReales.replace("{n}", cifraPersonas(rad.tamano_cohorte_base, "reales")).replace("{anio}", String(rad.anio_referencia)) : TX.subPorcentaje;
}

/** El detalle de la presentación de la cohorte, para el tooltip y los lectores de pantalla. */
export function textoSubDetalle(rad: Pick<ResultadoRadiografia, "anio_referencia" | "tamano_cohorte_base">, modo: ModoCohorte): string {
  return modo === "reales" ? TX.subDetalleReales.replace("{n}", cifraPersonas(rad.tamano_cohorte_base, "reales")).replace("{anio}", String(rad.anio_referencia)) : TX.subDetallePorcentaje;
}

/** Textos de los avisos que trae la radiografía; los que no se conocen se omiten. */
export function textosAvisos(avisos: readonly string[]): string[] {
  const conocidos = TX.avisos as Record<string, string>;
  return avisos.filter((a) => a in conocidos).map((a) => conocidos[a]);
}

/** Texto alternativo corto del gráfico. */
export function textoAria(rad: Pick<ResultadoRadiografia, "filas"> & Partial<Pick<ResultadoRadiografia, "tamano_cohorte_base" | "anio_referencia">>, modo: ModoCohorte = "porcentaje"): string {
  const cohorte = descripcionCohorte(modo, rad.tamano_cohorte_base ?? 100, rad.anio_referencia ?? 0);
  return TX.aria.replace("{cohorte}", cohorte.charAt(0).toUpperCase() + cohorte.slice(1)).replace("{j}", String(rad.filas.length));
}

// ---- Totales ----
export interface TarjetaTotal { id: string; etiqueta: string; base: string; escenario: string; diferencia: string }
const TOTALES = ["egresan", "salen_ucn", "cambian_programa", "semestres_matriculados"] as const;

/** Las cuatro cifras de la cohorte: base → escenario y la diferencia con signo (y porcentaje si la base no es cero).
 * En «porcentaje», los semestres matriculados van por ingreso base («9,3 por ingreso»): como porcentaje («934 %») no se leen. */
export function tarjetasTotales(rad: Pick<ResultadoRadiografia, "totales">, modo: ModoCohorte = "porcentaje"): TarjetaTotal[] {
  return TOTALES.map((id) => {
    const { base, escenario } = rad.totales[id];
    if (id === "semestres_matriculados" && modo === "porcentaje") {
      const porIngreso = (n: number): string => `${formatoCifra(n / 100)} ${TX.porIngreso}`;
      return { id, etiqueta: TX.metricas[id], base: porIngreso(base), escenario: porIngreso(escenario), diferencia: `${formatoDiferencia((escenario - base) / 100, null)} ${TX.porIngreso}` };
    }
    return {
      id, etiqueta: TX.metricas[id], base: cifraPersonas(base, modo), escenario: cifraPersonas(escenario, modo),
      diferencia: diferenciaPersonas(base, escenario, modo),
    };
  });
}

// ---- Tablas (alternativa accesible: los mismos números del dibujo) ----
export interface TablaTexto { columnas: string[]; filas: string[][] }
const flecha = (a: number, b: number, modo: ModoCohorte): string => `${cifraPersonas(a, modo)} ${TX.flecha} ${cifraPersonas(b, modo)}`;
const flechaTasa = (a: number, b: number): string => `${porcentaje(a)} ${TX.flecha} ${porcentaje(b)}`;
const nRiesgo = (f: FilaRadiografia): string => (f.n_riesgo === null ? "—" : f.pocos_casos ? `${formatoCifra(f.n_riesgo)} (${TX.pocosMarca})` : formatoCifra(f.n_riesgo));

/** Personas de la cohorte por semestre: en riesgo en el histórico, quienes siguen (base → escenario), su rango y las salidas de cada desenlace. */
export function tablaPersonas(rad: Pick<ResultadoRadiografia, "filas">, modo: ModoCohorte = "porcentaje"): TablaTexto {
  const C = TX.columnas;
  return {
    columnas: [C.semestre, C.enRiesgo, C.siguen, C.rango, ...DESENLACES.map(etiquetaDesenlace), C.palancas],
    filas: rad.filas.map((f) => [
      String(f.semestre), nRiesgo(f), flecha(f.siguen_base, f.siguen_escenario, modo), `${cifraPersonas(f.siguen_p5, modo)} a ${cifraPersonas(f.siguen_p95, modo)}`,
      ...DESENLACES.map((_, i) => flecha(f.salidas_base[i] ?? 0, f.salidas_escenario[i] ?? 0, modo)), listaPalancas(f.palancas),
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
export function textoCola(rad: Pick<ResultadoRadiografia, "restan_base" | "restan_escenario">, modo: ModoCohorte = "porcentaje"): string | null {
  if (rad.restan_base < 0.05 && rad.restan_escenario < 0.05) return null;
  return (modo === "reales" ? TX.colas : TX.colasPorcentaje).replace("{base}", cifraPersonas(rad.restan_base, modo)).replace("{escenario}", cifraPersonas(rad.restan_escenario, modo));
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
export function tablaTotales(rad: Pick<ResultadoRadiografia, "totales">, modo: ModoCohorte = "porcentaje"): TablaTexto {
  const C = TX.columnasTotales;
  return { columnas: [C.medida, C.base, C.escenario, C.diferencia], filas: tarjetasTotales(rad, modo).map((t) => [t.etiqueta, t.base, t.escenario, t.diferencia]) };
}

// ---- Textos de lectura de la sección «El recorrido de una generación» ----
const poner = (plantilla: string, valores: Record<string, string>): string => plantilla.replace(/\{(\w+)\}/g, (_, k: string) => valores[k] ?? `{${k}}`);
/** Una cantidad de personas sin el signo de porcentaje: entera en «reales» y con una decimal como máximo en «porcentaje». */
const personas = (n: number, modo: ModoCohorte): string => formatoCifra(modo === "reales" ? Math.round(n) : n);

/**
 * Frase visible sobre la sección: los dos gráficos siguen a una sola generación (las personas que entrarían en el año de referencia) y no son los totales de un año.
 * Si el escenario cambia cuántas personas entran, lo dice entre paréntesis. En «porcentaje» la generación vale 100 %.
 */
export function introRecorrido(rad: Pick<ResultadoRadiografia, "anio_referencia" | "tamano_cohorte_base" | "tamano_cohorte_escenario">, modo: ModoCohorte): string {
  const T = QUANTUM_TEXTOS.recorrido.intro;
  const base = personas(rad.tamano_cohorte_base, modo);
  const esc = personas(rad.tamano_cohorte_escenario, modo);
  const cambia = base !== esc;
  const escenario = cambia ? poner(modo === "reales" ? T.escenarioReales : T.escenarioPorcentaje, { m: esc }) : "";
  return poner(modo === "reales" ? T.reales : T.porcentaje, { n: base, anio: String(rad.anio_referencia), escenario });
}

/** «57 más», «62 menos» o «lo mismo», según la diferencia ya redondeada a cómo se muestra. */
function frente(dif: number, modo: ModoCohorte): string {
  const F = TX.frase;
  const d = modo === "reales" ? Math.round(dif) : Math.round(dif * 10) / 10;
  return d > 0 ? poner(F.mas, { n: formatoCifra(d) }) : d < 0 ? poner(F.menos, { n: formatoCifra(-d) }) : F.igual;
}

/**
 * La frase de lectura de «Cuántos siguen y cuántos salen en cada semestre»: de las personas que entran (con el escenario), cuántas egresan, salen de la UCN
 * (`salen_ucn` suma eliminación y dejan la UCN) y cambian de programa; las que siguen matriculadas tras el último semestre y, si el escenario mueve las cifras, la
 * comparación con la base. `null` si la generación está vacía.
 */
export function fraseMotor(rad: Pick<ResultadoRadiografia, "tamano_cohorte_base" | "tamano_cohorte_escenario" | "totales" | "restan_escenario">, modo: ModoCohorte): string | null {
  const F = TX.frase;
  const n = rad.tamano_cohorte_escenario;
  if (!(n > 0)) return null;
  const t = rad.totales;
  const valores = {
    n: personas(n, modo), pct: String(Math.round((t.egresan.escenario / n) * 100)),
    egresan: personas(t.egresan.escenario, modo), salen: personas(t.salen_ucn.escenario, modo), cambian: personas(t.cambian_programa.escenario, modo),
  };
  const otroTamano = modo === "porcentaje" && personas(rad.tamano_cohorte_base, modo) !== personas(n, modo);
  const partes = [poner(modo === "reales" ? F.reales : otroTamano ? F.porcentajeOtroTamano : F.porcentaje, valores)];
  const restan = personas(rad.restan_escenario, modo);
  if (modo === "reales" ? Math.round(rad.restan_escenario) >= 1 : rad.restan_escenario >= 0.05) partes.push(poner(F.restan, { r: restan }));
  const difs = [t.egresan, t.salen_ucn, t.cambian_programa].map((x) => frente(x.escenario - x.base, modo));
  if (difs.some((d) => d !== F.igual)) partes.push(poner(F.frenteBase, { egresan: difs[0], salen: difs[1], cambian: difs[2] }));
  return partes.join(" ");
}

/** La línea de cifras bajo el dibujo: solo lo que la frase no dice, los semestres matriculados de toda la carrera (los que alimentan el ingreso por arancel). */
export function lineaMotor(rad: Pick<ResultadoRadiografia, "totales">, modo: ModoCohorte): ItemLinea[] {
  return lineaCifras(tarjetasTotales(rad, modo).filter((t) => t.id === "semestres_matriculados")).map((i) => ({ ...i, etiqueta: TX.semestresLinea }));
}
