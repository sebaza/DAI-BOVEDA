"use client";

// Partes de la vista «Campus» para la medida «Ingreso y costo»: detalle de la unidad, tabla equivalente y leyenda. Presentacional; las cuentas están en lib/campusUnidades.
import { COLOR_BAJA, COLOR_COSTO, COLOR_INGRESO, COLOR_INVESTIGACION, SEDES_CAMPUS, margenEn, ordenarPorMargen, valorEn, type FilaCampus, type MargenCampus, type ValorCampus } from "../lib/campusUnidades";
import { formatoCifra, formatoDiferencia, formatoDiferenciaMillones, formatoMillones, type UnidadCampus } from "../lib/quantum";
import { QUANTUM_TEXTOS } from "../lib/quantumTextos";
import { FILA, Insignia, Metrica, PocosCasos, TablaScroll, TD, TH } from "./NeuralUI";

const TX = QUANTUM_TEXTOS.campus;
const TM = TX.margen;
const NUM = `${TD} whitespace-nowrap text-right tabular-nums`;

/** «+1.234,5 M$»: con signo, para márgenes y sus diferencias. */
export const millonesConSigno = (pesos: number): string => `${formatoDiferencia(pesos / 1e6, null)} M$`;
/** La línea de la etiqueta del mapa y de la lista, sin decimales; en el mapa va abreviada. */
export const textoMargen = (pesos: number, como: keyof typeof TM.marca): string => TM.marca[como].replace("{valor}", `${formatoDiferencia(Math.round(pesos / 1e6), null)}\u00a0M$`);
/** Sin porcentaje cuando la base es cero o negativa (un costo puede serlo): ahí el porcentaje engaña. */
const cambioMillones = (v: ValorCampus): string => (v.base > 0 ? formatoDiferenciaMillones(v.base / 1e6, v.escenario / 1e6) : millonesConSigno(v.diferencia));

const Muestra = ({ color }: { color: string }) => <span aria-hidden="true" className="inline-block h-2.5 w-2.5 shrink-0 rounded-sm" style={{ background: color }} />;

/** Segunda línea de cada unidad en la lista: las dos cifras con su nombre, para no depender del color. */
export function IngresoYCosto({ m }: { m: MargenCampus }) {
  const entero = (pesos: number) => formatoCifra(Math.round(pesos / 1e6));
  return (
    <span className="flex flex-wrap gap-x-3 text-xs tabular-nums text-[var(--portal-muted)]">
      <span className="inline-flex items-center gap-1 whitespace-nowrap"><Muestra color={COLOR_INGRESO} />{TM.ingreso} {entero(m.ingreso.escenario)}</span>
      <span className="inline-flex items-center gap-1 whitespace-nowrap"><Muestra color={COLOR_COSTO} />{TM.costo} {entero(m.costo.escenario)}</span>
      {m.investigacion ? <span className="inline-flex items-center gap-1 whitespace-nowrap"><Muestra color={COLOR_INVESTIGACION} />{TM.investigacion} {entero(m.investigacion.escenario)}</span> : null}
    </span>
  );
}

export function LeyendaMargen({ aparte }: { aparte: boolean }) {
  return (
    <ul aria-label={TX.leyenda.titulo} className="flex flex-wrap gap-x-4 gap-y-1 text-sm text-[var(--portal-fg)]">
      <li className="flex items-center gap-2"><span aria-hidden="true" className="h-4 w-2 rounded-sm" style={{ background: COLOR_INGRESO }} />{TX.leyenda.ingreso}</li>
      <li className="flex items-center gap-2"><span aria-hidden="true" className="h-4 w-2 rounded-sm" style={{ background: COLOR_COSTO }} />{aparte ? TX.leyenda.costoSin : TX.leyenda.costo}</li>
      {aparte ? <li className="flex items-center gap-2"><span aria-hidden="true" className="h-4 w-2 rounded-sm" style={{ background: COLOR_INVESTIGACION }} />{TX.leyenda.investigacion}</li> : null}
      <li className="flex items-center gap-2"><span aria-hidden="true" className="h-2 w-4 rounded-[50%] border-2 border-[var(--portal-fg)]" />{TX.leyenda.anillo}</li>
      <li className="flex items-center gap-2"><span aria-hidden="true" className="h-3 w-3 rounded-sm" style={{ background: COLOR_BAJA }} />{aparte ? TX.leyenda.negativoSin : TX.leyenda.negativo}</li>
    </ul>
  );
}

