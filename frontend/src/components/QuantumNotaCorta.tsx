// Una frase corta con su detalle en un ⓘ que se abre al pulsarlo.
import { AyudaIcono } from "./AyudaIcono";

export function QuantumNotaCorta({ texto, detalle, nombre }: { texto: string; detalle: string; nombre: string }) {
  return (
    <span>
      {texto}{" "}
      <AyudaIcono nombre={nombre} texto={detalle} />
    </span>
  );
}
