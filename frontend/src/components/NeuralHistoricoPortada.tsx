"use client";

// «Histórico»: la portada, cuatro tarjetas (2 × 2 desde `md`) con lo esencial antes de las secciones. Cada una repite la cifra de su sección (mismos bloques, mismos números),
// tiene su gráfico con «Ver los datos» y un enlace que lleva a esa sección. Las barras de las tarjetas 2 y 4 son HTML y CSS propios (el texto no escala con el ancho).
// Si el bloque de una tarjeta falta, la tarjeta conserva su tamaño y dice «sin datos».
import type { ReactNode, RefObject } from "react";

import type { HistCuadre, HistCuadreCohorte, HistEmbudo, HistTrayectoria, HistoricoVista } from "../lib/neural";
import { etiquetaAnio } from "../lib/neuralAnioParcial";
import { textoCambioReglamento } from "../lib/neuralReglamento";
import { opcionRetencionCohortes, opcionTasaEliminacion } from "../lib/neuralGraficosHistorico";
import { GENERACIONES_PANDEMIA, explicacionBrecha, partesEmbudo, pctDe, resumenAnio, retencionDesdeGeneraciones, retencionPorTramo, ultimaConAmbas, type SeccionHistorico } from "../lib/neuralHistoricoResumen";
import { HISTORICO_TEXTOS as TX, llenar } from "../lib/neuralLenguaSimple";
import { PALETA } from "../lib/paleta";
import { COLORES_EMBUDO, COLOR_NEURAL } from "../lib/paletaHistorico";
import { EChartsChart } from "./EChartsChart";
import { RellenoAnimado } from "./RellenoAnimado";
import { MarcoGrafico, POCOS_CASOS, PocosCasos, entero, pct, useAncho, type DatosGrafico } from "./NeuralUI";

const P = TX.secciones.portada;
/** Alto reservado al gráfico de cada tarjeta: igual con datos y sin ellos, para que la cuadrícula no cambie de forma. */
const ALTO_GRAFICO = 230;
/** Ancho en píxeles que necesita un rótulo como «37,6 %» (12 px, seminegrita) más un margen. */
const ANCHO_ROTULO = 52;
const FOCO = "focus-visible:outline focus-visible:outline-2 focus-visible:outline-[var(--ucn-azul-claro)]";

const decimal = (v: number): string => v.toLocaleString("es-CL", { minimumFractionDigits: 1, maximumFractionDigits: 1 });

/** La tarjeta: pregunta, cifra principal, texto de apoyo, gráfico (o «sin datos» del mismo alto) y el enlace a su sección. */
function Tarjeta({ id, pregunta, cifra, apoyo, enlace, onIr, destino, children }: {
  id: string; pregunta: string; cifra?: string; apoyo?: ReactNode; enlace: string; onIr: (s: SeccionHistorico) => void; destino: SeccionHistorico; children?: ReactNode;
}) {
  return (
    <section aria-labelledby={id} className="boveda-placa-card flex min-w-0 flex-col p-3 sm:p-4">
      <h3 id={id} className="text-sm font-medium leading-5 text-[var(--portal-muted)]">{pregunta}</h3>
      <p className="mt-1 min-h-9 text-3xl font-semibold leading-9 tabular-nums text-[var(--portal-fg)]">{cifra ?? "—"}</p>
      <div className="mt-1 min-h-[3.75rem] space-y-0.5 text-xs leading-5 text-[var(--portal-muted)] [overflow-wrap:anywhere]">{apoyo}</div>
      <div className="mt-2 min-w-0" style={{ minHeight: ALTO_GRAFICO }}>
        {children ?? <p className="flex items-center justify-center rounded-md border border-dashed border-[var(--boveda-linea-fuerte)] px-4 text-center text-sm leading-6 text-[var(--portal-muted)]" style={{ height: ALTO_GRAFICO }}>{P.sinDatos}</p>}
      </div>
      <button
        type="button"
        onClick={() => onIr(destino)}
        className={`mt-2 min-h-11 self-start rounded-md px-1 text-left text-sm font-medium text-[var(--ucn-azul-claro)] underline-offset-2 hover:underline ${FOCO}`}
      >
        {enlace} <span aria-hidden>→</span>
      </button>
    </section>
  );
}

