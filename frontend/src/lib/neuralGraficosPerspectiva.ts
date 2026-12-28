// Opción de ECharts de la perspectiva año a año de una generación: barras apiladas (egresados, salidas, siguen estudiando) como parte de la generación.
// Función pura: datos -> opción. Los colores son los de la paleta del tema (todos legibles sobre la superficie oscura).
import { esc } from "./neuralGraficos";
import type { FilaPerspectiva } from "./neuralPerspectiva";
import { PALETA } from "./paleta";
import { COLOR_DEJARON, COLOR_EGRESADOS, COLOR_MATRICULADOS } from "./paletaHistorico";

const ent = (v: number) => Math.round(v).toLocaleString("es-CL");
const pc = (v: number) => `${(v * 100).toLocaleString("es-CL", { maximumFractionDigits: 0 })} %`;

export const COLOR_PERSPECTIVA = { egresados: COLOR_EGRESADOS, salidas: COLOR_DEJARON, siguen: COLOR_MATRICULADOS } as const;
export const NOMBRES_PERSPECTIVA = { egresados: "Egresados", salidas: "Salidas", siguen: "Siguen estudiando" } as const;
const GRUPOS = ["egresados", "salidas", "siguen"] as const;

export function opcionPerspectiva(filas: readonly FilaPerspectiva[], ancho: number): { option: Record<string, unknown>; alto: number } {
  const angosto = ancho > 0 && ancho < 420;
  const option = {
    animation: false,
    grid: { left: 8, right: 12, top: 28, bottom: 8, containLabel: true },
    legend: { top: 0, textStyle: { color: PALETA.muted, fontSize: 13 } },
    tooltip: {
      trigger: "axis", axisPointer: { type: "shadow" },
      formatter: (p: unknown) => {
        const i = (p as { dataIndex: number }[])[0]?.dataIndex;
        const f = i == null ? undefined : filas[i];
        if (!f) return "";
        return [
          `<strong>Al cierre de ${esc(f.anio)}</strong>`,
          ...GRUPOS.map((g) => `${esc(NOMBRES_PERSPECTIVA[g])}: ${ent(f[g].esperados)} (${pc(f[g].parte)}), ${f[g].lo == null || f[g].hi == null ? "sin rango validado" : `entre ${ent(f[g].lo)} y ${ent(f[g].hi)}`}`),
          `Estudiantes actuales de la generación: ${ent(f.n)}`,
        ].join("<br/>");
      },
    },
    xAxis: { type: "category", data: filas.map((f) => String(f.anio)), axisTick: { show: false }, axisLabel: { fontSize: 13, hideOverlap: true, interval: angosto ? "auto" : 0 } },
    yAxis: { type: "value", min: 0, max: 1, splitNumber: angosto ? 2 : 4, axisLabel: { formatter: (v: number) => pc(v), fontSize: 13 } },
    series: GRUPOS.map((g) => ({
      name: NOMBRES_PERSPECTIVA[g], type: "bar", stack: "total", barMaxWidth: 34, itemStyle: { color: COLOR_PERSPECTIVA[g] },
      data: filas.map((f) => f[g].parte),
    })),
  };
  return { option, alto: 300 };
}
