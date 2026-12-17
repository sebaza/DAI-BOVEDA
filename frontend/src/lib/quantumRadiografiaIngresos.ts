// Lógica pura de la radiografía de ingresos de DAI Quantum: barras apiladas por quién paga, tarjetas, pie y tablas de la cohorte (como porcentaje de los ingresos base o a su tamaño real). Sin React ni DOM.
import type { RadiografiaIngresos } from "./quantum";
import { formatoCifra, formatoDiferencia } from "./quantum";
import { PALETA } from "./paleta";
import { COLOR_PAGADOR } from "./quantumGraficos";
import { DISENO, FRACCION_BARRA, cifraMonto, cifraPersonas, cifraTabla, descripcionCohorte, diferenciaMonto, escalaLineal, lineaCifras, maximoRedondo, type ItemLeyenda, type ItemLinea, type ModoCohorte, type Marca, type TablaTexto } from "./quantumRadiografia";
import { QUANTUM_TEXTOS } from "./quantumTextos";

const TX = QUANTUM_TEXTOS.radiografiaIngresos;
const suma = (xs: readonly number[]): number => xs.reduce((a, b) => a + b, 0);

export interface SegmentoPagador { pagador: string; valor: number; y: number; alto: number }

/** Apila los pagadores (en el orden dado) desde `origen`: hacia abajo con `sentido` = 1, hacia arriba con −1; un valor sin largo no deja segmento. */
export function apilarPagadores(pagadores: readonly string[], valores: readonly number[], escala: (v: number) => number, origen: number, sentido: 1 | -1 = 1): SegmentoPagador[] {
  const salida: SegmentoPagador[] = [];
  let acumulado = 0;
  pagadores.forEach((pagador, i) => {
    const valor = valores[i] ?? 0;
    const alto = escala(valor);
    if (alto <= 0) return;
    salida.push({ pagador, valor, alto, y: sentido === 1 ? origen + acumulado : origen - acumulado - alto });
    acumulado += alto;
  });
  return salida;
}

export interface ColumnaIngresos {
  semestre: number;
  x: number;
  centro: number;
  xBarra: number;
  anchoBarra: number;
  /** Escenario apilado por pagador, contorno de la base (total) y bigote 5–95 % del total del escenario (coordenadas `y` del lienzo). */
  arriba: { segmentos: SegmentoPagador[]; yBase: number; altoBase: number; yP5: number; yP95: number };
  /** Lo que se deja de percibir: escenario apilado hacia abajo y contorno de la base. */
  abajo: { segmentos: SegmentoPagador[]; yBase: number; altoBase: number };
}
export interface GeometriaIngresos {
  ancho: number;
  alto: number;
  ejeArriba: number;
  inicioAbajo: number;
  maxArriba: number;
  maxAbajo: number;
  marcasArriba: Marca[];
  marcasAbajo: Marca[];
  columnas: ColumnaIngresos[];
}

