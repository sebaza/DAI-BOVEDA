"use client";

// «Describir un escenario» (D144): el usuario escribe qué podría pasar, la IA propone qué variables mover y el usuario revisa y genera el escenario.
// La IA traduce y supone; el motor calcula. Nada cambia hasta «Aceptar y generar escenario». El texto es estado local: escribir no recalcula el motor.
import { useEffect, useId, useRef, useState } from "react";

import { esCancelacion } from "../lib/neural";
import type { Alcance, CatalogoPrograma, Horizonte, OrigenTexto, PalancaDescriptor } from "../lib/quantum";
import { asistenteDisponible, sugerirDesdeTexto } from "../lib/quantumApi";
import { claveVista } from "../lib/quantumAjustes";
import { falloDe } from "../lib/quantumEjecucion";
import type { EstadoPalanca } from "../lib/quantumPalancas";
import {
  alternarMarca, armarDesdePropuesta, editarValor, estadoInicial, propuestaParaSeguir, puedeGenerar, puedeSeguir, ultimosTextos, MAX_TEXTOS, type PropuestaLocal,
} from "../lib/quantumTexto";
import { QUANTUM_TEXTOS } from "../lib/quantumTextos";
import { Aviso, BOTON, ETIQUETA_CAMPO, INPUT } from "./NeuralUI";
import { QuantumTextoResultado } from "./QuantumTextoResultado";

const TX = QUANTUM_TEXTOS.texto;
const MAX_CARACTERES = 1000;

export interface ResultadoTexto { nombre: string; estados: EstadoPalanca[]; origen: OrigenTexto; cantidad: number }
export interface PropsTexto {
  catalogo: readonly CatalogoPrograma[];
  descriptores: readonly PalancaDescriptor[];
  /** Alcance y horizonte de la vista: las sugerencias se piden y se aplican para ellos. */
  alcance: Alcance;
  horizonte: number;
  /** Variables activas hoy: «Generar» las reemplaza. */
  variablesPuestas: number;
  /** El formulario se puede editar (un escenario guardado que no se puede representar no admite cambios). */
  editable: boolean;
  onGenerar: (r: ResultadoTexto) => void;
}

