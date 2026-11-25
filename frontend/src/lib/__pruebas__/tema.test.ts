// Pruebas del tema oscuro sobrio: tokens de globals.css, contraste, ornamentos eliminados y exportaciones de paleta.ts.
import assert from "node:assert/strict";
import { existsSync, readdirSync, readFileSync, statSync } from "node:fs";
import { dirname, join } from "node:path";
import { describe, it } from "node:test";

import { FONDO, LINEA, PALETA, SUPERFICIE } from "../paleta";
import { TRAMOS_TIEMPO } from "../paletaHistorico";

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

const css = readFileSync(join(raizFrontend, "src", "app", "globals.css"), "utf8");

/** Every .tsx under the given directories (relative to the frontend root). */
const archivosTsx = (...dirs: string[]): string[] => {
  const salida: string[] = [];
  const recorrer = (dir: string): void => {
    for (const nombre of readdirSync(dir)) {
      const ruta = join(dir, nombre);
      if (statSync(ruta).isDirectory()) recorrer(ruta);
      else if (ruta.endsWith(".tsx")) salida.push(ruta);
    }
  };
  for (const d of dirs) recorrer(join(raizFrontend, d));
  return salida;
};

/** Body of the `@media <consulta> { ... }` blocks (balanced braces), concatenated. */
const bloquesMedia = (consulta: string): string[] => {
  const cuerpos: string[] = [];
  let desde = 0;
  for (;;) {
    const inicio = css.indexOf(`@media ${consulta}`, desde);
    if (inicio < 0) break;
    const abre = css.indexOf("{", inicio);
    let nivel = 0;
    let i = abre;
    for (; i < css.length; i++) {
      if (css[i] === "{") nivel++;
      if (css[i] === "}" && --nivel === 0) break;
    }
    cuerpos.push(css.slice(abre + 1, i));
    desde = i;
  }
  assert.ok(cuerpos.length > 0, `missing @media ${consulta}`);
  return cuerpos;
};

/** Body of the first rule whose selector is exactly `selector` (no nested braces). */
const bloque = (selector: string): string => {
  const inicio = css.indexOf(`${selector} {`);
  assert.ok(inicio >= 0, `missing rule ${selector}`);
  return css.slice(css.indexOf("{", inicio) + 1, css.indexOf("}", inicio));
};

const raiz = bloque(":root");

/** Resolves `--name` in :root following var(--other) aliases. */
const token = (nombre: string, vistos: string[] = []): string => {
  assert.ok(!vistos.includes(nombre), `circular token ${nombre}`);
  const m = raiz.match(new RegExp(String.raw`(?:^|[\s;{])${nombre}:\s*([^;]+);`));
  assert.ok(m, `missing token ${nombre}`);
  const valor = m[1].trim();
  const ref = valor.match(/^var\((--[\w-]+)\)$/);
  return (ref ? token(ref[1], [...vistos, nombre]) : valor).toLowerCase();
};

const luminancia = (hex: string): number => {
  const [r, g, b] = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255).map((c) => (c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4));
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
};
const contraste = (a: string, b: string): number => {
  const [x, y] = [luminancia(a), luminancia(b)].sort((p, q) => q - p);
  return (x + 0.05) / (y + 0.05);
};

