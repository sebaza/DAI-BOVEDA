"use client";

// Ingresos por arancel de DAI Quantum, por piezas para el tablero: el gráfico por año según quién paga, las cifras del último año con su rango y la tabla por
// facultad y carrera (las 10 con más diferencia, con filtro y «ver todas»). Presentacional: monto facturado, no recaudado; el rango es solo el de la simulación.
import { useId, useMemo, useState } from "react";

import { formatoCifra, formatoDiferenciaMillones, formatoMillones, type ResultadoFinanzas } from "../lib/quantum";
import { opcionIngresos } from "../lib/quantumGraficos";
import { QUANTUM_TEXTOS } from "../lib/quantumTextos";
import { LIMITE_UNIDADES, filtrarUnidades } from "../lib/quantumTablero";
import { rangoFirmado } from "../lib/quantumVista";
import { EChartsChart } from "./EChartsChart";
import { BOTON, CARD, ETIQUETA_CAMPO, FILA, INPUT, MarcoGrafico, Metrica, Segmentado, TablaScroll, TD, TH, Titulo, type DatosGrafico } from "./NeuralUI";
import { ALTO_GRAFICO, opacidadCarga } from "./QuantumResultados";

const TX = QUANTUM_TEXTOS.ingresos;
const TT = QUANTUM_TEXTOS.tablero.unidades;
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
      columnas: ["Año", ...filasPagador.map(nombre)],
      filas: anios.map((a, i) => [String(a), ...filasPagador.map((p) => formatoCifra(p[vista][i] / 1e6))]),
    };
    return { opcion: opcionIngresos(fin, anios, vista), tabla };
  }, [fin, anios, vista]);
  return (
    <section className={`${CARD} h-full min-w-0 space-y-3 ${opacidadCarga(cargando)}`} aria-label={TX.graficoTitulo} aria-busy={cargando}>
      <Titulo sub={fin.nota}>{TX.graficoTitulo}</Titulo>
      <Segmentado etiqueta={TX.vista} valor={vista} onCambio={setVista} opciones={[{ id: "base" as const, label: TX.vistas.base }, { id: "escenario" as const, label: TX.vistas.escenario }]} />
      <MarcoGrafico descripcion={aria} datos={grafico.tabla}>
        <EChartsChart option={grafico.opcion} height={ALTO_GRAFICO - 44} ariaLabel={aria} />
      </MarcoGrafico>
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

/** Ingreso por facultad y carrera del último año: las 10 con más diferencia frente a la base, con filtro de texto y «ver todas». */
export function QuantumIngresosUnidades({ fin, anios, cargando }: { fin: ResultadoFinanzas; anios: readonly number[]; cargando: boolean }) {
  const id = useId();
  const [texto, setTexto] = useState("");
  const [verTodas, setVerTodas] = useState(false);
  const anio = anios[anios.length - 1];
  const { filas, total, hayMas } = useMemo(() => filtrarUnidades(fin.unidades, texto, verTodas), [fin.unidades, texto, verTodas]);
  return (
    <section className={`min-w-0 space-y-3 ${opacidadCarga(cargando)}`} aria-label={TX.tablaTitulo} aria-busy={cargando}>
      <Titulo>{TX.tablaTitulo}</Titulo>
      <div className="flex flex-wrap items-end gap-3">
        <div className="min-w-56 max-w-sm flex-1">
          <label htmlFor={`${id}-q`} className={ETIQUETA_CAMPO}>{TT.filtro}</label>
          <input id={`${id}-q`} type="search" className={INPUT} value={texto} onChange={(e) => setTexto(e.target.value)} />
        </div>
        {hayMas || verTodas ? (
          <button type="button" className={`${BOTON} min-h-11`} aria-pressed={verTodas} onClick={() => setVerTodas((v) => !v)}>
            {verTodas ? TT.verMenos.replace("{n}", String(LIMITE_UNIDADES)) : TT.verTodas.replace("{total}", String(total))}
          </button>
        ) : null}
      </div>
      <p className="text-sm text-[var(--portal-muted)]" aria-live="polite">{total === 0 ? TT.sinResultados : TT.resumen.replace("{n}", String(filas.length)).replace("{total}", String(total))}</p>
      {filas.length > 0 ? (
        <TablaScroll etiqueta={TX.tablaAria.replace("{anio}", String(anio))}>
          <table className="w-full min-w-[32rem] border-collapse">
            <thead>
              <tr>
                <th scope="col" className={TH}>{TX.tablaColumnas.unidad}</th>
                <th scope="col" className={`${TH} text-right`}>{TX.tablaColumnas.base}</th>
                <th scope="col" className={`${TH} text-right`}>{TX.tablaColumnas.escenario}</th>
                <th scope="col" className={`${TH} text-right`}>{TX.tablaColumnas.diferencia}</th>
              </tr>
            </thead>
            <tbody>
              {filas.map((u) => (
                <tr key={`${u.tipo}:${u.codigo}`} className={FILA}>
                  <th scope="row" className={`${TD} text-left font-medium`}>{u.tipo === "facultad" ? `${TX.facultad}: ${u.nombre}` : `${TX.carrera}: ${u.nombre} (${u.codigo})`}</th>
                  <td className={`${TD} text-right tabular-nums`}>{formatoMillones(u.base)}</td>
                  <td className={`${TD} text-right tabular-nums`}>{formatoMillones(u.escenario)}</td>
                  <td className={`${TD} text-right tabular-nums`}>{diferenciaMillones(u.base, u.escenario)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </TablaScroll>
      ) : null}
    </section>
  );
}
