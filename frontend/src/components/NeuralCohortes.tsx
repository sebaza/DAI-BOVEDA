"use client";

// Pestaña Cohortes: resultados por generación de ingreso de un programa y la curva de créditos o promedio por semestre.
import { useContext, useEffect, useMemo, useState } from "react";

import { neuralApi, type CohorteResultado, type CohortesPrograma, type EstadisticaComparacion, type FacultadFiltro, type ProgramaResumen } from "../lib/neural";
import { opcionBanda, type PuntoBanda } from "../lib/neuralGraficos";
import { filtrarProgramas } from "../lib/neuralBusqueda";
import { generacionPorDefecto } from "../lib/neuralCohortes";
import { agruparPorAnio, hayEnCurso, opcionResultadosGeneracion } from "../lib/neuralGraficosCohortes";
import { COHORTES_TEXTOS as TX, GENERACION_TEXTOS as GT, llenar } from "../lib/neuralLenguaSimple";
import { EChartsChart } from "./EChartsChart";
import { NeuralPerspectivaGeneracion } from "./NeuralPerspectivaGeneracion";
import { NeuralResumenGeneracion, TODAS, listaGeneraciones, periodoDeCurva } from "./NeuralResumenGeneracion";
import { NeuralSelectorPoblacion, UCN, resolverFiltro, type SeleccionPoblacion } from "./NeuralSelectorPoblacion";
import {
  BOTON, CARD, Carga, CorteDatosContext, ErrorCarga, Esqueleto, FILA, Insignia, LeyendaPocosCasos, MarcoGrafico, Notas, POCOS_CASOS, PocosCasos, SELECT, TD, TH, TablaScroll, Titulo, Vacio,
  entero, num, pct, useAncho, useCarga, type DatosGrafico, type EstadoCarga,
} from "./NeuralUI";

const ID_LISTA = "neural-coh-lista";

/**
 * Los programas de la pestaña agrupados por facultad. `/neural/programas` no trae la facultad: se toma de la lista de facultades que
 * ya conoce «Histórico» (mismo código de programa). Los programas que ahí no figuran quedan en un grupo aparte.
 */
function jerarquiaDeCohortes(lista: readonly ProgramaResumen[], base: readonly FacultadFiltro[]): FacultadFiltro[] {
  const facultadDe = new Map<string, string>();
  for (const f of base) for (const p of f.programas) facultadDe.set(p.codigo, f.facultad);
  const grupos = new Map<string, { codigo: string; nombre: string }[]>();
  for (const p of lista) {
    const fac = facultadDe.get(p.cod_programa) ?? TX.otrosProgramas;
    grupos.set(fac, [...(grupos.get(fac) ?? []), { codigo: p.cod_programa, nombre: p.nombre_programa ?? p.cod_programa }]);
  }
  const orden = [...base.map((f) => f.facultad), TX.otrosProgramas].filter((f) => f !== UCN && grupos.has(f));
  return [
    { facultad: UCN, programas: [] },
    ...orden.map((f) => ({ facultad: f, programas: (grupos.get(f) ?? []).sort((x, y) => x.nombre.localeCompare(y.nombre, "es")) })),
  ];
}

