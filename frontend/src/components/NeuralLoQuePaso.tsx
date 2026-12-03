"use client";

// Pestaña «Histórico»: preguntas sobre lo que ya ocurrió, contadas en estudiantes y ordenadas en cinco secciones (Trayectoria de una generación, Generación
// reciente y modelo, Por año calendario, Rendimiento en asignaturas y Cómo funciona el modelo). Cada sección abre con su población y un resumen cuyas cifras
// muestran numerador y denominador y se cuadran con la cifra oficial (SIES); después vienen sus bloques, cada uno con su gráfico, un número clave, una frase
// de qué se está mirando y «Cómo usarlo». Los números vienen del servidor (todos los grupos, con la marca «pocos casos» bajo 10); aquí solo se ordenan y se
// dibujan. Nunca hay una cifra ni una lista por estudiante. La facultad y el programa elegidos se mantienen al cambiar de sección y de pestaña.
import { useEffect, useState } from "react";

import { neuralApi, type FacultadFiltro, type HistAlcance, type HistCausal, type HistEliminados, type HistoricoVista, type HistSemestres, type HistSiguieron } from "../lib/neural";
import {
  COLOR_DEJAN, COLOR_ELIMINADOS, opcionAnillo, opcionAnios, opcionCausales, opcionCurva, opcionPuntosFacultad,
  opcionSemestres, opcionTasaEliminacion, ordenarCausales,
} from "../lib/neuralGraficosHistorico";
import { COLORES_SEMESTRES } from "../lib/paletaHistorico";
import { anioParcialDe, etiquetaAnio, rangoAnios, tasaDelAnio } from "../lib/neuralAnioParcial";
import { lineasAparteAnio, resumenAnio, type SeccionHistorico } from "../lib/neuralHistoricoResumen";
import { textoCambioReglamento } from "../lib/neuralReglamento";
import { HISTORICO_TEXTOS as TX, llenar, periodoLegible } from "../lib/neuralLenguaSimple";
import { EChartsChart } from "./EChartsChart";
import { PortadaHistorico } from "./NeuralHistoricoPortada";
import { LineaPoblacion, ResumenAnio, ResumenReciente, ResumenTrayectoria, SelectorSeccion, TarjetaSeccion } from "./NeuralHistoricoSecciones";
import {
  BloqueCausalesPrograma, BloqueCuellos, BloqueEsperado, BloqueEsperar, BloquePerfil, BloquePrimerSemestre, BloqueRamos, BloqueSemestreMalla,
  BloqueSenales, BloqueTiempo, Bloque, Clave, ComoUsarlo, Cuadro, DISPOSICION, BloqueSinDatos, Puntos, PRIMERO_EN_CELULAR,
} from "./NeuralLoQuePasoTemas";
import { PoblacionContext, textoPoblacion } from "./NeuralModeloEtiqueta";
import { NeuralSelectorPoblacion, UCN, resolverFiltro, type SeleccionPoblacion } from "./NeuralSelectorPoblacion";
import {
  Aviso, Carga, type DatosGrafico, LeyendaPocosCasos, MarcoGrafico, Notas, POCOS_CASOS, PocosCasos, Vacio, entero, num, pct, pctDe, useAncho,
  useCarga,
} from "./NeuralUI";

/** [2022, 2023] -> «2022 y 2023»; [2015, 2020] -> «2015 a 2020». */
function rango(r: readonly number[] | null | undefined): string {
  if (!r) return "—";
  const [a, b] = r;
  return a === b ? String(a) : b - a === 1 ? `${a} y ${b}` : `${a} a ${b}`;
}

