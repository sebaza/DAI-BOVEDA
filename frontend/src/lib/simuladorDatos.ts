// Date of the data behind DAI Simulador, read from `version_datos` (qYYYYMMDDHHmm). Unknown formats give `null`, so the line is omitted.
export function fechaDeVersion(version: string): string | null {
  const m = /^q(\d{4})(\d{2})(\d{2})(\d{2})(\d{2})$/.exec(version);
  if (!m) return null;
  const [anio, mes, dia, hora, minuto] = m.slice(1).map(Number);
  const f = new Date(Date.UTC(anio, mes - 1, dia));
  if (f.getUTCMonth() !== mes - 1 || f.getUTCDate() !== dia || hora > 23 || minuto > 59) return null;
  return `${m[3]}-${m[2]}-${m[1]}`;
}
