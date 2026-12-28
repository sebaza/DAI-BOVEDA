"use client";

// RESUMEN — "¿cómo estamos?". La vista del director, en UNA pantalla.
//
// Tiene exactamente tres cosas: el estado general, si hay algo que revisar, y
// qué se movió respecto del período anterior. Nada más.
//
// Lo que se fue, y por qué:
//   * "De qué se habla" y "Cómo está cada área" -> pestaña COMPARAR. No son un
//     resumen: son un ranking de 9 facultades y 8 temas, y además estaban
//     DUPLICADOS con los gráficos de la vieja pestaña Explorar, con números que
//     ni siquiera coincidían (el tema "Otros" daba 58.7 en una y 64.3 en otra).
//   * Los sliders de método y los z-scores -> Conversación / Alertas. Un director
//     no decide la vida media de un comentario para saber cómo está la universidad.
//
// Lectura: "promedio del período" (sin decaimiento). Cada comentario del período
// pesa igual; la temperatura reciente vive en Conversación, donde el tiempo importa.

import { useCallback, useEffect, useState } from "react";
import { useSolicitudVigente } from "../lib/solicitud";
import { PALETA } from "@/lib/paleta";

import type {
  AnomaliaItem,
  DestacadosResponse,
  Filtro,
  ImpactoPalabrasResponse,
  MesSerie,
  PalabraDestacada,
  PosturaInstitucionalResponse,
  SintesisResponse,
} from "../lib/percepcion";
import { esCancelacion, percepcionApi } from "../lib/percepcion";
import type { Destino } from "./PercepcionPanel";
import { conclusionResumen, unidadDeteccion } from "../lib/percepcionConclusiones";
import { conSigno, num, pct } from "../lib/percepcionFormato";
import { PercepcionConflicto } from "./PercepcionConflicto";
import { PercepcionResumenSemanal } from "./PercepcionResumenSemanal";
import {
  BarraSentimiento,
  CARD,
  COLOR_COPPER,
  COLOR_NEG,
  COLOR_NEU,
  COLOR_POS,
  Conclusion,
  Delta,
  Indice,
  RotuloMetodo,
  SubPestanas,
  TituloBloque,
  colorIndice,
  fechaCorta,
  labelEmocion,
  lecturaIndice,
  nro,
  Esqueleto,
} from "./PercepcionUI";

/** "2026-06-01" -> "jun 26". El eje necesita etiquetas cortas o no entran. */
function mesCorto(iso?: string): string {
  if (!iso) return "";
  const d = new Date(`${iso}T00:00:00`);
  return d.toLocaleDateString("es-CL", { month: "short", year: "2-digit" }).replace(".", "");
}

/**
 * CÓMO FUE CAMBIANDO — la silueta del índice, mes a mes.
 *
 * NO repite la evolución de Conversación: esa es diaria, trailing, interactiva,
 * con bandas de eventos y clic-en-fecha. Esta responde una sola pregunta —
 * "¿veníamos subiendo o bajando?"— y se lee sin tocar nada.
 *
 * La escala es RELATIVA al rango de la serie, no 0-100: el índice se mueve entre
 * 55 y 70, así que barras desde cero serían doce rectángulos casi idénticos y no
 * se vería el movimiento, que es justamente lo único que este bloque aporta.
 */
function ComoFueCambiando({ meses }: { meses: MesSerie[] }) {
  const conDato = meses.filter((m) => m.indice != null);
  if (conDato.length < 2) return null;
  const valores = conDato.map((m) => m.indice as number);
  const min = Math.min(...valores);
  const max = Math.max(...valores);
  const rango = Math.max(max - min, 1);
  const ultimos = meses.slice(-18);
  const primero = conDato[0];
  const ultimo = conDato[conDato.length - 1];
  const delta = (ultimo.indice as number) - (primero.indice as number);

  return (
    <div className="mt-4 border-t border-white/5 pt-3">
      <div className="mb-2 flex flex-wrap items-baseline justify-between gap-2">
        <h3 className="text-xs font-medium text-slate-400">
          Cómo fue cambiando
        </h3>
        <span className="text-sm text-slate-500">
          {mesCorto(primero.mes)} → {mesCorto(ultimo.mes)} ·{" "}
          <strong style={{ color: delta > 0 ? COLOR_POS : delta < 0 ? COLOR_NEG : COLOR_NEU }}>
            {delta > 0 ? "▲ " : delta < 0 ? "▼ " : "— "}
            {conSigno(delta)} pts
          </strong>
        </span>
      </div>
      <div className="flex h-14 items-end gap-[3px]">
        {ultimos.map((m) => {
          const alto = m.indice == null ? 0 : 12 + (88 * ((m.indice as number) - min)) / rango;
          return (
            <span
              key={m.mes}
              className="flex-1 rounded-t"
              style={{
                height: `${alto}%`,
                background: m.indice == null ? "transparent" : colorIndice(m.indice),
                opacity: m.indice == null ? 0 : 0.85,
              }}
              title={
                m.indice == null
                  ? `${mesCorto(m.mes)}: sin datos`
                  : `${mesCorto(m.mes)}: índice ${num(m.indice)} · ${nro(m.n_comentarios)} comentarios`
              }
            />
          );
        })}
      </div>
      <div className="mt-1 flex justify-between text-sm text-slate-500">
        <span>{mesCorto(ultimos[0]?.mes)}</span>
        <span>escala {num(min, 0)}–{num(max, 0)}</span>
        <span>{mesCorto(ultimos[ultimos.length - 1]?.mes)}</span>
      </div>
    </div>
  );
}

