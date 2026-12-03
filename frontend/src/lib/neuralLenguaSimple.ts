// Lenguaje llano para las páginas por tarea (T1 a T6) de la vista «Modelos»: pregunta en palabras simples, semáforo, qué significa
// cada corte «k», etiquetas de las evaluaciones y las frases del resultado principal. Funciones y tablas puras: todos los textos
// que explican un corte, un semáforo o una evaluación salen de aquí, para que se digan igual en la tarjeta y en la página.
// Las cifras de las frases salen siempre de lo que ya trae la vista (recall_10, precision_10, c_12, tasas); nada se inventa.
import type { EstadoTarea, ModeloTarea, ParticionTarea, TareaId, VistaTarea } from "./neural";

const coma = (v: number, dec = 1) => v.toLocaleString("es-CL", { minimumFractionDigits: dec, maximumFractionDigits: dec });

// ---------------------------------------------------------------------------
// Semáforo. Se parte del estado exportado (exploratorio = rojo; dato en revisión = nunca verde) y, para distinguir dentro de
// «benchmark completo», de la lectura de los informes (docs/08 a 12 y D88, D104, D113 de docs/00_plan.md).
// ---------------------------------------------------------------------------
export type NivelSemaforo = "usable" | "cautela" | "no_aun";

export interface FichaSimple {
  /** Nombre corto en palabras del tema. */
  tema: string;
  /** La pregunta que responde, sin tecnicismos. */
  pregunta: string;
  /** A quiénes se mira. */
  quienes: string;
  nivel: NivelSemaforo;
  /** Una o dos frases: qué significa en la práctica. */
  significado: string;
  /** La misma idea en una sola línea (tarjetas de la vista por facultad). */
  resumen: string;
  /** Cómo se dice el evento en una frase («hoy no continúa 1 de cada N estudiantes»). */
  base: (tasa: string) => string;
  /** Cómo se dice, en pasado y para el conjunto, quién cumplió el evento (cierra la frase de la revisión del 10 %). */
  eventoPasado: string;
  sujeto: string;
}

export const FICHA_SIMPLE: Record<TareaId, FichaSimple> = {
  t1: {
    tema: "Continuidad de estudios",
    pregunta: "¿Qué estudiantes tienen más riesgo de no seguir matriculados en la UCN el año siguiente?",
    quienes: "Estudiantes de pregrado que siguen matriculados al terminar el primer semestre o el primer año.",
    nivel: "cautela",
    significado: "El modelo ordena bien quién tiene más riesgo de no continuar, pero se apoya en cómo le fue a la persona en el semestre que ya terminó: sirve para priorizar el apoyo, no como alerta temprana. «No continuar» incluye traslados a otras instituciones y errores de registro.",
    resumen: "Ordena bien quién tiene más riesgo de no continuar; sirve para priorizar apoyo, no como alerta temprana.",
    base: (t) => `En el período evaluado no continuó ${t} estudiantes`,
    eventoPasado: "no continuaron",
    sujeto: "estudiantes",
  },
  t2: {
    tema: "Aprobación de ramos",
    pregunta: "¿Qué ramos que cursa una persona tienen más riesgo de reprobarse?",
    quienes: "Cada ramo que un estudiante de pregrado cursa en un semestre regular; se estima antes de que comience el semestre.",
    nivel: "cautela",
    significado: "El modelo ordena los ramos por riesgo de reprobar bastante mejor que una regla simple, sobre todo gracias a la historia del propio curso. También usa cómo le fue antes a la persona en el mismo tipo de ramo (formación profesional, ciencias básicas, formación general u otras disciplinas) y en las familias de ciencias básicas. Pero la reprobación cambia de un año a otro y el modelo la subestima, así que conviene leerlo como orden de riesgo y no como porcentaje exacto.",
    resumen: "Ordena los ramos por riesgo de reprobar; léelo como un orden de riesgo, no como un porcentaje exacto.",
    base: (t) => `En el período evaluado se reprobó ${t} ramos cursados`,
    eventoPasado: "reprobaron",
    sujeto: "ramos",
  },
  t3: {
    tema: "Tiempo hasta el egreso",
    pregunta: "¿Cuántos semestres tardará cada estudiante en egresar y cuáles tienen más probabilidad de salir antes?",
    quienes: "Estudiantes de pregrado de las cohortes 2015 en adelante, desde el ingreso o tras uno o dos años de estudios.",
    nivel: "usable",
    significado: "Es la tarea con el resultado más sólido: el modelo anticipa bien quién egresará antes que otra persona, y mejora a medida que se conoce más de la trayectoria. Antes de citar probabilidades exactas conviene recalibrarlo, porque las cohortes recientes egresan más rápido.",
    resumen: "Es el resultado más sólido: anticipa bien quién egresará antes que otra persona.",
    base: (t) => `En el período de evaluación ya egresó ${t} estudiantes`,
    eventoPasado: "egresaron",
    sujeto: "estudiantes",
  },
  t4: {
    tema: "Cambio de programa",
    pregunta: "¿Qué estudiantes cambiarán de programa en los dos semestres siguientes?",
    quienes: "Estudiantes de pregrado matriculados al terminar el primer o el segundo año. Elegir especialidad desde el Plan Común no cuenta como cambio.",
    nivel: "no_aun",
    significado: "Aún no es útil: los cambios de programa son pocos y difíciles de anticipar. Con los datos de ingreso, ningún modelo supera con claridad la tasa histórica del programa, y el pronóstico por programa y facultad no es confiable.",
    resumen: "Aún no es útil: los cambios de programa son pocos y difíciles de anticipar.",
    base: (t) => `En el período evaluado cambió de programa ${t} estudiantes`,
    eventoPasado: "cambiaron de programa",
    sujeto: "estudiantes",
  },
  t5: {
    tema: "Eliminación académica",
    pregunta: "¿Qué estudiantes serán eliminados por razones académicas en los dos semestres siguientes?",
    quienes: "Los mismos estudiantes de la tarea de cambio de programa: matriculados al terminar el primer o el segundo año.",
    nivel: "cautela",
    significado: "El modelo detecta bien a quienes tienen más riesgo, gracias al rendimiento académico ya observado. Pero desde 2024 el registro de eliminaciones está incompleto, así que las cifras recientes pueden quedar subestimadas.",
    resumen: "Detecta bien el riesgo, pero desde 2024 el registro de eliminaciones está incompleto.",
    base: (t) => `En el período evaluado recibió eliminación académica ${t} estudiantes`,
    eventoPasado: "fueron eliminados",
    sujeto: "estudiantes",
  },
  t6: {
    tema: "Postgrado en la UCN",
    pregunta: "¿Cuánto tarda en matricularse en un postgrado de la UCN quien egresó del pregrado?",
    quienes: "Personas que egresaron del pregrado (cohortes 2015 en adelante) y aún no tenían matrícula de postgrado.",
    nivel: "no_aun",
    significado: "Es un análisis exploratorio: hay muy pocos casos para sacar conclusiones firmes, y solo se ve el postgrado de la UCN, no el que se estudia en otras instituciones. A 1 año el perfil de ingreso ayuda algo; a 2 años el resultado no es concluyente.",
    resumen: "Es exploratorio: hay muy pocos casos para sacar conclusiones firmes.",
    base: (t) => `En el período observado se matriculó en un postgrado UCN ${t} egresados`,
    eventoPasado: "se matricularon en postgrado",
    sujeto: "egresados",
  },
};

export const SEMAFORO: Record<NivelSemaforo, { titulo: string; color: string; ayuda: string }> = {
  usable: { titulo: "Útil", color: "#6fae86", ayuda: "El resultado es sólido para usar a nivel de conjuntos." },
  cautela: { titulo: "Útil con cautela", color: "#d1a84b", ayuda: "Sirve, pero con límites que conviene conocer antes de citarlo." },
  no_aun: { titulo: "Aún no es útil", color: "#d2705f", ayuda: "Todavía es exploratorio: no recomendado para decidir." },
};

/** Nivel del semáforo, derivado del estado exportado de la tarea y de su lectura en los informes. */
export function nivelTarea(tarea: TareaId, estado: EstadoTarea): NivelSemaforo {
  const base = FICHA_SIMPLE[tarea].nivel;
  if (estado === "exploratorio") return "no_aun";
  if (estado === "dato_en_revision" && base === "usable") return "cautela";
  return base;
}

// ---------------------------------------------------------------------------
// Cortes «k»
// ---------------------------------------------------------------------------
export interface TextoCorte { selector: string; frase: string }

const CORTES: Partial<Record<TareaId, Record<number, TextoCorte>>> = {
  t1: {
    1: { selector: "k = 1 · primer semestre", frase: "k = 1 · al terminar el primer semestre: se mira a cada estudiante con su primer semestre ya cerrado y se estima si seguirá matriculado un año después." },
    2: { selector: "k = 2 · primer año", frase: "k = 2 · al terminar el primer año (dos semestres): se mira a cada estudiante con su primer año ya cerrado y se estima si seguirá matriculado un año después." },
    4: { selector: "k = 4 · segundo año", frase: "k = 4 · al terminar el segundo año (cuatro semestres): se mira a cada estudiante con dos años cerrados y se estima si seguirá matriculado un año después." },
  },
  t3: {
    0: { selector: "k = 0 · al ingreso", frase: "k = 0 · al ingresar: solo se conoce el perfil de ingreso, aún no hay notas." },
    2: { selector: "k = 2 · primer año", frase: "k = 2 · tras el primer año (dos semestres): se suma lo que el estudiante rindió en su primer año." },
    4: { selector: "k = 4 · segundo año", frase: "k = 4 · tras el segundo año (cuatro semestres): se suma lo que el estudiante rindió en dos años." },
  },
  t4: {
    2: { selector: "k = 2 · primer año", frase: "k = 2 · al terminar el primer año (dos semestres): se estima qué ocurrirá en los dos semestres siguientes." },
    4: { selector: "k = 4 · segundo año", frase: "k = 4 · al terminar el segundo año (cuatro semestres): se estima qué ocurrirá en los dos semestres siguientes." },
  },
};
CORTES.t5 = CORTES.t4;

const SIN_CORTE: Partial<Record<TareaId, string>> = {
  t2: "No hay cortes por año: cada ramo se evalúa antes de que comience el semestre en que se cursa.",
  t6: "No hay corte «k»: se mira a quienes ya egresaron y se cuenta el tiempo que pasa desde el egreso.",
};

/** Texto de un corte «k» (el mismo en el selector, la tarjeta y la página). */
export function textoCorte(tarea: TareaId, k: number): TextoCorte | null {
  const t = CORTES[tarea]?.[k];
  return t ?? (CORTES[tarea] ? { selector: `k = ${k}`, frase: `k = ${k} · tras ${k} semestres.` } : null);
}
export const textoSinCorte = (tarea: TareaId): string | null => SIN_CORTE[tarea] ?? null;

/** Etiqueta corta del corte para tarjetas y subtítulos («k = 1 · primer semestre»); vacía si la tarea no usa «k». */
export function etiquetaCorte(tarea: TareaId, k: number): string {
  return textoCorte(tarea, k)?.selector ?? "";
}

/** El momento en que se mide, en palabras («Se mide al terminar el primer semestre»); vacía si la tarea no usa «k». Sin «k = 1 ·». */
export function corteEnPalabras(tarea: TareaId, k: number): string {
  const sel = textoCorte(tarea, k)?.selector;
  if (!sel) return "";
  if (k === 0) return "Se mide al ingresar, antes de que haya notas";
  const momento = sel.replace(/^k = \d+( · )?/, "");
  return momento ? `Se mide al terminar el ${momento}` : `Se mide tras ${k} semestres`;
}

// ---------------------------------------------------------------------------
// Evaluaciones (variantes de una misma tarea)
// ---------------------------------------------------------------------------
export const ETIQUETA_EVALUACION: Record<string, string> = {
  base: "Evaluación histórica (2022-2023)",
  beneficios: "Con beneficios estudiantiles (ensayo, no adoptado)",
  beneficios_corte: "Modelo oficial desde la cohorte 2024 (con beneficios al corte)",
  extension_k4: "Extensión a dos años (k = 4)",
  actual: "Eliminación registrada (como hoy)",
  efectiva: "Eliminación efectiva (sin contar reintegros)",
  sin_dudosos: "Sin los años con registro dudoso",
  h2: "A 1 año del egreso",
  h4: "A 2 años del egreso",
};

/** Una línea que dice qué cambia en cada evaluación; solo se muestra cuando hay más de una. */
export const AYUDA_EVALUACION: Record<string, string> = {
  base: "Es la evaluación principal: el modelo se prueba con cohortes que nunca usó para aprender.",
  beneficios: "Prueba de agregar becas y gratuidad. Para el primer semestre no se puede adoptar, porque esa información no estaba completa en el momento del corte.",
  beneficios_corte: "Es el modelo que se usa para las cohortes desde 2024: incluye los beneficios que tenía cada estudiante justo al terminar el semestre.",
  extension_k4: "Mira dos años de estudios en vez de uno; es una extensión secundaria.",
  actual: "Cuenta la eliminación tal como está registrada hoy.",
  efectiva: "No cuenta a quienes fueron eliminados y luego reintegrados.",
  sin_dudosos: "Deja fuera los años recientes en que el registro de eliminaciones está incompleto.",
  h2: "Mira si la persona se matricula en un postgrado UCN dentro del primer año tras egresar.",
  h4: "Mira dentro de los dos primeros años tras egresar; hay muy pocos casos y el resultado no es concluyente.",
};

export const etiquetaEvaluacion = (variante: string, etiquetaServidor?: string): string =>
  ETIQUETA_EVALUACION[variante] ?? (etiquetaServidor || variante);

