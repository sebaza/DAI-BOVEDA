// Opciones de ECharts de DAI Quantum (funciones puras: datos -> opción). Sin DOM; los datos ya vienen calculados por el backend.
import type { FilaCohorte, FilaHistoriaSalud, Flujo, MedidaCohorte, PuntoHistorico, PuntoOficial, ReferenciaCrecimiento, ReferenciaSalud, ResultadoFinanzas, Serie } from "./quantum";
import { QUANTUM_TEXTOS } from "./quantumTextos";
import { formatoCifra } from "./quantum";
import { PALETA, SUPERFICIE } from "./paleta";
import { diferenciaMillones, igualEnMillones, montoFirmado, montoPaso, nombreCortoPaso, nombrePaso, type Cadena, type PasoCadena } from "./quantumCadena";
import { montoVariacion, type AportesResultado, type Variacion } from "./quantumVariacion";
import { hayDiferenciaIngresosCostos } from "./quantumSalud";

const unir = (a: readonly number[], b: readonly number[]): number[] => [...new Set([...a, ...b])].sort((x, y) => x - y);

// ---- Espacio de la leyenda: nunca encima del área del gráfico ----
/** Ancho del gráfico (px) que se supone mientras no se ha medido: el de un escritorio. */
export const ANCHO_POR_DEFECTO = 720;
const PX_POR_LETRA = 6.4;        // tipo de 13 px, medido en pantalla (de 6 a 6,3 px por letra): apenas por encima, para no quedar corto ni dejar un vacío
const SEPARA_ICONO_TEXTO = 5;
const MARGEN_LEYENDA = 20;       // la leyenda no usa todo el ancho: deja unos px a cada lado
/** Alto que ocupa cada fila de la leyenda (texto de 13 px más el hueco entre filas) y lo que sobra arriba. */
export const FILA_LEYENDA = 27;
const SOBRA_ARRIBA = 8;
/** Alto de la parte del gráfico que no es área de dibujo bajo la cuadrícula (rótulos del eje y margen). */
const ABAJO_EJE = 32;
/** Medidas del icono y del hueco entre entradas de la leyenda de los gráficos de líneas. */
const LEYENDA = { itemWidth: 22, itemHeight: 12, itemGap: 14 } as const;

/**
 * Filas que ocupa una leyenda horizontal que se envuelve: cada entrada mide su icono, un hueco y su texto (13 px), y se reparten en orden mientras quepan en
 * `ancho` (px del gráfico; 0 o sin valor: el de un escritorio). Una entrada más ancha que todo el espacio ocupa su propia fila. Sin entradas, 0.
 */
export function filasLeyenda(nombres: readonly string[], ancho: number = ANCHO_POR_DEFECTO, opciones: { icono?: number; hueco?: number } = {}): number {
  if (nombres.length === 0) return 0;
  const [icono, hueco] = [opciones.icono ?? LEYENDA.itemWidth, opciones.hueco ?? LEYENDA.itemGap];
  const util = Math.max(80, (ancho > 0 ? ancho : ANCHO_POR_DEFECTO) - MARGEN_LEYENDA);
  let filas = 1;
  let usado = 0;
  for (const n of nombres) {
    const w = icono + SEPARA_ICONO_TEXTO + Math.ceil(n.length * PX_POR_LETRA);
    if (usado > 0 && usado + hueco + w > util) { filas++; usado = w; } else usado += (usado > 0 ? hueco : 0) + w;
  }
  return filas;
}

/** Margen superior de la cuadrícula: lo que ocupa la leyenda (según sus filas) más `extra` px (p. ej. el nombre del eje); el área de dibujo empieza ahí. */
export function arribaLeyenda(nombres: readonly string[], ancho: number = ANCHO_POR_DEFECTO, opciones: { icono?: number; hueco?: number; extra?: number } = {}): number {
  return SOBRA_ARRIBA + filasLeyenda(nombres, ancho, opciones) * FILA_LEYENDA + (opciones.extra ?? 0);
}

/** Alto del gráfico en px para que el área de dibujo conserve `plot` px aunque la leyenda use más filas: el margen superior de su cuadrícula, el área y el eje. */
export function altoGrafico(opcion: Record<string, unknown>, plot: number): number {
  const top = (opcion.grid as { top?: number } | undefined)?.top ?? 0;
  return Math.round(top + plot + ABAJO_EJE);
}

/**
 * Matrícula activa: histórico sólido, línea base punteada, escenario con su banda 5–95 % (dos áreas apiladas: piso invisible + ancho) y la cifra
 * oficial (SIES) como puntos sueltos en los años en que existe (otra definición: no se une con la proyección). Con `referencia` (D149) suma una línea
 * punteada fina: la base con el ingreso creciendo; arranca en el primer año proyectado para no repetir el punto del año de corte, que es el de la base.
 */
