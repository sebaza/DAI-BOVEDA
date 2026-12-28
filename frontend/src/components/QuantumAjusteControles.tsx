"use client";

// Controles de un ajuste de DAI Quantum (valor, deslizador, referencia histórica y momento de aplicación). Los usan el ajuste principal de cada variable
// y los ajustes adicionales por destino. Cada palanca numérica es un deslizador nativo (`input type="range"`) con su valor editable al lado, así que Tab,
// las flechas y el teclado numérico funcionan sin código aparte. Presentacional.
import { useEffect, useId, useRef, useState, type ReactNode } from "react";

import { AFECTA_A, formatoCifra, type AfectaA, type PalancaDescriptor, type ReferenciaHistorica, type TipoPalanca, type UnidadPalanca } from "../lib/quantum";
import {
  admiteAfecta, admiteReferencia, ajustarAnio, alcanceDeLaPalanca, bandaObservada, configDeslizador, estaActiva, indiceTramo, limitesValor, opcionesReferencia, parteEliminacionTexto, textoLectura,
  textoReferenciaActiva, tramosVacantes, valorDeTramo, valorDeslizador, valorNumerico, type ParteAjuste,
} from "../lib/quantumPalancas";
import { lineaResumen } from "../lib/quantumAjustesVista";
import { useMovimiento } from "../lib/useMovimiento";
import { QUANTUM_TEXTOS } from "../lib/quantumTextos";
import { AyudaIcono } from "./AyudaIcono";
import { BOTON, INPUT, SELECT } from "./NeuralUI";
import { SimuladorPliegue } from "./SimuladorPliegue";

const TX = QUANTUM_TEXTOS.palancas;
/** Desde este porcentaje de egresados que ya se titulan, subir la variable casi no cambia el resultado. */
const TITULACION_ALTA = 85;
export type ParcheParte = Partial<ParteAjuste>;

export const textoPaso = (n: number): string => TX.vacantesUnidad.replace("{signo}", n > 0 ? "+" : "−").replace("{n}", formatoCifra(Math.abs(n)));

export interface PropsAjusteControles {
  tipo: TipoPalanca;
  /** Descriptor de la variable para toda la UCN (rango, unidades, supuesto de efecto). */
  d: PalancaDescriptor;
  e: ParteAjuste;
  /** Descriptor de la variable para el alcance del ajuste (tasa base, franja, tramos, tope en personas); `null` mientras se carga. */
  dAlcance: PalancaDescriptor | null;
  /** Descriptor que se usa para la tasa y la franja mientras `dAlcance` se carga (el del alcance de la vista). */
  dRespaldo?: PalancaDescriptor | null;
  grupal: boolean;
  anios: readonly number[];
  /** Cómo se llama el alcance del ajuste en la lectura de la tasa. */
  nombreAlcance: string;
  /** Nombre accesible de los controles; con destino incluye el destino («Retención de primer año · Facultad de Medicina»). */
  nombre: string;
  /** Lo que se muestra como título del ajuste, a la izquierda de los controles de valor. */
  encabezado: ReactNode;
  pasos: readonly number[] | null;
  /** Los datos del destino se están pidiendo: vacantes espera sus tramos. */
  cargando?: boolean;
  error: string | null;
  deshabilitado: boolean;
  /** Texto que explica por qué el ajuste está bloqueado (vacantes frente a matrícula nueva), o `null`. */
  bloqueo: string | null;
  onCambio: (p: ParcheParte) => void;
  /** Botones propios del ajuste (cambiar destino, quitar), junto al título. */
  acciones?: ReactNode;
  /** Identificador del grupo de controles: la ficha del escenario lo usa para llevar el foco hasta aquí. */
  idAjuste?: string;
}