/** Ingreso, costo y margen de la unidad, de la base al escenario; el detalle por carrera va cerrado, con su advertencia. */
export function DetalleMargen({ unidad, i, anio, aparte, sinDatos }: { unidad: UnidadCampus; i: number; anio: number; aparte: boolean; sinDatos: readonly string[] }) {
  const m = margenEn(unidad, i, aparte);
  if (!m) return null;
  const carreras = ordenarPorMargen(unidad.carreras.map((c) => ({ c, n: valorEn(c, "alumnos", i), margen: margenEn(c, i, aparte) })).filter((x) => x.n !== null && Math.max(x.n.base, x.n.escenario) >= 0.5));
  return (
    <>
      <div className={`grid gap-2 ${aparte ? "sm:grid-cols-2 xl:grid-cols-4" : "sm:grid-cols-3"}`}>
        <Metrica etiqueta={TM.ingresoLargo} valor={`${formatoMillones(m.ingreso.base)} → ${formatoMillones(m.ingreso.escenario)}`} detalle={cambioMillones(m.ingreso)} />
        <Metrica etiqueta={aparte ? TM.costoSinLargo : TM.costoLargo} valor={`${formatoMillones(m.costo.base)} → ${formatoMillones(m.costo.escenario)}`} detalle={cambioMillones(m.costo)} />
        {m.investigacion ? <Metrica etiqueta={TM.investigacion} valor={`${formatoMillones(m.investigacion.base)} → ${formatoMillones(m.investigacion.escenario)}`} detalle={cambioMillones(m.investigacion)} /> : null}
        <Metrica etiqueta={aparte ? TM.margenSin : TM.margenLargo} valor={`${millonesConSigno(m.margen.base)} → ${millonesConSigno(m.margen.escenario)}`} detalle={millonesConSigno(m.margen.diferencia)} />
      </div>
      {carreras.length === 0 ? <p className="text-sm text-[var(--portal-muted)]">{TX.ficha.sinCarreras.replace("{anio}", String(anio))}</p> : (
        <details className="rounded-md border border-[var(--boveda-linea)] px-3 py-2">
          <summary className="min-h-8 cursor-pointer text-sm font-semibold text-[var(--portal-fg)]">{TM.porCarrera}</summary>
          <p className="mb-2 mt-1 text-sm text-[var(--portal-muted)]">{TM.porCarreraNota.replace("{anio}", String(anio))}</p>
          <TablaScroll etiqueta={`${TM.porCarrera}: ${unidad.facultad}`}>
            <table className={`w-full border-collapse ${aparte ? "min-w-[52rem]" : "min-w-[40rem]"}`}>
              <thead><tr>
                <th scope="col" className={TH}>{TX.ficha.carreras}</th>
                {(aparte ? [TM.ingreso, TM.costoSin, TM.investigacion, TM.margenSin, TM.diferencia] : [TM.ingreso, TM.costo, TM.margen, TM.diferencia]).map((t) => <th key={t} scope="col" className={`${TH} text-right`}>{t}</th>)}
              </tr></thead>
              <tbody>
                {carreras.map(({ c, n, margen: x }) => (
                  <tr key={c.codigo} className={FILA}>
                    <th scope="row" className={`${TD} text-left font-medium`}>
                      {c.nombre} ({c.codigo}) <PocosCasos n={Math.round(n!.escenario)} /> {sinDatos.includes(c.codigo) ? <Insignia tono="aviso" titulo={TM.estimadoAyuda}>{TM.estimado}</Insignia> : null}
                    </th>
                    <td className={NUM}>{x ? formatoMillones(x.ingreso.escenario) : "—"}</td>
                    <td className={NUM}>{x ? formatoMillones(x.costo.escenario) : "—"}</td>
                    {aparte ? <td className={NUM}>{x?.investigacion ? formatoMillones(x.investigacion.escenario) : "—"}</td> : null}
                    <td className={NUM}>{x ? millonesConSigno(x.margen.escenario) : "—"}</td>
                    <td className={NUM}>{x ? millonesConSigno(x.margen.diferencia) : "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </TablaScroll>
        </details>
      )}
    </>
  );
}

/** Tabla equivalente al mapa: ingreso, costo y margen en la base y en el escenario. */
export function TablaMargen({ filas, aparte, etiqueta }: { filas: readonly FilaCampus[]; aparte: boolean; etiqueta: string }) {
  const grupos = aparte ? [TM.ingresoLargo, TM.costoSinLargo, TM.investigacion, TM.margenSin] : [TM.ingresoLargo, TM.costoLargo, TM.margenLargo];
  const celdas = (m: MargenCampus): string[] => [
    ...[m.ingreso, m.costo, ...(m.investigacion ? [m.investigacion] : [])].flatMap((v) => [formatoMillones(v.base), formatoMillones(v.escenario)]),
    millonesConSigno(m.margen.base), millonesConSigno(m.margen.escenario),
  ];
  return (
    <TablaScroll etiqueta={etiqueta}>
      <table className={`w-full border-collapse ${aparte ? "min-w-[74rem]" : "min-w-[60rem]"}`}>
        <thead>
          <tr>
            <th scope="col" rowSpan={2} className={`${TH} align-bottom`}>{TX.tabla.unidad}</th><th scope="col" rowSpan={2} className={`${TH} align-bottom`}>{TX.tabla.sede}</th>
            {grupos.map((g) => <th key={g} scope="colgroup" colSpan={2} className={`${TH} text-right`}>{g}</th>)}
          </tr>
          <tr>{grupos.flatMap((g) => [TX.tabla.base, TX.tabla.escenario].map((t) => <th key={`${g}-${t}`} scope="col" className={`${TH} text-right`}>{t}</th>))}</tr>
        </thead>
        <tbody>
          {ordenarPorMargen(filas).map(({ clave, unidad, ubicada, margen: m }) => (
            <tr key={clave} className={FILA}>
              <th scope="row" className={`${TD} text-left font-medium`}>{unidad.facultad}{unidad.depende ? <span className="block text-xs font-normal text-[var(--portal-muted)]">{unidad.depende}</span> : null}{ubicada ? null : <span className="font-normal text-[var(--portal-muted)]"> ({TX.tabla.sinUbicacion})</span>}</th>
              <td className={TD}>{nombreSede(unidad.sede)}</td>
              {(m ? celdas(m) : Array<string>(grupos.length * 2).fill("—")).map((t, k) => <td key={k} className={NUM}>{t}</td>)}
            </tr>
          ))}
        </tbody>
      </table>
    </TablaScroll>
  );
}

export const nombreSede = (sede: string): string => {
  const conocida = SEDES_CAMPUS.find((s) => s === sede);
  return conocida ? TX.sedes[conocida] : sede || TX.sedeDesconocida;
};
