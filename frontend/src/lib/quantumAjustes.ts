// Lógica pura de los ajustes por destino de DAI Quantum (D140): cada variable tiene un ajuste principal (todo el alcance de la vista) y los adicionales
// que se quieran, cada uno con su destino (facultades o unidades, o carreras). Aquí viven las operaciones sobre la lista, los destinos y las reglas
// (bloqueo entre vacantes y matrícula nueva, superposición, sumas contables). Sin React ni DOM.
import type { Alcance, Aplicacion, CatalogoPrograma, PalancaDescriptor, TipoPalanca } from "./quantum";
import { PALANCAS_CONTABLES, formatoCifra } from "./quantum";
import {
  ID_PRINCIPAL, aplicacionDe, destinoEfectivo, ajustarAnio, ajustesDe, codigosDelAlcance, estaActiva, etiquetaAlcance, textoLectura, textoReferenciaActiva, todosLosAjustes, valorNumerico,
  type Ajuste, type AjusteDeLista, type EstadoPalanca, type ParteAjuste,
} from "./quantumPalancas";
import { QUANTUM_TEXTOS } from "./quantumTextos";

const TXP = QUANTUM_TEXTOS.palancas;
const TXA = TXP.ajustes;

/** Máximo de palancas que acepta el motor en un escenario (`MAX_PALANCAS`). */
export const MAX_AJUSTES = 50;
/** Variables de tasa: dos ajustes sobre la misma carrera multiplican sus factores. */
const VARIABLES_DE_TASA: readonly TipoPalanca[] = ["retencion_primer_anio", "salida_posterior", "egreso_oportuno", "titulacion"];

/** Lo que las reglas necesitan saber del escenario: el catálogo, el alcance de la vista y los años proyectados. */
export interface ContextoAjustes { catalogo: readonly CatalogoPrograma[]; vista: Alcance; anios: readonly number[] }

const normalizar = (t: string): string => t.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase().trim();
const ES = (a: string, b: string): number => a.localeCompare(b, "es");

// ---- Operaciones sobre la lista de ajustes ----
/** Ajustes que ocupan el cupo del motor: cada variable cuenta una vez (su principal, que se puede activar) más todos sus ajustes adicionales. */
export const totalAjustes = (estados: readonly EstadoPalanca[]): number => estados.reduce((n, e) => n + 1 + (e.extras?.length ?? 0), 0);

export const puedeAgregarAjuste = (estados: readonly EstadoPalanca[]): boolean => totalAjustes(estados) < MAX_AJUSTES;

/** Identificador libre para un ajuste adicional (`a1`, `a2`...). */
export function siguienteIdAjuste(estados: readonly EstadoPalanca[]): string {
  const usados = estados.flatMap((e) => (e.extras ?? []).map((x) => Number(/^a(\d+)$/.exec(x.id)?.[1] ?? 0)));
  return `a${Math.max(0, ...usados) + 1}`;
}

/** Suma un ajuste adicional (inactivo, en 0) a una variable. Con el cupo lleno devuelve la misma lista. */
export function agregarAjuste(estados: EstadoPalanca[], tipo: TipoPalanca, destino: Alcance): EstadoPalanca[] {
  if (!puedeAgregarAjuste(estados)) return estados;
  const id = siguienteIdAjuste(estados);
  return estados.map((e) => (e.tipo === tipo
    ? { ...e, extras: [...(e.extras ?? []), { id, destino: { tipo: destino.tipo, valores: [...destino.valores] }, valor: "0", unidad: e.unidad, modo: "inmediata" as const, desde: null, hasta: null, referencia: null }] }
    : e));
}

/** Agrega un ajuste adicional ya con su valor (lo usa «Agregar al escenario» de la comparación). Con el cupo lleno devuelve la misma lista. */
export function agregarAjusteConValor(estados: EstadoPalanca[], tipo: TipoPalanca, destino: Alcance, parte: Partial<ParteAjuste>): EstadoPalanca[] {
  const con = agregarAjuste(estados, tipo, destino);
  if (con === estados) return estados;
  const id = con.find((e) => e.tipo === tipo)!.extras!.at(-1)!.id;
  return cambiarAjuste(con, tipo, id, parte);
}

