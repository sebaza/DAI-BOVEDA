"use client";

// Sección «Ingresos» de DAI Quantum: ingreso por arancel (matrícula proyectada por el monto facturado por estudiante), base contra escenario, por
// quién paga, y por facultad y carrera. Presentacional: monto facturado, no recaudado; el rango es solo el de la simulación.
import { useMemo, useState } from "react";

import { formatoCifra, formatoDiferencia, formatoMillones, type ResultadoFinanzas } from "../lib/quantum";
import { opcionIngresos } from "../lib/quantumGraficos";
import { QUANTUM_TEXTOS } from "../lib/quantumTextos";
import { rangoFirmado } from "../lib/quantumVista";
import { EChartsChart } from "./EChartsChart";
import { CARD, FILA, MarcoGrafico, Metrica, Segmentado, TablaScroll, TD, TH, Titulo, type DatosGrafico } from "./NeuralUI";

const TX = QUANTUM_TEXTOS.ingresos;
type Vista = "base" | "escenario";
const opacidadCarga = (cargando: boolean): string => `${cargando ? "opacity-50" : "opacity-100"} transition-opacity duration-200 motion-reduce:transition-none`;

/** Diferencia en millones con signo y, si existe, el porcentaje sobre la base: «+1,5 M$ (+3,1 %)». */
function diferenciaMillones(base: number, escenario: number): string {
  const d = escenario - base;
  return formatoDiferencia(d / 1e6, base === 0 ? null : (d / base) * 100).replace(/^([^ ]+)/, "$1 M$");
}

export function QuantumIngresos({ fin, anios, cargando }: { fin: ResultadoFinanzas; anios: readonly number[]; cargando: boolean }) {
  const [vista, setVista] = useState<Vista>("escenario");
  const ultimo = anios.length - 1;
  const anio = anios[ultimo];
  const base = fin.ingreso_base[ultimo];
  const esc = fin.ingreso_escenario[ultimo];
  const dif = fin.ingreso_diferencia[ultimo];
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
  const unidades = useMemo(() => fin.unidades.map((u) => [u.tipo === "facultad" ? `${TX.facultad}: ${u.nombre}` : `${TX.carrera}: ${u.nombre} (${u.codigo})`, formatoMillones(u.base), formatoMillones(u.escenario), diferenciaMillones(u.base, u.escenario)]), [fin.unidades]);
  return (
    <section className={`${CARD} min-w-0 space-y-4 ${opacidadCarga(cargando)}`} aria-label={TX.titulo} aria-busy={cargando}>
      <Titulo sub={fin.nota}>{TX.titulo}</Titulo>
      <p className="text-sm leading-6 text-[var(--portal-muted)]">{TX.sub}</p>
      <div className="grid gap-3 sm:grid-cols-3">
        <Metrica etiqueta={`${TX.ingresoAnio.replace("{anio}", String(anio))} · ${TX.base}`} valor={formatoMillones(base.esperado)} detalle={`${TX.rango}: ${formatoMillones(base.p5)} a ${formatoMillones(base.p95)}`} />
        <Metrica etiqueta={`${TX.ingresoAnio.replace("{anio}", String(anio))} · ${TX.escenario}`} valor={formatoMillones(esc.esperado)} detalle={`${TX.rango}: ${formatoMillones(esc.p5)} a ${formatoMillones(esc.p95)}`} />
        <Metrica etiqueta={TX.diferencia} valor={diferenciaMillones(base.esperado, esc.esperado)} detalle={`${rangoFirmado(dif.p5 / 1e6, dif.p95 / 1e6)} M$ · ${TX.rango}`} />
      </div>
      <p className="text-sm leading-6 text-[var(--portal-muted)]">
        {TX.noPercibido.replace("{anio}", String(anio)).replace("{base}", formatoMillones(fin.no_percibido_base[ultimo])).replace("{escenario}", formatoMillones(fin.no_percibido_escenario[ultimo]))}
      </p>
      <div className="space-y-3">
        <Titulo>{TX.graficoTitulo}</Titulo>
        <Segmentado etiqueta={TX.vista} valor={vista} onCambio={setVista} opciones={[{ id: "base" as const, label: TX.vistas.base }, { id: "escenario" as const, label: TX.vistas.escenario }]} />
        <MarcoGrafico descripcion={aria} datos={grafico.tabla}>
          <EChartsChart option={grafico.opcion} height={340} ariaLabel={aria} />
        </MarcoGrafico>
      </div>
      {unidades.length > 0 ? (
        <div className="space-y-2">
          <Titulo>{TX.tablaTitulo}</Titulo>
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
                {unidades.map((f) => (
                  <tr key={f[0]} className={FILA}>
                    <th scope="row" className={`${TD} text-left font-medium`}>{f[0]}</th>
                    <td className={`${TD} text-right tabular-nums`}>{f[1]}</td>
                    <td className={`${TD} text-right tabular-nums`}>{f[2]}</td>
                    <td className={`${TD} text-right tabular-nums`}>{f[3]}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </TablaScroll>
        </div>
      ) : null}
    </section>
  );
}
