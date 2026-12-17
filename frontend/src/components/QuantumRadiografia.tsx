"use client";

// Tarjeta «Cuántos siguen y cuántos salen en cada semestre»: una sola generación (como porcentaje de los ingresos base o a su tamaño real, según el selector de la sección
// «El recorrido de una generación») recorre los semestres con las tasas reales de la versión de datos, base contra escenario. Una frase sobre el dibujo dice qué muestra.
// Presentacional: el dibujo es SVG sin animación; la misma información está en las tablas plegadas.
import { useMemo, type ReactNode } from "react";

import type { ResultadoRadiografia } from "../lib/quantum";
import { formatoCifra } from "../lib/quantum";
import { PALETA } from "../lib/paleta";
import {
  COLOR_DESENLACE, DESENLACES, DISENO, anchoColumna, cifraPersonas, etiquetaDesenlace, fraseMotor, geometria, leyendaMotor, lineaMotor, listaPalancas, marcaEje, rotuloSemestre, tablaPersonas, tablaTasas, tablaTotales, textoAria, textoCola,
  textoPie, textosAvisos, tituloEje, ubicacionEjes, type ColumnaDibujo, type Geometria, type ItemLeyenda, type ItemLinea, type ModoCohorte, type TablaTexto,
} from "../lib/quantumRadiografia";
import { QUANTUM_TEXTOS } from "../lib/quantumTextos";
import { CARD, FILA, TablaScroll, TD, TH, useAncho } from "./NeuralUI";

const TX = QUANTUM_TEXTOS.radiografia;
const MODOS: readonly ModoCohorte[] = ["porcentaje", "reales"];
/** Rampa de opacidad al recalcular (sin salto); se detiene con movimiento reducido. */
const opacidadCarga = (cargando: boolean): string => `${cargando ? "opacity-50" : "opacity-100"} transition-opacity duration-200 motion-reduce:transition-none`;
const TEXTO = { fontFamily: "Public Sans, system-ui, sans-serif", fontSize: 13 } as const;

/** Las cifras de una radiografía en una sola línea («Semestres matriculados 600 → 630 +30 (+5,0 %)»); la diferencia solo aparece donde la hay, con su signo y un color por signo, sin paréntesis de más. */
export function LineaCifras({ items, etiqueta }: { items: readonly ItemLinea[]; etiqueta: string }) {
  return (
    <ul aria-label={etiqueta} className="m-0 flex list-none flex-wrap items-baseline gap-x-2 gap-y-0.5 p-0 text-sm leading-6 text-[var(--portal-fg)]">
      {items.map((i, k) => (
        <li key={i.id} title={i.ayuda} className="min-w-0">
          <span className="text-[var(--portal-muted)]">{i.etiqueta}</span>{" "}
          <span className="font-semibold tabular-nums">{i.signo === 0 && i.base === i.escenario ? i.base : `${i.base} ${TX.flecha} ${i.escenario}`}</span>
          {i.diferencia ? <span className={`tabular-nums ${i.signo > 0 ? "text-[var(--ucn-azul-claro)]" : "text-ucn-tierra-clara"}`}> {i.diferencia}</span> : null}
          {i.ayuda ? <span className="sr-only">, {i.ayuda}</span> : null}
          {k < items.length - 1 ? <span aria-hidden="true" className="pl-2 text-[var(--portal-muted)]">·</span> : null}
        </li>
      ))}
    </ul>
  );
}

