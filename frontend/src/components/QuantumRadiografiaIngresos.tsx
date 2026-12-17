"use client";

// «Cuánto paga esa generación y quién lo paga»: la misma generación de la tarjeta del motor (como porcentaje de los ingresos base o a su tamaño real, según el selector de la sección), en pesos. Vista principal: el flujo del arancel
// facturado hacia sus destinos (quién paga y lo que la UCN no percibe), con el escenario en el alto de cada destino y la base como línea punteada; debajo, la tira «Composición del arancel facturado (%)». Una frase sobre el dibujo dice qué muestra.
// Presentacional: el dibujo es SVG sin animación; los mismos números (y los de cada semestre) están en las tablas plegadas. Monto facturado, no recaudado.
import { useMemo } from "react";

import type { ResultadoRadiografia } from "../lib/quantum";
import { PALETA } from "../lib/paleta";
import { CARACTER_FLUJO, COLOR_CASCADA, DISENO_FLUJO, DISENO_TIRA, colorTexto, construirFlujo, envolverTexto, geometriaFlujo, ladosFlujo, leyendaFlujo, lineasOrigen, composicionArancel, tablaFlujo, textoAriaFlujo, textoAriaComposicion, tituloTira, type Flujo, type ComposicionArancel } from "../lib/quantumFlujo";
import { cifraMonto, cifraTabla, descripcionCohorte, type ModoCohorte, type TablaTexto } from "../lib/quantumRadiografia";
import { fraseIngresos, lineaIngresos, tablaIngresos, tablaNoPercibido, tarjetasIngresos, textoPieIngresos, textosAvisosIngresos } from "../lib/quantumRadiografiaIngresos";
import { QUANTUM_TEXTOS } from "../lib/quantumTextos";
import { CARD, FILA, TablaScroll, TD, TH, useAncho } from "./NeuralUI";
import { EncabezadoTarjeta, LineaCifras } from "./QuantumRadiografia";

const TX = QUANTUM_TEXTOS.radiografiaIngresos;
const NOMBRES = QUANTUM_TEXTOS.ingresos.pagadores as Record<string, string>;
const nombrePagador = (p: string): string => NOMBRES[p] ?? p;
/** Rampa de opacidad al recalcular (sin salto); se detiene con movimiento reducido. */
const opacidadCarga = (cargando: boolean): string => `${cargando ? "opacity-50" : "opacity-100"} transition-opacity duration-200 motion-reduce:transition-none`;
const TEXTO = { fontFamily: "Public Sans, system-ui, sans-serif", fontSize: 13 } as const;

function Tabla({ titulo, tabla, etiqueta, minimo = "40rem" }: { titulo: string; tabla: TablaTexto; etiqueta: string; minimo?: string }) {
  return (
    <div className="space-y-2">
      <p className="text-sm font-medium text-[var(--portal-fg)]">{titulo}</p>
      <TablaScroll etiqueta={etiqueta}>
        <table className="w-full border-collapse" style={{ minWidth: minimo }}>
          <thead>
            <tr>{tabla.columnas.map((c, i) => <th key={c} scope="col" className={`${TH} ${i === 0 ? "" : "text-right"}`}>{c}</th>)}</tr>
          </thead>
          <tbody>
            {tabla.filas.map((f) => (
              <tr key={f[0]} className={FILA}>
                {f.map((v, i) => i === 0
                  ? <th key={i} scope="row" className={`${TD} text-left font-medium`}>{v}</th>
                  : <td key={i} className={`${TD} text-right tabular-nums`}>{v}</td>)}
              </tr>
            ))}
          </tbody>
        </table>
      </TablaScroll>
    </div>
  );
}

const FLUJO = TX.flujo;
const colorDelta = (signo: number): string => (signo > 0 ? PALETA.azulClaro : PALETA.adversoClaro);
const esNoPercibido = (id: string): boolean => id === "noPercibido";
const relleno = (id: string, color: string): string => (esNoPercibido(id) ? COLOR_CASCADA.resta : color);

