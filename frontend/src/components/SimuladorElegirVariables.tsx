"use client";

// Chooser of the variables the simulator shows. It opens in flow: the side panel scrolls and would clip a floating one.
import { useId, useState } from "react";

import type { TipoPalanca } from "../lib/quantum";
import { QUANTUM_TEXTOS } from "../lib/quantumTextos";
import { BOTON } from "./NeuralUI";

const TX = QUANTUM_TEXTOS.palancas.elegir;

export interface GrupoVariables { id: string; titulo: string; variables: { tipo: TipoPalanca; visible: boolean; enUso: boolean }[] }

export function SimuladorElegirVariables({ idBoton, grupos, onMarcar, onTodas }: {
  idBoton: string;
  grupos: readonly GrupoVariables[];
  onMarcar: (tipo: TipoPalanca, mostrar: boolean) => void;
  onTodas: () => void;
}) {
  const id = useId();
  const [abierto, setAbierto] = useState(false);
  const todas = grupos.flatMap((g) => g.variables);
  const visibles = todas.filter((v) => v.visible).length;
  const ocultas = todas.length - visibles;
  if (todas.length === 0) return null;
  const mostrarTodas = <button type="button" className={`${BOTON} min-h-11`} onClick={onTodas}>{TX.todas}</button>;
  return (
    <div className="mb-3 space-y-2" onKeyDown={(e) => { if (e.key === "Escape" && abierto) { e.preventDefault(); setAbierto(false); document.getElementById(idBoton)?.focus(); } }}>
      <button type="button" id={idBoton} className={`${BOTON} min-h-11`} aria-expanded={abierto} aria-controls={id} onClick={() => setAbierto((a) => !a)}>
        {TX.boton.replace("{n}", String(visibles)).replace("{total}", String(todas.length))} <span aria-hidden="true">{abierto ? "▴" : "▾"}</span>
      </button>
      <div id={id} className={abierto ? "space-y-2 rounded-md border border-[var(--boveda-linea)] px-3 py-2" : "hidden"}>
        {grupos.map((g) => (
          <fieldset key={g.id}>
            <legend className="text-sm font-semibold text-[var(--portal-muted)]">{g.titulo}</legend>
            <ul>
              {g.variables.map((v) => (
                <li key={v.tipo}>
                  <label className="flex min-h-11 cursor-pointer items-center gap-2 text-sm text-[var(--portal-fg)] sm:min-h-8">
                    <input type="checkbox" className="h-4 w-4 shrink-0 accent-[var(--ucn-azul-claro)]" checked={v.visible} disabled={v.enUso} onChange={(e) => onMarcar(v.tipo, e.target.checked)} />
                    <span className="min-w-0">{QUANTUM_TEXTOS.palancas.nombres[v.tipo]}{v.enUso ? <span className="text-[var(--portal-muted)]"> ({TX.enUso})</span> : null}</span>
                  </label>
                </li>
              ))}
            </ul>
          </fieldset>
        ))}
        {mostrarTodas}
      </div>
      {ocultas > 0 && !abierto ? (
        <div className="flex flex-wrap items-center gap-2 text-sm text-[var(--portal-muted)]">
          <span>{ocultas === 1 ? TX.unaOculta : TX.ocultas.replace("{n}", String(ocultas))}</span>
          {mostrarTodas}
        </div>
      ) : null}
    </div>
  );
}
