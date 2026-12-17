// Lógica pura del flujo del ingreso por arancel de DAI Quantum: el arancel facturado de la cohorte (suma de sus semestres; en «porcentaje», como parte del arancel facturado de la base) hacia sus destinos
// (quién lo paga y lo que la UCN no percibe), con su geometría (nodos, cintas, etiquetas sin choques) y la tira «Composición del arancel facturado (%)». Sin React ni DOM.
import type { RadiografiaIngresos } from "./quantum";
import { formatoPorcentajeFirmado } from "./quantum";
import { FONDO, PALETA } from "./paleta";
import { COLOR_PAGADOR } from "./quantumGraficos";
import { cifraMonto, cifraTabla, diferenciaMonto, type ItemLeyenda, type ModoCohorte, type TablaTexto } from "./quantumRadiografia";
import { QUANTUM_TEXTOS } from "./quantumTextos";

const TX = QUANTUM_TEXTOS.radiografiaIngresos;
const F = TX.flujo;
const suma = (xs: readonly number[]): number => xs.reduce((a, b) => a + b, 0);
/** Una diferencia menor que esto se redondea a 0 con una decimal: no lleva etiqueta ni color. */
export const MINIMO_CAMBIO_FLUJO = 0.05;
/** Un destino por debajo de esta parte del arancel facturado es «diminuto»: se dibuja con el alto mínimo. */
export const UMBRAL_DIMINUTO = 0.015;
/** Diferencia (en puntos porcentuales de la composición) desde la cual la tira muestra también la barra de la base. */
export const MINIMO_PUNTOS = 0.5;

/** Colores de lo que la UCN no percibe: un tono cálido translúcido con borde propio (nunca el de un pagador). */
export const COLOR_CASCADA = { total: PALETA.neutro, resta: PALETA.alertaMedia, restaBorde: PALETA.adverso } as const;

export interface MiembroFlujo { id: string; etiqueta: string; base: number; escenario: number }
export interface DestinoFlujo {
  id: string;
  etiqueta: string;
  /** Nombre corto para la tira de composición. */
  corto: string;
  color: string;
  base: number;
  escenario: number;
  delta: number;
  /** Variación porcentual frente a la base; `null` si la base es 0. */
  pct: number | null;
  cambia: boolean;
  /** «+12 M$ (+3,1 %)» (en «porcentaje»: «+12 puntos») cuando cambia; `null` si no. */
  etiquetaDelta: string | null;
  /** Solo «No percibido por la UCN»: sus cinco partes. */
  miembros?: MiembroFlujo[];
}
export interface Flujo { unidad: string; facturadoBase: number; facturadoEscenario: number; destinos: DestinoFlujo[]; hayCambios: boolean; /** Unidad de los montos; sin él, M$ («reales»). */ modo?: ModoCohorte }

const positivo = (n: number | undefined): number => (typeof n === "number" && Number.isFinite(n) && n > 0 ? n : 0);
type Campo = "ingreso_base" | "ingreso_escenario" | "no_percibido_base" | "no_percibido_escenario";
/** Suma por pagador de todos los semestres de la cohorte; nunca negativa. */
const totalesPor = (r: RadiografiaIngresos, n: number, campo: Campo): number[] => Array.from({ length: n }, (_, i) => suma(r.filas.map((f) => positivo(f[campo][i]))));

/** Año de los montos dentro de la unidad del servidor («M$ de 2024, facturado»); si no viene, la unidad tal cual. */
function textoUnidad(unidad: string, modo: ModoCohorte): string {
  if (modo === "porcentaje") return F.unidadPorcentaje;
  const anio = unidad.match(/\b(\d{4})\b/)?.[1];
  return anio ? F.unidad.replace("{anio}", anio) : unidad;
}

const ORDEN_PAGADORES = ["gratuidad", "saldo", "otros_beneficios", "fscu", "cae", "becas_externas"];
const CORTOS = F.cortos as Record<string, string>;

