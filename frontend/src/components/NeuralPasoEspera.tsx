"use client";

// Pestaña «Cohortes»: el gráfico «Pasó / se espera» de una generación y el panel de reprobación por tipo de ramo del primer año. Todas las cifras llegan ya puestas en su base por
// `neuralCohortes` (ingresos, o inscripciones de ramos en la reprobación); aquí solo se dibujan, con leyenda, tooltip y la tabla «Ver los datos». Solo agregados.
import type { HistGeneracionFila } from "../lib/neural";
import { UMBRAL_SIMILAR, geometriaFila, resumenGeneracion, textoAunNo, textoEsperado, textoHabitual, titularEnCurso, type DepartamentoTipo, type FilaPaso, type TipoRamo } from "../lib/neuralCohortes";
import { PASO_ESPERA_TEXTOS as TX, llenar } from "../lib/neuralLenguaSimple";
import { COLOR_ESPERADO, COLOR_HABITUAL, colorPaso } from "../lib/neuralGraficosPasoEspera";
import { PALETA } from "../lib/paleta";
import { COLOR_REPROBACION, COLOR_TAREA } from "../lib/paletaHistorico";
import { RellenoAnimado } from "./RellenoAnimado";
import { LeyendaPocosCasos, MarcoGrafico, PocosCasos, entero, pct, type DatosGrafico } from "./NeuralUI";

const FOCO = "focus-visible:outline focus-visible:outline-2 focus-visible:outline-[var(--ucn-azul-claro)]";

function ComoLeerla() {
  return (
    <details className="max-w-3xl text-xs leading-5 text-[var(--portal-muted)]">
      <summary className={`min-h-11 cursor-pointer py-3 font-medium ${FOCO}`}>{TX.comoLeerlaTitulo}</summary>
      <ul className="list-disc space-y-1 pl-5">
        {TX.comoLeerla.map((t, i) => <li key={i}>{t}</li>)}
      </ul>
      <p className="mt-1 text-[var(--portal-subtle)]">{`«Similar»: diferencia de hasta ${Math.round(UMBRAL_SIMILAR * 100)} puntos porcentuales.`}</p>
    </details>
  );
}

/** Una fila: la pregunta con sus valores escritos, la pista de 0 a 100 % (barra de lo ocurrido, rango esperado con su punto y marca de lo habitual) y la base. */
function FilaPasoEspera({ f, pocos }: { f: FilaPaso; pocos: boolean }) {
  const g = geometriaFila(f);
  const esperado = textoEsperado(f);
  if (f.aunNo) {
    // a row that cannot have happened yet: no bar, no 0 %, no comparison with the usual
    return (
      <li className={pocos ? "opacity-80" : ""}>
        <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-0.5 text-sm">
          <span className="min-w-0 font-medium text-[var(--portal-fg)] [overflow-wrap:anywhere]">{f.etiqueta}</span>
          <span className="text-[var(--portal-muted)]">{textoAunNo(f.aunNo.faltan)}</span>
        </div>
      </li>
    );
  }
  return (
    <li className={pocos ? "opacity-80" : ""}>
      <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-0.5 text-sm">
        <span className="min-w-0 font-medium text-[var(--portal-fg)] [overflow-wrap:anywhere]">{f.etiqueta}</span>
        <span className="flex flex-wrap items-baseline justify-end gap-x-3 tabular-nums">
          {f.observado != null ? <b className="font-semibold text-[var(--portal-fg)]">{pct(f.observado, 1)}</b> : null}
          {esperado ? (
            <span className="inline-flex items-center gap-1 text-[var(--portal-fg)]">
              <span aria-hidden className="inline-block h-2.5 w-2.5 rounded-full" style={{ background: COLOR_ESPERADO }} />{esperado}
            </span>
          ) : null}
        </span>
      </div>
      <div className="relative mt-2 h-3 rounded-sm bg-[var(--boveda-linea)]" aria-hidden>
        {g.barra != null ? <RellenoAnimado ancho={g.barra} className="absolute left-0 top-0 block h-full rounded-sm" style={{ minWidth: 2, background: colorPaso(f.id) }} /> : null}
        {g.rango ? (
          <RellenoAnimado izq={g.rango.desde} ancho={g.rango.ancho} className="absolute -top-[3px] block h-[18px] rounded-sm" style={{ minWidth: 3, background: COLOR_ESPERADO, opacity: 0.55, border: `1px solid ${COLOR_ESPERADO}` }} />
        ) : null}
        {g.punto != null ? <RellenoAnimado izq={g.punto} className="absolute top-1/2 block h-3.5 w-3.5 -translate-x-1/2 -translate-y-1/2 rounded-full" style={{ background: COLOR_ESPERADO, border: `2px solid ${PALETA.panel}` }} /> : null}
        {g.habitual != null ? <span className="absolute -top-1 block h-5 w-[3px] rounded-sm" style={{ left: `calc(${g.habitual}% - 1px)`, background: COLOR_HABITUAL }} /> : null}
      </div>
      <p className="mt-1 text-xs text-[var(--portal-muted)]">
        {llenar(TX.filaBase, { n: entero(f.base), base: f.baseTexto })} · {f.habitual != null ? textoHabitual(f, pct(f.habitual, 1)) : TX.basicasSinHabitual}
      </p>
      {f.nota ? <p className="text-xs text-[var(--portal-subtle)]">{f.nota}</p> : null}
    </li>
  );
}

