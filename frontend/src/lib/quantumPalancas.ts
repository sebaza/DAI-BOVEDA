// Lógica pura de las palancas de DAI Quantum: estado del formulario <-> Escenario del backend, alcance y errores 422. Sin React ni DOM.
import type { AfectaA, Alcance, Aplicacion, CatalogoPrograma, Escenario, HistoricoPalanca, OrigenTexto, PalancaDescriptor, ReferenciaHistorica, TipoAlcance, TipoPalanca, UnidadPalanca } from "./quantum";
import { PALANCAS_DE_COSTO, PALANCAS_DE_DESTINO_FIJO, PALANCAS_DE_ESTADO, REFERENCIAS_HISTORICAS, escenarioBase, formatoCifra, formatoDiferencia, formatoPorcentaje } from "./quantum";
import { QUANTUM_TEXTOS } from "./quantumTextos";

export const ORDEN_PALANCAS: readonly TipoPalanca[] = ["matricula_nueva", "vacantes", "retencion_primer_anio", "salida_posterior", "egreso_oportuno", "titulacion", "arancel", "cobertura_gratuidad", "becas_propias", "planta_academica", "honorarios_hora", "afd", "fbd"];
export const NOMBRE_SIN_TITULO = "Escenario";
/** Las dos variables de salida que pueden actuar sobre una sola salida (D141). */
export const VARIABLES_CON_AFECTA: readonly TipoPalanca[] = ["retencion_primer_anio", "salida_posterior"];
export const admiteAfecta = (tipo: TipoPalanca): boolean => VARIABLES_CON_AFECTA.includes(tipo);
/** Lo que se envía de «Afecta a»: nada con «Ambas» o en una variable que no lo admite, así la huella de un escenario anterior no cambia. */
export const afectaEnviada = (tipo: TipoPalanca, afecta: AfectaA | undefined): { afecta: AfectaA } | Record<string, never> => (admiteAfecta(tipo) && afecta && afecta !== "ambas" ? { afecta } : {});
const MAX_NOMBRE = 120;

/** Lo que la persona edita de un ajuste: su valor, unidad y momento de aplicación. `valor` es el texto del campo: vacío o 0 deja el ajuste fuera del escenario. */
export interface ParteAjuste {
  valor: string;
  unidad: UnidadPalanca;
  modo: Aplicacion["modo"];
  desde: number | null;
  hasta: number | null;
  /** Valor histórico en lugar del manual (D139): con él, `valor` no cuenta y se envía 0. */
  referencia?: ReferenciaHistorica | null;
  /** D141: qué salida mueve (solo retención de primer año y salida posterior); sin valor o «ambas», las dos. */
  afecta?: AfectaA;
}

/** Un ajuste adicional de una variable, con su propio destino (facultades o unidades, o carreras) dentro del alcance de la vista. */
export interface Ajuste extends ParteAjuste { id: string; destino: Alcance }

/** Una variable: su ajuste principal (todo el alcance de la vista) y, opcionalmente, ajustes adicionales para otros destinos. */
export interface EstadoPalanca extends ParteAjuste {
  tipo: TipoPalanca;
  extras?: Ajuste[];
}

/** Identificador del ajuste principal de cada variable; el de los adicionales es `a1`, `a2`... */
export const ID_PRINCIPAL = "principal";

/** Un ajuste cualquiera de una variable en una lista plana: `destino` es `null` en el principal (todo el alcance de la vista). */
export interface AjusteDeLista extends ParteAjuste { id: string; tipo: TipoPalanca; destino: Alcance | null }

/** El ajuste principal y los adicionales de una variable, en ese orden. */
export function ajustesDe(e: EstadoPalanca): AjusteDeLista[] {
  const { tipo, extras, ...principal } = e;
  return [{ ...principal, id: ID_PRINCIPAL, tipo, destino: null }, ...(extras ?? []).map((x) => ({ ...x, tipo }))];
}

/** Todos los ajustes de todas las variables, en el orden de las variables. */
export const todosLosAjustes = (estados: readonly EstadoPalanca[]): AjusteDeLista[] => estados.flatMap(ajustesDe);

/** La variable cuenta como activa con un valor distinto de 0 o con una referencia histórica. */
export const estaActiva = (e: Pick<ParteAjuste, "valor" | "referencia">): boolean => !!e.referencia || valorNumerico(e.valor) !== 0;