export function NeuralLoQuePaso({ seleccion, onSeleccion }: { seleccion: SeleccionPoblacion; onSeleccion: (s: SeleccionPoblacion) => void }) {
  const [jerarquia, setJerarquia] = useState<FacultadFiltro[] | null>(null);
  const [seccion, setSeccion] = useState<SeccionHistorico>("trayectoria");
  const r = resolverFiltro(seleccion, jerarquia);
  // Una tarjeta de la portada lleva a su sección: la elige y, cuando ya está dibujada, lleva el scroll y el foco a su título.
  const irASeccion = (s: SeccionHistorico) => {
    setSeccion(s);
    requestAnimationFrame(() => {
      const h = document.getElementById(`neural-hist-sec-${s}`);
      h?.scrollIntoView({ block: "start" });
      h?.focus({ preventScroll: true });
    });
  };
  const estado = useCarga((s) => neuralApi.historico(r.filtro, s), [r.filtro.facultad, r.filtro.programa]);
  useEffect(() => {
    if (estado.fase === "ok") setJerarquia(estado.datos.jerarquia ?? []);
  }, [estado]);
  return (
    <div className="space-y-5">
      <NeuralSelectorPoblacion idPrefijo="neural-hist" jerarquia={jerarquia} seleccion={r.seleccion} onSeleccion={onSeleccion} programaSinDatos={r.programaSinDatos} facultadSinDatos={r.facultadSinDatos}>
        {estado.fase === "ok" && estado.datos.disponible ? (
          <p className="min-w-0 basis-full text-xs leading-5 text-[var(--portal-muted)]">{TX.leyenda}</p>
        ) : null}
      </NeuralSelectorPoblacion>
      {!r.esperandoLista && estado.fase === "ok" && estado.datos.disponible ? (
        <PortadaHistorico d={estado.datos} esUcn={estado.datos.filtro === UCN && !estado.datos.programa} onIr={irASeccion} />
      ) : null}
      <SelectorSeccion valor={seccion} onCambio={setSeccion} />
      <Carga estado={r.esperandoLista ? { fase: "cargando" } : estado} filas={6} alto="h-10">
        {(d) => (d.disponible ? <Bloques d={d} seccion={seccion} /> : <Vacio titulo="Aún no hay datos">{TX.noDisponible}</Vacio>)}
      </Carga>
    </div>
  );
}

function Bloques({ d, seccion }: { d: HistoricoVista; seccion: SeccionHistorico }) {
  return (
    <PoblacionContext.Provider value={textoPoblacion(d.filtro, d.programa)}>
      <BloquesDeLaSeccion d={d} seccion={seccion} />
    </PoblacionContext.Provider>
  );
}

