"use client";

// Resultados de DAI Quantum: gráfico de matrícula con su rango, impacto frente a la base y, para el año de la línea de tiempo, Sankey y matriz de
// cohortes. Presentacional: cada gráfico lleva `ariaLabel` y su tabla de datos; cada aviso va junto a la cifra que califica.
import { useEffect, useMemo, useRef, useState } from "react";

import { formatoCifra, formatoDiferencia, textoAviso, type BaseQuantum, type MedidaCohorte, type ResultadoEjecucion } from "../lib/quantum";
import { opcionCohortes, opcionMatricula, opcionSankey, NODOS_SANKEY } from "../lib/quantumGraficos";
import { QUANTUM_TEXTOS } from "../lib/quantumTextos";
import { etiquetaAnio, filasTablaMatricula, rangoFirmado, repartirAvisos, textoAcumulado, textoInterrupcion } from "../lib/quantumVista";
import { PALETA } from "../lib/paleta";
import { cambioDeResultado } from "../lib/movimiento";
import { useMovimiento } from "../lib/useMovimiento";
import { EChartsChart } from "./EChartsChart";
import { Aviso, CARD, MarcoGrafico, Metrica, Segmentado, Titulo, type DatosGrafico } from "./NeuralUI";

const TX = QUANTUM_TEXTOS.resultados;
const TF = QUANTUM_TEXTOS.flujos;
/** Rampa de opacidad al recalcular (sin salto); se detiene con movimiento reducido. */
const opacidadCarga = (cargando: boolean): string => `${cargando ? "opacity-50" : "opacity-100"} transition-opacity duration-200 motion-reduce:transition-none`;

export function QuantumResultados({ base, r, cargando }: { base: BaseQuantum; r: ResultadoEjecucion; cargando: boolean }) {
  const opcion = useMemo(() => opcionMatricula(base.historico, r.base, r.escenario, r.anios, base.oficial), [base.historico, base.oficial, r]);
  const tabla: DatosGrafico = useMemo(() => ({
    columnas: [TX.columnas.anio, TX.columnas.historico, TX.columnas.oficial, TX.columnas.base, TX.columnas.escenario, TX.columnas.rango, TX.columnas.diferencia],
    filas: filasTablaMatricula(base.historico, r, base.oficial),
  }), [base.historico, base.oficial, r]);
  const interrupcion = textoInterrupcion(base.interrupcion_pct);
  const avisos = repartirAvisos(r);
  const ultimo = r.anios.length - 1;
  const dif = r.diferencia.matricula_activa[ultimo];
  const acumulado = textoAcumulado(r.anios);
  const cifra = (n: number | undefined) => (n === undefined ? "—" : formatoDiferencia(n, null));
  // Destello del fondo de las métricas solo cuando llega un resultado nuevo (no en cada cambio de `cargando`); el texto no se anima.
  const m = useMovimiento<HTMLDivElement>();
  const anterior = useRef(r);
  useEffect(() => {
    if (cambioDeResultado(anterior.current, r)) for (const el of Array.from(m.raiz.current?.children ?? [])) m.destello(el as HTMLElement);
    anterior.current = r;
  }, [r, m]);
  return (
    <div className="min-w-0 space-y-5" aria-busy={cargando}>
      {cargando ? <p role="status" className="text-sm font-medium text-[var(--ucn-azul-claro)]">{QUANTUM_TEXTOS.pagina.calculando} {QUANTUM_TEXTOS.pagina.desactualizado}</p> : null}
      <div className={`${CARD} space-y-3 ${opacidadCarga(cargando)}`}>
        <Titulo sub={base.oficial.length > 0 ? `${TX.leyenda} ${TX.oficialNota}` : TX.leyenda}>{TX.graficoTitulo}</Titulo>
        <MarcoGrafico descripcion={TX.graficoAria} datos={tabla}>
          <EChartsChart option={opcion} height={380} ariaLabel={TX.graficoAria} />
        </MarcoGrafico>
        {interrupcion ? <p className="text-sm leading-6 text-[var(--portal-muted)]">{interrupcion}</p> : null}
      </div>
      <div className={`${CARD} space-y-3 ${opacidadCarga(cargando)}`}>
        <Titulo>{TX.impacto}</Titulo>
        <div ref={m.raiz} className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
          <Metrica etiqueta={TX.matricula.replace("{anio}", String(r.anios[ultimo]))} valor={formatoDiferencia(dif.esperado, r.diferencia_pct[ultimo])} detalle={`${rangoFirmado(dif.p5, dif.p95)} · ${TX.rango}`} />
          <Metrica etiqueta={TX.ingresos} valor={cifra(r.acumulado.ingresos)} detalle={acumulado} />
          <Metrica etiqueta={TX.egresos} valor={cifra(r.acumulado.egresos)} detalle={acumulado} />
          <Metrica etiqueta={TX.titulados} valor={avisos.titulacionNoMedible ? "—" : cifra(r.acumulado.titulados)}
            detalle={avisos.titulacionNoMedible ? textoAviso("titulacion_no_medible") : acumulado} />
        </div>
        {avisos.generales.length > 0 ? (
          <Aviso titulo={TX.avisos} tono="tierra">
            <ul className="list-disc space-y-1 pl-5">{avisos.generales.map((a) => <li key={a}>{textoAviso(a)}</li>)}</ul>
          </Aviso>
        ) : null}
      </div>
    </div>
  );
}

