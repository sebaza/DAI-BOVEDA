"use client";

import { useEffect, useState } from "react";

import { getJson, neuralApi, type PublicacionNeural } from "../lib/neural";
import { percepcionApi } from "../lib/percepcion";
import { DIAS_TERMOMETRO, cifraNeural, cifraSimulador, cifraTermometro, type Cifra } from "../lib/recibidorCifras";

type Carga = (signal: AbortSignal) => Promise<Cifra | null>;

// Literal env expression on purpose: the bundler folds it.
const MODO_PAGES = process.env.NEXT_PUBLIC_MODO === "pages";

/** Neural figures stay hidden until the confidentiality declaration is accepted (in Pages it lives only in this tab). */
async function declaracionAceptada(signal: AbortSignal): Promise<boolean> {
  const a = await neuralApi.aceptacion(signal);
  if (a.aceptada) return true;
  return MODO_PAGES && window.sessionStorage.getItem("neural-aceptacion") === a.version;
}

// Never call resumen-semanal here: it can cost money.
const CARGAS: Record<string, Carga> = {
  percepcion: async (signal) =>
    cifraTermometro(await percepcionApi.sintesisDelPeriodo({ dias: DIAS_TERMOMETRO, pesoLikes: 1, vidaMedia: 30 }, { signal })),
  neural: async (signal) =>
    (await declaracionAceptada(signal)) ? cifraNeural(await neuralApi.historico({ facultad: null, programa: null }, signal)) : null,
  // The simulator only has a publication date, and only on the published site.
  ...(MODO_PAGES
    ? { simulador: async (signal: AbortSignal) => cifraSimulador(await getJson<PublicacionNeural>("/simulador/publicacion", signal, "DAI Simulador")) }
    : {}),
};

/** Figure of each module: `undefined` while loading, `null` when there is nothing to show (also on any error). */
export function useCifras(ids: string[]): (id: string) => Cifra | null | undefined {
  const [cifras, setCifras] = useState<Record<string, Cifra | null>>({});
  const clave = ids.join(",");
  useEffect(() => {
    const ctl = new AbortController();
    for (const id of clave.split(",")) {
      const carga = CARGAS[id];
      if (!carga) continue;
      carga(ctl.signal)
        .catch(() => null)
        .then((c) => {
          if (!ctl.signal.aborted) setCifras((previas) => ({ ...previas, [id]: c }));
        });
    }
    return () => ctl.abort();
  }, [clave]);
  return (id) => (CARGAS[id] ? cifras[id] : null);
}
