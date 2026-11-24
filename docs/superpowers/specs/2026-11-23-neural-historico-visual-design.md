# DAI Neural — Histórico que se entiende con la vista

Fecha: 2026-11-23. Estado: borrador para aprobación. Sigue a `2026-11-23-neural-historico-conciliable-design.md` (etapa 1, ya implementada y sin commit).

## Por qué

La etapa 1 dejó cifras que concilian entre sí y con SIES, pero se leen como texto: cada sección abre con párrafos, los cuadres son cuatro párrafos con nombres de vistas técnicas y la página es larga. El usuario quiere que un directivo entienda lo esencial **viendo**, sin leer, y que el auditor siga encontrando el detalle que concilia.

## Metas, no metas y anti-metas

**Metas**
- Una portada arriba del Histórico con cuatro gráficos que responden lo esencial sin hacer scroll.
- Cada cuadre con SIES se muestra como un puente gráfico.
- Los gráficos de las secciones que hoy cuesta leer se rehacen.

**No metas**
- Cambiar cifras, reglas de conteo o modelos. Las predicciones siguen idénticas byte a byte.
- Selectores de cohorte o año (etapa 2 del diseño anterior).
- Commit, publicación en el warehouse o push: siguen pendientes de OK aparte.

**Anti-metas**
- Una misma cifra con dos valores distintos en dos lugares de la página (por ejemplo, la portada y su sección).
- Un gráfico sin forma de ver sus números (tabla «Ver los datos»).
- Identidad solo por color.

## Decisiones del usuario

1. **Portada en cuadrícula 2 × 2** (elegida frente a una fila de 4 tarjetas compactas). Cada tarjeta: pregunta, cifra principal, gráfico mediano legible y enlace a su sección.
2. **Cuadre como puente** (elegido frente a «dos barras y una lista»): parte del denominador de SIES, aplica cada diferencia con nombre como un tramo y llega al denominador de Neural; debajo, las dos tasas. El nombre de la vista técnica y la definición quedan en un desplegable.

## La portada

Va arriba del selector de secciones, sigue al filtro de facultad o programa como el resto, y cada tarjeta lleva a su sección (mismo mecanismo que el selector actual).

| Tarjeta | Pregunta | Cifra principal | Gráfico | Lleva a |
|---|---|---|---|---|
| 1 | ¿Cuántos siguen al 2.º año? | Retención Neural de la sección 1, con SIES al lado | Dos líneas por cohorte, Neural y SIES, cohortes 2015–2019 y 2022–2023 (hueco en 2020–2021, que no se calcula) | Trayectoria |
| 2 | ¿Dónde terminó cada generación a los 7 años? | «X de cada 100 egresaron» | Una barra horizontal al 100 % con las cinco partes del embudo | Trayectoria |
| 3 | ¿Qué parte del pregrado se elimina cada año? | Tasa del último año completo, con «X de M matriculados» | Una línea de la tasa por año (eliminados ÷ matriculados Banner) | Por año calendario |
| 4 | ¿El modelo acierta y sirve para elegir a quién apoyar? | Alcance con el 10 % de mayor riesgo | Dos barras: con el modelo y al azar; debajo «siguieron X %, el modelo esperaba Y %» | Generación reciente y modelo |

Reglas:
- **Cifras idénticas a las de su sección.** Cada tramo de la tarjeta 1 usa la misma base que el cuadre de su sección (todos los ingresos, regla Banner): 2015–2019 = cuadre de la sección 1 (hoy 83,8 % frente a SIES 81,1 %), 2022–2023 = cuadre de la sección 2 (hoy 84,7 % frente a 85,2 %).
- **Tarjeta 1, dos tramos separados:** las cohortes 2015–2019 y 2022–2023 se dibujan como dos grupos con un corte visible y la etiqueta «2020–2021 sin cálculo»; la línea no cruza el hueco, para que no se lea como tendencia. La cifra principal es la del tramo más reciente (2022–2023), con su par SIES; la del tramo antiguo va como texto secundario.
- **Tarjeta 1 sin cifra oficial** para el filtro: se dibuja solo la línea de Neural, con la nota «Sin cifra SIES para esta población» (o «La cifra oficial existe solo para toda la UCN», según `nivel_oficial`). Los puntos de cohortes con menos de 10 ingresos llevan la marca «pocos casos» (nunca se ocultan).
- **Tarjeta 3:** usa `eliminados.por_anio` (personas eliminadas ÷ matriculados Banner del mismo año, la cifra del resumen de la sección 3), no `eliminados.anios` (la revisión del modelo T5). La línea lleva una marca en 2025 «reglamento nuevo» y los años 2024–2025 la nota de registro en revisión; la cifra principal dice el año y repite esa advertencia en una línea, para que la baja no se lea como mejora sin contexto.
- **Tarjeta 4:** solo el alcance (con el modelo frente al azar) y el error del total esperado en puntos («el modelo erró el total por 0,5 puntos»), sin repetir el 94,3 % de la población del modelo junto al 84,7 % de la tarjeta 1.
- **Sin datos:** si el bloque falta para el filtro (documento antiguo, programa sin generaciones), la tarjeta muestra su línea «sin datos» y sigue siendo una tarjeta del mismo tamaño.
- **Enlace de cada tarjeta:** cambia la sección elegida en el selector y lleva el foco y el scroll a esa sección. No agrega parámetro a la dirección (el enlace directo no cambia); el botón Atrás del navegador no cambia de sección, igual que hoy.
- **Impresión:** la portada se imprime junto con la sección visible, con los colores claros de impresión que ya existen; el constructor verifica que los gráficos de ECharts salgan en la impresión.

## El puente de cuadre