/** `seleccion` es la del panel: elegir aquí también la cambia en «Histórico» y «Proyecciones» (si ahí figura el programa). */
export function NeuralCohortes({ seleccion, onSeleccion, onVerTraslados }: {
  seleccion: SeleccionPoblacion;
  onSeleccion: (s: SeleccionPoblacion) => void;
  onVerTraslados?: () => void;
}) {
  const programas = useCarga((s) => neuralApi.programas(s), []);
  const facultades = useCarga((s) => neuralApi.historico({ facultad: null, programa: null }, s), []);
  // Sin la lista de facultades (si falla) igual se puede elegir: los programas quedan en un solo grupo.
  const jerarquia = useMemo(
    () => (programas.fase === "ok" && facultades.fase !== "cargando"
      ? jerarquiaDeCohortes(programas.datos, facultades.fase === "ok" ? facultades.datos.jerarquia ?? [] : [])
      : null),
    [programas, facultades],
  );
  // «Otros programas» es solo un grupo de esta pestaña: nunca sale de aquí como facultad. Al escribir se guarda como Toda la UCN con
  // el programa; al leer, un programa de ese grupo con Toda la UCN se muestra de nuevo dentro del grupo.
  // Elegir el grupo en sí (sin programa) solo lo abre aquí, en `otrosAbierto`, para que su lista de programas se pueda recorrer.
  const [otrosAbierto, setOtrosAbierto] = useState(false);
  const sel = useMemo<SeleccionPoblacion>(() => {
    const otros = jerarquia?.find((f) => f.facultad === TX.otrosProgramas);
    if (seleccion.facultad !== UCN) return seleccion;
    if (seleccion.programa === null) return otrosAbierto && otros ? { ...seleccion, facultad: TX.otrosProgramas } : seleccion;
    return otros?.programas.some((p) => p.codigo === seleccion.programa) ? { ...seleccion, facultad: TX.otrosProgramas } : seleccion;
  }, [seleccion, jerarquia, otrosAbierto]);
  // Text typed while the programme list is on screen: it filters that list.
  const [texto, setTexto] = useState("");
  const escribir = (s: SeleccionPoblacion) => {
    if (s.programa !== null) setTexto("");
    if (s.facultad !== TX.otrosProgramas) { setOtrosAbierto(false); onSeleccion(s); return; }
    if (s.programa === null) { setOtrosAbierto(true); return; }
    onSeleccion({ ...s, facultad: UCN });
  };
  const r = resolverFiltro(sel, jerarquia);
  const cod = r.filtro.programa ?? "";
  const reportarCorte = useContext(CorteDatosContext);
  useEffect(() => {
    if (facultades.fase === "ok") reportarCorte(facultades.datos.generaciones?.corte);
  }, [facultades, reportarCorte]);
  // Programmes to pick from while none is chosen; a chosen faculty narrows the list.
  const grupos = (jerarquia ?? []).filter((f) => f.programas.length > 0);
  const delaFacultad = grupos.filter((f) => f.facultad === sel.facultad);
  const listados = delaFacultad.length > 0 ? delaFacultad : grupos;
  const elegir = (facultad: string, p: { codigo: string; nombre: string }) => {
    escribir({ facultad, programa: p.codigo, nombrePrograma: p.nombre });
    requestAnimationFrame(() => document.getElementById("neural-coh")?.scrollIntoView({ block: "start" }));
  };
  // The search looks in every faculty, even with one chosen.
  const filtro = filtrarProgramas(grupos, texto);
  const enLista = filtro ? filtro.grupos : listados;
  const coinciden = !filtro ? "" : filtro.total === 0 ? llenar(TX.sinCoincidencias, { texto: texto.trim() })
    : filtro.total === 1 ? TX.coincideUno : llenar(TX.coinciden, { n: String(filtro.total) });
  const busqueda = cod ? undefined : {
    texto, onTexto: setTexto, idLista: ID_LISTA,
    onEnter: () => { const f = enLista[0]; if (f?.programas[0]) elegir(f.facultad, f.programas[0]); },
  };
  return (
    <div id="neural-coh" className="scroll-mt-24 space-y-5">
      {programas.fase === "error" ? (
        <ErrorCarga mensaje={programas.mensaje} status={programas.status} onReintentar={programas.reintentar} />
      ) : jerarquia === null ? (
        <section className={CARD} aria-label="Elegir población"><Esqueleto filas={2} /></section>
      ) : (
        <NeuralSelectorPoblacion
          idPrefijo="neural-coh" jerarquia={jerarquia} seleccion={r.seleccion} onSeleccion={escribir}
          programaSinDatos={false} facultadSinDatos={false} busqueda={busqueda}
        >
          {r.facultadSinDatos ? (
            <p role="status" className="min-w-0 basis-full text-xs leading-5 text-[var(--portal-muted)]">{llenar(TX.sinDatosFacultad, { facultad: sel.facultad })}</p>
          ) : null}
          {r.programaSinDatos ? (
            <p role="status" className="min-w-0 basis-full text-xs leading-5 text-[var(--portal-muted)]">
              {llenar(TX.sinDatosPrograma, { programa: seleccion.nombrePrograma ?? seleccion.programa ?? "El programa elegido" })}
            </p>
          ) : null}
        </NeuralSelectorPoblacion>
      )}
      {cod ? (
        <Programa key={cod} cod={cod} onVerTraslados={onVerTraslados} />
      ) : jerarquia === null ? null : (
        <section className={CARD} aria-label={TX.elige}>
          <Titulo nivel={2} sub={filtro ? coinciden : delaFacultad.length > 0 ? llenar(TX.eligeDeFacultad, { facultad: sel.facultad }) : TX.eligeAyuda}>{TX.elige}</Titulo>
          <p role="status" aria-live="polite" className="sr-only">{coinciden}</p>
          {filtro && filtro.total === 0 ? (
            <button type="button" className={`${BOTON} min-h-11`} onClick={() => { setTexto(""); document.getElementById("neural-coh-buscar")?.focus(); }}>{TX.limpiar}</button>
          ) : null}
          <div id={ID_LISTA} className="space-y-4">
            {enLista.map((f) => (
              <div key={f.facultad}>
                <h3 className="mb-1.5 text-sm font-semibold leading-5 text-[var(--portal-muted)]">{f.facultad}</h3>
                <ul className="grid gap-1.5 sm:grid-cols-2 xl:grid-cols-3">
                  {f.programas.map((p) => (
                    <li key={p.codigo}>
                      <button
                        type="button"
                        onClick={() => elegir(f.facultad, p)}
                        className="h-full min-h-11 w-full rounded-md border border-[var(--boveda-linea)] px-3 py-2 text-left text-sm leading-5 text-[var(--portal-fg)] transition [overflow-wrap:anywhere] hover:bg-white/[0.04] focus-visible:outline focus-visible:outline-2 focus-visible:outline-[var(--ucn-azul-claro)]"
                      >
                        {p.nombre} <span className="text-xs text-[var(--portal-muted)]">({p.codigo})</span>
                      </button>
                    </li>
                  ))}
                </ul>
              </div>
            ))}
          </div>
        </section>
      )}
    </div>
  );
}

