"use client";

// Ingresos por arancel de DAI Quantum, por piezas para el tablero: el gráfico por año según quién paga, las cifras del último año con su rango y la tabla por
// facultad y carrera (las 10 con más diferencia, con filtro y «ver todas»). Presentacional: monto facturado, no recaudado; el rango es solo el de la simulación.
import { useCallback, useId, useMemo, useState } from "react";

import { formatoCifra, formatoDiferenciaMillones, formatoMillones, type FilaIngresoUnidad, type ResultadoFinanzas } from "../lib/quantum";
import { opcionIngresos } from "../lib/quantumGraficos";
import { fraseIngresos } from "../lib/quantumLectura";
import { QUANTUM_TEXTOS } from "../lib/quantumTextos";
import { LIMITE_UNIDADES, filtrarUnidades } from "../lib/quantumTablero";
import { filasMedida, sinInvestigacionActiva, textoDiferenciaMillones, type MedidaUnidades, type NivelUnidades } from "../lib/quantumMargen";
import { rangoFirmado } from "../lib/quantumVista";
import { QuantumGraficoAncho } from "./QuantumGraficoAncho";
import { BOTON, CARD, ETIQUETA_CAMPO, FILA, INPUT, MarcoGrafico, Metrica, Segmentado, TablaScroll, TD, TH, Titulo, type DatosGrafico } from "./NeuralUI";
import { ALTO_PLOT_TABLERO, opacidadCarga } from "./QuantumResultados";

const TX = QUANTUM_TEXTOS.ingresos;
const TT = QUANTUM_TEXTOS.tablero.unidades;
const TXM = QUANTUM_TEXTOS.margen;
/** Costo y margen salen de un reparto en pesos con ruido de coma flotante: por debajo de medio peso la diferencia cuenta como 0. */
const TOLERANCIA_PESOS = 0.5;
type Vista = "base" | "escenario";

/** Diferencia en millones con signo y, si existe, el porcentaje sobre la base: «+1,5 M$ (+3,1 %)» (montos en pesos). */
const diferenciaMillones = (base: number, escenario: number): string => formatoDiferenciaMillones(base / 1e6, escenario / 1e6);

/** Ingreso por pagador: gráfico por año, de la base o del escenario. */
export function QuantumIngresosGrafico({ fin, anios, cargando }: { fin: ResultadoFinanzas; anios: readonly number[]; cargando: boolean }) {
  const [vista, setVista] = useState<Vista>("escenario");
  const aria = TX.graficoAria.replace("{vista}", TX.vistas[vista].toLowerCase());
  const grafico = useMemo(() => {
    const filasPagador = fin.por_pagador.filter((p) => p.tipo === "ingreso");
    const nombre = (p: { pagador: string; etiqueta: string }) => (TX.pagadores as Record<string, string>)[p.pagador] ?? p.etiqueta;
    const tabla: DatosGrafico = {
      columnas: [TX.columnaAnio, ...filasPagador.map(nombre), QUANTUM_TEXTOS.lectura.ingresos.total],
      filas: anios.map((a, i) => [String(a), ...filasPagador.map((p) => formatoCifra(p[vista][i] / 1e6)), formatoCifra(filasPagador.reduce((s, p) => s + p[vista][i] / 1e6, 0))]),
    };
    return { tabla };
  }, [fin, anios, vista]);
  const construir = useCallback((ancho: number) => opcionIngresos(fin, anios, vista, ancho), [fin, anios, vista]);
  const frase = useMemo(() => fraseIngresos(fin, anios, vista), [fin, anios, vista]);
  return (
    <section className={`${CARD} flex h-full min-w-0 flex-col ${opacidadCarga(cargando)}`} aria-label={TX.graficoTitulo} aria-busy={cargando}>
      <div className="space-y-3">
        {/* The «Base | Escenario» selector sits at the right of the title and wraps below it when the card is narrow. */}
        <div className="flex flex-wrap items-start justify-between gap-x-4 gap-y-1">
          <div className="min-w-0 flex-1 basis-56"><Titulo sub={fin.nota}>{TX.graficoTitulo}</Titulo></div>
          <Segmentado etiqueta={TX.vista} valor={vista} onCambio={setVista} opciones={[{ id: "base" as const, label: TX.vistas.base }, { id: "escenario" as const, label: TX.vistas.escenario }]} />
        </div>
        {frase ? <p className="text-sm leading-6 text-[var(--portal-fg)]">{frase}</p> : null}
      </div>
      {/* `mt-auto`: with the enrolment card beside it, both x axes end at the bottom of the card. */}
      <div className="mt-auto pt-3">
        <MarcoGrafico descripcion={aria} datos={grafico.tabla}>
          <QuantumGraficoAncho construir={construir} plot={ALTO_PLOT_TABLERO} ariaLabel={aria} />
        </MarcoGrafico>
      </div>
    </section>
  );
}