function Tabla({ titulo, tabla, etiqueta }: { titulo: string; tabla: TablaTexto; etiqueta: string }) {
  return (
    <div className="space-y-2">
      <p className="text-sm font-medium text-[var(--portal-fg)]">{titulo}</p>
      <TablaScroll etiqueta={etiqueta}>
        <table className="w-full min-w-[40rem] border-collapse">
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

function Columna({ c, titulo }: { c: ColumnaDibujo; titulo: string }) {
  const a = c.arriba;
  const conBigote = c.rango;
  return (
    <g>
      <title>{titulo}</title>
      {c.accion ? <rect x={c.x} y={DISENO.margenSup - 4} width={DISENO.colAncho} height={DISENO.altoArriba + DISENO.altoEtiquetas + DISENO.altoAbajo + 4} fill={PALETA.alertaBaja} /> : null}
      <rect x={c.xBarra} y={a.yEscenario} width={c.anchoBarra} height={a.altoEscenario} fill={PALETA.azul} />
      <rect x={c.xBarra} y={a.yBase} width={c.anchoBarra} height={a.altoBase} fill="none" stroke={PALETA.fg} strokeWidth={1.5} strokeDasharray="3 2" />
      {conBigote ? (
        <g stroke={PALETA.fg} strokeWidth={1.5}>
          <line x1={c.centro} x2={c.centro} y1={a.yP95} y2={a.yP5} />
          <line x1={c.centro - 3} x2={c.centro + 3} y1={a.yP95} y2={a.yP95} />
          <line x1={c.centro - 3} x2={c.centro + 3} y1={a.yP5} y2={a.yP5} />
        </g>
      ) : null}
      {c.abajo.escenario.map((s) => <rect key={s.desenlace} x={c.xBarra} y={s.y} width={c.anchoBarra} height={s.alto} fill={COLOR_DESENLACE[s.desenlace]} />)}
      {c.abajo.altoBase > 0 ? <rect x={c.xBarra} y={c.abajo.yBase} width={c.anchoBarra} height={c.abajo.altoBase} fill="none" stroke={PALETA.fg} strokeWidth={1.5} strokeDasharray="3 2" /> : null}
    </g>
  );
}

function Dibujo({ rad, g, modo }: { rad: ResultadoRadiografia; g: Geometria; modo: ModoCohorte }) {
  const ejes = ubicacionEjes(g);
  const titulos = rad.filas.map((f) => `${TX.columnas.semestre} ${f.semestre}: ${TX.columnas.siguen} ${cifraPersonas(f.siguen_base, modo)} → ${cifraPersonas(f.siguen_escenario, modo)}; `
    + DESENLACES.map((d, i) => `${etiquetaDesenlace(d)} ${cifraPersonas(f.salidas_base[i] ?? 0, modo)} → ${cifraPersonas(f.salidas_escenario[i] ?? 0, modo)}`).join("; ")
    + `; ${TX.columnas.palancas}: ${listaPalancas(f.palancas)}${f.pocos_casos ? `; ${TX.leyenda.pocos}` : ""}`);
  return (
    <svg role="img" aria-label={textoAria(rad, modo)} width={g.ancho} height={g.alto} viewBox={`0 0 ${g.ancho} ${g.alto}`} style={TEXTO} className="block max-w-none">
      {g.marcasArriba.map((m) => (
        <g key={`a${m.valor}`}>
          <line x1={DISENO.margenIzq} x2={g.ancho - DISENO.margenDer} y1={m.y} y2={m.y} stroke={PALETA.linea} strokeWidth={1} />
          <text x={DISENO.margenIzq - 6} y={m.y + 4} textAnchor="end" fill={PALETA.muted}>{marcaEje(m.valor, modo)}</text>
        </g>
      ))}
      {g.marcasAbajo.map((m) => (
        <g key={`b${m.valor}`}>
          <line x1={DISENO.margenIzq} x2={g.ancho - DISENO.margenDer} y1={m.y} y2={m.y} stroke={PALETA.linea} strokeWidth={1} />
          <text x={DISENO.margenIzq - 6} y={m.y + 4} textAnchor="end" fill={PALETA.muted}>{marcaEje(m.valor, modo)}</text>
        </g>
      ))}
      <text x={ejes.arriba.x} y={ejes.arriba.y} fill={PALETA.fg}>{tituloEje("arriba", modo)}</text>
      <text x={ejes.abajo.x} y={ejes.abajo.y} fill={PALETA.fg}>{tituloEje("abajo", modo)}</text>
      {g.columnas.map((c, i) => <Columna key={c.semestre} c={c} titulo={titulos[i]} />)}
      {g.columnas.filter((c) => rotuloSemestre(c.semestre, g.colAncho)).map((c) => (
        <text key={`j${c.semestre}`} x={c.centro} y={ejes.semestres.y} textAnchor="middle" fill={c.pocos ? PALETA.adversoClaro : PALETA.muted}>{c.semestre}{c.pocos ? "*" : ""}</text>
      ))}
      <text x={(DISENO.margenIzq + g.ancho - DISENO.margenDer) / 2} y={ejes.tituloSemestre.y} textAnchor="middle" fill={PALETA.fg}>{TX.semestre}</text>
    </svg>
  );
}

function Muestra({ i }: { i: ItemLeyenda }) {
  if (i.muestra === "base") return <span aria-hidden className="inline-block h-3 w-3 border border-dashed" style={{ borderColor: PALETA.fg }} />;
  if (i.muestra === "banda") return <span aria-hidden className="inline-block h-3 w-px" style={{ background: PALETA.fg }} />;
  if (i.muestra === "marca") return <span aria-hidden>*</span>;
  return <span aria-hidden className="inline-block h-3 w-3" style={{ background: i.color }} />;
}

/** Leyenda en filas de muestras en línea (a lo más dos por tarjeta); `titulo` rotula una fila cuando hay más de una clase de datos. */
export function LeyendaCompacta({ filas }: { filas: readonly { titulo?: string; items: readonly ItemLeyenda[] }[] }) {
  return (
    <div role="group" aria-label="Leyenda" className="space-y-1 text-sm leading-5 text-[var(--portal-muted)]">
      {filas.map((f, k) => (
        <ul key={f.titulo ?? k} aria-label={f.titulo} className="flex flex-wrap items-center gap-x-3 gap-y-0.5">
          {f.titulo ? <li className="font-medium text-[var(--portal-fg)]">{f.titulo}:</li> : null}
          {f.items.map((i) => <li key={i.id} className="inline-flex items-center gap-1.5"><Muestra i={i} />{i.texto}</li>)}
        </ul>
      ))}
    </div>
  );
}

/** Título de la tarjeta a la izquierda y su leyenda compacta a la derecha, en una línea cuando cabe (si no, la leyenda baja). */
export function EncabezadoTarjeta({ titulo, leyenda, accion }: { titulo: string; leyenda: readonly { titulo?: string; items: readonly ItemLeyenda[] }[]; accion?: ReactNode }) {
  return (
    <div className="flex flex-wrap items-start justify-between gap-x-4 gap-y-1">
      <div className="flex min-w-0 flex-wrap items-center gap-x-3 gap-y-1">
        <h3 className="text-base font-semibold leading-6 text-[var(--portal-fg)]">{titulo}</h3>
        {accion}
      </div>
      <LeyendaCompacta filas={leyenda} />
    </div>
  );
}

/** Selector de dos botones «Cantidades» / «Porcentajes»: uno solo vale para las dos tarjetas de la sección «El recorrido de una generación» (el estado vive en el padre). */
export function SelectorCohorte({ modo, onModo }: { modo: ModoCohorte; onModo: (m: ModoCohorte) => void }) {
  const M = TX.modo;
  return (
    <div role="group" aria-label={M.etiqueta} title={M.ayuda} className="inline-flex shrink-0 overflow-hidden rounded-md border border-[var(--boveda-linea)] text-sm">
      {MODOS.map((m) => (
        <button
          key={m} type="button" aria-pressed={modo === m} onClick={() => onModo(m)}
          className={`min-h-8 px-2.5 py-1 font-medium transition-colors motion-reduce:transition-none ${modo === m ? "bg-[var(--ucn-azul-claro)] text-[var(--portal-bg,#0b1220)]" : "text-[var(--portal-muted)] hover:text-[var(--portal-fg)]"}`}
        >
          {M[m]}
        </button>
      ))}
    </div>
  );
}

export function QuantumRadiografia({ rad, versionDatos, cargando, modo }: { rad: ResultadoRadiografia; versionDatos: string; cargando: boolean; modo: ModoCohorte }) {
  const [medida, ancho] = useAncho<HTMLDivElement>();
  const g = useMemo(() => geometria(rad, anchoColumna(ancho, rad.filas.length)), [rad, ancho]);
  const frase = useMemo(() => fraseMotor(rad, modo), [rad, modo]);
  const linea = useMemo(() => lineaMotor(rad, modo), [rad, modo]);
  const totales = useMemo(() => tablaTotales(rad, modo), [rad, modo]);
  const personas = useMemo(() => tablaPersonas(rad, modo), [rad, modo]);
  const tasas = useMemo(() => tablaTasas(rad), [rad]);
  const avisos = textosAvisos(rad.avisos);
  const cola = textoCola(rad, modo);
  const leyenda = useMemo(() => leyendaMotor({ palanca: g.columnas.some((c) => c.accion), rango: g.columnas.some((c) => c.rango), pocos: g.columnas.some((c) => c.pocos) }), [g]);
  const cambiaTamano = Math.abs(rad.tamano_cohorte_escenario - rad.tamano_cohorte_base) > 0.05;
  const notasCohorte = [
    rad.duracion_nominal !== null ? TX.duracionNominal.replace("{n}", formatoCifra(rad.duracion_nominal)) : "",
    cambiaTamano ? (modo === "reales" ? TX.tamanoEscenario : TX.tamanoEscenarioPorcentaje).replace("{n}", cifraPersonas(rad.tamano_cohorte_escenario, modo)) : "",
    cola ?? "",
  ].filter(Boolean).join(" ");
  return (
    <section className={`${CARD} flex h-full min-w-0 flex-col gap-2.5 ${opacidadCarga(cargando)}`} aria-label={TX.titulo} aria-busy={cargando}>
      <EncabezadoTarjeta titulo={TX.titulo} leyenda={leyenda.map((items) => ({ items }))} />
      {frase ? (
        <div className="space-y-0.5">
          <p className="text-sm leading-6 text-[var(--portal-fg)]">{frase}</p>
          <p className="text-sm leading-6 text-[var(--portal-muted)]">{TX.escalaAbajo}</p>
        </div>
      ) : null}
      <figure className="m-0 flex-1 space-y-1.5 rounded-md border border-[var(--boveda-linea)] bg-black/10 p-2">
        <div ref={medida} className="overflow-x-auto"><Dibujo rad={rad} g={g} modo={modo} /></div>
      </figure>
      <LineaCifras items={linea} etiqueta={TX.titulo} />
      <details className="rounded-md border border-[var(--boveda-linea)] px-3 py-2">
        <summary className="min-h-8 cursor-pointer text-sm font-semibold text-[var(--portal-fg)]">{TX.tablaTitulo}</summary>
        <div className="mt-3 space-y-4">
          <p className="text-sm leading-6 text-[var(--portal-muted)]">{textoPie(versionDatos, rad, modo)} {TX.leyenda.banda}.</p>
          {notasCohorte ? <p className="text-sm leading-6 text-[var(--portal-muted)]">{notasCohorte}</p> : null}
          {avisos.length > 0 ? <ul className="list-disc space-y-1 pl-5 text-sm leading-6 text-[var(--portal-muted)]">{avisos.map((a) => <li key={a}>{a}</li>)}</ul> : null}
          <Tabla titulo={TX.tablaTotalesTitulo} tabla={totales} etiqueta={TX.tablaAria} />
          <Tabla titulo={TX.tablaPersonasTitulo} tabla={personas} etiqueta={TX.tablaAria} />
          <Tabla titulo={TX.tablaTasasTitulo} tabla={tasas} etiqueta={TX.tablaAria} />
        </div>
      </details>
    </section>
  );
}
