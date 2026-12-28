"use client";

// Barra de alcance y escenario de DAI Quantum: alcance, horizonte, escenario guardado a comparar con la base y guardar/duplicar/exportar.
// Presentacional: el estado y las llamadas a la API viven en SimuladorQuantum.
import { useId, useMemo, useRef, useState, type ReactNode } from "react";

import type { CatalogoPrograma, EscenarioGuardado, FormatoExportacion, TipoAlcance } from "../lib/quantum";
import { QUANTUM_TEXTOS } from "../lib/quantumTextos";
import { BOTON, CARD, ETIQUETA_CAMPO, INPUT, SELECT } from "./NeuralUI";
import { QuantumSelectorAlcance } from "./QuantumSelectorAlcance";
import { SimuladorCopiarEnlace } from "./SimuladorCopiarEnlace";

const TX = QUANTUM_TEXTOS.filtros;
const TIPOS: TipoAlcance[] = ["ucn", "sede", "facultad", "carreras"];

/** Valores que se pueden elegir para un tipo de alcance, ya ordenados («valor» es el que viaja a la API). */
function opcionesDe(tipo: TipoAlcance, catalogo: readonly CatalogoPrograma[]): { valor: string; etiqueta: string }[] {
  if (tipo === "ucn") return [];
  const unicos = (campo: "sede" | "facultad") => [...new Set(catalogo.map((p) => p[campo]).filter((v): v is string => !!v))].sort((a, b) => a.localeCompare(b, "es"));
  if (tipo === "sede" || tipo === "facultad") return unicos(tipo).map((v) => ({ valor: v, etiqueta: v }));
  return catalogo.map((p) => ({ valor: p.cod_programa, etiqueta: p.nombre ?? p.cod_programa })).sort((a, b) => a.etiqueta.localeCompare(b.etiqueta, "es"));
}

export interface PropsEscenarios {
  /** Compact control shown in the same row (the text assistant). */
  children?: ReactNode;
  catalogo: readonly CatalogoPrograma[];
  alcance: { tipo: TipoAlcance; valores: string[] };
  onAlcance: (a: { tipo: TipoAlcance; valores: string[] }) => void;
  horizonte: number;
  horizontes: readonly number[];
  onHorizonte: (h: number) => void;
  nombre: string;
  onNombre: (n: string) => void;
  guardados: readonly EscenarioGuardado[];
  /** Id del escenario guardado que se compara con la base; vacío: el escenario en edición. */
  seleccionId: string;
  onSeleccion: (id: string) => void;
  sucio: boolean;
  ocupado: boolean;
  onGuardar: () => void;
  /** Guarda lo que hay en el formulario como un escenario nuevo, sin tocar el cargado. */
  onGuardarNuevo: () => void;
  /** Hay un escenario cargado o variables puestas, y el formulario puede representarlo entero. */
  puedeGuardarNuevo: boolean;
  onDuplicar: () => void;
  onExportar: (f: FormatoExportacion) => void;
  /** El usuario es el autor del escenario elegido o un administrador: puede archivarlo. */
  puedeArchivar: boolean;
  onArchivar: () => void;
  /** Solo con el motor en el navegador: los escenarios viven en este navegador y se comparten con un archivo. */
  compartir?: { onExportarTodos: () => void; onImportar: (archivo: File) => void };
}

