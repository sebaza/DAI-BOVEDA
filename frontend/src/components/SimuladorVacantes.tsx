"use client";

// «Simulador de vacantes» (DAI Simulador, parte 1): la persona elige carreras y mueve sus vacantes de admisión 2027 en pasos de 5; la página suma los
// tramos precalculados por Redes y muestra, año a año, cuántos estudiantes más (o menos) seguirían, egresarían y saldrían, siempre con su rango y con lo
// que el simulador no considera. Solo agregados: nunca una cifra ni una lista por postulante o estudiante.
import { useEffect, useId, useMemo, useRef, useState, type ReactNode } from "react";

import {
  CANTIDADES, combinarTramos, pasosDisponibles, textoCambio, textoRango,
  type FilaAnio, type ResultadoPrograma, type Seleccion, type SimPerfil, type SimPrograma, type SimuladorVacantes,
} from "../lib/simulador";
import { simuladorApi } from "../lib/simuladorApi";
import { useMovimiento } from "../lib/useMovimiento";
import { NOMBRES_CANTIDAD, opcionSimulacion } from "../lib/simuladorGraficos";
import { SIMULADOR_TEXTOS as TX, llenarTexto } from "../lib/simuladorTextos";
import { EChartsChart } from "./EChartsChart";
import {
  Aviso, BOTON, Carga, CARD, ETIQUETA_CAMPO, FILA, MarcoGrafico, SELECT, TD, TH, TablaScroll, Titulo, Vacio, entero, num, useAncho, useCarga,
  type DatosGrafico,
} from "./NeuralUI";

export function SimuladorVacantes() {
  const estado = useCarga((s) => simuladorApi.vacantes(s), []);
  return (
    <div className="space-y-5">
      <header className="max-w-3xl">
        <h2 className="portal-title text-2xl font-bold text-[var(--portal-fg)]">{TX.titulo}</h2>
        <p className="mt-2 text-base leading-7 text-[var(--portal-fg)]">{TX.intro}</p>
        <p className="mt-2 text-sm leading-6 text-[var(--portal-muted)]">{TX.quienes}</p>
      </header>
      <Carga estado={estado} filas={6} alto="h-10">
        {(d) => (d.disponible ? <Simulador datos={d} /> : <Vacio titulo={TX.vacio}>{TX.vacioDetalle}</Vacio>)}
      </Carga>
    </div>
  );
}

/** Cambios que se pueden elegir de una carrera, de la mayor reducción a la mayor apertura, con 0 («sin cambio») en medio. */
function opcionesDe(p: SimPrograma): number[] {
  const { negativos, positivos } = pasosDisponibles(p);
  return [...negativos.slice().reverse(), 0, ...positivos];
}

/** Cambio con que entra una carrera a la lista: la primera apertura posible, o la primera reducción si no hay postulantes. */
function cambioInicial(p: SimPrograma): number {
  const { negativos, positivos } = pasosDisponibles(p);
  return positivos[0] ?? negativos[0] ?? 0;
}

const textoDelta = (d: number) => (d === 0 ? "Sin cambio" : `${d > 0 ? "+" : "−"}${Math.abs(d)} vacantes`);