/** La variante «modelo oficial desde la cohorte 2024» se señala como el modelo en uso. */
export const ES_MODELO_EN_USO = (variante: string) => variante === "beneficios_corte";

// ---------------------------------------------------------------------------
// Frases del resultado
// ---------------------------------------------------------------------------
export const unaDeCada = (tasa: number | null | undefined): string | null => {
  if (tasa == null || !(tasa > 0)) return null;
  const n = Math.round(1 / tasa);
  return n <= 1 ? "casi todos" : `1 de cada ${n.toLocaleString("es-CL")}`;
};
const deCada10 = (v: number) => `${coma(v * 10, 1)} de cada 10`;

export interface FrasesResultado {
  /** La base: cuánto ocurre hoy, en palabras. */
  base: string | null;
  /** Qué tan bien funciona el modelo, en una o dos frases. */
  titular: string | null;
  /** Segunda frase, si los datos la permiten. */
  complemento: string | null;
  /** Qué se comparó (para no confundir al lector). */
  nota: string | null;
}

const valor = (m: ModeloTarea | undefined, id: string) => m?.metricas[id]?.valor ?? null;

/** Construye las frases del resultado de una vista solo con los datos que la vista trae. */
export function frasesResultado(
  tarea: TareaId, vista: VistaTarea, modelos: readonly ModeloTarea[], particiones: readonly ParticionTarea[],
): FrasesResultado {
  const ficha = FICHA_SIMPLE[tarea];
  const enVista = modelos.filter((m) => m.variante === vista.variante && m.corte_k === vista.corte_k);
  const cons = enVista.find((m) => m.modelo === vista.conservado_modelo);
  const ref = enVista.find((m) => m.modelo === vista.referencia_modelo);
  const prueba = particiones.find((p) => p.variante === vista.variante && p.corte_k === vista.corte_k && (p.particion === "test" || p.particion === "todas"));
  const tasa = unaDeCada(prueba?.tasa);
  const base = tasa ? `${ficha.base(tasa)}.` : null;

  if (tarea === "t3") {
    const c = valor(cons, "c_12");
    if (c == null) return { base, titular: null, complemento: null, nota: null };
    const cr = valor(ref, "c_12");
    return {
      base,
      titular: `Al comparar a dos estudiantes, el modelo anticipa correctamente a cuál egresa primero en ${deCada10(c)} comparaciones.`,
      complemento: cr != null ? `Una regla simple basada solo en el programa acierta ${deCada10(cr)}; al azar sería 5 de cada 10.` : "Al azar acertaría 5 de cada 10.",
      nota: "Es una medida de orden (C a 12 semestres): no dice cuántos semestres tardará cada persona.",
    };
  }
  if (tarea === "t2") {
    const r1 = valor(cons, "recall_at_1");
    if (r1 == null) return { base, titular: null, complemento: null, nota: null };
    const rr = valor(ref, "recall_at_1");
    return {
      base,
      titular: `Cuando un estudiante cursa varios ramos y reprueba alguno, el modelo ubica ese ramo como el de mayor riesgo en ${deCada10(r1)} casos.`,
      complemento: rr != null ? `La regla simple (tasa histórica del curso) lo logra en ${deCada10(rr)}.` : null,
      nota: null,
    };
  }
  const rec = valor(cons, "recall_10");
  const pre = valor(cons, "precision_10");
  if (rec == null) return { base, titular: null, complemento: null, nota: null };
  const refRec = valor(ref, "recall_10");
  return {
    base,
    titular: `Si la DAI revisa al 10 % de ${ficha.sujeto} con mayor riesgo, encuentra a ${deCada10(rec)} de quienes ${ficha.eventoPasado}.`,
    complemento: [
      pre != null ? `De cada 10 personas revisadas, ${coma(pre * 10, 1)} efectivamente ${ficha.eventoPasado}.` : null,
      refRec != null ? `Con la tasa histórica del programa se encontraría a ${deCada10(refRec)}; al azar, 1 de cada 10.` : "Al azar se encontraría a 1 de cada 10.",
    ].filter(Boolean).join(" "),
    nota: null,
  };
}

// ---------------------------------------------------------------------------
// Glosario del detalle técnico
// ---------------------------------------------------------------------------
/** Una sola frase para todas las pantallas que cuentan «eliminados» (Histórico y Cohortes): solo razones académicas. */
const FRASE_ELIMINADOS =
  "«Fueron eliminados» cuenta solo las eliminaciones académicas; los cierres administrativos (no inscribe asignaturas, egresado sin titularse) cuentan en «Dejaron la UCN».";

export const GLOSARIO: readonly { termino: string; definicion: string }[] = [
  { termino: "k", definicion: "Momento de la trayectoria en que se hace la predicción, contado en semestres desde el ingreso (k = 1: tras el primer semestre; k = 2: tras el primer año)." },
  { termino: "Conjunto de prueba", definicion: "Los casos más recientes, que el modelo nunca vio para aprender ni para elegirse. Es la forma honesta de medir cuánto acierta." },
  { termino: "Intervalo del 95 %", definicion: "Rango en que probablemente está el valor real. Si el intervalo de una diferencia incluye el cero, no se puede asegurar que haya mejora." },
  { termino: "AP (precisión promedio)", definicion: "Qué tan arriba quedan, en la lista ordenada por riesgo, las personas que sí tuvieron el evento. Más alto es mejor; se lee frente a la referencia." },
  { termino: "ROC-AUC", definicion: "Probabilidad de que el modelo ponga a una persona que tuvo el evento por encima de otra que no. 0,5 es azar; 1 es perfecto." },
  { termino: "Brier", definicion: "Error promedio de las probabilidades que entrega el modelo. Menor es mejor." },
  { termino: "ECE", definicion: "Cuánto se alejan las probabilidades del modelo de lo que realmente ocurrió. Menor es mejor." },
  { termino: "C(12)", definicion: "Entre dos estudiantes, probabilidad de ordenar bien a cuál egresa primero, a 12 semestres desde el ingreso. 0,5 es azar; 1 es perfecto." },
  { termino: "IBS", definicion: "Error de las probabilidades a lo largo de todo el tiempo de seguimiento. Menor es mejor." },
  { termino: "Diferencia pareada", definicion: "Comparación de dos modelos sobre exactamente los mismos casos; es la forma válida de decir si uno mejora a otro." },
  { termino: "Escalera de ablación", definicion: "Serie de modelos que van sumando información (primero el perfil de ingreso, luego el rendimiento académico, luego la secuencia por semestre), para ver qué aporta cada paso." },
  { termino: "Recall al 10 %", definicion: "De todas las personas que tuvieron el evento, qué fracción queda dentro del 10 % con mayor riesgo." },
  { termino: "Precisión al 10 %", definicion: "Dentro del 10 % con mayor riesgo, qué fracción efectivamente tuvo el evento." },
];

// ---------------------------------------------------------------------------
// Encabezado del módulo y acciones de la página (enlace a la vista, imprimir). Pensado para quien decide: qué responde, no cómo.
// ---------------------------------------------------------------------------
export const ENCABEZADO_NEURAL = {
  titulo: "Trayectorias estudiantiles",
  bajada:
    "Dónde y cuándo se pierden estudiantes de pregrado de la UCN, qué se espera para las cohortes actuales y cuánto confiar en cada cifra. " +
    "Son cifras de conjuntos: no se muestran nombres, RUT ni listas de estudiantes.",
  comoLeerla: "Cómo leerla",
} as const;

export const ACCIONES_NEURAL = {
  etiqueta: "Acciones de la página",
  copiarEnlace: "Copiar enlace a esta vista",
  enlaceCopiado: "Enlace copiado.",
  enlaceNoCopiado: "No se pudo copiar. Copia la dirección desde la barra del navegador.",
  imprimir: "Imprimir o guardar en PDF",
  impresoEl: "Impreso el {fecha}",
  publicadoEl: "Datos publicados el {fecha}",
} as const;

// ---------------------------------------------------------------------------
// Propósito de cada pestaña (una frase) y cómo leerla. Un solo lugar para que el texto no se repita ni se contradiga.
// ---------------------------------------------------------------------------
export interface PropositoVista { proposito: string; leer: string }

export const PROPOSITO_PESTANA = {
  historico: {
    proposito: "Muestra, en cantidades de estudiantes, lo que ya ocurrió: en qué semestre se pierden, cuántos siguieron, cuántos fueron eliminados y cuánto habría ayudado usar el modelo.",
    leer: "Cada bloque responde una pregunta, trae un número clave y una línea «Cómo usarlo». Elige una facultad, y luego un programa, para ver solo sus estudiantes.",
  },
  proyeccion: {
    proposito: "Muestra, en cantidades de estudiantes actuales, quiénes están cerca de la eliminación por reprobaciones, cuántos se espera que continúen, cuántos podrían ser eliminados y cuántos podrían egresar.",
    leer: "Las proyecciones (continuidad, eliminación y egreso) son un rango («entre … y …») con su fecha de corte, no un número exacto: el rango incluye el error que el modelo tuvo en generaciones pasadas, y como son pocas es aproximado (no una garantía exacta del 95 %); el bloque del umbral es un conteo de hoy, no una proyección. Cada total indica de cuántos estudiantes sale, y los grupos de menos de 10 llevan la marca «pocos casos»; nunca se señala a un estudiante.",
  },
  modelos: {
    proposito: "Muestra qué tan bien pueden los modelos anticipar seis situaciones de la trayectoria de los estudiantes de pregrado y si ya sirven para apoyar decisiones.",
    leer: "Empieza por el semáforo de cada tarea: «Útil» se puede usar, «Útil con cautela» se cita con sus límites y «Aún no es útil» es solo exploratorio.",
  },
  facultad: {
    proposito: "Aquí se mide el modelo, no la historia: para cada tarea, qué porcentaje de estudiantes de una facultad o de un programa vivió la situación y cuánto lo anticipó el modelo. Para ver la historia de una facultad, usa Histórico.",
    leer: "Compara «Lo que ocurrió» con «Lo que anticipó el modelo»: si se parecen, el modelo describe bien a la facultad o al programa. Son porcentajes de conjuntos, nunca de personas.",
  },
  cohortes: {
    proposito: "Muestra qué pasó con cada generación de ingreso de un programa: cuántos siguen tras el primer año y cuántos se titulan a tiempo.",
    leer: "Busca o elige un programa; cada fila es una generación. «En curso» significa que aún no pasa el tiempo para saberlo, no que el resultado sea cero.",
  },
  traslados: {
    proposito: "Muestra cuántos estudiantes pasan de un programa de pregrado a otro y qué programas ganan o pierden estudiantes con esos movimientos.",
    leer: "Mira primero el balance por programa: un neto positivo (azul) recibe más de lo que pierde; uno negativo (naranjo) pierde más de lo que recibe.",
  },
  calidad: {
    proposito: "Indica si los datos que alimentan el módulo están completos y consistentes, y qué límites tienen.",
    leer: "Si todos los chequeos están aprobados no hay nada que hacer; las tablas técnicas están plegadas para quien las necesite.",
  },
} as const satisfies Record<string, PropositoVista>;

export const PROPOSITO_MODELOS = {
  panorama: "Las seis preguntas que se probaron, cada una con su semáforo. Entra a una tarea para ver el detalle.",
  tareas: "Una tarea a la vez: qué responde, qué tan bien lo hace el modelo y cómo le va a cada programa y facultad.",
  gru: "Explicación técnica de cómo funciona esta red; no hace falta para leer los resultados.",
  graphsage: "Explicación técnica de cómo funciona esta red; no hace falta para leer los resultados.",
  mlp: "Explicación técnica de cómo funciona esta red; no hace falta para leer los resultados.",
  catboost: "Explicación técnica del modelo de árboles con el que se comparan las redes; no hace falta para leer los resultados.",
} as const;

// ---------------------------------------------------------------------------
// Términos del módulo. Se usan siempre con el mismo sentido en todas las pestañas.
// ---------------------------------------------------------------------------
export const TERMINOS_MODULO: readonly { termino: string; definicion: string }[] = [
  { termino: "Egreso", definicion: "Terminar el plan de estudios. Es el evento de la tarea «Tiempo hasta el egreso»." },
  { termino: "Titulación", definicion: "Obtener el título, algún tiempo después del egreso. Es lo que mide la pestaña «Cohortes»; no es lo mismo que egresar." },
  { termino: "No continuidad", definicion: "No seguir matriculado en la UCN el año siguiente. No equivale a deserción: incluye traslados a otras instituciones, abandonos sin registro y errores de registro." },
  { termino: "Cohorte", definicion: "Generación: las personas que ingresaron a un programa en el mismo período." },
  { termino: "Traslado", definicion: "Paso de una persona de un programa de pregrado a otro de la UCN." },
  { termino: "Tarea (T1 a T6)", definicion: "Cada una de las seis preguntas que se probaron con los modelos: continuidad, aprobación de ramos, egreso, cambio de programa, eliminación y postgrado." },
  { termino: "k", definicion: "Momento en que se hace la estimación, contado en semestres desde el ingreso (k = 2 es al terminar el primer año)." },
  { termino: "Semáforo", definicion: "Juicio de utilidad de cada tarea: «Útil», «Útil con cautela» o «Aún no es útil». Siempre se muestra con texto, no solo con color." },
  { termino: "Datos agregados", definicion: "Cifras de grupos, siempre con el número de personas de que salen. Un grupo de menos de 10 se muestra con la marca «pocos casos»; no hay listas ni predicciones sobre una persona." },
];

