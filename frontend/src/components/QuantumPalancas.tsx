"use client";

// Panel de palancas de DAI Quantum: una fila por palanca con su unidad, rango y momento de aplicación. Presentacional.
// Cada palanca numérica es un deslizador nativo (`input type="range"`) con su valor editable al lado, así que Tab, las flechas y el teclado numérico funcionan sin código aparte.
import { useEffect, useId, useRef, useState, type ReactNode } from "react";

import { formatoCifra, type PalancaDescriptor, type ReferenciaHistorica, type TipoPalanca, type UnidadPalanca } from "../lib/quantum";
import {
  admiteReferencia, ajustarAnio, alcanceDeLaPalanca, bandaObservada, bloqueoIngreso, configDeslizador, estaActiva, indiceTramo, limitesValor, opcionesReferencia, textoBandaObservada, textoLectura,
  textoPromedioReferencia, textoReferenciaActiva, textoTasaResultante, tramosVacantes, valorDeTramo, valorDeslizador, valorNumerico, type EstadoPalanca,
} from "../lib/quantumPalancas";
import { GRUPOS_PALANCAS } from "../lib/quantumTablero";
import { useMovimiento } from "../lib/useMovimiento";
import { QUANTUM_TEXTOS } from "../lib/quantumTextos";
import { BOTON, CARD, INPUT, SELECT, Titulo } from "./NeuralUI";
import { ListaAvisos } from "./QuantumAvisos";

const TX = QUANTUM_TEXTOS.palancas;
type Parche = Partial<Omit<EstadoPalanca, "tipo">>;

export interface PropsPalancas {
  descriptores: readonly PalancaDescriptor[];
  estados: readonly EstadoPalanca[];
  onCambio: (tipo: TipoPalanca, parche: Parche) => void;
  /** Años proyectados que se pueden elegir como inicio o fin de una palanca. */
  anios: readonly number[];
  /** Cambios de vacantes comunes a las carreras del alcance; `null`: las vacantes no se pueden mover para este alcance. */
  pasosVacantes: readonly number[] | null;
  /** Mensajes 422 por palanca y el que no corresponde a ninguna. */
  errores: { porTipo: Partial<Record<TipoPalanca, string>>; general: string | null };
  /** Códigos `saturada:<cod>` del resultado: el cambio pedido no se logró por completo. */
  saturadas: readonly string[];
  deshabilitado: boolean;
  /** Descriptores del alcance elegido (cuántas carreras alcanza cada palanca y el tope en personas); `null` mientras se cargan. */
  descriptoresAlcance: readonly PalancaDescriptor[] | null;
  /** El alcance reúne más de una carrera: cada palanca se aplica a cada una con el valor completo. */
  grupal: boolean;
  /** Cómo se llama el alcance en la lectura de la tasa («UCN», la facultad o la carrera). */
  nombreAlcance?: string;
}

const textoPaso = (n: number): string => TX.vacantesUnidad.replace("{signo}", n > 0 ? "+" : "−").replace("{n}", formatoCifra(Math.abs(n)));

function rangoTexto(limites: { min: number; max: number } | null, unidad: UnidadPalanca): string | null {
  if (limites === null) return null;
  const plantilla = unidad === "absoluto" ? TX.rangoPorCarrera : TX.rango;
  return plantilla.replace("{min}", formatoCifra(limites.min)).replace("{max}", formatoCifra(limites.max)).replace("{unidad}", TX.unidades[unidad]);
}

export function QuantumPalancas(p: PropsPalancas) {
  const hayEfecto = p.descriptores.some((d) => d.supuesto_efecto);
  return (
    <section className={`${CARD} min-w-0`} aria-labelledby="quantum-palancas-t">
      <Titulo sub={TX.ayuda}><span id="quantum-palancas-t">{TX.titulo}</span></Titulo>
      {p.errores.general ? <div role="alert" className="mb-3 rounded-md border border-[var(--alerta-media)] bg-[var(--ucn-tierra-suave)] px-3 py-2 text-sm text-[var(--portal-fg)]"><p className="font-semibold">{TX.errorGeneral}</p><p>{p.errores.general}</p></div> : null}
      <div className="space-y-4">
        {GRUPOS_PALANCAS.map((g) => {
          const filas = g.tipos.flatMap((tipo) => {
            const d = p.descriptores.find((x) => x.tipo === tipo);
            const e = p.estados.find((x) => x.tipo === tipo);
            return d && e ? [{ tipo, d, e }] : [];
          });
          if (filas.length === 0) return null;
          return (
            <div key={g.id} role="group" aria-labelledby={`quantum-palancas-g-${g.id}`}>
              <h4 id={`quantum-palancas-g-${g.id}`} className="mb-2 text-sm font-semibold text-[var(--portal-fg)]">{QUANTUM_TEXTOS.tablero.riel.grupos[g.id]}</h4>
              <ul className="space-y-2">
                {filas.map(({ tipo, d, e }) => (
                  <FilaPalanca key={tipo} d={d} e={e} dAlcance={p.descriptoresAlcance?.find((x) => x.tipo === tipo) ?? null} grupal={p.grupal} anios={p.anios} nombreAlcance={p.nombreAlcance ?? TX.alcanceNombre.ucn}
                    pasos={p.pasosVacantes} error={p.errores.porTipo[tipo] ?? null} deshabilitado={p.deshabilitado} bloqueadaPor={bloqueoIngreso(p.estados, tipo)} onCambio={(parche) => p.onCambio(tipo, parche)} />
                ))}
              </ul>
            </div>
          );
        })}
      </div>
      {p.saturadas.length > 0 ? <div className="mt-4"><ListaAvisos avisos={p.saturadas} /></div> : null}
      {hayEfecto ? <p className="mt-4 text-sm leading-6 text-[var(--portal-muted)]">{TX.notaSupuesto}</p> : null}
    </section>
  );
}

