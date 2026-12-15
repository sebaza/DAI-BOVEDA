"use client";

// Margen de docencia de DAI Quantum (D142), pestaña «Datos y avisos»: margen base, escenario y diferencia del último año con su rango, el costo directo por
// componente y las notas de lo que el margen deja fuera. Presentacional; la aritmética está en `lib/quantumMargen`. Solo se dibuja si la respuesta trae margen.
import { formatoMillones, type ResultadoMargen } from "../lib/quantum";
import { filasComponentes, lecturaMargen, notasMargen, sinInvestigacionActiva, textoDiferenciaMillones } from "../lib/quantumMargen";
import { QUANTUM_TEXTOS } from "../lib/quantumTextos";
import { rangoFirmado } from "../lib/quantumVista";
import { FILA, Metrica, TablaScroll, TD, TH, Titulo } from "./NeuralUI";
import { opacidadCarga } from "./QuantumResultados";

const TX = QUANTUM_TEXTOS.margen;
const TXI = QUANTUM_TEXTOS.ingresos;

/** Cifras del margen del último año (con su rango), costo por componente y notas. `aparte`: «Ver investigación aparte» (solo valores esperados, sin rango). */
export function QuantumMargenCifras({ margen, anios, cargando, aparte }: { margen: ResultadoMargen; anios: readonly number[]; cargando: boolean; aparte: boolean }) {
  const ultimo = anios.length - 1;
  const anio = anios[ultimo];
  const sin = sinInvestigacionActiva(aparte, margen);
  const l = lecturaMargen(margen, ultimo, sin);
  const nombre = sin ? TX.cifras.tituloSin : TX.cifras.titulo;
  const etiqueta = (parte: string) => `${nombre} ${anio} · ${parte}`;
  const rango = (r: [number, number] | undefined) => (r ? `${TXI.rango}: ${formatoMillones(r[0])} a ${formatoMillones(r[1])}` : TX.cifras.sinRango);
  const filas = filasComponentes(margen, ultimo);
  return (
    <div className={`space-y-3 ${opacidadCarga(cargando)}`}>
      <Titulo sub={(sin ? TX.cifras.subSin : TX.cifras.sub).replace("{anio}", String(margen.anio_costos))}>{nombre}</Titulo>
      <div className="grid gap-3 sm:grid-cols-3">
        <Metrica etiqueta={etiqueta(TXI.base)} valor={formatoMillones(l.base)} detalle={rango(l.rangos?.base)} />
        <Metrica etiqueta={etiqueta(TXI.escenario)} valor={formatoMillones(l.escenario)} detalle={rango(l.rangos?.escenario)} />
        <Metrica etiqueta={TXI.diferencia} valor={textoDiferenciaMillones(l.base, l.escenario)}
          detalle={l.rangos ? `${rangoFirmado(l.rangos.diferencia[0] / 1e6, l.rangos.diferencia[1] / 1e6)} M$ · ${TXI.rango}` : TX.cifras.sinRango} />
      </div>
      <TablaScroll etiqueta={TX.cifras.componentesAria.replace("{anio}", String(anio))}>
        <table className="w-full min-w-[28rem] border-collapse">
          <caption className="sr-only">{TX.cifras.componentes.replace("{anio}", String(anio))}</caption>
          <thead>
            <tr>
              <th scope="col" className={TH}>{TX.cifras.columnas.componente}</th>
              <th scope="col" className={`${TH} text-right`}>{TX.cifras.columnas.base}</th>
              <th scope="col" className={`${TH} text-right`}>{TX.cifras.columnas.escenario}</th>
              <th scope="col" className={`${TH} text-right`}>{TX.cifras.columnas.diferencia}</th>
            </tr>
          </thead>
          <tbody>
            {filas.map((f) => (
              <tr key={f.id} className={FILA}>
                <th scope="row" className={`${TD} text-left ${f.id === "total" ? "font-semibold" : f.id === "investigacion" ? "pl-6 font-normal text-[var(--portal-muted)]" : "font-medium"}`}>{TX.cifras.filas[f.id]}</th>
                <td className={`${TD} text-right tabular-nums`}>{formatoMillones(f.base)}</td>
                <td className={`${TD} text-right tabular-nums`}>{formatoMillones(f.escenario)}</td>
                <td className={`${TD} text-right tabular-nums`}>{textoDiferenciaMillones(f.base, f.escenario)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </TablaScroll>
      <ul aria-label={TX.notas.etiqueta} className="list-disc space-y-1 pl-5 text-sm leading-6 text-[var(--portal-muted)]">
        {notasMargen(margen, { aparte: sin }).map((n) => <li key={n}>{n}</li>)}
      </ul>
    </div>
  );
}
