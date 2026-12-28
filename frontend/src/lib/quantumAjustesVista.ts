// Resumen de los ajustes de DAI Quantum para la interfaz (D140): fichas del escenario, carreras alcanzadas, marcas del selector, textos de confirmación,
// la línea compacta bajo el deslizador y los ayudantes de la selección múltiple de carreras. Puro: sin React ni DOM.
import type { AfectaA, Alcance, CatalogoPrograma, FilaIngresoUnidad, PalancaDescriptor, ReferenciaHistorica, TipoPalanca, UnidadPalanca } from "./quantum";
import { formatoCifra, formatoDiferencia } from "./quantum";
import { claveDestino, etiquetaDestino, programasDelDestino, type ContextoAjustes, type GrupoCarreras } from "./quantumAjustes";
import {
  afectaEnviada, codigosDelAlcance, estaActiva, etiquetaAlcance, textoBandaObservada, textoLectura, textoPromedioReferencia, textoTasaResultante, todosLosAjustes, valorNumerico, ID_PRINCIPAL, type EstadoPalanca, type ParteAjuste,
} from "./quantumPalancas";
import { QUANTUM_TEXTOS } from "./quantumTextos";

const TXP = QUANTUM_TEXTOS.palancas;
const TXA = TXP.ajustes;

/** «Facultad de Educación» → «Fac. de Educación»: solo en las fichas; el nombre completo va en el título. */
export const abreviarFacultad = (texto: string): string => texto.replace(/^Facultad\b/, "Fac.");

const conSigno = (n: number): string => `${n > 0 ? "+" : n < 0 ? "−" : ""}${formatoCifra(Math.abs(n))}`;
const valorTexto = (tipo: TipoPalanca, p: Pick<ParteAjuste, "valor" | "unidad">): string => (tipo === "vacantes" ? conSigno(valorNumerico(p.valor)) : textoLectura(valorNumerico(p.valor), p.unidad));
/** « (eliminación)» o « (abandono)» cuando la variable actúa sobre una sola salida; vacío con «Ambas». */
const sufijoAfecta = (tipo: TipoPalanca, afecta: AfectaA | undefined): string => {
  const a = afectaEnviada(tipo, afecta).afecta;
  return a === undefined || a === "ambas" ? "" : ` (${TXP.afecta.sufijo[a]})`;
};
const carrerasTexto = (n: number): string => (n === 1 ? TXA.fichas.unaCarrera : TXA.fichas.n.replace("{n}", String(n)));

const DICE_CANTIDAD = /\b\d+ carreras?\b(?! más)/;

/** Un nombre largo en una sola línea: «Facultad» se abrevia y lo que pasa de `max` caracteres se corta con «…». */
export function acortar(texto: string, max: number): string {
  const t = abreviarFacultad(texto);
  return t.length > max ? `${t.slice(0, max - 1).trimEnd()}…` : t;
}
const MAX_DESTINO_FICHA = 32;

export interface Ficha {
  tipo: TipoPalanca; id: string; destino: Alcance | null; texto: string; titulo: string;
  /** Solo la variable y su valor («Retención +5 puntos»); el destino va en el grupo. */
  cuerpo: string;
  /** Clave, nombre corto y nombre completo del destino (la vista, para el ajuste principal). */
  claveDestino: string; destinoEtiqueta: string; destinoTitulo: string;
  /** El destino no tiene ninguna carrera dentro de la vista: el ajuste se guarda, pero no cuenta en las cifras. */
  fuera: boolean;
}

