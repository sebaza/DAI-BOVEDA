// Opciones de ECharts de la vista «Lo que pasó» (funciones puras: datos -> opción). Sin dependencias del DOM.
// Los datos ya vienen agregados y completos (los grupos de menos de 10 personas traen la marca pocos casos); aquí no se recalcula nada.
import type {
  HistAlcance, HistAnio, HistCausal, HistCuelloFila, HistEliminadoAnio, HistEsperadoCifras, HistPerfilDimension, HistPrimerSemestreFila, HistProgramaCausales,
  HistPuntoFacultad, HistRamoFila, HistSemestre, HistSemestreMallaFila, HistSenal, HistTiempoFila,
} from "./neural";
import { OPACIDAD_POCOS, datoPocos, esc, marcaPocos } from "./neuralGraficos";
import { type TramoCohortes } from "./neuralHistoricoResumen";
import { HISTORICO_TEXTOS } from "./neuralLenguaSimple";
import { PALETA, SUPERFICIE } from "./paleta";
import {
  COLOR_DEJARON, COLOR_ELIMINADOS as NARANJA, COLOR_MATRICULADOS, COLOR_NEURAL, COLOR_REPROBACION, COLOR_SIES, COLORES_SEMESTRES, TRAMOS_TIEMPO,
} from "./paletaHistorico";

const coma = (v: number, dec = 1) => v.toLocaleString("es-CL", { minimumFractionDigits: dec, maximumFractionDigits: dec });
const pc = (v: number | null | undefined, dec = 1) => (v == null ? "—" : `${coma(v * 100, dec)} %`);
const ent = (v: number) => Math.round(v).toLocaleString("es-CL");
const EJE_PCT = (dec = 0) => ({ formatter: (v: number) => `${coma(v * 100, dec)} %` });

/** «No continuaron» (left UCN): also the reach of the model over them. */
export const COLOR_DEJAN = COLOR_DEJARON;
export const COLOR_ELIMINADOS = NARANJA;
export const COLOR_SIGUIERON = COLOR_MATRICULADOS;
const SIN_DATO = "sin dato";

// ---------------------------------------------------------------------------
// 1. Barras apiladas por semestre de permanencia
// ---------------------------------------------------------------------------
/** `pocos`: la cohorte (el denominador de todas las filas) tiene menos de 10 estudiantes, así que todas las barras se ven más claras. */
export function opcionSemestres(filas: readonly HistSemestre[], pocos = false, nCohorte?: number | null, etiquetaEje = "Semestre desde el ingreso"): { option: Record<string, unknown>; alto: number } {
  const cats = filas.map((f) => String(f.semestre));
  // Con el cambio de carrera separado (documento nuevo) las barras son tres; sin él, «Deja la UCN» sigue incluyéndolo como antes.
  const separado = filas.some((f) => f.cambio_programa != null && f.dejan_ucn != null);
  const nombres = separado ? ["Se cambia de carrera", "Deja la UCN", "Eliminado"] : ["Deja la UCN", "Eliminado"];
  const option = {
    animation: false,
    grid: { left: 8, right: 12, top: 30, bottom: 36, containLabel: true },
    legend: { top: 0, data: nombres },
    tooltip: {
      trigger: "axis", axisPointer: { type: "shadow" },
      formatter: (params: unknown) => {
        const i = (params as { dataIndex: number }[])[0]?.dataIndex ?? -1;
        const f = filas[i];
        if (!f) return "";
        const celda = (n: number | null, p: number | null) => (n == null ? SIN_DATO : `${ent(n)} estudiantes (${pc(p)} de la cohorte)`);
        const salidas = separado
          ? [`Se cambia de carrera: ${celda(f.cambio_programa ?? null, f.pct_cambio_programa ?? null)}`, `Deja la UCN: ${celda(f.dejan_ucn ?? null, f.pct_dejan_ucn ?? null)}`]
          : [`Deja la UCN: ${celda(f.dejan, f.pct_dejan)}`];
        return [`<strong>Semestre ${f.semestre}${marcaPocos(pocos, nCohorte)}</strong>`, ...salidas,
          `Eliminado: ${celda(f.eliminados, f.pct_eliminados)}`].join("<br/>");
      },
    },
    xAxis: { type: "category", data: cats, name: etiquetaEje, nameLocation: "middle", nameGap: 26 },
    yAxis: { type: "value", axisLabel: EJE_PCT(0), name: "% de la cohorte", nameLocation: "end", nameGap: 8 },
    series: [
      ...(separado ? [{ name: "Se cambia de carrera", type: "bar", stack: "bajas", data: filas.map((f) => datoPocos(f.pct_cambio_programa ?? 0, pocos)), itemStyle: { color: COLORES_SEMESTRES.cambio, borderColor: PALETA.panel, borderWidth: 1 }, barMaxWidth: 26 }] : []),
      { name: "Deja la UCN", type: "bar", stack: "bajas", data: filas.map((f) => datoPocos((separado ? f.pct_dejan_ucn : f.pct_dejan) ?? 0, pocos)), itemStyle: { color: COLORES_SEMESTRES.dejaUcn, borderColor: PALETA.panel, borderWidth: 1 }, barMaxWidth: 26 },
      { name: "Eliminado", type: "bar", stack: "bajas", data: filas.map((f) => datoPocos(f.pct_eliminados ?? 0, pocos)), itemStyle: { color: COLORES_SEMESTRES.eliminado, borderColor: PALETA.panel, borderWidth: 1 }, barMaxWidth: 26 },
    ],
  };
  return { option, alto: 270 };
}

// ---------------------------------------------------------------------------
// 2. Anillo «siguieron» y puntos «ocurrió frente a esperado» por facultad
// ---------------------------------------------------------------------------
export function opcionAnillo(pctSiguieron: number): Record<string, unknown> {
  return {
    animation: false,
    title: { text: pc(pctSiguieron, 0), subtext: "siguieron", left: "center", top: "center", itemGap: 2,
      textStyle: { color: PALETA.fg, fontSize: 24, fontWeight: 700 }, subtextStyle: { color: PALETA.muted, fontSize: 13 } },
    tooltip: { show: false },
    series: [{
      type: "pie", radius: ["64%", "86%"], startAngle: 90, silent: true, label: { show: false }, labelLine: { show: false },
      itemStyle: { borderColor: PALETA.panel, borderWidth: 2 },
      data: [{ value: pctSiguieron, name: "Siguieron", itemStyle: { color: COLOR_SIGUIERON } },
        { value: 1 - pctSiguieron, name: "No siguieron", itemStyle: { color: "rgba(237,237,239,0.14)" } }],
    }],
  };
}

