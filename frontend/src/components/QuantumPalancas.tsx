"use client";

// Panel de palancas de DAI Quantum: una fila por palanca con su unidad, rango y momento de aplicación. Presentacional.
// Cada campo es un control nativo (número, lista), así que Tab y las flechas del teclado funcionan sin código aparte.
import { useEffect, useId, useRef, useState, type ReactNode } from "react";

import { formatoCifra, textoAviso, type PalancaDescriptor, type TipoPalanca, type UnidadPalanca } from "../lib/quantum";
import { ORDEN_PALANCAS, ajustarAnio, alcanceDeLaPalanca, limitesValor, type EstadoPalanca } from "../lib/quantumPalancas";
import { useMovimiento } from "../lib/useMovimiento";
import { QUANTUM_TEXTOS } from "../lib/quantumTextos";
import { Aviso, CARD, ETIQUETA_CAMPO, INPUT, SELECT, Titulo } from "./NeuralUI";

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
      <ul className="space-y-4">
        {ORDEN_PALANCAS.map((tipo) => {
          const d = p.descriptores.find((x) => x.tipo === tipo);
          const e = p.estados.find((x) => x.tipo === tipo);
          if (!d || !e) return null;
          const dAlcance = p.descriptoresAlcance?.find((x) => x.tipo === tipo) ?? null;
          return (
            <FilaPalanca key={tipo} d={d} e={e} dAlcance={dAlcance} grupal={p.grupal} anios={p.anios} pasos={p.pasosVacantes} error={p.errores.porTipo[tipo] ?? null}
              deshabilitado={p.deshabilitado} onCambio={(parche) => p.onCambio(tipo, parche)} />
          );
        })}
      </ul>
      {p.saturadas.length > 0 ? <div className="mt-4 space-y-2">{p.saturadas.map((a) => <Aviso key={a} tono="tierra">{textoAviso(a)}</Aviso>)}</div> : null}
      {hayEfecto ? <p className="mt-4 text-sm leading-6 text-[var(--portal-muted)]">{TX.notaSupuesto}</p> : null}
    </section>
  );
}

function FilaPalanca({ d, e, dAlcance, grupal, anios, pasos, error, deshabilitado, onCambio }: {
  d: PalancaDescriptor; e: EstadoPalanca; dAlcance: PalancaDescriptor | null; grupal: boolean; anios: readonly number[]; pasos: readonly number[] | null; error: string | null;
  deshabilitado: boolean; onCambio: (p: Parche) => void;
}) {
  const id = useId();
  const nombre = TX.nombres[e.tipo];
  const esVacantes = e.tipo === "vacantes";
  const sinVacantes = esVacantes && pasos === null;
  const activa = Number(e.valor.replace(",", ".")) !== 0 && e.valor.trim() !== "";
  const limites = e.unidad === "absoluto" ? (dAlcance ? limitesValor(dAlcance, e.unidad) : null) : limitesValor(d, e.unidad);
  const rango = rangoTexto(limites, e.unidad);
  const alcance = dAlcance ? alcanceDeLaPalanca(dAlcance, grupal) : null;
  const desactivado = deshabilitado || sinVacantes;
  const descrito = [error ? `${id}-error` : "", alcance ? `${id}-alc` : "", rango ? `${id}-rango` : "", sinVacantes ? `${id}-nodisp` : ""].filter(Boolean).join(" ") || undefined;
  return (
    <li className={`rounded-md border px-3 py-3 ${error ? "border-[var(--alerta-media)]" : "border-[var(--boveda-linea)]"}`}>
      <div role="group" aria-label={nombre} className="space-y-2">
        <p className="flex items-center gap-2 text-sm font-semibold text-[var(--portal-fg)]">
          {nombre}
          {d.supuesto_efecto ? <span role="img" aria-label={TX.supuestoEfecto} title={TX.supuestoEfecto} className="text-[var(--portal-copper)]">{TX.marcaSupuesto}</span> : null}
          {alcance ? <span id={`${id}-alc`} className="text-sm font-normal text-[var(--portal-muted)]">{alcance}</span> : null}
        </p>
        <div className="flex flex-wrap items-end gap-2">
          <div className="w-28">
            <label htmlFor={`${id}-v`} className={ETIQUETA_CAMPO}>{TX.valor}</label>
            {esVacantes ? (
              <select id={`${id}-v`} className={SELECT} disabled={desactivado} value={e.valor} aria-describedby={descrito} aria-invalid={error ? true : undefined}
                onChange={(ev) => onCambio({ valor: ev.target.value })}>
                <option value="0">{TX.sinCambio}</option>
                {(pasos ?? []).map((n) => <option key={n} value={String(n)}>{textoPaso(n)}</option>)}
              </select>
            ) : (
              <input id={`${id}-v`} className={INPUT} type="number" inputMode="decimal" step={e.unidad === "pp" ? 0.5 : 1} min={limites?.min} max={limites?.max}
                disabled={desactivado} value={e.valor} aria-describedby={descrito} aria-invalid={error ? true : undefined} onChange={(ev) => onCambio({ valor: ev.target.value })} />
            )}
          </div>
          {esVacantes ? null : d.unidades.length > 1 ? (
            <div className="w-28">
              <label htmlFor={`${id}-u`} className={ETIQUETA_CAMPO}>{TX.unidad}</label>
              <select id={`${id}-u`} className={SELECT} disabled={desactivado} value={e.unidad} onChange={(ev) => onCambio({ unidad: ev.target.value as UnidadPalanca })}>
                {d.unidades.map((u) => <option key={u} value={u}>{TX.unidades[u as UnidadPalanca]}</option>)}
              </select>
            </div>
          ) : <span className="pb-2 text-sm text-[var(--portal-muted)]">{TX.unidades[e.unidad]}</span>}
        </div>
        {rango ? <p id={`${id}-rango`} className="text-sm text-[var(--portal-muted)]">{rango}</p> : null}
        {sinVacantes ? <p id={`${id}-nodisp`} className="text-sm text-[var(--portal-muted)]">{TX.vacantesNoDisponible}</p> : null}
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
    <div className="w-24">
      <label htmlFor={`${id}-${sufijo}`} className={ETIQUETA_CAMPO}>{etiqueta}</label>
      <select id={`${id}-${sufijo}`} className={SELECT} disabled={deshabilitado} value={ajustarAnio(valor, anios)} onChange={(ev) => onCambio(cambiar(Number(ev.target.value)))}>
        {anios.map((a) => <option key={a} value={a}>{a}</option>)}
      </select>
    </div>
  );
  return (
    <div className="flex flex-wrap items-end gap-2">
      <div className="min-w-40 flex-1">
        <label htmlFor={`${id}-m`} className={ETIQUETA_CAMPO}>{QUANTUM_TEXTOS.palancas.aplicacion}</label>
        <select id={`${id}-m`} className={SELECT} disabled={deshabilitado} value={e.modo} onChange={(ev) => onCambio({ modo: ev.target.value as EstadoPalanca["modo"] })}>
          {(["inmediata", "desde", "gradual"] as const).map((m) => <option key={m} value={m}>{QUANTUM_TEXTOS.palancas.modos[m]}</option>)}
        </select>
      </div>
      {e.modo === "inmediata" ? null : selectorAnio("d", QUANTUM_TEXTOS.palancas.desde, e.desde, (n) => ({ desde: n }))}
      {e.modo === "gradual" ? selectorAnio("h", QUANTUM_TEXTOS.palancas.hasta, e.hasta ?? anios[anios.length - 1] ?? null, (n) => ({ hasta: n })) : null}
    </div>
  );
}
