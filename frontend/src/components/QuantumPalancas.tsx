"use client";

// Panel de variables de DAI Quantum: una fila por variable con su ajuste principal (todo el alcance de la vista) y, si se quiere, ajustes adicionales para
// otras facultades, unidades o carreras. Presentacional: el estado y las llamadas viven en SimuladorQuantum.
import { useEffect, useState } from "react";

import type { Alcance, CatalogoPrograma, PalancaDescriptor, TipoPalanca } from "../lib/quantum";
import {
  avisoSuperposicion, bloqueoIngreso, claveDestino, etiquetaDestino, sumaFueraDeRango, textoBloqueo, type ContextoAjustes, type ParcheAjuste,
} from "../lib/quantumAjustes";
import { destinoEfectivo, esGrupal, estaActiva, pasosDelAlcance, variableOfrecida, type EstadoPalanca } from "../lib/quantumPalancas";
import { GRUPOS_PALANCAS } from "../lib/quantumTablero";
import { acortar } from "../lib/quantumAjustesVista";
import { CLAVE_OCULTAS, leerOcultas, marcarVariable, sinLasEnUso, variableVisible } from "../lib/simuladorVariables";
import { QUANTUM_TEXTOS } from "../lib/quantumTextos";
import type { DescriptoresPorDestino } from "../lib/useDescriptoresDestino";
import { BOTON, CARD, Titulo } from "./NeuralUI";
import { ListaAvisos } from "./QuantumAvisos";
import { AjusteControles } from "./QuantumAjusteControles";
import { SimuladorElegirVariables } from "./SimuladorElegirVariables";

const TX = QUANTUM_TEXTOS.palancas;
const TXA = TX.ajustes;
const ID_ELEGIR = "quantum-elegir-variables";
const TIPOS_CONOCIDOS = GRUPOS_PALANCAS.flatMap((g) => g.tipos);

export interface PropsPalancas {
  descriptores: readonly PalancaDescriptor[];
  estados: readonly EstadoPalanca[];
  /** Cambia un ajuste de una variable: `id` es `principal` o el de un ajuste adicional; el parche puede traer un destino nuevo. */
  onCambio: (tipo: TipoPalanca, id: string, parche: ParcheAjuste) => void;
  onQuitar: (tipo: TipoPalanca, id: string) => void;
  /** Años proyectados que se pueden elegir como inicio o fin de un ajuste. */
  anios: readonly number[];
  /** Cambios de vacantes comunes a las carreras del alcance; `null`: las vacantes no se pueden mover para este alcance. */
  pasosVacantes: readonly number[] | null;
  /** Mensajes 422 por variable y el que no corresponde a ninguna. */
  errores: { porTipo: Partial<Record<TipoPalanca, string>>; general: string | null };
  /** Códigos `saturada:<cod>` del resultado: el cambio pedido no se logró por completo. */
  saturadas: readonly string[];
  deshabilitado: boolean;
  /** Descriptores del alcance elegido (cuántas carreras alcanza cada variable y el tope en personas); `null` mientras se cargan. */
  descriptoresAlcance: readonly PalancaDescriptor[] | null;
  /** Descriptores de cada destino de los ajustes adicionales, por clave de alcance. */
  descriptoresDestino: DescriptoresPorDestino;
  /** El alcance reúne más de una carrera: cada variable se aplica a cada una con el valor completo. */
  grupal: boolean;
  /** D142: hay datos de costos; en una vista de carreras, planta y honorarios no se ofrecen y se explica por qué. */
  costosDisponible?: boolean;
  /** Cómo se llama el alcance en la lectura de la tasa («UCN», la facultad o la carrera). */
  nombreAlcance?: string;
  catalogo: readonly CatalogoPrograma[];
  /** Alcance de la vista: los destinos de los ajustes se eligen dentro de él. */
  vista: Alcance;
}

