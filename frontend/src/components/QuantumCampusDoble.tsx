"use client";

// «Las dos sedes» de la vista «Campus»: el total de las dos, un recuadro por sede (nombre, total y mapa) y, debajo, las unidades de cada una.
// Los dos mapas tienen el mismo alto y la misma distancia de cámara, así una altura significa lo mismo en los dos.
import { useCallback, useMemo, useState, type ReactNode } from "react";

import type { NivelCampus } from "../lib/campusNiveles";
import { SEDES_CAMPUS, type MarcaCampus, type MedidaCampus, type SedeCampus } from "../lib/campusUnidades";
import type { ResultadoCampus } from "../lib/quantum";
import { QUANTUM_TEXTOS } from "../lib/quantumTextos";
import { QuantumCampusMapa } from "./QuantumCampusMapa";
import { ListaUnidades, paraMapa, Total } from "./QuantumCampusUnidades";

const TX = QUANTUM_TEXTOS.campus;

export function QuantumCampusDoble({ campus, facultad, nivel, apilado, marcas, medida, aparte, i, anio, seleccion, onSeleccion, aria, leyenda }: {
  campus: ResultadoCampus;
  /** La única facultad que se muestra; `null` si se ven todas. */
  facultad: string | null;
  /** Lo que listan las filas de abajo: facultades o unidades (una facultad en una sede puede tener varias). */
  nivel: NivelCampus;
  /** Una sede sobre la otra, a todo el ancho: por unidad hay muchas columnas y a medio ancho no se leen. */
  apilado: boolean;
  marcas: Record<SedeCampus, MarcaCampus[]>; medida: MedidaCampus; aparte: boolean; i: number; anio: number;
  seleccion: string | null; onSeleccion: (clave: string | null) => void; aria: (sede: SedeCampus) => string; leyenda: ReactNode;
}) {
  const [propias, setPropias] = useState<Partial<Record<SedeCampus, number>>>({});
  const anotar = useCallback((sede: SedeCampus, d: number) => setPropias((p) => (p[sede] === d ? p : { ...p, [sede]: d })), []);
  const enMapa = useMemo(() => ({ Antofagasta: paraMapa(marcas.Antofagasta, medida, aparte), Coquimbo: paraMapa(marcas.Coquimbo, medida, aparte) }), [marcas, medida, aparte]);
  const distancia = Math.max(0, ...Object.values(propias));
  return (
    <div className="min-w-0 space-y-5">
      <Total campus={campus} sedes={SEDES_CAMPUS} nombre={facultad ?? TX.deLasDos} medida={medida} aparte={aparte} i={i} anio={anio} facultad={facultad} />
      {/* La leyenda y cómo mover el mapa van antes de los mapas: se leen antes de mirarlos. */}
      <div className="space-y-2">
        <p className="text-sm text-[var(--portal-muted)]">{TX.ayuda}</p>
        {leyenda}
      </div>
      <div className={`grid min-w-0 gap-8 ${apilado ? "" : "lg:grid-cols-2 lg:gap-6"}`}>
        {SEDES_CAMPUS.map((s) => (
          <section key={s} aria-label={TX.sedesLargas[s]} className="flex min-w-0 flex-col overflow-hidden rounded-lg border-2 border-[var(--ucn-azul-borde)]">
            <header className="flex-1 space-y-2 border-b-2 border-[var(--ucn-azul-borde)] bg-[var(--ucn-azul-suave)] px-4 py-3">
              <h4 className="text-lg font-semibold text-[var(--portal-fg)]">{TX.sedesLargas[s]}</h4>
              <Total sinMarco campus={campus} sedes={s} nombre={facultad ? `${facultad}, ${TX.sedes[s]}` : TX.sedes[s]} medida={medida} aparte={aparte} i={i} anio={anio} facultad={facultad} />
            </header>
            <QuantumCampusMapa sede={s} compacto ancho={apilado} marcas={enMapa[s]} seleccion={seleccion} onSeleccion={onSeleccion} aria={aria(s)} distancia={distancia} onDistancia={anotar} />
          </section>
        ))}
      </div>
      <div className="grid min-w-0 gap-6 lg:grid-cols-2">
        {SEDES_CAMPUS.map((s) => (
          <div key={s} className="min-w-0 space-y-2">
            <h4 className="text-base font-semibold text-[var(--portal-fg)]">{(nivel === "facultades" ? TX.facultadesSede : TX.unidadesSede).replace("{sede}", TX.sedesLargas[s])}</h4>
            <ListaUnidades marcas={marcas[s]} sede={TX.sedes[s]} medida={medida} seleccion={seleccion} onSeleccion={onSeleccion} />
          </div>
        ))}
      </div>
    </div>
  );
}
