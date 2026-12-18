"use client";

// Vista «Campus» de DAI Quantum (D143): estudiantes, ingreso por arancel y (si hay datos) costo directo de docencia de cada unidad sobre el modelo 3D de su sede, año a año, de la base al escenario.
// El mapa es una forma de mirar: la lista de unidades (teclado), la ficha y la tabla entregan las mismas cifras sin él. Solo agregados por unidad y carrera.
import { useEffect, useMemo, useState } from "react";

import { hayDocentes, textoCambioRazon, textoRazon } from "../lib/campusDocentes";
import { cuantasUnidades, facultadesElegibles, sedesDeFacultad, verCampus, type NivelCampus } from "../lib/campusNiveles";
import {
  BANDA_NEUTRA, COLOR_BAJA, COLOR_NEUTRO, COLOR_SUBE, MARGEN_MINIMO_PCT, SEDES_CAMPUS, carrerasSinCosto, conPlanta, filasCampus, marcasDeSede, tieneCostos, tieneIngresos, tieneInvestigacion, ubicacionDe, valorEn,
  type MedidaCampus, type SedeCampus,
} from "../lib/campusUnidades";
import { formatoCifra, formatoUnDecimal, type ResultadoCampus, type UnidadCampus } from "../lib/quantum";
import { QUANTUM_TEXTOS } from "../lib/quantumTextos";
import { BOTON, CARD, FILA, SELECT, Insignia, Metrica, PocosCasos, Segmentado, TablaScroll, TD, TH, Titulo } from "./NeuralUI";
import { QuantumCampusDocentes } from "./QuantumCampusDocentes";
import { QuantumCampusDoble } from "./QuantumCampusDoble";
import { QuantumCampusMapa } from "./QuantumCampusMapa";
import { DetalleMargen, LeyendaMargen, nombreSede, TablaMargen } from "./QuantumCampusMargen";
import { cambio, cifra, ListaUnidades, paraMapa, Total, type MedidaSimple } from "./QuantumCampusUnidades";
import { QuantumLineaTiempo } from "./QuantumLineaTiempo";
import { opacidadCarga } from "./QuantumResultados";

const TX = QUANTUM_TEXTOS.campus;
type VistaSede = "ambas" | SedeCampus;
/** Lo que pide quien mira: dinero es «Ingreso y costo» (o solo ingreso, sin costos). */
type PideMedida = "dinero" | "alumnos" | "docentes";