export function opcionMatricula(historico: readonly PuntoHistorico[], base: Serie, esc: Serie, anios: readonly number[], oficial: readonly PuntoOficial[] = [], referencia: ReferenciaCrecimiento | null = null, ancho: number = ANCHO_POR_DEFECTO): Record<string, unknown> {
  const eje = unir(historico.map((h) => h.anio), anios);
  const nulos = (): (number | null)[] => eje.map(() => null);
  const proyectada = (bandas: Serie["matricula_activa"], campo: (b: Serie["matricula_activa"][number]) => number): (number | null)[] => {
    const d = nulos();
    anios.forEach((a, i) => { if (bandas[i]) d[eje.indexOf(a)] = campo(bandas[i]); });
    return d;
  };
  const dHistorico = nulos();
  for (const h of historico) dHistorico[eje.indexOf(h.anio)] = h.matricula_activa ?? null;
  const dOficial = nulos();
  for (const o of oficial) { const i = eje.indexOf(o.anio); if (i >= 0) dOficial[i] = o.matricula_oficial; }
  const nombreOficial = QUANTUM_TEXTOS.resultados.oficial;
  const nombreBase = QUANTUM_TEXTOS.resultados.base;
  const nombreReferencia = QUANTUM_TEXTOS.resultados.conCrecimiento;
  const nombreBanda = QUANTUM_TEXTOS.resultados.banda;
  const conReferencia = referencia != null && referencia.matricula_activa.length === anios.length;
  const dReferencia = nulos();
  if (conReferencia) anios.forEach((a, i) => { if (i > 0) dReferencia[eje.indexOf(a)] = referencia.matricula_activa[i]; });
  const piso = proyectada(esc.matricula_activa, (b) => b.p5);
  const anchoBanda = proyectada(esc.matricula_activa, (b) => b.p95 - b.p5);
  const sinSimbolo = { showSymbol: false, silent: true, tooltip: { show: false } };
  // The legend draws each line as it is (solid, dashed, diamond), so the chart needs no separate key in text.
  const LINEA = "path://M0,0h16v2h-16z";
  const PUNTEADA = "path://M0,0h4v2h-4zM6,0h4v2h-4zM12,0h4v2h-4z";
  const PUNTOS = "path://M0,0h2v2h-2zM4,0h2v2h-2zM8,0h2v2h-2zM12,0h2v2h-2z";
  const leyenda = [
    { name: "Histórico", icon: LINEA },
    ...(oficial.length > 0 ? [{ name: nombreOficial, icon: "diamond" }] : []),
    { name: nombreBase, icon: PUNTEADA },
    ...(conReferencia ? [{ name: nombreReferencia, icon: PUNTOS }] : []),
    { name: "Escenario", icon: LINEA },
    { name: nombreBanda, icon: "roundRect" },
  ];
  return {
    animation: false,
    // La cuadrícula empieza bajo todas las filas de la leyenda, según el ancho del gráfico.
    grid: { left: 8, right: 16, top: arribaLeyenda(leyenda.map((l) => l.name), ancho, { extra: 24 }), bottom: 8, containLabel: true },   // extra: the axis name
    legend: { top: 0, data: leyenda, ...LEYENDA, textStyle: { color: PALETA.muted, fontSize: 13 } },
    tooltip: { trigger: "axis", valueFormatter: (v: unknown) => (v == null ? "—" : formatoCifra(Number(v))) },
    xAxis: { type: "category", data: eje.map(String), boundaryGap: false },
    yAxis: { type: "value", name: "Estudiantes", nameTextStyle: { color: PALETA.muted, align: "left" }, scale: true, axisLabel: { formatter: (v: number) => formatoCifra(v) }, splitLine: { lineStyle: { color: PALETA.linea } } },
    series: [
      { name: `${nombreBanda} (suelo)`, type: "line", stack: "banda", data: piso, lineStyle: { opacity: 0 }, areaStyle: { opacity: 0 }, ...sinSimbolo },
      { name: nombreBanda, type: "line", stack: "banda", data: anchoBanda, lineStyle: { opacity: 0 }, itemStyle: { color: PALETA.azul, opacity: 0.4 }, areaStyle: { color: PALETA.azul, opacity: 0.22 }, ...sinSimbolo },
      { name: "Histórico", type: "line", data: dHistorico, itemStyle: { color: PALETA.fg }, lineStyle: { color: PALETA.fg, width: 2.5, type: "solid" }, symbolSize: 6, z: 3 },
      ...(oficial.length > 0 ? [{ name: nombreOficial, type: "scatter", data: dOficial, symbol: "diamond", symbolSize: 10, itemStyle: { color: PALETA.serie3 }, z: 5 }] : []),
      { name: nombreBase, type: "line", data: proyectada(base.matricula_activa, (b) => b.esperado), itemStyle: { color: PALETA.neutro }, lineStyle: { color: PALETA.neutro, width: 2, type: "dashed" }, showSymbol: false, z: 2 },
      ...(conReferencia ? [{ name: nombreReferencia, type: "line", data: dReferencia, itemStyle: { color: PALETA.tierraClara }, lineStyle: { color: PALETA.tierraClara, width: 2, type: "dotted" }, showSymbol: false, z: 2 }] : []),
      { name: "Escenario", type: "line", data: proyectada(esc.matricula_activa, (b) => b.esperado), itemStyle: { color: PALETA.azul }, lineStyle: { color: PALETA.azul, width: 2.5, type: "solid" }, symbolSize: 6, z: 4 },
    ],
  };
}

/** Por debajo de este ancho (px) del gráfico, el Sankey usa rótulos cortos de dos líneas. */
export const ANCHO_SANKEY_ANGOSTO = 560;
/** Alto del Sankey en px: el angosto lleva más, porque sus rótulos de dos líneas necesitan más hueco entre nodos. */
export const altoSankey = (ancho: number): number => (ancho > 0 && ancho < ANCHO_SANKEY_ANGOSTO ? 440 : 360);
/** Nombres cortos (hasta 16 caracteres) para el Sankey angosto. */
export const NODOS_CORTOS = {
  previo: "Año anterior", ingresos: "Nuevos", traslados: "Traslados", matricula: "Pasan en el año", siguen: "Siguen", egresos: "Egresan", dejo_ucn: "Dejan la UCN",
  eliminacion: "Eliminación", cambio_programa: "Otra carrera",
} as const;

/** Nodes in their fixed drawing order: continuing students on top, then the exits from largest to smallest on average. */
export const NODOS_SANKEY = {
  previo: "Vienen del año anterior",
  ingresos: "Estudiantes nuevos",
  traslados: "Traslados entrantes",
  matricula: "Personas que pasan en el año",
  siguen: "Siguen estudiando",
  egresos: "Egresos",
  dejo_ucn: "Dejó la UCN",
  eliminacion: "Eliminación",
  cambio_programa: "Cambio de programa",
} as const;

/**
 * Sankey de un año proyectado con un nodo central «Personas que pasan en el año» (no es la matrícula activa, que cuenta a los matriculados del primer semestre): quienes vienen del año anterior + ingresos + traslados entrantes entran
 * al nodo y egresos, cambio de programa, eliminación, dejó la UCN y quienes siguen salen de él. Cada vínculo es un valor servido por el backend
 * (que cuadra: previo + entradas − salidas = siguen); no se reparte ni se inventa ningún flujo entre pares.
 */
