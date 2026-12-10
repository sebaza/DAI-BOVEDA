// Copia el núcleo Python de DAI Quantum (backend/app/services/simulador/quantum, sin base de datos) a public/quantum-py/ con un manifest.json.
// El navegador lo ejecuta con Pyodide (ver docs/github-pages.md). Se corre antes de `dev`, `build` y `build:pages`; la carpeta generada no se versiona.
import { createRequire } from "node:module";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const require = createRequire(import.meta.url);
const { copiar } = require("./quantumPy.cjs");

const frontend = join(dirname(fileURLToPath(import.meta.url)), "..");
const m = copiar(join(frontend, "..", "backend"), join(frontend, "public", "quantum-py"));
console.log(`copiar-quantum-py: ${m.archivos.length} archivos, hash ${m.hash}`);
