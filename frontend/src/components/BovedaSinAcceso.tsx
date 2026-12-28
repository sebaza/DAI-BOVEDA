"use client";

import Link from "next/link";

import { BovedaCabecera } from "./BovedaCabecera";
import type { AuthUser } from "../lib/session";

/** «Sin acceso» page. Keeps the header so a user without access can still sign out. */
export function BovedaSinAcceso({ usuario, onCerrarSesion, nombre }: { usuario: AuthUser; onCerrarSesion: () => void; nombre: string }) {
  return (
    <div className="flex min-h-screen flex-col">
      <BovedaCabecera usuario={usuario} onCerrarSesion={onCerrarSesion} />
      <main className="flex flex-1 items-center justify-center px-4 py-10">
        <div className="boveda-placa-card w-full max-w-md p-8 text-center">
          <p className="text-sm font-medium text-[var(--portal-muted)]">Sin acceso</p>
          <h1 className="portal-title mt-2 text-2xl font-bold text-[var(--portal-fg)]">No tiene acceso a este módulo</h1>
          <p className="mt-3 text-sm leading-7 text-[var(--portal-muted)]">Su cuenta no tiene asignado {nombre}. Pida acceso a la DAI.</p>
          <Link href="/" className="boveda-cta mt-6">
            Volver al recibidor
          </Link>
        </div>
      </main>
    </div>
  );
}
