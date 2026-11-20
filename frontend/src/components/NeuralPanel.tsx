"use client";

// DAI Neural — panel del módulo: pestañas principales. Las ya visitadas siguen montadas (ocultas) para que
// las selecciones no se pierdan al cambiar de pestaña.
// Orden pensado como un relato para quien decide, en tres grupos: «Lo que pasó» (Histórico, Cohortes, Traslados), «Lo que viene»
// (Proyecciones) y «Cuánto confiar» (Modelos, Modelo por facultad, Calidad de los datos).
import { useCallback, useEffect, useState, type ReactNode } from "react";
import { flushSync } from "react-dom";

import { esCancelacion, neuralApi } from "../lib/neural";
import { escribirEnlace, leerEnlace } from "../lib/neuralEnlace";
import { ACCIONES_NEURAL, ENCABEZADO_NEURAL, PROPOSITO_PESTANA, TERMINOS_MODULO, llenar } from "../lib/neuralLenguaSimple";
import { NeuralAceptacion } from "./NeuralAceptacion";
import { NeuralCalidad } from "./NeuralCalidad";
import { NeuralCohortes } from "./NeuralCohortes";
import { NeuralFacultades } from "./NeuralFacultades";
import { NeuralLoQuePaso } from "./NeuralLoQuePaso";
import { NeuralLoQueViene } from "./NeuralLoQueViene";
import { NeuralModelos } from "./NeuralModelos";
import { AvisoSeccionSinPoblacion, SELECCION_UCN, UCN, type SeleccionPoblacion } from "./NeuralSelectorPoblacion";
import { NeuralTraslados } from "./NeuralTraslados";
import { AceptacionRevocadaContext, Insignia, Pestanas, type PestanaDef } from "./NeuralUI";

type Vista = "historico" | "proyeccion" | "modelos" | "facultad" | "cohortes" | "traslados" | "calidad";
const PASO = "Lo que pasó";
const VIENE = "Lo que viene";
const CONFIAR = "Cuánto confiar";
const PESTANAS: readonly PestanaDef<Vista>[] = [
  { id: "historico", label: "Histórico", grupo: PASO },
  { id: "cohortes", label: "Cohortes", grupo: PASO },
  { id: "traslados", label: "Traslados", grupo: PASO },
  { id: "proyeccion", label: "Proyecciones", grupo: VIENE },
  { id: "modelos", label: "Modelos", grupo: CONFIAR },
  { id: "facultad", label: "Modelo por facultad", grupo: CONFIAR },
  { id: "calidad", label: "Calidad de los datos", grupo: CONFIAR },
];
const PREFIJO = "neural";
// Build-time switch (see docs/github-pages.md); literal on purpose so the bundler folds it.
const MODO_PAGES = process.env.NEXT_PUBLIC_MODO === "pages";

/** "2026-11-19T10:00:00Z" -> "19-11-2026"; null if it does not have the expected shape. */
function fechaPublicacion(publicadoEn: string): string | null {
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(publicadoEn);
  return m ? `${m[3]}-${m[2]}-${m[1]}` : null;
}

/** Pages: publication date. If the request fails the line is omitted and nothing else is blocked. */
function usePublicadoEl(): string | null {
  const [fecha, setFecha] = useState<string | null>(null);
  useEffect(() => {
    if (!MODO_PAGES) return;
    const ctl = new AbortController();
    neuralApi.publicacion(ctl.signal)
      .then((p) => setFecha(fechaPublicacion(p.publicado_en)))
      .catch((e: unknown) => { if (!esCancelacion(e)) setFecha(null); });
    return () => ctl.abort();
  }, []);
  return fecha;
}
/** Pestañas que no usan la población elegida: lo dicen una vez arriba cuando hay una población distinta de Toda la UCN. */
const SIN_POBLACION: ReadonlySet<Vista> = new Set<Vista>(["modelos", "calidad"]);