/** Una ficha por ajuste activo: «Retención +5 puntos · Fac. de Educación (7)»; el título lleva los nombres completos. */
export function fichasAjustes(estados: readonly EstadoPalanca[], ctx: ContextoAjustes): Ficha[] {
  return todosLosAjustes(estados).filter(estaActiva).map((a) => {
    const n = programasDelDestino(a.destino, ctx).size;
    const completo = a.destino ? etiquetaDestino(a.destino, ctx.catalogo) : etiquetaAlcance(ctx.vista, ctx.catalogo);
    const cuerpo = (nombre: string, ref: string, val: string) => (a.referencia ? `${nombre}: ${ref}` : `${nombre} ${val}${sufijoAfecta(a.tipo, a.afecta)}`);
    const ref = a.referencia ? TXP.referencia.enLinea[a.referencia] : "";
    const val = a.referencia ? "" : valorTexto(a.tipo, a);
    const corto = cuerpo(TXP.nombresCortos[a.tipo], ref, val);
    const largo = cuerpo(TXP.nombres[a.tipo], ref, val);
    const destinoCorto = a.destino ? abreviarFacultad(completo) : completo;
    // Con una referencia (texto más largo) un destino de carreras dice cuántas son, en vez de repetir su etiqueta.
    const texto = a.referencia && a.destino?.tipo === "carreras" ? `${corto}${TXA.separador}${carrerasTexto(n)}` : `${corto}${TXA.separador}${destinoCorto}${a.destino?.tipo === "facultad" ? ` (${n})` : ""}`;
    // «(n carreras)» solo si la etiqueta no dice ya cuántas son.
    const titulo = `${largo}${TXA.separador}${completo}${a.destino && !DICE_CANTIDAD.test(completo) ? ` (${carrerasTexto(n)})` : ""}`;
    const enVista = new Set(codigosDelAlcance(ctx.catalogo, ctx.vista));
    const fuera = a.destino !== null && !codigosDelAlcance(ctx.catalogo, a.destino).some((c) => enVista.has(c));
    const destinoTitulo = a.destino && !DICE_CANTIDAD.test(completo) ? `${completo} (${carrerasTexto(n)})` : completo;
    return { tipo: a.tipo, id: a.id, destino: a.destino, texto, titulo, cuerpo: corto, claveDestino: claveDestino(a.destino ?? ctx.vista), destinoEtiqueta: acortar(completo, MAX_DESTINO_FICHA), destinoTitulo, fuera };
  });
}

/** Cada carrera con los ajustes activos que la alcanzan (el principal alcanza a todas las de la vista). */
export function mapaAlcanzados(estados: readonly EstadoPalanca[], ctx: ContextoAjustes): Map<string, string[]> {
  const mapa = new Map<string, string[]>();
  const fichas = fichasAjustes(estados, ctx);
  const activos = todosLosAjustes(estados).filter(estaActiva);
  activos.forEach((a, i) => {
    for (const c of programasDelDestino(a.destino, ctx)) mapa.set(c, [...(mapa.get(c) ?? []), fichas[i].texto]);
  });
  return mapa;
}

/** Los ajustes que alcanzan una fila de la tabla por facultad y carrera: una facultad, si alcanzan a cualquiera de sus carreras. */
export function ajustesDeFila(u: Pick<FilaIngresoUnidad, "tipo" | "codigo" | "nombre">, mapa: ReadonlyMap<string, string[]>, catalogo: readonly CatalogoPrograma[]): string[] {
  if (u.tipo === "carrera") return mapa.get(u.codigo) ?? [];
  return [...new Set(catalogo.filter((p) => p.facultad === u.nombre).flatMap((p) => mapa.get(p.cod_programa) ?? []))];
}

/** Carreras y facultades que ya tienen un ajuste adicional activo de la variable (menos el que se está editando), para marcarlas en el selector. */
export function marcasDelSelector(estados: readonly EstadoPalanca[], tipo: TipoPalanca, ctx: ContextoAjustes, excluirId: string | null): { carreras: Set<string>; facultades: Set<string> } {
  const carreras = new Set<string>();
  for (const a of todosLosAjustes(estados)) {
    if (a.tipo !== tipo || a.id === ID_PRINCIPAL || a.id === excluirId || !estaActiva(a)) continue;
    for (const c of programasDelDestino(a.destino, ctx)) carreras.add(c);
  }
  const facultades = new Set(ctx.catalogo.filter((p) => carreras.has(p.cod_programa) && p.facultad !== null).map((p) => p.facultad as string));
  return { carreras, facultades };
}

/** «Agregado: Retención +5 puntos en Fac. de Educación (7 carreras).»; sin valor (0) se omite. */
export function textoCambioAjuste(accion: "agregado" | "quitado" | "destino", tipo: TipoPalanca, parte: Pick<ParteAjuste, "valor" | "unidad" | "afecta"> & { referencia?: ReferenciaHistorica | null }, destino: Alcance | null, ctx: ContextoAjustes): string {
  const activo = !!parte.referencia || valorNumerico(parte.valor) !== 0;
  const nombre = TXP.nombresCortos[tipo];
  const cuerpo = !activo ? nombre : parte.referencia ? `${nombre}: ${TXP.referencia.enLinea[parte.referencia]}` : `${nombre} ${valorTexto(tipo, parte)}${sufijoAfecta(tipo, parte.afecta)}`;
  const lugar = destino ? abreviarFacultad(etiquetaDestino(destino, ctx.catalogo)) : etiquetaAlcance(ctx.vista, ctx.catalogo);
  const n = destino?.tipo === "facultad" ? ` (${TXA.cambio.carreras.replace("{n}", String(programasDelDestino(destino, ctx).size))})` : "";
  return `${TXA.cambio[accion]}: ${cuerpo} ${TXA.cambio.en} ${lugar}${n}.`;
}

