"use client";

// «Por qué cambia» (D150, compacto desde D155), justo bajo el resumen y sobre las tres pestañas: dice por qué se mueven las cifras cuando la persona mueve una variable, con las
// cifras de la propia corrida, y cómo calcula el modelo. A la vista: el título, la frase y una lista «variable · efecto». Todo lo demás (aportes por separado, paso a paso de cada
// variable, nota del resultado y botón a «Finanzas») va en un solo «Ver el paso a paso», cerrado. Presentacional: toda la redacción y las cifras salen de `quantumPorQue.ts` y solo
// del resultado `r` (nunca de los controles, que pueden ir adelante mientras se recalcula). Sin `aria-live` propio: el resumen ya anuncia el cálculo. Mientras se recalcula se
// atenúa, sin quitar el contenido.
import { useEffect, useMemo, useState } from "react";

import type { ResultadoEjecucion } from "../lib/quantum";
import { porQue } from "../lib/quantumPorQue";
import { QUANTUM_TEXTOS } from "../lib/quantumTextos";
import { BOTON, CARD, FILA, TD, TH, TablaScroll } from "./NeuralUI";

const TX = QUANTUM_TEXTOS.porQue;
const SUMMARY = "min-h-11 cursor-pointer py-2 text-sm font-semibold text-[var(--portal-fg)] focus-visible:outline focus-visible:outline-2 focus-visible:outline-[var(--ucn-azul-claro)]";

/** «Cómo calcula el modelo»: los pasos del cálculo y su límite. */
function ComoCalcula({ r }: { r: ResultadoEjecucion }) {
  return (
    <div className="space-y-2 pb-3 text-sm leading-6 text-[var(--portal-fg)]">
      <ol className="list-decimal space-y-1 pl-5">
        {TX.comoCalcula.pasos.map((t) => <li key={t}>{t}</li>)}
        {r.finanzas ? <li>{TX.comoCalcula.ingreso}{r.finanzas.margen ? TX.comoCalcula.margen : ""}</li> : null}
      </ol>
      <p className="text-[var(--portal-muted)]">{TX.comoCalcula.limite}</p>
    </div>
  );
}

/**
 * `ultima`: el tipo de la última variable que movió la persona; su bloque va abierto (si no está entre los aportes, el primero). `referencia`: el año de referencia
 * elegido en «Finanzas», con el que se leen los aportes al resultado de la UCN. `onVerFinanzas`: abre esa pestaña (no se pasa si ya se está en ella).
 */
