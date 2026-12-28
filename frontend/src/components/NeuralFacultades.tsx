"use client";

// Pestaña «Modelo por facultad»: elija una facultad o un programa y vea, para cada tarea (T1 a T6), qué porcentaje de
// estudiantes vivió la situación («Lo que ocurrió») y cuánto lo anticipó el modelo conservado. Debajo, siempre, una tabla que
// compara todas las facultades (o los programas). La elección es la población compartida del módulo.
// Solo agregados: nunca una persona. Se muestran todos los grupos; los de menos de 10 llevan la marca «pocos casos».
import { useMemo, useState } from "react";

import type { FacultadFiltro, GrupoTarea, ProgramaFiltro } from "../lib/neural";
import {
  cargarFacultades, cargarProgramas, etiquetaPrograma,
  type DatosFacultades, type DatosProgramas, type DatosTareaFacultad, type NivelVista,
} from "../lib/neuralFacultades";
import { filtrarComparacion } from "../lib/neuralFacultadesComparacion";
import { contar } from "../lib/neuralFormato";
import { NOMBRE_CORTO, intervaloEsperada, intervaloObservada } from "../lib/neuralGraficosTareas";
import {
  EVENTO_FACULTAD, FACULTAD_TEXTOS, FICHA_SIMPLE, etiquetaEvaluacion, lecturaBrecha, llenar, momentoSimple,
} from "../lib/neuralLenguaSimple";
import { COLOR_TAREA } from "../lib/paletaHistorico";
import { Semaforo } from "./NeuralModelosSemaforo";
import { NeuralSelectorPoblacion, UCN, resolverFiltro, type SeleccionPoblacion } from "./NeuralSelectorPoblacion";
import {
  CARD, Carga, ETIQUETA_CAMPO, FILA, INPUT, LeyendaPocosCasos, PocosCasos, Segmentado, TD, TH, TablaScroll, Titulo, Vacio, entero,
  pct, useCarga,
} from "./NeuralUI";

const OPCIONES_NIVEL: readonly { id: NivelVista; label: string }[] = [
  { id: "facultad", label: "Facultad" },
  { id: "programa", label: "Programa" },
];

/** Palabras del nivel elegido, para no repetir textos casi idénticos. */
const PALABRAS = {
  facultad: { art: "la facultad", Este: "Esta facultad", plural: "facultades", todos: "todas las facultades" },
  programa: { art: "el programa", Este: "Este programa", plural: "programas", todos: "los programas" },
} as const;

const ID_CIFRAS = "neural-fac-cifras";

export function NeuralFacultades({ seleccion, onSeleccion }: { seleccion: SeleccionPoblacion; onSeleccion: (s: SeleccionPoblacion) => void }) {
  const [nivel, setNivel] = useState<NivelVista>(seleccion.programa !== null ? "programa" : "facultad");
  const estadoF = useCarga((s) => cargarFacultades(s), []);
  const estadoP = useCarga((s) => cargarProgramas(s), []);
  // A programme chosen anywhere (search, selector, another tab) opens the programme level.
  const [visto, setVisto] = useState(seleccion.programa);
  if (visto !== seleccion.programa) {
    setVisto(seleccion.programa);
    if (seleccion.programa !== null) setNivel("programa");
  }

  // Faculties and programmes with figures in THIS tab; null until both are known.
  const jerarquia = useMemo<FacultadFiltro[] | null>(() => {
    if (estadoF.fase === "cargando" || estadoP.fase === "cargando") return null;
    const grupos = new Map<string, ProgramaFiltro[]>();
    if (estadoF.fase === "ok") for (const f of estadoF.datos.facultades) grupos.set(f, []);
    if (estadoP.fase === "ok") {
      for (const p of estadoP.datos.programas) grupos.set(p.facultad, [...(grupos.get(p.facultad) ?? []), { codigo: p.codigo, nombre: p.nombre }]);
    }
    return [...grupos.entries()].map(([facultad, programas]) => ({ facultad, programas }));
  }, [estadoF, estadoP]);
  const sel = resolverFiltro(seleccion, jerarquia).seleccion;

  // A name in the table updates the cards above and takes the view and the focus to them.
  const elegir = (s: SeleccionPoblacion) => {
    onSeleccion(s);
    requestAnimationFrame(() => {
      const el = document.getElementById(ID_CIFRAS);
      el?.scrollIntoView({ block: "start" });
      el?.focus({ preventScroll: true });
    });
  };

  return (
    <div className="space-y-5">
      <NeuralSelectorPoblacion
        idPrefijo="neural-fac" jerarquia={jerarquia} seleccion={sel} onSeleccion={onSeleccion}
        programaSinDatos={false} facultadSinDatos={false} sinPrograma={nivel === "facultad"}
      >
        <div>
          <span className={ETIQUETA_CAMPO}>Ver por</span>
          <Segmentado opciones={OPCIONES_NIVEL} valor={nivel} onCambio={setNivel} etiqueta="Ver por facultad o por programa" />
        </div>
      </NeuralSelectorPoblacion>
      {nivel === "facultad" ? (
        <Carga estado={estadoF} filas={5} alto="h-10">
          {(d) => (d.facultades.length === 0
            ? <Vacio titulo="Sin cifras por facultad">Aún no hay cifras por facultad publicadas.</Vacio>
            : <VistaFacultad datos={d} sel={sel} onElegir={elegir} />)}
        </Carga>
      ) : (
        <Carga estado={estadoP} filas={5} alto="h-10">
          {(d) => (d.programas.length === 0
            ? <Vacio titulo="Sin cifras por programa">Aún no hay cifras por programa publicadas.</Vacio>
            : <VistaPrograma datos={d} sel={sel} onElegir={elegir} />)}
        </Carga>
      )}
    </div>
  );
}

