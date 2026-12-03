// Pruebas del movimiento: lógica pura de movimiento.ts y guarda estática de que solo el hook importa animejs.
import assert from "node:assert/strict";
import { existsSync, readdirSync, readFileSync, statSync } from "node:fs";
import { dirname, join, relative } from "node:path";
import { describe, it } from "node:test";

import {
  DURACION, DISTANCIA_MAX_PX, MAX_REACOMODAR, anchoBarra, cambioDeResultado, debeAnimar, debeInterpolarBarra, deltasFlip, duracionPara, listaCambio, puedeReacomodar, retardoEscalonado,
} from "../movimiento";

/** Finds the frontend root by walking up from this file (works from src/ and from the compiled .pruebas-out/). */
const raizFrontend = (() => {
  let dir = __dirname;
  while (!existsSync(join(dir, "src", "app", "globals.css"))) {
    const padre = dirname(dir);
    assert.notEqual(padre, dir, "frontend root not found");
    dir = padre;
  }
  return dir;
})();

/** Every .ts/.tsx under src, except the test folders. */
const fuentes = (dir: string): string[] => {
  const salida: string[] = [];
  for (const nombre of readdirSync(dir)) {
    const ruta = join(dir, nombre);
    if (statSync(ruta).isDirectory()) {
      if (nombre !== "__pruebas__") salida.push(...fuentes(ruta));
    } else if (/\.(ts|tsx)$/.test(ruta)) salida.push(ruta);
  }
  return salida;
};

describe("movimiento: duraciones y movimiento reducido", () => {
  it("mantiene las duraciones entre 150 y 300 ms y distancias de hasta 8 px", () => {
    for (const ms of [DURACION.CORTO, DURACION.MEDIO]) assert.ok(ms >= 150 && ms <= 300, `${ms}`);
    assert.ok(DURACION.CORTO <= DURACION.MEDIO);
    assert.ok(DISTANCIA_MAX_PX <= 8);
  });

  it("no anima con movimiento reducido y la duración colapsa a 0", () => {
    assert.equal(debeAnimar(true), false);
    assert.equal(debeAnimar(false), true);
    assert.equal(duracionPara(true, DURACION.MEDIO), 0);
    assert.equal(duracionPara(false, DURACION.MEDIO), DURACION.MEDIO);
  });
});

describe("movimiento: reacomodo (FLIP)", () => {
  it("devuelve el desplazamiento de lo que se movió y omite lo quieto, lo nuevo y lo que ya no está", () => {
    const antes = new Map([["a", { x: 0, y: 0 }], ["b", { x: 100, y: 0 }], ["c", { x: 0, y: 40 }], ["fuera", { x: 5, y: 5 }]]);
    const despues = new Map([["a", { x: 0, y: 0 }], ["b", { x: 60, y: 20 }], ["c", { x: 0.4, y: 40.3 }], ["nueva", { x: 9, y: 9 }]]);
    const d = deltasFlip(antes, despues);
    assert.deepEqual([...d.keys()], ["b"]);
    assert.deepEqual(d.get("b"), { x: 40, y: -20 });
  });

  it("solo reacomoda listas con elementos y de tamaño acotado", () => {
    assert.equal(puedeReacomodar(0), false);
    assert.equal(puedeReacomodar(1), true);
    assert.equal(puedeReacomodar(MAX_REACOMODAR), true);
    assert.equal(puedeReacomodar(MAX_REACOMODAR + 1), false);
  });
});

describe("movimiento: lista cambiada y escalonado", () => {
  it("no cuenta la primera lista ni la misma lista; sí un cambio de contenido u orden", () => {
    assert.equal(listaCambio(null, ["a"]), false);
    assert.equal(listaCambio(undefined, ["a"]), false);
    assert.equal(listaCambio(["a", "b"], ["a", "b"]), false);
    assert.equal(listaCambio(["a", "b"], ["a"]), true);
    assert.equal(listaCambio(["a", "b"], ["b", "a"]), true);
    assert.equal(listaCambio(["a"], []), false);
  });

  it("el retardo crece de a poco y se acota, para que la entrada no se alargue", () => {
    assert.equal(retardoEscalonado(0), 0);
    assert.ok(retardoEscalonado(1) > 0);
    assert.equal(retardoEscalonado(50), retardoEscalonado(6));
    assert.ok(retardoEscalonado(50) + DURACION.MEDIO <= 450);
  });
});

describe("movimiento: barras", () => {
  it("interpola solo si había un valor previo y el cambio se nota", () => {
    assert.equal(debeInterpolarBarra(null, 50), false);
    assert.equal(debeInterpolarBarra(undefined, 50), false);
    assert.equal(debeInterpolarBarra(50, null), false);
    assert.equal(debeInterpolarBarra(50, 50), false);
    assert.equal(debeInterpolarBarra(50, 50.01), false);
    assert.equal(debeInterpolarBarra(50, 51), true);
    assert.equal(debeInterpolarBarra(Number.NaN, 51), false);
  });
});

describe("movimiento: resultado nuevo", () => {
  it("no dispara en el primer resultado ni mientras el objeto es el mismo", () => {
    const r = { a: 1 };
    assert.equal(cambioDeResultado(null, r), false);
    assert.equal(cambioDeResultado(undefined, r), false);
    assert.equal(cambioDeResultado(r, r), false);
  });

  it("dispara solo cuando llega un resultado distinto del anterior", () => {
    assert.equal(cambioDeResultado({ a: 1 }, { a: 1 }), true);
    assert.equal(cambioDeResultado({ a: 1 }, null), false);
  });
});

describe("movimiento: barra", () => {
  it("limita el ancho al rango 0-100 y trata lo no finito como 0", () => {
    assert.equal(anchoBarra(-5), 0);
    assert.equal(anchoBarra(42.5), 42.5);
    assert.equal(anchoBarra(180), 100);
    assert.equal(anchoBarra(Number.NaN), 0);
  });
});

describe("movimiento: guarda estática", () => {
  it("solo el hook importa animejs; los componentes pasan por él", () => {
    const paquete = ["anime", "js"].join("");
    const patron = new RegExp(`from\\s+["']${paquete}["']|require\\(\\s*["']${paquete}["']`);
    const src = join(raizFrontend, "src");
    const importan = fuentes(src).filter((f) => patron.test(readFileSync(f, "utf8"))).map((f) => relative(src, f).split("\\").join("/"));
    assert.deepEqual(importan, ["lib/useMovimiento.ts"]);
  });

  it("el hook respeta prefers-reduced-motion", () => {
    const hook = readFileSync(join(raizFrontend, "src", "lib", "useMovimiento.ts"), "utf8");
    assert.ok(hook.includes("(prefers-reduced-motion: reduce)"));
    assert.ok(hook.includes(".revert()"));
  });
});