function FilaPalanca({ d, e, dAlcance, grupal, anios, nombreAlcance, pasos, error, deshabilitado, bloqueadaPor, onCambio }: {
  d: PalancaDescriptor; e: EstadoPalanca; dAlcance: PalancaDescriptor | null; grupal: boolean; anios: readonly number[]; nombreAlcance: string; pasos: readonly number[] | null; error: string | null;
  deshabilitado: boolean; bloqueadaPor: TipoPalanca | null; onCambio: (p: Parche) => void;
}) {
  const id = useId();
  const nombre = TX.nombres[e.tipo];
  const esVacantes = e.tipo === "vacantes";
  const sinVacantes = esVacantes && pasos === null;
  const numero = valorNumerico(e.valor);
  const referencia = e.referencia ?? null;
  const activa = estaActiva(e);
  // Tasa y franja observada del alcance elegido; sin él (se está cargando) valen los de toda la UCN.
  const dv = dAlcance ?? d;
  const historico = dv.historico ?? null;
  const conSelector = admiteReferencia(dv) || referencia !== null;
  const limites = e.unidad === "absoluto" ? (dAlcance ? limitesValor(dAlcance, e.unidad) : null) : limitesValor(d, e.unidad);
  const rango = esVacantes ? null : rangoTexto(limites, e.unidad);
  const alcance = dAlcance ? alcanceDeLaPalanca(dAlcance, grupal) : null;
  // Vacantes y matrícula nueva no se combinan (`bloqueoIngreso`): con la otra activa, esta queda inactiva y lo dice.
  const bloqueada = bloqueadaPor !== null && (e.tipo === "vacantes" || e.tipo === "matricula_nueva");
  const desactivado = deshabilitado || sinVacantes || bloqueada;
  // Con una referencia elegida, el valor lo fija la historia: el campo y el deslizador quedan inactivos.
  const sinEditar = desactivado || referencia !== null;
  const tasa = referencia ? null : textoTasaResultante(dv, numero, nombreAlcance);
  const promedio = referencia ? textoPromedioReferencia(dv, referencia, nombreAlcance) : null;
  const descrito = [error ? `${id}-error` : "", alcance ? `${id}-alc` : "", rango ? `${id}-rango` : "", sinVacantes ? `${id}-nodisp` : "", bloqueada ? `${id}-bloq` : "", tasa || promedio ? `${id}-tasa` : "", historico ? `${id}-banda` : "",
    conSelector ? `${id}-refayuda` : ""].filter(Boolean).join(" ") || undefined;
  // Deslizador: el mismo rango y paso que el campo numérico; en vacantes recorre el índice de sus tramos.
  const tramos = esVacantes && pasos ? tramosVacantes(pasos) : null;
  const cfg = esVacantes ? null : configDeslizador(limites, e.unidad);
  const lectura = referencia ? textoReferenciaActiva(e.tipo, referencia) : esVacantes ? (numero === 0 ? TX.sinCambio : textoPaso(numero)) : textoLectura(numero, e.unidad);
  const banda = bandaObservada(historico, cfg);
  const rangoDeslizador = tramos
    ? { min: 0, max: tramos.length - 1, paso: 1, valor: indiceTramo(e.valor, tramos), cero: tramos.indexOf(0) / Math.max(1, tramos.length - 1) }
    : cfg ? { min: cfg.min, max: cfg.max, paso: cfg.paso, valor: valorDeslizador(e.valor, cfg), cero: cfg.cero } : null;
  const alCambiarDeslizador = (v: number) => onCambio({ valor: tramos ? valorDeTramo(v, tramos) : String(v) });
  const exacto = TX.valorExacto.replace("{nombre}", nombre);
  return (
    <li className={`rounded-md border px-2.5 py-2 ${error ? "border-[var(--alerta-media)]" : "border-[var(--boveda-linea)]"}`}>
      <div role="group" aria-label={nombre} className="space-y-1.5">
        <div className="flex flex-wrap items-center justify-between gap-x-2 gap-y-1">
          <p className="flex min-w-0 items-center gap-1.5 text-sm font-semibold text-[var(--portal-fg)]">
            <label htmlFor={rangoDeslizador ? `${id}-s` : `${id}-v`}>{nombre}</label>
            {d.supuesto_efecto ? <span role="img" aria-label={TX.supuestoEfecto} title={TX.supuestoEfecto} className="cursor-help text-[var(--portal-muted)]">{TX.marcaSupuesto}</span> : null}
            {alcance ? <span id={`${id}-alc`} className="text-sm font-normal text-[var(--portal-muted)]">{alcance}</span> : null}
          </p>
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
          <button type="button" disabled={desactivado || !activa} tabIndex={activa ? 0 : -1} aria-hidden={activa ? undefined : true} aria-label={TX.dejarEnCero.replace("{nombre}", nombre)} title={TX.dejarEnCero.replace("{nombre}", nombre)}
            className={`${BOTON} !h-8 !w-8 shrink-0 !px-0 ${activa ? "" : "invisible"}`} onClick={() => onCambio({ valor: "0", referencia: null })}>0</button>
        </div>
        {historico ? (
          <p id={`${id}-banda`} title={TX.banda.pandemia} className="text-sm text-[var(--portal-muted)]">{textoBandaObservada(historico, e.unidad)}</p>
        ) : null}
        {tasa || promedio ? <p id={`${id}-tasa`} aria-live="polite" className="text-sm tabular-nums text-[var(--portal-fg)]">{promedio ?? tasa}</p> : null}
        {conSelector ? (
          <div className="space-y-1">
            <div className="flex items-center gap-1.5">
              <label htmlFor={`${id}-r`} className="shrink-0 text-xs font-medium text-slate-400">{TX.referencia.etiqueta}</label>
              <select id={`${id}-r`} className={`${SELECT} min-w-0 flex-1`} disabled={desactivado} value={referencia ?? ""} aria-describedby={`${id}-refayuda`}
                onChange={(ev) => onCambio({ referencia: (ev.target.value || null) as ReferenciaHistorica | null, valor: "0" })}>
                {opcionesReferencia().map((o) => <option key={o.valor} value={o.valor}>{o.texto}</option>)}
              </select>
            </div>
            <p id={`${id}-refayuda`} title={TX.referencia.ayudaDetalle} className="truncate text-sm text-[var(--portal-muted)]">{TX.referencia.ayuda}<span className="sr-only"> {TX.referencia.ayudaDetalle}</span></p>
          </div>
        ) : null}
        {rango ? <p id={`${id}-rango`} className="text-sm text-[var(--portal-muted)]">{rango}</p> : null}
        {sinVacantes ? <p id={`${id}-nodisp`} className="text-sm text-[var(--portal-muted)]">{TX.vacantesNoDisponible}</p> : null}
        {bloqueada && (e.tipo === "vacantes" || e.tipo === "matricula_nueva")
          ? <p id={`${id}-bloq`} title={TX.bloqueoIngresoMotivo} className="text-sm text-[var(--portal-muted)]">{TX.bloqueoIngreso[e.tipo]}<span className="sr-only"> {TX.bloqueoIngresoMotivo}</span></p> : null}
        <Plegable abierto={activa && !sinVacantes}><Aplicacion id={id} e={e} anios={anios} deshabilitado={deshabilitado} onCambio={onCambio} /></Plegable>
        {error ? <p id={`${id}-error`} role="alert" className="text-sm font-medium text-ucn-tierra-clara">{error}</p> : null}
      </div>
    </li>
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

function Aplicacion({ id, e, anios, deshabilitado, onCambio }: { id: string; e: EstadoPalanca; anios: readonly number[]; deshabilitado: boolean; onCambio: (p: Parche) => void }) {
  const selectorAnio = (sufijo: string, etiqueta: string, valor: number | null, cambiar: (n: number) => Parche) => (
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
        <select id={`${id}-m`} className={`${SELECT} min-w-0 flex-1`} disabled={deshabilitado} value={e.modo} onChange={(ev) => onCambio({ modo: ev.target.value as EstadoPalanca["modo"] })}>
          {(["inmediata", "desde", "gradual"] as const).map((m) => <option key={m} value={m}>{QUANTUM_TEXTOS.palancas.modos[m]}</option>)}
        </select>
      </div>
      {e.modo === "inmediata" ? null : selectorAnio("d", QUANTUM_TEXTOS.palancas.desde, e.desde, (n) => ({ desde: n }))}
      {e.modo === "gradual" ? selectorAnio("h", QUANTUM_TEXTOS.palancas.hasta, e.hasta ?? anios[anios.length - 1] ?? null, (n) => ({ hasta: n })) : null}
    </div>
  );
}
