"use client";

// Resultados de DAI Quantum, por piezas para el tablero: gráfico de matrícula con su rango, impacto frente a la base y, para el año de la línea de tiempo,
// Sankey y matriz de cohortes. Presentacional: cada gráfico lleva `ariaLabel` y su tabla de datos; los avisos repetidos por carrera van agrupados.
import { useCallback, useMemo, useState } from "react";
import { QuantumNotaCorta } from "./QuantumNotaCorta";

import { formatoCifra, formatoDiferencia, textoAviso, type Alcance, type BaseQuantum, type MedidaCohorte, type ResultadoEjecucion } from "../lib/quantum";
import { altoSankey, opcionCohortes, opcionMatricula, opcionSankey } from "../lib/quantumGraficos";
import { fraseFlujos, fraseMatricula, lecturaCohortes, notaBandaAngosta, tituloCohortes } from "../lib/quantumLectura";
import { QUANTUM_TEXTOS } from "../lib/quantumTextos";
import { columnasTablaMatricula, etiquetaAnio, filasTablaFlujo, filasTablaMatricula, oficialIncompleto, rangoFirmado, repartirAvisos, textoAcumulado, textoBaseSignifica, textoInterrupcion, textoPasanEnElAnio, textoReferenciaCrecimiento } from "../lib/quantumVista";
import { PALETA } from "../lib/paleta";
import { QuantumGraficoAncho } from "./QuantumGraficoAncho";
import { CARD, MarcoGrafico, Metrica, Segmentado, Titulo, type DatosGrafico } from "./NeuralUI";

const TX = QUANTUM_TEXTOS.resultados;
const TF = QUANTUM_TEXTOS.flujos;
/** Alto del área de dibujo de los dos gráficos del tablero (matrícula e ingreso por pagador), el mismo para que queden iguales lado a lado (la leyenda y el eje van aparte): crece el gráfico, no se achica el área, cuando la leyenda ocupa más filas. */
export const ALTO_PLOT_TABLERO = 230;
/** Dos gráficos lado a lado desde `xl`, con la misma altura para que sus ejes queden alineados. Con una tabla «Ver los datos» abierta cada uno toma su propia altura: si no, el de al lado se estira y deja un hueco vacío. */
export const PAR_GRAFICOS = "grid items-stretch xl:grid-cols-2 xl:has-[details[open]]:items-start";
/** Rampa de opacidad al recalcular (sin salto); se detiene con movimiento reducido. */
export const opacidadCarga = (cargando: boolean): string => `${cargando ? "opacity-50" : "opacity-100"} transition-opacity duration-200 motion-reduce:transition-none`;

/** Matrícula activa por año: histórico, base (ingresos constantes), referencia con crecimiento de ingresos, escenario y rango de 5 a 95 %. Las notas de lectura van aparte (`QuantumNotasGraficos`). */
export function QuantumMatricula({ base, r, cargando, alcance }: { base: BaseQuantum; r: ResultadoEjecucion; cargando: boolean; alcance?: Alcance }) {
  const construir = useCallback((ancho: number) => opcionMatricula(base.historico, r.base, r.escenario, r.anios, base.oficial, r.referencia_crecimiento ?? null, ancho), [base.historico, base.oficial, r]);
  const lectura = useMemo(() => fraseMatricula(r), [r]);
  const tabla: DatosGrafico = useMemo(() => ({
    columnas: columnasTablaMatricula(r),
    filas: filasTablaMatricula(base.historico, r, base.oficial),
  }), [base.historico, base.oficial, r]);
  const parcial = oficialIncompleto(base.oficial, alcance, base.catalogo.length);
  return (
    <section className={`${CARD} flex h-full min-w-0 flex-col ${opacidadCarga(cargando)}`} aria-label={TX.graficoTitulo} aria-busy={cargando}>
      <div className="space-y-3">
        {/* The chart legend already draws each line type; only the official figure needs a word. */}
        <Titulo sub={base.oficial.length > 0 ? <QuantumNotaCorta texto={parcial ? TX.oficialParcialCorta : TX.oficialCorta} detalle={parcial ? TX.oficialParcialNota : TX.oficialNota} nombre={TX.oficialNombre} /> : undefined}>{TX.graficoTitulo}</Titulo>
        <div className="space-y-1">
          <p className="text-sm leading-6 text-[var(--portal-fg)]">{lectura.principal}</p>
          {lectura.rango ? <p className="text-sm leading-6 text-[var(--portal-muted)]">{lectura.rango}</p> : null}
        </div>
      </div>
      {/* `mt-auto`: with the income card beside it, both x axes end at the bottom of the card, however tall each text above is. */}
      <div className="mt-auto pt-3">
        <MarcoGrafico descripcion={TX.graficoAria} datos={tabla}>
          <QuantumGraficoAncho construir={construir} plot={ALTO_PLOT_TABLERO} ariaLabel={TX.graficoAria} />
        </MarcoGrafico>
      </div>
    </section>
  );
}

/**
 * Notas de lectura de los dos gráficos del tablero (matrícula e ingreso por pagador), a todo el ancho bajo ambos: qué es la base, siempre a la vista, y en «Cómo leer estos
 * gráficos» la referencia con más matrícula nueva, el angostamiento del rango y la interrupción de estudios, las que existan.
 */
