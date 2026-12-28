"use client";

// Selector múltiple del alcance de la vista (carreras o facultades y unidades), como lista desplegable con casillas. La selección se aplica al cerrar el
// panel (Listo, Escape o clic fuera), no con cada casilla: así el motor no recalcula por cada clic. Presentacional.
import { useEffect, useId, useMemo, useRef, useState } from "react";

import type { CatalogoPrograma } from "../lib/quantum";
import { carrerasPorFacultad, facultadesDelAlcance, filtrarCarreras, type GrupoCarreras } from "../lib/quantumAjustes";
import { alternarGrupo, estadoGrupo, marcarVisibles } from "../lib/quantumAjustesVista";
import { QUANTUM_TEXTOS } from "../lib/quantumTextos";
import { BOTON, ETIQUETA_CAMPO, INPUT } from "./NeuralUI";
import { ListaDesplegableChecks } from "./ListaDesplegableChecks";
import { AyudaIcono } from "./AyudaIcono";

const TX = QUANTUM_TEXTOS.palancas.ajustes;
const TXF = QUANTUM_TEXTOS.filtros;
const UCN = { tipo: "ucn" as const, valores: [] as string[] };

export interface PropsSelectorAlcance {
  catalogo: readonly CatalogoPrograma[];
  tipo: "facultad" | "carreras";
  valores: readonly string[];
  /** Etiqueta del campo («Carrera», «Facultad»). */
  etiqueta: string;
  onCambio: (valores: string[]) => void;
}

const mismos = (a: ReadonlySet<string>, b: readonly string[]): boolean => a.size === b.length && b.every((v) => a.has(v));

export function QuantumSelectorAlcance({ catalogo, tipo, valores, etiqueta, onCambio }: PropsSelectorAlcance) {
  const id = useId();
  const [sel, setSel] = useState<ReadonlySet<string>>(new Set(valores));
  const [texto, setTexto] = useState("");
  // Lo elegido y aplicado manda: si cambia desde fuera (otro escenario, otro tipo), la selección en edición lo sigue.
  useEffect(() => setSel(new Set(valores)), [valores]);
  const actual = useRef(sel);
  actual.current = sel;
  const opcionesFacultad = useMemo(() => facultadesDelAlcance(catalogo, UCN), [catalogo]);
  const grupos = useMemo(() => carrerasPorFacultad(catalogo, UCN), [catalogo]);
  const visibles = useMemo(() => filtrarCarreras(grupos, texto), [grupos, texto]);
  const aplicar = () => { if (!mismos(actual.current, valores)) onCambio([...actual.current]); };
  const alternar = (v: string, marcado: boolean) => setSel((s) => { const n = new Set(s); if (marcado) n.add(v); else n.delete(v); return n; });
  const casilla = (clave: string, nombre: string) => (
    <li key={clave}>
      <label className="flex min-h-8 cursor-pointer items-center gap-2 text-sm text-[var(--portal-fg)]">
        <input type="checkbox" className="h-4 w-4 shrink-0 accent-[var(--ucn-azul-claro)]" checked={sel.has(clave)} onChange={(ev) => alternar(clave, ev.target.checked)} />
        <span className="min-w-0">{nombre}</span>
      </label>
    </li>
  );
  const nombreCarrera = (cod: string) => catalogo.find((p) => p.cod_programa === cod)?.nombre ?? cod;
  const n = valores.length;
  const resumen = n === 0 ? TXF.elegir
    : n === 1 ? (tipo === "carreras" ? nombreCarrera(valores[0]) : valores[0])
    : (tipo === "carreras" ? QUANTUM_TEXTOS.palancas.alcanceNombre.carreras : QUANTUM_TEXTOS.palancas.alcanceNombre.facultades).replace("{n}", String(n));
  return (
    <div className="min-w-40 max-w-xs flex-1">
      <div className="flex flex-wrap items-center gap-x-1">
        <span id={`${id}-t`} className={ETIQUETA_CAMPO}>{etiqueta}</span>
        <AyudaIcono nombre={etiqueta} texto={TXF.variasAyuda} idTexto={`${id}-ayuda`} />
      </div>
      <div aria-labelledby={`${id}-t`} aria-describedby={`${id}-ayuda`} role="group">
        <ListaDesplegableChecks etiqueta={resumen} nombrePanel={etiqueta} onCerrar={aplicar}>
          {tipo === "facultad" ? (
            <ul className="space-y-0.5">{opcionesFacultad.map((f) => casilla(f, f))}</ul>
          ) : (
            <>
              <div>
                <label htmlFor={`${id}-q`} className="text-sm font-medium text-[var(--portal-muted)]">{TX.buscar}</label>
                <input id={`${id}-q`} type="search" className={`${INPUT} mt-1`} value={texto} onChange={(ev) => setTexto(ev.target.value)} autoComplete="off" />
              </div>
              <div className="flex flex-wrap gap-2">
                <button type="button" className={`${BOTON} !h-8 !px-3`} disabled={visibles.length === 0} onClick={() => setSel((s) => marcarVisibles(s, visibles))}>{TX.marcarVisibles}</button>
                <button type="button" className={`${BOTON} !h-8 !px-3`} disabled={sel.size === 0} onClick={() => setSel(new Set())}>{TX.limpiar}</button>
              </div>
              {visibles.length === 0 ? <p className="text-sm text-[var(--portal-muted)]">{TX.sinResultados}</p> : null}
              {visibles.map((g) => (
                <fieldset key={g.facultad}>
                  <legend className="text-sm font-semibold text-[var(--portal-muted)]">{TX.grupoFacultad.replace("{facultad}", g.facultad)}</legend>
                  <CasillaGrupo g={g} sel={sel} onCambio={(m) => setSel((s) => alternarGrupo(s, g, m))} />
                  <ul className="space-y-0.5">{g.carreras.map((c) => casilla(c.cod, c.nombre))}</ul>
                </fieldset>
              ))}
            </>
          )}
        </ListaDesplegableChecks>
      </div>
    </div>
  );
}

/** «Toda la facultad (n)»: casilla de tres estados (ninguna, algunas, todas las carreras del grupo). */
function CasillaGrupo({ g, sel, onCambio }: { g: GrupoCarreras; sel: ReadonlySet<string>; onCambio: (marcar: boolean) => void }) {
  const ref = useRef<HTMLInputElement>(null);
  const estado = estadoGrupo(g, sel);
  useEffect(() => { if (ref.current) ref.current.indeterminate = estado === "algunas"; }, [estado]);
  return (
    <label className="flex min-h-8 cursor-pointer items-center gap-2 text-sm font-medium text-[var(--portal-fg)]">
      <input ref={ref} type="checkbox" className="h-4 w-4 shrink-0 accent-[var(--ucn-azul-claro)]" checked={estado === "todas"} aria-checked={estado === "algunas" ? "mixed" : estado === "todas"} onChange={(ev) => onCambio(ev.target.checked)} />
      {TX.todaFacultad.replace("{n}", String(g.carreras.length))}
    </label>
  );
}
