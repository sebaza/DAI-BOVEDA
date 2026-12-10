// Lógica pura del flujo del ingreso por arancel de DAI Quantum: el arancel facturado de la cohorte (suma de sus semestres; en «porcentaje», como parte del arancel facturado de la base) hacia sus destinos
// (quién lo paga y lo que la UCN no percibe), con su geometría (nodos, cintas, etiquetas sin choques) y la tira «Composición del arancel facturado (%)». Sin React ni DOM.
import type { RadiografiaIngresos } from "./quantum";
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
  const pagadores = r.pagadores_ingreso.map((id, i) => dest(id, id === "saldo" ? F.saldo : nombre(id), COLOR_PAGADOR[id] ?? PALETA.neutro, ingB[i], ingE[i]));
  const posicion = (id: string): number => { const k = ORDEN_PAGADORES.indexOf(id); return k < 0 ? ORDEN_PAGADORES.length : k; };
  const ordenados = [...pagadores].sort((a, b) => posicion(a.id) - posicion(b.id));
  const miembros = r.pagadores_no_percibido.map((id, i): MiembroFlujo => ({ id, etiqueta: nombre(id), base: npB[i], escenario: npE[i] }));
  const noPercibido = dest("noPercibido", F.noPercibido, COLOR_CASCADA.resta, suma(npB), suma(npE), miembros);
  const destinos = [...ordenados, noPercibido].filter((d) => d.base > 0 || d.escenario > 0);
  const facturadoBase = suma(destinos.map((d) => d.base));
  const facturadoEscenario = suma(destinos.map((d) => d.escenario));
  return { unidad: textoUnidad(r.unidad, modo), facturadoBase, facturadoEscenario, destinos, hayCambios: destinos.some((d) => d.cambia), modo };
}

// ---- Geometría ----
export const DISENO_FLUJO = {
  alto: 220, margenSup: 4, huecoNodos: 6, anchoNodo: 10, anchoIzq: 108, anchoEtiquetas: 210, sepEtiqueta: 8, altoMinimo: 2, anchoMinimo: 440, lineaAlto: 16, separacionMinima: 14, maxCaracteresLinea: 34,
} as const;

export interface NodoFlujo {
  id: string; color: string; x: number; ancho: number; y: number; alto: number;
  /** Borde inferior de la base (la marca punteada): coincide con `y + alto` si base y escenario son iguales. */
  yBase: number; altoBase: number;
  /** Se dibuja con el alto mínimo (diminuto o solo existe en la base). */
  minimo: boolean;
}
export interface CintaFlujo { id: string; color: string; d: string; y: number; alto: number }
export interface EtiquetaFlujo {
  ids: string[]; agrupada: boolean; nombre: string; monto: string; delta: string | null; signo: -1 | 0 | 1;
  /** Una línea («Nombre  monto») o dos (nombre; monto y diferencia). */
  lineas: 1 | 2;
  /** Centro vertical y alto del bloque; `y0`–`y1` es el tramo de nodos que nombra. */
  x: number; y: number; alto: number; y0: number; y1: number;
}
export interface OrigenFlujo { x: number; ancho: number; y: number; alto: number; nombre: string; monto: string; base: string | null }
export interface GeometriaFlujo { ancho: number; alto: number; origen: OrigenFlujo; nodos: NodoFlujo[]; cintas: CintaFlujo[]; etiquetas: EtiquetaFlujo[] }

const monto = (n: number, modo: ModoCohorte): string => cifraMonto(n, modo);