export function opcionPuntosFacultad(
  puntos: readonly HistPuntoFacultad[], seleccionada: string | null, ancho: number,
): { option: Record<string, unknown>; alto: number } {
  const angosto = ancho > 0 && ancho < 520;
  const etiqueta = Math.round(Math.min(210, Math.max(110, ancho * 0.46)));
  const valores = puntos.flatMap((p) => [p.pct_siguieron, p.pct_esperado]);
  const minimo = Math.max(0, Math.floor((Math.min(0.9, ...valores) - 0.02) * 50) / 50);
  const data = puntos.map((p, i) => ({ value: [i, p.pct_siguieron, p.pct_esperado, p.pocos_casos ? 1 : 0] }));
  const option = {
    animation: false,
    grid: { left: 8, right: 22, top: 8, bottom: 34, containLabel: true },
    tooltip: {
      trigger: "item",
      formatter: (p: unknown) => {
        const f = puntos[(p as { dataIndex: number }).dataIndex];
        if (!f) return "";
        const dif = (f.pct_siguieron - f.pct_esperado) * 100;
        return [`<strong>${esc(f.facultad)}</strong>`, `Estudiantes: ${ent(f.n)}${marcaPocos(f.pocos_casos)}`, `Siguieron: ${pc(f.pct_siguieron)} de ${ent(f.n)}`,
          `El modelo anticipó: ${pc(f.pct_esperado)}`, `Diferencia: ${dif > 0 ? "+" : ""}${coma(dif, 1)} puntos`].join("<br/>");
      },
    },
    xAxis: { type: "value", min: minimo, max: 1, axisLabel: EJE_PCT(0), name: "% que siguió", nameLocation: "middle", nameGap: 24,
      splitLine: { lineStyle: { color: PALETA.linea } } },
    yAxis: {
      type: "category", data: puntos.map((p) => p.facultad), inverse: true, axisTick: { show: false },
      axisLabel: { fontSize: 13, width: etiqueta, overflow: "break", lineHeight: 16,
        color: (v: string) => (seleccionada && v === seleccionada ? PALETA.fg : PALETA.muted) },
    },
    series: [{
      type: "custom", data, encode: { x: [1, 2], y: 0 },
      renderItem: (_p: unknown, api: { value: (i: number) => number; coord: (v: number[]) => number[] }) => {
        const y = api.value(0);
        const ocurrio = api.coord([api.value(1), y]);
        const esperado = api.coord([api.value(2), y]);
        const resaltada = seleccionada != null && puntos[y]?.facultad === seleccionada;
        const color = resaltada ? PALETA.fg : COLOR_SIGUIERON;
        const op = api.value(3) === 1 ? OPACIDAD_POCOS : 1;
        return {
          type: "group", children: [
            { type: "line", shape: { x1: ocurrio[0], y1: ocurrio[1], x2: esperado[0], y2: esperado[1] }, style: { stroke: PALETA.subtle, lineWidth: 2, opacity: 0.8 * op } },
            { type: "circle", shape: { cx: esperado[0], cy: esperado[1], r: 5.5 }, style: { fill: SUPERFICIE, stroke: color, lineWidth: 2, opacity: op } },
            { type: "circle", shape: { cx: ocurrio[0], cy: ocurrio[1], r: 5.5 }, style: { fill: color, stroke: SUPERFICIE, lineWidth: 1, opacity: op } },
          ],
        };
      },
    }],
  };
  return { option, alto: Math.max(190, puntos.length * 40 + 56) };
}

// ---------------------------------------------------------------------------
// 3. Eliminados por año (ocurrido y esperado) y por causal
// ---------------------------------------------------------------------------
export function opcionAnios(anios: readonly HistAnio[], anioReglamento: number): { option: Record<string, unknown>; alto: number } {
  const cats = anios.map((a) => String(a.anio));
  const idxReglamento = anios.findIndex((a) => a.anio >= anioReglamento);
  const tope = Math.max(0.02, Math.max(...anios.flatMap((a) => [a.tasa, a.tasa_esperada ?? 0])) * 1.2);
  const hayEsperado = anios.some((a) => a.tasa_esperada != null);
  const observada: Record<string, unknown> = {
    name: "Ocurrió", type: "line", data: anios.map((a) => datoPocos(a.tasa, a.pocos_casos)), symbol: "circle", symbolSize: 7, smooth: false,
    lineStyle: { width: 3, color: COLOR_ELIMINADOS }, itemStyle: { color: COLOR_ELIMINADOS },
  };
  if (idxReglamento >= 0) {
    observada.markLine = {
      silent: true, symbol: "none", lineStyle: { color: PALETA.tierra, type: "dotted", width: 1.5 },
      label: { formatter: `reglamento ${anioReglamento}`, color: PALETA.tierraClara, position: "insideEndTop", fontSize: 13 },
      data: [{ xAxis: idxReglamento }],
    };
  }
  const series: Record<string, unknown>[] = [observada];
  if (hayEsperado) {
    series.push({
      name: "El modelo anticipó", type: "line", data: anios.map((a) => a.tasa_esperada), symbol: "diamond", symbolSize: 8, smooth: false,
      connectNulls: false, lineStyle: { width: 2, type: "dashed", color: PALETA.muted }, itemStyle: { color: PALETA.muted },
    });
  }
  const option = {
    animation: false,
    grid: { left: 8, right: 16, top: 34, bottom: 34, containLabel: true },
    legend: { top: 0, data: series.map((s) => s.name) },
    tooltip: {
      trigger: "axis",
      formatter: (params: unknown) => {
        const a = anios[(params as { dataIndex: number }[])[0]?.dataIndex ?? -1];
        if (!a) return "";
        const filas = [`<strong>${a.anio}${a.parcial ? " (año parcial)" : ""}</strong>`,
          `Ocurrió: ${ent(a.eliminados)} de ${ent(a.n)} estudiantes (${pc(a.tasa)})${marcaPocos(a.pocos_casos)}`];
        if (a.esperados != null && a.tasa_esperada != null) filas.push(`El modelo anticipó: ${ent(a.esperados)} (${pc(a.tasa_esperada)})`);
        return filas.join("<br/>");
      },
    },
    xAxis: { type: "category", data: cats, boundaryGap: false },
    yAxis: { type: "value", min: 0, max: tope, axisLabel: EJE_PCT(0), name: "% eliminado", nameLocation: "end", nameGap: 8 },
    series,
  };
  return { option, alto: 260 };
}

/** Orden de las causas en el gráfico (mayor porcentaje primero, «otras» al final); la tabla «Ver los datos» usa el mismo. */
export function ordenarCausales(filas: readonly HistCausal[]): HistCausal[] {
  return [...filas].sort((a, b) => (a.grupo === "otras" || a.grupo === "otros" ? 1 : b.grupo === "otras" || b.grupo === "otros" ? -1 : (b.pct ?? -1) - (a.pct ?? -1)));
}