export function opcionSankey(flujo: Flujo, ancho: number = ANCHO_POR_DEFECTO): Record<string, unknown> {
  const color = { previo: PALETA.azul, ingresos: PALETA.azulClaro, traslados: PALETA.serie3, matricula: PALETA.azul, egresos: PALETA.serie3, cambio_programa: PALETA.neutro, eliminacion: PALETA.adverso, dejo_ucn: PALETA.tierraClara, siguen: PALETA.azul };
  const profundidad: Record<keyof typeof NODOS_SANKEY, number> = { previo: 0, ingresos: 0, traslados: 0, matricula: 1, egresos: 2, cambio_programa: 2, eliminacion: 2, dejo_ucn: 2, siguen: 2 };
  const claves = Object.keys(NODOS_SANKEY) as (keyof typeof NODOS_SANKEY)[];
  const entradas: [keyof typeof NODOS_SANKEY, number][] = [["previo", flujo.previo], ["ingresos", flujo.ingresos], ["traslados", flujo.traslados_entrantes]];
  const salidas: [keyof typeof NODOS_SANKEY, number][] = [["siguen", flujo.siguen], ["egresos", flujo.egresos], ["dejo_ucn", flujo.dejo_ucn], ["eliminacion", flujo.eliminacion], ["cambio_programa", flujo.cambio_programa]];
  const total = entradas.reduce((s, [, v]) => s + v, 0);
  const valorDe: Record<keyof typeof NODOS_SANKEY, number> = { ...Object.fromEntries([...entradas, ...salidas]), matricula: total } as Record<keyof typeof NODOS_SANKEY, number>;
  const angosto = ancho > 0 && ancho < ANCHO_SANKEY_ANGOSTO;
  const cuenta = (k: keyof typeof NODOS_SANKEY): string => (valorDe[k] > 0 && valorDe[k] < 0.5 ? "<1" : formatoCifra(Math.round(valorDe[k])));
  // Angosto: nombre corto y cuenta en dos líneas; las entradas rotulan a la izquierda, las salidas a la derecha y el centro arriba de su nodo, para que nada se pise.
  const posicion = (k: keyof typeof NODOS_SANKEY): "left" | "right" | "top" => (profundidad[k] === 0 ? "left" : profundidad[k] === 1 ? "top" : "right");
  const nodos = claves.map((k) => ({
    name: k, depth: profundidad[k],
    label: angosto ? { formatter: `${NODOS_CORTOS[k]}\n${cuenta(k)}`, position: posicion(k), fontSize: 13, lineHeight: 16 } : { formatter: `${NODOS_SANKEY[k]} · ${cuenta(k)}` },
    itemStyle: { color: color[k], borderColor: "rgba(0,0,0,0.35)" },
  }));
  const links = [
    ...entradas.map(([source, value]) => ({ source, target: "matricula", value, lineStyle: { color: color[source], opacity: 0.4 } })),
    ...salidas.map(([target, value]) => ({ source: "matricula", target, value, lineStyle: { color: color[target], opacity: 0.4 } })),
  ].filter((l) => l.value > 0);
  const nombre = (k?: string) => NODOS_SANKEY[k as keyof typeof NODOS_SANKEY] ?? "";
  return {
    animation: false,
    tooltip: {
      trigger: "item",
      formatter: (p: unknown) => {
        const x = p as { dataType: string; data: { source?: string; target?: string; value?: number; name?: string } };
        return x.dataType === "edge"
          ? `${nombre(x.data.source)} → ${nombre(x.data.target)}<br/>${formatoCifra(x.data.value ?? 0)} personas`
          : nombre(x.data.name);
      },
    },
    series: [{
      // layoutIterations 0: nodes keep the data order every year, so moving the timeline never reshuffles them.
      type: "sankey", data: nodos, links, layoutIterations: 0, nodeWidth: 14, draggable: false, emphasis: { focus: "adjacency" },
      ...(angosto ? { left: 96, right: 96, top: 40, bottom: 26, nodeGap: 34 } : { left: 8, right: 210, top: 8, bottom: 8, nodeGap: 18 }),
      label: { color: PALETA.fg, fontSize: 13 }, lineStyle: { curveness: 0.5 },
    }],
  };
}

/**
 * Mapa de calor de cohortes (filas) por año (columnas) de la medida elegida: activos, egresados o titulados. Las celdas sin dato (`null`, antes de
 * que ingrese la cohorte, o titulados no medibles) no se dibujan: nunca valen 0.
 */
export function opcionCohortes(filas: readonly FilaCohorte[], anios: readonly number[], medida: MedidaCohorte = "activos", ancho: number = ANCHO_POR_DEFECTO): Record<string, unknown> {
  const data: number[][] = [];
  filas.forEach((f, y) => (f[medida] ?? []).forEach((v, x) => { if (v !== null) data.push([x, y, v]); }));
  const unidad = QUANTUM_TEXTOS.flujos.cohortesUnidad[medida];
  const max = Math.max(1, ...data.map((d) => d[2]));
  const T = QUANTUM_TEXTOS.lectura.cohortes;
  // La escala de color va arriba, con palabras: el máximo con su unidad (angosto, solo el número; la unidad queda en la línea de lectura) y el cero.
  const textoMax = ancho > 0 && ancho < ANCHO_SANKEY_ANGOSTO ? formatoCifra(Math.round(max)) : `${formatoCifra(Math.round(max))} ${unidad}`;
  return {
    animation: false,
    grid: { left: 8, right: 16, top: 72, bottom: 44, containLabel: true },
    tooltip: {
      formatter: (p: unknown) => {
        const [x, y, v] = (p as { data: number[] }).data;
        return `Cohorte ${filas[y]?.cohorte} · ${anios[x]}<br/>${formatoCifra(v)} ${unidad}`;
      },
    },
    xAxis: { type: "category", data: anios.map(String), splitArea: { show: false }, name: T.ejeX, nameLocation: "middle", nameGap: 30, nameTextStyle: { color: PALETA.muted } },
    yAxis: { type: "category", data: filas.map((f) => String(f.cohorte)), inverse: true, name: T.ejeY, nameLocation: "start", nameTextStyle: { color: PALETA.muted, align: "left" } },
    visualMap: {
      min: 0, max, calculable: false, orient: "horizontal", left: "center", top: 0, itemWidth: 14, itemHeight: Math.max(80, Math.min(160, (ancho > 0 ? ancho : ANCHO_POR_DEFECTO) - 190)),
      text: [textoMax, "0"], textStyle: { color: PALETA.muted, fontSize: 13 }, inRange: { color: [SUPERFICIE, PALETA.azul, PALETA.azulClaro] },
    },
    series: [{ type: "heatmap", data, label: { show: false }, emphasis: { itemStyle: { borderColor: PALETA.fg, borderWidth: 1 } } }],
  };
}

/** Color de cada pagador de ingreso (orden fijo del backend); el texto nunca usa estos colores. */
export const COLOR_PAGADOR: Record<string, string> = {
  gratuidad: PALETA.azul, cae: PALETA.azulClaro, fscu: PALETA.serie3, becas_externas: PALETA.tierraClara, otros_beneficios: PALETA.neutro, saldo: PALETA.tierra,
  // Lo que la UCN deja de percibir (se dibuja aparte, hacia abajo): tonos propios para no confundirse con los de ingreso.
  gratuidad_ucn: PALETA.adverso, rebaja_gratuidad: PALETA.tierraClara, becas_internas: PALETA.serie4, posicionamiento: PALETA.subtle, decil: PALETA.fg,
};