function BloquesDeLaSeccion({ d, seccion }: { d: HistoricoVista; seccion: SeccionHistorico }) {
  const sigue = rango(d.cohortes.siguieron);
  const esUcn = d.filtro === UCN && !d.programa;
  const ramos = d.ramos_reprobados;
  const ventanaRamos = ramos ? `Período: ${periodoLegible(ramos.desde)} a ${periodoLegible(ramos.hasta)}.` : "";
  const sinFacultad = d.siguieron?.sin_facultad ?? 0;
  const anioResumen = d.eliminados?.anio_resumen ?? null;
  return (
    <div className="space-y-5">
      {seccion === "trayectoria" ? (
        <>
          <ResumenTrayectoria t={d.trayectoria} esUcn={esUcn} documentoNuevo={d.horizonte_sem != null} generaciones={d.generaciones} />
          <BloqueSemestres b={d.semestres} cohortes={rango(d.cohortes.semestres)} horizonte={d.trayectoria?.horizonte_sem ?? d.horizonte_sem ?? null} />
          <BloqueTiempo n={2} b={d.tiempo_egreso} cohortes={rango(d.cohortes.tiempo_egreso)} />
        </>
      ) : null}
      {seccion === "reciente" ? (
        <>
          <ResumenReciente s={d.siguieron} cohortes={sigue} esUcn={esUcn} />
          <BloqueSiguieron b={d.siguieron} puntos={d.por_facultad} filtro={d.programa?.facultad ?? d.filtro} cohortes={sigue} sinFacultad={sinFacultad} />
          <BloqueAlcance b={d.alcance} cohortes={rango(d.cohortes.alcance)} />
          <BloquePerfil n={3} b={d.perfil_ingreso} cohortes={rango(d.cohortes.perfil_ingreso ?? d.cohortes.siguieron)} />
          <BloquePrimerSemestre n={4} b={d.primer_semestre} cohortes={rango(d.cohortes.primer_semestre ?? d.cohortes.siguieron)} />
          <BloqueRevisionT5 b={d.eliminados} prueba={rango(d.cohortes.test_t5)} />
        </>
      ) : null}
      {seccion === "anio" ? (
        <>
          <ResumenAnio e={d.eliminados} esUcn={esUcn} />
          <BloqueEliminadosAnio b={d.eliminados} anios={rangoAnios(d.cohortes.eliminados, anioParcialDe(d.eliminados?.por_anio))} causalesDesde={d.periodo_causales_desde} />
          <BloqueCausalesPrograma n={2} b={d.causales_programa} anio={anioResumen ?? undefined} />
        </>
      ) : null}
      {seccion === "asignaturas" ? (
        <>
          <TarjetaSeccion id="neural-hist-sec-asignaturas" titulo={TX.secciones.titulos.asignaturas}>
            {ramos ? (
              <LineaPoblacion texto={llenar(TX.secciones.asignaturas.poblacion, { desde: periodoLegible(ramos.desde), hasta: periodoLegible(ramos.hasta) })} />
            ) : <Aviso>{TX.secciones.sinResumen}</Aviso>}
          </TarjetaSeccion>
          <BloqueRamos n={1} b={d.ramos_reprobados} />
          <BloqueEsperado n={2} b={d.ramos_esperado} />
          <BloqueCuellos n={3} b={d.cuellos_botella} ventanaRamos={ventanaRamos} />
          <BloqueSemestreMalla n={4} b={d.semestre_malla} ventanaRamos={ventanaRamos} />
        </>
      ) : null}
      {seccion === "modelo" ? (
        <>
          <BloqueSenales n={1} b={d.senales} filtro={d.filtro} />
          <BloqueEsperar n={2} b={d.esperar_semestre} filtro={d.filtro} />
        </>
      ) : null}
      <Notas notas={d.notas} titulo="Cómo se calcularon estas cifras" />
    </div>
  );
}

// ---------------------------------------------------------------------------
// Sección 1. ¿En qué semestre se pierden más estudiantes?
// ---------------------------------------------------------------------------
function BloqueSemestres({ b, cohortes, horizonte }: { b: HistSemestres | null; cohortes: string; horizonte: number | null }) {
  const t = TX.semestres;
  const sem = horizonte ?? b?.filas.length ?? 12;
  const valores = { cohortes, anios: String(sem / 2), sem: String(sem) };
  return (
    <Bloque modelo={b} n={1} titulo={t.titulo} definicion={llenar(t.definicion, valores)} poblacion={llenar(TX.poblacion.semestres, valores)}>
      {b === null ? <BloqueSinDatos /> : <ContenidoSemestres b={b} />}
    </Bloque>
  );
}

