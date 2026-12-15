// Lógica pura del escenario desde texto de DAI Quantum (D144): de la propuesta de la IA al estado del formulario, con edición y revalidación de cada
// sugerencia. La IA traduce y supone; el motor calcula: aquí solo se decide qué sugerencias se pueden aplicar y se arma el escenario. Sin React ni DOM.
import type { Alcance, Aplicacion, CatalogoPrograma, Escenario, OrigenTexto, PalancaDescriptor, PropuestaTexto, SugerenciaTexto } from "./quantum";
import { escenarioBase, formatoCifra, formatoDiferencia } from "./quantum";
import { MAX_AJUSTES } from "./quantumAjustes";
import { desdeEscenario, etiquetaAlcance, limitesValor, textoLectura, type EstadoPalanca } from "./quantumPalancas";
import { QUANTUM_TEXTOS } from "./quantumTextos";

const TX = QUANTUM_TEXTOS.texto;
const TXP = QUANTUM_TEXTOS.palancas;

/** Textos que admite una conversación (el actual y 9 previos): al llegar a 10 hay que empezar de nuevo. */
export const MAX_TEXTOS = 10;
const MAX_NOMBRE = 120;
const MAX_CARRERAS_NOMBRADAS = 6;
const NOMBRE_POR_DEFECTO = "Escenario desde texto";
/** Sin tope local: el motor valida el valor (vacantes por tramos de cada carrera; personas por el tope de la carrera con menos ingresos). */
const sinRangoLocal = (s: Pick<SugerenciaTexto, "tipo" | "unidad">): boolean => s.tipo === "vacantes" || (s.tipo === "matricula_nueva" && s.unidad === "absoluto");

/** Una sugerencia en pantalla: `marcada` (va al escenario) y `textoValor` (lo que muestra el campo; la edición no toca `valor`, que es el propuesto). */
export interface SugerenciaLocal extends SugerenciaTexto { marcada: boolean; textoValor: string }
export interface PropuestaLocal extends Omit<PropuestaTexto, "sugerencias"> { sugerencias: SugerenciaLocal[] }

/** Número del campo con coma o punto decimal; `null` si no es un número finito. */
function leerValor(texto: string): number | null {
  const limpio = texto.replace(",", ".").trim();
  if (limpio === "") return null;
  const n = Number(limpio);
  return Number.isFinite(n) ? n : null;
}
const aTexto = (v: number): string => String(v).replace(".", ",");
const redondear = (v: number): number => Math.round(v * 100) / 100;

/** Estado inicial: marcada solo la sugerencia sin problema. */
export function estadoInicial(p: PropuestaTexto): PropuestaLocal {
  return { ...p, sugerencias: p.sugerencias.map((s) => ({ ...s, marcada: s.problema === null && s.codigo_problema === null, textoValor: aTexto(s.valor) })) };
}

export interface Evaluacion {
  aplicable: boolean;
  /** Valor del campo; `null` si no es un número. */
  valor: number | null;
  /** Por qué no se puede aplicar (ninguno si es aplicable). */
  problema: string | null;
  /** Tasa resultante en %, recalculada con el valor del campo cuando se conoce la base. */
  resultante: number | null;
  /** El valor del campo no es el propuesto. */
  editada: boolean;
}

function resultanteLocal(s: SugerenciaTexto, v: number | null): number | null {
  if (v === null) return null;
  if (s.base === null) return s.resultante;
  if (s.unidad === "pp") return redondear(Math.min(100, Math.max(0, s.base + v)));
  if (s.tipo === "salida_posterior") return redondear(Math.max(0, s.base * (1 + v / 100)));
  return s.resultante;
}