/** Nombre en español del pagador (el del texto de la interfaz; el del backend si apareciera uno nuevo). */
const nombrePagador = (p: { pagador: string; etiqueta: string }): string => (QUANTUM_TEXTOS.ingresos.pagadores as Record<string, string>)[p.pagador] ?? p.etiqueta;

/**
 * Ingreso por año apilado por quién paga (solo los pagadores de ingreso, en el orden servido), en millones de pesos, de la base o del escenario.
 * Lo que la UCN deja de percibir no se apila: va aparte, como texto.
 */
export function opcionIngresos(fin: ResultadoFinanzas, anios: readonly number[], vista: "base" | "escenario", ancho: number = ANCHO_POR_DEFECTO): Record<string, unknown> {
  const pagadores = fin.por_pagador.filter((p) => p.tipo === "ingreso");
  const totalBase = vista === "escenario" ? totalBaseVisible(fin, anios) : null;
  const nombreTotal = QUANTUM_TEXTOS.lectura.ingresos.totalBase;
  const leyenda: (string | { name: string; icon: string })[] = [...pagadores.map(nombrePagador), ...(totalBase?.difiere ? [{ name: nombreTotal, icon: "path://M0,0h4v2h-4zM6,0h4v2h-4zM12,0h4v2h-4z" }] : [])];
  const nombres = leyenda.map((l) => (typeof l === "string" ? l : l.name));
  return {
    animation: false,
    // Bajo la leyenda y bajo el nombre del eje («M$»), que ECharts pone sobre el área de dibujo.
    grid: { left: 8, right: 16, top: arribaLeyenda(nombres, ancho, { icono: 25, hueco: 10, extra: 24 }), bottom: 8, containLabel: true },
    legend: { top: 0, data: leyenda, textStyle: { color: PALETA.muted, fontSize: 13 } },
    tooltip: { trigger: "axis", valueFormatter: (v: unknown) => (v == null ? "—" : `${formatoCifra(Number(v))} M$`) },
    xAxis: { type: "category", data: anios.map(String), boundaryGap: false },
    yAxis: { type: "value", name: QUANTUM_TEXTOS.ingresos.unidad, nameTextStyle: { color: PALETA.muted, align: "left" }, axisLabel: { formatter: (v: number) => formatoCifra(v) }, splitLine: { lineStyle: { color: PALETA.linea } } },
    series: [
      ...pagadores.map((p) => ({
        name: nombrePagador(p), type: "line", stack: "ingreso", data: p[vista].map((v) => v / 1e6), showSymbol: false,
        lineStyle: { width: 1, color: COLOR_PAGADOR[p.pagador] ?? PALETA.neutro }, itemStyle: { color: COLOR_PAGADOR[p.pagador] ?? PALETA.neutro }, areaStyle: { color: COLOR_PAGADOR[p.pagador] ?? PALETA.neutro, opacity: 0.55 },
      })),
      // En la vista del escenario, el total de la base como línea aparte (sin apilar, sin suavizar: toca los datos) deja ver la diferencia sin cambiar de vista.
      ...(totalBase?.difiere ? [{
        name: nombreTotal, type: "line", smooth: false, data: totalBase.total, showSymbol: false, z: 5,
        lineStyle: { color: PALETA.fg, width: 2, type: "dashed" }, itemStyle: { color: PALETA.fg },
      }] : []),
    ],
  };
}

/** Lo que dibuja el gráfico apilado en un año: la suma de los pagadores de ingreso (en M$) y la parte del Estado (la gratuidad) en ella; `gratuidad` es `null` sin ese pagador. */
export function totalesPagadores(fin: Pick<ResultadoFinanzas, "por_pagador">, i: number, lado: "base" | "escenario"): { total: number; gratuidad: number | null } {
  const pagadores = fin.por_pagador.filter((p) => p.tipo === "ingreso");
  const gratuidad = pagadores.find((p) => p.pagador === "gratuidad");
  return { total: pagadores.reduce((s, p) => s + (p[lado][i] ?? 0) / 1e6, 0), gratuidad: gratuidad ? (gratuidad[lado][i] ?? 0) / 1e6 : null };
}

/** Total por año de la base (en M$) y si difiere del total del escenario a la vista del gráfico (0,5 % o más del mayor total en algún año): solo entonces se dibuja aparte. */
export function totalBaseVisible(fin: Pick<ResultadoFinanzas, "por_pagador">, anios: readonly number[]): { total: number[]; difiere: boolean } {
  const base = anios.map((_, i) => totalesPagadores(fin, i, "base").total);
  const esc = anios.map((_, i) => totalesPagadores(fin, i, "escenario").total);
  const maximo = Math.max(0, ...base, ...esc);
  return { total: base, difiere: maximo > 0 && base.some((b, i) => Math.abs(b - esc[i]) >= maximo * 0.005) };
}

/**
 * Resultado de toda la UCN por año (D151), en millones de pesos: los años de la planilla como histórico sólido, la base punteada, el escenario sólido con su
 * rango según la matrícula (dos áreas apiladas: piso + ancho, como la matrícula) y una línea marcada en cero, que separa superávit de déficit. El eje incluye el
 * cero aunque todos los valores sean positivos, para que el signo se lea sin cuentas. Datos de `ref` (un año de referencia), alineados con `anios`.
 */
