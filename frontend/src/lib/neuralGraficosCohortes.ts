// Barras agrupadas de «Resultados por generación» (Cohortes): por año de ingreso, desde 2015. Funciones puras: datos -> agregado y opción de ECharts.
import type { CohorteResultado } from "./neural";
import { datoPocos, esc, marcaPocos } from "./neuralGraficos";
import { COHORTES_TEXTOS, llenar } from "./neuralLenguaSimple";
import { PALETA } from "./paleta";
import { COLOR_EGRESADOS, COLOR_MATRICULADOS } from "./paletaHistorico";

const T = COHORTES_TEXTOS.grafico;
const POCOS = 10;
/** Entries (neutral), still enrolled after year one (blue) and the three graduation deadlines (green ramp). */
const COLORES = [PALETA.neutro, COLOR_MATRICULADOS, COLOR_EGRESADOS, "#5cc29b", "#9fdfc4"] as const;
const ent = (v: number) => Math.round(v).toLocaleString("es-CL");
const pc = (v: number) => `${(v * 100).toLocaleString("es-CL", { minimumFractionDigits: 1, maximumFractionDigits: 1 })} %`;

/** Una medida de un año: la suma de sus períodos, «en curso» si alguno aún no se puede saber, o sin dato. */
export type MedidaAnio = { estado: "ok"; n: number } | { estado: "encurso" } | { estado: "sindato" };

export interface AnioIngreso {
  anio: number;
  ingresaron: number;
  pocos: boolean;
  /** En el orden de las series: siguen tras el 1.er año, titulados en el plan, con 1 año más, con 2 años más. */
  medidas: MedidaAnio[];
}

function sumar(filas: readonly CohorteResultado[], censurado: (r: CohorteResultado) => boolean, valor: (r: CohorteResultado) => number | null): MedidaAnio {
  if (filas.some(censurado)) return { estado: "encurso" };
  if (filas.some((r) => valor(r) == null)) return { estado: "sindato" };
  return { estado: "ok", n: filas.reduce((a, r) => a + (valor(r) ?? 0), 0) };
}

/** Suma los períodos de cada año de ingreso (p. ej. 202410 y 202420). Una medida «en curso» en cualquier período deja ese año sin valor, no en cero. */
export function agruparPorAnio(filas: readonly CohorteResultado[], desde: number = T.desde): AnioIngreso[] {
  const porAnio = new Map<number, CohorteResultado[]>();
  for (const r of filas) {
    const a = Number(String(r.cohorte).slice(0, 4));
    if (!Number.isFinite(a) || a < desde) continue;
    porAnio.set(a, [...(porAnio.get(a) ?? []), r]);
  }
  return [...porAnio.entries()].sort((x, y) => x[0] - y[0]).map(([anio, fs]) => {
    const ingresaron = fs.reduce((a, r) => a + r.n_ingreso, 0);
    return {
      anio, ingresaron, pocos: ingresaron < POCOS,
      medidas: [
        sumar(fs, (r) => r.censurado_retencion, (r) => r.n_retenidos),
        sumar(fs, (r) => r.censurado_d, (r) => r.titulados_d),
        sumar(fs, (r) => r.censurado_d1, (r) => r.titulados_d1),
        sumar(fs, (r) => r.censurado_d2, (r) => r.titulados_d2),
      ],
    };
  });
}

/** Alguna medida de algún año está «en curso» (decide si se muestra la nota). */
export const hayEnCurso = (anios: readonly AnioIngreso[]): boolean => anios.some((a) => a.medidas.some((m) => m.estado === "encurso"));

/**
 * `ancho` es el ancho medido del gráfico. Las cifras sobre las barras se dibujan solo donde caben sin tocarse:
 * horizontales si la barra es más ancha que el número; giradas si la barra mide al menos una línea de texto; si no, solo en «Ingresaron»
 * (si el grupo mide al menos una línea) y, si tampoco, ninguna (queda el detalle al pasar el cursor y la tabla).
 */
/** Máximo y paso «redondos» del eje (1, 2, 2,5 o 5 por una potencia de 10, con 4 a 6 marcas), para que el último rótulo no caiga pegado al anterior. */
export function ejeRedondo(maximo: number): { max: number; paso: number } {
  const bruto = Math.max(1, maximo) / 5;
  const pot = 10 ** Math.floor(Math.log10(bruto));
  const paso = [1, 2, 2.5, 5, 10].map((m) => m * pot).find((p) => p >= bruto) ?? 10 * pot;
  return { max: Math.ceil(maximo / paso - 1e-9) * paso, paso };
}

