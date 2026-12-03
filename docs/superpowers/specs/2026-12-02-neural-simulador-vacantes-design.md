# DAI Neural: simulador de vacantes de admisión

**Fecha:** 02-12-2026 · **Estado:** borrador para aprobación · **Enfoque elegido por el usuario:** C, «curvas por tramos que se suman»

## 1. Intención

La dirección de la UCN decide cada año cuántas vacantes de admisión abre por carrera. Hoy DAI Neural proyecta lo que ocurrirá con los estudiantes **actuales**; no responde «¿qué pasaría si abrimos 10 vacantes más en esta carrera, o 5 menos en esta otra?». El usuario quiere avanzar hacia una «copia digital» de la universidad que permita simular decisiones. Esta es la **primera de cuatro partes** acordadas, en este orden: (1) vacantes, (2) ramo más fácil, (3) efecto en otras carreras, (4) aranceles (en espera: no hay datos de precios).

**Quién lo usa:** la propia dirección, en una página de DAI Neural, sin intermediarios. La DAI lo mantiene.

**Éxito:** la dirección elige una o varias carreras, mueve sus vacantes y ve al instante, año a año, cuántos estudiantes más (o menos) seguirían, egresarían y saldrían, con un rango honesto y sabiendo qué no considera el simulador.

## 2. Hechos medidos (base del diseño)

- `banner.banner_admision` / `neural_core.postulacion_via` guardan a **todos los postulantes**, no solo a los matriculados: 111.733 filas, 94.008 con `matricula = N` y 17.725 con `Y`. Tienen puntajes, `ponderado`, preferencia, vía (`cod_admision`; `LS` lista de selección, `LE` lista de espera) y colegio.
- El único modelo conservado que usa solo datos de admisión es **T3 `dt_lr_adm` con `k = 0`**. Sus variables son `cod_programa`, `via_clase`, `cod_admision`, `sede`, `tipo_colegio`, `depend_colegio` y los percentiles de los puntajes (`pct_*`). Entrega, por semestre, la probabilidad de egresar, salir o seguir. T1, T4 y T5 necesitan al menos un semestre cursado: no aplican a quien aún no entra.
- D129 da la escala de error histórico de T3 por plazo (en puntos porcentuales), con la varianza adicional entre programas. D130 ajusta las salidas de T3 `k = 0` al reglamento 2024 (`artefactos/ajuste_reglamento_2024.json`).
- La admisión más reciente cerrada es la de 2026 (`202610`). 202620 no se lee.

## 3. Objetivos

1. **Quiénes serían los estudiantes adicionales:** para cada carrera, los postulantes de la admisión 2026 que **no** se matricularon en ella, ordenados por `ponderado` de mayor a menor, por vía regular (`LS`/`LE`). Al **reducir** vacantes salen los matriculados regulares de menor `ponderado`. Las vías especiales (PACE, inclusión, etc.) no cambian.
2. **Matrícula de los convocados:** no todo convocado se matricula. La probabilidad de matricularse de un convocado adicional se mide en los llamados de lista de espera (`LE`) de los procesos 2023–2026 de esa carrera. Si la carrera tiene menos de 30 convocados `LE`, se usa la tasa de su facultad, y si no, la de la UCN.
3. **Qué les pasa:** se aplica T3 `k = 0` (con el ajuste de D130 donde fue adoptado) a cada postulante del tramo. Se suman, ponderadas por la probabilidad de matricularse, las cantidades esperadas por año calendario desde 2027 hasta el fin de la duración nominal + 2 años:
   - estudiantes que **siguen** al cierre de cada año,
   - **egresados** acumulados,
   - **salidas** acumuladas.