/** Si la sugerencia se puede aplicar con el valor del campo. «No aplicable» nunca; «fuera de rango» solo cuando el valor editado queda dentro del rango. */
export function evaluar(s: SugerenciaLocal, descriptores: readonly PalancaDescriptor[]): Evaluacion {
  const valor = leerValor(s.textoValor);
  const editada = valor !== null && valor !== s.valor;
  const resultante = resultanteLocal(s, valor);
  const no = (problema: string): Evaluacion => ({ aplicable: false, valor, problema, resultante, editada });
  const d = descriptores.find((x) => x.tipo === s.tipo);
  if (!d) return no(TX.problemas.noDisponible);
  if (valor === null) return no(TX.problemas.invalido);
  if (valor === 0) return no(TX.problemas.cero);
  if (s.codigo_problema === "no_aplicable") return no(s.problema ?? TX.problemas.sinExplicacion);
  const delServidor = s.codigo_problema === "fuera_de_rango" && !editada;
  if (sinRangoLocal(s)) return delServidor ? no(s.problema ?? TX.problemas.sinExplicacion) : { aplicable: true, valor, problema: null, resultante, editada };
  const limites = limitesValor(d, s.unidad);
  if (limites === null) return delServidor ? no(s.problema ?? TX.problemas.sinExplicacion) : { aplicable: true, valor, problema: null, resultante, editada };
  if (valor < limites.min || valor > limites.max) {
    return no(TX.problemas.fueraDeRango.replace("{min}", formatoCifra(limites.min)).replace("{max}", formatoCifra(limites.max)).replace("{unidad}", TXP.unidades[s.unidad]));
  }
  return { aplicable: true, valor, problema: null, resultante, editada };
}

const cambiar = (p: PropuestaLocal, id: string, f: (s: SugerenciaLocal) => SugerenciaLocal): PropuestaLocal => ({ ...p, sugerencias: p.sugerencias.map((s) => (s.id === id ? f(s) : s)) });

/** Edita el valor de una sugerencia: si deja de ser aplicable se desmarca; si pasa a serlo (se corrigió un problema), se marca. */
export function editarValor(p: PropuestaLocal, id: string, texto: string, descriptores: readonly PalancaDescriptor[]): PropuestaLocal {
  return cambiar(p, id, (s) => {
    const antes = evaluar(s, descriptores).aplicable;
    const nueva = { ...s, textoValor: texto };
    const ahora = evaluar(nueva, descriptores).aplicable;
    return { ...nueva, marcada: !ahora ? false : !antes ? true : s.marcada };
  });
}

/** Marca o desmarca; una sugerencia que no se puede aplicar no se marca. */
export function alternarMarca(p: PropuestaLocal, id: string, descriptores: readonly PalancaDescriptor[]): PropuestaLocal {
  return cambiar(p, id, (s) => (evaluar(s, descriptores).aplicable ? { ...s, marcada: !s.marcada } : { ...s, marcada: false }));
}

/** Las sugerencias que irían al escenario: marcadas y aplicables. */
export const seleccionadas = (p: PropuestaLocal, descriptores: readonly PalancaDescriptor[]): SugerenciaLocal[] =>
  p.sugerencias.filter((s) => s.marcada && evaluar(s, descriptores).aplicable);

/** Se pueden generar escenarios con lo marcado (al menos una y dentro del tope del motor). */
export const puedeGenerar = (p: PropuestaLocal, descriptores: readonly PalancaDescriptor[]): boolean => {
  const n = seleccionadas(p, descriptores).length;
  return n > 0 && n <= MAX_AJUSTES;
};

/** La propuesta que se envía al seguir la conversación: solo lo que la persona conservó, con sus valores editados y sin problemas. */
export function propuestaParaSeguir(p: PropuestaLocal, descriptores: readonly PalancaDescriptor[]): PropuestaTexto {
  const sugerencias = seleccionadas(p, descriptores).map((s): SugerenciaTexto => {
    const ev = evaluar(s, descriptores);
    const { marcada: _m, textoValor: _t, ...resto } = s;
    void _m; void _t;
    return { ...resto, valor: ev.valor ?? s.valor, resultante: ev.resultante, problema: null, codigo_problema: null, ...(ev.editada ? { relativo: false, valor_pedido: null } : {}) };
  });
  return { nombre: p.nombre, resumen: p.resumen, sugerencias, sin_variable: p.sin_variable, conflicto: p.conflicto, modelo: p.modelo };
}

/** Los textos previos que viajan: los últimos 9 (con el actual suman 10). */
export const ultimosTextos = (textos: readonly string[]): string[] => textos.slice(-(MAX_TEXTOS - 1));
/** Se puede seguir ajustando mientras la conversación no llegue a 10 textos. */
export const puedeSeguir = (textos: readonly string[]): boolean => textos.length < MAX_TEXTOS;

export interface Armado { nombre: string; estados: EstadoPalanca[]; origen: OrigenTexto; cantidad: number }

/**
 * Lo que «Aceptar y generar escenario» pone en la pantalla: el estado del formulario (con `desdeEscenario`: lo que cae en la vista es el ajuste principal; el resto, ajustes
 * adicionales con su destino), el nombre propuesto y el registro de origen con los valores finales.
 */