/** El alcance reúne más de una carrera: una palanca se aplica a cada carrera del grupo con el valor completo. */
export const esGrupal = (alcance: Alcance): boolean => alcance.tipo !== "carreras" || alcance.valores.length > 1;

/** Unidad inicial: en un grupo, la matrícula nueva parte en % (en personas se sumaría a cada carrera). */
export function unidadInicial(d: PalancaDescriptor, grupal: boolean): UnidadPalanca {
  return (d.tipo === "matricula_nueva" && grupal && d.unidades.includes("porcentaje") ? "porcentaje" : d.unidades[0]) as UnidadPalanca;
}

export function estadosIniciales(descriptores: readonly PalancaDescriptor[], grupal = false): EstadoPalanca[] {
  return ORDEN_PALANCAS.flatMap((tipo) => {
    const d = descriptores.find((x) => x.tipo === tipo);
    return d ? [{ tipo, valor: "0", unidad: unidadInicial(d, grupal), modo: "inmediata" as const, desde: null, hasta: null, referencia: null }] : [];
  });
}

/**
 * La variable se ofrece en la vista. Las de costo (planta y honorarios) y las del Estado (AFD y FBD, D151) solo existen si el descriptor del alcance elegido las
 * trae: el servidor no las ofrece sin sus datos, ni planta y honorarios en una vista de carreras, ni AFD y FBD fuera de toda la UCN. Mientras ese descriptor se
 * carga (`null`), planta y honorarios se ocultan solo en una vista de carreras y AFD y FBD en cualquier vista que no sea toda la UCN. Las demás, siempre.
 */
export function variableOfrecida(tipo: TipoPalanca, vista: Alcance, descriptoresAlcance: readonly PalancaDescriptor[] | null): boolean {
  if (!PALANCAS_DE_DESTINO_FIJO.includes(tipo)) return true;
  if (descriptoresAlcance) return descriptoresAlcance.some((d) => d.tipo === tipo);
  return PALANCAS_DE_ESTADO.includes(tipo) ? vista.tipo === "ucn" : vista.tipo !== "carreras";
}

/** «N carreras · por carrera» para una palanca sobre un grupo; `null` para una sola carrera o sin dato (vacantes van por tramo de cada carrera). AFD y FBD son un monto único de la UCN. */
export function alcanceDeLaPalanca(d: PalancaDescriptor, grupal: boolean): string | null {
  if (PALANCAS_DE_ESTADO.includes(d.tipo as TipoPalanca)) return QUANTUM_TEXTOS.palancas.estado.alcance;
  if (!grupal || d.carreras === null || d.tipo === "vacantes") return null;
  return d.carreras === 1 ? QUANTUM_TEXTOS.palancas.alcanceUna : QUANTUM_TEXTOS.palancas.alcanceGrupo.replace("{n}", String(d.carreras));
}

/** Límites del campo según la unidad: en personas, el tope por carrera del alcance; en las demás, el rango de la palanca. */
export function limitesValor(d: PalancaDescriptor, unidad: UnidadPalanca): { min: number; max: number } | null {
  if (unidad === "absoluto") return d.absoluto_maximo === null ? null : { min: -d.absoluto_maximo, max: d.absoluto_maximo };
  return d.minimo === null || d.maximo === null ? null : { min: d.minimo, max: d.maximo };
}

/** Número del campo (acepta coma decimal); lo que no es un número finito vale 0. */
export function valorNumerico(texto: string): number {
  const n = Number(texto.replace(",", ".").trim());
  return Number.isFinite(n) ? n : 0;
}

/** Año dentro de los proyectados; sin año, el primero. */
export function ajustarAnio(anio: number | null, anios: readonly number[]): number {
  if (anios.length === 0) return anio ?? 0;
  const [primero, ultimo] = [anios[0], anios[anios.length - 1]];
  return anio === null ? primero : Math.min(Math.max(anio, primero), ultimo);
}

/** Años proyectados: desde el año siguiente al de corte durante `horizonte` años. */
export function aniosProyectados(anioCorte: number | null, horizonte: number): number[] {
  return anioCorte === null ? [] : Array.from({ length: horizonte }, (_, i) => anioCorte + 1 + i);
}

/** Alcance de varios valores (varias carreras o facultades): sin vacíos ni repetidos; UCN no lleva valores. */
export function alcanceDeValores(tipo: TipoAlcance, valores: readonly string[]): Alcance {
  return { tipo, valores: tipo === "ucn" ? [] : [...new Set(valores.filter((v) => v !== ""))] };
}

