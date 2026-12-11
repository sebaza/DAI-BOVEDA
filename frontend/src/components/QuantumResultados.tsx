"use client";

// Resultados de DAI Quantum, por piezas para el tablero: gráfico de matrícula con su rango, impacto frente a la base y, para el año de la línea de tiempo,
// Sankey y matriz de cohortes. Presentacional: cada gráfico lleva `ariaLabel` y su tabla de datos; los avisos repetidos por carrera van agrupados.
import { useMemo, useState } from "react";
import { QuantumNotaCorta } from "./QuantumNotaCorta";

import { formatoCifra, formatoDiferencia, textoAviso, type BaseQuantum, type MedidaCohorte, type ResultadoEjecucion } from "../lib/quantum";
import { opcionCohortes, opcionMatricula, opcionSankey, NODOS_SANKEY } from "../lib/quantumGraficos";
import { QUANTUM_TEXTOS } from "../lib/quantumTextos";
import { etiquetaAnio, filasTablaMatricula, rangoFirmado, repartirAvisos, textoAcumulado, textoInterrupcion } from "../lib/quantumVista";
import { PALETA } from "../lib/paleta";
import { EChartsChart } from "./EChartsChart";
import { CARD, MarcoGrafico, Metrica, Segmentado, Titulo, type DatosGrafico } from "./NeuralUI";

const TX = QUANTUM_TEXTOS.resultados;
const TF = QUANTUM_TEXTOS.flujos;
/** Alto común de los gráficos de la segunda fila del tablero (matrícula e ingreso por año): misma altura lado a lado. */
export const ALTO_GRAFICO = 300;
/** Rampa de opacidad al recalcular (sin salto); se detiene con movimiento reducido. */
export const opacidadCarga = (cargando: boolean): string => `${cargando ? "opacity-50" : "opacity-100"} transition-opacity duration-200 motion-reduce:transition-none`;

/** Matrícula activa por año: histórico, base, escenario y rango de 5 a 95 %. */
export function QuantumMatricula({ base, r, cargando }: { base: BaseQuantum; r: ResultadoEjecucion; cargando: boolean }) {
  const opcion = useMemo(() => opcionMatricula(base.historico, r.base, r.escenario, r.anios, base.oficial), [base.historico, base.oficial, r]);
  const tabla: DatosGrafico = useMemo(() => ({
    columnas: [TX.columnas.anio, TX.columnas.historico, TX.columnas.oficial, TX.columnas.base, TX.columnas.escenario, TX.columnas.rango, TX.columnas.diferencia],
    filas: filasTablaMatricula(base.historico, r, base.oficial),
  }), [base.historico, base.oficial, r]);
  const interrupcion = textoInterrupcion(base.interrupcion_pct);
  return (
    <section className={`${CARD} h-full min-w-0 space-y-3 ${opacidadCarga(cargando)}`} aria-label={TX.graficoTitulo} aria-busy={cargando}>
      {/* The chart legend already draws each line type; only the official figure needs a word. */}
      <Titulo sub={base.oficial.length > 0 ? <QuantumNotaCorta texto={TX.oficialCorta} detalle={TX.oficialNota} /> : undefined}>{TX.graficoTitulo}</Titulo>
      <MarcoGrafico descripcion={TX.graficoAria} datos={tabla}>
        <EChartsChart option={opcion} height={ALTO_GRAFICO} ariaLabel={TX.graficoAria} />
      </MarcoGrafico>
      {interrupcion ? <p className="text-sm leading-6 text-[var(--portal-muted)]">{interrupcion}</p> : null}
    </section>
  );
}

/** «Impacto frente a la base»: la diferencia acumulada de matrícula, ingresos, egresos y titulados y los avisos generales de estas cifras. */
export function QuantumImpacto({ r, cargando, avisos }: { r: ResultadoEjecucion; cargando: boolean; avisos: ReturnType<typeof repartirAvisos> }) {
  const ultimo = r.anios.length - 1;
  const dif = r.diferencia.matricula_activa[ultimo];
  const acumulado = textoAcumulado(r.anios);
  const cifra = (n: number | undefined) => (n === undefined ? "—" : formatoDiferencia(n, null));
  return (
    <div className={`space-y-3 ${opacidadCarga(cargando)}`} aria-busy={cargando}>
      <Titulo>{TX.impacto}</Titulo>
      <div className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
        <Metrica etiqueta={TX.matricula.replace("{anio}", String(r.anios[ultimo]))} valor={formatoDiferencia(dif.esperado, r.diferencia_pct[ultimo])} detalle={`${rangoFirmado(dif.p5, dif.p95)} · ${TX.rango}`} />
        <Metrica etiqueta={TX.ingresos} valor={cifra(r.acumulado.ingresos)} detalle={acumulado} />
        <Metrica etiqueta={TX.egresos} valor={cifra(r.acumulado.egresos)} detalle={acumulado} />
        <Metrica etiqueta={TX.titulados} valor={avisos.titulacionNoMedible ? "—" : cifra(r.acumulado.titulados)}
          detalle={avisos.titulacionNoMedible ? textoAviso("titulacion_no_medible") : acumulado} />
      </div>
    </div>
  );
}

/** Sankey de los flujos del año elegido. */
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
  const titulo = TF.titulo.replace("{anio}", etiquetaAnio(anio, r.periodos_por_anio[r.anios.indexOf(anio)]));
  return (
    <section className={`min-w-0 space-y-3 ${opacidadCarga(cargando)}`} aria-label={titulo} aria-busy={cargando}>
      <Titulo>{titulo}</Titulo>
      {sankey ? (
        <MarcoGrafico descripcion={TF.sankeyAria.replace("{anio}", String(anio))} datos={sankey.tabla}>
          <EChartsChart option={sankey.opcion} height={360} ariaLabel={TF.sankeyAria.replace("{anio}", String(anio))} />
        </MarcoGrafico>
      ) : <p className="text-sm text-[var(--portal-muted)]">{TF.sinFlujos}</p>}
    </section>
  );
}

/** Matriz de cohortes con el año de la línea de tiempo resaltado. */
export function QuantumCohortes({ r, anio, cargando }: { r: ResultadoEjecucion; anio: number; cargando: boolean }) {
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
  return (
    <section className={`min-w-0 space-y-3 ${opacidadCarga(cargando)}`} aria-label={TF.cohortesTitulo} aria-busy={cargando}>
      <Titulo sub={TF.cohortesNota.replace("{anio}", String(anio))}>{TF.cohortesTitulo}</Titulo>
      <Segmentado etiqueta={TF.cohortesMedida} valor={medidaVista} onCambio={setMedida} opciones={medidas.map((m) => ({ id: m, label: TF.cohortesMedidas[m] }))} />
      {r.cohortes.length === 0 ? <p className="text-sm text-[var(--portal-muted)]">{TF.sinCohortes}</p> : (
        <MarcoGrafico descripcion={ariaCohortes} datos={cohortes.tabla}>
          <EChartsChart option={cohortes.opcion} height={cohortes.alto} ariaLabel={ariaCohortes} />
        </MarcoGrafico>
      )}
    </section>
  );
}