// ---------------------------------------------------------------------------
// Tarjeta 2: la barra del embudo al 100 %
// ---------------------------------------------------------------------------
/** Una barra al 100 % con las partes del embudo, en su orden y con los colores validados. Cada parte lleva su porcentaje debajo si cabe en píxeles (≈ 52 px); el resto se
 *  lee en la leyenda y en «Ver los datos». Entre partes hay 2 px de hueco. */
export function BarraEmbudo({ t }: { t: HistTrayectoria }) {
  const x = TX.secciones.trayectoria;
  const partes = partesEmbudo(t);
  const [refBarra, anchoBarra] = useAncho<HTMLDivElement>();
  // Un rótulo directo se dibuja solo si cabe en píxeles (el texto con una decimal ocupa ≈ 52 px); si no, la leyenda y «Ver los datos» llevan la cifra.
  const disponible = Math.max(0, anchoBarra - (partes.length - 1) * 2);
  const cabe = (p: { pct: number }) => anchoBarra > 0 && p.pct * disponible >= ANCHO_ROTULO;
  const nombre = (clave: keyof HistEmbudo): string => x.partes[clave] ?? clave;
  const datos: DatosGrafico = {
    columnas: [x.tablaColumnas.parte, x.tablaColumnas.n, llenar(x.tablaColumnas.pct, { n: entero(t.n) })],
    filas: [...partes.map((p) => [nombre(p.clave), p.n, pct(p.pct, 1)]), [x.tablaTotal, partes.reduce((a, p) => a + p.n, 0), pct(1, 1)]],
  };
  const aria = `${P.embudo.pregunta} ${partes.map((p) => `${nombre(p.clave)}: ${pct(p.pct, 1)}`).join("; ")}.`;
  return (
    <MarcoGrafico datos={datos} descripcion={llenar(x.tablaTitulo, { anios: String(t.horizonte_sem / 2) })}>
      <div className="flex flex-col justify-center py-3" style={{ minHeight: ALTO_GRAFICO - 24 }}>
        <div role="img" aria-label={aria}>
          <div ref={refBarra} className="flex gap-[2px]">
            {partes.map((p) => (
              <div key={p.clave} title={`${nombre(p.clave)}: ${entero(p.n)} de ${entero(t.n)} (${pct(p.pct, 1)})`} className="h-8 min-w-[2px] rounded-sm" style={{ flex: `${p.pct} 1 0`, background: COLORES_EMBUDO[p.clave] }} />
            ))}
          </div>
          <div aria-hidden className="mt-1 flex gap-[2px]">
            {partes.map((p) => (
              <div key={p.clave} className="min-w-[2px] overflow-hidden whitespace-nowrap text-center text-xs font-semibold tabular-nums leading-4 text-[var(--portal-fg)]" style={{ flex: `${p.pct} 1 0` }}>
                {cabe(p) ? pct(p.pct, 1) : null}
              </div>
            ))}
          </div>
        </div>
        <ul className="mt-3 grid grid-cols-1 gap-x-4 gap-y-1 text-xs leading-5 text-[var(--portal-muted)] min-[420px]:grid-cols-2">
          {partes.map((p) => (
            <li key={p.clave} className="flex min-w-0 items-start gap-2">
              <span aria-hidden className="mt-1 h-2.5 w-2.5 shrink-0 rounded-sm" style={{ background: COLORES_EMBUDO[p.clave] }} />
              <span className="min-w-0 [overflow-wrap:anywhere]">{`${nombre(p.clave)} · ${pct(p.pct, 1)}`}</span>
            </li>
          ))}
        </ul>
      </div>
    </MarcoGrafico>
  );
}

