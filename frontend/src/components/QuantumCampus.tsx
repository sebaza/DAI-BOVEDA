"use client";

// Vista «Campus» de DAI Quantum (D143): estudiantes, ingreso por arancel y (si hay datos) costo directo de docencia de cada unidad sobre el modelo 3D de su sede, año a año, de la base al escenario.
// El mapa es una forma de mirar: la lista de unidades (teclado), la ficha y la tabla entregan las mismas cifras sin él. Solo agregados por unidad y carrera.
import { useMemo, useState } from "react";

import {
  BANDA_NEUTRA, COLOR_BAJA, COLOR_NEUTRO, COLOR_SUBE, SEDES_CAMPUS, carrerasSinCosto, filasCampus, marcasDeSede, tieneCostos, tieneIngresos, tieneInvestigacion, ubicacionDe, valorEn,
  type MedidaCampus, type SedeCampus,
} from "../lib/campusUnidades";
import type { ResultadoCampus, UnidadCampus } from "../lib/quantum";
import { QUANTUM_TEXTOS } from "../lib/quantumTextos";
import { BOTON, CARD, FILA, Insignia, Metrica, PocosCasos, Segmentado, TablaScroll, TD, TH, Titulo } from "./NeuralUI";
import { QuantumCampusDoble } from "./QuantumCampusDoble";
import { QuantumCampusMapa } from "./QuantumCampusMapa";
import { DetalleMargen, LeyendaMargen, nombreSede, TablaMargen } from "./QuantumCampusMargen";
import { cambio, cifra, ListaUnidades, paraMapa, Total, type MedidaSimple } from "./QuantumCampusUnidades";
import { QuantumLineaTiempo } from "./QuantumLineaTiempo";
import { opacidadCarga } from "./QuantumResultados";

const TX = QUANTUM_TEXTOS.campus;
type VistaSede = "ambas" | SedeCampus;

