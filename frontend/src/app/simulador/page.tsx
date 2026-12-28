"use client";

import { BovedaCabecera } from "../../components/BovedaCabecera";
import { BovedaRuta } from "../../components/BovedaRuta";
import { BovedaSinAcceso } from "../../components/BovedaSinAcceso";
import { SimuladorContenido } from "../../components/SimuladorContenido";
import { PaginaPages } from "../../components/PaginaPages";
import { PaginaProtegida } from "../../components/PaginaProtegida";

export default function Page() {
  // Literal env expression on purpose: webpack prunes the dead branch BEFORE tracking imports.
  return process.env.NEXT_PUBLIC_MODO === "pages" ? <PaginaPages modulo="simulador" /> : <PaginaSimulador />;
}

function PaginaSimulador() {
  return (
    <PaginaProtegida>
      {(usuario, cerrarSesion) =>
        usuario.modulos.some((m) => m.id === "simulador") ? (
          <div className="min-h-screen">
            <BovedaCabecera usuario={usuario} onCerrarSesion={cerrarSesion} modulo="DAI Simulador" />
            <main className="mx-auto max-w-[1500px] px-4 py-6 md:px-6">
              <BovedaRuta actual="DAI Simulador" />
              <SimuladorContenido />
            </main>
          </div>
        ) : (
          <BovedaSinAcceso usuario={usuario} onCerrarSesion={cerrarSesion} nombre="DAI Simulador" />
        )
      }
    </PaginaProtegida>
  );
}
