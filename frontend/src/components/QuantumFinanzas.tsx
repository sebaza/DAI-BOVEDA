"use client";

// Pestaña «Finanzas» de DAI Simulador (D152): une el ingreso por arancel, el margen de docencia y el resultado de toda la UCN, para el mismo escenario y las mismas
// variables de «Escenarios». Desde D155 el orden es de lo completo a lo que cambia: el año de referencia de la planilla (el único selector, con su frase de sensibilidad) y el año;
// la «Salud financiera de la UCN» (con sus dos gráficos), la cascada del ingreso al resultado, «Qué cambia con el escenario» y la tabla por facultad. Presentacional: las cifras y la redacción salen de `quantumCadena.ts` y `quantumSalud.ts`, y solo
// del resultado `r`. Sin `salud` o sin costos muestra un aviso neutro. Mientras se recalcula se atenúa, sin quitar el contenido.
import { useCallback, useMemo } from "react";

import type { ResultadoEjecucion } from "../lib/quantum";
import { cadena, diferenciaMillones, fraseCadena, fraseCambio, hayCambioFacultades, igualEnMillones, tablaCadena, tablaFacultades, type Cadena, type Lado, type TablaFacultades } from "../lib/quantumCadena";
import { altoAportesPar, altoCadena, hayCambioCadena, opcionAportes, opcionCadena, opcionVariacion } from "../lib/quantumGraficos";
import { enMillones, fraseSensibilidad, haySalud, referenciaElegida } from "../lib/quantumSalud";
import { QUANTUM_TEXTOS } from "../lib/quantumTextos";
import { aportesResultado, fraseAportes, fraseVariacion, notaSinEfecto, tablaAportesResultado, tablaVariacion, variacionAnual, type Variacion } from "../lib/quantumVariacion";
import { EChartsChart } from "./EChartsChart";
import { Aviso, BOTON, CARD, ETIQUETA_CAMPO, FILA, MarcoGrafico, Segmentado, TablaScroll, TD, TH, type DatosGrafico } from "./NeuralUI";
import { QuantumGraficoAncho } from "./QuantumGraficoAncho";
import { QuantumLineaTiempo } from "./QuantumLineaTiempo";
import { opacidadCarga } from "./QuantumResultados";
import { QuantumSalud } from "./QuantumSalud";

const TX = QUANTUM_TEXTOS.finanzas;
const TXS = QUANTUM_TEXTOS.salud;
const TXV = TX.variacion;
const SUMMARY = "min-h-11 cursor-pointer py-2 text-sm font-semibold text-[var(--portal-fg)] focus-visible:outline focus-visible:outline-2 focus-visible:outline-[var(--ucn-azul-claro)]";
const NUM = "whitespace-nowrap text-right tabular-nums";
/** Alto del área de dibujo del gráfico de cambio por año (la leyenda, que se envuelve según el ancho, y el eje van aparte). */
const ALTO_PLOT_VARIACION = 200;

/** El gráfico de «Cambio por año»: mide su ancho para dejar a la leyenda las filas que necesita. */
function GraficoVariacion({ v, anio, aria }: { v: Variacion; anio: number; aria: string }) {
  const construir = useCallback((ancho: number) => opcionVariacion(v, anio, ancho), [v, anio]);
  return <QuantumGraficoAncho construir={construir} plot={ALTO_PLOT_VARIACION} ariaLabel={aria} />;
}

/** La cascada: la base y, pegado a ella, lo que cambia; los montos van en una o en dos líneas según el ancho. */
function GraficoCadena({ c, aria }: { c: Cadena; aria: string }) {
  const construir = useCallback((ancho: number) => opcionCadena(c, ancho || undefined), [c]);
  return <QuantumGraficoAncho construir={construir} alto={(_, ancho) => altoCadena(c.pasos.length, hayCambioCadena(c), ancho || undefined)} ariaLabel={aria} />;
}

/** «Qué variable mueve el resultado»: tan alto como el gráfico de al lado, para que no quede un hueco cuando hay pocas variables. */
function GraficoAportes({ opcion, filas, aria }: { opcion: Record<string, unknown>; filas: number; aria: string }) {
  const construir = useCallback(() => opcion, [opcion]);
  return <QuantumGraficoAncho construir={construir} alto={(_, ancho) => altoAportesPar(filas, ancho)} ariaLabel={aria} />;
}