export type ParcheAjuste = Partial<ParteAjuste> & { destino?: Alcance };

/** Cambia un ajuste: el principal (`ID_PRINCIPAL`) o uno adicional. Al cambiar el destino de vacantes su valor vuelve a 0, porque los tramos son los del destino. */
export function cambiarAjuste(estados: EstadoPalanca[], tipo: TipoPalanca, id: string, parche0: ParcheAjuste): EstadoPalanca[] {
  // La referencia histórica guarda las dos salidas juntas: elegir una sola salida la deja en «Manual» (D141).
  const parche: ParcheAjuste = parche0.afecta !== undefined && parche0.afecta !== "ambas" && parche0.referencia === undefined ? { ...parche0, referencia: null } : parche0;
  return estados.map((e) => {
    if (e.tipo !== tipo) return e;
    if (id === ID_PRINCIPAL) { const { destino: _destino, ...resto } = parche; return { ...e, ...resto }; }
    return {
      ...e,
      extras: (e.extras ?? []).map((x) => {
        if (x.id !== id) return x;
        const cambiaDestino = parche.destino !== undefined && claveDestino(parche.destino) !== claveDestino(x.destino);
        return { ...x, ...parche, ...(cambiaDestino && tipo === "vacantes" && parche.valor === undefined ? { valor: "0" } : {}) } as Ajuste;
      }),
    };
  });
}

export function quitarAjuste(estados: EstadoPalanca[], tipo: TipoPalanca, id: string): EstadoPalanca[] {
  return estados.map((e) => (e.tipo === tipo ? { ...e, extras: (e.extras ?? []).filter((x) => x.id !== id) } : e));
}

// ---- Destinos ----
/** Facultades y unidades (escuelas, institutos) de las carreras del alcance de la vista, en orden alfabético. */
export function facultadesDelAlcance(catalogo: readonly CatalogoPrograma[], vista: Alcance): string[] {
  const enVista = new Set(codigosDelAlcance(catalogo, vista));
  return [...new Set(catalogo.filter((p) => enVista.has(p.cod_programa) && p.facultad !== null).map((p) => p.facultad as string))].sort(ES);
}

export interface CarreraElegible { cod: string; nombre: string }
export interface GrupoCarreras { facultad: string; carreras: CarreraElegible[] }

/** Carreras del alcance de la vista agrupadas por facultad; las que no tienen facultad van al final. */
export function carrerasPorFacultad(catalogo: readonly CatalogoPrograma[], vista: Alcance): GrupoCarreras[] {
  const enVista = new Set(codigosDelAlcance(catalogo, vista));
  const grupos = new Map<string, CarreraElegible[]>();
  for (const p of catalogo) {
    if (!enVista.has(p.cod_programa)) continue;
    const clave = p.facultad ?? "";
    grupos.set(clave, [...(grupos.get(clave) ?? []), { cod: p.cod_programa, nombre: p.nombre ?? p.cod_programa }]);
  }
  return [...grupos.entries()]
    .sort(([a], [b]) => (a === "" ? 1 : b === "" ? -1 : ES(a, b)))
    .map(([facultad, carreras]) => ({ facultad: facultad || TXA.sinFacultad, carreras: carreras.sort((x, y) => ES(x.nombre, y.nombre)) }));
}

/** Filtra por nombre, código o facultad, sin distinguir mayúsculas ni tildes; una facultad que coincide muestra todas sus carreras. Sin texto, todo. */
export function filtrarCarreras(grupos: readonly GrupoCarreras[], texto: string): GrupoCarreras[] {
  const q = normalizar(texto);
  if (q === "") return [...grupos];
  return grupos.flatMap((g) => {
    if (normalizar(g.facultad).includes(q)) return [g];
    const carreras = g.carreras.filter((c) => normalizar(c.nombre).includes(q) || normalizar(c.cod).includes(q));
    return carreras.length > 0 ? [{ ...g, carreras }] : [];
  });
}

/** Un destino adicional es una lista no vacía de facultades o de carreras. */
export const destinoValido = (d: Alcance | null): d is Alcance => d !== null && (d.tipo === "facultad" || d.tipo === "carreras") && d.valores.length > 0;

