// One deterministic sentence per tab of DAI Simulador, built only from the loaded result: no causes are inferred. Pure, no React.
import { totalSede } from "./campusUnidades";
import { formatoCifra, type ResultadoCampus, type ResultadoEjecucion } from "./quantum";
import { enMillones, haySalud, referenciaElegida, signoDepende } from "./quantumSalud";
import { QUANTUM_TEXTOS } from "./quantumTextos";

const TX = QUANTUM_TEXTOS.conclusiones;
const poner = (t: string, v: Record<string, string>): string => t.replace(/\{(\w+)\}/g, (_, k: string) => v[k] ?? `{${k}}`);
const entero = (n: number): string => formatoCifra(Math.round(n));
const inicio = (activo: boolean): string => (activo ? TX.conEscenario : TX.sinEscenario);
/** «751 más que en …», «10 menos que en …» or «los mismos que en …», from already rounded figures. */
const comparado = (dif: number, con: string): string => poner(dif > 0 ? TX.mas : dif < 0 ? TX.menos : TX.mismos, { n: formatoCifra(Math.abs(dif)), con });

/** The result carries a scenario: some variable contributes, or enrollment or income differ from the base. */
export function hayEscenario(r: Pick<ResultadoEjecucion, "base" | "escenario" | "contribuciones" | "finanzas">): boolean {
  if (r.contribuciones && r.contribuciones.length > 0) return true;
  if (r.escenario.matricula_activa.some((x, i) => Math.round(x.esperado) !== Math.round(r.base.matricula_activa[i]?.esperado ?? x.esperado))) return true;
  const f = r.finanzas;
  return !!f && f.ingreso_escenario.some((x, i) => Math.round(x.esperado / 1e5) !== Math.round((f.ingreso_base[i]?.esperado ?? x.esperado) / 1e5));
}

/** `lugar`: name of the scope, `null` for the whole UCN. */
export function conclusionEscenarios(r: Pick<ResultadoEjecucion, "anios" | "base" | "escenario" | "contribuciones" | "finanzas">, lugar: string | null): string | null {
  const u = r.anios.length - 1;
  const e = r.escenario.matricula_activa[u];
  if (!e) return null;
  const activo = hayEscenario(r);
  const total = Math.round(e.esperado);
  const otro = activo ? r.base.matricula_activa[u]?.esperado : u > 0 ? r.base.matricula_activa[0]?.esperado : undefined;
  const comparacion = otro === undefined ? "" : `, ${comparado(total - Math.round(otro), activo ? TX.laBase : String(r.anios[0]))}`;
  const [p5, p95] = [Math.round(e.p5), Math.round(e.p95)];
  const rango = p95 > p5 ? poner(TX.rango, { p5: formatoCifra(p5), p95: formatoCifra(p95) }) : "";
  return poner(TX.matricula, {
    inicio: inicio(activo), anio: String(r.anios[u]), n: formatoCifra(total), palabra: total === 1 ? TX.estudiante : TX.estudiantes,
    lugar: lugar ? poner(TX.lugar, { lugar }) : "", comparacion, rango,
  });
}

/** UCN result of the last year; without the financial health block, the tuition income; without money figures, `null`. */
export function conclusionFinanzas(r: Pick<ResultadoEjecucion, "anios" | "base" | "escenario" | "contribuciones" | "finanzas" | "salud">, referencia: number | null): string | null {
  const u = r.anios.length - 1;
  const anio = String(r.anios[u]);
  const activo = hayEscenario(r);
  if (!haySalud(r)) {
    const ingreso = r.finanzas?.ingreso_escenario[u];
    return ingreso ? poner(TX.ingreso, { inicio: inicio(activo), anio, x: enMillones(ingreso.esperado) }) : null;
  }
  const palabra = (v: number): string => (v < 0 ? TX.deficit : TX.superavit);
  const monto = (v: number): string => poner(TX.monto, { palabra: palabra(v), x: enMillones(Math.abs(v)) });
  const refs = r.salud.referencias;
  if (signoDepende(r.salud, u)) {
    const [primera, ...resto] = refs;
    const otras = resto.map((x) => poner(TX.conLosDe, { monto: monto(x.escenario.resultado[u]), ref: String(x.anio) }));
    return poner(TX.signo, {
      inicio: inicio(activo), anio,
      cifras: [poner(TX.conLosMontos, { monto: monto(primera.escenario.resultado[u]), ref: String(primera.anio) }), ...otras].join(TX.y),
    });
  }
  const ref = referenciaElegida(r.salud, referencia);
  const [b, e] = [ref.base.resultado[u], ref.escenario.resultado[u]];
  if (e === undefined) return null;
  const distinta = b !== undefined && Math.round(b / 1e6) !== Math.round(e / 1e6);
  return poner(TX.resultado, {
    inicio: inicio(activo), anio, monto: monto(e), base: distinta ? poner(TX.enLaBase, { palabra: palabra(b), x: enMillones(Math.abs(b)) }) : "", ref: String(ref.anio),
  });
}

/** Students per site in the year at position `i` (the map always shows the whole university). */
export function conclusionCampus(campus: ResultadoCampus, anio: number, i: number, activo: boolean): string | null {
  const sedes = (["Antofagasta", "Coquimbo"] as const).flatMap((sede) => {
    const v = totalSede(campus, sede, "alumnos", i);
    return v ? [{ sede, v }] : [];
  });
  if (sedes.length === 0) return null;
  const partes = sedes.map(({ sede, v }, k) => {
    const n = Math.round(v.escenario);
    const dif = activo ? ` (${comparado(n - Math.round(v.base), TX.laBase)})` : "";
    return poner(k === 0 ? TX.sedePrimera : TX.sede, { n: entero(n), sede }) + dif;
  });
  return poner(TX.campus, { inicio: inicio(activo), anio: String(anio), partes: partes.join(TX.y) });
}
