"use client";

// «Copiar enlace a esta vista»: the address already reflects tab, scope and horizon; the note says what does not travel in it.
import { useState } from "react";

import { QUANTUM_TEXTOS } from "../lib/quantumTextos";
import { BOTON } from "./NeuralUI";

const TX = QUANTUM_TEXTOS.simulador;

export function SimuladorCopiarEnlace() {
  const [aviso, setAviso] = useState("");
  const copiar = () => {
    if (!navigator.clipboard) { setAviso(TX.enlaceNoCopiado); return; }
    navigator.clipboard.writeText(window.location.href).then(() => setAviso(TX.enlaceCopiado), () => setAviso(TX.enlaceNoCopiado));
  };
  return (
    <div className="min-w-0">
      <button type="button" className={`${BOTON} min-h-11`} onClick={copiar}>{TX.copiarEnlace}</button>
      <p role="status" className={aviso ? "text-sm text-[var(--portal-fg)]" : "sr-only"}>{aviso}</p>
    </div>
  );
}