export function opcionCausales(filas: readonly HistCausal[], ancho: number): { option: Record<string, unknown>; alto: number } {
  const orden = ordenarCausales(filas);
  const angosto = ancho > 0 && ancho < 420;
  const option = {
    animation: false,
    grid: { left: 8, right: angosto ? 44 : 56, top: 6, bottom: 6, containLabel: true },
    tooltip: {
      trigger: "item",
      formatter: (p: unknown) => {
        const f = orden[(p as { dataIndex: number }).dataIndex];
        if (!f) return "";
        return [`<strong>${esc(f.etiqueta)}</strong>`, f.n == null ? SIN_DATO : `${ent(f.n)} eliminaciones (${pc(f.pct)})`].join("<br/>");
      },
    },
    xAxis: { type: "value", show: false, max: Math.max(0.1, ...orden.map((f) => f.pct ?? 0)) * 1.15 },
    yAxis: { type: "category", data: orden.map((f) => f.etiqueta), inverse: true, axisTick: { show: false },
      axisLabel: { fontSize: 13, width: Math.round(Math.min(150, Math.max(84, ancho * 0.36))), overflow: "break" } },
    series: [{
      type: "bar", barMaxWidth: 16, itemStyle: { color: COLOR_ELIMINADOS, borderRadius: [0, 2, 2, 0] },
      data: orden.map((f, i) => ({ value: f.pct ?? 0, itemStyle: { opacity: f.grupo === "otras" || f.grupo === "otros" ? 0.45 : 1 - Math.min(0.5, i * 0.12) } })),
      label: { show: true, position: "right", color: PALETA.muted, fontSize: 13,
        formatter: (p: { dataIndex: number }) => (orden[p.dataIndex]?.pct == null ? "—" : pc(orden[p.dataIndex].pct, 0)) },
    }],
  };
  return { option, alto: Math.max(170, orden.length * 34 + 16) };
}

// ---------------------------------------------------------------------------
// 4. Curva de alcance
// ---------------------------------------------------------------------------
export function opcionCurva(a: HistAlcance): { option: Record<string, unknown>; alto: number } {
  const x = a.fraccion_apoyo;
  const option = {
    animation: false,
    grid: { left: 8, right: 18, top: 16, bottom: 40, containLabel: true },
    tooltip: {
      trigger: "axis",
      formatter: (params: unknown) => {
        const p = (params as { dataIndex: number }[])[0];
        const pt = a.curva[p?.dataIndex ?? -1];
        if (!pt) return "";
        return [`Apoyando al ${pc(pt.apoyados, 0)} de mayor riesgo`, `se alcanza al ${pc(pt.alcanzados, 0)} de quienes no continuaron`,
          `Al azar: ${pc(pt.apoyados, 0)}`].join("<br/>");
      },
    },
    xAxis: { type: "value", min: 0, max: 1, axisLabel: EJE_PCT(0), name: "% de estudiantes apoyados", nameLocation: "middle", nameGap: 26,
      splitLine: { show: false } },
    yAxis: { type: "value", min: 0, max: 1, axisLabel: EJE_PCT(0), name: "% de bajas alcanzadas", nameLocation: "end", nameGap: 8 },
    series: [
      { name: "Con el modelo", type: "line", data: a.curva.map((p) => [p.apoyados, p.alcanzados]), symbol: "none", smooth: false,
        lineStyle: { width: 3, color: COLOR_DEJAN }, areaStyle: { color: COLOR_DEJAN, opacity: 0.12 }, z: 3,
        markPoint: {
          symbol: "circle", symbolSize: 11, itemStyle: { color: COLOR_DEJAN, borderColor: SUPERFICIE, borderWidth: 1 },
          label: { show: true, position: "right", distance: 8, color: PALETA.fg, fontSize: 13,
            formatter: `${pc(x, 0)} apoyado → ${pc(a.pct_alcanzado, 0)} alcanzado` },
          data: [{ coord: [x, a.pct_alcanzado] }],
        } },
      { name: "Al azar", type: "line", data: [[0, 0], [1, 1]], symbol: "none", silent: true, tooltip: { show: false },
        lineStyle: { type: "dashed", color: PALETA.subtle, width: 1.5 }, z: 1 },
    ],
  };
  return { option, alto: 270 };
}

// ---------------------------------------------------------------------------
// Temas «Permanencia», «Ramos», «Egreso y causas» y «Cómo decide el modelo»
// ---------------------------------------------------------------------------
type Opcion = { option: Record<string, unknown>; alto: number };

const anchoEtiqueta = (ancho: number, tope = 170) => Math.round(Math.min(tope, Math.max(90, ancho * 0.38)));
const recortar = (s: string, max: number) => (s.length > max ? `${s.slice(0, max - 1)}…` : s);
const REJILLA = { lineStyle: { color: PALETA.linea } };

/** Una dimensión del perfil de ingreso: continuidad ocurrida y esperada por grupo (barras horizontales pareadas). */
export function opcionPerfil(dim: HistPerfilDimension, ancho: number): Opcion {
  const filas = dim.filas;
  const angosto = ancho > 0 && ancho < 460;
  const option = {
    animation: false,
    grid: { left: 8, right: 16, top: 30, bottom: 30, containLabel: true },
    legend: { top: 0, data: ["Siguió", "El modelo anticipó"] },
    tooltip: {
      trigger: "axis", axisPointer: { type: "shadow" },
      formatter: (params: unknown) => {
        const f = filas[(params as { dataIndex: number }[])[0]?.dataIndex ?? -1];
        if (!f) return "";
        return [`<strong>${esc(f.etiqueta)}</strong>`, `Estudiantes: ${ent(f.n)}${marcaPocos(f.pocos_casos)}`, `Siguió: ${pc(f.pct_siguieron)} de ${ent(f.n)}`,
          `El modelo anticipó: ${pc(f.pct_esperado)}`].join("<br/>");
      },
    },
    xAxis: { type: "value", min: (v: { min: number }) => Math.max(0, Math.floor((v.min - 0.05) * 20) / 20), max: 1, axisLabel: EJE_PCT(0),
      name: "% que siguió al año siguiente", nameLocation: "middle", nameGap: 24, splitLine: REJILLA },
    yAxis: { type: "category", data: filas.map((f) => f.etiqueta), inverse: true, axisTick: { show: false },
      axisLabel: { fontSize: 13, width: anchoEtiqueta(ancho), overflow: "break" } },
    series: [
      { name: "Siguió", type: "bar", data: filas.map((f) => datoPocos(f.pct_siguieron, f.pocos_casos)), itemStyle: { color: COLOR_SIGUIERON }, barMaxWidth: 14 },
      { name: "El modelo anticipó", type: "bar", data: filas.map((f) => ({ value: f.pct_esperado, itemStyle: { opacity: f.pocos_casos ? 0.45 * OPACIDAD_POCOS : 0.45 } })), itemStyle: { color: PALETA.azulClaro, opacity: 0.45 }, barMaxWidth: 14 },
    ],
  };
  return { option, alto: Math.max(170, filas.length * 46 + 70) };
}

/** «3+» -> «3 o más»; «0» -> «Ninguna»; «otros» -> «Otros». */
export function etiquetaReprobaciones(r: string): string {
  if (r === "otros") return "Otros";
  if (r === "0") return "Ninguna";
  return r.endsWith("+") ? `${r.slice(0, -1)} o más` : r;
}

