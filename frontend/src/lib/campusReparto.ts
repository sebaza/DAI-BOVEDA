// Vista «Campus» de DAI Quantum (D146), parte pura: dónde va cada columna cuando varias unidades comparten edificio o tienen edificios muy cercanos.
// Las que comparten edificio van en una fila, una al lado de la otra; después, las filas que chocan se separan lo justo. Sin three.js, para poder probarla.

/** Punto en el suelo del modelo (x este, z sur), en metros. */
export interface Punto { x: number; z: number }
/** `medio`: mitad del ancho que ocupa la unidad (una columna o dos). */
export interface PorUbicar extends Punto { clave: string; ancla: string; medio: number }
/** `medio` y `fondo`: mitades del largo y del ancho de la fila; `miembros`: las unidades, de izquierda a derecha. */
export interface FilaReparto extends Punto { ancla: string; medio: number; fondo: number; miembros: (Punto & { clave: string })[] }

/** `lado`: vector unitario que en la vista inicial va de izquierda a derecha. */
export function repartir(unidades: readonly PorUbicar[], lado: Punto, fondo: number): FilaReparto[] {
  const grupos = new Map<string, PorUbicar[]>();
  for (const u of unidades) grupos.set(u.ancla, [...(grupos.get(u.ancla) ?? []), u]);
  // Coordenadas de la vista: `a` a lo largo de la fila, `b` hacia el fondo.
  const filas = [...grupos].map(([ancla, us]) => ({
    ancla, us, medio: us.reduce((s, u) => s + u.medio, 0), a: us[0].x * lado.x + us[0].z * lado.z, b: -us[0].x * lado.z + us[0].z * lado.x,
  }));
  for (let vuelta = 0; vuelta < 80; vuelta++) {
    let choca = false;
    for (let i = 0; i < filas.length; i++) for (let j = i + 1; j < filas.length; j++) {
      const [p, q] = [filas[i], filas[j]];
      const faltaA = p.medio + q.medio - Math.abs(p.a - q.a);
      const faltaB = 2 * fondo - Math.abs(p.b - q.b);
      if (faltaA <= 0.01 || faltaB <= 0.01) continue;
      choca = true;
      // Se separan por donde menos hay que moverlas.
      const eje = faltaA < faltaB ? "a" : "b";
      const paso = (Math.min(faltaA, faltaB) / 2 + 0.01) * (p[eje] <= q[eje] ? 1 : -1);
      p[eje] -= paso;
      q[eje] += paso;
    }
    if (!choca) break;
  }
  const aMundo = (a: number, b: number): Punto => ({ x: a * lado.x - b * lado.z, z: a * lado.z + b * lado.x });
  return filas.map(({ ancla, us, medio, a, b }) => {
    let borde = a - medio;
    const miembros = us.map((u) => { const centro = borde + u.medio; borde += 2 * u.medio; return { clave: u.clave, ...aMundo(centro, b) }; });
    return { ancla, medio, fondo, ...aMundo(a, b), miembros };
  });
}
