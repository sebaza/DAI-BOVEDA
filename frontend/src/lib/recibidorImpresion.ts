// Light version of a chart option for printing: dark-theme text, axis and grid colours become dark; series colours stay.
// Pure: it returns a new object and never touches the caller's option.

export type RolColor = "texto" | "eje" | "serie";

type Obj = Record<string, unknown>;

const SUPERFICIES = new Set(["#1a1d21", "#20242a"]);
const CLAROS_TEXTO: Record<string, string> = {
  "#a3a9b1": "#333333",
  "#8e949d": "#555555",
  "#9dbad6": "#1f4e79",
  "#e2b49a": "#8a3f12",
};
const CLAVES_TEXTO = new Set(["textStyle", "subtextStyle", "label", "endLabel", "upperLabel", "edgeLabel", "axisLabel", "nameTextStyle", "axisName", "rich", "detail"]);
const CLAVES_EJE = new Set(["axisLine", "splitLine", "axisTick", "axisPointer"]);

export function colorImpresion(color: string, rol: RolColor): string {
  const c = color.toLowerCase().replace(/\s+/g, "");
  const velo = /^rgba\((23\d|24\d|25[0-5]),(23\d|24\d|25[0-5]),(23\d|24\d|25[0-5]),([\d.]+)\)$/.exec(c);
  if (velo) return `rgba(0,0,0,${velo[4]})`;
  if (SUPERFICIES.has(c)) return rol === "texto" ? color : "#ffffff"; // as text it sits on a coloured mark
  if (c === "#e6e8eb") return "#111111";
  if (c === "#343a42") return "#bbbbbb";
  if (rol === "texto") return CLAROS_TEXTO[c] ?? color;
  if (rol === "eje" && (c === "#a3a9b1" || c === "#8e949d")) return "#555555";
  return color;
}

const esPlano = (v: unknown): v is Obj => {
  if (typeof v !== "object" || v === null) return false;
  const proto = Object.getPrototypeOf(v);
  return proto === Object.prototype || proto === null;
};

function copiar(valor: unknown, clave: string, rol: RolColor): unknown {
  if (typeof valor === "string") return /color/i.test(clave) ? colorImpresion(valor, rol) : valor;
  if (Array.isArray(valor)) return valor.map((v) => copiar(v, clave, rol));
  if (!esPlano(valor)) return valor; // functions, gradients and other instances are kept as they are
  return Object.fromEntries(
    Object.entries(valor).map(([k, v]) => {
      let siguiente = rol;
      if (CLAVES_TEXTO.has(k)) siguiente = "texto";
      else if (CLAVES_EJE.has(k)) siguiente = "eje";
      else if (k === "backgroundColor" || k === "borderColor") siguiente = "serie";
      return [k, copiar(v, k, siguiente)];
    }),
  );
}

/** Sets a nested value only where the option does not define one (the screen theme would fill it with a light colour). */
function porDefecto(destino: unknown, ruta: string, valor: string): void {
  const partes = ruta.split(".");
  const ultima = partes.pop() as string;
  let nodo = destino;
  for (const p of partes) {
    if (!esPlano(nodo)) return;
    nodo = nodo[p] ??= {};
  }
  if (esPlano(nodo)) nodo[ultima] ??= valor;
}

const cada = (v: unknown, f: (x: unknown) => void) => {
  if (v !== undefined) (Array.isArray(v) ? v : [v]).forEach(f);
};

export function opcionImpresion(opcion: Obj): Obj {
  const r = copiar(opcion, "", "serie") as Obj;
  r.animation = false;
  porDefecto(r, "textStyle.color", "#333333");
  cada(r.title, (t) => {
    porDefecto(t, "textStyle.color", "#111111");
    porDefecto(t, "subtextStyle.color", "#333333");
  });
  cada(r.legend, (l) => porDefecto(l, "textStyle.color", "#333333"));
  cada(r.visualMap, (v) => porDefecto(v, "textStyle.color", "#333333"));
  cada(r.radar, (v) => porDefecto(v, "axisName.color", "#333333"));
  for (const eje of ["xAxis", "yAxis", "radiusAxis", "angleAxis", "singleAxis"]) {
    cada(r[eje], (a) => {
      porDefecto(a, "axisLabel.color", "#333333");
      porDefecto(a, "nameTextStyle.color", "#333333");
      porDefecto(a, "axisLine.lineStyle.color", "#888888");
      porDefecto(a, "splitLine.lineStyle.color", "#dddddd");
    });
  }
  cada(r.series, (s) => {
    if (esPlano(s) && s.type === "pie") porDefecto(s, "itemStyle.borderColor", "#ffffff");
  });
  return r;
}
