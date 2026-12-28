"use client";

// Primitivas visuales COMPARTIDAS del feature Percepción.
//
// Por qué existe: los colores, `colorIndice`, `fmt` y las barras estaban
// copiados en PercepcionPanel, PercepcionSintesis y PercepcionNube. Un mismo
// índice tiene que tener el MISMO color y el MISMO redondeo en las cuatro
// pestañas, o el lector cree que son métricas distintas. Con tres copias eso
// dependía de que nadie tocara una sola.
//
// Acá va solo lo que se usa en más de un lado. Lo específico de una vista
// (opciones de ECharts, controles de la nube) se queda en su componente.

import { useId, useState, type ReactNode } from "react";
import { PALETA } from "@/lib/paleta";
import { conSigno, lecturaIndice, nro, num, pct as porciento } from "../lib/percepcionFormato";
import { RellenoAnimado } from "./RellenoAnimado";

export const CARD = "boveda-placa-card p-4 sm:p-5";
// `w-full` + `min-w-0` es lo que evita que un <select> se desborde de su celda.
// Sin eso cada uno toma el ancho de su opción más larga, y en la barra de filtros
// "Departamento" se salía del panel mientras "Sede" quedaba diminuto: cuatro
// controles del mismo rango visual con cuatro anchos distintos. El contenedor
// decide el ancho, no el contenido.
export const SELECT =
  "h-9 w-full min-w-0 truncate rounded border border-[var(--boveda-linea-fuerte)] bg-[var(--boveda-madera)] px-3 " +
  "text-sm text-slate-100 outline-none transition focus:border-[var(--portal-cyan)] " +
  "hover:border-white/20";

export const COLOR_POS = PALETA.favorable;
export const COLOR_NEU = PALETA.neutro;
export const COLOR_NEG = PALETA.adverso;
export const COLOR_CYAN = PALETA.azul;
export const COLOR_COPPER = PALETA.tierraClara;

const EMOCION_LABEL_UI: Record<string, string> = {
  joy: "Alegría",
  sadness: "Tristeza",
  anger: "Enojo",
  fear: "Miedo",
  surprise: "Sorpresa",
  humor_ironia: "Humor e ironía",
  empatia: "Empatía",
  sin_emocion: "Sin emoción",
  disgust: "Asco",
  others: "Otra emoción",
};

export function labelEmocion(valor?: string | null, etiqueta?: string | null): string {
  if (!valor) return etiqueta ?? "—";
  const limpia = etiqueta && !etiqueta.includes("_") ? etiqueta.replace(" / ", " e ") : null;
  return limpia ?? EMOCION_LABEL_UI[valor] ?? valor.replaceAll("_", " ");
}

export function colorIndice(v: number | null): string {
  if (v == null) return COLOR_NEU;
  if (v < 40) return COLOR_NEG;
  if (v < 60) return COLOR_COPPER;
  return COLOR_POS;
}

/** Formats live in lib/percepcionFormato (es-CL); re-exported for the Percepción views. */
export { fechaCorta, lecturaIndice, nro } from "../lib/percepcionFormato";
export const fmt = num;

/** Deterministic one-sentence summary that opens each tab. */
export function Conclusion({ children }: { children: ReactNode }) {
  return (
    <p className="border-l-[3px] border-l-[var(--portal-cyan)] pl-3 text-base leading-7 text-slate-100">
      {children}
    </p>
  );
}

/** Method explanation reachable by touch and keyboard, not only on hover. */
export function ConAyuda({
  texto, className = "", style, children,
}: {
  texto: string;
  className?: string;
  style?: React.CSSProperties;
  children: ReactNode;
}) {
  const [abierta, setAbierta] = useState(false);
  const id = useId();
  return (
    <span className="inline-flex max-w-xs flex-col items-start gap-1">
      <button
        type="button"
        onClick={() => setAbierta((v) => !v)}
        aria-expanded={abierta}
        aria-controls={abierta ? id : undefined}
        title={texto}
        className={`cursor-help text-left ${className}`}
        style={style}
      >
        {children}
        <span aria-hidden="true" className="ml-1 opacity-70">ⓘ</span>
      </button>
      {abierta ? (
        <span id={id} role="note" className="block whitespace-normal text-sm font-normal leading-5 text-slate-400">
          {texto}
        </span>
      ) : null}
    </span>
  );
}

/**
 * RÓTULO DE MÉTODO. Es la pieza que resuelve el hallazgo de la auditoría.
 *
 * El mismo tema daba 58.7 en el Tablero y 64.3 en la Síntesis —y "Organización
 * estudiantil" cruzaba el neutro de una pestaña a otra— porque una vista pondera
 * la recencia y la otra no. Las dos decisiones son correctas por separado; lo que
 * faltaba era decirlo en pantalla. Cada pestaña declara con cuál de las dos lee.
 */
