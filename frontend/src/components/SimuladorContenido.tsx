"use client";

import { useState } from "react";

import { QUANTUM_TEXTOS } from "../lib/quantumTextos";
import { Pestanas } from "./NeuralUI";
import { SimuladorQuantum, type VistaSimulador } from "./SimuladorQuantum";

const PREFIJO = "simulador";

/**
 * Contenido de DAI Simulador, en la rama protegida (local) y en Pages (D137: allí el motor corre en el navegador). «Escenarios», «Campus» y «Finanzas» son tres vistas de un
 * mismo escenario: el simulador se monta una sola vez y cambiar de pestaña no recalcula ni pierde nada.
 */
export function SimuladorContenido() {
  const T = QUANTUM_TEXTOS.pagina.pestanas;
  const [activa, setActiva] = useState<VistaSimulador>("escenarios");
  return (
    <>
      <Pestanas
        pestanas={[{ id: "escenarios", label: T.escenarios }, { id: "campus", label: T.campus }, { id: "finanzas", label: T.finanzas }] as const}
        activa={activa} onCambio={setActiva} etiqueta={T.etiqueta} prefijo={PREFIJO}
      />
      <div role="tabpanel" id={`${PREFIJO}-panel-${activa}`} aria-labelledby={`${PREFIJO}-tab-${activa}`} className="pt-5">
        <SimuladorQuantum vista={activa} onVista={setActiva} />
      </div>
    </>
  );
}