/** El resumen de 2 a 3 frases y las filas de «Pasó / se espera» de una generación, con leyenda y «Ver los datos». La primera línea de una generación en curso es lo ya observado. */
export function PasoSeEspera({ fila, filas, motivoSinProyeccion }: { fila: HistGeneracionFila; filas: readonly FilaPaso[]; motivoSinProyeccion?: string | null }) {
  if (filas.length === 0) return null;
  const frases = resumenGeneracion(fila, filas);
  const t = TX.tabla;
  const datos: DatosGrafico = {
    columnas: [t.pregunta, t.base, t.n, t.paso, t.espera, t.masProbable, t.habitual],
    filas: filas.map((f) => [
      f.etiqueta, f.baseTexto, f.aunNo ? "—" : f.base,
      f.aunNo ? textoAunNo(f.aunNo.faltan) : f.observado == null ? "—" : `${pct(f.observado, 1)}${f.observadoN == null ? "" : ` (${entero(f.observadoN)})`}`,
      f.esperado ? (f.esperado.lo == null || f.esperado.hi == null ? TX.sinRango : `${pct(f.esperado.lo, 1)} a ${pct(f.esperado.hi, 1)}`) : "—", f.esperado ? pct(f.esperado.punto, 1) : "—", f.habitual == null ? TX.sinHabitualCelda : `${pct(f.habitual, 1)}${f.habitualSemestres == null ? "" : llenar(TX.habitualCeldaPunto, { sem: String(f.habitualSemestres) })}`,
    ]),
  };
  const aria = `${TX.graficoAria} ${filas.map((f) => [f.etiqueta, f.aunNo ? textoAunNo(f.aunNo.faltan) : null, f.observado != null ? pct(f.observado, 1) : null, textoEsperado(f), f.habitual != null ? `habitual ${pct(f.habitual, 1)}` : null].filter(Boolean).join(", ")).join("; ")}.`;
  return (
    <div className="space-y-2">
      <h4 className="text-sm font-semibold leading-5 text-[var(--portal-fg)]">{TX.graficoTitulo}</h4>
      <p className="max-w-3xl text-sm leading-6 text-[var(--portal-fg)]">
        {fila.estado === "en_curso" ? <span className="block font-medium">{titularEnCurso(fila)}</span> : null}
        {frases.map((s, i) => <span key={i}>{i > 0 ? " " : ""}{s}</span>)}
      </p>
      <MarcoGrafico datos={datos} descripcion={llenar(TX.graficoDescripcion, { cohorte: String(fila.cohorte) })}>
        <div role="img" aria-label={aria} className="py-3">
          <ul className="space-y-4">
            {filas.map((f) => <FilaPasoEspera key={f.id} f={f} pocos={fila.pocos_casos} />)}
          </ul>
          <p className="mt-4 flex flex-wrap items-center gap-x-4 gap-y-1 text-xs leading-5 text-[var(--portal-muted)]">
            <span className="inline-flex items-center gap-1.5"><span aria-hidden className="inline-block h-2.5 w-4 rounded-sm" style={{ background: `linear-gradient(90deg, ${Object.values(COLOR_TAREA).slice(0, 5).join(", ")})` }} />{TX.leyenda.paso} (color según el resultado)</span>
            <span className="inline-flex items-center gap-1.5">
              <span aria-hidden className="inline-block h-2.5 w-4 rounded-sm" style={{ background: COLOR_ESPERADO, opacity: 0.55, border: `1px solid ${COLOR_ESPERADO}` }} />{TX.leyenda.espera}
            </span>
            <span className="inline-flex items-center gap-1.5"><span aria-hidden className="inline-block h-3.5 w-[3px] rounded-sm" style={{ background: COLOR_HABITUAL }} />{TX.leyenda.habitual}</span>
          </p>
        </div>
      </MarcoGrafico>
      {motivoSinProyeccion ? <p className="max-w-3xl text-xs leading-5 text-[var(--portal-muted)]">{motivoSinProyeccion}</p> : null}
      <p className="max-w-3xl text-xs leading-5 text-[var(--portal-muted)]">{TX.notaT6}</p>
      <ComoLeerla />
    </div>
  );
}