export function QuantumTexto(p: PropsTexto) {
  const id = useId();
  const [disponible, setDisponible] = useState(false);
  // Cerrado al entrar (D155): el cuadro de texto es una ayuda opcional y no debe empujar las cifras; se abre con el botón y se pliega de nuevo al aceptar.
  const [abierto, setAbierto] = useState(false);
  const [texto, setTexto] = useState("");
  const [textos, setTextos] = useState<string[]>([]);
  const [propuesta, setPropuesta] = useState<PropuestaLocal | null>(null);
  const [fase, setFase] = useState<"reposo" | "cargando" | "error">("reposo");
  const [fallo, setFallo] = useState<string | null>(null);
  const [aviso, setAviso] = useState<string | null>(null);
  const [llegada, setLlegada] = useState(0);
  const ctrl = useRef<AbortController | null>(null);
  const peticion = useRef(0);
  const vistaPedida = useRef<{ clave: string; horizonte: number } | null>(null);
  const campo = useRef<HTMLTextAreaElement>(null);
  const titulo = useRef<HTMLHeadingElement>(null);
  const boton = useRef<HTMLButtonElement>(null);
  const clave = claveVista(p.alcance);
  const cargando = fase === "cargando";

  useEffect(() => {
    const c = new AbortController();
    void asistenteDisponible(c.signal).then((ok) => { if (!c.signal.aborted) setDisponible(ok); });
    return () => c.abort();
  }, []);
  useEffect(() => () => ctrl.current?.abort(), []);
  useEffect(() => { if (llegada > 0) titulo.current?.focus(); }, [llegada]);

  // Si cambia la vista o el horizonte, la propuesta (o la petición en curso) ya no corresponde: se descarta y se pide de nuevo.
  useEffect(() => {
    const v = vistaPedida.current;
    if (!v || (v.clave === clave && v.horizonte === p.horizonte)) return;
    ctrl.current?.abort();
    peticion.current++;
    vistaPedida.current = null;
    setTexto((t) => t || textos[textos.length - 1] || "");
    setPropuesta(null);
    setTextos([]);
    setFase("reposo");
    setAviso(TX.vistaCambio);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [clave, p.horizonte]);

  const reiniciar = () => {
    ctrl.current?.abort();
    peticion.current++;
    vistaPedida.current = null;
    setPropuesta(null); setTextos([]); setTexto(""); setFase("reposo"); setFallo(null); setAviso(null);
    campo.current?.focus();
  };
  const cancelar = () => { ctrl.current?.abort(); peticion.current++; setFase("reposo"); campo.current?.focus(); };

  const seguir = puedeSeguir(textos);
  const enviar = async () => {
    const t = texto.trim();
    if (t === "" || cargando || !seguir) return;
    ctrl.current?.abort();
    const c = new AbortController();
    ctrl.current = c;
    const n = ++peticion.current;
    vistaPedida.current = { clave, horizonte: p.horizonte };
    setFase("cargando"); setFallo(null); setAviso(null);
    try {
      const nueva = await sugerirDesdeTexto({
        texto: t, alcance_vista: { tipo: p.alcance.tipo, valores: [...p.alcance.valores] }, horizonte_anios: p.horizonte as Horizonte,
        textos_previos: ultimosTextos(textos), propuesta: propuesta ? propuestaParaSeguir(propuesta, p.descriptores) : null,
      }, c.signal);
      if (n !== peticion.current) return;
      setPropuesta(estadoInicial(nueva)); setTextos((x) => [...x, t]); setTexto(""); setFase("reposo"); setLlegada((x) => x + 1);
    } catch (e) {
      if (n !== peticion.current || c.signal.aborted || esCancelacion(e)) return;
      setFallo(falloDe(e).mensaje); setFase("error");
    }
  };
  const generar = () => {
    if (!propuesta || !puedeGenerar(propuesta, p.descriptores)) return;
    p.onGenerar(armarDesdePropuesta(propuesta, p.descriptores, { alcance: p.alcance, horizonte: p.horizonte }, textos));
    setAbierto(false);
    boton.current?.focus();
  };

  if (!disponible || !p.editable) return null;
  const n = p.variablesPuestas;
  const textoGenerar = n === 0 ? TX.generar : n === 1 ? TX.reemplazarUna : TX.reemplazarVarias.replace("{n}", String(n));
  const sinMarcadas = propuesta !== null && !puedeGenerar(propuesta, p.descriptores);
  return (
    // Closed, it is one button in the scenario bar; open, it takes a full row of it.
    <section className={abierto ? "min-w-0 basis-full" : "min-w-0"} aria-label={TX.region}>
      <button ref={boton} type="button" className={`${BOTON} min-h-11 gap-2`} aria-expanded={abierto} aria-controls={`${id}-cuerpo`} onClick={() => setAbierto((a) => !a)}>
        <span>{TX.abrir}</span><span aria-hidden="true">{abierto ? "▴" : "▾"}</span>
      </button>
      <div id={`${id}-cuerpo`} className={abierto ? "mt-3 space-y-3" : "hidden"}>
        <div>
          <label htmlFor={`${id}-texto`} className={ETIQUETA_CAMPO}>{propuesta ? TX.campoSeguir : TX.campo}</label>
          <textarea
            ref={campo} id={`${id}-texto`} rows={3} maxLength={MAX_CARACTERES} className={`${INPUT} !h-auto py-2`} value={texto} aria-describedby={`${id}-ayuda`}
            placeholder={propuesta ? TX.placeholderSeguir : undefined} onChange={(e) => setTexto(e.target.value)}
            onKeyDown={(e) => { if ((e.ctrlKey || e.metaKey) && e.key === "Enter") { e.preventDefault(); void enviar(); } }}
          />
          <p id={`${id}-ayuda`} className="mt-1 text-xs text-[var(--portal-muted)]">{TX.ayuda} {TX.atajo}</p>
        </div>
        {!propuesta ? (
          <div role="group" aria-label={TX.ejemplosEtiqueta} className="flex flex-wrap gap-2">
            {TX.ejemplos.map((e) => (
              <button key={e} type="button" className={`${BOTON} min-h-11 !h-auto py-1 text-left`} onClick={() => { setTexto(e); campo.current?.focus(); }}>{e}</button>
            ))}
          </div>
        ) : null}
        {!seguir ? <Aviso>{TX.limite.replace("{n}", String(MAX_TEXTOS))}</Aviso> : null}
        <div className="flex flex-wrap items-center gap-2">
          <button type="button" className={`${BOTON} min-h-11`} disabled={texto.trim() === "" || cargando || !seguir} onClick={() => void enviar()}>{TX.sugerir}</button>
          {cargando ? <button type="button" className={`${BOTON} min-h-11`} onClick={cancelar}>{TX.cancelar}</button> : null}
          {propuesta || textos.length > 0 ? <button type="button" className={`${BOTON} min-h-11`} onClick={reiniciar}>{TX.empezar}</button> : null}
          <p role="status" className={cargando ? "text-sm text-[var(--portal-muted)]" : "sr-only"}>{cargando ? TX.buscando : ""}</p>
        </div>
        {fallo ? <p role="alert" className="text-sm font-medium text-ucn-tierra-clara">{fallo}</p> : null}
        {aviso ? <Aviso tono="tierra">{aviso}</Aviso> : null}
        {propuesta ? (
          <>
            <QuantumTextoResultado
              propuesta={propuesta} descriptores={p.descriptores} catalogo={p.catalogo} tituloRef={titulo}
              onValor={(sid, t) => setPropuesta((x) => (x ? editarValor(x, sid, t, p.descriptores) : x))} onMarca={(sid) => setPropuesta((x) => (x ? alternarMarca(x, sid, p.descriptores) : x))}
            />
            <div className="flex flex-wrap items-center gap-3">
              <button type="button" className={`${BOTON} min-h-11 !h-auto py-1 text-left`} disabled={sinMarcadas || cargando} onClick={generar}>{textoGenerar}</button>
              {sinMarcadas && propuesta.sugerencias.length > 0 ? <span className="text-sm text-[var(--portal-muted)]">{TX.sinMarcadas}</span> : null}
            </div>
          </>
        ) : null}
      </div>
    </section>
  );
}