/** Lo que sigue del dibujo para un ancho disponible (nunca menos del mínimo: por debajo, el dibujo se desplaza). */
export function geometriaFlujo(f: Flujo, anchoDisponible: number): GeometriaFlujo {
  const D = DISENO_FLUJO;
  const modo = f.modo ?? "reales";
  const ancho = anchoDisponible > D.anchoMinimo ? anchoDisponible : D.anchoMinimo;
  const n = f.destinos.length;
  const xNodo = ancho - D.anchoEtiquetas - D.sepEtiqueta - D.anchoNodo;
  const vacio: GeometriaFlujo = { ancho, alto: D.alto, origen: { x: D.anchoIzq, ancho: D.anchoNodo, y: D.alto / 2, alto: 0, nombre: F.facturado, monto: monto(0, modo), base: null }, nodos: [], cintas: [], etiquetas: [] };
  if (n === 0) return vacio;

  const total = f.facturadoEscenario;
  const diminuto = (v: number): boolean => total <= 0 || v / total < UMBRAL_DIMINUTO;
  const nDiminutos = f.destinos.filter((d) => diminuto(d.escenario)).length;
  const util = D.alto - 2 * D.margenSup - D.huecoNodos * (n - 1);
  const escala = total > 0 ? Math.max(0, util - D.altoMinimo * nDiminutos) / total : 0;
  const altura = (v: number): number => (v <= 0 ? 0 : diminuto(v) ? Math.max(v * escala, D.altoMinimo) : v * escala);

  const altos = f.destinos.map((d) => Math.max(altura(d.escenario), D.altoMinimo * (d.escenario <= 0 ? 1 : 0)));
  const sumaAltos = suma(altos);
  const pila = sumaAltos + D.huecoNodos * (n - 1);
  const yPila = D.margenSup + Math.max(0, (D.alto - 2 * D.margenSup - pila) / 2);
  const yOrigen = yPila + (pila - sumaAltos) / 2;

  let yDer = yPila;
  let yIzq = yOrigen;
  const xIzq = D.anchoIzq + D.anchoNodo;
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
    ancho, alto: D.alto,
    origen: { x: D.anchoIzq, ancho: D.anchoNodo, y: yOrigen, alto: sumaAltos, nombre: F.facturado, monto: monto(f.facturadoEscenario, modo), base: Math.abs(f.facturadoEscenario - f.facturadoBase) >= MINIMO_CAMBIO_FLUJO ? monto(f.facturadoBase, modo) : null },
    nodos, cintas, etiquetas: etiquetarFlujo(f, nodos, ancho, modo),
  };
}

function lineasDe(nombre: string, texto: string, delta: string | null): 1 | 2 {
  return delta === null && nombre.length + 2 + texto.length <= DISENO_FLUJO.maxCaracteresLinea ? 1 : 2;
}