/** Los destinos del arancel facturado, de arriba abajo; los que valen 0 en la base y en el escenario no se incluyen. */
export function construirFlujo(r: RadiografiaIngresos, nombre: (pagador: string) => string, modo: ModoCohorte = "reales"): Flujo {
  const ingB = totalesPor(r, r.pagadores_ingreso.length, "ingreso_base");
  const ingE = totalesPor(r, r.pagadores_ingreso.length, "ingreso_escenario");
  const npB = totalesPor(r, r.pagadores_no_percibido.length, "no_percibido_base");
  const npE = totalesPor(r, r.pagadores_no_percibido.length, "no_percibido_escenario");
  const dest = (id: string, etiqueta: string, color: string, base: number, escenario: number, miembros?: MiembroFlujo[]): DestinoFlujo => {
    const delta = escenario - base;
    const cambia = Math.abs(delta) >= MINIMO_CAMBIO_FLUJO;
    return {
      id, etiqueta, corto: CORTOS[id] ?? etiqueta, color, base, escenario, delta, pct: base === 0 ? null : (delta / base) * 100, cambia,
      etiquetaDelta: cambia ? diferenciaMonto(base, escenario, modo) : null, ...(miembros ? { miembros } : {}),
    };
  };
  const pagadores = r.pagadores_ingreso.map((id, i) => dest(id, nombre(id), COLOR_PAGADOR[id] ?? PALETA.neutro, ingB[i], ingE[i]));
  const posicion = (id: string): number => { const k = ORDEN_PAGADORES.indexOf(id); return k < 0 ? ORDEN_PAGADORES.length : k; };
  const ordenados = [...pagadores].sort((a, b) => posicion(a.id) - posicion(b.id));
  const miembros = r.pagadores_no_percibido.map((id, i): MiembroFlujo => ({ id, etiqueta: nombre(id), base: npB[i], escenario: npE[i] }));
  const noPercibido = dest("noPercibido", QUANTUM_TEXTOS.ingresos.noPercibidoTotal, COLOR_CASCADA.resta, suma(npB), suma(npE), miembros);
  const destinos = [...ordenados, noPercibido].filter((d) => d.base > 0 || d.escenario > 0);
  const facturadoBase = suma(destinos.map((d) => d.base));
  const facturadoEscenario = suma(destinos.map((d) => d.escenario));
  return { unidad: textoUnidad(r.unidad, modo), facturadoBase, facturadoEscenario, destinos, hayCambios: destinos.some((d) => d.cambia), modo };
}

// ---- Geometría ----
/**
 * Dos disposiciones: «amplia» (desde `anchoAmplio` px; la de escritorio) y «estrecha» (desde `anchoMinimo` px: lados más angostos y nombres en varias líneas).
 * Por debajo de `anchoMinimo` el dibujo se desplaza.
 */
export const DISENO_FLUJO = {
  alto: 220, margenSup: 4, huecoNodos: 6, anchoNodo: 10, anchoIzq: 108, anchoEtiquetas: 210, anchoIzqEstrecho: 88, anchoEtiquetasEstrecho: 154, anchoAmplio: 440,
  sepEtiqueta: 8, altoMinimo: 2, anchoMinimo: 290, lineaAlto: 16, separacionEtiquetas: 6, muestra: 14,
} as const;
/** Ancho aproximado de un carácter de 13 px (cifras y letras), para saber cuántos caben en una línea sin medir el texto. */
export const CARACTER_FLUJO = 7;

/** Medidas de los lados del dibujo para un ancho: en la disposición estrecha el rótulo del origen y las etiquetas son más angostos. */
export function ladosFlujo(ancho: number): { anchoIzq: number; anchoEtiquetas: number; estrecho: boolean } {
  const D = DISENO_FLUJO;
  return ancho >= D.anchoAmplio ? { anchoIzq: D.anchoIzq, anchoEtiquetas: D.anchoEtiquetas, estrecho: false } : { anchoIzq: D.anchoIzqEstrecho, anchoEtiquetas: D.anchoEtiquetasEstrecho, estrecho: true };
}

