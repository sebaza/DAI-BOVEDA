"use client";

// «Comparar dónde rinde» (D140 B): se elige una variable, un valor y cómo agrupar; el simulador la prueba sola en cada grupo contra la base y ordena los
// resultados. Contenedor: guarda el formulario y corre el barrido por lotes (lib/quantumBarrido.ts); la tabla solo dibuja.
import { useEffect, useMemo, useRef, useState } from "react";

import { AFECTA_A, type AfectaA, type Alcance, type CatalogoPrograma, FilaBarrido, PalancaDescriptor, ReferenciaHistorica, ResultadoBarrido, TipoPalanca, UnidadPalanca } from "../lib/quantum";
import { esCancelacion } from "../lib/neural";
import { USA_MOTOR_NAVEGADOR, quantumApi } from "../lib/quantumApi";
import { ErrorValidacion } from "../lib/quantumErrores";
import type { ContextoAjustes } from "../lib/quantumAjustes";
import {
  GRUPOS_POR_LOTE_NAVEGADOR, PRECISIONES, VARIABLES_COMPARABLES, construirPlantilla, correrBarrido, destinoDeFila, razonNoAgregar, textoProgreso, type Precision,
} from "../lib/quantumBarrido";
import { admiteAfecta, admiteReferencia, opcionesReferencia, pasosDelAlcance, tramosVacantes, unidadInicial, valorNumerico, type EstadoPalanca, type ParteAjuste } from "../lib/quantumPalancas";
import { falloDe } from "../lib/quantumEjecucion";
import { QUANTUM_TEXTOS } from "../lib/quantumTextos";
import { BOTON, CARD, INPUT, SELECT } from "./NeuralUI";
import { QuantumCompararTabla } from "./QuantumCompararTabla";

const TX = QUANTUM_TEXTOS.comparar;
const TXP = QUANTUM_TEXTOS.palancas;

export interface PropsComparar {
  descriptores: readonly PalancaDescriptor[];
  descriptoresAlcance: readonly PalancaDescriptor[] | null;
  estados: readonly EstadoPalanca[];
  alcance: Alcance;
  horizonte: number;
  semilla: number;
  catalogo: readonly CatalogoPrograma[];
  anios: readonly number[];
  /** El escenario no se puede editar (uno guardado con una variable que el formulario no ofrece). */
  deshabilitado: boolean;
  /** Agrega al escenario un ajuste adicional con el valor probado. */
  onAgregar: (tipo: TipoPalanca, destino: Alcance, parte: Partial<ParteAjuste>) => void;
}

interface Corrida { n: number; resultado: ResultadoBarrido; tipo: TipoPalanca; agrupar: "facultad" | "carrera"; parte: Partial<ParteAjuste> }

