"use client";

// Pestaña «Cohortes»: resumen de una generación. Con una generación elegida muestra qué pasó con sus ingresos (barra al 100 %) y las seis
// preguntas del modelo (T1 a T6), cada una con «lo que pasó» y «lo que se espera». Con «Todas» muestra una fila por generación.
// «Lo que pasó» viene del histórico; «lo que se espera» solo de la proyección y solo si la generación tiene entrada en `por_cohorte`: una
// generación pasada, sin proyección, muestra únicamente lo que pasó. Cada solicitud es independiente: si la proyección falla, lo que pasó se ve igual.
// Solo cifras de grupos; nunca datos por estudiante.
import type { ReactNode } from "react";

import type { HistGeneracionFila, HistGeneracionResultado, HistTiempo, HistoricoVista, ProyCohorte, ProyCohorteEgreso, ProyeccionVista } from "../lib/neural";
import { departamentosPorTipo, filasPaso, motivoSinProyeccion, parcialPrimerAnio, ramosPorTipo } from "../lib/neuralCohortes";
import { GENERACION_TEXTOS as TX, PASO_ESPERA_TEXTOS as TXP, SEMAFORO, llenar, nivelTarea, periodoLegible, plazoEgresoLegible } from "../lib/neuralLenguaSimple";
import { ORDEN_PARTES } from "../lib/neuralGeneraciones";
import { colorParteGeneracion } from "../lib/paletaHistorico";
import { rangoTexto } from "./NeuralLoQueViene";
import { PanelTiposRamo, PasoSeEspera } from "./NeuralPasoEspera";
import {
  Aviso, CARD, ErrorCarga, Esqueleto, FILA, Insignia, LeyendaPocosCasos, MarcoGrafico, PocosCasos, SELECT, TD, TH, TablaScroll, Titulo, Vacio,
  entero, pct, useAncho, type DatosGrafico, type EstadoCarga,
} from "./NeuralUI";

/** Valor de «Todas las generaciones» en el selector; una generación se identifica por su año (texto). */
export const TODAS = "todas";

/** Las generaciones elegibles: las del resumen y las de la curva, de la más reciente a la más antigua. */
export function listaGeneraciones(filas: readonly HistGeneracionFila[] | undefined, deLaCurva: readonly string[]): string[] {
  // Solo años: la curva trae períodos de ingreso («202410»); se toman sus 4 primeros caracteres.
  const todas = new Set<string>([...(filas ?? []).map((f) => String(f.cohorte)), ...deLaCurva.map((p) => p.slice(0, 4))]);
  return [...todas].sort((a, b) => (Number.isNaN(Number(a)) || Number.isNaN(Number(b)) ? b.localeCompare(a) : Number(b) - Number(a)));
}

/** El período de la curva que corresponde a un año: el único que hay, o el del 1.er semestre (YYYY10) si hay varios; `null` si no hay ninguno. */
export function periodoDeCurva(anio: string, deLaCurva: readonly string[]): { periodo: string | null; varios: boolean } {
  const delAnio = [...new Set(deLaCurva.filter((p) => p.startsWith(anio)))];
  if (delAnio.length === 0) return { periodo: null, varios: false };
  if (delAnio.length === 1) return { periodo: delAnio[0], varios: false };
  return { periodo: delAnio.includes(`${anio}10`) ? `${anio}10` : delAnio.sort()[0], varios: true };
}

/** «202610» -> «2026-1». Lo que no calza con un período se devuelve igual. */
const corteCorto = (p: string): string => {
  const m = /^(\d{4})([12])0$/.exec(p);
  return m ? `${m[1]}-${m[2]}` : p;
};

const cifra = (a: number, n: number): string => llenar(TX.cifra, { a: entero(a), n: entero(n), pct: n > 0 ? pct(a / n, 1) : "—" });