export interface NodoFlujo {
  id: string; color: string; x: number; ancho: number; y: number; alto: number;
  /** Borde inferior de la base (la marca punteada): coincide con `y + alto` si base y escenario son iguales. */
  yBase: number; altoBase: number;
  /** Se dibuja con el alto mínimo (diminuto o solo existe en la base). */
  minimo: boolean;
}
export interface CintaFlujo { id: string; color: string; d: string; y: number; alto: number }
export interface EtiquetaFlujo {
  id: string; nombre: string; monto: string; delta: string | null; signo: -1 | 0 | 1;
  /** El nombre en las líneas que necesita (nunca cortado). */
  nombreLineas: string[];
  /** La variación va en su propia línea (no cabe junto al monto). */
  deltaAparte: boolean;
  /** Una línea («Nombre  monto») o varias: las del nombre, la del monto y, si va aparte, la de la variación. */
  lineas: number;
  /** `x` del texto y `xMuestra` de su muestra de color; centro vertical y alto del bloque; `yNodo` es el centro del nodo que nombra. */
  x: number; xMuestra: number; y: number; alto: number; yNodo: number;
}
export interface OrigenFlujo { x: number; ancho: number; y: number; alto: number; nombre: string; monto: string; base: string | null }
export interface GeometriaFlujo { ancho: number; alto: number; /** Disposición estrecha (menos de `anchoAmplio`). */ estrecho: boolean; anchoIzq: number; anchoEtiquetas: number; origen: OrigenFlujo; nodos: NodoFlujo[]; cintas: CintaFlujo[]; etiquetas: EtiquetaFlujo[] }

export interface LineaOrigen { texto: string; tipo: "nombre" | "monto" | "base" }
/** Parte «999.999,9 M$» en número y unidad cuando no cabe en `max` caracteres. */
const partirMonto = (m: string, max: number): string[] => {
  const i = m.lastIndexOf(" ");
  return m.length <= max || i < 0 ? [m] : [m.slice(0, i), m.slice(i + 1)];
};
/**
 * Las líneas del rótulo del origen (a la izquierda del nodo, alineadas a la derecha): el nombre, el monto del escenario y, si difiere, la base bajo la palabra «base».
 * Ninguna línea es más ancha que `anchoIzq` menos la separación: el texto nunca empieza fuera del dibujo.
 */
export function lineasOrigen(o: Pick<OrigenFlujo, "nombre" | "monto" | "base">, anchoIzq: number): LineaOrigen[] {
  const max = Math.floor((anchoIzq - DISENO_FLUJO.sepEtiqueta) / CARACTER_FLUJO);
  const linea = (tipo: LineaOrigen["tipo"]) => (texto: string): LineaOrigen => ({ texto, tipo });
  const base = o.base === null ? [] : `${F.base} ${o.base}`.length <= max ? [`${F.base} ${o.base}`] : [F.base, ...partirMonto(o.base, max)];
  return [...envolverTexto(o.nombre, max).map(linea("nombre")), ...partirMonto(o.monto, max).map(linea("monto")), ...base.map(linea("base"))];
}

const monto = (n: number, modo: ModoCohorte): string => cifraMonto(n, modo);

