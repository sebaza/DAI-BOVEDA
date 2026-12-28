// One deterministic sentence per tab, built only from data the tab already loads.
// It states what was counted; it never suggests a cause.
import type { AnomaliaItem, EmocionItem, SintesisArea, SintesisResponse } from "./percepcion";
import { fechaCorta, lecturaIndice, nivelSeveridad, nro, num, pct } from "./percepcionFormato";

const SIN_DATOS = "No hay comentarios para lo que eligió.";
/** Same floor the module uses (n_min_evidencia) when the response does not bring it. */
const MINIMO = 30;

export function unidadDeteccion(semanas: number): { singular: string; plural: string } {
  if (semanas === 1) return { singular: "semana", plural: "semanas" };
  if (semanas === 2) return { singular: "quincena", plural: "quincenas" };
  return { singular: `período de ${semanas} semanas`, plural: `períodos de ${semanas} semanas` };
}

export function conclusionResumen(s: SintesisResponse | null): string {
  const g = s?.global;
  if (!s?.hay_datos || !g || !g.n_comentarios) return SIN_DATOS;
  const n = g.n_comentarios;
  if (n < (s.n_min_evidencia ?? MINIMO) || g.indice == null) {
    return n === 1
      ? "Hay solo 1 comentario: es muy poco para sacar una conclusión."
      : `Hay solo ${nro(n)} comentarios: son muy pocos para sacar una conclusión.`;
  }
  const d = g.distribucion;
  const reparto = d
    ? ` (${pct((100 * d.positivo) / n)} positivos y ${pct((100 * d.negativo) / n)} negativos)`
    : "";
  return `En el período elegido la percepción es ${lecturaIndice(g.indice).toLowerCase()}: índice ${num(g.indice)} de 100, con ${nro(n)} comentarios${reparto}.`;
}

const NIVEL = {
  facultad: {
    entre: "Entre las facultades con muestra suficiente, la mejor evaluada es", peor: "la peor es",
    ninguno: "Ninguna facultad", otro: "no hay otra facultad con la cual comparar",
  },
  departamento: {
    entre: "Entre los departamentos con muestra suficiente, el mejor evaluado es", peor: "el peor es",
    ninguno: "Ningún departamento", otro: "no hay otro departamento con el cual comparar",
  },
  campus: {
    entre: "Entre las sedes con muestra suficiente, la mejor evaluada es", peor: "la peor es",
    ninguno: "Ninguna sede", otro: "no hay otra sede con la cual comparar",
  },
} as const;

export function conclusionComparar(areas: SintesisArea[], nivel: keyof typeof NIVEL, minimo: number): string {
  const texto = NIVEL[nivel];
  const utiles = areas
    .filter((a) => a.evidencia_suficiente && !a.detalle_suprimido && a.indice != null)
    .sort((a, b) => (b.indice as number) - (a.indice as number));
  if (utiles.length === 0) return `${texto.ninguno} llega a los ${minimo} comentarios, así que no se puede comparar.`;
  const mejor = utiles[0];
  if (utiles.length === 1) return `Solo ${mejor.nombre} tiene muestra suficiente (${num(mejor.indice)}): ${texto.otro}.`;
  const peor = utiles[utiles.length - 1];
  return `${texto.entre} ${mejor.nombre} (${num(mejor.indice)}) y ${texto.peor} ${peor.nombre} (${num(peor.indice)}).`;
}

/** `null` means that block failed to load: say nothing about it. */
export function conclusionAlertas({
  anomalias, unidadSemanas, nMenciones,
}: {
  anomalias: AnomaliaItem[] | null;
  unidadSemanas: number;
  nMenciones: number | null;
}): string {
  if (anomalias === null && nMenciones === null) return "No se pudieron revisar las alertas.";
  const unidad = unidadDeteccion(unidadSemanas);
  const femenino = unidadSemanas <= 2;
  if (anomalias?.length === 0 && nMenciones === 0) {
    return `En el período elegido ${femenino ? "ninguna" : "ningún"} ${unidad.singular} se apartó de lo habitual y no hay menciones de términos de conflicto.`;
  }
  const frases: string[] = [];
  if (anomalias) {
    if (anomalias.length === 0) {
      frases.push(`En el período elegido ${femenino ? "ninguna" : "ningún"} ${unidad.singular} se apartó de lo habitual.`);
    } else {
      const top = anomalias.reduce((a, b) => (b.severidad > a.severidad ? b : a));
      const n = anomalias.length;
      const cuando = top.fecha_fin ? `${fechaCorta(top.fecha)} al ${fechaCorta(top.fecha_fin)}` : fechaCorta(top.fecha);
      frases.push(
        `En el período elegido, ${n} ${n === 1 ? `${unidad.singular} se apartó` : `${unidad.plural} se apartaron`} de lo habitual; ` +
          `la más marcada fue la del ${cuando} (severidad ${nivelSeveridad(top.severidad)}).`,
      );
    }
  }
  if (nMenciones !== null) {
    frases.push(
      nMenciones === 0
        ? "No hay menciones de términos de conflicto."
        : `${anomalias ? "Además, " : ""}${nro(nMenciones)} ${nMenciones === 1 ? "comentario menciona" : "comentarios mencionan"} paro, toma u otros términos de conflicto.`,
    );
  }
  return frases.join(" ");
}

export function conclusionConversacion({
  nComentarios, emociones,
}: {
  nComentarios: number;
  emociones: EmocionItem[];
}): string {
  if (!nComentarios) return SIN_DATOS;
  if (nComentarios < MINIMO) {
    return `Hay solo ${nro(nComentarios)} ${nComentarios === 1 ? "comentario" : "comentarios"} en el período elegido: léalos uno a uno, no alcanzan para hablar de una tendencia.`;
  }
  const base = `Hay ${nro(nComentarios)} comentarios en el período elegido`;
  const total = emociones.reduce((s, e) => s + e.n, 0);
  const top = emociones
    .filter((e) => e.emocion !== "sin_emocion" && e.emocion !== "others")
    .sort((a, b) => b.n - a.n)[0];
  if (!top || !total) return `${base}.`;
  return `${base}; la emoción más frecuente es ${top.etiqueta.replace(" / ", " e ").toLowerCase()} (${pct((100 * top.n) / total)} de los comentarios).`;
}