// ---------------------------------------------------------------------------
// Códigos internos de decisiones y preguntas (P58, D113…): no se muestran en el texto ejecutivo.
// ---------------------------------------------------------------------------
const COD = "[PD]\\d{1,3}";
const RE_PAREN = new RegExp(`\\s*\\((?:DAI,\\s*)?${COD}(?:\\s*(?:,|y|;)\\s*${COD})*\\)`, "g");
const RE_INICIO = new RegExp(`(^|[.;]\\s+)${COD}(?:\\s*(?:,|y)\\s*${COD})*:\\s*`, "g");
const RE_REGLA = new RegExp(`\\bregla ${COD}\\b`, "g");
const RE_SUELTO = new RegExp(`(?:,\\s*|\\s+(?:por|según|de)\\s+|\\s+)${COD}\\b`, "g");

/** Quita las referencias internas (P58, D113, «regla D47») de un texto para el lector no técnico. */
export function limpiarCodigos(texto: string): string {
  const limpio = texto
    .replace(RE_PAREN, "")
    .replace(RE_INICIO, "$1")
    .replace(RE_REGLA, "regla institucional")
    .replace(RE_SUELTO, "")
    .replace(/\s+([.,;:])/g, "$1")
    .replace(/\s{2,}/g, " ")
    .trim();
  // Si se quitó el código del inicio de una frase, la frase sigue empezando con mayúscula.
  return limpio === texto ? limpio : limpio.replace(/(^|[.!?]\s+)([a-záéíóúñ])/g, (_m, a: string, b: string) => a + b.toUpperCase());
}

// ---------------------------------------------------------------------------
// Vista por facultad
// ---------------------------------------------------------------------------
/** Qué se cuenta en cada tarea, en una frase corta y con el mismo verbo en todas las pestañas. */
export const EVENTO_FACULTAD: Record<TareaId, { evento: string; unidad: string; cabecera: string }> = {
  t1: { evento: "estudiantes que no siguen matriculados en la UCN al año siguiente", unidad: "estudiantes", cabecera: "No continúan" },
  t2: { evento: "ramos cursados que se reprueban", unidad: "ramos cursados", cabecera: "Reprueban el ramo" },
  t3: { evento: "estudiantes que egresan", unidad: "estudiantes", cabecera: "Egresan" },
  t4: { evento: "estudiantes que cambian de programa en los dos semestres siguientes", unidad: "estudiantes", cabecera: "Cambian de programa" },
  t5: { evento: "estudiantes eliminados por razones académicas en los dos semestres siguientes", unidad: "estudiantes", cabecera: "Son eliminados" },
  t6: { evento: "egresados que se matriculan en un postgrado de la UCN", unidad: "egresados", cabecera: "Cursan postgrado UCN" },
};

/** Marca de los grupos pequeños y formato de las métricas con intervalo (todo el módulo usa estos textos). */
export const POCOS_CASOS_TEXTOS = {
  etiqueta: "pocos casos",
  ayuda: "Menos de 10 casos: la cifra es real, pero cambia mucho con una sola persona.",
  leyendaTabla: "«Pocos casos»: el grupo tiene menos de 10 {unidad}; la cifra se muestra, pero es poco estable.",
  leyendaGrafico: "Más claro = pocos casos, menos de 10 {unidad}. Al tocar o pasar el cursor por una barra o un punto, el detalle dice «pocos casos».",
  noCalculable: "no calculable",
  intervalo: "Entre paréntesis va el intervalo de 95 %: el rango en que razonablemente cae la cifra dado el tamaño del grupo.",
} as const;

/** Textos de «Por programa y por facultad» y de la pestaña por facultad (los números salen siempre de los datos). */
export const GRUPOS_TEXTOS = {
  sub: "Cómo le fue a cada grupo. Se muestran todos, de cualquier tamaño: cada cifra trae el número de personas de que sale y los grupos de menos de 10 llevan la marca «pocos casos». Entre paréntesis va el intervalo de 95 %.",
  t6: "En postgrado cada fila suma las unidades de validación y de prueba de los egresados (no a toda la población), y «lo que anticipó el modelo» es el riesgo esperado del modelo conservado; no es la incidencia observada de todos los egresados.",
  niveles: {
    programa: "Por programa", facultad: "Por facultad", nivel_postgrado: "Por nivel de postgrado",
    sexo: "Por sexo", via: "Por vía de ingreso", tipo_colegio: "Por tipo de colegio",
  },
  columnaNivel: {
    programa: "Programa", facultad: "Facultad", nivel_postgrado: "Nivel",
    sexo: "Sexo", via: "Vía de ingreso", tipo_colegio: "Tipo de colegio",
  },
  vacio: "Con este nivel y esta vista no hay grupos.",
  grupos: "{n} grupos en esta vista; se muestran todos.",
  recortado: "El gráfico muestra los {max} grupos más grandes; la tabla lista todos ({n}).",
  notas: "Cómo leer estas cifras",
} as const;

/** Momento de la estimación en palabras simples («al terminar el primer año»). */
export function momentoSimple(tarea: TareaId, variante: string, k: number): string {
  if (tarea === "t2") return "antes de cada semestre";
  if (tarea === "t6") return variante === "h4" ? "a 2 años del egreso" : "a 1 año del egreso";
  if (k === 0) return "al ingresar";
  if (k === 1) return "al terminar el primer semestre";
  if (k === 2) return "al terminar el primer año";
  if (k === 4) return "al terminar el segundo año";
  return `tras ${k} semestres`;
}

/** Cómo se dice la diferencia entre lo anticipado y lo ocurrido, en puntos porcentuales. */
export function lecturaBrecha(esperada: number, observada: number): string {
  const d = (esperada - observada) * 100;
  if (Math.abs(d) < 0.5) return "prácticamente lo mismo que ocurrió";
  return `${coma(Math.abs(d), 1)} puntos ${d > 0 ? "más" : "menos"} que lo ocurrido`;
}

// ---------------------------------------------------------------------------
// Selector en cascada (Toda la UCN → facultad → programa), compartido por «Histórico» y «Proyecciones»
// ---------------------------------------------------------------------------
export const SELECTOR_TEXTOS = {
  etiqueta: "Elegir población",
  facultad: "Facultad",
  programa: "Programa",
  todaFacultad: "Toda la facultad",
  buscador: "Buscar facultad o programa",
  buscadorAyuda: "Escriba al menos 2 caracteres: nombre o código",
  buscadorCargando: "Cargando…",
  buscadorFacultad: "Facultad",
  buscadorUnResultado: "1 resultado",
  buscadorResultados: "{n} resultados",
  buscadorSinResultados: "Sin coincidencias para «{texto}»",
  buscadorMas: "y {n} más; escriba más caracteres",
  sinDatosFacultad: "{facultad} no tiene datos en esta pestaña: se muestra Toda la UCN. Tu elección de facultad se conserva para la otra pestaña.",
  sinDatosProgramaUcn: "{programa} no tiene datos en esta pestaña: se muestra Toda la UCN. Tu elección de programa se conserva para la otra pestaña.",
  sinDatosPrograma: "{programa} no tiene datos en esta pestaña: se muestra la facultad completa. Tu elección de programa se conserva para la otra pestaña.",
  /** Una línea arriba de las pestañas que no usan la población elegida (solo con una población distinta de Toda la UCN). */
  seccionSinPoblacion: "Esta sección no cambia con la población elegida.",
} as const;

// ---------------------------------------------------------------------------
// Pestaña «Traslados»: con una facultad elegida el resumen cuenta los traslados que salen de ella o llegan a ella
// ---------------------------------------------------------------------------
export const TRASLADOS_TEXTOS = {
  /** Regla de conteo de una facultad, junto al resumen. */
  reglaFacultad: "Con {facultad} elegida se cuentan los traslados que salen de la facultad o llegan a ella. Los que ocurren entre dos programas de la misma facultad se cuentan una sola vez y se listan aparte.",
  indicadorTraslados: "que salen de la facultad o llegan a ella",
  tituloBalance: "Balance de {facultad}",
  subBalance: "Ganados: personas que llegan desde otras facultades. Perdidos: personas que se van a otras facultades. Neto = ganados − perdidos. Los traslados entre programas de la misma facultad no entran en estas cifras.",
  ganados: "Ganados",
  ganadosDetalle: "desde otras facultades",
  perdidos: "Perdidos",
  perdidosDetalle: "hacia otras facultades",
  neto: "Neto",
  netoSinEleccion: "Neto sin elección",
  sinEleccion: "sin elección",
  internos: "Entre sus programas",
  internosDetalle: "dentro de la facultad",
  tituloInternos: "Traslados entre programas de la facultad",
  subInternos: "Se cuentan una vez en el resumen; aquí se listan aparte porque no cambian el balance de la facultad.",
  internosVacio: "Con estos filtros no hay traslados entre programas de esta facultad.",
  balanceProgramas: "Balance por programa de la facultad",
  subBalanceProgramas: "Ganados: personas que llegan desde otro programa, de esta u otra facultad. Perdidos: personas que se van a otro programa. Neto = ganados − perdidos.",
  programaElegido: "Programa elegido en el módulo; se mantiene en las demás pestañas. Abajo se muestran solo sus flujos.",
  soloUcn: "Las demás secciones solo están disponibles para toda la UCN o para una facultad.",
} as const;

// ---------------------------------------------------------------------------
// Pestañas «Cohortes» y «Modelo por facultad»: avisos cuando la selección compartida no calza con lo que la pestaña trae
// ---------------------------------------------------------------------------
export const COHORTES_TEXTOS = {
  elige: "Elige un programa",
  eligeAyuda: "Busca el programa por nombre o código, o elige una facultad y luego uno de sus programas, para ver sus cohortes.",
  eligeDeFacultad: "Elegiste {facultad}: falta elegir uno de sus programas para ver sus cohortes.",
  sinDatosFacultad: "{facultad} no tiene programas con cohortes en esta pestaña. Tu elección de facultad se conserva para las otras pestañas.",
  sinDatosPrograma: "{programa} no tiene cohortes en esta pestaña. Tu elección de programa se conserva para las otras pestañas.",
  otrosProgramas: "Otros programas",
  verTraslados: "Ver los traslados de este programa →",
  verDatos: "Ver los datos",
  grafico: {
    desde: 2015,
    sub: "Cada grupo de barras es el año de ingreso (desde 2015; las anteriores están en la tabla). Se cuenta a quienes siguen tras el primer año y a quienes se titulan dentro de la duración del plan o con uno o dos años más.",
    series: ["Ingresaron", "Siguen tras el 1.er año", "Titulados en la duración del plan", "… con 1 año más", "… con 2 años más"],
    ejeY: "Personas",
    enCurso: "en curso",
    sinDato: "sin dato",
    notaEnCurso: "Las barras que faltan están «en curso»: aún no pasa el tiempo para saberlo.",
    descripcion: "Personas por año de ingreso: ingresaron, siguen tras el primer año y titulados en la duración del plan, con un año más y con dos años más.",
    aria: "Barras agrupadas por año de ingreso; el detalle de cada año muestra cuántas personas hay y qué porcentaje de las que ingresaron.",
    delTotal: "de {n} ingresaron",
  },
} as const;

export const FACULTAD_TEXTOS = {
  sinDatosUcn: "Toda la UCN no se ve en esta pestaña: aquí el modelo se mide por facultad o por programa. Se muestra {otra}; elige otra arriba.",
  sinDatosFacultad: "{facultad} no tiene cifras por facultad en esta pestaña: se muestra {otra}. Tu elección se conserva para las otras pestañas.",
  sinDatosPrograma: "{programa} no está en esta pestaña; se muestra {otro}. Tu elección se conserva para las otras pestañas.",
  programaAFacultad: "{programa} no está en esta pestaña; se muestra su facultad, {facultad}. Tu elección se conserva para las otras pestañas.",
} as const;

// ---------------------------------------------------------------------------
// Modelo visible en cada conclusión (el código T1–T6 solo aparece en la etiqueta, junto al nombre de la tarea)
// ---------------------------------------------------------------------------
export const MODELO_TEXTOS = {
  observado: "Dato observado, sin modelo",
  corte: "corte al {corte}",
  usado: "Modelo usado",
  usados: "Modelos usados ({n})",
  noCambia: "Describe cómo decide el modelo: no cambia con la población elegida.",
  comoSeCalculo: "Cómo se calculó",
  poblacion: "Población",
  particion: "Partición",
  calculo: "Cálculo",
  modelo: "Modelo",
  tipos: {
    esperado: "Esperado: lo que el modelo anticipaba para casos que no vio al entrenarse, frente a lo ocurrido.",
    proyeccion: "Proyección: el modelo aplicado a los estudiantes actuales al cierre del corte.",
  },
  columna: "Modelo",
} as const;

// ---------------------------------------------------------------------------
// Pestaña «Histórico»: texto de cada bloque (los números salen siempre de los datos, nunca de aquí)
// ---------------------------------------------------------------------------
/** Shown next to every yearly academic-elimination figure from 2024 on: the drop is the change of rules of the 2024 regulation (Decreto 64/2024), not a missing record. */
export const REGLAMENTO_2024_TEXTOS = {
  transicion:
    "Desde junio de 2024 rige un nuevo reglamento de pregrado (Decreto 64/2024). Entre 2024-2 y 2025-1 casi no se registraron eliminaciones académicas mientras se aplicaba el cambio; la cifra no es comparable con años anteriores.",
  nuevo:
    "Desde 2025-2 las eliminaciones siguen el reglamento de 2024, que da hasta una cuarta oportunidad y una alerta previa. Son menos que antes por el cambio de reglas, no por falta de registro.",
  umbralLetraC: "Incluye la letra c del Art. 46: reprobar una asignatura en cuarta oportunidad.",
  umbralAlerta: "{n} están en alerta académica (Art. 45) por lo ocurrido en 2026-1; esta cifra se superpone con las anteriores.",
  ajuste: "Algunas estimaciones se ajustaron al reglamento nuevo con lo observado en 2025-2 y comprobado en 2026-1.",
  /** Title of the badge next to the expected eliminations of a generation (the model learned the old rules). */
  orientativoTitulo: "El modelo aprendió con las reglas anteriores al reglamento de 2024, que cambió las causales de eliminación.",
} as const;