export function opcionSalud(historia: readonly FilaHistoriaSalud[], ref: ReferenciaSalud, anios: readonly number[], ancho: number = ANCHO_POR_DEFECTO): Record<string, unknown> {
  const T = QUANTUM_TEXTOS.salud.grafico;
  const eje = unir(historia.map((h) => h.anio), anios);
  const nulos = (): (number | null)[] => eje.map(() => null);
  const proyectada = (v: readonly number[]): (number | null)[] => {
    const d = nulos();
    anios.forEach((a, i) => { if (v[i] !== undefined) d[eje.indexOf(a)] = v[i] / 1e6; });
    return d;
  };
  const dPlanilla = nulos();
  for (const h of historia) dPlanilla[eje.indexOf(h.anio)] = (h.ingresos - h.costos) / 1e6;
  const sinSimbolo = { showSymbol: false, silent: true, tooltip: { show: false } };
  const LINEA = "path://M0,0h16v2h-16z";
  const PUNTEADA = "path://M0,0h4v2h-4zM6,0h4v2h-4zM12,0h4v2h-4z";
  const piso = proyectada(ref.escenario.resultado_p5);
  const anchoBanda = proyectada(ref.escenario.resultado_p95.map((v, i) => v - ref.escenario.resultado_p5[i]));
  const leyenda = [{ name: T.planilla, icon: LINEA }, { name: T.base, icon: PUNTEADA }, { name: T.escenario, icon: LINEA }, { name: T.banda, icon: "roundRect" }];
  return {
    animation: false,
    grid: { left: 8, right: 16, top: arribaLeyenda(leyenda.map((l) => l.name), ancho), bottom: 8, containLabel: true },
    legend: { top: 0, data: leyenda, ...LEYENDA, textStyle: { color: PALETA.muted, fontSize: 13 } },
    tooltip: { trigger: "axis", valueFormatter: (v: unknown) => (v == null ? "—" : `${formatoCifra(Math.round(Number(v)))} M$`) },
    xAxis: { type: "category", data: eje.map(String), boundaryGap: false },
    yAxis: { type: "value", axisLabel: { formatter: (v: number) => formatoCifra(v) }, splitLine: { lineStyle: { color: PALETA.linea } } },
    series: [
      // «all»: el rango puede partir bajo cero y ECharts, por omisión, solo apila valores del mismo signo (la banda quedaría sobre el cero).
      { name: `${T.banda} (suelo)`, type: "line", stack: "banda", stackStrategy: "all", data: piso, lineStyle: { opacity: 0 }, areaStyle: { opacity: 0 }, ...sinSimbolo },
      { name: T.banda, type: "line", stack: "banda", stackStrategy: "all", data: anchoBanda, lineStyle: { opacity: 0 }, itemStyle: { color: PALETA.azul, opacity: 0.4 }, areaStyle: { color: PALETA.azul, opacity: 0.22 }, ...sinSimbolo },
      { name: T.planilla, type: "line", data: dPlanilla, itemStyle: { color: PALETA.fg }, lineStyle: { color: PALETA.fg, width: 2.5, type: "solid" }, symbolSize: 6, z: 3 },
      { name: T.base, type: "line", data: proyectada(ref.base.resultado), itemStyle: { color: PALETA.neutro }, lineStyle: { color: PALETA.neutro, width: 2, type: "dashed" }, showSymbol: false, z: 2 },
      {
        name: T.escenario, type: "line", data: proyectada(ref.escenario.resultado), itemStyle: { color: PALETA.azul }, lineStyle: { color: PALETA.azul, width: 2.5, type: "solid" }, symbolSize: 6, z: 4,
        markLine: { silent: true, symbol: "none", label: { show: true, formatter: T.cero, color: PALETA.muted, position: "insideEndTop" }, lineStyle: { color: PALETA.tierraClara, width: 1.5, type: "solid" }, data: [{ yAxis: 0 }] },
      },
    ],
  };
}

/**
 * «Ingresos y costos por año» (D155): dos líneas, ingresos y costos de toda la UCN en M$, con los años de la planilla y los proyectados en un solo eje. Los años de la
 * planilla y los del escenario son series distintas del mismo color (no se unen: son cifras contables y una estimación). La base va punteada, más fina y del mismo
 * tono, solo si difiere del escenario en algún año. Sin suavizar: cada línea toca los datos. La distancia entre las dos líneas es el resultado.
 */
export function opcionIngresosCostos(historia: readonly FilaHistoriaSalud[], ref: ReferenciaSalud, anios: readonly number[], ancho: number = ANCHO_POR_DEFECTO): Record<string, unknown> {
  const T = QUANTUM_TEXTOS.salud.grafico.ingresosCostos;
  const eje = unir(historia.map((h) => h.anio), anios);
  const nulos = (): (number | null)[] => eje.map(() => null);
  const proyectada = (v: readonly number[]): (number | null)[] => {
    const d = nulos();
    anios.forEach((a, i) => { if (v[i] !== undefined) d[eje.indexOf(a)] = v[i] / 1e6; });
    return d;
  };
  const planilla = (f: (h: FilaHistoriaSalud) => number): (number | null)[] => {
    const d = nulos();
    for (const h of historia) d[eje.indexOf(h.anio)] = f(h) / 1e6;
    return d;
  };
  const conBase = hayDiferenciaIngresosCostos(ref, anios);
  const LINEA = "path://M0,0h16v2h-16z";
  const PUNTEADA = "path://M0,0h4v2h-4zM6,0h4v2h-4zM12,0h4v2h-4z";
  const medidas = [
    { nombre: T.ingresos, color: PALETA.azul, hoja: planilla((h) => h.ingresos), base: proyectada(ref.base.ingresos), esc: proyectada(ref.escenario.ingresos) },
    { nombre: T.costos, color: PALETA.tierra, hoja: planilla((h) => h.costos), base: proyectada(ref.base.costos), esc: proyectada(ref.escenario.costos) },
  ];
  const leyenda = [
    ...medidas.map((m) => ({ name: m.nombre, icon: LINEA, itemStyle: { color: m.color } })),
    ...(conBase ? [{ name: T.base, icon: PUNTEADA, itemStyle: { color: PALETA.neutro } }] : []),
  ];
  const mm = (v: number | null): string => (v === null ? "—" : `${formatoCifra(Math.round(v))} M$`);
  const [ingresos, costos] = [medidas[0], medidas[1]];
  // Tooltip por año: ingresos, costos y resultado (ingresos − costos); la base solo si ese año difiere de ella.
  const tooltip = (p: { dataIndex: number } | { dataIndex: number }[]): string => {
    const k = (Array.isArray(p) ? p[0] : p).dataIndex;
    const valor = (m: typeof ingresos): number | null => m.hoja[k] ?? m.esc[k];
    const [vi, vc] = [valor(ingresos), valor(costos)];
    const linea = (nombre: string, m: typeof ingresos): string => {
      const v = valor(m);
      const b = m.base[k];
      return `${nombre}: ${mm(v)}${conBase && b !== null && v !== null && Math.round(b * 10) !== Math.round(v * 10) ? ` (${T.baseDe.replace("{x}", formatoCifra(Math.round(b)))})` : ""}`;
    };
    const resultado = vi !== null && vc !== null ? `<br/>${T.resultado}: ${mm(vi - vc)}` : "";
    return `${eje[k]}<br/>${linea(T.ingresos, ingresos)}<br/>${linea(T.costos, costos)}${resultado}`;
  };
  const serie = (nombre: string, data: (number | null)[], color: string, extra: Record<string, unknown>) => ({ name: nombre, type: "line", smooth: false, data, itemStyle: { color }, ...extra });
  return {
    animation: false,
    grid: { left: 8, right: 16, top: arribaLeyenda(leyenda.map((l) => l.name), ancho), bottom: 8, containLabel: true },
    legend: { top: 0, data: leyenda, ...LEYENDA, textStyle: { color: PALETA.muted, fontSize: 13 } },
    tooltip: { trigger: "axis", formatter: tooltip },
    xAxis: { type: "category", data: eje.map(String), boundaryGap: false },
    yAxis: { type: "value", scale: true, axisLabel: { formatter: (v: number) => formatoCifra(v) }, splitLine: { lineStyle: { color: PALETA.linea } } },
    series: [
      ...(conBase ? medidas.map((m) => serie(T.base, m.base, m.color, { lineStyle: { color: m.color, width: 1.5, type: "dashed" }, showSymbol: false, z: 2 })) : []),
      ...medidas.flatMap((m) => [
        serie(m.nombre, m.hoja, m.color, { lineStyle: { color: m.color, width: 2.5, type: "solid" }, symbolSize: 6, z: 3 }),
        serie(m.nombre, m.esc, m.color, { lineStyle: { color: m.color, width: 2.5, type: "solid" }, symbolSize: 6, z: 4 }),
      ]),
    ],
  };
}

