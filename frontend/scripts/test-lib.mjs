// Pruebas de las funciones puras de src/lib (sin dependencias nuevas): compila con tsc a .pruebas-out (CommonJS) y corre node:test.
import { spawnSync } from "node:child_process";
import { mkdirSync, readdirSync, rmSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const raiz = join(dirname(fileURLToPath(import.meta.url)), "..");
const salida = join(raiz, ".pruebas-out");
const ejecutar = (cmd, args) => {
  const r = spawnSync(cmd, args, { cwd: raiz, stdio: "inherit", shell: process.platform === "win32" });
  if (r.status !== 0) process.exit(r.status ?? 1);
};

rmSync(salida, { recursive: true, force: true });
ejecutar("npx", ["tsc", "-p", "tsconfig.test.json"]);
mkdirSync(salida, { recursive: true });
writeFileSync(join(salida, "package.json"), JSON.stringify({ type: "commonjs" }));
const pruebas = readdirSync(join(salida, "__pruebas__")).filter((f) => f.endsWith(".test.js")).map((f) => join(".pruebas-out", "__pruebas__", f));
ejecutar("node", ["--test", ...pruebas]);