export function armarDesdePropuesta(p: PropuestaLocal, descriptores: readonly PalancaDescriptor[], vista: { alcance: Alcance; horizonte: number }, textos: readonly string[]): Armado {
  const elegidas = seleccionadas(p, descriptores);
  const finales = elegidas.map((s) => ({ s, valor: evaluar(s, descriptores).valor ?? s.valor }));
  const esc: Escenario = {
    ...escenarioBase(vista.alcance, vista.horizonte),
    palancas: finales.map(({ s, valor }) => ({ tipo: s.tipo, alcance: { tipo: s.alcance.tipo, valores: [...s.alcance.valores] }, valor, unidad: s.unidad, aplicacion: { ...s.aplicacion } })),
  };
  const origen: OrigenTexto = {
    textos: [...textos],
    sugerencias: finales.map(({ s, valor }) => ({
      tipo: s.tipo, alcance: { tipo: s.alcance.tipo, valores: [...s.alcance.valores] }, valor, unidad: s.unidad, aplicacion: { ...s.aplicacion }, origen: s.origen, frase: s.frase, porque: s.porque, alternativa: s.alternativa,
    })),
    sin_variable: p.sin_variable.map((v) => ({ frase: v.frase, motivo: v.motivo })),
    modelo: p.modelo,
  };
  return { nombre: p.nombre.trim().slice(0, MAX_NOMBRE) || NOMBRE_POR_DEFECTO, estados: desdeEscenario(esc, descriptores).estados, origen, cantidad: elegidas.length };
}

// ---- Lo que se muestra ----
/** «dicho» y «supuesto» por separado, cada grupo en el orden de la propuesta. */
export function grupos(p: PropuestaLocal): { dicho: SugerenciaLocal[]; supuesto: SugerenciaLocal[] } {
  return { dicho: p.sugerencias.filter((s) => s.origen === "dicho"), supuesto: p.sugerencias.filter((s) => s.origen === "supuesto") };
}

/** «−14,9 puntos», «+5 %»: el valor con su signo y su unidad. */
export const valorTexto = (s: Pick<SugerenciaTexto, "unidad">, valor: number): string => textoLectura(valor, s.unidad);

/** «49,7 % → 34,8 %» (con «por semestre» en la salida posterior); `null` si no se conoce la base. */
export function lineaResultado(s: SugerenciaLocal, ev: Evaluacion): string | null {
  if (s.base === null || ev.resultante === null) return null;
  const linea = `${formatoCifra(s.base)} % → ${formatoCifra(ev.resultante)} %`;
  return s.tipo === "salida_posterior" ? `${linea} ${TXP.tasa.porSemestre}` : linea;
}

/** «−30 % de 49,7 % = −14,9 puntos»: cómo se leyó un cambio relativo; solo mientras el valor sea el propuesto. */
export function lineaRelativo(s: SugerenciaLocal, ev: Evaluacion): string | null {
  if (!s.relativo || s.valor_pedido === null || s.base === null || ev.editada || ev.valor === null) return null;
  return `${formatoDiferencia(s.valor_pedido, null)} % de ${formatoCifra(s.base)} % = ${textoLectura(ev.valor, s.unidad)}`;
}

/** «Desde 2026», «Gradual, 2026 a 2028» o «Todo el horizonte». */
export function etiquetaMomento(ap: Aplicacion): string {
  const M = TX.momento;
  if (ap.modo === "desde" && ap.desde != null) return M.desde.replace("{desde}", String(ap.desde));
  if (ap.modo === "gradual" && ap.desde != null && ap.hasta != null) return M.gradual.replace("{desde}", String(ap.desde)).replace("{hasta}", String(ap.hasta));
  return M.todo;
}

/** El alcance de la sugerencia: «UCN», la facultad o, para una lista de carreras, sus nombres (hasta 6) y «y N más». */
export function etiquetaAlcanceSugerencia(a: Alcance, catalogo: readonly CatalogoPrograma[]): string {
  if (a.tipo !== "carreras" || a.valores.length < 2) return etiquetaAlcance(a, catalogo);
  const nombre = (cod: string) => catalogo.find((p) => p.cod_programa === cod)?.nombre ?? cod;
  const nombradas = a.valores.slice(0, MAX_CARRERAS_NOMBRADAS).map(nombre).join(", ");
  const resto = a.valores.length - MAX_CARRERAS_NOMBRADAS;
  return resto > 0 ? `${nombradas} ${TX.mas.replace("{n}", String(resto))}` : nombradas;
}