// ---- «Finanzas» (D152): cascada del ingreso por arancel al resultado de la UCN ----
/** Cada paso como tramo `desde`–`hasta` en M$: los totales y subtotales parten del cero; los que suman o restan, del nivel corriente. */
export function barrasCadena(pasos: readonly PasoCadena[], lado: "base" | "escenario"): { desde: number; hasta: number }[] {
  let nivel = 0;
  return pasos.map((p) => {
    const v = p[lado] / 1e6;
    if (p.tipo !== "cambio") { nivel = v; return { desde: 0, hasta: v }; }
    const desde = nivel;
    nivel += v;
    return { desde, hasta: nivel };
  });
}

type Tramo = [number, number];
/**
 * El cambio de un paso contra su propia barra de base (D156), en M$: la barra va de `desde` a `hasta` y con el escenario llegaría a `nuevo`. Lo que queda más allá de
 * la barra se agrega; lo que queda dentro de ella se quita. Si el paso cambia de signo, se quita la barra completa y se agrega al otro lado.
 */
export function tramosCambio(desde: number, hasta: number, nuevo: number): { agrega: Tramo | null; quita: Tramo | null } {
  const sentido = Math.sign(hasta - desde) || Math.sign(nuevo - hasta);
  if ((nuevo - hasta) * sentido >= 0) return { agrega: [hasta, nuevo], quita: null };
  if ((nuevo - desde) * sentido >= 0) return { agrega: null, quita: [hasta, nuevo] };
  return { agrega: [desde, nuevo], quita: [hasta, desde] };
}

/** Hay algo que distinguir entre la base y el escenario: en algún paso difieren a más de una decimal de M$. */
export const hayCambioCadena = (c: Cadena): boolean => !c.pasos.every((p) => igualEnMillones(p.base, p.escenario));

export interface TramoCadena {
  /** La barra de la base, en M$. */
  base: Tramo;
  agrega: Tramo | null; quita: Tramo | null;
  /** El cambio sube el resultado de la UCN (más ingreso o menos costo). */
  mejora: boolean;
  /** Los montos que van junto a la barra; `cambio` es `null` si el paso no cambia. */
  rotulo: { base: string; cambio: string | null; escenario: string };
}

/** Cada paso con su barra de base, lo que el escenario agrega o quita y sus tres montos. El cambio se redondea para que la suma cierre; si no llega a 1 M$, con una decimal. */
export function tramosCadena(c: Cadena): TramoCadena[] {
  const barras = barrasCadena(c.pasos, "base");
  return c.pasos.map((p, i) => {
    const { desde, hasta } = barras[i];
    const igual = igualEnMillones(p.base, p.escenario);
    const entero = Math.round(p.escenario / 1e6) - Math.round(p.base / 1e6);
    const cambio = igual ? null : entero === 0 ? diferenciaMillones(p.base, p.escenario) : montoFirmado(entero * 1e6);
    return {
      base: [desde, hasta], mejora: p.escenario > p.base,
      ...(igual ? { agrega: null, quita: null } : tramosCambio(desde, hasta, hasta + (p.escenario - p.base) / 1e6)),
      rotulo: { base: montoPaso(p, p.base), cambio, escenario: montoPaso(p, p.escenario) },
    };
  });
}

/** Bajo este ancho (px) la suma no cabe en una línea: va el monto del escenario y, debajo, el cambio. */
const ANCHO_SUMA = 560;
const enDosLineas = (ancho: number): boolean => ancho > 0 && ancho < ANCHO_SUMA;
/** Alto del gráfico en px: una fila por paso (más alta si los montos van en dos líneas) más la leyenda. */
export const altoCadena = (pasos: number, conCambio: boolean, ancho: number = ANCHO_POR_DEFECTO): number =>
  (conCambio ? arribaLeyenda(LEYENDA_CADENA(true), ancho, { icono: 14 }) : 40) + 8 + pasos * (conCambio && enDosLineas(ancho) ? 46 : 38);
const LEYENDA_CADENA = (conCambio: boolean): string[] => {
  const T = QUANTUM_TEXTOS.finanzas.cadena;
  return conCambio ? [T.base, T.mejora, T.empeora] : [T.igual];
};

interface ApiDibujo { coord: (v: number[]) => number[]; size: (v: number[]) => number[] }
const GROSOR_CADENA = 22;
/** El texto que dibuja una serie `custom` no hereda la letra del tema: se repite aquí. */
const LETRA = { fontFamily: "Public Sans, system-ui, sans-serif", fontSize: 13, lineHeight: 17 } as const;

/**
 * Cascada horizontal (D156): los pasos en el eje vertical, de arriba abajo, y los M$ en el horizontal. Una sola barra por paso, la de la base en gris; el escenario no
 * lleva barra propia: solo se dibuja, pegado a la base, lo que cambia. Azul si mejora el resultado de la UCN y naranja si lo empeora; lleno si se agrega a la barra y con
 * borde punteado si es una parte de la base que se pierde. Junto a cada barra va la suma «base, cambio = escenario» (en pantallas angostas, el escenario y el cambio en
 * dos líneas). Sin cambios, solo la base. Son series `custom` porque el cambio se encima a la barra y puede cruzar el cero, algo que las barras apiladas no dibujan.
 */
