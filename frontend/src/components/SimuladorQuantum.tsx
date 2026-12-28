"use client";

// «Escenarios» (DAI Simulador, DAI Quantum): contenedor con el estado de la página y todas las llamadas a la API; los Quantum* solo dibujan.
// Recalcula al mover una palanca con 400 ms de espera; solo la última petición puede actualizar la vista (las anteriores se cancelan) y un
// error nunca deja a la vista cifras viejas como si fueran nuevas. Solo agregados: nunca una cifra ni una lista por persona.
import { createPortal } from "react-dom";
import { useCallback, useEffect, useMemo, useReducer, useRef, useState } from "react";

import { esCancelacion } from "../lib/neural";
import type { Alcance as AlcanceEscenario, BaseQuantum, EscenarioGuardado, FormatoExportacion, OrigenTexto, TipoAlcance, TipoPalanca } from "../lib/quantum";
import { descargarExportacion, ErrorValidacion, exportarEscenariosLocales, importarEscenariosLocales, quantumApi, USA_MOTOR_NAVEGADOR } from "../lib/quantumApi";
import { agregarAjuste, agregarAjusteConValor, alcanceCompleto, cambiarAjuste, claveVista, parametrosBaseVista, quitarAjuste, reubicarAjustes, type ParcheAjuste } from "../lib/quantumAjustes";
import {
  alcanceDeValores, aniosProyectados, construirEscenario, destinoEfectivo, desdeEscenario, esGrupal, estadosIniciales, huellaCalculo, huellaCompleta,
  estaActiva, etiquetaAlcance, palancasDelError, pasosDelAlcance, todosLosAjustes, unidadInicial, valorNumerico, type EstadoPalanca, type ParteAjuste,
} from "../lib/quantumPalancas";
import { acortar, gruposDeFichas, ajustesDeFila, esNombreSugerido, fichasAjustes, mapaAlcanzados, nombreSugerido, nombreUnico, textoCambioAjuste, type Ficha } from "../lib/quantumAjustesVista";
import { ID_PRINCIPAL } from "../lib/quantumPalancas";
import { useDescriptoresDestino } from "../lib/useDescriptoresDestino";
import { ejecucionInicial, falloBaseVisible, falloDe, reducirEjecucion, type Fallo, type FalloBase } from "../lib/quantumEjecucion";
import { agruparAvisos, contextoAvisos, separarNotas, textoRielActivas } from "../lib/quantumTablero";
import { QUANTUM_TEXTOS } from "../lib/quantumTextos";
import { anioVigente, avisoMotorGuardado, avisoVersionGuardado, puedeModificar, repartirAvisos } from "../lib/quantumVista";
import { usuarioDeEscenarios, type UsuarioEscenarios } from "../lib/quantumUsuario";
import { Aviso, BOTON, ErrorCarga, Esqueleto } from "./NeuralUI";
import { ChipAvisos, ChipNotas, ListaAvisos } from "./QuantumAvisos";
import { QuantumCampus } from "./QuantumCampus";
import { QuantumComparar } from "./QuantumComparar";
import { QuantumFichas } from "./QuantumFichas";
import { QuantumDetalle } from "./QuantumDetalle";
import { QuantumEscenarios } from "./QuantumEscenarios";
import { QuantumOrigenTexto } from "./QuantumOrigenTexto";
import { QuantumTexto, type ResultadoTexto } from "./QuantumTexto";
import { QuantumIngresosGrafico } from "./QuantumIngresos";
import { QuantumMetodologia } from "./QuantumMetodologia";
import { QuantumPalancas } from "./QuantumPalancas";
import { QuantumPreparandoMotor } from "./QuantumPreparandoMotor";
import { MODO_COHORTE_INICIAL, escalarRadiografia, type ModoCohorte } from "../lib/quantumRadiografia";
import { QuantumRecorrido } from "./QuantumRecorrido";
import { PAR_GRAFICOS, QuantumMatricula, QuantumNotasGraficos } from "./QuantumResultados";
import { QuantumPorQue } from "./QuantumPorQue";
import { QuantumFinanzas } from "./QuantumFinanzas";
import { QuantumResumen } from "./QuantumResumen";
import { conclusionCampus, conclusionEscenarios, conclusionFinanzas, hayEscenario } from "../lib/simuladorConclusiones";
import { escribirEnlace, leerEnlace } from "../lib/simuladorEnlace";

