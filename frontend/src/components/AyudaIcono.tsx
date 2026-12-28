"use client";

// The ⓘ next to a label: a real button, so the help is reachable by touch and keyboard and not only on hover.
// The text is one element that stays mounted while closed, so `aria-describedby` can point at it without repeating it.
// It renders two siblings; a flex parent needs `flex-wrap` so the text takes its own line.
import { useId, useRef, useState, type KeyboardEvent } from "react";

import { QUANTUM_TEXTOS } from "../lib/quantumTextos";

export function AyudaIcono({ nombre, texto, idTexto }: { nombre: string; texto: string; idTexto?: string }) {
  const propio = useId();
  const id = idTexto ?? propio;
  const [abierta, setAbierta] = useState(false);
  const boton = useRef<HTMLButtonElement>(null);
  const cerrar = (e: KeyboardEvent) => {
    if (e.key !== "Escape" || !abierta) return;
    e.preventDefault();
    e.stopPropagation();
    setAbierta(false);
    boton.current?.focus();
  };
  return (
    <>
      <button
        ref={boton} type="button" aria-expanded={abierta} aria-controls={id} aria-label={QUANTUM_TEXTOS.palancas.ayudaDe.replace("{nombre}", nombre)}
        onClick={() => setAbierta((a) => !a)} onKeyDown={cerrar}
        className="inline-flex min-h-11 min-w-11 shrink-0 cursor-help align-middle text-sm font-normal text-[var(--portal-muted)] focus-visible:outline focus-visible:outline-2 focus-visible:outline-[var(--ucn-azul-claro)] sm:min-h-6 sm:min-w-6"
      >
        {/* The title sits on the glyph: on the button it would be read again as its description. */}
        <span aria-hidden="true" title={texto} className="flex w-full items-center justify-center self-stretch">{QUANTUM_TEXTOS.palancas.linea.ayudaIcono}</span>
      </button>
      <span id={id} role="note" onKeyDown={cerrar} className={abierta ? "block w-full basis-full whitespace-normal text-sm font-normal leading-5 text-[var(--portal-muted)]" : "hidden"}>{texto}</span>
    </>
  );
}