/** Posiciones de todo lo que se dibuja, con las mismas medidas que la radiografía del motor (lado a lado miden lo mismo); arriba y abajo tienen escalas distintas. */
export function geometriaIngresos(r: Pick<RadiografiaIngresos, "filas" | "pagadores_ingreso" | "pagadores_no_percibido">, colAncho: number = DISENO.colAncho): GeometriaIngresos {
  const d = { ...DISENO, colAncho };
  const filas = r.filas;
  const maxArriba = maximoRedondo(Math.max(0, ...filas.flatMap((f) => [suma(f.ingreso_base), suma(f.ingreso_escenario), f.ingreso_p95])));
  const maxAbajo = maximoRedondo(Math.max(0, ...filas.flatMap((f) => [suma(f.no_percibido_base), suma(f.no_percibido_escenario)])));
  const arriba = escalaLineal(maxArriba, d.altoArriba);
  const abajo = escalaLineal(maxAbajo, d.altoAbajo);
  const ejeArriba = d.margenSup + d.altoArriba;
  const inicioAbajo = ejeArriba + d.altoEtiquetas;
  const anchoBarra = colAncho * FRACCION_BARRA;
  const columnas = filas.map((f, i): ColumnaIngresos => {
    const x = d.margenIzq + i * colAncho;
    const altoBase = arriba(suma(f.ingreso_base));
    return {
      semestre: f.semestre, x, centro: x + colAncho / 2, xBarra: x + (colAncho - anchoBarra) / 2, anchoBarra,
      arriba: {
        segmentos: apilarPagadores(r.pagadores_ingreso, f.ingreso_escenario, arriba, ejeArriba, -1), yBase: ejeArriba - altoBase, altoBase,
        yP5: ejeArriba - arriba(f.ingreso_p5), yP95: ejeArriba - arriba(f.ingreso_p95),
      },
      abajo: { segmentos: apilarPagadores(r.pagadores_no_percibido, f.no_percibido_escenario, abajo, inicioAbajo), yBase: inicioAbajo, altoBase: abajo(suma(f.no_percibido_base)) },
    };
  });
  return {
    ancho: d.margenIzq + filas.length * colAncho + d.margenDer,
    alto: inicioAbajo + d.altoAbajo + d.margenInf,
    ejeArriba, inicioAbajo, maxArriba, maxAbajo,
    marcasArriba: [0, maxArriba / 2, maxArriba].map((valor) => ({ valor, y: ejeArriba - arriba(valor) })),
    marcasAbajo: [0, maxAbajo / 2, maxAbajo].map((valor) => ({ valor, y: inicioAbajo + abajo(valor) })),
    columnas,
  };
}

// ---- Leyenda compacta ----
export interface FilaLeyenda { titulo: string; items: ItemLeyenda[] }

/**
 * Dos filas a lo más: quién paga (solo quienes tienen valor en algún semestre) con la base y el rango en un solo ítem al final, y lo que se deja de percibir (solo
 * quienes tienen valor; sin fila si nadie). `nombre`: nombre en español de un pagador.
 */
export function leyendaIngresos(r: Pick<RadiografiaIngresos, "filas" | "pagadores_ingreso" | "pagadores_no_percibido">, nombre: (pagador: string) => string): FilaLeyenda[] {
  const L = TX.leyenda;
  const ingreso = r.pagadores_ingreso.filter((_, i) => r.filas.some((f) => (f.ingreso_escenario[i] ?? 0) > 0));
  const noPercibido = r.pagadores_no_percibido.filter((_, i) => r.filas.some((f) => (f.no_percibido_escenario[i] ?? 0) > 0));
  const item = (p: string): ItemLeyenda => ({ id: p, texto: nombre(p), muestra: "relleno", color: COLOR_PAGADOR[p] ?? PALETA.neutro });
  const filas: FilaLeyenda[] = [{ titulo: L.tituloIngreso, items: [...ingreso.map(item), { id: "baseBanda", texto: L.baseBanda, muestra: "base" }] }];
  if (noPercibido.length > 0) filas.push({ titulo: L.tituloNoPercibido, items: noPercibido.map(item) });
  return filas;
}

// ---- Tarjetas ----
export interface TarjetaIngreso { id: "ingreso" | "quienPaga" | "noPercibido" | "porSemestre"; etiqueta: string; base: string; escenario: string; diferencia: string; detalle?: string }

/** «Paga el Estado (gratuidad)»: el sujeto de la cifra de «quién paga»; un pagador que no se conoce se nombra tal cual. */
function etiquetaPaga(pagador: string, nombre: (p: string) => string): string {
  const conocidas = TX.paga as Record<string, string>;
  return conocidas[pagador] ?? TX.pagaOtro.replace("{pagador}", nombre(pagador));
}

const parte = (valor: number, total: number): number | null => (total > 0 ? (valor / total) * 100 : null);

