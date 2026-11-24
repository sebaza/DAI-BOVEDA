# DAI Neural — Histórico con cifras que concilian

Fecha: 2026-11-23. Estado: borrador para aprobación.

## Por qué

La franja «Lo esencial» del Histórico muestra tres cifras que, puestas juntas, parecen contradecirse:

- 94 % «siguieron»: estudiantes de las cohortes de prueba del modelo (2022–2023) que terminaron el 1.er semestre y seguían matriculados un año después.
- 21 % «bajas en el 1.er año»: de todas las **bajas** de las cohortes con 6 años de seguimiento, la parte ocurrida en los semestres 1 y 2. El denominador son bajas, no estudiantes.
- 629 eliminados: personas eliminadas en un año calendario, en cualquier año de la carrera, en todo el pregrado.

Un lector cuidadoso, como un contador auditor, ve «300 no siguieron» junto a «629 eliminados» y concluye que los números no cuadran. Los números son correctos, pero cada cifra habla de una población distinta y la página no lo dice.

**Objetivo del usuario:** que a un auditor no le suene raro ningún par de cifras que se vean juntas, y que se pueda mirar tanto una generación antigua completa como la generación reciente.

## Regla de diseño

1. **Cifras que se muestran juntas comparten población y período.** Si dos cifras están en el mismo resumen, una se puede derivar o conciliar con la otra.
2. **Cada cifra muestra su numerador y su denominador.** Ejemplo: «2.256 de 2.400 (94 %)», nunca solo «94 %».
3. **Cada sección declara su población arriba,** en una línea: quiénes, cuántos y de qué período.
4. **Las sumas cuadran en pantalla.** Un embudo suma exactamente su total; si no puede sumar, la diferencia se nombra («sin información: N»).

## Cifras oficiales de referencia

El usuario indicó que las cifras con que un auditor va a comparar son las que publica la DAI en https://dai.ucn.cl/business-intelligence: retención de 1.er año, matrícula y titulación oportuna. Salen del SIES (corte censal al 30 de abril), a través de `dai_indicadores`.

5. **Cuadre con la cifra oficial.** Cuando Neural muestra un concepto que tiene indicador oficial, pone la cifra oficial al lado, con su fuente. Si no coinciden, una línea dice cuánto difieren y por qué. Ejemplo (números ilustrativos): «SIES: retención de 1.er año 84,41 % (2.096 de 2.483). Aquí: 2.256 de 2.400, contados desde el fin del 1.er semestre. Diferencia de N: 83 estudiantes que salieron en el 1.er semestre».

| Concepto en Neural | Indicador oficial con que se cuadra |
|---|---|
| Ingresos de la cohorte (sección 1) y N de la sección 2 | Matrícula de 1.er año (SIES, 30 de abril) |
| «Siguieron» (sección 2) y retenidos al 2.º año del embudo (sección 1) | Retención de 1.er año (SIES) |
| Tiempo de egreso «a tiempo» (sección 1) | Titulación oportuna (SIES) |
| Denominador de eliminados (sección 3) | Matrícula total de pregrado (SIES, 30 de abril) |
| Eliminados (sección 3) | Sin indicador oficial: se cuentan por año en que ocurrió la eliminación y por persona |

**Retención (verificada el 2026-11-23 en los datos abiertos de la DAI, `dai_indicadores.mv_retencion_*`):** la cohorte es el año de ingreso a la carrera de origen. Cuenta como retenido quien sigue matriculado en la UCN con la misma cohorte de origen, en cualquier carrera, o ya se tituló de su carrera. Regla DAI: en pregrado se excluyen los programas de menos de 3 años, y cada estudiante cuenta una vez por cohorte, institución y programa. Valores UCN de pregrado, retención de 1.er año: cohorte 2022 84,58 %, 2023 85,67 %, 2024 85,92 %, 2025 84,41 % (2.096 de 2.483). Cohorte 2022 por año: 84,58 %, 75,62 %, 71,23 %, 67,00 %. Consecuencia para el embudo: un cambio de carrera cuenta como retenido en SIES, así que el cuadre suma «siguen matriculados + cambio de carrera + egresados».

