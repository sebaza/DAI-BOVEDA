// Una frase corta con su detalle en un ⓘ: el detalle va como tooltip y como texto para lectores de pantalla (el patrón de la banda observada).
import { QUANTUM_TEXTOS } from "../lib/quantumTextos";

export function QuantumNotaCorta({ texto, detalle }: { texto: string; detalle: string }) {
  return (
    <span title={detalle}>
      {texto}{" "}
      <span aria-hidden="true" className="cursor-help">{QUANTUM_TEXTOS.palancas.linea.ayudaIcono}</span>
      <span className="sr-only"> {detalle}</span>
    </span>
  );
}
