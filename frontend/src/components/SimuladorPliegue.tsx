"use client";

// A native disclosure that opens by itself when something inside becomes relevant. `senal` describes that (empty: nothing); the person can
// still close it, and it opens again only when the signal changes. Code that focuses a control inside opens it through the DOM.
import { useEffect, useState, type ReactNode } from "react";

export function SimuladorPliegue({ titulo, senal, children }: { titulo: string; senal: string; children: ReactNode }) {
  const [abierto, setAbierto] = useState(senal !== "");
  useEffect(() => { if (senal !== "") setAbierto(true); }, [senal]);
  return (
    <details open={abierto} onToggle={(e) => setAbierto(e.currentTarget.open)}>
      <summary className="min-h-11 cursor-pointer py-2 text-sm font-semibold text-[var(--portal-fg)] focus-visible:outline focus-visible:outline-2 focus-visible:outline-[var(--ucn-azul-claro)]">{titulo}</summary>
      <div className="space-y-2 pb-1">{children}</div>
    </details>
  );
}