export function QuantumComparar(p: PropsComparar) {
  const opciones = VARIABLES_COMPARABLES.filter((t) => p.descriptores.some((d) => d.tipo === t));
  const [tipo, setTipo] = useState<TipoPalanca>(opciones[0] ?? "retencion_primer_anio");
  const d = p.descriptores.find((x) => x.tipo === tipo);
  const dVista = p.descriptoresAlcance?.find((x) => x.tipo === tipo) ?? d;
  const [valor, setValor] = useState("0");
  const [unidad, setUnidad] = useState<UnidadPalanca>((d ? unidadInicial(d, true) : "pp"));
  const [referencia, setReferencia] = useState<ReferenciaHistorica | "">("");
  const [afecta, setAfecta] = useState<AfectaA>("ambas");
  const [agrupar, setAgrupar] = useState<"facultad" | "carrera">("facultad");
  const [precision, setPrecision] = useState<Precision>("normal");
  const [corriendo, setCorriendo] = useState(false);
  const [progreso, setProgreso] = useState<{ hechos: number; total: number } | null>(null);
  const [corrida, setCorrida] = useState<Corrida | null>(null);
  const [mensaje, setMensaje] = useState<{ error: boolean; texto: string } | null>(null);
  const ctrl = useRef<AbortController | null>(null);
  useEffect(() => () => ctrl.current?.abort(), []);

  const esVacantes = tipo === "vacantes";
  const pasos = esVacantes ? pasosDelAlcance(dVista?.pasos_alcance) : null;
  const tramos = pasos ? tramosVacantes(pasos) : null;
  const conAfecta = admiteAfecta(tipo);
  const unaSalida = conAfecta && afecta !== "ambas";
  const conReferencia = !!dVista && admiteReferencia(dVista);
  // Titulación sin titulados medibles en el alcance: el servidor la rechaza.
  const noMedible = tipo === "titulacion" && dVista?.medible === false;
  const hayValor = (referencia !== "" || valorNumerico(valor) !== 0) && !noMedible;
  const cambiarVariable = (t: TipoPalanca) => {
    const nd = p.descriptores.find((x) => x.tipo === t);
    setTipo(t); setValor("0"); setReferencia(""); setAfecta("ambas"); setUnidad(nd ? unidadInicial(nd, true) : "pp");
  };
  const faltaValor = !corriendo && referencia === "" && valorNumerico(valor) === 0 && !noMedible;
  const parteProbada = (): Partial<ParteAjuste> => ({ valor: referencia ? "0" : String(valorNumerico(valor)), unidad, modo: "inmediata", desde: null, hasta: null, referencia: referencia || null, ...(unaSalida ? { afecta } : {}) });

  const comparar = async () => {
    const parte = parteProbada();
    const c = new AbortController();
    ctrl.current = c;
    setCorriendo(true); setMensaje(null); setProgreso({ hechos: 0, total: 0 });
    try {
      const resultado = await correrBarrido({
        pedir: (s, signal) => quantumApi.barrido(s, signal),
        base: {
          alcance_vista: p.alcance, horizonte_anios: p.horizonte as 1, agrupar_por: agrupar, realizaciones: PRECISIONES[precision], semilla: p.semilla,
          palanca: construirPlantilla({ tipo, valor: valorNumerico(valor), unidad, referencia, afecta }),
        },
        tamanoLote: USA_MOTOR_NAVEGADOR ? GRUPOS_POR_LOTE_NAVEGADOR : null,
        signal: c.signal,
        alProgreso: (hechos, total) => setProgreso({ hechos, total }),
      });
      setCorrida((antes) => ({ n: (antes?.n ?? 0) + 1, resultado, tipo, agrupar, parte }));
    } catch (e) {
      if (esCancelacion(e) || c.signal.aborted) setMensaje({ error: false, texto: TX.cancelada });
      else setMensaje({ error: true, texto: e instanceof ErrorValidacion ? e.message : falloDe(e).mensaje });
    } finally {
      setCorriendo(false);
    }
  };

  const ctx: ContextoAjustes = useMemo(() => ({ catalogo: p.catalogo, vista: p.alcance, anios: p.anios }), [p.catalogo, p.alcance, p.anios]);
  const nombreProbado = corrida ? TXP.nombres[corrida.tipo] : "";
  return (
    <details className={`${CARD} min-w-0`}>
      <summary className="cursor-pointer text-base font-semibold text-[var(--portal-fg)]" title={TX.ayuda}>{TX.titulo}<span className="sr-only"> {TX.ayuda}</span></summary>
      <div className="mt-3 space-y-3">
                <div className="flex flex-wrap items-end gap-x-3 gap-y-2">
          <Campo id="cmp-var" etiqueta={TX.variable}>
            <select id="cmp-var" className={SELECT} value={tipo} disabled={corriendo} onChange={(ev) => cambiarVariable(ev.target.value as TipoPalanca)}>
              {opciones.map((t) => <option key={t} value={t}>{TXP.nombres[t]}</option>)}
            </select>
          </Campo>
          {referencia === "" ? (
            <Campo id="cmp-valor" etiqueta={TX.valor}>
              {tramos ? (
                <select id="cmp-valor" className={SELECT} value={valor} disabled={corriendo} onChange={(ev) => setValor(ev.target.value)}>
                  {tramos.map((n) => <option key={n} value={String(n)}>{n === 0 ? TXP.sinCambio : `${n > 0 ? "+" : "−"}${Math.abs(n)}`}</option>)}
                </select>
              ) : <input id="cmp-valor" className={`${INPUT} !w-24 text-right tabular-nums`} type="number" inputMode="decimal" step={unidad === "pp" ? 0.5 : 1} value={valor} disabled={corriendo} onChange={(ev) => setValor(ev.target.value)} />}
            </Campo>
          ) : null}
          {d && d.unidades.length > 1 && referencia === "" ? (
            <Campo id="cmp-unidad" etiqueta={TX.unidad}>
              <select id="cmp-unidad" className={SELECT} value={unidad} disabled={corriendo} onChange={(ev) => setUnidad(ev.target.value as UnidadPalanca)}>
                {d.unidades.map((u) => <option key={u} value={u}>{TXP.unidades[u as UnidadPalanca]}</option>)}
              </select>
            </Campo>
          ) : null}
          {conAfecta ? (
            <Campo id="cmp-afecta" etiqueta={TXP.afecta.etiqueta}>
              <select id="cmp-afecta" className={SELECT} value={afecta} disabled={corriendo} aria-describedby="cmp-afecta-ayuda"
                onChange={(ev) => { const a = ev.target.value as AfectaA; setAfecta(a); if (a !== "ambas") setReferencia(""); }}>
                {AFECTA_A.map((a) => <option key={a} value={a}>{TXP.afecta.opciones[a]}</option>)}
              </select>
              <span id="cmp-afecta-ayuda" className="sr-only">{TXP.afecta.ayuda[tipo as "retencion_primer_anio" | "salida_posterior"]}</span>
            </Campo>
          ) : null}
          {conReferencia ? (
            <Campo id="cmp-ref" etiqueta={TX.referencia}>
              <select id="cmp-ref" className={SELECT} value={referencia} disabled={corriendo || unaSalida} aria-describedby={unaSalida ? "cmp-ref-motivo" : undefined} onChange={(ev) => setReferencia(ev.target.value as ReferenciaHistorica | "")}>
                {opcionesReferencia().map((o) => <option key={o.valor} value={o.valor}>{o.texto}</option>)}
              </select>
            </Campo>
          ) : null}
          <Campo id="cmp-agr" etiqueta={TX.agrupar}>
            <select id="cmp-agr" className={SELECT} value={agrupar} disabled={corriendo} onChange={(ev) => setAgrupar(ev.target.value as "facultad" | "carrera")}>
              {(["facultad", "carrera"] as const).map((a) => <option key={a} value={a}>{TX.agruparOpciones[a]}</option>)}
            </select>
          </Campo>
          <Campo id="cmp-prec" etiqueta={TX.precision}>
            <select id="cmp-prec" className={SELECT} value={precision} disabled={corriendo} onChange={(ev) => setPrecision(ev.target.value as Precision)}>
              {(Object.keys(PRECISIONES) as Precision[]).map((k) => <option key={k} value={k}>{TX.precisiones[k]}</option>)}
            </select>
          </Campo>
          {corriendo
            ? <button type="button" className={BOTON} onClick={() => ctrl.current?.abort()}>{TX.cancelar}</button>
            : <button type="button" className={BOTON} disabled={!hayValor} aria-describedby={faltaValor ? "cmp-sin-valor" : undefined} onClick={() => void comparar()}>{TX.comparar}</button>}
          {faltaValor ? <p id="cmp-sin-valor" className="self-center text-sm text-[var(--portal-muted)]">{TX.sinValor}</p> : null}
        </div>
        {conReferencia && unaSalida ? <p id="cmp-ref-motivo" className="text-sm text-[var(--portal-muted)]">{TXP.afecta.sinReferencia.replace("{opcion}", TXP.afecta.opciones[afecta])}</p> : null}
        <p className="text-sm text-[var(--portal-muted)]">{TX.nota}</p>
        {noMedible ? <p role="status" className="text-sm text-[var(--portal-muted)]">{TXP.titulacion.noMedible}</p> : null}
        <p role="status" aria-live="polite" className="min-h-5 text-sm text-[var(--portal-fg)]">
          {corriendo ? (progreso && progreso.total > 0 ? textoProgreso(progreso.hechos, progreso.total) : TX.preparando) : null}
        </p>
        {mensaje ? <p role={mensaje.error ? "alert" : "status"} className={`text-sm font-medium ${mensaje.error ? "text-ucn-tierra-clara" : "text-[var(--portal-muted)]"}`}>{mensaje.texto}</p> : null}
        {corrida ? (
          <QuantumCompararTabla key={corrida.n} resultado={corrida.resultado} variable={nombreProbado} agrupar={corrida.agrupar} deshabilitado={p.deshabilitado}
            razonNoAgregar={(f: FilaBarrido) => razonNoAgregar(p.estados, corrida.tipo, destinoDeFila(f, corrida.agrupar), ctx)}
            onAgregar={(f) => p.onAgregar(corrida.tipo, destinoDeFila(f, corrida.agrupar), corrida.parte)} />
        ) : null}
      </div>
    </details>
  );
}

function Campo({ id, etiqueta, children }: { id: string; etiqueta: string; children: React.ReactNode }) {
  return (
    <div className="flex flex-col gap-1">
      <label htmlFor={id} className="text-sm font-medium text-[var(--portal-muted)]">{etiqueta}</label>
      {children}
    </div>
  );
}