/** Lo que sigue del dibujo para un ancho disponible (nunca menos del mínimo: por debajo, el dibujo se desplaza). */
export function geometriaFlujo(f: Flujo, anchoDisponible: number): GeometriaFlujo {
  const D = DISENO_FLUJO;
  const modo = f.modo ?? "reales";
  const ancho = anchoDisponible > D.anchoMinimo ? anchoDisponible : D.anchoMinimo;
  const { anchoIzq, anchoEtiquetas, estrecho } = ladosFlujo(ancho);
  const n = f.destinos.length;
  const xNodo = ancho - anchoEtiquetas - D.sepEtiqueta - D.anchoNodo;
  const vacio: GeometriaFlujo = { ancho, alto: D.alto, estrecho, anchoIzq, anchoEtiquetas, origen: { x: anchoIzq, ancho: D.anchoNodo, y: D.alto / 2, alto: 0, nombre: F.facturado, monto: monto(0, modo), base: null }, nodos: [], cintas: [], etiquetas: [] };
  if (n === 0) return vacio;

  // Cada destino lleva su propia etiqueta: si juntas no caben en el alto normal, el dibujo crece.
  const bloques = f.destinos.map((d) => bloqueEtiqueta(d, modo, anchoEtiquetas));
  const altoTotal = Math.max(D.alto, suma(bloques.map((b) => b.alto)) + D.separacionEtiquetas * (n - 1));
  const total = f.facturadoEscenario;
  const diminuto = (v: number): boolean => total <= 0 || v / total < UMBRAL_DIMINUTO;
  const nDiminutos = f.destinos.filter((d) => diminuto(d.escenario)).length;
  const util = altoTotal - 2 * D.margenSup - D.huecoNodos * (n - 1);
  const escala = total > 0 ? Math.max(0, util - D.altoMinimo * nDiminutos) / total : 0;
  const altura = (v: number): number => (v <= 0 ? 0 : diminuto(v) ? Math.max(v * escala, D.altoMinimo) : v * escala);

  const altos = f.destinos.map((d) => Math.max(altura(d.escenario), D.altoMinimo * (d.escenario <= 0 ? 1 : 0)));
  const sumaAltos = suma(altos);
  const pila = sumaAltos + D.huecoNodos * (n - 1);
  const yPila = D.margenSup + Math.max(0, (altoTotal - 2 * D.margenSup - pila) / 2);
  const yOrigen = yPila + (pila - sumaAltos) / 2;

  let yDer = yPila;
  let yIzq = yOrigen;
  const xIzq = anchoIzq + D.anchoNodo;
  const xMedio = (xIzq + xNodo) / 2;
  const nodos: NodoFlujo[] = [];
  const cintas: CintaFlujo[] = [];
  f.destinos.forEach((d, i) => {
    const alto = altos[i];
    const altoBase = altura(d.base);
    nodos.push({ id: d.id, color: d.color, x: xNodo, ancho: D.anchoNodo, y: yDer, alto, yBase: yDer + altoBase, altoBase, minimo: diminuto(d.escenario) || d.escenario <= 0 });
    const a = yIzq;
    const b = yDer;
    cintas.push({
      id: d.id, color: d.color, y: yDer, alto,
      d: `M${xIzq},${a} C${xMedio},${a} ${xMedio},${b} ${xNodo},${b} L${xNodo},${b + alto} C${xMedio},${b + alto} ${xMedio},${a + alto} ${xIzq},${a + alto} Z`,
    });
    yIzq += alto;
    yDer += alto + D.huecoNodos;
  });

  return {
    ancho, alto: altoTotal, estrecho, anchoIzq, anchoEtiquetas,
    origen: { x: anchoIzq, ancho: D.anchoNodo, y: yOrigen, alto: sumaAltos, nombre: F.facturado, monto: monto(f.facturadoEscenario, modo), base: Math.abs(f.facturadoEscenario - f.facturadoBase) >= MINIMO_CAMBIO_FLUJO ? monto(f.facturadoBase, modo) : null },
    nodos, cintas, etiquetas: ubicarEtiquetas(bloques, nodos, ancho - anchoEtiquetas, altoTotal),
  };
}

type BloqueEtiqueta = Omit<EtiquetaFlujo, "x" | "xMuestra" | "y" | "yNodo">;
/** La variación de una etiqueta: solo el porcentaje («+10,0 %»), que el monto ya está al lado y la diferencia en pesos, en la tabla; en «porcentaje» o sin base, la diferencia completa. */
function variacion(d: DestinoFlujo, modo: ModoCohorte): string | null {
  if (!d.cambia) return null;
  return modo === "reales" && d.pct !== null ? formatoPorcentajeFirmado(d.pct) : d.etiquetaDelta;
}

/** La etiqueta de un destino repartida en líneas: el nombre (envuelto), el monto y la variación, junto al monto si cabe o en su propia línea. */
function bloqueEtiqueta(d: DestinoFlujo, modo: ModoCohorte, anchoEtiquetas: number): BloqueEtiqueta {
  const max = Math.floor((anchoEtiquetas - DISENO_FLUJO.muestra) / CARACTER_FLUJO);
  const texto = monto(d.escenario, modo);
  const delta = variacion(d, modo);
  const nombreLineas = envolverTexto(d.etiqueta, max);
  const enUna = delta === null && nombreLineas.length === 1 && d.etiqueta.length + 2 + texto.length <= max;
  const deltaAparte = delta !== null && texto.length + 1 + delta.length > max;
  const lineas = enUna ? 1 : nombreLineas.length + 1 + (deltaAparte ? 1 : 0);
  return { id: d.id, nombre: d.etiqueta, nombreLineas, monto: texto, delta, signo: delta === null ? 0 : d.delta > 0 ? 1 : -1, deltaAparte, lineas, alto: lineas * DISENO_FLUJO.lineaAlto };
}