4. **Tramos de 5 vacantes:** por carrera, tramos de −5 hasta −30 y de +5 hasta +30 (o hasta agotar postulantes; se informa cuántos tramos hay). Cada tramo guarda, por año, el valor esperado y los componentes del rango: la varianza de muestreo y el semiancho del error de nivel de D129 (escala de programa). Un tramo con postulantes de otra carrera UCN informa cuántos se **trasladarían** desde esa carrera, sin restarlos de ella (eso es la parte 3).
5. **La página suma** los tramos elegidos de una o varias carreras, y entrega totales por carrera, facultad y UCN. El rango se combina igual que en D129: los errores de nivel se suman linealmente y el muestreo en cuadratura.
6. **Perfil de los adicionales:** por tramo, el `ponderado` medio de los adicionales frente al de los matriculados 2026 de esa carrera, y la proporción por tipo de colegio. Esto deja ver que abrir vacantes cambia el perfil de quienes entran.
7. **Validación (antes de publicar):** con las cohortes 2018–2020, comparar lo que T3 `k = 0` esperaba para los **matriculados por lista de espera** (el grupo más parecido a los adicionales) con lo que efectivamente ocurrió, por carrera con al menos 30 casos y en total. Si el sesgo cae fuera del rango de D129 en más de la mitad de las carreras evaluadas, la página lo declara en un aviso destacado.

## 4. No objetivos y antiobjetivos

- **No** mide efectos de capacidad (secciones más llenas, docentes, salas). Se declara en la página.
- **No** mide el efecto en otras carreras (parte 3). Las carreras se tratan como independientes; la página lo dice y muestra cuántos adicionales vendrían de otra carrera UCN.
- **No** incluye aranceles, ingresos económicos ni costos.
- **No** usa T1, T4 ni T5: no hay un modelo con solo datos de admisión. La eliminación académica no se separa de las demás salidas.
- **No** entrena modelos. Los 156 archivos de predicciones no cambian.
- **No** muestra a ningún postulante. No hay listas ni rankings de personas, y nada que permita deducir el pronóstico de una persona: el tramo mínimo es de 5.
- **No** decide admisiones: es planificación agregada, no una decisión sobre personas.
- **Antiobjetivo:** que la dirección lea la cifra como un pronóstico exacto. El rango y lo que no se considera deben verse junto a la cifra, no en una nota al pie.

## 5. Enfoques

| Enfoque | Qué hace | Costo | Decisión |
|---|---|---|---|
| A. Escenarios fijos por carrera | −30 % a +30 % precalculados, una carrera a la vez | No permite combinar carreras | Descartado |
| B. Cálculo en vivo | El backend corre los modelos | Hay que llevar los modelos al backend (hoy solo lee cifras); lento y difícil de validar | Descartado |
| C. Curvas por tramos que se suman | Tramos de 5 vacantes precalculados en Redes; la página los suma | Supone carreras independientes (parte 3) | **Elegido** |

## 6. Decisiones de forma (del controlador; el usuario puede corregirlas)

| Tema | Decisión |
|---|---|
| Escenario base | Las vacantes regulares iguales a los matriculados regulares de 2026 en cada carrera. El simulador muestra **diferencias** respecto de ese escenario, y además la matrícula total esperada (proyección D128 de los actuales + nueva cohorte base + diferencia) |
| Pool de postulantes | Admisión 2026. Si una carrera tiene menos postulantes no matriculados que un tramo, el último tramo queda incompleto y se marca |
| Duplicados | Una persona cuenta una vez por carrera (`max(ponderado)`, como en `sql.py`) |
| Variables | Las mismas que usa T3 `k = 0` en el entrenamiento, construidas desde `postulacion_via` con las mismas funciones de `features.py`. Se comprueba que, para los matriculados 2026, las variables construidas desde la postulación coinciden con las de `snapshot_t3` |
| Rango | El de D129 para T3 `k = 0`, a la escala de programa y al plazo correspondiente; «sin rango validado» donde D129 no lo tenga |
| Módulo | **Módulo nuevo de la Bóveda, «DAI Simulador»** (decisión del usuario del 02-12-2026: «piénsalo como un nuevo módulo»), separado de DAI Neural: id `simulador`, ruta `/simulador`, tarjeta propia en el recibidor, router propio en el backend con su control de acceso por módulo. Es la casa de las cuatro partes del simulador. Como solo muestra cifras agregadas, exige acceso al módulo pero no la aceptación de confidencialidad de Neural |
| Almacenamiento | Los cálculos siguen en Redes (usan sus modelos y datos). Una tabla en `neural_mart` (por carrera: tramos, años y cantidades con esperado, varianza, semiancho, n_tramo, n_traslado, perfil), que lee solo el router del simulador con su esquema de lista permitida |
| Página | «Simulador de vacantes», primera sección de DAI Simulador: elegir carreras, mover las vacantes de cada una en pasos de 5 y ver una tabla y un gráfico por año, con rango, perfil y lo que no considera |
| Alta del módulo | Una migración `backend/sql/009_simulador_modulo.sql` (mismo patrón que `005_neural_modulo.sql`: no da acceso a nadie). Aplicarla fuera del entorno local y dar accesos es decisión del usuario |

