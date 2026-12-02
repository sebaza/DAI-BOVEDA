"use client";

// «Escenarios» (DAI Simulador, DAI Quantum): contenedor con el estado de la página y todas las llamadas a la API; los Quantum* solo dibujan.
// Recalcula al mover una palanca con 400 ms de espera; solo la última petición puede actualizar la vista (las anteriores se cancelan) y un
// error nunca deja a la vista cifras viejas como si fueran nuevas. Solo agregados: nunca una cifra ni una lista por persona.
import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { NeuralError, esCancelacion } from "../lib/neural";
import type { BaseQuantum, EscenarioGuardado, FormatoExportacion, ResultadoEjecucion, TipoAlcance, TipoPalanca } from "../lib/quantum";
import { descargarExportacion, ErrorValidacion, quantumApi } from "../lib/quantumApi";
import {
  alcanceDe, aniosProyectados, codigosDelAlcance, construirEscenario, desdeEscenario, estadosIniciales, huellaCalculo, huellaCompleta,
  palancasDelError, pasosComunes, valorNumerico, type EstadoPalanca,
} from "../lib/quantumPalancas";
import { QUANTUM_TEXTOS } from "../lib/quantumTextos";
import { anioVigente, repartirAvisos } from "../lib/quantumVista";
import { Aviso, ErrorCarga, Esqueleto } from "./NeuralUI";
import { QuantumEscenarios } from "./QuantumEscenarios";
import { QuantumLineaTiempo } from "./QuantumLineaTiempo";
import { QuantumMetodologia } from "./QuantumMetodologia";
import { QuantumPalancas } from "./QuantumPalancas";
import { QuantumFlujos, QuantumResultados } from "./QuantumResultados";

const TX = QUANTUM_TEXTOS;
const ESPERA_MS = 400;
type Alcance = { tipo: TipoAlcance; valor: string };
type Fallo = { mensaje: string; status: number | null; campo: string | null };
/** `alcance`: clave del alcance para el que se pidió el resultado (no se muestra con los datos de otro alcance). */
type Ejecucion = { fase: "cargando" | "ok" | "error"; resultado: ResultadoEjecucion | null; fallo: Fallo | null; alcance: string };

/** `ejecuta`: la acción corre un escenario, así que un 503 significa que no se pudo auditar y no hay resultado. */
function falloDe(e: unknown, ejecuta = false): Fallo {
  if (e instanceof ErrorValidacion) return { mensaje: e.message, status: 422, campo: e.campo };
  if (e instanceof NeuralError) return { mensaje: ejecuta && e.status === 503 ? TX.pagina.auditoria : e.message, status: e.status, campo: null };
  return { mensaje: "No se pudo conectar con el servidor.", status: null, campo: null };
}

export function SimuladorQuantum() {
  const [intento, setIntento] = useState(0);
  const [inicial, setInicial] = useState<{ fase: "cargando" } | { fase: "ok"; base: BaseQuantum } | { fase: "error"; fallo: Fallo }>({ fase: "cargando" });
  useEffect(() => {
    const ctrl = new AbortController();
    setInicial({ fase: "cargando" });
    quantumApi.base("ucn", "", ctrl.signal).then((base) => setInicial({ fase: "ok", base })).catch((e: unknown) => {
      if (!esCancelacion(e) && !ctrl.signal.aborted) setInicial({ fase: "error", fallo: falloDe(e) });
    });
    return () => ctrl.abort();
  }, [intento]);
  return (
    <div className="space-y-5">
      <header className="max-w-3xl">
        <h2 className="portal-title text-2xl font-bold text-[var(--portal-fg)]">{TX.pagina.titulo}</h2>
        <p className="mt-2 text-base leading-7 text-[var(--portal-fg)]">{TX.pagina.intro}</p>
      </header>
      {inicial.fase === "cargando" ? <Esqueleto filas={6} alto="h-10" /> : null}
      {inicial.fase === "error" ? <ErrorCarga mensaje={inicial.fallo.mensaje} status={inicial.fallo.status} onReintentar={() => setIntento((n) => n + 1)} /> : null}
      {inicial.fase === "ok" ? <Escenarios inicial={inicial.base} /> : null}
    </div>
  );
}