// ---------------------------------------------------------------------------
// Tarjeta 4: con el modelo frente al azar
// ---------------------------------------------------------------------------
/** Dos barras en la misma escala de 0 a 100 %: las bajas alcanzadas con el modelo y las que se alcanzarían al azar apoyando a la misma fracción. */
function BarrasAlcance({ conModelo, alAzar, alcanzados, eventos }: { conModelo: number; alAzar: number; alcanzados: number; eventos: number }) {
  const t = P.modelo;
  const filas = [
    { clave: "modelo", etiqueta: t.conModelo, v: conModelo, color: COLOR_NEURAL },
    { clave: "azar", etiqueta: t.alAzar, v: alAzar, color: PALETA.neutro },
  ];
  const datos: DatosGrafico = {
    columnas: ["", t.columnaBajas, t.columnaCantidad],
    filas: [
      [t.conModelo, pct(conModelo, 0), `${entero(alcanzados)} de ${entero(eventos)}`],
      [t.alAzar, pct(alAzar, 0), `${entero(Math.round(alAzar * eventos))} de ${entero(eventos)}`],
    ],
  };
  return (
    <MarcoGrafico datos={datos}>
      <div role="img" aria-label={filas.map((f) => `${f.etiqueta}: ${pct(f.v, 0)}`).join("; ")} className="flex flex-col justify-center gap-4 py-3" style={{ minHeight: ALTO_GRAFICO - 24 }}>
        {filas.map((f) => (
          <div key={f.clave} title={`${f.etiqueta}: ${pct(f.v, 0)}`} className="grid grid-cols-[5.5rem_minmax(0,1fr)_3rem] items-center gap-2 text-sm">
            <span className="text-[var(--portal-muted)]">{f.etiqueta}</span>
            <span className="h-4 rounded-sm bg-[var(--boveda-linea)]">
              <RellenoAnimado ancho={Math.max(0, Math.min(1, f.v)) * 100} className="block h-full rounded-sm" style={{ minWidth: 2, background: f.color }} />
            </span>
            <span className="text-right font-semibold tabular-nums text-[var(--portal-fg)]">{pct(f.v, 0)}</span>
          </div>
        ))}
      </div>
    </MarcoGrafico>
  );
}

// ---------------------------------------------------------------------------
// Tarjeta 1: cifras del cuadre de retención
// ---------------------------------------------------------------------------
/** Los cuadres de retención de 1.er año de los dos bloques (trayectoria y «siguieron») que traen cohortes, el más antiguo primero (igual que `retencionPorTramo`). */
function cuadresRetencion(d: HistoricoVista): HistCuadre[] {
  const bloques = [d.trayectoria?.cuadre, d.siguieron?.cuadre];
  const cuadres = bloques.flatMap((b) => {
    const c = b?.find((x) => x.indicador === "retencion_1er_anio");
    return c?.por_cohorte && c.por_cohorte.length > 0 ? [c] : [];
  });
  const desde = (c: HistCuadre) => Math.min(...(c.por_cohorte ?? []).map((p) => p.cohorte));
  return cuadres.sort((a, b) => desde(a) - desde(b));
}

const rangoCohortes = (c: HistCuadre): string => {
  const co = (c.por_cohorte ?? []).map((p) => p.cohorte);
  const a = Math.min(...co);
  const b = Math.max(...co);
  return a === b ? String(a) : `${a}–${b}`;
};

