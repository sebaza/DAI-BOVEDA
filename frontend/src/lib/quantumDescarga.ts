// Descarga de archivos generados en la página (Blob + enlace temporal) para las exportaciones de DAI Quantum. El entorno es inyectable para probar sin navegador.
import type { FormatoExportacion } from "./quantum";

export interface EntornoDescarga {
  pedir: (url: string, init: RequestInit) => Promise<Response>;
  crearUrl: (blob: Blob) => string;
  revocarUrl: (url: string) => void;
  guardar: (url: string, nombre: string) => void;
}

const ESPERA_REVOCAR_MS = 1000;

export function entornoNavegador(): EntornoDescarga {
  return {
    pedir: (url, init) => fetch(url, init),
    crearUrl: (blob) => URL.createObjectURL(blob),
    // Se revoca tras una pausa: algunos navegadores aún leen el Blob justo después del clic.
    revocarUrl: (url) => { window.setTimeout(() => URL.revokeObjectURL(url), ESPERA_REVOCAR_MS); },
    guardar: (url, nombre) => {
      const a = document.createElement("a");
      a.href = url;
      a.download = nombre;
      document.body.appendChild(a);
      a.click();
      a.remove();
    },
  };
}

export const nombreExportacion = (id: string, formato: FormatoExportacion): string => `quantum_${id}.${formato}`;

/** Descarga `contenido` como archivo `nombre`; el enlace temporal se revoca después. */
export function descargarTexto(contenido: string, nombre: string, tipo: string, entorno: EntornoDescarga = entornoNavegador()): void {
  const url = entorno.crearUrl(new Blob([contenido], { type: tipo }));
  try {
    entorno.guardar(url, nombre);
  } finally {
    entorno.revocarUrl(url);
  }
}