export const HISTORICO_TEXTOS = {
  leyenda: "Cada cifra indica de cuántos estudiantes sale; los grupos de menos de 10 llevan la marca «pocos casos».",
  noDisponible: "Aún no hay datos de esta vista. Cuando se carguen, aparecerán aquí.",
  poblacion: {
    semestres: "Datos: los mismos ingresos del embudo, generaciones {cohortes}, con {anios} años de seguimiento.",
    modelo: "Datos: cohortes {cohortes}, evaluadas por el modelo sin haberlas visto al entrenarse.",
    eliminados: "Datos: años {anios}, todas las cohortes de pregrado.",
    primerSemestre: "Datos: cohortes {cohortes}, seguidas hasta el año siguiente.",
  },
  sinDatos: "Este grupo no tiene datos para este bloque.",
  semestres: {
    titulo: "¿En qué semestre se pierden más estudiantes?",
    definicion:
      "Cada barra es un semestre desde el ingreso (el 1.º es el de ingreso). Se mira a los ingresos de las generaciones {cohortes}, que ya tienen {sem} semestres cerrados, y se cuenta en qué semestre dejaron la carrera, como porcentaje del total de ingresos. «Se cambia de carrera» es quien siguió en otra carrera o sede de la UCN; «eliminado» es quien terminó con el estado Eliminado por una causa académica; «deja la UCN» es cualquier otra salida definitiva (renuncia, no continuidad, ausencia prolongada o un cierre administrativo como no inscribir asignaturas). Quien egresó no se cuenta como baja. Las tres salidas suman las bajas del embudo.",
    medida: "Semestre en que se registró la salida definitiva",
    medidaNota: "Ese semestre puede ser posterior al último en que la persona estuvo matriculada, así que estas cifras no son la retención del 2.º año.",
    salidasPrimerAnio: "{a} de {b} salidas registradas ocurren en el primer año (semestres 1 y 2)",
    sinDesglose: "Este documento no separa el cambio de carrera de las demás salidas: todo aparece como «deja la UCN».",
  },
  siguieron: {
    titulo: "¿Cuántos pasaron al año siguiente?",
    definicion:
      "Estudiantes de las cohortes {cohortes} que terminaron su primer semestre; «siguió» quien seguía matriculado un año después. Son cohortes que el modelo nunca vio al entrenarse. «El modelo esperaba» es la suma de las probabilidades que dio a cada estudiante.",
    leyendaUcn: "Por facultad: ● ocurrió · ○ el modelo esperaba",
    leyendaFiltro: "Todas las facultades de la UCN; se resalta la del grupo elegido: ● ocurrió · ○ el modelo esperaba",
    descripcionUcn: "Porcentaje que siguió, ocurrido y esperado por el modelo, en cada facultad.",
    descripcionFiltro: "Porcentaje que siguió, ocurrido y esperado por el modelo, en todas las facultades de la UCN; se resalta la del grupo elegido.",
    comoUsar:
      "Si el punto lleno queda lejos del vacío, el modelo se equivoca en esa facultad: conviene mirar su detalle antes de usarlo allí.",
  },
  eliminados: {
    titulo: "¿Cuántos fueron eliminados por razones académicas cada año?",
    definicion:
      "Cuenta, por año calendario, a las personas de pregrado que tuvieron su primera eliminación académica ese año (tercera oportunidad, segunda oportunidad, falta de avance o varias causas académicas a la vez). Cada persona cuenta una sola vez en toda la serie, en el año de su primera eliminación académica. Los cierres administrativos (no inscribe asignaturas, egresado sin titularse) se informan aparte y no entran en el porcentaje. El porcentaje divide por las personas matriculadas ese año en algún semestre regular, más quienes fueron eliminadas. Las barras reparten las eliminaciones académicas del año del resumen según la causa del reglamento, y suman su total. No hay un indicador oficial de eliminados: la cifra oficial que se compara es la matrícula de pregrado.",
    claveAnio: "personas de pregrado con su primera eliminación académica en {anio}",
    notaParcial: "{anio}: solo está cerrado el 1.er semestre. Se muestran sus personas eliminadas ({eliminados}) y matriculadas ({matriculados}), pero no se calcula tasa ni se compara con los años completos.",
    volvieron: "De ellas, {n} ({pct}) volvieron a matricularse en {siguiente}.",
    aparte: "Aparte, {n} personas tuvieron un cierre administrativo en {anio} (no inscribe asignaturas o egresado sin titularse); no cuentan en el porcentaje.",
    aparteOtras: "Además, {n} quedaron con otra causa que no es académica ni administrativa.",
    causalesDesde: "Todas las eliminaciones académicas de pregrado desde {desde}.",
    tituloRevision: "Lo que el modelo anticipa: eliminación en el 2.º año de la carrera",
    definicionRevision:
      "De quienes terminaron su 2.º semestre, cuántos fueron eliminados en los dos semestres siguientes; el año es el del primer semestre de ese período y el modelo solo se evalúa en los años de prueba ({prueba}). Es una revisión del modelo, no una cifra de la generación reciente: usa otras generaciones y no entra en el resumen.",
    avisoRegistro: `${REGLAMENTO_2024_TEXTOS.transicion} ${REGLAMENTO_2024_TEXTOS.nuevo}`,
  },
  alcance: {
    titulo: "Si se hubiera usado el modelo para elegir a quién apoyar",
    definicion:
      "Se ordena a los estudiantes de las cohortes {cohortes} de mayor a menor riesgo según el modelo. La curva muestra qué parte de quienes no continuaron habría quedado dentro del grupo apoyado, según cuántos se apoyen; la línea punteada es elegir al azar.",
    comoUsar:
      "Con un cupo fijo de tutorías, el modelo dice a qué grupo llegar primero. Son cifras de grupos: la lista por estudiante espera la aprobación institucional.",
  },
  ventana: "Período: {desde} a {hasta}.",
  soloUcn: "Este bloque se calcula para toda la UCN: no se abre por facultad.",
  perfil: {
    titulo: "¿Qué perfil de ingreso tiene más riesgo de no seguir?",
    definicion:
      "Estudiantes de las cohortes {cohortes} que terminaron su primer semestre, agrupados según cómo ingresaron: vía de admisión, tipo de colegio y quinto del puntaje ponderado. «Siguió» es quien seguía matriculado un año después; «el modelo esperaba» es lo que el modelo anticipó para ese mismo grupo. Muestra asociación, no causa. Cada porcentaje indica de cuántas personas sale; los grupos de menos de 10 llevan la marca «pocos casos».",
    dimensiones: {
      via: "Vía de ingreso",
      colegio: "Tipo de colegio",
      puntaje: "Puntaje de ingreso (quintos)",
    },
    comoUsar:
      "Sirve para saber a qué grupos conviene acompañar desde la bienvenida. Que un grupo siga menos no significa que su origen sea la causa: puede reflejar otras condiciones que comparte.",
  },
  primerSemestre: {
    poblacionN: "Estudiantes con ramos registrados: {n} de {total}.",
    titulo: "¿Cuánto pesa el primer semestre?",
    definicion:
      "Estudiantes de las cohortes {cohortes} que terminaron su primer semestre, según cuántos ramos reprobaron en él. Se muestra qué porcentaje seguía matriculado un año después. Muestra asociación, no causa. Cada porcentaje indica de cuántas personas sale; los grupos de menos de 10 llevan la marca «pocos casos».",
    comoUsar:
      "Si el porcentaje que sigue cae con cada ramo reprobado, el primer semestre es el momento para apoyar: conviene actuar apenas aparece el primer ramo reprobado, no al final del año.",
  },
  ramosReprobados: {
    titulo: "¿Cuál es el ramo más reprobado?",
    definicion:
      "Para cada ramo se cuentan las veces que fue cursado y las veces que se reprobó entre {desde} y {hasta}. Cada cifra cuenta inscripciones en el ramo (una persona que lo cursa dos veces cuenta dos veces). Se consideran todos los ramos con al menos una inscripción; el gráfico muestra los 10 mayores según el orden elegido y, si hay más, una tabla plegada los lista todos. Los de menos de 10 inscripciones llevan la marca «pocos casos». Un ramo masivo con un porcentaje medio puede pesar más que uno chico con un porcentaje alto: por eso se puede ordenar de las dos maneras. El titular es el ramo con más reprobaciones; el orden por porcentaje solo considera ramos con al menos {minimo} inscripciones evaluadas, para que un ramo con pocos intentos no encabece solo por azar. Cada porcentaje trae su intervalo de 95 % entre paréntesis.",
    titularCantidad: "reprobaciones en {nombre}, el ramo con más reprobados ({reprobados} de {intentos} inscripciones, {pct}{ic})",
    titularPorcentaje: "Por porcentaje, entre los ramos con al menos {minimo} inscripciones evaluadas, el más reprobado es {nombre}: {pct} ({reprobados} de {intentos}).",
    titularSinPorcentaje: "Ningún ramo llega a {minimo} inscripciones evaluadas, así que no hay orden por porcentaje.",
    umbralNota: "El orden por porcentaje solo incluye ramos con al menos {minimo} inscripciones evaluadas.",
    comoUsar:
      "Para dar más apoyo a un ramo, mire primero cuántas reprobaciones hay y luego el porcentaje: un ramo con menos porcentaje pero mucha matrícula puede necesitar más apoyo que uno pequeño.",
  },
  ramosEsperado: {
    titulo: "¿En qué ramos y departamentos se reprueba más de lo esperado?",
    definicion:
      "Compara cuántas inscripciones terminaron en reprobación con cuántas el modelo esperaba, dados el estudiante y el ramo. La diferencia se muestra con su rango: si todo el rango queda sobre cero, se reprueba más de lo esperado. Los años de prueba son los que el modelo no vio al entrenarse; los posteriores son más recientes. No hay cifras por sección ni por docente: solo ramo y departamento. El gráfico muestra los 10 con mayor diferencia y, si hay más, una tabla plegada los lista todos.",
    clave: "{que} con la mayor diferencia entre lo reprobado y lo esperado (en {conMas} todo el rango queda sobre cero)",
    brecha: "En este período el modelo subestima la reprobación en general: esperaba {esperado} de las inscripciones y se observó {observado} ({n} inscripciones). Por eso una parte de cada exceso de abajo es esa diferencia general y no algo propio del ramo.",
    brechaSobre: "En este período el modelo sobreestima la reprobación en general: esperaba {esperado} de las inscripciones y se observó {observado} ({n} inscripciones).",
    ventanas: { prueba: "Años de prueba", posterior: "Años posteriores" },
    comoUsar:
      "Un ramo que reprueba más de lo esperado es candidato para revisar su apoyo o su diseño. Un valor cercano a cero indica que el resultado es el que se anticipaba.",
  },
  cuellos: {
    titulo: "¿Qué ramos frenan el avance?",
    definicion:
      "Para cada ramo se multiplica el número de reprobaciones por la cantidad de ramos que dependen de él en la malla (los que lo piden como prerrequisito, directa o indirectamente). Un número alto indica un ramo que, al reprobarse, retrasa a muchas personas. Se consideran todos los ramos de los que depende otro ramo y que tienen al menos una inscripción; el gráfico muestra los 10 de mayor impacto y, si hay más, una tabla plegada los lista todos. Los de menos de 10 reprobaciones llevan la marca «pocos casos».",
    comoUsar:
      "Ayuda a elegir dónde poner tutorías para que menos estudiantes queden detenidos: un ramo que pocos reprueban pero del que dependen muchos puede importar más que uno muy reprobado sin dependientes.",
  },
  semestreMalla: {
    titulo: "¿En qué semestre de la malla se reprueba más?",
    definicion:
      "Porcentaje de ramos reprobados según el semestre de la malla en que está cada ramo (no el semestre de la persona). Cada porcentaje indica de cuántas inscripciones sale.",
    comoUsar:
      "Muestra en qué tramo de la carrera se concentra la reprobación, para ubicar el apoyo en esos semestres y no repartirlo parejo.",
  },
  causalesPrograma: {
    titulo: "¿Por qué causas se elimina en cada programa?",
    definicion:
      "Para cada {nivel} se reparten las eliminaciones académicas de pregrado según la causa del reglamento entre {desde} y {hasta}; cada persona cuenta una vez, en el año de su primera eliminación académica. Cada fila indica cuántas eliminaciones suma, y las de menos de 10 llevan la marca «pocos casos». El motivo personal no existe en los datos: aquí solo aparece la causa que registra el reglamento.",
    nota: "Este período puede ser distinto al de «¿Cuántos fueron eliminados por razones académicas cada año?»: ese mira los años de la línea de arriba; este, el período indicado en este bloque.",
    definicionAnio:
      "Para cada {nivel} se reparten las eliminaciones académicas de pregrado de {anio} según la causa del reglamento. Cada persona cuenta una vez, en el año de su primera eliminación académica, y las causas de cada fila suman su total. Las filas de menos de 10 llevan la marca «pocos casos». El motivo personal no existe en los datos: aquí solo aparece la causa que registra el reglamento.",
    poblacionAnio: "Año {anio}, todo el pregrado; cada persona cuenta una vez, en el año de su primera eliminación académica.",
    aparteAnio: "Cierres administrativos y otras causas de {anio}, que no entran en las filas: {adm} administrativos y {otras} de otra causa.",
    notaAnio: "Es el mismo año del resumen de esta sección, así que las filas suman su total de eliminados.",
    sinDetalle: "Sin detalle por causa en los datos:",
    noGrafican: "No se grafican por espacio; se listan con su causa principal:",
    comoUsar:
      "Si la mayoría se elimina por la misma causa en un programa, el apoyo se puede dirigir a evitarla. Como el reglamento cambió en 2025, las causas de antes y después no se comparan directo.",
  },
  tiempo: {
    titulo: "¿Cuánto tardan en egresar?",
    definicion:
      "Para cada programa, cómo se reparten sus ingresos: los que egresaron dentro de la duración nominal, con un año de atraso, con dos años de atraso o después, y los que no egresaron en el período seguido. Cada ingreso cuenta en un solo tramo, así que las barras suman el 100 % de los ingresos del programa. Solo cohortes con seguimiento suficiente. Cada porcentaje indica de cuántos ingresos sale; los programas de menos de 10 llevan la marca «pocos casos». El gráfico muestra los 12 programas con más estudiantes y, si hay más, una tabla plegada los lista todos.",
    comoUsar:
      "Un programa con pocos egresos a tiempo pero muchos con un año de atraso necesita apoyo en los últimos semestres. Compare programas con duración nominal parecida.",
    sinDuracion: "Sin duración registrada: {k}.",
    fuera: "Fuera del horizonte",
    grafico: {
      aTiempo: "A tiempo", mas1: "Con 1 año de atraso", mas2: "Con 2 años de atraso", despues: "Después", despuesFuera: "Después o fuera del horizonte", noEgreso: "No egresó en los {anios} años",
      fuera: "fuera del horizonte", eje: "% de los ingresos", incluyeFuera: "incluye tramos fuera del horizonte", sinDato: "sin dato",
    },
    poblacion: "Los mismos {n} ingresos del embudo (generaciones {cohortes}), seguidos {anios} años desde el ingreso.",
    resumen: "{a} de {base} ingresos egresaron dentro de la duración nominal; en total egresaron {e}.",
    columnas: { ingresos: "Ingresos", aTiempo: "A tiempo", mas1: "Con 1 año de atraso", mas2: "Con 2 años de atraso", despues: "Después", noEgreso: "No egresó en los {anios} años" },
    relacionTitulacion: "«A tiempo» es el egreso dentro de la duración nominal. La titulación oportuna del cuadre de la sección usa la duración más un año y cuenta titulación, no egreso; por eso las dos cifras no coinciden.",
    atraso: {
      resumen: "Ver todos los años de atraso",
      titulo: "Egreso según los años de atraso, de todas las generaciones",
      explicacion: "Cada fila es un año de atraso respecto de la duración nominal: sin atraso, 1 año, 2 años y así hasta donde llega el seguimiento. Una fila cuenta solo a los ingresos cuyo seguimiento cubre ese año entero; las generaciones que aún no lo cumplen no se cuentan como «no egresaron», y su número aparece en «Aún sin seguimiento».",
      oportuna: "Titulación oportuna: egreso dentro de la duración nominal más 1 año. {e} de {o} ingresos con seguimiento suficiente ({pct}).",
      columnas: { atraso: "Años de atraso", observados: "Ingresos con seguimiento", egresados: "Egresaron en ese año", pct: "% de los ingresos con seguimiento", acumulado: "% acumulado", sinSeguimiento: "Aún sin seguimiento", generaciones: "Generaciones" },
      nota: "Datos: todas las generaciones con duración nominal registrada, hasta el último período cerrado. Los semestres son regulares desde el ingreso; una interrupción también cuenta como tiempo transcurrido. Cada porcentaje indica de cuántos ingresos sale; con menos de 10 lleva la marca «pocos casos».",
      sinDuracion: "Sin duración nominal registrada, no incluidos: {k}.",
    },
    notaAcumulado: "Cada ingreso cuenta en un solo tramo, y los tramos suman el 100 % de los ingresos de cada programa. Los tramos que no caben en los {anios} años aparecen como «fuera del horizonte»; sus egresados quedan en «Después».",
  },
  senales: {
    titulo: "¿Qué mira el modelo para decidir?",
    definicion:
      "Para cada modelo se muestran las cinco señales que más pesan en su decisión, traducidas a lenguaje simple. Las señales describen lo que el modelo pondera, no lo que causa el resultado. En continuidad y en aprobación de ramos puede aparecer «Año de ingreso»: el modelo ajusta por la generación, no es una causa. Es una cifra de toda la UCN.",
    comoUsar:
      "Sirve para entender qué información usa el modelo y para detectar si se apoya en algo que no debería. No indica qué cambiar para que a un estudiante le vaya mejor.",
    peso: "Peso de cada señal, en porcentaje.",
    muestra: "Se midió con {n} estudiantes.",
    muestraInscripciones: "Se midió con {n} inscripciones en ramos.",
  },
  esperar: {
    titulo: "¿Cuánto se gana esperando un semestre?",
    definicion:
      "Compara dos momentos de anticipación del mismo modelo. Se ordena a los estudiantes de mayor a menor riesgo; se mira el 10 % de mayor riesgo y cuántos de cada 10 de quienes terminaron mal se alcanzan. Es una cifra de toda la UCN.",
    antes: "Antes",
    despues: "Después",
    poblaciones: "Los dos momentos no evalúan exactamente a las mismas personas: la comparación es orientativa.",
    comoUsar:
      "Si esperar un semestre mejora poco la cifra, conviene apoyar antes; si la mejora mucho, esperar permite elegir mejor a quién apoyar.",
  },
  comoUsarEtiqueta: "Cómo usarlo",
  /** Las cinco secciones de la pestaña. Cada una abre con su población y su resumen, y todo número se muestra con su numerador y su denominador. */
  secciones: {
    etiqueta: "Sección",
    titulos: {
      trayectoria: "Trayectoria de una generación",
      reciente: "Generación reciente y modelo",
      anio: "Por año calendario",
      asignaturas: "Rendimiento en asignaturas",
      modelo: "Cómo funciona el modelo",
    },
    /** Línea que reemplaza a un resumen cuando el documento no trae su bloque (documento antiguo, programa sin ese bloque). */
    sinResumen: "Sin datos para este resumen en esta población.",
    trayectoria: {
      poblacion:
        "Ingresos a una carrera de las generaciones {cohortes}, seguidos {anios} años desde el ingreso: {n} ingresos. Quien se cambió de carrera aparece una vez por cada carrera.",
      resumen:
        "De {n} ingresos: {egresados} egresaron, {matriculados} siguen matriculados, {cambio} se cambiaron a otra carrera o sede de la UCN, {dejaron} dejaron la UCN y {eliminados} fueron eliminados.",
      sinInformacion: "Sin información: {k}.",
      primerAnio: "En el 1.er año dejaron la carrera {a} de {n} ({pct}).",
      inicioSegundoAnio: "Al inicio del 2.º año no se matricularon {a} de {n} ({pct}): {con} con salida registrada y {sin} que simplemente no volvieron.",
      primerAnioDetalle: "De ellos, {cambio} se cambiaron de carrera, {dejaron} dejaron la UCN y {eliminados} fueron eliminados.",
      sinGeneraciones: "Esta población no tiene generaciones con 7 años de seguimiento.",
      tablaTitulo: "Dónde quedó cada ingreso al cierre de los {anios} años",
      tablaColumnas: { parte: "Situación", n: "Ingresos", pct: "Parte de {n}" },
      tablaTotal: "Total de ingresos",
      partes: {
        egresados: "Egresaron",
        matriculados: "Siguen matriculados",
        cambio_programa: "Se cambiaron a otra carrera o sede de la UCN",
        dejaron_ucn: "Dejaron la UCN",
        eliminados: "Fueron eliminados",
        sin_informacion: "Sin información",
        matriculado_en_plazo: "Matriculado, dentro del plazo",
        matriculado_sobre_plazo: "Matriculado, superó el plazo de titulación",
        sin_matricula_actual: "Sin matrícula en 2026-1",
      } as Record<string, string>,
      definicion:
        "Cada ingreso a una carrera de las generaciones con {anios} años de seguimiento completo cuenta una vez, y se mira dónde quedó al cierre de ese período. El embudo, los semestres en que se pierden y el tiempo de egreso se calculan sobre exactamente los mismos ingresos. Un cambio de carrera es una salida de la carrera de origen, pero no de la UCN. " + FRASE_ELIMINADOS + "",
    },
    reciente: {
      poblacion: "Estudiantes de las generaciones {cohortes} que terminaron el 1.er semestre: {n}.",
      resumen:
        "De {n} que terminaron el 1.er semestre (la población del modelo), {s} siguieron un año después ({pct}); el modelo esperaba {e} ({pctE}). No siguieron: {no}.",
      puenteTitulo: "De los ingresos que mira SIES a la población del modelo",
      revisionT5: "Revisión del modelo de eliminación: estudiantes en su 2.º año (generación + 1), años {anios}. No entra en el resumen.",
      sinRamos: "Sin ramos registrados: {k}.",
      sinFacultad: "Sin facultad registrada: {k}.",
    },
    anio: {
      poblacion: "Estudiantes de pregrado de la población elegida, por año calendario. Cada persona cuenta una vez, en el año de su primera eliminación académica.",
      resumen: "En {anio} tuvieron su primera eliminación académica {x} personas, de {m} matriculadas en pregrado ese año ({pct}).",
      resumenSinMatricula: "En {anio} tuvieron su primera eliminación académica {x} personas. Este documento no trae la matrícula del año, así que no hay porcentaje.",
      fuenteBanner: "Matriculados según Banner en cualquier semestre regular del año, más las personas eliminadas.",
      fuenteOtra: "Fuente de los matriculados: {fuente}.",
      causalesTitulo: "Causas de las eliminaciones académicas de {anio}",
      causalesSuman: "Las causas suman {suma}, igual al total de eliminados de {anio}.",
      causalesTotal: "Total de {anio}",
      totalesTitulo: "Personas con primera eliminación académica por año",
    },
    asignaturas: {
      poblacion: "Inscripciones en asignaturas de pregrado entre {desde} y {hasta}. La unidad es la inscripción, no la persona.",
    },
    /** Portada: cuatro tarjetas. Marcadores que llenan las tarjetas (con `llenar`): retencion `{neural}` `{oficial}` `{cohortes}`; embudo `{n}` (de cada 100) `{total}`;
     *  eliminados `{pct}` `{anio}` `{eliminados}` `{matriculados}`; modelo `{pct}` `{apoyo}` `{puntos}`. */
    portada: {
      titulo: "Lo que muestra el histórico",
      retencion: {
        pregunta: "¿Cuántos estudiantes siguen después del primer año?",
        cifra: "{neural}",
        nota: "La cifra oficial de SIES es {oficial}. Generaciones {cohortes}.",
        enlace: "Ver la generación reciente",
        enlaceSinAnios: "Ver la generación reciente",
        /** Titular con la generación más reciente que tiene Neural y SIES: `{neural}` y `{oficial}`; debajo, `generacion` con `{anio}`. */
        cifraGeneracion: "{neural} · SIES {oficial}",
        generacion: "Generación {anio}",
        /** Promedio de las generaciones de la sección 1 (`{rango}`) con sus dos cifras. */
        promedio: "Promedio {rango}: SIES {oficial} · Neural {neural}",
        banda: "Pandemia",
        notaPandemia: "2020–2021: docencia remota; la reprobación no se registró en el 2.º semestre 2019 y el 1.er semestre 2020.",
        columnaGeneracionPandemia: "{anio} (pandemia)",
      },
      embudo: {
        pregunta: "De cada 100 que ingresan, ¿dónde quedan?",
        cifra: "{n} de cada 100 egresaron",
        nota: "Sobre {total} ingresos de las generaciones {desde} a {hasta}, seguidos durante {anios} años cada una.",
        enlace: "Ver el recorrido completo",
      },
      eliminados: {
        pregunta: "¿Cuántos matriculados son eliminados por razones académicas cada año?",
        cifra: "{pct} de los matriculados",
        nota: "En {anio}, {eliminados} de {matriculados} matriculados tuvieron su primera eliminación académica.",
        notaSinMatricula: "En {anio}, {eliminados} personas tuvieron su primera eliminación académica.",
        enlace: "Ver las eliminaciones por año",
      },
      modelo: {
        pregunta: "¿El modelo acierta y sirve para elegir a quién apoyar?",
        cifra: "{pct} de quienes no continuaron",
        contexto: "Se alcanzan apoyando al {apoyo} de mayor riesgo.",
        nota: "El modelo erró el total por {puntos} puntos.",
        enlace: "Ver cómo se compara el modelo",
        conModelo: "Con el modelo",
        alAzar: "Al azar",
        columnaBajas: "Bajas alcanzadas",
        columnaCantidad: "Alcanzadas de las bajas",
      },
      sinDatos: "Aún no hay datos para esta tarjeta.",
      sinCalculo: "2020–2021: generaciones de pandemia, sin cálculo",
      sinCalculoCorto: "pandemia",
      sinOficial: "Sin cifra oficial",
      soloUcn: "La cifra oficial existe solo para toda la UCN.",
      reglamento: "reglamento nuevo",
    },
    /** Cuadre con la cifra oficial: la línea de SIES, la de Neural y la diferencia con cada causa y su signo. */
    cuadre: {
      brecha: {
        partes: "Neural cuenta {mas} ingresos más que SIES en estas generaciones: {rein} son personas que ya habían ingresado a otra carrera de la UCN (Neural cuenta cada ingreso a una carrera; SIES cuenta a la persona una vez, en su carrera de origen) y {otras} son otras diferencias de registro.",
        sinPartes: "Neural cuenta {mas} ingresos más que SIES en estas generaciones: las definiciones de ingreso y de cohorte no son las mismas.",
        siguieron: "{a} de esos {n} ingresos adicionales siguieron matriculados ({pct}), por eso la retención de Neural sale distinta.",
      },
      titulo: "Cuadre con la cifra oficial",
      /** Resumen del bloque plegado: el cuadre es el camino del auditor, no la lectura principal. */
      resumen: "Ver el cuadre con la cifra oficial (SIES)",
      /** Puente de SIES a Neural: `{n}` y `{etiqueta}` en los tramos; `{oficial}` y `{neural}` en las tasas. */
      puente: {
        neuralMas: "Neural cuenta {n} más: {etiqueta}",
        siesMas: "SIES cuenta {n} más: {etiqueta}",
        inicio: "SIES (oficial)",
        fin: "Neural",
        tasas: "SIES {oficial} · Neural {neural}",
        detalle: "Cómo se calcula",
        unidadIngresos: "ingresos",
        unidadMatriculados: "matriculados",
        columnas: { paso: "Paso", cantidad: "Cantidad" },
        /** Nombre accesible del gráfico. */
        descripcion: "{titulo}: de {de} a {a} {unidad}, desde «{inicio}» hasta «{fin}».",
        /** Puente de la retención que mira el modelo: del total que mira SIES a quienes terminaron el 1.er semestre. */
        modelo: {
          entradas: "Ingresos que mira SIES",
          salieronPrimerSemestre: "salieron en el 1.er semestre",
          otro: "sin 1.er semestre completo por otra causa",
          base: "Base del modelo",
        },
      },
      oficial: "{fuente}: {indicador}, {periodo}: {num} de {den} ({pct}).",
      oficialConteo: "{fuente}: {indicador}, {periodo}: {den} {unidad}.",
      aqui: "Aquí: {num} de {den} ({pct}).",
      aquiConteo: "Aquí: {den} {unidad}.",
      unidadConteo: "matriculados",
      diferencia: "Diferencia de {d} (SIES {sies} menos aquí {aqui}): {detalle}. {signo}",
      coinciden: "Las dos poblaciones tienen el mismo tamaño: {den}.",
      sinCausas: "sin causas registradas",
      signo: "Un número negativo indica que aquí se cuentan más que en SIES; uno positivo, que SIES cuenta más.",
      soloUcn: "La cifra oficial existe solo para toda la UCN.",
      matriculaSoloUcn: "El cuadre de la matrícula con SIES se muestra solo para toda la UCN.",
      sinOficial: "Sin cifra oficial para este período.",
      notaTitulacion: "SIES cuenta la titulación por año; aquí se cuenta por semestre de titulación.",
      indicadores: {
        retencion_1er_anio: "retención de 1.er año",
        matricula_1er_anio: "matrícula de 1.er año",
        titulacion_oportuna: "titulación oportuna",
        matricula_pregrado: "matrícula de pregrado",
      } as Record<string, string>,
      /** Solo si la diferencia no trae su propia etiqueta. */
      conceptos: {
        salieron_primer_semestre: "estudiantes que salieron en el 1.er semestre",
        doble_programa: "personas matriculadas en dos programas",
        solo_segundo_semestre: "personas que se matricularon solo en el 2.º semestre (SIES mide el 1.º)",
        eliminados_sin_matricula: "personas eliminadas en el año sin matrícula registrada en él",
        definicion_distinta: "SIES cuenta titulación; aquí se mide egreso",
        reingreso_otra_carrera: "ingresos de personas que ya habían ingresado a otra carrera de la UCN",
        programas_sin_cifra_oficial: "ingresos en carreras sin cifra SIES propia",
        programa_fuera_del_indicador: "ingresos en carreras que SIES no incluye en este indicador",
        otra_diferencia: "otras diferencias de registro",
      } as Record<string, string>,
    },
  },
  /** Listas de las que el gráfico muestra solo los mayores: el aviso y la tabla plegada con todas. */
  recorte: {
    aviso: "Se muestran los {n} mayores de {m} {que}. Todos están en la tabla «Ver los {m} {que}».",
    ver: "Ver los {m} {que}",
    etiqueta: "Todos los {que}",
    ramos: "ramos",
    departamentos: "departamentos",
    programas: "programas",
    col: {
      ramo: "Ramo", departamento: "Departamento", programa: "Programa", inscripciones: "Inscripciones", reprobados: "Reprobados",
      pctReprobado: "% reprobado (intervalo de 95 %)", reprobaron: "Reprobaron", esperados: "El modelo esperaba", diferencia: "Diferencia (rango)",
      reprobaciones: "Reprobaciones", dependientes: "Ramos que dependen", impacto: "Impacto", estudiantes: "Estudiantes",
      aTiempo: "A tiempo", mas1: "Con 1 año de atraso", mas2: "Con 2 años de atraso",
    },
  },
} as const;

