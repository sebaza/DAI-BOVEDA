"use client";

// Tramo de una barra hecha a mano (relleno, rango, punto): escribe su `width`/`left` en % y, cuando cambian, los recorre desde el
// valor anterior en vez de saltar. El estilo final lo pone React; la interpolación vive en useBarraAnimada.
import type { CSSProperties, ReactNode } from "react";

import { useBarraAnimada } from "../lib/useMovimiento";

export function RellenoAnimado({ ancho, izq, className, style, children }: {
  /** Ancho en % (0-100). */
  ancho?: number | null;
  /** Posición izquierda en % (0-100). */
  izq?: number | null;
  className?: string;
  /** Estilo adicional; `width` y `left` salen de `ancho` e `izq`. */
  style?: CSSProperties;
  children?: ReactNode;
}) {
  const ref = useBarraAnimada<HTMLSpanElement>({ width: ancho, left: izq });
  const posicion: CSSProperties = {};
  if (ancho != null) posicion.width = `${ancho}%`;
  if (izq != null) posicion.left = `${izq}%`;
  return <span ref={ref} className={className} style={{ ...style, ...posicion }}>{children}</span>;
}