/** Continuidad según las reprobaciones del primer semestre. */
export function opcionPrimerSemestre(filas: readonly HistPrimerSemestreFila[]): Opcion {
  const nombre = etiquetaReprobaciones;
  const option = {
    animation: false,
    grid: { left: 8, right: 12, top: 18, bottom: 40, containLabel: true },
    tooltip: {
      trigger: "axis", axisPointer: { type: "shadow" },
      formatter: (params: unknown) => {
        const f = filas[(params as { dataIndex: number }[])[0]?.dataIndex ?? -1];
        return f ? [`<strong>Reprobaciones: ${esc(nombre(f.reprobaciones))}</strong>`, `Estudiantes: ${ent(f.n)}${marcaPocos(f.pocos_casos)}`, `Siguió: ${pc(f.pct_siguieron)} de ${ent(f.n)}`].join("<br/>") : "";
      },
    },
    xAxis: { type: "category", data: filas.map((f) => nombre(f.reprobaciones)), name: "Ramos reprobados en el primer semestre", nameLocation: "middle", nameGap: 26 },
    yAxis: { type: "value", min: 0, max: 1, axisLabel: EJE_PCT(0), name: "% que siguió", nameLocation: "end", nameGap: 8, splitLine: REJILLA },
    series: [{
      type: "bar", data: filas.map((f) => datoPocos(f.pct_siguieron, f.pocos_casos)), itemStyle: { color: COLOR_SIGUIERON }, barMaxWidth: 40,
      label: { show: true, position: "top", color: PALETA.muted, fontSize: 13, formatter: (p: { value: number | null }) => pc(p.value, 0) },
    }],
  };
  return { option, alto: 250 };
}

/** Ramos con mayor reprobación: barras horizontales por porcentaje de reprobados o por cantidad de reprobados. */
/** Fila con la marca «pocos casos» (menos de 10 inscripciones); la calcula el llamador con POCOS_CASOS porque estas filas no traen bandera. */
export type ConPocos<T> = T & { pocos: boolean };

export function opcionRamos(filas: readonly ConPocos<HistRamoFila>[], ancho: number, medida: "tasa" | "reprobados"): Opcion {
  const angosto = ancho > 0 && ancho < 460;
  const valor = (f: HistRamoFila) => (medida === "tasa" ? f.tasa : f.reprobados);
  const conIntervalo = medida === "tasa";
  const textoTasa = (f: ConPocos<HistRamoFila>, dec: number) => (f.lo != null && f.hi != null ? `${pc(f.tasa, dec)} (entre ${pc(f.lo, dec)} y ${pc(f.hi, dec)})` : pc(f.tasa, dec));
  const option = {
    animation: false,
    grid: { left: 8, right: conIntervalo ? (angosto ? 112 : 132) : (angosto ? 46 : 58), top: 6, bottom: 6, containLabel: true },
    tooltip: {
      trigger: "item",
      formatter: (p: unknown) => {
        const f = filas[(p as { dataIndex: number }).dataIndex];
        if (!f) return "";
        return [`<strong>${esc(f.nombre)}</strong>`, f.depto ? `Departamento: ${esc(f.depto)}` : "", `Inscripciones: ${ent(f.intentos)}${marcaPocos(f.pocos)}`,
          `Reprobaciones: ${ent(f.reprobados)} de ${ent(f.intentos)} (${textoTasa(f, 1)}; intervalo de 95 %)`].filter(Boolean).join("<br/>");
      },
    },
    xAxis: { type: "value", show: false, max: Math.max(...filas.map(valor), medida === "tasa" ? 0.1 : 10) * 1.15 },
    yAxis: { type: "category", data: filas.map((f) => recortar(f.nombre, angosto ? 28 : 40)), inverse: true, axisTick: { show: false },
      axisLabel: { fontSize: 13, width: anchoEtiqueta(ancho, 220), overflow: "break" } },
    series: [{
      type: "bar", barMaxWidth: 16, data: filas.map((f) => datoPocos(valor(f), f.pocos)), itemStyle: { color: COLOR_REPROBACION, borderRadius: [0, 2, 2, 0] },
      label: { show: true, position: "right", color: PALETA.muted, fontSize: 13,
        formatter: (p: { value: number; dataIndex: number }) => {
          const f = filas[p.dataIndex];
          return medida === "tasa" && f ? pc(f.tasa, 0) : ent(p.value);
        } },
    }],
  };
  return { option, alto: Math.max(170, filas.length * 34 + 16) };
}

export interface FilaEsperado extends HistEsperadoCifras { nombre: string; pocos: boolean }

/** Reprobados observados menos esperados, con su intervalo: un punto y una línea por ramo o departamento. */
export function opcionEsperado(filas: readonly FilaEsperado[], ancho: number): Opcion {
  const angosto = ancho > 0 && ancho < 460;
  const data = filas.map((f, i) => ({ value: [i, f.diferencia, f.lo, f.hi, f.pocos ? 1 : 0] }));
  const extremo = Math.max(1, ...filas.flatMap((f) => [Math.abs(f.lo), Math.abs(f.hi), Math.abs(f.diferencia)]));
  const option = {
    animation: false,
    grid: { left: 8, right: 22, top: 8, bottom: 34, containLabel: true },
    tooltip: {
      trigger: "item",
      formatter: (p: unknown) => {
        const f = filas[(p as { dataIndex: number }).dataIndex];
        if (!f) return "";
        return [`<strong>${esc(f.nombre)}</strong>`, `Inscripciones: ${ent(f.intentos)}${marcaPocos(f.pocos)}`, `Reprobaciones: ${ent(f.observados)}`,
          `El modelo anticipó: ${ent(f.esperados)}`, `Diferencia: ${f.diferencia > 0 ? "+" : ""}${ent(f.diferencia)} (entre ${ent(f.lo)} y ${ent(f.hi)})`].join("<br/>");
      },
    },
    xAxis: { type: "value", min: -extremo * 1.1, max: extremo * 1.1, name: "reprobaciones de más (+) o de menos (−) que lo anticipado", nameLocation: "middle", nameGap: 24,
      splitLine: REJILLA, axisLabel: { formatter: (v: number) => ent(v) } },
    yAxis: { type: "category", data: filas.map((f) => recortar(f.nombre, angosto ? 26 : 38)), inverse: true, axisTick: { show: false },
      axisLabel: { fontSize: 13, width: anchoEtiqueta(ancho, 220), overflow: "break" } },
    series: [{
      type: "custom", data, encode: { x: [1, 2, 3], y: 0 },
      markLine: { silent: true, symbol: "none", lineStyle: { color: PALETA.subtle, type: "dashed", width: 1 }, label: { show: false }, data: [{ xAxis: 0 }] },
      renderItem: (_p: unknown, api: { value: (i: number) => number; coord: (v: number[]) => number[] }) => {
        const y = api.value(0);
        const centro = api.coord([api.value(1), y]);
        const lo = api.coord([api.value(2), y]);
        const hi = api.coord([api.value(3), y]);
        const mas = api.value(2) > 0;
        const color = mas ? COLOR_REPROBACION : PALETA.neutro;
        const op = api.value(4) === 1 ? OPACIDAD_POCOS : 1;
        return {
          type: "group", children: [
            { type: "line", shape: { x1: lo[0], y1: lo[1], x2: hi[0], y2: hi[1] }, style: { stroke: color, lineWidth: 2, opacity: 0.7 * op } },
            { type: "circle", shape: { cx: centro[0], cy: centro[1], r: 5 }, style: { fill: color, stroke: SUPERFICIE, lineWidth: 1, opacity: op } },
          ],
        };
      },
    }],
  };
  return { option, alto: Math.max(190, filas.length * 34 + 56) };
}