/** «Todo el alcance», «Facultad de Medicina», «2 facultades», «3 carreras». */
export const etiquetaDestino = (destino: Alcance | null, catalogo: readonly CatalogoPrograma[]): string => (destino === null ? TXA.destinoTodo : etiquetaAlcance(destino, catalogo));

/** Clave estable de un alcance (no depende del orden de sus valores): sirve de caché de `base(alcance)`. */
export const claveDestino = (a: Alcance): string => `${a.tipo}|${[...a.valores].sort().join("\u0000")}`;

/** Clave estable de la vista (no depende del orden de sus valores). */
export const claveVista = (a: Alcance): string => claveDestino(a);

/** La vista está lista para calcular: UCN, o al menos un valor elegido. */
export const alcanceCompleto = (a: Alcance): boolean => a.tipo === "ucn" || a.valores.length > 0;

/** Parámetros de `base(tipo, valor)` para la vista: la lista separada por comas; con un nombre de facultad con coma, los códigos de sus carreras. */
export function parametrosBaseVista(vista: Alcance, catalogo: readonly CatalogoPrograma[]): { tipo: Alcance["tipo"]; valor: string } {
  return parametrosBase(destinoEfectivo(vista, catalogo, { tipo: "ucn", valores: [] }));
}

/** Parámetros de `base(tipo, valor)` para un destino: el servicio recibe los valores separados por coma. */
export const parametrosBase = (a: Alcance): { tipo: Alcance["tipo"]; valor: string } => ({ tipo: a.tipo, valor: a.valores.join(",") });

/**
 * Al cambiar el alcance de la vista, los cambios puestos en la vista anterior se quedan con sus carreras: cada ajuste principal activo pasa a ser un
 * ajuste adicional con la vista anterior como destino, y el principal vuelve a 0. Si la vista nueva coincide exactamente con el destino de un ajuste
 * adicional (mismo tipo y mismo conjunto de valores), ese ajuste vuelve a ser el principal, así que A → B → A muestra de nuevo lo de A. Los ajustes
 * fuera de la vista nueva se conservan (solo lo que cae dentro de la vista cuenta en las cifras). Un ajuste de vacantes cuyo destino queda en parte
 * dentro y en parte fuera de la vista nueva vuelve a 0, porque sus tramos dependen del alcance. `movidos`: cuántos principales se guardaron.
 */
export function reubicarAjustes(estados: EstadoPalanca[], catalogo: readonly CatalogoPrograma[], vistaVieja: Alcance, vistaNueva: Alcance): { estados: EstadoPalanca[]; movidos: number } {
  if (claveVista(vistaVieja) === claveVista(vistaNueva)) return { estados, movidos: 0 };
  const enVista = new Set(codigosDelAlcance(catalogo, vistaNueva));
  const parcial = (d: Alcance): boolean => {
    const cods = codigosDelAlcance(catalogo, d);
    const dentro = cods.filter((c) => enVista.has(c)).length;
    return dentro > 0 && dentro < cods.length;
  };
  const destinoViejo: Alcance = { tipo: vistaVieja.tipo, valores: [...vistaVieja.valores] };
  const claveNueva = claveVista(vistaNueva);
  let trabajo = estados;
  let movidos = 0;
  const resultado = estados.map((e0) => {
    let e: EstadoPalanca = e0;
    if (estaActiva(e)) {
      const { tipo: _t, extras: _x, ...parte } = e;
      const id = siguienteIdAjuste(trabajo);
      e = { ...e, valor: "0", referencia: null, afecta: "ambas", modo: "inmediata", desde: null, hasta: null, extras: [...(e.extras ?? []), { ...parte, id, destino: destinoViejo }] };
      trabajo = trabajo.map((t) => (t.tipo === e.tipo ? e : t));
      movidos += 1;
    }
    let extras = e.extras ?? [];
    if (e.tipo === "vacantes") extras = extras.map((x) => (parcial(x.destino) ? { ...x, valor: "0" } : x));
    const k = extras.findIndex((x) => claveDestino(x.destino) === claveNueva);
    if (k >= 0) {
      const { id: _id, destino: _d, ...parte } = extras[k];
      e = { ...e, ...parte, extras: extras.filter((_, n) => n !== k) };
    } else e = { ...e, extras };
    trabajo = trabajo.map((t) => (t.tipo === e.tipo ? e : t));
    return e;
  });
  return { estados: resultado, movidos };
}