function Escenarios({ inicial }: { inicial: BaseQuantum }) {
  const [alcance, setAlcance] = useState<Alcance>({ tipo: "ucn", valor: "" });
  const [horizonte, setHorizonte] = useState(10);
  const [nombre, setNombre] = useState<string>(TX.filtros.nombreInicial);
  const [estados, setEstados] = useState<EstadoPalanca[]>(() => estadosIniciales(inicial.palancas));
  const [editable, setEditable] = useState(true);
  const [guardados, setGuardados] = useState<EscenarioGuardado[]>([]);
  const [seleccionId, setSeleccionId] = useState("");
  const [base, setBase] = useState<{ clave: string; datos: BaseQuantum } | null>({ clave: "ucn|", datos: inicial });
  const [ejec, setEjec] = useState<Ejecucion>({ fase: "cargando", resultado: null, fallo: null, alcance: "ucn|" });
  const [reintento, setReintento] = useState(0);
  const [anioLinea, setAnioLinea] = useState<number | null>(null);
  const [ocupado, setOcupado] = useState(false);
  const [mensaje, setMensaje] = useState<{ ok: boolean; texto: string } | null>(null);
  const [falloPagina, setFalloPagina] = useState<Fallo | null>(null);
  const yaCalculo = useRef(false);

  const claveAlcance = `${alcance.tipo}|${alcance.valor}`;
  const alcanceCompleto = alcance.tipo === "ucn" || alcance.valor !== "";
  const alcanceVista = useMemo(() => alcanceDe(alcance.tipo, alcance.valor), [alcance]);
  const baseVigente = base?.clave === claveAlcance ? base.datos : null;
  const anioCorte = ejec.resultado?.anios[0] ?? Math.max(...inicial.historico.filter((h) => h.matricula_activa !== null).map((h) => h.anio));
  const anios = useMemo(() => aniosProyectados(Number.isFinite(anioCorte) ? anioCorte : null, horizonte), [anioCorte, horizonte]);
  const guardado = guardados.find((g) => g.id === seleccionId) ?? null;
  const semilla = guardado?.escenario.semilla;
  const realizaciones = guardado?.escenario.realizaciones;
  const escenario = useMemo(
    () => construirEscenario({ nombre, alcance: alcanceVista, horizonte, estados, aniosProyectados: anios, semilla, realizaciones }),
    [nombre, alcanceVista, horizonte, estados, anios, semilla, realizaciones],
  );
  const sinCambios = guardado !== null && huellaCalculo(escenario) === huellaCalculo(guardado.escenario);
  const sucio = guardado !== null && huellaCompleta(escenario) !== huellaCompleta(guardado.escenario);
  const pasos = baseVigente ? pasosComunes(baseVigente.palancas.find((p) => p.tipo === "vacantes")?.pasos ?? null, codigosDelAlcance(inicial.catalogo, alcanceVista)) : null;

  // Catálogo y palancas de la UCN (no cambian con el alcance); la lista de escenarios guardados.
  const refrescarLista = useCallback(async () => { setGuardados((await quantumApi.listar()).filter((g) => !g.archivado)); }, []);
  useEffect(() => { refrescarLista().catch((e: unknown) => setFalloPagina(falloDe(e))); }, [refrescarLista]);

  // Datos históricos del alcance elegido.
  useEffect(() => {
    if (baseVigente || !alcanceCompleto) return;
    const ctrl = new AbortController();
    quantumApi.base(alcance.tipo, alcance.valor, ctrl.signal).then((datos) => setBase({ clave: claveAlcance, datos })).catch((e: unknown) => {
      if (!esCancelacion(e) && !ctrl.signal.aborted) setFalloPagina(falloDe(e));
    });
    return () => ctrl.abort();
  }, [alcance, claveAlcance, baseVigente, alcanceCompleto]);

  // Ejecución: espera 400 ms tras el último cambio (sin espera la primera vez) y cancela la petición anterior; solo la vigente actualiza la vista.
  useEffect(() => {
    if (!alcanceCompleto) return;
    const ctrl = new AbortController();
    setEjec((p) => ({ ...p, fase: "cargando", fallo: null }));
    const espera = window.setTimeout(() => {
      const peticion = sinCambios && guardado ? quantumApi.ejecutarGuardado(guardado.id, ctrl.signal) : quantumApi.ejecutar(escenario, ctrl.signal);
      peticion.then((resultado) => {
        if (ctrl.signal.aborted) return;
        yaCalculo.current = true;
        setEjec({ fase: "ok", resultado, fallo: null, alcance: claveAlcance });
      }).catch((e: unknown) => {
        if (esCancelacion(e) || ctrl.signal.aborted) return;
        setEjec({ fase: "error", resultado: null, fallo: falloDe(e, true), alcance: claveAlcance });   // sin resultado: nunca se dejan cifras viejas como si fueran nuevas
      });
    }, yaCalculo.current ? ESPERA_MS : 0);
    return () => { window.clearTimeout(espera); ctrl.abort(); };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [huellaCalculo(escenario), sinCambios, guardado?.id, reintento]);

  const resultado = alcanceCompleto && ejec.alcance === claveAlcance ? ejec.resultado : null;
  const anio = resultado ? anioVigente(resultado.anios, anioLinea) : null;
  const cargando = ejec.fase === "cargando";

  // Errores 422 junto a la palanca; el que no es de una palanca va como mensaje general.
  const errores = useMemo(() => {
    const vacio = { porTipo: {} as Partial<Record<TipoPalanca, string>>, general: null as string | null };
    const f = ejec.fallo;
    if (!f || f.status !== 422) return vacio;
    const activas = estados.filter((e) => valorNumerico(e.valor) !== 0).map((e) => e.tipo);
    const tipos = palancasDelError(f.campo ?? "", f.mensaje, activas);
    return tipos.length === 0 ? { ...vacio, general: f.mensaje } : { ...vacio, porTipo: Object.fromEntries(tipos.map((t) => [t, f.mensaje])) };
  }, [ejec.fallo, estados]);

  const cargarGuardado = (g: EscenarioGuardado) => {
    const { estados: e, exacto } = desdeEscenario(g.escenario, inicial.palancas);
    setAlcance({ tipo: g.escenario.alcance_vista.tipo, valor: g.escenario.alcance_vista.valores[0] ?? "" });
    setHorizonte(g.escenario.horizonte_anios);
    setNombre(g.escenario.nombre);
    setEstados(e);
    setEditable(exacto);
    setSeleccionId(g.id);
  };
  const seleccionar = (id: string) => {
    const g = guardados.find((x) => x.id === id);
    if (g) cargarGuardado(g);
    else { setSeleccionId(""); setEditable(true); }
  };
  const cambiarPalanca = (tipo: TipoPalanca, parche: Partial<Omit<EstadoPalanca, "tipo">>) =>
    setEstados((es) => es.map((e) => (e.tipo === tipo ? { ...e, ...parche } : e)));
  const cambiarAlcance = (a: Alcance) => {
    setAlcance(a);
    setEstados((es) => es.map((e) => (e.tipo === "vacantes" ? { ...e, valor: "0" } : e)));   // los tramos de vacantes dependen del alcance
  };

  /** Acción con la API que muestra su resultado o su error en la página (403, 404 y 503 incluidos). */
  const accion = async (hacer: () => Promise<string>, ejecuta = false) => {
    setOcupado(true);
    setMensaje(null);
    setFalloPagina(null);
    try {
      setMensaje({ ok: true, texto: await hacer() });
    } catch (e) {
      if (e instanceof ErrorValidacion) setMensaje({ ok: false, texto: e.message });
      else setFalloPagina(falloDe(e, ejecuta));
    } finally {
      setOcupado(false);
    }
  };
  const guardar = () => accion(async () => {
    const g = guardado ? await quantumApi.actualizar(guardado.id, escenario) : await quantumApi.guardar(escenario);
    await refrescarLista();
    setSeleccionId(g.id);
    return guardado ? TX.filtros.actualizado : TX.filtros.guardado;
  });
  const duplicar = () => accion(async () => {
    const copia = await quantumApi.duplicar(guardado!.id);
    const lista = (await quantumApi.listar()).filter((g) => !g.archivado);
    setGuardados(lista);
    const g = lista.find((x) => x.id === copia.id) ?? copia;
    cargarGuardado(g);
    return TX.filtros.duplicado;
  });
  const exportar = (f: FormatoExportacion) => accion(async () => { await descargarExportacion(guardado!.id, f); return TX.filtros.descargado; }, true);

  const avisos = resultado ? repartirAvisos(resultado) : null;
  return (
    <div className="space-y-5">
      <QuantumEscenarios
        catalogo={inicial.catalogo} alcance={alcance} onAlcance={cambiarAlcance} horizonte={horizonte} horizontes={inicial.horizontes} onHorizonte={setHorizonte}
        nombre={nombre} onNombre={setNombre} guardados={guardados} seleccionId={seleccionId} onSeleccion={seleccionar} sucio={sucio} ocupado={ocupado}
        onGuardar={guardar} onDuplicar={duplicar} onExportar={exportar}
      />
      {mensaje ? <p role={mensaje.ok ? "status" : "alert"} className={`text-sm font-medium ${mensaje.ok ? "text-[var(--ucn-azul-claro)]" : "text-ucn-tierra-clara"}`}>{mensaje.texto}</p> : null}
      {falloPagina ? <ErrorCarga mensaje={falloPagina.mensaje} status={falloPagina.status} /> : null}
      {guardado && resultado && !resultado.version_vigente ? <Aviso tono="tierra">{TX.filtros.versionAnterior.replace("{version}", inicial.version_datos)}</Aviso> : null}
      {!editable ? <Aviso tono="tierra">{TX.filtros.noEditable}</Aviso> : null}
      <div className="grid min-w-0 gap-5 lg:grid-cols-[minmax(18rem,24rem)_minmax(0,1fr)]">
        <QuantumPalancas
          descriptores={inicial.palancas} estados={estados} onCambio={cambiarPalanca} anios={anios} pasosVacantes={pasos} errores={errores}
          saturadas={avisos?.saturadas ?? []} deshabilitado={!editable}
        />
        <div className="min-w-0">
          {alcance.tipo !== "ucn" && alcance.valor === "" ? <Aviso>{TX.filtros.elegir}</Aviso> : null}
          {ejec.fase === "error" && ejec.fallo ? (
            ejec.fallo.status === 422
              ? <Aviso tono="tierra" titulo={TX.pagina.sinResultado}>{TX.pagina.corrijaPalancas}</Aviso>
              : <ErrorCarga mensaje={ejec.fallo.mensaje} status={ejec.fallo.status} onReintentar={() => setReintento((n) => n + 1)} />
          ) : resultado && baseVigente ? <QuantumResultados base={baseVigente} r={resultado} cargando={cargando} /> : <Esqueleto filas={8} alto="h-10" />}
        </div>
      </div>
      {resultado && anio !== null && ejec.fase !== "error" ? (
        <>
          <QuantumFlujos r={resultado} anio={anio} cargando={cargando} />
          <QuantumLineaTiempo anios={resultado.anios} anio={anio} onAnio={setAnioLinea} />
        </>
      ) : null}
      <QuantumMetodologia r={ejec.fase === "error" ? null : resultado} />
    </div>
  );
}
