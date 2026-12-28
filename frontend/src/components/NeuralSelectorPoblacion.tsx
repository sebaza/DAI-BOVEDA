"use client";

// Selector en cascada «Toda la UCN → facultad → programa», compartido por «Histórico» y «Proyecciones». La selección vive en el
// panel; cada pestaña conoce sus propios programas (la lista cambia entre una y otra) y nunca pide uno que no figura en su lista,
// así que no recibe un 404. Si el programa elegido no está en la pestaña activa, se muestra la facultad con una nota y la
// selección se conserva para la otra pestaña. Lo mismo con una facultad que la pestaña no trae: se muestra toda la UCN con una nota.
import { useEffect, useId, useMemo, useRef, useState, type KeyboardEvent, type ReactNode } from "react";

import type { FacultadFiltro, FiltroVista, ProgramaFiltro } from "../lib/neural";
import { normalizarBusqueda } from "../lib/neuralFormato";
import { BUSQUEDA_LIMITE, BUSQUEDA_MINIMA, UCN, buscarEnJerarquia, textoDeBusqueda, type OpcionBusqueda } from "../lib/neuralBusqueda";
import { SELECTOR_TEXTOS as TX, llenar } from "../lib/neuralLenguaSimple";
import { CARD, ETIQUETA_CAMPO, SELECT } from "./NeuralUI";

/** Lo que eligió la persona: la facultad («Toda la UCN» si ninguna) y, opcionalmente, un programa de esa facultad (código y nombre). */
export interface SeleccionPoblacion { facultad: string; programa: string | null; nombrePrograma: string | null }
export const SELECCION_UCN: SeleccionPoblacion = { facultad: UCN, programa: null, nombrePrograma: null };

export interface FiltroResuelto {
  /** Lo que se le pide al servidor (nunca un programa que la pestaña no lista). */
  filtro: FiltroVista;
  /** Nombre del programa elegido si la pestaña lo lista. */
  nombrePrograma: string | null;
  /** Hay un programa elegido pero esta pestaña no lo trae: se muestra la facultad. */
  programaSinDatos: boolean;
  /** Hay una facultad elegida pero esta pestaña no la trae: se muestra toda la UCN. */
  facultadSinDatos: boolean;
  /** Aún no se conoce la lista de la pestaña y hay algo elegido: se espera a conocerla antes de mostrar nada. */
  esperandoLista: boolean;
  /**
   * La selección tal como la pestaña la muestra y la usa para pedir datos: igual a la compartida, salvo que «Toda la UCN» con un
   * programa que la pestaña lista bajo una facultad se normaliza a esa facultad con el programa. Así selector, chip y datos coinciden.
   */
  seleccion: SeleccionPoblacion;
}

/**
 * Convierte la selección compartida en el filtro de ESTA pestaña. Sin la lista de la pestaña (`jerarquia` nula, antes de su primera
 * respuesta) pide toda la UCN, que existe siempre, para conocerla; con la lista, pide el programa solo si figura en ella y la
 * facultad solo si figura en ella.
 */