function Programa({ cod, onVerTraslados }: { cod: string; onVerTraslados?: () => void }) {
  const estado = useCarga((s) => neuralApi.cohortes(cod, s), [cod]);
  // El resumen por generación y la proyección se piden aparte: si una falla, las demás secciones siguen.
  const hist = useCarga((s) => neuralApi.historico({ facultad: null, programa: cod }, s), [cod]);
  const proy = useCarga((s) => neuralApi.proyeccion({ facultad: null, programa: cod }, s), [cod]);
  // Un solo selector de generación para la pestaña: sin elección explícita vale la más reciente que ya completó su primer año; «Todas» es el programa entero.
  const [elegida, setElegida] = useState<string | null>(null);
  const deLaCurva = estado.fase === "ok" ? estado.datos.semestres_por_cohorte.map((s) => s.cohorte) : [];
  const filasGen = hist.fase === "ok" ? hist.datos.generaciones?.filas : undefined;
  const opciones = useMemo(() => listaGeneraciones(filasGen, deLaCurva), [filasGen, deLaCurva.join("|")]); // eslint-disable-line react-hooks/exhaustive-deps
  const valor = elegida !== null && (elegida === TODAS || opciones.includes(elegida)) ? elegida : generacionPorDefecto(opciones, filasGen) ?? TODAS;
  const curva = valor === TODAS ? { periodo: null, varios: false } : periodoDeCurva(valor, deLaCurva);
  return (
    <div className="space-y-5">
      <NeuralResumenGeneracion hist={hist} proy={proy} opciones={opciones} valor={valor} onValor={setElegida} />
      {valor !== TODAS && Number.isFinite(Number(valor)) ? <NeuralPerspectivaGeneracion proy={proy} cohorte={Number(valor)} /> : null}
      <Resultados estado={estado} cohorte={curva.periodo ?? ""} sinPeriodo={valor !== TODAS && curva.periodo === null} anioVarios={valor !== TODAS && curva.varios ? valor : null} onVerTraslados={onVerTraslados} />
    </div>
  );
}

function Resultados({ estado, cohorte, sinPeriodo, anioVarios, onVerTraslados }: {
  estado: EstadoCarga<CohortesPrograma>; cohorte: string; sinPeriodo: boolean; anioVarios: string | null; onVerTraslados?: () => void;
}) {
  return (
    <Carga estado={estado} filas={6} alto="h-8">
      {(d) => (
        <div className="space-y-5">
          <section className={CARD} aria-label="Resultados por cohorte">
            <Titulo nivel={2} sub={TX.grafico.sub}>
              Resultados por generación · {d.nombre_programa ?? d.cod_programa}
            </Titulo>
            <GraficoResultados filas={d.resultados} />
            <details className="mt-2">
              <summary className="min-h-11 cursor-pointer list-item py-3 text-sm font-medium text-[var(--portal-muted)] focus-visible:outline focus-visible:outline-2 focus-visible:outline-[var(--ucn-azul-claro)]">{TX.verDatos}</summary>
              <TablaResultados filas={d.resultados} />
            </details>
          </section>
          <section className={CARD} aria-label="Curva por semestre">
            <Curva d={d} cohorte={cohorte} sinPeriodo={sinPeriodo} anioVarios={anioVarios} />
          </section>
          {onVerTraslados ? (
            <button type="button" onClick={onVerTraslados} className="min-h-11 text-left text-sm font-semibold text-[var(--ucn-azul-claro)] underline-offset-4 hover:underline">
              {TX.verTraslados}
            </button>
          ) : null}
          <Notas notas={d.notas} />
        </div>
      )}
    </Carga>
  );
}

