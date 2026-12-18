"use client";

// Indicador «Estudiantes por profesor de planta» de la vista Campus (D158): UCN, sedes y facultades, del corte al año elegido, base y escenario.
// Es un indicador: no mueve ninguna cifra. Recibe el bloque completo (nunca el filtrado por facultad o unidad) y no pinta nada si el documento no trae planta.
import { detalleDocentes, facultadesOrdenadas, filaDe, fraseDocentes, hayCambio, hayDocentes, razonesEn, textoDiferencia, textoRazon } from "../lib/campusDocentes";
import { formatoCifra, formatoUnDecimal, type DocentesCampus } from "../lib/quantum";
import { QUANTUM_TEXTOS } from "../lib/quantumTextos";
import { FILA, Metrica, TablaScroll, TD, TH, Titulo } from "./NeuralUI";

const TX = QUANTUM_TEXTOS.campus.docentes;
const SEDES = ["Antofagasta", "Coquimbo"] as const;

export function QuantumCampusDocentes({ docentes, anios, anio, i }: { docentes: DocentesCampus | null | undefined; anios: readonly number[]; anio: number; i: number }) {
  if (!hayDocentes(docentes)) return null;
  const idx = Math.min(Math.max(0, i), anios.length - 1);
  const corte = anios[0] ?? docentes.anio;
  const frase = fraseDocentes(docentes, idx, anios);
  const fichas = [{ etiqueta: TX.ucn, fila: filaDe(docentes, "ucn") }, ...SEDES.map((s) => ({ etiqueta: s, fila: filaDe(docentes, "sede", s) }))];
  const filas = facultadesOrdenadas(docentes, idx);
  // Sin cambios frente a la base, base y escenario son la misma cifra: basta una columna del año elegido (ninguna si es el de corte).
  const cambia = hayCambio(filas);
  const sinAsignar = Object.values(docentes.sin_asignar).some((v) => v >= 0.05);
  const N = TX.notas;
  return (
    <section aria-label={TX.titulo} className="space-y-3 rounded-md border border-[var(--boveda-linea)] p-4">
      <Titulo sub={TX.sub}>{TX.titulo}</Titulo>
      {frase ? <p className="text-sm leading-6 text-[var(--portal-fg)]" aria-live="polite">{frase}</p> : null}
      <div className="grid gap-2 sm:grid-cols-3">
        {fichas.map(({ etiqueta, fila }) => {
          const r = fila ? razonesEn(fila, idx) : null;
          return r && r.escenario !== null ? <Metrica key={etiqueta} etiqueta={etiqueta} valor={formatoUnDecimal(r.escenario)} detalle={detalleDocentes(r, idx, corte) ?? undefined} /> : null;
        })}
      </div>
      {filas.length > 0 ? (
        <TablaScroll etiqueta={TX.aria.replace("{anio}", String(anio))}>
          <table className="w-full min-w-[40rem] border-collapse">
            <thead><tr>
              <th scope="col" className={TH}>{TX.tabla.facultad}</th><th scope="col" className={TH}>{TX.tabla.sede}</th>
              <th scope="col" className={`${TH} text-right`}>{TX.tabla.estudiantes.replace("{anio}", String(anio))}</th><th scope="col" className={`${TH} text-right`}>{TX.tabla.jce}</th>
              <th scope="col" className={`${TH} text-right`}>{TX.tabla.corte.replace("{corte}", String(corte))}</th>
              {cambia ? <><th scope="col" className={`${TH} text-right`}>{TX.tabla.base}</th><th scope="col" className={`${TH} text-right`}>{TX.tabla.escenario}</th>
                <th scope="col" className={`${TH} text-right`}>{TX.tabla.diferencia}</th></> : idx > 0 ? <th scope="col" className={`${TH} text-right`}>{TX.tabla.elegido.replace("{anio}", String(anio))}</th> : null}
            </tr></thead>
            <tbody>
              {filas.map((r) => (
                <tr key={`${r.fila.sede}|${r.fila.facultad}`} className={FILA}>
                  <th scope="row" className={`${TD} text-left font-medium`}>{r.fila.facultad}</th>
                  <td className={TD}>{r.fila.sede}</td>
                  <td className={`${TD} whitespace-nowrap text-right tabular-nums`}>{formatoCifra(Math.round(r.estudiantes))}</td>
                  <td className={`${TD} whitespace-nowrap text-right tabular-nums`}>{formatoUnDecimal(r.jce)}</td>
                  <td className={`${TD} whitespace-nowrap text-right tabular-nums`}>{textoRazon(r.corte)}</td>
                  {cambia ? <td className={`${TD} whitespace-nowrap text-right tabular-nums`}>{textoRazon(r.base)}</td> : null}
                  {cambia || idx > 0 ? <td className={`${TD} whitespace-nowrap text-right tabular-nums`}>{textoRazon(r.escenario)}</td> : null}
                  {cambia ? <td className={`${TD} whitespace-nowrap text-right tabular-nums`}>{textoDiferencia(r.diferencia)}</td> : null}
                </tr>
              ))}
            </tbody>
          </table>
        </TablaScroll>
      ) : null}
      <div className="space-y-1 text-sm leading-6 text-[var(--portal-muted)]">
        <p>{N.reparto}</p>
        <p>{N.planta.replace("{anio}", String(docentes.anio))}</p>
        <p>{N.calidad}</p>
        <p>{N.personas.replace("{personas}", formatoCifra(docentes.personas)).replace("{jce}", formatoUnDecimal(docentes.jce)).replace("{personasHora}", formatoCifra(docentes.personas_hora)).replace("{jceHora}", formatoUnDecimal(docentes.jce_hora))}</p>
        {sinAsignar ? <p>{N.sinAsignar}</p> : null}
      </div>
    </section>
  );
}
