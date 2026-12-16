// Vista «Campus» de DAI Quantum (D143): la escena three.js de una sede, sin React. Este módulo (y three) solo se descarga cuando la sección entra en pantalla.
// Los edificios nunca cambian de tamaño: la cifra la lleva una columna sobre el edificio de cada unidad, con un anillo a la altura de la base.
// Una unidad puede llevar una columna o dos juntas (ingreso y costo), cada una con su anillo.
// Dibuja solo cuando algo cambia (cámara, datos, tamaño o animación); no hay un bucle permanente.
import {
  AmbientLight, Box3, Color, CylinderGeometry, DirectionalLight, DoubleSide, Fog, Group, HemisphereLight, Mesh, MeshBasicMaterial, MeshLambertMaterial, type Object3D,
  ExtrudeGeometry, PCFShadowMap, PerspectiveCamera, Raycaster, RingGeometry, Scene, Shape, TorusGeometry, Vector2, Vector3, WebGLRenderer,
} from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import { MeshoptDecoder } from "three/examples/jsm/libs/meshopt_decoder.module.js";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";

import { repartir, type FilaReparto } from "./campusReparto";

export interface MarcaEscena {
  clave: string; nombre: string; texto: string;
  /** La cifra sola, para las tarjetas de una línea por unidad. */
  textoCorto: string;
  /** Cuánto cambia frente a la base, con su color; `corto` va en las tarjetas de una línea por unidad. `null` si no cambia o si ya va en `texto`. */
  cambio?: { texto: string; corto: string; color: string } | null;
  ancla: string; edificios: readonly string[];
  /** Una o dos; con dos, la primera queda a la izquierda en la vista inicial. */
  columnas: readonly { alto: number; altoBase: number; color: string; corte?: { alto: number; color: string } }[];
  /** Color de los edificios de la unidad. */
  tinte: string;
}
export interface OpcionesEscena {
  url: string;
  /** Hacia dónde está la cámara desde el centro de la sede (x este, y arriba, z sur). */
  desde: readonly [number, number, number];
  alSeleccionar: (clave: string | null) => void;
  alPasar: (clave: string | null) => void;
  /** Se perdió el contexto de WebGL: la página muestra el aviso y deja la tabla. */
  alFallar: () => void;
  /** Distancia que pide el encuadre propio de esta sede, para que dos mapas juntos acuerden una sola. */
  alEncuadrar?: (distancia: number) => void;
}
export interface EscenaCampus {
  lista: Promise<void>;
  actualizar: (marcas: readonly MarcaEscena[], seleccion: string | null) => void;
  acercar: (factor: number) => void;
  restablecer: () => void;
  /** La cámara encuadra desde esta distancia o más: con la misma distancia y el mismo alto de cuadro, una altura se ve igual en los dos mapas. */
  alejarHasta: (distancia: number) => void;
  destruir: () => void;
}
/** El navegador no puede crear un contexto WebGL. */
export class ErrorSinWebgl extends Error {}

const FONDO = 0x1a1d21;
const DURACION_MS = 500;
const RADIO = 8;
const ALTO_MINIMO = 0.6;
const MEDIO_PAR = RADIO + 2;                  // distancia de cada columna al centro cuando van dos: los anillos no se tocan
const SUELO_PAR = 1.8;                        // el aro de selección rodea a las dos
const SEPARACION = 2.5;                       // aire entre el techo y la columna
const MARGEN_COLUMNA = 3;                     // aire a cada lado de una unidad, para que dos vecinas no se toquen
const ALTO_BANDEJA = 1.4;
const medioDe = (columnas: number): number => (columnas > 1 ? MEDIO_PAR + RADIO : RADIO) + MARGEN_COLUMNA;
const FONDO_FILA = RADIO + MARGEN_COLUMNA;
const MUCHAS_TARJETAS = 9;                    // desde aquí, una línea por unidad y más cielo en el cuadro para ponerlas
const COLOR_CAPA: Record<string, number> = { terreno: 0x23282e, placa: 0x2d333b, limite: 0x759cc0, contexto: 0x2b3138, vias: 0x434b55, mar: 0x1d2f40, vegetacion: 0x3d5548 };
const GRIS_EDIFICIO = 0x78808a;
const GRIS_DETALLE = 0x565d66;
const DETALLE_UNIDAD = 0x39414b;

/** `corte`: altura donde termina el cuerpo y empieza el tramo de otro color; sin tramo, igual a `alto`. */
interface EstadoColumna { alto: number; base: number; corte: number; color: Color }
interface Columna extends EstadoColumna {
  grupo: Group; cuerpo: Mesh<CylinderGeometry, MeshLambertMaterial>; tramo: Mesh<CylinderGeometry, MeshLambertMaterial>; hueco: Mesh<CylinderGeometry, MeshBasicMaterial>; anillo: Mesh<TorusGeometry, MeshBasicMaterial>;
  de: EstadoColumna; a: EstadoColumna;
}
interface Unidad {
  grupo: Group; columnas: Columna[];
  suelo: Mesh<RingGeometry, MeshBasicMaterial>; muros: MeshLambertMaterial;
  tinte: Color; deTinte: Color; aTinte: Color;
}