export function RotuloMetodo({
  vidaMedia = 0, ignoraRecencia = false,
}: {
  /** Valor del control global de recencia, en días. 0 = sin decaimiento. */
  vidaMedia?: number;
  /** El bloque NO usa recencia aunque el control esté activo (la detección de
   *  anomalías, que se rompe si se la aplica). Se dice, no se esconde. */
  ignoraRecencia?: boolean;
}) {
  const conRecencia = !ignoraRecencia && vidaMedia > 0;
  const texto = ignoraRecencia
    ? "sin recencia (detección)"
    : conRecencia
      ? `recencia ${vidaMedia} d`
      : "promedio del período";
  const ayuda = ignoraRecencia
    ? "Este bloque no usa el control de recencia a propósito: si los comentarios antiguos " +
      "pesaran menos, los episodios dejarían de destacar y no se detectarían."
    : conRecencia
      ? `Lo más reciente pesa más: el peso baja día a día y a los ${vidaMedia} días un ` +
        "comentario deja de contar. Una unidad sin actividad en ese lapso queda sin " +
        "índice — no es un error, es que no habló últimamente."
      : "Cada comentario del período pesa igual, sin importar si es de hoy o de hace un " +
        "mes. Responde “de qué se habló en este período”.";
  return (
    <ConAyuda
      texto={ayuda}
      className={`rounded border px-2 py-0.5 text-xs font-medium ${
        conRecencia
          ? "border-[color-mix(in_srgb,var(--portal-copper)_30%,transparent)] bg-[color-mix(in_srgb,var(--portal-copper)_10%,transparent)] text-ucn-tierra-clara"
          : "border-white/10 bg-white/[0.04] text-slate-400"
      }`}
    >
      {texto}
    </ConAyuda>
  );
}

/** Índice + su lectura en palabras. Atenuado cuando la muestra no alcanza. */
export function Indice({ valor, evidencia }: { valor: number | null; evidencia: boolean }) {
  return (
    <div className="flex items-baseline gap-2">
      <span
        className="text-lg font-bold tabular-nums"
        style={{ color: colorIndice(valor), opacity: evidencia ? 1 : 0.75 }}
      >
        {fmt(valor)}
      </span>
      <span className="text-sm text-slate-500">{lecturaIndice(valor)}</span>
    </div>
  );
}

/**
 * Confianza del índice (0..1) como barra + porcentaje.
 *
 * Combina volumen y certeza del modelo: min(1, n/30) · (Σ suma_ganadora / n).
 * Tiene lectura OPERATIVA además de estadística: una unidad con muchos
 * comentarios pero confianza baja suele significar que falta ingestar su cuenta
 * de Instagram, no que la unidad "no tenga opinión".
 */
export function BarraConfianza({ valor }: { valor: number }) {
  const pct = Math.round(100 * Math.max(0, Math.min(1, valor)));
  const color = pct < 30 ? COLOR_NEG : pct < 60 ? COLOR_COPPER : COLOR_POS;
  return (
    <span
      className="flex items-center gap-2"
      title={
        `Confianza ${porciento(pct)}. Combina cuántos comentarios hay (satura en 30) con ` +
        "qué tan seguro estuvo el modelo. Por debajo de 30 % el índice es referencial."
      }
    >
      <span className="h-1.5 w-12 shrink-0 overflow-hidden rounded-full bg-white/[0.06]">
        <RellenoAnimado ancho={pct} className="block h-full rounded-full" style={{ background: color }} />
      </span>
      <span className="text-xs tabular-nums" style={{ color }}>
        {porciento(pct)}
      </span>
    </span>
  );
}

/**
 * Variación contra el período anterior, con signo y color.
 *
 * El color NO es "verde = bueno": para el VOLUMEN subir no es bueno ni malo, es
 * movimiento. Por eso el volumen va neutro y solo el índice se colorea, que es
 * donde subir sí significa mejor.
 */
export function Delta({
  valor, sufijo, titulo,
}: {
  valor: number | null;
  sufijo: string;
  titulo: string;
}) {
  if (valor == null) {
    return (
      <span className="w-16 text-right text-sm text-slate-500" title={`Sin ${titulo} previo`}>
        —
      </span>
    );
  }
  const esIndice = titulo === "índice";
  const color = !esIndice
    ? COLOR_NEU
    : valor > 0
      ? COLOR_POS
      : valor < 0
        ? COLOR_NEG
        : COLOR_NEU;
  const flecha = valor > 0 ? "▲" : valor < 0 ? "▼" : "—";
  return (
    <span
      className="w-16 text-right text-xs font-semibold tabular-nums"
      style={{ color }}
      title={`Variación de ${titulo} contra el período anterior`}
    >
      {flecha} {conSigno(valor, Number.isInteger(valor) ? 0 : 1)}
      {sufijo === "%" ? "\u00a0%" : sufijo}
    </span>
  );
}

