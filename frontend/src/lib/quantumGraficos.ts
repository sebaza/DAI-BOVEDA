// Opciones de ECharts de DAI Quantum (funciones puras: datos -> opción). Sin DOM; los datos ya vienen calculados por el backend.
import type { FilaCohorte, FilaHistoriaSalud, Flujo, MedidaCohorte, PuntoHistorico, PuntoOficial, ReferenciaCrecimiento, ReferenciaSalud, ResultadoFinanzas, Serie } from "./quantum";
import { QUANTUM_TEXTOS } from "./quantumTextos";
import { formatoCifra } from "./quantum";
import { PALETA, SUPERFICIE } from "./paleta";
import { diferenciaMillones, igualEnMillones, montoPaso, nombreCortoPaso, nombrePaso, type Cadena, type PasoCadena } from "./quantumCadena";

const unir = (a: readonly number[], b: readonly number[]): number[] => [...new Set([...a, ...b])].sort((x, y) => x - y);

/**
 * Matrícula activa: histórico sólido, línea base punteada, escenario con su banda 5–95 % (dos áreas apiladas: piso invisible + ancho) y la cifra
 * oficial (SIES) como puntos sueltos en los años en que existe (otra definición: no se une con la proyección). Con `referencia` (D149) suma una línea
 * punteada fina: la base con el ingreso creciendo; arranca en el primer año proyectado para no repetir el punto del año de corte, que es el de la base.
 */
export function opcionMatricula(historico: readonly PuntoHistorico[], base: Serie, esc: Serie, anios: readonly number[], oficial: readonly PuntoOficial[] = [], referencia: ReferenciaCrecimiento | null = null): Record<string, unknown> {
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
  const conReferencia = referencia != null && referencia.matricula_activa.length === anios.length;
  const dReferencia = nulos();
  if (conReferencia) anios.forEach((a, i) => { if (i > 0) dReferencia[eje.indexOf(a)] = referencia.matricula_activa[i]; });
  const piso = proyectada(esc.matricula_activa, (b) => b.p5);
  const ancho = proyectada(esc.matricula_activa, (b) => b.p95 - b.p5);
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
    { name: "Banda 5–95 %", icon: "roundRect" },
  ];
  return {
    animation: false,
    grid: { left: 8, right: 16, top: 60, bottom: 8, containLabel: true },   // room for a legend that wraps to two rows
    legend: { top: 0, data: leyenda, itemWidth: 22, itemHeight: 12, itemGap: 16, textStyle: { color: PALETA.muted, fontSize: 13 } },
    tooltip: { trigger: "axis", valueFormatter: (v: unknown) => (v == null ? "—" : formatoCifra(Number(v))) },
    xAxis: { type: "category", data: eje.map(String), boundaryGap: false },
    yAxis: { type: "value", scale: true, axisLabel: { formatter: (v: number) => formatoCifra(v) }, splitLine: { lineStyle: { color: PALETA.linea } } },
    series: [
      { name: "Banda 5–95 % (suelo)", type: "line", stack: "banda", data: piso, lineStyle: { opacity: 0 }, areaStyle: { opacity: 0 }, ...sinSimbolo },
      { name: "Banda 5–95 %", type: "line", stack: "banda", data: ancho, lineStyle: { opacity: 0 }, itemStyle: { color: PALETA.azul, opacity: 0.4 }, areaStyle: { color: PALETA.azul, opacity: 0.22 }, ...sinSimbolo },
      { name: "Histórico", type: "line", data: dHistorico, itemStyle: { color: PALETA.fg }, lineStyle: { color: PALETA.fg, width: 2.5, type: "solid" }, symbolSize: 6, z: 3 },
      ...(oficial.length > 0 ? [{ name: nombreOficial, type: "scatter", data: dOficial, symbol: "diamond", symbolSize: 10, itemStyle: { color: PALETA.serie3 }, z: 5 }] : []),
      { name: nombreBase, type: "line", data: proyectada(base.matricula_activa, (b) => b.esperado), itemStyle: { color: PALETA.neutro }, lineStyle: { color: PALETA.neutro, width: 2, type: "dashed" }, showSymbol: false, z: 2 },
      ...(conReferencia ? [{ name: nombreReferencia, type: "line", data: dReferencia, itemStyle: { color: PALETA.tierraClara }, lineStyle: { color: PALETA.tierraClara, width: 2, type: "dotted" }, showSymbol: false, z: 2 }] : []),
      { name: "Escenario", type: "line", data: proyectada(esc.matricula_activa, (b) => b.esperado), itemStyle: { color: PALETA.azul }, lineStyle: { color: PALETA.azul, width: 2.5, type: "solid" }, symbolSize: 6, z: 4 },
    ],
  };
}

