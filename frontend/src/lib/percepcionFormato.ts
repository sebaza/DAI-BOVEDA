// Number and reading formats of the Termómetro (es-CL). Pure: no React, no path aliases (tests compile it).

const VACIO = "—";

const enCL = (v: number, min: number, max: number) =>
  v.toLocaleString("es-CL", { minimumFractionDigits: min, maximumFractionDigits: max });

/** 68.1 → "68,1". */
export function num(v: number | null | undefined, dec = 1): string {
  return v == null ? VACIO : enCL(v, dec, dec);
}

/** 9924 → "9.924". */
export function nro(v: number): string {
  return v.toLocaleString("es-CL");
}

/** 59.1 → "59,1 %" (hard space, no trailing zeros). */
export function pct(v: number | null | undefined): string {
  return v == null ? VACIO : `${enCL(v, 0, 1)}\u00a0%`;
}

export function conSigno(v: number, dec = 1): string {
  return `${v > 0 ? "+" : ""}${num(v, dec)}`;
}

/** Server sentences use a dot as decimal mark; only fix figures followed by a unit or that open a range ("-8.5 a +7.0 puntos"). */
export function decimalesEsCL(texto: string): string {
  return texto.replace(/(\d+)\.(\d{1,2})(?=\s?(?:%|puntos\b|pts\b)|\s+a\s+[+-]?\d)/g, "$1,$2");
}

export function lecturaIndice(v: number | null): string {
  if (v == null) return "Sin señal";
  if (v < 40) return "Desfavorable";
  if (v < 50) return "Bajo el neutro";
  if (v < 60) return "Neutro";
  return "Favorable";
}

/** 0..1 severity of a detected period, in words. 0.8 matches the red bar. */
export function nivelSeveridad(s: number): "baja" | "media" | "alta" {
  if (s >= 0.8) return "alta";
  return s >= 0.5 ? "media" : "baja";
}

export function fechaCorta(iso?: string | null): string {
  if (!iso) return VACIO;
  const [a, m, d] = iso.split("-");
  return d && m && a ? `${d}/${m}/${a}` : iso;
}