function ContenidoSemestres({ b }: { b: HistSemestres }) {
  const registrada = b.medida === "salida_registrada";
  const g = opcionSemestres(b.filas, b.pocos_casos, b.n, registrada ? TX.semestres.medida : undefined);
  // Con el cambio de carrera separado hay tres salidas que suman las bajas; en un documento antiguo, «deja la UCN» las incluye todas menos la eliminación.
  const separado = b.filas.some((f) => f.cambio_programa != null && f.dejan_ucn != null);
  const suma = (campo: "cambio_programa" | "dejan_ucn" | "dejan" | "eliminados") => b.filas.reduce((s, f) => s + (f[campo] ?? 0), 0);
  const datos: DatosGrafico = separado
    ? {
      columnas: ["Semestre desde el ingreso", "Se cambia de carrera", "Deja la UCN", "Eliminado", "% que se cambia", "% que deja la UCN", "% eliminado", "Ingresos de la generación"],
      filas: [
        ...b.filas.map((f) => [`${f.semestre}.º`, f.cambio_programa ?? null, f.dejan_ucn ?? null, f.eliminados, pct(f.pct_cambio_programa ?? null, 1), pct(f.pct_dejan_ucn ?? null, 1), pct(f.pct_eliminados, 1), b.n]),
        ["Total", suma("cambio_programa"), suma("dejan_ucn"), suma("eliminados"), pct(b.n > 0 ? suma("cambio_programa") / b.n : null, 1), pct(b.n > 0 ? suma("dejan_ucn") / b.n : null, 1), pct(b.n > 0 ? suma("eliminados") / b.n : null, 1), b.n],
      ],
      columnaN: 7,
    }
    : {
      columnas: ["Semestre desde el ingreso", "Deja la UCN", "Eliminado", "% que deja la UCN", "% eliminado", "Estudiantes de la cohorte"],
      filas: b.filas.map((f) => [`${f.semestre}.º`, f.dejan, f.eliminados, pct(f.pct_dejan, 1), pct(f.pct_eliminados, 1), b.n]),
      columnaN: 5,
    };
  const total = (f: { dejan: number | null; eliminados: number | null }) => (f.dejan ?? 0) + (f.eliminados ?? 0);
  const pico = b.filas.reduce((m, f) => (total(f) > total(m) ? f : m), b.filas[0]);
  const unidad = separado ? "ingresos" : "estudiantes";
  return (
    <>
      {!separado ? <div className="mb-2"><Aviso>{TX.semestres.sinDesglose}</Aviso></div> : null}
      {registrada ? <p className="mb-2 max-w-3xl text-xs leading-5 text-[var(--portal-muted)]"><b>{TX.semestres.medida}.</b> {TX.semestres.medidaNota}</p> : null}
      <div className={DISPOSICION}>
        <div className="min-w-0">
          {b.pocos_casos ? <div className="mb-1"><LeyendaPocosCasos grafico /></div> : null}
          <MarcoGrafico datos={datos} descripcion="Porcentaje de los ingresos que se cambia de carrera, deja la UCN o es eliminado, por semestre desde el ingreso.">
            <EChartsChart option={g.option} height={g.alto} ariaLabel="Barras apiladas: bajas por semestre desde el ingreso." />
          </MarcoGrafico>
        </div>
        <Clave
          className={PRIMERO_EN_CELULAR}
          valor={b.bajas_primer_anio != null && b.bajas != null
            ? <>{entero(b.bajas_primer_anio)} <span className="text-lg font-semibold text-[var(--portal-muted)]">de {entero(b.bajas)}</span></>
            : b.pct_bajas_primer_anio == null ? "—" : pctDe(b.pct_bajas_primer_anio, b.bajas, 0)}
          texto={<>{registrada ? "salidas registradas" : "bajas"} ocurren en el <b>primer año</b> (semestres 1 y 2){b.pct_bajas_primer_anio != null ? <> ({pct(b.pct_bajas_primer_anio, 1)} de ellas)</> : null}</>}
        >
          {b.pocos_casos || (b.bajas != null && b.bajas < POCOS_CASOS) ? <div className="mt-1"><PocosCasos /></div> : null}
          <p className="mt-2 text-xs text-[var(--portal-muted)]">
            {separado ? <Cuadro color={COLORES_SEMESTRES.cambio}>se cambia de carrera</Cuadro> : null}<Cuadro color={COLORES_SEMESTRES.dejaUcn}>deja la UCN</Cuadro><Cuadro color={COLORES_SEMESTRES.eliminado}>eliminado</Cuadro>
          </p>
          {b.bajas != null ? (
            <p className="mt-2 text-xs leading-5 text-[var(--portal-muted)]">
              {entero(b.bajas)} bajas en los primeros {b.filas.length} semestres, de {entero(b.n)} {unidad} ({pct(b.pct_bajas, 0)}).
            </p>
          ) : null}
        </Clave>
      </div>
      <ComoUsarlo>
        El semestre con más bajas es el {pico.semestre}.º ({total(pico) > 0 ? `${entero(total(pico))} ${unidad}` : "sin dato"}):
        el apoyo preventivo conviene antes de ese semestre, no después.
      </ComoUsarlo>
    </>
  );
}

