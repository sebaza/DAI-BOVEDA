// Opciones de ECharts de DAI Quantum (funciones puras: datos -> opción). Sin DOM; los datos ya vienen calculados por el backend.
import type { FilaCohorte, Flujo, PuntoHistorico, Serie } from "./quantum";
import { formatoCifra } from "./quantum";
import { QUANTUM_TEXTOS } from "./quantumTextos";
import { PALETA, SUPERFICIE } from "./paleta";

const unir = (a: readonly number[], b: readonly number[]): number[] => [...new Set([...a, ...b])].sort((x, y) => x - y);

/** Matrícula activa: histórico sólido, línea base punteada, escenario con su banda 5–95 % (dos áreas apiladas: piso invisible + ancho). */
export function opcionMatricula(historico: readonly PuntoHistorico[], base: Serie, esc: Serie, anios: readonly number[]): Record<string, unknown> {
  const eje = unir(historico.map((h) => h.anio), anios);
  const nulos = (): (number | null)[] => eje.map(() => null);
  const proyectada = (bandas: Serie["matricula_activa"], campo: (b: Serie["matricula_activa"][number]) => number): (number | null)[] => {
    const d = nulos();
    anios.forEach((a, i) => { if (bandas[i]) d[eje.indexOf(a)] = campo(bandas[i]); });
    return d;
  };
  const dHistorico = nulos();
  for (const h of historico) dHistorico[eje.indexOf(h.anio)] = h.matricula_activa ?? null;
  const piso = proyectada(esc.matricula_activa, (b) => b.p5);
  const ancho = proyectada(esc.matricula_activa, (b) => b.p95 - b.p5);
  const sinSimbolo = { showSymbol: false, silent: true, tooltip: { show: false } };
  return {
    animation: false,
    grid: { left: 8, right: 16, top: 40, bottom: 8, containLabel: true },
    legend: { top: 0, data: ["Histórico", "Base", "Escenario", "Banda 5–95 %"], textStyle: { color: PALETA.muted, fontSize: 13 } },
    tooltip: { trigger: "axis", valueFormatter: (v: unknown) => (v == null ? "—" : formatoCifra(Number(v))) },
    xAxis: { type: "category", data: eje.map(String), boundaryGap: false },
    yAxis: { type: "value", scale: true, axisLabel: { formatter: (v: number) => formatoCifra(v) }, splitLine: { lineStyle: { color: PALETA.linea } } },
    series: [
      { name: "Banda 5–95 % (suelo)", type: "line", stack: "banda", data: piso, lineStyle: { opacity: 0 }, areaStyle: { opacity: 0 }, ...sinSimbolo },
      { name: "Banda 5–95 %", type: "line", stack: "banda", data: ancho, lineStyle: { opacity: 0 }, areaStyle: { color: PALETA.azul, opacity: 0.22 }, ...sinSimbolo },
      { name: "Histórico", type: "line", data: dHistorico, itemStyle: { color: PALETA.fg }, lineStyle: { color: PALETA.fg, width: 2.5, type: "solid" }, symbolSize: 6, z: 3 },
      { name: "Base", type: "line", data: proyectada(base.matricula_activa, (b) => b.esperado), itemStyle: { color: PALETA.neutro }, lineStyle: { color: PALETA.neutro, width: 2, type: "dashed" }, showSymbol: false, z: 2 },
      { name: "Escenario", type: "line", data: proyectada(esc.matricula_activa, (b) => b.esperado), itemStyle: { color: PALETA.azul }, lineStyle: { color: PALETA.azul, width: 2.5, type: "solid" }, symbolSize: 6, z: 4 },
    ],
  };
}

export const NODOS_SANKEY = {
  previo: "Matrícula del año anterior (estimada)",
  ingresos: "Ingresos",
  traslados: "Traslados entrantes",
  matricula: "Matrícula del año",
  egresos: "Egresos",
  cambio_programa: "Cambio de programa",
  eliminacion: "Eliminación",
  dejo_ucn: "Dejó la UCN",
  siguen: "Siguen estudiando",
} as const;

export interface PrevioDerivado {
  valor: number;
  /** `true` cuando `siguen` venía recortado en 0 por el backend: la matrícula previa no se puede recuperar y las entradas no igualan las salidas. */
  inconsistente: boolean;
}

/** El flujo no trae la matrícula previa: se obtiene de `siguen = máx(previa + entradas − salidas, 0)`. */
export function previoDerivado(flujo: Flujo): PrevioDerivado {
  const salidas = flujo.egresos + flujo.cambio_programa + flujo.eliminacion + flujo.dejo_ucn;
  const bruto = salidas + flujo.siguen - flujo.ingresos - flujo.traslados_entrantes;
  return { valor: Math.max(0, bruto), inconsistente: bruto < 0 };
}