export function NeuralPanel() {
  const publicadoEl = usePublicadoEl();
  const [vista, setVista] = useState<Vista>("historico");
  const [visitadas, setVisitadas] = useState<ReadonlySet<Vista>>(new Set<Vista>(["historico"]));
  // La población elegida (facultad y programa) se comparte entre «Histórico», «Proyecciones», «Cohortes» y «Traslados» (que abre el detalle del programa); «Modelo por facultad» la toma como valor inicial.
  const [seleccion, setSeleccion] = useState<SeleccionPoblacion>(SELECCION_UCN);
  const [aceptada, setAceptada] = useState(false);
  const [rechazada, setRechazada] = useState(false);
  const alAceptar = useCallback(() => { setRechazada(false); setAceptada(true); }, []);
  const volverALaPuerta = useCallback(() => { setRechazada(true); setAceptada(false); }, []);
  const cambiar = (v: Vista) => {
    setVista(v);
    setVisitadas((s) => (s.has(v) ? s : new Set(s).add(v)));
  };
  // Enlace directo: se lee una vez al montar (en la exportación estática no hay `window` al prerenderizar) y desde entonces la
  // dirección refleja la pestaña y la población con replaceState. Nada se escribe antes de leer, así el enlace sobrevive a la
  // casilla de aceptación y al PIN de Pages.
  const [enlaceLeido, setEnlaceLeido] = useState(false);
  useEffect(() => {
    const e = leerEnlace(window.location.search);
    const v = PESTANAS.find((p) => p.id === e.vista)?.id;
    if (v) {
      setVista(v);
      setVisitadas((s) => (s.has(v) ? s : new Set(s).add(v)));
    }
    if (e.facultad || e.programa) setSeleccion({ facultad: e.facultad ?? UCN, programa: e.programa, nombrePrograma: null });
    setEnlaceLeido(true);
  }, []);
  useEffect(() => {
    if (!enlaceLeido) return;
    const consulta = escribirEnlace({
      vista: vista === "historico" ? null : vista,
      facultad: seleccion.facultad === UCN ? null : seleccion.facultad,
      programa: seleccion.programa,
    });
    window.history.replaceState(window.history.state, "", window.location.pathname + consulta);
  }, [enlaceLeido, vista, seleccion.facultad, seleccion.programa]);
  const contenido: Record<Vista, () => ReactNode> = {
    historico: () => <NeuralLoQuePaso seleccion={seleccion} onSeleccion={setSeleccion} />,
    proyeccion: () => <NeuralLoQueViene seleccion={seleccion} onSeleccion={setSeleccion} />,
    modelos: () => <NeuralModelos onVerFacultades={() => cambiar("facultad")} />,
    facultad: () => <NeuralFacultades seleccion={seleccion} onSeleccion={setSeleccion} />,
    cohortes: () => <NeuralCohortes seleccion={seleccion} onSeleccion={setSeleccion} onVerTraslados={() => cambiar("traslados")} />,
    traslados: () => <NeuralTraslados seleccion={seleccion} onSeleccion={setSeleccion} />,
    calidad: () => <NeuralCalidad />,
  };
  return (
    <div className="space-y-4">
      <div>
        <p className="boveda-kicker">DAI Neural</p>
        <h1 className="portal-title mt-1 text-2xl font-bold text-[var(--portal-fg)]">{ENCABEZADO_NEURAL.titulo}</h1>
        <p className="mt-1 max-w-3xl text-sm leading-6 text-[var(--portal-muted)]">{ENCABEZADO_NEURAL.bajada}</p>
        {publicadoEl ? <p className="mt-1 text-xs text-[var(--portal-muted)]">{llenar(ACCIONES_NEURAL.publicadoEl, { fecha: publicadoEl })}.</p> : null}
        <div className="mt-2 flex flex-wrap items-center gap-2">
          <div className="flex flex-wrap gap-1.5" aria-label="Condiciones de uso del módulo">
            <Insignia tono="azul">Solo lectura</Insignia>
            <Insignia>Sin nombres ni listas de estudiantes</Insignia>
          </div>
          <details data-no-imprimir className="group min-w-0 text-sm">
            <summary className="cursor-pointer rounded-md px-1 py-3 font-semibold text-[var(--ucn-azul-claro)] focus-visible:outline focus-visible:outline-2 focus-visible:outline-[var(--ucn-azul-claro)]">
              Palabras que se usan en este módulo
            </summary>
            <dl className="mt-2 grid max-w-3xl gap-x-6 gap-y-2 rounded-md border border-[var(--boveda-linea)] px-3 py-2 md:grid-cols-2">
              {TERMINOS_MODULO.map((t) => (
                <div key={t.termino}>
                  <dt className="text-sm font-semibold text-[var(--portal-fg)]">{t.termino}</dt>
                  <dd className="text-sm leading-6 text-[var(--portal-muted)]">{t.definicion}</dd>
                </div>
              ))}
            </dl>
          </details>
          <div data-acciones-neural data-no-imprimir role="group" aria-label={ACCIONES_NEURAL.etiqueta} className="flex flex-wrap items-center gap-2 sm:ml-auto">
            <BotonCopiarEnlace />
            <button type="button" onClick={() => window.print()} className={BOTON_ACCION}>{ACCIONES_NEURAL.imprimir}</button>
          </div>
        </div>
      </div>
      {!aceptada ? (
        <NeuralAceptacion onAceptada={alAceptar} trasRechazo={rechazada} onReintentar={alAceptar} />
      ) : (
        <AceptacionRevocadaContext.Provider value={volverALaPuerta}>
          <div data-no-imprimir>
            <Pestanas pestanas={PESTANAS} activa={vista} onCambio={cambiar} etiqueta="Secciones de DAI Neural" prefijo={PREFIJO} />
          </div>
          <EncabezadoImpresion vista={vista} publicadoEl={publicadoEl} />
          {PESTANAS.map((p) =>
            visitadas.has(p.id) ? (
              <div
                key={p.id}
                role="tabpanel"
                id={`${PREFIJO}-panel-${p.id}`}
                aria-labelledby={`${PREFIJO}-tab-${p.id}`}
                hidden={vista !== p.id}
                className="space-y-4 pt-1"
              >
                <Proposito id={p.id} />
                {SIN_POBLACION.has(p.id) ? <AvisoSeccionSinPoblacion seleccion={seleccion} /> : null}
                {contenido[p.id]()}
              </div>
            ) : null,
          )}
        </AceptacionRevocadaContext.Provider>
      )}
    </div>
  );
}