// ---------------------------------------------------------------------------
// Sección 2. ¿Cuántos pasaron al año siguiente?
// ---------------------------------------------------------------------------
function BloqueSiguieron({ b, puntos, filtro, cohortes, sinFacultad }: {
  b: HistSiguieron | null; puntos: HistoricoVista["por_facultad"]; filtro: string; cohortes: string; sinFacultad: number;
}) {
  const t = TX.siguieron;
  const [ref, ancho] = useAncho<HTMLDivElement>();
  const g = puntos.length ? opcionPuntosFacultad(puntos, filtro === UCN ? null : filtro, ancho) : null;
  const dif = b ? Math.abs(b.diferencia) : 0;
  const datosFacultades: DatosGrafico = {
    columnas: ["Facultad", "Estudiantes", "Siguieron", "El modelo esperaba"],
    filas: puntos.map((p) => [p.facultad, p.n, pct(p.pct_siguieron, 1), pct(p.pct_esperado, 1)]),
    columnaN: 1,
  };
  return (
    <Bloque modelo={b} n={1} titulo={t.titulo} definicion={llenar(t.definicion, { cohortes })} poblacion={llenar(TX.poblacion.modelo, { cohortes })}>
      {b === null ? <BloqueSinDatos /> : (
        <div className="flex flex-wrap items-center gap-x-6 gap-y-4">
          <div className="flex items-center gap-4">
            <div className="h-[120px] w-[120px] shrink-0">
              <EChartsChart option={opcionAnillo(b.pct_siguieron)} height={120} ariaLabel={`${pct(b.pct_siguieron, 0)} siguió al año siguiente.`} />
            </div>
            <div className="min-w-0 text-sm leading-6 text-[var(--portal-fg)]">
              <div><b>Ocurrió:</b> {entero(b.siguieron)} de {entero(b.n)}{b.pocos_casos ? <> <PocosCasos /></> : null}</div>
              <div><b>El modelo esperaba:</b> {entero(Math.round(b.esperados))} de {entero(b.n)}{b.pocos_casos ? <> <PocosCasos /></> : null}</div>
              <div className="text-[var(--ucn-azul-claro)]">
                Diferencia: {entero(Math.round(dif))} ({pct(b.esperados ? dif / b.esperados : null, 1)}) {b.diferencia < 0 ? "menos" : "más"} de lo esperado
              </div>
            </div>
          </div>
          <div ref={ref} className="min-w-0 flex-1 basis-72">
            {g ? (
              <>
                <p className="mb-1 text-xs text-[var(--portal-muted)]">{filtro === UCN ? t.leyendaUcn : t.leyendaFiltro}</p>
                {puntos.some((p) => p.pocos_casos) ? <div className="mb-1"><LeyendaPocosCasos grafico /></div> : null}
                <MarcoGrafico datos={datosFacultades} descripcion={filtro === UCN ? t.descripcionUcn : t.descripcionFiltro}>
                  <EChartsChart option={g.option} height={g.alto} ariaLabel="Puntos por facultad: lo que ocurrió frente a lo que el modelo esperaba." />
                </MarcoGrafico>
                {sinFacultad > 0 ? <p className="mt-1 text-xs text-[var(--portal-muted)]">{llenar(TX.secciones.reciente.sinFacultad, { k: entero(sinFacultad) })}</p> : null}
              </>
            ) : null}
          </div>
        </div>
      )}
      <ComoUsarlo>{t.comoUsar}</ComoUsarlo>
    </Bloque>
  );
}

// ---------------------------------------------------------------------------
// Sección 3. ¿Cuántos fueron eliminados por razones académicas cada año?
// ---------------------------------------------------------------------------
function BloqueEliminadosAnio({ b, anios, causalesDesde }: { b: HistEliminados | null; anios: string; causalesDesde: string | null }) {
  const t = TX.eliminados;
  // Dato observado (no hay modelo): la etiqueta lo dice. `b.modelo` es el de la revisión de la sección 2.
  return (
    <Bloque modelo={b ? { modelo: null } : null} n={1} titulo={t.titulo} definicion={t.definicion} poblacion={llenar(TX.poblacion.eliminados, { anios })}>
      {b === null ? <BloqueSinDatos /> : <ContenidoEliminadosAnio b={b} causalesDesde={causalesDesde} />}
    </Bloque>
  );
}