Aplica a todos los cuadres que tienen cifra oficial: retención y titulación en la sección 1, retención en la sección 2 y matrícula en la sección 3.

- Barra inicial: denominador SIES. Un tramo por fila de `diferencia`, en el orden del documento, con su etiqueta y su conteo con signo. Barra final: denominador de Neural. Los tramos suman exacto (ya lo garantiza `verificar_conciliacion`).
- Dirección: como `diferencia` es SIES − Neural, cada tramo se dibuja como el paso de SIES a Neural (signo invertido), y la etiqueta dice el sentido en palabras («Neural cuenta 2.185 más: reingresos a otra carrera»).
- Debajo: las dos tasas («SIES 81,1 % · Neural 83,8 %») y, cuando existe, la de solo primeros ingresos como nota.
- Matrícula (sin tasa): solo el puente de conteos.
- Filas con n = 0 no se dibujan (regla ya vigente).
- Sin cifra oficial: la línea de texto actual, sin gráfico.
- **Ejemplo de signos:** retención 2015–2019: SIES 10.258 → tramo «Neural cuenta 2.185 más: reingresos a otra carrera» (avanza a la derecha) → «Neural cuenta 210 más: otras diferencias de registro» → Neural 12.653. Matrícula 2025: SIES 11.645 → «SIES cuenta 14 más: personas en dos programas» (retrocede a la izquierda) → «SIES cuenta 33 más: otras diferencias» → Neural 11.598. Las etiquetas salen del campo `etiqueta` de cada fila del documento; el sentido («Neural cuenta más» / «SIES cuenta más») lo pone la página según el signo.
- La nota de primeros ingresos aparece solo cuando el documento la trae; si no, no se reserva espacio.
- **Un solo componente de puente** recibe una lista genérica de pasos (inicio, tramos con signo, fin). Lo usan los cuadres y también el puente de la sección 2 hacia la población del modelo (`siguieron.puente`: 5.143 → −162 → −47 → 4.934), que no es un cuadre. Se dibuja con SVG propio (no ECharts), con su tabla «Ver los datos».

## Cambios dentro de las secciones

- **Trayectoria, embudo:** una barra al 100 % («de cada 100 que ingresan…»), con leyenda y etiquetas directas en los tramos que caben; la tabla actual pasa a «Ver los datos».
- **Semestres:** «cambio de carrera», «deja la UCN» y «eliminado» con tres colores del orden categórico fijo, validados con el validador de paleta para modo claro y oscuro.
- **Tiempo de egreso:** una barra por carrera en tramos (a tiempo → +1 año → +2 años → después), con la sede en el nombre cuando dos carreras se llaman igual, ordenadas por egreso a tiempo. Los tramos fuera del horizonte se dibujan como «fuera del horizonte», no como cero.
- **Generación reciente:** el puente hacia la población del modelo como diagrama de pasos: 5.143 ingresos → 162 salen en el 1.er semestre → (otras diferencias) → 4.934 que mira el modelo.
- **Por año:** el gráfico principal pasa a la tasa de eliminación; etiqueta solo en el último año; eje y título sin recorte; la anotación del reglamento 2025 no tapa la línea. La cantidad queda en el tooltip y en «Ver los datos».

## Datos que faltan

- **Retención por cohorte** para la tarjeta 1, solo en los cuadres `retencion_1er_anio` de las secciones 1 y 2: `por_cohorte: [{cohorte, oficial: {numerador, denominador} | null, neural: {numerador, denominador}}]`, misma regla y mismos ingresos que el cuadre. Las filas de Neural suman exacto el numerador y el denominador del cuadre, y las de SIES suman exacto su cifra oficial cuando existe (lo verifica `verificar_conciliacion`). Solo aparecen las cohortes del rango del cuadre; 2020–2021 no están en ninguno y no se agregan filas vacías. Es un cambio aditivo en Redes, el esquema del backend y los tipos; las predicciones no cambian.
- Todo lo demás ya existe en el documento: embudo, tasa por año (`eliminados.por_anio`), alcance y siguieron.

## Restricciones

- Reglas de la skill de visualización: forma según la tarea, orden categórico fijo, un solo eje, leyenda con ≥ 2 series, tooltip, tabla «Ver los datos», modo oscuro y claro validados, textura disponible, sin número en cada punto.
- Reutilizar `EChartsChart`, `MarcoGrafico` y los ayudantes de gráficos existentes.
- Sin desborde horizontal a 375 px; controles de al menos 44 px; la portada se imprime.
- Copia en español neutro en `neuralLenguaSimple.ts`, con numerador y denominador.
- El enlace directo `?vista=&facultad=&programa=` sigue igual.
- Solo agregados; sin datos personales.

## Decisiones tomadas por Claude (revisar al leer)

1. La tarjeta 1 usa la base de todos los ingresos para coincidir con el cuadre de su sección; la tasa de primeros ingresos queda como nota del puente. Sus dos tramos se separan y la cifra principal es la del más reciente (2022–2023).
2. La portada sigue al filtro de facultad o programa, como todas las secciones.
3. El puente se dibuja de SIES hacia Neural, porque la cifra oficial es el punto de partida del auditor.
4. La tasa de eliminación usa la matrícula Banner (la misma del resumen de la sección 3).
5. La tarjeta 4 no repite el 94,3 % de la población del modelo, para no ponerlo junto al 84,7 % de la tarjeta 1.
6. La tarjeta 3 marca el reglamento 2025 y el registro en revisión dentro de la propia tarjeta.
7. Los enlaces de la portada cambian de sección sin tocar la dirección; el puente es un componente SVG propio y genérico.

## Lo que queda al constructor

- Composición visual exacta de cada tarjeta y del puente, dentro de las reglas.
- Colores concretos, siempre validados con el validador de paleta en modo claro y oscuro.