export function alcanceDe(tipo: TipoAlcance, valor: string): Alcance {
  return { tipo, valores: tipo === "ucn" || valor === "" ? [] : [valor] };
}

/** Códigos de las carreras que cubre un alcance. */
export function codigosDelAlcance(catalogo: readonly CatalogoPrograma[], alcance: Alcance): string[] {
  const elegidos = new Set(alcance.valores);
  const incluye = (p: CatalogoPrograma): boolean =>
    alcance.tipo === "ucn" ? true
    : alcance.tipo === "sede" ? p.sede !== null && elegidos.has(p.sede)
    : alcance.tipo === "facultad" ? p.facultad !== null && elegidos.has(p.facultad)
    : elegidos.has(p.cod_programa);
  return catalogo.filter(incluye).map((p) => p.cod_programa);
}

/** Cambios de vacantes (distintos de 0) que tiene al menos una carrera del alcance (`pasos_alcance` del servidor); `null` si no hay ninguno para elegir. */
export function pasosDelAlcance(pasos: readonly number[] | null | undefined): number[] | null {
  const lista = [...new Set(pasos ?? [])].filter((p) => p !== 0).sort((a, b) => a - b);
  return lista.length > 0 ? lista : null;
}

export function aplicacionDe(e: ParteAjuste, anios: readonly number[]): Aplicacion {
  if (e.modo === "inmediata") return { modo: "inmediata", desde: null, hasta: null };
  const desde = ajustarAnio(e.desde, anios);
  if (e.modo === "desde") return { modo: "desde", desde, hasta: null };
  return { modo: "gradual", desde, hasta: Math.max(desde, ajustarAnio(e.hasta ?? anios[anios.length - 1] ?? null, anios)) };
}

/**
 * Destino que realmente se envía: una facultad nunca debe alcanzar carreras fuera de la vista (el motor aplica una facultad a todas las suyas), así que
 * en una vista que no es UCN se envían los códigos de sus carreras dentro de la vista. Un nombre con coma (la `base` separa por comas) también va como códigos.
 */
export function destinoEfectivo(destino: Alcance, catalogo: readonly CatalogoPrograma[], vista: Alcance): Alcance {
  if (destino.tipo !== "facultad") return destino;
  const coma = destino.valores.some((v) => v.includes(","));
  if (vista.tipo === "ucn" && !coma) return destino;
  const enVista = new Set(codigosDelAlcance(catalogo, vista));
  const dentro = codigosDelAlcance(catalogo, destino).filter((c) => enVista.has(c));
  // Sin ninguna carrera dentro de la vista el destino no cambia (nada de él se ve en las cifras, y una lista vacía no es un alcance válido para el motor).
  return dentro.length === 0 && !coma ? destino : { tipo: "carreras", valores: dentro };
}

export interface ParamsEscenario {
  /** Catálogo para limitar los destinos de facultad a la vista; sin él se envían tal cual. */
  catalogo?: readonly CatalogoPrograma[];
  nombre: string;
  alcance: Alcance;
  horizonte: number;
  estados: readonly EstadoPalanca[];
  aniosProyectados: readonly number[];
  semilla?: number;
  realizaciones?: number;
  /** D144: cómo se creó desde texto; solo se incluye si existe. */
  origenTexto?: OrigenTexto | null;
}

/** Escenario que se envía: una palanca por cada ajuste activo, sobre su destino (el principal, sobre el alcance de la vista). */
export function construirEscenario(p: ParamsEscenario): Escenario {
  const base = escenarioBase(p.alcance, p.horizonte);
  return {
    ...base,
    nombre: p.nombre.trim().slice(0, MAX_NOMBRE) || NOMBRE_SIN_TITULO,
    semilla: p.semilla ?? base.semilla,
    realizaciones: p.realizaciones ?? base.realizaciones,
    ...(p.origenTexto ? { origen_texto: p.origenTexto } : {}),
    palancas: todosLosAjustes(p.estados)
      .filter(estaActiva)
      .map((e) => {
        // Las variables de costo y las del Estado conservan su destino (UCN, sede o facultad; el Estado, solo UCN): convertirlo en las carreras de la vista las enviaría como «carreras», que el motor rechaza.
        const destino = e.destino ? (p.catalogo && !PALANCAS_DE_DESTINO_FIJO.includes(e.tipo) ? destinoEfectivo(e.destino, p.catalogo, p.alcance) : e.destino) : p.alcance;
        return {
          tipo: e.tipo, alcance: { tipo: destino.tipo, valores: [...destino.valores] }, valor: e.referencia ? 0 : valorNumerico(e.valor), unidad: e.unidad,
          aplicacion: aplicacionDe(e, p.aniosProyectados), ...(e.referencia ? { referencia: e.referencia } : {}), ...afectaEnviada(e.tipo, e.afecta),
        };
      }),
  };
}