// ---- Línea compacta bajo el deslizador ----
export interface ParamsLinea {
  d: PalancaDescriptor; dv: PalancaDescriptor; valor: number; unidad: UnidadPalanca; referencia: ReferenciaHistorica | null;
  limites: { min: number; max: number } | null; nombreAlcance: string;
  /** D141: con una sola salida elegida no hay franja observada (la historia guarda las dos juntas). */
  afecta?: AfectaA;
}

/** «UCN 93 % → 98 % · observado −2,4 a +2,7 · rango ±20 puntos» y, para el tooltip y los lectores de pantalla, las frases completas. */
export function lineaResumen(p: ParamsLinea): { texto: string; detalle: string } {
  const L = TXP.linea;
  const tasaCompleta = p.referencia ? textoPromedioReferencia(p.dv, p.referencia, p.nombreAlcance) : textoTasaResultante(p.dv, p.valor, p.nombreAlcance);
  // En la línea se muestra el nombre del alcance acortado; el completo queda en el detalle (tooltip y lectores de pantalla).
  const alc = acortar(p.nombreAlcance, 28);
  const tasaCorta = p.referencia ? textoPromedioReferencia(p.dv, p.referencia, alc) : textoTasaResultante(p.dv, p.valor, alc);
  const tasa = tasaCorta && !p.referencia ? tasaCorta.replace(/^([^:]*): /, "$1 ") : tasaCorta;
  const h = p.afecta && p.afecta !== "ambas" ? null : (p.dv.historico ?? null);
  const banda = h ? L.observado.replace("{min}", formatoDiferencia(h.minimo, null)).replace("{max}", formatoDiferencia(h.maximo, null)) + (h.poco_firme ? L.pocoFirme : "") : null;
  const unidad = TXP.unidades[p.unidad];
  const porCarrera = p.unidad === "absoluto" ? ` ${L.rangoPorCarrera}` : "";
  const rango = p.limites
    ? (p.limites.min === -p.limites.max ? L.rango.replace("{max}", formatoCifra(p.limites.max)) : L.rangoAsimetrico.replace("{min}", formatoCifra(p.limites.min)).replace("{max}", formatoCifra(p.limites.max))).replace("{unidad}", unidad) + porCarrera
    : null;
  const rangoLargo = p.limites
    ? (p.unidad === "absoluto" ? TXP.rangoPorCarrera : TXP.rango).replace("{min}", formatoCifra(p.limites.min)).replace("{max}", formatoCifra(p.limites.max)).replace("{unidad}", unidad)
    : null;
  if (p.d.tipo === "titulacion") return lineaTitulacion(p, rango, rangoLargo);
  const detalle = [tasaCompleta, h ? `${textoBandaObservada(h, p.unidad)}. ${TXP.banda.pandemia}` : null, rangoLargo].filter((x): x is string => !!x).map((x) => x.replace(/\.$/, "")).join(". ");
  return { texto: [tasa, banda, rango].filter(Boolean).join(L.separador), detalle };
}

/** Titulación: «De cada 100 egresados, 62,5 → 67,5 se titulan. · rango ±20 puntos»; el detalle suma lo que significa. Sin tasa base, solo el rango. */
function lineaTitulacion(p: ParamsLinea, rango: string | null, rangoLargo: string | null): { texto: string; detalle: string } {
  const base = p.dv.base;
  const cifra = base == null ? null : p.valor === 0 ? formatoCifra(base) : `${formatoCifra(base)} → ${formatoCifra(Math.min(100, Math.max(0, base + p.valor)))}`;
  const frase = cifra === null ? null : TXP.titulacion.linea.replace("{x}", cifra);
  const texto = [frase, rango].filter(Boolean).join(TXP.linea.separador);
  return { texto, detalle: [frase, TXP.titulacion.ayuda, rangoLargo].filter(Boolean).join(" ") };
}

// ---- Selección múltiple de carreras ----
export const estadoGrupo = (g: GrupoCarreras, sel: ReadonlySet<string>): "todas" | "algunas" | "ninguna" => {
  const n = g.carreras.filter((c) => sel.has(c.cod)).length;
  return n === 0 ? "ninguna" : n === g.carreras.length ? "todas" : "algunas";
};

/** Marca o desmarca todas las carreras (visibles) de un grupo sin tocar el resto de la selección. */
export function alternarGrupo(sel: ReadonlySet<string>, g: GrupoCarreras, marcar: boolean): Set<string> {
  const s = new Set(sel);
  for (const c of g.carreras) { if (marcar) s.add(c.cod); else s.delete(c.cod); }
  return s;
}

