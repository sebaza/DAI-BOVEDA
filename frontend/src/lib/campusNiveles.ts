// Vista «Campus» de DAI Quantum (D146), parte pura: los dos niveles de la vista. El motor entrega facultades (con sus carreras); aquí se reagrupan las mismas carreras
// por la unidad que las administra (escuela o departamento). No hay cifras nuevas: cada unidad es la suma de sus carreras.
import type { CarreraCampus, ResultadoCampus, UnidadCampus } from "./quantum";
import { ubicacionDe } from "./campusUnidades";

export type NivelCampus = "facultades" | "unidades";

/**
 * Carrera -> unidad que la administra. Fuente: catálogo institucional (`common.programa_d` -> `common.unidad_d`), según la consulta de matrícula por escuela de la DAI;
 * la asignación de cada carrera se dedujo de esos totales por unidad y la DAI debe confirmarla (la menos evidente: 8953, Ingeniería Civil Electrónica).
 * Una carrera que no esté aquí queda en su facultad, como «otras carreras».
 */
const CARRERAS_POR_UNIDAD: Readonly<Record<string, readonly string[]>> = {
  "Escuela de Arquitectura": ["8213"],
  "Departamento de Física": ["8103"],
  "Departamento de Matemáticas": ["8843", "8853"],
  "Departamento de Química": ["8293", "8453", "8523", "8563"],
  "Departamento de Ciencias Farmacéuticas": ["8483"],
  "Escuela de Derecho": ["8373", "8376"],
  "Departamento de Ingeniería Civil": ["8693"],
  "Departamento de Gestión de la Construcción": ["8273", "8673", "8973"],
  "Departamento de Administración": ["8323"],
  "Departamento de Auditoría, Contabilidad y Control de Gestión": ["8313", "8333", "8893"],
  "Escuela de Educación": ["8153", "8163", "8173", "8183", "8193", "8783"],
  "Escuela de Lenguas y Literatura": ["8223"],
  "Escuela de Periodismo": ["8353"],
  "Escuela de Psicología": ["8383"],
  "Departamento de Ingeniería de Sistemas y Computación": ["8233", "8603", "8663", "8953"],
  "Departamento de Ingeniería Industrial": ["8613"],
  "Departamento de Ingeniería Metalúrgica y Minas": ["8243", "8583", "8653", "8683"],
  "Departamento de Ingeniería Química y de Medio Ambiente": ["8253", "8553", "8593", "8623", "8963"],
  "Departamento de Ciencias Geológicas": ["8403"],
  "Facultad de Ingeniería y Ciencias Geológicas · Plan Común": ["8643"],
  "Departamento de Teología": ["8003", "8476"],
  "Escuela de Ciencias Empresariales": ["8326", "8896"],
  "Escuela de Educación Coquimbo": ["8176", "8716"],
  "Escuela de Ingeniería": ["8266", "8606", "8616"],
  "Departamento de Biología Marina": ["8456"],
  "Departamento de Acuicultura": ["8466"],
  "Escuela de Prevención de Riesgos y Medio Ambiente": ["8506"],
  // Medicina administra sus carreras directamente: en los dos niveles es la facultad.
  "Facultad de Medicina": ["8486", "8516", "8526", "8906"],
};
const UNIDAD_DE: ReadonlyMap<string, string> = new Map(Object.entries(CARRERAS_POR_UNIDAD).flatMap(([unidad, codigos]) => codigos.map((c) => [c, unidad] as const)));
export const unidadDeCarrera = (codigo: string, facultad: string): string => UNIDAD_DE.get(codigo) ?? `${facultad} · otras carreras`;

type SerieNumerica = Exclude<keyof CarreraCampus, "codigo" | "nombre">;
const SERIES: readonly SerieNumerica[] = ["matricula_base", "matricula_escenario", "ingreso_base", "ingreso_escenario", "costo_base", "costo_escenario", "investigacion_base", "investigacion_escenario"];

/** Suma por año; `null` si a alguna carrera le falta la serie (es «desconocido», no cero). */
function sumar(carreras: readonly CarreraCampus[], serie: SerieNumerica): number[] | null {
  const listas = carreras.map((c) => c[serie]);
  if (listas.some((l) => !l)) return null;
  return (listas as number[][]).reduce((a, l) => a.map((v, k) => v + l[k]));
}

function porUnidad(u: UnidadCampus): UnidadCampus[] {
  const grupos = new Map<string, CarreraCampus[]>();
  for (const c of u.carreras) {
    const nombre = unidadDeCarrera(c.codigo, u.facultad);
    grupos.set(nombre, [...(grupos.get(nombre) ?? []), c]);
  }
  return [...grupos].map(([nombre, carreras]) => ({
    sede: u.sede, facultad: nombre, ...(nombre === u.facultad ? {} : { depende: u.facultad }), carreras,
    ...(Object.fromEntries(SERIES.map((s) => [s, sumar(carreras, s)])) as Pick<UnidadCampus, SerieNumerica>),
  }));
}

/** El mismo resultado visto por facultad o por unidad y, si se elige, solo una facultad (en las sedes donde esté). Todo lo demás de la vista trabaja sobre esto. */
export function verCampus(campus: ResultadoCampus, nivel: NivelCampus, facultad: string | null): ResultadoCampus {
  const propias = facultad === null ? campus.unidades : campus.unidades.filter((u) => u.facultad === facultad);
  return { ...campus, unidades: nivel === "facultades" ? propias : propias.flatMap(porUnidad) };
}

/** Las facultades que se pueden elegir: las que tienen lugar en el mapa, sin repetir la que está en las dos sedes. */
export const facultadesElegibles = (campus: ResultadoCampus): string[] =>
  [...new Set(campus.unidades.filter((u) => ubicacionDe(u) !== null).map((u) => u.facultad))].sort((a, b) => a.localeCompare(b, "es"));
export const sedesDeFacultad = (campus: ResultadoCampus, facultad: string): string[] => [...new Set(campus.unidades.filter((u) => u.facultad === facultad).map((u) => u.sede))];
/** Cuántas unidades con estudiantes tiene: con una sola, bajar de nivel no muestra nada nuevo. */
export const cuantasUnidades = (u: UnidadCampus): number => porUnidad(u).filter((x) => [...x.matricula_base, ...x.matricula_escenario].some((v) => v >= 0.5)).length;
