// Vista «Campus» de DAI Quantum (D143): la escena three.js de una sede, sin React. Este módulo (y three) solo se descarga cuando la sección entra en pantalla.
// Los edificios nunca cambian de tamaño: la cifra la lleva una columna sobre el edificio de cada unidad, con un anillo a la altura de la base.
// Una unidad puede llevar una columna o dos juntas (ingreso y costo), cada una con su anillo.
// Dibuja solo cuando algo cambia (cámara, datos, tamaño o animación); no hay un bucle permanente.
import {
  AmbientLight, Box3, Color, CylinderGeometry, DirectionalLight, DoubleSide, Fog, Group, HemisphereLight, Mesh, MeshBasicMaterial, MeshLambertMaterial, type Object3D,
  PCFShadowMap, PerspectiveCamera, Raycaster, RingGeometry, Scene, TorusGeometry, Vector2, Vector3, WebGLRenderer,
} from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import { MeshoptDecoder } from "three/examples/jsm/libs/meshopt_decoder.module.js";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";

export interface MarcaEscena {
  clave: string; nombre: string; texto: string; ancla: string; edificios: readonly string[];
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
  suelo: Mesh<RingGeometry, MeshBasicMaterial>; muros: MeshLambertMaterial; etiqueta: HTMLDivElement; nombre: HTMLSpanElement; cifra: HTMLSpanElement; guia: HTMLDivElement;
  tinte: Color; deTinte: Color; aTinte: Color;
}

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

  // ---- Etiquetas: HTML sobre el lienzo; si una choca con otra o tapa columnas ajenas, sube y una guía la une a la suya ----
  const punto = new Vector3();
  function ubicarEtiquetas() {
    const ancho = host.clientWidth;
    const alto = host.clientHeight;
    type Caja = { x0: number; x1: number; y0: number; y1: number };
    const puestas: Caja[] = [];
    const cuerpos: (Caja & { clave: string })[] = [];
    const orden = [...unidades.entries()].map(([clave, c]) => {
      punto.copy(c.grupo.position);
      const distancia = punto.distanceTo(camara.position);
      // Ancho en pantalla del grupo de columnas, a la distancia a la que está.
      const medio = (c.columnas.length > 1 ? MEDIO_PAR + RADIO : RADIO) * alto / (2 * distancia * Math.tan((camara.fov * Math.PI) / 360));
      punto.project(camara);
      const pie = (-punto.y * 0.5 + 0.5) * alto;
      punto.copy(c.grupo.position);
      punto.y += Math.max(...c.columnas.map((x) => Math.max(x.alto, x.base))) + 3;
      punto.project(camara);
      const x = (punto.x * 0.5 + 0.5) * ancho;
      const y = (-punto.y * 0.5 + 0.5) * alto;
      if (punto.z < 1) cuerpos.push({ clave, x0: x - medio, x1: x + medio, y0: y, y1: pie });
      return { clave, c, distancia, x, y, visible: punto.z < 1 && Math.abs(punto.x) < 1.05 && punto.y > -1.05 };
    }).sort((a, b) => a.distancia - b.distancia);   // el orden no depende de la selección: elegir una unidad no mueve las etiquetas
    for (const { clave, c, x, y, visible } of orden) {
      c.etiqueta.style.display = visible ? "" : "none";
      if (!visible) continue;
      c.etiqueta.style.fontSize = ancho < 560 ? "11px" : "13px";   // en teléfono o a medio ancho caben sin encimarse
      c.cifra.style.display = ancho < 400 ? "none" : "block";   // en teléfono solo el nombre: la cifra está en la lista, justo debajo
      const w = c.etiqueta.offsetWidth;
      const h = c.etiqueta.offsetHeight;
      const dentro = (centroX: number) => Math.min(ancho - w / 2 - 4, Math.max(w / 2 + 4, centroX));
      const subir = (cx: number, obstaculos: Caja[]) => {
        let borde = y - 6;
        for (let k = 0; k < 24; k++) {
          const choque = obstaculos.find((p) => cx - w / 2 < p.x1 + 4 && cx + w / 2 > p.x0 - 4 && borde - h < p.y1 + 3 && borde > p.y0 - 3);
          if (!choque) break;
          borde = choque.y0 - 4;
        }
        return borde;
      };
      // Centrada o corrida a un lado (la guía siempre cae dentro de la etiqueta): gana la que menos sube; con diferencias chicas, la centrada.
      const lado = w / 2 - 8;
      const mejor = (obstaculos: Caja[]) => [0, lado, -lado].map((corre) => { const cx = dentro(x + corre); return { cx, abajo: subir(cx, obstaculos), nota: corre === 0 ? 8 : 0 }; })
        .reduce((a, b) => (b.abajo + b.nota > a.abajo + a.nota ? b : a));
      let sitio = mejor([...puestas, ...cuerpos.filter((p) => p.clave !== clave)]);
      if (sitio.abajo < h + 4) sitio = mejor(puestas);   // sin espacio arriba: mejor tapar una columna que otra etiqueta
      const cx = sitio.cx;
      const abajo = Math.max(h + 4, sitio.abajo);
      puestas.push({ x0: cx - w / 2, x1: cx + w / 2, y0: abajo - h, y1: abajo });
      c.etiqueta.style.transform = `translate(${Math.round(cx - w / 2)}px, ${Math.round(abajo - h)}px)`;
      const guia = Math.round(y - abajo);
      c.guia.style.height = `${Math.max(0, guia)}px`;
      c.guia.style.left = `${Math.round(Math.min(w - 4, Math.max(4, x - (cx - w / 2))))}px`;
      const activa = clave === seleccion || clave === resaltada;
      c.etiqueta.style.borderColor = activa ? "#9dbad6" : "#343a42";
      c.etiqueta.style.zIndex = activa ? "2" : "1";
    }
  }

  // ---- Cámara ----
  function encuadrar() {
    const dir = new Vector3(...op.desde).normalize();
    const prueba = new Vector3();
    const puntas = marcas.flatMap((m) => {
      const caja = cajaDe(m.ancla);
      return caja ? [new Vector3((caja.min.x + caja.max.x) / 2, caja.max.y + SEPARACION + Math.max(...m.columnas.map((c) => Math.max(c.alto, c.altoBase))), (caja.min.z + caja.max.z) / 2)] : [];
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
      centro.addScaledVector(derecha, ((r.x0 + r.x1) / 2) * alto * camara.aspect).addScaledVector(arriba, ((r.y0 + r.y1) / 2 + 0.12) * alto);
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
        if (r && r.x1 - r.x0 < 1.84 && r.y1 - r.y0 < 1.45) mayor = d; else menor = d;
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
  function crearUnidad(m: MarcaEscena, caja: Box3): Unidad {
    const grupo = new Group();
    grupo.position.set((caja.min.x + caja.max.x) / 2, caja.max.y + SEPARACION, (caja.min.z + caja.max.z) / 2);
    const color = new Color(m.tinte);
    const suelo = new Mesh(geoSuelo, new MeshBasicMaterial({ color: 0x9dbad6, transparent: true, opacity: 0.9, side: DoubleSide, depthWrite: false }));
    suelo.visible = false;
    grupo.add(suelo);
    escena.add(grupo);
    const etiqueta = document.createElement("div");
    etiqueta.style.cssText = "position:absolute;left:0;top:0;padding:2px 8px;border:1px solid #343a42;border-radius:6px;background:rgba(32,36,42,.92);color:#e6e8eb;font-size:13px;line-height:1.3;white-space:nowrap;text-align:center";
    const nombre = document.createElement("span");
    nombre.style.cssText = "display:block;font-weight:600";
    const cifra = document.createElement("span");
    cifra.style.cssText = "display:block;font-variant-numeric:tabular-nums;color:#c3c8cf";
    const guia = document.createElement("div");
    guia.style.cssText = "position:absolute;top:100%;width:1px;background:rgba(163,169,177,.6)";
    etiqueta.append(nombre, cifra, guia);
    capa.append(etiqueta);
    const muros = new MeshLambertMaterial({ color });
    return { grupo, columnas: [], suelo, muros, etiqueta, nombre, cifra, guia, tinte: color.clone(), deTinte: color.clone(), aTinte: color.clone() };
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
    c.etiqueta.remove();
    unidades.delete(clave);
  }
  function sincronizar() {
    if (!cargado || !vivo) return;
    const vigentes = new Set(marcas.map((m) => m.clave));
    for (const [clave, c] of [...unidades]) if (!vigentes.has(clave)) retirar(clave, c);
    let cambia = false;
    for (const m of marcas) {
      let u = unidades.get(m.clave);
      if (!u) {
        const caja = cajaDe(m.ancla);
        if (!caja) continue;                    // el modelo no trae ese edificio: la unidad sigue en la tabla
        u = crearUnidad(m, caja);
        unidades.set(m.clave, u);
        pintar(m.clave, u, m.edificios);
      }
      if (ajustarColumnas(u, m)) cambia = true;
      u.nombre.textContent = m.nombre;
      u.cifra.textContent = m.texto;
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
      if (modelo) liberar(modelo);
      for (const x of [matGris, matDetalle, matDetalleUnidad, geoColumna, geoHueco, geoAnillo, geoSuelo]) x.dispose();
      sol.shadow.map?.dispose();
      renderer.dispose();
      renderer.forceContextLoss();              // el navegador limita los contextos abiertos; al cambiar de sede se crea otro
      lienzo.remove();
      capa.remove();
    },
  };
}
