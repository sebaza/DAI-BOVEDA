"use client";

// Resumen del escenario, siempre arriba de los resultados: matrícula del último año, egresos acumulados y —con datos de ingresos— ingreso por arancel y monto no
// percibido del último año, cada uno de la base al escenario. Presentacional. El estado «Calculando…» tiene su línea reservada para que nada se mueva.
import { useEffect, useMemo, useRef } from "react";

import type { ResultadoEjecucion } from "../lib/quantum";
import { cambioDeResultado } from "../lib/movimiento";
import { tarjetasKpi } from "../lib/quantumTablero";
import { QUANTUM_TEXTOS } from "../lib/quantumTextos";
import { useMovimiento } from "../lib/useMovimiento";
import { Metrica } from "./NeuralUI";

const TX = QUANTUM_TEXTOS.tablero.resumen;

export function QuantumResumen({ r, cargando, titulados = false }: { r: ResultadoEjecucion; cargando: boolean; titulados?: boolean }) {
  const tarjetas = useMemo(() => tarjetasKpi(r, { titulados }), [r, titulados]);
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
      <div ref={m.raiz} className={`grid grid-cols-2 gap-2 ${tarjetas.length > 4 ? "xl:grid-cols-5" : "xl:grid-cols-4"} ${cargando ? "opacity-50" : "opacity-100"} transition-opacity duration-200 motion-reduce:transition-none`}>
        {tarjetas.map((t) => <Metrica key={t.id} etiqueta={t.etiqueta} valor={`${t.base} ${QUANTUM_TEXTOS.radiografia.flecha} ${t.escenario}`} detalle={t.diferencia} />)}
      </div>
    </section>
  );
}