// ---- Años y carreras de cada ajuste ----
/** Años en que el ajuste está en vigor: «inmediata» todos; «desde» y «gradual» desde su año de inicio hasta el final (un gradual sigue en pleno después de «hasta»). */
export function aniosEnVigor(ap: Pick<ParteAjuste, "modo" | "desde" | "hasta">, anios: readonly number[]): number[] {
  if (ap.modo === "inmediata") return [...anios];
  const desde = ajustarAnio(ap.desde, anios);
  return anios.filter((y) => y >= desde);
}

export const programasDelDestino = (destino: Alcance | null, ctx: ContextoAjustes): Set<string> => new Set(codigosDelAlcance(ctx.catalogo, destino ? destinoEfectivo(destino, ctx.catalogo, ctx.vista) : ctx.vista));
const seCruzan = (a: ParteAjuste, b: ParteAjuste, anios: readonly number[]): boolean => {
  if (anios.length === 0) return true;
  const mias = new Set(aniosEnVigor(a, anios));
  return aniosEnVigor(b, anios).some((y) => mias.has(y));
};

// ---- Reglas ----
export interface Bloqueo { tipo: TipoPalanca; id: string; destino: Alcance | null }

/**
 * Vacantes y matrícula nueva cambian los ingresos de la carrera en el año y el motor no las combina: un ajuste inactivo de una queda bloqueado mientras un
 * ajuste activo de la otra comparta alguna carrera y algún año con él. Devuelve el ajuste que bloquea, o `null`. Un ajuste activo nunca se bloquea
 * (con las dos activas, de un escenario guardado antes, se puede corregir).
 */
export function bloqueoIngreso(estados: readonly EstadoPalanca[], tipo: TipoPalanca, id: string, ctx: ContextoAjustes): Bloqueo | null {
  if (tipo !== "vacantes" && tipo !== "matricula_nueva") return null;
  const lista = todosLosAjustes(estados);
  const yo = lista.find((a) => a.tipo === tipo && a.id === id);
  if (!yo || estaActiva(yo)) return null;
  const otra: TipoPalanca = tipo === "vacantes" ? "matricula_nueva" : "vacantes";
  const mias = programasDelDestino(yo.destino, ctx);
  const bloquea = lista.find((a) => a.tipo === otra && estaActiva(a) && seCruzan(yo, a, ctx.anios) && [...programasDelDestino(a.destino, ctx)].some((c) => mias.has(c)));
  return bloquea ? { tipo: otra, id: bloquea.id, destino: bloquea.destino } : null;
}

/** Por qué un ajuste está bloqueado: «Bloqueada por matrícula nueva · Facultad de Medicina: …»; `null` sin bloqueo. */
export function textoBloqueo(b: Bloqueo | null, tipo: TipoPalanca, catalogo: readonly CatalogoPrograma[]): string | null {
  if (b === null || (tipo !== "vacantes" && tipo !== "matricula_nueva")) return null;
  return TXP.bloqueoIngreso[tipo].replace("{destino}", etiquetaDestino(b.destino, catalogo));
}

/** Cuántas carreras reciben más de un ajuste activo de la variable (los ajustes de tasa multiplican sus factores). */
function carrerasConVarios(activos: readonly AjusteDeLista[], ctx: ContextoAjustes): number {
  const veces = new Map<string, number>();
  for (const a of activos) for (const c of programasDelDestino(a.destino, ctx)) veces.set(c, (veces.get(c) ?? 0) + 1);
  return [...veces.values()].filter((n) => n > 1).length;
}

