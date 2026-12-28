"use client";

// «Cohortes»: qué pasaría, año a año, con los estudiantes que siguen de la generación elegida. Los números vienen del servidor
// (`egreso.perspectiva`, modelo T3 de riesgos competitivos, con rango); aquí solo se ordenan y se dibujan. Nunca hay cifras por estudiante.
import { type ReactNode } from "react";

import type { ProyeccionVista } from "../lib/neural";
import { opcionPerspectiva } from "../lib/neuralGraficosPerspectiva";
import { PERSPECTIVA_TEXTOS as TX, llenar, periodoLegible } from "../lib/neuralLenguaSimple";
import { filasPerspectiva, hastaAnio, perspectivaDeGeneracion, type CifraAnio } from "../lib/neuralPerspectiva";
import { EChartsChart } from "./EChartsChart";
import { NeuralModeloEtiqueta, PoblacionContext, textoPoblacion } from "./NeuralModeloEtiqueta";
import { CARD, LeyendaPocosCasos, MarcoGrafico, PocosCasos, Titulo, entero, useAncho, type DatosGrafico, type EstadoCarga } from "./NeuralUI";

const celda = (c: CifraAnio) =>
  `${entero(Math.round(c.esperados))} (${c.lo == null || c.hi == null ? TX.sinRango : llenar(TX.rango, { lo: entero(Math.round(c.lo)), hi: entero(Math.round(c.hi)) })})`;

/** Una línea apagada en lugar del bloque (sin proyección, sin estudiantes actuales o sin modelo para esa generación). */
function Apagado({ children }: { children: ReactNode }) {
  return (
    <section className={CARD} aria-label={TX.titulo}>
      <Titulo nivel={2}>{TX.titulo}</Titulo>
      <p className="text-sm leading-6 text-[var(--portal-muted)]">{children}</p>
    </section>
  );
}

export function NeuralPerspectivaGeneracion({ proy, cohorte }: { proy: EstadoCarga<ProyeccionVista>; cohorte: number }) {
  if (proy.fase === "cargando") return <Apagado>{TX.cargando}</Apagado>;
  if (proy.fase === "error") return <Apagado>{TX.noDisponible}</Apagado>;
  const d = proy.datos;
  if (!d.disponible) return <Apagado>{TX.sinProyeccion}</Apagado>;
  const p = perspectivaDeGeneracion(d, cohorte);
  if (p === null) {
    const proyectadas = (d.egreso?.perspectiva ?? []).map((x) => Number(x.cohorte)).filter(Number.isFinite);
    const desde = proyectadas.length ? Math.min(...proyectadas) : null;
    return <Apagado>{desde !== null && cohorte < desde ? llenar(TX.sinModelo, { cohorte: String(cohorte), desde: String(desde) }) : llenar(TX.sinVigentes, { cohorte: String(cohorte) })}</Apagado>;
  }
  return <Perspectiva d={d} p={p} />;
}

function Perspectiva({ d, p }: { d: ProyeccionVista; p: NonNullable<ReturnType<typeof perspectivaDeGeneracion>> }) {
  const [ref, ancho] = useAncho<HTMLDivElement>();
  const filas = filasPerspectiva(p);
  const g = opcionPerspectiva(filas, ancho);
  const ultimo = hastaAnio(p);
  const datos: DatosGrafico = {
    columnas: [TX.columnas.anio, TX.columnas.egresados, TX.columnas.salidas, TX.columnas.siguen, TX.columnas.total],
    filas: filas.map((f) => [String(f.anio), celda(f.egresados), celda(f.salidas), celda(f.siguen), f.n]),
    columnaN: 4, unidad: "estudiantes",
  };
  return (
    <PoblacionContext.Provider value={textoPoblacion(d.filtro, d.programa)}>
      <section className={CARD} aria-label={TX.titulo}>
        <Titulo nivel={2} sub={llenar(TX.intro, { n: entero(p.n), cohorte: String(p.cohorte), corte: d.corte ? periodoLegible(d.corte) : "el corte" })}>{TX.titulo}</Titulo>
        <p className="mb-2 max-w-3xl text-sm leading-6 text-[var(--portal-fg)]">{TX.aclaracion}</p>
        {p.pocos_casos ? <div className="mb-2"><PocosCasos /></div> : null}
        <div ref={ref} className="min-w-0">
          <MarcoGrafico descripcion={TX.descripcion} datos={datos}>
            <EChartsChart option={g.option} height={g.alto} ariaLabel={TX.aria} />
          </MarcoGrafico>
        </div>
        {p.pocos_casos ? <div className="mt-2"><LeyendaPocosCasos grafico /></div> : null}
        <p className="mt-2 max-w-3xl text-xs leading-5 text-[var(--portal-muted)]">{TX.primerAnio}{ultimo ? ` ${llenar(TX.hasta, { anio: String(ultimo) })}` : ""}</p>
        <NeuralModeloEtiqueta bloque={{ modelo: p.modelo, modelos: null, modelo_no_identificado: p.modelo_no_identificado }} />
      </section>
    </PoblacionContext.Provider>
  );
}