/** Una etiqueta por destino en el centro de su nodo; si dos chocan se unen en «Otros (n)» hasta que ninguna choque, y al final se corre lo que haga falta. */
function etiquetarFlujo(f: Flujo, nodos: NodoFlujo[], ancho: number, modo: ModoCohorte): EtiquetaFlujo[] {
  const D = DISENO_FLUJO;
  const x = ancho - D.anchoEtiquetas;
  const construir = (idx: number[]): EtiquetaFlujo => {
    const ds = idx.map((i) => f.destinos[i]);
    const y0 = nodos[idx[0]].y;
    const y1 = nodos[idx[idx.length - 1]].y + nodos[idx[idx.length - 1]].alto;
    const base = suma(ds.map((d) => d.base));
    const esc = suma(ds.map((d) => d.escenario));
    const agrupada = ds.length > 1;
    const delta = Math.abs(esc - base) >= MINIMO_CAMBIO_FLUJO ? diferenciaMonto(base, esc, modo) : null;
    const unidos = ds.map((d) => d.corto).join(" + ");
    const nombre = !agrupada ? ds[0].etiqueta : unidos.length <= D.maxCaracteresLinea ? unidos : F.otros.replace("{n}", String(ds.length));
    const texto = monto(esc, modo);
    const lineas = lineasDe(nombre, texto, delta);
    return { ids: ds.map((d) => d.id), agrupada, nombre, monto: texto, delta, signo: delta === null ? 0 : esc > base ? 1 : -1, lineas, x, y: (y0 + y1) / 2, alto: lineas * D.lineaAlto, y0, y1 };
  };
  const necesita = (a: EtiquetaFlujo, b: EtiquetaFlujo): number => Math.max(D.separacionMinima, (a.alto + b.alto) / 2);

  let grupos: number[][] = f.destinos.map((_, i) => [i]);
  let etiquetas = grupos.map(construir);
  for (;;) {
    const k = etiquetas.findIndex((e, i) => i > 0 && e.y - etiquetas[i - 1].y < necesita(etiquetas[i - 1], e));
    if (k < 0) break;
    grupos = [...grupos.slice(0, k - 1), [...grupos[k - 1], ...grupos[k]], ...grupos.slice(k + 1)];
    etiquetas = grupos.map(construir);
  }
  // Dos grupos con el mismo «Otros (n)» no se distinguen: esos se nombran con sus integrantes aunque ocupen dos líneas.
  const repetidos = new Set(etiquetas.map((e) => e.nombre).filter((n, i, a) => a.indexOf(n) !== i));
  etiquetas = etiquetas.map((e) => {
    if (!e.agrupada || !repetidos.has(e.nombre)) return e;
    const nombre = e.ids.map((id) => f.destinos.find((d) => d.id === id)!.corto).join(" + ");
    const lineas = lineasDe(nombre, e.monto, e.delta);
    return { ...e, nombre, lineas, alto: lineas * D.lineaAlto };
  });
  // Ajuste final: dentro del lienzo y con la separación pedida (hacia abajo y, si no cabe, hacia arriba).
  etiquetas.forEach((e) => { e.y = Math.min(Math.max(e.y, e.alto / 2), D.alto - e.alto / 2); });
  for (let i = 1; i < etiquetas.length; i++) etiquetas[i].y = Math.max(etiquetas[i].y, etiquetas[i - 1].y + necesita(etiquetas[i - 1], etiquetas[i]));
  const ultimo = etiquetas[etiquetas.length - 1];
  if (ultimo && ultimo.y + ultimo.alto / 2 > D.alto) {
    ultimo.y = D.alto - ultimo.alto / 2;
    for (let i = etiquetas.length - 2; i >= 0; i--) etiquetas[i].y = Math.min(etiquetas[i].y, etiquetas[i + 1].y - necesita(etiquetas[i], etiquetas[i + 1]));
  }
  return etiquetas;
}

// ---- «Composición del arancel facturado (%)» ----
export const DISENO_TIRA = { anchoRotulo: 64, caracter: 7.2, relleno: 8 } as const;
export interface SegmentoTira { id: string; color: string; corto: string; /** «Estado 42 %»; «Familia <1 %». */ texto: string; /** Entero de 0 a 100, por mayor resto. */ parte: number; exacto: number; x: number; ancho: number; dentro: boolean }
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
      const s: SegmentoTira = { id: d.id, color: d.color, corto: d.corto, texto, parte: partes[i], exacto: ex[i], x, ancho: w, dentro: w >= texto.length * D.caracter + D.relleno };
      x += w;
      return s;
    });
  };
  const escenario = armar(exE);
  return { escenario, base: mostrarBase ? armar(exB) : [], mostrarBase, anchoBarra, resto: escenario.filter((s) => !s.dentro && s.ancho > 0).map((s) => s.texto).join(" · ") };
}

// ---- Textos y tabla accesible ----
/** `cohorte`: la frase de la cohorte (`descripcionCohorte`); sin ella, la cohorte como porcentaje de los ingresos base. */
export function textoAriaFlujo(f: Pick<Flujo, "destinos">, cohorte: string = QUANTUM_TEXTOS.radiografia.cohorte.porcentaje): string {
  return F.aria.replace("{cohorte}", cohorte).replace("{n}", String(f.destinos.length));
}
export function textoAriaComposicion(p: Pick<ComposicionArancel, "escenario" | "mostrarBase">): string {
  return `${F.composicion.aria} ${p.escenario.map((s) => s.texto).join(", ")}.${p.mostrarBase ? ` ${F.composicion.conBase}` : ""}`;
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

/** Una sola fila: una muestra por destino (el color del dibujo) y la marca punteada de la base al final. */
export function leyendaFlujo(f: Pick<Flujo, "destinos">): { titulo?: string; items: ItemLeyenda[] }[] {
  return [{
    items: [
      ...f.destinos.map((d): ItemLeyenda => ({ id: d.id, texto: d.corto, muestra: "relleno", color: d.color })),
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