/** Forma canónica de `origen_texto` (mismo orden de claves, `null` por ausente): lo que viene del servidor no debe parecer modificado. */
const origenCanonico = (o: OrigenTexto) => ({
  textos: o.textos,
  sugerencias: o.sugerencias.map((s) => ({ tipo: s.tipo, alcance: { tipo: s.alcance.tipo, valores: [...s.alcance.valores].sort() }, valor: s.valor, unidad: s.unidad, aplicacion: { modo: s.aplicacion.modo, desde: s.aplicacion.desde ?? null, hasta: s.aplicacion.hasta ?? null }, origen: s.origen, frase: s.frase, porque: s.porque, alternativa: s.alternativa ?? null })),
  sin_variable: o.sin_variable.map((v) => ({ frase: v.frase, motivo: v.motivo })),
  modelo: o.modelo ?? null,
});

const normalizado = (esc: Escenario, conNombre: boolean) => JSON.stringify({
  nombre: conNombre ? esc.nombre : "",
  alcance: { tipo: esc.alcance_vista.tipo, valores: [...esc.alcance_vista.valores].sort() },
  horizonte: esc.horizonte_anios,
  semilla: esc.semilla,
  realizaciones: esc.realizaciones,
  // D144: el origen desde texto cuenta como cambio por guardar, pero nunca como cambio del cálculo.
  ...(conNombre && esc.origen_texto ? { origen: origenCanonico(esc.origen_texto) } : {}),
  // El orden de las palancas no cambia el cálculo (los factores se multiplican y las sumas conmutan): una huella estable al recargar un escenario.
  palancas: esc.palancas.map((p) => JSON.stringify({
    tipo: p.tipo, alcance: { tipo: p.alcance.tipo, valores: [...p.alcance.valores].sort() }, valor: p.valor, unidad: p.unidad, referencia: p.referencia ?? null, ...afectaEnviada(p.tipo, p.afecta),
    aplicacion: { modo: p.aplicacion.modo, desde: p.aplicacion.desde ?? null, hasta: p.aplicacion.hasta ?? null },
  })).sort(),
});

/** Huella de lo que cambia las cifras (todo menos el nombre). */
export const huellaCalculo = (esc: Escenario): string => normalizado(esc, false);
/** Huella completa (con el nombre y el origen desde texto): decide si hay cambios por guardar. */
export const huellaCompleta = (esc: Escenario): string => normalizado(esc, true);

/** Formulario de un escenario guardado: la palanca sobre el alcance de la vista es el ajuste principal; las demás (otro destino o repetidas) pasan a ajustes adicionales.
 * `exacto` es falso solo si trae una variable que el formulario no ofrece. */
export function desdeEscenario(esc: Escenario, descriptores: readonly PalancaDescriptor[]): { estados: EstadoPalanca[]; exacto: boolean } {
  const estados = estadosIniciales(descriptores, esGrupal(esc.alcance_vista));
  const mismoAlcance = (a: Alcance) => a.tipo === esc.alcance_vista.tipo && [...a.valores].sort().join("\u0000") === [...esc.alcance_vista.valores].sort().join("\u0000");
  const principales = new Set<TipoPalanca>();
  let exacto = true;
  let n = 0;
  for (const p of esc.palancas) {
    const i = estados.findIndex((e) => e.tipo === p.tipo);
    if (i < 0) { exacto = false; continue; }
    const parte: ParteAjuste = { valor: String(p.valor), unidad: p.unidad, modo: p.aplicacion.modo, desde: p.aplicacion.desde ?? null, hasta: p.aplicacion.hasta ?? null, referencia: p.referencia ?? null, afecta: p.afecta ?? "ambas" };
    if (!principales.has(p.tipo) && mismoAlcance(p.alcance)) {
      principales.add(p.tipo);
      estados[i] = { ...estados[i], ...parte };
    } else {
      estados[i] = { ...estados[i], extras: [...(estados[i].extras ?? []), { ...parte, id: `a${++n}`, destino: { tipo: p.alcance.tipo, valores: [...p.alcance.valores] } }] };
    }
  }
  return { estados, exacto };
}