/** Nodes in their fixed drawing order: continuing students on top, then the exits from largest to smallest on average. */
export const NODOS_SANKEY = {
  previo: "Vienen del año anterior",
  ingresos: "Ingresos",
  traslados: "Traslados entrantes",
  matricula: "Personas que pasan en el año",
  siguen: "Siguen estudiando",
  egresos: "Egresos",
  dejo_ucn: "Dejó la UCN",
  eliminacion: "Eliminación",
  cambio_programa: "Cambio de programa",
} as const;

/**
 * Sankey de un año proyectado con un nodo central «Personas que pasan en el año» (no es la matrícula activa, que se mide después de las salidas del primer semestre): quienes vienen del año anterior + ingresos + traslados entrantes entran
 * al nodo y egresos, cambio de programa, eliminación, dejó la UCN y quienes siguen salen de él. Cada vínculo es un valor servido por el backend
 * (que cuadra: previo + entradas − salidas = siguen); no se reparte ni se inventa ningún flujo entre pares.
 */
export function opcionSankey(flujo: Flujo): Record<string, unknown> {
  const color = { previo: PALETA.azul, ingresos: PALETA.azulClaro, traslados: PALETA.serie3, matricula: PALETA.azul, egresos: PALETA.serie3, cambio_programa: PALETA.neutro, eliminacion: PALETA.adverso, dejo_ucn: PALETA.tierraClara, siguen: PALETA.azul };
  const profundidad: Record<keyof typeof NODOS_SANKEY, number> = { previo: 0, ingresos: 0, traslados: 0, matricula: 1, egresos: 2, cambio_programa: 2, eliminacion: 2, dejo_ucn: 2, siguen: 2 };
  const claves = Object.keys(NODOS_SANKEY) as (keyof typeof NODOS_SANKEY)[];
  const entradas: [keyof typeof NODOS_SANKEY, number][] = [["previo", flujo.previo], ["ingresos", flujo.ingresos], ["traslados", flujo.traslados_entrantes]];
  const salidas: [keyof typeof NODOS_SANKEY, number][] = [["siguen", flujo.siguen], ["egresos", flujo.egresos], ["dejo_ucn", flujo.dejo_ucn], ["eliminacion", flujo.eliminacion], ["cambio_programa", flujo.cambio_programa]];
  const total = entradas.reduce((s, [, v]) => s + v, 0);
  const valorDe: Record<keyof typeof NODOS_SANKEY, number> = { ...Object.fromEntries([...entradas, ...salidas]), matricula: total } as Record<keyof typeof NODOS_SANKEY, number>;
  const nodos = claves.map((k) => ({
    name: k, depth: profundidad[k], label: { formatter: `${NODOS_SANKEY[k]} · ${valorDe[k] > 0 && valorDe[k] < 0.5 ? "<1" : formatoCifra(Math.round(valorDe[k]))}` }, itemStyle: { color: color[k], borderColor: "rgba(0,0,0,0.35)" },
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
      type: "sankey", data: nodos, links, layoutIterations: 0, left: 8, right: 210, top: 8, bottom: 8, nodeGap: 18, nodeWidth: 14, draggable: false, emphasis: { focus: "adjacency" },
      label: { color: PALETA.fg, fontSize: 13 }, lineStyle: { curveness: 0.5 },
    }],
  };
}

/**
 * Mapa de calor de cohortes (filas) por año (columnas) de la medida elegida: activos, egresados o titulados. Las celdas sin dato (`null`, antes de
 * que ingrese la cohorte, o titulados no medibles) no se dibujan: nunca valen 0.
 */