export function QuantumPalancas(p: PropsPalancas) {
  const ctx: ContextoAjustes = { catalogo: p.catalogo, vista: p.vista, anios: p.anios };
  const filasDe = (tipos: readonly TipoPalanca[]) => tipos.flatMap((tipo) => {
    const d = p.descriptores.find((x) => x.tipo === tipo);
    const e = p.estados.find((x) => x.tipo === tipo);
    if (!d || !e) return [];
    // Una variable que esta vista no ofrece (planta y honorarios en una vista de carreras) solo se muestra si ya tiene ajustes puestos, para poder verlos y quitarlos.
    const ofrecida = variableOfrecida(tipo, p.vista, p.descriptoresAlcance);
    return ofrecida || (e.extras ?? []).length > 0 ? [{ tipo, d, e, ofrecida }] : [];
  });
  const enUso = (tipo: TipoPalanca, e: EstadoPalanca) => estaActiva(e) || (e.extras ?? []).length > 0 || !!p.errores.porTipo[tipo];
  // All shown by default; the stored choice is read after mounting so server and client render the same first page.
  const [ocultas, setOcultas] = useState<readonly TipoPalanca[]>([]);
  const elegirOcultas = (nuevas: readonly TipoPalanca[]) => {
    setOcultas(nuevas);
    try { window.localStorage.setItem(CLAVE_OCULTAS, JSON.stringify(nuevas)); } catch { /* private mode: the choice lasts for this visit */ }
  };
  useEffect(() => {
    try { setOcultas(leerOcultas(window.localStorage.getItem(CLAVE_OCULTAS), TIPOS_CONOCIDOS)); } catch { /* storage blocked: show all */ }
  }, []);
  const usadas = p.estados.filter((e) => enUso(e.tipo, e)).map((e) => e.tipo);
  useEffect(() => {
    const nuevas = sinLasEnUso(ocultas, usadas);
    if (nuevas !== ocultas) elegirOcultas(nuevas);
  }, [ocultas, usadas.join(",")]); // eslint-disable-line react-hooks/exhaustive-deps

  const ofrecidas = GRUPOS_PALANCAS.map((g) => ({
    g, filas: filasDe(g.tipos).map((f) => ({ ...f, enUso: enUso(f.tipo, f.e), visible: variableVisible(f.tipo, ocultas, enUso(f.tipo, f.e)) })),
  }));
  const grupos = ofrecidas.map(({ g, filas: todas }) => {
    const filas = todas.filter((f) => f.visible);
    const avisoCostos = g.id === "finanzas" && !!p.costosDisponible && p.vista.tipo === "carreras";
    // D151: AFD y FBD solo rigen para toda la UCN; en otra vista se avisa (el servidor las ofrece solo con los datos de la planilla, que el descriptor de toda la UCN trae).
    const avisoEstado = g.id === "estado" && p.vista.tipo !== "ucn" && g.tipos.some((tipo) => p.descriptores.some((x) => x.tipo === tipo));
    if (filas.length === 0 && !avisoCostos && !avisoEstado) return null;
    const idGrupo = `quantum-palancas-g-${g.id}`;
    return (
      <div key={g.id} role="group" aria-labelledby={idGrupo}>
        <h4 id={idGrupo} className="mb-2 text-sm font-semibold text-[var(--portal-fg)]">{QUANTUM_TEXTOS.tablero.riel.grupos[g.id]}</h4>
        <ul className="space-y-2">
          {filas.map(({ tipo, d, e, ofrecida }) => (
            <FilaPalanca key={tipo} d={d} e={e} sinPrincipal={!ofrecida} estados={p.estados} ctx={ctx} dAlcance={p.descriptoresAlcance?.find((x) => x.tipo === tipo) ?? null} descriptoresDestino={p.descriptoresDestino}
              grupal={p.grupal} anios={p.anios} nombreAlcance={p.nombreAlcance ?? TX.alcanceNombre.ucn} pasos={p.pasosVacantes} error={p.errores.porTipo[tipo] ?? null}
              deshabilitado={p.deshabilitado} onCambio={(id, parche) => p.onCambio(tipo, id, parche)}
              onQuitar={(id) => p.onQuitar(tipo, id)} />
          ))}
        </ul>
        {avisoCostos ? <p className="mt-2 text-sm text-[var(--portal-muted)]">{TX.costos.soloAlcanceAmplio}</p> : null}
        {avisoEstado ? <p className="mt-2 text-sm text-[var(--portal-muted)]">{TX.estado.soloUcn}</p> : null}
      </div>
    );
  });
  return (
    <section className={`${CARD} min-w-0`} aria-labelledby="quantum-palancas-t">
      <Titulo sub={<span title={TX.ayudaDetalle}>{TX.ayuda}<span className="sr-only"> {TX.ayudaDetalle}</span></span>}><span id="quantum-palancas-t">{TX.titulo}</span></Titulo>
      {p.errores.general ? <div role="alert" className="mb-3 rounded-md border border-[var(--alerta-media)] bg-[var(--ucn-tierra-suave)] px-3 py-2 text-sm text-[var(--portal-fg)]"><p className="font-semibold">{TX.errorGeneral}</p><p>{p.errores.general}</p></div> : null}
      <SimuladorElegirVariables
        idBoton={ID_ELEGIR}
        grupos={ofrecidas.filter(({ filas }) => filas.length > 0).map(({ g, filas }) => ({ id: g.id, titulo: QUANTUM_TEXTOS.tablero.riel.grupos[g.id], variables: filas }))}
        onMarcar={(tipo, mostrar) => elegirOcultas(marcarVariable(ocultas, tipo, mostrar))} onTodas={() => elegirOcultas([])}
      />
      <div className="space-y-4">{grupos}</div>
      {p.saturadas.length > 0 ? <div className="mt-4"><ListaAvisos avisos={p.saturadas} /></div> : null}
    </section>
  );
}