/** Tarjeta 1 con la serie continua de `generaciones`: Neural y SIES por generación desde 2015, la pandemia como banda. El titular sale de la misma cifra que el «Resumen de la generación». */
function TarjetaRetencionSerie({ serie, cuadre, refGrafico, ancho, onIr }: {
  serie: HistCuadreCohorte[]; cuadre: HistCuadre | null; refGrafico: RefObject<HTMLDivElement | null>; ancho: number; onIr: (s: SeccionHistorico) => void;
}) {
  const t = P.retencion;
  const conOficial = serie.some((p) => p.oficial != null && p.oficial.denominador > 0);
  const ultima = ultimaConAmbas(serie) ?? serie[serie.length - 1];
  const grafico = opcionRetencionCohortes([{ desde: serie[0].cohorte, hasta: ultima.cohorte, puntos: serie }], conOficial, ancho, GENERACIONES_PANDEMIA);
  const enPandemia = (c: number) => c >= GENERACIONES_PANDEMIA[0] && c <= GENERACIONES_PANDEMIA[1];
  const filas: (string | number | null)[][] = serie.map((p) => [
    enPandemia(p.cohorte) ? llenar(t.columnaGeneracionPandemia, { anio: String(p.cohorte) }) : String(p.cohorte),
    p.neural.denominador > 0 ? pct(pctDe(p.neural), 1) : "—", p.neural.numerador, p.neural.denominador,
    p.oficial && p.oficial.denominador > 0 ? pct(pctDe(p.oficial), 1) : "—", p.oficial ? p.oficial.numerador : null, p.oficial ? p.oficial.denominador : null,
  ]);
  const datos: DatosGrafico = {
    columnas: ["Generación", "Neural", "Retenidos (Neural)", "Ingresos (Neural)", "SIES", "Retenidos (SIES)", "Ingresos (SIES)"],
    filas, columnaN: 3, unidad: "ingresos",
  };
  const cifra = ultima.oficial && ultima.oficial.denominador > 0
    ? llenar(t.cifraGeneracion, { neural: pct(pctDe(ultima.neural)), oficial: pct(pctDe(ultima.oficial)) }) : pct(pctDe(ultima.neural));
  const promedio = cuadre && cuadre.oficial?.pct != null
    ? llenar(t.promedio, { rango: rangoCohortes(cuadre), oficial: pct(cuadre.oficial.pct), neural: pct(cuadre.neural.pct ?? null) }) : null;
  return (
    <Tarjeta
      id="neural-portada-retencion" pregunta={t.pregunta} enlace={t.enlace} onIr={onIr} destino="reciente" cifra={cifra}
      apoyo={(
        <>
          <p>{llenar(t.generacion, { anio: String(ultima.cohorte) })}</p>
          {ultima.neural.denominador < POCOS_CASOS ? <p><PocosCasos /></p> : null}
          {conOficial ? null : <p>{P.sinOficial}</p>}
          {promedio ? <p>{promedio}</p> : null}
          {explicacionBrecha(cuadre) ? <p>{explicacionBrecha(cuadre)}</p> : null}
        </>
      )}
    >
      <div ref={refGrafico}>
        <MarcoGrafico datos={datos}>
          <EChartsChart option={grafico.option} height={grafico.alto} ariaLabel="Líneas por generación: retención después del primer año según Neural y según SIES, con la pandemia (2020–2021) marcada como banda." />
        </MarcoGrafico>
      </div>
      <p className="mt-1 text-xs text-[var(--portal-subtle)]">{t.notaPandemia}</p>
    </Tarjeta>
  );
}