function ContenidoEliminadosAnio({ b, causalesDesde }: { b: HistEliminados; causalesDesde: string | null }) {
  const [ref, ancho] = useAncho<HTMLDivElement>();
  const t = TX.eliminados;
  const fila = resumenAnio(b);
  const porAnio = b.por_anio && b.por_anio.length > 0 ? b.por_anio : null;
  const parcial = porAnio?.find((a) => a.parcial) ?? null;
  // El gráfico principal es la tasa (eliminados ÷ matriculados); los conteos van en el tooltip y en «Ver los datos». Sin años con porcentaje (documento antiguo) no hay gráfico.
  const tasa = porAnio && porAnio.some((a) => a.pct != null) ? opcionTasaEliminacion(porAnio, b.anio_reglamento, true, b.anio_resumen ?? null) : null;
  // Las causas del año del resumen suman su total de eliminados; sin ellas (documento antiguo) se muestran las de todo el período, como antes.
  const delAnio: HistCausal[] | null = fila?.causales && fila.causales.length > 0
    ? fila.causales.map((c) => ({ grupo: c.grupo, etiqueta: c.etiqueta, n: c.n, pct: fila.eliminados > 0 ? c.n / fila.eliminados : null }))
    : null;
  const causales = delAnio ?? b.causales?.filas ?? null;
  const barras = causales ? opcionCausales(causales, ancho) : null;
  const desde = causalesDesde ? causalesDesde.slice(0, 4) : "2016";
  const sumaCausas = delAnio ? delAnio.reduce((s, c) => s + (c.n ?? 0), 0) : 0;
  const datosTasa: DatosGrafico | undefined = porAnio
    ? {
      columnas: ["Año", "Tasa de eliminación", "Personas eliminadas", "Matriculados"],
      filas: porAnio.map((a) => [etiquetaAnio(a.anio, a.parcial), a.parcial ? "sin tasa (año parcial)" : tasaDelAnio(a) == null ? "sin dato" : pct(a.pct, 1), a.eliminados, a.matriculados ?? null]),
    }
    : undefined;
  const datosCausales: DatosGrafico | undefined = causales
    ? {
      columnas: ["Causa", "Eliminaciones", "Porcentaje"],
      filas: [
        ...ordenarCausales(causales).map((c) => [c.etiqueta, c.n, pct(c.pct, 1)]),
        ...(delAnio && fila ? [[llenar(TX.secciones.anio.causalesTotal, { anio: String(fila.anio) }), sumaCausas, pct(fila.eliminados > 0 ? sumaCausas / fila.eliminados : null, 1)]] : []),
      ],
    }
    : undefined;
  const clave = fila ?? b.clave;
  return (
    <>
      <div className="grid gap-4 lg:grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)]">
        <div className="min-w-0 space-y-3">
          {clave ? (
            <Clave valor={entero(clave.eliminados)} texto={fila ? llenar(t.claveAnio, { anio: String(fila.anio) }) : <>estudiantes de pregrado eliminados en <b>{clave.anio}</b>, el último año completo</>}>
              {fila ? lineasAparteAnio(fila).map((l) => <p key={l} className="mt-2 text-xs leading-5 text-[var(--portal-muted)]">{l}</p>) : null}
              {textoCambioReglamento(clave.anio) ? <p className="mt-2 text-sm leading-6 text-[var(--portal-fg)]">{textoCambioReglamento(clave.anio)}</p> : null}
            </Clave>
          ) : null}
          {tasa ? (
            <MarcoGrafico datos={datosTasa} descripcion="Porcentaje de los matriculados que fue eliminado, por año calendario; la cantidad de personas está en la tabla.">
              <EChartsChart option={tasa.option} height={tasa.alto} ariaLabel="Línea por año: tasa de eliminación de los matriculados." />
            </MarcoGrafico>
          ) : <Vacio>{TX.sinDatos}</Vacio>}
          {parcial ? <p className="max-w-3xl text-xs leading-5 text-[var(--portal-muted)]">{llenar(t.notaParcial, { anio: etiquetaAnio(parcial.anio, true), eliminados: entero(parcial.eliminados), matriculados: parcial.matriculados == null ? "—" : entero(parcial.matriculados) })}</p> : null}
        </div>
        <div ref={ref} className="min-w-0">
          <p className="mb-1 text-sm font-semibold text-[var(--portal-fg)]">{delAnio && fila ? llenar(TX.secciones.anio.causalesTitulo, { anio: String(fila.anio) }) : "Por causa (reglamento)"}</p>
          <p className="mb-2 text-xs text-[var(--portal-muted)]">
            {delAnio && fila ? llenar(TX.secciones.anio.causalesSuman, { suma: entero(sumaCausas), anio: String(fila.anio) }) : llenar(t.causalesDesde, { desde })}
          </p>
          {barras ? (
            <MarcoGrafico datos={datosCausales} descripcion="Porcentaje de eliminaciones según la causa del reglamento.">
              <EChartsChart option={barras.option} height={barras.alto} ariaLabel="Barras: eliminados por causa del reglamento." />
            </MarcoGrafico>
          ) : <Vacio>{TX.sinDatos}</Vacio>}
        </div>
      </div>
      <ComoUsarlo>
        El reglamento {b.anio_reglamento} cambió las causales de eliminación, así que los años desde entonces no se comparan directo con los anteriores.
      </ComoUsarlo>
      <div className="mt-3 max-w-3xl"><Aviso>{t.avisoRegistro}</Aviso></div>
    </>
  );
}