/**
 * PALABRAS QUE MÁS PESAN — el vocabulario cargado, no el más frecuente.
 *
 * "La palabra más dicha" no informa: medido sobre el corpus real es
 * `felicitaciones` (121 apariciones, 0% negativo), y va a serlo todos los meses.
 * Lo que informa es `estudiantes` (n=37, 41% negativo) o `universidad` (n=34,
 * 26%): cuando alguien las nombra, buena parte de las veces es para quejarse.
 *
 * El vocabulario se valida sobre TODO el período, lo que además deja afuera los
 * handles de personas que el tokenizador no atrapa (ver la nota en el backend).
 */
/**
 * D · QUÉ CAMBIÓ, no qué se dice.
 *
 * Leave-one-out word impacts (Rieger et al., Text2Story'26 §3.2): se comparan las
 * dos ventanas por su vector de conteos y se mide cuánto MÁS se parecerían sin cada
 * palabra. La que más sube el parecido al sacarla es la que movió la conversación.
 *
 * Convive con «Las palabras que más pesan», que responde otra cosa: aquella ordena
 * por carga negativa (qué duele hoy), esta por CAMBIO respecto del período anterior.
 * Verificado sobre el corpus real: el ranking es estable ante corrimientos de la
 * ventana (75 % de solapamiento a 30 días, 90 % a 90).
 */
function QueCambio({ data }: { data: ImpactoPalabrasResponse }) {
  if (!data.hay_datos || !data.palabras.length) {
    return (
      <p className="text-sm text-slate-500">
        {data.motivo ?? "Sin período anterior comparable en esta ventana."}
      </p>
    );
  }
  const max = Math.max(...data.palabras.map((p) => Math.abs(p.impacto))) || 1;
  return (
    <>
      <ul className="space-y-1">
        {data.palabras.map((p) => {
          const subio = p.delta > 0;
          return (
            <li key={p.texto} className="flex items-center gap-2 text-sm">
              <span className="w-28 shrink-0 truncate text-slate-100">{p.texto}</span>
              <span className="h-2 flex-1 overflow-hidden rounded-full bg-white/[0.05]">
                <span
                  className={`block h-full rounded-full ${
                    subio ? "bg-[color-mix(in_srgb,var(--portal-cyan)_70%,transparent)]" : "bg-[color-mix(in_srgb,var(--portal-copper)_70%,transparent)]"
                  }`}
                  style={{ width: `${(Math.abs(p.impacto) / max) * 100}%` }}
                />
              </span>
              <span className="w-24 shrink-0 text-right text-slate-500">
                {nro(p.n_previo)} → {nro(p.n_actual)}
              </span>
              <span
                className={`w-10 shrink-0 text-right font-semibold ${
                  subio ? "text-ucn-azul-claro" : "text-ucn-tierra-clara"
                }`}
              >
                {subio ? "+" : ""}{p.delta}
              </span>
            </li>
          );
        })}
      </ul>
      <p className="mt-1.5 text-sm leading-4 text-slate-500">
        Sobre {nro(data.vocabulario)} palabras presentes en los dos períodos
        {data.similitud === null ? null : ` · parecido entre períodos ${num(data.similitud, 2)}`}.
        Solo entran las que se dicen en ambos: una palabra que aparece de la nada
        daría el impacto máximo por el solo hecho de ser nueva.
      </p>
    </>
  );
}