export function resolverFiltro(sel: SeleccionPoblacion, jerarquia: readonly FacultadFiltro[] | null): FiltroResuelto {
  if (jerarquia === null) {
    return { filtro: { facultad: null, programa: null }, nombrePrograma: null, programaSinDatos: false, esperandoLista: sel.facultad !== UCN || sel.programa !== null, facultadSinDatos: false, seleccion: sel };
  }
  // «Toda la UCN» con un programa (lo deja así «Otros programas» de Cohortes): si esta pestaña lista el programa, es el de su facultad.
  if (sel.facultad === UCN && sel.programa !== null) {
    const dueña = jerarquia.find((f) => f.facultad !== UCN && f.programas.some((p) => p.codigo === sel.programa));
    const p = dueña?.programas.find((x) => x.codigo === sel.programa);
    if (dueña && p) {
      return {
        filtro: { facultad: dueña.facultad, programa: p.codigo }, nombrePrograma: p.nombre, programaSinDatos: false, facultadSinDatos: false,
        esperandoLista: false, seleccion: { facultad: dueña.facultad, programa: p.codigo, nombrePrograma: p.nombre },
      };
    }
  }
  const facultadSinDatos = sel.facultad !== UCN && !jerarquia.some((f) => f.facultad === sel.facultad);
  const facultad = facultadSinDatos ? UCN : sel.facultad;
  // Sin la facultad en esta pestaña no se pide ningún programa: la nota de facultad ya explica que se muestra toda la UCN.
  const programa = sel.programa === null || facultadSinDatos ? null : jerarquia.flatMap((f) => f.programas).find((p) => p.codigo === sel.programa) ?? null;
  return {
    filtro: { facultad: facultad === UCN ? null : facultad, programa: programa ? programa.codigo : null },
    nombrePrograma: programa ? programa.nombre : null,
    programaSinDatos: sel.programa !== null && !facultadSinDatos && programa === null,
    facultadSinDatos,
    esperandoLista: false,
    seleccion: sel,
  };
}

// ---- Búsqueda: «ingenieria», «8616» o «comp» encuentran facultades y programas de toda la jerarquía, con o sin tildes ----
export { BUSQUEDA_LIMITE, BUSQUEDA_MINIMA, UCN, buscarEnJerarquia, normalizarBusqueda, type OpcionBusqueda };

/** Lets a tab that already lists the programmes filter that list with this box, instead of covering it with the floating one. */
export interface BusquedaControlada { texto: string; onTexto: (t: string) => void; onEnter: () => void; idLista: string }

const CLASE_BUSCADOR = "h-11 w-full min-w-0 rounded border border-[var(--boveda-linea-fuerte)] bg-[var(--boveda-madera)] px-3 text-sm text-slate-100 outline-none transition placeholder:text-slate-500 hover:border-white/20 focus:border-[var(--portal-cyan)]";

/** Height the floating list may take below the input, so its end stays on screen. */
const ALTO_LISTA = { min: 160, max: 288, margen: 12 };

const etiquetaPrograma = (p: ProgramaFiltro) => `${p.nombre} (${p.codigo})`;