/** Cada etiqueta al centro de su nodo; las que chocan se corren (hacia abajo y, si no caben, hacia arriba) y una muestra del color de su nodo las identifica. El alto del dibujo ya alcanza para todas. */
function ubicarEtiquetas(bloques: readonly BloqueEtiqueta[], nodos: readonly NodoFlujo[], x: number, alto: number): EtiquetaFlujo[] {
  const separadas = (a: EtiquetaFlujo, b: EtiquetaFlujo): number => (a.alto + b.alto) / 2 + DISENO_FLUJO.separacionEtiquetas;
  const etiquetas = bloques.map((b, i): EtiquetaFlujo => { const yNodo = nodos[i].y + nodos[i].alto / 2; return { ...b, x: x + DISENO_FLUJO.muestra, xMuestra: x, yNodo, y: Math.max(yNodo, b.alto / 2) }; });
  for (let i = 1; i < etiquetas.length; i++) etiquetas[i].y = Math.max(etiquetas[i].y, etiquetas[i - 1].y + separadas(etiquetas[i - 1], etiquetas[i]));
  for (let i = etiquetas.length - 1; i >= 0; i--) {
    const tope = i === etiquetas.length - 1 ? alto - etiquetas[i].alto / 2 : etiquetas[i + 1].y - separadas(etiquetas[i], etiquetas[i + 1]);
    etiquetas[i].y = Math.min(etiquetas[i].y, tope);
  }
  return etiquetas;
}

// ---- «Composición del arancel facturado (%)» ----
export const DISENO_TIRA = { anchoRotulo: 72, caracter: 7.2, relleno: 8 } as const;
export interface SegmentoTira { id: string; color: string; corto: string; /** Nombre completo del destino (el de la leyenda). */ nombre: string; /** Con el nombre corto, para dentro del segmento: «Estado 42 %»; «Familia <1 %». */ texto: string; /** Con el nombre completo: «Estado (gratuidad) 42 %». */ textoLargo: string; /** Entero de 0 a 100, por mayor resto. */ parte: number; exacto: number; x: number; ancho: number; dentro: boolean }
export interface ComposicionArancel { escenario: SegmentoTira[]; base: SegmentoTira[]; mostrarBase: boolean; /** Anchura que se reparte entre los segmentos. */ anchoBarra: number; /** Lo que no cabe dentro de un segmento, en una línea. */ resto: string }

/** Enteros que suman 100 repartiendo el resto por mayor parte decimal. */
export function repartirCien(exactos: readonly number[]): number[] {
  const piso = exactos.map((v) => Math.floor(v + 1e-9));
  let faltan = 100 - suma(piso);
  const orden = exactos.map((v, i) => ({ i, r: v - piso[i] })).sort((a, b) => b.r - a.r || a.i - b.i);
  for (const { i } of orden) { if (faltan <= 0) break; piso[i] += 1; faltan -= 1; }
  return piso;
}

const textoParte = (corto: string, parte: number, exacto: number): string => `${corto} ${parte === 0 && exacto > 0 ? "<1" : parte} %`;

/** La tira de composición: cada destino como porcentaje del arancel facturado (escenario y, si alguna parte cambia 0,5 puntos o más, también la base). `ancho`: el del dibujo. */
export function composicionArancel(f: Flujo, ancho: number): ComposicionArancel {
  const D = DISENO_TIRA;
  if (f.destinos.length === 0 || f.facturadoEscenario <= 0) return { escenario: [], base: [], mostrarBase: false, anchoBarra: ancho, resto: "" };
  const exE = f.destinos.map((d) => (d.escenario / f.facturadoEscenario) * 100);
  const exB = f.facturadoBase > 0 ? f.destinos.map((d) => (d.base / f.facturadoBase) * 100) : exE;
  const mostrarBase = exE.some((v, i) => Math.abs(v - exB[i]) >= MINIMO_PUNTOS);
  const anchoBarra = Math.max(0, ancho - (mostrarBase ? D.anchoRotulo : 0));
  const armar = (ex: number[]): SegmentoTira[] => {
    const partes = repartirCien(ex);
    let x = 0;
    return f.destinos.map((d, i): SegmentoTira => {
      const w = (ex[i] / 100) * anchoBarra;
      const texto = textoParte(d.corto, partes[i], ex[i]);
      const s: SegmentoTira = { id: d.id, color: d.color, corto: d.corto, nombre: d.etiqueta, texto, textoLargo: textoParte(d.etiqueta, partes[i], ex[i]), parte: partes[i], exacto: ex[i], x, ancho: w, dentro: w >= texto.length * D.caracter + D.relleno };
      x += w;
      return s;
    });
  };
  const escenario = armar(exE);
  return { escenario, base: mostrarBase ? armar(exB) : [], mostrarBase, anchoBarra, resto: escenario.filter((s) => !s.dentro && s.ancho > 0).map((s) => s.textoLargo).join(" · ") };
}