/** Barras agrupadas por año de ingreso (desde 2015). El ancho medido decide dónde caben las cifras sobre las barras. */
function GraficoResultados({ filas }: { filas: CohorteResultado[] }) {
  const [ref, ancho] = useAncho<HTMLDivElement>();
  const anios = useMemo(() => agruparPorAnio(filas), [filas]);
  const g = useMemo(() => opcionResultadosGeneracion(anios, ancho), [anios, ancho]);
  return (
    <div ref={ref} className="min-w-0">
      {anios.length === 0 ? null : (
        <MarcoGrafico descripcion={TX.grafico.descripcion} tablaExterna={TX.verDatos}>
          <EChartsChart option={g.option} height={g.alto} ariaLabel={TX.grafico.aria} />
        </MarcoGrafico>
      )}
      {anios.some((a) => a.pocos) ? <div className="mt-2"><LeyendaPocosCasos grafico /></div> : null}
      {hayEnCurso(anios) ? <p className="mt-1 text-xs leading-5 text-[var(--portal-muted)]">{TX.grafico.notaEnCurso}</p> : null}
    </div>
  );
}

function celdaTitulados(r: CohorteResultado, censurado: boolean, v: number | null) {
  if (censurado) return <Insignia tono="aviso" titulo="La ventana de observación aún no termina: no hay valor, no es cero.">en curso</Insignia>;
  if (v == null) return "—";
  return <>{entero(v)} <span className="text-xs text-[var(--portal-subtle)]">de {entero(r.n_ingreso)} ({pct(v / r.n_ingreso)})</span></>;
}

