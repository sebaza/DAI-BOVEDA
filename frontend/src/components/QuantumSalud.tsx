"use client";

// «Salud financiera de la UCN» (D151): el resultado de toda la universidad (ingresos totales menos costos totales) con los montos de la planilla «Análisis de
// Ingresos y Costos» de un año de referencia, base frente a escenario. Desde D155 lleva dos gráficos lado a lado (apilados en pantallas angostas): «Ingresos y costos por año»
// (de dónde sale el resultado) y «Resultado por año». Presentacional: toda la redacción y las cifras salen de `quantumSalud.ts` y solo del
// resultado `r`. Se oculta sin `r.salud`. Mientras se recalcula se atenúa, sin quitar el contenido. Vive en «Finanzas» (D152): el año de referencia lo elige esa pestaña
// (un solo selector, con la frase de sensibilidad) y llega aquí como `referencia`.
import { useCallback, useMemo } from "react";

import type { ResultadoEjecucion } from "../lib/quantum";
import { opcionIngresosCostos, opcionSalud } from "../lib/quantumGraficos";
import { notaBandaAngosta } from "../lib/quantumLectura";
import { fraseIngresosCostos, fraseLider, haySalud, notaEstimacion, referenciaElegida, tablaIngresosCostos, tablaSalud, tarjetas } from "../lib/quantumSalud";
import { QUANTUM_TEXTOS } from "../lib/quantumTextos";
import { CARD, MarcoGrafico, Metrica, type DatosGrafico } from "./NeuralUI";
import { QuantumGraficoAncho } from "./QuantumGraficoAncho";
import { opacidadCarga } from "./QuantumResultados";

const TX = QUANTUM_TEXTOS.salud;
/** Alto del área de dibujo de los dos gráficos (la leyenda y el eje van aparte): el mismo en ambos, para que queden iguales lado a lado. */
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
    const datosIC = tablaIngresosCostos(salud, ref, r.anios);
    const tablaIC: DatosGrafico = { columnas: datosIC.columnas, filas: datosIC.filas };
    return { lider: fraseLider(ref, r.anios), tarjetas: tarjetas(ref, r.anios), tabla, tablaIC, lecturaIC: fraseIngresosCostos(ref, r.anios), estimacion: notaEstimacion(salud.historia, r.anios, ref), angosta: notaBandaAngosta(r.escenario.matricula_activa, r.anios) };
  }, [salud, ref, r.anios, r.escenario.matricula_activa]);
  const construir = useCallback((ancho: number) => (salud && ref ? opcionSalud(salud.historia, ref, r.anios, ancho) : {}), [salud, ref, r.anios]);
  const construirIC = useCallback((ancho: number) => (salud && ref ? opcionIngresosCostos(salud.historia, ref, r.anios, ancho) : {}), [salud, ref, r.anios]);
  if (!salud || !ref || !vista) return null;
  const aria = TX.grafico.aria.replace("{anio}", String(ref.anio));
  const ariaIC = TX.grafico.ingresosCostos.aria.replace("{anio}", String(ref.anio));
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
        {/* Two charts side by side from `xl` (stacked below): each column puts its chart at the bottom (`mt-auto`) so both x axes line up whatever the text above. */}
        <div className="grid items-stretch gap-4 xl:grid-cols-2">
          <div className="flex min-w-0 flex-col">
            <div className="space-y-2">
              <h4 className="text-sm font-semibold text-[var(--portal-fg)]">{TX.grafico.ingresosCostos.titulo}</h4>
              <p className="text-sm leading-6 text-[var(--portal-fg)]">{vista.lecturaIC}</p>
            </div>
            <div className="mt-auto pt-2">
              <MarcoGrafico descripcion={ariaIC} datos={vista.tablaIC}>
                <QuantumGraficoAncho construir={construirIC} plot={ALTO_PLOT_SALUD} ariaLabel={ariaIC} />
              </MarcoGrafico>
            </div>
          </div>
          <div className="flex min-w-0 flex-col">
            <div className="space-y-2">
              <h4 className="text-sm font-semibold text-[var(--portal-fg)]">{TX.grafico.titulo}</h4>
              <p className="text-sm leading-6 text-[var(--portal-fg)]">{TX.grafico.lectura}</p>
            </div>
            <div className="mt-auto pt-2">
              <MarcoGrafico descripcion={aria} datos={vista.tabla}>
                <QuantumGraficoAncho construir={construir} plot={ALTO_PLOT_SALUD} ariaLabel={aria} />
              </MarcoGrafico>
            </div>
          </div>
        </div>
        {vista.estimacion ? <p className="text-sm text-[var(--portal-muted)]">{vista.estimacion}</p> : null}
        <details className="rounded-md border border-[var(--boveda-linea)] px-3">
          <summary className={SUMMARY}>{TX.leerlo.titulo}</summary>
          <ul className="list-disc space-y-1 pb-3 pl-5 text-sm leading-6 text-[var(--portal-fg)]">
            {TX.leerlo.items.map((t) => <li key={t}>{t}</li>)}
            <li>{TX.grafico.pie}</li>
            <li>{TX.tabla.nota}</li>
            {vista.angosta ? <li>{vista.angosta}</li> : null}
          </ul>
        </details>
      </div>
    </section>
  );
}