/** Buscador (combobox) de facultades y programas de `jerarquia`; con `jerarquia` nula (aún cargando) avisa «Cargando…» en vez de «Sin coincidencias». */
export function BuscadorPoblacion({ idPrefijo, jerarquia, onSeleccion, onActivar, busqueda }: {
  idPrefijo: string;
  jerarquia: readonly FacultadFiltro[] | null;
  onSeleccion: (s: SeleccionPoblacion) => void;
  /** Se llama al enfocar el campo: la pestaña puede cargar entonces la lista que aún no tiene. */
  onActivar?: () => void;
  /** Controlled mode: no floating list, the text filters a list owned by the caller. */
  busqueda?: BusquedaControlada;
}) {
  const idLista = `${useId()}-lista`;
  const raiz = useRef<HTMLDivElement>(null);
  const [texto, setTexto] = useState("");
  const [abierta, setAbierta] = useState(false);
  const [activa, setActiva] = useState(0);
  const { opciones, total } = useMemo(() => buscarEnJerarquia(jerarquia, texto), [jerarquia, texto]);
  const buscando = textoDeBusqueda(texto).length >= BUSQUEDA_MINIMA;
  const visible = !busqueda && abierta && buscando;
  const entrada = useRef<HTMLInputElement>(null);
  const lista = useRef<HTMLUListElement>(null);
  const porTeclado = useRef(false);
  const [altoMaximo, setAltoMaximo] = useState(ALTO_LISTA.max);
  const idOpcion = (i: number) => `${idLista}-${i}`;

  // Un clic fuera cierra la lista.
  useEffect(() => {
    if (!abierta) return;
    const fuera = (e: PointerEvent) => { if (raiz.current && !raiz.current.contains(e.target as Node)) setAbierta(false); };
    document.addEventListener("pointerdown", fuera);
    return () => document.removeEventListener("pointerdown", fuera);
  }, [abierta]);

  // Keyboard moves keep the active option in sight by scrolling only the list. Never on hover, and never the page:
  // scrolling under the pointer would move the option away while it is being clicked.
  useEffect(() => {
    if (!porTeclado.current) return;
    porTeclado.current = false;
    const ul = lista.current;
    const li = document.getElementById(`${idLista}-${activa}`);
    if (!ul || !li) return;
    if (li.offsetTop < ul.scrollTop) ul.scrollTop = li.offsetTop;
    else if (li.offsetTop + li.offsetHeight > ul.scrollTop + ul.clientHeight) ul.scrollTop = li.offsetTop + li.offsetHeight - ul.clientHeight;
  }, [activa, idLista]);

  useEffect(() => {
    if (!visible) return;
    const medir = () => {
      const abajo = entrada.current?.getBoundingClientRect().bottom ?? 0;
      const espacio = (window.visualViewport?.height ?? window.innerHeight) - abajo - ALTO_LISTA.margen;
      setAltoMaximo(Math.round(Math.min(ALTO_LISTA.max, Math.max(ALTO_LISTA.min, espacio))));
    };
    medir();
    window.addEventListener("resize", medir);
    return () => window.removeEventListener("resize", medir);
  }, [visible, texto]);

  function elegir(o: OpcionBusqueda) {
    onSeleccion(o.tipo === "facultad"
      ? { facultad: o.facultad, programa: null, nombrePrograma: null }
      : { facultad: o.facultad, programa: o.programa.codigo, nombrePrograma: o.programa.nombre });
    setTexto("");
    setAbierta(false);
    setActiva(0);
  }

  function alTeclear(e: KeyboardEvent<HTMLInputElement>) {
    if (busqueda) {
      if (e.key === "Enter") { e.preventDefault(); busqueda.onEnter(); }
      else if (e.key === "Escape") { e.preventDefault(); busqueda.onTexto(""); }
      return;
    }
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      if (!buscando || opciones.length === 0) return;
      e.preventDefault();
      if (!abierta) { setAbierta(true); return; }
      const paso = e.key === "ArrowDown" ? 1 : -1;
      porTeclado.current = true;
      setActiva((a) => (a + paso + opciones.length) % opciones.length);
    } else if (e.key === "Enter") {
      if (visible && opciones[activa]) { e.preventDefault(); elegir(opciones[activa]); }
    } else if (e.key === "Escape") {
      if (visible) { e.preventDefault(); setAbierta(false); }
    } else if (e.key === "Tab") {
      setAbierta(false);
    }
  }

  const aviso = !buscando ? "" : jerarquia === null ? TX.buscadorCargando : total === 0 ? llenar(TX.buscadorSinResultados, { texto: texto.trim() })
    : total === 1 ? TX.buscadorUnResultado : llenar(TX.buscadorResultados, { n: String(total) });
  return (
    <div ref={raiz} className="relative min-w-0 sm:max-w-md">
      <label htmlFor={`${idPrefijo}-buscar`} className={ETIQUETA_CAMPO}>{TX.buscador}</label>
      <input
        ref={entrada} id={`${idPrefijo}-buscar`} type={busqueda ? "search" : "text"} autoComplete="off" spellCheck={false}
        {...(busqueda ? { "aria-controls": busqueda.idLista } : {
          role: "combobox", "aria-expanded": visible, "aria-controls": idLista, "aria-autocomplete": "list" as const, "aria-haspopup": "listbox" as const,
          "aria-activedescendant": visible && opciones.length > 0 ? idOpcion(activa) : undefined,
        })}
        placeholder={TX.buscadorAyuda} value={busqueda ? busqueda.texto : texto}
        className={CLASE_BUSCADOR}
        onChange={(e) => {
          if (busqueda) { busqueda.onTexto(e.target.value); return; }
          setTexto(e.target.value); setAbierta(true); setActiva(0);
          if (lista.current) lista.current.scrollTop = 0;
        }}
        onFocus={() => { setAbierta(true); onActivar?.(); }} onKeyDown={alTeclear}
      />
      <div role="status" aria-live="polite" className="sr-only">{aviso}</div>
      {visible ? (
        <div style={{ maxHeight: altoMaximo }} className="absolute left-0 right-0 z-20 mt-1 flex flex-col overflow-hidden rounded border border-[var(--boveda-linea-fuerte)] bg-[var(--boveda-madera)] shadow-lg">
          <ul ref={lista} id={idLista} role="listbox" aria-label={TX.buscador} className="relative m-0 min-h-0 list-none overflow-y-auto p-0">
            {opciones.map((o, i) => (
              <li
                key={o.tipo === "facultad" ? `f-${o.facultad}` : `p-${o.facultad}-${o.programa.codigo}`}
                id={idOpcion(i)} role="option" aria-selected={i === activa}
                className={`min-h-11 cursor-pointer break-words px-3 py-2 text-sm text-slate-100 ${i === activa ? "bg-white/10" : "hover:bg-white/5"}`}
                onMouseDown={(e) => e.preventDefault()} onMouseEnter={() => setActiva(i)} onClick={() => elegir(o)}
              >
                {o.tipo === "facultad" ? (
                  <>
                    <span className="block font-semibold">{o.facultad}</span>
                    <span className="block text-xs text-[var(--portal-muted)]">{TX.buscadorFacultad}</span>
                  </>
                ) : (
                  <>
                    <span className="block">{etiquetaPrograma(o.programa)}</span>
                    <span className="block text-xs text-[var(--portal-muted)]">{o.facultad}</span>
                  </>
                )}
              </li>
            ))}
          </ul>
          {total === 0 ? <p className="m-0 px-3 py-3 text-sm text-[var(--portal-muted)]">{aviso}</p> : null}
          {total > opciones.length ? (
            <p className="m-0 border-t border-[var(--boveda-linea)] px-3 py-2 text-xs text-[var(--portal-muted)]">
              {llenar(TX.buscadorMas, { n: String(total - opciones.length) })}
            </p>
          ) : null}
        </div>
      ) : null}
    </div>
  );
}

