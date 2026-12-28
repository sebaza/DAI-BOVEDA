"use client";

import { BovedaCabecera } from "../../components/BovedaCabecera";
import { BovedaRuta } from "../../components/BovedaRuta";
import { BovedaSinAcceso } from "../../components/BovedaSinAcceso";
import { NeuralPanel } from "../../components/NeuralPanel";
import { PaginaPages } from "../../components/PaginaPages";
import { PaginaProtegida } from "../../components/PaginaProtegida";

export default function Page() {
  // Literal env expression on purpose: webpack prunes the dead branch BEFORE tracking imports.
  return process.env.NEXT_PUBLIC_MODO === "pages" ? <PaginaPages modulo="neural" /> : <PaginaNeural />;
}

function PaginaNeural() {
  return (
    <PaginaProtegida>
      {(usuario, cerrarSesion) =>
        usuario.modulos.some((m) => m.id === "neural") ? (
          <div className="min-h-screen">
            <BovedaCabecera usuario={usuario} onCerrarSesion={cerrarSesion} modulo="DAI Neural" />
            <main className="mx-auto max-w-[1500px] px-4 py-6 md:px-6">
              <BovedaRuta actual="DAI Neural" />
              <NeuralPanel />
            </main>
          </div>
        ) : (
          <BovedaSinAcceso usuario={usuario} onCerrarSesion={cerrarSesion} nombre="DAI Neural" />
        )
      }
    </PaginaProtegida>
  );
}