function DibujoFlujo({ flujo, ancho, cohorte }: { flujo: Flujo; ancho: number; cohorte: string }) {
  const modo = flujo.modo ?? "reales";
  const g = useMemo(() => geometriaFlujo(flujo, ancho), [flujo, ancho]);
  const D = DISENO_FLUJO;
  const o = g.origen;
  const lineas = lineasOrigen(o, g.anchoIzq);
  const yTexto = o.y + o.alto / 2 - (lineas.length * D.lineaAlto) / 2 + 12;
  // En la disposición estrecha la unidad va bajo el dibujo, en texto corrido: a la izquierda no hay lugar sin tapar las cintas.
  const unidad = g.estrecho ? [] : envolverTexto(flujo.unidad, Math.floor(g.anchoIzq / CARACTER_FLUJO));
  return (
    <svg role="img" aria-label={textoAriaFlujo(flujo, cohorte)} width={g.ancho} height={g.alto} viewBox={`0 0 ${g.ancho} ${g.alto}`} style={TEXTO} className="block max-w-none">
      {g.cintas.map((c) => <path key={c.id} d={c.d} fill={relleno(c.id, c.color)} fillOpacity={esNoPercibido(c.id) ? 1 : 0.35} />)}
      <rect x={o.x} y={o.y} width={o.ancho} height={o.alto} fill={COLOR_CASCADA.total} />
      <text textAnchor="end" fill={PALETA.fg}>
        {lineas.map((l, k) => <tspan key={k} x={o.x - D.sepEtiqueta} y={yTexto + k * D.lineaAlto} fontWeight={l.tipo === "monto" ? 600 : 400} fill={l.tipo === "base" ? PALETA.muted : PALETA.fg}>{l.texto}</tspan>)}
      </text>
      <text fill={PALETA.muted}>{unidad.map((l, k) => <tspan key={k} x={0} y={g.alto - 4 - (unidad.length - 1 - k) * D.lineaAlto}>{l}</tspan>)}</text>
      {g.nodos.map((n) => {
        const d = flujo.destinos.find((x) => x.id === n.id)!;
        return (
          <g key={n.id}>
            <title>{`${d.etiqueta}: ${cifraTabla(d.base, modo)} → ${cifraMonto(d.escenario, modo)}${d.etiquetaDelta ? ` (${d.etiquetaDelta})` : ""}`}</title>
            <rect x={n.x} y={n.y} width={n.ancho} height={n.alto} fill={relleno(n.id, n.color)} stroke={esNoPercibido(n.id) ? COLOR_CASCADA.restaBorde : "none"} strokeWidth={esNoPercibido(n.id) ? 1 : 0} />
            <line x1={n.x - 3} x2={n.x + n.ancho + 3} y1={n.yBase} y2={n.yBase} stroke={PALETA.fg} strokeWidth={1.5} strokeDasharray="3 2" />
          </g>
        );
      })}
      {g.etiquetas.map((e) => {
        const arriba = e.y - e.alto / 2;
        const base1 = arriba + 12;
        return (
          <g key={e.id}>
            {/* La muestra del color del nodo: la etiqueta puede no quedar justo frente a él. */}
            <rect x={e.xMuestra} y={base1 - 9} width={9} height={9} fill={relleno(e.id, g.nodos.find((n) => n.id === e.id)!.color)} stroke={esNoPercibido(e.id) ? COLOR_CASCADA.restaBorde : "none"} strokeWidth={esNoPercibido(e.id) ? 1 : 0} />
            {e.lineas === 1 ? (
              <text x={e.x} y={base1} fill={PALETA.fg}><tspan fontWeight={600}>{e.nombre}</tspan><tspan dx={8} fill={PALETA.muted}>{e.monto}</tspan></text>
            ) : (
              <text x={e.x} fill={PALETA.fg}>
                {e.nombreLineas.map((l, k) => <tspan key={k} x={e.x} y={base1 + k * D.lineaAlto} fontWeight={600}>{l}</tspan>)}
                <tspan x={e.x} y={base1 + e.nombreLineas.length * D.lineaAlto} fill={PALETA.muted}>{e.monto}</tspan>
                {e.delta && !e.deltaAparte ? <tspan dx={8} fill={colorDelta(e.signo)}>{e.delta}</tspan> : null}
                {e.delta && e.deltaAparte ? <tspan x={e.x} y={base1 + (e.nombreLineas.length + 1) * D.lineaAlto} fill={colorDelta(e.signo)}>{e.delta}</tspan> : null}
              </text>
            )}
          </g>
        );
      })}
    </svg>
  );
}