function textoCobertura(nivel: NivelVista, conDatos: number, total: number): string {
  if (conDatos === total) return `Hay cifras para las ${total} tareas.`;
  return `Hay cifras para ${conDatos} de ${total} tareas; en las demás no hay cifras para ${PALABRAS[nivel].art}.`;
}

function VistaFacultad({ datos, sel, onElegir }: { datos: DatosFacultades; sel: SeleccionPoblacion; onElegir: (s: SeleccionPoblacion) => void }) {
  const clave = datos.facultades.includes(sel.facultad) ? sel.facultad : null;
  const filas = useMemo(() => datos.facultades.map((f) => ({ clave: f, etiqueta: f, facultad: null })), [datos.facultades]);
  return (
    <Detalle
      nivel="facultad" tareas={datos.tareas} clave={clave} titulo={clave ?? ""} filas={filas}
      aviso={clave !== null ? null : sel.facultad === UCN ? FACULTAD_TEXTOS.elijaFacultad : llenar(FACULTAD_TEXTOS.sinDatosFacultad, { facultad: sel.facultad })}
      onElegir={(f) => onElegir({ facultad: f, programa: null, nombrePrograma: null })}
    />
  );
}

function VistaPrograma({ datos, sel, onElegir }: { datos: DatosProgramas; sel: SeleccionPoblacion; onElegir: (s: SeleccionPoblacion) => void }) {
  const elegido = datos.programas.find((p) => p.codigo === sel.programa) ?? null;
  const filas = useMemo(
    () => datos.programas.map((p) => ({ clave: p.codigo, etiqueta: etiquetaPrograma(p), facultad: p.facultad })),
    [datos.programas],
  );
  return (
    <Detalle
      nivel="programa" tareas={datos.tareas} clave={elegido?.codigo ?? null} titulo={elegido ? etiquetaPrograma(elegido) : ""} filas={filas}
      facultad={sel.facultad === UCN ? null : sel.facultad}
      aviso={elegido ? null : sel.programa === null ? FACULTAD_TEXTOS.elijaPrograma
        : llenar(FACULTAD_TEXTOS.sinDatosPrograma, { programa: `${sel.nombrePrograma ?? sel.programa} (${sel.programa})` })}
      onElegir={(c) => {
        const p = datos.programas.find((x) => x.codigo === c);
        if (p) onElegir({ facultad: p.facultad, programa: p.codigo, nombrePrograma: p.nombre });
      }}
    />
  );
}

// ---------------------------------------------------------------------------
// Tarjetas + comparación (comunes a los dos niveles)
// ---------------------------------------------------------------------------
interface FilaComparar { clave: string; etiqueta: string; facultad: string | null }