function Simulador({ datos }: { datos: SimuladorVacantes }) {
  const [orden, setOrden] = useState<string[]>([]);
  const [seleccion, setSeleccion] = useState<Seleccion>({});
  const [nivel, setNivel] = useState("ucn");
  const idAgregar = useId();
  const idNivel = useId();
  const porCodigo = useMemo(() => new Map(datos.programas.map((p) => [p.cod_programa, p])), [datos]);
  const resultado = useMemo(() => combinarTramos(datos, seleccion), [datos, seleccion]);
  const disponibles = datos.programas.filter((p) => !orden.includes(p.cod_programa) && p.tramos.length > 0);
  const facultades = [...new Set(disponibles.map((p) => p.facultad))].sort((a, b) => a.localeCompare(b, "es"));

  const agregar = (cod: string) => {
    const p = porCodigo.get(cod);
    if (!p) return;
    setOrden((o) => [...o, cod]);
    setSeleccion((s) => ({ ...s, [cod]: cambioInicial(p) }));
  };
  const mover = (p: SimPrograma, paso: -1 | 1) => {
    const ops = opcionesDe(p);
    const i = ops.indexOf(seleccion[p.cod_programa] ?? 0);
    const siguiente = ops[Math.min(Math.max(i + paso, 0), ops.length - 1)];
    setSeleccion((s) => ({ ...s, [p.cod_programa]: siguiente }));
  };
  const quitar = (cod: string) => {
    setOrden((o) => o.filter((x) => x !== cod));
    setSeleccion((s) => Object.fromEntries(Object.entries(s).filter(([k]) => k !== cod)));
    if (nivel === `prog:${cod}`) setNivel("ucn");
  };

  const hayAperturas = resultado.programas.some((p) => p.deltaAplicado > 0);
  return (
    <div className="space-y-5">
      <section className={CARD} aria-labelledby={`${idAgregar}-t`}>
        <Titulo>
          <span id={`${idAgregar}-t`}>{TX.elegidas}</span>
        </Titulo>
        <div className="max-w-md">
          <label htmlFor={idAgregar} className={ETIQUETA_CAMPO}>{TX.agregar}</label>
          <select id={idAgregar} className={SELECT} value="" onChange={(e) => e.target.value && agregar(e.target.value)}>
            <option value="">{TX.elegir}</option>
            {facultades.map((f) => (
              <optgroup key={f} label={f}>
                {disponibles.filter((p) => p.facultad === f).sort((a, b) => a.nombre.localeCompare(b.nombre, "es")).map((p) => (
                  <option key={p.cod_programa} value={p.cod_programa}>{p.nombre}</option>
                ))}
              </optgroup>
            ))}
          </select>
        </div>
        {orden.length === 0 ? (
          <p className="mt-4 text-sm text-[var(--portal-muted)]">{TX.ningunaElegida}</p>
        ) : (
          <ul className="mt-4 space-y-2">
            {orden.map((cod) => {
              const p = porCodigo.get(cod);
              return p ? <FilaPrograma key={cod} p={p} delta={seleccion[cod] ?? 0} onMover={(paso) => mover(p, paso)} onQuitar={() => quitar(cod)} /> : null;
            })}
          </ul>
        )}
      </section>

      {/* Los límites van siempre visibles junto al resultado, no en una nota al pie. */}
      <Aviso titulo="Qué no considera" tono="tierra">{TX.limites}</Aviso>
      {resultado.avisoValidacion && hayAperturas ? <Aviso tono="tierra">{TX.avisoValidacion}</Aviso> : null}
      {resultado.extrapolado ? <Aviso tono="tierra">{TX.extrapolado}</Aviso> : null}

      {resultado.programas.length === 0 ? null : (
        <Resultados datos={datos} r={resultado} nivel={nivel} onNivel={setNivel} idNivel={idNivel} />
      )}
    </div>
  );
}

function FilaPrograma({ p, delta, onMover, onQuitar }: { p: SimPrograma; delta: number; onMover: (paso: -1 | 1) => void; onQuitar: () => void }) {
  const ops = opcionesDe(p);
  const i = ops.indexOf(delta);
  const sinPostulantes = p.nota === "sin_postulantes";
  // Entra y sale con alto + opacidad (las demás filas suben al plegarse); la fila no se desmonta hasta terminar el pliegue.
  const m = useMovimiento();
  const ref = useRef<HTMLLIElement>(null);
  const saliendo = useRef(false);
  useEffect(() => { m.expandir(ref.current); }, [m]);
  const quitar = () => { if (saliendo.current) return; saliendo.current = true; m.colapsar(ref.current, onQuitar); };
  return (
    <li ref={ref} className="flex flex-wrap items-center gap-3 rounded-md border border-[var(--boveda-linea)] px-3 py-2">
      <div className="min-w-0 flex-1 basis-56">
        <p className="truncate text-sm font-semibold text-[var(--portal-fg)]">{p.nombre}</p>
        <p className="truncate text-xs text-[var(--portal-muted)]">{p.facultad} · {llenarTexto(TX.baseMatriculados, { n: entero(p.base_matriculados) })}</p>
        {sinPostulantes ? <p className="text-xs text-[var(--portal-muted)]">{TX.sinPostulantes}</p> : null}
      </div>
      <div className="flex items-center gap-2" role="group" aria-label={`${TX.cambioDeVacantes}: ${p.nombre}`}>
        <button type="button" className={`${BOTON} min-h-11 w-11 px-0`} onClick={() => onMover(-1)} disabled={i <= 0} aria-label={`Quitar 5 vacantes a ${p.nombre}`}>−5</button>
        <output className="min-w-28 text-center text-sm font-semibold tabular-nums text-[var(--portal-fg)]" aria-live="polite">{textoDelta(delta)}</output>
        <button type="button" className={`${BOTON} min-h-11 w-11 px-0`} onClick={() => onMover(1)} disabled={i < 0 || i >= ops.length - 1} aria-label={`Agregar 5 vacantes a ${p.nombre}`}>+5</button>
      </div>
      <button type="button" className={`${BOTON} min-h-11`} onClick={quitar}>{TX.quitar}</button>
    </li>
  );
}