// ---- Textos y tabla accesible ----
/** `cohorte`: la frase de la cohorte (`descripcionCohorte`); sin ella, la cohorte como porcentaje de los ingresos base. */
export function textoAriaFlujo(f: Pick<Flujo, "destinos">, cohorte: string = QUANTUM_TEXTOS.radiografia.cohorte.porcentaje): string {
  return F.aria.replace("{cohorte}", cohorte).replace("{n}", String(f.destinos.length));
}
export function textoAriaComposicion(p: Pick<ComposicionArancel, "escenario" | "mostrarBase">): string {
  return `${F.composicion.aria} ${p.escenario.map((s) => s.textoLargo).join(", ")}.${p.mostrarBase ? ` ${F.composicion.conBase}` : ""}`;
}

/** Arancel facturado, cada destino y las cinco partes de lo no percibido, con base, escenario y diferencia: los mismos números del dibujo. */
export function tablaFlujo(f: Flujo): TablaTexto {
  const T = F.columnas;
  const modo = f.modo ?? "reales";
  const fila = (etiqueta: string, base: number, escenario: number): string[] => [etiqueta, cifraTabla(base, modo), cifraTabla(escenario, modo), diferenciaMonto(base, escenario, modo)];
  return {
    columnas: [T.destino, T.base, T.escenario, T.diferencia],
    filas: [
      fila(F.facturado, f.facturadoBase, f.facturadoEscenario),
      ...f.destinos.flatMap((d) => [fila(d.etiqueta, d.base, d.escenario), ...(d.miembros ?? []).map((m) => fila(F.miembroDe.replace("{nombre}", m.etiqueta).replace("{grupo}", d.etiqueta), m.base, m.escenario))]),
    ],
  };
}

/** Líneas del título de la tira: una si cabe en `ancho` (el título va en negrita) y, si no, dos de a lo más 24 caracteres. */
export function tituloTira(ancho: number): string[] {
  const t = F.composicion.titulo;
  const max = Math.floor(ancho / (CARACTER_FLUJO * 1.2));
  return t.length <= max ? [t] : envolverTexto(t, Math.min(max, 24));
}

/** Una sola fila: una muestra por destino (el color del dibujo) y la marca punteada de la base al final. */
export function leyendaFlujo(f: Pick<Flujo, "destinos">): { titulo?: string; items: ItemLeyenda[] }[] {
  return [{
    items: [
      ...f.destinos.map((d): ItemLeyenda => ({ id: d.id, texto: d.etiqueta, muestra: "relleno", color: d.color })),
      { id: "base", texto: F.leyenda.base, muestra: "base" },
    ],
  }];
}

/** Parte un texto en líneas de `max` caracteres a lo más sin cortar palabras (una palabra más larga queda sola). */
export function envolverTexto(texto: string, max: number): string[] {
  const lineas: string[] = [];
  for (const palabra of texto.split(" ")) {
    const ultima = lineas[lineas.length - 1];
    if (ultima !== undefined && ultima.length + 1 + palabra.length <= max) lineas[lineas.length - 1] = `${ultima} ${palabra}`;
    else lineas.push(palabra);
  }
  return lineas;
}

const luminancia = (hex: string): number => {
  const [r, g, b] = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255).map((c) => (c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4));
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
};
/** Color de texto legible sobre un relleno: oscuro sobre colores claros, claro sobre oscuros o translúcidos. */
export function colorTexto(relleno: string): string {
  if (!/^#[0-9a-f]{6}$/i.test(relleno)) return PALETA.fg;
  return luminancia(relleno) > 0.3 ? FONDO : PALETA.fg;
}
