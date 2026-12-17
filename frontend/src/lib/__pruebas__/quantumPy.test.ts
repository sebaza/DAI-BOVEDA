// Pruebas de las fuentes Python que viajan al navegador (public/quantum-py): que nunca incluyan módulos con base de datos y que toda importación
// del núcleo se resuelva dentro de los archivos copiados. Si un cambio futuro del backend hace que el núcleo importe un módulo de BD, falla aquí (en el build), no en producción.
import assert from "node:assert/strict";
import { existsSync, mkdtempSync, readFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { describe, it } from "node:test";

interface Manifiesto { hash: string; archivos: string[] }
interface Dependencias { requeridos: string[]; sinResolver: string[] }
// Las pruebas compiladas viven en frontend/.pruebas-out/__pruebas__; el script de copia es CommonJS para poder usarlo desde aquí.
// eslint-disable-next-line @typescript-eslint/no-require-imports
const py = require("../../scripts/quantumPy.cjs") as {
  ARCHIVOS: string[]; PROHIBIDOS: string[];
  importacionesDe: (t: string) => { modulo: string; nombres: string[]; nivel: number; indentada: boolean }[];
  dependenciasDe: (archivo: string, texto: string, existe: (r: string) => boolean) => Dependencias;
  raicesNoPermitidas: (t: string) => string[];
  manifiesto: (leer: (a: string) => Buffer | string) => Manifiesto;
  copiar: (raiz: string, destino: string) => Manifiesto;
};
const BACKEND = join(__dirname, "..", "..", "..", "backend");
const existeEnBackend = (r: string) => existsSync(join(BACKEND, r));
const leer = (a: string) => readFileSync(join(BACKEND, a), "utf8");

describe("fuentes Python de Quantum para el navegador", () => {
  it("never include the database-backed modules (servicio, escenarios)", () => {
    for (const prohibido of py.PROHIBIDOS) assert.ok(!py.ARCHIVOS.some((a) => a.endsWith(`/${prohibido}`)), `${prohibido} no puede viajar al navegador`);
    assert.ok(py.ARCHIVOS.includes("app/services/simulador/quantum/nucleo.py"));
    assert.ok(py.ARCHIVOS.includes("app/services/simulador/quantum/serializacion.py"));
    assert.ok(py.ARCHIVOS.includes("app/services/simulador/quantum/sugerencias.py"), "el asistente de texto (D144) corre en el navegador");
    assert.ok(py.ARCHIVOS.includes("app/services/simulador/quantum/salud.py"), "la salud financiera de la UCN (D151) corre en el navegador");
  });

  it("every listed file exists in the backend", () => {
    for (const a of py.ARCHIVOS) assert.ok(existeEnBackend(a), `falta ${a}`);
  });

  it("every `app` or relative import of the copied files resolves to a copied file", () => {
    for (const a of py.ARCHIVOS) {
      const { requeridos, sinResolver } = py.dependenciasDe(a, leer(a), existeEnBackend);
      assert.deepEqual(sinResolver, [], `importaciones sin archivo en ${a}`);
      for (const r of requeridos) assert.ok(py.ARCHIVOS.includes(r), `${a} importa ${r}, que no se copia al navegador (¿módulo con base de datos?)`);
    }
  });

  it("every package folder of a copied file has its __init__.py copied", () => {
    for (const a of py.ARCHIVOS) {
      const partes = a.split("/").slice(0, -1);
      for (let i = 1; i <= partes.length; i++) assert.ok(py.ARCHIVOS.includes(`${partes.slice(0, i).join("/")}/__init__.py`), `falta __init__.py de ${partes.slice(0, i).join("/")}`);
    }
  });

  it("top-level imports of the copied files only use the standard library, numpy and pydantic (lazy imports inside functions are allowed)", () => {
    for (const a of py.ARCHIVOS) assert.deepEqual(py.raicesNoPermitidas(leer(a)), [], `importación de primer nivel no permitida en ${a}`);
  });
});

describe("lectura de importaciones", () => {
  const existe = (r: string) => ["app/x/a.py", "app/x/b.py", "app/x/__init__.py", "app/x/servicio.py"].includes(r);
  it("catches a future import of a database module as an unresolved dependency of the copied set", () => {
    const d = py.dependenciasDe("app/x/a.py", "from app.x.servicio import ejecutar\n", existe);
    assert.deepEqual(d.requeridos, ["app/x/servicio.py"]);
    assert.ok(!["app/x/a.py", "app/x/b.py", "app/x/__init__.py"].includes(d.requeridos[0]));
  });
  it("resolves relative imports, submodules named in `from pkg import mod` and parenthesised lists; a symbol is not a file", () => {
    const texto = "from .b import f\nfrom app.x import (\n    b,\n    simbolo,\n)\nimport numpy as np\n";
    assert.deepEqual(py.dependenciasDe("app/x/a.py", texto, existe).requeridos.sort(), ["app/x/b.py", "app/x/__init__.py"].sort());
  });
  it("reports an app import that matches no file", () => {
    assert.deepEqual(py.dependenciasDe("app/x/a.py", "from app.x.fantasma import z\n", existe).sinResolver, ["app/x/a.py: app.x.fantasma"]);
  });
  it("flags top-level third-party imports but not the lazy ones inside functions or comments", () => {
    assert.deepEqual(py.raicesNoPermitidas("import sqlalchemy\nfrom fastapi import APIRouter\nimport json\n"), ["fastapi", "sqlalchemy"]);
    assert.deepEqual(py.raicesNoPermitidas("def f():\n    from sqlalchemy import text\n# import fastapi\n"), []);
  });
});

describe("copiar", () => {
  it("writes the listed files and a manifest whose hash follows the contents", () => {
    const a = mkdtempSync(join(tmpdir(), "quantum-py-a-"));
    const b = mkdtempSync(join(tmpdir(), "quantum-py-b-"));
    try {
      const m1 = py.copiar(BACKEND, join(a, "salida"));
      const escrito = JSON.parse(readFileSync(join(a, "salida", "manifest.json"), "utf8")) as Manifiesto;
      assert.deepEqual(escrito, m1);
      assert.deepEqual(m1.archivos, [...py.ARCHIVOS].sort());
      for (const f of m1.archivos) assert.equal(readFileSync(join(a, "salida", f), "utf8"), leer(f));
      assert.ok(!existsSync(join(a, "salida", "app/services/simulador/quantum/servicio.py")));
      assert.equal(py.manifiesto((f) => leer(f)).hash, m1.hash);
      assert.notEqual(py.manifiesto((f) => leer(f) + (f.endsWith("motor.py") ? "#" : "")).hash, m1.hash);
    } finally {
      rmSync(a, { recursive: true, force: true });
      rmSync(b, { recursive: true, force: true });
    }
  });
});
