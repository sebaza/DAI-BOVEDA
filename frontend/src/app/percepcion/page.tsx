"use client";

import { BovedaShell } from "../../components/BovedaShell";
import { BovedaSinAcceso } from "../../components/BovedaSinAcceso";
import { PaginaPages } from "../../components/PaginaPages";
import { PaginaProtegida } from "../../components/PaginaProtegida";

export default function Page() {
  // Literal env expression on purpose: webpack prunes the dead branch BEFORE tracking imports.
  return process.env.NEXT_PUBLIC_MODO === "pages" ? <PaginaPages modulo="percepcion" /> : <PaginaPercepcion />;
}

function PaginaPercepcion() {
  return (
    <PaginaProtegida>
      {(usuario, cerrarSesion) =>
        usuario.modulos.some((m) => m.id === "percepcion") ? (
          <BovedaShell usuario={usuario} onCerrarSesion={cerrarSesion} />
        ) : (
          <BovedaSinAcceso usuario={usuario} onCerrarSesion={cerrarSesion} nombre="el Termómetro Institucional" />
        )
      }
    </PaginaProtegida>
  );
}