/** Las cuatro cifras de la cohorte: base → escenario y su diferencia con signo (en «reales» con porcentaje si la base no es cero; en «porcentaje», en pp). `nombre`: nombre en español de un pagador. */
export function tarjetasIngresos(r: Pick<RadiografiaIngresos, "pagadores_ingreso" | "totales">, nombre: (pagador: string) => string, modo: ModoCohorte = "reales"): TarjetaIngreso[] {
  const T = r.totales;
  const M = TX.metricas;
  const total = (t: { base: number; escenario: number }) => ({ base: cifraMonto(t.base, modo), escenario: cifraMonto(t.escenario, modo), diferencia: diferenciaMonto(t.base, t.escenario, modo) });
  // El pagador que más aporta en el escenario (si no hay ingreso, en la base): su parte del ingreso en cada caso.
  const mayor = [...r.pagadores_ingreso].sort((a, b) => (T.por_pagador[b]?.escenario ?? 0) - (T.por_pagador[a]?.escenario ?? 0))[0];
  const pb = mayor ? parte(T.por_pagador[mayor]?.base ?? 0, T.ingreso_total.base) : null;
  const pe = mayor ? parte(T.por_pagador[mayor]?.escenario ?? 0, T.ingreso_total.escenario) : null;
  const quien: TarjetaIngreso = pb === null || pe === null || !mayor
    ? { id: "quienPaga", etiqueta: M.quienPaga, base: "—", escenario: "—", diferencia: "—" }
    : {
      id: "quienPaga", etiqueta: etiquetaPaga(mayor, nombre), base: `${formatoCifra(pb)} %`, escenario: `${formatoCifra(pe)} %`,
      diferencia: `${formatoDiferencia(pe - pb, null)} ${TX.pp}`, detalle: TX.quienPagaDetalle.replace("{pagador}", nombre(mayor)),
    };
  return [
    { id: "ingreso", etiqueta: M.ingreso, ...total(T.ingreso_total) },
    quien,
    { id: "noPercibido", etiqueta: M.noPercibido, ...total(T.no_percibido_total) },
    { id: "porSemestre", etiqueta: M.porSemestre, ...total(T.ingreso_por_semestre_matriculado) },
  ];
}

// ---- Textos ----
/** Año de los montos dentro de la unidad del servidor («M$ de 2024, facturado»); `null` si no viene. */
const anioDeLaUnidad = (unidad: string): string | null => unidad.match(/\b(\d{4})\b/)?.[1] ?? null;

const mayuscula = (t: string): string => t.charAt(0).toUpperCase() + t.slice(1);

/** «Cohorte expresada como porcentaje de los ingresos base del año de referencia · montos como porcentaje del arancel facturado de la base (no recaudado) · año de referencia 2031» (en «reales»: «Cohorte de N ingresos proyectados para 2031 · M$ de 2024, monto facturado (no recaudado) · …»). */
export function textoPieIngresos(r: Pick<RadiografiaIngresos, "unidad">, anioReferencia: number, modo: ModoCohorte = "porcentaje", tamano = 100): string {
  const anio = anioDeLaUnidad(r.unidad);
  const unidad = modo === "porcentaje" ? TX.unidadPorcentaje : anio ? TX.unidadMonto.replace("{anio}", anio) : r.unidad;
  return TX.pie.replace("{cohorte}", mayuscula(descripcionCohorte(modo, tamano, anioReferencia))).replace("{unidad}", unidad).replace("{anio}", String(anioReferencia));
}

/** El detalle de la presentación de la tarjeta de ingresos, para el tooltip y los lectores de pantalla. */
export function textoSubIngresosDetalle(modo: ModoCohorte, anioReferencia: number, tamano: number): string {
  return modo === "reales" ? TX.subDetalleReales.replace("{n}", cifraPersonas(tamano, "reales")).replace("{anio}", String(anioReferencia)) : TX.subDetallePorcentaje;
}

/** Texto que presenta la cohorte en la explicación de la tarjeta de ingresos. */
export function textoSubIngresos(modo: ModoCohorte, anioReferencia: number, tamano: number): string {
  return modo === "reales" ? TX.subReales.replace("{n}", cifraPersonas(tamano, "reales")).replace("{anio}", String(anioReferencia)) : TX.subPorcentaje;
}

export function textoAriaIngresos(r: Pick<RadiografiaIngresos, "filas">, modo: ModoCohorte = "porcentaje", anioReferencia = 0, tamano = 100): string {
  return TX.aria.replace("{cohorte}", descripcionCohorte(modo, tamano, anioReferencia)).replace("{j}", String(r.filas.length));
}

