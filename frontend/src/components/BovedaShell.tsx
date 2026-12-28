"use client";

import { BovedaCabecera } from "./BovedaCabecera";
import { BovedaRuta } from "./BovedaRuta";
import { PercepcionPanel } from "./PercepcionPanel";
import type { AuthUser } from "../lib/session";

interface BovedaShellProps {
  usuario: AuthUser;
  onCerrarSesion: () => void;
}

export function BovedaShell({ usuario, onCerrarSesion }: BovedaShellProps) {
  return (
    <div className="min-h-screen">
      <BovedaCabecera usuario={usuario} onCerrarSesion={onCerrarSesion} modulo="Termómetro Institucional" />
      <main className="mx-auto max-w-[1500px] px-4 py-6 md:px-6">
        <BovedaRuta actual="Termómetro Institucional" />
        {/* Sin onIrAFormulario: la Bóveda no tiene módulo de Formularios. El botón de
            retroalimentación solo aparece si NEXT_PUBLIC_PERCEPCION_FEEDBACK_URL está definida. */}
        <PercepcionPanel />
      </main>
    </div>
  );
}