/** «entre 1.er semestre 2029 y 2.º semestre 2029»; si el período es uno solo, «en 2.º semestre 2029». */
export const ventanaLegible = (desde: string, hasta: string): string =>
  desde === hasta ? `en ${periodoLegible(desde)}` : `entre ${periodoLegible(desde)} y ${periodoLegible(hasta)}`;

/** Plazo hasta el que se cuentan los egresos de un hito: un período, o el rango en que cae según el programa (la cifra es acumulada desde el corte, no una ventana). */
export const plazoEgresoLegible = (desde: string, hasta: string): string =>
  desde === hasta ? periodoLegible(hasta) : `el final de ese plazo, que según el programa cae entre ${periodoLegible(desde)} y ${periodoLegible(hasta)}`;

export const llenar = (texto: string, valores: Record<string, string>): string =>
  texto.replace(/\{(\w+)\}/g, (_m, k: string) => valores[k] ?? "");

/** «202110» -> «1.er semestre 2021»; «202120» -> «2.º semestre 2021». Lo que no calza con un período se devuelve igual. */
export function periodoLegible(periodo: string): string {
  const m = /^(\d{4})([12])0$/.exec(periodo);
  return m ? `${m[2] === "1" ? "1.er" : "2.º"} semestre ${m[1]}` : periodo;
}