/** Reprobación del primer año por tipo de ramo respecto de la carrera: una barra de 0 a 100 % por tipo, con la marca de lo habitual del programa; bajo «Ciencias básicas», la
 *  apertura en matemática, física y química. «Ver los datos» trae la tabla por departamento y «Cómo leerla» explica la regla de clasificación. */
export function PanelTiposRamo({ tipos, departamentos, pocosCohorte, parcial }: { tipos: readonly TipoRamo[]; departamentos: readonly DepartamentoTipo[]; pocosCohorte?: boolean; parcial?: string | null }) {
  const c = TX.tiposColumnas;
  const datos: DatosGrafico = departamentos.length > 0
    ? {
      columnas: [c.tipo, c.depto, c.reprobados, c.evaluadas, c.pct],
      filas: departamentos.map((d) => [d.grupoNombre, d.nombre, d.reprobados, d.evaluados, pct(d.pct, 1)]),
      columnaN: 3, unidad: "inscripciones",
    }
    : {
      columnas: [c.tipo, c.reprobados, c.evaluadas, c.pct, c.habitual],
      filas: tipos.filter((t) => t.pct != null).map((t) => [t.nombre, t.reprobados, t.evaluados, pct(t.pct ?? 0, 1), t.habitual == null ? TX.sinHabitualCelda : pct(t.habitual, 1)]),
      columnaN: 2, unidad: "inscripciones",
    };
  const aria = `${TX.tiposAria} ${tipos.map((t) => (t.pct == null ? `${t.nombre}: sin inscripciones evaluadas` : `${t.nombre}: ${pct(t.pct, 1)}, ${llenar(TX.basicasFila, { a: entero(t.reprobados), n: entero(t.evaluados) })}`)).join("; ")}.`;
  return (
    <section aria-label={TX.tiposTitulo} className="space-y-2">
      <h4 className="text-sm font-semibold leading-5 text-[var(--portal-fg)]">{TX.tiposTitulo}</h4>
      <p className="max-w-3xl text-xs leading-5 text-[var(--portal-muted)]">{TX.tiposSub}</p>
      {parcial ? <p className="max-w-3xl text-xs font-medium leading-5 text-[var(--portal-fg)]">{llenar(TX.tiposParcial, { periodo: parcial })}</p> : null}
      <MarcoGrafico datos={datos}>
        <div role="img" aria-label={aria} className="space-y-3 py-3">
          {tipos.map((t) => (
            <div key={t.id} className={t.pocosCasos ? "opacity-70" : ""}>
              <div className="flex flex-wrap items-baseline justify-between gap-x-3 text-sm">
                <span className="font-medium text-[var(--portal-fg)]">{t.nombre}{t.pocosCasos ? <> <PocosCasos n={t.evaluados} /></> : null}</span>
                {t.pct != null ? (
                  <span className="tabular-nums text-[var(--portal-fg)]">
                    {pct(t.pct, 1)} <span className="text-xs text-[var(--portal-muted)]">{llenar(TX.basicasFila, { a: entero(t.reprobados), n: entero(t.evaluados) })}</span>
                  </span>
                ) : <span className="text-xs text-[var(--portal-muted)]">{TX.tiposSinInscripciones}</span>}
              </div>
              {t.pct != null ? (
                <>
                  <div className="relative mt-1 h-3 rounded-sm bg-[var(--boveda-linea)]" title={`${t.nombre}: ${pct(t.pct, 1)}`}>
                    <RellenoAnimado ancho={Math.max(0, Math.min(1, t.pct)) * 100} className="absolute left-0 top-0 block h-full rounded-sm" style={{ minWidth: 2, background: COLOR_REPROBACION }} />
                    {t.habitual != null ? <span aria-hidden className="absolute -top-1 block h-5 w-[3px] rounded-sm" style={{ left: `calc(${Math.max(0, Math.min(1, t.habitual)) * 100}% - 1px)`, background: COLOR_HABITUAL }} /> : null}
                  </div>
                  <p className="mt-1 text-xs text-[var(--portal-muted)]">
                    {t.habitual != null ? llenar(TX.basicasHabitual, { valor: pct(t.habitual, 1) }) : TX.basicasSinHabitual}
                    {t.habitual != null ? ` · ${llenar(TX.basicasCerradas, { k: String(t.nCerradas) })}` : ""}
                  </p>
                </>
              ) : null}
              {t.familias.length > 0 ? (
                <ul aria-label={TX.tiposAperturaTitulo} className="mt-1 space-y-0.5 border-l border-[var(--boveda-linea)] pl-3 text-xs text-[var(--portal-muted)]">
                  {t.familias.map((f) => (
                    <li key={f.id} className="flex flex-wrap items-baseline justify-between gap-x-3">
                      <span>{f.nombre}{f.pocosCasos ? <> <PocosCasos n={f.evaluados} /></> : null}</span>
                      <span className="tabular-nums">
                        {pct(f.pct, 1)} · {llenar(TX.basicasFila, { a: entero(f.reprobados), n: entero(f.evaluados) })}
                        {f.habitual != null ? ` · ${llenar(TX.basicasHabitual, { valor: pct(f.habitual, 1) })}` : ""}
                      </span>
                    </li>
                  ))}
                </ul>
              ) : null}
            </div>
          ))}
          <p className="text-xs leading-5 text-[var(--portal-subtle)]">
            <span aria-hidden className="mr-1 inline-block h-2.5 w-2.5 rounded-sm align-middle" style={{ background: COLOR_REPROBACION }} /> {TX.basicasLeyenda.generacion}
            <span aria-hidden className="mx-1 ml-3 inline-block h-3 w-[3px] align-middle" style={{ background: COLOR_HABITUAL }} /> {TX.basicasLeyenda.habitual}
          </p>
        </div>
      </MarcoGrafico>
      {tipos.some((t) => t.pocosCasos) || pocosCohorte ? <LeyendaPocosCasos unidad="inscripciones" /> : null}
      <p className="max-w-3xl text-xs leading-5 text-[var(--portal-muted)]">{TX.tiposNota}</p>
      <details className="max-w-3xl text-xs leading-5 text-[var(--portal-muted)]">
        <summary className={`min-h-11 cursor-pointer py-3 font-medium ${FOCO}`}>{TX.tiposComoLeerlaTitulo}</summary>
        <p>{TX.tiposComoLeerla}</p>
      </details>
    </section>
  );
}
