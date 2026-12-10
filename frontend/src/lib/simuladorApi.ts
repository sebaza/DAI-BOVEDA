// Cliente de DAI Simulador (/simulador/*). Reutiliza el transporte de DAI Neural (token de la sesión, errores con mensaje apto para mostrar).
import { getJson } from "./neural";
import type { SimuladorVacantes } from "./simulador";

export const simuladorApi = {
  vacantes: (signal?: AbortSignal) => getJson<SimuladorVacantes>("/simulador/vacantes", signal, "DAI Simulador"),
};