/** «2 carreras reciben dos ajustes de Retención de primer año: los factores se multiplican.» (en Titulación, «los puntos se suman»); `null` si no hay superposición o la variable no es de tasa. */
export function avisoSuperposicion(estados: readonly EstadoPalanca[], tipo: TipoPalanca, ctx: ContextoAjustes): string | null {
  if (!VARIABLES_DE_TASA.includes(tipo)) return null;
  const e = estados.find((x) => x.tipo === tipo);
  if (!e) return null;
  const n = carrerasConVarios(ajustesDe(e).filter(estaActiva), ctx);
  if (n === 0) return null;
  if (tipo === "titulacion") return (n === 1 ? TXA.superposicionSumaUna : TXA.superposicionSuma).replace("{n}", String(n)).replace("{variable}", TXP.nombres[tipo]);
  return (n === 1 ? TXA.superposicionUna : TXA.superposicion).replace("{n}", String(n)).replace("{variable}", TXP.nombres[tipo]);
}

/** Parte del ajuste en vigor en un año proyectado (la misma regla del motor: «gradual» crece hasta el año «hasta» y sigue en pleno). */
function fraccionEn(ap: Aplicacion, y: number): number {
  if (ap.modo === "inmediata") return 1;
  const desde = ap.desde ?? y;
  if (ap.modo === "desde") return y >= desde ? 1 : 0;
  const hasta = ap.hasta ?? desde;
  return y < desde ? 0 : y > hasta ? 1 : (y - desde + 1) / (hasta - desde + 1);
}

/**
 * Las variables contables se suman por carrera y año, y la suma debe quedar dentro del rango de la variable. Devuelve cuántas carreras la superan y el mensaje,
 * o `null` si todas caben. Avisa antes de llamar al motor; el motor sigue validando.
 */
export function sumaFueraDeRango(estados: readonly EstadoPalanca[], tipo: TipoPalanca, ctx: ContextoAjustes, d: PalancaDescriptor): { carreras: number; mensaje: string } | null {
  if (!PALANCAS_CONTABLES.includes(tipo) || d.minimo === null || d.maximo === null) return null;
  const e = estados.find((x) => x.tipo === tipo);
  const activos = e ? ajustesDe(e).filter((a) => estaActiva(a)) : [];
  if (activos.length < 2) return null;
  const pesos = activos.map((a) => ({ valor: valorNumerico(a.valor), ap: aplicacionDe(a, ctx.anios), carreras: programasDelDestino(a.destino, ctx) }));
  const todas = new Set(pesos.flatMap((p) => [...p.carreras]));
  const anios = ctx.anios.length > 0 ? ctx.anios : [0];
  let fuera = 0;
  for (const c of todas) {
    const excede = anios.some((y) => {
      const suma = pesos.reduce((s, p) => s + (p.carreras.has(c) ? p.valor * fraccionEn(p.ap, y) : 0), 0);
      return suma < d.minimo! - 1e-9 || suma > d.maximo! + 1e-9;
    });
    if (excede) fuera += 1;
  }
  if (fuera === 0) return null;
  const mensaje = (fuera === 1 ? TXA.sumaFueraUna : TXA.sumaFuera).replace("{n}", String(fuera)).replace("{variable}", TXP.nombres[tipo])
    .replace("{min}", formatoCifra(d.minimo)).replace("{max}", formatoCifra(d.maximo)).replace("{unidad}", TXP.unidades[d.unidades[0] as keyof typeof TXP.unidades]);
  return { carreras: fuera, mensaje };
}

// ---- Resumen ----
const textoPasoVacantes = (n: number): string => TXP.vacantesUnidad.replace("{signo}", n > 0 ? "+" : "−").replace("{n}", formatoCifra(Math.abs(n)));

/** Los ajustes activos con su destino: «Retención de primer año +5 puntos · Facultad de Medicina» (el principal, sin destino). */
export function resumenAjustes(estados: readonly EstadoPalanca[], catalogo: readonly CatalogoPrograma[]): { id: string; tipo: TipoPalanca; texto: string }[] {
  return todosLosAjustes(estados).filter(estaActiva).map((a) => {
    const cuerpo = a.referencia
      ? textoReferenciaActiva(a.tipo, a.referencia)
      : `${TXP.nombres[a.tipo]} ${a.tipo === "vacantes" ? textoPasoVacantes(valorNumerico(a.valor)) : textoLectura(valorNumerico(a.valor), a.unidad)}`;
    return { id: a.id, tipo: a.tipo, texto: a.destino ? `${cuerpo}${TXA.separador}${etiquetaDestino(a.destino, catalogo)}` : cuerpo };
  });
}
