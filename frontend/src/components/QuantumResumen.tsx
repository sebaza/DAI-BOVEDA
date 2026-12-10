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

export function QuantumResumen({ r, cargando }: { r: ResultadoEjecucion; cargando: boolean }) {
  const tarjetas = useMemo(() => tarjetasKpi(r), [r]);
  // Destello del fondo solo cuando llega un resultado nuevo (no en cada cambio de `cargando`); el texto no se anima.
  const m = useMovimiento<HTMLDivElement>();
  const anterior = useRef(r);
  useEffect(() => {
    if (cambioDeResultado(anterior.current, r)) for (const el of Array.from(m.raiz.current?.children ?? [])) m.destello(el as HTMLElement);
    anterior.current = r;
  }, [r, m]);
  return (
    <section aria-label={TX.etiqueta} aria-busy={cargando} className="space-y-1">
      <p role="status" className="min-h-5 text-sm font-medium text-[var(--ucn-azul-claro)]">
        {cargando ? `${QUANTUM_TEXTOS.pagina.calculando} ${QUANTUM_TEXTOS.pagina.desactualizado}` : ""}
      </p>
      <div ref={m.raiz} className={`grid grid-cols-2 gap-2 xl:grid-cols-4 ${cargando ? "opacity-50" : "opacity-100"} transition-opacity duration-200 motion-reduce:transition-none`}>
        {tarjetas.map((t) => <Metrica key={t.id} etiqueta={t.etiqueta} valor={`${t.base} ${QUANTUM_TEXTOS.radiografia.flecha} ${t.escenario}`} detalle={t.diferencia} />)}
      </div>
    </section>
  );
}