export function SinEvidencia({ n, minimo }: { n: number; minimo: number }) {
  return (
    <ConAyuda
      texto={`Solo ${nro(n)} comentarios (se necesitan ${minimo} para leer el índice como tendencia). La cifra es referencial.`}
      className="rounded border border-[var(--alerta-media)] bg-[var(--ucn-tierra-suave)] px-2 py-0.5 text-xs font-semibold text-ucn-tierra-clara"
    >
      muestra insuficiente
    </ConAyuda>
  );
}

/**
 * Barra 100% apilada pos/neu/neg con ETIQUETADO DIRECTO del porcentaje.
 *
 * Se evaluó la diverging stacked bar (canónica para escalas Likert, con el
 * neutral partido al medio) y se descartó: para mostrar PORCENTAJES la 100%
 * apilada aprovecha mejor el espacio y el etiquetado directo resuelve la lectura.
 *
 * El porcentaje va DENTRO de cada segmento y solo si entra: por debajo de ~12%
 * de ancho el número no cabe y ensucia más de lo que informa. Esos casos se leen
 * igual en el tooltip y en la fila de conteos.
 */
const ANCHO_MINIMO_ETIQUETA = 12; // % de la barra

export function BarraSentimiento({
  pos, neu, neg, alta = false,
}: {
  pos: number;
  neu: number;
  neg: number;
  /** Barra gruesa con etiquetas; la fina (default) va sin texto. */
  alta?: boolean;
}) {
  const total = pos + neu + neg || 1;
  const partes = [
    { n: pos, color: COLOR_POS, label: "positivo" },
    { n: neu, color: COLOR_NEU, label: "neutral" },
    { n: neg, color: COLOR_NEG, label: "negativo" },
  ];
  return (
    <div
      className={`flex w-full overflow-hidden rounded bg-white/[0.06] ${alta ? "h-5" : "h-2"}`}
      title={`${nro(pos)} positivos · ${nro(neu)} neutrales · ${nro(neg)} negativos`}
      role="img"
      aria-label={
        `${Math.round((100 * pos) / total)} % positivo, ` +
        `${Math.round((100 * neu) / total)} % neutral, ` +
        `${Math.round((100 * neg) / total)} % negativo`
      }
    >
      {partes.map((p) => {
        const ancho = (100 * p.n) / total;
        return (
          <RellenoAnimado
            key={p.label}
            ancho={ancho}
            className="flex items-center justify-center"
            style={{ background: p.color }}
          >
            {alta && ancho >= ANCHO_MINIMO_ETIQUETA ? (
              <span className="text-xs font-bold tabular-nums" style={{ color: PALETA.panel }}>
                {porciento(Math.round(ancho))}
              </span>
            ) : null}
          </RellenoAnimado>
        );
      })}
    </div>
  );
}

/** Encabezado de bloque: título + rótulo de método opcional + bajada. */
export function TituloBloque({
  titulo, vidaMedia, ignoraRecencia, children, extra,
}: {
  titulo: string;
  /** Días del control global de recencia. Omitir = el bloque no lleva rótulo. */
  vidaMedia?: number;
  ignoraRecencia?: boolean;
  /** Bajada explicativa. Una línea, en criollo. */
  children?: ReactNode;
  extra?: ReactNode;
}) {
  return (
    <>
      <div className="mb-4 flex flex-wrap items-center gap-2 border-b border-[var(--portal-line)] pb-3">
        <h2 className="portal-title text-lg font-semibold text-slate-100">{titulo}</h2>
        {vidaMedia === undefined ? null : (
          <RotuloMetodo vidaMedia={vidaMedia} ignoraRecencia={ignoraRecencia} />
        )}
        {extra}
      </div>
      {children ? <p className="-mt-2 mb-3 text-sm text-slate-400">{children}</p> : null}
    </>
  );
}