interface PropsFila {
  d: PalancaDescriptor; e: EstadoPalanca; estados: readonly EstadoPalanca[]; ctx: ContextoAjustes; dAlcance: PalancaDescriptor | null; descriptoresDestino: DescriptoresPorDestino;
  grupal: boolean; anios: readonly number[]; nombreAlcance: string; pasos: readonly number[] | null; error: string | null; deshabilitado: boolean;
  /** La vista no ofrece la variable: no hay ajuste principal, solo los adicionales que ya existan. */
  sinPrincipal: boolean;
  onCambio: (id: string, parche: ParcheAjuste) => void; onQuitar: (id: string) => void;
}

/** La variable: su ajuste principal y los adicionales por destino (de un escenario guardado o de «Comparar dónde rinde»), de solo lectura en el destino. */
function FilaPalanca({ d, e, sinPrincipal, estados, ctx, dAlcance, descriptoresDestino, grupal, anios, nombreAlcance, pasos, error, deshabilitado, onCambio, onQuitar }: PropsFila) {
  const tipo = e.tipo;
  const nombre = TX.nombres[tipo];
  const extras = e.extras ?? [];
  const superposicion = avisoSuperposicion(estados, tipo, ctx);
  const suma = sumaFueraDeRango(estados, tipo, ctx, d);
  const bloqueoDe = (id: string) => textoBloqueo(bloqueoIngreso(estados, tipo, id, ctx), tipo, ctx.catalogo);
  return (
    <li className={`rounded-md border px-2.5 py-2 ${error ? "border-[var(--alerta-media)]" : "border-[var(--boveda-linea)]"}`}>
      {sinPrincipal ? <><p className="text-sm font-semibold text-[var(--portal-fg)]">{nombre}</p>{error ? <p role="alert" className="text-sm font-medium text-ucn-tierra-clara">{error}</p> : null}</> : (
        <AjusteControles idAjuste={`ajuste-${tipo}-principal`} tipo={tipo} d={d} e={e} dAlcance={dAlcance} grupal={grupal} anios={anios} nombreAlcance={nombreAlcance} nombre={nombre} encabezado={nombre} pasos={pasos} error={error}
          deshabilitado={deshabilitado} bloqueo={bloqueoDe("principal")} onCambio={(parche) => onCambio("principal", parche)} />
      )}
      {extras.length > 0 ? (
        <ul className="mt-2 space-y-2" aria-label={`${nombre}: ${TXA.activosTitulo}`}>
          {extras.map((x) => {
            const etiqueta = etiquetaDestino(x.destino, ctx.catalogo);
            const nombreAjuste = `${nombre} · ${etiqueta}`;
            const entrada = descriptoresDestino.get(claveDestino(destinoEfectivo(x.destino, ctx.catalogo, ctx.vista)));
            const dDestino = entrada?.find((y) => y.tipo === tipo) ?? null;
            return (
              <li key={x.id} className="rounded-md border border-[var(--boveda-linea)] bg-white/[0.03] px-2.5 py-2">
                <AjusteControles tipo={tipo} d={d} e={x} dAlcance={dDestino} dRespaldo={dAlcance} grupal={esGrupal(x.destino)} anios={anios} nombreAlcance={etiqueta} nombre={nombreAjuste}
                  encabezado={<span title={etiqueta}>{acortar(etiqueta, 36)}</span>} idAjuste={`ajuste-${tipo}-${x.id}`} pasos={pasosDelAlcance(dDestino?.pasos_alcance)} cargando={entrada === undefined} error={null} deshabilitado={deshabilitado} bloqueo={bloqueoDe(x.id)}
                  onCambio={(parche) => onCambio(x.id, parche)}
                  acciones={(
                    <button type="button" className={`${BOTON} !h-7 !w-7 !px-0`} disabled={deshabilitado} aria-label={TXA.quitarDe.replace("{nombre}", nombre).replace("{destino}", etiqueta)} title={TXA.quitar}
                      onClick={() => { onQuitar(x.id); window.requestAnimationFrame(() => document.getElementById(`ajuste-${tipo}-principal`)?.focus()); }}><span aria-hidden="true">{TXA.icono.quitar}</span></button>
                  )} />
              </li>
            );
          })}
        </ul>
      ) : null}
      {superposicion ? <p role="status" className="mt-2 text-sm text-[var(--portal-fg)]">{superposicion}</p> : null}
      {suma ? <p role="status" className="mt-2 text-sm font-medium text-ucn-tierra-clara">{suma.mensaje}</p> : null}
    </li>
  );
}