/** Suma a la selección todas las carreras que muestra la lista (respeta el filtro de búsqueda). */
export const marcarVisibles = (sel: ReadonlySet<string>, grupos: readonly GrupoCarreras[]): Set<string> => new Set([...sel, ...grupos.flatMap((g) => g.carreras.map((c) => c.cod))]);

// ---- Nombre del escenario ----
const MAX_NOMBRE_SUGERIDO = 60;
const MAX_NOMBRE = 120;
const REFERENCIA_CORTA: Record<ReferenciaHistorica, string> = { mejor: "mejor año", peor: "peor año", reciente: "últimos 3 años" };

/** Nombre propuesto con las variables activas y la vista: «Retención +5 · 3 carreras», «Vacantes +5, Retención +5 · UCN»; sin variables, el nombre por defecto. */
export function nombreSugerido(estados: readonly EstadoPalanca[], ctx: ContextoAjustes, porDefecto: string): string {
  const activos = todosLosAjustes(estados).filter(estaActiva);
  if (activos.length === 0) return porDefecto;
  const cuerpoDe = (a: (typeof activos)[number]) => {
    const nombre = TXP.nombresCortos[a.tipo];
    return a.referencia ? `${nombre} ${REFERENCIA_CORTA[a.referencia]}` : `${nombre} ${conSigno(valorNumerico(a.valor))}${sufijoAfecta(a.tipo, a.afecta)}`;
  };
  const destinos = new Set(activos.map((a) => claveDestino(a.destino ?? ctx.vista)));
  let nombre: string;
  if (destinos.size === 1) {
    // Every change points to one place: the view, or a single destino.
    const d = activos[0].destino && claveDestino(activos[0].destino) !== claveDestino(ctx.vista) ? activos[0].destino : null;
    nombre = `${activos.map(cuerpoDe).join(", ")}${TXA.separador}${d ? abreviarFacultad(etiquetaDestino(d, ctx.catalogo)) : etiquetaAlcance(ctx.vista, ctx.catalogo)}`;
  } else {
    // Several places: each variable once (with its value only when it is the same everywhere) and how many carreras it reaches.
    const tipos = [...new Set(activos.map((a) => a.tipo))];
    const partes = tipos.map((t) => {
      const cuerpos = new Set(activos.filter((a) => a.tipo === t).map(cuerpoDe));
      return cuerpos.size === 1 ? [...cuerpos][0] : TXP.nombresCortos[t];
    });
    const carreras = new Set(activos.flatMap((a) => [...programasDelDestino(a.destino, ctx)]));
    const cuantas = carreras.size === 1 ? TXA.fichas.unaCarrera : TXA.fichas.n.replace("{n}", String(carreras.size));
    nombre = `${partes.join(", ")}${TXA.separador}${cuantas}`;
  }
  return nombre.length > MAX_NOMBRE_SUGERIDO ? `${nombre.slice(0, MAX_NOMBRE_SUGERIDO - 1)}…` : nombre;
}

/** Un nombre que no está en uso (sin distinguir mayúsculas ni espacios en los bordes): si lo está, agrega « (2)», « (3)»… al nombre sin su numeración. */
/** A name is automatic when it is the suggestion, possibly with the « (n)» that nombreUnico adds; it then follows the variables. */
export function esNombreSugerido(nombre: string, sugerido: string): boolean {
  return nombre.trim().replace(/ \(\d+\)$/, "") === sugerido.trim();
}

export function nombreUnico(nombre: string, existentes: readonly string[]): string {
  const norm = (t: string) => t.trim().toLowerCase();
  const usados = new Set(existentes.map(norm));
  const limpio = nombre.trim();
  if (!usados.has(norm(limpio))) return limpio;
  const base = limpio.replace(/ \(\d+\)$/, "");
  for (let n = 2; ; n++) {
    const sufijo = ` (${n})`;
    const candidato = `${base.slice(0, MAX_NOMBRE - sufijo.length)}${sufijo}`;
    if (!usados.has(norm(candidato))) return candidato;
  }
}

export interface GrupoFichas { clave: string; etiqueta: string; titulo: string; fuera: boolean; fichas: Ficha[] }

/** Las fichas agrupadas por destino, en el orden en que aparece cada uno: una línea por destino con sus variables. */
export function gruposDeFichas(fichas: readonly Ficha[]): GrupoFichas[] {
  const grupos = new Map<string, GrupoFichas>();
  for (const f of fichas) {
    const g = grupos.get(f.claveDestino) ?? { clave: f.claveDestino, etiqueta: f.destinoEtiqueta, titulo: f.destinoTitulo, fuera: f.fuera, fichas: [] };
    g.fichas.push(f);
    grupos.set(f.claveDestino, g);
  }
  return [...grupos.values()];
}
