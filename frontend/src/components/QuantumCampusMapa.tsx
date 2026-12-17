"use client";

// Lienzo 3D de la vista «Campus» (D143): carga three.js y el modelo de la sede solo cuando la sección se acerca a la pantalla, y le pasa las columnas ya calculadas.
// Si el navegador no puede con 3D o el modelo no llega, avisa y la página sigue con la lista y la tabla.
import { useEffect, useRef, useState } from "react";

import type { SedeCampus } from "../lib/campusUnidades";
import type { EscenaCampus, MarcaEscena } from "../lib/campusEscena";
import { QUANTUM_TEXTOS } from "../lib/quantumTextos";
import { BOTON } from "./NeuralUI";

const TX = QUANTUM_TEXTOS.campus;
const BASE = (process.env.NEXT_PUBLIC_BASE_PATH ?? "").trim().replace(/\/+$/, "");
type Direccion = readonly [number, number, number];
/** `angosto`: desde dónde se mira en un cuadro más alto que ancho. El lado largo de la sede queda hacia el fondo y la cámara puede acercarse casi el doble. */
const MODELO: Record<SedeCampus, { url: string; desde: Direccion; angosto: Direccion }> = {
  Antofagasta: { url: `${BASE}/campus/antofagasta.glb`, desde: [0.8, 0.62, 0.75], angosto: [-0.64, 0.62, 0.77] },
  Coquimbo: { url: `${BASE}/campus/coquimbo.glb`, desde: [0.12, 0.62, 1], angosto: [0.94, 0.62, -0.34] },
};
type Fase = "esperando" | "cargando" | "lista" | "sinWebgl" | "falla";