export function opcionCohortes(filas: readonly FilaCohorte[], anios: readonly number[], medida: MedidaCohorte = "activos"): Record<string, unknown> {
  const data: number[][] = [];
  filas.forEach((f, y) => (f[medida] ?? []).forEach((v, x) => { if (v !== null) data.push([x, y, v]); }));
  const unidad = QUANTUM_TEXTOS.flujos.cohortesUnidad[medida];
  const max = Math.max(1, ...data.map((d) => d[2]));
  return {
    animation: false,
    grid: { left: 8, right: 16, top: 8, bottom: 56, containLabel: true },
    tooltip: {
      formatter: (p: unknown) => {
        const [x, y, v] = (p as { data: number[] }).data;
        return `Cohorte ${filas[y]?.cohorte} · ${anios[x]}<br/>${formatoCifra(v)} ${unidad}`;
      },
    },
    xAxis: { type: "category", data: anios.map(String), splitArea: { show: false } },
    yAxis: { type: "category", data: filas.map((f) => String(f.cohorte)), inverse: true },
    visualMap: { min: 0, max, calculable: false, orient: "horizontal", left: "center", bottom: 0, textStyle: { color: PALETA.muted }, inRange: { color: [SUPERFICIE, PALETA.azul, PALETA.azulClaro] } },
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
export function opcionIngresos(fin: ResultadoFinanzas, anios: readonly number[], vista: "base" | "escenario"): Record<string, unknown> {
  const pagadores = fin.por_pagador.filter((p) => p.tipo === "ingreso");
  return {
    animation: false,
    grid: { left: 8, right: 16, top: 84, bottom: 8, containLabel: true },
    legend: { top: 0, data: pagadores.map(nombrePagador), textStyle: { color: PALETA.muted, fontSize: 13 } },
    tooltip: { trigger: "axis", valueFormatter: (v: unknown) => (v == null ? "—" : `${formatoCifra(Number(v))} M$`) },
    xAxis: { type: "category", data: anios.map(String), boundaryGap: false },
    yAxis: { type: "value", name: QUANTUM_TEXTOS.ingresos.unidad, nameTextStyle: { color: PALETA.muted, align: "left" }, axisLabel: { formatter: (v: number) => formatoCifra(v) }, splitLine: { lineStyle: { color: PALETA.linea } } },
    series: pagadores.map((p) => ({
      name: nombrePagador(p), type: "line", stack: "ingreso", data: p[vista].map((v) => v / 1e6), showSymbol: false,
      lineStyle: { width: 1, color: COLOR_PAGADOR[p.pagador] ?? PALETA.neutro }, itemStyle: { color: COLOR_PAGADOR[p.pagador] ?? PALETA.neutro }, areaStyle: { color: COLOR_PAGADOR[p.pagador] ?? PALETA.neutro, opacity: 0.55 },
    })),
  };
}

/**
 * Resultado de toda la UCN por año (D151), en millones de pesos: los años de la planilla como histórico sólido, la base punteada, el escenario sólido con su
 * rango según la matrícula (dos áreas apiladas: piso + ancho, como la matrícula) y una línea marcada en cero, que separa superávit de déficit. El eje incluye el
 * cero aunque todos los valores sean positivos, para que el signo se lea sin cuentas. Datos de `ref` (un año de referencia), alineados con `anios`.
 */
export function opcionSalud(historia: readonly FilaHistoriaSalud[], ref: ReferenciaSalud, anios: readonly number[]): Record<string, unknown> {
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
  const ancho = proyectada(ref.escenario.resultado_p95.map((v, i) => v - ref.escenario.resultado_p5[i]));
  return {
    animation: false,
    grid: { left: 8, right: 16, top: 60, bottom: 8, containLabel: true },
    legend: { top: 0, data: [{ name: T.planilla, icon: LINEA }, { name: T.base, icon: PUNTEADA }, { name: T.escenario, icon: LINEA }, { name: T.banda, icon: "roundRect" }], itemWidth: 22, itemHeight: 12, itemGap: 16, textStyle: { color: PALETA.muted, fontSize: 13 } },
    tooltip: { trigger: "axis", valueFormatter: (v: unknown) => (v == null ? "—" : `${formatoCifra(Math.round(Number(v)))} M$`) },
    xAxis: { type: "category", data: eje.map(String), boundaryGap: false },
    yAxis: { type: "value", axisLabel: { formatter: (v: number) => formatoCifra(v) }, splitLine: { lineStyle: { color: PALETA.linea } } },
    series: [
      // «all»: el rango puede partir bajo cero y ECharts, por omisión, solo apila valores del mismo signo (la banda quedaría sobre el cero).
      { name: `${T.banda} (suelo)`, type: "line", stack: "banda", stackStrategy: "all", data: piso, lineStyle: { opacity: 0 }, areaStyle: { opacity: 0 }, ...sinSimbolo },
      { name: T.banda, type: "line", stack: "banda", stackStrategy: "all", data: ancho, lineStyle: { opacity: 0 }, itemStyle: { color: PALETA.azul, opacity: 0.4 }, areaStyle: { color: PALETA.azul, opacity: 0.22 }, ...sinSimbolo },
      { name: T.planilla, type: "line", data: dPlanilla, itemStyle: { color: PALETA.fg }, lineStyle: { color: PALETA.fg, width: 2.5, type: "solid" }, symbolSize: 6, z: 3 },
      { name: T.base, type: "line", data: proyectada(ref.base.resultado), itemStyle: { color: PALETA.neutro }, lineStyle: { color: PALETA.neutro, width: 2, type: "dashed" }, showSymbol: false, z: 2 },
      {
        name: T.escenario, type: "line", data: proyectada(ref.escenario.resultado), itemStyle: { color: PALETA.azul }, lineStyle: { color: PALETA.azul, width: 2.5, type: "solid" }, symbolSize: 6, z: 4,
        markLine: { silent: true, symbol: "none", label: { show: true, formatter: T.cero, color: PALETA.muted, position: "insideEndTop" }, lineStyle: { color: PALETA.tierraClara, width: 1.5, type: "solid" }, data: [{ yAxis: 0 }] },
      },
    ],
  };
}

// ---- «Finanzas» (D152): cascada del ingreso por arancel al resultado de la UCN ----
export interface BarraPartida { piso: number | null; positivo: number | null; negativo: number | null }

/**
 * Una barra de `desde` a `hasta` en las piezas que ECharts sabe apilar: por omisión solo apila valores del mismo signo. Una barra que cruza el cero se parte en
 * su parte positiva y su parte negativa, sin piso; las demás llevan un piso transparente con signo (el extremo más cercano al cero) y una sola parte visible.
 */
export function partirBarra(desde: number, hasta: number): BarraPartida {
  const lo = Math.min(desde, hasta);
  const hi = Math.max(desde, hasta);
  if (lo < 0 && hi > 0) return { piso: null, positivo: hi, negativo: lo };
  if (lo >= 0) return { piso: lo === 0 ? null : lo, positivo: hi - lo, negativo: null };
  return { piso: hi === 0 ? null : hi, positivo: null, negativo: lo - hi };
}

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

const OPACIDAD_PASO = 0.55;
/** Alto del gráfico en px: una fila por paso (dos barras si hay escenario) más la leyenda. */
export const altoCadena = (pasos: number, dosBarras: boolean): number => 48 + pasos * (dosBarras ? 46 : 32);

/** Hay algo que distinguir entre la base y el escenario: en algún paso difieren a más de una decimal de M$. */
export const hayDosBarras = (c: Cadena): boolean => !c.pasos.every((p) => igualEnMillones(p.base, p.escenario));

type DatoBarra = { value: number; itemStyle: { opacity: number }; label?: Record<string, unknown> } | null;

/**
 * Cascada horizontal: los pasos en el eje vertical, de arriba abajo, y los M$ en el horizontal. Dos barras por paso (base gris y escenario azul); si en todos los
 * pasos son iguales a una decimal de M$, solo la base. Cada lado es una pila con su piso transparente y sus partes positiva y negativa (ver `partirBarra`). Solo
 * el lado principal lleva el monto al extremo de la barra: con dos monto por fila en 390 px los rótulos se pisarían; el otro lado está en la información emergente
 * y en la tabla de datos. Los totales van con color pleno y los pasos que suman o restan, más tenues.
 */
export function opcionCadena(c: Cadena): Record<string, unknown> {
  const T = QUANTUM_TEXTOS.finanzas.cadena;
  const hayEscenario = hayDosBarras(c);
  const lados = (hayEscenario
    ? [{ lado: "base" as const, nombre: T.base, color: PALETA.neutro }, { lado: "escenario" as const, nombre: T.escenario, color: PALETA.azul }]
    : [{ lado: "base" as const, nombre: T.igual, color: PALETA.neutro }]);
  const principal = lados[lados.length - 1].lado;
  const series: Record<string, unknown>[] = [];
  lados.forEach(({ lado, nombre, color }, k) => {
    const partes = barrasCadena(c.pasos, lado).map((b) => partirBarra(b.desde, b.hasta));
    const dato = (v: number | null, p: PasoCadena, rotulo: "right" | null): DatoBarra => {
      if (v === null) return null;
      const etiqueta = rotulo && lado === principal
        ? { show: true, position: rotulo, formatter: montoPaso(p, p[lado]), color: PALETA.fg, fontSize: 13 }
        : undefined;
      return { value: v / 1e6 === 0 ? 0 : v, itemStyle: { opacity: p.tipo === "cambio" ? OPACIDAD_PASO : 1 }, ...(etiqueta ? { label: etiqueta } : {}) };
    };
    const comun = { type: "bar", stack: lado, barGap: "12%", barCategoryGap: "26%", label: { show: false }, emphasis: { disabled: true } };
    series.push({
      ...comun, name: `${nombre} (piso)`, silent: true, itemStyle: { color: "transparent", borderWidth: 0 }, tooltip: { show: false },
      data: partes.map((q) => q.piso),
      // La línea del cero va una sola vez, en el primer piso.
      ...(k === 0 ? { markLine: { silent: true, symbol: "none", label: { show: false }, lineStyle: { color: PALETA.tierraClara, width: 1.5, type: "solid" }, data: [{ xAxis: 0 }] } } : {}),
    });
    series.push({ ...comun, name: nombre, itemStyle: { color }, data: partes.map((q, i) => dato(q.positivo, c.pasos[i], "right")) });
    // El rótulo va en la parte positiva; solo una barra que no la tiene lo lleva en la negativa, también a la derecha: a la izquierda pisaría el nombre del paso.
    series.push({ ...comun, name: nombre, itemStyle: { color }, data: partes.map((q, i) => dato(q.negativo, c.pasos[i], q.positivo === null ? "right" : null)) });
  });
  const fuerte = c.pasos.map((p) => p.tipo !== "cambio");
  const extremos = lados.flatMap(({ lado }) => barrasCadena(c.pasos, lado).flatMap((b) => [b.desde, b.hasta]));
  return {
    animation: false,
    // El margen derecho es el lugar del monto de la barra más larga: en 390 px no cabría dentro del eje.
    grid: { left: 8, right: 64, top: 40, bottom: 8, containLabel: true },
    legend: { top: 0, data: lados.map((l) => l.nombre), itemWidth: 14, itemHeight: 12, itemGap: 16, textStyle: { color: PALETA.muted, fontSize: 13 } },
    tooltip: {
      trigger: "axis", axisPointer: { type: "shadow" }, confine: true,
      formatter: (params: unknown) => {
        const i = (params as { dataIndex: number }[])[0]?.dataIndex ?? 0;
        const p = c.pasos[i];
        if (!p) return "";
        const X = T.tooltip;
        const lineas = [`<strong>${nombrePaso(p.id)}</strong>`, `${hayEscenario ? X.base : T.igual}: ${montoPaso(p, p.base)} M$`];
        if (hayEscenario) lineas.push(`${X.escenario}: ${montoPaso(p, p.escenario)} M$`, `${X.diferencia}: ${diferenciaMillones(p.base, p.escenario)} M$`);
        return lineas.join("<br/>");
      },
    },
    // Sin rótulos de eje: cada barra lleva su monto y en pantallas angostas se pisarían.
    xAxis: { type: "value", min: Math.min(0, ...extremos), max: Math.max(0, ...extremos), axisLabel: { show: false }, axisTick: { show: false }, splitLine: { lineStyle: { color: PALETA.linea } } },
    yAxis: {
      type: "category", inverse: true, data: c.pasos.map((p) => nombreCortoPaso(p.id)), axisTick: { show: false }, axisLine: { show: false, onZero: false },
      axisLabel: {
        interval: 0, width: 112, overflow: "break", lineHeight: 16, fontSize: 13, color: PALETA.muted,
        formatter: (v: string, i: number) => (fuerte[i] ? `{t|${v}}` : v), rich: { t: { fontWeight: 700, color: PALETA.fg, fontSize: 13, lineHeight: 16 } },
      },
    },
    series,
  };
}
