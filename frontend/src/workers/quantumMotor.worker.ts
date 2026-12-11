// Web Worker del motor de DAI Quantum en el navegador (D137): Pyodide + numpy + pydantic ejecutan el mismo núcleo Python del backend
// (public/quantum-py, copiado por scripts/copiar-quantum-py.mjs). Protocolo y cola en lib/quantumMotorProtocolo.ts.
//
// El cálculo en Python bloquea el hilo del worker: tras cada trabajo se cede el turno al bucle de eventos para recibir lo que llegó mientras tanto,
// y solo entonces se toma el siguiente (la cola descarta las `ejecutar` y `base` reemplazadas: gana la última; los lotes de `barrido` nunca se descartan).
import {
  ColaMotor, MENSAJE_ERROR_MOTOR, respuestaCancelada, respuestaDePython,
  type ErrorMotor, type MensajeAlWorker, type MensajeDelWorker, type PasoCarga, type Peticion, type Respuesta,
} from "../lib/quantumMotorProtocolo";
import { PYTHON_MOTOR } from "./quantumMotorPython";

interface Ambito {
  postMessage(m: MensajeDelWorker): void;
  onmessage: ((e: { data: MensajeAlWorker }) => void) | null;
  importScripts(...urls: string[]): void;
}
interface PyodideFS { mkdirTree(ruta: string): void; writeFile(ruta: string, datos: string): void }
interface Pyodide {
  FS: PyodideFS;
  loadPackage(nombres: string[]): Promise<unknown>;
  runPython(codigo: string): unknown;
  globals: { get(nombre: string): (...args: unknown[]) => unknown };
}
declare const loadPyodide: (opciones: { indexURL: string }) => Promise<Pyodide>;

const ambito = self as unknown as Ambito;
const cola = new ColaMotor();

let py: Pyodide | null = null;
let listo = false;
let bombeando = false;
let entregarPaquete: (texto: string) => void = () => undefined;
const paquete = new Promise<string>((resolver) => { entregarPaquete = resolver; });

const enviar = (m: MensajeDelWorker) => ambito.postMessage(m);
const progreso = (paso: PasoCarga) => enviar({ tipo: "progreso", paso });
const responder = (r: Respuesta) => enviar({ tipo: "respuesta", respuesta: r });

async function iniciar(urlFuentes: string, urlPyodide: string): Promise<void> {
  ambito.importScripts(`${urlPyodide}pyodide.js`);
  const p = await loadPyodide({ indexURL: urlPyodide });
  progreso("motor");
  await p.loadPackage(["numpy", "pydantic"]);
  progreso("bibliotecas");
  // Las fuentes Python van versionadas por su hash: el navegador las vuelve a bajar solo si cambiaron.
  const man = (await (await fetch(`${urlFuentes}manifest.json`, { cache: "no-cache" })).json()) as { hash: string; archivos: string[] };
  const textos = await Promise.all(man.archivos.map(async (a) => {
    const res = await fetch(`${urlFuentes}${a}?v=${man.hash}`);
    if (!res.ok) throw new Error(`fuente ${a}: ${res.status}`);
    return res.text();
  }));
  man.archivos.forEach((a, i) => {
    const ruta = `/quantum/${a}`;
    p.FS.mkdirTree(ruta.slice(0, ruta.lastIndexOf("/")));
    p.FS.writeFile(ruta, textos[i]);
  });
  progreso("fuentes");
  p.FS.writeFile("/quantum_paquete.json", await paquete);
  p.runPython(PYTHON_MOTOR);
  const r = respuestaDePython(0, String(p.globals.get("iniciar")("/quantum_paquete.json")));
  if (!r.ok) throw r.error;
  progreso("datos");
  py = p;
  listo = true;
  enviar({ tipo: "listo", versiones: r.datos as { datos: string; motor: string } });
  void bombear();
}

const errorDeInicio = (e: unknown): ErrorMotor =>
  typeof e === "object" && e !== null && "codigo" in e && "mensaje" in e ? (e as ErrorMotor) : { codigo: "motor", mensaje: MENSAJE_ERROR_MOTOR };

function ejecutarPeticion(p: Peticion): Respuesta {
  try {
    const despachar = py!.globals.get("despachar");
    return respuestaDePython(p.id, String(despachar(p.tipo, p.carga === undefined ? "" : JSON.stringify(p.carga))));
  } catch {
    return { id: p.id, ok: false, error: { codigo: "motor", mensaje: MENSAJE_ERROR_MOTOR } };
  }
}

async function bombear(): Promise<void> {
  if (bombeando || !listo) return;
  bombeando = true;
  try {
    // Cede el turno antes de cada trabajo: los mensajes que llegaron mientras se calculaba entran a la cola y reemplazan a los viejos.
    await cederTurno();
    while (cola.cantidad > 0) {
      const p = cola.siguiente();
      if (p) responder(ejecutarPeticion(p));
      await cederTurno();
    }
  } finally {
    bombeando = false;
  }
}
const cederTurno = () => new Promise<void>((r) => setTimeout(r, 0));

ambito.onmessage = (e) => {
  const m = e.data;
  if (m.tipo === "iniciar") {
    iniciar(m.urlFuentes, m.urlPyodide).catch((err: unknown) => enviar({ tipo: "fallo_inicio", error: errorDeInicio(err) }));
  } else if (m.tipo === "paquete") entregarPaquete(m.paqueteJson);
  else if (m.tipo === "cancelar") cola.cancelar(m.id);
  else {
    for (const id of cola.encolar(m.peticion)) responder(respuestaCancelada(id));
    void bombear();
  }
};