export function QuantumFinanzas({ r, cargando, anios, anio, onAnio, aparte, referencia, onReferencia, alcanceParcial, onVerEnCampus }: {
  r: ResultadoEjecucion; cargando: boolean; anios: readonly number[]; anio: number; onAnio: (a: number) => void;
  /** «Ver investigación aparte»: la casilla única del resumen. */
  aparte: boolean;
  /** Año de referencia de la planilla elegido (compartido con la tarjeta «Resultado UCN»); `null`: el más reciente. */
  referencia: number | null; onReferencia: (anio: number) => void;
  /** El alcance de la vista no es toda la UCN: esta pestaña igual la muestra completa, y lo dice. */
  alcanceParcial: boolean;
  /** Abre «Campus» con esa facultad elegida en su filtro. */
  onVerEnCampus: (facultad: string) => void;
}) {
  const salud = haySalud(r) ? r.salud : null;
  const ref = salud ? referenciaElegida(salud, referencia) : null;
  const i = Math.max(0, anios.indexOf(anio));
  const cad = useMemo(() => (ref ? cadena(r, ref, i, aparte) : null), [r, ref, i, aparte]);
  const facultades = useMemo(() => (cad ? tablaFacultades(r.campus, i, aparte) : null), [cad, r.campus, i, aparte]);
  const vista = useMemo(() => {
    if (!cad) return null;
    const datos = tablaCadena(cad);
    const tabla: DatosGrafico = { columnas: datos.columnas, filas: datos.filas };
    return { lider: fraseCadena(cad, anio), cambio: fraseCambio(cad), tabla, conCambio: hayCambioCadena(cad) };
  }, [cad, anio]);
  // D153: la diferencia con la base, por año y por variable; `null` si a algún año le falta algo (entonces no se muestra la tarjeta).
  const cambios = useMemo(() => {
    const v = ref ? variacionAnual(r, ref, anios, aparte) : null;
    if (!ref || !v) return null;
    if (!v.hayCambio) return { hay: false as const };
    const a = aportesResultado(r, ref, i);
    const tablaA = a ? tablaAportesResultado(a) : null;
    return {
      hay: true as const,
      anual: { frase: fraseVariacion(v), variacion: v, tabla: { ...tablaVariacion(v) } as DatosGrafico },
      aportes: a && a.hayEfecto && tablaA
        ? { grafico: true as const, frase: fraseAportes(a, anio), nota: notaSinEfecto(a, anio), opcion: opcionAportes(a), combina: a.combinacion !== null, tabla: tablaA as DatosGrafico, filas: tablaA.filas.length }
        : { grafico: false as const, frase: a ? fraseAportes(a, anio) : TXV.aportes.sinDatos, nota: null },
    };
  }, [r, ref, anios, aparte, i, anio]);
  const sensibilidad = useMemo(() => (salud ? fraseSensibilidad(salud, r.anios) : null), [salud, r.anios]);
  const aria = TX.cadena.aria.replace("{anio}", String(anio));
  const ariaAportes = TXV.aportes.aria.replace("{anio}", String(anio));
  return (
    <section aria-label={QUANTUM_TEXTOS.pagina.pestanas.finanzas} aria-busy={cargando} className="min-w-0 space-y-4">
      {alcanceParcial ? <p className="text-sm text-[var(--portal-muted)]">{TX.alcance}</p> : null}
      {!salud || !ref || !sensibilidad ? <Aviso>{TX.sinSalud}</Aviso> : (
        <>
          <section aria-label={TXS.referencia.etiqueta} className={`${CARD} space-y-3`}>
            {salud.referencias.length > 1 ? (
              <div title={TXS.referencia.ayuda}>
                <span className={ETIQUETA_CAMPO}>{TXS.referencia.etiqueta}</span>
                <Segmentado opciones={salud.referencias.map((x) => ({ id: String(x.anio), label: String(x.anio) }))} valor={String(ref.anio)} onCambio={(id) => onReferencia(Number(id))} etiqueta={TXS.referencia.etiqueta} />
              </div>
            ) : null}
            <p className="text-sm leading-6 text-[var(--portal-fg)]">{sensibilidad.texto}{sensibilidad.aviso ? <> <strong className="font-semibold">{sensibilidad.aviso}</strong></> : null} <span className="text-[var(--portal-muted)]">{TX.referencia}</span></p>
            <QuantumLineaTiempo anios={anios} anio={anio} onAnio={onAnio} sinMarco />
          </section>
          {/* D155: primero las cifras completas (la salud de la UCN, la cascada y la tabla por facultad), después lo que cambia con el escenario. */}
          <QuantumSalud r={r} cargando={cargando} referencia={referencia} />
          {!cad || !vista ? <Aviso>{TX.sinCadena}</Aviso> : (
            <>
              <section aria-labelledby="quantum-cadena-t" className={`${CARD} space-y-3`}>
                <div>
                  <h3 id="quantum-cadena-t" className="text-base font-semibold text-[var(--portal-fg)]">{TX.cadena.titulo}</h3>
                  <p className="text-sm text-[var(--portal-muted)]">{TX.cadena.sub}</p>
                </div>
                <div className={`space-y-3 ${opacidadCarga(cargando)}`}>
                  <p className="text-sm leading-6 text-[var(--portal-fg)]">{vista.lider}</p>
                  {vista.cambio && (!cambios?.hay || !igualEnMillones(cad.margen.base, cad.margen.escenario)) ? <p className="text-sm leading-6 text-[var(--portal-fg)]">{vista.cambio}</p> : null}
                  <MarcoGrafico descripcion={aria} datos={vista.tabla}>
                    <GraficoCadena c={cad} aria={aria} />
                  </MarcoGrafico>
                  <p className="text-sm text-[var(--portal-muted)]">{vista.conCambio ? `${TX.cadena.pieCambio} ` : null}{TX.cadena.pie}</p>
                  <details className="rounded-md border border-[var(--boveda-linea)] px-3">
                    <summary className={SUMMARY}>{TX.cadena.pasosTitulo}</summary>
                    <dl className="space-y-2 pb-3 text-sm leading-6">
                      {cad.pasos.map((p) => (
                        <div key={p.id}>
                          <dt className="font-semibold text-[var(--portal-fg)]">{TX.cadena.pasos[p.id].nombre}</dt>
                          <dd className="text-[var(--portal-muted)]">{TX.cadena.pasos[p.id].explica}</dd>
                        </div>
                      ))}
                    </dl>
                  </details>
                </div>
              </section>
              {cambios ? (
                <section aria-labelledby="quantum-cambia-t" className={`${CARD} space-y-3`}>
                  <div>
                    <h3 id="quantum-cambia-t" className="text-base font-semibold text-[var(--portal-fg)]">{TXV.titulo}</h3>
                    <p className="text-sm text-[var(--portal-muted)]">{TXV.sub}</p>
                  </div>
                  {!cambios.hay ? <p className={`text-sm leading-6 text-[var(--portal-fg)] ${opacidadCarga(cargando)}`}>{TXV.sinCambio}</p> : (
                    // Two columns of equal height from `xl` (stacked below); each puts its chart at the bottom of its column.
                    <div className={`grid items-stretch gap-5 xl:grid-cols-2 ${opacidadCarga(cargando)}`}>
                      <div className="flex min-w-0 flex-col gap-3">
                        <h4 className="text-sm font-semibold text-[var(--portal-fg)]">{TXV.anual.titulo}</h4>
                        {cambios.anual.frase ? <p className="text-sm leading-6 text-[var(--portal-fg)]">{cambios.anual.frase}</p> : null}
                        <div className="mt-auto space-y-3">
                          <MarcoGrafico descripcion={TXV.anual.aria} datos={cambios.anual.tabla}>
                            <GraficoVariacion v={cambios.anual.variacion} anio={anio} aria={TXV.anual.aria} />
                          </MarcoGrafico>
                          <p className="text-sm text-[var(--portal-muted)]">{TXV.anual.pie}</p>
                        </div>
                      </div>
                      <div className="flex min-w-0 flex-col gap-3">
                        <h4 className="text-sm font-semibold text-[var(--portal-fg)]">{TXV.aportes.titulo}</h4>
                        <p className="text-sm leading-6 text-[var(--portal-fg)]">{cambios.aportes.frase}</p>
                        {cambios.aportes.grafico ? (
                          <div className="mt-auto space-y-3">
                            <MarcoGrafico descripcion={ariaAportes} datos={cambios.aportes.tabla}>
                              <GraficoAportes opcion={cambios.aportes.opcion} filas={cambios.aportes.filas} aria={ariaAportes} />
                            </MarcoGrafico>
                            <p className="text-sm text-[var(--portal-muted)]">{TXV.aportes.pie.replace("{anio}", String(anio)).replace("{ref}", String(ref.anio))}{cambios.aportes.combina ? TXV.aportes.pieCombinar : null}</p>
                          </div>
                        ) : null}
                        {cambios.aportes.nota ? <p className="text-sm text-[var(--portal-muted)]">{cambios.aportes.nota}</p> : null}
                      </div>
                    </div>
                  )}
                </section>
              ) : null}
              {facultades ? (
                <section aria-labelledby="quantum-facultades-t" className={`${CARD} space-y-3`}>
                  <div>
                    <h3 id="quantum-facultades-t" className="text-base font-semibold text-[var(--portal-fg)]">{TX.facultades.titulo}</h3>
                    <p className="text-sm text-[var(--portal-muted)]">{TX.facultades.sub.replace("{anio}", String(anio))}</p>
                  </div>
                  <div className={opacidadCarga(cargando)}>
                    <TablaFacultadesVista t={facultades} aparte={cad.aparte} anio={anio} onVerEnCampus={onVerEnCampus} />
                  </div>
                  <p className="text-sm text-[var(--portal-muted)]">{TX.facultades.nota}</p>
                </section>
              ) : null}
            </>
          )}
        </>
      )}
    </section>
  );
}