/** Textos de los avisos de la radiografía de ingresos; los que no se conocen se omiten. */
export function textosAvisosIngresos(avisos: readonly string[]): string[] {
  const conocidos = TX.avisos as Record<string, string>;
  return avisos.filter((a) => a in conocidos).map((a) => conocidos[a]);
}

// ---- Tablas (alternativa accesible: los mismos números del dibujo) ----
const flecha = (a: number, b: number, modo: ModoCohorte): string => `${cifraTabla(a, modo)} ${QUANTUM_TEXTOS.radiografia.flecha} ${cifraTabla(b, modo)}`;

/** Ingreso por semestre y pagador (base → escenario), el total y el rango 5–95 % del total del escenario. */
export function tablaIngresos(r: RadiografiaIngresos, nombre: (pagador: string) => string, modo: ModoCohorte = "reales"): TablaTexto {
  return {
    columnas: [TX.columnas.semestre, ...r.pagadores_ingreso.map(nombre), TX.columnas.total, TX.columnas.rango],
    filas: r.filas.map((f) => [
      String(f.semestre), ...r.pagadores_ingreso.map((_, i) => flecha(f.ingreso_base[i] ?? 0, f.ingreso_escenario[i] ?? 0, modo)),
      flecha(suma(f.ingreso_base), suma(f.ingreso_escenario), modo), `${cifraTabla(f.ingreso_p5, modo)} a ${cifraTabla(f.ingreso_p95, modo)}`,
    ]),
  };
}

/** Lo que se deja de percibir por semestre y pagador (base → escenario) y el total. */
export function tablaNoPercibido(r: RadiografiaIngresos, nombre: (pagador: string) => string, modo: ModoCohorte = "reales"): TablaTexto {
  return {
    columnas: [TX.columnas.semestre, ...r.pagadores_no_percibido.map(nombre), TX.columnas.total],
    filas: r.filas.map((f) => [
      String(f.semestre), ...r.pagadores_no_percibido.map((_, i) => flecha(f.no_percibido_base[i] ?? 0, f.no_percibido_escenario[i] ?? 0, modo)),
      flecha(suma(f.no_percibido_base), suma(f.no_percibido_escenario), modo),
    ]),
  };
}

// ---- Frase de lectura y línea de cifras ----
/**
 * Frase de lectura de «Cuánto paga esa generación y quién lo paga»: lo que se le factura a la generación en toda su carrera (ingreso más lo que se deja de percibir),
 * lo que la UCN registra como ingreso y lo que deja de percibir; con la base al final solo si algo cambia. Monto facturado, no recaudado. `null` si no se factura nada.
 */
export function fraseIngresos(r: Pick<RadiografiaIngresos, "totales">, modo: ModoCohorte): string | null {
  const T = r.totales;
  const F = TX.frase;
  const ing = T.ingreso_total;
  const np = T.no_percibido_total;
  const facturado = { base: ing.base + np.base, escenario: ing.escenario + np.escenario };
  if (!(facturado.escenario > 0) && !(facturado.base > 0)) return null;
  const monto = (n: number): string => cifraMonto(n, modo);
  const poner = (plantilla: string, v: { facturado: number; ingreso: number; noPercibido: number }): string =>
    plantilla.replace("{facturado}", monto(v.facturado)).replace("{ingreso}", monto(v.ingreso)).replace("{noPercibido}", monto(v.noPercibido));
  const partes = [poner(modo === "reales" ? F.reales : F.porcentaje, { facturado: facturado.escenario, ingreso: ing.escenario, noPercibido: np.escenario })];
  const igual = (a: number, b: number): boolean => monto(a) === monto(b);
  if (!igual(facturado.base, facturado.escenario) || !igual(ing.base, ing.escenario) || !igual(np.base, np.escenario)) {
    partes.push(poner(F.frenteBase, { facturado: facturado.base, ingreso: ing.base, noPercibido: np.base }));
  }
  return partes.join(" ");
}

/** La línea de cifras bajo el dibujo: solo lo que la frase no dice, quién paga y el ingreso por semestre matriculado. */
export function lineaIngresos(tarjetas: readonly TarjetaIngreso[]): ItemLinea[] {
  return lineaCifras(tarjetas.filter((t) => t.id === "quienPaga" || t.id === "porSemestre"));
}