export function QuantumPorQue({ r, cargando, ultima, referencia = null, onVerFinanzas }: { r: ResultadoEjecucion; cargando: boolean; ultima: string | null; referencia?: number | null; onVerFinanzas?: () => void }) {
  const p = useMemo(() => porQue(r, ultima, referencia), [r, ultima, referencia]);
  // The block of the last moved variable opens when that changes; the person can open or close any of them afterwards. The outer «Ver el paso a paso» has no `open` prop on
  // purpose: the browser keeps it as the person left it through every recalculation.
  const [abiertos, setAbiertos] = useState<Record<string, boolean>>(() => (p.abierto ? { [p.abierto]: true } : {}));
  useEffect(() => { setAbiertos(p.abierto ? { [p.abierto]: true } : {}); }, [p.abierto]);
  const conPasos = !!p.tabla || p.bloques.length > 0 || !!p.notaResultado;
  return (
    <section aria-labelledby="quantum-porque-t" aria-busy={cargando} className={`${CARD} space-y-3`}>
      <h3 id="quantum-porque-t" className="text-base font-semibold text-[var(--portal-fg)]">{TX.titulo}</h3>
      <div className={`space-y-3 ${cargando ? "opacity-50" : "opacity-100"} transition-opacity duration-200 motion-reduce:transition-none`}>
        {p.sinVariables ? <p className="text-sm text-[var(--portal-muted)]">{TX.sinVariables}</p> : null}
        {p.frase ? <p className="text-sm leading-6 text-[var(--portal-fg)]">{p.frase}</p> : null}
        {p.bloques.length > 0 ? (
          <ul className="flex flex-wrap gap-x-5 gap-y-1 text-sm leading-6">
            {p.bloques.map((b) => (
              <li key={b.tipo}>
                <span className="font-semibold text-[var(--portal-fg)]">{b.nombre}</span>
                <span className="text-[var(--portal-muted)]"> · {b.efecto}</span>
              </li>
            ))}
          </ul>
        ) : null}
        <details className="rounded-md border border-[var(--boveda-linea)] px-3">
          <summary className={SUMMARY}>{conPasos ? TX.verPasos : TX.comoCalcula.titulo}</summary>
          {!conPasos ? <ComoCalcula r={r} /> : (
            <div className="space-y-4 pb-3">
              {p.tabla ? (
                <div className="space-y-2">
                  <h4 className="text-sm font-semibold text-[var(--portal-fg)]">{TX.tabla.titulo}</h4>
                  <TablaScroll etiqueta={TX.tabla.etiqueta}>
                    <table className="w-full min-w-[28rem] border-collapse">
                      <thead>
                        <tr>
                          <th scope="col" className={TH}>{TX.tabla.variable}</th>
                          {p.tabla.columnas.map((c) => <th key={c.id} scope="col" className={`${TH} text-right`}>{c.texto}</th>)}
                        </tr>
                      </thead>
                      <tbody>
                        {p.tabla.filas.map((f) => (
                          <tr key={f.clave} className={`${FILA} ${f.tipo === "total" ? "font-semibold" : ""}`}>
                            <th scope="row" className={`${TD} text-left ${f.tipo === "total" ? "font-semibold" : "font-medium"}`}>{f.etiqueta}</th>
                            {f.celdas.map((c, i) => <td key={p.tabla!.columnas[i].id} className={`${TD} whitespace-nowrap text-right tabular-nums`}>{c}</td>)}
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </TablaScroll>
                  {p.tabla.hayCombinacion ? <p className="text-sm text-[var(--portal-muted)]">{TX.tabla.nota}</p> : null}
                </div>
              ) : null}
              {p.bloques.length > 0 ? (
                <div className="space-y-2">
                  {p.bloques.map((b) => (
                    <details key={b.tipo} className="rounded-md border border-[var(--boveda-linea)] px-3" open={!!abiertos[b.tipo]}
                      onToggle={(e) => { const abierto = e.currentTarget.open; setAbiertos((a) => (!!a[b.tipo] === abierto ? a : { ...a, [b.tipo]: abierto })); }}>
                      <summary className={SUMMARY}>
                        {b.nombre}
                        <span className="font-normal text-[var(--portal-muted)]"> · {b.efecto}</span>
                      </summary>
                      <div className="space-y-2 pb-3">
                        {b.pasos.length > 0 ? <ol className="list-decimal space-y-1 pl-5 text-sm leading-6 text-[var(--portal-fg)]">{b.pasos.map((t, i) => <li key={i}>{t}</li>)}</ol> : null}
                        <p className="text-sm leading-6 text-[var(--portal-muted)]"><span className="font-semibold text-[var(--portal-fg)]">{TX.bloque.supone}:</span> {b.supone}</p>
                      </div>
                    </details>
                  ))}
                </div>
              ) : null}
              {p.notaResultado ? (
                <div className="space-y-1">
                  <p className="text-sm text-[var(--portal-muted)]">{p.notaResultado}</p>
                  {onVerFinanzas ? <button type="button" className={`${BOTON} min-h-11`} onClick={onVerFinanzas}>{TX.verFinanzas}</button> : null}
                </div>
              ) : null}
              <div>
                <h4 className="text-sm font-semibold text-[var(--portal-fg)]">{TX.comoCalcula.titulo}</h4>
                <ComoCalcula r={r} />
              </div>
            </div>
          )}
        </details>
      </div>
    </section>
  );
}
