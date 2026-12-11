"use client";

import { SimuladorQuantum } from "./SimuladorQuantum";

/** Contenido de DAI Simulador: los escenarios de matrícula (Quantum), en la rama protegida (local) y en Pages (D137: allí el motor corre en el navegador). */
export function SimuladorContenido() {
  return (
    <div className="pt-1">
      <SimuladorQuantum />
    </div>
  );
}
