// Lógica pura del movimiento (sin DOM ni animejs): duraciones, movimiento reducido y cuándo un resultado cuenta como nuevo.
// El hook useMovimiento.ts es el único que toca animejs; aquí queda lo que se puede probar con node.

/** Duraciones en ms: sobrias, entre 150 y 300. */
export const DURACION = { CORTO: 150, MEDIO: 250 } as const;

/** Distancia máxima de un desplazamiento (sacudida, entrada) en px. */
export const DISTANCIA_MAX_PX = 6;

/** `false` cuando el usuario pidió movimiento reducido: el estado final se aplica sin transición. */
export const debeAnimar = (reducido: boolean): boolean => !reducido;

/** Duración efectiva: 0 con movimiento reducido. */
export const duracionPara = (reducido: boolean, ms: number): number => (debeAnimar(reducido) ? ms : 0);

/**
 * `true` solo cuando llega un resultado distinto del anterior (por identidad). El primer resultado y los cambios de `cargando`
 * (mismo objeto) no cuentan, así el destello ocurre una vez por cálculo nuevo.
 */
export const cambioDeResultado = <T>(anterior: T | null | undefined, siguiente: T | null | undefined): boolean =>
  anterior != null && siguiente != null && anterior !== siguiente;

/** Ancho de una barra en porcentaje, acotado a 0-100; lo no finito vale 0. */
export const anchoBarra = (pct: number): number => (Number.isFinite(pct) ? Math.min(100, Math.max(0, pct)) : 0);

/** Posición de un elemento respecto de su contenedor, en px. */
export interface Punto { x: number; y: number }

/** Mínimo de desplazamiento (px) para que un elemento se considere movido. */
const UMBRAL_FLIP_PX = 1;
/** Tope de elementos que se reacomodan con animación; por encima se deja el cambio directo. */
export const MAX_REACOMODAR = 120;

/** `true` si una lista de `n` elementos admite reacomodo animado. */
export const puedeReacomodar = (n: number): boolean => n > 0 && n <= MAX_REACOMODAR;

/**
 * FLIP: por cada clave presente antes y después, cuánto hay que desplazar el elemento (de dónde venía respecto de dónde quedó) para
 * que parezca seguir en su sitio anterior. Omite lo que no se movió, lo nuevo y lo que ya no está.
 */
export const deltasFlip = (antes: ReadonlyMap<string, Punto>, despues: ReadonlyMap<string, Punto>): Map<string, Punto> => {
  const salida = new Map<string, Punto>();
  for (const [clave, ahora] of despues) {
    const previo = antes.get(clave);
    if (!previo) continue;
    const dx = previo.x - ahora.x;
    const dy = previo.y - ahora.y;
    if (Math.abs(dx) >= UMBRAL_FLIP_PX || Math.abs(dy) >= UMBRAL_FLIP_PX) salida.set(clave, { x: dx, y: dy });
  }
  return salida;
};

/**
 * `true` cuando la lista de ids cambió (contenido u orden) respecto de la anterior y queda con elementos. La primera lista (sin anterior)
 * no cuenta: la entrada escalonada es para cuando un filtro cambia lo que se ve, no para la carga inicial.
 */
export const listaCambio = (anterior: readonly string[] | null | undefined, siguiente: readonly string[]): boolean =>
  anterior != null && siguiente.length > 0 && (anterior.length !== siguiente.length || anterior.some((id, i) => id !== siguiente[i]));

/** Retardo (ms) de la entrada del elemento `i` en un escalonado: poco a poco y acotado a 6 pasos. */
export const retardoEscalonado = (i: number): number => Math.min(Math.max(0, i), 6) * 30;

/** Diferencia mínima (puntos porcentuales) para que una barra se interpole en vez de saltar. */
const UMBRAL_BARRA_PCT = 0.05;

/** `true` si la barra tenía un valor previo válido y el nuevo difiere lo bastante como para animarlo. */
export const debeInterpolarBarra = (desde: number | null | undefined, hasta: number | null | undefined): boolean =>
  desde != null && hasta != null && Number.isFinite(desde) && Number.isFinite(hasta) && Math.abs(anchoBarra(hasta) - anchoBarra(desde)) >= UMBRAL_BARRA_PCT;
