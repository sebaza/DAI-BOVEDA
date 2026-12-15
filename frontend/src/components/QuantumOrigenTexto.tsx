"use client";

// «Creado desde texto» (D144): el texto que se escribió y los supuestos de la IA con su valor propuesto y su porqué. Presentacional; es solo un registro: lo que
// manda es el estado actual de las variables.
import type { CatalogoPrograma, OrigenTexto, UnidadPalanca } from "../lib/quantum";
import { textoLectura } from "../lib/quantumPalancas";
import { etiquetaAlcanceSugerencia } from "../lib/quantumTexto";
import { QUANTUM_TEXTOS } from "../lib/quantumTextos";

const TX = QUANTUM_TEXTOS.texto.origen;
const NOMBRES: Record<string, string> = QUANTUM_TEXTOS.palancas.nombres;

export function QuantumOrigenTexto({ origen, catalogo }: { origen: OrigenTexto; catalogo: readonly CatalogoPrograma[] }) {
  const supuestos = origen.sugerencias.filter((s) => s.origen === "supuesto");
  return (
    <details className="rounded-md border border-[var(--boveda-linea)] px-3 py-2 text-sm">
      <summary className="min-h-6 cursor-pointer font-semibold text-[var(--portal-fg)]">{TX.titulo}<span className="sr-only">. {TX.ver}</span></summary>
      <div className="mt-2 space-y-2 text-[var(--portal-muted)]">
        <p className="text-[var(--portal-fg)]">{TX.cambiado}</p>
        <section aria-label={TX.textos}>
          <h4 className="font-semibold text-[var(--portal-fg)]">{TX.textos}</h4>
          <ol className="list-decimal space-y-1 pl-5">{origen.textos.map((t, i) => <li key={i} className="break-words">{t}</li>)}</ol>
        </section>
        {supuestos.length > 0 ? (
          <section aria-label={TX.supuestos}>
            <h4 className="font-semibold text-[var(--portal-fg)]">{TX.supuestos}</h4>
            <ul className="space-y-1">
              {supuestos.map((s, i) => (
                <li key={i} className="break-words">
                  <span className="font-medium text-[var(--portal-fg)]">{NOMBRES[s.tipo] ?? s.tipo}</span>
                  {" · "}{TX.propuesto.replace("{valor}", textoLectura(s.valor, s.unidad as UnidadPalanca))}{" · "}{etiquetaAlcanceSugerencia(s.alcance, catalogo)}. {s.porque}
                </li>
              ))}
            </ul>
          </section>
        ) : null}
        {origen.modelo ? <p>{TX.modelo.replace("{modelo}", origen.modelo)}</p> : null}
      </div>
    </details>
  );
}