/** «Lo que pasó» de T2: reprobación observada del primer año de la generación (inscripciones de ramos, no estudiantes). */
function pasoT2(f: HistGeneracionFila): ReactNode {
  const r = f.reprobacion_primer_anio;
  if (!r) return f.reprobacion_primer_anio_motivo === "pandemia" ? apagado(TX.t2SinRegistro) : apagado(TX.noObservado);
  const plantilla = f.reprobacion_primer_anio_motivo === "pandemia_parcial" ? TX.t2PasoPandemia : r.semestres_contados === 1 ? TX.t2PasoUnSemestre : TX.t2Paso;
  // fixed copy of the one-semester case: it names the observed period when the document carries it
  return llenar(plantilla, { a: entero(r.reprobados), n: entero(r.evaluados), pct: r.evaluados > 0 ? pct(r.reprobados / r.evaluados, 1) : "—" });
}

const FOCO = "focus-visible:outline focus-visible:outline-2 focus-visible:outline-[var(--ucn-azul-claro)]";

export function NeuralResumenGeneracion({ hist, proy, opciones, valor, onValor }: {
  hist: EstadoCarga<HistoricoVista>;
  proy: EstadoCarga<ProyeccionVista>;
  opciones: readonly string[];
  valor: string;
  onValor: (v: string) => void;
}) {
  return (
    <section className={CARD} aria-label={TX.titulo}>
      <Titulo sub={TX.sub}>{TX.titulo}</Titulo>
      <p className="-mt-2 mb-3 max-w-3xl text-xs leading-5 text-[var(--portal-muted)]">{TX.notaCifras}</p>
      <div className="mb-4 w-full sm:w-64">
        <label htmlFor="neural-coh-sel" className="mb-1 block text-xs font-medium text-slate-400">{TX.selector}</label>
        <select id="neural-coh-sel" className={`${SELECT} min-h-11`} value={valor} onChange={(e) => onValor(e.target.value)}>
          <option value={TODAS}>{TX.todas}</option>
          {opciones.map((c) => <option key={c} value={c}>{llenar(TX.opcion, { cohorte: c })}</option>)}
        </select>
      </div>
      {hist.fase === "cargando" ? (
        <Esqueleto filas={4} alto="h-8" />
      ) : hist.fase === "error" ? (
        <ErrorCarga mensaje={hist.mensaje} status={hist.status} onReintentar={hist.reintentar} />
      ) : !hist.datos.generaciones || hist.datos.generaciones.filas.length === 0 ? (
        <Vacio titulo={TX.sinDatos}>{TX.sinDatosAyuda}</Vacio>
      ) : (
        <Cuerpo g={hist.datos.generaciones} tiempo={hist.datos.tiempo_egreso} proy={proy} valor={valor} onValor={onValor} />
      )}
    </section>
  );
}

