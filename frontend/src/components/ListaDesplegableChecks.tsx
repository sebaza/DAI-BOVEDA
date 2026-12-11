"use client";

// Lista desplegable con casillas («check desplegable»): un botón que dice qué hay elegido y, al abrirse, un panel bajo él (no modal) con el contenido que
// se le pase (buscador, casillas, grupos). Se cierra con Escape, con un clic fuera o con «Listo», y el foco vuelve al botón. Sin trampa de foco: Tab sigue de largo.
import { useEffect, useId, useRef, useState, type ReactNode } from "react";

import { QUANTUM_TEXTOS } from "../lib/quantumTextos";
import { BOTON } from "./NeuralUI";

const SELECTOR_FOCO = "input:not([disabled]), button:not([disabled]), [tabindex]:not([tabindex='-1'])";

export interface PropsListaDesplegable {
  /** Lo que dice el botón: «Elegir carreras» o «3 carreras elegidas». */
  etiqueta: string;
  /** Nombre accesible del panel. */
  nombrePanel: string;
  children: ReactNode;
  /** Se llama cada vez que el panel se cierra (Listo, Escape o clic fuera): ahí se aplica la selección. */
  onCerrar?: () => void;
}

export function ListaDesplegableChecks({ etiqueta, nombrePanel, children, onCerrar }: PropsListaDesplegable) {
  const [abierta, setAbierta] = useState(false);
  const idPanel = useId();
  const raiz = useRef<HTMLDivElement>(null);
  const boton = useRef<HTMLButtonElement>(null);
  const panel = useRef<HTMLDivElement>(null);
  const alCerrar = useRef(onCerrar);
  alCerrar.current = onCerrar;
  const cerrar = () => { setAbierta(false); alCerrar.current?.(); boton.current?.focus(); };
  // Al abrir, el foco pasa al primer control del panel (el buscador, si lo hay).
  useEffect(() => {
    if (abierta) panel.current?.querySelector<HTMLElement>(SELECTOR_FOCO)?.focus();
  }, [abierta]);
  // Un clic fuera cierra el panel (sin robar el foco a lo que se tocó).
  useEffect(() => {
    if (!abierta) return;
    const fuera = (ev: MouseEvent) => { if (raiz.current && !raiz.current.contains(ev.target as Node)) { setAbierta(false); alCerrar.current?.(); } };
    document.addEventListener("mousedown", fuera);
    return () => document.removeEventListener("mousedown", fuera);
  }, [abierta]);
  return (
    <div ref={raiz} className="relative">
      <button ref={boton} type="button" className={`${BOTON} w-full justify-between gap-2 !px-3`} aria-haspopup="dialog" aria-expanded={abierta} aria-controls={idPanel} onClick={() => (abierta ? cerrar() : setAbierta(true))}>
        <span className="min-w-0 truncate">{etiqueta}</span>
        <span aria-hidden="true">{abierta ? "▲" : "▼"}</span>
      </button>
      {abierta ? (
        <div ref={panel} id={idPanel} role="dialog" aria-label={nombrePanel} className="absolute left-0 z-20 mt-1 max-h-[50vh] w-max min-w-full max-w-[min(28rem,90vw)] space-y-2 overflow-y-auto rounded-md border border-[var(--boveda-linea-fuerte)] bg-[var(--boveda-madera)] p-2 shadow-lg"
          onKeyDown={(ev) => { if (ev.key === "Escape") { ev.stopPropagation(); cerrar(); } }}>
          {children}
          <div className="sticky bottom-0 flex justify-end bg-[var(--boveda-madera)] pt-1">
            <button type="button" className={`${BOTON} !h-8 !px-3`} onClick={cerrar}>{QUANTUM_TEXTOS.palancas.ajustes.listo}</button>
          </div>
        </div>
      ) : null}
    </div>
  );
}
