"use client";

// Línea de tiempo de DAI Quantum: ◀ ▶ ⏯, deslizador por años y velocidad. Solo recorre los años ya calculados (no finge cálculo). Presentacional.
// El deslizador es un control nativo: Tab para llegar y flechas, Inicio y Fin para moverse.
import { useEffect, useId, useRef, useState } from "react";

import { QUANTUM_TEXTOS } from "../lib/quantumTextos";
import { VELOCIDADES, intervaloMs, moverAnio, type Velocidad } from "../lib/quantumVista";
import { BOTON, CARD, Segmentado } from "./NeuralUI";

const TX = QUANTUM_TEXTOS.tiempo;

export function QuantumLineaTiempo({ anios, anio, onAnio, sinMarco = false }: { anios: readonly number[]; anio: number; onAnio: (a: number) => void; sinMarco?: boolean }) {
  const id = useId();
  const raiz = useRef<HTMLElement | null>(null);
  const [reproduciendo, setReproduciendo] = useState(false);
  const [velocidad, setVelocidad] = useState<Velocidad>(1);
  const indice = Math.max(0, anios.indexOf(anio));
  const alFinal = indice >= anios.length - 1;
  const clave = anios.join(",");

  // Un cálculo nuevo detiene la reproducción: los años que recorría ya no son los mismos.
  useEffect(() => setReproduciendo(false), [clave]);

  useEffect(() => {
    if (!reproduciendo) return;
    if (alFinal) { setReproduciendo(false); return; }
    // Si la pestaña que la contiene se ocultó, se detiene: el año es común a «Escenarios» y «Campus».
    const t = window.setTimeout(() => {
      if (raiz.current?.offsetParent === null) setReproduciendo(false);
      else onAnio(moverAnio(anios, anio, 1));
    }, intervaloMs(velocidad));
    return () => window.clearTimeout(t);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [reproduciendo, anio, velocidad, alFinal, clave]);

  const alternar = () => {
    if (!reproduciendo && alFinal) onAnio(anios[0]);
    setReproduciendo((r) => !r);
  };
  return (
    <section ref={raiz} className={`${sinMarco ? "" : CARD} flex flex-wrap items-center gap-4`} aria-label={TX.etiqueta}>
      <div className="flex items-center gap-2" role="group" aria-label={TX.etiqueta}>
        <button type="button" className={`${BOTON} min-h-11 w-11 px-0`} aria-label={TX.anterior} disabled={indice <= 0} onClick={() => onAnio(moverAnio(anios, anio, -1))}>◀</button>
        <button type="button" className={`${BOTON} min-h-11 w-11 px-0`} aria-label={TX.siguiente} disabled={alFinal} onClick={() => onAnio(moverAnio(anios, anio, 1))}>▶</button>
        <button type="button" className={`${BOTON} min-h-11 w-11 px-0`} aria-label={reproduciendo ? TX.pausar : TX.reproducir} aria-pressed={reproduciendo} onClick={alternar}>⏯</button>
      </div>
      <div className="flex min-w-64 flex-1 items-center gap-3">
        <span className="text-sm tabular-nums text-[var(--portal-muted)]" aria-hidden="true">{anios[0]}</span>
        <input
          id={`${id}-rango`} type="range" min={0} max={Math.max(0, anios.length - 1)} step={1} value={indice} className="h-11 min-w-0 flex-1 accent-[var(--ucn-azul-claro)]"
          aria-label={TX.etiqueta} aria-valuetext={TX.anio.replace("{anio}", String(anio))} onChange={(e) => onAnio(anios[Number(e.target.value)])}
        />
        <span className="text-sm tabular-nums text-[var(--portal-muted)]" aria-hidden="true">{anios[anios.length - 1]}</span>
        <output htmlFor={`${id}-rango`} className="min-w-16 text-center text-base font-semibold tabular-nums text-[var(--portal-fg)]" aria-live="polite">{anio}</output>
      </div>
      <div className="flex items-center gap-2">
        <span className="text-sm text-[var(--portal-muted)]" id={`${id}-vel`}>{TX.velocidad}</span>
        <div aria-labelledby={`${id}-vel`}>
          <Segmentado etiqueta={TX.velocidad} valor={String(velocidad) as `${Velocidad}`} onCambio={(v) => setVelocidad(Number(v) as Velocidad)}
            opciones={VELOCIDADES.map((v) => ({ id: String(v) as `${Velocidad}`, label: `${String(v).replace(".", ",")}×` }))} />
        </div>
      </div>
      <p className="basis-full text-sm text-[var(--portal-muted)]">{TX.nota}</p>
    </section>
  );
}
