"use client";

// «Metodología y validación» de DAI Quantum: supuestos del escenario mostrado, versiones y backtest del servicio `/quantum/validacion`
// (se pide al abrir la sección, no antes). Presentacional salvo esa carga.
import { useState } from "react";

import type { ResultadoEjecucion, Validacion } from "../lib/quantum";
import { textoAviso } from "../lib/quantum";
import { quantumApi } from "../lib/quantumApi";
import { rangosPorSerie } from "../lib/quantumVista";
import { QUANTUM_TEXTOS } from "../lib/quantumTextos";
import { Aviso, CARD, Carga, FILA, TD, TH, TablaScroll, Titulo, pct, useCarga } from "./NeuralUI";

const TX = QUANTUM_TEXTOS.metodologia;

export function QuantumMetodologia({ r, sinMarco = false }: { r: ResultadoEjecucion | null; sinMarco?: boolean }) {
  const [abierta, setAbierta] = useState(false);
  const estado = useCarga((s) => quantumApi.validacion(s), [], abierta);
  return (
    <section className={`${sinMarco ? "" : CARD} space-y-3`} aria-labelledby="quantum-metodologia-t">
      <details onToggle={(e) => setAbierta(e.currentTarget.open)}>
        <summary className="min-h-11 cursor-pointer py-2 text-base font-semibold text-[var(--portal-fg)] focus-visible:outline focus-visible:outline-2 focus-visible:outline-[var(--ucn-azul-claro)]">
          <span id="quantum-metodologia-t">{TX.titulo}</span>
        </summary>
        <div className="space-y-4 pt-2">
          <p className="text-sm leading-6 text-[var(--portal-muted)]">{TX.texto}</p>
          {r ? <Escenario r={r} /> : null}
          {abierta ? <Carga estado={estado} filas={4}>{(v) => <Backtest v={v} />}</Carga> : null}
        </div>
      </details>
    </section>
  );
}

function Escenario({ r }: { r: ResultadoEjecucion }) {
  return (
    <div className="space-y-2">
      <p className="text-sm text-[var(--portal-muted)]">
        {TX.versiones.replace("{datos}", r.version_datos).replace("{motor}", r.version_motor).replace("{semilla}", String(r.semilla)).replace("{realizaciones}", String(r.realizaciones))}
      </p>
      {r.version_vigente ? null : <Aviso tono="tierra">{TX.versionAnterior}</Aviso>}
      <Titulo>{QUANTUM_TEXTOS.rangos.titulo}</Titulo>
      <ul className="space-y-1 text-sm leading-6 text-[var(--portal-muted)]">
        {rangosPorSerie(r).map((f) => <li key={f.serie}><span className="font-semibold text-[var(--portal-fg)]">{f.nombre}:</span> {f.texto}</li>)}
      </ul>
      <Titulo>{TX.supuestos}</Titulo>
      <ul className="list-disc space-y-1 pl-5 text-sm leading-6 text-[var(--portal-muted)]">{r.supuestos.map((s) => <li key={s}>{s}</li>)}</ul>
    </div>
  );
}

const porHorizonte = (m: Record<string, number>) => Object.entries(m).sort((a, b) => Number(a[0]) - Number(b[0]));

function Backtest({ v }: { v: Validacion }) {
  const cobertura = porHorizonte(v.cobertura_ucn);
  const ensanchada = v.cobertura_ucn_ensanchada;
  const veredicto = v.gana_a_persistencia === null ? TX.sinConcluir : v.gana_a_persistencia ? TX.gana : TX.noGana;
  return (
    <div className="space-y-4">
      <Titulo>{TX.backtest}</Titulo>
      {v.aviso_validacion ? <Aviso tono="tierra">{textoAviso("aviso_validacion")}</Aviso> : null}
      <p className="text-sm leading-6 text-[var(--portal-fg)]">{veredicto}</p>
      {cobertura.length > 0 ? (
        <TablaScroll etiqueta={TX.cobertura}>
          <table className="w-full min-w-[20rem] text-left">
            <caption className="sr-only">{TX.cobertura}</caption>
            <thead>
              <tr>
                <th scope="col" className={TH}>{TX.horizonte}</th>
                <th scope="col" className={`${TH} text-right`}>{TX.cobertura}</th>
                <th scope="col" className={`${TH} text-right`}>{TX.coberturaEnsanchada}</th>
              </tr>
            </thead>
            <tbody>
              {cobertura.map(([h, c]) => (
                <tr key={h} className={FILA}>
                  <th scope="row" className={`${TD} font-medium`}>{h}</th>
                  <td className={`${TD} text-right tabular-nums`}>{pct(c, 0)}</td>
                  <td className={`${TD} text-right tabular-nums`}>{pct(ensanchada[h], 0)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </TablaScroll>
      ) : null}
      {v.origenes.length > 0 ? (
        <TablaScroll etiqueta={TX.origenes}>
          <table className="w-full min-w-[32rem] text-left">
            <caption className="sr-only">{TX.origenes}: {TX.serieMatricula}</caption>
            <thead>
              <tr>
                <th scope="col" className={TH}>{TX.origen}</th>
                <th scope="col" className={`${TH} text-right`}>{TX.error}</th>
                <th scope="col" className={`${TH} text-right`}>{TX.persistencia}</th>
                <th scope="col" className={`${TH} text-right`}>{TX.cobertura90}</th>
              </tr>
            </thead>
            <tbody>
              {v.origenes.map((o) => {
                const s = o.ucn.matricula_activa;
                const notas = [o.ventana_corta ? TX.ventanaCorta : "", o.poblacion_truncada ? TX.poblacionTruncada : ""].filter(Boolean).join(", ");
                return (
                  <tr key={o.origen} className={FILA}>
                    <th scope="row" className={`${TD} font-medium`}>{o.origen}{notas ? <span className="block text-sm font-normal text-[var(--portal-muted)]">{notas}</span> : null}</th>
                    <td className={`${TD} text-right tabular-nums`}>{pct(s?.motor.wape, 1)}</td>
                    <td className={`${TD} text-right tabular-nums`}>{pct(s?.base_persistencia?.wape, 1)}</td>
                    <td className={`${TD} text-right tabular-nums`}>{pct(s?.motor.cobertura_90, 0)}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </TablaScroll>
      ) : null}
    </div>
  );
}