function Detalle({ nivel, tareas, clave, titulo, aviso, filas, facultad = null, onElegir }: {
  nivel: NivelVista; tareas: DatosTareaFacultad[]; clave: string | null; titulo: string; aviso: string | null;
  filas: FilaComparar[]; facultad?: string | null; onElegir: (c: string) => void;
}) {
  const w = PALABRAS[nivel];
  const conDatos = clave === null ? 0 : tareas.filter((t) => t.porGrupo.has(clave)).length;
  return (
    <>
      {clave !== null ? (
        <section id={ID_CIFRAS} tabIndex={-1} className="scroll-mt-24 space-y-3 focus:outline-none" aria-labelledby={`${ID_CIFRAS}-titulo`}>
          <div>
            <h2 id={`${ID_CIFRAS}-titulo`} className="text-lg font-semibold leading-7 text-[var(--portal-fg)]">{titulo}</h2>
            <p className="text-sm leading-6 text-[var(--portal-muted)]" aria-live="polite">{textoCobertura(nivel, conDatos, tareas.length)}</p>
          </div>
          <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
            {tareas.map((t) => <TarjetaTarea key={t.tarea} t={t} nivel={nivel} clave={clave} />)}
          </div>
        </section>
      ) : aviso ? <p role="status" className="max-w-3xl text-sm leading-6 text-[var(--portal-muted)]">{aviso}</p> : null}

      <section className={CARD} aria-label={`Comparar ${w.plural}`}>
        <Titulo nivel={2} sub={`Porcentaje de lo que ocurrió en cada ${nivel}. Cada columna mide algo distinto: compare ${w.plural} hacia abajo, no tareas hacia el lado. Pulse un nombre para ver su detalle arriba.`}>
          Comparar {w.todos}
        </Titulo>
        <TablaComparativa nivel={nivel} tareas={tareas} filas={filas} clave={clave} facultad={facultad} onElegir={onElegir} />
        <ul className="mt-3 space-y-1 text-xs leading-5 text-[var(--portal-muted)]">
          <li>«—» significa que la tarea no trae cifra para {w.art}. Bajo cada porcentaje va el número de personas de que sale; con menos de 10 se agrega la marca «pocos casos».</li>
          {tareas.filter((t) => t.alternativa && t.porGrupo.size > 0).map((t) => (
            <li key={t.tarea}>† {NOMBRE_CORTO[t.tarea]}: la evaluación principal no se calculó por {nivel}; se usa «{etiquetaEvaluacion(t.vista.variante, t.vista.etiqueta)}».</li>
          ))}
          {tareas.filter((t) => t.porGrupo.size === 0).map((t) => (
            <li key={t.tarea}>{NOMBRE_CORTO[t.tarea]}: todavía no se calcula por {nivel}{nivel === "facultad" ? " (solo por programa)" : ""}, por eso la columna está vacía («·»).</li>
          ))}
          <li>El largo de la barra de fondo compara {w.plural} dentro de la misma columna.</li>
        </ul>
      </section>
    </>
  );
}

function TarjetaTarea({ t, nivel, clave }: { t: DatosTareaFacultad; nivel: NivelVista; clave: string }) {
  const ficha = FICHA_SIMPLE[t.tarea];
  const ev = EVENTO_FACULTAD[t.tarea];
  const g = t.porGrupo.get(clave);
  const momento = momentoSimple(t.tarea, t.vista.variante, t.vista.corte_k);
  return (
    <article className="flex min-w-0 flex-col rounded-md border border-[var(--boveda-linea)] p-4" aria-label={NOMBRE_CORTO[t.tarea]}>
      <div className="flex flex-wrap items-center gap-2">
        <h3 className="text-sm font-semibold text-[var(--portal-fg)]">{NOMBRE_CORTO[t.tarea]}</h3>
        <Semaforo tarea={t.tarea} estado={t.estado} />
      </div>
      <p className="mt-2 text-sm leading-6 text-[var(--portal-muted)]">{ficha.resumen}</p>
      <div className="mt-3 flex-1">
        {g ? <Cifras g={g} t={t} nivel={nivel} /> : <SinDatos t={t} nivel={nivel} />}
      </div>
      <p className="mt-3 border-t border-[var(--boveda-linea)] pt-2 text-xs leading-5 text-[var(--portal-subtle)]">
        Qué se cuenta: {ev.evento}. Se mide {momento}.
        {t.alternativa ? ` Evaluación usada: ${etiquetaEvaluacion(t.vista.variante, t.vista.etiqueta)}.` : ""}
      </p>
    </article>
  );
}