### 6.1 Precisiones (respuestas a la revisión del constructor; decisiones del controlador)

| Tema | Decisión |
|---|---|
| Tasa de matrícula según profundidad | **Corregido el 02-12-2026** (la versión por bandas desde el tope de la zona llamada daba 1–2 %, porque esa zona la ocupan seleccionados que rechazaron el cupo: +10 vacantes rendían +0,06 estudiantes). Regla vigente: la lista de espera se llama hasta llenar las vacantes. **Cada vacante adicional se llena** mientras alcancen los postulantes. La tasa de aceptación `a` de la carrera es: matriculados `LE` / filas `LE` con `ponderado` ≥ el del último matriculado `LE` de ese año, sumando 2023–2026; con menos de 30 filas se usa la de la facultad y luego la de la UCN. Para +N se recorre el pool por `ponderado` dando peso `a` a cada postulante hasta que los pesos sumen N (el último recibe la fracción que falta). Si el pool se agota, lo que falta se informa como **vacantes sin llenar**. El tramo es `extrapolado` cuando necesita más postulantes que la mayor zona llamada `LE` de la carrera en esos años |
| Postulantes fuera de la población del modelo | T3 `k = 0` se entrenó con matriculados; aplicarlo a quien no se matriculó supone que esa diferencia no importa. No hay datos para probarlo; se declara en la página y en la documentación. Como prueba más cercana, además de los admitidos por `LE`, la validación compara al **10 % de menor `ponderado`** de los matriculados regulares de 2018–2020 |
| Ajuste de D130 | Solo las salidas de T3 `k = 0` tienen ajuste adoptado. Se aplica con `recalibracion_t3.recalibrar_cifs` (variante V1, sin desplazamiento en egreso), lo que mantiene egreso + salida + siguen = 1 por persona y año |
| Reducción de vacantes | Los retirados son matriculados reales de 2026 ya puntuados por T3 `k = 0` en la proyección. Se usan esas mismas predicciones, sin ponderar (ya se matricularon). La diferencia es su aporte con signo negativo; nunca baja de cero el total de la carrera |
| Horizonte | Hasta la duración nominal + 2 años o hasta el último semestre que T3 `k = 0` predice, lo que llegue antes. Donde D129 no tiene error medido para un plazo, se usa el plazo observado más cercano (`rango_extrapolado`, como en D129); la barra se muestra con la marca |
| Traslados internos | Un adicional que ya se matriculó en otra carrera UCN **cuenta en la carrera simulada** (marcado), pero **no suma** a los totales por facultad ni a la UCN: no es un estudiante nuevo para la universidad. El efecto en su carrera de origen es la parte 3 |
| Matrícula total | Al lanzar se muestran solo las **diferencias** respecto del escenario base y el tamaño de la cohorte base. La matrícula total proyectada a varios años queda para después |
| Carreras con pocos postulantes | Si una carrera tiene menos de 5 postulantes no matriculados, no tiene tramos positivos: aparece con la nota «sin postulantes suficientes para simular más vacantes». Los tramos negativos se mantienen |

## 7. Restricciones

Almacén de solo lectura; credenciales de desarrollo solo en línea por comando; nunca leer 202620; solo agregados (mínimo 5 personas por tramo); `sexo` solo para equidad; `cohorte_anio` nunca como variable; sin decisiones automáticas de admisión; código y comentarios en inglés; documentos y textos de la interfaz en español neutro y en oración; TDD; sin commit sin el OK del usuario.

## 8. Lo que queda al constructor

- Cómo identificar «convocado por lista de espera» y su tasa de matrícula con las columnas disponibles (`cod_admision = LE`, `matricula`, `lugar_lista` si se extrae).
- La forma exacta de la tabla del mart y del endpoint, siguiendo el patrón de `vista_proyeccion`.
- La forma visual de la sección, siguiendo los componentes de «Lo que viene».