const FC = TX.facultades.columnas;
/** Primera columna que se queda a la vista al desplazar la tabla en una pantalla angosta. */
const PRIMERA = "sticky left-0 z-10 bg-[var(--portal-panel-strong)]";
/** Con la medida en dos columnas (base y escenario), la primera de cada grupo lleva una línea que lo separa del anterior. */
const GRUPO = "border-l border-[var(--boveda-linea)]";

/**
 * La tabla por facultad. Con cambios, ingreso, costo y margen llevan dos columnas (base y escenario, bajo un encabezado de grupo), después el cambio del margen y el botón
 * de «Campus»; sin ningún cambio, una sola columna por medida (la base y el escenario son iguales) y sin la del cambio.
 */
function TablaFacultadesVista({ t, aparte, anio, onVerEnCampus }: { t: TablaFacultades; aparte: boolean; anio: number; onVerEnCampus: (facultad: string) => void }) {
  const doble = hayCambioFacultades(t);
  const medidas = [
    { id: "ingreso" as const, titulo: FC.ingreso },
    { id: "costo" as const, titulo: aparte ? FC.costoSin : FC.costo },
    { id: "margen" as const, titulo: aparte ? FC.margenSin : FC.margen },
  ];
  const valor = (l: Lado | null, lado: "base" | "escenario"): string => (l === null ? TX.facultades.sinDato : enMillones(l[lado]));
  const celdas = (l: Lado | null, clave: string) => (doble
    ? [<td key={`${clave}b`} className={`${TD} ${NUM} ${GRUPO}`}>{valor(l, "base")}</td>, <td key={`${clave}e`} className={`${TD} ${NUM}`}>{valor(l, "escenario")}</td>]
    : [<td key={clave} className={`${TD} ${NUM}`}>{valor(l, "escenario")}</td>]);
  return (
    <TablaScroll etiqueta={TX.facultades.aria.replace("{anio}", String(anio))}>
      <table className={`w-full border-collapse ${doble ? "min-w-[54rem]" : "min-w-[40rem]"}`}>
        {doble ? <colgroup><col /><col span={2} /><col span={2} /><col span={2} /><col /><col /></colgroup> : null}
        <thead>
          <tr>
            <th scope="col" rowSpan={doble ? 2 : 1} className={`${TH} ${PRIMERA} min-w-40`}>{FC.facultad}</th>
            {medidas.map((m) => doble
              ? <th key={m.id} scope="colgroup" colSpan={2} className={`${TH} ${GRUPO} text-center`}>{m.titulo}</th>
              : <th key={m.id} scope="col" className={`${TH} text-right`}>{m.titulo}</th>)}
            {doble ? <th scope="col" rowSpan={2} className={`${TH} ${GRUPO} text-right`}><span className="inline-block max-w-24 whitespace-normal">{FC.cambio}</span></th> : null}
            <th scope="col" rowSpan={doble ? 2 : 1} className={TH}>{FC.campus}</th>
          </tr>
          {doble ? (
            <tr>
              {medidas.flatMap((m) => [
                <th key={`${m.id}b`} scope="col" className={`${TH} ${GRUPO} text-right`}>{FC.base}</th>,
                <th key={`${m.id}e`} scope="col" className={`${TH} text-right`}>{FC.escenario}</th>,
              ])}
            </tr>
          ) : null}
        </thead>
        <tbody>
          {t.filas.map((f) => (
            <tr key={f.facultad} className={FILA}>
              <th scope="row" className={`${TD} ${PRIMERA} text-left font-medium`}>{f.facultad}</th>
              {medidas.flatMap((m) => celdas(f[m.id], m.id))}
              {doble ? <td className={`${TD} ${NUM} ${GRUPO}`}>{f.cambio === null ? TX.facultades.sinDato : diferenciaMillones(0, f.cambio)}</td> : null}
              <td className={TD}>
                {f.enCampus ? (
                  <button type="button" className={`${BOTON} min-h-11 whitespace-nowrap`} aria-label={TX.facultades.verEnCampusAria.replace("{facultad}", f.facultad)} onClick={() => onVerEnCampus(f.facultad)}>{TX.facultades.verEnCampus}</button>
                ) : null}
              </td>
            </tr>
          ))}
        </tbody>
        <tfoot>
          <tr className={`${FILA} font-semibold`}>
            <th scope="row" className={`${TD} ${PRIMERA} text-left font-semibold`}>{TX.facultades.total}</th>
            {medidas.flatMap((m) => celdas(t.total?.[m.id] ?? null, `t${m.id}`))}
            {doble ? <td className={`${TD} ${NUM} ${GRUPO}`}>{t.total ? diferenciaMillones(0, t.total.cambio) : TX.facultades.sinDato}</td> : null}
            <td className={TD} />
          </tr>
        </tfoot>
      </table>
    </TablaScroll>
  );
}