const TX = QUANTUM_TEXTOS;
const RIEL = TX.tablero.riel;
const ESPERA_MS = 400;
/** Tope del archivo de escenarios que se importa (cada escenario pesa pocos KB). */
const MAX_ARCHIVO_BYTES = 5_000_000;
type Alcance = { tipo: TipoAlcance; valores: string[] };
/** «Campus» y «Finanzas» muestran el mismo escenario (sobre el mapa de las sedes y como cadena del ingreso al resultado de la UCN): solo cambia la columna de resultados. */
export type VistaSimulador = "escenarios" | "campus" | "finanzas";
const TITULOS: Record<VistaSimulador, { titulo: string; intro: string }> = {
  escenarios: { titulo: TX.pagina.titulo, intro: TX.pagina.intro },
  campus: { titulo: TX.pagina.tituloCampus, intro: TX.pagina.introCampus },
  finanzas: { titulo: TX.pagina.tituloFinanzas, intro: TX.pagina.introFinanzas },
};
export function SimuladorQuantum({ vista, onVista, consulta, onDatos }: {
  vista: VistaSimulador; onVista: (v: VistaSimulador) => void;
  /** Query string read on mount: scope and horizon of a shared link. */
  consulta: string;
  /** Data version and cut year of the loaded model, for the line under the title. */
  onDatos: (version: string, corte: number) => void;
}) {
  const [intento, setIntento] = useState(0);
  const [ranuraAvisos, setRanuraAvisos] = useState<HTMLElement | null>(null);
  const [inicial, setInicial] = useState<{ fase: "cargando" } | { fase: "ok"; base: BaseQuantum } | { fase: "error"; fallo: Fallo }>({ fase: "cargando" });
  useEffect(() => {
    const ctrl = new AbortController();
    setInicial({ fase: "cargando" });
    quantumApi.base("ucn", "", ctrl.signal).then((base) => setInicial({ fase: "ok", base })).catch((e: unknown) => {
      if (!esCancelacion(e) && !ctrl.signal.aborted) setInicial({ fase: "error", fallo: falloDe(e) });
    });
    return () => ctrl.abort();
  }, [intento]);
  useEffect(() => {
    if (inicial.fase === "ok") onDatos(inicial.base.version_datos, anioDeCorte(inicial.base));
  }, [inicial, onDatos]);
  return (
    <div className="space-y-3">
      {/* Los avisos plegables de la pestaña (Escenarios) se dibujan aquí, a la derecha del título; abiertos, ocupan todo el ancho bajo él. */}
      <header className="flex flex-wrap items-center gap-x-3 gap-y-2">
        <h2 className="portal-title mr-auto text-xl font-bold text-[var(--portal-fg)]">{TITULOS[vista].titulo}</h2>
        <div ref={setRanuraAvisos} className="contents" />
        <p className="hidden basis-full text-sm leading-6 text-[var(--portal-muted)] sm:block">{TITULOS[vista].intro}</p>
      </header>
      {inicial.fase === "cargando" && USA_MOTOR_NAVEGADOR ? <QuantumPreparandoMotor /> : null}
      {inicial.fase === "cargando" ? <Esqueleto filas={6} alto="h-10" /> : null}
      {inicial.fase === "error" ? <ErrorCarga mensaje={inicial.fallo.mensaje} status={inicial.fallo.status} onReintentar={() => setIntento((n) => n + 1)} /> : null}
      {inicial.fase === "ok" ? <Escenarios inicial={inicial.base} consulta={consulta} ranuraAvisos={ranuraAvisos} vista={vista} onVista={onVista} /> : null}
    </div>
  );
}

/** Last year with observed enrollment: the cut year of the model. */
const anioDeCorte = (b: BaseQuantum): number => Math.max(...b.historico.filter((h) => h.matricula_activa !== null).map((h) => h.anio));

