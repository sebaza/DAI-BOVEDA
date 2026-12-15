// Tests of the two levels of the «Campus» view (D146): the same careers by faculty or by the unit that runs them, and the side-by-side layout.
import assert from "node:assert/strict";
import { describe, it } from "node:test";

import { cuantasUnidades, facultadesElegibles, sedesDeFacultad, unidadDeCarrera, verCampus } from "../campusNiveles";
import { repartir } from "../campusReparto";
import { claveUnidad, totalSede, ubicacionDe } from "../campusUnidades";
import type { CarreraCampus, ResultadoCampus, UnidadCampus } from "../quantum";

const carrera = (codigo: string, n: number, costo: number | null = n): CarreraCampus => ({
  codigo, nombre: codigo, matricula_base: [n, n], matricula_escenario: [n, n + 1], ingreso_base: [n, n], ingreso_escenario: [n, n], costo_base: costo === null ? null : [costo, costo], costo_escenario: costo === null ? null : [costo, costo],
});
const facultad = (sede: string, nombre: string, carreras: CarreraCampus[]): UnidadCampus => {
  const suma = (k: "matricula_base" | "matricula_escenario") => carreras.reduce((a, c) => a.map((v, i) => v + c[k][i]), [0, 0]);
  return { sede, facultad: nombre, carreras, matricula_base: suma("matricula_base"), matricula_escenario: suma("matricula_escenario") };
};
const CIENCIAS = "Facultad de Ciencias";
const JURIDICAS = "Facultad de Ciencias Jurídicas";
const campus: ResultadoCampus = {
  unidades: [
    facultad("Antofagasta", CIENCIAS, [carrera("8103", 10), carrera("8843", 20), carrera("8853", 5, null), carrera("8483", 30), carrera("9999", 1)]),
    facultad("Antofagasta", JURIDICAS, [carrera("8373", 50)]),
    facultad("Coquimbo", JURIDICAS, [carrera("8376", 60)]),
    facultad("Coquimbo", "Facultad de Medicina", [carrera("8486", 40), carrera("8516", 20)]),
    facultad("Antofagasta", "Instituto de Ciencias Religiosas y Filosofía", [carrera("8003", 0)]),
  ],
};

describe("levels of the view", () => {
  it("keeps the faculties as they come", () => {
    assert.deepEqual(verCampus(campus, "facultades", null).unidades, campus.unidades);
  });
  it("groups the same careers by unit without losing or repeating any, and totals do not change", () => {
    const v = verCampus(campus, "unidades", null);
    const codigos = (c: ResultadoCampus) => c.unidades.flatMap((u) => u.carreras.map((x) => x.codigo)).sort();
    assert.deepEqual(codigos(v), codigos(campus));
    for (const s of ["Antofagasta", "Coquimbo"]) assert.deepEqual(totalSede(v, s, "alumnos", 1), totalSede(campus, s, "alumnos", 1));
    const mat = v.unidades.find((u) => u.facultad === "Departamento de Matemáticas")!;
    assert.deepEqual([mat.depende, mat.matricula_base, mat.matricula_escenario], [CIENCIAS, [25, 25], [25, 27]]);
  });
  it("a series missing in one career is unknown for its unit, not zero", () => {
    const v = verCampus(campus, "unidades", null);
    assert.equal(v.unidades.find((u) => u.facultad === "Departamento de Matemáticas")!.costo_base, null);
    assert.deepEqual(v.unidades.find((u) => u.facultad === "Departamento de Física")!.costo_base, [10, 10]);
  });
  it("leaves an unknown career in its faculty and Medicina as a faculty", () => {
    assert.equal(unidadDeCarrera("9999", CIENCIAS), "Facultad de Ciencias · otras carreras");
    const med = verCampus(campus, "unidades", null).unidades.filter((u) => u.facultad === "Facultad de Medicina");
    assert.equal(med.length, 1);
    assert.equal(med[0].depende, undefined);
  });
  it("never joins the same school of the two campuses", () => {
    const v = verCampus(campus, "unidades", JURIDICAS);
    assert.deepEqual(v.unidades.map(claveUnidad), ["Antofagasta|Escuela de Derecho", "Coquimbo|Escuela de Derecho"]);
    for (const u of v.unidades) assert.ok(ubicacionDe(u));
  });
  it("offers each faculty with a place in the map once and tells its campuses", () => {
    assert.deepEqual(facultadesElegibles(campus), [CIENCIAS, JURIDICAS, "Facultad de Medicina"]);
    assert.deepEqual(sedesDeFacultad(campus, JURIDICAS), ["Antofagasta", "Coquimbo"]);
    assert.equal(cuantasUnidades(campus.unidades[0]), 4);
    assert.equal(cuantasUnidades(campus.unidades[3]), 1);
  });
});

describe("side by side layout", () => {
  const E = { x: 1, z: 0 };
  const u = (clave: string, ancla: string, x: number, z: number, medio = 10) => ({ clave, ancla, x, z, medio });
  it("leaves a unit alone on its building where it was", () => {
    const [f] = repartir([u("a", "A", 5, 7)], E, 10);
    assert.deepEqual(f.miembros, [{ clave: "a", x: 5, z: 7 }]);
  });
  it("puts the units of one building in a centred row, in order and without touching", () => {
    const [f] = repartir([u("a", "A", 0, 0), u("b", "A", 0, 0), u("c", "A", 0, 0, 20)], E, 10);
    assert.deepEqual(f.miembros.map((m) => m.x), [-30, -10, 20]);
    assert.equal(f.medio, 40);
  });
  it("separates rows that collide, by the shortest way, and keeps the members together", () => {
    const filas = repartir([u("a", "A", 0, 0), u("b", "A", 0, 0), u("c", "B", 5, 12), u("d", "C", 200, 0)], E, 10);
    for (let i = 0; i < filas.length; i++) for (let j = i + 1; j < filas.length; j++) {
      const [p, q] = [filas[i], filas[j]];
      assert.ok(Math.abs(p.x - q.x) >= p.medio + q.medio - 0.02 || Math.abs(p.z - q.z) >= 20 - 0.02);
    }
    assert.ok(Math.abs(filas[0].miembros[1].x - filas[0].miembros[0].x - 20) < 1e-9);
    assert.equal(filas[2].x, 200);
  });
  it("lays the row along the given side of the view", () => {
    const r = Math.SQRT1_2;
    const [f] = repartir([u("a", "A", 0, 0), u("b", "A", 0, 0)], { x: r, z: -r }, 10);
    assert.ok(Math.abs(f.miembros[1].x - 10 * r) < 1e-9 && Math.abs(f.miembros[1].z + 10 * r) < 1e-9);
  });
});
