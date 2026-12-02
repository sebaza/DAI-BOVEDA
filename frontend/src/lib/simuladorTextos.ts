// Textos de la página «Simulador de vacantes» (DAI Simulador, parte 1). Español neutro y profesional, en oración. Los límites van siempre junto al resultado.
export const SIMULADOR_TEXTOS = {
  titulo: "Simulador de vacantes",
  intro: "Elija carreras y cambie sus vacantes de la admisión 2027. Las cifras muestran la diferencia respecto de mantener las vacantes de 2026.",
  quienes:
    "Los estudiantes adicionales son los siguientes postulantes de 2026 que no se matricularon en esa carrera, por puntaje, considerando que solo una parte de los llamados acepta; al reducir vacantes salen los matriculados regulares de menor puntaje.",
  limites:
    "No considera la capacidad de la carrera (secciones, docentes, salas) ni el efecto en otras carreras. El modelo se entrenó con estudiantes que se matricularon; para quienes no lo hicieron es una aproximación.",
  traslados: "{n} de los adicionales ya estaban matriculados en otra carrera de la UCN: suman en esta carrera, pero no en el total de la universidad.",
  sinLlenar: "{n} vacantes no se llenarían: no quedan postulantes suficientes en la lista.",
  extrapolado: "Parte de la simulación supone más llamados de los que la carrera ha hecho antes; esa parte es menos segura.",
  avisoValidacion: "En generaciones pasadas, el modelo se equivocó más de lo esperado con los admitidos por lista de espera. Use estas cifras como orientación.",
  sinPostulantes: "Sin postulantes suficientes para simular más vacantes.",
  // Etiquetas de la página
  agregar: "Agregar una carrera",
  elegir: "Elija una carrera",
  elegidas: "Carreras elegidas",
  ningunaElegida: "Aún no eligió carreras. Agregue una para ver qué cambia.",
  quitar: "Quitar",
  baseMatriculados: "Matriculados regulares 2026: {n}",
  topeNegativo: "No hay más matriculados regulares que simular salir.",
  topePedido: "El cambio pedido supera los tramos que existen; se muestra hasta {delta} vacantes.",
  cambioDeVacantes: "Cambio de vacantes",
  siguen: "Siguen estudiando",
  egresados: "Egresados (acumulado)",
  salidas: "Salidas (acumulado)",
  anioCierre: "Año (al cierre)",
  tablaTitulo: "Diferencia esperada respecto de mantener las vacantes de 2026",
  rangoNota: "El rango incluye el error que el modelo tuvo en generaciones pasadas y la variación de muestreo; es aproximado, no una garantía del 95 %.",
  nivelUcn: "Toda la UCN",
  graficoDe: "Gráfico de",
  graficoTitulo: "Estudiantes que siguen: diferencia esperada",
  perfilTitulo: "Perfil de los adicionales",
  perfilTituloSalen: "Perfil de quienes salen",
  perfilPonderado: "Puntaje ponderado medio: {a} (matriculados 2026 de la carrera: {b})",
  perfilColegios: "Tipo de colegio",
  perfilOculto: "El perfil se muestra desde 10 personas.",
  totalExcluye: "En la facultad y en la UCN no se cuentan los adicionales que ya estaban matriculados en otra carrera de la UCN.",
  totalHastaAnio: "Los totales llegan hasta el último año en que todas las carreras elegidas tienen cifra.",
  vacio: "Aún no hay datos del simulador",
  vacioDetalle: "El simulador de vacantes aún no se ha exportado.",
} as const;

/** Reemplaza `{clave}` por su valor. */
export function llenarTexto(plantilla: string, valores: Record<string, string | number>): string {
  return plantilla.replace(/\{(\w+)\}/g, (_, k: string) => String(valores[k] ?? ""));
}