// ---------------------------------------------------------------------------
// Resultados
// ---------------------------------------------------------------------------
type Nivel = { id: string; etiqueta: string; filas: FilaAnio[] };

function Resultados({ datos, r, nivel, onNivel, idNivel }: {
  datos: SimuladorVacantes; r: ReturnType<typeof combinarTramos>; nivel: string; onNivel: (n: string) => void; idNivel: string;
}) {
  const niveles: Nivel[] = [
    { id: "ucn", etiqueta: TX.nivelUcn, filas: r.ucn.filas },
    ...r.facultades.map((f) => ({ id: `fac:${f.facultad}`, etiqueta: f.facultad, filas: f.filas })),
    ...r.programas.map((p) => ({ id: `prog:${p.cod_programa}`, etiqueta: p.nombre, filas: p.filas })),
  ];
  const elegido = niveles.find((n) => n.id === nivel) ?? niveles[0];
  const [ref, ancho] = useAncho<HTMLDivElement>();
  const g = opcionSimulacion(elegido.filas, ancho);
  const tabla: DatosGrafico = {
    columnas: ["Año", "Cambio esperado", "Rango"],
    filas: elegido.filas.map((f) => [f.anio, textoCambio(f.siguen.esperado), textoRango(f.siguen)]),
  };
  return (
    <section className="space-y-5" aria-label="Resultado de la simulación">
      <div className={CARD}>
        <Titulo sub={`${TX.tablaTitulo}. ${TX.rangoNota}`}>{TX.nivelUcn}</Titulo>
        <TablaAnios filas={r.ucn.filas} etiqueta={TX.nivelUcn} />
        <p className="mt-2 text-xs leading-5 text-[var(--portal-muted)]">
          {llenarTexto("Matriculados regulares 2026 de las carreras elegidas: {n}.", { n: entero(r.base.ucn) })} {TX.totalExcluye} {TX.totalHastaAnio}
        </p>
      </div>

      <div className={CARD}>
        <div className="mb-3 max-w-md">
          <label htmlFor={idNivel} className={ETIQUETA_CAMPO}>{TX.graficoDe}</label>
          <select id={idNivel} className={SELECT} value={elegido.id} onChange={(e) => onNivel(e.target.value)}>
            {niveles.map((n) => <option key={n.id} value={n.id}>{n.etiqueta}</option>)}
          </select>
        </div>
        <div ref={ref} className="min-w-0">
          <MarcoGrafico descripcion={`${TX.graficoTitulo}: ${elegido.etiqueta}`} datos={tabla}>
            <EChartsChart option={g.option} height={g.alto} ariaLabel={`${TX.graficoTitulo}: ${elegido.etiqueta}`} />
          </MarcoGrafico>
        </div>
      </div>

      {r.facultades.length > 0 ? (
        <div className={CARD}>
          <Titulo>Por facultad</Titulo>
          <div className="space-y-2">
            {r.facultades.map((f) => (
              <Plegable key={f.facultad} titulo={f.facultad} detalle={llenarTexto(TX.baseMatriculados, { n: entero(f.base) })}>
                <TablaAnios filas={f.filas} etiqueta={f.facultad} />
              </Plegable>
            ))}
          </div>
        </div>
      ) : null}

      <div className={CARD}>
        <Titulo>Por carrera</Titulo>
        <div className="space-y-2">
          {r.programas.map((p) => (
            <Plegable key={p.cod_programa} abierto titulo={p.nombre} detalle={`${p.facultad} · ${textoDelta(p.deltaAplicado)}`}>
              <DetallePrograma p={p} />
            </Plegable>
          ))}
        </div>
      </div>

      {r.notas.length > 0 ? (
        <div className={CARD}>
          {r.notas.map((n) => (
            <p key={n.cod_programa} className="text-sm leading-6 text-[var(--portal-muted)]">
              <span className="font-semibold text-[var(--portal-fg)]">{n.nombre}:</span> {n.nota === "sin_postulantes" ? TX.sinPostulantes : n.nota}
            </p>
          ))}
        </div>
      ) : null}
      {datos.supuestos.length > 0 ? (
        <details className="rounded-md border border-[var(--boveda-linea)] px-3 py-2 text-xs text-[var(--portal-muted)]">
          <summary className="cursor-pointer py-2 font-semibold text-[var(--portal-fg)]">Supuestos del simulador</summary>
          <ul className="mt-2 list-disc space-y-1 pl-5 leading-5">
            {datos.supuestos.map((s, i) => <li key={i}>{s}</li>)}
          </ul>
        </details>
      ) : null}
    </section>
  );
}