**Antes de construir, el constructor verifica en `dai_indicadores`** la definición de titulación oportuna (plazo), la de matrícula, y si los tres indicadores existen por facultad y programa. Las cifras de Neural adoptan esa definición cuando los datos lo permiten; cuando no, se aplica la regla 5. Ojo: en el warehouse ya existen otras dos retenciones de 1.er año que no coinciden con SIES (`banner.banner_retencion` y `rag_tables.ret_1er_preg`, documentadas en `dai-portal/research/retencion-fuentes-discrepancia.md`). Neural cuadra contra SIES, no contra esas.

## Metas, no metas y anti-metas

**Metas**
- Reorganizar el Histórico en secciones, cada una con una población declarada y un resumen que concilia.
- Etapa 2: elegir la cohorte o el año dentro de cada sección, y que eso mueva todas las cifras de la sección.

**No metas**
- Reentrenar modelos o cambiar predicciones. Las predicciones siguen idénticas byte a byte; solo cambian las vistas que se calculan a partir de ellas.
- Cambiar las otras pestañas (Proyecciones, Modelos, Traslados, Cohortes).
- Un selector único de cohorte para toda la página (descartado: cualquier cohorte deja la mitad de los bloques vacíos).

**Anti-metas** (fallaría aunque funcione)
- Dos cifras en el mismo resumen que no se pueden conciliar.
- Un porcentaje sin su denominador a la vista.
- Mostrar «lo que el modelo esperaba» en cohortes que el modelo vio al entrenarse.

## Enfoques considerados

- **A. Tres secciones con selector propio, en dos etapas (elegido).** Etapa 1: secciones con población fija y resúmenes que concilian. Etapa 2: selector de cohorte o año por sección. Resuelve el problema del auditor desde la etapa 1.
- **B. Tres secciones sin selector.** Igual a la etapa 1 de A. Más barato, pero no permite mirar una cohorte puntual. Queda incluido como la etapa 1.
- **C. Un único selector de cohorte para toda la página.** Descartado: ninguna cohorte tiene todos los bloques (la trayectoria completa necesita cohortes antiguas, el modelo solo se evalúa en 2022–2023, y varios bloques son por año calendario).

## Estructura nueva del Histórico

El selector de facultad o programa sigue arriba y aplica a todas las secciones, como hoy. La franja «Lo esencial» desaparece; cada sección abre con su propio resumen.

### Sección 1 — Trayectoria de una generación

- **Población:** ingresos a una carrera (episodios k=0 de T3) de las cohortes que ya cumplen el horizonte fijo de seguimiento (ver decisiones). La unidad es «ingreso a una carrera», y la línea de población lo dice: quien cambia de carrera aparece una vez por cada carrera.
- **Resumen (embudo) al cierre del horizonte:** «De N ingresos: E egresaron, M siguen matriculados, C se cambiaron a otra carrera de la UCN, D dejaron la UCN, X fueron eliminados». Las cinco partes suman N. Si alguna salida no se puede clasificar, va como «sin información: K» y también suma.
- **Debajo del embudo:** «En el 1.er año dejaron la carrera A de N (a %)», con A contenido en C + D + X.
- **Bloques:** en qué semestre se pierden (hoy `semestres`) y tiempo de egreso (hoy `tiempo_egreso`), los dos calculados sobre exactamente los mismos episodios del embudo.
- **Episodios sin duración nominal registrada:** se incluyen en N y en el embudo; en tiempo de egreso aparecen como «sin duración registrada: K».

### Sección 2 — Generación reciente y modelo

