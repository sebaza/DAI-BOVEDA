"use client";

import { useState, type ReactNode } from "react";

import { QUANTUM_TEXTOS } from "../lib/quantumTextos";
import { Pestanas } from "./NeuralUI";
import { SimuladorQuantum } from "./SimuladorQuantum";
import { SimuladorVacantes } from "./SimuladorVacantes";

type Seccion = "escenarios" | "vacantes";
const PREFIJO = "simulador";

/** «Escenarios» primero y «Vacantes» después, en la rama protegida (local) y en Pages (D137: allí «Escenarios» corre el motor en el navegador). Cada sección se monta al abrirla por primera vez y conserva su estado. */
export function SimuladorContenido() {
  const T = QUANTUM_TEXTOS.pagina.pestanas;
  const [activa, setActiva] = useState<Seccion>("escenarios");
  const [visitadas, setVisitadas] = useState<ReadonlySet<Seccion>>(new Set<Seccion>(["escenarios"]));
  const cambiar = (id: Seccion) => {
    setActiva(id);
    setVisitadas((v) => (v.has(id) ? v : new Set(v).add(id)));
  };
  const panel = (id: Seccion, contenido: ReactNode) => (
    <div key={id} role="tabpanel" id={`${PREFIJO}-panel-${id}`} aria-labelledby={`${PREFIJO}-tab-${id}`} hidden={activa !== id} className="pt-5">
      {visitadas.has(id) ? contenido : null}
    </div>
  );
  return (
    <>
      <Pestanas
        pestanas={[{ id: "escenarios", label: T.escenarios }, { id: "vacantes", label: T.vacantes }] as const}
        activa={activa} onCambio={cambiar} etiqueta={T.etiqueta} prefijo={PREFIJO}
      />
      {panel("escenarios", <SimuladorQuantum />)}
      {panel("vacantes", <SimuladorVacantes />)}
    </>
  );
}
