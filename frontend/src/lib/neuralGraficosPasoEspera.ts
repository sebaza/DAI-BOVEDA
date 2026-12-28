// Colores del gráfico «Pasó / se espera» (que se dibuja en HTML) y la opción de ECharts de las barras apiladas por generación de la «Trayectoria de una generación» del Histórico. Los datos ya vienen en proporciones; aquí no se calcula nada nuevo.
// Un solo eje (0 a 100 %), cuadrícula discreta, color por entidad (lo observado en azul, lo esperado en ámbar, lo habitual en el color del texto) y el texto
// nunca lleva el color de la serie. Solo tema oscuro, igual que el resto de la aplicación.
import type { HistGeneracionFila } from "./neural";
import { esc } from "./neuralGraficos";
import { etiquetaGeneracion, notaObservacionGeneracion, partesGeneraciones, type ParteGeneracion } from "./neuralGeneraciones";
import { HISTORICO_TEXTOS, PASO_ESPERA_TEXTOS as TX, llenar } from "./neuralLenguaSimple";
import { PALETA } from "./paleta";
import { COLOR_MATRICULADOS, COLOR_TAREA, colorParteGeneracion } from "./paletaHistorico";

type Opcion = { option: Record<string, unknown>; alto: number };

const coma = (v: number, dec = 1) => v.toLocaleString("es-CL", { minimumFractionDigits: dec, maximumFractionDigits: dec });
const pc = (v: number | null | undefined, dec = 1) => (v == null ? "—" : `${coma(v * 100, dec)} %`);
const ent = (v: number) => Math.round(v).toLocaleString("es-CL");
const EJE_PCT = { formatter: (v: number) => `${coma(v * 100, 0)} %` };
const REJILLA = { lineStyle: { color: PALETA.linea } };

/** What happened takes the colour of its outcome; what is expected is light neutral and what is usual, grey. */
export const COLOR_ESPERADO: string = PALETA.fg;
export const COLOR_HABITUAL: string = PALETA.muted;
/** Row ids start with the task («t3_nominal»); row t1 counts who stayed, so it is the enrolled colour. */
export const colorPaso = (id: string): string =>
  id.startsWith("t1") ? COLOR_MATRICULADOS : COLOR_TAREA[id.slice(0, 2) as keyof typeof COLOR_TAREA] ?? PALETA.neutro;

/** Color de una parte: las del embudo usan el de la portada; las tres de quien aún no tiene egreso, salida ni cambio (generaciones en curso) y «sin información» van en neutros. */
const colorParte = (k: ParteGeneracion): string => colorParteGeneracion(k);

/** Una barra apilada al 100 % por generación de ingreso (de la más antigua a la más nueva), con las mismas partes, colores y orden que la barra del embudo de la portada.
 *  Entran todas las generaciones: la que sigue en curso lleva «(en curso)» y muestra lo observado hasta el corte, con tres partes para lo que aún no tiene salida, egreso ni cambio: matriculado dentro del plazo, sobre el plazo y sin matrícula (no se
 *  extrapola ni se rellena con ceros). Solo se dibujan (y entran a la leyenda) las partes que alguna generación tiene. */
export function opcionGeneracionesApiladas(filas: readonly HistGeneracionFila[]): Opcion {
  const x = HISTORICO_TEXTOS.secciones.trayectoria;
  const claves = partesGeneraciones(filas);
  const nombre = (k: ParteGeneracion) => x.partes[k] ?? k;
  // En el eje la marca va en una segunda línea («2022» / «(en curso)») para que las doce etiquetas quepan sin que ECharts oculte ninguna.
  const cats = filas.map((f) => etiquetaGeneracion(f).split(" (").join("\n("));
  const arriba = claves.length > 5 ? 100 : 78;
  const option = {
    animation: false,
    grid: { left: 8, right: 12, top: arriba, bottom: 8, containLabel: true },
    legend: { top: 0, data: claves.map(nombre), itemWidth: 14, itemHeight: 10, textStyle: { fontSize: 13 } },
    tooltip: {
      trigger: "axis", axisPointer: { type: "shadow" },
      formatter: (params: unknown) => {
        const f = filas[(params as { dataIndex: number }[])[0]?.dataIndex ?? -1];
        if (!f) return "";
        const nota = notaObservacionGeneracion(f);
        return [`<strong>${esc(TX.trayectoriaGeneracion)} ${f.cohorte}</strong> · ${ent(f.n)} ${esc(TX.trayectoriaTablaN.toLowerCase())}`, ...(nota ? [esc(nota)] : []), ...claves.map((k) => {
          const v = f.resultado[k] ?? 0;
          return `${esc(nombre(k))}: ${ent(v)} (${pc(f.n > 0 ? v / f.n : 0)})`;
        })].join("<br/>");
      },
    },
    xAxis: { type: "category", data: cats, axisTick: { show: false }, axisLabel: { interval: 0, fontSize: 13 } },
    yAxis: { type: "value", min: 0, max: 1, interval: 0.25, axisLabel: EJE_PCT, splitLine: REJILLA },
    series: claves.map((k) => ({
      name: nombre(k), type: "bar", stack: "total", barMaxWidth: 44, itemStyle: { color: colorParte(k), borderColor: PALETA.panel, borderWidth: 1 },
      data: filas.map((f) => (f.n > 0 ? (f.resultado[k] ?? 0) / f.n : 0)),
    })),
  };
  return { option, alto: claves.length > 5 ? 360 : 330 };
}
