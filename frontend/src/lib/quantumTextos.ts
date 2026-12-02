// Textos de DAI Quantum (proyección de matrícula por escenarios). Español neutro y profesional, en oración, coma decimal.
export const QUANTUM_TEXTOS = {
  sankey: {
    previoEstimado: "La matrícula del año anterior no se informa: se calcula a partir de los demás valores.",
    previoRecortado: "La matrícula del año anterior es una estimación en cero: los que siguen se recortaron en 0, así que las entradas y salidas no cuadran exactamente.",
  },
  avisos: {
    supuesto_efecto: "El simulador no sabe qué acción logra este cambio: es un supuesto.",
    matricula_no_oficial: "Matrícula según las definiciones de DAI Neural; no es la cifra oficial (SIES).",
    ensanchado_backtest: "El rango se ensanchó con el error observado al proyectar años ya conocidos, porque la simulación sola resultó demasiado estrecha.",
    titulacion_no_medible: "La titulación no se puede medir para este alcance: no se muestra la cifra de titulados.",
    extrapolado: "Parte de la proyección llega más lejos que los horizontes validados con datos pasados; esa parte es menos segura.",
    aviso_validacion: "Al proyectar años pasados, el modelo no superó a una referencia simple o su rango no cubrió lo observado. Use estas cifras como orientación.",
    saturada: "El cambio pedido en la carrera {cod} no se puede lograr por completo: se aplicó el máximo posible.",
    desconocido: "Esta proyección tiene una advertencia que no se puede describir con precisión.",
  },
} as const;
