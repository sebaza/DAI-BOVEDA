"use client";

// Detalle del escenario bajo los gráficos principales, en pestañas accesibles: flujos del año y cohortes (con la línea de tiempo que elige el año), ingreso por
// facultad y carrera, y datos y avisos (impacto frente a la base, cifras de ingreso y metodología). Solo se dibuja la pestaña elegida. Presentacional.
import { useState } from "react";

import type { Alcance, FilaIngresoUnidad, ResultadoEjecucion } from "../lib/quantum";
import { QUANTUM_TEXTOS } from "../lib/quantumTextos";
import { repartirAvisos } from "../lib/quantumVista";
import { CARD, Pestanas, type PestanaDef } from "./NeuralUI";
import { QuantumIngresosCifras, QuantumIngresosUnidades } from "./QuantumIngresos";
import { QuantumLineaTiempo } from "./QuantumLineaTiempo";
import { QuantumMargenCifras } from "./QuantumMargen";
import { QuantumMetodologia } from "./QuantumMetodologia";
import { QuantumCohortes, QuantumFlujos, QuantumImpacto } from "./QuantumResultados";

const TX = QUANTUM_TEXTOS.tablero;
const PREFIJO = "quantum-detalle";
type Id = "flujos" | "cohortes" | "unidades" | "datos";

export function QuantumDetalle({ r, anio, onAnio, cargando, ajustesDeUnidad, hayAjustes, aparte = false, alcance }: { alcance?: Alcance; r: ResultadoEjecucion; anio: number; onAnio: (a: number) => void; cargando: boolean; ajustesDeUnidad?: (u: FilaIngresoUnidad) => string[]; hayAjustes?: boolean; aparte?: boolean }) {
  const [elegida, setElegida] = useState<Id>("flujos");
  const pestanas: PestanaDef<Id>[] = [
    { id: "flujos", label: TX.detalle.pestanas.flujos },
    { id: "cohortes", label: TX.detalle.pestanas.cohortes },
    ...(r.finanzas ? [{ id: "unidades" as const, label: TX.detalle.pestanas.unidades }] : []),
    { id: "datos", label: TX.detalle.pestanas.datos },
  ];
  const activa: Id = pestanas.some((p) => p.id === elegida) ? elegida : "flujos";
  const avisos = repartirAvisos(r);
  return (
    <section className={`${CARD} min-w-0 space-y-4`} aria-label={TX.detalle.etiqueta}>
      <Pestanas pestanas={pestanas} activa={activa} onCambio={setElegida} etiqueta={TX.detalle.etiqueta} prefijo={PREFIJO} compacta />
      <div role="tabpanel" id={`${PREFIJO}-panel-${activa}`} aria-labelledby={`${PREFIJO}-tab-${activa}`} tabIndex={0} className="min-w-0 space-y-4 focus-visible:outline focus-visible:outline-2 focus-visible:outline-[var(--ucn-azul-claro)]">
        {activa === "flujos" || activa === "cohortes" ? (
          <>
            <QuantumLineaTiempo anios={r.anios} anio={anio} onAnio={onAnio} sinMarco />
            <p className="text-sm text-[var(--portal-muted)]">{TX.tiempoNota}</p>
            {activa === "flujos" ? <QuantumFlujos r={r} anio={anio} cargando={cargando} alcance={alcance} /> : <QuantumCohortes r={r} anio={anio} cargando={cargando} />}
          </>
        ) : null}
        {activa === "unidades" && r.finanzas ? <QuantumIngresosUnidades fin={r.finanzas} anios={r.anios} cargando={cargando} ajustesDeUnidad={ajustesDeUnidad} hayAjustes={hayAjustes} aparte={aparte} /> : null}
        {activa === "datos" ? (
          <>
            <QuantumImpacto r={r} cargando={cargando} avisos={avisos} />
            {r.finanzas ? <QuantumIngresosCifras fin={r.finanzas} anios={r.anios} cargando={cargando} /> : null}
            {r.finanzas?.margen ? <QuantumMargenCifras margen={r.finanzas.margen} anios={r.anios} cargando={cargando} aparte={aparte} /> : null}
            <QuantumMetodologia r={r} sinMarco />
          </>
        ) : null}
      </div>
    </section>
  );
}
