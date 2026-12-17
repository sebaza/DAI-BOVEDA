// Fuentes Python de DAI Quantum que el navegador ejecuta con Pyodide (decisión D137): lista exacta, resolución de importaciones y copia a
// public/quantum-py/. CommonJS a propósito: lo usan el script de copia (.mjs) y las pruebas de src/lib (compiladas a CommonJS).
const { createHash } = require("node:crypto");
const { cpSync, existsSync, mkdirSync, readFileSync, rmSync, writeFileSync } = require("node:fs");
const { dirname, join } = require("node:path");

const BASE = "app/services/simulador/quantum";
/** Archivos del núcleo sin base de datos (rutas relativas a backend/). `servicio.py` y `escenarios.py` NO van: dependen de la base de datos. */
const ARCHIVOS = [
  "app/__init__.py",
  "app/services/__init__.py",
  "app/services/simulador/__init__.py",
  `${BASE}/__init__.py`,
  ...["costos", "datos", "finanzas", "historia", "identidad", "mezcla", "motor", "nucleo", "palancas", "radiografia", "salud", "schemas", "serializacion", "sugerencias", "validacion"].map((m) => `${BASE}/${m}.py`),
];
const PROHIBIDOS = ["servicio.py", "escenarios.py"];
/** Raíces de importación de primer nivel permitidas (biblioteca estándar usada + numpy + pydantic + el propio `app`). Una nueva obliga a revisar si Pyodide la tiene. */
const RAICES_PERMITIDAS = new Set([
  "__future__", "app", "collections", "concurrent", "csv", "dataclasses", "datetime", "hashlib", "io", "json", "math", "numpy", "os", "pydantic",
  "threading", "typing",
]);

const sinComentarios = (t) => t.replace(/#[^\n]*/g, "");

/** Importaciones de un archivo Python: `{ modulo, nombres, nivel, indentada }`. `nivel` > 0 es una importación relativa; `indentada` es la que va dentro de una función (carga diferida). */
function importacionesDe(texto) {
  const limpio = sinComentarios(texto);
  const res = [];
  for (const m of limpio.matchAll(/^([ \t]*)from[ \t]+(\.*)([\w.]*)[ \t]+import[ \t]+(\([^)]*\)|[^\n]+)/gm)) {
    const nombres = m[4].replace(/[()]/g, " ").split(",").map((n) => n.trim().split(/\s+as\s+/)[0].trim()).filter(Boolean);
    res.push({ modulo: m[3], nombres, nivel: m[2].length, indentada: m[1].length > 0 });
  }
  for (const m of limpio.matchAll(/^([ \t]*)import[ \t]+([^\n]+)/gm)) {
    for (const parte of m[2].split(",")) res.push({ modulo: parte.trim().split(/\s+as\s+/)[0].trim(), nombres: [], nivel: 0, indentada: m[1].length > 0 });
  }
  return res;
}

/** Rutas candidatas (módulo o paquete) de un nombre con puntos, relativas a backend/. */
const candidatas = (dotted) => {
  const ruta = dotted.split(".").join("/");
  return [`${ruta}.py`, `${ruta}/__init__.py`];
};

/**
 * Archivos de `app` que un archivo necesita según sus importaciones (absolutas `from app...` y relativas), relativos a backend/. `existe(ruta)` dice si
 * el archivo está en el backend: `from paquete import nombre` pide `paquete/nombre.py` solo si existe (si no, `nombre` es un símbolo del módulo).
 * Devuelve `{ requeridos, sinResolver }`; `sinResolver` son importaciones de `app` que no corresponden a ningún archivo.
 */
function dependenciasDe(archivo, texto, existe) {
  const requeridos = new Set();
  const sinResolver = [];
  const carpeta = dirname(archivo).split("/");
  for (const imp of importacionesDe(texto)) {
    let base;
    if (imp.nivel > 0) {
      const partes = carpeta.slice(0, carpeta.length - (imp.nivel - 1));
      base = [...partes, ...(imp.modulo ? imp.modulo.split(".") : [])].join(".");
    } else if (imp.modulo.split(".")[0] === "app") base = imp.modulo;
    else continue;
    const modulo = candidatas(base).find(existe);
    if (!modulo) { sinResolver.push(`${archivo}: ${imp.modulo || "."}`); continue; }
    requeridos.add(modulo);
    for (const n of imp.nombres) {
      const sub = candidatas(`${base}.${n}`).find(existe);
      if (sub) requeridos.add(sub);
    }
  }
  return { requeridos: [...requeridos], sinResolver };
}

/** Raíces de las importaciones de primer nivel (sin sangría) de un archivo que no están permitidas; las diferidas dentro de funciones no cuentan. */
function raicesNoPermitidas(texto) {
  const malas = new Set();
  for (const imp of importacionesDe(texto)) {
    if (imp.indentada || imp.nivel > 0) continue;
    const raiz = imp.modulo.split(".")[0];
    if (!RAICES_PERMITIDAS.has(raiz)) malas.add(raiz);
  }
  return [...malas].sort();
}

/** Manifiesto: lista ordenada de archivos y un hash de sus nombres y contenidos (versión de las fuentes: sirve para invalidar la caché del navegador). */
function manifiesto(leer) {
  const h = createHash("sha256");
  const archivos = [...ARCHIVOS].sort();
  for (const a of archivos) h.update(a).update("\0").update(leer(a)).update("\0");
  return { hash: h.digest("hex").slice(0, 16), archivos };
}

/** Copia las fuentes de `backend/` a `destino` (se vacía antes) y escribe `manifest.json`. */
function copiar(raizBackend, destino) {
  for (const a of ARCHIVOS) if (!existsSync(join(raizBackend, a))) throw new Error(`Falta el archivo del núcleo de Quantum: ${a}`);
  const m = manifiesto((a) => readFileSync(join(raizBackend, a)));
  rmSync(destino, { recursive: true, force: true });
  for (const a of m.archivos) {
    mkdirSync(dirname(join(destino, a)), { recursive: true });
    cpSync(join(raizBackend, a), join(destino, a));
  }
  writeFileSync(join(destino, "manifest.json"), JSON.stringify(m, null, 1));
  return m;
}

module.exports = { ARCHIVOS, PROHIBIDOS, RAICES_PERMITIDAS, importacionesDe, dependenciasDe, raicesNoPermitidas, manifiesto, copiar };
