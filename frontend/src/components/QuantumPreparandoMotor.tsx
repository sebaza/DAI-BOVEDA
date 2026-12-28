"use client";

// Aviso de la primera carga del motor de DAI Quantum en el navegador (D137): descarga de Pyodide, bibliotecas numéricas y datos. Solo se dibuja
// mientras el motor se prepara; con el transporte HTTP (local) nunca aparece porque el estado queda inactivo.
import { useSyncExternalStore } from "react";

import { ESTADO_MOTOR_INICIAL, almacenMotor } from "../lib/quantumMotorEstado";
import { PASOS_CARGA } from "../lib/quantumMotorProtocolo";
import { QUANTUM_TEXTOS } from "../lib/quantumTextos";
import { CARD } from "./NeuralUI";

const TX = QUANTUM_TEXTOS.motor;

export function QuantumPreparandoMotor() {
  const estado = useSyncExternalStore(almacenMotor.suscribir, almacenMotor.leer, () => ESTADO_MOTOR_INICIAL);
  if (estado.fase !== "cargando") return null;
  return (
    <section role="status" aria-live="polite" className={`${CARD} space-y-2`}>
      <h3 className="text-base font-semibold text-[var(--portal-fg)]">{TX.titulo}</h3>
      <p className="text-sm font-medium text-[var(--portal-fg)]">{TX.espera}</p>
      <p className="text-sm text-[var(--portal-muted)]">{TX.ayuda}</p>
      <ol className="space-y-1 text-sm text-[var(--portal-fg)]">
        {PASOS_CARGA.map((paso) => {
          const hecho = estado.hechos.includes(paso);
          return (
            <li key={paso} className={hecho ? "text-[var(--portal-muted)]" : ""}>
              <span aria-hidden="true">{hecho ? "✓ " : "… "}</span>
              {TX.pasos[paso]}
              <span className="sr-only"> ({hecho ? TX.hecho : TX.enCurso})</span>
            </li>
          );
        })}
      </ol>
    </section>
  );
}