- **Población:** cohortes de prueba del modelo T1 (hoy 2022–2023), estudiantes que terminaron el 1.er semestre.
- **Resumen:** «De N que terminaron el 1.er semestre: S siguieron un año después (s %); el modelo esperaba Ê (ê %)». Además, «no siguieron: N − S».
- **Bloques:** siguieron y su comparación por facultad, alcance, perfil de ingreso y primer semestre. Todos comparten N, salvo primer semestre, que hoy excluye a quienes no tienen ramos registrados; ese bloque declara su propio N y la diferencia («sin ramos registrados: K»).
- **Revisión del modelo de eliminación (T5):** usa otras cohortes (se mide en el 2.º año, cohorte + 1). Va en esta sección como bloque aparte, con su propia línea de población, y no entra al resumen.

### Sección 3 — Por año calendario

- **Población:** todo el pregrado, por año calendario.
- **Resumen:** «En el año Y fueron eliminados X, de M matriculados en pregrado ese año (x %)». En la etapa 1, Y es el último año completo (2025).
- **Bloques:** eliminados por año, causales del reglamento y causales por programa (hoy `causales_programa`).
- **Numerador, denominador y causales usan la misma unidad y los mismos filtros** (nivel pregrado, mismas exclusiones de vía de admisión, mismo nivel de facultad o programa). La suma de las causales de un año es igual al total de eliminados de ese año. No hay indicador oficial de eliminados, así que la unidad es: la eliminación cuenta en el año en que ocurrió, y se cuentan personas (una persona eliminada dos veces el mismo año cuenta una vez).
- **Fuente del denominador:** la matrícula de pregrado de SIES al 30 de abril del año. Si SIES no la tiene por facultad o programa, el constructor usa la matrícula de Banner al mismo corte y muestra el cuadre con SIES a nivel UCN.

### Sección 4 — Rendimiento en asignaturas

- **Población:** inscripciones en asignaturas de pregrado en la ventana de períodos (hoy 2021–2025). La unidad es la inscripción, no la persona, y la línea de población lo dice.
- **Bloques:** ramos reprobados, esperado frente a ocurrido, cuellos de botella y semestre de la malla. Van en su propia sección porque su unidad y su ventana no son las de la sección 3.
- **Etapa 2:** selector de año, que mueve los cuatro bloques. «Esperado frente a ocurrido» solo existe en los años de prueba y posteriores, y lo dice cuando el año elegido no los tiene.

### Sección 5 — Cómo funciona el modelo

Los bloques de señales y de cuándo esperar (hoy en «Fundamentos del modelo») no hablan de una población: quedan como están, al final y solo para «Toda la UCN».

## Etapa 1 — qué cambia

**Redes** (`Redes/evaluation/vista_historica.py`, `vista_egreso.py`, `vista_permanencia.py`):
- Cambiar el marco de la trayectoria al horizonte fijo de 14 semestres (hoy `SEM_MAX = 12`) y agregar los conteos del embudo: egresados, siguen matriculados, cambio de carrera, dejaron la UCN, eliminados y sin información, sobre los mismos episodios.
- Calcular `tiempo_egreso` sobre esos mismos episodios (hoy usa otra regla de seguimiento y otro conjunto).
- Igualar la unidad de causales y totales de eliminados (hoy los totales cuentan episodio-año y las causales una por episodio).
- Agregar la matrícula de pregrado por año como denominador de la sección 3.
- Leer de `dai_indicadores` (solo lectura) las cifras oficiales de la tabla de referencia, por cohorte o año y, si existen, por facultad y programa, y guardarlas en el documento junto a las cifras de Neural para el cuadre.
- Regenerar `neural_mart.vista_historica`.

**Backend:** actualizar los esquemas de `HistoricoVista` (`backend/app/services/neural/schemas.py`) con los campos nuevos. El endpoint y sus parámetros no cambian.