const ALTO_BARRA = 18;
function DibujoTira({ tira, ancho }: { tira: ComposicionArancel; ancho: number }) {
  const T = FLUJO.composicion;
  const D = DISENO_TIRA;
  const x0 = tira.mostrarBase ? D.anchoRotulo : 0;
  const titulo = tituloTira(ancho);
  const yBase = 20 + (titulo.length - 1) * DISENO_FLUJO.lineaAlto;
  const yEsc = tira.mostrarBase ? yBase + 12 : yBase;
  const alto = yEsc + ALTO_BARRA + 4;
  // "Same composition" goes below with the rest: beside the title the two texts overlapped in a narrow card.
  const pie = [tira.resto, tira.mostrarBase ? "" : T.mismaComposicion].filter(Boolean).join(" · ");
  return (
    <>
    <svg role="img" aria-label={textoAriaComposicion(tira)} width={ancho} height={alto} viewBox={`0 0 ${ancho} ${alto}`} style={TEXTO} className="block max-w-none">
      <text fill={PALETA.fg} fontWeight={600}>{titulo.map((l, k) => <tspan key={k} x={0} y={12 + k * DISENO_FLUJO.lineaAlto}>{l}</tspan>)}</text>
      {tira.mostrarBase ? (
        <g>
          <text x={0} y={yBase + 9} fill={PALETA.muted}>{T.base}</text>
          {tira.base.map((s) => <rect key={s.id} x={x0 + s.x} y={yBase} width={s.ancho} height={8} fill={s.color} stroke={PALETA.panel} strokeWidth={0.5} />)}
          <text x={0} y={yEsc + 14} fill={PALETA.fg}>{T.escenario}</text>
        </g>
      ) : null}
      {tira.escenario.map((s) => (
        <g key={s.id}>
          <title>{s.texto}</title>
          <rect x={x0 + s.x} y={yEsc} width={s.ancho} height={ALTO_BARRA} fill={relleno(s.id, s.color)} stroke={esNoPercibido(s.id) ? COLOR_CASCADA.restaBorde : PALETA.panel} strokeWidth={esNoPercibido(s.id) ? 1 : 0.5} />
          {s.dentro ? <text x={x0 + s.x + s.ancho / 2} y={yEsc + 13.5} textAnchor="middle" fill={esNoPercibido(s.id) ? PALETA.fg : colorTexto(s.color)}>{s.texto}</text> : null}
        </g>
      ))}
    </svg>
    {/* What does not fit inside a segment goes in plain text, which wraps instead of being cut at the edge of the drawing. */}
    {pie ? <p aria-hidden="true" className="mt-1 text-[13px] leading-snug" style={{ color: PALETA.muted, paddingLeft: x0 }}>{pie}</p> : null}
    </>
  );
}