// ---------------------------------------------------------------------------
// Pestaña «Proyecciones»: texto de cada bloque (los números salen siempre de los datos, nunca de aquí)
// ---------------------------------------------------------------------------
export const PROYECCION_TEXTOS = {
  soloGrupos: "Cada cifra indica de cuántos estudiantes sale; los grupos de menos de 10 llevan la marca «pocos casos».",
  /** Qué pregunta responde toda la pestaña: el horizonte y el corte de los datos. */
  horizonte: "Las proyecciones responden sobre 2027 con datos hasta el cierre del 1.er semestre de 2026 (2026-1); el 2.º semestre de 2026 está en curso y no se lee.",
  corte: "Corte: {corte}",
  sinDatos: "Este grupo no tiene datos para este bloque.",
  noDisponible: "Aún no hay una proyección publicada.",
  cohorteOtra: "Otras cohortes",
  rangoEtiqueta: "entre {lo} y {hi}",
  sinRango: "sin rango validado",
  respaldo: "Rango según el error de {n} generaciones pasadas; aproximado.",
  respaldo1: "Rango según el error de {n} generación pasada; aproximado.",
  extrapolado: "El plazo supera lo que se alcanzó a observar: se usó el error del plazo observado más cercano.",
  esperadoEtiqueta: "central {esperado}",
  sinCifra: "no disponible",
  sinProyeccion: "{n} estudiantes actuales no entran en ninguna de las poblaciones proyectadas con estos modelos, así que no están en los bloques de continuidad, eliminación y egreso.",
  notas: [
    "Son cifras de grupos, con el número de estudiantes de que salen; un grupo de menos de 10 lleva la marca «pocos casos». No hay listas ni datos por estudiante.",
    "Cada proyección es un rango, no un número exacto, y indica la fecha de corte de los datos: no se usa nada posterior al cierre de ese período.",
    "El rango incluye el error que el mismo modelo tuvo en generaciones pasadas (dos a seis, según la cifra) además de la variación al azar; como son pocas generaciones, es aproximado y no una garantía exacta del 95 %. Los programas suman la variación entre programas. Donde ninguna generación pasada lo respalda, se dice «sin rango validado».",
    "La eliminación proyectada es orientativa: el reglamento de pregrado de 2024 (Decreto 64/2024, Art. 46) cambió las reglas de eliminación y los modelos se construyeron con años anteriores.",
  ],
  /** A quiénes cuenta cada bloque (sale de las generaciones y los cortes que trae el propio bloque). */
  quien: {
    vigentes: "los estudiantes vigentes (matriculados o con ramos inscritos, sin quienes ya egresaron, se titularon o salieron)",
    vigentesAl: "los estudiantes vigentes al cierre de {corte} (matriculados o con ramos inscritos, sin quienes ya egresaron, se titularon o salieron)",
    umbral: "Se cuentan {vigentes}, de cualquier generación.",
    proyectado: "Se cuentan {vigentes} de las generaciones {lista}, las que tienen un modelo validado para su etapa. Quedan fuera las generaciones anteriores a {desde}, que ya pasaron esas etapas, y quienes ya egresaron o salieron; por eso este bloque parte de una base distinta a la de los otros.",
    generacion: "{cohorte} (corte {cortes})",
    alIngreso: "al ingreso",
    trasUno: "tras el 1.er semestre",
    trasVarios: "tras {k} semestres",
    listasDistintas: "Esta lista no incluye {faltan}: sus programas son de intercambio o no tienen estudiantes, y los modelos no los proyectan. «Otros programas» es un grupo que existe solo en Cohortes.",
  },
  detalleCohortes: "Ver el detalle por cohorte",
  columnas: { cohorte: "Cohorte", corte: "Corte", hasta: "Hasta", estudiantes: "Estudiantes", esperado: "Esperado", rango: "Rango" },
  umbral: {
    titulo: "¿Quiénes están cerca de la eliminación por reprobaciones?",
    definicion:
      "Se aplica a todos los estudiantes actuales el reglamento de pregrado de 2024, vigente en las eliminaciones desde el 2.º semestre 2025 (Art. 46): una persona llega al umbral con 6 reprobaciones de ramos en segunda oportunidad a lo largo de la carrera, con 2 ramos distintos reprobados en tercera oportunidad o con la reprobación de cualquier ramo en cuarta oportunidad. Cada estudiante se cuenta en una sola categoría, según la que tenga más cerca: «en el umbral», «a 1» o «a 2» reprobaciones de llegar. Es un conteo de lo que ya ocurrió, no una proyección.",
    comoUsar: "Dónde poner tutorías este semestre.",
    clave: "estudiantes actuales ya están en el umbral",
    categorias: { en_umbral: "En el umbral", a_1: "A 1 reprobación", a_2: "A 2 reprobaciones" },
    lejos: "{n} estudiantes están a 3 o más reprobaciones del umbral.",
    p58: "Las cifras son un mínimo: los semestres del 2.º semestre 2019 y 1.er semestre 2020 no cuentan reprobaciones, así que algunas personas podrían estar más cerca de lo que se ve.",
    nota: "Conteo exacto, no un rango.",
    ejeY: "Estudiantes",
    dispersion: {
      titulo: "Dispersión",
      clave: "estudiantes vigentes con más de la duración de la carrera más 2 años",
      definicion: "Estudiantes vigentes que llevan más de la duración de la carrera más 2 años sin titularse.",
      regla: "Se cuentan los semestres regulares desde el ingreso hasta el cierre del corte; una interrupción también cuenta como tiempo transcurrido. Es dispersión si ese total supera la duración nominal del programa más 4 semestres. Es un conteo de lo que ya ocurrió, no una proyección.",
      deTotal: "de {n} estudiantes actuales.",
      sinDuracion: "{k} estudiantes no se pudieron evaluar porque su programa no tiene duración nominal registrada.",
    },
  },
  continuidad: {
    titulo: "¿Cuántos seguirán estudiando en 2027?",
    definicion:
      "Con datos hasta 2026-1, se estima cuántos de los estudiantes actuales seguirán en la carrera en 2027. Para la generación 2026 el modelo de continuidad mira un año después de su corte (matriculados en el 1.er semestre de 2027). Para las generaciones 2025 y 2024 se usa el modelo de tiempo hasta el egreso: siguen en 2027 quienes, al terminar 2026, ni egresaron ni salieron. El modelo da una probabilidad a cada estudiante; aquí solo se suman para el grupo, y el rango incluye cuánto se equivocó el modelo en generaciones pasadas, no solo la variación al azar de esa suma.",
    comoUsar: "Si la continuidad esperada de un grupo es baja, el apoyo del primer año conviene fortalecerlo ahí.",
    clave: "de los estudiantes proyectados se espera que siga en 2027",
    ejeX: "% del grupo",
    historial: "{n} estudiantes no tienen historial de beneficios; el modelo los proyecta con el resto de su información.",
    notaContinuidad: "Matriculados en el 1.er semestre de 2027 (modelo de continuidad)",
    notaTiempoEgreso: "Siguen estudiando en 2027: ni egresaron ni salieron al terminar 2026 (modelo de tiempo hasta el egreso)",
  },
  eliminacion: {
    titulo: "¿Cuántos podrían ser eliminados?",
    definicion:
      "Para las cohortes 2024 y 2025 se estima cuántos serían eliminados en los dos semestres siguientes a su fecha de corte; el modelo no mira más lejos, así que el período llega solo hasta donde dice cada fila. Una parte de ese período ya ocurrió: eso se muestra aparte como «observado hasta hoy», y nunca se suma a lo esperado.",
    comoUsar: "Úselo como orden de magnitud para dimensionar el apoyo, no como una meta ni una lista de personas.",
    clave: "eliminaciones esperadas hasta el {hasta}",
    claveSinPeriodo: "eliminaciones esperadas en los dos semestres siguientes al corte",
    observado: "Observado hasta hoy",
    observadoTexto: "eliminaciones ya registradas en {periodo}",
    observadoSeparado: "Se muestra aparte: no se suma a lo esperado.",
    aviso:
      "Cifra orientativa. El modelo aprendió con las reglas anteriores al reglamento de pregrado de 2024 (Art. 46), que cambió las causales de eliminación y da hasta una cuarta oportunidad. Por eso lo esperado puede quedar lejos de lo que ocurra.",
    avisoTitulo: "Cómo leer esta cifra",
    ejeX: "% del grupo",
  },
  egreso: {
    titulo: "¿Cuántos podrían egresar hasta fines de 2027?",
    definicion:
      "Con datos hasta 2026-1, para los estudiantes actuales de las cohortes 2024, 2025 y 2026 se estima cuántos egresarán, cuántos saldrán (la eliminación incluida: el modelo no las separa) y cuántos seguirán estudiando al terminar 2027. Debajo se estima también cuántos egresarían hasta el final de la duración nominal de su programa y hasta dos semestres después. Cada cifra trae el período calendario al que corresponde, porque cada cohorte parte desde un corte distinto; por eso los totales no se interpretan como una sola fecha.",
    comoUsar: "Sirve para dimensionar cuántos egresos esperar en cada ventana de años, no para saber quién egresará.",
    horizonte: {
      titulo: "Hasta el final de 2027",
      clave: "egresos esperados hasta el final de 2027 (de {n} estudiantes actuales)",
      salidas: "Se espera además que {salidas} hayan salido (la eliminación incluida) y que {siguen} sigan estudiando al terminar 2027.",
      sinDatos: "Esta cifra no está disponible para este grupo.",
    },
    ventanas: "Según la duración de la carrera",
    nominal: "Dentro de la duración oficial de la carrera",
    nominalMas2: "Dentro de la duración oficial más 2 semestres (incluye a los anteriores)",
    clave: "egresos esperados",
    periodo: "Acumulado desde el corte de cada cohorte hasta {plazo}.",
    notaAcumulado: "Egresos acumulados hasta {plazo}",
    noDisponible: "Esta cifra no está disponible para este grupo.",
    yaPasado: "{n} estudiantes ya pasaron el final de este período sin egresar y no se cuentan.",
    truncado: "En {n} estudiantes el período proyectado quedó recortado.",
    ejeX: "% del grupo",
    reglaTitulo: "Cómo se cuenta cada ventana",
    regla:
      "Para cada cohorte se suma la probabilidad estimada de egresar desde su fecha de corte hasta el final de la duración nominal de su programa (primera ventana) y hasta dos semestres después (segunda ventana). Cada cifra indica el período calendario al que corresponde; como las cohortes parten de cortes distintos, el total junta períodos distintos.",
  },
} as const;