function Cuerpo({ g, tiempo, proy, valor, onValor }: {
  g: NonNullable<HistoricoVista["generaciones"]>; tiempo: HistTiempo | null | undefined; proy: EstadoCarga<ProyeccionVista>; valor: string; onValor: (v: string) => void;
}) {
  const anios = String(g.horizonte_sem / 2);
  const fila = valor === TODAS ? null : g.filas.find((f) => String(f.cohorte) === valor) ?? null;
  return (
    <div className="space-y-4">
      {valor === TODAS ? (
        <TablaGeneraciones filas={g.filas} proy={proy} anios={anios} corte={g.corte} onValor={onValor} />
      ) : fila ? (
        <UnaGeneracion fila={fila} todas={g.filas} tiempo={tiempo} proy={proy} anios={anios} corte={g.corte} />
      ) : (
        <Vacio>{llenar(TX.sinFila, { cohorte: valor })}</Vacio>
      )}
      <p className="max-w-3xl text-xs leading-5 text-[var(--portal-muted)]">{TX.notaDefinicion}</p>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Lo que se espera: solo entradas de `por_cohorte` de esa generación
// ---------------------------------------------------------------------------
interface Entradas { continuidad: ProyCohorte[]; eliminacion: ProyCohorte[]; egreso: ProyCohorteEgreso[] }

const deLaGeneracion = <T extends { cohorte: number | string }>(xs: readonly T[] | undefined, c: number): T[] => (xs ?? []).filter((x) => String(x.cohorte) === String(c));

function entradasDe(proy: ProyeccionVista, c: number): Entradas {
  if (!proy.disponible) return { continuidad: [], eliminacion: [], egreso: [] };
  return {
    continuidad: deLaGeneracion(proy.continuidad?.por_cohorte, c),
    eliminacion: deLaGeneracion(proy.eliminacion?.por_cohorte, c),
    egreso: deLaGeneracion(proy.egreso?.por_cohorte, c),
  };
}

const tieneProyeccion = (proy: EstadoCarga<ProyeccionVista>, c: number): boolean => {
  if (proy.fase !== "ok") return false;
  const e = entradasDe(proy.datos, c);
  return e.continuidad.length + e.eliminacion.length + e.egreso.length > 0;
};

function Item({ children, pocos }: { children: ReactNode; pocos: boolean }) {
  return <li className="[overflow-wrap:anywhere]">{children}{pocos ? <> <PocosCasos /></> : null}</li>;
}

const apagado = (t: string): ReactNode => <span className="text-[var(--portal-muted)]">{t}</span>;

// ---------------------------------------------------------------------------
// Una generación
// ---------------------------------------------------------------------------
function UnaGeneracion({ fila, todas, tiempo, proy, anios, corte }: {
  fila: HistGeneracionFila; todas: readonly HistGeneracionFila[]; tiempo: HistTiempo | null | undefined; proy: EstadoCarga<ProyeccionVista>; anios: string; corte: string;
}) {
  const enCurso = fila.estado === "en_curso";
  // el gráfico usa la proyección solo cuando ya cargó; mientras tanto (o si falla) se ve lo que pasó y lo habitual, sin lo esperado
  const filasGrafico = filasPaso(fila, todas, proy.fase === "ok" ? proy.datos : null, tiempo, anios);
  const tipos = ramosPorTipo(fila, todas);
  const r = fila.resultado;
  const etiquetaEgreso = enCurso ? TX.partes.egresados_en_curso : llenar(TX.partes.egresados_cerrada, { anios });
  /** Cada solicitud es independiente: cargando o error se dicen aquí, sin tocar la columna «Lo que pasó». */
  const espera = (f: (x: Entradas) => ReactNode[]): ReactNode => {
    if (proy.fase === "cargando") return apagado(TX.proyeccionCargando);
    if (proy.fase === "error") return apagado(TX.proyeccionNoDisponible);
    const lista = f(entradasDe(proy.datos, fila.cohorte));
    return lista.length ? <ul className="space-y-1">{lista}</ul> : apagado(TX.sinProyeccionGen);
  };
  const corteDatos = proy.fase === "ok" ? proy.datos.corte : null;
  /** Cuando una generación tiene varios grupos proyectados (cortes distintos), cada línea dice a cuál se refiere. */
  const grupo = (cuantos: number, corteGrupo: string | null): ReactNode =>
    cuantos > 1 && corteGrupo ? <strong className="font-medium">{llenar(TX.grupoCorte, { corte: periodoLegible(corteGrupo) })}</strong> : null;
  const hayEliminacion = proy.fase === "ok" && entradasDe(proy.datos, fila.cohorte).eliminacion.length > 0;
  const filas: { id: string; pregunta: string; paso: ReactNode; espera: ReactNode }[] = [
    {
      id: "t1", pregunta: TX.filas.t1,
      paso: fila.siguieron_2do_anio
        ? llenar(TX.siguieron, { a: entero(fila.siguieron_2do_anio.numerador), n: entero(fila.siguieron_2do_anio.denominador), pct: fila.siguieron_2do_anio.denominador > 0 ? pct(fila.siguieron_2do_anio.numerador / fila.siguieron_2do_anio.denominador, 1) : "—" })
        : apagado(TX.noObservado),
      espera: espera((x) => x.continuidad.map((c, i) => (
        <Item key={i} pocos={c.pocos_casos}>
          {grupo(x.continuidad.length, c.corte)}
          {llenar(TX.continuidad, {
            rango: rangoTexto(c.lo, c.hi), n: entero(c.n), esperado: entero(Math.round(c.esperados)),
            horizonte: c.horizonte ? llenar(TX.continuidadHorizonte, { periodo: periodoLegible(c.horizonte) }) : TX.continuidadSinHorizonte,
          })}
        </Item>
      ))),
    },
    // only a generation the model projects today is waiting for its enrolments; a past one simply has no projection
    { id: "t2", pregunta: TX.filas.t2, paso: pasoT2(fila), espera: tieneProyeccion(proy, fila.cohorte) ? apagado(TX.t2Espera) : apagado(TX.sinProyeccionGen) },
    {
      id: "t3", pregunta: TX.filas.t3,
      paso: `${etiquetaEgreso}: ${cifra(r.egresados, fila.n)}`,
      espera: espera((x) => x.egreso.flatMap((c, i) => (["nominal", "nominal_mas_2"] as const).flatMap((h) => {
        const t = c[h];
        return t ? [(
          <Item key={`${i}-${h}`} pocos={c.pocos_casos}>
            {grupo(x.egreso.length > 1 ? 2 : 1, c.corte)}
            {llenar(TX.egreso, {
              hito: TX.hitos[h], rango: rangoTexto(t.lo, t.hi), n: entero(c.n), plazo: plazoEgresoLegible(t.desde, t.hasta), esperado: entero(Math.round(t.esperados)),
            })}
          </Item>
        )] : [];
      }))),
    },
    { id: "t4", pregunta: TX.filas.t4, paso: cifra(r.cambio_programa, fila.n), espera: tieneProyeccion(proy, fila.cohorte) ? apagado(llenar(TX.sinPrediccionT4, { nivel: SEMAFORO[nivelTarea("t4", "completo")].titulo })) : apagado(TX.sinProyeccionGen) },
    {
      id: "t5", pregunta: TX.filas.t5, paso: llenar(TX.eliminadosPaso, { a: entero(r.eliminados), n: entero(fila.n), pct: fila.n > 0 ? pct(r.eliminados / fila.n, 1) : "—" }),
      espera: espera((x) => x.eliminacion.map((c, i) => (
        <Item key={i} pocos={c.pocos_casos}>
          {grupo(x.eliminacion.length, c.corte)}
          {llenar(TX.eliminacion, {
            rango: rangoTexto(c.lo, c.hi), n: entero(c.n), esperado: entero(Math.round(c.esperados)),
            ventana: c.horizonte_desde && c.horizonte
              ? llenar(TX.eliminacionVentana, { desde: periodoLegible(c.horizonte_desde), hasta: periodoLegible(c.horizonte) })
              : c.corte ? llenar(TX.eliminacionVentanaCorte, { corte: periodoLegible(c.corte) }) : TX.eliminacionVentanaSinCorte,
          })}{" "}
          {c.horizonte_desde && corteDatos && c.horizonte_desde <= corteDatos ? <>{TX.eliminacionYaOcurrio}{" "}</> : null}
          <Insignia tono="aviso" titulo="El modelo no conoció el reglamento vigente desde el 2.º semestre 2025 y las eliminaciones recientes se registran con atraso.">{TX.orientativo}</Insignia>
        </Item>
      ))),
    },
    { id: "t6", pregunta: TX.filas.t6, paso: apagado(TX.sinCifra), espera: tieneProyeccion(proy, fila.cohorte) ? apagado(llenar(TX.sinPrediccionT6, { nivel: SEMAFORO[nivelTarea("t6", "exploratorio")].titulo })) : apagado(TX.sinProyeccionGen) },
  ];
  return (
    <div className="space-y-4">
      <div>
        <h4 className="text-base font-semibold leading-6 text-[var(--portal-fg)]">
          {llenar(TX.encabezado, { cohorte: String(fila.cohorte), n: entero(fila.n) })}{fila.pocos_casos ? <> <PocosCasos /></> : null}
        </h4>
        <p className="mt-0.5 text-sm leading-6 text-[var(--portal-muted)]">
          {enCurso ? llenar(fila.semestres_observados === 1 ? TX.enCurso1 : TX.enCurso, { sem: entero(fila.semestres_observados), corte: corteCorto(corte) }) : llenar(TX.cerrada, { anios })}
        </p>
      </div>
      <PasoSeEspera fila={fila} filas={filasGrafico} motivoSinProyeccion={proy.fase === "ok" ? motivoSinProyeccion(fila, proy.datos) : null} />
      {proy.fase === "cargando" ? <p className="text-xs text-[var(--portal-muted)]">{TX.proyeccionCargando}</p> : proy.fase === "error" ? <p className="text-xs text-[var(--portal-muted)]">{TX.proyeccionNoDisponible}</p> : null}
      {tipos ? <PanelTiposRamo tipos={tipos} departamentos={departamentosPorTipo(fila)} parcial={parcialPrimerAnio(fila)?.periodo ?? null} /> : null}
      <BarraResultado fila={fila} anios={anios} />
      {enCurso ? <AyudaPartesEnCurso fila={fila} /> : null}
      <details>
        <summary className={`min-h-11 cursor-pointer py-3 text-sm font-medium text-[var(--portal-fg)] ${FOCO}`}>{TXP.detalleTexto}</summary>
        <h4 className="mb-2 text-sm font-semibold leading-5 text-[var(--portal-fg)]">{TX.preguntasTitulo}</h4>
        <TablaScroll etiqueta={TX.preguntasTitulo}>
          <table className="w-full min-w-[40rem] border-collapse">
            <caption className="sr-only">{TX.preguntasCaption}</caption>
            <thead>
              <tr><th className={TH}>{TX.columnas.pregunta}</th><th className={TH}>{TX.columnas.paso}</th><th className={TH}>{TX.columnas.espera}</th></tr>
            </thead>
            <tbody>
              {filas.map((f) => (
                <tr key={f.id} className={FILA}>
                  <th scope="row" className={`${TD} whitespace-nowrap text-left font-semibold`}>{f.pregunta}</th>
                  <td className={`${TD} min-w-[12rem]`}>{f.paso}</td>
                  <td className={`${TD} min-w-[16rem]`}>{f.espera}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {fila.pocos_casos ? <div className="border-t border-[var(--boveda-linea)] px-3 py-2"><LeyendaPocosCasos /></div> : null}
        </TablaScroll>
        <p className="mt-2 max-w-3xl text-xs leading-5 text-[var(--portal-muted)]">{TX.notaProyeccion}</p>
        {hayEliminacion ? <p className="mt-1 max-w-3xl text-xs leading-5 text-[var(--portal-muted)]">{TX.notaEliminacion}</p> : null}
      </details>
    </div>
  );
}

// ---------------------------------------------------------------------------
// La barra al 100 %: dónde quedó cada ingreso
// ---------------------------------------------------------------------------
type ClaveResultado = keyof HistGeneracionResultado;

/** Una frase sencilla por cada una de las tres partes de quien aún no tiene egreso, salida ni cambio, solo de las que esta generación tiene. */
function AyudaPartesEnCurso({ fila }: { fila: HistGeneracionFila }) {
  const claves = (["matriculado_en_plazo", "matriculado_sobre_plazo", "sin_matricula_actual"] as const).filter((k) => (fila.resultado[k] ?? 0) > 0);
  if (claves.length === 0) return null;
  return (
    <ul className="max-w-3xl space-y-1 text-xs leading-5 text-[var(--portal-muted)]">
      {claves.map((k) => <li key={k}><span className="font-medium text-[var(--portal-fg)]">{TX.partes[k]}.</span> {TX.partesAyuda[k]}</li>)}
    </ul>
  );
}
const ORDEN: readonly ClaveResultado[] = ORDEN_PARTES;
/** Ancho en píxeles que necesita un rótulo como «37,6 %» más un margen (igual que en la portada del histórico). */
const ANCHO_ROTULO = 52;

function BarraResultado({ fila, anios }: { fila: HistGeneracionFila; anios: string }) {
  const [ref, ancho] = useAncho<HTMLDivElement>();
  const enCurso = fila.estado === "en_curso";
  const nombre = (k: ClaveResultado): string =>
    k === "egresados" ? (enCurso ? TX.partes.egresados_en_curso : llenar(TX.partes.egresados_cerrada, { anios })) : TX.partes[k] ?? k;
  const color = (k: ClaveResultado): string => colorParteGeneracion(k);
  const partes = ORDEN.flatMap((k) => {
    const v = fila.resultado[k];
    return v == null ? [] : [{ clave: k, n: v, pct: fila.n > 0 ? v / fila.n : 0 }];
  });
  const visibles = partes.filter((p) => p.n > 0);
  const disponible = Math.max(0, ancho - (visibles.length - 1) * 2);
  const cabe = (p: { pct: number; clave: ClaveResultado }) => ancho > 0 && p.pct * disponible >= ANCHO_ROTULO;
  const c = TX.columnasBarra;
  const datos: DatosGrafico = {
    columnas: [c.situacion, c.n, llenar(c.pct, { n: entero(fila.n) })],
    filas: [...partes.map((p) => [nombre(p.clave), p.n, pct(p.pct, 1)]), [TX.totalBarra, partes.reduce((a, p) => a + p.n, 0), pct(1, 1)]],
  };
  const aria = `${TX.barraTitulo}. ${partes.map((p) => `${nombre(p.clave)}: ${entero(p.n)} de ${entero(fila.n)} (${pct(p.pct, 1)})`).join("; ")}.`;
  return (
    <MarcoGrafico datos={datos} descripcion={llenar(TX.barraDescripcion, { cohorte: String(fila.cohorte) })}>
      <div className="py-3">
        <p className="mb-2 text-sm font-medium leading-5 text-[var(--portal-fg)]">{TX.barraTitulo}</p>
        <div role="img" aria-label={aria}>
          <div ref={ref} className="flex gap-[2px]">
            {visibles.map((p) => (
              <div key={p.clave} title={`${nombre(p.clave)}: ${entero(p.n)} de ${entero(fila.n)} (${pct(p.pct, 1)})`} className="h-8 min-w-[2px] rounded-sm" style={{ flex: `${p.pct} 1 0`, background: color(p.clave) }} />
            ))}
          </div>
          <div aria-hidden className="mt-1 flex gap-[2px]">
            {visibles.map((p) => (
              <div key={p.clave} className="min-w-[2px] overflow-hidden whitespace-nowrap text-center text-xs font-semibold tabular-nums leading-4 text-[var(--portal-fg)]" style={{ flex: `${p.pct} 1 0` }}>
                {cabe(p) ? pct(p.pct, 1) : null}
              </div>
            ))}
          </div>
        </div>
        <ul className="mt-3 grid grid-cols-1 gap-x-4 gap-y-1 text-xs leading-5 text-[var(--portal-muted)] min-[420px]:grid-cols-2">
          {partes.map((p) => (
            <li key={p.clave} className="flex min-w-0 items-start gap-2">
              <span aria-hidden className="mt-1 h-2.5 w-2.5 shrink-0 rounded-sm" style={{ background: color(p.clave) }} />
              <span className="min-w-0 [overflow-wrap:anywhere]">{`${nombre(p.clave)} · ${entero(p.n)} de ${entero(fila.n)} (${pct(p.pct, 1)})`}</span>
            </li>
          ))}
        </ul>
      </div>
    </MarcoGrafico>
  );
}

// ---------------------------------------------------------------------------
// Todas las generaciones
// ---------------------------------------------------------------------------
function Conteo({ v, n }: { v: number | null | undefined; n: number }) {
  if (v == null) return <>—</>;
  return <>{entero(v)} <span className="text-xs text-[var(--portal-subtle)]">de {entero(n)} ({n > 0 ? pct(v / n, 1) : "—"})</span></>;
}

function TablaGeneraciones({ filas, proy, anios, corte, onValor }: {
  filas: readonly HistGeneracionFila[]; proy: EstadoCarga<ProyeccionVista>; anios: string; corte: string; onValor: (v: string) => void;
}) {
  const t = TX.tabla;
  const t2Un = TX.tablaUnSemestre;
  const orden = [...filas].sort((a, b) => b.cohorte - a.cohorte);
  return (
    <div className="space-y-2">
      <h4 className="text-sm font-semibold leading-5 text-[var(--portal-fg)]">{TX.todasTitulo}</h4>
      <p className="text-xs leading-5 text-[var(--portal-muted)]">{TX.todasDescripcion} {llenar(TX.cortePrograma, { corte: corteCorto(corte) })}</p>
      {proy.fase === "error" ? <div className="max-w-3xl"><Aviso>{TX.proyeccionNoDisponible}</Aviso></div> : null}
      <TablaScroll etiqueta={TX.todasTitulo}>
        <table className="w-full min-w-[64rem] border-collapse">
          <caption className="sr-only">{TX.todasDescripcion}</caption>
          <thead>
            <tr>
              <th className={TH}>{t.generacion}</th><th className={TH}>{t.ingresos}</th><th className={TH}>{t.estado}</th>
              <th className={TH}>{llenar(t.egresaron, { anios })}</th><th className={TH}>{t.cambiaron}</th><th className={TH}>{t.dejaron}</th>
              <th className={TH}>{t.eliminados}</th><th className={TH}>{t.sinCierre}</th><th className={TH}>{t.segundoAnio}</th><th className={TH}>{t.reprobacion}</th><th className={TH}>{t.proyeccion}</th>
            </tr>
          </thead>
          <tbody>
            {orden.map((f) => {
              const r = f.resultado;
              const enCurso = f.estado === "en_curso";
              return (
                <tr key={f.cohorte} className={FILA}>
                  <th scope="row" className={`${TD} text-left font-semibold`}>
                    <button type="button" onClick={() => onValor(String(f.cohorte))} className={`min-h-11 rounded px-1 text-[var(--ucn-azul-claro)] underline-offset-2 hover:underline ${FOCO}`}>
                      {f.cohorte}
                    </button>
                  </th>
                  <td className={`${TD} ${f.pocos_casos ? "opacity-60" : ""}`}>{entero(f.n)}{f.pocos_casos ? <> <PocosCasos /></> : null}</td>
                  <td className={TD}>{enCurso ? TX.estadoEnCurso : TX.estadoCerrada}</td>
                  <td className={TD}><Conteo v={r.egresados} n={f.n} /></td>
                  <td className={TD}><Conteo v={r.cambio_programa} n={f.n} /></td>
                  <td className={TD}><Conteo v={r.dejaron_ucn} n={f.n} /></td>
                  <td className={TD}><Conteo v={r.eliminados} n={f.n} /></td>
                  <td className={TD}>
                    <Conteo v={enCurso ? (r.matriculado_en_plazo ?? 0) + (r.matriculado_sobre_plazo ?? 0) : r.matriculados} n={f.n} />
                    {!enCurso && r.sin_informacion ? <span className="block text-xs text-[var(--portal-subtle)]">{llenar(TX.sinInfoSufijo, { k: entero(r.sin_informacion) })}</span> : null}
                    {enCurso && r.sin_matricula_actual ? <span className="block text-xs text-[var(--portal-subtle)]">{llenar(TX.sinMatriculaSufijo, { k: entero(r.sin_matricula_actual) })}</span> : null}
                  </td>
                  <td className={TD}>
                    {f.siguieron_2do_anio
                      ? <Conteo v={f.siguieron_2do_anio.numerador} n={f.siguieron_2do_anio.denominador} />
                      : apagado(TX.noObservado)}
                  </td>
                  <td className={TD}>
                    {f.reprobacion_primer_anio ? (
                      <>
                        <Conteo v={f.reprobacion_primer_anio.reprobados} n={f.reprobacion_primer_anio.evaluados} />
                        {f.reprobacion_primer_anio_motivo === "pandemia_parcial" ? <span className="block text-xs text-[var(--portal-subtle)]">{TX.tablaUnSemestrePandemia}</span>
                          : f.reprobacion_primer_anio.semestres_contados === 1 ? <span className="block text-xs text-[var(--portal-subtle)]">{t2Un}</span> : null}
                      </>
                    ) : apagado(f.reprobacion_primer_anio_motivo === "pandemia" ? TX.tablaSinRegistro : TX.noObservado)}
                  </td>
                  <td className={TD}>{tieneProyeccion(proy, f.cohorte) ? <Insignia tono="azul">{TX.conProyeccion}</Insignia> : TX.sinProyeccionMarca}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
        <div className="space-y-1 border-t border-[var(--boveda-linea)] px-3 py-2">
          {filas.some((f) => f.pocos_casos) ? <LeyendaPocosCasos /> : null}
          <p className="text-xs leading-5 text-[var(--portal-muted)]">{TX.notaTabla}</p>
        </div>
      </TablaScroll>
    </div>
  );
}