export function QuantumCampus({ campus: completo, anios, anio, onAnio, cargando, anioPesos, alcanceParcial, avisarSinCostos, pideAparte, soloTitulacion, facultadPedida = null }: {
  campus: ResultadoCampus; anios: readonly number[]; anio: number; onAnio: (a: number) => void; cargando: boolean; anioPesos: number | null; alcanceParcial: boolean;
  /** Solo en la Bóveda local: en Pages los costos se omiten a propósito y no se anuncia. */
  avisarSinCostos: boolean;
  /** «Ver investigación aparte»: una sola casilla para las dos pestañas, en el resumen que va sobre el mapa. */
  pideAparte: boolean;
  /** La única variable activa es Titulación, que no mueve nada de lo que muestra el mapa: se avisa. */
  soloTitulacion: boolean;
  /** Una facultad que otra pestaña pide ver aquí (D152). `n` crece con cada petición: pedir la misma otra vez, tras cambiar el filtro, vuelve a aplicarla. */
  facultadPedida?: { facultad: string; n: number } | null;
}) {
  const [pideSede, setSede] = useState<VistaSede>("ambas");
  const [nivel, setNivel] = useState<NivelCampus>("facultades");
  const [pideFacultad, setFacultad] = useState<string | null>(facultadPedida?.facultad ?? null);
  const [seleccion, setSeleccion] = useState<string | null>(null);
  const pedidaN = facultadPedida?.n ?? 0;
  // Cada petición nueva pone esa facultad en el filtro (y deja la unidad elegida, que ya no sería de ella).
  useEffect(() => { if (facultadPedida) { setFacultad(facultadPedida.facultad); setSeleccion(null); } },
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [pedidaN]);
  const facultades = useMemo(() => facultadesElegibles(completo), [completo]);
  const facultad = pideFacultad !== null && facultades.includes(pideFacultad) ? pideFacultad : null;
  // Una facultad de una sola sede lleva el mapa a esa sede; al quitarla vuelve la vista que había.
  const suyas = useMemo(() => (facultad === null ? [] : sedesDeFacultad(completo, facultad)), [completo, facultad]);
  const sede: VistaSede = suyas.length === 1 ? (suyas[0] as SedeCampus) : pideSede;
  const campusNivel = useMemo(() => verCampus(completo, nivel, facultad), [completo, nivel, facultad]);
  // Abre en ingreso y costo (o solo ingreso, si no hay costos). Lo que no hay se cambia por ingreso y, sin ingreso, por estudiantes.
  const [pide, setPide] = useState<PideMedida>("dinero");
  const conIngresos = tieneIngresos(campusNivel) && anioPesos !== null;
  const conDocentes = hayDocentes(completo.docentes);
  const costos = conIngresos && tieneCostos(campusNivel) ? campusNivel.costos ?? null : null;
  const dinero: MedidaCampus = costos ? "margen" : "ingresos";
  const pedida: PideMedida = pide === "docentes" ? (conDocentes ? pide : conIngresos ? "dinero" : "alumnos") : pide === "dinero" && !conIngresos ? "alumnos" : pide;
  const medida: MedidaCampus = pedida === "dinero" ? dinero : pedida;
  const opciones = [...(conIngresos ? [dinero] : []), "alumnos" as const, ...(conDocentes ? ["docentes" as const] : [])];
  // La razón solo se muestra por facultad: la planta se reparte según los ramos, así que por departamento no sería la de su propia planta. El nivel que había vuelve al elegir otra medida.
  const nivelVisto: NivelCampus = medida === "docentes" ? "facultades" : nivel;
  const campus = useMemo(() => (medida === "docentes" ? conPlanta(verCampus(completo, "facultades", facultad)) : campusNivel), [completo, campusNivel, facultad, medida]);
  const separable = medida === "margen" && tieneInvestigacion(campus);
  const aparte = separable && pideAparte;
  const i = Math.max(0, anios.indexOf(anio));
  const marcas = useMemo(() => ({ Antofagasta: marcasDeSede(campus, "Antofagasta", medida, i, aparte), Coquimbo: marcasDeSede(campus, "Coquimbo", medida, i, aparte) }), [campus, medida, i, aparte]);
  const enMapa = useMemo(() => (sede === "ambas" ? [] : paraMapa(marcas[sede], medida, aparte)), [marcas, sede, medida, aparte]);
  const filas = useMemo(() => filasCampus(campus, medida, i, aparte), [campus, medida, i, aparte]);
  const elegida = (sede === "ambas" ? SEDES_CAMPUS.flatMap((s) => marcas[s]) : marcas[sede]).find((m) => m.clave === seleccion) ?? null;
  const sinCosto = useMemo(() => carrerasSinCosto(campus), [campus]);
  const nota = TX.unidadMedida[aparte ? "margenAparte" : medida].replace("{anioCosto}", String(costos?.anio_costos ?? "")).replace("{anio}", String(anioPesos ?? ""));
  const titulo = costos ? TX.tituloCostos : TX.titulo;
  const ariaTabla = TX.tabla.aria.replace("{medida}", TX.medidas[medida]).replace("{anio}", String(anio));
  // Al pasar a una sede, la unidad elegida se conserva si es de ella.
  const cambiarSede = (s: VistaSede) => { setSede(s); if (facultad !== null && suyas.length === 1 && s !== sede) setFacultad(null); if (s !== "ambas") setSeleccion((k) => (k?.startsWith(`${s}|`) ? k : null)); };
  const cambiarNivel = (n: NivelCampus) => { setNivel(n); setSeleccion(null); };
  const elegirFacultad = (f: string | null) => { setFacultad(f); setSeleccion(null); };
  const hayCompartidos = SEDES_CAMPUS.some((s) => (sede === "ambas" || sede === s) && new Set(marcas[s].map((m) => m.ubicacion.ancla)).size < marcas[s].length);
  const aria = (s: SedeCampus) => TX.mapaAria.replace("{sede}", TX.sedes[s]).replace("{anio}", String(anio)).replace("{medida}", TX.medidas[medida].toLowerCase());
  const leyenda = (
    <div className="space-y-1">
      {medida === "margen" ? <LeyendaMargen aparte={aparte} /> : <Leyenda />}
      {hayCompartidos ? <p className="flex items-center gap-2 text-sm text-[var(--portal-fg)]"><span aria-hidden="true" className="h-2 w-6 rounded-full bg-[#9dbad6]/60" />{TX.leyenda.bandeja}</p> : null}
    </div>
  );
  return (
    <section className={`${CARD} min-w-0 space-y-4`} aria-label={titulo} aria-busy={cargando}>
      <Titulo sub={TX.sub}>{titulo}</Titulo>
      {soloTitulacion ? <p role="status" className="rounded-md border border-[var(--ucn-azul-borde)] px-3 py-2 text-sm text-[var(--portal-fg)]">{TX.soloTitulacion}</p> : null}
      <div className="flex flex-wrap items-center gap-3">
        {medida === "docentes" ? null : <Segmentado etiqueta={TX.nivel.etiqueta} valor={nivel} onCambio={cambiarNivel} opciones={[{ id: "facultades", label: TX.nivel.facultades }, { id: "unidades", label: TX.nivel.unidades }]} />}
        <label className="flex items-center gap-2 text-sm text-[var(--portal-muted)]">
          {TX.facultad}
          <select className={`${SELECT} max-w-[18rem]`} value={facultad ?? ""} onChange={(ev) => elegirFacultad(ev.target.value || null)}>
            <option value="">{TX.todas}</option>
            {facultades.map((f) => <option key={f} value={f}>{f}</option>)}
          </select>
        </label>
        <p className="text-sm text-[var(--portal-muted)]">{medida === "docentes" ? TX.nivelSoloFacultad : TX.nivelNota[nivel]}</p>
      </div>
      <div className="flex flex-wrap items-center gap-3">
        <Segmentado etiqueta={TX.sede} valor={sede} onCambio={cambiarSede} opciones={[{ id: "ambas", label: TX.lasDos }, ...SEDES_CAMPUS.map((s) => ({ id: s, label: TX.sedes[s] }))]} />
        {opciones.length >= 2 ? <Segmentado etiqueta={TX.medida} valor={medida} onCambio={(m) => setPide(m === "alumnos" || m === "docentes" ? m : "dinero")} opciones={opciones.map((id) => ({ id, label: TX.medidas[id] }))} /> : null}
        <p className="text-sm text-[var(--portal-muted)]">{nota}</p>
        {aparte ? (
          <p className="basis-full text-sm text-[var(--portal-muted)]">{TX.notaAparte}</p>
        ) : null}
        {avisarSinCostos && conIngresos && !costos ? <p className="basis-full text-sm text-[var(--portal-muted)]">{TX.sinCostos}</p> : null}
      </div>
      <QuantumLineaTiempo anios={anios} anio={anio} onAnio={onAnio} sinMarco />
      {sede === "ambas" ? (
        <div className={opacidadCarga(cargando)}>
          <QuantumCampusDoble campus={campus} facultad={facultad} nivel={nivelVisto} apilado={nivelVisto === "unidades" && facultad === null} marcas={marcas} medida={medida} aparte={aparte} i={i} anio={anio} seleccion={seleccion} onSeleccion={setSeleccion} aria={aria} leyenda={leyenda} />
        </div>
      ) : (
        <div className={`grid min-w-0 gap-4 xl:grid-cols-[minmax(0,1fr)_20rem] ${opacidadCarga(cargando)}`}>
          <div className="min-w-0 space-y-2">
            {leyenda}
            <QuantumCampusMapa sede={sede} marcas={enMapa} seleccion={seleccion} onSeleccion={setSeleccion} aria={aria(sede)} />
          </div>
          <div className="min-w-0 space-y-3">
            <Total campus={campus} sedes={sede} nombre={facultad ? `${facultad}, ${TX.sedes[sede]}` : TX.sedes[sede]} medida={medida} aparte={aparte} i={i} anio={anio} facultad={facultad} />
            <ListaUnidades angosta marcas={marcas[sede]} sede={TX.sedes[sede]} medida={medida} seleccion={seleccion} onSeleccion={setSeleccion} />
          </div>
        </div>
      )}
      <div aria-live="polite">
        {elegida ? <Ficha unidad={elegida.unidad} medida={medida} aparte={aparte} i={i} anio={anio} sinDatos={costos?.carreras_sin_datos ?? []} onCerrar={() => setSeleccion(null)}
          onUnidades={nivelVisto === "facultades" && medida !== "docentes" && cuantasUnidades(elegida.unidad) > 1 ? () => { setNivel("unidades"); elegirFacultad(elegida.unidad.facultad); } : null}
          onFacultad={elegida.unidad.depende ? () => { const u = elegida.unidad; setNivel("facultades"); setFacultad(null); setSeleccion(`${u.sede}|${u.depende}`); } : null} /> : <p className="text-sm text-[var(--portal-muted)]">{TX.elegir}</p>}
      </div>
      <QuantumCampusDocentes docentes={completo.docentes} anios={anios} anio={anio} i={i} />
      {/* Con estudiantes por profesor, el panel de arriba ya trae la misma tabla. */}
      {medida === "docentes" ? null : <details className="rounded-md border border-[var(--boveda-linea)] px-3 py-2">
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
                    <th scope="row" className={`${TD} text-left font-medium`}>{f.unidad.facultad}{f.unidad.depende ? <span className="block text-xs font-normal text-[var(--portal-muted)]">{f.unidad.depende}</span> : null}{f.ubicada ? null : <span className="font-normal text-[var(--portal-muted)]"> ({TX.tabla.sinUbicacion})</span>}</th>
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
      </details>}
      <div className="space-y-1 text-sm leading-6 text-[var(--portal-muted)]">
        {medida === "margen" ? <p>{TX.margen.cambioNota.replace("{minimo}", String(MARGEN_MINIMO_PCT * 100))}</p> : null}
        {medida === "margen" && costos ? <p>{TX.margen.nota.replace("{anio}", String(costos.anio_costos))}</p> : null}
        {medida === "margen" && costos && nivelVisto === "unidades" ? <p>{TX.costoUnidades}</p> : null}
        {medida === "margen" && costos && sinCosto.length > 0 ? <p>{TX.margen.sinDatos.replace("{anio}", String(costos.anio_costos)).replace("{carreras}", () => sinCosto.join(", "))}</p> : null}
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
function Ficha({ unidad, medida, aparte, i, anio, sinDatos, onCerrar, onUnidades, onFacultad }: {
  unidad: UnidadCampus; medida: MedidaCampus; aparte: boolean; i: number; anio: number; sinDatos: readonly string[]; onCerrar: () => void;
  /** Bajar a sus unidades o subir a su facultad; `null` si no hay a dónde. */
  onUnidades: (() => void) | null; onFacultad: (() => void) | null;
}) {
  return (
    <section aria-label={unidad.facultad} className="space-y-3 rounded-md border border-[var(--ucn-azul-borde)] p-4">
      <div className="flex flex-wrap items-center gap-3">
        <h4 className="text-base font-semibold text-[var(--portal-fg)]">{unidad.facultad}</h4>
        <span className="text-sm text-[var(--portal-muted)]">{unidad.sede}, {anio}{unidad.depende ? ` · ${TX.dependeDe.replace("{facultad}", unidad.depende)}` : ""}</span>
        {ubicacionDe(unidad)?.referencial ? <Insignia tono="aviso" titulo={TX.referencialAyuda}>{TX.referencial}</Insignia> : null}
        <div className="ml-auto flex flex-wrap gap-2">
          {onUnidades ? <button type="button" className={`${BOTON} min-h-11`} onClick={onUnidades}>{TX.verUnidades}</button> : null}
          {onFacultad ? <button type="button" className={`${BOTON} min-h-11`} onClick={onFacultad}>{TX.volverFacultad}</button> : null}
          <button type="button" className={`${BOTON} min-h-11`} onClick={onCerrar}>{TX.ficha.cerrar}</button>
        </div>
      </div>
      {medida === "margen" ? <DetalleMargen unidad={unidad} i={i} anio={anio} aparte={aparte} sinDatos={sinDatos} />
        : medida === "docentes" ? <DetalleDocentes unidad={unidad} i={i} anio={anio} /> : <DetalleSimple unidad={unidad} medida={medida} i={i} anio={anio} />}
    </section>
  );
}

/** Estudiantes por profesor de la facultad: base, escenario y diferencia, con los estudiantes y las JCE de planta de ese año. No hay cifra por carrera. */
function DetalleDocentes({ unidad, i, anio }: { unidad: UnidadCampus; i: number; anio: number }) {
  const v = valorEn(unidad, "docentes", i);
  const p = unidad.planta;
  if (!v || !p) return null;
  return (
    <div className="grid gap-2 sm:grid-cols-3 xl:grid-cols-5">
      <Metrica etiqueta={TX.ficha.base} valor={textoRazon(v.base)} />
      <Metrica etiqueta={TX.ficha.escenario} valor={textoRazon(v.escenario)} />
      <Metrica etiqueta={TX.ficha.diferencia} valor={textoCambioRazon(v)} />
      <Metrica etiqueta={TX.docentes.tabla.estudiantes.replace("{anio}", String(anio))} valor={formatoCifra(Math.round(p.matricula_escenario[i] ?? 0))} />
      <Metrica etiqueta={TX.docentes.tabla.jce} valor={formatoUnDecimal(p.jce_escenario[i] ?? 0)} />
    </div>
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
