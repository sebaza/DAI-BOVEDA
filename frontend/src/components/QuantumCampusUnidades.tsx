"use client";

// Partes de la vista «Campus» que se repiten por sede (una sola o las dos juntas): total, lista de unidades y los textos que las acompañan en el mapa.
import type { MarcaEscena } from "../lib/campusEscena";
import { ordenarPorMargen, totalMargen, totalSede, type MarcaCampus, type MedidaCampus, type ValorCampus } from "../lib/campusUnidades";
import { formatoCifra, formatoDiferencia, formatoDiferenciaMillones, formatoMillones, type ResultadoCampus } from "../lib/quantum";
import { QUANTUM_TEXTOS } from "../lib/quantumTextos";
import { Metrica } from "./NeuralUI";
import { IngresoYCosto, millonesConSigno, textoMargen } from "./QuantumCampusMargen";

const TX = QUANTUM_TEXTOS.campus;
/** Las medidas de una sola columna; «margen» tiene sus propias piezas. */
export type MedidaSimple = Exclude<MedidaCampus, "margen">;
export const cifra = (v: number, m: MedidaSimple): string => (m === "alumnos" ? formatoCifra(Math.round(v)) : formatoMillones(v));
export const cambio = (v: ValorCampus, m: MedidaSimple): string => (m === "alumnos" ? formatoDiferencia(Math.round(v.diferencia), v.pct) : formatoDiferenciaMillones(v.base / 1e6, v.escenario / 1e6));

/** Dentro del mapa solo cabe una línea: el valor y, si cambió, el porcentaje. */
const textoSimple = (v: ValorCampus, m: MedidaSimple): string => {
  const valor = m === "alumnos" ? cifra(v.escenario, m) : `${formatoCifra(Math.round(v.escenario / 1e6))} M$`;
  return v.pct === null || Math.abs(v.pct) < 0.05 ? valor : `${valor} · ${v.pct > 0 ? "+" : "−"}${formatoCifra(Math.abs(v.pct))} %`;
};

/** Las marcas de una sede como las dibuja la escena. */
export const paraMapa = (marcas: readonly MarcaCampus[], medida: MedidaCampus, aparte: boolean): MarcaEscena[] => marcas.map((m) => ({
  clave: m.clave, nombre: m.ubicacion.corto, texto: medida === "margen" ? textoMargen(m.valor.escenario, aparte ? "aparteMapa" : "junto") : textoSimple(m.valor, medida),
  textoCorto: medida === "margen" ? `${formatoDiferencia(Math.round(m.valor.escenario / 1e6), null)} M$` : textoSimple(m.valor, medida),
  ancla: m.ubicacion.ancla, edificios: m.ubicacion.edificios, columnas: m.columnas, tinte: m.tinte,
}));

/** `nombre` completa «Total …»: el de una sede o «de las dos sedes». */
export function Total({ campus, sedes, nombre, medida, aparte, i, anio }: {
  campus: ResultadoCampus; sedes: string | readonly string[]; nombre: string; medida: MedidaCampus; aparte: boolean; i: number; anio: number;
}) {
  const etiqueta = (medida !== "margen" ? TX.total : aparte ? TX.totalMargenAparte : TX.totalMargen).replace("{sede}", nombre).replace("{anio}", String(anio));
  if (medida === "margen") {
    const t = totalMargen(campus, sedes, i, aparte);
    if (!t) return null;
    return (
      <Metrica etiqueta={etiqueta} valor={millonesConSigno(t.margen.escenario)} detalle={<>
        <span className="block">{TX.ficha.base}: {millonesConSigno(t.margen.base)} · {TX.ficha.diferencia}: {millonesConSigno(t.margen.diferencia)}</span>
        <span className="block">
          {TX.margen.ingreso}: {formatoMillones(t.ingreso.escenario)} · {aparte ? TX.margen.costoSin : TX.margen.costo}: {formatoMillones(t.costo.escenario)}
          {t.investigacion ? ` · ${TX.margen.investigacion}: ${formatoMillones(t.investigacion.escenario)}` : null}
        </span>
      </>} />
    );
  }
  const t = totalSede(campus, sedes, medida, i);
  return t ? <Metrica etiqueta={etiqueta} valor={cifra(t.escenario, medida)} detalle={`${TX.ficha.base}: ${cifra(t.base, medida)} · ${cambio(t, medida)}`} /> : null;
}

/** `angosta`: la lista va en la columna estrecha junto al mapa (una sola sede); la cifra del margen se parte antes para dejar sitio a ingreso y costo. */
export function ListaUnidades({ marcas, sede, medida, seleccion, onSeleccion, angosta = false }: {
  marcas: readonly MarcaCampus[]; sede: string; medida: MedidaCampus; seleccion: string | null; onSeleccion: (clave: string | null) => void; angosta?: boolean;
}) {
  const orden = medida === "margen" ? ordenarPorMargen(marcas) : [...marcas].sort((a, b) => b.valor.escenario - a.valor.escenario);
  return (
    <ul aria-label={TX.unidades.replace("{sede}", sede)} className="space-y-1">
      {orden.map((m) => (
        <li key={m.clave}>
          <button type="button" aria-pressed={m.clave === seleccion} onClick={() => onSeleccion(seleccion === m.clave ? null : m.clave)}
            className={`flex min-h-11 w-full items-center gap-2 rounded border px-3 py-1 text-left text-sm transition hover:bg-white/[0.04] focus-visible:outline focus-visible:outline-2 focus-visible:outline-[var(--ucn-azul-claro)] ${m.clave === seleccion ? "border-[var(--ucn-azul-claro)] bg-[var(--ucn-azul-suave)]" : "border-[var(--boveda-linea)]"}`}>
            {m.margen ? null : <span aria-hidden="true" className="h-3 w-3 shrink-0 rounded-sm" style={{ background: m.tinte }} />}
            <span className="min-w-0 flex-1 text-[var(--portal-fg)]">{m.unidad.facultad}{m.unidad.depende ? <span className="block text-xs text-[var(--portal-muted)]">{m.unidad.depende}</span> : null}{m.margen ? <IngresoYCosto m={m.margen} /> : null}</span>
            <span className={`${medida === "margen" ? `max-w-[7rem] sm:max-w-[11.5rem] ${angosta ? "xl:max-w-[7rem]" : ""}` : ""} text-right tabular-nums text-[var(--portal-fg)]`}>
              {medida === "margen" ? textoMargen(m.valor.escenario, m.margen?.investigacion ? "aparte" : "junto") : textoSimple(m.valor, medida)}
            </span>
          </button>
        </li>
      ))}
    </ul>
  );
}
