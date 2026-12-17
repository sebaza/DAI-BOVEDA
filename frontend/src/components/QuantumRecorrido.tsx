"use client";

// Sección «El recorrido de una generación»: reúne las dos tarjetas que siguen a UNA generación (las personas que entrarían en el año de referencia) durante toda su carrera.
// Dice a la vista que no son los totales de un año y lleva el selector «Cantidades» / «Porcentajes», que vale para las dos tarjetas. Presentacional.
import { useId } from "react";

import type { ResultadoRadiografia } from "../lib/quantum";
import { introRecorrido, type ModoCohorte } from "../lib/quantumRadiografia";
import { QUANTUM_TEXTOS } from "../lib/quantumTextos";
import { QuantumRadiografia, SelectorCohorte } from "./QuantumRadiografia";
import { QuantumRadiografiaIngresos } from "./QuantumRadiografiaIngresos";
import { PAR_GRAFICOS } from "./QuantumResultados";

const TX = QUANTUM_TEXTOS.recorrido;

export function QuantumRecorrido({ rad, versionDatos, cargando, modo, onModo }: { rad: ResultadoRadiografia; versionDatos: string; cargando: boolean; modo: ModoCohorte; onModo: (m: ModoCohorte) => void }) {
  const id = useId();
  return (
    <section aria-labelledby={id} className="min-w-0 space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-2">
        <h2 id={id} className="text-lg font-semibold leading-7 text-[var(--portal-fg)]">{TX.titulo}</h2>
        <SelectorCohorte modo={modo} onModo={onModo} />
      </div>
      <p className="max-w-4xl text-sm leading-6 text-[var(--portal-fg)]">{introRecorrido(rad, modo)}</p>
      <div className={`${PAR_GRAFICOS} gap-4`}>
        <div className={`min-w-0 ${rad.ingresos ? "" : "xl:col-span-2"}`}>
          <QuantumRadiografia rad={rad} versionDatos={versionDatos} cargando={cargando} modo={modo} />
        </div>
        {rad.ingresos ? (
          <div className="min-w-0"><QuantumRadiografiaIngresos rad={rad.ingresos} anioReferencia={rad.anio_referencia} cargando={cargando} modo={modo} tamanoCohorte={rad.tamano_cohorte_base} /></div>
        ) : null}
      </div>
    </section>
  );
}
