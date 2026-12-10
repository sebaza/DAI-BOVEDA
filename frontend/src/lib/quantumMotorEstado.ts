// Estado de la preparación del motor en el navegador (D137): lo publica el cliente y lo lee la interfaz para mostrar «Preparando el motor…».
import { PASOS_CARGA, type PasoCarga } from "./quantumMotorProtocolo";

export interface EstadoMotor {
  fase: "inactivo" | "cargando" | "listo" | "error";
  /** Pasos de la carga ya terminados, en el orden de `PASOS_CARGA`. */
  hechos: readonly PasoCarga[];
  error: string | null;
}

export const ESTADO_MOTOR_INICIAL: EstadoMotor = { fase: "inactivo", hechos: [], error: null };

export type EventoMotor = { tipo: "inicia" } | { tipo: "paso"; paso: PasoCarga } | { tipo: "listo" } | { tipo: "falla"; mensaje: string };

export function reducirEstadoMotor(e: EstadoMotor, ev: EventoMotor): EstadoMotor {
  switch (ev.tipo) {
    case "inicia": return { fase: "cargando", hechos: [], error: null };
    case "paso": return e.hechos.includes(ev.paso) ? e : { ...e, hechos: PASOS_CARGA.filter((p) => p === ev.paso || e.hechos.includes(p)) };
    case "listo": return { fase: "listo", hechos: PASOS_CARGA, error: null };
    case "falla": return { fase: "error", hechos: e.hechos, error: ev.mensaje };
  }
}

/** Almacén mínimo observable (compatible con `useSyncExternalStore`). */
export function crearAlmacenMotor() {
  let estado = ESTADO_MOTOR_INICIAL;
  const oyentes = new Set<() => void>();
  return {
    leer: () => estado,
    suscribir: (cb: () => void) => { oyentes.add(cb); return () => { oyentes.delete(cb); }; },
    publicar: (ev: EventoMotor) => {
      const nuevo = reducirEstadoMotor(estado, ev);
      if (nuevo === estado) return;
      estado = nuevo;
      oyentes.forEach((cb) => cb());
    },
  };
}

export const almacenMotor = crearAlmacenMotor();
