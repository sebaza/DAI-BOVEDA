"use client";

// Tira de fichas del escenario: una por ajuste activo, siempre a la vista sobre los resultados. Presentacional.
// Un clic en la ficha lleva a ese ajuste en el panel de variables; la «×» lo quita.
import type { Ficha } from "../lib/quantumAjustesVista";
import { QUANTUM_TEXTOS } from "../lib/quantumTextos";

const TX = QUANTUM_TEXTOS.palancas.ajustes;

export function QuantumFichas({ fichas, onAbrir, onQuitar, deshabilitado }: { fichas: readonly Ficha[]; onAbrir: (f: Ficha) => void; onQuitar: (f: Ficha) => void; deshabilitado: boolean }) {
  if (fichas.length === 0) return <p className="text-sm text-[var(--portal-muted)]">{TX.fichas.vacia}</p>;
  return (
    <ul aria-label={TX.fichas.etiqueta} className="flex flex-wrap gap-1.5">
      {fichas.map((f) => (
        <li key={`${f.tipo}-${f.id}`} className="inline-flex max-w-full items-center rounded-full border border-[var(--ucn-azul-claro)] bg-white/[0.04] text-sm text-[var(--portal-fg)]">
          <button type="button" title={f.titulo} aria-label={TX.fichas.abrir.replace("{texto}", f.titulo)} onClick={() => onAbrir(f)}
            className="min-w-0 truncate rounded-l-full px-3 py-1 hover:bg-white/[0.08] focus-visible:outline focus-visible:outline-2 focus-visible:outline-[var(--ucn-azul-claro)]">{f.texto}</button>
          <button type="button" disabled={deshabilitado} title={TX.fichas.quitar.replace("{texto}", f.titulo)} aria-label={TX.fichas.quitar.replace("{texto}", f.titulo)} onClick={() => onQuitar(f)}
            className="rounded-r-full px-2 py-1 hover:bg-white/[0.08] disabled:cursor-not-allowed disabled:opacity-50 focus-visible:outline focus-visible:outline-2 focus-visible:outline-[var(--ucn-azul-claro)]"><span aria-hidden="true">{TX.icono.quitar}</span></button>
        </li>
      ))}
    </ul>
  );
}