describe("tema oscuro sobrio", () => {
  it("resuelve los tokens de la paleta", () => {
    assert.equal(token("--portal-bg"), "#1a1d21");
    assert.equal(token("--portal-panel-strong"), "#20242a");
    assert.equal(token("--portal-fg"), "#e6e8eb");
    assert.equal(token("--portal-muted"), "#a3a9b1");
    assert.equal(token("--accent"), "#759cc0");
  });

  it("cumple el contraste sobre la superficie", () => {
    const sup = token("--portal-panel-strong");
    assert.ok(contraste(token("--portal-fg"), sup) >= 7);
    assert.ok(contraste(token("--portal-muted"), sup) >= 4.5);
  });

  it("la rampa de tiempo tiene 3:1 sobre la superficie y se oscurece paso a paso", () => {
    TRAMOS_TIEMPO.forEach((c, i) => {
      assert.ok(contraste(c, SUPERFICIE.toLowerCase()) >= 3, `step ${i} ${c}`);
      if (i > 0) assert.ok(luminancia(c) < luminancia(TRAMOS_TIEMPO[i - 1]), `step ${i} not darker`);
    });
  });

  it("el texto tenue cumple 4.5:1 sobre la superficie y sobre la superficie con 3 % de blanco", () => {
    const sup = token("--portal-panel-strong");
    const mezcla = (h: string): string =>
      "#" + [1, 3, 5].map((i) => Math.round(parseInt(h.slice(i, i + 2), 16) * 0.97 + 255 * 0.03).toString(16).padStart(2, "0")).join("");
    for (const subtle of [token("--portal-subtle"), PALETA.subtle.toLowerCase()]) {
      assert.ok(contraste(subtle, sup) >= 4.5, `subtle on surface ${contraste(subtle, sup)}`);
      assert.ok(contraste(subtle, mezcla(sup)) >= 4.5, `subtle on tinted ${contraste(subtle, mezcla(sup))}`);
    }
  });

  it("no usa tipografías ni efectos descartados", () => {
    for (const prohibido of ["Manrope", "Space Grotesk", "backdrop-blur"]) assert.ok(!css.includes(prohibido), prohibido);
    assert.ok(!css.includes("radial-gradient"), "radial-gradient anywhere in globals.css");
    // Decorative linear gradients are out. Only the print block and mask-image edge fades (functional) may use them.
    let sinImpresion = css;
    for (const b of bloquesMedia("print")) sinImpresion = sinImpresion.replace(b, "");
    const sinMascaras = sinImpresion.split("\n").filter((l) => !/mask-image/.test(l)).join("\n");
    assert.ok(!sinMascaras.includes("linear-gradient"), "linear-gradient outside @media print / mask-image");
    assert.equal(token("--portal-glow"), "none");
    assert.equal(token("--portal-bg-gradient"), "#1a1d21");
  });

  it("carga Public Sans", () => {
    assert.ok(css.includes("Public+Sans"));
  });

  it("exporta FONDO y SUPERFICIE iguales a los tokens", () => {
    assert.equal(FONDO.toLowerCase(), token("--portal-bg"));
    assert.equal(SUPERFICIE.toLowerCase(), token("--portal-panel-strong"));
    assert.equal(PALETA.fg.toLowerCase(), token("--portal-fg"));
    assert.equal(PALETA.muted.toLowerCase(), token("--portal-muted"));
  });

  it("elimina los adornos de bóveda", () => {
    const adornos = ["boveda-remache", "boveda-esquina", "boveda-faja", "boveda-kicker", "boveda-laton"];
    for (const a of adornos) assert.ok(!css.includes(a), `globals.css defines ${a}`);
    for (const archivo of archivosTsx("src/components", "src/app")) {
      const fuente = readFileSync(archivo, "utf8");
      for (const a of adornos) assert.ok(!fuente.includes(a), `${archivo} references ${a}`);
    }
  });

  it("deja una sola receta de tarjeta sin sombra ni movimiento", () => {
    assert.match(css, /\.boveda-madera,\s*\.boveda-placa-card \{/, "madera and placa share one recipe");
    for (const sel of [".boveda-placa-card"]) {
      const b = bloque(sel);
      assert.ok(!b.includes("shadow"), `${sel} shadow`);
      assert.ok(b.includes("border: 1px solid var(--portal-line)"), `${sel} border`);
      assert.ok(b.includes("border-radius: 6px"), `${sel} radius`);
    }
    assert.ok(!css.includes("translateY(-2px)"), "hover lift");
    const banda = bloque(".boveda-banda");
    assert.ok(!banda.includes("shadow") && !banda.includes("gradient"), "header ornament");
    assert.ok(banda.includes("background: var(--portal-bg)") && banda.includes("border-bottom: 1px solid var(--portal-line)"));
  });

  it("usa cifras tabulares en tablas y cifras", () => {
    assert.match(css, /table[^{}]*\{[^}]*font-variant-numeric:\s*tabular-nums/);
  });

  it("respeta prefers-reduced-motion en cada transición y animación", () => {
    const reducido = bloquesMedia("(prefers-reduced-motion: reduce)").join("\n");
    assert.match(reducido, /animation:\s*none/);
    assert.match(reducido, /transition:\s*none/);
    let normal = css;
    for (const b of bloquesMedia("(prefers-reduced-motion: reduce)")) normal = normal.replace(b, "");
    normal = normal.replace(/\/\*[\s\S]*?\*\//g, "");
    // Every selector that declares an animation or transition outside the reduced-motion block must be named inside it.
    const reglas = [...normal.matchAll(/([^{}]+)\{([^{}]*)\}/g)];
    for (const [, selectores, cuerpo] of reglas) {
      if (!/(^|[\s;])(animation|transition)\s*:/.test(cuerpo) && !/@apply[^;]*\btransition\b/.test(cuerpo)) continue;
      for (const sel of selectores.split(",").map((x) => x.trim().replace(/:hover$/, "")).filter(Boolean)) {
        if (sel.startsWith("@") || sel.startsWith("from") || sel.startsWith("to")) continue;
        assert.ok(reducido.includes(sel), `${sel} animates but is not disabled under reduced motion`);
      }
    }
  });

  it("el botón primario tiene contraste de texto suficiente", () => {
    const b = bloque(".boveda-cta");
    assert.ok(b.includes("background: var(--accent)"));
    const etiqueta = b.match(/color:\s*(#[0-9a-f]{6}|var\(--portal-bg\))/i);
    assert.ok(etiqueta, "primary label colour");
    const tinta = etiqueta[1].startsWith("var") ? token("--portal-bg") : etiqueta[1].toLowerCase();
    assert.ok(contraste(tinta, token("--accent")) >= 4.5, `label on accent ${contraste(tinta, token("--accent"))}`);
  });

  it("usa solo selectores tabulares que existen", () => {
    assert.match(css, /\ntable \{[^}]*tabular-nums/);
    for (const muerto of [".tabular", ".cifra", "[data-cifra]"]) assert.ok(!css.includes(muerto), muerto);
  });

  it("la tarjeta enlazada cambia el borde en 150 ms y se detiene con movimiento reducido", () => {
    assert.match(css, /\.boveda-madera,\s*\.boveda-placa-card \{[^}]*transition: border-color 150ms ease/);
    const reducido = bloquesMedia("(prefers-reduced-motion: reduce)").join("\n");
    assert.ok(reducido.includes(".boveda-placa-card"));
    assert.match(reducido, /\*,\s*\*::before,\s*\*::after\s*\{[^}]*transition-duration:\s*0\.01ms !important[^}]*animation-duration:\s*0\.01ms !important[^}]*animation-iteration-count:\s*1 !important[^}]*scroll-behavior:\s*auto !important/);
  });

  it("no deja etiquetas en mayusculas ni literales de superficie fuera de paleta.ts", () => {
    const fuentes: string[] = [];
    const recorrer = (dir: string): void => {
      for (const n of readdirSync(dir)) {
        const r = join(dir, n);
        if (statSync(r).isDirectory()) {
          if (n !== "__pruebas__") recorrer(r);
        } else if (/\.tsx?$/.test(r)) fuentes.push(r);
      }
    };
    for (const d of ["src/components", "src/app", "src/lib"]) recorrer(join(raizFrontend, d));
    assert.ok(fuentes.length > 20);
    for (const f of fuentes) {
      const t = readFileSync(f, "utf8");
      assert.ok(!/\buppercase\b|tracking-\[|tracking-wide|tracking-widest|tracking-wider/.test(t), `${f} uppercase/tracking`);
      if (!f.endsWith("paleta.ts")) assert.ok(!/#121314|#232528/i.test(t), `${f} hardcoded surface`);
    }
  });

  it("no deja tamanos de texto bajo 13 px en clases ni en graficos", () => {
    const fuentes: string[] = [];
    const recorrer = (dir: string): void => {
      for (const n of readdirSync(dir)) {
        const r = join(dir, n);
        if (statSync(r).isDirectory()) {
          if (n !== "__pruebas__") recorrer(r);
        } else if (/\.tsx?$/.test(r)) fuentes.push(r);
      }
    };
    for (const d of ["src/components", "src/app", "src/lib"]) recorrer(join(raizFrontend, d));
    for (const f of fuentes) {
      const t = readFileSync(f, "utf8");
      if (!f.includes(join("src", "lib"))) assert.ok(!/text-\[(\d|1[0-2])px\]/.test(t), `${f} small text class`);
      assert.ok(!/fontSize: ?(\d|1[0-2])\b/.test(t), `${f} small chart fontSize`);
    }
  });

  it("el tema de ECharts usa Public Sans a 13 px y la linea del tema", () => {
    const ec = readFileSync(join(raizFrontend, "src", "components", "EChartsChart.tsx"), "utf8");
    assert.match(ec, /textStyle: \{ fontFamily: "Public Sans, system-ui, sans-serif", fontSize: 13, color: PALETA\.muted \}/);
    assert.match(ec, /textStyle: \{ color: PALETA\.fg, fontSize: 13 \}/);
    assert.ok(!ec.includes("201,162,94"), "brass tooltip border");
    assert.match(ec, /borderColor: LINEA/);
    assert.equal(LINEA.toLowerCase(), token("--portal-line"));
  });

  it("los graficos no usan tamanos por rama ni constantes bajo 13 px ni interlineados bajo 16", () => {
    const fuentes: string[] = [];
    const recorrer = (dir: string): void => {
      for (const n of readdirSync(dir)) {
        const r = join(dir, n);
        if (statSync(r).isDirectory()) {
          if (n !== "__pruebas__") recorrer(r);
        } else if (/\.tsx?$/.test(r)) fuentes.push(r);
      }
    };
    for (const d of ["src/components", "src/lib"]) recorrer(join(raizFrontend, d));
    for (const f of fuentes) {
      const t = readFileSync(f, "utf8");
      assert.ok(!/fontSize: [^,}]*\b(\d|1[0-2])\b/.test(t), `${f} branch fontSize below 13`);
      assert.ok(!/\bconst (FUENTE|fuente) = [^;]*\b(\d|1[0-2])\b/.test(t), `${f} font constant below 13`);
      for (const m of t.matchAll(/lineHeight: ?(\d+)\b/g)) assert.ok(Number(m[1]) >= 16, `${f} lineHeight ${m[1]} below 16`);
    }
  });
});
