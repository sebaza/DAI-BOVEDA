// Frontend catalogue: which route each module opens and how it is described.
export interface ModuloInfo {
  ruta: string;
  descripcion: string;
}

export const CATALOGO: Record<string, ModuloInfo> = {
  percepcion: { ruta: "/percepcion", descripcion: "Percepción de la comunidad UCN en redes sociales" },
  neural: { ruta: "/neural", descripcion: "Trayectorias estudiantiles: avance, malla y contexto de cohortes" },
  simulador: { ruta: "/simulador", descripcion: "Escenarios de matrícula e ingresos para decisiones institucionales" },
};