// ---------------------------------------------------------------------------
// Puerta de aceptación (declaración de confidencialidad). El texto de la declaración llega del servidor y se muestra tal cual.
// ---------------------------------------------------------------------------
export const ACEPTACION_TEXTOS = {
  titulo: "Antes de ver los datos",
  confirmacion: "Confirmo lo anterior",
  boton: "Aceptar y continuar",
  enviando: "Guardando…",
  errorGuardar: "No se pudo registrar la aceptación. Inténtalo nuevamente.",
  errorCargar: "No se pudo cargar la declaración de confidencialidad.",
  errorInconsistente: "El servidor registra la aceptación, pero rechazó la consulta de datos. Inténtalo nuevamente o avisa a la DAI.",
  versionCambio: "La declaración cambió. Léela y confírmala de nuevo.",
} as const;

// ---------------------------------------------------------------------------
// Pestaña «Cohortes»: resumen de una generación (qué pasó y qué espera el modelo, en las seis preguntas T1 a T6)
// ---------------------------------------------------------------------------
export const GENERACION_TEXTOS = {
  titulo: "Resumen de la generación",
  sub: "Elige una generación para ver qué pasó con quienes ingresaron en ese año y, si el modelo la proyecta, qué se espera. Cada cifra indica de cuántas personas sale.",
  selector: "Generación",
  todas: "Todas las generaciones",
  opcion: "Generación {cohorte}",
  cargando: "Cargando el resumen por generación…",
  sinDatos: "Sin datos por generación: este documento todavía no trae el resumen por generación.",
  sinDatosAyuda: "La curva por semestre de más abajo sí se puede ver para las generaciones disponibles.",
  sinFila: "No hay datos de la generación {cohorte} en el resumen por generación.",
  encabezado: "Generación {cohorte} · {n} ingresos",
  cerrada: "Seguimiento completo: {anios} años",
  enCurso: "En curso: seguimiento de al menos {sem} semestres, hasta {corte}",
  enCurso1: "En curso: seguimiento de 1 semestre, hasta {corte}",
  cortePrograma: "Corte de los datos: {corte}.",
  barraTitulo: "Dónde quedó cada ingreso de esta generación",
  barraDescripcion: "Reparto de los ingresos de la generación {cohorte} según su situación.",
  columnasBarra: { situacion: "Situación", n: "Personas", pct: "Parte de {n}" },
  totalBarra: "Total de ingresos",
  partes: {
    egresados_cerrada: "Egresaron dentro de {anios} años",
    egresados_en_curso: "Egresaron hasta ahora",
    matriculados: "Siguen matriculados",
    cambio_programa: "Se cambiaron a otra carrera o sede de la UCN",
    dejaron_ucn: "Dejaron la UCN",
    eliminados: "Fueron eliminados",
    sin_informacion: "Sin información",
    matriculado_en_plazo: "Matriculado, dentro del plazo",
    matriculado_sobre_plazo: "Matriculado, superó el plazo de titulación",
    sin_matricula_actual: "Sin matrícula en 2026-1",
  } as Record<string, string>,
  partesAyuda: {
    matriculado_en_plazo: "Tiene matrícula en 2026-1 y lleva, desde su ingreso, no más semestres regulares que la duración de su carrera más 2.",
    matriculado_sobre_plazo: "Tiene matrícula en 2026-1, pero lleva más semestres regulares desde su ingreso que la duración de su carrera más 2.",
    sin_matricula_actual: "No tiene matrícula en 2026-1 ni un egreso, una salida o un cambio registrados: son interrupciones y ausencias que aún no se cuentan como salida.",
  } as Record<string, string>,
  preguntasTitulo: "Las 6 preguntas del modelo para esta generación",
  columnas: { pregunta: "Pregunta", paso: "Lo que pasó", espera: "Lo que se espera" },
  filas: {
    t1: "Seguir matriculado el año siguiente",
    t2: "Reprobación de ramos del primer año",
    t3: "Egreso",
    t4: "Cambio de carrera o sede",
    t5: "Eliminación académica",
    t6: "Postgrado en la UCN",
  },
  noObservado: "Aún no se observa",
  sinCifra: "Sin cifra por generación",
  t2Paso: "{a} de {n} inscripciones de ramos reprobadas en el primer año ({pct})",
  t2PasoUnSemestre: "{a} de {n} inscripciones de ramos reprobadas en el 1.er semestre ({pct})",
  t2PasoPandemia: "{a} de {n} inscripciones de ramos reprobadas en el primer año ({pct}); un semestre no tiene registro por la pandemia",
  t2SinRegistro: "Sin registro: en pandemia la reprobación no se registró",
  t2Espera: "Aún no se proyecta: se necesita la inscripción de ramos del semestre actual.",
  /** Motivo real de «sin predicción» (de la ficha de Modelos): `{nivel}` es el semáforo de la tarea. */
  sinPrediccionT4: "Sin predicción: en Modelos, el cambio de carrera figura como «{nivel}»; ningún modelo mejora de forma clara a la tasa histórica del programa.",
  sinPrediccionT6: "Sin predicción: en Modelos, el postgrado UCN figura como «{nivel}»; es un análisis exploratorio con menos de 100 eventos de entrenamiento.",
  sinProyeccionGen: "—",
  proyeccionCargando: "Cargando la proyección…",
  proyeccionNoDisponible: "La proyección no está disponible ahora; lo que pasó se muestra igual.",
  hastaAhora: "hasta ahora",
  siguieron: "{a} de {n} estaban matriculados en el 1.er semestre del año siguiente al ingreso ({pct})",
  eliminadosPaso: "Eliminados desde el ingreso hasta ahora: {a} de {n} ({pct})",
  curvaPeriodo: "La curva muestra a quienes ingresaron en el 1.er semestre de {anio}.",
  preguntasCaption: "Lo que pasó y lo que se espera, una fila por pregunta",
  cifra: "{a} de {n} ({pct})",
  orientativo: "cifra referencial",
  grupoCorte: "Grupo con datos hasta {corte}: ",
  continuidad: "Se espera que sigan matriculados {rango} de {n} estudiantes vigentes hoy, {horizonte} (valor más probable: {esperado}).",
  continuidadHorizonte: "en el {periodo}",
  continuidadSinHorizonte: "un año después de su corte",
  eliminacion: "Se espera que sean eliminados {rango} de {n} estudiantes vigentes hoy, {ventana} (valor más probable: {esperado}).",
  eliminacionYaOcurrio: "Parte de ese período ya ocurrió.",
  notaEliminacion: "El modelo aprendió con las reglas anteriores al reglamento de pregrado de 2024 y las eliminaciones cambiaron desde el 2.º semestre 2025; por eso lo observado y lo esperado pueden diferir mucho. Lo observado cuenta desde el ingreso y lo esperado solo una ventana de dos semestres.",
  eliminacionVentana: "entre {desde} y {hasta}",
  eliminacionVentanaCorte: "en los dos semestres siguientes al corte de {corte}",
  egreso: "{hito}: se espera que egresen {rango} de {n} estudiantes vigentes hoy, contando desde el corte hasta {plazo} (valor más probable: {esperado}).",
  hitos: { nominal: "Dentro de la duración oficial de la carrera", nominal_mas_2: "Dentro de la duración oficial más 2 semestres (incluye a los anteriores)" },
  notaDefinicion:
    "Las cifras de esta sección cuentan dónde quedó cada ingreso al cierre del seguimiento (egresó, cambió de carrera, dejó la UCN, fue eliminado). La tabla «Resultados por generación» de más abajo cuenta titulaciones por plazo (duración del plan, con 1 y con 2 años más) y la continuidad tras el 1.er año; son definiciones distintas, así que sus cifras pueden no coincidir. La reprobación del primer año cuenta inscripciones de ramos (no estudiantes) de los dos primeros semestres regulares.",
  notaProyeccion: "Lo que se espera viene del modelo y es un rango, no un número exacto; incluye el error del modelo en generaciones pasadas y es aproximado, porque son pocas. Una generación sin proyección muestra solo lo que pasó. Se calcula solo sobre estudiantes de la generación que siguen matriculados hoy; por eso sus totales son menores que los ingresos. Una generación puede tener dos grupos con fechas de corte distintas (por ejemplo, quienes ingresaron en el 2.º semestre).",
  notaCifras: "Estas cifras cuentan a todos los ingresos de la generación; la tabla «Resultados por generación» cuenta titulaciones por plazo sobre otra base y puede no coincidir.",
  todasTitulo: "Todas las generaciones",
  todasDescripcion: "Una fila por generación de ingreso, de la más reciente a la más antigua.",
  tabla: {
    generacion: "Generación", ingresos: "Ingresos", estado: "Estado", egresaron: "Egresaron en {anios} años (o hasta ahora)",
    cambiaron: "Cambiaron de carrera", dejaron: "Dejaron la UCN", eliminados: "Eliminados", sinCierre: "Siguen matriculados",
    segundoAnio: "Siguieron al 2.º año", reprobacion: "Ramos reprobados 1.er año", proyeccion: "Proyección",
  },
  tablaSinRegistro: "Sin registro (pandemia)",
  tablaUnSemestre: "solo el 1.er semestre",
  tablaUnSemestrePandemia: "un semestre sin registro (pandemia)",
  estadoCerrada: "Cerrada",
  estadoEnCurso: "En curso",
  conProyeccion: "con proyección",
  sinProyeccionMarca: "—",
  sinInfoSufijo: "(+{k} sin información)",
  sinMatriculaSufijo: "(+{k} sin matrícula en 2026-1)",
  notaTabla: "«Cerrada»: 7 años de seguimiento; «en curso»: aún no los cumple. En una generación cerrada la columna muestra a quienes siguen matriculados; en una en curso, a quienes aún no tienen salida, egreso ni cambio registrados (no es lo mismo).",
  curvaGeneracion: "Se elige arriba, en «Resumen de la generación».",
  eliminacionVentanaSinCorte: "en los dos semestres siguientes al corte",
  sinFechaCorte: "su fecha de corte",
} as const;