interface Tarjeta { caja: HTMLDivElement; guia: HTMLDivElement; lineas: { clave: string; linea: HTMLDivElement; nombre: HTMLSpanElement; cifra: HTMLSpanElement; cambio: HTMLElement; enLinea: boolean }[] }

// El modelo se guarda mientras dure la página: cambiar de sede y volver no lo descarga otra vez.
const descargas = new Map<string, Promise<ArrayBuffer>>();
function descargar(url: string): Promise<ArrayBuffer> {
  let p = descargas.get(url);
  if (!p) {
    p = fetch(url).then((r) => { if (!r.ok) throw new Error(`campus ${r.status}`); return r.arrayBuffer(); });
    p.catch(() => descargas.delete(url));
    descargas.set(url, p);
  }
  return p;
}

export function crearEscena(host: HTMLElement, op: OpcionesEscena): EscenaCampus {
  let renderer: WebGLRenderer;
  try {
    renderer = new WebGLRenderer({ antialias: true, powerPreference: "low-power" });
  } catch {
    throw new ErrorSinWebgl();
  }
  renderer.setPixelRatio(Math.min(2, window.devicePixelRatio || 1));
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = PCFShadowMap;
  renderer.shadowMap.autoUpdate = false;
  const lienzo = renderer.domElement;
  lienzo.style.display = "block";
  const capa = document.createElement("div");
  capa.style.cssText = "position:absolute;inset:0;overflow:hidden;pointer-events:none";
  host.append(lienzo, capa);

  const escena = new Scene();
  escena.background = new Color(FONDO);
  escena.add(new AmbientLight(0xffffff, 0.55), new HemisphereLight(0xdfe9f5, 0x2a2f36, 1.1));
  const sol = new DirectionalLight(0xffffff, 2.1);
  sol.castShadow = true;
  escena.add(sol, sol.target);
  const camara = new PerspectiveCamera(36, 1, 1, 6000);
  const controles = new OrbitControls(camara, lienzo);
  controles.maxPolarAngle = Math.PI * 0.44;
  controles.minPolarAngle = Math.PI * 0.08;
  controles.enablePan = true;
  controles.screenSpacePanning = false;
  // La rueda sigue desplazando la página hasta que la persona hace clic en el mapa; en táctil el gesto vertical también desplaza la página.
  controles.enableZoom = false;
  lienzo.style.touchAction = "pan-y";

  const unidades = new Map<string, Unidad>();
  const edificios = new Map<string, Mesh[]>();    // osm -> muros y techo
  const detalles = new Map<string, Mesh[]>();     // osm -> ventanas, aleros…
  const duenio = new Map<string, string>();       // osm -> clave de la unidad
  const matGris = new MeshLambertMaterial({ color: GRIS_EDIFICIO });
  const matDetalle = new MeshLambertMaterial({ color: GRIS_DETALLE });
  /** El edificio que comparten varias unidades: no es de ninguna, pero se distingue del resto. */
  const matCompartido = new MeshLambertMaterial({ color: 0xa9b6c4 });
  const matBandeja = new MeshLambertMaterial({ color: 0x9dbad6, transparent: true, opacity: 0.5 });
  const bandejas: Mesh<ExtrudeGeometry, MeshLambertMaterial>[] = [];
  const compartidos = new Set<string>();
  const tarjetas: Tarjeta[] = [];
  let firmaTarjetas = "";
  const matDetalleUnidad = new MeshLambertMaterial({ color: DETALLE_UNIDAD });
  const geoColumna = new CylinderGeometry(RADIO, RADIO, 1, 40).translate(0, 0.5, 0);
  const geoHueco = new CylinderGeometry(RADIO * 0.98, RADIO * 0.98, 1, 40, 1, true).translate(0, 0.5, 0);
  const geoAnillo = new TorusGeometry(RADIO + 1.1, 0.55, 8, 56).rotateX(Math.PI / 2);
  const geoSuelo = new RingGeometry(RADIO + 3.2, RADIO + 5, 56).rotateX(-Math.PI / 2);

  // Eje en que se reparten dos columnas: la horizontal de la vista inicial.
  const lado = new Vector3(op.desde[2], 0, -op.desde[0]).normalize();
  const centro = new Vector3();
  const centroInicial = new Vector3();
  let distanciaMinima = 0;
  const medidas = new Box3();
  const cajas: Box3[] = [];                   // la de cada edificio
  const contorno: Vector3[] = [];             // esquinas de los edificios: con las puntas de las columnas, lo que debe caber en el cuadro
  let modelo: Object3D | null = null;
  let vivo = true;
  let cargado = false;
  let marcas: readonly MarcaEscena[] = [];
  let seleccion: string | null = null;
  let resaltada: string | null = null;
  let cuadro = 0;
  let inicio = 0;
  let animando = false;
  let encuadradas = 0;          // con cuántas filas de columnas se encuadró: al cambiar de nivel o de facultad se vuelve a encuadrar
  let encuadrada = true;        // la persona aún no movió la cámara: un cambio de tamaño vuelve a encuadrar

  const consulta = window.matchMedia("(prefers-reduced-motion: reduce)");
  const pedir = () => { if (vivo && cuadro === 0) cuadro = requestAnimationFrame(dibujar); };

  function dibujar(ahora: number) {
    cuadro = 0;
    if (!vivo) return;
    if (animando) {
      const t = Math.min(1, (ahora - inicio) / DURACION_MS);
      const e = 1 - (1 - t) ** 3;
      for (const u of unidades.values()) {
        u.tinte.copy(u.deTinte).lerp(u.aTinte, e);
        u.muros.color.copy(u.tinte).lerp(new Color(GRIS_EDIFICIO), 0.35);
        for (const c of u.columnas) {
          c.alto = c.de.alto + (c.a.alto - c.de.alto) * e;
          c.base = c.de.base + (c.a.base - c.de.base) * e;
          c.corte = c.de.corte + (c.a.corte - c.de.corte) * e;
          c.color.copy(c.de.color).lerp(c.a.color, e);
          aplicar(c);
        }
      }
      renderer.shadowMap.needsUpdate = true;
      if (t >= 1) animando = false;
    }
    renderer.render(escena, camara);
    ubicarEtiquetas();
    if (animando) pedir();
  }

  function aplicar(c: Columna) {
    c.tramo.visible = c.alto - c.corte > 0.05;
    c.tramo.position.y = c.corte;
    c.tramo.scale.y = Math.max(0.01, c.alto - c.corte);
    c.cuerpo.visible = !c.tramo.visible || c.corte > 0.05;
    c.cuerpo.scale.y = Math.max(c.tramo.visible ? 0.01 : ALTO_MINIMO, c.corte);
    c.cuerpo.material.color.copy(c.color);
    c.anillo.position.y = Math.max(ALTO_MINIMO, c.base);
    // Lo que falta para llegar a la base se ve como un hueco translúcido; si la unidad creció, el anillo queda alrededor de la columna.
    c.hueco.visible = c.base - c.alto > 0.5;
    c.hueco.position.y = c.alto;
    c.hueco.scale.y = Math.max(0.01, c.base - c.alto);
  }

  // ---- Etiquetas: HTML sobre el lienzo, una tarjeta por edificio. Las unidades que lo comparten van en la misma tarjeta, en el orden de sus columnas. ----
  // Si una tarjeta choca con otra o tapa columnas ajenas, sube y una guía la une a la suya; si no cabe, se oculta hasta que se elige o se señala una de sus columnas.
  function armarTarjetas(filas: readonly FilaReparto[]) {
    const porClave = new Map(marcas.map((m) => [m.clave, m] as const));
    const densa = filas.length > MUCHAS_TARJETAS;
    const firma = JSON.stringify([densa, filas.map((f) => f.miembros.map((m) => m.clave))]);
    if (firma !== firmaTarjetas) {
      firmaTarjetas = firma;
      for (const t of tarjetas.splice(0)) t.caja.remove();
      for (const f of filas) {
        const enLinea = densa || f.miembros.length > 1;
        const caja = document.createElement("div");
        caja.style.cssText = `position:absolute;left:0;top:0;padding:${enLinea ? "3px 4px" : "2px 8px"};border:1px solid #343a42;border-radius:6px;background:rgba(32,36,42,.92);color:#e6e8eb;line-height:1.3;white-space:nowrap`;
        const lineas = f.miembros.map(({ clave }) => {
          const linea = document.createElement("div");
          linea.style.cssText = enLinea ? "display:flex;justify-content:space-between;gap:10px;padding:1px 4px;border-radius:3px" : "text-align:center";
          const nombre = document.createElement("span");
          nombre.style.cssText = `${enLinea ? "" : "display:block;"}font-weight:600`;
          const cifra = document.createElement("span");
          cifra.style.cssText = `${enLinea ? "" : "display:block;"}font-variant-numeric:tabular-nums;color:#c3c8cf`;
          const cambio = document.createElement("span");
          cambio.style.cssText = `${enLinea ? "min-width:4.6em;text-align:right;" : "display:block;"}font-weight:600;font-variant-numeric:tabular-nums`;
          linea.append(nombre, cifra, cambio);
          caja.append(linea);
          return { clave, linea, nombre, cifra, cambio, enLinea };
        });
        const guia = document.createElement("div");
        guia.style.cssText = "position:absolute;top:100%;width:1px;background:rgba(163,169,177,.6)";
        caja.append(guia);
        capa.append(caja);
        tarjetas.push({ caja, guia, lineas });
      }
    }
    for (const t of tarjetas) for (const l of t.lineas) {
      const m = porClave.get(l.clave)!;
      l.nombre.textContent = m.nombre;
      l.cifra.textContent = l.enLinea ? m.textoCorto : m.texto;
      l.cambio.textContent = m.cambio ? (l.enLinea ? m.cambio.corto : m.cambio.texto) : "";
      l.cambio.style.color = m.cambio?.color ?? "";
    }
  }
  const punto = new Vector3();
  function ubicarEtiquetas() {
    const ancho = host.clientWidth;
    const alto = host.clientHeight;
    type Caja = { x0: number; x1: number; y0: number; y1: number };
    const puestas: Caja[] = [];
    const cuerpos = new Map<string, Caja & { x: number }>();
    for (const [clave, c] of unidades) {
      punto.copy(c.grupo.position);
      // Ancho en pantalla del grupo de columnas, a la distancia a la que está.
      const medio = (c.columnas.length > 1 ? MEDIO_PAR + RADIO : RADIO) * alto / (2 * punto.distanceTo(camara.position) * Math.tan((camara.fov * Math.PI) / 360));
      punto.project(camara);
      const pie = (-punto.y * 0.5 + 0.5) * alto;
      punto.copy(c.grupo.position);
      punto.y += Math.max(...c.columnas.map((x) => Math.max(x.alto, x.base))) + 3;
      punto.project(camara);
      if (punto.z >= 1) continue;
      const x = (punto.x * 0.5 + 0.5) * ancho;
      cuerpos.set(clave, { x, x0: x - medio, x1: x + medio, y0: (-punto.y * 0.5 + 0.5) * alto, y1: pie });
    }
    const orden = tarjetas.map((t) => {
      const suyos = t.lineas.flatMap((l) => cuerpos.get(l.clave) ?? []);
      const activa = t.lineas.some((l) => l.clave === seleccion || l.clave === resaltada);
      const primera = unidades.get(t.lineas[0].clave);
      return { t, suyos, activa, distancia: primera ? primera.grupo.position.distanceTo(camara.position) : Infinity };
    }).sort((a, b) => a.distancia - b.distancia);   // el orden no depende de la selección: elegir una unidad no mueve las tarjetas
    for (const { t, suyos, activa } of orden) {
      const x = suyos.reduce((a, p) => a + p.x, 0) / Math.max(1, suyos.length);
      const y = Math.min(...suyos.map((p) => p.y0));
      const visible = suyos.length > 0 && x > -0.025 * ancho && x < 1.025 * ancho && y < 1.025 * alto;
      t.caja.style.display = visible ? "" : "none";
      if (!visible) continue;
      t.caja.style.fontSize = ancho < 560 ? "11px" : "13px";   // en teléfono o a medio ancho caben sin encimarse
      for (const l of t.lineas) {
        l.cifra.style.display = ancho < 400 ? "none" : l.enLinea ? "" : "block";   // en teléfono solo el nombre: la cifra está en la lista, justo debajo
        l.cambio.style.display = ancho < 400 || l.cambio.textContent === "" ? "none" : l.enLinea ? "" : "block";
        l.linea.style.background = l.enLinea && t.lineas.length > 1 && (l.clave === seleccion || l.clave === resaltada) ? "rgba(157,186,214,.28)" : "";
      }
      const w = t.caja.offsetWidth;
      const h = t.caja.offsetHeight;
      const dentro = (centroX: number) => Math.min(ancho - w / 2 - 4, Math.max(w / 2 + 4, centroX));
      const subir = (cx: number, obstaculos: Caja[]) => {
        let borde = y - 6;
        for (let k = 0; k < 40; k++) {
          const choque = obstaculos.find((p) => cx - w / 2 < p.x1 + 4 && cx + w / 2 > p.x0 - 4 && borde - h < p.y1 + 3 && borde > p.y0 - 3);
          if (!choque) break;
          borde = choque.y0 - 4;
        }
        return borde;
      };
      // Centrada o corrida a un lado (la guía siempre cae dentro de la tarjeta): gana la que menos sube; con diferencias chicas, la centrada.
      const lateral = w / 2 - 8;
      const mejor = (obstaculos: Caja[]) => [0, lateral, -lateral].map((corre) => { const cx = dentro(x + corre); return { cx, abajo: subir(cx, obstaculos), nota: corre === 0 ? 8 : 0 }; })
        .reduce((a, b) => (b.abajo + b.nota > a.abajo + a.nota ? b : a));
      let sitio = mejor([...puestas, ...[...cuerpos.values()].filter((p) => !suyos.includes(p))]);
      if (sitio.abajo < h + 4) sitio = mejor(puestas);   // sin espacio arriba: mejor tapar una columna que otra tarjeta
      const cabe = sitio.abajo >= h + 4;
      if (!cabe && !activa) { t.caja.style.display = "none"; continue; }
      const cx = sitio.cx;
      const abajo = Math.max(h + 4, sitio.abajo);
      if (cabe) puestas.push({ x0: cx - w / 2, x1: cx + w / 2, y0: abajo - h, y1: abajo });
      t.caja.style.transform = `translate(${Math.round(cx - w / 2)}px, ${Math.round(abajo - h)}px)`;
      t.guia.style.height = `${Math.max(0, Math.round(y - abajo))}px`;
      t.guia.style.left = `${Math.round(Math.min(w - 4, Math.max(4, x - (cx - w / 2))))}px`;
      t.caja.style.borderColor = activa ? "#9dbad6" : "#343a42";
      t.caja.style.zIndex = activa ? "2" : "1";
    }
  }

  // ---- Cámara ----
  function encuadrar() {
    const dir = new Vector3(...op.desde).normalize();
    const prueba = new Vector3();
    const { sitios, filas } = ubicar();
    const [altoUtil, cielo] = filas.length > MUCHAS_TARJETAS ? [1.15, 0.3] : [1.45, 0.12];
    const puntas = marcas.flatMap((m) => {
      const sitio = sitios.get(m.clave);
      return sitio ? [sitio.clone().setY(sitio.y + Math.max(...m.columnas.map((c) => Math.max(c.alto, c.altoBase))))] : [];
    });
    /** Rectángulo que ocupan los edificios y sus columnas en el cuadro (-1 a 1), o `null` si algo queda detrás de la cámara. */
    const ocupa = (d: number) => {
      camara.position.copy(centro).addScaledVector(dir, d);
      camara.lookAt(centro);
      camara.updateMatrixWorld();
      const r = { x0: Infinity, x1: -Infinity, y0: Infinity, y1: -Infinity };
      for (const p of [...contorno, ...puntas]) {
        prueba.copy(p).project(camara);
        if (prueba.z >= 1) return null;
        r.x0 = Math.min(r.x0, prueba.x); r.x1 = Math.max(r.x1, prueba.x); r.y0 = Math.min(r.y0, prueba.y); r.y1 = Math.max(r.y1, prueba.y);
      }
      return r;
    };
    /** Corre el centro para que, a esa distancia, no sobre espacio de un solo lado. */
    const centrar = (d: number): boolean => {
      const r = ocupa(d);
      if (!r) return false;
      const alto = Math.tan((camara.fov * Math.PI) / 360) * d;
      const derecha = new Vector3().setFromMatrixColumn(camara.matrixWorld, 0);
      const arriba = new Vector3().setFromMatrixColumn(camara.matrixWorld, 1);
      // Arriba queda más aire que abajo: ahí van las etiquetas.
      centro.addScaledVector(derecha, ((r.x0 + r.x1) / 2) * alto * camara.aspect).addScaledVector(arriba, ((r.y0 + r.y1) / 2 + cielo) * alto);
      return true;
    };
    // Parte siempre del mismo centro: encuadrar dos veces da lo mismo y los dos mapas no se persiguen.
    centro.copy(centroInicial);
    let mayor = 4000;
    // Varias pasadas: la menor distancia en la que cabe la sede y, con ella, el centro.
    for (let pasada = 0; pasada < 6; pasada++) {
      let menor = 50;
      mayor = 4000;
      for (let i = 0; i < 24; i++) {
        const d = (menor + mayor) / 2;
        const r = ocupa(d);
        if (r && r.x1 - r.x0 < 1.84 && r.y1 - r.y0 < altoUtil) mayor = d; else menor = d;
      }
      if (!centrar(mayor)) break;
    }
    const propia = mayor;
    if (distanciaMinima > mayor) {
      mayor = distanciaMinima;
      for (let pasada = 0; pasada < 2; pasada++) centrar(mayor);
    }
    ocupa(mayor);
    controles.target.copy(centro);
    controles.minDistance = mayor * 0.2;
    controles.maxDistance = mayor * 1.5;
    escena.fog = new Fog(FONDO, mayor * 1.35, mayor * 2.9);
    controles.update();
    encuadrada = true;
    pedir();
    op.alEncuadrar?.(propia);
  }
  function acercar(factor: number) {
    const brazo = camara.position.clone().sub(controles.target);
    brazo.setLength(Math.min(controles.maxDistance, Math.max(controles.minDistance, brazo.length() * factor)));
    camara.position.copy(controles.target).add(brazo);
    encuadrada = false;
    controles.update();
    pedir();
  }
  function medir() {
    const w = host.clientWidth;
    const h = host.clientHeight;
    if (w === 0 || h === 0) return;
    renderer.setSize(w, h);
    camara.aspect = w / h;
    camara.updateProjectionMatrix();
    if (cargado && encuadrada) encuadrar();
    pedir();
  }
  const observador = new ResizeObserver(medir);
  observador.observe(host);
  controles.addEventListener("change", pedir);
  controles.addEventListener("start", () => { encuadrada = false; });

  // ---- Ratón ----
  const rayo = new Raycaster();
  const cursor = new Vector2();
  let pulsado: { x: number; y: number } | null = null;
  function unidadEn(ev: PointerEvent): string | null {
    const r = lienzo.getBoundingClientRect();
    cursor.set(((ev.clientX - r.left) / r.width) * 2 - 1, -((ev.clientY - r.top) / r.height) * 2 + 1);
    rayo.setFromCamera(cursor, camara);
    const objetos: Object3D[] = [...[...unidades.values()].flatMap((u) => u.columnas.flatMap((c) => [c.cuerpo, c.tramo].filter((x) => x.visible))), ...[...edificios.values()].flat()];
    const golpe = rayo.intersectObjects(objetos, false)[0]?.object;
    if (!golpe) return null;
    return (golpe.userData.clave as string | undefined) ?? duenio.get(golpe.userData.osm as string) ?? null;
  }
  const alMover = (ev: PointerEvent) => {
    if (ev.buttons !== 0 || !cargado) return;
    const clave = unidadEn(ev);
    if (clave === resaltada) return;
    resaltada = clave;
    lienzo.style.cursor = clave ? "pointer" : "grab";
    op.alPasar(clave);
    pedir();
  };
  const alSalir = () => { if (resaltada !== null) { resaltada = null; op.alPasar(null); pedir(); } };
  const alPulsar = (ev: PointerEvent) => { pulsado = { x: ev.clientX, y: ev.clientY }; controles.enableZoom = true; };
  const alSoltar = (ev: PointerEvent) => {
    const fue = pulsado;
    pulsado = null;
    if (!fue || !cargado || Math.hypot(ev.clientX - fue.x, ev.clientY - fue.y) > 5) return;   // fue un arrastre, no un clic
    op.alSeleccionar(unidadEn(ev));
  };
  const alPulsarFuera = (ev: PointerEvent) => { if (!host.contains(ev.target as Node)) controles.enableZoom = false; };
  const alPerder = (ev: Event) => { ev.preventDefault(); if (vivo) op.alFallar(); };
  lienzo.addEventListener("pointermove", alMover);
  lienzo.addEventListener("pointerleave", alSalir);
  lienzo.addEventListener("pointerdown", alPulsar);
  lienzo.addEventListener("pointerup", alSoltar);
  lienzo.addEventListener("webglcontextlost", alPerder);
  document.addEventListener("pointerdown", alPulsarFuera);
  lienzo.style.cursor = "grab";

  // ---- Columnas ----
  const cajaDe = (osm: string): Box3 | null => {
    const mallas = edificios.get(osm);
    if (!mallas) return null;
    const caja = new Box3();
    for (const m of mallas) caja.expandByObject(m);
    return caja;
  };
  /** Dónde se apoya cada unidad: en fila si comparten edificio, separadas si sus edificios están muy juntos y siempre por encima de los techos que quedan debajo. */
  function ubicar(): { sitios: Map<string, Vector3>; filas: { fila: FilaReparto; y: number }[] } {
    const anclas = new Map<string, Box3>();
    for (const m of marcas) {
      const caja = anclas.get(m.ancla) ?? cajaDe(m.ancla);
      if (caja) anclas.set(m.ancla, caja);      // el modelo no trae ese edificio: la unidad sigue en la tabla
    }
    const filas = repartir(marcas.flatMap((m) => {
      const caja = anclas.get(m.ancla);
      return caja ? [{ clave: m.clave, ancla: m.ancla, medio: medioDe(m.columnas.length), x: (caja.min.x + caja.max.x) / 2, z: (caja.min.z + caja.max.z) / 2 }] : [];
    }), lado, FONDO_FILA);
    const sitios = new Map<string, Vector3>();
    const conAltura = filas.map((fila) => {
      const ancla = anclas.get(fila.ancla)!;
      const propia = new Vector3(fila.x, 0, fila.z);
      const movida = fila.miembros.length > 1 || Math.hypot(fila.x - (ancla.min.x + ancla.max.x) / 2, fila.z - (ancla.min.z + ancla.max.z) / 2) > 1;
      let techo = ancla.max.y;
      if (movida) {
        for (let t = -fila.medio; t <= fila.medio; t += RADIO) {
          const [x, z] = [propia.x + lado.x * t, propia.z + lado.z * t];
          for (const c of cajas) if (x > c.min.x - RADIO && x < c.max.x + RADIO && z > c.min.z - RADIO && z < c.max.z + RADIO) techo = Math.max(techo, c.max.y);
        }
      }
      const y = techo + SEPARACION;
      for (const m of fila.miembros) sitios.set(m.clave, new Vector3(m.x, y, m.z));
      return { fila, y };
    });
    return { sitios, filas: conAltura };
  }
  /** Una bandeja bajo cada fila: dice que esas columnas son del mismo edificio. */
  function ponerBandejas(filas: { fila: FilaReparto; y: number }[]) {
    for (const b of bandejas.splice(0)) { escena.remove(b); b.geometry.dispose(); }
    compartidos.clear();
    for (const { fila, y } of filas) {
      if (fila.miembros.length < 2) continue;
      compartidos.add(fila.ancla);
      const r = fila.fondo;
      const recto = Math.max(0, fila.medio - r);
      const forma = new Shape();
      forma.moveTo(-recto, -r);
      forma.lineTo(recto, -r);
      forma.absarc(recto, 0, r, -Math.PI / 2, Math.PI / 2, false);
      forma.lineTo(-recto, r);
      forma.absarc(-recto, 0, r, Math.PI / 2, Math.PI * 1.5, false);
      const geo = new ExtrudeGeometry(forma, { depth: ALTO_BANDEJA, bevelEnabled: false, curveSegments: 20 }).rotateX(-Math.PI / 2);
      const bandeja = new Mesh(geo, matBandeja);
      bandeja.position.set(fila.x, y - ALTO_BANDEJA, fila.z);
      bandeja.rotation.y = Math.atan2(-lado.z, lado.x);
      bandeja.receiveShadow = true;
      escena.add(bandeja);
      bandejas.push(bandeja);
    }
  }
  function crearColumna(clave: string, tono: string): Columna {
    const grupo = new Group();
    const color = new Color(tono);
    const cuerpo = new Mesh(geoColumna, new MeshLambertMaterial({ color }));
    cuerpo.castShadow = true;
    const tramo = new Mesh(geoColumna, new MeshLambertMaterial({ color }));
    tramo.castShadow = true;
    tramo.visible = false;
    cuerpo.userData.clave = tramo.userData.clave = clave;
    const hueco = new Mesh(geoHueco, new MeshBasicMaterial({ color: 0xe6e8eb, transparent: true, opacity: 0.16, depthWrite: false, side: DoubleSide }));
    const anillo = new Mesh(geoAnillo, new MeshBasicMaterial({ color: 0xf2f4f6 }));
    grupo.add(cuerpo, tramo, hueco, anillo);
    const estado = () => ({ alto: 0, base: 0, corte: 0, color: color.clone() });
    return { grupo, cuerpo, tramo, hueco, anillo, ...estado(), de: estado(), a: estado() };
  }
  function retirarColumna(c: Columna) {
    c.grupo.removeFromParent();
    for (const x of [c.cuerpo.material, c.tramo.material, c.hueco.material, c.anillo.material]) x.dispose();
  }
  /** Deja la unidad con tantas columnas como trae la marca (cambia al pasar de una medida a otra) y las reparte alrededor del centro. */
  function ajustarColumnas(u: Unidad, m: MarcaEscena): boolean {
    if (u.columnas.length === m.columnas.length) return false;
    for (const c of u.columnas.splice(m.columnas.length)) retirarColumna(c);
    for (const { color } of m.columnas.slice(u.columnas.length)) {
      const c = crearColumna(m.clave, color);
      u.grupo.add(c.grupo);
      u.columnas.push(c);
    }
    const par = u.columnas.length > 1;
    u.columnas.forEach((c, k) => c.grupo.position.copy(lado).multiplyScalar(par ? (k === 0 ? -MEDIO_PAR : MEDIO_PAR) : 0));
    u.suelo.scale.setScalar(par ? SUELO_PAR : 1);
    return true;
  }
  function crearUnidad(m: MarcaEscena): Unidad {
    const grupo = new Group();
    const color = new Color(m.tinte);
    const suelo = new Mesh(geoSuelo, new MeshBasicMaterial({ color: 0x9dbad6, transparent: true, opacity: 0.9, side: DoubleSide, depthWrite: false }));
    suelo.visible = false;
    grupo.add(suelo);
    escena.add(grupo);
    const muros = new MeshLambertMaterial({ color });
    return { grupo, columnas: [], suelo, muros, tinte: color.clone(), deTinte: color.clone(), aTinte: color.clone() };
  }
  function pintar(clave: string, c: Unidad, edificiosUnidad: readonly string[]) {
    for (const osm of edificiosUnidad) {
      duenio.set(osm, clave);
      edificios.get(osm)?.forEach((x) => { x.material = c.muros; });
      detalles.get(osm)?.forEach((x) => { x.material = matDetalleUnidad; });
    }
  }
  function retirar(clave: string, c: Unidad) {
    for (const [osm, k] of duenio) {
      if (k !== clave) continue;
      edificios.get(osm)?.forEach((x) => { x.material = matGris; });
      detalles.get(osm)?.forEach((x) => { x.material = matDetalle; });
      duenio.delete(osm);
    }
    escena.remove(c.grupo);
    c.columnas.forEach(retirarColumna);
    c.suelo.material.dispose();
    c.muros.dispose();
    unidades.delete(clave);
  }
  function sincronizar() {
    if (!cargado || !vivo) return;
    const vigentes = new Set(marcas.map((m) => m.clave));
    for (const [clave, c] of [...unidades]) if (!vigentes.has(clave)) retirar(clave, c);
    const { sitios, filas } = ubicar();
    for (const osm of compartidos) if (!duenio.has(osm)) edificios.get(osm)?.forEach((x) => { x.material = matGris; });
    ponerBandejas(filas);
    armarTarjetas(filas.map((f) => f.fila));
    if (encuadrada && filas.length !== encuadradas) { encuadradas = filas.length; encuadrar(); }
    let cambia = false;
    for (const m of marcas) {
      let u = unidades.get(m.clave);
      if (!u) {
        if (!sitios.has(m.clave)) continue;
        u = crearUnidad(m);
        unidades.set(m.clave, u);
        pintar(m.clave, u, m.edificios);
      }
      u.grupo.position.copy(sitios.get(m.clave)!);
      if (ajustarColumnas(u, m)) cambia = true;
      u.suelo.visible = m.clave === seleccion;
      const tinte = new Color(m.tinte);
      if (!u.aTinte.equals(tinte)) { u.aTinte = tinte; cambia = true; }
      u.columnas.forEach((c, k) => {
        const { alto, altoBase, color, corte } = m.columnas[k];
        const destino = new Color(color);
        if (corte) c.tramo.material.color.set(corte.color);      // al juntarlo no cambia: el tramo se encoge con su color
        const hasta = corte?.alto ?? alto;
        if (c.a.alto === alto && c.a.base === altoBase && c.a.corte === hasta && c.a.color.equals(destino)) return;
        c.a = { alto, base: altoBase, corte: hasta, color: destino };
        cambia = true;
      });
    }
    for (const osm of compartidos) if (!duenio.has(osm)) edificios.get(osm)?.forEach((x) => { x.material = matCompartido; });
    if (cambia) {
      // Todas parten de donde están ahora: un cambio a mitad de una animación no produce saltos.
      for (const u of unidades.values()) {
        u.deTinte = u.tinte.clone();
        for (const c of u.columnas) c.de = { alto: c.alto, base: c.base, corte: c.corte, color: c.color.clone() };
      }
      inicio = performance.now() - (consulta.matches ? DURACION_MS : 0);
      animando = true;
    }
    pedir();
  }

  // ---- Carga ----
  const lista = (async () => {
    const datos = await descargar(op.url);
    if (!vivo) return;
    const cargador = new GLTFLoader().setMeshoptDecoder(MeshoptDecoder);
    const gltf = await cargador.parseAsync(datos, "");
    if (!vivo) { liberar(gltf.scene); return; }
    modelo = gltf.scene;
    const porCapa = new Map<string, MeshLambertMaterial>();
    modelo.traverse((o) => {
      const malla = o as Mesh;
      if (!malla.isMesh) return;
      // Una malla con varias partes cuelga de un nodo que es quien trae los datos.
      const dato = (malla.userData.layer ? malla.userData : malla.parent?.userData ?? {}) as { layer?: string; osm?: string };
      const nombre = malla.name || malla.parent?.name || "";
      (Array.isArray(malla.material) ? malla.material : [malla.material]).forEach((x) => x.dispose());
      if (dato.osm && (dato.layer === "edificio" || dato.layer === "detalle")) {
        const muro = dato.layer === "edificio" || nombre.startsWith("techo");
        malla.userData.osm = dato.osm;
        malla.material = muro ? matGris : matDetalle;
        malla.castShadow = muro;
        malla.receiveShadow = muro;
        const grupo = muro ? edificios : detalles;
        grupo.set(dato.osm, [...(grupo.get(dato.osm) ?? []), malla]);
        return;
      }
      const capaModelo = dato.layer ?? "placa";
      const tono = nombre.startsWith("superficie_verde") ? 0x35473d : nombre.startsWith("superficie_") ? 0x343a41 : COLOR_CAPA[capaModelo] ?? COLOR_CAPA.placa;
      const id = String(tono);
      if (!porCapa.has(id)) porCapa.set(id, new MeshLambertMaterial({ color: tono, side: DoubleSide }));
      malla.material = porCapa.get(id)!;
      malla.receiveShadow = capaModelo !== "contexto" && capaModelo !== "mar";
    });
    escena.add(modelo);
    modelo.updateMatrixWorld(true);
    for (const mallas of edificios.values()) for (const m of mallas) medidas.expandByObject(m);
    for (const mallas of edificios.values()) {
      const caja = new Box3();
      for (const m of mallas) caja.expandByObject(m);
      cajas.push(caja);
      contorno.push(caja.min.clone(), caja.max.clone(), new Vector3(caja.min.x, caja.min.y, caja.max.z), new Vector3(caja.max.x, caja.min.y, caja.min.z));
    }
    medidas.max.y += 60;                        // aire para las columnas
    medidas.getCenter(centro);
    centro.y = medidas.min.y + (medidas.max.y - medidas.min.y) * 0.35;
    centroInicial.copy(centro);
    const radio = medidas.getSize(new Vector3()).length() / 2;
    sol.target.position.copy(centro);
    sol.position.copy(centro).add(new Vector3(-0.55, 1, 0.5).normalize().multiplyScalar(radio * 2));
    const s = sol.shadow.camera;
    s.left = s.bottom = -radio; s.right = s.top = radio; s.near = radio * 0.2; s.far = radio * 4;
    s.updateProjectionMatrix();
    sol.shadow.mapSize.set(2048, 2048);
    sol.shadow.normalBias = 0.6;
    renderer.shadowMap.needsUpdate = true;
    cargado = true;
    medir();
    encuadrar();
    sincronizar();
  })();

  function liberar(raiz: Object3D) {
    raiz.traverse((o) => {
      const malla = o as Mesh;
      if (!malla.isMesh) return;
      malla.geometry.dispose();
      (Array.isArray(malla.material) ? malla.material : [malla.material]).forEach((x) => x.dispose());
    });
  }

  return {
    lista,
    actualizar(nuevas, elegida) { marcas = nuevas; seleccion = elegida; sincronizar(); },
    acercar,
    restablecer: () => { if (cargado) encuadrar(); },
    alejarHasta: (distancia) => {
      if (distancia === distanciaMinima) return;
      distanciaMinima = distancia;
      if (cargado && encuadrada) encuadrar();
    },
    destruir() {
      if (!vivo) return;
      vivo = false;
      cancelAnimationFrame(cuadro);
      observador.disconnect();
      document.removeEventListener("pointerdown", alPulsarFuera);
      lienzo.removeEventListener("webglcontextlost", alPerder);
      controles.dispose();
      for (const [clave, c] of [...unidades]) retirar(clave, c);
      for (const b of bandejas) b.geometry.dispose();
      if (modelo) liberar(modelo);
      for (const x of [matGris, matDetalle, matDetalleUnidad, matCompartido, matBandeja, geoColumna, geoHueco, geoAnillo, geoSuelo]) x.dispose();
      sol.shadow.map?.dispose();
      renderer.dispose();
      renderer.forceContextLoss();              // el navegador limita los contextos abiertos; al cambiar de sede se crea otro
      lienzo.remove();
      capa.remove();
    },
  };
}