export function QuantumCampusMapa({ sede, marcas, seleccion, onSeleccion, aria, compacto = false, ancho = false, distancia = 0, onDistancia }: {
  sede: SedeCampus; marcas: readonly MarcaEscena[]; seleccion: string | null; onSeleccion: (clave: string | null) => void; aria: string;
  /** Es la mitad de un recuadro con las dos sedes: sin borde propio, botones cortos y la cámara del cuadro angosto. */
  compacto?: boolean;
  /** Con `compacto`: va a todo el ancho del recuadro y usa la cámara normal. */
  ancho?: boolean;
  /** Distancia mínima de la cámara (la mayor de los dos mapas) y aviso de la que pide este. */
  distancia?: number; onDistancia?: (sede: SedeCampus, distancia: number) => void;
}) {
  const marco = useRef<HTMLDivElement | null>(null);
  const host = useRef<HTMLDivElement | null>(null);
  const escena = useRef<EscenaCampus | null>(null);
  const [cerca, setCerca] = useState(false);
  const [fase, setFase] = useState<Fase>("esperando");
  const [intento, setIntento] = useState(0);
  // La escena vive más que un dibujo de React: lee siempre lo último por referencia.
  const actual = useRef({ marcas, seleccion, onSeleccion, distancia, onDistancia });
  actual.current = { marcas, seleccion, onSeleccion, distancia, onDistancia };

  useEffect(() => {
    const el = marco.current;
    if (!el || cerca) return;
    const ob = new IntersectionObserver((es) => { if (es.some((e) => e.isIntersecting)) setCerca(true); }, { rootMargin: compacto ? "800px" : "200px" });   // en teléfono las dos sedes van apiladas: cargan juntas para acordar la distancia
    ob.observe(el);
    return () => ob.disconnect();
  }, [cerca, compacto]);

  useEffect(() => {
    if (!cerca) return;
    let vigente = true;
    let propia: EscenaCampus | null = null;
    setFase("cargando");
    void (async () => {
      let sinWebgl = false;
      try {
        const modulo = await import("../lib/campusEscena");
        if (!vigente || !host.current) return;
        try {
          propia = modulo.crearEscena(host.current, {
            url: MODELO[sede].url,
            desde: compacto && !ancho ? MODELO[sede].angosto : MODELO[sede].desde,
            alSeleccionar: (c) => actual.current.onSeleccion(c),
            alPasar: () => {},
            alFallar: () => { if (vigente) setFase("falla"); },
            alEncuadrar: (d) => actual.current.onDistancia?.(sede, d),
          });
        } catch (e) {
          sinWebgl = e instanceof modulo.ErrorSinWebgl;
          throw e;
        }
        escena.current = propia;
        propia.alejarHasta(actual.current.distancia);
        propia.actualizar(actual.current.marcas, actual.current.seleccion);
        await propia.lista;
        if (vigente) setFase("lista");
      } catch {
        if (vigente) setFase(sinWebgl ? "sinWebgl" : "falla");
      }
    })();
    return () => {
      vigente = false;
      propia?.destruir();
      if (escena.current === propia) escena.current = null;
    };
  }, [cerca, sede, intento, compacto, ancho]);

  useEffect(() => { escena.current?.actualizar(marcas, seleccion); }, [marcas, seleccion]);
  useEffect(() => { escena.current?.alejarHasta(distancia); }, [distancia]);

  const fallida = fase === "sinWebgl" || fase === "falla";
  const deSede = (accion: string) => TX.vista.deSede.replace("{accion}", accion).replace("{sede}", TX.sedes[sede]);
  return (
    <div ref={marco} className="min-w-0 space-y-2">
      {/* Cómo mover el mapa va antes del mapa, no después. */}
      {fallida || compacto ? null : <p className="text-sm text-[var(--portal-muted)]">{TX.ayuda}</p>}
      <div className={`relative overflow-hidden bg-[var(--portal-bg)] ${compacto ? "" : "rounded-md border border-[var(--boveda-linea)]"} ${fallida ? "" : compacto && !ancho ? "h-[26rem] sm:h-[34rem] lg:h-[40rem]" : "h-[26rem] sm:h-[34rem]"}`}>
        <div ref={host} role="img" aria-label={aria} className={fallida ? "hidden" : "absolute inset-0"} />
        {fase === "cargando" || fase === "esperando" ? <p role="status" className="absolute inset-0 grid place-items-center text-sm text-[var(--portal-muted)]">{TX.cargando}</p> : null}
        {fallida ? (
          <div role="alert" className="flex flex-wrap items-center gap-3 p-4 text-sm text-[var(--portal-fg)]">
            <span>{fase === "sinWebgl" ? TX.sinWebgl : TX.falla}</span>
            {fase === "falla" ? <button type="button" className={`${BOTON} min-h-11`} aria-label={deSede(TX.reintentar)} onClick={() => setIntento((n) => n + 1)}>{TX.reintentar}</button> : null}
          </div>
        ) : null}
        {fase === "lista" ? (
          <div role="group" aria-label={deSede(TX.vista.grupo)} className="absolute bottom-3 right-3 z-10 flex gap-2">
            <button type="button" className={`${BOTON} min-h-11 w-11 bg-[var(--portal-panel)] px-0`} aria-label={deSede(TX.vista.acercar)} title={TX.vista.acercar} onClick={() => escena.current?.acercar(0.8)}>+</button>
            <button type="button" className={`${BOTON} min-h-11 w-11 bg-[var(--portal-panel)] px-0`} aria-label={deSede(TX.vista.alejar)} title={TX.vista.alejar} onClick={() => escena.current?.acercar(1.25)}>−</button>
            <button type="button" className={`${BOTON} min-h-11 bg-[var(--portal-panel)] ${compacto ? "w-11 px-0" : ""}`} aria-label={deSede(TX.vista.restablecer)} title={TX.vista.restablecer} onClick={() => escena.current?.restablecer()}>
              {compacto ? <span aria-hidden="true" className="text-lg leading-none">↺</span> : TX.vista.restablecer}
            </button>
          </div>
        ) : null}
      </div>
    </div>
  );
}
