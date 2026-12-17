"use client";

// «Salud financiera de la UCN» (D151): el resultado de toda la universidad (ingresos totales menos costos totales) con los montos de la planilla «Análisis de
// Ingresos y Costos» de un año de referencia, base frente a escenario. Presentacional: toda la redacción y las cifras salen de `quantumSalud.ts` y solo del
// resultado `r`. Se oculta sin `r.salud`. Mientras se recalcula se atenúa, sin quitar el contenido. Vive en «Finanzas» (D152): el año de referencia lo elige esa pestaña
// (un solo selector, con la frase de sensibilidad) y llega aquí como `referencia`.
import { useMemo } from "react";

import type { ResultadoEjecucion } from "../lib/quantum";
import { opcionSalud } from "../lib/quantumGraficos";
import { fraseLider, haySalud, referenciaElegida, tablaSalud, tarjetas } from "../lib/quantumSalud";
import { QUANTUM_TEXTOS } from "../lib/quantumTextos";
import { EChartsChart } from "./EChartsChart";
import { CARD, MarcoGrafico, Metrica, type DatosGrafico } from "./NeuralUI";
import { ALTO_GRAFICO, opacidadCarga } from "./QuantumResultados";

const TX = QUANTUM_TEXTOS.salud;
const SUMMARY = "min-h-11 cursor-pointer py-2 text-sm font-semibold text-[var(--portal-fg)] focus-visible:outline focus-visible:outline-2 focus-visible:outline-[var(--ucn-azul-claro)]";

/** `referencia`: el año de referencia elegido en «Finanzas» (`null`: el más reciente). */
export function QuantumSalud({ r, cargando, referencia }: { r: ResultadoEjecucion; cargando: boolean; referencia: number | null }) {
  const salud = haySalud(r) ? r.salud : null;
  const ref = salud ? referenciaElegida(salud, referencia) : null;
  const vista = useMemo(() => {
    if (!salud || !ref) return null;
    const datos = tablaSalud(salud, ref, r.anios);
    const tabla: DatosGrafico = { columnas: datos.columnas, filas: datos.filas };
    return { lider: fraseLider(ref, r.anios), tarjetas: tarjetas(ref, r.anios), opcion: opcionSalud(salud.historia, ref, r.anios), tabla };
  }, [salud, ref, r.anios]);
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
            <EChartsChart option={vista.opcion} height={ALTO_GRAFICO} ariaLabel={aria} />
          </MarcoGrafico>
          <p className="text-sm text-[var(--portal-muted)]">{TX.grafico.pie.replace("{anio}", String(ref.anio))} {TX.tabla.nota}</p>
        </div>
        <details className="rounded-md border border-[var(--boveda-linea)] px-3">
          <summary className={SUMMARY}>{TX.leerlo.titulo}</summary>
          <ul className="list-disc space-y-1 pb-3 pl-5 text-sm leading-6 text-[var(--portal-fg)]">{TX.leerlo.items.map((t) => <li key={t}>{t}</li>)}</ul>
        </details>
      </div>
    </section>
  );
}