/** Sankey de los flujos del año elegido y matriz de cohortes con ese año resaltado. */
export function QuantumFlujos({ r, anio, cargando }: { r: ResultadoEjecucion; anio: number; cargando: boolean }) {
  const flujo = r.flujos.find((f) => f.anio === anio) ?? null;
  const sankey = useMemo(() => {
    if (!flujo) return null;
    const opcion = opcionSankey(flujo);
    const nombre = (k: keyof typeof NODOS_SANKEY) => NODOS_SANKEY[k];
    const filas: (string | number)[][] = [
      [nombre("previo"), formatoCifra(flujo.previo)], [nombre("ingresos"), formatoCifra(flujo.ingresos)],
      [nombre("traslados"), formatoCifra(flujo.traslados_entrantes)], [nombre("egresos"), formatoCifra(flujo.egresos)],
      [nombre("cambio_programa"), formatoCifra(flujo.cambio_programa)], [nombre("eliminacion"), formatoCifra(flujo.eliminacion)],
      [nombre("dejo_ucn"), formatoCifra(flujo.dejo_ucn)], [nombre("siguen"), formatoCifra(flujo.siguen)],
    ];
    return { opcion, tabla: { columnas: [TF.columnas.flujo, TF.columnas.personas], filas } satisfies DatosGrafico };
  }, [flujo]);
  const [medida, setMedida] = useState<MedidaCohorte>("activos");
  const medidaVista: MedidaCohorte = medida === "titulados" && !r.titulacion_medible ? "activos" : medida;
  const medidas: MedidaCohorte[] = r.titulacion_medible ? ["activos", "egresos", "titulados"] : ["activos", "egresos"];
  const cohortes = useMemo(() => {
    const opc = opcionCohortes(r.cohortes, r.anios, medidaVista) as Record<string, unknown> & { xAxis: Record<string, unknown> };
    const marcado = { ...opc, xAxis: { ...opc.xAxis, axisLabel: { color: PALETA.muted, formatter: (v: string) => (v === String(anio) ? `{sel|${v}}` : v), rich: { sel: { color: PALETA.fg, fontWeight: 700, fontSize: 13 } } } } };
    const tabla: DatosGrafico = {
      columnas: [TF.cohortesColumna, ...r.anios.map((a, i) => etiquetaAnio(a, r.periodos_por_anio[i]))],
      filas: r.cohortes.map((f) => [String(f.cohorte), ...(f[medidaVista] ?? f.activos.map(() => null)).map((v) => (v === null ? TF.sinDato : formatoCifra(v)))]),
    };
    return { opcion: marcado, tabla, alto: Math.max(260, r.cohortes.length * 26 + 100) };
  }, [r, anio, medidaVista]);
  const ariaCohortes = TF.cohortesAria.replace("{medida}", TF.cohortesAriaMedida[medidaVista]);
  const titulo = TF.titulo.replace("{anio}", etiquetaAnio(anio, r.periodos_por_anio[r.anios.indexOf(anio)]));
  return (
    <div className={`grid min-w-0 gap-5 lg:grid-cols-2 ${opacidadCarga(cargando)}`} aria-busy={cargando}>
      <section className={`${CARD} min-w-0 space-y-3`} aria-label={titulo}>
        <Titulo>{titulo}</Titulo>
        {sankey ? (
          <>
            <MarcoGrafico descripcion={TF.sankeyAria.replace("{anio}", String(anio))} datos={sankey.tabla}>
              <EChartsChart option={sankey.opcion} height={360} ariaLabel={TF.sankeyAria.replace("{anio}", String(anio))} />
            </MarcoGrafico>
          </>
        ) : <p className="text-sm text-[var(--portal-muted)]">{TF.sinFlujos}</p>}
      </section>
      <section className={`${CARD} min-w-0 space-y-3`} aria-label={TF.cohortesTitulo}>
        <Titulo sub={TF.cohortesNota.replace("{anio}", String(anio))}>{TF.cohortesTitulo}</Titulo>
        <Segmentado etiqueta={TF.cohortesMedida} valor={medidaVista} onCambio={setMedida} opciones={medidas.map((m) => ({ id: m, label: TF.cohortesMedidas[m] }))} />
        {r.cohortes.length === 0 ? <p className="text-sm text-[var(--portal-muted)]">{TF.sinCohortes}</p> : (
          <MarcoGrafico descripcion={ariaCohortes} datos={cohortes.tabla}>
            <EChartsChart option={cohortes.opcion} height={cohortes.alto} ariaLabel={ariaCohortes} />
          </MarcoGrafico>
        )}
      </section>
    </div>
  );
}