export function QuantumRadiografiaIngresos({ rad, anioReferencia, cargando, modo, tamanoCohorte }: { rad: NonNullable<ResultadoRadiografia["ingresos"]>; anioReferencia: number; cargando: boolean; modo: ModoCohorte; tamanoCohorte: number }) {
  const [medida, ancho] = useAncho<HTMLDivElement>();
  const frase = useMemo(() => fraseIngresos(rad, modo), [rad, modo]);
  const linea = useMemo(() => lineaIngresos(tarjetasIngresos(rad, nombrePagador, modo)), [rad, modo]);
  const flujo = useMemo(() => construirFlujo(rad, nombrePagador, modo), [rad, modo]);
  const tira = useMemo(() => composicionArancel(flujo, Math.max(ancho, DISENO_FLUJO.anchoMinimo)), [flujo, ancho]);
  const ingreso = useMemo(() => tablaIngresos(rad, nombrePagador, modo), [rad, modo]);
  const noPercibido = useMemo(() => tablaNoPercibido(rad, nombrePagador, modo), [rad, modo]);
  const tablaPasos = useMemo(() => tablaFlujo(flujo), [flujo]);
  const leyenda = useMemo(() => leyendaFlujo(flujo), [flujo]);
  const avisos = textosAvisosIngresos(rad.avisos);
  const cohorte = descripcionCohorte(modo, tamanoCohorte, anioReferencia);
  const anchoDibujo = Math.max(ancho, DISENO_FLUJO.anchoMinimo);
  return (
    <section className={`${CARD} flex h-full min-w-0 flex-col gap-2.5 ${opacidadCarga(cargando)}`} aria-label={TX.titulo} aria-busy={cargando}>
      <EncabezadoTarjeta titulo={TX.titulo} leyenda={leyenda} />
      {frase ? <p className="text-sm leading-6 text-[var(--portal-fg)]">{frase}</p> : null}
      <figure className="m-0 flex-1 space-y-2 rounded-md border border-[var(--boveda-linea)] bg-black/10 p-2">
        <div ref={medida} className="space-y-2 overflow-x-auto">
          {flujo.destinos.length > 0 ? (
            <>
              <DibujoFlujo flujo={flujo} ancho={ancho} cohorte={cohorte} />
              {ladosFlujo(anchoDibujo).estrecho ? <p className="text-[13px] leading-snug" style={{ color: PALETA.muted }}>{flujo.unidad}</p> : null}
              <DibujoTira tira={tira} ancho={anchoDibujo} />
            </>
          ) : <p className="p-3 text-sm text-[var(--portal-muted)]">{FLUJO.sinDatos}</p>}
        </div>
      </figure>
      <LineaCifras items={linea} etiqueta={TX.titulo} />
      <details className="rounded-md border border-[var(--boveda-linea)] px-3 py-2">
        <summary className="min-h-8 cursor-pointer text-sm font-semibold text-[var(--portal-fg)]">{TX.tablaTitulo}</summary>
        <div className="mt-3 space-y-4">
          <p className="text-sm leading-6 text-[var(--portal-muted)]">{textoPieIngresos(rad, anioReferencia, modo, tamanoCohorte)}</p>
          {avisos.length > 0 ? <ul className="list-disc space-y-1 pl-5 text-sm leading-6 text-[var(--portal-muted)]" aria-label={TX.notas}>{avisos.map((a) => <li key={a}>{a}</li>)}</ul> : null}
          <Tabla titulo={modo === "reales" ? FLUJO.tablaTitulo : FLUJO.tablaTituloPorcentaje} tabla={tablaPasos} etiqueta={FLUJO.tablaAria} minimo="28rem" />
          <Tabla titulo={modo === "reales" ? TX.tablaIngresoTitulo : TX.tablaIngresoTituloPorcentaje} tabla={ingreso} etiqueta={TX.tablaAria} />
          <Tabla titulo={modo === "reales" ? TX.tablaNoPercibidoTitulo : TX.tablaNoPercibidoTituloPorcentaje} tabla={noPercibido} etiqueta={TX.tablaAria} />
        </div>
      </details>
    </section>
  );
}
