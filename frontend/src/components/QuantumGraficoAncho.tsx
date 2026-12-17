"use client";

// Un gráfico de DAI Quantum que mide su ancho y arma su opción según él: las filas de la leyenda dependen del ancho, y el alto crece con ellas para que el área de
// dibujo no se achique. Antes de medir (ancho 0) las funciones de opción usan el ancho de un escritorio.
import { useMemo } from "react";

import { altoGrafico } from "../lib/quantumGraficos";
import { EChartsChart } from "./EChartsChart";
import { useAncho } from "./NeuralUI";

export function QuantumGraficoAncho({ construir, plot, alto, ariaLabel }: {
  /** Arma la opción de ECharts para ese ancho (px). Debe ser estable (`useCallback`): si cambia, el gráfico se vuelve a dibujar. */
  construir: (ancho: number) => Record<string, unknown>;
  /** Alto (px) que conserva el área de dibujo aunque la leyenda use más filas. */
  plot?: number;
  /** Otra forma de fijar el alto, a partir de la opción y el ancho (el Sankey angosto, por ejemplo). Manda sobre `plot`. */
  alto?: (opcion: Record<string, unknown>, ancho: number) => number;
  ariaLabel: string;
}) {
  const [ref, ancho] = useAncho<HTMLDivElement>();
  const opcion = useMemo(() => construir(ancho), [construir, ancho]);
  return (
    <div ref={ref} className="min-w-0">
      <EChartsChart option={opcion} height={alto ? alto(opcion, ancho) : altoGrafico(opcion, plot ?? 230)} ariaLabel={ariaLabel} />
    </div>
  );
}