/* -------------------------------------------------------------------------- */
/* SUB-PESTAÑAS — un solo patrón para todas las secciones.                     */
/* -------------------------------------------------------------------------- */
//
// POR QUÉ EXISTE: Conversación fue la primera en partirse en sub-secciones y su
// UI quedó escrita a mano dentro del Panel. Cuando el resto de las pestañas
// necesitó lo mismo, copiar ese bloque cuatro veces habría dejado cuatro
// implementaciones que se van separando de a poco. Acá vive una sola.
//
// LAS DOS DECISIONES QUE HACEN QUE ESTO SIRVA A UN DIRECTOR
// ---------------------------------------------------------
// 1. **El hint se VE, no se esconde en un `title`.** Un tooltip solo lo descubre
//    quien ya sabe que está ahí — o sea, quien no lo necesita. Debajo de los
//    botones va, en texto plano, qué contesta la sub-sección elegida.
// 2. **Los nombres son lo que el bloque RESPONDE, no cómo se llama por dentro.**
//    "Qué se está diciendo de un paro" en vez de "Léxico de vigilancia";
//    "Quincenas fuera de lo normal" en vez de "Detección de anomalías". Quien
//    entra al panel busca una respuesta, no un módulo.
//
// ⚠️ NO subdividir una sección de DOS bloques que se leen juntos. Partir por
// partir esconde: obliga a un clic para ver algo que estaba a la vista. Conviene
// cuando los bloques compiten por la atención o cuando apilados no entran en
// pantalla — que fue la razón medida para partir Conversación.

export interface SubSeccion<T extends string = string> {
  id: T;
  /** Lo que el director ve en el botón. Corto. */
  label: string;
  /** Qué contesta. Se muestra debajo, no es un tooltip. */
  hint: string;
}

export function SubPestanas<T extends string>({
  opciones,
  activa,
  onCambio,
  children,
  className = "space-y-4",
}: {
  opciones: readonly SubSeccion<T>[];
  activa: T;
  onCambio: (id: T) => void;
  /** Content of the active sub-tab; rendered inside its tabpanel. */
  children?: ReactNode;
  className?: string;
}) {
  const sel = opciones.find((o) => o.id === activa);
  const uid = useId();
  const mover = (e: React.KeyboardEvent<HTMLButtonElement>, i: number) => {
    const n = opciones.length;
    const destino =
      e.key === "ArrowRight" ? (i + 1) % n
      : e.key === "ArrowLeft" ? (i - 1 + n) % n
      : e.key === "Home" ? 0
      : e.key === "End" ? n - 1
      : null;
    if (destino === null) return;
    e.preventDefault();
    onCambio(opciones[destino].id);
    (e.currentTarget.parentElement?.children[destino] as HTMLElement | undefined)?.focus();
  };
  return (
    <>
    <div className="space-y-2">
      {/* SUBRAYADO, no píldoras. Las pestañas de sección ya son píldoras cian, y dos
          filas de píldoras una encima de la otra se leen como un solo grupo de seis
          botones: nadie tiene por qué deducir que la segunda fila depende de la
          primera. El subrayado es una familia visual distinta y la jerarquía se lee
          sola — cambia la FORMA, no solo el color. */}
      <div className="flex flex-wrap items-end gap-x-5 gap-y-1 border-b border-white/10"
           role="tablist">
        {opciones.map((o, i) => (
          <button
            key={o.id}
            id={`${uid}-${o.id}`}
            type="button"
            role="tab"
            aria-selected={activa === o.id}
            aria-controls={children === undefined ? undefined : `${uid}-panel`}
            tabIndex={activa === o.id ? 0 : -1}
            onKeyDown={(e) => mover(e, i)}
            onClick={() => onCambio(o.id)}
            className={
              "toque-alto -mb-px border-b-2 px-0.5 pb-2 text-sm transition " +
              (activa === o.id
                ? "border-[var(--portal-cyan)] font-semibold text-slate-100"
                : "border-transparent text-slate-500 hover:border-white/20 hover:text-slate-400")
            }
          >
            {o.label}
          </button>
        ))}
      </div>
      {sel ? <p className="hidden text-sm leading-5 text-slate-500 sm:block">{sel.hint}</p> : null}
    </div>
    {children === undefined ? null : (
      <div id={`${uid}-panel`} role="tabpanel" aria-labelledby={`${uid}-${activa}`} className={className}>
        {children}
      </div>
    )}
    </>
  );
}

/** Marcador de carga que RESERVA la altura de lo que va a aparecer. Reemplaza al
 *  texto "Cargando…" centrado: ese texto colapsaba la página al alto de la
 *  ventana y al llegar los datos volvía a crecer (salto de layout). `bloques` son
 *  las alturas (px) de las tarjetas esperadas; el texto queda solo para lectores
 *  de pantalla. */
export function Esqueleto({
  etiqueta = "Cargando…",
  bloques = [160, 280, 280],
}: {
  etiqueta?: string;
  bloques?: number[];
}) {
  return (
    <div role="status" aria-live="polite" aria-busy="true" className="space-y-6">
      <span className="sr-only">{etiqueta}</span>
      {bloques.map((alto, i) => (
        <div
          key={i}
          aria-hidden="true"
          className="boveda-placa-card portal-esqueleto"
          style={{ height: alto }}
        />
      ))}
    </div>
  );
}
