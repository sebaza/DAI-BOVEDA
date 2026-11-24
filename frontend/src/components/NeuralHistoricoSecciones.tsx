"use client";

// «Histórico»: la cabecera de cada sección (su población y su resumen con numerador y denominador) y las líneas de cuadre con la cifra oficial.
// Todo número viene del documento y cada resumen es un bloque propio: si el documento no lo trae (uno antiguo, o un programa sin ese bloque) dice «sin datos»
// en vez de caerse. Solo texto y una tabla; sin colores de mejor o peor.
import type { ReactNode } from "react";

import type { HistCuadre, HistEliminados, HistSiguieron, HistTrayectoria } from "../lib/neural";
import { COLOR_CAMBIO, COLOR_DEJAN, COLOR_ELIMINADOS, COLOR_SIGUIERON } from "../lib/neuralGraficosHistorico";
import { lineasCuadre, partesEmbudo, resumenAnio, SECCIONES, type SeccionHistorico } from "../lib/neuralHistoricoResumen";
import { HISTORICO_TEXTOS as TX, llenar } from "../lib/neuralLenguaSimple";
import { ChipPoblacion } from "./NeuralModeloEtiqueta";
import { Aviso, CARD, FILA, PocosCasos, TD, TH, TablaScroll, entero, pct } from "./NeuralUI";

const S = TX.secciones;

/** Tarjeta de una sección: su título, el chip de la población elegida y lo que se pasa por dentro (su población y su resumen). */
export function TarjetaSeccion({ id, titulo, children, siempreUcn = false }: { id: string; titulo: string; children: ReactNode; siempreUcn?: boolean }) {
  return (
    <section className={CARD} aria-labelledby={id}>
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
        <h2 id={id} className="min-w-0 text-lg font-semibold leading-7 text-[var(--portal-fg)]">{titulo}</h2>
        <ChipPoblacion soloUcn={siempreUcn} />
      </div>
      <div className="mt-2 space-y-2">{children}</div>
    </section>
  );
}

/** La línea de población con que abre cada sección: quiénes, cuántos y de qué período. */
export function LineaPoblacion({ texto }: { texto: string }) {
  return <p className="max-w-3xl text-sm leading-6 text-[var(--portal-fg)]">{texto}</p>;
}

/** Líneas de cuadre con la cifra oficial: la de SIES, la de Neural y la diferencia con cada causa. Solo texto. Sin cuadres, no pinta nada. */
export function Cuadres({ cuadres, esUcn }: { cuadres: readonly HistCuadre[] | null | undefined; esUcn: boolean }) {
  if (!cuadres || cuadres.length === 0) return null;
  return (
    <div className="max-w-3xl pt-1">
      <p className="text-xs font-semibold uppercase tracking-wider text-slate-400">{S.cuadre.titulo}</p>
      <ul className="mt-1 space-y-3 text-xs leading-5 text-[var(--portal-muted)]">
        {cuadres.map((c, i) => (
          <li key={`${c.indicador}-${i}`} className="min-w-0 space-y-0.5 [overflow-wrap:anywhere]">
            {lineasCuadre(c, esUcn).map((linea, j) => <p key={j}>{linea}</p>)}
          </li>
        ))}
      </ul>
    </div>
  );
}

const COLOR_PARTE: Record<string, string> = {
  egresados: COLOR_SIGUIERON, matriculados: "#9DBAD6", cambio_programa: COLOR_CAMBIO, dejaron_ucn: COLOR_DEJAN, eliminados: COLOR_ELIMINADOS, sin_informacion: "#8C9097",
};

/** «2015 a 2019», «2022 y 2023», «2019». */
function rangoAnios(r: readonly number[] | null | undefined): string {
  if (!r || r.length < 2) return "—";
  const [a, b] = r;
  return a === b ? String(a) : b - a === 1 ? `${a} y ${b}` : `${a} a ${b}`;
}

// ---------------------------------------------------------------------------
// Sección 1: trayectoria de una generación
// ---------------------------------------------------------------------------
/** `documentoNuevo`: el documento ya trae el bloque de trayectoria (tiene `horizonte_sem`). Un documento anterior a la
 * trayectoria no dice nada de las generaciones, así que muestra «sin datos» y no «no tiene generaciones». */
export function ResumenTrayectoria({ t, esUcn, documentoNuevo }: { t: HistTrayectoria | null | undefined; esUcn: boolean; documentoNuevo: boolean }) {
  const x = S.trayectoria;
  return (
    <TarjetaSeccion id="neural-hist-sec-trayectoria" titulo={S.titulos.trayectoria}>
      {t == null ? <Aviso>{documentoNuevo ? x.sinGeneraciones : S.sinResumen}</Aviso> : <ContenidoTrayectoria t={t} esUcn={esUcn} />}
    </TarjetaSeccion>
  );
}

