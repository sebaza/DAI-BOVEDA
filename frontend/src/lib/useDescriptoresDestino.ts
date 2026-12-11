"use client";

// Descriptores de las variables (tasa base, franja observada, tramos de vacantes, tope en personas) de cada destino de un ajuste: se piden de a uno a
// `base(alcance)` por el mismo transporte que el alcance de la vista (servidor local o motor del navegador) y se guardan por la clave del alcance.
// Con el motor en el navegador, el worker descarta una `base` pendiente cuando llega otra (la última gana): por eso las peticiones van en fila, una a la
// vez, y solo mientras la `base` de la vista no esté en curso (`habilitado`); si el worker igual descarta una, se vuelve a pedir cuando se puede.
import { useEffect, useRef, useState } from "react";

import { esCancelacion } from "./neural";
import type { Alcance, PalancaDescriptor } from "./quantum";
import { quantumApi } from "./quantumApi";
import { claveDestino, parametrosBase } from "./quantumAjustes";

/** Descriptores por clave de alcance: sin entrada mientras se piden, `null` si la petición falló (se usan los de la vista). */
export type DescriptoresPorDestino = ReadonlyMap<string, readonly PalancaDescriptor[] | null>;

const INTENTOS = 4;
const ESPERA_MS = 150;
const pausa = (ms: number) => new Promise<void>((r) => window.setTimeout(r, ms));

export function useDescriptoresDestino(destinos: readonly Alcance[], habilitado: boolean): DescriptoresPorDestino {
  const [cache, setCache] = useState<DescriptoresPorDestino>(new Map());
  const pedidos = useRef(new Set<string>());
  const fila = useRef<Promise<void>>(Promise.resolve());
  const libre = useRef(habilitado);
  const senal = useRef<AbortController | null>(null);
  libre.current = habilitado;
  // Un solo control de cancelación para todo el hook: las peticiones en curso solo se cancelan al desmontar, no al cambiar la lista de destinos.
  useEffect(() => {
    const propio = new AbortController();
    senal.current = propio;
    return () => propio.abort();
  }, []);
  const clave = destinos.map(claveDestino).join("\n");
  useEffect(() => {
    if (!habilitado) return;
    const ctrl = senal.current;
    if (!ctrl) return;
    const guardar = (k: string, v: readonly PalancaDescriptor[] | null) => { if (!ctrl.signal.aborted) setCache((c) => new Map(c).set(k, v)); };
    const pedir = async (k: string, d: Alcance) => {
      const { tipo, valor } = parametrosBase(d);
      for (let intento = 0; intento < INTENTOS && !ctrl.signal.aborted; intento++) {
        while (!libre.current && !ctrl.signal.aborted) await pausa(ESPERA_MS);
        try {
          guardar(k, (await quantumApi.base(tipo, valor, ctrl.signal)).palancas);
          return;
        } catch (e) {
          if (!esCancelacion(e) || ctrl.signal.aborted) break;
          await pausa(ESPERA_MS * (intento + 1));
        }
      }
      guardar(k, null);
    };
    for (const d of destinos) {
      const k = claveDestino(d);
      if (pedidos.current.has(k)) continue;
      pedidos.current.add(k);
      fila.current = fila.current.then(() => pedir(k, d));
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [clave, habilitado]);
  return cache;
}