// ---------------------------------------------------------------------------
// Sección 2. Revisión del modelo de eliminación (T5)
// ---------------------------------------------------------------------------
function BloqueRevisionT5({ b, prueba }: { b: HistEliminados | null; prueba: string }) {
  const t = TX.eliminados;
  return (
    <Bloque modelo={b} n={5} titulo={t.tituloRevision} definicion={llenar(t.definicionRevision, { prueba })} poblacion={llenar(TX.secciones.reciente.revisionT5, { anios: prueba })}>
      {b === null || b.anios.length === 0 ? <BloqueSinDatos /> : <ContenidoRevisionT5 b={b} />}
    </Bloque>
  );
}

function ContenidoRevisionT5({ b }: { b: HistEliminados }) {
  const modelo = opcionAnios(b.anios, b.anio_reglamento);
  const conEsperado = b.anios.filter((a) => a.esperados != null);
  const esperados = conEsperado.reduce((s, a) => s + (a.esperados ?? 0), 0);
  const ocurridos = conEsperado.reduce((s, a) => s + a.eliminados, 0);
  const hayPrueba = conEsperado.length > 0 && esperados > 0;
  const datosModelo: DatosGrafico = {
    columnas: ["Año", "Estudiantes", "Eliminados", "Ocurrió", "El modelo esperaba"],
    filas: b.anios.map((a) => [`${a.anio}${a.parcial ? " (parcial)" : ""}`, a.n, a.eliminados, pct(a.tasa, 1), pct(a.tasa_esperada, 1)]),
    columnaN: 1,
  };
  return (
    <>
      <div className="max-w-3xl rounded-md border border-[var(--boveda-linea)] p-3">
        <p className="mb-2 text-xs text-[var(--portal-muted)]">
          De quienes terminaron su 2.º semestre, el porcentaje eliminado en los dos semestres siguientes.{" "}
          <Cuadro color={COLOR_ELIMINADOS}>ocurrió</Cuadro>- - el modelo esperaba (solo años de prueba)
        </p>
        {b.anios.some((a) => a.pocos_casos) ? <div className="mb-1"><LeyendaPocosCasos grafico /></div> : null}
        <MarcoGrafico datos={datosModelo} descripcion="Porcentaje eliminado en el 2.º año de la carrera, ocurrido y esperado por el modelo.">
          <EChartsChart option={modelo.option} height={modelo.alto} ariaLabel="Líneas por año: eliminación en el 2.º año, ocurrida y esperada por el modelo." />
        </MarcoGrafico>
      </div>
      <ComoUsarlo>
        {hayPrueba ? (
          <>
            En los años de prueba ({conEsperado[0].anio}{conEsperado.length > 1 ? ` a ${conEsperado[conEsperado.length - 1].anio}` : ""}) el modelo esperaba{" "}
            {entero(Math.round(esperados))} eliminados en el 2.º año y ocurrieron {entero(ocurridos)} ({ocurridos >= esperados ? "más" : "menos"} de lo esperado, {num(Math.abs(ocurridos - esperados) / esperados * 100, 0)} %).{" "}
            El reglamento {b.anio_reglamento} es posterior: antes de proyectar hacia adelante hay que comprobar que el modelo sigue calzando.
          </>
        ) : (
          <>Sin años de prueba para este grupo, solo se muestra lo ocurrido. El reglamento {b.anio_reglamento} cambió las causales de eliminación, así que los años desde entonces no se comparan directo con los anteriores.</>
        )}
      </ComoUsarlo>
    </>
  );
}

