"use client";

// «Salud financiera de la UCN» (D151): el resultado de toda la universidad (ingresos totales menos costos totales) con los montos de la planilla «Análisis de
// Ingresos y Costos» de un año de referencia, base frente a escenario. Presentacional: toda la redacción y las cifras salen de `quantumSalud.ts` y solo del
// resultado `r`. Se oculta sin `r.salud`. Mientras se recalcula se atenúa, sin quitar el contenido. Vive en «Finanzas» (D152): el año de referencia lo elige esa pestaña
// (un solo selector, con la frase de sensibilidad) y llega aquí como `referencia`.
import { useCallback, useMemo } from "react";

import type { ResultadoEjecucion } from "../lib/quantum";
import { opcionSalud } from "../lib/quantumGraficos";
import { notaBandaAngosta } from "../lib/quantumLectura";
import { fraseLider, haySalud, notaEstimacion, referenciaElegida, tablaSalud, tarjetas } from "../lib/quantumSalud";
import { QUANTUM_TEXTOS } from "../lib/quantumTextos";
import { CARD, MarcoGrafico, Metrica, type DatosGrafico } from "./NeuralUI";
import { QuantumGraficoAncho } from "./QuantumGraficoAncho";
import { opacidadCarga } from "./QuantumResultados";

const TX = QUANTUM_TEXTOS.salud;
/** Alto del área de dibujo del gráfico del resultado (la leyenda y el eje van aparte). */
const ALTO_PLOT_SALUD = 210;
const SUMMARY = "min-h-11 cursor-pointer py-2 text-sm font-semibold text-[var(--portal-fg)] focus-visible:outline focus-visible:outline-2 focus-visible:outline-[var(--ucn-azul-claro)]";

/** `referencia`: el año de referencia elegido en «Finanzas» (`null`: el más reciente). */
export function QuantumSalud({ r, cargando, referencia }: { r: ResultadoEjecucion; cargando: boolean; referencia: number | null }) {
  const salud = haySalud(r) ? r.salud : null;
  const ref = salud ? referenciaElegida(salud, referencia) : null;
  const vista = useMemo(() => {
    if (!salud || !ref) return null;
    const datos = tablaSalud(salud, ref, r.anios);
    const tabla: DatosGrafico = { columnas: datos.columnas, filas: datos.filas };
    // La banda del resultado sale de la matrícula, así que se angosta por la misma razón y en el mismo año que la de la matrícula.
    return { lider: fraseLider(ref, r.anios), tarjetas: tarjetas(ref, r.anios), tabla, estimacion: notaEstimacion(salud.historia, r.anios, ref), angosta: notaBandaAngosta(r.escenario.matricula_activa, r.anios) };
  }, [salud, ref, r.anios, r.escenario.matricula_activa]);
  const construir = useCallback((ancho: number) => (salud && ref ? opcionSalud(salud.historia, ref, r.anios, ancho) : {}), [salud, ref, r.anios]);
  if (!salud || !ref || !vista) return null;
  const aria = TX.grafico.aria.replace("{anio}", String(ref.anio));
  return (
    <section aria-labelledby="quantum-salud-t" aria-busy={cargando} className={`${CARD} space-y-3`}>
      <div>
        <h3 id="quantum-salud-t" className="text-base font-semibold text-[var(--portal-fg)]">{TX.titulo}</h3>
        <p className="text-sm text-[var(--portal-muted)]">{TX.sub}</p>
      </div>
      <div className={`space-y-3 ${opacidadCarga(cargando)}`}>
        <p className="text-sm leading-6 text-[var(--portal-fg)]">{vista.lider}</p>
        <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
          {vista.tarjetas.map((t) => <div key={t.id} className="min-w-0" title={t.ayuda}><Metrica etiqueta={t.etiqueta} valor={t.valor} detalle={t.detalle} /></div>)}
        </div>
        <div className="space-y-2">
          <h4 className="text-sm font-semibold text-[var(--portal-fg)]">{TX.grafico.titulo}</h4>
          <MarcoGrafico descripcion={aria} datos={vista.tabla}>
            <QuantumGraficoAncho construir={construir} plot={ALTO_PLOT_SALUD} ariaLabel={aria} />
          </MarcoGrafico>
          {vista.estimacion ? <p className="text-sm text-[var(--portal-muted)]">{vista.estimacion}</p> : null}
          <p className="text-sm text-[var(--portal-muted)]">{TX.grafico.pie} {TX.tabla.nota}</p>
          {vista.angosta ? <p className="text-sm text-[var(--portal-muted)]">{vista.angosta}</p> : null}
        </div>
        <details className="rounded-md border border-[var(--boveda-linea)] px-3">
          <summary className={SUMMARY}>{TX.leerlo.titulo}</summary>
          <ul className="list-disc space-y-1 pb-3 pl-5 text-sm leading-6 text-[var(--portal-fg)]">{TX.leerlo.items.map((t) => <li key={t}>{t}</li>)}</ul>
        </details>
      </div>
    </section>
  );
}