const BOTON_ACCION =
  "inline-flex min-h-11 items-center rounded-md border border-[var(--boveda-linea)] px-3 text-sm font-medium text-[var(--portal-fg)] transition hover:bg-white/[0.04] focus-visible:outline focus-visible:outline-2 focus-visible:outline-[var(--ucn-azul-claro)]";

/** Hoy como «dd-mm-aaaa», el formato de fecha del módulo. */
function hoyDdMmAaaa(): string {
  const d = new Date();
  return `${String(d.getDate()).padStart(2, "0")}-${String(d.getMonth() + 1).padStart(2, "0")}-${d.getFullYear()}`;
}

/**
 * Solo en papel o PDF: qué pestaña es, de qué población y cuándo se imprimió (y en Pages, cuándo se publicaron los datos),
 * porque al imprimir se ocultan la cabecera, la ruta y la barra de pestañas. La población y la fecha se leen justo antes de
 * imprimir: la población es la que la pestaña muestra de verdad (su selector la deja en `data-poblacion-resuelta`), no la
 * elección cruda, que puede no existir en esa pestaña. Sin selector (p. ej. Traslados), la línea se omite.
 */
function EncabezadoImpresion({ vista, publicadoEl }: { vista: Vista; publicadoEl: string | null }) {
  const [datos, setDatos] = useState<{ fecha: string; poblacion: string | null }>({ fecha: "", poblacion: null });
  useEffect(() => {
    const leer = () => {
      const marca = document.querySelector(`#${PREFIJO}-panel-${vista} [data-poblacion-resuelta]`);
      const poblacion = SIN_POBLACION.has(vista) ? UCN : marca?.textContent || null;
      // flushSync: el navegador arma la impresión apenas termina `beforeprint`; el texto tiene que estar ya en el DOM.
      flushSync(() => setDatos({ fecha: hoyDdMmAaaa(), poblacion }));
    };
    window.addEventListener("beforeprint", leer);
    return () => window.removeEventListener("beforeprint", leer);
  }, [vista]);
  const pestana = PESTANAS.find((p) => p.id === vista)?.label ?? "";
  return (
    <div data-solo-imprimir className="text-sm leading-6">
      <p className="font-semibold">DAI Neural · {pestana}</p>
      {datos.poblacion ? <p>Población: {datos.poblacion}</p> : null}
      <p>
        {datos.fecha ? llenar(ACCIONES_NEURAL.impresoEl, { fecha: datos.fecha }) : ""}
        {publicadoEl ? `${datos.fecha ? " · " : ""}${llenar(ACCIONES_NEURAL.publicadoEl, { fecha: publicadoEl })}` : ""}
      </p>
    </div>
  );
}

/** Copia la dirección de la vista actual. Sin portapapeles (permiso negado o página no segura) pide copiarla a mano. */
function BotonCopiarEnlace() {
  const [aviso, setAviso] = useState<string | null>(null);
  useEffect(() => {
    if (!aviso) return;
    const t = window.setTimeout(() => setAviso(null), 4000);
    return () => window.clearTimeout(t);
  }, [aviso]);
  const copiar = () => {
    const portapapeles = typeof navigator !== "undefined" ? navigator.clipboard : undefined;
    if (!portapapeles?.writeText) {
      setAviso(ACCIONES_NEURAL.enlaceNoCopiado);
      return;
    }
    portapapeles.writeText(window.location.href).then(
      () => setAviso(ACCIONES_NEURAL.enlaceCopiado),
      () => setAviso(ACCIONES_NEURAL.enlaceNoCopiado),
    );
  };
  return (
    <>
      <button type="button" onClick={copiar} className={BOTON_ACCION}>{ACCIONES_NEURAL.copiarEnlace}</button>
      <span role="status" aria-live="polite" className="text-xs leading-5 text-[var(--portal-muted)]">{aviso ?? ""}</span>
    </>
  );
}

/** Una frase que dice para qué sirve la pestaña y cómo leerla (siempre arriba, antes de cualquier tabla o gráfico). */
function Proposito({ id }: { id: Vista }) {
  const t = PROPOSITO_PESTANA[id];
  return (
    <div className="max-w-3xl">
      <p className="text-base leading-7 text-[var(--portal-fg)]">{t.proposito}</p>
      <details className="mt-1 text-sm leading-6 text-[var(--portal-muted)]">
        <summary className="cursor-pointer py-2.5 font-semibold text-[var(--portal-fg)] focus-visible:outline focus-visible:outline-2 focus-visible:outline-[var(--ucn-azul-claro)]">
          {ENCABEZADO_NEURAL.comoLeerla}
        </summary>
        <p className="mt-1">{t.leer}</p>
      </details>
    </div>
  );
}