export function AjusteControles({ tipo, d, e, dAlcance, dRespaldo = null, grupal, anios, nombreAlcance, nombre, encabezado, pasos, cargando = false, error, deshabilitado, bloqueo, onCambio, acciones, idAjuste }: PropsAjusteControles) {
  const id = useId();
  const esVacantes = tipo === "vacantes";
  // D142: planta académica y honorarios por hora explican en un ⓘ qué mueven y qué no.
  const ayudaCosto = (TX.costos.ayuda as Partial<Record<TipoPalanca, string>>)[tipo] ?? (TX.estado.ayuda as Partial<Record<TipoPalanca, string>>)[tipo];
  const sinVacantes = esVacantes && pasos === null && !cargando;
  const numero = valorNumerico(e.valor);
  const referencia = e.referencia ?? null;
  const activa = estaActiva(e);
  // Tasa y franja observada del alcance del ajuste; sin él (se está cargando) valen las de la vista, o las de toda la UCN.
  const dv = dAlcance ?? dRespaldo ?? d;
  const historico = dv.historico ?? null;
  const conSelector = admiteReferencia(dv) || referencia !== null;
  // D141: Retención y Salida posterior pueden actuar sobre una sola salida; entonces no hay referencia histórica ni franja observada (la historia guarda las dos juntas).
  const conAfecta = admiteAfecta(tipo);
  const afecta: AfectaA = conAfecta ? (e.afecta ?? "ambas") : "ambas";
  const unaSalida = afecta !== "ambas";
  const parteEliminacion = unaSalida ? parteEliminacionTexto(dv) : null;
  // Titulación: sin titulados medibles en el alcance el servidor deja fuera la variable; con un valor ya puesto, se puede dejar en 0.
  const noMedible = tipo === "titulacion" && dv.medible === false;
  const limites = e.unidad === "absoluto" ? (dAlcance ? limitesValor(dAlcance, e.unidad) : null) : limitesValor(d, e.unidad);
  const alcance = dAlcance ? alcanceDeLaPalanca(dAlcance, grupal) : null;
  // Vacantes y matrícula nueva no se combinan en las mismas carreras (`bloqueoIngreso`): con la otra activa sobre ellas, este ajuste queda inactivo y lo dice.
  const bloqueada = bloqueo !== null;
  const desactivado = deshabilitado || sinVacantes || bloqueada || noMedible || (esVacantes && cargando);
  // Con una referencia elegida, el valor lo fija la historia: el campo y el deslizador quedan inactivos.
  const sinEditar = desactivado || referencia !== null;
  const linea = lineaResumen({ d, dv, valor: numero, unidad: e.unidad, referencia, limites: esVacantes ? null : limites, nombreAlcance, afecta });
  // Titulación keeps its full explanation behind an ⓘ instead of only in the tooltip.
  const lineaConAyuda = tipo === "titulacion" && linea.detalle !== "";
  const descrito = [error ? `${id}-error` : "", alcance ? `${id}-alc` : "", sinVacantes ? `${id}-nodisp` : "", bloqueada ? `${id}-bloq` : "", linea.texto ? `${id}-res` : "", linea.texto && lineaConAyuda ? `${id}-resdet` : "", noMedible ? `${id}-nomed` : "",
    conSelector ? `${id}-refayuda` : ""].filter(Boolean).join(" ") || undefined;
  // Deslizador: el mismo rango y paso que el campo numérico; en vacantes recorre el índice de sus tramos.
  const tramos = esVacantes && pasos ? tramosVacantes(pasos) : null;
  const cfg = esVacantes ? null : configDeslizador(limites, e.unidad);
  const lectura = referencia ? textoReferenciaActiva(tipo, referencia) : esVacantes ? (numero === 0 ? TX.sinCambio : textoPaso(numero)) : textoLectura(numero, e.unidad);
  const banda = unaSalida ? null : bandaObservada(historico, cfg);
  const rangoDeslizador = tramos
    ? { min: 0, max: tramos.length - 1, paso: 1, valor: indiceTramo(e.valor, tramos), cero: tramos.indexOf(0) / Math.max(1, tramos.length - 1) }
    : cfg ? { min: cfg.min, max: cfg.max, paso: cfg.paso, valor: valorDeslizador(e.valor, cfg), cero: cfg.cero } : null;
  const alCambiarDeslizador = (v: number) => onCambio({ valor: tramos ? valorDeTramo(v, tramos) : String(v) });
  const exacto = TX.valorExacto.replace("{nombre}", nombre);
  const dejarEnCero = TX.dejarEnCero.replace("{nombre}", nombre);
  return (
    <div role="group" id={idAjuste} tabIndex={idAjuste ? -1 : undefined} aria-label={nombre} className="space-y-1.5 focus:outline-none focus-visible:outline focus-visible:outline-2 focus-visible:outline-[var(--ucn-azul-claro)]">
      <div className="flex flex-wrap items-center justify-between gap-x-2 gap-y-1">
        <div className="flex min-w-0 flex-wrap items-center gap-1.5">
        <p className="flex min-w-0 flex-wrap items-center gap-1.5 text-sm font-semibold text-[var(--portal-fg)]">
          <label htmlFor={rangoDeslizador ? `${id}-s` : `${id}-v`}>{encabezado}</label>
          {d.supuesto_efecto ? <AyudaIcono nombre={`${nombre}, supuesto de efecto`} texto={TX.supuestoEfecto} /> : null}
          {ayudaCosto ? <AyudaIcono nombre={nombre} texto={ayudaCosto} /> : null}
          {alcance ? <span id={`${id}-alc`} className="text-sm font-normal text-[var(--portal-muted)]">{alcance}</span> : null}
        </p>
        {acciones}
        </div>
        <div className="flex items-center gap-1.5">
          {esVacantes ? (
            <select id={`${id}-v`} className={`${SELECT} !w-32`} disabled={desactivado} value={e.valor} aria-label={exacto} aria-describedby={descrito} aria-invalid={error ? true : undefined}
              onChange={(ev) => onCambio({ valor: ev.target.value })}>
              <option value="0">{TX.sinCambio}</option>
              {(pasos ?? []).map((n) => <option key={n} value={String(n)}>{textoPaso(n)}</option>)}
            </select>
          ) : (
            <>
              <input id={`${id}-v`} className={`${INPUT} !w-[4.5rem] !px-2 text-right tabular-nums`} type="number" inputMode="decimal" step={e.unidad === "pp" ? 0.5 : 1} min={limites?.min} max={limites?.max}
                disabled={sinEditar} value={e.valor} aria-label={exacto} aria-describedby={descrito} aria-invalid={error ? true : undefined} onChange={(ev) => onCambio({ valor: ev.target.value })} />
              {d.unidades.length > 1 ? (
                <select id={`${id}-u`} className={`${SELECT} !w-24`} disabled={sinEditar} value={e.unidad} aria-label={TX.unidad} onChange={(ev) => onCambio({ unidad: ev.target.value as UnidadPalanca })}>
                  {d.unidades.map((u) => <option key={u} value={u}>{TX.unidades[u as UnidadPalanca]}</option>)}
                </select>
              ) : <span className="text-sm text-[var(--portal-muted)]">{TX.unidades[e.unidad]}</span>}
            </>
          )}
        </div>
      </div>
      <div className="flex items-center gap-2">
        {rangoDeslizador ? (
          <div className="relative h-6 min-w-0 flex-1">
            <input id={`${id}-s`} type="range" className="absolute inset-0 h-6 w-full cursor-pointer accent-[var(--ucn-azul-claro)] disabled:cursor-not-allowed disabled:opacity-50" disabled={sinEditar}
              min={rangoDeslizador.min} max={rangoDeslizador.max} step={rangoDeslizador.paso} value={rangoDeslizador.valor} aria-valuetext={lectura} aria-describedby={descrito}
              aria-invalid={error ? true : undefined} onChange={(ev) => alCambiarDeslizador(Number(ev.target.value))} />
            {banda ? (
              <span aria-hidden="true"
                className={`pointer-events-none absolute top-2 h-2 rounded-sm border border-[var(--ucn-azul-claro)] ${historico?.poco_firme ? "border-dashed bg-transparent opacity-60" : "bg-[var(--ucn-azul-claro)] opacity-30"}`}
                style={{ left: `calc(${banda.izquierda * 100}% + ${8 - 16 * banda.izquierda}px)`, width: `calc(${banda.ancho * 100}% - ${16 * banda.ancho}px)` }} />
            ) : null}
            <span aria-hidden="true" className="pointer-events-none absolute top-1 h-4 w-px bg-[var(--portal-muted)] opacity-70" style={{ left: `calc(${rangoDeslizador.cero * 100}% + ${8 - 16 * rangoDeslizador.cero}px)` }} />
          </div>
        ) : <div className="min-w-0 flex-1" />}
        <button type="button" disabled={(desactivado && !noMedible) || deshabilitado || !activa} tabIndex={activa ? 0 : -1} aria-hidden={activa ? undefined : true} aria-label={dejarEnCero} title={dejarEnCero}
          className={`${BOTON} !h-8 !w-8 shrink-0 !px-0 ${activa ? "" : "invisible"}`} onClick={() => onCambio({ valor: "0", referencia: null })}>0</button>
      </div>
      {!linea.texto ? null : lineaConAyuda ? (
        <div className="flex flex-wrap items-center gap-x-1">
          <p id={`${id}-res`} aria-live="polite" title={linea.detalle} className="text-sm tabular-nums text-[var(--portal-muted)]">{linea.texto}</p>
          <AyudaIcono nombre={`${nombre}, titulados`} texto={linea.detalle} idTexto={`${id}-resdet`} />
        </div>
      ) : (
        <p id={`${id}-res`} aria-live="polite" title={linea.detalle} className="text-sm tabular-nums text-[var(--portal-muted)]">
          <span aria-hidden="true">{linea.texto}</span><span className="sr-only">{linea.detalle || linea.texto}</span>
        </p>
      )}
      {conAfecta || conSelector ? (
        // Opens by itself when one of its options is set or the variable has an error.
        <SimuladorPliegue titulo={QUANTUM_TEXTOS.simulador.opciones[conAfecta && conSelector ? "ambas" : conAfecta ? "afecta" : "referencia"]} senal={unaSalida || referencia !== null || error ? `${afecta}|${referencia ?? ""}|${error ?? ""}` : ""}>
        {conAfecta ? (
          <div className="flex flex-wrap items-center gap-1.5">
            <label htmlFor={`${id}-af`} className="shrink-0 text-xs font-medium text-slate-400">{TX.afecta.etiqueta}</label>
            <select id={`${id}-af`} className={`${SELECT} min-w-0 flex-1`} disabled={desactivado} value={afecta} aria-describedby={`${id}-afayuda`}
              onChange={(ev) => onCambio({ afecta: ev.target.value as AfectaA })}>
              {AFECTA_A.map((a) => <option key={a} value={a}>{TX.afecta.opciones[a]}</option>)}
            </select>
            <AyudaIcono nombre={`${nombre}, ${TX.afecta.etiqueta}`} texto={TX.afecta.ayuda[tipo as "retencion_primer_anio" | "salida_posterior"]} idTexto={`${id}-afayuda`} />
          </div>
        ) : null}
        {parteEliminacion ? <p className="text-sm tabular-nums text-[var(--portal-muted)]">{parteEliminacion}</p> : null}
        {conSelector ? (
          <div className="flex flex-wrap items-center gap-1.5">
              <label htmlFor={`${id}-r`} className="shrink-0 text-xs font-medium text-slate-400">{TX.referencia.etiqueta}</label>
              <select id={`${id}-r`} className={`${SELECT} min-w-0 flex-1`} disabled={desactivado || unaSalida} value={referencia ?? ""} aria-describedby={unaSalida ? `${id}-sinref ${id}-refayuda` : `${id}-refayuda`}
                onChange={(ev) => onCambio({ referencia: (ev.target.value || null) as ReferenciaHistorica | null, valor: "0" })}>
                {opcionesReferencia().map((o) => <option key={o.valor} value={o.valor}>{o.texto}</option>)}
              </select>
              <AyudaIcono nombre={`${nombre}, ${TX.referencia.etiqueta}`} texto={`${TX.referencia.ayuda} ${TX.referencia.ayudaDetalle}`} idTexto={`${id}-refayuda`} />
          </div>
        ) : null}
        {conSelector && unaSalida ? <p id={`${id}-sinref`} className="text-sm text-[var(--portal-muted)]">{TX.afecta.sinReferencia.replace("{opcion}", TX.afecta.opciones[afecta])}</p> : null}
        </SimuladorPliegue>
      ) : null}
      {tipo === "titulacion" && !noMedible ? <p className="text-sm text-[var(--portal-muted)]">{TX.titulacion.efecto}{(dv.base ?? 0) >= TITULACION_ALTA ? ` ${TX.titulacion.pocoMargen}` : ""}</p> : null}
      {noMedible ? <p id={`${id}-nomed`} className="text-sm text-[var(--portal-muted)]">{TX.titulacion.noMedible}</p> : null}
      {cargando && esVacantes ? <p className="text-sm text-[var(--portal-muted)]">{TX.ajustes.cargandoDestino}</p> : null}
      {sinVacantes ? <p id={`${id}-nodisp`} className="text-sm text-[var(--portal-muted)]">{TX.vacantesNoDisponible}</p> : null}
      {bloqueada ? <p id={`${id}-bloq`} title={TX.bloqueoIngresoMotivo} className="text-sm text-[var(--portal-muted)]">{bloqueo}<span className="sr-only"> {TX.bloqueoIngresoMotivo}</span></p> : null}
      <Plegable abierto={activa && !sinVacantes}><Aplicacion id={id} e={e} anios={anios} deshabilitado={deshabilitado} onCambio={onCambio} /></Plegable>
      {error ? <p id={`${id}-error`} role="alert" className="text-sm font-medium text-ucn-tierra-clara">{error}</p> : null}
    </div>
  );
}

