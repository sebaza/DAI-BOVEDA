"use client";

// «Las dos sedes» de la vista «Campus»: los dos mapas en un solo recuadro y, debajo, el total y las unidades de cada una.
// Los dos mapas tienen el mismo alto y la misma distancia de cámara, así una altura significa lo mismo en los dos.
import { useCallback, useMemo, useState, type ReactNode } from "react";

import { SEDES_CAMPUS, type MarcaCampus, type MedidaCampus, type SedeCampus } from "../lib/campusUnidades";
import type { ResultadoCampus } from "../lib/quantum";
import { QUANTUM_TEXTOS } from "../lib/quantumTextos";
import { QuantumCampusMapa } from "./QuantumCampusMapa";
import { ListaUnidades, paraMapa, Total } from "./QuantumCampusUnidades";

const TX = QUANTUM_TEXTOS.campus;

export function QuantumCampusDoble({ campus, facultad, apilado, marcas, medida, aparte, i, anio, seleccion, onSeleccion, aria, leyenda }: {
  campus: ResultadoCampus;
  /** La única facultad que se muestra; `null` si se ven todas. */
  facultad: string | null;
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
    <div className="min-w-0 space-y-4">
      <div className="space-y-2">
        <div className={`grid min-w-0 divide-y divide-[var(--boveda-linea)] overflow-hidden rounded-md border border-[var(--boveda-linea)] ${apilado ? "" : "lg:grid-cols-2 lg:divide-x lg:divide-y-0"}`}>
          {SEDES_CAMPUS.map((s) => (
            <section key={s} aria-label={TX.sedesLargas[s]} className="min-w-0">
              <h4 className="border-b border-[var(--boveda-linea)] px-3 py-2 text-base font-semibold text-[var(--portal-fg)]">{TX.sedesLargas[s]}</h4>
              <QuantumCampusMapa sede={s} compacto ancho={apilado} marcas={enMapa[s]} seleccion={seleccion} onSeleccion={onSeleccion} aria={aria(s)} distancia={distancia} onDistancia={anotar} />
            </section>
          ))}
        </div>
        <p className="text-sm text-[var(--portal-muted)]">{TX.ayuda}</p>
        {leyenda}
      </div>
      <Total campus={campus} sedes={SEDES_CAMPUS} nombre={facultad ?? TX.deLasDos} medida={medida} aparte={aparte} i={i} anio={anio} />
      <div className="grid min-w-0 gap-4 lg:grid-cols-2">
        {SEDES_CAMPUS.map((s) => (
          <div key={s} className="min-w-0 space-y-3">
            <Total campus={campus} sedes={s} nombre={facultad ? `${facultad}, ${TX.sedes[s]}` : TX.sedes[s]} medida={medida} aparte={aparte} i={i} anio={anio} />
            <ListaUnidades marcas={marcas[s]} sede={TX.sedes[s]} medida={medida} seleccion={seleccion} onSeleccion={onSeleccion} />
          </div>
        ))}
      </div>
    </div>
  );
}
