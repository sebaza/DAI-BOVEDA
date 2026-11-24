"use client";

// «Histórico»: el puente entre dos cifras (SIES → Neural, o las entradas → la base del modelo) como escalones de barras en un SVG propio.
// Las barras tienen largo honesto (escala desde 0 hasta el mayor total corrido); el texto usa colores de texto, nunca el de la serie.
import type { HistCuadre } from "../lib/neural";
import { pasosPuente, lineasCuadre, type PasoPuente } from "../lib/neuralHistoricoResumen";
import { HISTORICO_TEXTOS as TX, llenar } from "../lib/neuralLenguaSimple";
import { COLOR_NEURAL, COLOR_SIES } from "../lib/paletaHistorico";
import { PALETA } from "../lib/paleta";
import { MarcoGrafico, entero, pct } from "./NeuralUI";

const ALTO_BARRA = 14;
const HUECO = 10; // espacio bajo cada barra, por donde baja el conector
const MARGEN = 96; // la barra más larga llega al 96 % del ancho: nunca toca el borde

const MENOS = "−";
const conSigno = (v: number): string => (v > 0 ? `+${entero(v)}` : v < 0 ? `${MENOS}${entero(-v)}` : entero(v));

/** La frase de un escalón: el inicio y el fin llevan su etiqueta; un tramo dice en palabras quién cuenta más (con el n sin signo). */
function textoPaso(p: PasoPuente): string {
  const x = TX.secciones.cuadre.puente;
  if (p.tipo !== "tramo") return p.etiqueta;
  return llenar(p.n >= 0 ? x.neuralMas : x.siesMas, { n: entero(Math.abs(p.n)), etiqueta: p.etiqueta });
}

const LINEA_CONECTOR = { stroke: PALETA.muted, strokeOpacity: 0.6, strokeWidth: 1, strokeDasharray: "3 3" } as const;

/** Puente de pasos: una fila por escalón (etiqueta y valor con signo en HTML, para que el texto no escale; la barra en un SVG de ancho completo). Un conector
 *  punteado baja del extremo de cada barra hasta el inicio de la siguiente. */
export function Puente({ pasos, titulo, unidad }: { pasos: PasoPuente[]; titulo: string; unidad: string }) {
  if (pasos.length === 0) return null;
  const t = TX.secciones.cuadre.puente;

  // Total corrido tras cada paso.
  let corrido = 0;
  const filas = pasos.map((p) => {
    const antes = corrido;
    corrido = p.tipo === "tramo" ? corrido + p.n : p.n;
    return { p, antes, despues: corrido };
  });
  const max = Math.max(1, ...filas.flatMap((f) => [f.antes, f.despues]));
  const pc = (v: number) => (Math.max(0, v) / max) * MARGEN;

  const inicio = pasos[0];
  const fin = pasos[pasos.length - 1];
  const aria = llenar(t.descripcion, { titulo, de: entero(inicio.n), a: entero(fin.n), unidad, inicio: inicio.etiqueta, fin: fin.etiqueta });
  const datos = {
    columnas: [t.columnas.paso, t.columnas.cantidad],
    filas: pasos.map((p) => [p.etiqueta, p.tipo === "tramo" ? conSigno(p.n) : entero(p.n)] as (string | number)[]),
  };

  return (
    <MarcoGrafico datos={datos}>
      <div role="img" aria-label={aria} className="max-w-xl">
        {filas.map((f, i) => {
          const color = f.p.tipo === "inicio" ? COLOR_SIES : f.p.tipo === "fin" ? COLOR_NEURAL : PALETA.neutro;
          const valor = f.p.tipo === "tramo" ? conSigno(f.p.n) : entero(f.p.n);
          const x0 = pc(f.p.tipo === "tramo" ? Math.min(f.antes, f.despues) : 0);
          const x1 = pc(f.p.tipo === "tramo" ? Math.max(f.antes, f.despues) : f.despues);
          const ultima = i === filas.length - 1;
          return (
            <div key={`${f.p.clave}-${i}`} className="relative">
              {i > 0 ? (
                <svg aria-hidden className="absolute left-0 top-0 w-full" style={{ height: `calc(100% - ${ALTO_BARRA + HUECO}px)` }}>
                  <line x1={`${pc(f.antes)}%`} x2={`${pc(f.antes)}%`} y1="0" y2="100%" {...LINEA_CONECTOR} />
                </svg>
              ) : null}
              <div className="relative flex items-baseline justify-between gap-3 pt-1 text-sm leading-5">
                <span className="min-w-0 text-[var(--portal-muted)] [overflow-wrap:anywhere]">{textoPaso(f.p)}</span>
                <span className="shrink-0 pr-[4%] font-semibold tabular-nums text-[var(--portal-fg)]">{valor}</span>
              </div>
              <svg aria-hidden className="block w-full" height={ALTO_BARRA} style={{ marginTop: 2 }}>
                <rect x={`${x0}%`} y="0" width={`${x1 - x0}%`} height={ALTO_BARRA} rx={4} ry={4} fill={color} style={{ width: `max(2px, ${x1 - x0}%)` }} />
              </svg>
              <div style={{ height: HUECO }} />
              {!ultima ? (
                <svg aria-hidden className="absolute bottom-0 left-0 w-full" height={HUECO}>
                  <line x1={`${pc(f.despues)}%`} x2={`${pc(f.despues)}%`} y1="0" y2="100%" {...LINEA_CONECTOR} />
                </svg>
              ) : null}
            </div>
          );
        })}
      </div>
    </MarcoGrafico>
  );
}

/** Un cuadre: con cifra oficial, su puente SIES → Neural, las tasas y «Cómo se calcula»; sin ella, las líneas de texto de siempre. */
export function PuenteCuadre({ c, esUcn }: { c: HistCuadre; esUcn: boolean }) {
  const t = TX.secciones.cuadre;
  const pasos = c.nivel_oficial === "ucn" && !esUcn ? null : pasosPuente(c);
  const lineas = lineasCuadre(c, esUcn);
  // El puente ya muestra la diferencia (con el signo de Neural): el detalle deja la cifra oficial, la de Neural y la nota de titulación (la diferencia es la tercera línea).
  const detalle = lineas.filter((_, j) => j !== 2);
  if (!pasos) {
    return <div className="min-w-0 space-y-0.5 [overflow-wrap:anywhere]">{lineas.map((l, j) => <p key={j}>{l}</p>)}</div>;
  }
  const indicador = t.indicadores[c.indicador] ?? c.indicador;
  const conTasa = c.indicador !== "matricula_pregrado" && c.oficial?.pct != null && c.neural.pct != null;
  return (
    <div className="min-w-0 space-y-1 [overflow-wrap:anywhere]">
      <p className="font-medium text-[var(--portal-fg)]">{`${indicador}, ${c.periodo}`}</p>
      <Puente pasos={pasos} titulo={`${indicador}, ${c.periodo}`} unidad={c.indicador === "matricula_pregrado" ? t.puente.unidadMatriculados : t.puente.unidadIngresos} />
      {conTasa ? <p>{llenar(t.puente.tasas, { oficial: pct(c.oficial?.pct), neural: pct(c.neural.pct) })}</p> : null}
      <details>
        <summary className="min-h-11 cursor-pointer py-3 font-medium focus-visible:outline focus-visible:outline-2 focus-visible:outline-[var(--ucn-azul-claro)]">{t.puente.detalle}</summary>
        <div className="space-y-0.5">
          {detalle.map((l, j) => <p key={j}>{l}</p>)}
          <p>{c.fuente}</p>
        </div>
      </details>
    </div>
  );
}