function PalabrasQuePesan({
  palabras, minimo,
}: {
  palabras: PalabraDestacada[];
  minimo: number;
}) {
  if (palabras.length === 0) return null;
  return (
    <div className={CARD}>
      <TituloBloque titulo="Las palabras que más pesan" vidaMedia={0}>
        No las más repetidas —esas son siempre “felicitaciones” y “gracias”— sino las que
        arrastran más comentarios <strong className="text-slate-400">negativos</strong>. Solo
        entran palabras dichas en al menos {minimo} comentarios del período.
      </TituloBloque>
      <ul className="space-y-1.5">
        {palabras.map((p) => (
          <li key={p.texto} className="flex flex-wrap items-center gap-3">
            <span className="w-32 shrink-0 truncate text-sm font-semibold text-slate-100">
              {p.texto}
            </span>
            <span className="min-w-[120px] flex-1">
              <BarraSentimiento pos={p.n_pos} neu={p.n_neu} neg={p.n_neg} />
            </span>
            <span className="shrink-0 text-xs tabular-nums text-slate-500">
              {nro(p.n)} comentarios
            </span>
            <span
              className="w-24 shrink-0 text-right text-xs font-semibold tabular-nums"
              style={{ color: p.pct_neg >= 30 ? COLOR_NEG : COLOR_NEU }}
            >
              {pct(p.pct_neg)} negativo
            </span>
          </li>
        ))}
      </ul>
    </div>
  );
}

/**
 * ALERTAS ACTIVAS — el puente al detalle.
 *
 * El director no tiene que acordarse de ir a mirar otra pestaña: si hay algo, se
 * lo decimos acá con un número y un botón. Si no hay nada, también se lo decimos
 * — "sin alertas" es información, no un bloque vacío.
 */
function AlertasActivas({
  anomalias, unidadSemanas, nFamilias, nMenciones, onVerAlertas,
}: {
  anomalias: AnomaliaItem[];
  unidadSemanas: number;
  nFamilias: number;
  nMenciones: number;
  onVerAlertas?: () => void;
}) {
  const hay = anomalias.length > 0 || nFamilias > 0;
  const top = [...anomalias].sort((a, b) => b.severidad - a.severidad).slice(0, 2);
  const unidad = unidadDeteccion(unidadSemanas);
  return (
    <div className={`${CARD} ${hay ? "border-[var(--alerta-media)]" : "border-[var(--ucn-azul-borde)]"}`}>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="min-w-0">
          <h2 className="text-sm font-medium text-slate-100">
            {hay ? "Hay señales para revisar" : "Sin alertas en este período"}
          </h2>
          <div className="mt-1 text-sm leading-5 text-slate-400">
            {hay ? (
              <>
                {anomalias.length > 0 ? (
                  <>
                    <strong className="text-ucn-tierra-clara">{anomalias.length}</strong>{" "}
                    {anomalias.length === 1 ? `${unidad.singular} se apartó` : `${unidad.plural} se apartaron`} de su
                    historia reciente
                  </>
                ) : null}
                {anomalias.length > 0 && nFamilias > 0 ? " · " : ""}
                {nFamilias > 0 ? (
                  <>
                    <strong className="text-ucn-tierra-clara">{nro(nMenciones)}</strong> menciones de
                    términos bajo vigilancia en {nFamilias}{" "}
                    {nFamilias === 1 ? "categoría" : "categorías"}
                  </>
                ) : null}
                {top.length > 0 ? (
                  <> · la más marcada: {top.map((a) => fechaCorta(a.fecha)).join(", ")}</>
                ) : null}
              </>
            ) : (
              "Ningún período se apartó de su historia reciente y no hay menciones de términos de conflicto."
            )}
          </div>
        </div>
        {onVerAlertas ? (
          <button
            type="button"
            onClick={onVerAlertas}
            className="shrink-0 rounded border border-[color-mix(in_srgb,var(--portal-cyan)_40%,transparent)] bg-[color-mix(in_srgb,var(--portal-cyan)_10%,transparent)] px-4 py-1.5 text-sm font-semibold text-ucn-azul-claro transition hover:bg-[color-mix(in_srgb,var(--portal-cyan)_20%,transparent)]"
          >
            Ver alertas →
          </button>
        ) : null}
      </div>
    </div>
  );
}

