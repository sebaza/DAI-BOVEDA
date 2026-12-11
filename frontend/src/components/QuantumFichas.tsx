"use client";

// Tira de fichas del escenario: una línea por destino con una ficha por variable, siempre a la vista sobre los resultados. Presentacional.
// Un clic en la ficha lleva a ese ajuste en el panel de variables; la «×» lo quita. Lo que queda fuera de la vista actual se atenúa y lo dice.
import type { Ficha, GrupoFichas } from "../lib/quantumAjustesVista";
import { QUANTUM_TEXTOS } from "../lib/quantumTextos";

const TX = QUANTUM_TEXTOS.palancas.ajustes;

export function QuantumFichas({ grupos, onAbrir, onQuitar, deshabilitado }: { grupos: readonly GrupoFichas[]; onAbrir: (f: Ficha) => void; onQuitar: (f: Ficha) => void; deshabilitado: boolean }) {
  if (grupos.length === 0) return <p className="text-sm text-[var(--portal-muted)]">{TX.fichas.vacia}</p>;
  return (
    <ul aria-label={TX.fichas.etiqueta} className="space-y-1">
      {grupos.map((g) => (
        <li key={g.clave} className={`flex flex-wrap items-center gap-1.5 text-sm ${g.fuera ? "opacity-60" : ""}`}>
          <span title={g.titulo} className="font-medium text-[var(--portal-muted)]">{g.etiqueta}:<span className="sr-only"> {g.titulo}</span></span>
          {g.fuera ? <span className="rounded-full border border-dashed border-[var(--boveda-linea-fuerte)] px-2 text-[var(--portal-muted)]">{TX.fichas.fuera}</span> : null}
          <ul className="contents">
            {g.fichas.map((f) => {
              const nombre = `${f.titulo}${g.fuera ? ` (${TX.fichas.fuera})` : ""}`;
              return (
                <li key={`${f.tipo}-${f.id}`} className="inline-flex max-w-full items-center rounded-full border border-[var(--ucn-azul-claro)] bg-white/[0.04] text-[var(--portal-fg)]">
                  <button type="button" title={f.titulo} aria-label={TX.fichas.abrir.replace("{texto}", nombre)} onClick={() => onAbrir(f)}
                    className="min-w-0 truncate rounded-l-full px-3 py-1 hover:bg-white/[0.08] focus-visible:outline focus-visible:outline-2 focus-visible:outline-[var(--ucn-azul-claro)]">{f.cuerpo}</button>
                  <button type="button" disabled={deshabilitado} title={TX.fichas.quitar.replace("{texto}", nombre)} aria-label={TX.fichas.quitar.replace("{texto}", nombre)} onClick={() => onQuitar(f)}
                    className="rounded-r-full px-2 py-1 hover:bg-white/[0.08] disabled:cursor-not-allowed disabled:opacity-50 focus-visible:outline focus-visible:outline-2 focus-visible:outline-[var(--ucn-azul-claro)]"><span aria-hidden="true">{TX.icono.quitar}</span></button>
                </li>
              );
            })}
          </ul>
        </li>
      ))}
    </ul>
  );
}