export function QuantumCampus({ campus, anios, anio, onAnio, cargando, anioPesos, alcanceParcial, avisarSinCostos }: {
  campus: ResultadoCampus; anios: readonly number[]; anio: number; onAnio: (a: number) => void; cargando: boolean; anioPesos: number | null; alcanceParcial: boolean;
  /** Solo en la Bóveda local: en Pages los costos se omiten a propósito y no se anuncia. */
  avisarSinCostos: boolean;
}) {
  const [sede, setSede] = useState<VistaSede>("ambas");
  const [pideDinero, setPideDinero] = useState(false);
  const [pideAparte, setPideAparte] = useState(false);
  const [seleccion, setSeleccion] = useState<string | null>(null);
  const conIngresos = tieneIngresos(campus) && anioPesos !== null;
  const costos = conIngresos && tieneCostos(campus) ? campus.costos ?? null : null;
  const dinero: MedidaCampus = costos ? "margen" : "ingresos";
  const medida: MedidaCampus = conIngresos && pideDinero ? dinero : "alumnos";
  const separable = medida === "margen" && tieneInvestigacion(campus);
  const aparte = separable && pideAparte;
  const i = Math.max(0, anios.indexOf(anio));
  const marcas = useMemo(() => ({ Antofagasta: marcasDeSede(campus, "Antofagasta", medida, i, aparte), Coquimbo: marcasDeSede(campus, "Coquimbo", medida, i, aparte) }), [campus, medida, i, aparte]);
  const enMapa = useMemo(() => (sede === "ambas" ? [] : paraMapa(marcas[sede], medida, aparte)), [marcas, sede, medida, aparte]);
  const filas = useMemo(() => filasCampus(campus, medida, i, aparte), [campus, medida, i, aparte]);
  const elegida = (sede === "ambas" ? SEDES_CAMPUS.flatMap((s) => marcas[s]) : marcas[sede]).find((m) => m.clave === seleccion) ?? null;
  const sinCosto = useMemo(() => carrerasSinCosto(campus), [campus]);
  const nota = TX.unidadMedida[aparte ? "margenAparte" : medida].replace("{anioCosto}", String(costos?.anio_base ?? "")).replace("{anio}", String(anioPesos ?? ""));
  const titulo = costos ? TX.tituloCostos : TX.titulo;
  const ariaTabla = TX.tabla.aria.replace("{medida}", TX.medidas[medida]).replace("{anio}", String(anio));
  // Al pasar a una sede, la unidad elegida se conserva si es de ella.
  const cambiarSede = (s: VistaSede) => { setSede(s); if (s !== "ambas") setSeleccion((k) => (k?.startsWith(`${s}|`) ? k : null)); };
  const aria = (s: SedeCampus) => TX.mapaAria.replace("{sede}", TX.sedes[s]).replace("{anio}", String(anio)).replace("{medida}", TX.medidas[medida].toLowerCase());
  const leyenda = medida === "margen" ? <LeyendaMargen aparte={aparte} /> : <Leyenda />;
  return (
    <section className={`${CARD} min-w-0 space-y-4`} aria-label={titulo} aria-busy={cargando}>
      <Titulo sub={TX.sub}>{titulo}</Titulo>
      <div className="flex flex-wrap items-center gap-3">
        <Segmentado etiqueta={TX.sede} valor={sede} onCambio={cambiarSede} opciones={[{ id: "ambas", label: TX.lasDos }, ...SEDES_CAMPUS.map((s) => ({ id: s, label: TX.sedes[s] }))]} />
        {conIngresos ? <Segmentado etiqueta={TX.medida} valor={medida} onCambio={(m) => setPideDinero(m !== "alumnos")} opciones={[{ id: "alumnos", label: TX.medidas.alumnos }, { id: dinero, label: TX.medidas[dinero] }]} /> : null}
        <p className="text-sm text-[var(--portal-muted)]">{nota}</p>
        {separable ? (
          <div className="flex basis-full flex-wrap items-center gap-x-3 text-sm">
            <label className="flex min-h-11 cursor-pointer items-center gap-2 text-[var(--portal-fg)]">
              <input type="checkbox" className="h-4 w-4 accent-[var(--ucn-azul-claro)]" checked={pideAparte} onChange={(e) => setPideAparte(e.target.checked)} />{TX.verAparte}
            </label>
            <p className="text-[var(--portal-muted)]">{TX.notaAparte}</p>
          </div>
        ) : null}
        {avisarSinCostos && conIngresos && !costos ? <p className="basis-full text-sm text-[var(--portal-muted)]">{TX.sinCostos}</p> : null}
      </div>
      <QuantumLineaTiempo anios={anios} anio={anio} onAnio={onAnio} sinMarco />
      {sede === "ambas" ? (
        <div className={opacidadCarga(cargando)}>
          <QuantumCampusDoble campus={campus} marcas={marcas} medida={medida} aparte={aparte} i={i} anio={anio} seleccion={seleccion} onSeleccion={setSeleccion} aria={aria} leyenda={leyenda} />
        </div>
      ) : (
        <div className={`grid min-w-0 gap-4 xl:grid-cols-[minmax(0,1fr)_20rem] ${opacidadCarga(cargando)}`}>
          <div className="min-w-0 space-y-2">
            <QuantumCampusMapa sede={sede} marcas={enMapa} seleccion={seleccion} onSeleccion={setSeleccion} aria={aria(sede)} />
            {leyenda}
          </div>
          <div className="min-w-0 space-y-3">
            <Total campus={campus} sedes={sede} nombre={TX.sedes[sede]} medida={medida} aparte={aparte} i={i} anio={anio} />
            <ListaUnidades angosta marcas={marcas[sede]} sede={TX.sedes[sede]} medida={medida} seleccion={seleccion} onSeleccion={setSeleccion} />
          </div>
        </div>
      )}
      <div aria-live="polite">
        {elegida ? <Ficha unidad={elegida.unidad} medida={medida} aparte={aparte} i={i} anio={anio} sinDatos={costos?.carreras_sin_datos ?? []} onCerrar={() => setSeleccion(null)} /> : <p className="text-sm text-[var(--portal-muted)]">{TX.elegir}</p>}
      </div>
      <details className="rounded-md border border-[var(--boveda-linea)] px-3 py-2">
        <summary className="min-h-8 cursor-pointer text-sm font-semibold text-[var(--portal-fg)]">{TX.tabla.titulo}</summary>
        <div className="mt-2">
          {medida === "margen" ? <TablaMargen filas={filas} aparte={aparte} etiqueta={ariaTabla} /> : <TablaScroll etiqueta={ariaTabla}>
            <table className="w-full min-w-[38rem] border-collapse">
              <thead><tr>
                <th scope="col" className={TH}>{TX.tabla.unidad}</th><th scope="col" className={TH}>{TX.tabla.sede}</th>
                <th scope="col" className={`${TH} text-right`}>{TX.tabla.base}</th><th scope="col" className={`${TH} text-right`}>{TX.tabla.escenario}</th><th scope="col" className={`${TH} text-right`}>{TX.tabla.diferencia}</th>
              </tr></thead>
              <tbody>
                {filas.map((f) => (
                  <tr key={f.clave} className={FILA}>
                    <th scope="row" className={`${TD} text-left font-medium`}>{f.unidad.facultad}{f.ubicada ? null : <span className="font-normal text-[var(--portal-muted)]"> ({TX.tabla.sinUbicacion})</span>}</th>
                    <td className={TD}>{nombreSede(f.unidad.sede)}</td>
                    <td className={`${TD} whitespace-nowrap text-right tabular-nums`}>{f.valor ? cifra(f.valor.base, medida) : "—"}</td>
                    <td className={`${TD} whitespace-nowrap text-right tabular-nums`}>{f.valor ? cifra(f.valor.escenario, medida) : "—"}</td>
                    <td className={`${TD} whitespace-nowrap text-right tabular-nums`}>{f.valor ? cambio(f.valor, medida) : "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </TablaScroll>}
        </div>
      </details>
      <div className="space-y-1 text-sm leading-6 text-[var(--portal-muted)]">
        {medida === "margen" && costos ? <p>{TX.margen.nota.replace("{anio}", String(costos.anio_base))}</p> : null}
        {medida === "margen" && costos && sinCosto.length > 0 ? <p>{TX.margen.sinDatos.replace("{anio}", String(costos.anio_base)).replace("{carreras}", () => sinCosto.join(", "))}</p> : null}
        {alcanceParcial ? <p>{TX.alcance}</p> : null}
        <p>{TX.escala} {TX.edificios}</p>
        <p>{TX.creditos}</p>
      </div>
    </section>
  );
}

function Leyenda() {
  const tonos = [{ c: COLOR_BAJA, t: TX.leyenda.baja }, { c: COLOR_NEUTRO, t: TX.leyenda.igual.replace("{banda}", String(BANDA_NEUTRA).replace(".", ",")) }, { c: COLOR_SUBE, t: TX.leyenda.sube }];
  return (
    <ul aria-label={TX.leyenda.titulo} className="flex flex-wrap gap-x-4 gap-y-1 text-sm text-[var(--portal-fg)]">
      <li className="flex items-center gap-2"><span aria-hidden="true" className="h-4 w-2 rounded-sm bg-[var(--portal-muted)]" />{TX.leyenda.columna}</li>
      <li className="flex items-center gap-2"><span aria-hidden="true" className="h-2 w-4 rounded-[50%] border-2 border-[var(--portal-fg)]" />{TX.leyenda.anillo}</li>
      {tonos.map((x) => <li key={x.c} className="flex items-center gap-2"><span aria-hidden="true" className="h-3 w-3 rounded-sm" style={{ background: x.c }} />{x.t}</li>)}
    </ul>
  );
}

/** Detalle de la unidad elegida en ese año: cabecera y, según la medida, una cifra (base, escenario, diferencia) o ingreso, costo y margen. */
function Ficha({ unidad, medida, aparte, i, anio, sinDatos, onCerrar }: { unidad: UnidadCampus; medida: MedidaCampus; aparte: boolean; i: number; anio: number; sinDatos: readonly string[]; onCerrar: () => void }) {
  return (
    <section aria-label={unidad.facultad} className="space-y-3 rounded-md border border-[var(--ucn-azul-borde)] p-4">
      <div className="flex flex-wrap items-center gap-3">
        <h4 className="text-base font-semibold text-[var(--portal-fg)]">{unidad.facultad}</h4>
        <span className="text-sm text-[var(--portal-muted)]">{unidad.sede}, {anio}</span>
        {ubicacionDe(unidad)?.referencial ? <Insignia tono="aviso" titulo={TX.referencialAyuda}>{TX.referencial}</Insignia> : null}
        <button type="button" className={`${BOTON} ml-auto min-h-11`} onClick={onCerrar}>{TX.ficha.cerrar}</button>
      </div>
      {medida === "margen" ? <DetalleMargen unidad={unidad} i={i} anio={anio} aparte={aparte} sinDatos={sinDatos} /> : <DetalleSimple unidad={unidad} medida={medida} i={i} anio={anio} />}
    </section>
  );
}

/** Base, escenario, diferencia y las carreras de la unidad con estudiantes proyectados ese año. */
function DetalleSimple({ unidad, medida, i, anio }: { unidad: UnidadCampus; medida: MedidaSimple; i: number; anio: number }) {
  const v = valorEn(unidad, medida, i);
  const carreras = unidad.carreras.map((c) => ({ c, v: valorEn(c, medida, i), n: valorEn(c, "alumnos", i) }))
    .filter((x) => x.v !== null && x.n !== null && Math.max(x.n.base, x.n.escenario) >= 0.5).sort((a, b) => b.v!.escenario - a.v!.escenario);
  if (!v) return null;
  return (
    <>
      <div className="grid gap-2 sm:grid-cols-3">
        <Metrica etiqueta={TX.ficha.base} valor={cifra(v.base, medida)} />
        <Metrica etiqueta={TX.ficha.escenario} valor={cifra(v.escenario, medida)} />
        <Metrica etiqueta={TX.ficha.diferencia} valor={cambio(v, medida)} />
      </div>
      {carreras.length === 0 ? <p className="text-sm text-[var(--portal-muted)]">{TX.ficha.sinCarreras.replace("{anio}", String(anio))}</p> : (
        <TablaScroll etiqueta={`${TX.ficha.carreras}: ${unidad.facultad}`}>
          <table className="w-full min-w-[34rem] border-collapse">
            <thead><tr>
              <th scope="col" className={TH}>{TX.ficha.carreras}</th>
              <th scope="col" className={`${TH} text-right`}>{TX.ficha.base}</th><th scope="col" className={`${TH} text-right`}>{TX.ficha.escenario}</th><th scope="col" className={`${TH} text-right`}>{TX.ficha.diferencia}</th>
            </tr></thead>
            <tbody>
              {carreras.map(({ c, v: x, n }) => (
                <tr key={c.codigo} className={FILA}>
                  <th scope="row" className={`${TD} text-left font-medium`}>{c.nombre} ({c.codigo}) <PocosCasos n={Math.round(n!.escenario)} /></th>
                  <td className={`${TD} whitespace-nowrap text-right tabular-nums`}>{cifra(x!.base, medida)}</td>
                  <td className={`${TD} whitespace-nowrap text-right tabular-nums`}>{cifra(x!.escenario, medida)}</td>
                  <td className={`${TD} whitespace-nowrap text-right tabular-nums`}>{cambio(x!, medida)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </TablaScroll>
      )}
    </>
  );
}