/** Cifras del ingreso del último año (base, escenario, diferencia con su rango) y lo que la UCN deja de percibir. */
export function QuantumIngresosCifras({ fin, anios, cargando }: { fin: ResultadoFinanzas; anios: readonly number[]; cargando: boolean }) {
  const ultimo = anios.length - 1;
  const anio = anios[ultimo];
  const base = fin.ingreso_base[ultimo];
  const esc = fin.ingreso_escenario[ultimo];
  const dif = fin.ingreso_diferencia[ultimo];
  return (
    <div className={`space-y-3 ${opacidadCarga(cargando)}`}>
      <Titulo sub={TX.sub}>{TX.titulo}</Titulo>
      <div className="grid gap-3 sm:grid-cols-3">
        <Metrica etiqueta={`${TX.ingresoAnio.replace("{anio}", String(anio))} · ${TX.base}`} valor={formatoMillones(base.esperado)} detalle={`${TX.rango}: ${formatoMillones(base.p5)} a ${formatoMillones(base.p95)}`} />
        <Metrica etiqueta={`${TX.ingresoAnio.replace("{anio}", String(anio))} · ${TX.escenario}`} valor={formatoMillones(esc.esperado)} detalle={`${TX.rango}: ${formatoMillones(esc.p5)} a ${formatoMillones(esc.p95)}`} />
        <Metrica etiqueta={TX.diferencia} valor={diferenciaMillones(base.esperado, esc.esperado)} detalle={`${rangoFirmado(dif.p5 / 1e6, dif.p95 / 1e6)} M$ · ${TX.rango}`} />
      </div>
      <p className="text-sm leading-6 text-[var(--portal-muted)]">
        {TX.noPercibido.replace("{anio}", String(anio)).replace("{base}", formatoMillones(fin.no_percibido_base[ultimo])).replace("{escenario}", formatoMillones(fin.no_percibido_escenario[ultimo]))}
      </p>
    </div>
  );
}

/**
 * Ingreso por facultad y carrera del último año: las 10 con más diferencia frente a la base, con filtro de texto y «ver todas». Con margen (D142), un selector
 * «Ingreso | Costo | Margen»: Ingreso es la tabla de siempre; Costo y Margen listan facultades y, si se pide, carreras (el reparto es aproximado).
 */