function TarjetaRetencion({ d, esUcn, onIr }: { d: HistoricoVista; esUcn: boolean; onIr: (s: SeccionHistorico) => void }) {
  const t = P.retencion;
  const [refGrafico, anchoGrafico] = useAncho<HTMLDivElement>();
  const serie = retencionDesdeGeneraciones(d.generaciones);
  const cuadres = cuadresRetencion(d);
  if (serie.length > 0) return <TarjetaRetencionSerie serie={serie} cuadre={cuadres[0] ?? null} refGrafico={refGrafico} ancho={anchoGrafico} onIr={onIr} />;
  const tramos = retencionPorTramo(d.trayectoria, d.siguieron);
  const cabeza = cuadres[cuadres.length - 1];
  if (tramos.length === 0 || !cabeza) {
    return <Tarjeta id="neural-portada-retencion" pregunta={t.pregunta} enlace={t.enlaceSinAnios} onIr={onIr} destino="reciente" />;
  }
  const soloUcn = cabeza.nivel_oficial === "ucn" && !esUcn;
  const conOficial = !soloUcn && cabeza.oficial != null && cabeza.oficial.pct != null;
  const anterior = cuadres.length > 1 ? cuadres[cuadres.length - 2] : null;
  const grafico = opcionRetencionCohortes(tramos, conOficial, anchoGrafico);
  const filas: (string | number | null)[][] = tramos.flatMap((tr) =>
    tr.puntos.map((p) => [
      String(p.cohorte), p.neural.denominador > 0 ? pct(pctDe(p.neural), 1) : "—", p.neural.numerador, p.neural.denominador,
      p.oficial && p.oficial.denominador > 0 ? pct(pctDe(p.oficial), 1) : "—", p.oficial ? p.oficial.denominador : null,
    ]));
  const datos: DatosGrafico = {
    columnas: ["Generación", "Neural", "Retenidos (Neural)", "Ingresos (Neural)", "SIES", "Ingresos (SIES)"],
    filas, columnaN: 3, unidad: "ingresos",
  };
  const tasas = (c: HistCuadre) => llenar(TX.secciones.cuadre.puente.tasas, { oficial: pct(c.oficial?.pct ?? null), neural: pct(c.neural.pct ?? null) });
  return (
    <Tarjeta
      id="neural-portada-retencion" pregunta={t.pregunta} enlace={t.enlace} onIr={onIr} destino="reciente"
      cifra={llenar(t.cifra, { neural: pct(cabeza.neural.pct ?? null) })}
      apoyo={(
        <>
          <p>
            {conOficial
              ? llenar(t.nota, { oficial: pct(cabeza.oficial?.pct ?? null), cohortes: rangoCohortes(cabeza) })
              : `${soloUcn ? P.soloUcn : P.sinOficial} Generaciones ${rangoCohortes(cabeza)}.`}
          </p>
          {(cabeza.neural.denominador ?? POCOS_CASOS) < POCOS_CASOS ? <p><PocosCasos /></p> : null}
          {anterior ? <p>{`${rangoCohortes(anterior)}: ${anterior.oficial?.pct != null ? tasas(anterior) : `Neural ${pct(anterior.neural.pct ?? null)}`}`}</p> : null}
        </>
      )}
    >
      <div ref={refGrafico}>
        <MarcoGrafico datos={datos}>
          <EChartsChart option={grafico.option} height={grafico.alto} ariaLabel="Líneas por generación: retención después del primer año según Neural y según SIES." />
        </MarcoGrafico>
      </div>
    </Tarjeta>
  );
}