function Escenarios({ inicial, consulta, ranuraAvisos, vista, onVista }: { inicial: BaseQuantum; consulta: string; ranuraAvisos: HTMLElement | null; vista: VistaSimulador; onVista: (v: VistaSimulador) => void }) {
  const enCampus = vista === "campus";
  const enFinanzas = vista === "finanzas";
  const enEscenarios = vista === "escenarios";
  // El mapa y las finanzas se montan al abrir su pestaña por primera vez; después las tres vistas se ocultan sin desmontarse y conservan lo elegido en ellas.
  const [campusVisto, setCampusVisto] = useState(enCampus);
  if (enCampus && !campusVisto) setCampusVisto(true);
  const [finanzasVisto, setFinanzasVisto] = useState(enFinanzas);
  if (enFinanzas && !finanzasVisto) setFinanzasVisto(true);
  // Año de referencia de la planilla (D152): lo elige «Finanzas» y lo usan su cadena, la salud financiera y la tarjeta «Resultado UCN».
  const [anioReferencia, setAnioReferencia] = useState<number | null>(null);
  // Facultad que «Finanzas» pide ver en «Campus»; `n` crece en cada petición para que repetirla vuelva a aplicarse.
  const [pedidaCampus, setPedidaCampus] = useState<{ facultad: string; n: number } | null>(null);
  // Un botón que lleva a otra pestaña deja a la persona en su contenido, que empieza bajo el resumen: si no, vería solo la parte de arriba, igual en las tres.
  const [salto, setSalto] = useState<{ id: string; n: number } | null>(null);
  useEffect(() => {
    const destino = salto ? document.getElementById(salto.id) : null;
    destino?.scrollIntoView({ block: "start" });
    destino?.focus({ preventScroll: true });
  }, [salto]);
  const irA = (v: "campus" | "finanzas") => { setSalto((s) => ({ id: `quantum-vista-${v}`, n: (s?.n ?? 0) + 1 })); onVista(v); };
  const verEnCampus = (facultad: string) => { setPedidaCampus((p) => ({ facultad, n: (p?.n ?? 0) + 1 })); irA("campus"); };
  const [enlace] = useState(() => leerEnlace(consulta, inicial.catalogo, inicial.horizontes));
  const [alcance, setAlcance] = useState<Alcance>({ tipo: enlace.tipo, valores: enlace.valores });
  const [horizonte, setHorizonte] = useState(enlace.horizonte);
  const [nombre, setNombre] = useState<string>(TX.filtros.nombreInicial);
  // El nombre se propone a partir de las variables mientras la persona no lo toque y no haya un escenario guardado cargado.
  const [nombreEditado, setNombreEditado] = useState(false);
  const revisarNombre = useRef(false);
  const [estados, setEstados] = useState<EstadoPalanca[]>(() => {
    // A linked scope that is a single programme starts with its own default unit, as when it is picked by hand.
    const grupal = esGrupal(alcanceDeValores(enlace.tipo, enlace.valores));
    return estadosIniciales(inicial.palancas, true).map((e) => {
      const d = inicial.palancas.find((x) => x.tipo === e.tipo);
      return e.tipo === "matricula_nueva" && d && !grupal ? { ...e, unidad: unidadInicial(d, false) } : e;
    });
  });
  const [editable, setEditable] = useState(true);
  // D144: cómo se creó el escenario en edición cuando vino de un texto (se guarda con él; no entra en las cifras).
  const [origenTexto, setOrigenTexto] = useState<OrigenTexto | null>(null);
  const [guardados, setGuardados] = useState<EscenarioGuardado[]>([]);
  const [seleccionId, setSeleccionId] = useState("");
  const [base, setBase] = useState<{ clave: string; datos: BaseQuantum } | null>({ clave: "ucn|", datos: inicial });
  const [ejec, despachar] = useReducer(reducirEjecucion, "ucn|", ejecucionInicial);
  const peticion = useRef(0);
  const [reintento, setReintento] = useState(0);
  // Un solo selector para las dos tarjetas de «El recorrido de una generación»: «Porcentajes» (de los ingresos base y del arancel facturado base) o «Cantidades» (la generación del año de referencia a su tamaño proyectado).
  const [modoCohorte, setModoCohorte] = useState<ModoCohorte>(MODO_COHORTE_INICIAL);
  const [anioLinea, setAnioLinea] = useState<number | null>(null);
  // «Ver investigación aparte» (D142): solo cambia cómo se muestra el margen; no es parte del escenario ni se envía al motor.
  const [aparte, setAparte] = useState(false);
  // Tipo de la última variable que movió la persona (cambiar, agregar o quitar): «Por qué cambia» abre su bloque.
  const [ultimaMovida, setUltimaMovida] = useState<TipoPalanca | null>(null);
  // Por debajo de 1024 px el riel de palancas es un panel plegable sobre los resultados; desde 1024 px siempre está a la vista.
  const [rielAbierto, setRielAbierto] = useState(false);
  // Confirmación breve de la última acción sobre un ajuste (región en vivo educada, se apaga sola) y el ajuste al que llevar el foco desde una ficha.
  const [aviso, setAviso] = useState<{ n: number; texto: string } | null>(null);
  const [enfocar, setEnfocar] = useState<string | null>(null);
  const [ocupado, setOcupado] = useState(false);
  const [mensaje, setMensaje] = useState<{ ok: boolean; texto: string } | null>(null);
  const [falloPagina, setFalloPagina] = useState<Fallo | null>(null);
  const [falloBase, setFalloBase] = useState<FalloBase | null>(null);
  const [falloLista, setFalloLista] = useState<Fallo | null>(null);
  const [reintentoBase, setReintentoBase] = useState(0);
  const [reintentoLista, setReintentoLista] = useState(0);
  const yaCalculo = useRef(false);
  // Quién mira (solo para mostrar «Archivar»; el backend es quien autoriza). Se lee tras montar: en el servidor no hay sesión. Con el motor en el navegador, quien lo usa es dueño de sus escenarios.
  const [usuario, setUsuario] = useState<UsuarioEscenarios | null>(null);
  useEffect(() => setUsuario(usuarioDeEscenarios(USA_MOTOR_NAVEGADOR)), []);

  const alcanceVista = useMemo(() => alcanceDeValores(alcance.tipo, alcance.valores), [alcance]);
  const claveAlcance = claveVista(alcanceVista);
  const vistaCompleta = alcanceCompleto(alcanceVista);
  const baseVigente = base?.clave === claveAlcance ? base.datos : null;
  const anioCorte = ejec.resultado?.anios[0] ?? anioDeCorte(inicial);
  const anios = useMemo(() => aniosProyectados(Number.isFinite(anioCorte) ? anioCorte : null, horizonte), [anioCorte, horizonte]);
  const guardado = guardados.find((g) => g.id === seleccionId) ?? null;
  const semilla = guardado?.escenario.semilla;
  const realizaciones = guardado?.escenario.realizaciones;
  const escenario = useMemo(
    () => construirEscenario({ nombre, alcance: alcanceVista, horizonte, estados, aniosProyectados: anios, semilla, realizaciones, catalogo: inicial.catalogo, origenTexto }),
    [nombre, alcanceVista, horizonte, estados, anios, semilla, realizaciones, inicial.catalogo, origenTexto],
  );
  // Un escenario que el formulario no puede representar siempre se calcula tal como se guardó, y no se puede sobrescribir desde el formulario.
  const usaGuardado = guardado !== null && (!editable || huellaCalculo(escenario) === huellaCalculo(guardado.escenario));
  const sucio = guardado !== null && editable && huellaCompleta(escenario) !== huellaCompleta(guardado.escenario);
  // Descriptores de cada destino de los ajustes adicionales (a `base(alcance)`, con caché); se piden cuando ya llegó la `base` de la vista.
  const destinos = useMemo(() => estados.flatMap((e) => (e.extras ?? []).map((x) => destinoEfectivo(x.destino, inicial.catalogo, alcanceVista))), [estados, inicial.catalogo, alcanceVista]);
  const descriptoresDestino = useDescriptoresDestino(destinos, baseVigente !== null);
  const pasos = baseVigente ? pasosDelAlcance(baseVigente.palancas.find((p) => p.tipo === "vacantes")?.pasos_alcance) : null;

  // Catálogo y palancas de la UCN (no cambian con el alcance); la lista de escenarios guardados.
  const refrescarLista = useCallback(async () => { setGuardados((await quantumApi.listar()).filter((g) => !g.archivado)); }, []);
  useEffect(() => {
    setFalloLista(null);
    refrescarLista().catch((e: unknown) => setFalloLista(falloDe(e)));
  }, [refrescarLista, reintentoLista]);

  // Datos históricos del alcance elegido.
  const paramsBase = useMemo(() => parametrosBaseVista(alcanceVista, inicial.catalogo), [alcanceVista, inicial.catalogo]);
  useEffect(() => {
    if (baseVigente || !vistaCompleta) return;
    const ctrl = new AbortController();
    setFalloBase(null);
    quantumApi.base(paramsBase.tipo, paramsBase.valor, ctrl.signal).then((datos) => setBase({ clave: claveAlcance, datos })).catch((e: unknown) => {
      if (!esCancelacion(e) && !ctrl.signal.aborted) setFalloBase({ clave: claveAlcance, fallo: falloDe(e) });
    });
    return () => ctrl.abort();
  }, [alcance, claveAlcance, baseVigente, vistaCompleta, reintentoBase]);

  // The address follows tab, scope and horizon (not the variables), so the view can be shared.
  useEffect(() => {
    const q = escribirEnlace({ vista, tipo: alcance.tipo, valores: alcance.valores, horizonte });
    window.history.replaceState(window.history.state, "", window.location.pathname + q + window.location.hash);
  }, [vista, alcance, horizonte]);

  // Ejecución: espera 400 ms tras el último cambio (sin espera la primera vez) y cancela la petición anterior; solo la vigente actualiza la vista.
  useEffect(() => {
    if (!vistaCompleta) return;
    const ctrl = new AbortController();
    const id = ++peticion.current;
    despachar({ tipo: "inicia", id });
    const espera = window.setTimeout(() => {
      yaCalculo.current = true;
      const pedido = usaGuardado && guardado ? quantumApi.ejecutarGuardado(guardado.id, ctrl.signal) : quantumApi.ejecutar(escenario, ctrl.signal);
      pedido.then((resultado) => despachar({ tipo: "ok", id, resultado, alcance: claveAlcance }))
        .catch((error: unknown) => despachar({ tipo: "falla", id, error, alcance: claveAlcance }));
    }, yaCalculo.current ? ESPERA_MS : 0);
    return () => { window.clearTimeout(espera); ctrl.abort(); };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [huellaCalculo(escenario), usaGuardado, guardado?.id, reintento]);

  const falloBaseActual = falloBaseVisible(falloBase, claveAlcance, vistaCompleta, baseVigente !== null);
  const resultado = vistaCompleta && ejec.alcance === claveAlcance ? ejec.resultado : null;
  const anio = resultado ? anioVigente(resultado.anios, anioLinea) : null;
  const cargando = ejec.fase === "cargando";
  const radiografia = useMemo(() => (resultado?.radiografia ? escalarRadiografia(resultado.radiografia, modoCohorte) : null), [resultado, modoCohorte]);

  // Errores 422 junto a la palanca; el que no es de una palanca va como mensaje general.
  const errores = useMemo(() => {
    const vacio = { porTipo: {} as Partial<Record<TipoPalanca, string>>, general: null as string | null };
    const f = ejec.fallo;
    if (!f || f.status !== 422) return vacio;
    const activas = [...new Set(todosLosAjustes(estados).filter(estaActiva).map((e) => e.tipo))];
    const tipos = palancasDelError(f.campo ?? "", f.mensaje, activas);
    return tipos.length === 0 ? { ...vacio, general: f.mensaje } : { ...vacio, porTipo: Object.fromEntries(tipos.map((t) => [t, f.mensaje])) };
  }, [ejec.fallo, estados]);

  /** Cualquier cambio del escenario deja obsoleto el aviso de la última acción (p. ej. «Escenario guardado.») y el error de la página. */
  const editado = () => { setMensaje(null); setFalloPagina(null); };
  const cargarGuardado = (g: EscenarioGuardado) => {
    editado();
    setUltimaMovida(null);
    const { estados: e, exacto } = desdeEscenario(g.escenario, inicial.palancas);
    setAlcance({ tipo: g.escenario.alcance_vista.tipo, valores: [...g.escenario.alcance_vista.valores] });
    setHorizonte(g.escenario.horizonte_anios);
    setNombre(g.escenario.nombre);
    setNombreEditado(true);
    revisarNombre.current = true;
    setEstados(e);
    setEditable(exacto);
    setOrigenTexto(g.escenario.origen_texto ?? null);
    setSeleccionId(g.id);
  };
  const seleccionar = (id: string) => {
    const g = guardados.find((x) => x.id === id);
    if (g) cargarGuardado(g);
    else { editado(); if (seleccionId !== "") setOrigenTexto(null); setSeleccionId(""); setEditable(true); }
  };
  const ctxAjustes = useMemo(() => ({ catalogo: inicial.catalogo, vista: alcanceVista, anios }), [inicial.catalogo, alcanceVista, anios]);
  const sugerido = useMemo(() => nombreSugerido(estados, ctxAjustes, TX.filtros.nombreInicial), [estados, ctxAjustes]);
  useEffect(() => {
    // A loaded scenario whose name was the suggestion keeps following its variables once they change.
    if (revisarNombre.current) {
      revisarNombre.current = false;
      if (esNombreSugerido(nombre, sugerido)) setNombreEditado(false);
      return;
    }
    if (nombreEditado) return;
    if (seleccionId !== "" && !sucio) return;   // a saved scenario keeps its exact name until something changes
    setNombre(sugerido);
  }, [sugerido, nombreEditado, seleccionId, sucio, nombre]);
  const avisar = (texto: string) => setAviso((x) => ({ n: (x?.n ?? 0) + 1, texto }));
  const ajusteActual = (tipo: TipoPalanca, id: string) => todosLosAjustes(estados).find((a) => a.tipo === tipo && a.id === id);
  const cambiarPalanca = (tipo: TipoPalanca, id: string, parche: ParcheAjuste) => {
    editado();
    setUltimaMovida(tipo);
    const antes = ajusteActual(tipo, id);
    setEstados((es) => cambiarAjuste(es, tipo, id, parche));
    if (parche.destino && antes) avisar(textoCambioAjuste("destino", tipo, antes.destino && parche.destino && tipo === "vacantes" ? { ...antes, valor: "0" } : antes, parche.destino, ctxAjustes));
  };
  const agregarProbado = (tipo: TipoPalanca, destino: AlcanceEscenario, parte: Partial<ParteAjuste>) => {
    editado();
    setUltimaMovida(tipo);
    setEstados((es) => agregarAjusteConValor(es, tipo, destino, parte));
    avisar(textoCambioAjuste("agregado", tipo, { valor: parte.valor ?? "0", unidad: parte.unidad ?? "pp", referencia: parte.referencia, afecta: parte.afecta }, destino, ctxAjustes));
  };
  const quitarPalanca = (tipo: TipoPalanca, id: string) => {
    editado();
    setUltimaMovida(tipo);
    const a = ajusteActual(tipo, id);
    setEstados((es) => quitarAjuste(es, tipo, id));
    if (a) avisar(textoCambioAjuste("quitado", tipo, a, a.destino, ctxAjustes));
  };
  const quitarFicha = (f: Ficha) => {
    if (f.id !== ID_PRINCIPAL) return quitarPalanca(f.tipo, f.id);
    const a = ajusteActual(f.tipo, f.id);
    cambiarPalanca(f.tipo, ID_PRINCIPAL, { valor: "0", referencia: null, afecta: "ambas" });
    if (a) avisar(textoCambioAjuste("quitado", f.tipo, a, null, ctxAjustes));
  };
  const abrirFicha = (f: Ficha) => { setRielAbierto(true); setEnfocar(`ajuste-${f.tipo}-${f.id}`); };
  const fichas = useMemo(() => fichasAjustes(estados, ctxAjustes), [estados, ctxAjustes]);
  const gruposFichas = useMemo(() => gruposDeFichas(fichas), [fichas]);
  const mapaAjustes = useMemo(() => mapaAlcanzados(estados, ctxAjustes), [estados, ctxAjustes]);
  const ajustesDeUnidad = useCallback((u: Parameters<typeof ajustesDeFila>[0]) => ajustesDeFila(u, mapaAjustes, inicial.catalogo), [mapaAjustes, inicial.catalogo]);
  useEffect(() => {
    if (!aviso) return;
    const t = window.setTimeout(() => setAviso(null), 5000);
    return () => window.clearTimeout(t);
  }, [aviso]);
  useEffect(() => {
    if (!enfocar) return;
    const el = document.getElementById(enfocar);
    // Only variables in use have a chip, and those are never hidden. The control may still sit inside a closed fold: open every one around it.
    for (let d = el?.closest("details"); d; d = d.parentElement?.closest("details")) d.open = true;
    el?.focus();
    el?.scrollIntoView({ block: "nearest" });
    setEnfocar(null);
  }, [enfocar, rielAbierto]);
  const cambiarAlcance = (a: Alcance) => {
    editado();
    setAlcance(a);
    const nuevaVista = alcanceDeValores(a.tipo, a.valores);
    const grupal = esGrupal(nuevaVista);
    const dMatricula = inicial.palancas.find((d) => d.tipo === "matricula_nueva");
    // Los cambios puestos para la vista anterior se quedan con sus carreras (ajustes adicionales); si la vista nueva ya tenía los suyos, vuelven al panel.
    const { estados: nuevos, movidos } = reubicarAjustes(estados, inicial.catalogo, alcanceVista, nuevaVista);
    setEstados(nuevos.map((e) => {
      // Sin valor puesto, la matrícula nueva toma la unidad por defecto del alcance (% en un grupo).
      if (e.tipo === "matricula_nueva" && dMatricula && valorNumerico(e.valor) === 0 && !e.referencia) return { ...e, unidad: unidadInicial(dMatricula, grupal) };
      return e;
    }));
    if (movidos > 0) avisar(TX.palancas.ajustes.cambio.guardadosDe.replace("{destino}", acortar(etiquetaAlcance(alcanceVista, inicial.catalogo), 40)));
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
  const guardarNuevo = () => accion(async () => {
    const propio = nombreUnico(nombre, guardados.map((g) => g.nombre));
    const g = await quantumApi.guardar({ ...escenario, nombre: propio });
    await refrescarLista();
    setNombre(propio);   // an automatic name stays automatic
    setSeleccionId(g.id);
    return TX.filtros.guardadoNuevo.replace("{nombre}", propio);
  });
  const duplicar = () => accion(async () => {
    const copia = await quantumApi.duplicar(guardado!.id);
    const lista = (await quantumApi.listar()).filter((g) => !g.archivado);
    setGuardados(lista);
    const g = lista.find((x) => x.id === copia.id) ?? copia;
    cargarGuardado(g);
    return TX.filtros.duplicado;
  });
  const archivar = () => {
    if (!guardado || !window.confirm(TX.filtros.confirmarArchivar.replace("{nombre}", guardado.nombre))) return;
    void accion(async () => {
      await quantumApi.archivar(guardado.id);
      await refrescarLista();
      editado();
      setSeleccionId("");
      setOrigenTexto(null);
      setEditable(true);
      return TX.filtros.archivado;
    });
  };
  /** «Aceptar y generar escenario» desde texto: reemplaza las variables, no toca ningún escenario guardado (queda en edición, sin guardar) y el motor calcula con la espera de siempre. */
  const generarDesdeTexto = (r: ResultadoTexto) => {
    editado();
    setUltimaMovida(null);
    setSeleccionId("");
    setEditable(true);
    setEstados(r.estados);
    setNombre(nombreUnico(r.nombre, guardados.map((g) => g.nombre)));
    setNombreEditado(true);
    setOrigenTexto(r.origen);
    avisar(TX.texto.generado.replace("{n}", String(r.cantidad)));
  };
  const exportarTodos = () => accion(async () => { await exportarEscenariosLocales(); return TX.filtros.descargado; });
  const importarTodos = (archivo: File) => accion(async () => {
    if (archivo.size > MAX_ARCHIVO_BYTES) throw new ErrorValidacion("", TX.filtros.archivoGrande);
    const r = await importarEscenariosLocales(await archivo.text());
    await refrescarLista();
    return TX.filtros.importado.replace("{nuevos}", String(r.nuevos)).replace("{actualizados}", String(r.actualizados)).replace("{omitidos}", String(r.omitidos));
  });
  const exportar = (f: FormatoExportacion) => accion(async () => { await descargarExportacion(guardado!.id, f); return TX.filtros.descargado; }, true);

  const avisos = resultado ? repartirAvisos(resultado) : null;
  const avisosGenerales = avisos ? agruparAvisos(avisos.generales, contextoAvisos(resultado, inicial.catalogo)) : null;
  const notasMetodo = avisosGenerales ? separarNotas(avisosGenerales.sueltos) : null;
  const activos = todosLosAjustes(estados).filter(estaActiva);
  const palancasActivas = activos.length;
  const hayDetalle = resultado !== null && anio !== null && ejec.fase !== "error";
  // Editar un escenario guardado con una versión anterior: la vista previa usa la vigente, pero al guardar conserva la suya (PUT).
  const avisoVersion = avisoVersionGuardado(guardado, inicial.version_datos, usaGuardado, USA_MOTOR_NAVEGADOR);
  // El escenario guardado conserva su versión del motor, pero se calcula con la vigente: sus cifras pueden diferir de las que tenía al guardarlo.
  const avisoMotor = avisoMotorGuardado(guardado, resultado);
  // Result on screen (no error): the only case with figures, a conclusion and reorderable blocks.
  const listo = resultado !== null && baseVigente !== null && ejec.fase !== "error" && !falloBaseActual;
  const conclusion = !listo || !resultado ? null
    : enFinanzas ? conclusionFinanzas(resultado, anioReferencia)
    : enCampus ? (resultado.campus && anio !== null ? conclusionCampus(resultado.campus, anio, Math.max(0, resultado.anios.indexOf(anio)), hayEscenario(resultado)) : null)
    : conclusionEscenarios(resultado, alcanceVista.tipo === "ucn" ? null : etiquetaAlcance(alcanceVista, inicial.catalogo));
  const resumen = resultado ? <QuantumResumen r={resultado} cargando={cargando} titulados={activos.some((e) => e.tipo === "titulacion")} aparte={aparte} onAparte={setAparte} referencia={anioReferencia} /> : null;
  // «Por qué cambia» (D155) is mounted once for the three tabs; in «Finanzas» it does not offer the button that leads there.
  const porQue = resultado ? <QuantumPorQue key="porque" r={resultado} cargando={cargando} ultima={ultimaMovida} referencia={anioReferencia} onVerFinanzas={resultado.salud && !enFinanzas ? () => irA("finanzas") : undefined} /> : null;
  const campus = resultado && campusVisto ? (
    <div key="campus" id="quantum-vista-campus" tabIndex={-1} className="scroll-mt-20 outline-none" hidden={!enCampus}>
      {resultado.campus && anio !== null
        ? <QuantumCampus campus={resultado.campus} anios={resultado.anios} anio={anio} onAnio={setAnioLinea} cargando={cargando} anioPesos={resultado.finanzas?.anio_base ?? null} alcanceParcial={alcanceVista.tipo !== "ucn"} avisarSinCostos={!USA_MOTOR_NAVEGADOR} pideAparte={aparte} soloTitulacion={activos.length > 0 && activos.every((e) => e.tipo === "titulacion")} facultadPedida={pedidaCampus} />
        : <Aviso tono="tierra">{TX.campus.sinDatos}</Aviso>}
    </div>
  ) : null;
  const finanzas = resultado && finanzasVisto ? (
    <div key="finanzas" id="quantum-vista-finanzas" tabIndex={-1} className="scroll-mt-20 outline-none" hidden={!enFinanzas}>
      {anio !== null
        ? <QuantumFinanzas r={resultado} cargando={cargando} anios={resultado.anios} anio={anio} onAnio={setAnioLinea} aparte={aparte} referencia={anioReferencia} onReferencia={setAnioReferencia} alcanceParcial={alcanceVista.tipo !== "ucn"} onVerEnCampus={verEnCampus} />
        : null}
    </div>
  ) : null;
  const escenarios = resultado && baseVigente ? [
    <div key="graficos" hidden={!enEscenarios} className="min-w-0 space-y-4">
      <section aria-label={TX.tablero.segunda} className={`${PAR_GRAFICOS} gap-4`}>
        <div className={`min-w-0 ${resultado.finanzas ? "" : "xl:col-span-2"}`}><QuantumMatricula base={baseVigente} r={resultado} cargando={cargando} alcance={alcanceVista} /></div>
        {resultado.finanzas ? <div className="min-w-0"><QuantumIngresosGrafico fin={resultado.finanzas} anios={resultado.anios} cargando={cargando} /></div> : null}
      </section>
      <QuantumNotasGraficos r={resultado} base={baseVigente} />
    </div>,
    <div key="detalle" hidden={!enEscenarios} className="min-w-0 space-y-4">
      {hayDetalle ? <QuantumDetalle alcance={alcanceVista} r={resultado} anio={anio} onAnio={setAnioLinea} cargando={cargando} ajustesDeUnidad={ajustesDeUnidad} hayAjustes={mapaAjustes.size > 0} aparte={aparte} /> : null}
      {radiografia ? <QuantumRecorrido rad={radiografia} versionDatos={resultado.version_datos} cargando={cargando} modo={modoCohorte} onModo={setModoCohorte} /> : null}
    </div>,
  ] : [];
  return (
    <div className="space-y-4">
      {conclusion ? (
        <div className={`space-y-1 ${cargando ? "opacity-50" : ""}`}>
          <p className="text-lg font-semibold leading-7 text-[var(--portal-fg)]">{conclusion}</p>
          {resultado?.finanzas || resultado?.salud ? <p className="text-sm text-[var(--portal-muted)]">{TX.conclusiones.millones}</p> : null}
        </div>
      ) : null}
      <QuantumEscenarios
        catalogo={inicial.catalogo} alcance={alcance} onAlcance={cambiarAlcance} horizonte={horizonte} horizontes={inicial.horizontes} onHorizonte={(h) => { editado(); setHorizonte(h); }}
        nombre={nombre} onNombre={(n) => { editado(); setNombre(n); setNombreEditado(true); }} guardados={guardados} seleccionId={seleccionId} onSeleccion={seleccionar} sucio={sucio} ocupado={ocupado}
        onGuardar={guardar} onGuardarNuevo={guardarNuevo} puedeGuardarNuevo={editable && (guardado !== null || palancasActivas > 0)} onDuplicar={duplicar} onExportar={exportar}
        compartir={USA_MOTOR_NAVEGADOR ? { onExportarTodos: exportarTodos, onImportar: importarTodos } : undefined} puedeArchivar={guardado !== null && puedeModificar(guardado, usuario)} onArchivar={archivar}
      >
        <QuantumTexto
          catalogo={inicial.catalogo} descriptores={inicial.palancas} alcance={alcanceVista} horizonte={horizonte} variablesPuestas={palancasActivas} editable={editable} onGenerar={generarDesdeTexto}
        />
      </QuantumEscenarios>
      {ranuraAvisos && avisosGenerales && (avisosGenerales.grupos.length > 0 || (notasMetodo?.notas.length ?? 0) > 0)
        ? createPortal(
          <>
            {avisosGenerales.grupos.length > 0 ? <ChipAvisos grupos={avisosGenerales.grupos} /> : null}
            {notasMetodo ? <ChipNotas notas={notasMetodo.notas} /> : null}
          </>,
          ranuraAvisos,
        )
        : null}
      {notasMetodo ? <ListaAvisos avisos={notasMetodo.visibles} mostrar="sueltos" /> : null}
      {mensaje ? <p role={mensaje.ok ? "status" : "alert"} className={`text-sm font-medium ${mensaje.ok ? "text-[var(--ucn-azul-claro)]" : "text-ucn-tierra-clara"}`}>{mensaje.texto}</p> : null}
      {falloPagina ? <ErrorCarga mensaje={falloPagina.mensaje} status={falloPagina.status} titulo={falloPagina.titulo ?? undefined} /> : null}
      {falloLista ? <ErrorCarga mensaje={falloLista.mensaje} status={falloLista.status} onReintentar={() => setReintentoLista((n) => n + 1)} /> : null}
      {avisoVersion ? <Aviso tono="tierra">{avisoVersion}</Aviso> : null}
      {avisoMotor ? <Aviso tono="tierra">{avisoMotor}</Aviso> : null}
      {!editable ? <Aviso tono="tierra">{TX.filtros.noEditable}</Aviso> : null}
      {/* DOM order is the reading order on a phone: first the headline figures, then the variables button, then the rest. */}
      <div className="grid min-w-0 gap-x-4 lg:grid-cols-[minmax(17rem,20rem)_minmax(0,1fr)] lg:grid-rows-[auto_1fr]">
        <div className="min-w-0 lg:col-start-2 lg:row-start-1">
          <div className="space-y-1 [&>*:not(.sr-only):not(:empty)]:mb-2">
            <QuantumFichas grupos={gruposFichas} onAbrir={abrirFicha} onQuitar={quitarFicha} deshabilitado={!editable} />
            {origenTexto ? <QuantumOrigenTexto origen={origenTexto} catalogo={inicial.catalogo} /> : null}
            <p role="status" aria-live="polite" className={aviso ? "text-sm text-[var(--portal-fg)]" : "sr-only"}>{aviso?.texto ?? ""}</p>
          </div>
          {listo && enEscenarios ? <div className="mb-4">{resumen}</div> : null}
        </div>
        <aside aria-label={RIEL.etiqueta} className="mb-4 min-w-0 lg:sticky lg:top-20 lg:col-start-1 lg:row-span-2 lg:row-start-1 lg:mb-0 lg:max-h-[calc(100vh-6rem)] lg:self-start lg:overflow-y-auto">
          <button type="button" className={`${BOTON} min-h-11 w-full lg:hidden`} aria-expanded={rielAbierto} aria-controls="quantum-riel" onClick={() => setRielAbierto((a) => !a)}>
            {textoRielActivas(palancasActivas)}
          </button>
          <div id="quantum-riel" className={`${rielAbierto ? "mt-3 block" : "hidden"} lg:mt-0 lg:block`}>
            <QuantumPalancas
              descriptores={inicial.palancas} estados={estados} onCambio={cambiarPalanca} onQuitar={quitarPalanca} anios={anios} pasosVacantes={pasos} errores={errores}
              catalogo={inicial.catalogo} vista={alcanceVista} descriptoresDestino={descriptoresDestino}
              saturadas={avisos?.saturadas ?? []} deshabilitado={!editable} descriptoresAlcance={baseVigente?.palancas ?? null} grupal={esGrupal(alcanceVista)} costosDisponible={!!inicial.costos_disponible}
              nombreAlcance={etiquetaAlcance(alcanceVista, inicial.catalogo)}
            />
          </div>
        </aside>
        <div className="min-w-0 lg:col-start-2 lg:row-start-2">
          {!vistaCompleta ? <Aviso>{TX.filtros.elegir}</Aviso> : null}
          {ejec.fase === "error" && ejec.fallo ? (
            ejec.fallo.status === 422
              ? <Aviso tono="tierra" titulo={TX.pagina.sinResultado}>{TX.pagina.corrijaPalancas}</Aviso>
              : <ErrorCarga mensaje={ejec.fallo.mensaje} status={ejec.fallo.status} titulo={ejec.fallo.titulo ?? undefined} onReintentar={() => setReintento((n) => n + 1)} />
          ) : falloBaseActual ? <ErrorCarga mensaje={falloBaseActual.mensaje} status={falloBaseActual.status} onReintentar={() => setReintentoBase((n) => n + 1)} />
          : resultado && baseVigente ? (
            // Keyed blocks: changing tab only reorders them (nothing remounts), so what is read and focused follows what is seen.
            <div className="min-w-0 space-y-4">{enEscenarios ? [porQue, campus, finanzas, ...escenarios] : [campus, finanzas, <div key="resumen">{resumen}</div>, porQue, ...escenarios]}</div>
          ) : <Esqueleto filas={8} alto="h-10" />}
          {baseVigente && vistaCompleta ? (
            <div className="mt-4" hidden={!enEscenarios}>
              <QuantumComparar descriptores={inicial.palancas} descriptoresAlcance={baseVigente.palancas} estados={estados} alcance={alcanceVista} horizonte={horizonte} semilla={escenario.semilla}
                catalogo={inicial.catalogo} anios={anios} deshabilitado={!editable} onAgregar={agregarProbado} />
            </div>
          ) : null}
        </div>
      </div>
      <QuantumMetodologia r={ejec.fase === "error" ? null : resultado} />
    </div>
  );
}