function SinDatos({ t, nivel }: { t: DatosTareaFacultad; nivel: NivelVista }) {
  const caja = "rounded-md border border-dashed border-[var(--boveda-linea-fuerte)] px-3 py-3 text-sm leading-6 text-[var(--portal-muted)]";
  if (t.porGrupo.size === 0) {
    return (
      <div className={caja}>
        <p className="font-semibold text-[var(--portal-fg)]">Aún no calculado por {nivel}</p>
        <p>{nivel === "facultad"
          ? "Esta tarea por ahora se resume solo por programa. Sus resultados están en Modelos."
          : "Esta tarea por ahora no se calcula por programa. Sus resultados están en Modelos."}</p>
      </div>
    );
  }
  return (
    <div className={caja}>
      <p className="font-semibold text-[var(--portal-fg)]">Sin cifra</p>
      <p>{PALABRAS[nivel].Este} no tiene cifra en esta tarea.</p>
    </div>
  );
}

function Cifras({ g, t, nivel }: { g: GrupoTarea; t: DatosTareaFacultad; nivel: NivelVista }) {
  const ev = EVENTO_FACULTAD[t.tarea];
  const mostrarEsperada = t.pronostico === "confiable" || t.pronostico === "descriptivo";
  const io = intervaloObservada(g), ie = intervaloEsperada(g);
  const de = <span className="text-sm font-normal text-[var(--portal-subtle)]"> de {entero(g.n)} {g.n === 1 ? ev.unidad.replace(/s\b/g, "") : ev.unidad}</span>;
  return (
    <div className={`space-y-3 ${g.pocos_casos ? "[&_.cifra]:opacity-60" : ""}`}>
      {g.pocos_casos ? <PocosCasos /> : null}
      <div>
        <p className="text-xs font-medium text-[var(--portal-muted)]">Lo que ocurrió</p>
        <p className="cifra text-2xl font-semibold tabular-nums text-[var(--portal-fg)]">{pct(g.observada)}{de}</p>
        <p className="text-xs leading-5 text-[var(--portal-subtle)]">
          {io ? `Entre ${pct(io[0])} y ${pct(io[1])} (intervalo del 95 %). ` : ""}
          {g.eventos != null ? `${contar(g.eventos, "caso", "casos")}.` : ""}
        </p>
      </div>
      <div>
        <p className="text-xs font-medium text-[var(--portal-muted)]">Lo que anticipó el modelo</p>
        {mostrarEsperada && g.esperada != null ? (
          <>
            <p className="cifra text-2xl font-semibold tabular-nums text-[var(--portal-fg)]">{pct(g.esperada)}{de}</p>
            {ie ? <p className="text-xs leading-5 text-[var(--portal-subtle)]">Entre {pct(ie[0])} y {pct(ie[1])} (intervalo del 95 %).</p> : null}
            {g.observada != null ? <p className="text-xs leading-5 text-[var(--portal-subtle)]">Anticipó {lecturaBrecha(g.esperada, g.observada)}.</p> : null}
          </>
        ) : (
          <p className="text-sm leading-6 text-[var(--portal-muted)]">
            {t.pronostico === "no_confiable"
              ? `No se muestra: el modelo no es confiable para anticipar por ${nivel} en esta tarea.`
              : `No disponible: en esta tarea el modelo no entrega pronóstico por ${nivel}.`}
          </p>
        )}
      </div>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Tabla comparativa: filas = facultades o programas, columnas = T1 a T6 (lo que ocurrió)
// ---------------------------------------------------------------------------
function TablaComparativa({ nivel, tareas, filas, clave, facultad, onElegir }: {
  nivel: NivelVista; tareas: DatosTareaFacultad[]; filas: FilaComparar[]; clave: string | null; facultad: string | null; onElegir: (c: string) => void;
}) {
  const esPrograma = nivel === "programa";
  const [texto, setTexto] = useState("");
  const maximos = useMemo(
    () => tareas.map((t) => Math.max(0, ...[...t.porGrupo.values()].map((g) => g.observada ?? 0))),
    [tareas],
  );
  const visibles = useMemo(() => filtrarComparacion(filas, facultad, texto), [filas, facultad, texto]);
  return (
    <>
      {esPrograma ? (
        <div className="mb-3 max-w-md">
          <label htmlFor="neural-filtro-texto" className={ETIQUETA_CAMPO}>Buscar en la tabla</label>
          <input id="neural-filtro-texto" type="search" className={INPUT} value={texto} onChange={(e) => setTexto(e.target.value)} placeholder="Nombre o código" />
          <p className="mt-1 text-xs text-[var(--portal-muted)]" aria-live="polite">Se muestran {visibles.length} de {filas.length} programas{facultad ? ` (${facultad})` : ""}.</p>
        </div>
      ) : null}
      <TablaScroll etiqueta={`Porcentaje de lo que ocurrió por ${nivel} y tarea`}>
        <table className="w-full min-w-[40rem]">
          <caption className="sr-only">Porcentaje de lo que ocurrió en cada {nivel}, para cada una de las seis tareas</caption>
          <thead>
            <tr>
              <th scope="col" className={`${TH} sticky left-0 z-10 bg-[var(--portal-panel-strong)]`}>{esPrograma ? "Programa" : "Facultad"}</th>
              {esPrograma ? <th scope="col" className={`${TH} min-w-[10rem]`}>Facultad</th> : null}
              {tareas.map((t) => (
                <th key={t.tarea} scope="col" className="min-w-[8.5rem] px-3 py-2 text-left align-bottom">
                  <span className="block text-xs font-semibold text-[var(--portal-fg)]">{NOMBRE_CORTO[t.tarea]}{t.alternativa && t.porGrupo.size > 0 ? " †" : ""}</span>
                  <span className="block text-xs font-normal text-[var(--portal-muted)]">{EVENTO_FACULTAD[t.tarea].cabecera}</span>
                  <span className="block text-xs font-normal text-[var(--portal-subtle)]">
                    {momentoSimple(t.tarea, t.vista.variante, t.vista.corte_k)}
                  </span>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {visibles.length === 0 ? (
              <tr><td colSpan={tareas.length + 2} className={`${TD} text-[var(--portal-muted)]`}>Ningún {nivel} coincide con el filtro.</td></tr>
            ) : visibles.map((f) => {
              const activa = f.clave === clave;
              return (
                <tr key={f.clave} className={`${FILA} ${activa ? "bg-[var(--ucn-azul-suave)]" : ""}`}>
                  <th scope="row" className={`sticky left-0 z-10 min-w-[9.5rem] px-3 py-2 text-left text-sm font-normal sm:min-w-[13rem] ${activa ? "bg-[var(--ucn-azul-suave)]" : "bg-[var(--portal-panel-strong)]"}`}>
                    <button type="button" onClick={() => onElegir(f.clave)} aria-pressed={activa}
                      className="text-left text-[var(--portal-fg)] underline-offset-4 hover:underline focus-visible:outline focus-visible:outline-2 focus-visible:outline-[var(--ucn-azul-claro)]">
                      {f.etiqueta}
                    </button>
                  </th>
                  {esPrograma ? <td className={`${TD} min-w-[10rem] text-[var(--portal-muted)]`}>{f.facultad}</td> : null}
                  {tareas.map((t, i) => {
                    const g = t.porGrupo.get(f.clave);
                    const v = g?.observada;
                    const ancho = v != null && maximos[i] > 0 ? Math.round((v / maximos[i]) * 100) : 0;
                    return (
                      <td key={t.tarea} className={`${TD} whitespace-nowrap tabular-nums ${g?.pocos_casos ? "opacity-60" : ""}`}
                        style={v != null ? { background: `linear-gradient(90deg, color-mix(in srgb, ${COLOR_TAREA[t.tarea]} 30%, transparent) ${ancho}%, transparent ${ancho}%)` } : undefined}>
                        {v != null && g ? <>{pct(v)}<span className="block text-xs text-[var(--portal-subtle)]">de {entero(g.n)}{g.pocos_casos ? <> <PocosCasos /></> : null}</span></> : t.porGrupo.size === 0
                          ? <span className="text-[var(--portal-subtle)]" title={`Aún no calculado por ${nivel}`}>·<span className="sr-only"> aún no calculado por {nivel}</span></span>
                          : <span className="text-[var(--portal-subtle)]" title="Sin cifra">—<span className="sr-only"> sin cifra</span></span>}
                      </td>
                    );
                  })}
                </tr>
              );
            })}
          </tbody>
        </table>
      </TablaScroll>
      <div className="mt-2"><LeyendaPocosCasos /></div>
    </>
  );
}
