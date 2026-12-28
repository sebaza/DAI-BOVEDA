"use client";

import Link from "next/link";

import { BovedaConmutador } from "./BovedaConmutador";
import { BovedaEmblema } from "./BovedaEmblema";
import { rolDelUsuario } from "../lib/roles";
import type { AuthUser, ModuloAcceso } from "../lib/session";

interface BovedaCabeceraProps {
  /** Sin usuario (modo Pages, acceso por PIN) se omite la identidad y el botón dice "Salir". */
  usuario?: AuthUser;
  onCerrarSesion: () => void;
  /** Nombre del módulo abierto; en el recibidor se omite (sin selector de módulos). */
  modulo?: string;
  /** Modules of the switcher when there is no user (Pages mode). */
  modulos?: ModuloAcceso[];
}

export function BovedaCabecera({ usuario, onCerrarSesion, modulo, modulos = [] }: BovedaCabeceraProps) {
  const rol = usuario ? rolDelUsuario(usuario) : null;
  return (
    <header data-no-imprimir className="boveda-banda sticky top-0 z-30 h-16">
      <div className="mx-auto flex h-full max-w-[1500px] items-center justify-between gap-3 px-4 md:px-6">
        <div className="flex min-w-0 items-center gap-3 lg:gap-6">
          <Link
            href="/"
            className="portal-title flex items-center gap-2 rounded-lg text-lg font-bold text-[var(--portal-fg)]"
            aria-label="Bóveda DAI, volver al recibidor"
          >
            <BovedaEmblema size={28} />
            {/* Inside a module a phone has no room for the name next to the menu; the link keeps its accessible name. */}
            <span className={`whitespace-nowrap ${modulo ? "hidden sm:inline" : ""}`}>Bóveda DAI</span>
          </Link>
        </div>
        <div className="flex items-center gap-2 sm:gap-3">
          {modulo ? <BovedaConmutador modulos={usuario ? usuario.modulos : modulos} actual={modulo} /> : null}
          {usuario ? (
            <div className={`hidden min-w-0 text-right leading-tight ${modulo ? "xl:block" : "sm:block"}`}>
              <p className="text-sm font-semibold text-[var(--portal-fg)]">{usuario.name || usuario.email}</p>
              <p className="text-xs text-[var(--portal-subtle)]">
                {usuario.email}
                {rol ? ` · ${rol}` : ""}
              </p>
            </div>
          ) : null}
          <button
            type="button"
            onClick={onCerrarSesion}
            className="rounded border border-[var(--portal-line)] whitespace-nowrap px-3 py-2 text-sm font-semibold text-[var(--portal-muted)] transition hover:bg-white/[0.06] hover:text-[var(--portal-fg)]"
          >
            {usuario ? "Cerrar sesión" : "Salir"}
          </button>
        </div>
      </div>
    </header>
  );
}