function ContenidoTrayectoria({ t, esUcn }: { t: HistTrayectoria; esUcn: boolean }) {
  const x = S.trayectoria;
  const anios = String(t.horizonte_sem / 2);
  const partes = partesEmbudo(t);
  const e = t.embudo;
  const primerAnio = t.primer_anio;
  return (
    <>
      <LineaPoblacion texto={llenar(x.poblacion, { cohortes: rangoAnios(t.cohortes), anios, n: entero(t.n) })} />
      {t.pocos_casos ? <PocosCasos n={t.n} /> : null}
      <p className="max-w-3xl text-sm leading-6 text-[var(--portal-fg)]">
        {llenar(x.resumen, {
          n: entero(t.n), egresados: entero(e.egresados), matriculados: entero(e.matriculados), cambio: entero(e.cambio_programa),
          dejaron: entero(e.dejaron_ucn), eliminados: entero(e.eliminados),
        })}
        {e.sin_informacion > 0 ? <> {llenar(x.sinInformacion, { k: entero(e.sin_informacion) })}</> : null}
      </p>
      <p className="max-w-3xl text-sm leading-6 text-[var(--portal-fg)]">
        {primerAnio.no_siguieron != null
          ? llenar(x.inicioSegundoAnio, {
            a: entero(primerAnio.no_siguieron), n: entero(t.n), pct: pct(t.n > 0 ? primerAnio.no_siguieron / t.n : null, 0),
            con: entero(primerAnio.con_salida_registrada), sin: entero(primerAnio.sin_salida_registrada),
          })
          : llenar(x.primerAnio, { a: entero(primerAnio.dejaron), n: entero(t.n), pct: pct(t.n > 0 ? primerAnio.dejaron / t.n : null, 1) })}
        {/* Las salidas registradas en el 1.er año (que incluyen cambios de carrera, retenidos según SIES) no suman lo mismo
            que «no se matricularon»: con la regla nueva no se muestran aquí, sino en el gráfico por semestre. */}
        {primerAnio.no_siguieron == null ? (
          <>
            {" "}
            <span className="text-[var(--portal-muted)]">
              {llenar(x.primerAnioDetalle, { cambio: entero(primerAnio.cambio_programa), dejaron: entero(primerAnio.dejaron_ucn), eliminados: entero(primerAnio.eliminados) })}
            </span>
          </>
        ) : null}
      </p>
      <TablaScroll etiqueta={llenar(x.tablaTitulo, { anios })}>
        <table className="w-full text-left">
          <caption className="sr-only">{llenar(x.tablaTitulo, { anios })}</caption>
          <thead>
            <tr>
              <th className={`${TH} whitespace-normal`}>{x.tablaColumnas.parte}</th>
              <th className={`${TH} text-right`}>{x.tablaColumnas.n}</th>
              <th className={`${TH} whitespace-normal text-right`}>{llenar(x.tablaColumnas.pct, { n: entero(t.n) })}</th>
            </tr>
          </thead>
          <tbody>
            {partes.map((p) => (
              <tr key={p.clave} className={FILA}>
                <td className={TD}>
                  {x.partes[p.clave] ?? p.clave}
                  <span aria-hidden className="mt-1 block h-1.5 max-w-full rounded-sm" style={{ width: `${Math.max(1, p.pct * 100)}%`, background: COLOR_PARTE[p.clave] ?? "#8C9097" }} />
                </td>
                <td className={`${TD} text-right tabular-nums`}>{entero(p.n)}</td>
                <td className={`${TD} text-right tabular-nums`}>{pct(p.pct, 1)}</td>
              </tr>
            ))}
            <tr className={FILA}>
              <th scope="row" className={`${TD} font-semibold`}>{x.tablaTotal}</th>
              <td className={`${TD} text-right font-semibold tabular-nums`}>{entero(partes.reduce((s, p) => s + p.n, 0))}</td>
              <td className={`${TD} text-right font-semibold tabular-nums`}>{pct(1, 1)}</td>
            </tr>
          </tbody>
        </table>
      </TablaScroll>
      <details className="max-w-3xl text-xs leading-5 text-[var(--portal-muted)]">
        <summary className="min-h-11 cursor-pointer py-3 font-medium focus-visible:outline focus-visible:outline-2 focus-visible:outline-[var(--ucn-azul-claro)]">Qué se está mirando</summary>
        <p>{llenar(x.definicion, { anios })}</p>
      </details>
      <Cuadres cuadres={t.cuadre} esUcn={esUcn} />
    </>
  );
}

