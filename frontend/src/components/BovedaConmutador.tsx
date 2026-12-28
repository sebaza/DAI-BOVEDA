"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";

import { CATALOGO } from "../lib/recibidorModulos";

interface Props {
  modulos: readonly { id: string; nombre: string }[];
  /** Name of the open module. */
  actual: string;
}

const ENLACE = "rounded-md px-3 py-2 text-sm font-semibold transition hover:bg-white/[0.06] hover:text-[var(--portal-fg)]";
const tono = (activo: boolean) => (activo ? "bg-white/[0.08] text-[var(--portal-fg)]" : "text-[var(--portal-muted)]");

/** Module switcher of the header: inline links on wide screens, a disclosure menu below. */
export function BovedaConmutador({ modulos, actual }: Props) {
  const [abierto, setAbierto] = useState(false);
  const raiz = useRef<HTMLDivElement>(null);
  const boton = useRef<HTMLButtonElement>(null);
  const enlaces = modulos.flatMap((m) => (CATALOGO[m.id] ? [{ ...m, ruta: CATALOGO[m.id].ruta }] : []));

  useEffect(() => {
    if (!abierto) return;
    const fuera = (e: PointerEvent) => {
      if (!raiz.current?.contains(e.target as Node)) setAbierto(false);
    };
    const tecla = (e: KeyboardEvent) => {
      if (e.key !== "Escape") return;
      setAbierto(false);
      boton.current?.focus();
    };
    document.addEventListener("pointerdown", fuera);
    document.addEventListener("keydown", tecla);
    return () => {
      document.removeEventListener("pointerdown", fuera);
      document.removeEventListener("keydown", tecla);
    };
  }, [abierto]);

  if (enlaces.length === 0) return null;
  return (
    <>
      <nav aria-label="Módulos" className="hidden items-center gap-1 lg:flex">
        {enlaces.map((m) => (
          <Link key={m.id} href={m.ruta} aria-current={m.nombre === actual ? "page" : undefined} className={`${ENLACE} whitespace-nowrap ${tono(m.nombre === actual)}`}>
            {m.nombre}
          </Link>
        ))}
      </nav>
      <div
        ref={raiz}
        className="relative lg:hidden"
        onBlur={(e) => {
          if (e.relatedTarget && !e.currentTarget.contains(e.relatedTarget as Node)) setAbierto(false);
        }}
      >
        <button
          ref={boton}
          type="button"
          aria-expanded={abierto}
          aria-controls="boveda-modulos"
          onClick={() => setAbierto((a) => !a)}
          className="whitespace-nowrap rounded border border-[var(--portal-line)] px-3 py-2 text-sm font-semibold text-[var(--portal-fg)]"
        >
          Módulos <span aria-hidden="true">{abierto ? "▴" : "▾"}</span>
        </button>
        <nav id="boveda-modulos" aria-label="Módulos" hidden={!abierto} className="boveda-madera absolute right-0 top-full z-40 mt-2 w-60 p-1 max-sm:fixed max-sm:inset-x-4 max-sm:top-16 max-sm:mt-0 max-sm:w-auto">
          <ul>
            {enlaces.map((m) => (
              <li key={m.id}>
                <Link href={m.ruta} aria-current={m.nombre === actual ? "page" : undefined} onClick={() => setAbierto(false)} className={`${ENLACE} block py-3 ${tono(m.nombre === actual)}`}>
                  {m.nombre}
                </Link>
              </li>
            ))}
          </ul>
        </nav>
      </div>
    </>
  );
}
