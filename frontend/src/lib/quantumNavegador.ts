// Transporte de DAI Quantum con el motor en el navegador (D137): el mismo núcleo Python del backend corre en un Web Worker con Pyodide, sobre el
// paquete de datos que sirve `GET /simulador/quantum/paquete` (con el token de la sesión o del PIN). Los escenarios guardados viven en localStorage.
import { API_PAGES_URL } from "./accesoPages";
import { authHeaders, errorDeRespuesta, NeuralError } from "./neural";
import type { BaseQuantum, Escenario, EscenarioGuardado, FormatoExportacion, PropuestaTexto, ResultadoBarrido, ResultadoEjecucion, SolicitudAsistente, TipoAlcance, Validacion } from "./quantum";
import { descargarTexto, nombreExportacion, type EntornoDescarga } from "./quantumDescarga";
import type { TransporteQuantum } from "./quantumApi";
import * as local from "./quantumEscenariosLocal";
import { crearAsistente } from "./quantumAsistentePages";
import { ClienteMotor, type WorkerLike } from "./quantumMotorCliente";
import { almacenMotor } from "./quantumMotorEstado";
import { urlFuentesQuantum } from "./quantumMotorProtocolo";
import { QUANTUM_TEXTOS } from "./quantumTextos";
import { API_BASE_URL as API_LOCAL_URL } from "./sesionClaves";
import { ErrorValidacion } from "./quantumErrores";

const MODO_PAGES = process.env.NEXT_PUBLIC_MODO === "pages";
/** Pyodide fijado a una versión (con numpy y pydantic de su distribución): el comportamiento no cambia sin que cambie esta línea. */
export const URL_PYODIDE = "https://cdn.jsdelivr.net/pyodide/v0.28.3/full/";
const MENSAJE_SIN_PAQUETE = "Los datos de DAI Simulador aún no están publicados para este módulo.";

async function descargarPaquete(): Promise<string> {
  const base = MODO_PAGES ? API_PAGES_URL : API_LOCAL_URL;
  // Caché normal del navegador: el servidor responde con ETag y revalida, así que las visitas siguientes no bajan los ~2 MB de nuevo.
  const res = await fetch(`${base}/simulador/quantum/paquete`, { headers: authHeaders(), credentials: MODO_PAGES ? "omit" : undefined });
  if (!res.ok) {
    const e = await errorDeRespuesta(res, "DAI Simulador");
    throw e.status === 404 ? new NeuralError(404, MENSAJE_SIN_PAQUETE) : e;
  }
  return res.text();
}

let cliente: ClienteMotor | null = null;
function motor(): ClienteMotor {
  cliente ??= new ClienteMotor({
    // Literal `new Worker(new URL(...))`: así el empaquetador genera el archivo del worker (también en la exportación estática).
    // @ts-ignore `import.meta` no compila en la configuración CommonJS de las pruebas (tsconfig.test.json), que sí sigue el `import()` desde quantumApi.
    crearWorker: () => new Worker(new URL("../workers/quantumMotor.worker.ts", import.meta.url)) as unknown as WorkerLike,
    cargarPaquete: descargarPaquete,
    urlFuentes: urlFuentesQuantum(window.location.origin, process.env.NEXT_PUBLIC_BASE_PATH ?? ""),
    urlPyodide: URL_PYODIDE,
    publicar: almacenMotor.publicar,
  });
  return cliente;
}

const almacen: local.Almacen = {
  getItem: (k) => { try { return window.localStorage.getItem(k); } catch { return null; } },
  setItem: (k, v) => window.localStorage.setItem(k, v),
};
const nuevoId = (): string => (typeof crypto !== "undefined" && "randomUUID" in crypto ? crypto.randomUUID() : `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 10)}`);

/** Entorno con las versiones del paquete cargado (arranca el motor si hace falta). */
async function entorno(): Promise<local.EntornoLocal> {
  const v = await motor().versiones();
  return { almacen, ahora: () => new Date(), nuevoId, versiones: () => v };
}
const entornoLectura = { almacen, ahora: () => new Date() };

async function ejecutarEscenario(g: EscenarioGuardado | null, esc: Escenario, signal?: AbortSignal): Promise<ResultadoEjecucion> {
  const r = await motor().solicitar<ResultadoEjecucion>("ejecutar", { escenario: esc, vacantes_d131: g?.vacantes_d131 ?? null }, signal);
  // El motor del navegador solo tiene la versión vigente de los datos: `version_vigente` dice si el escenario guardado se hizo con ella.
  return g ? { ...r, version_vigente: g.version_datos === r.version_datos } : r;
}

function guardadoONoExiste(id: string): EscenarioGuardado {
  const g = local.obtener(entornoLectura, id);
  if (!g) throw new NeuralError(404, local.MENSAJES_LOCAL.noExiste);
  return g;
}

export const transporteNavegador: TransporteQuantum = {
  base: (tipo: TipoAlcance, valor: string, signal?: AbortSignal) => motor().solicitar<BaseQuantum>("base", { tipo, valor }, signal),
  ejecutar: (esc, signal) => ejecutarEscenario(null, esc, signal),
  ejecutarGuardado: async (id, signal) => { const g = guardadoONoExiste(id); return ejecutarEscenario(g, g.escenario, signal); },
  listar: async () => local.listar(entornoLectura),
  guardar: async (esc) => local.guardar(await entorno(), esc),
  actualizar: async (id, esc) => local.actualizar(await entorno(), id, esc),
  duplicar: async (id) => local.duplicar(await entorno(), id),
  archivar: async (id) => local.archivar(entornoLectura, id),
  validacion: (signal) => motor().solicitar<Validacion>("validacion", undefined, signal),
  barrido: (s, signal) => motor().solicitar<ResultadoBarrido>("barrido", s, signal),
};

/** Exportación de un escenario guardado: el motor arma el CSV o el JSON y se descarga como archivo (sin servidor). */
export async function descargarExportacion(id: string, formato: FormatoExportacion, entornoDescarga: EntornoDescarga): Promise<void> {
  const g = guardadoONoExiste(id);
  const texto = await motor().solicitar<string>(formato === "csv" ? "exportar_csv" : "exportar_json", { escenario: g.escenario, vacantes_d131: g.vacantes_d131 });
  descargarTexto(texto, nombreExportacion(id, formato), formato === "csv" ? "text/csv;charset=utf-8" : "application/json", entornoDescarga);
}

export async function exportarEscenarios(entornoDescarga: EntornoDescarga): Promise<void> {
  if (local.listar(entornoLectura).every((g) => g.archivado)) throw new ErrorValidacion("", QUANTUM_TEXTOS.filtros.sinEscenariosExportar);
  descargarTexto(local.exportarArchivo(entornoLectura), "quantum_escenarios.json", "application/json", entornoDescarga);
}

export async function importarEscenarios(texto: string): Promise<local.ResultadoImportacion> {
  return local.importarArchivo(entornoLectura, texto);
}

// ---- Asistente de texto (D144): solo en Pages, con `wh-api` (ver quantumAsistentePages.ts). Con el indicador de pruebas del motor en local, no hay ruta: falso. ----
const asistente = crearAsistente({ motor, base: API_PAGES_URL, habilitado: MODO_PAGES });
export const asistenteDisponible = (signal?: AbortSignal): Promise<boolean> => asistente.disponible(signal);
export const sugerirDesdeTexto = (solicitud: SolicitudAsistente, signal?: AbortSignal): Promise<PropuestaTexto> => asistente.sugerir(solicitud, signal);

/** Tipos reexportados para quien consume este módulo cargado bajo demanda. */
export type { EscenarioGuardado };