// ---------------------------------------------------------------------------
// Sección 2: generación reciente y modelo
// ---------------------------------------------------------------------------
export function ResumenReciente({ s, cohortes, esUcn }: { s: HistSiguieron | null | undefined; cohortes: string; esUcn: boolean }) {
  const x = S.reciente;
  return (
    <TarjetaSeccion id="neural-hist-sec-reciente" titulo={S.titulos.reciente}>
      {s == null ? <Aviso>{S.sinResumen}</Aviso> : (
        <>
          <LineaPoblacion texto={llenar(x.poblacion, { cohortes, n: entero(s.n) })} />
          {s.pocos_casos ? <PocosCasos n={s.n} /> : null}
          <p className="max-w-3xl text-sm leading-6 text-[var(--portal-fg)]">
            {llenar(x.resumen, {
              n: entero(s.n), s: entero(s.siguieron), pct: pct(s.pct_siguieron, 1), e: entero(Math.round(s.esperados)), pctE: pct(s.pct_esperado, 1),
              no: entero(s.n - s.siguieron),
            })}
          </p>
          {s.puente ? (
            <p className="max-w-3xl text-sm leading-6 text-[var(--portal-fg)]">
              {llenar(x.puente, { entradas: entero(s.puente.entradas), base: entero(s.puente.base_modelo), salieron: entero(s.puente.salieron_primer_semestre), otro: entero(s.puente.sin_t1_otro) })}
            </p>
          ) : null}
          <Cuadres cuadres={s.cuadre} esUcn={esUcn} />
        </>
      )}
    </TarjetaSeccion>
  );
}

// ---------------------------------------------------------------------------
// Sección 3: por año calendario
// ---------------------------------------------------------------------------
export function ResumenAnio({ e, esUcn }: { e: HistEliminados | null | undefined; esUcn: boolean }) {
  const x = S.anio;
  const fila = resumenAnio(e);
  return (
    <TarjetaSeccion id="neural-hist-sec-anio" titulo={S.titulos.anio}>
      <LineaPoblacion texto={x.poblacion} />
      {fila == null ? <Aviso>{S.sinResumen}</Aviso> : (
        <>
          {fila.pocos_casos ? <PocosCasos n={fila.eliminados} /> : null}
          <p className="max-w-3xl text-sm leading-6 text-[var(--portal-fg)]">
            {fila.matriculados != null
              ? llenar(x.resumen, { anio: String(fila.anio), x: entero(fila.eliminados), m: entero(fila.matriculados), pct: pct(fila.pct ?? (fila.matriculados > 0 ? fila.eliminados / fila.matriculados : null), 1) })
              : llenar(x.resumenSinMatricula, { anio: String(fila.anio), x: entero(fila.eliminados) })}
          </p>
          {fila.matriculados != null ? (
            <p className="max-w-3xl text-xs leading-5 text-[var(--portal-muted)]">
              {fila.fuente_matriculados === "banner" ? x.fuenteBanner : llenar(x.fuenteOtra, { fuente: fila.fuente_matriculados ?? "—" })}
            </p>
          ) : null}
          {fila.cuadre ? <Cuadres cuadres={[fila.cuadre]} esUcn={esUcn} /> : (
            <p className="max-w-3xl text-xs leading-5 text-[var(--portal-muted)]">{esUcn ? S.cuadre.sinOficial : S.cuadre.matriculaSoloUcn}</p>
          )}
        </>
      )}
    </TarjetaSeccion>
  );
}

// ---------------------------------------------------------------------------
// Selector de sección
// ---------------------------------------------------------------------------
/** Los botones de las cinco secciones; envuelven en el celular y cada uno mide al menos 44 px de alto. */
export function SelectorSeccion({ valor, onCambio }: { valor: SeccionHistorico; onCambio: (s: SeccionHistorico) => void }) {
  return (
    <div role="group" aria-label={S.etiqueta} className="flex max-w-full flex-wrap gap-2">
      {SECCIONES.map((id) => {
        const sel = id === valor;
        return (
          <button
            key={id}
            type="button"
            aria-pressed={sel}
            onClick={() => onCambio(id)}
            className={`min-h-11 max-w-full rounded-md border px-3 py-2 text-left text-sm leading-5 transition focus-visible:outline focus-visible:outline-2 focus-visible:outline-[var(--ucn-azul-claro)] ${
              sel
                ? "border-[var(--boveda-linea-fuerte)] bg-[var(--ucn-azul-suave)] font-semibold text-[var(--portal-fg)]"
                : "border-[var(--boveda-linea)] text-slate-400 hover:bg-white/[0.04] hover:text-[var(--portal-fg)]"
            }`}
          >
            {S.titulos[id]}
          </button>
        );
      })}
    </div>
  );
}