export function QuantumNotasGraficos({ r, base }: { r: ResultadoEjecucion; base: BaseQuantum }) {
  const bandaAngosta = useMemo(() => notaBandaAngosta(r.escenario.matricula_activa, r.anios), [r]);
  const notas = [textoReferenciaCrecimiento(r), bandaAngosta, textoInterrupcion(base.interrupcion_pct)].filter((t): t is string => !!t);
  return (
    <section aria-label={TX.notas.etiqueta} className="min-w-0 space-y-2">
      <p className="text-sm leading-6 text-[var(--portal-muted)]">{textoBaseSignifica(r.anios)}</p>
      {notas.length > 0 ? (
        <details className="rounded-md border border-[var(--boveda-linea)] px-3">
          <summary className="min-h-11 cursor-pointer py-2 text-sm font-semibold text-[var(--portal-fg)] focus-visible:outline focus-visible:outline-2 focus-visible:outline-[var(--ucn-azul-claro)]">{TX.notas.titulo}</summary>
          <div className="space-y-2 pb-3">
            {notas.map((t) => <p key={t} className="text-sm leading-6 text-[var(--portal-muted)]">{t}</p>)}
          </div>
        </details>
      ) : null}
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
export function QuantumFlujos({ r, anio, cargando, alcance }: { r: ResultadoEjecucion; anio: number; cargando: boolean; alcance?: Alcance }) {
  const flujo = r.flujos.find((f) => f.anio === anio) ?? null;
  const sankey = useMemo(() => {
    if (!flujo) return null;
    const filas = filasTablaFlujo(flujo, r.escenario.matricula_activa[r.anios.indexOf(anio)]?.esperado ?? null);
    return { tabla: { columnas: [TF.columnas.flujo, TF.columnas.personas], filas } satisfies DatosGrafico };
  }, [flujo, r, anio]);
  const construir = useCallback((ancho: number) => opcionSankey(flujo!, ancho), [flujo]);
  const lectura = fraseFlujos(r, anio, alcance);
  const pasan = textoPasanEnElAnio(r, anio, alcance);
  const titulo = TF.titulo.replace("{anio}", etiquetaAnio(anio, r.periodos_por_anio[r.anios.indexOf(anio)]));
  return (
    <section className={`min-w-0 space-y-3 ${opacidadCarga(cargando)}`} aria-label={titulo} aria-busy={cargando}>
      <Titulo>{titulo}</Titulo>
      {lectura ? <p className="text-sm leading-6 text-[var(--portal-fg)]">{lectura}</p> : null}
      {sankey ? (
        <MarcoGrafico descripcion={TF.sankeyAria.replace("{anio}", String(anio))} datos={sankey.tabla}>
          <QuantumGraficoAncho construir={construir} alto={(_, ancho) => altoSankey(ancho)} ariaLabel={TF.sankeyAria.replace("{anio}", String(anio))} />
        </MarcoGrafico>
      ) : <p className="text-sm text-[var(--portal-muted)]">{TF.sinFlujos}</p>}
      {pasan ? <p className="text-sm leading-6 text-[var(--portal-muted)]">{pasan}</p> : null}
    </section>
  );
}

/** Matriz de cohortes con el año de la línea de tiempo resaltado. */
export function QuantumCohortes({ r, anio, cargando }: { r: ResultadoEjecucion; anio: number; cargando: boolean }) {
  const [medida, setMedida] = useState<MedidaCohorte>("activos");
  const medidaVista: MedidaCohorte = medida === "titulados" && !r.titulacion_medible ? "activos" : medida;
  const medidas: MedidaCohorte[] = r.titulacion_medible ? ["activos", "egresos", "titulados"] : ["activos", "egresos"];
  const construir = useCallback((ancho: number) => {
    const opc = opcionCohortes(r.cohortes, r.anios, medidaVista, ancho) as Record<string, unknown> & { xAxis: Record<string, unknown> };
    return { ...opc, xAxis: { ...opc.xAxis, axisLabel: { color: PALETA.muted, formatter: (v: string) => (v === String(anio) ? `{sel|${v}}` : v), rich: { sel: { color: PALETA.fg, fontWeight: 700, fontSize: 13 } } } } };
  }, [r, anio, medidaVista]);
  const lectura = useMemo(() => lecturaCohortes(r.cohortes, r.anios, medidaVista), [r, medidaVista]);
  const cohortes = useMemo(() => {
    const tabla: DatosGrafico = {
      columnas: [TF.cohortesColumna, ...r.anios.map((a, i) => etiquetaAnio(a, r.periodos_por_anio[i]))],
      filas: r.cohortes.map((f) => [String(f.cohorte), ...(f[medidaVista] ?? f.activos.map(() => null)).map((v) => (v === null ? TF.sinDato : formatoCifra(v)))]),
    };
    return { tabla, plot: Math.max(200, r.cohortes.length * 26 + 24) };
  }, [r, medidaVista]);
  const ariaCohortes = TF.cohortesAria.replace("{medida}", TF.cohortesAriaMedida[medidaVista]);
  return (
    <section className={`min-w-0 space-y-3 ${opacidadCarga(cargando)}`} aria-label={tituloCohortes(medidaVista)} aria-busy={cargando}>
      <Titulo>{tituloCohortes(medidaVista)}</Titulo>
      <Segmentado etiqueta={TF.cohortesMedida} valor={medidaVista} onCambio={setMedida} opciones={medidas.map((m) => ({ id: m, label: TF.cohortesMedidas[m] }))} />
      {r.cohortes.length === 0 ? <p className="text-sm text-[var(--portal-muted)]">{TF.sinCohortes}</p> : (
        <>
          <p className="text-sm leading-6 text-[var(--portal-fg)]">{lectura.como}{lectura.ejemplo ? ` ${lectura.ejemplo}` : ""}</p>
          <p className="text-sm leading-6 text-[var(--portal-muted)]">{QUANTUM_TEXTOS.lectura.cohortes.nota}</p>
          <MarcoGrafico descripcion={ariaCohortes} datos={cohortes.tabla}>
            <QuantumGraficoAncho construir={construir} plot={cohortes.plot} ariaLabel={ariaCohortes} />
          </MarcoGrafico>
        </>
      )}
    </section>
  );
}