export function QuantumIngresosUnidades({ fin, anios, cargando, ajustesDeUnidad, hayAjustes = false, aparte = false }: { fin: ResultadoFinanzas; anios: readonly number[]; cargando: boolean; ajustesDeUnidad?: (u: FilaIngresoUnidad) => string[]; hayAjustes?: boolean; aparte?: boolean }) {
  const id = useId();
  const [texto, setTexto] = useState("");
  const [verTodas, setVerTodas] = useState(false);
  const [soloAjustes, setSoloAjustes] = useState(false);
  const [medidaElegida, setMedida] = useState<MedidaUnidades>("ingreso");
  const [nivel, setNivel] = useState<NivelUnidades>("facultades");
  const margen = fin.margen ?? null;
  const medida: MedidaUnidades = margen ? medidaElegida : "ingreso";
  const esIngreso = medida === "ingreso";
  const sinInvestigacion = sinInvestigacionActiva(aparte, margen);
  const anio = anios[anios.length - 1];
  const conAjustes = soloAjustes && !!ajustesDeUnidad;
  const todas = useMemo(() => filasMedida(fin, medida, { aparte: sinInvestigacion, nivel }), [fin, medida, sinInvestigacion, nivel]);
  const origen = useMemo(() => (conAjustes ? todas.filter((u) => ajustesDeUnidad!(u).length > 0) : todas), [todas, conAjustes, ajustesDeUnidad]);
  // Costo o margen por facultad: caben todas, sin el corte de las 10 primeras.
  const limite = esIngreso || nivel === "carreras" ? LIMITE_UNIDADES : Infinity;
  const { filas, total, hayMas } = useMemo(() => filtrarUnidades(origen, texto, verTodas, limite, esIngreso ? 0 : TOLERANCIA_PESOS), [origen, texto, verTodas, limite, esIngreso]);
  const titulo = esIngreso ? TX.tablaTitulo : medida === "costo" ? (sinInvestigacion ? TXM.tabla.costoSin : TXM.tabla.costo) : sinInvestigacion ? TXM.tabla.margenSin : TXM.tabla.margen;
  const aria = esIngreso ? TX.tablaAria : medida === "costo" ? TXM.tabla.ariaCosto : TXM.tabla.ariaMargen;
  const conInvestigacion = !esIngreso && sinInvestigacion;
  const diferencia = (base: number, escenario: number) => (esIngreso ? diferenciaMillones(base, escenario) : textoDiferenciaMillones(base, escenario));
  return (
    <section className={`min-w-0 space-y-3 ${opacidadCarga(cargando)}`} aria-label={titulo} aria-busy={cargando}>
      <Titulo>{titulo}</Titulo>
      <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
        {margen ? <Segmentado etiqueta={TXM.medida} valor={medida} onCambio={setMedida} opciones={[{ id: "ingreso" as const, label: TXM.medidas.ingreso }, { id: "costo" as const, label: TXM.medidas.costo }, { id: "margen" as const, label: TXM.medidas.margen }]} /> : null}
        <Segmentado etiqueta={TT.nivel.etiqueta} valor={nivel} onCambio={(n) => { setNivel(n); setVerTodas(false); }} opciones={[{ id: "facultades" as const, label: TT.nivel.facultades }, { id: "carreras" as const, label: TT.nivel.carreras }]} />
      </div>
      <div className="flex flex-wrap items-end gap-3">
        <div className="min-w-56 max-w-sm flex-1">
          <label htmlFor={`${id}-q`} className={ETIQUETA_CAMPO}>{TT.filtro}</label>
          <input id={`${id}-q`} type="search" className={INPUT} value={texto} onChange={(e) => setTexto(e.target.value)} />
        </div>
        {ajustesDeUnidad && hayAjustes ? (
          <label className="flex min-h-11 cursor-pointer items-center gap-2 text-sm text-[var(--portal-fg)]">
            <input type="checkbox" className="h-4 w-4 accent-[var(--ucn-azul-claro)]" checked={soloAjustes} onChange={(e) => setSoloAjustes(e.target.checked)} />{TT.soloAjustes}
          </label>
        ) : null}
        {hayMas || (verTodas && Number.isFinite(limite)) ? (
          <button type="button" className={`${BOTON} min-h-11`} aria-pressed={verTodas} onClick={() => setVerTodas((v) => !v)}>
            {verTodas ? TT.verMenos.replace("{n}", String(LIMITE_UNIDADES)) : TT.verTodas.replace("{total}", String(total))}
          </button>
        ) : null}
      </div>
      {!esIngreso && margen ? <p className="text-sm text-[var(--portal-muted)]">{margen.nota}{nivel === "carreras" ? ` ${TXM.notaCarreras}` : ""}</p> : null}
      <p className="text-sm text-[var(--portal-muted)]" aria-live="polite">{total === 0 ? TT.sinResultados : TT.resumen.replace("{n}", String(filas.length)).replace("{total}", String(total))}</p>
      {filas.length > 0 ? (
        <TablaScroll etiqueta={aria.replace("{anio}", String(anio))}>
          <table className={`w-full border-collapse ${conInvestigacion ? "min-w-[40rem]" : "min-w-[32rem]"}`}>
            <thead>
              <tr>
                <th scope="col" className={TH}>{nivel === "carreras" ? TX.tablaColumnas.carrera : TX.tablaColumnas.facultad}</th>
                <th scope="col" className={`${TH} text-right`}>{TX.tablaColumnas.base}</th>
                <th scope="col" className={`${TH} text-right`}>{TX.tablaColumnas.escenario}</th>
                <th scope="col" className={`${TH} text-right`}>{TX.tablaColumnas.diferencia}</th>
                {conInvestigacion ? <th scope="col" className={`${TH} text-right`}>{TXM.investigacion}</th> : null}
              </tr>
            </thead>
            <tbody>
              {filas.map((u) => (
                <tr key={`${u.tipo}:${u.codigo}`} className={FILA}>
                  <th scope="row" className={`${TD} text-left font-medium`}>{u.tipo === "facultad" ? u.nombre : `${u.nombre} (${u.codigo})`}<MarcaAjustada lista={ajustesDeUnidad?.(u) ?? []} /></th>
                  <td className={`${TD} text-right tabular-nums`}>{formatoMillones(u.base)}</td>
                  <td className={`${TD} text-right tabular-nums`}>{formatoMillones(u.escenario)}</td>
                  <td className={`${TD} text-right tabular-nums`}>{diferencia(u.base, u.escenario)}</td>
                  {conInvestigacion ? <td className={`${TD} text-right tabular-nums`}>{u.investigacion == null ? QUANTUM_TEXTOS.flujos.sinDato : formatoMillones(u.investigacion)}</td> : null}
                </tr>
              ))}
            </tbody>
          </table>
        </TablaScroll>
      ) : null}
    </section>
  );
}

/** Punto y «ajustada» en la fila que alcanza algún ajuste activo; el tooltip y el texto para lectores de pantalla dicen cuáles. */
function MarcaAjustada({ lista }: { lista: readonly string[] }) {
  if (lista.length === 0) return null;
  const detalle = TT.ajustadaPor.replace("{lista}", lista.join("; "));
  return (
    <span title={detalle} className="ml-2 inline-flex items-center gap-1 rounded-full border border-[var(--ucn-azul-claro)] px-1.5 text-sm font-normal text-[var(--portal-muted)]">
      <span aria-hidden="true" className="h-1.5 w-1.5 rounded-full bg-[var(--ucn-azul-claro)]" />{TT.ajustada}<span className="sr-only">. {detalle}</span>
    </span>
  );
}
