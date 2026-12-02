// Texts of the 2024 undergraduate regulation (Decreto 64/2024, D130) as pure functions, no React: the yearly notice of the «Histórico», the lines of the
// threshold block of «Lo que viene» (letter c of Art. 46, Art. 45 alert) and the disclosure of the level shifts. Each line exists only when its data does.
import type { ProyAjusteReglamento, ProyUmbral } from "./neural";
import { cambioReglamentoEliminacion } from "./neuralAnioParcial";
import { REGLAMENTO_2024_TEXTOS as TX, llenar } from "./neuralLenguaSimple";

/** The notice that goes next to a year's academic-elimination figure: the transition of 2024, the new rules from 2025, nothing before. */
export function textoCambioReglamento(anio: number): string | null {
  const c = cambioReglamentoEliminacion(anio);
  return c ? TX[c] : null;
}

/** Letter c is counted as soon as the document carries the nearest letter; the Art. 45 alert line needs its own count (a zero is a figure too). */
export function lineasUmbralReglamento(b: Pick<ProyUmbral, "alerta_art45" | "letra_cercana">): { letraC: string | null; alerta: string | null } {
  return {
    letraC: b.letra_cercana != null ? TX.umbralLetraC : null,
    alerta: b.alerta_art45 != null ? llenar(TX.umbralAlerta, { n: b.alerta_art45.toLocaleString("es-CL") }) : null,
  };
}

/** The disclosure of the page: only when some estimate was shifted, followed by the assumption the document carries. */
export function textoAjusteReglamento(a: ProyAjusteReglamento | null | undefined): string | null {
  if (!a || a.celdas_adoptadas.length === 0) return null;
  return a.supuesto ? `${TX.ajuste} ${a.supuesto}` : TX.ajuste;
}
