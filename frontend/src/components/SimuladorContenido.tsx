"use client";

import { useCallback, useEffect, useState } from "react";

import { fechaDeVersion } from "../lib/simuladorDatos";
import { leerVista } from "../lib/simuladorEnlace";
import { QUANTUM_TEXTOS } from "../lib/quantumTextos";
import { Pestanas } from "./NeuralUI";
import { SimuladorQuantum, type VistaSimulador } from "./SimuladorQuantum";

const PREFIJO = "simulador";
const TXS = QUANTUM_TEXTOS.simulador;

/**
 * Contenido de DAI Simulador, en la rama protegida (local) y en Pages (D137: allí el motor corre en el navegador). «Escenarios», «Finanzas» y «Campus» son tres vistas de un
 * mismo escenario: el simulador se monta una sola vez y cambiar de pestaña no recalcula ni pierde nada.
 */
export function SimuladorContenido() {
  const T = QUANTUM_TEXTOS.pagina.pestanas;
  const pestanas = [{ id: "escenarios", label: T.escenarios }, { id: "finanzas", label: T.finanzas }, { id: "campus", label: T.campus }] as const;
  const [activa, setActiva] = useState<VistaSimulador>("escenarios");
  // The query string is read once on mount (the static export has no `window` while prerendering).
  const [consulta, setConsulta] = useState("");
  useEffect(() => {
    setConsulta(window.location.search);
    setActiva(leerVista(window.location.search));
  }, []);
  const [datos, setDatos] = useState<{ version: string; corte: number } | null>(null);
  const alCargar = useCallback((version: string, corte: number) => setDatos({ version, corte }), []);
  const fecha = datos ? fechaDeVersion(datos.version) : null;
  return (
    <>
      <div className="mb-3">
        <h1 className="portal-title text-2xl font-bold text-[var(--portal-fg)]">{TXS.titulo}</h1>
        {datos ? (
          <p className="text-sm text-[var(--portal-muted)]">
            {[Number.isFinite(datos.corte) ? TXS.anioCorte.replace("{anio}", String(datos.corte)) : null, fecha ? TXS.datos.replace("{fecha}", fecha) : null].filter(Boolean).join(" · ")}
          </p>
        ) : null}
      </div>
      <Pestanas pestanas={pestanas} activa={activa} onCambio={setActiva} etiqueta={T.etiqueta} prefijo={PREFIJO} />
      {/* The first panel stays in place (the simulator is mounted once); the others exist only so every tab's `aria-controls` resolves. */}
      <div role="tabpanel" id={`${PREFIJO}-panel-${activa}`} aria-labelledby={`${PREFIJO}-tab-${activa}`} className="pt-5">
        <SimuladorQuantum vista={activa} onVista={setActiva} consulta={consulta} onDatos={alCargar} />
      </div>
      {pestanas.filter((p) => p.id !== activa).map((p) => (
        <div key={p.id} role="tabpanel" id={`${PREFIJO}-panel-${p.id}`} aria-labelledby={`${PREFIJO}-tab-${p.id}`} hidden />
      ))}
    </>
  );
}