/**
 * Palancas a las que corresponde un 422. El backend reporta `campo = "palancas"` para todas; el mensaje nombra la palanca entre «», o dice que
 * vacantes y matrícula nueva chocan. Lista vacía: el error no es de una palanca concreta y se muestra como mensaje general.
 */
export function palancasDelError(campo: string, mensaje: string, activas: readonly TipoPalanca[]): TipoPalanca[] {
  if (campo !== "palancas") return [];
  const nombradas = activas.filter((t) => mensaje.includes(`«${t}»`));
  if (nombradas.length > 0) return nombradas;
  if (/vacantes y matrícula nueva/.test(mensaje)) return activas.filter((t) => t === "vacantes" || t === "matricula_nueva");
  if (/vacantes/.test(mensaje)) return activas.filter((t) => t === "vacantes");
  return [];
}

// ---- Deslizadores del riel ----
/** Lo que necesita un `<input type="range">`: el mismo rango y paso del campo numérico; `cero` es la posición (0 a 1) de la marca del 0. */
export interface ConfigDeslizador { min: number; max: number; paso: number; cero: number }

/** `null` cuando no hay un rango de dos extremos (el campo numérico queda como único control). */
export function configDeslizador(limites: { min: number; max: number } | null, unidad: UnidadPalanca): ConfigDeslizador | null {
  if (limites === null || !(limites.max > limites.min)) return null;
  return { min: limites.min, max: limites.max, paso: unidad === "pp" ? 0.5 : 1, cero: Math.min(1, Math.max(0, (0 - limites.min) / (limites.max - limites.min))) };
}

/** Posición del deslizador para el texto del campo: dentro del rango (un valor fuera de rango se muestra en el extremo); lo que no es número, 0. */
export function valorDeslizador(texto: string, c: ConfigDeslizador): number {
  return Math.min(c.max, Math.max(c.min, valorNumerico(texto)));
}

/** «+3 %», «−1,5 puntos», «0 personas»: el valor con signo y su unidad. */
export function textoLectura(valor: number, unidad: UnidadPalanca): string {
  return `${formatoDiferencia(valor, null)} ${QUANTUM_TEXTOS.palancas.unidades[unidad]}`;
}

/** Tramos de vacantes ordenados con el 0 («sin cambio») en su lugar: el deslizador recorre su índice. */
export function tramosVacantes(pasos: readonly number[]): number[] {
  return [...new Set([...pasos.filter((p) => p !== 0), 0])].sort((a, b) => a - b);
}

/** Índice del tramo que muestra el texto del campo; un valor que no es un tramo cae en el 0. */
export function indiceTramo(texto: string, tramos: readonly number[]): number {
  const i = tramos.indexOf(valorNumerico(texto));
  return i >= 0 ? i : Math.max(0, tramos.indexOf(0));
}

/** Texto del campo para el tramo de un índice (acotado al primero y al último). */
export function valorDeTramo(indice: number, tramos: readonly number[]): string {
  return String(tramos[Math.min(tramos.length - 1, Math.max(0, Math.round(indice)))] ?? 0);
}

// ---- Referencias históricas y franja observada (D139) ----
const TXP = QUANTUM_TEXTOS.palancas;

/** Una variable con `referencias` admite elegir el mejor año, el peor o el promedio reciente en lugar de un valor manual. */
export const admiteReferencia = (d: PalancaDescriptor): boolean => !!d.historico?.referencias;

/** «Manual» y las tres referencias, en el orden del selector; `valor` vacío es Manual. */
export function opcionesReferencia(): { valor: "" | ReferenciaHistorica; texto: string }[] {
  return [{ valor: "", texto: TXP.referencia.manual }, ...REFERENCIAS_HISTORICAS.map((r) => ({ valor: r, texto: TXP.referencia.opciones[r] }))];
}

/** «Retención de primer año: mejor año de cada carrera». */
export const textoReferenciaActiva = (tipo: TipoPalanca, referencia: ReferenciaHistorica): string =>
  TXP.referencia.activa.replace("{nombre}", TXP.nombres[tipo]).replace("{referencia}", TXP.referencia.enLinea[referencia]);

/** Texto de la parte de las salidas que es eliminación académica («Eliminación académica: 40 % de las salidas»); `null` si el descriptor no la trae. */
export const parteEliminacionTexto = (d: PalancaDescriptor): string | null =>
  d.parte_eliminacion == null ? null : TXP.afecta.parteEliminacion.replace("{x}", formatoCifra(d.parte_eliminacion * 100));