/** POSTURA INSTITUCIONAL — la pregunta que el tablero no podía contestar.
 *
 * Va JUSTO DEBAJO del titular de sentimiento y no mezclada con él, porque la
 * gracia es poder comparar las dos lecturas: el tono dice cómo se habla, la
 * postura dice a quién le sirve. En este corpus el 73 % de los comentarios tiene
 * tono positivo pero sólo el 45 % es favorable a la UCN — esa brecha es el dato.
 *
 * ⚠️ NO entra en el índice. El índice mide temperatura de la conversación y está
 * ponderado por probabilidad; meter la postura adentro volvería a fusionar dos
 * constructos, que es exactamente el error que esta dimensión vino a corregir.
 */
function PosturaInstitucional({
  data, onIrA,
}: { data: PosturaInstitucionalResponse; onIrA?: (d: Destino) => void }) {
  if (!data.hay_datos || !data.distribucion.length) return null;
  // PALETA PROPIA, distinta a la del sentimiento A PROPÓSITO.
  //
  // El sentimiento usa verde/gris/rojo. Si la postura usara los mismos colores se
  // leería como "otro gráfico de lo mismo", y es justo al revés: la gracia de este
  // bloque es que mide OTRA COSA. Azul/naranja lo despega de un vistazo.
  //
  // De yapa, azul-naranja es un par seguro para daltonismo rojo-verde, que es
  // precisamente el que la paleta de sentimiento no cubre.
  const COLOR: Record<string, string> = {
    favorable: PALETA.favorable,
    neutral: PALETA.neutro,
    adverso: PALETA.adverso,
  };
  return (
    <div className={CARD}>
      <TituloBloque titulo="Postura hacia la UCN" ignoraRecencia>
        Distinta del tono: «¿paro? 😍» es positivo y adverso a la vez. Se deduce del
        tono y del tema; la regla coincide en el 80,7 % de los casos con una revisión hecha
        por personas, sin confundir favorable con adverso. «Adverso a la UCN» suma los
        comentarios negativos y los neutros de cuentas de federaciones estudiantiles; por
        eso supera al número de comentarios negativos.
      </TituloBloque>

      {/* Barra apilada: el reparto se lee de un vistazo y los porcentajes suman 100. */}
      <div className="mt-2 flex h-3 w-full overflow-hidden rounded-full bg-slate-800">
        {data.distribucion.map((d) =>
          d.pct > 0 ? (
            <div
              key={d.postura}
              style={{ width: `${d.pct}%`, background: COLOR[d.postura] ?? PALETA.neutro }}
              title={`${d.etiqueta}: ${nro(d.n)} (${pct(d.pct)})`}
            />
          ) : null,
        )}
      </div>
      <div className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-sm">
        {data.distribucion.map((d) => (
          <span key={d.postura} className="flex items-center gap-1.5 text-slate-400">
            <span
              className="inline-block h-2 w-2 rounded-full"
              style={{ background: COLOR[d.postura] ?? PALETA.neutro }}
            />
            {d.etiqueta} <span className="text-slate-100">{pct(d.pct)}</span>
            <span className="text-slate-500">({nro(d.n)})</span>
          </span>
        ))}
      </div>

      {data.temas_adversos.length > 0 && (
        <div className="mt-3 border-t border-slate-800 pt-2">
          {/* La pregunta que sigue SIEMPRE al titular es «¿de dónde sale lo adverso?».
              Sin esto habría que abrir la lista de comentarios para contestarla. */}
          <p className="text-sm text-slate-500">
            De dónde sale lo adverso
            {/* Sin voseo: español latinoamericano neutro (regla de Alberto, 2026-08-07). */}
            {onIrA ? <span className="text-slate-500"> · toque un tema para leerlo</span> : null}
          </p>
          {/* CADA TEMA ES UN SALTO a la conversación que lo sostiene.
              Es la pregunta que sigue siempre a este bloque —«¿y qué dicen?»— y
              hasta ahora había que cruzar a mano: cambiar de pestaña, encontrar el
              filtro de tema, elegirlo. Cuatro pasos entre el dato y su evidencia,
              y por eso casi nadie los daba. Va a "publicaciones" y no a la línea de
              tiempo porque lo que se busca acá son los POSTS concretos. */}
          <ul className="mt-1 space-y-0.5">
            {data.temas_adversos.map((t) => {
              const fila = (
                <>
                  <span className="text-slate-400 group-hover:text-slate-100">{t.etiqueta}</span>
                  <span className="text-slate-500">{nro(t.n)} comentarios</span>
                  {/* Mismo naranja que la barra: el número habla de lo adverso y
                      tiene que leerse como parte de esa serie, no como un acento suelto. */}
                  <span className="ml-auto" style={{ color: COLOR.adverso }}>
                    {pct(t.pct)} del tema
                  </span>
                </>
              );
              if (!onIrA) {
                return (
                  <li key={t.tema} className="flex items-baseline gap-2 text-sm">{fila}</li>
                );
              }
              return (
                <li key={t.tema}>
                  <button
                    type="button"
                    onClick={() =>
                      onIrA({
                        vista: "conversacion",
                        sub: "publicaciones",
                        filtro: { tema: t.tema },
                        desde: `${t.etiqueta} · ${pct(t.pct)} adverso`,
                      })
                    }
                    className="toque-alto group -mx-1.5 flex w-[calc(100%+0.75rem)] items-baseline gap-2 rounded-lg px-1.5 py-1 text-left text-sm transition hover:bg-white/[0.06]"
                    title={`Ver de qué se habla en «${t.etiqueta}»`}
                  >
                    {fila}
                    <span className="text-slate-500 transition group-hover:text-slate-400">→</span>
                  </button>
                </li>
              );
            })}
          </ul>
          {/* El otro destino natural de este bloque. Un tema adverso lleva a lo que
              se DIJO (Conversación); el reparto entre áreas lleva a dónde DUELE
              (Comparar). Son las dos mitades de «¿por qué?» y conviene que las dos
              salgan del mismo lugar. */}
          {onIrA ? (
            <button
              type="button"
              onClick={() => onIrA({ vista: "comparar", sub: "temas" })}
              className="toque mt-2 text-sm text-slate-500 underline decoration-slate-700 underline-offset-2 transition hover:text-slate-400 hover:decoration-slate-500"
            >
              Ver cómo se reparte entre áreas →
            </button>
          ) : null}
        </div>
      )}
    </div>
  );
}