/** Ramos que frenan el avance: impacto = reprobados × ramos que dependen de él. */
export function opcionCuellos(filas: readonly ConPocos<HistCuelloFila>[], ancho: number): Opcion {
  const angosto = ancho > 0 && ancho < 460;
  const option = {
    animation: false,
    grid: { left: 8, right: angosto ? 50 : 62, top: 6, bottom: 6, containLabel: true },
    tooltip: {
      trigger: "item",
      formatter: (p: unknown) => {
        const f = filas[(p as { dataIndex: number }).dataIndex];
        if (!f) return "";
        return [`<strong>${esc(f.nombre)}</strong>`, `Reprobaciones: ${ent(f.reprobados)}${marcaPocos(f.pocos)}`, `Ramos que dependen de él: ${ent(f.dependientes)}`,
          `Impacto: ${ent(f.impacto)}`].join("<br/>");
      },
    },
    xAxis: { type: "value", show: false, max: Math.max(1, ...filas.map((f) => f.impacto)) * 1.15 },
    yAxis: { type: "category", data: filas.map((f) => recortar(f.nombre, angosto ? 28 : 40)), inverse: true, axisTick: { show: false },
      axisLabel: { fontSize: 13, width: anchoEtiqueta(ancho, 220), overflow: "break" } },
    series: [{
      type: "bar", barMaxWidth: 16, data: filas.map((f) => datoPocos(f.impacto, f.pocos)), itemStyle: { color: COLOR_REPROBACION, borderRadius: [0, 2, 2, 0] },
      label: { show: true, position: "right", color: PALETA.muted, fontSize: 13, formatter: (p: { value: number }) => ent(p.value) },
    }],
  };
  return { option, alto: Math.max(170, filas.length * 34 + 16) };
}

/** Porcentaje de reprobación por semestre de la malla; una cifra sin dato queda como barra vacía. */
export function opcionSemestreMalla(filas: readonly HistSemestreMallaFila[]): Opcion {
  const option = {
    animation: false,
    grid: { left: 8, right: 12, top: 22, bottom: 40, containLabel: true },
    tooltip: {
      trigger: "axis", axisPointer: { type: "shadow" },
      formatter: (params: unknown) => {
        const f = filas[(params as { dataIndex: number }[])[0]?.dataIndex ?? -1];
        if (!f) return "";
        return [`<strong>Semestre ${f.semestre} de la malla</strong>`, `Ramos cursados: ${ent(f.intentos)}`,
          f.reprobados == null || f.tasa == null ? `Reprobados: ${SIN_DATO}` : `Reprobados: ${ent(f.reprobados)} de ${ent(f.intentos)} (${pc(f.tasa)})`].join("<br/>");
      },
    },
    xAxis: { type: "category", data: filas.map((f) => String(f.semestre)), name: "Semestre de la malla", nameLocation: "middle", nameGap: 26 },
    yAxis: { type: "value", min: 0, axisLabel: EJE_PCT(0), name: "% de ramos reprobados", nameLocation: "end", nameGap: 8, splitLine: REJILLA },
    series: [{
      type: "bar", data: filas.map((f) => f.tasa), itemStyle: { color: COLOR_REPROBACION }, barMaxWidth: 30,
      label: { show: true, position: "top", color: PALETA.muted, fontSize: 13, formatter: (p: { value: number | null }) => (p.value == null ? "—" : pc(p.value, 0)) },
    }],
  };
  return { option, alto: 260 };
}

/** Causas de eliminación por programa: barras horizontales apiladas al 100 % (solo filas con detalle por causa). */
export function opcionCausalesPrograma(filas: readonly HistProgramaCausales[], ancho: number): Opcion {
  const angosto = ancho > 0 && ancho < 460;
  const grupos: { grupo: string; etiqueta: string }[] = [];
  for (const f of filas) for (const c of f.causales ?? []) if (!grupos.some((g) => g.grupo === c.grupo)) grupos.push({ grupo: c.grupo, etiqueta: c.etiqueta });
  grupos.sort((a, b) => (a.grupo === "otros" ? 1 : b.grupo === "otros" ? -1 : 0));
  // All are causes of elimination: shades of its colour and neutrals, never the colour of another outcome.
  const colores = [NARANJA, "#f4a582", "#8f3b1b", "#f7d0bd", PALETA.muted, PALETA.neutro];
  const parte = (f: HistProgramaCausales, g: string) => {
    const c = (f.causales ?? []).find((x) => x.grupo === g);
    return c ? c.n / f.total : 0;
  };
  const option = {
    animation: false,
    grid: { left: 8, right: 16, top: 56, bottom: 8, containLabel: true },
    legend: { top: 0, type: "scroll", data: grupos.map((g) => g.etiqueta) },
    tooltip: {
      trigger: "axis", axisPointer: { type: "shadow" },
      formatter: (params: unknown) => {
        const f = filas[(params as { dataIndex: number }[])[0]?.dataIndex ?? -1];
        if (!f) return "";
        const lineas = (f.causales ?? []).map((c) => `${esc(c.etiqueta)}: ${ent(c.n)} (${pc(c.n / f.total, 0)})`);
        return [`<strong>${esc(f.programa)}</strong>`, `Eliminaciones: ${ent(f.total)}${marcaPocos(f.pocos_casos)}`, ...lineas].join("<br/>");
      },
    },
    xAxis: { type: "value", min: 0, max: 1, axisLabel: EJE_PCT(0), splitLine: REJILLA },
    yAxis: { type: "category", data: filas.map((f) => recortar(f.programa, angosto ? 26 : 38)), inverse: true, axisTick: { show: false },
      axisLabel: { fontSize: 13, width: anchoEtiqueta(ancho, 220), overflow: "break" } },
    series: grupos.map((g, i) => ({
      name: g.etiqueta, type: "bar", stack: "causas", barMaxWidth: 18, data: filas.map((f) => datoPocos(parte(f, g.grupo), f.pocos_casos)),
      itemStyle: { color: colores[i % colores.length] },
    })),
  };
  return { option, alto: Math.max(190, filas.length * 30 + 80) };
}