function Plegable({ titulo, detalle, children, abierto = false }: { titulo: string; detalle?: string; children: ReactNode; abierto?: boolean }) {
  return (
    <details open={abierto} className="rounded-md border border-[var(--boveda-linea)] px-3">
      <summary className="flex min-h-11 cursor-pointer flex-wrap items-center gap-x-3 py-2 text-sm font-semibold text-[var(--portal-fg)]">
        {titulo}
        {detalle ? <span className="text-xs font-normal text-[var(--portal-muted)]">{detalle}</span> : null}
      </summary>
      <div className="space-y-3 pb-3">{children}</div>
    </details>
  );
}

function DetallePrograma({ p }: { p: ResultadoPrograma }) {
  return (
    <>
      <TablaAnios filas={p.filas} etiqueta={p.nombre} />
      {p.tope ? <p className="text-xs leading-5 text-[var(--portal-muted)]">{llenarTexto(TX.topePedido, { delta: `${p.deltaAplicado > 0 ? "+" : "−"}${Math.abs(p.deltaAplicado)}` })}</p> : null}
      {p.nTraslado > 0.05 ? <p className="text-sm leading-6 text-[var(--portal-muted)]">{llenarTexto(TX.traslados, { n: num(p.nTraslado, 1) })}</p> : null}
      {p.vacantesSinLlenar > 0.05 ? <p className="text-sm leading-6 text-[var(--portal-muted)]">{llenarTexto(TX.sinLlenar, { n: num(p.vacantesSinLlenar, 1) })}</p> : null}
      <Perfil p={p} />
    </>
  );
}

function Perfil({ p }: { p: ResultadoPrograma }) {
  const salen = p.deltaAplicado < 0;
  const perfil: SimPerfil | null = p.perfil;
  return (
    <div className="text-sm leading-6 text-[var(--portal-muted)]">
      <p className="font-semibold text-[var(--portal-fg)]">{salen ? TX.perfilTituloSalen : TX.perfilTitulo}</p>
      {perfil === null ? (
        <p>{TX.perfilOculto}</p>
      ) : (
        <>
          <p>
            {llenarTexto(TX.perfilPonderado, {
              a: perfil.ponderado_medio == null ? "—" : num(perfil.ponderado_medio, 0),
              b: p.base_ponderado_medio == null ? "—" : num(p.base_ponderado_medio, 0),
            })}
          </p>
          <p className="mt-1">{TX.perfilColegios}: {Object.entries(perfil.tipo_colegio).sort((a, b) => b[1] - a[1]).map(([k, v]) => `${k} ${Math.round(v * 100)} %`).join(" · ")}</p>
        </>
      )}
    </div>
  );
}

/** Tabla por año: lo que cambia en quienes siguen, egresados y salidas, cada cifra con su rango. */
function TablaAnios({ filas, etiqueta }: { filas: FilaAnio[]; etiqueta: string }) {
  if (filas.length === 0) return <p className="text-sm text-[var(--portal-muted)]">Sin cifras para un año común de las carreras elegidas.</p>;
  return (
    <TablaScroll etiqueta={`Cambio esperado por año: ${etiqueta}`}>
      <table className="w-full min-w-[40rem] text-left">
        <caption className="sr-only">{TX.tablaTitulo}: {etiqueta}</caption>
        <thead>
          <tr>
            <th scope="col" className={TH}>{TX.anioCierre}</th>
            {CANTIDADES.map((q) => <th key={q} scope="col" className={`${TH} text-right`}>{NOMBRES_CANTIDAD[q]}</th>)}
          </tr>
        </thead>
        <tbody>
          {filas.map((f) => (
            <tr key={f.anio} className={FILA}>
              <th scope="row" className={`${TD} font-medium`}>{f.anio}</th>
              {CANTIDADES.map((q) => (
                <td key={q} className={`${TD} text-right tabular-nums`}>
                  <span className="font-semibold">{textoCambio(f[q].esperado)}</span>
                  <span className="block text-xs text-[var(--portal-muted)]">{textoRango(f[q])}{f[q].rangoExtrapolado ? " (plazo extrapolado)" : ""}</span>
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </TablaScroll>
  );
}