/**
 * Sankey de un año proyectado con un nodo central «Matrícula del año»: matrícula previa + ingresos + traslados entrantes entran al nodo y
 * egresos, cambio de programa, eliminación, dejó la UCN y quienes siguen salen de él. Cada vínculo es un valor servido por el backend
 * (o la matrícula previa derivada, marcada como estimada); no se reparte ni se inventa ningún flujo entre pares.
 */
export function opcionSankey(flujo: Flujo): Record<string, unknown> {
  const previo = previoDerivado(flujo);
  const color = { previo: PALETA.azul, ingresos: PALETA.azulClaro, traslados: PALETA.serie3, matricula: PALETA.azul, egresos: PALETA.serie3, cambio_programa: PALETA.neutro, eliminacion: PALETA.adverso, dejo_ucn: PALETA.tierraClara, siguen: PALETA.azul };
  const profundidad: Record<keyof typeof NODOS_SANKEY, number> = { previo: 0, ingresos: 0, traslados: 0, matricula: 1, egresos: 2, cambio_programa: 2, eliminacion: 2, dejo_ucn: 2, siguen: 2 };
  const claves = Object.keys(NODOS_SANKEY) as (keyof typeof NODOS_SANKEY)[];
  const nodos = claves.map((k) => ({
    name: k, depth: profundidad[k], label: { formatter: NODOS_SANKEY[k] }, itemStyle: { color: color[k], borderColor: "rgba(0,0,0,0.35)" },
  }));
  const entradas: [keyof typeof NODOS_SANKEY, number][] = [["previo", previo.valor], ["ingresos", flujo.ingresos], ["traslados", flujo.traslados_entrantes]];
  const salidas: [keyof typeof NODOS_SANKEY, number][] = [["egresos", flujo.egresos], ["cambio_programa", flujo.cambio_programa], ["eliminacion", flujo.eliminacion], ["dejo_ucn", flujo.dejo_ucn], ["siguen", flujo.siguen]];
  const links = [
    ...entradas.map(([source, value]) => ({ source, target: "matricula", value, lineStyle: { color: color[source], opacity: 0.4 } })),
    ...salidas.map(([target, value]) => ({ source: "matricula", target, value, lineStyle: { color: color[target], opacity: 0.4 } })),
  ].filter((l) => l.value > 0);
  const nombre = (k?: string) => NODOS_SANKEY[k as keyof typeof NODOS_SANKEY] ?? "";
  return {
    animation: false,
    inconsistente: previo.inconsistente,
    tooltip: {
      trigger: "item",
      formatter: (p: unknown) => {
        const x = p as { dataType: string; data: { source?: string; target?: string; value?: number; name?: string } };
        const estimada = x.data.source === "previo" || x.data.name === "previo";
        const aviso = estimada ? `<br/>${previo.inconsistente ? QUANTUM_TEXTOS.sankey.previoRecortado : QUANTUM_TEXTOS.sankey.previoEstimado}` : "";
        return x.dataType === "edge"
          ? `${nombre(x.data.source)} → ${nombre(x.data.target)}<br/>${formatoCifra(x.data.value ?? 0)} personas${aviso}`
          : `${nombre(x.data.name)}${aviso}`;
      },
    },
    series: [{
      type: "sankey", data: nodos, links, left: 8, right: 150, top: 8, bottom: 8, nodeGap: 10, nodeWidth: 14, draggable: false, emphasis: { focus: "adjacency" },
      label: { color: PALETA.fg, fontSize: 13 }, lineStyle: { curveness: 0.5 },
    }],
  };
}

/** Mapa de calor de cohortes (filas) por año (columnas). Las celdas sin dato (`null`, antes de que ingrese la cohorte) no se dibujan: nunca valen 0. */
export function opcionCohortes(filas: readonly FilaCohorte[], anios: readonly number[]): Record<string, unknown> {
  const data: number[][] = [];
  filas.forEach((f, y) => f.activos.forEach((v, x) => { if (v !== null) data.push([x, y, v]); }));
  const max = Math.max(1, ...data.map((d) => d[2]));
  return {
    animation: false,
    grid: { left: 8, right: 16, top: 8, bottom: 56, containLabel: true },
    tooltip: {
      formatter: (p: unknown) => {
        const [x, y, v] = (p as { data: number[] }).data;
        return `Cohorte ${filas[y]?.cohorte} · ${anios[x]}<br/>${formatoCifra(v)} personas activas`;
      },
    },
    xAxis: { type: "category", data: anios.map(String), splitArea: { show: false } },
    yAxis: { type: "category", data: filas.map((f) => String(f.cohorte)), inverse: true },
    visualMap: { min: 0, max, calculable: false, orient: "horizontal", left: "center", bottom: 0, textStyle: { color: PALETA.muted }, inRange: { color: [SUPERFICIE, PALETA.azul, PALETA.azulClaro] } },
    series: [{ type: "heatmap", data, label: { show: false }, emphasis: { itemStyle: { borderColor: PALETA.fg, borderWidth: 1 } } }],
  };
}