/** El nombre de un programa acortado a `max` letras sin perder la sede (« · Antofagasta»): solo se acorta la parte del programa; el nombre completo va en el tooltip. */
function recortarConSede(nombre: string, max: number): string {
  const i = nombre.lastIndexOf(" · ");
  if (i < 0) return recortar(nombre, max);
  const sede = nombre.slice(i);
  return nombre.length <= max ? nombre : `${recortar(nombre.slice(0, i), Math.max(6, max - sede.length))}${sede}`;
}

/** Una entrada de la leyenda del tiempo de egreso, en el orden de las series: la misma lista arma las series del gráfico y la leyenda HTML que lo acompaña cuando es angosto. */
export type EntradaLeyendaTiempo = { clave: "a_tiempo" | "mas_1" | "mas_2" | "despues" | "fuera" | "no_egreso"; nombre: string; color: string; textura: boolean };
type CampoTiempo = "a_tiempo" | "mas_1" | "mas_2" | "despues";
const esCampoTiempo = (c: EntradaLeyendaTiempo["clave"]): c is CampoTiempo => c !== "fuera" && c !== "no_egreso";
const fueraDeTiempo = (f: HistTiempoFila) => (f.fuera_horizonte ?? []).length > 0;
const TEXTURA_TIEMPO = { symbol: "rect", dashArrayX: [1, 0], dashArrayY: [2, 3], rotation: Math.PI / 4, color: "rgba(18,19,20,0.45)" };
/** La textura de «después o fuera del horizonte» en CSS (rayas de 2 px cada 5 px a 45°), para el cuadro de la leyenda HTML: se pinta sobre el color de la serie. */
export const TEXTURA_TIEMPO_CSS = `repeating-linear-gradient(45deg, ${TEXTURA_TIEMPO.color} 0 2px, transparent 2px 5px)`;

/** Las series del tiempo de egreso, en orden: los cuatro tramos, «después o fuera del horizonte» (con textura, solo si algún programa la tiene) y «no egresó en los N años». */
export function seriesLeyendaTiempo(filas: readonly HistTiempoFila[], anios = "7"): EntradaLeyendaTiempo[] {
  const T = HISTORICO_TEXTOS.tiempo.grafico;
  return [
    { clave: "a_tiempo", nombre: T.aTiempo, color: TRAMOS_TIEMPO[0], textura: false },
    { clave: "mas_1", nombre: T.mas1, color: TRAMOS_TIEMPO[1], textura: false },
    { clave: "mas_2", nombre: T.mas2, color: TRAMOS_TIEMPO[2], textura: false },
    { clave: "despues", nombre: T.despues, color: TRAMOS_TIEMPO[3], textura: false },
    ...(filas.some(fueraDeTiempo) ? [{ clave: "fuera" as const, nombre: T.despuesFuera, color: PALETA.neutro, textura: true }] : []),
    { clave: "no_egreso", nombre: T.noEgreso.replace("{anios}", anios), color: PALETA.neutro, textura: false },
  ];
}

/** Egreso por programa: una barra apilada por programa con TODOS sus ingresos repartidos en tramos exclusivos (a tiempo, con 1 año de atraso, con 2 años, después y «no egresó en los
 *  N años»), que suman el 100 % de los ingresos. Los programas se ordenan de más a menos egreso a tiempo, el primer tramo que se ve. Un tramo fuera del horizonte de seguimiento no se
 *  dibuja como 0: sus egresados están dentro de «después» (el documento no los separa), así que ese «después» se dibuja con textura y su propia leyenda. `nombres` da el nombre de cada
 *  programa por su código (con la sede cuando el nombre se repite). Sin conteos (documento antiguo) la barra falta y el tooltip dice «sin dato». En un gráfico angosto la leyenda de
 *  ECharts se oculta y se devuelve `leyenda` (las mismas series, mismo orden y color) para dibujarla en HTML sobre el gráfico, donde se envuelve sin tapar nada. */
export function opcionTiempo(filas: readonly HistTiempoFila[], ancho: number, nombres: ReadonlyMap<string, string>, anios = "7"): Opcion & { leyenda?: EntradaLeyendaTiempo[] } {
  const T = HISTORICO_TEXTOS.tiempo.grafico;
  const angosto = ancho > 0 && ancho < 460;
  const orden = filas.slice().sort((x, y) => (y.pct_a_tiempo ?? -1) - (x.pct_a_tiempo ?? -1));
  const nombre = (f: HistTiempoFila) => nombres.get(f.cod_programa) ?? f.programa;
  const fueraDe = fueraDeTiempo;
  const hayFuera = orden.some(fueraDe);
  const leyenda = seriesLeyendaTiempo(filas, anios);
  const nombreNoEgreso = leyenda[leyenda.length - 1].nombre;
  const parte = (f: HistTiempoFila, n: number | null | undefined): number | null => (n != null && f.egresados != null && f.n > 0 ? n / f.n : null);
  type Tramo = { nombre: string; campo: CampoTiempo };
  const tramos: Tramo[] = leyenda.flatMap((e) => (esCampoTiempo(e.clave) ? [{ nombre: e.nombre, campo: e.clave }] : []));
  const dato = (f: HistTiempoFila, v: number | null) => (v == null ? null : datoPocos(v, f.pocos_casos));
  // Un tramo fuera del horizonte no se dibuja (es «sin dato», no 0); su «después» pasa a la serie con textura.
  const enFuera = (f: HistTiempoFila, campo: CampoTiempo) => campo !== "despues" && (f.fuera_horizonte ?? []).includes(campo);
  const valor = (f: HistTiempoFila, e: EntradaLeyendaTiempo): number | null => {
    if (e.clave === "fuera") return fueraDe(f) ? parte(f, f.despues) : null;
    if (e.clave === "no_egreso") return f.egresados == null ? null : parte(f, f.n - f.egresados);
    return enFuera(f, e.clave) || (e.clave === "despues" && fueraDe(f)) ? null : parte(f, f[e.clave]);
  };
  const series = leyenda.map((e) => ({
    name: e.nombre, type: "bar", stack: "tiempo", barMaxWidth: 16, itemStyle: { color: e.color, ...(e.textura ? { decal: TEXTURA_TIEMPO } : {}) },
    data: orden.map((f) => dato(f, valor(f, e))),
  }));
  const linea = (f: HistTiempoFila, etiqueta: string, cuenta: number | null | undefined): string =>
    `${etiqueta}: ${cuenta == null || f.egresados == null || f.n <= 0 ? SIN_DATO : `${ent(cuenta)} de ${ent(f.n)} ingresos (${pc(cuenta / f.n)})`}`;
  const celda = (f: HistTiempoFila, t: Tramo): string => {
    if (enFuera(f, t.campo)) return `${t.nombre}: ${T.fuera}`;
    return linea(f, t.campo === "despues" && fueraDe(f) ? T.despuesFuera : t.nombre, f[t.campo]);
  };
  const fuente = 13;
  // En angosto la leyenda va en HTML fuera del lienzo, así que la cuadrícula empieza casi arriba; en ancho, debajo de la leyenda de ECharts.
  const arriba = angosto ? 12 : hayFuera ? 78 : 56;
  // Rótulo del eje: en ancho amplio, una línea con la sede entera; en angosto, dos líneas (programa acortado y, debajo, la sede) para que ningún nombre se vuelva ilegible.
  const rotulo = (f: HistTiempoFila): string => {
    const completo = nombre(f);
    if (!angosto) return recortarConSede(completo, Math.max(24, Math.floor((ancho * 0.4) / (fuente * 0.6))));
    const i = completo.lastIndexOf(" · ");
    return i < 0 ? recortar(completo, 22) : `${recortar(completo.slice(0, i), 22)}\n${completo.slice(i + 3)}`;
  };
  const option = {
    animation: false,
    grid: { left: 8, right: 16, top: arriba, bottom: 34, containLabel: true },
    legend: angosto ? { show: false } : { top: 0, data: series.map((x) => x.name) },
    tooltip: {
      trigger: "axis", axisPointer: { type: "shadow" },
      formatter: (params: unknown) => {
        const f = orden[(params as { dataIndex: number }[])[0]?.dataIndex ?? -1];
        if (!f) return "";
        const cierre = f.egresados == null ? `${nombreNoEgreso}: ${SIN_DATO}` : linea(f, nombreNoEgreso, f.n - f.egresados);
        return [`<strong>${esc(nombre(f))}</strong>`, `Ingresos: ${ent(f.n)}${marcaPocos(f.pocos_casos)}`, `Duración nominal: ${f.duracion_nominal_sem} semestres`,
          ...tramos.map((t) => celda(f, t)), cierre].join("<br/>");
      },
    },
    xAxis: { type: "value", min: 0, max: 1, axisLabel: EJE_PCT(0), name: T.eje, nameLocation: "middle", nameGap: 24, splitLine: REJILLA, ...(angosto ? { splitNumber: 2 } : {}) },
    yAxis: {
      type: "category", data: orden.map((_, i) => String(i)), inverse: true, axisTick: { show: false },
      axisLabel: { fontSize: fuente, overflow: "none", lineHeight: 16, formatter: (v: string) => rotulo(orden[Number(v)]) },
    },
    series,
  };
  const alto = Math.max(angosto ? 160 : 230, orden.length * (angosto ? 46 : 34) + (angosto ? 64 : hayFuera ? 130 : 108));
  return angosto ? { option, alto, leyenda } : { option, alto };
}