**Frontend** (`NeuralLoQuePaso.tsx`, `NeuralLoQuePasoTemas.tsx`, `neuralLenguaSimple.ts`, `neural.ts`):
- Reemplazar los temas actuales por las cuatro secciones.
- Cada sección muestra su línea de población y su resumen con numerador y denominador.
- Quitar «Lo esencial» y su navegación `onIr`.
- El enlace directo (`?vista=…`) sigue funcionando; el parámetro de tema, si se agrega, sigue la misma regla de lectura y escritura que hoy.

**Publicación en Pages:** volver a publicar con `scripts/publicar_warehouse_neural.py`, con el OK del usuario. Mismas URL y misma cantidad de respuestas; no requiere cambios en wh-api.

## Etapa 2 — selectores

- **Sección 1:** selector de cohorte entre las que tienen seguimiento completo, más «Todas».
- **Sección 2:** 2022, 2023 o ambas.
- **Sección 3:** selector de año.
- **El dato viaja completo en la misma respuesta:** cada documento trae las cifras por cohorte o por año, y el navegador filtra, igual que el selector «Generación» de la pestaña Cohortes. Así no se agregan URL nuevas, la publicación sigue con la misma cantidad de respuestas y wh-api no cambia. Esto importa porque hoy el despliegue de wh-api está bloqueado en Jenkins.
- **El selector de cada sección vive en la dirección de la página,** como la pestaña y la población, para que el enlace copiado e impreso lo conserve.

## Restricciones

- **Datos personales:** solo agregados. Grupos de menos de 10 llevan la marca «pocos casos»; no se suprimen.
- **Modelos:** no se reentrenan, y las predicciones quedan idénticas byte a byte. «Lo que el modelo esperaba» solo se muestra en cohortes de prueba.
- **Warehouse:** solo se escriben `percepcion.neural_respuesta` y `percepcion.neural_publicacion`, con el OK del usuario.
- **Commits y pushes:** solo con el OK del usuario.

## Decisiones tomadas por Claude (revisar al leer)

1. **Horizonte fijo e igual para todas las carreras:** 7 años (14 semestres) desde el ingreso. Así N es exactamente el total de ingresos de la cohorte y cuadra con el conteo de admisión; una regla por carrera mezclaría cohortes completas e incompletas dentro de «Toda la UCN». Las carreras largas muestran más «siguen matriculados» al cierre, y eso es lo que pasó. Con datos hasta 202610, las cohortes elegibles llegan a 2019.
2. **Tiempo de egreso** se mide dentro de ese mismo horizonte: «a tiempo», «+1 año» y «+2 años» se muestran solo cuando caben en 7 años; si no caben, «fuera del horizonte».
3. **Cambio de carrera separado de «dejó la UCN»,** con la misma definición de traslado que usa la pestaña Traslados. En T3 un traslado cuenta como salida del programa de origen, así que sin separarlos el embudo diría que dejó la UCN alguien que sigue en ella.
4. **La sección 3 usa la matrícula de pregrado del año (SIES)** como denominador de los eliminados. Los eliminados se cuentan por año en que ocurrió y por persona, porque no hay indicador oficial con que cuadrarlos.
5. **Asignaturas va en su propia sección,** porque su unidad (inscripciones) y su ventana no son las de la sección 3; así cada selector mueve todas las cifras de su sección.
6. **La revisión del modelo T5 queda en la sección 2** como bloque aparte con su propia población, porque es una revisión del modelo, no una cifra de la generación reciente.
7. **Etapa 2: los datos por cohorte viajan en la misma respuesta** en lugar de URL nuevas, para no tocar wh-api.
8. **Cambio aditivo:** los campos que hoy solo alimentan «Lo esencial» se mantienen en el esquema hasta que el frontend nuevo esté publicado, para que la página actual de Pages no se rompa si el warehouse se publica antes. Se quitan en un cambio posterior.

## Lo que queda al constructor

- Nombres de campos nuevos en los documentos y esquemas.
- Diseño visual del embudo (barra apilada o tabla), siempre con números absolutos y porcentajes.
- Textos finales de las líneas de población, siguiendo la regla de diseño.