/** Las dos preguntas del Resumen.
 *
 * ⚠️ EL CORTE NO ES POR LARGO, ES POR MOMENTO. El Resumen es la pestaña de "un
 * vistazo": es lo primero que abre un director y esconder el estado detrás de un
 * clic iría contra su propósito. Por eso "Cómo estamos" se queda con TODO lo que
 * contesta esa pregunta —el párrafo semanal, el índice, el conflicto, la postura
 * y el aviso de alertas activas— y lo único que se corre a la segunda es el
 * DETALLE del movimiento, que se consulta después de saber cómo estamos.
 *
 * Si alguna vez hay que sacarle algo a la primera, que no sea el índice ni las
 * alertas activas: son las dos cosas por las que alguien entra acá. */
const SUB_RESUMEN = [
  {
    id: "estado",
    label: "¿Cómo estamos?",
    hint:
      "El estado del período: el índice con su distribución, si hay algo que requiera " +
      "atención, los comentarios negativos y el resumen en palabras.",
  },
  {
    id: "cambio",
    label: "¿Qué cambió?",
    hint:
      "El movimiento respecto del período anterior: qué temas se movieron, qué emoción " +
      "ganó terreno y qué palabras pesan más en la conversación.",
  },
] as const;

export function PercepcionResumen({
  filtro, sub, onSub, onVerAlertas, onVerComparar, onIrA,
}: {
  filtro: Filtro;
  /** Controlled by the panel so it can travel in the page address. */
  sub: "estado" | "cambio";
  onSub: (s: "estado" | "cambio") => void;
  /** Salta a la pestaña Alertas. Opcional para poder montar el bloque solo. */
  onVerAlertas?: () => void;
  /** Salta a la pestaña Comparar, que es donde vive el detalle por tema y área. */
  onVerComparar?: () => void;
  /** Salto CON CONTEXTO: lleva el filtro y la sub-pestaña del dato que se tocó.
   *
   * Es la diferencia entre cambiar de pestaña y navegar. `onVerComparar` deja al
   * director en Comparar mirando todo; esto lo deja mirando exactamente el tema
   * del que venía. Opcional: sin él las filas se renderizan como texto plano y el
   * componente sigue montándose suelto. */
  onIrA?: (d: Destino) => void;
}) {
  const [data, setData] = useState<SintesisResponse | null>(null);
  const [anomalias, setAnomalias] = useState<AnomaliaItem[]>([]);
  const [unidadSemanas, setUnidadSemanas] = useState(2);
  const [nFamilias, setNFamilias] = useState(0);
  const [nMenciones, setNMenciones] = useState(0);
  const [dest, setDest] = useState<DestacadosResponse | null>(null);
  const [impacto, setImpacto] = useState<ImpactoPalabrasResponse | null>(null);
  const [postura, setPostura] = useState<PosturaInstitucionalResponse | null>(null);
  const [cargando, setCargando] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const nueva = useSolicitudVigente();
  const cargar = useCallback(async () => {
    const ctrl = nueva();
    const opts = { signal: ctrl.signal };
    setCargando(true);
    setError(null);
    try {
      // nivel/orden fijos: los cortes por tema y área se muestran en Comparar,
      // que es quien tiene los selectores. Acá solo se usan el titular y los cambios.
      const [s, a, t, d, imp, pos] = await Promise.all([
        percepcionApi.sintesisDelPeriodo(filtro, opts),
        percepcionApi.anomalias(filtro, opts).catch(() => null),
        percepcionApi.terminos(filtro, opts).catch(() => null),
        percepcionApi.destacados(filtro, opts).catch(() => null),
        percepcionApi.impactoPalabras(filtro, opts).catch(() => null),
        percepcionApi.postura(filtro, opts).catch(() => null),
      ]);
      if (ctrl.signal.aborted) return;
      setData(s);
      setPostura(pos);
      setDest(d);
      setImpacto(imp);
      setAnomalias(a?.items ?? []);
      setUnidadSemanas(a?.config?.unidad_semanas ?? 2);
      setNFamilias(t?.familias.length ?? 0);
      setNMenciones(t?.global?.n_con_termino ?? 0);
    } catch (e) {
      if (esCancelacion(e)) return;
      setError(e instanceof Error ? e.message : "No se pudo cargar el resumen.");
    } finally {
      if (!ctrl.signal.aborted) setCargando(false);
    }
  }, [filtro, nueva]);

  useEffect(() => {
    void cargar();
  }, [cargar]);

  if (!data && cargando) {
    return (
      <Esqueleto etiqueta="Cargando resumen…" bloques={[140, 300, 300, 260]} />
    );
  }
  // El error solo tapa la vista si NO hay nada que mostrar. Con datos previos en
  // pantalla se avisa arriba y se deja el contenido: que una recarga fallida
  // vacíe el tablero es peor que el error.
  if (error && !data) {
    return (
      <div className={CARD}>
        <p className="text-sm text-ucn-tierra-clara">{error}</p>
      </div>
    );
  }
  if (!data || !data.hay_datos || !data.global) {
    return (
      <div className={CARD}>
        <p className="py-6 text-center text-sm text-slate-500">
          No hay datos de percepción para este filtro.
        </p>
      </div>
    );
  }

  const g = data.global;
  const min = data.n_min_evidencia;

  return (
    <div
      className="space-y-4 transition-opacity duration-200"
      /* Señal de refresco DELIBERADAMENTE tenue: un atenuado leve en vez de un
         spinner o un vaciado. Con el debounce de 350 ms la recarga dura poco y
         parpadear en cada cambio de filtro cansa la vista. */
      style={{ opacity: cargando ? 0.55 : 1 }}
      aria-busy={cargando}
    >
      {error ? (
        <div className="rounded-md border border-[var(--alerta-media)] bg-[var(--ucn-tierra-suave)] px-4 py-2 text-sm text-ucn-tierra-clara">
          {error}
          {cargando ? " · reintentando…" : ""}
        </div>
      ) : null}

      <SubPestanas opciones={SUB_RESUMEN} activa={sub} onCambio={onSub}>

      {sub !== "estado" ? null : (
      <>
      <Conclusion>{conclusionResumen(data)}</Conclusion>

      {/* Titular: el estado general en una línea. */}
      <div className={CARD}>
        <div className="flex flex-wrap items-center gap-2">
          <h2 className="text-xs font-medium text-slate-400">
            Percepción del período
          </h2>
          {/* Always the plain average of the range (see sintesisDelPeriodo), whatever the recency control says. */}
          <RotuloMetodo vidaMedia={0} />
        </div>
        <div className="mt-1 flex items-baseline gap-3">
          <span className="text-4xl font-bold" style={{ color: colorIndice(g.indice) }}>
            {num(g.indice)}
          </span>
          <span className="text-base text-slate-400">{lecturaIndice(g.indice)}</span>
        </div>
        <div className="mt-1 text-sm text-slate-500">
          {nro(g.n_comentarios)} comentarios · {fechaCorta(data.periodo?.desde)} –{" "}
          {fechaCorta(data.periodo?.hasta)}
          {g.emocion_dominante ? (
            <>
              {" "}· emoción predominante:{" "}
              <strong className="text-slate-400">
                {labelEmocion(g.emocion_dominante.emocion, g.emocion_dominante.etiqueta)}
              </strong>{" "}
              ({pct(g.emocion_dominante.pct)})
            </>
          ) : null}
        </div>
        {g.distribucion === null ? (
          <p className="mt-3 text-sm text-slate-500">Pocos comentarios: detalle oculto</p>
        ) : (
        <div className="mt-3">
          <BarraSentimiento
            pos={g.distribucion.positivo}
            neu={g.distribucion.neutral}
            neg={g.distribucion.negativo}
            alta
          />
          <div className="mt-2 flex flex-wrap items-center gap-4 text-sm text-slate-400">
            <span className="flex items-center gap-1.5">
              <span className="h-2 w-2 rounded-full" style={{ background: COLOR_POS }} />
              Positivo ({nro(g.distribucion.positivo)})
            </span>
            <span className="flex items-center gap-1.5">
              <span className="h-2 w-2 rounded-full" style={{ background: COLOR_NEU }} />
              Neutral ({nro(g.distribucion.neutral)})
            </span>
            <span className="flex items-center gap-1.5">
              <span className="h-2 w-2 rounded-full" style={{ background: COLOR_NEG }} />
              Negativo ({nro(g.distribucion.negativo)})
            </span>
          </div>
          <p className="mt-1 text-sm text-slate-500">
            Reparto según el tono de cada comentario, sobre los que ya tienen tema asignado.
          </p>
        </div>
        )}
        {/* La silueta va DENTRO del titular: un número sin su trayectoria no
            dice si estamos bien o si veníamos peor. */}
        {dest ? <ComoFueCambiando meses={dest.serie_mensual} /> : null}
      </div>

      {/* Active alerts right after the index card. */}
      <AlertasActivas
        anomalias={anomalias}
        unidadSemanas={unidadSemanas}
        nFamilias={nFamilias}
        nMenciones={nMenciones}
        onVerAlertas={onVerAlertas}
      />
      {/* PEGADO al índice, y a propósito. El índice es un promedio de tono: sobre
          cientos de mensajes amables, una decena de mensajes duros no lo mueve. Leerlo
          solo durante un conflicto es cómo se llega a la conclusión contraria. */}
      <PercepcionConflicto filtro={filtro} />

      {postura ? <PosturaInstitucional data={postura} onIrA={onIrA} /> : null}

      {/* The AI-written weekly text goes last: everything above is deterministic. It does
          not take `filtro`: it is university-wide and per closed week. */}
      <PercepcionResumenSemanal />
      </>
      )}

      {sub !== "cambio" ? null : (
      <>

      {/* QUÉ CAMBIÓ: es lo que no se sabía antes de abrir el tablero. Reemplazó a
          "Focos de atención" (índice < 50), que quedó vacío apenas se corrigió la
          clasificación — y "lo más hablado" habría repetido siempre Académico y
          Eventos. Lo informativo es el movimiento. */}
      <div className={CARD}>
        <TituloBloque titulo="Qué cambió" vidaMedia={0}>
          {data.periodo_anterior ? (
            <>
              Comparado con el período anterior ({fechaCorta(data.periodo_anterior.desde)} –{" "}
              {fechaCorta(data.periodo_anterior.hasta)}). Solo temas con al menos {min}{" "}
              comentarios: con menos, una variación del 300 % es azar.
            </>
          ) : (
            <>Elija un rango acotado (1 mes, 3 meses, 1 año…) para comparar contra el período previo.</>
          )}
        </TituloBloque>
        {/* La emoción que más creció va DENTRO de "Qué cambió": es la misma
            pregunta (¿qué se movió?) mirada por otro lado. El bloque de temas
            responde "en qué se habla distinto"; esta línea, "con qué ánimo". */}
        {dest?.emocion_cambio ? (
          <p className="mb-3 rounded-md border border-white/5 bg-white/[0.02] px-3 py-2 text-sm leading-5 text-slate-400">
            La emoción que más ganó terreno es{" "}
            <strong style={{ color: COLOR_COPPER }}>
              {labelEmocion(dest.emocion_cambio.emocion, dest.emocion_cambio.etiqueta)}
            </strong>
            : pasó de {pct(dest.emocion_cambio.pct_anterior)} a {pct(dest.emocion_cambio.pct)} de la
            conversación{" "}
            <strong className="text-slate-400">({conSigno(dest.emocion_cambio.delta_pp)} pts)</strong>
            {dest.emocion_cambio.es_nueva ? " — no aparecía en el período anterior" : ""}.
          </p>
        ) : null}
        {data.cambios.length > 0 ? (
          <ul className="space-y-2">
            {data.cambios.map((c) => (
              <li
                key={c.tema}
                className="flex flex-wrap items-center justify-between gap-3 rounded-md border border-white/5 bg-white/[0.02] px-3 py-2"
              >
                <div className="min-w-0">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="text-sm font-semibold text-slate-100">{c.etiqueta}</span>
                    {c.es_nuevo ? (
                      <span className="rounded border border-[var(--ucn-azul-borde)] bg-[var(--ucn-azul-suave)] px-2 py-0.5 text-xs font-semibold text-ucn-azul-claro">
                        nuevo este período
                      </span>
                    ) : null}
                  </div>
                  <div className="mt-0.5 text-sm text-slate-400">
                    {nro(c.n_comentarios)} comentarios
                    {!c.es_nuevo ? ` (antes ${nro(c.n_anterior)})` : ""}
                    {c.emocion_dominante
                      ? ` · ${labelEmocion(c.emocion_dominante.emocion, c.emocion_dominante.etiqueta)}`
                      : ""}
                  </div>
                </div>
                <div className="flex shrink-0 items-center gap-4">
                  <Delta valor={c.delta_volumen_pct} sufijo="%" titulo="volumen" />
                  <Delta valor={c.delta_indice} sufijo=" pts" titulo="índice" />
                  <Indice valor={c.indice} evidencia />
                </div>
              </li>
            ))}
          </ul>
        ) : (
          <p className="py-4 text-center text-sm text-slate-500">
            {data.periodo_anterior
              ? `Ningún tema alcanza los ${min} comentarios en este período.`
              : "Con el rango en “Todo” no hay período previo contra el cual comparar."}
          </p>
        )}
      </div>

      {/* Qué se dice, literalmente. Es lo único de "vocabulario" que aparece en
          el Resumen: la nube completa vive en Conversación. */}
      {dest ? (
        <PalabrasQuePesan
          palabras={dest.palabras}
          minimo={dest.vocabulario_min}
        />
      ) : null}

      {/* Y qué CAMBIÓ. Es la otra mitad de la pregunta: el bloque de arriba dice
          qué duele hoy (ordena por carga negativa), este dice qué se movió
          respecto del período anterior. Van juntos y no se reemplazan. */}
      {impacto ? (
        <div className={CARD}>
          <TituloBloque titulo="Qué cambió respecto del período anterior">
            Palabras que más movieron la conversación: las que, si se quitaran, harían
            que los dos períodos se parecieran más. En <span className="text-ucn-azul-claro">cian</span>{" "}
            las que crecieron, en <span className="text-ucn-tierra-clara">cobre</span> las que se retrajeron.
          </TituloBloque>
          <QueCambio data={impacto} />
        </div>
      ) : null}

      {/* Puente a COMPARAR. El desglose por tema y por área no está acá a
          propósito —es un ranking, no un resumen— pero el director tiene que
          saber dónde encontrarlo. */}
      {onIrA || onVerComparar ? (
        <button
          type="button"
          // Con `onIrA` abre además la SUB-pestaña: dejar al director en Comparar
          // sin decirle en cuál de sus tres vistas lo obliga a buscar de nuevo lo
          // que venía siguiendo. `onVerComparar` queda de respaldo.
          onClick={() =>
            onIrA
              ? onIrA({ vista: "comparar", sub: "estado" })
              : onVerComparar?.()
          }
          className="w-full rounded-md border border-white/10 bg-white/[0.02] px-4 py-3 text-left transition hover:border-white/20 hover:bg-white/[0.05]"
        >
          <span className="text-sm font-medium text-slate-100">
            ¿Dónde está el problema? →
          </span>
          <span className="mt-0.5 block text-sm text-slate-500">
            El desglose por tema y por facultad, departamento o sede está en{" "}
            <strong className="text-slate-400">Comparar</strong>.
          </span>
        </button>
      ) : null}
      </>
      )}
      </SubPestanas>
    </div>
  );
}

export default PercepcionResumen;