function TablaResultados({ filas }: { filas: CohorteResultado[] }) {
  if (filas.length === 0) return <Vacio>El programa no tiene cohortes con resultados.</Vacio>;
  const dur = filas.find((f) => f.duracion_anios != null)?.duracion_anios ?? null;
  return (
    <TablaScroll etiqueta="Resultados por cohorte">
      <table className="w-full">
        <caption className="sr-only">Ingreso, continuidad tras el primer año y titulación por generación</caption>
        <thead>
          <tr>
            <th className={TH}>Generación</th><th className={TH}>Ingresaron</th><th className={TH}>Siguen tras el 1.er año</th>
            <th className={TH}>Titulados en la duración del plan{dur ? ` (${dur} años)` : ""}</th>
            <th className={TH}>Titulados con 1 año más</th><th className={TH}>Titulados con 2 años más</th>
          </tr>
        </thead>
        <tbody>
          {filas.map((r) => (
            <tr key={r.cohorte} className={FILA}>
              <td className={TD}>{r.cohorte}</td>
              <td className={`${TD} ${r.pocos_casos ? "opacity-60" : ""}`}>
                {entero(r.n_ingreso)}{r.pocos_casos ? <> <PocosCasos /></> : null}
              </td>
              <td className={TD}>
                {r.censurado_retencion ? <Insignia tono="aviso" titulo="Aún no se observa el semestre 3.">en curso</Insignia>
                  : r.n_retencion_obs ? <>{entero(r.n_retenidos)} <span className="text-xs text-[var(--portal-subtle)]">de {entero(r.n_retencion_obs)} ({pct((r.n_retenidos ?? 0) / r.n_retencion_obs)})</span></>
                  : "—"}
              </td>
              <td className={TD}>{celdaTitulados(r, r.censurado_d, r.titulados_d)}</td>
              <td className={TD}>{celdaTitulados(r, r.censurado_d1, r.titulados_d1)}</td>
              <td className={TD}>{celdaTitulados(r, r.censurado_d2, r.titulados_d2)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <div className="space-y-1 border-t border-[var(--boveda-linea)] px-3 py-2">
        <LeyendaPocosCasos />
        <p className="text-xs leading-5 text-[var(--portal-muted)]">«En curso»: aún no pasa el tiempo para saberlo.</p>
      </div>
    </TablaScroll>
  );
}

function Curva({ d, cohorte, sinPeriodo, anioVarios }: { d: CohortesPrograma; cohorte: string; sinPeriodo: boolean; anioVarios: string | null }) {
  const [metrica, setMetrica] = useState<"creditos" | "promedio">("creditos");
  const dec = metrica === "creditos" ? 0 : 2;

  const base: (EstadisticaComparacion & { semestre_k: number })[] = useMemo(
    () => (sinPeriodo ? [] : cohorte ? d.semestres_por_cohorte.filter((s) => s.cohorte === cohorte) : d.semestres_programa)
      .slice().sort((a, b) => a.semestre_k - b.semestre_k),
    [d, cohorte, sinPeriodo],
  );
  const puntos = useMemo<PuntoBanda[]>(
    () => base.map((s) => metrica === "creditos"
      ? { k: s.semestre_k, p25: s.creditos_p25, p50: s.creditos_p50, p75: s.creditos_p75, n: s.n_activos, pocosCasos: s.n_activos < POCOS_CASOS }
      : { k: s.semestre_k, p25: s.promedio_p25, p50: s.promedio_p50, p75: s.promedio_p75, n: s.n_promedio, pocosCasos: s.n_promedio < POCOS_CASOS }),
    [base, metrica],
  );
  const nombreRef = cohorte ? `Generación ${cohorte.slice(0, 4)}` : sinPeriodo ? "Generación elegida" : "Todo el programa";
  const option = useMemo(
    () => opcionBanda({ puntos, decimales: dec, etiquetaY: metrica === "creditos" ? "Créditos acumulados" : "Promedio acumulado", nombreReferencia: nombreRef }),
    [puntos, dec, metrica, nombreRef],
  );
  const hayVisibles = puntos.some((p) => p.p50 != null);
  const datos: DatosGrafico = {
    columnas: ["Semestre desde el ingreso", "Personas", "25 %", "Valor central (mediana)", "75 %"],
    filas: puntos.map((p) => [String(p.k), p.n, p.p25 == null ? null : num(p.p25, dec), p.p50 == null ? null : num(p.p50, dec), p.p75 == null ? null : num(p.p75, dec)]),
    columnaN: 1,
  };

  return (
    <>
      <Titulo nivel={2} sub="Valor central (mediana) y rango central (del 25 % al 75 % de las personas) entre quienes siguen activos en cada semestre desde el ingreso.">Evolución por semestre</Titulo>
      <div className="mb-4 flex flex-wrap gap-3">
        <div className="w-56">
          <p className="mb-1 text-xs font-medium text-slate-400">{GT.selector}</p>
          <p className="flex min-h-11 items-center text-sm text-[var(--portal-fg)]">{nombreRef}</p>
          <p className="text-xs leading-5 text-[var(--portal-muted)]">{GT.curvaGeneracion}</p>
          {anioVarios ? <p className="mt-1 text-xs leading-5 text-[var(--portal-muted)]">{llenar(GT.curvaPeriodo, { anio: anioVarios })}</p> : null}
        </div>
        <div className="w-56">
          <label htmlFor="neural-coh-met" className="mb-1 block text-xs font-medium text-slate-400">Indicador</label>
          <select id="neural-coh-met" className={`${SELECT} min-h-11`} value={metrica} onChange={(e) => setMetrica(e.target.value as "creditos" | "promedio")}>
            <option value="creditos">Créditos acumulados</option>
            <option value="promedio">Promedio acumulado</option>
          </select>
        </div>
      </div>
      {puntos.length === 0 || !hayVisibles ? (
        <Vacio>Sin datos por semestre para este grupo.</Vacio>
      ) : (
        <MarcoGrafico
          datos={datos}
          descripcion={`${metrica === "creditos" ? "Créditos acumulados" : "Promedio acumulado"} por semestre desde el ingreso (${nombreRef}): valor central y rango del 25 % al 75 %.`}
        >
          <EChartsChart option={option} height={320} ariaLabel="Valor central y rango central por semestre desde el ingreso; el detalle de cada punto muestra cuántas personas hay." />
        </MarcoGrafico>
      )}
      {puntos.some((p) => p.pocosCasos && p.p50 != null) ? <div className="mt-2"><LeyendaPocosCasos grafico /></div> : null}
    </>
  );
}