/** Señales que más pesan en un modelo: porcentaje del peso total (sin signos ni causas). */
export function opcionSenales(senales: readonly HistSenal[], ancho: number): Opcion {
  const angosto = ancho > 0 && ancho < 460;
  const option = {
    animation: false,
    grid: { left: 8, right: angosto ? 46 : 58, top: 6, bottom: 6, containLabel: true },
    tooltip: {
      trigger: "item",
      formatter: (p: unknown) => {
        const f = senales[(p as { dataIndex: number }).dataIndex];
        return f ? [`<strong>${esc(f.etiqueta)}</strong>`, `Pesa ${coma(f.peso_pct, 1)} % de lo que mira el modelo`].join("<br/>") : "";
      },
    },
    xAxis: { type: "value", show: false, max: Math.max(1, ...senales.map((s) => s.peso_pct)) * 1.15 },
    yAxis: { type: "category", data: senales.map((s) => recortar(s.etiqueta, angosto ? 28 : 40)), inverse: true, axisTick: { show: false },
      axisLabel: { fontSize: 13, width: anchoEtiqueta(ancho, 220), overflow: "break" } },
    series: [{
      type: "bar", barMaxWidth: 16, data: senales.map((s) => s.peso_pct), itemStyle: { color: PALETA.muted, borderRadius: [0, 2, 2, 0] },
      label: { show: true, position: "right", color: PALETA.muted, fontSize: 13, formatter: (p: { value: number }) => `${coma(p.value, 0)} %` },
    }],
  };
  return { option, alto: Math.max(150, senales.length * 34 + 16) };
}

// ---------------------------------------------------------------------------
// Portada del Histórico: retención por cohorte y tasa de eliminación por año
// ---------------------------------------------------------------------------
/** Mismo umbral que `POCOS_CASOS` de la interfaz: un grupo de menos de 10 se dibuja, pero con la marca «pocos casos». */
const MIN_CASOS = 10;
const TEXTO_PORTADA = HISTORICO_TEXTOS.secciones.portada;

/** Retención de 1.er año por cohorte: Neural (sólida) y, si hay cifra oficial, SIES (punteada), en un solo eje de categorías. Entre dos tramos va una categoría vacía («sin cálculo»)
 *  y ambas series valen `null` ahí, de modo que la línea no cruza el hueco. Una cohorte con denominador 0 es «sin dato»: sin punto y fuera del rango del eje. `ancho` es el ancho medido
 *  del gráfico: en uno angosto las generaciones se escriben con dos cifras para que las etiquetas no se toquen. Sin rótulos de cifra: el tooltip trae el año con sus valores. */
