// Key figures of the Recibidor cards. Pure formatting: no React, no fetch, no path aliases (tests compile it).
import type { HistoricoVista, PublicacionNeural } from "./neural";
import { pctDe, retencionDesdeGeneraciones, retencionPorTramo, ultimaConAmbas } from "./neuralHistoricoResumen";
import { periodoLegible } from "./neuralLenguaSimple";
import type { SintesisResponse } from "./percepcion";
import { lecturaIndice, nro, num } from "./percepcionFormato";

export interface Cifra {
  titulo: string | null;
  valor: string | null;
  contexto: string | null;
  fecha: string | null;
}

export const DIAS_TERMOMETRO = 90;

/** "2026-12-27" or an ISO instant -> "27-12-2026"; null otherwise. */
export function fechaGuion(iso: string | null | undefined): string | null {
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso ?? "");
  return m ? `${m[3]}-${m[2]}-${m[1]}` : null;
}

export function cifraTermometro(s: SintesisResponse): Cifra | null {
  const g = s?.global;
  if (!s?.hay_datos || !g || g.indice == null) return null;
  const hasta = fechaGuion(s.periodo?.hasta);
  return {
    titulo: "Índice de percepción (0 a 100)",
    valor: num(g.indice),
    contexto: `${lecturaIndice(g.indice)} · ${nro(g.n_comentarios)} comentarios en los últimos ${DIAS_TERMOMETRO} días`,
    fecha: hasta ? `Datos hasta el ${hasta}` : null,
  };
}

/** Same series and «latest generation» as the first card of Histórico (NeuralHistoricoPortada). */
export function cifraNeural(d: HistoricoVista): Cifra | null {
  let serie = retencionDesdeGeneraciones(d?.generaciones);
  if (serie.length === 0) serie = retencionPorTramo(d?.trayectoria, d?.siguieron).at(-1)?.puntos ?? [];
  serie = serie.filter((p) => p.neural.denominador > 0).sort((a, b) => a.cohorte - b.cohorte);
  const ultima = ultimaConAmbas(serie) ?? serie.at(-1);
  if (!ultima) return null;
  const anterior = serie.filter((p) => p.cohorte < ultima.cohorte).at(-1);
  const redondo = (x: number) => Math.round(x * 1000) / 10; // percentage points, as displayed
  let contexto: string | null = null;
  if (anterior) {
    const cambio = Math.round((redondo(pctDe(ultima.neural)) - redondo(pctDe(anterior.neural))) * 10) / 10;
    contexto = cambio === 0
      ? `Igual que la generación ${anterior.cohorte}`
      : `${cambio > 0 ? "+" : ""}${num(cambio)} ${Math.abs(cambio) === 1 ? "punto" : "puntos"} frente a la generación ${anterior.cohorte}`;
  }
  const corte = d.generaciones?.corte;
  return {
    titulo: `Retención de 1.er año · generación ${ultima.cohorte}`,
    valor: `${num(redondo(pctDe(ultima.neural)))}\u00a0%`,
    contexto,
    fecha: corte ? `Datos hasta el ${periodoLegible(corte)}` : null,
  };
}

/** The simulator has no key figure: only the publication date (Pages). */
export function cifraSimulador(p: PublicacionNeural): Cifra | null {
  const fecha = fechaGuion(p?.publicado_en);
  return fecha ? { titulo: null, valor: null, contexto: null, fecha: `Datos publicados el ${fecha}` } : null;
}
