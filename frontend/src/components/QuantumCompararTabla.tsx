"use client";

// Tabla de resultados de «Comparar dónde rinde»: una fila por grupo, ordenable por cada columna numérica. Presentacional.
import { useMemo, useState } from "react";

import { formatoCifra, type AgruparPor, type FilaBarrido, type ResultadoBarrido } from "../lib/quantum";
import { celdaBarrido, hayIngresos, hayMargen, hayTitulados, ordenInicial, ordenarFilas, type ColumnaBarrido } from "../lib/quantumBarrido";
import { QUANTUM_TEXTOS } from "../lib/quantumTextos";
import { BOTON } from "./NeuralUI";

const TX = QUANTUM_TEXTOS.comparar;
const T = TX.tabla;

export interface PropsTabla {
  resultado: ResultadoBarrido;
  /** Nombre de la variable probada, para el título y los botones. */
  variable: string;
  agrupar: AgruparPor;
  /** Por qué no se puede agregar la fila al escenario, o `null` si se puede. */
  razonNoAgregar: (f: FilaBarrido) => string | null;
  onAgregar: (f: FilaBarrido) => void;
  deshabilitado: boolean;
}


export function QuantumCompararTabla({ resultado, variable, agrupar, razonNoAgregar, onAgregar, deshabilitado }: PropsTabla) {
  const [orden, setOrden] = useState(() => ordenInicial(resultado.filas));
  const filas = useMemo(() => ordenarFilas(resultado.filas, orden.columna, orden.direccion), [resultado.filas, orden]);
  const conIngreso = hayIngresos(resultado.filas);
  const conTitulados = hayTitulados(resultado.filas);
  const conMargen = hayMargen(resultado.filas);
  const anio = String(resultado.anio_final);
  const columnas: { id: ColumnaBarrido; texto: string; numerica: boolean }[] = [
    { id: "nombre", texto: T.grupo, numerica: false },
    { id: "n_carreras", texto: T.carreras, numerica: true },
    { id: "ingresos_base", texto: T.ingresosBase, numerica: true },
    { id: "delta_matricula", texto: T.matricula.replace("{anio}", anio), numerica: true },
    { id: "delta_egresos", texto: T.egresos, numerica: true },
    ...(conTitulados ? [{ id: "delta_titulados" as const, texto: T.titulados, numerica: true }] : []),
    ...(conIngreso ? [{ id: "delta_ingreso" as const, texto: T.ingreso.replace("{anio}", anio), numerica: true }] : []),
    ...(conMargen ? [{ id: "delta_margen" as const, texto: QUANTUM_TEXTOS.margen.columnaComparar.replace("{anio}", anio), numerica: true }] : []),
    { id: "por100_matricula", texto: T.porMatricula.replace("{anio}", anio), numerica: true },
    { id: "por100_egresos", texto: T.porEgresos, numerica: true },
    ...(conIngreso ? [{ id: "por100_ingreso" as const, texto: T.porIngreso, numerica: true }] : []),
  ];
  const ordenar = (c: ColumnaBarrido, numerica: boolean) => setOrden((o) => (o.columna === c ? { columna: c, direccion: o.direccion === "desc" ? "asc" : "desc" } : { columna: c, direccion: numerica ? "desc" : "asc" }));
  const agrupacion = QUANTUM_TEXTOS.comparar.agruparOpciones[agrupar].toLowerCase();
  return (
    <div className="space-y-1.5">
      <div className="overflow-x-auto">
        <table className="w-full min-w-[40rem] border-collapse text-sm">
          <caption className="pb-2 text-left font-semibold text-[var(--portal-fg)]">
            {T.titulo.replace("{variable}", variable).replace("{agrupacion}", agrupacion)}
            <span className="block font-normal text-[var(--portal-muted)]">{T.ayudaOrden}</span>
          </caption>
          <thead>
            <tr className="border-b border-[var(--boveda-linea-fuerte)] align-bottom">
              {columnas.map((c) => (
                <th key={c.id} scope="col" aria-sort={orden.columna === c.id ? (orden.direccion === "asc" ? "ascending" : "descending") : "none"} className={`px-2 py-1 font-semibold ${c.numerica ? "text-right" : "text-left"}`}>
                  <button type="button" className="inline-flex items-end gap-1 rounded text-inherit hover:underline focus-visible:outline focus-visible:outline-2 focus-visible:outline-[var(--ucn-azul-claro)]" aria-label={T.ordenarPor.replace("{columna}", c.texto)} onClick={() => ordenar(c.id, c.numerica)}>
                    <span>{c.texto}</span>
                    <span aria-hidden="true">{orden.columna === c.id ? (orden.direccion === "asc" ? "▲" : "▼") : ""}</span>
                  </button>
                </th>
              ))}
              <th scope="col" className="px-2 py-1 text-left font-semibold"><span className="sr-only">{T.agregar}</span></th>
            </tr>
          </thead>
          <tbody>
            {filas.map((f) => {
              const razon = razonNoAgregar(f);
              const sinCifras = !!f.motivo;
              return (
                <tr key={f.grupo} className="border-b border-[var(--boveda-linea)] align-top">
                  <th scope="row" className="px-2 py-1 text-left font-normal text-[var(--portal-fg)]">
                    {f.nombre}
                    {agrupar === "carrera" ? <span className="block text-[var(--portal-muted)]">{f.facultad}</span> : null}
                  </th>
                  <td className="px-2 py-1 text-right tabular-nums">{f.n_carreras}</td>
                  <td className="px-2 py-1 text-right tabular-nums">{formatoCifra(f.ingresos_base)}</td>
                  {sinCifras ? (
                    <td colSpan={columnas.length - 3} className="px-2 py-1 text-[var(--portal-muted)]">{(QUANTUM_TEXTOS.comparar.motivos as Record<string, string>)[f.motivo!] ?? f.motivo}</td>
                  ) : columnas.slice(3).map((c) => <td key={c.id} className="px-2 py-1 text-right tabular-nums">{celdaBarrido(f, c.id as Exclude<ColumnaBarrido, "nombre">)}</td>)}
                  <td className="px-2 py-1">
                    {sinCifras ? null : (
                      <>
                        <button type="button" className={`${BOTON} !h-8 !px-3`} disabled={deshabilitado || razon !== null} aria-describedby={razon ? `razon-${f.grupo}` : undefined}
                          aria-label={T.agregarDe.replace("{variable}", variable).replace("{grupo}", f.nombre)} onClick={() => onAgregar(f)}>{T.agregar}</button>
                        {razon ? <span id={`razon-${f.grupo}`} className="mt-1 block max-w-[16rem] text-[var(--portal-muted)]">{razon}</span> : null}
                      </>
                    )}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <p className="text-sm text-[var(--portal-muted)]">{T.pie.replace("{version}", resultado.version_datos).replace("{realizaciones}", String(resultado.realizaciones)).replace("{semilla}", String(resultado.semilla))}</p>
    </div>
  );
}