export function opcionRetencionCohortes(tramos: TramoCohortes[], conOficial: boolean, ancho = 0, pandemia: readonly [number, number] | null = null): Opcion {
  type Punto = TramoCohortes["puntos"][number];
  const angosto = ancho > 0 && ancho < 460;
  const puntos: (Punto | null)[] = [];
  const cats: string[] = [];
  tramos.forEach((t, i) => {
    if (i > 0) { puntos.push(null); cats.push(TEXTO_PORTADA.sinCalculoCorto); }
    for (const p of t.puntos) { puntos.push(p); cats.push(angosto ? `’${String(p.cohorte).slice(-2)}` : String(p.cohorte)); }
  });
  const valor = (c: { numerador: number; denominador: number } | null | undefined): number | null => (c && c.denominador > 0 ? c.numerador / c.denominador : null);
  const pocosDe = (p: Punto | null) => p != null && p.neural.denominador > 0 && p.neural.denominador < MIN_CASOS;
  const dato = (p: Punto | null, v: number | null, pocos: boolean) => (p && v != null ? datoPocos(v, pocos) : null);
  const series: Record<string, unknown>[] = [{
    name: "Neural", type: "line", data: puntos.map((p) => dato(p, valor(p?.neural), pocosDe(p))), symbol: "circle", symbolSize: 6, smooth: false, connectNulls: false,
    lineStyle: { width: 2, color: COLOR_NEURAL }, itemStyle: { color: COLOR_NEURAL }, z: 3,
  }];
  if (conOficial) {
    series.push({
      name: "SIES", type: "line", data: puntos.map((p) => dato(p, valor(p?.oficial), pocosDe(p))), symbol: "diamond", symbolSize: 6, smooth: false, connectNulls: false,
      lineStyle: { width: 2, type: "dashed", color: COLOR_SIES }, itemStyle: { color: COLOR_SIES }, z: 2,
    });
  }
  // Pandemia: banda vertical sobre las generaciones del rango (de borde a borde de su casilla), nunca un hueco en la serie.
  const idxPandemia = puntos.flatMap((p, i) => (p && pandemia && p.cohorte >= pandemia[0] && p.cohorte <= pandemia[1] ? [i] : []));
  // La banda va en un eje X de valores oculto, con la misma extensión que las casillas de las categorías (de -0,5 a n - 0,5): un eje de categorías solo
  // admite posiciones enteras (centro de la casilla), y la banda quedaría de un centro a otro en vez de cubrir las dos generaciones.
  const hayBanda = idxPandemia.length > 0;
  if (hayBanda) {
    series.push({
      name: TEXTO_PORTADA.retencion.banda, type: "line", xAxisIndex: 1, data: [], silent: true, tooltip: { show: false },
      markArea: {
        silent: true, itemStyle: { color: PALETA.lineaFuerte },
        label: { show: true, position: "insideTop", color: PALETA.muted, fontSize: 13, formatter: TEXTO_PORTADA.retencion.banda },
        data: [[{ xAxis: Math.min(...idxPandemia) - 0.5 }, { xAxis: Math.max(...idxPandemia) + 0.5 }]],
      },
    });
  }
  const todos = series.flatMap((s) => (s.data as ({ value: number } | null)[]).flatMap((d) => (d ? [d.value] : [])));
  // Eje Y con límites sobre el intervalo (así el máximo no cae entre dos marcas y no se pisan dos rótulos): el paso crece con el rango.
  const bajo = Math.min(0.9, ...todos) - 0.02;
  const alto = Math.max(0.1, ...todos) + 0.02;
  const paso = alto - bajo <= 0.12 ? 0.02 : alto - bajo <= 0.3 ? 0.05 : 0.1;
  const minimo = Math.max(0, Math.round(Math.floor(bajo / paso + 1e-9) * paso * 100) / 100);
  const maximo = Math.min(1, Math.round(Math.ceil(alto / paso - 1e-9) * paso * 100) / 100);
  const fila = (nombre: string, c: { numerador: number; denominador: number } | null | undefined, pocos: boolean) => {
    const v = valor(c);
    return c && v != null ? `${nombre}: ${pc(v)} (${ent(c.numerador)} de ${ent(c.denominador)})${marcaPocos(pocos, c.denominador)}` : `${nombre}: ${SIN_DATO}`;
  };
  const option = {
    animation: false,
    grid: { left: 8, right: 18, top: conOficial ? 34 : 14, bottom: 8, containLabel: true },
    ...(conOficial ? { legend: { top: 0, data: ["Neural", "SIES"] } } : {}),
    tooltip: {
      trigger: "axis",
      formatter: (params: unknown) => {
        const i = (params as { dataIndex: number }[])[0]?.dataIndex ?? -1;
        if (i < 0) return "";
        const p = puntos[i];
        if (!p) return `<strong>${esc(TEXTO_PORTADA.sinCalculo)}</strong>`;
        return [`<strong>Generación ${p.cohorte}</strong>`, fila("Neural", p.neural, pocosDe(p)), ...(conOficial ? [fila("SIES", p.oficial, false)] : [])].join("<br/>");
      },
    },
    xAxis: [{
      type: "category", data: cats, boundaryGap: true,
      axisLabel: { interval: 0, fontSize: 13, lineHeight: 16, formatter: (v: string) => (v === TEXTO_PORTADA.sinCalculoCorto ? v.replace(" ", "\n") : v) },
    }, ...(hayBanda ? [{ type: "value", min: -0.5, max: cats.length - 0.5, show: false }] : [])],
    yAxis: { type: "value", min: minimo, max: maximo, interval: paso, axisLabel: EJE_PCT(0), splitLine: REJILLA },
    series,
  };
  return { option, alto: 230 };
}

/** Tasa de eliminación por año calendario (eliminados ÷ matriculados): una línea; los años sin porcentaje se omiten. La marca del reglamento va solo si ese año está dibujado,
 *  con su rótulo en el extremo de arriba para no tapar la línea. La única cifra rotulada es la del año del resumen (`anioResumen`, el de la cifra principal). `completo` agrega
 *  el nombre del eje; sin él, es el tamaño de la tarjeta. */
export function opcionTasaEliminacion(filas: readonly HistEliminadoAnio[], anioReglamento: number | null, completo: boolean, anioResumen: number | null = null): Opcion {
  const validas = filas.filter((f) => f.pct != null);
  const cats = validas.map((f) => String(f.anio));
  const idxReglamento = anioReglamento == null ? -1 : validas.findIndex((f) => f.anio === anioReglamento);
  const data = validas.map((f) => {
    const base: Record<string, unknown> = { ...datoPocos(f.pct, f.pocos_casos) };
    if (anioResumen != null && f.anio === anioResumen) {
      base.symbolSize = 9;
      base.label = { show: true, position: "top", color: PALETA.neutro, fontSize: 13, fontWeight: 600, formatter: (p: { value: number | null }) => pc(p.value) };
    }
    return base;
  });
  const serie: Record<string, unknown> = {
    name: "Tasa de eliminación", type: "line", data, symbol: "circle", symbolSize: 6, smooth: false,
    lineStyle: { width: 2, color: NARANJA }, itemStyle: { color: NARANJA },
  };
  if (idxReglamento >= 0) {
    serie.markLine = {
      silent: true, symbol: "none", lineStyle: { color: PALETA.tierra, type: "dotted", width: 1.5 },
      label: { formatter: TEXTO_PORTADA.reglamento, color: PALETA.muted, position: "end", align: "right", fontSize: 13 },
      data: [{ xAxis: idxReglamento }],
    };
  }
  const option = {
    animation: false,
    grid: { left: 8, right: 22, top: completo ? 40 : 30, bottom: 8, containLabel: true },
    tooltip: {
      trigger: "axis",
      formatter: (params: unknown) => {
        const f = validas[(params as { dataIndex: number }[])[0]?.dataIndex ?? -1];
        if (!f) return "";
        const filasTip = [`<strong>${f.anio}</strong>`, `${pc(f.pct)}${marcaPocos(f.pocos_casos, f.eliminados)}`];
        filasTip.push(f.matriculados == null ? `${ent(f.eliminados)} eliminados` : `${ent(f.eliminados)} eliminados de ${ent(f.matriculados)} matriculados`);
        return filasTip.join("<br/>");
      },
    },
    xAxis: { type: "category", data: cats, boundaryGap: false },
    yAxis: { type: "value", min: 0, max: (v: { max: number }) => Math.max(0.02, v.max * 1.35), axisLabel: EJE_PCT(1), splitLine: REJILLA,
      ...(completo ? { name: "% eliminado de los matriculados", nameLocation: "end", nameGap: 10, nameTextStyle: { align: "left" } } : {}) },
    series: [serie],
  };
  return { option, alto: completo ? 270 : 230 };
}