/** Despliega su contenido al abrirse y lo pliega al cerrarse; sigue montado durante el pliegue para que no haya salto. */
function Plegable({ abierto, children }: { abierto: boolean; children: ReactNode }) {
  const m = useMovimiento();
  const ref = useRef<HTMLDivElement>(null);
  const primera = useRef(true);
  const [montado, setMontado] = useState(abierto);
  useEffect(() => {
    if (primera.current) { primera.current = false; return; }
    if (abierto) { setMontado(true); m.expandir(ref.current); } else m.colapsar(ref.current, () => setMontado(false));
  }, [abierto, m]);
  return abierto || montado ? <div ref={ref}>{children}</div> : null;
}

function Aplicacion({ id, e, anios, deshabilitado, onCambio }: { id: string; e: ParteAjuste; anios: readonly number[]; deshabilitado: boolean; onCambio: (p: ParcheParte) => void }) {
  const selectorAnio = (sufijo: string, etiqueta: string, valor: number | null, cambiar: (n: number) => ParcheParte) => (
    <div className="flex items-center gap-1.5">
      <label htmlFor={`${id}-${sufijo}`} className="text-xs font-medium text-slate-400">{etiqueta}</label>
      <select id={`${id}-${sufijo}`} className={`${SELECT} !w-[4.75rem]`} disabled={deshabilitado} value={ajustarAnio(valor, anios)} onChange={(ev) => onCambio(cambiar(Number(ev.target.value)))}>
        {anios.map((a) => <option key={a} value={a}>{a}</option>)}
      </select>
    </div>
  );
  return (
    <div className="flex flex-wrap items-center gap-x-2 gap-y-1.5">
      <div className="flex min-w-0 flex-1 items-center gap-1.5">
        <label htmlFor={`${id}-m`} className="shrink-0 text-xs font-medium text-slate-400">{QUANTUM_TEXTOS.palancas.aplicacion}</label>
        <select id={`${id}-m`} className={`${SELECT} min-w-0 flex-1`} disabled={deshabilitado} value={e.modo} onChange={(ev) => onCambio({ modo: ev.target.value as ParteAjuste["modo"] })}>
          {(["inmediata", "desde", "gradual"] as const).map((m) => <option key={m} value={m}>{QUANTUM_TEXTOS.palancas.modos[m]}</option>)}
        </select>
      </div>
      {e.modo === "inmediata" ? null : selectorAnio("d", QUANTUM_TEXTOS.palancas.desde, e.desde, (n) => ({ desde: n }))}
      {e.modo === "gradual" ? selectorAnio("h", QUANTUM_TEXTOS.palancas.hasta, e.hasta ?? anios[anios.length - 1] ?? null, (n) => ({ hasta: n })) : null}
    </div>
  );
}
