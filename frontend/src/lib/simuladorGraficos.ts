// Opción de ECharts del simulador de vacantes: línea del cambio esperado de quienes siguen estudiando, con la banda del rango por año.
// Función pura: filas -> opción. La banda es un polígono (serie `custom`) que une los límites de todos los años; sin rango validado en algún
// año no se dibuja banda (nunca un rango inventado).
import type { Cantidad, FilaAnio } from "./simulador";
import { textoCambio, textoRango } from "./simulador";
import { PALETA } from "./paleta";

const esc = (s: string): string => s.replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c] as string);

export const COLOR_SIMULADOR = PALETA.favorable;
export const NOMBRES_CANTIDAD: Record<Cantidad, string> = { siguen: "Siguen estudiando", egresados: "Egresados (acumulado)", salidas: "Salidas (acumulado)" };

export function hayBanda(filas: readonly FilaAnio[], cantidad: Cantidad = "siguen"): boolean {
  return filas.length > 0 && filas.every((f) => !f[cantidad].sinRango && f[cantidad].lo !== null && f[cantidad].hi !== null);
}

export function opcionSimulacion(filas: readonly FilaAnio[], ancho: number, cantidad: Cantidad = "siguen"): { option: Record<string, unknown>; alto: number } {
  const angosto = ancho > 0 && ancho < 420;
  const banda = hayBanda(filas, cantidad);
  const series: Record<string, unknown>[] = [
    {
      name: NOMBRES_CANTIDAD[cantidad], type: "line", smooth: false, symbolSize: 7, z: 3, itemStyle: { color: COLOR_SIMULADOR },
      lineStyle: { color: COLOR_SIMULADOR, width: 2.5 }, data: filas.map((f) => f[cantidad].esperado),
      markLine: { silent: true, symbol: "none", label: { show: false }, lineStyle: { color: PALETA.subtle, type: "dashed" }, data: [{ yAxis: 0 }] },
    },
  ];
  if (banda) {
    series.push({
      name: "Rango", type: "custom", silent: true, z: 1, data: [0], tooltip: { show: false },
      renderItem: (_: unknown, api: { coord: (v: number[]) => number[] }) => {
        const arriba = filas.map((f, i) => api.coord([i, f[cantidad].hi as number]));
        const abajo = filas.map((f, i) => api.coord([i, f[cantidad].lo as number])).reverse();
        return { type: "polygon", shape: { points: [...arriba, ...abajo] }, style: { fill: "rgba(117,156,192,0.22)", stroke: "rgba(117,156,192,0.5)", lineWidth: 1 } };
      },
    });
  }
  const option = {
    animation: false,
    grid: { left: 8, right: 16, top: 32, bottom: 8, containLabel: true },
    legend: { top: 0, textStyle: { color: PALETA.muted, fontSize: 13 } },
    tooltip: {
      trigger: "axis",
      formatter: (p: unknown) => {
        const i = (p as { dataIndex: number }[])[0]?.dataIndex;
        const f = i == null ? undefined : filas[i];
        if (!f) return "";
        const c = f[cantidad];
        return [`<strong>Al cierre de ${esc(String(f.anio))}</strong>`, `${esc(NOMBRES_CANTIDAD[cantidad])}: ${esc(textoCambio(c.esperado))}`, esc(textoRango(c))].join("<br/>");
      },
    },
    xAxis: { type: "category", data: filas.map((f) => String(f.anio)), boundaryGap: false, axisTick: { show: false }, axisLabel: { fontSize: 13, hideOverlap: true, interval: angosto ? "auto" : 0 } },
    yAxis: { type: "value", scale: true, splitNumber: angosto ? 3 : 5, axisLabel: { fontSize: 13, formatter: (v: number) => textoCambio(v) } },
    series,
  };
  return { option, alto: 320 };
}