/** Retención y egreso suman puntos a la tasa; la salida posterior multiplica la tasa de salida por semestre. */
const esSalida = (d: PalancaDescriptor): boolean => d.tipo === "salida_posterior";
const unidadDe = (d: PalancaDescriptor): UnidadPalanca => (esSalida(d) ? "porcentaje" : "pp");

/** Tasa del alcance con el valor aplicado, en %: retención y egreso entre 0 y 100; salida = base × (1 + valor/100), sin bajar de 0. `null` sin tasa base. */
export function tasaResultante(d: PalancaDescriptor, valor: number): number | null {
  if (d.base == null) return null;
  return esSalida(d) ? Math.max(0, d.base * (1 + valor / 100)) : Math.min(100, Math.max(0, d.base + valor));
}

const tasaTexto = (d: PalancaDescriptor, v: number): string => (esSalida(d) ? formatoPorcentaje(v / 100) : `${formatoCifra(v)} %`);
const sufijoTasa = (d: PalancaDescriptor): string => (esSalida(d) ? ` ${TXP.tasa.porSemestre}` : "");

/** «UCN: 81 % → 86 %» o, con valor 0, «UCN: 81 %»; `null` si la variable no trae tasa base. */
export function textoTasaResultante(d: PalancaDescriptor, valor: number, alcance: string): string | null {
  const res = tasaResultante(d, valor);
  if (res === null || d.base == null) return null;
  const cuerpo = valor === 0 ? tasaTexto(d, d.base) : `${tasaTexto(d, d.base)} → ${tasaTexto(d, res)}`;
  return `${alcance}: ${cuerpo}${sufijoTasa(d)}`;
}

/** «En el alcance, en promedio: +2,1 puntos (UCN: 81 % → 83,1 %)»; sin tasa base, sin el paréntesis; `null` si no hay referencias. */
export function textoPromedioReferencia(d: PalancaDescriptor, referencia: ReferenciaHistorica, alcance: string): string | null {
  const valor = d.historico?.referencias?.[referencia];
  if (valor == null) return null;
  const lectura = textoLectura(valor, unidadDe(d));
  const tasa = textoTasaResultante(d, valor, alcance);
  return TXP.referencia.promedio.replace("{valor}", lectura) + (tasa ? ` (${tasa})` : "");
}

/** La franja observada como fracciones (0 a 1) del recorrido del deslizador, recortada a su rango; `null` si cae fuera o no hay franja o deslizador. */
export function bandaObservada(h: HistoricoPalanca | null | undefined, c: ConfigDeslizador | null): { izquierda: number; ancho: number } | null {
  if (!h || !c) return null;
  const lo = Math.max(h.minimo, c.min);
  const hi = Math.min(h.maximo, c.max);
  if (hi < lo) return null;
  const recorrido = c.max - c.min;
  return { izquierda: (lo - c.min) / recorrido, ancho: (hi - lo) / recorrido };
}

/** «Observado 2015–2025: de −4 a +3 puntos», con la advertencia cuando la franja es poco firme. */
export function textoBandaObservada(h: HistoricoPalanca, unidad: UnidadPalanca): string {
  const texto = TXP.banda.observado.replace("{desde}", String(h.desde)).replace("{hasta}", String(h.hasta))
    .replace("{min}", formatoDiferencia(h.minimo, null)).replace("{max}", formatoDiferencia(h.maximo, null)).replace("{unidad}", TXP.unidades[unidad]);
  return h.poco_firme ? texto + TXP.banda.pocoFirme : texto;
}

/** Cómo se llama el alcance en las lecturas: «UCN», la facultad o la carrera elegida, o «2 carreras» si son varias. */
export function etiquetaAlcance(alcance: Alcance, catalogo: readonly CatalogoPrograma[]): string {
  const v = alcance.valores;
  if (alcance.tipo === "ucn" || v.length === 0) return TXP.alcanceNombre.ucn;
  if (alcance.tipo === "carreras") return v.length === 1 ? (catalogo.find((p) => p.cod_programa === v[0])?.nombre ?? v[0]) : TXP.alcanceNombre.carreras.replace("{n}", String(v.length));
  if (v.length === 1) return v[0];
  return (alcance.tipo === "sede" ? TXP.alcanceNombre.sedes : TXP.alcanceNombre.facultades).replace("{n}", String(v.length));
}
