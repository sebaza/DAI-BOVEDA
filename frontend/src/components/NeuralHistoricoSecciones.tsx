"use client";

// «Histórico»: la cabecera de cada sección (su población y su resumen con numerador y denominador) y las líneas de cuadre con la cifra oficial.
// Todo número viene del documento y cada resumen es un bloque propio: si el documento no lo trae (uno antiguo, o un programa sin ese bloque) dice «sin datos»
// en vez de caerse. Solo texto y una tabla; sin colores de mejor o peor.
import type { ReactNode } from "react";

import type { HistCuadre, HistEliminados, HistGeneraciones, HistSiguieron, HistTrayectoria } from "../lib/neural";
import { etiquetaGeneracion, filasTrayectoriaGeneraciones, notaObservacionGeneracion, partesGeneraciones } from "../lib/neuralGeneraciones";
import { opcionGeneracionesApiladas } from "../lib/neuralGraficosPasoEspera";
import { lineasAparteAnio, pasosPuenteModelo, resumenAnio, SECCIONES, type SeccionHistorico } from "../lib/neuralHistoricoResumen";
import { registroEliminacionIncompleto } from "../lib/neuralAnioParcial";
import { HISTORICO_TEXTOS as TX, PASO_ESPERA_TEXTOS as TXG, llenar, periodoLegible } from "../lib/neuralLenguaSimple";
import { EChartsChart } from "./EChartsChart";
import { BarraEmbudo } from "./NeuralHistoricoPortada";
import { ChipPoblacion } from "./NeuralModeloEtiqueta";
import { Puente, PuenteCuadre } from "./NeuralPuente";
import { Aviso, CARD, MarcoGrafico, PocosCasos, entero, pct, type DatosGrafico } from "./NeuralUI";

const S = TX.secciones;

/** Tarjeta de una sección: su título, el chip de la población elegida y lo que se pasa por dentro (su población y su resumen). */
export function TarjetaSeccion({ id, titulo, children, siempreUcn = false }: { id: string; titulo: string; children: ReactNode; siempreUcn?: boolean }) {
  return (
    <section className={CARD} aria-labelledby={id}>
      <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
        <h2 id={id} tabIndex={-1} className="min-w-0 text-lg focus:outline-none focus-visible:outline focus-visible:outline-2 focus-visible:outline-[var(--ucn-azul-claro)] font-semibold leading-7 text-[var(--portal-fg)]">{titulo}</h2>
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
    <details className="max-w-3xl pt-1">
      <summary className="min-h-11 cursor-pointer py-3 text-sm font-medium text-[var(--portal-muted)] focus-visible:outline focus-visible:outline-2 focus-visible:outline-[var(--ucn-azul-claro)]">{S.cuadre.resumen}</summary>
      <p className="text-xs font-medium text-slate-400">{S.cuadre.titulo}</p>
      <ul className="mt-1 space-y-3 text-xs leading-5 text-[var(--portal-muted)]">
        {cuadres.map((c, i) => (
          <li key={`${c.indicador}-${i}`} className="min-w-0 space-y-0.5 [overflow-wrap:anywhere]">
            <PuenteCuadre c={c} esUcn={esUcn} />
          </li>
        ))}
      </ul>
    </details>
  );
}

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
export function ResumenTrayectoria({ t, esUcn, documentoNuevo, generaciones }: { t: HistTrayectoria | null | undefined; esUcn: boolean; documentoNuevo: boolean; generaciones?: HistGeneraciones | null }) {
  const x = S.trayectoria;
  return (
    <TarjetaSeccion id="neural-hist-sec-trayectoria" titulo={S.titulos.trayectoria}>
      {t == null ? <Aviso>{documentoNuevo ? x.sinGeneraciones : S.sinResumen}</Aviso> : <ContenidoTrayectoria t={t} esUcn={esUcn} generaciones={generaciones} />}
    </TarjetaSeccion>
  );
}

/** Una barra apilada al 100 % por generación de ingreso, TODAS las del documento (mismas partes y colores que la barra de la portada), con «Ver los datos». Las generaciones cuyo
 *  seguimiento no termina llevan «(en curso)» y muestran lo observado hasta el corte (sin proyectar). Sin generaciones en el documento (uno antiguo) queda la barra única del embudo. */
function TrayectoriaPorGeneracion({ t, generaciones }: { t: HistTrayectoria; generaciones?: HistGeneraciones | null }) {
  const filas = filasTrayectoriaGeneraciones(generaciones?.filas ?? []);
  if (filas.length === 0) return <BarraEmbudo t={t} />;
  const desde = filas[0].cohorte;
  const hasta = filas[filas.length - 1].cohorte;
  const g = opcionGeneracionesApiladas(filas);
  const claves = partesGeneraciones(filas);
  const hayEnCurso = filas.some((f) => f.estado === "en_curso");
  const nombre = (k: string) => S.trayectoria.partes[k] ?? k;
  const datos: DatosGrafico = {
    columnas: [TXG.trayectoriaGeneracion, TXG.trayectoriaTablaN, "Seguimiento", ...claves.map(nombre)],
    filas: filas.map((f) => [etiquetaGeneracion(f), f.n, notaObservacionGeneracion(f) ?? "completo", ...claves.map((k) => { const v = f.resultado[k] ?? 0; return `${entero(v)} (${pct(f.n > 0 ? v / f.n : null, 1)})`; })]),
    columnaN: 1, unidad: "ingresos",
  };
  const titulo = llenar(TXG.trayectoriaGraficoTitulo, { desde: String(desde), hasta: String(hasta) });
  return (
    <div className="space-y-1">
      <p className="text-sm font-medium leading-5 text-[var(--portal-fg)]">{titulo}</p>
      <MarcoGrafico datos={datos} descripcion={titulo}>
        <EChartsChart option={g.option} height={g.alto} ariaLabel={TXG.trayectoriaGraficoAria} />
      </MarcoGrafico>
      {hayEnCurso ? <p className="max-w-3xl text-xs leading-5 text-[var(--portal-muted)]">{llenar(TXG.trayectoriaEnCursoNota, { corte: periodoLegible(generaciones?.corte ?? "") })}</p> : null}
    </div>
  );
}

function ContenidoTrayectoria({ t, esUcn, generaciones }: { t: HistTrayectoria; esUcn: boolean; generaciones?: HistGeneraciones | null }) {
  const x = S.trayectoria;
  const anios = String(t.horizonte_sem / 2);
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
      <TrayectoriaPorGeneracion t={t} generaciones={generaciones} />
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
            <div className="max-w-3xl">
              <Puente pasos={pasosPuenteModelo(s.puente)} titulo={x.puenteTitulo} unidad={S.cuadre.puente.unidadIngresos} />
            </div>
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
          {registroEliminacionIncompleto(fila.anio) ? <p className="max-w-3xl text-sm leading-6 text-[var(--portal-fg)]">{x.avisoRegistro}</p> : null}
          {lineasAparteAnio(fila).map((l) => <p key={l} className="max-w-3xl text-xs leading-5 text-[var(--portal-muted)]">{l}</p>)}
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