/** Una línea arriba de una pestaña que no usa la población elegida; con Toda la UCN no se muestra (sería ruido). */
export function AvisoSeccionSinPoblacion({ seleccion }: { seleccion: SeleccionPoblacion }) {
  if (seleccion.facultad === UCN && seleccion.programa === null) return null;
  return <p className="max-w-3xl text-xs leading-5 text-[var(--portal-muted)]">{TX.seccionSinPoblacion}</p>;
}

export function NeuralSelectorPoblacion({ idPrefijo, jerarquia, seleccion, onSeleccion, programaSinDatos, facultadSinDatos, sinPrograma, busqueda, children }: {
  /** Hides the programme list (a tab showing faculties only). */
  sinPrograma?: boolean;
  /** Passed to the search box; it also starts unfolded on phones, because the list it filters is on screen. */
  busqueda?: BusquedaControlada;
  idPrefijo: string;
  jerarquia: readonly FacultadFiltro[] | null;
  seleccion: SeleccionPoblacion;
  onSeleccion: (s: SeleccionPoblacion) => void;
  programaSinDatos: boolean;
  facultadSinDatos: boolean;
  children?: ReactNode;
}) {
  const facultades = (jerarquia ?? []).map((f) => f.facultad);
  if (!facultades.includes(UCN)) facultades.unshift(UCN);
  if (!facultades.includes(seleccion.facultad)) facultades.push(seleccion.facultad);
  const programas = jerarquia?.find((f) => f.facultad === seleccion.facultad)?.programas ?? [];
  const valorPrograma = seleccion.programa !== null && programas.some((p) => p.codigo === seleccion.programa) ? seleccion.programa : "";
  // La población que esta pestaña muestra de verdad (no la elección cruda): la lee el encabezado de impresión del panel.
  const programaVisible = sinPrograma ? undefined : programas.find((p) => p.codigo === valorPrograma);
  const poblacionResuelta = jerarquia === null
    ? null
    : facultadSinDatos
      ? UCN
      : programaVisible
        ? `${seleccion.facultad} · ${programaVisible.nombre} (${programaVisible.codigo})`
        : seleccion.facultad;
  // On a phone the controls start folded, showing the current population, so the first figure is not pushed down.
  const [plegado, setAbierto] = useState<boolean | null>(null);
  const abierto = plegado ?? busqueda !== undefined;
  return (
    <section className={`${CARD} space-y-3`} aria-label={TX.etiqueta}>
      {poblacionResuelta ? <span hidden data-poblacion-resuelta>{poblacionResuelta}</span> : null}
      <button
        type="button" aria-expanded={abierto} aria-controls={`${idPrefijo}-controles`} onClick={() => setAbierto(!abierto)}
        className="flex min-h-11 w-full items-center justify-between gap-2 text-left text-sm sm:hidden"
      >
        <span className="min-w-0"><span className="text-[var(--portal-muted)]">{TX.poblacion}: </span><b className="font-semibold text-[var(--portal-fg)]">{poblacionResuelta ?? seleccion.facultad}</b></span>
        <span className="shrink-0 font-semibold text-[var(--ucn-azul-claro)]">{abierto ? TX.cerrar : TX.cambiar}</span>
      </button>
      <div id={`${idPrefijo}-controles`} className={`${abierto ? "flex" : "hidden"} flex-wrap items-end gap-3 sm:flex`}>
        <div className="w-full min-w-0 sm:w-[26rem]">
          <BuscadorPoblacion idPrefijo={idPrefijo} jerarquia={jerarquia} onSeleccion={onSeleccion} busqueda={busqueda} />
        </div>
        <div className="min-w-0 flex-1 basis-56 sm:max-w-xs">
          <label htmlFor={`${idPrefijo}-facultad`} className={ETIQUETA_CAMPO}>{TX.facultad}</label>
          <select
            id={`${idPrefijo}-facultad`} className={`${SELECT} min-h-11`} value={seleccion.facultad}
            onChange={(e) => onSeleccion({ facultad: e.target.value, programa: null, nombrePrograma: null })}
          >
            {facultades.map((f) => <option key={f} value={f}>{f}</option>)}
          </select>
        </div>
        {!sinPrograma && seleccion.facultad !== UCN && programas.length > 0 ? (
          <div className="min-w-0 flex-1 basis-56 sm:max-w-md">
            <label htmlFor={`${idPrefijo}-programa`} className={ETIQUETA_CAMPO}>{TX.programa}</label>
            <select
              id={`${idPrefijo}-programa`} className={`${SELECT} min-h-11`} value={valorPrograma}
              onChange={(e) => {
                const p = programas.find((x) => x.codigo === e.target.value);
                onSeleccion({ facultad: seleccion.facultad, programa: p ? p.codigo : null, nombrePrograma: p ? p.nombre : null });
              }}
            >
              <option value="">{TX.todaFacultad}</option>
              {programas.map((p) => <option key={p.codigo} value={p.codigo}>{etiquetaPrograma(p)}</option>)}
            </select>
          </div>
        ) : null}
        {children}
      </div>
      {facultadSinDatos ? (
        <p role="status" className="max-w-3xl text-xs leading-5 text-[var(--portal-muted)]">
          {llenar(TX.sinDatosFacultad, { facultad: seleccion.facultad })}
        </p>
      ) : null}
      {programaSinDatos ? (
        <p role="status" className="max-w-3xl text-xs leading-5 text-[var(--portal-muted)]">
          {llenar(seleccion.facultad === UCN ? TX.sinDatosProgramaUcn : TX.sinDatosPrograma, { programa: seleccion.nombrePrograma ?? seleccion.programa ?? "El programa elegido" })}
        </p>
      ) : null}
    </section>
  );
}
