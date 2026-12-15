"use client";

// Propuesta de la IA para un escenario escrito con palabras (D144): tres grupos (dicho, supuestos, sin variable) y, en cada sugerencia, casilla, valor
// editable, resultado, alcance, momento, frase de origen y porqué. Presentacional: el estado vive en QuantumTexto.
import { useId, type Ref } from "react";

import type { CatalogoPrograma, PalancaDescriptor } from "../lib/quantum";
import { QUANTUM_TEXTOS } from "../lib/quantumTextos";
import { etiquetaAlcanceSugerencia, etiquetaMomento, evaluar, grupos, lineaRelativo, lineaResultado, type PropuestaLocal, type SugerenciaLocal } from "../lib/quantumTexto";
import { INPUT } from "./NeuralUI";

const TX = QUANTUM_TEXTOS.texto;
const TXP = QUANTUM_TEXTOS.palancas;
const MUTED = "text-sm text-[var(--portal-muted)]";

export interface PropsResultado {
  propuesta: PropuestaLocal;
  descriptores: readonly PalancaDescriptor[];
  catalogo: readonly CatalogoPrograma[];
  onValor: (id: string, texto: string) => void;
  onMarca: (id: string) => void;
  /** El foco llega aquí cuando la propuesta aparece. */
  tituloRef: Ref<HTMLHeadingElement>;
}

function Fila({ s, descriptores, catalogo, onValor, onMarca }: { s: SugerenciaLocal } & Pick<PropsResultado, "descriptores" | "catalogo" | "onValor" | "onMarca">) {
  const id = useId();
  const ev = evaluar(s, descriptores);
  const nombre = TXP.nombres[s.tipo];
  const resultado = lineaResultado(s, ev);
  const relativo = lineaRelativo(s, ev);
  return (
    <li className="space-y-1.5 rounded-md border border-[var(--boveda-linea)] p-3">
      <div className="flex flex-wrap items-center gap-x-4 gap-y-1">
        <label className="inline-flex min-h-11 items-center gap-2 font-semibold text-[var(--portal-fg)]">
          <input type="checkbox" className="h-5 w-5" checked={s.marcada} disabled={!ev.aplicable} onChange={() => onMarca(s.id)} />
          {nombre}
        </label>
        <div className="inline-flex items-center gap-2">
          <label htmlFor={`${id}-v`} className="sr-only">{TX.valorDe.replace("{nombre}", nombre)}</label>
          <input
            id={`${id}-v`} type="text" inputMode="decimal" className={`${INPUT} min-h-11 !w-24`} value={s.textoValor} onChange={(e) => onValor(s.id, e.target.value)}
            aria-invalid={!ev.aplicable} aria-describedby={ev.problema ? `${id}-p` : undefined}
          />
          <span className="text-sm text-[var(--portal-fg)]">{TXP.unidades[s.unidad]}</span>
        </div>
      </div>
      {ev.problema ? <p id={`${id}-p`} className="text-sm font-medium text-ucn-tierra-clara">{ev.problema}</p> : null}
      {resultado ? <p className="text-sm text-[var(--portal-fg)]">{TX.resultadoLinea.replace("{linea}", resultado)}</p> : null}
      {relativo ? <p className={MUTED}>{relativo}</p> : null}
      <p className={MUTED}>{TX.alcance.replace("{alcance}", etiquetaAlcanceSugerencia(s.alcance, catalogo))} · {etiquetaMomento(s.aplicacion)}</p>
      <blockquote className={`${MUTED} border-l-2 border-[var(--boveda-linea-fuerte)] pl-3`}>«{s.frase}»</blockquote>
      <p className={MUTED}>{TX.porque.replace("{texto}", s.porque)}</p>
      {s.alternativa ? <p className={MUTED}>{TX.otraLectura.replace("{texto}", s.alternativa)}</p> : null}
      {s.origen === "supuesto" && !s.con_historia ? <p className={MUTED}>{TX.sinHistoria}</p> : null}
    </li>
  );
}

export function QuantumTextoResultado({ propuesta, tituloRef, ...resto }: PropsResultado) {
  const g = grupos(propuesta);
  const grupo = (titulo: string, items: SugerenciaLocal[], nota?: string) => (items.length === 0 ? null : (
    <section className="space-y-2" aria-label={titulo}>
      <h4 className="text-sm font-semibold text-[var(--portal-fg)]">{titulo}</h4>
      {nota ? <p className={MUTED}>{nota}</p> : null}
      <ul className="grid items-start gap-2 lg:grid-cols-2">{items.map((s) => <Fila key={s.id} s={s} {...resto} />)}</ul>
    </section>
  ));
  return (
    <section className="space-y-3" aria-label={TX.resultado}>
      <h3 ref={tituloRef} tabIndex={-1} className="text-base font-semibold text-[var(--portal-fg)] outline-none">{propuesta.nombre}</h3>
      {propuesta.resumen ? <p className="text-sm leading-6 text-[var(--portal-fg)]">{propuesta.resumen}</p> : null}
      {propuesta.conflicto ? (
        <div role="note" className="rounded-md border border-[color-mix(in_srgb,var(--portal-copper)_45%,transparent)] bg-[var(--ucn-tierra-suave)] px-4 py-3 text-sm">
          <p className="font-semibold text-[var(--portal-fg)]">{TX.conflicto.replace("{texto}", propuesta.conflicto)}</p>
          <p className="text-[var(--portal-muted)]">{TX.conflictoAyuda}</p>
        </div>
      ) : null}
      {propuesta.sugerencias.length === 0 ? <p className="text-sm text-[var(--portal-fg)]">{TX.sinNada}</p> : null}
      {grupo(TX.grupoDicho, g.dicho)}
      {grupo(TX.grupoSupuesto, g.supuesto, TX.notaSupuestos)}
      {propuesta.sin_variable.length > 0 ? (
        <section className="space-y-2" aria-label={TX.grupoSinVariable}>
          <h4 className="text-sm font-semibold text-[var(--portal-fg)]">{TX.grupoSinVariable}</h4>
          <ul className="space-y-1.5">
            {propuesta.sin_variable.map((v, i) => <li key={i} className={MUTED}>«{v.frase}»: {v.motivo}</li>)}
          </ul>
        </section>
      ) : null}
    </section>
  );
}