export function QuantumEscenarios(p: PropsEscenarios) {
  const id = useId();
  const entradaArchivo = useRef<HTMLInputElement>(null);
  const [compartirAbierto, setCompartirAbierto] = useState(false);
  const valores = useMemo(() => opcionesDe(p.alcance.tipo, p.catalogo), [p.alcance.tipo, p.catalogo]);
  const hayGuardado = p.seleccionId !== "";
  const puedeGuardar = !p.ocupado && p.nombre.trim() !== "" && (!hayGuardado || p.sucio);
  const puedeUsarGuardado = !p.ocupado && hayGuardado && !p.sucio;
  // La ayuda ya no ocupa una línea: va como `title` (al pasar el cursor) y como descripción accesible de los botones que están deshabilitados.
  const ayudaGuardar = p.nombre.trim() === "" ? TX.guardarSinNombre : hayGuardado && !p.sucio ? TX.guardarSinCambios : "";
  const ayudaUsar = p.ocupado ? "" : !hayGuardado ? TX.sinGuardar : p.sucio ? `${TX.cambiosSinGuardar} ${TX.sinGuardar}` : "";
  const ayudaDuplicar = puedeUsarGuardado ? undefined : ayudaUsar || undefined;
  const ayudaGuardarVisible = puedeGuardar ? undefined : ayudaGuardar || undefined;
  // With no name, `ayudaGuardarVisible` already explains both save buttons.
  const ayudaGuardarNuevo = !p.ocupado && p.nombre.trim() !== "" && !p.puedeGuardarNuevo ? TX.sinGuardarNuevo : undefined;
  return (
    <section className={`${CARD} !p-2.5 sm:!p-3`} aria-label={TX.etiqueta}>
      <div className="flex flex-wrap items-end gap-x-2 gap-y-2">
        <div>
          <label htmlFor={`${id}-tipo`} className={ETIQUETA_CAMPO}>{TX.alcance}</label>
          <select id={`${id}-tipo`} className={`${SELECT} w-28`} value={p.alcance.tipo} onChange={(e) => p.onAlcance({ tipo: e.target.value as TipoAlcance, valores: [] })}>
            {TIPOS.map((t) => <option key={t} value={t}>{TX.tipos[t]}</option>)}
          </select>
        </div>
        {p.alcance.tipo === "ucn" ? null : p.alcance.tipo === "sede" ? (
          <div className="min-w-40 max-w-xs flex-1">
            <label htmlFor={`${id}-valor`} className={ETIQUETA_CAMPO}>{TX.tipos[p.alcance.tipo]}</label>
            <select id={`${id}-valor`} className={SELECT} value={p.alcance.valores[0] ?? ""} onChange={(e) => p.onAlcance({ tipo: p.alcance.tipo, valores: e.target.value === "" ? [] : [e.target.value] })}>
              <option value="">{TX.elegir}</option>
              {valores.map((v) => <option key={v.valor} value={v.valor}>{v.etiqueta}</option>)}
            </select>
          </div>
        ) : (
          <QuantumSelectorAlcance catalogo={p.catalogo} tipo={p.alcance.tipo} valores={p.alcance.valores} etiqueta={TX.tipos[p.alcance.tipo]} onCambio={(valores) => p.onAlcance({ tipo: p.alcance.tipo, valores })} />
        )}
        <div>
          <label htmlFor={`${id}-hor`} className={ETIQUETA_CAMPO}>{TX.horizonte}</label>
          <select id={`${id}-hor`} className={`${SELECT} w-24`} value={p.horizonte} onChange={(e) => p.onHorizonte(Number(e.target.value))}>
            {p.horizontes.map((h) => <option key={h} value={h}>{h === 1 ? TX.unAnio : TX.anios.replace("{n}", String(h))}</option>)}
          </select>
        </div>
        <div className="min-w-40 max-w-[16rem] flex-1">
          <label htmlFor={`${id}-esc`} className={ETIQUETA_CAMPO}>{TX.escenario}</label>
          <select id={`${id}-esc`} className={SELECT} value={p.seleccionId} onChange={(e) => p.onSeleccion(e.target.value)}>
            <option value="">{TX.enEdicion}</option>
            {p.guardados.map((g) => <option key={g.id} value={g.id}>{g.nombre}</option>)}
          </select>
        </div>
        <button type="button" className={`${BOTON} min-h-11`} aria-expanded={compartirAbierto} aria-controls={`${id}-compartir`} onClick={() => setCompartirAbierto((a) => !a)}>
          {QUANTUM_TEXTOS.simulador.guardarCompartir} <span aria-hidden="true">{compartirAbierto ? "▴" : "▾"}</span>
        </button>
        <SimuladorCopiarEnlace />
        {p.children}
      </div>
      {/* On paper the selects are hidden, so the page states what it shows. */}
      <p data-solo-imprimir className="text-sm text-[var(--portal-fg)]">
        {TX.alcance}: {p.alcance.tipo === "ucn" ? TX.tipos.ucn : `${TX.tipos[p.alcance.tipo]} · ${p.alcance.valores.map((v) => valores.find((o) => o.valor === v)?.etiqueta ?? v).join(", ") || TX.elegir}`} · {TX.horizonte}: {p.horizonte === 1 ? TX.unAnio : TX.anios.replace("{n}", String(p.horizonte))}
      </p>
      <p data-no-imprimir className="mt-2 text-xs text-[var(--portal-muted)]">{QUANTUM_TEXTOS.simulador.enlaceNota}</p>
      {p.sucio ? <p className="mt-1 text-sm font-medium text-[var(--portal-fg)]">{TX.cambiosSinGuardar}</p> : null}
      <div id={`${id}-compartir`} className={compartirAbierto ? "mt-2 flex flex-wrap items-end gap-x-2 gap-y-2 border-t border-[var(--boveda-linea)] pt-2" : "hidden"}>
        <div className="min-w-36 max-w-[14rem] flex-1">
          <label htmlFor={`${id}-nombre`} className={ETIQUETA_CAMPO}>{TX.nombre}</label>
          <input id={`${id}-nombre`} className={INPUT} type="text" maxLength={120} value={p.nombre} onChange={(e) => p.onNombre(e.target.value)} />
        </div>
        <span title={ayudaGuardarVisible} className="inline-flex">
          <button type="button" className={`${BOTON} min-h-11`} disabled={!puedeGuardar} onClick={p.onGuardar} aria-describedby={ayudaGuardarVisible ? `${id}-ayuda-g` : undefined}>{TX.guardar}</button>
        </span>
        <button type="button" className={`${BOTON} min-h-11`} disabled={p.ocupado || p.nombre.trim() === "" || !p.puedeGuardarNuevo} onClick={p.onGuardarNuevo} aria-describedby={ayudaGuardarNuevo ? `${id}-ayuda-n` : ayudaGuardarVisible ? `${id}-ayuda-g` : undefined}>{TX.guardarNuevo}</button>
        <span title={ayudaDuplicar} className="inline-flex">
          <button type="button" className={`${BOTON} min-h-11`} disabled={!puedeUsarGuardado} onClick={p.onDuplicar} aria-describedby={ayudaDuplicar ? `${id}-ayuda-u` : undefined}>{TX.duplicar}</button>
        </span>
        {hayGuardado && p.puedeArchivar ? <button type="button" className={`${BOTON} min-h-11`} disabled={p.ocupado} onClick={p.onArchivar}>{TX.archivar}</button> : null}
        <span title={ayudaDuplicar} className="inline-flex">
          <fieldset className="flex items-center gap-2 border-0 p-0" disabled={!puedeUsarGuardado} aria-label={TX.exportar} aria-describedby={ayudaDuplicar ? `${id}-ayuda-u` : undefined}>
            <span className="text-sm font-semibold text-[var(--portal-fg)]" aria-hidden="true">{TX.exportar}</span>
            <button type="button" className={`${BOTON} min-h-11 !px-3`} onClick={() => p.onExportar("csv")} aria-label={TX.exportarCsv} title={TX.exportarCsv}>{TX.csvCorto}</button>
            <button type="button" className={`${BOTON} min-h-11 !px-3`} onClick={() => p.onExportar("json")} aria-label={TX.exportarJson} title={TX.exportarJson}>{TX.jsonCorto}</button>
          </fieldset>
        </span>
        {p.compartir ? (
          <div className="flex items-center gap-2" role="group" aria-label={TX.compartir}>
            <button type="button" className={`${BOTON} min-h-11`} disabled={p.ocupado} title={TX.exportarEscenariosAyuda} onClick={p.compartir.onExportarTodos}>{TX.exportarEscenarios}</button>
            <button type="button" className={`${BOTON} min-h-11`} disabled={p.ocupado} title={TX.importarEscenariosAyuda} onClick={() => entradaArchivo.current?.click()}>{TX.importarEscenarios}</button>
            <input
              ref={entradaArchivo} type="file" accept="application/json,.json" className="sr-only" tabIndex={-1} aria-label={TX.importarEscenarios}
              onChange={(e) => { const f = e.target.files?.[0]; e.target.value = ""; if (f) p.compartir?.onImportar(f); }}
            />
          </div>
        ) : null}
        {ayudaGuardarVisible ? <p id={`${id}-ayuda-g`} className="basis-full text-xs text-[var(--portal-muted)]">{ayudaGuardarVisible}</p> : null}
        {ayudaGuardarNuevo ? <p id={`${id}-ayuda-n`} className="basis-full text-xs text-[var(--portal-muted)]">{ayudaGuardarNuevo}</p> : null}
        {ayudaDuplicar ? <p id={`${id}-ayuda-u`} className="basis-full text-xs text-[var(--portal-muted)]">{ayudaDuplicar}</p> : null}
      </div>
      {p.compartir ? <p className="mt-2 text-sm text-[var(--portal-muted)]">{TX.avisoLocal}</p> : null}
    </section>
  );
}