export function opcionResultadosGeneracion(anios: readonly AnioIngreso[], ancho: number): { option: Record<string, unknown>; alto: number } {
  const angosto = ancho > 0 && ancho < 560;
  const n = Math.max(1, anios.length);
  const maxValor = Math.max(1, ...anios.flatMap((a) => [a.ingresaron, ...a.medidas.map((m) => (m.estado === "ok" ? m.n : 0))]));
  const SERIES = T.series.length;
  const plano = Math.max(0, ancho - 64);
  const grupo = plano / n;
  const barra = (grupo * 0.78) / (SERIES + (SERIES - 1) * 0.1);
  const FUENTE = 13;
  const anchoNumero = ent(maxValor).length * 6 + 6;
  const modo: "horizontal" | "girado" | "ingresaron" | "ninguno" = ancho === 0 ? "ninguno"
    : barra >= anchoNumero ? "horizontal"
      : barra >= FUENTE + 3 ? "girado"
        : grupo >= FUENTE + 6 ? "ingresaron" : "ninguno";
  const etiqueta = (i: number) => {
    if (modo === "ninguno" || (modo === "ingresaron" && i !== 0)) return { show: false };
    return {
      show: true, position: "top", fontSize: FUENTE, color: PALETA.fg, formatter: (p: { value: number | null }) => (p.value == null ? "" : ent(p.value)),
      ...(modo === "horizontal" ? {} : { rotate: 90, align: "left", verticalAlign: "middle", distance: 4 }),
    };
  };
  const valores = (i: number) => anios.map((a) => {
    if (i === 0) return a.ingresaron;
    const m = a.medidas[i - 1];
    return m.estado === "ok" ? m.n : null;
  });
  const series = T.series.map((nombre, i) => ({
    name: nombre, type: "bar", barGap: "10%", barCategoryGap: "22%", data: valores(i).map((v, k) => datoPocos(v, anios[k].pocos)),
    itemStyle: { color: COLORES[i], borderRadius: [2, 2, 0, 0] }, label: etiqueta(i), emphasis: { focus: "series" },
  }));
  const option = {
    animation: false,
    grid: { left: 8, right: 8, top: angosto ? 96 : 64, bottom: 8, containLabel: true },
    legend: { top: 0, type: "plain", data: [...T.series], itemWidth: 12, itemHeight: 8, textStyle: { fontSize: 13 } },
    tooltip: {
      trigger: "axis", axisPointer: { type: "shadow" },
      formatter: (params: unknown) => {
        const a = anios[(params as { dataIndex: number }[])[0]?.dataIndex ?? -1];
        if (!a) return "";
        const fila = (i: number) => {
          const sw = `<span style="display:inline-block;width:8px;height:8px;border-radius:2px;margin-right:6px;background:${COLORES[i]}"></span>`;
          if (i === 0) return `${sw}${esc(T.series[0])}: ${ent(a.ingresaron)}`;
          const m = a.medidas[i - 1];
          if (m.estado === "encurso") return `${sw}${esc(T.series[i])}: ${T.enCurso}`;
          if (m.estado === "sindato") return `${sw}${esc(T.series[i])}: ${T.sinDato}`;
          return `${sw}${esc(T.series[i])}: ${ent(m.n)}${a.ingresaron > 0 ? ` (${pc(m.n / a.ingresaron)} ${llenar(T.delTotal, { n: ent(a.ingresaron) })})` : ""}`;
        };
        return [`<strong>Ingreso ${a.anio}${marcaPocos(a.pocos, a.ingresaron)}</strong>`, ...T.series.map((_, i) => fila(i))].join("<br/>");
      },
    },
    xAxis: { type: "category", data: anios.map((a) => String(a.anio)), axisLabel: { interval: 0, fontSize: 13, ...(angosto ? { formatter: (v: string) => `’${v.slice(-2)}` } : {}) } },
    yAxis: { type: "value", min: 0, ...(({ max, paso }) => ({ max, interval: paso }))(ejeRedondo(maxValor * (modo === "horizontal" ? 1.12 : 1.22))), name: T.ejeY, nameLocation: "end", nameGap: 10, nameTextStyle: { align: "left" }, axisLabel: { formatter: (v: number) => ent(v) } },
    series,
  };
  return { option, alto: angosto ? 380 : 340 };
}