export function opcionCadena(c: Cadena, ancho: number = ANCHO_POR_DEFECTO): Record<string, unknown> {
  const T = QUANTUM_TEXTOS.finanzas.cadena;
  const hayCambio = hayCambioCadena(c);
  const tramos = tramosCadena(c);
  const corto = enDosLineas(ancho);
  const nombres = LEYENDA_CADENA(hayCambio);
  const rect = (api: ApiDibujo, i: number, [a, b]: readonly [number, number], estilo: Record<string, unknown>, minimo = 0) => {
    const [xa, y] = api.coord([a, i]);
    const [xb] = api.coord([b, i]);
    const largo = Math.max(Math.abs(xb - xa), minimo);
    return { type: "rect", shape: { x: xb >= xa ? xa : xa - largo, y: y - GROSOR_CADENA / 2, width: largo, height: GROSOR_CADENA }, style: estilo };
  };
  const rotulo = (api: ApiDibujo, i: number) => {
    const t = tramos[i];
    const [, y] = api.coord([0, i]);
    const x = Math.max(...[...t.base, ...(t.agrega ?? []), ...(t.quita ?? [])].map((v) => api.coord([v, i])[0])) + 8;
    const { base, cambio, escenario } = t.rotulo;
    const text = cambio === null ? `{n|${base}}` : corto ? `{n|${escenario}}\n{m|${cambio}}` : `{m|${base}}  {n|${cambio}}  {m|=}  {n|${escenario}}`;
    return { type: "text", style: { x, y, text, verticalAlign: "middle", rich: { n: { ...LETRA, fill: PALETA.fg, fontWeight: 600 }, m: { ...LETRA, fill: PALETA.muted } } } };
  };
  const comun = { type: "custom", encode: { x: [1, 2], y: 0 }, clip: false };
  const cambios = (mejora: boolean) => tramos.flatMap((t, i) => (t.mejora !== mejora ? [] : [
    ...(t.quita ? [[i, ...t.quita, 1]] : []), ...(t.agrega ? [[i, ...t.agrega, 0]] : []),
  ]));
  const serieCambio = (name: string, mejora: boolean, color: string) => {
    const data = cambios(mejora);
    return {
      ...comun, name, data, itemStyle: { color }, z: 3,
      renderItem: (p: { dataIndex: number }, api: ApiDibujo) => {
        const [i, a, b, quita] = data[p.dataIndex];
        return rect(api, i, [a, b], quita ? { fill: SUPERFICIE, stroke: color, lineWidth: 1.5, lineDash: [4, 3] } : { fill: color }, 2);
      },
    };
  };
  const extremos = tramos.flatMap((t) => [...t.base, ...(t.agrega ?? []), ...(t.quita ?? [])]);
  const fuerte = c.pasos.map((p) => p.tipo !== "cambio");
  return {
    animation: false,
    // El margen derecho es el lugar de los montos de la barra más larga.
    grid: { left: 8, right: hayCambio && !corto ? 200 : 64, top: hayCambio ? arribaLeyenda(nombres, ancho, { icono: 14 }) : 40, bottom: 8, containLabel: true },
    legend: { top: 0, data: nombres, itemWidth: 14, itemHeight: 12, itemGap: 14, selectedMode: false, textStyle: { color: PALETA.muted, fontSize: 13 } },
    tooltip: {
      trigger: "axis", axisPointer: { type: "shadow", animation: false }, transitionDuration: 0, confine: true,
      formatter: (params: unknown) => {
        // El paso sale del dato (no de su posición en la serie: las del cambio solo traen los pasos que cambian).
        const p = c.pasos[(params as { value: number[] }[])[0]?.value[0] ?? 0];
        if (!p) return "";
        const X = T.tooltip;
        const lineas = [`<strong>${nombrePaso(p.id)}</strong>`, `${hayCambio ? X.base : T.igual}: ${montoPaso(p, p.base)} M$`];
        if (hayCambio) lineas.push(`${X.diferencia}: ${diferenciaMillones(p.base, p.escenario)} M$`, `${X.escenario}: ${montoPaso(p, p.escenario)} M$`);
        return lineas.join("<br/>");
      },
    },
    // Sin rótulos de eje: cada barra lleva sus montos y en pantallas angostas se pisarían.
    xAxis: { type: "value", min: Math.min(0, ...extremos), max: Math.max(0, ...extremos), axisLabel: { show: false }, axisTick: { show: false }, splitLine: { show: false } },
    yAxis: {
      type: "category", inverse: true, data: c.pasos.map((p) => nombreCortoPaso(p.id)), axisTick: { show: false }, axisLine: { show: false, onZero: false },
      axisLabel: {
        interval: 0, width: 112, overflow: "break", lineHeight: 16, fontSize: 13, color: PALETA.muted,
        formatter: (v: string, i: number) => (fuerte[i] ? `{t|${v}}` : v), rich: { t: { fontWeight: 700, color: PALETA.fg, fontSize: 13, lineHeight: 16 } },
      },
    },
    series: [
      {
        ...comun, name: nombres[0], data: tramos.map((t, i) => [i, ...t.base]), itemStyle: { color: PALETA.neutro }, z: 2,
        renderItem: (p: { dataIndex: number }, api: ApiDibujo) => ({ type: "group", children: [rect(api, p.dataIndex, tramos[p.dataIndex].base, { fill: PALETA.neutro }, 2), rotulo(api, p.dataIndex)] }),
        markLine: { silent: true, symbol: "none", label: { show: false }, lineStyle: { color: PALETA.tierraClara, width: 1.5, type: "solid" }, data: [{ xAxis: 0 }] },
      },
      ...(hayCambio ? [serieCambio(T.mejora, true, PALETA.azul), serieCambio(T.empeora, false, PALETA.adverso)] : []),
    ],
  };
}

// ---- «Qué cambia con el escenario» (D153): la diferencia con la base, no los montos completos ----
/** Color de cada paso de la cadena en el cambio por año: sigue al paso (nunca a su posición) y el texto nunca depende solo de él (leyenda, información emergente y tabla). */
export const COLOR_PASO: Record<string, string> = {
  ingreso: PALETA.azul, costo: PALETA.tierra, costoSin: PALETA.tierra, investigacion: PALETA.azulClaro, ajuste: PALETA.neutro, afd: PALETA.tierraClara, fbd: PALETA.serie3,
  postgrado: PALETA.serie4, centrales: PALETA.adverso,
};

/**
 * Cambio por año frente a la base, en M$: una barra apilada por paso (lo que suma, hacia arriba; lo que resta, hacia abajo), con el cambio neto del resultado de la
 * UCN como línea con marcadores, la línea del cero a la vista y el año elegido con el punto más grande (el eje puede ocultar años en 390 px). El color sigue al paso. La información emergente lista cada paso con su
 * signo y el cambio neto del año.
 */