// ---------------------------------------------------------------------------
// Sección 2. Si se hubiera usado el modelo para elegir a quién apoyar
// ---------------------------------------------------------------------------
function BloqueAlcance({ b, cohortes }: { b: HistAlcance | null; cohortes: string }) {
  const t = TX.alcance;
  return (
    <Bloque modelo={b} n={2} titulo={t.titulo} definicion={llenar(t.definicion, { cohortes })} poblacion={llenar(TX.poblacion.modelo, { cohortes })}>
      {b === null ? <BloqueSinDatos /> : <ContenidoAlcance b={b} />}
      <ComoUsarlo>{t.comoUsar}</ComoUsarlo>
    </Bloque>
  );
}

function ContenidoAlcance({ b }: { b: HistAlcance }) {
  const g = opcionCurva(b);
  const exacto = b.pct_alcanzado * 10;
  const con = Math.max(0, Math.min(10, Math.round(exacto)));
  const casi = con > exacto;
  const azar = Math.max(0, Math.min(10, Math.round(b.al_azar_de_cada_10)));
  const datos: DatosGrafico = {
    columnas: ["% de estudiantes apoyados (mayor riesgo primero)", "% de las bajas alcanzadas"],
    filas: b.curva.map((p) => [pct(p.apoyados, 0), pct(p.alcanzados, 0)]),
  };
  return (
    <div className={DISPOSICION}>
      <div className="min-w-0">
        <MarcoGrafico datos={datos} descripcion="Curva de alcance: porcentaje de las bajas que se alcanza según el porcentaje de estudiantes apoyados, frente a elegir al azar.">
          <EChartsChart option={g.option} height={g.alto} ariaLabel="Curva de alcance del modelo frente a elegir al azar." />
        </MarcoGrafico>
      </div>
      <div className={`min-w-0 space-y-3 ${PRIMERO_EN_CELULAR}`}>
        <Clave valor={<>{casi ? "Casi " : ""}{con} de cada 10 <span className="text-lg font-semibold text-[var(--portal-muted)]">({pctDe(b.pct_alcanzado, b.eventos, 0)})</span></>} texto={<>de quienes no continuaron habría alcanzado el apoyo, con el {pct(b.fraccion_apoyo, 0)} de mayor riesgo</>} />
        {b.pocos_casos || b.eventos < POCOS_CASOS ? <PocosCasos /> : null}
        <div>
          <Puntos llenos={con} color={COLOR_DEJAN} etiqueta={`${con} de cada 10 con el modelo`} />
          <p className="mt-1 text-xs text-[var(--portal-muted)]">
            con el modelo, apoyando a {entero(b.apoyados)} estudiantes ({entero(b.alcanzados)} de {entero(b.eventos)} que no continuaron)
          </p>
        </div>
        <div>
          <Puntos llenos={azar} color="#8C9097" etiqueta={`${azar} de cada 10 al azar`} />
          <p className="mt-1 text-xs text-[var(--portal-muted)]">eligiendo al azar la misma cantidad</p>
        </div>
      </div>
    </div>
  );
}