// ---------------------------------------------------------------------------
// La portada
// ---------------------------------------------------------------------------
export function PortadaHistorico({ d, esUcn, onIr }: { d: HistoricoVista; esUcn: boolean; onIr: (s: SeccionHistorico) => void }) {
  const t = d.trayectoria;
  const partes = t ? partesEmbudo(t) : [];
  const egresados = partes.find((p) => p.clave === "egresados");

  const e = d.eliminados;
  const anio = resumenAnio(e);
  const filasAnio = e?.por_anio ?? [];
  const graficoAnio = e && anio && anio.pct != null ? opcionTasaEliminacion(filasAnio, e.anio_reglamento, false, anio.anio) : null;
  const datosAnio: DatosGrafico = {
    columnas: ["Año", "Eliminados", "Matriculados", "% eliminado"],
    filas: filasAnio.map((f) => [etiquetaAnio(f.anio, f.parcial), f.eliminados, f.matriculados ?? null, f.pct == null ? "—" : pct(f.pct, 1)]),
  };

  const a = d.alcance;
  const s = d.siguieron;
  // Los puntos se calculan con las tasas redondeadas a un decimal, como se leen en la sección 2.
  const r1 = (v: number) => Math.round(v * 1000) / 10;
  const puntos = s ? Math.abs(r1(s.pct_siguieron) - r1(s.pct_esperado)) : null;

  return (
    <section aria-label={P.titulo}>
      <h2 className="sr-only">{P.titulo}</h2>
      <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
      <TarjetaRetencion d={d} esUcn={esUcn} onIr={onIr} />

      {t && egresados ? (
        <Tarjeta
          id="neural-portada-embudo" pregunta={P.embudo.pregunta} enlace={P.embudo.enlace} onIr={onIr} destino="trayectoria"
          cifra={llenar(P.embudo.cifra, { n: entero(Math.round(egresados.pct * 100)) })}
          apoyo={<p>{llenar(P.embudo.nota, { total: entero(t.n), desde: String(t.cohortes[0]), hasta: String(t.cohortes[1]), anios: String(t.horizonte_sem / 2) })}{t.pocos_casos ? <> <PocosCasos /></> : null}</p>}
        >
          <BarraEmbudo t={t} />
        </Tarjeta>
      ) : <Tarjeta id="neural-portada-embudo" pregunta={P.embudo.pregunta} enlace={P.embudo.enlace} onIr={onIr} destino="trayectoria" />}

      {e && anio && anio.pct != null && graficoAnio ? (
        <Tarjeta
          id="neural-portada-eliminados" pregunta={P.eliminados.pregunta} enlace={P.eliminados.enlace} onIr={onIr} destino="anio"
          cifra={llenar(P.eliminados.cifra, { pct: pct(anio.pct, 1) })}
          apoyo={(
            <>
              <p>{anio.matriculados == null ? llenar(P.eliminados.notaSinMatricula, { anio: String(anio.anio), eliminados: entero(anio.eliminados) }) : llenar(P.eliminados.nota, { anio: String(anio.anio), eliminados: entero(anio.eliminados), matriculados: entero(anio.matriculados) })}</p>
              {anio.pocos_casos ? <p><PocosCasos /></p> : null}
              {textoCambioReglamento(anio.anio) ? <p>{textoCambioReglamento(anio.anio)}</p> : null}
            </>
          )}
        >
          <MarcoGrafico datos={datosAnio}>
            <EChartsChart option={graficoAnio.option} height={graficoAnio.alto} ariaLabel="Línea de la tasa de eliminación por año: eliminados sobre matriculados." />
          </MarcoGrafico>
        </Tarjeta>
      ) : <Tarjeta id="neural-portada-eliminados" pregunta={P.eliminados.pregunta} enlace={P.eliminados.enlace} onIr={onIr} destino="anio" />}

      {a ? (
        <Tarjeta
          id="neural-portada-modelo" pregunta={P.modelo.pregunta} enlace={P.modelo.enlace} onIr={onIr} destino="reciente"
          cifra={llenar(P.modelo.cifra, { pct: pct(a.pct_alcanzado, 0) })}
          apoyo={(
            <>
              <p>{llenar(P.modelo.contexto, { apoyo: pct(a.fraccion_apoyo, 0) })}</p>
              {puntos != null ? <p>{llenar(P.modelo.nota, { puntos: decimal(puntos) })}</p> : null}
              {a.pocos_casos || a.eventos < POCOS_CASOS ? <p><PocosCasos /></p> : null}
            </>
          )}
        >
          <BarrasAlcance conModelo={a.pct_alcanzado} alAzar={a.fraccion_apoyo} alcanzados={a.alcanzados} eventos={a.eventos} />
        </Tarjeta>
      ) : <Tarjeta id="neural-portada-modelo" pregunta={P.modelo.pregunta} enlace={P.modelo.enlace} onIr={onIr} destino="reciente" />}
      </div>
    </section>
  );
}