export function opcionVariacion(v: Variacion, anioElegido: number, ancho: number = ANCHO_POR_DEFECTO): Record<string, unknown> {
  const T = QUANTUM_TEXTOS.finanzas.variacion.anual;
  const color = (id: string): string => COLOR_PASO[id] ?? PALETA.neutro;
  const elegido = v.anios.indexOf(anioElegido);
  const nombres = v.series.map((s) => nombreCortoPaso(s.id));
  const leyenda = [...nombres.map((name, k) => ({ name, icon: "roundRect", itemStyle: { color: color(v.series[k].id) } })), { name: T.neto, icon: "circle", itemStyle: { color: PALETA.fg } }];
  return {
    animation: false,
    // Las filas de la leyenda salen de sus nombres y del ancho: en escritorio caben pocas filas y en 390 px más, sin dejar espacio vacío.
    grid: { left: 8, right: 16, top: arribaLeyenda(leyenda.map((l) => l.name), ancho, { icono: 14, extra: 24 }),   // extra: el nombre del eje («M$»)
    bottom: 8, containLabel: true },
    legend: { top: 0, data: leyenda, itemWidth: 14, itemHeight: 12, itemGap: 14, textStyle: { color: PALETA.muted, fontSize: 13 } },
    tooltip: {
      trigger: "axis", axisPointer: { type: "shadow" }, confine: true,
      formatter: (params: unknown) => {
        const i = (params as { dataIndex: number }[])[0]?.dataIndex ?? 0;
        if (v.anios[i] === undefined) return "";
        const punto = (c: string): string => `<span style="display:inline-block;width:10px;height:10px;border-radius:2px;margin-right:6px;background:${c}"></span>`;
        const lineas = v.series.map((s, k) => `${punto(color(s.id))}${nombres[k]}: ${montoVariacion(s.valores[i])} M$`);
        return [`<strong>${v.anios[i]}</strong>`, ...lineas, `<strong>${punto(PALETA.fg)}${T.neto}: ${montoVariacion(v.neto[i])} M$</strong>`].join("<br/>");
      },
    },
    xAxis: { type: "category", data: v.anios.map(String), axisTick: { show: false }, axisLine: { onZero: false } },
    yAxis: { type: "value", name: "M$", nameTextStyle: { color: PALETA.muted, align: "left" }, axisLabel: { formatter: (x: number) => formatoCifra(x) }, splitLine: { lineStyle: { color: PALETA.linea } } },
    series: [
      ...v.series.map((s, k) => ({
        name: nombres[k], type: "bar", stack: "variacion", barMaxWidth: 22, data: s.valores.map((x) => x / 1e6), itemStyle: { color: color(s.id), borderRadius: 2 }, emphasis: { disabled: true },
      })),
      {
        name: T.neto, type: "line", smooth: false, data: v.neto.map((x) => x / 1e6), z: 5, symbol: "circle", symbolSize: (_: unknown, p: { dataIndex: number }) => (p.dataIndex === elegido ? 14 : 8), lineStyle: { color: PALETA.fg, width: 2.5 }, itemStyle: { color: PALETA.fg, borderColor: SUPERFICIE, borderWidth: 1.5 },
        markLine: { silent: true, symbol: "none", label: { show: false }, lineStyle: { color: PALETA.tierraClara, width: 1.5, type: "solid" }, data: [{ yAxis: 0 }] },
      },
    ],
  };
}

/** Las variables van más tenues que el total. */
const OPACIDAD_PASO = 0.55;
/** Alto del gráfico de «Qué variable mueve el resultado» en px: una fila por variable, más la combinación y el total. */
export const altoAportes = (filas: number): number => 24 + filas * 44;
/** El mismo alto, sin quedar más bajo que el gráfico de «Cambio por año» que va a su lado (D155); en una pantalla angosta van apilados y basta el suyo. */
export const altoAportesPar = (filas: number, ancho: number): number => Math.max(altoAportes(filas), ancho >= 400 ? 310 : 0);

/**
 * Barras horizontales con el efecto de cada variable sobre el resultado de la UCN en un año, más «Efecto de combinarlas» (si se ve) y el total. Lo que suma va en
 * azul y lo que resta en naranja, como en la cascada; el total, con color pleno. El monto firmado va siempre a la derecha (en una barra
 * negativa, junto al cero): a la izquierda chocaría con los nombres en 390 px.
 */
export function opcionAportes(a: AportesResultado): Record<string, unknown> {
  const T = QUANTUM_TEXTOS.finanzas.variacion.aportes;
  const filas = [
    ...a.variables.map((x) => ({ nombre: x.nombre, valor: x.valor, total: false })),
    ...(a.combinacion === null ? [] : [{ nombre: T.combinar, valor: a.combinacion, total: false }]),
    { nombre: T.total, valor: a.total, total: true },
  ];
  const valores = filas.map((f) => f.valor / 1e6);
  const bajo = Math.min(0, ...valores);
  const alto = Math.max(0, ...valores);
  return {
    animation: false,
    // El margen derecho es fijo, en px, para que quepa el monto de la barra más larga.
    grid: { left: 8, right: 64, top: 8, bottom: 8, containLabel: true },
    tooltip: {
      trigger: "item", confine: true,
      formatter: (p: unknown) => {
        const f = filas[(p as { dataIndex: number }).dataIndex];
        return f ? `<strong>${f.nombre}</strong><br/>${montoVariacion(f.valor)} M$` : "";
      },
    },
    xAxis: { type: "value", min: bajo, max: alto, axisLabel: { show: false }, axisTick: { show: false }, splitLine: { show: false } },
    yAxis: {
      type: "category", inverse: true, data: filas.map((f) => f.nombre), axisTick: { show: false }, axisLine: { show: false, onZero: false },
      axisLabel: {
        interval: 0, width: 112, overflow: "break", lineHeight: 16, fontSize: 13, color: PALETA.muted,
        formatter: (v: string, i: number) => (filas[i]?.total ? `{t|${v}}` : v), rich: { t: { fontWeight: 700, color: PALETA.fg, fontSize: 13, lineHeight: 16 } },
      },
    },
    series: [{
      type: "bar", barCategoryGap: "38%", barMaxWidth: 36, emphasis: { disabled: true },
      markLine: { silent: true, symbol: "none", label: { show: false }, lineStyle: { color: PALETA.tierraClara, width: 1.5, type: "solid" }, data: [{ xAxis: 0 }] },
      data: filas.map((f, k) => ({
        value: valores[k],
        itemStyle: { color: f.valor < 0 ? PALETA.adverso : PALETA.azul, opacity: f.total ? 1 : OPACIDAD_PASO },
        label: { show: true, position: "right", formatter: montoVariacion(f.valor), color: PALETA.fg, fontSize: 13 },
      })),
    }],
  };
}
