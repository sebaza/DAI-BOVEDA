"use client";

// Avisos de DAI Quantum sin repetición: los que se repiten por carrera (montos de facultad, cobertura limitada, cambio no logrado por completo) van en un solo
// aviso plegable con sus códigos; los demás se muestran tal cual. Presentacional.
import { textoAviso } from "../lib/quantum";
import { agruparAvisos, type GrupoAviso } from "../lib/quantumTablero";
import { QUANTUM_TEXTOS } from "../lib/quantumTextos";
import { Aviso } from "./NeuralUI";

const TX = QUANTUM_TEXTOS.tablero.avisosAgrupados;
const NM = QUANTUM_TEXTOS.tablero.notasMetodo;

/** UN solo aviso plegable para todo lo repetido por carrera: el resumen dice cuántas (o cuántos grupos) y, al abrirlo, cada grupo con su explicación y sus códigos. */
export function ChipAvisos({ grupos }: { grupos: readonly GrupoAviso[] }) {
  if (grupos.length === 0) return null;
  const resumen = grupos.length === 1 ? grupos[0].texto : TX.variosGrupos.replace("{n}", String(grupos.length));
  return (
    <details className="rounded-md border border-[color-mix(in_srgb,var(--portal-copper)_45%,transparent)] bg-[var(--ucn-tierra-suave)] px-3 text-sm open:basis-full">
      <summary className="min-h-11 cursor-pointer py-2.5 font-medium text-[var(--portal-fg)] focus-visible:outline focus-visible:outline-2 focus-visible:outline-[var(--ucn-azul-claro)]">
        {resumen}
      </summary>
      <div className="space-y-3 pb-3 leading-6 text-[var(--portal-muted)]">
        {grupos.map((g) => (
          <div key={g.clave}>
            {grupos.length > 1 ? <p className="font-medium text-[var(--portal-fg)]">{g.texto}</p> : null}
            <p>{g.explicacion}</p>
            <p>{TX.codigos.replace("{lista}", g.codigos.join(", "))}</p>
          </div>
        ))}
      </div>
    </details>
  );
}

/** Notas informativas del método (nada que corregir) en un segundo aviso plegable, junto al de las carreras; abierto o cerrado, el resumen dice cuántas son. */
export function ChipNotas({ notas }: { notas: readonly string[] }) {
  if (notas.length === 0) return null;
  return (
    <details className="rounded-md border border-[var(--boveda-linea)] px-3 text-sm open:basis-full">
      <summary className="min-h-11 cursor-pointer py-2.5 font-medium text-[var(--portal-fg)] focus-visible:outline focus-visible:outline-2 focus-visible:outline-[var(--ucn-azul-claro)]">
        {notas.length === 1 ? NM.uno : NM.varias.replace("{n}", String(notas.length))}
      </summary>
      <ul aria-label={NM.etiqueta} className="list-disc space-y-1 pb-3 pl-5 leading-6 text-[var(--portal-muted)]">{notas.map((a) => <li key={a}>{textoAviso(a)}</li>)}</ul>
    </details>
  );
}

/** Los avisos de una lista de códigos: los agrupables en un `ChipAvisos` y el resto como una sola franja. `grupos` y `sueltos` se pueden pedir por separado. */
export function ListaAvisos({ avisos, mostrar = "todos" }: { avisos: readonly string[]; mostrar?: "todos" | "sueltos" | "grupos" }) {
  const { sueltos, grupos } = agruparAvisos(avisos);
  const verSueltos = mostrar !== "grupos" && sueltos.length > 0;
  const verGrupos = mostrar !== "sueltos" && grupos.length > 0;
  if (!verSueltos && !verGrupos) return null;
  return (
    <div className="space-y-2" aria-label={TX.etiqueta}>
      {verSueltos ? (
        <Aviso tono="tierra">
          <ul className="list-disc space-y-1 pl-5">{sueltos.map((a) => <li key={a}>{textoAviso(a)}</li>)}</ul>
        </Aviso>
      ) : null}
      {verGrupos ? <ChipAvisos grupos={grupos} /> : null}
    </div>
  );
}