// ---------------------------------------------------------------------------
// Pestaña «Cohortes»: gráfico «Pasó / se espera», su resumen, el panel de ciencias básicas y «Trayectoria de una generación» del Histórico
// ---------------------------------------------------------------------------
export const PASO_ESPERA_TEXTOS = {
  baseIngresos: "ingresos",
  baseInscripciones: "inscripciones de ramos",
  filas: {
    t1: "Siguieron al 2.º año",
    t1Espera: "Seguirán matriculados en {periodo}",
    t1EsperaSinPeriodo: "Seguirán matriculados un año después de su corte",
    t3Hasta: "Egreso hasta ahora",
    t2Parcial: "Reprobación de ramos, solo el {periodo}",
    t5Hasta: "Eliminación hasta ahora",
    t5Espera: "Eliminación esperada hasta {periodo}",
    t5EsperaSinPeriodo: "Eliminación esperada en los dos semestres siguientes al corte",
    t2: "Reprobación de ramos del 1.er año",
    t3Nominal: "Egreso dentro de la duración oficial",
    t3Mas2: "Egreso dentro de la duración oficial más 2 semestres",
    t3Horizonte: "Egreso dentro de {anios} años",
    t4: "Cambio de carrera o sede",
    t5: "Eliminación",
  },
  primerSemestre: "1.er semestre",
  cortoT2Parcial: "Reprobación de ramos del 1.er semestre",
  notaT2Parcial: "El primer año aún no termina: solo se observó el {periodo}. Se compara con lo habitual del 1.er semestre de las generaciones cerradas, no con el año completo.",
  aunNo: "Aún no se puede saber (faltan {faltan} semestres)",
  aunNo1: "Aún no se puede saber (falta 1 semestre)",
  habitualPunto: "Lo habitual en los primeros {sem} semestres: {valor}",
  habitualPunto1: "Lo habitual en el 1.er semestre: {valor}",
  habitualCeldaPunto: " (en los primeros {sem} semestres)",
  tiposParcial: "Solo se observó el {periodo}: se compara con lo habitual del 1.er semestre de las generaciones cerradas.",
  /** El motivo, sacado del propio documento: `{desde}` es la primera generación que el modelo proyecta. */
  motivoSinProyeccion: "Sin proyección: los modelos conservados solo se aplican a las generaciones de {desde} en adelante (se validaron con un corte tras 1, 2 o 4 semestres de seguimiento); esta generación ya pasó esa etapa.",
  diferenciaEsperado: "Se espera que egrese {cmp} {plazo}: {valor} frente a {habitual}",
  esperadoPlazo: { t3_nominal: "dentro de la duración oficial", t3_mas2: "dentro de la duración oficial más 2 semestres" } as Record<string, string>,
  /** Nombre corto de cada fila dentro de las frases del resumen. */
  corto: {
    t1: "Siguieron al 2.º año", t1_espera: "Seguirán matriculados", t3_hasta: "Egreso hasta ahora", t5_espera: "Eliminación esperada", t2: "Reprobación de ramos del 1.er año", t3_nominal: "Egreso dentro de la duración oficial",
    t3_mas2: "Egreso con 2 semestres más", t3_horizonte: "Egreso", t4: "Cambio de carrera o sede", t5: "Eliminación",
  } as Record<string, string>,
  diferencia: "{nombre}{esperado}, {cmp}: {valor} frente a {habitual}",
  similaresClausula: "similar a lo habitual: {filas}",
  indistintoClausula: "no se distingue de lo habitual: {filas}",
  sinReferenciaClausula: "sin referencia de lo habitual: {filas}",
  sufijoEsperado: " (esperado)",
  notaEgresoHito: "Lo ya egresado cuenta a cualquier plazo; lo esperado suma a quienes se proyecta que egresen hasta ese plazo.",
  notaEliminacion: "Lo esperado suma lo ya eliminado y lo proyectado para una ventana de dos semestres; es orientativo y no se compara con lo habitual.",
  notaOtroPeriodo: "Es otro hecho que «Siguieron al 2.º año»: es la continuidad en el período indicado de los estudiantes vigentes; por eso no se compara con lo observado ni con lo habitual.",
  titularEnCurso: "Hasta ahora, de {n} ingresos: {dejaron} dejaron la UCN ({pDejaron}), {cambiaron} se cambiaron de carrera o sede ({pCambiaron}) y {eliminados} fueron eliminados ({pEliminados}).",
  hechosCerrada: "De {n} ingresos de la generación {cohorte}, {egresaron} ({pEgresaron}) egresaron, {eliminados} ({pEliminados}) fueron eliminados, {dejaron} ({pDejaron}) dejaron la UCN y {cambiaron} ({pCambiaron}) se cambiaron de carrera o sede.",
  sinHabitual: "Todavía no hay una referencia de lo habitual: hacen falta al menos 3 generaciones cerradas del programa con la cifra.",
  comparacionMarco: "Frente a lo habitual del programa (mediana de {k} generaciones cerradas; «similar» es una diferencia de hasta {umbral} puntos porcentuales): {partes}.",
  comparacion: { mas: "más que lo habitual", menos: "menos que lo habitual" },
  notaEsperado: "Lo esperado viene del modelo, es un rango aproximado (incluye el error del modelo en generaciones pasadas) y se refiere a los estudiantes que siguen vigentes en esta generación.",
  sinRango: "sin rango validado",
  sinProyeccion: "Esta generación no tiene proyección del modelo, así que solo se muestra lo ya ocurrido.",
  familias: { mat: "Matemática", fis: "Física", qui: "Química" },
  tipos: { profesional: "Formación profesional", basicas: "Ciencias básicas", general: "Formación general", otras: "Otras disciplinas" } as Record<"profesional" | "basicas" | "general" | "otras", string>,
  // el gráfico
  graficoTitulo: "Pasó / se espera",
  filaBase: "de {n} {base}",
  graficoAria: "Una pista de 0 a 100 % por pregunta, con lo ya ocurrido, lo esperado (rango y valor más probable) y lo habitual del programa.",
  graficoDescripcion: "Para cada pregunta: lo que pasó en la generación {cohorte}, lo que se espera del modelo y lo habitual del programa.",
  leyenda: { paso: "Ya ocurrido", espera: "Se espera (rango y valor más probable)", habitual: "Lo habitual del programa (mediana)" },
  tooltip: {
    base: "Base: {n} {base}",
    paso: "Ya ocurrido: {valor} ({a} de {n})",
    espera: "Se espera: {lo} a {hi} (más probable: {punto})",
    habitual: "Lo habitual: {valor} (mediana de {k} generaciones cerradas)",
    sinHabitual: "Lo habitual: sin referencia (menos de 3 generaciones cerradas)",
  },
  tabla: { pregunta: "Pregunta", base: "Base", n: "Tamaño de la base", paso: "Ya ocurrido", espera: "Se espera (rango)", masProbable: "Valor más probable", habitual: "Lo habitual" },
  sinHabitualCelda: "sin referencia",
  notaT6: "El postgrado en la UCN (la sexta pregunta) no tiene una cifra por generación, por eso no aparece en el gráfico.",
  comoLeerlaTitulo: "Cómo leerla",
  comoLeerla: [
    "Cada fila es una pregunta y su barra va de 0 a 100 % de su base: los ingresos de la generación o, en la reprobación de ramos, las inscripciones de ramos del primer año.",
    "La barra es lo que ya ocurrió. La línea con un punto es lo que espera el modelo: el rango y el valor más probable. La marca vertical es lo habitual del programa, la mediana de sus generaciones cerradas; no se dibuja si hay menos de 3.",
    "«Similar» significa que la diferencia con lo habitual es de hasta 2 puntos porcentuales. En el egreso, lo esperado suma lo ya egresado y lo proyectado entre quienes siguen vigentes, siempre sobre los ingresos. En la eliminación, lo esperado cubre solo dos semestres y no se compara.",
    "Lo habitual no incluye a la generación que se mira. Si una generación tiene varios grupos proyectados, el rango suma los rangos de cada grupo, por eso es más ancho (criterio conservador).",
    FRASE_ELIMINADOS,
  ],
  detalleTexto: "Ver detalle en texto",
  // titular y barra
  tituloBarra: "Dónde quedó cada ingreso de esta generación",
  // ciencias básicas
  tiposTitulo: "Reprobación del primer año por tipo de ramo",
  tiposSub: "Porcentaje de inscripciones de ramos reprobadas durante los dos primeros semestres regulares, según el tipo de ramo para la carrera, frente a lo habitual del programa.",
  basicasFila: "{a} de {n} inscripciones",
  basicasHabitual: "Lo habitual: {valor}",
  basicasSinHabitual: "Lo habitual: sin referencia",
  basicasCerradas: "{k} generaciones cerradas",
  basicasLeyenda: { generacion: "Generación", habitual: "Lo habitual del programa" },
  tiposNota: "Cuenta inscripciones de ramos (no estudiantes), sin los períodos de 2019-2 y 2020-1 en que no se registró la reprobación y sin los ramos convalidados. Ciencias básicas incluye la apertura en matemática, física y química. Lo habitual es la mediana de las generaciones cerradas del programa.",
  tiposAria: "Reprobación del primer año por tipo de ramo (formación profesional, ciencias básicas, formación general y otras disciplinas), frente a lo habitual del programa.",
  tiposColumnas: { tipo: "Tipo de ramo", depto: "Departamento", reprobados: "Reprobadas", evaluadas: "Inscripciones", pct: "% reprobado", habitual: "Lo habitual" },
  tiposSinInscripciones: "Sin inscripciones evaluadas en el primer año de esta generación.",
  otrosBasicas: "Otros ramos de ciencias básicas",
  tiposAperturaTitulo: "Ciencias básicas, por disciplina",
  tiposComoLeerlaTitulo: "Cómo leerla",
  tiposComoLeerla: "Cada ramo se clasifica según la carrera en que se cursa. Es de formación profesional el que dicta un departamento con al menos el 5 % de las inscripciones de la carrera, y también los de formación profesional electiva. Es de ciencias básicas el de Matemática, Física, Química o Ciencias Básicas; es de formación general el de Teología, Inglés, Formación General y unidades similares; y es de otras disciplinas el de un departamento con menos del 5 % de las inscripciones de la carrera. Hay dos excepciones: en las carreras del área de Ciencias Básicas, los ramos de ciencias básicas cuentan como formación profesional; y una unidad de formación general que reúne el 15 % o más de las inscripciones de la carrera también cuenta como formación profesional (por ejemplo, Teología en Pedagogía en Filosofía y Religión, o la Escuela de Inglés en Pedagogía en Inglés). Los ramos convalidados no se cuentan.",
  // Histórico: trayectoria por generación
  trayectoriaGraficoTitulo: "Dónde quedó cada generación, de {desde} a {hasta}",
  trayectoriaGraficoAria: "Barras apiladas al 100 %, una por generación de ingreso: egresados, siguen matriculados, cambio de programa, dejaron la UCN y eliminados.",
  trayectoriaTablaN: "Ingresos",
  trayectoriaGeneracion: "Generación",
  trayectoriaEnCursoNota: "Las generaciones «en curso» muestran lo observado hasta {corte}. Quien aún no tiene egreso, salida ni cambio registrados se reparte según su matrícula en 2026-1 y su plazo de titulación. No se proyecta nada para lo que aún no pasó.",
  // Modelos
  reentrenamientoTitulo: "Antes y después del reentrenamiento",
  reentrenamientoSub: "La misma métrica de cada tarea con el modelo anterior y con el reentrenado, con su intervalo del 95 %.",
  reentrenamientoColumnas: { tarea: "Tarea", modeloAntes: "Modelo anterior", modeloDespues: "Modelo reentrenado", metrica: "Métrica", antes: "Antes", despues: "Después", ic: "Intervalo del 95 %" },
} as const;

/** «Cohortes»: perspectiva año a año de los estudiantes que siguen de la generación elegida (modelo de tiempo hasta el egreso). */
export const PERSPECTIVA_TEXTOS = {
  titulo: "Qué pasaría con los estudiantes que siguen",
  intro: "De los {n} estudiantes de la generación {cohorte} que siguen en la carrera al cierre de {corte}, se estima cuántos habrán egresado, habrán salido o seguirán estudiando al terminar cada año.",
  aclaracion: "Es una estimación del modelo de tiempo hasta el egreso, no una decisión sobre ninguna persona. «Salidas» incluye las eliminaciones y cualquier otro retiro: el modelo no los separa. En las generaciones pasadas de 2018 a 2020, hasta donde llega su seguimiento, el error típico de cada cifra va de casi 0 a unos 15 puntos porcentuales según el plazo, y fue mayor en la generación 2020, en la que el modelo estimó por debajo las salidas (unos 4 puntos en promedio) y, en menor medida, el egreso (cerca de 1 punto). El rango de cada cifra incluye el error que el modelo tuvo en esas generaciones pasadas (tres como máximo), además de la variación al azar; por eso es ancho y aproximado, no una garantía exacta del 95 %. Donde el plazo supera el seguimiento observado se usa el error del plazo observado más cercano.",
  primerAnio: "El primer año es una proyección: el 2.º semestre de 2026 está en curso y sus datos no se leen.",
  hasta: "El modelo llega hasta {anio} para esta generación; más allá no se proyecta.",
  grupos: { egresados: "Egresados", salidas: "Salidas", siguen: "Siguen estudiando" },
  columnas: { anio: "Al cierre de", egresados: "Egresados", salidas: "Salidas", siguen: "Siguen estudiando", total: "Estudiantes" },
  verTabla: "Ver las cifras de cada año",
  rango: "entre {lo} y {hi}",
  sinRango: "sin rango validado",
  ejeY: "Parte de la generación",
  descripcion: "Parte de los estudiantes actuales de la generación que se espera que hayan egresado, hayan salido o sigan estudiando, al cierre de cada año.",
  aria: "Barras apiladas por año: egresados, salidas y estudiantes que siguen.",
  cargando: "Cargando la perspectiva de la generación…",
  noDisponible: "La perspectiva no está disponible ahora.",
  sinVigentes: "La generación {cohorte} no tiene estudiantes actuales que proyectar en este programa.",
  sinModelo: "Para la generación {cohorte} no hay perspectiva: sus estudiantes actuales ya pasaron las etapas que cubren los modelos (la primera generación proyectada es la {desde}).",
  sinProyeccion: "Aún no hay una proyección publicada para este programa.",
} as const;
