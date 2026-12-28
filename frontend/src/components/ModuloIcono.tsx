// Line icons for the module cards of the Recibidor: inline SVG, stroke only, coloured with the accent via `currentColor`.
import type { ReactNode } from "react";

const TRAZOS: Record<string, ReactNode> = {
  // DAI Neural: a simulated trajectory (connected nodes rising from left to right).
  neural: (
    <>
      <circle cx="5" cy="23" r="2.5" />
      <circle cx="13" cy="14" r="2.5" />
      <circle cx="20" cy="19" r="2.5" />
      <circle cx="27" cy="7" r="2.5" />
      <path d="M6.8 21.2 11.2 15.8M15.3 15 18 17.3M21.6 17.2 25.4 9" />
    </>
  ),
  // DAI Simulador: a balance of two bars (more or fewer places) around a pivot.
  simulador: (
    <>
      <path d="M16 5v21M10 26h12" />
      <path d="M6 10h20" />
      <path d="M6 10l-3 7h6l-3-7ZM26 10l-3 7h6l-3-7Z" />
    </>
  ),
  // Termómetro Institucional: a thermometer with a few scale ticks.
  percepcion: (
    <>
      <path d="M13 18.5V6a3 3 0 0 1 6 0v12.5a5.5 5.5 0 1 1-6 0Z" />
      <path d="M16 12v10" />
      <path d="M22 7h3M22 11h2M22 15h3" />
    </>
  ),
};

/** Icon of a module by its id; null when the module has none. */
export function ModuloIcono({ id, size = 30, className = "mx-auto mb-3 text-[var(--accent)]" }: { id: string; size?: number; className?: string }) {
  const trazos = TRAZOS[id];
  if (!trazos) return null;
  return (
    <svg
      aria-hidden="true" focusable="false" width={size} height={size} viewBox="0 0 32 32" fill="none"
      stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" strokeLinejoin="round"
      className={className}
    >
      {trazos}
    </svg>
  );
}
