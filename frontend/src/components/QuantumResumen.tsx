"use client";

// Resumen del escenario, siempre arriba de los resultados: matrícula del último año, egresos acumulados y —con datos de ingresos— ingreso por arancel y monto no
// percibido del último año (y, con datos de costos, el margen de docencia), cada uno de la base al escenario. Presentacional. El estado «Calculando…» tiene su línea reservada para que nada se mueva.
import { useEffect, useMemo, useRef } from "react";

import type { ResultadoEjecucion } from "../lib/quantum";
import { cambioDeResultado } from "../lib/movimiento";
import { investigacionConocida, sinInvestigacionActiva } from "../lib/quantumMargen";
import { columnasResumen, tarjetasKpi, type TarjetaKpi } from "../lib/quantumTablero";
import { QUANTUM_TEXTOS } from "../lib/quantumTextos";
import { useMovimiento } from "../lib/useMovimiento";

const TX = QUANTUM_TEXTOS.tablero.resumen;
const TXM = QUANTUM_TEXTOS.margen;

/** `aparte` y `onAparte`: «Ver investigación aparte» (D142). El estado vive en el contenedor y la casilla solo se ofrece cuando el margen informa la investigación. */
/** `referencia`: el año de referencia de la planilla elegido en «Finanzas» para la tarjeta «Resultado UCN» (`null`: el más reciente). */
export function QuantumResumen({ r, cargando, titulados = false, aparte = false, onAparte, referencia = null }: { r: ResultadoEjecucion; cargando: boolean; titulados?: boolean; aparte?: boolean; onAparte?: (v: boolean) => void; referencia?: number | null }) {
  const margen = r.finanzas?.margen ?? null;
  const sinInvestigacion = sinInvestigacionActiva(aparte, margen);
  const tarjetas = useMemo(() => tarjetasKpi(r, { titulados, sinInvestigacion, referencia }), [r, titulados, sinInvestigacion, referencia]);
  // Destello del fondo solo cuando llega un resultado nuevo (no en cada cambio de `cargando`); el texto no se anima.
  const m = useMovimiento<HTMLDivElement>();
  const anterior = useRef(r);
  useEffect(() => {
    if (cambioDeResultado(anterior.current, r)) for (const el of Array.from(m.raiz.current?.children ?? [])) m.destello(el as HTMLElement);
    anterior.current = r;
  }, [r, m]);
  return (
    <section aria-label={TX.etiqueta} aria-busy={cargando} className="relative">
      {/* The notice floats over the cards instead of reserving a line, so the cards never jump and leave no gap. */}
      <p role="status" className="sr-only">{cargando ? `${QUANTUM_TEXTOS.pagina.calculando} ${QUANTUM_TEXTOS.pagina.desactualizado}` : ""}</p>
      {cargando ? (
        <span aria-hidden className="pointer-events-none absolute left-1/2 top-1/2 z-10 -translate-x-1/2 -translate-y-1/2 rounded-md border border-[var(--boveda-linea-fuerte)] bg-[var(--portal-panel-strong)] px-3 py-1 text-sm font-medium text-[var(--ucn-azul-claro)] shadow">
          {QUANTUM_TEXTOS.pagina.calculando}
        </span>
      ) : null}
      <div ref={m.raiz} className={`grid grid-cols-2 gap-2 max-xl:[&>:last-child:nth-child(odd)]:col-span-2 ${columnasResumen(tarjetas.length)} ${cargando ? "opacity-50" : "opacity-100"} transition-opacity duration-200 motion-reduce:transition-none`}>
        {tarjetas.map((t) => <TarjetaResumen key={t.id} t={t} />)}
      </div>
      {onAparte && investigacionConocida(margen) ? (
        <label className="mt-1 flex min-h-11 w-fit cursor-pointer items-center gap-2 text-sm text-[var(--portal-fg)]" title={TXM.verAparteAyuda}>
          <input type="checkbox" className="h-4 w-4 accent-[var(--ucn-azul-claro)]" checked={aparte} onChange={(e) => onAparte(e.target.checked)} aria-describedby="quantum-aparte-ayuda" />{TXM.verAparte}
          <span id="quantum-aparte-ayuda" className="sr-only">{TXM.verAparteAyuda}</span>
        </label>
      ) : null}
    </section>
  );
}

/**
 * Una tarjeta del resumen: el título (con el año), el valor del escenario en grande con su rótulo, la base debajo con el suyo, la diferencia dicha en palabras y,
 * tenue, el nivel del primer año y las notas. Si el escenario no cambia nada, una sola cifra rotulada «Base» y «Sin cambio». Lo que no cabe baja a la línea siguiente.
 */
function TarjetaResumen({ t }: { t: TarjetaKpi }) {
  // The sign changes with the reference year: every year gets the same weight.
  if (t.porReferencia) {
    return (
      <div className="flex min-w-0 flex-col gap-1 rounded-md border border-white/10 bg-white/[0.02] px-3 py-2">
        <span className="text-xs font-medium text-[var(--portal-muted)]">{t.etiqueta}</span>
        {t.porReferencia.map((x) => (
          <div key={x.rotulo} className="flex min-w-0 flex-col">
            <span className="text-lg font-semibold text-[var(--portal-fg)]">{x.escenario} <span className="text-sm font-normal text-[var(--portal-muted)]">{t.unidad}</span></span>
            <span className="text-xs text-[var(--portal-fg)]">{x.rotulo}</span>
            <span className="text-xs text-[var(--portal-muted)]">{x.base === x.escenario ? x.diferencia : `${TX.base} ${x.base} ${t.unidad} · ${x.diferencia}`}</span>
          </div>
        ))}
        <span className="text-xs font-semibold text-ucn-tierra-clara">{t.alerta}</span>
      </div>
    );
  }
  const unidad = t.unidad ? <span className="text-sm font-normal text-[var(--portal-muted)]"> {t.unidad}</span> : null;
  return (
    <div className="flex min-w-0 flex-col gap-0.5 rounded-md border border-white/10 bg-white/[0.02] px-3 py-2">
      <span className="text-xs font-medium text-[var(--portal-muted)]">{t.etiqueta}</span>
      {t.sinCambio ? (
        <>
          <span className="flex flex-wrap items-baseline gap-x-2 text-lg font-semibold text-[var(--portal-fg)]"><span>{t.base}{unidad}</span><span className="text-xs font-medium text-[var(--portal-muted)]">{TX.base}</span></span>
          <span className="text-xs text-[var(--portal-fg)]">{t.diferencia}</span>
        </>
      ) : (
        <>
          <span className="flex flex-wrap items-baseline gap-x-2 text-lg font-semibold text-[var(--portal-fg)]"><span>{t.escenario}{unidad}</span><span className="text-xs font-medium text-[var(--portal-muted)]">{TX.escenario}</span></span>
          <span className="flex flex-wrap items-baseline gap-x-2 text-sm text-[var(--portal-muted)]"><span>{t.base}{unidad}</span><span className="text-xs">{TX.base}</span></span>
          <span className="text-xs text-[var(--portal-fg)]">{t.diferencia}</span>
        </>
      )}
      {t.corte ? <span className="text-xs text-[var(--portal-muted)]">{t.corte}</span> : null}
      {t.nota ? <span className="text-xs text-[var(--portal-muted)]">{t.nota}</span> : null}
      {t.extra?.map((x) => <span key={x} className="text-xs text-[var(--portal-muted)]">{x}</span>)}
    </div>
  );
}
