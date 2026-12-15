# DAI Quantum: margen de docencia aproximado (propuesta D142)

**Estado:** Aprobada (15-12-2026). El margen nació solo en local; ese mismo día la DAI autorizó publicarlo en Pages (D145). Etapa 1 cargada (Redes, 15-12-2026); etapa 2 construida (motor 1.8.0, backend, 15-12-2026); etapa 3 (interfaz) construida (15-12-2026), pendiente de la revisión del usuario. Es el camino A del módulo de costos. El costo docente por horas y secciones (etapa 2 de `docs/quantum/plan-docentes-finanzas.md`) queda para después.

El simulador ya proyecta el ingreso por arancel. Esta propuesta le resta el costo directo de las unidades académicas y muestra cuánto cambia el margen en cada escenario.

> Este documento no incluye montos por unidad ni márgenes: el repositorio es público.

## Resumen de la decisión propuesta

| Tema | Propuesta |
|---|---|
| Indicador | **Margen de docencia** = ingreso por arancel − costo directo de las unidades académicas |
| Fuente de costos | `ingresos_gastos.resumen_ingresos_costos_f`. Ya está descargada (consulta R101, `artefactos/quantum_fuentes/`, fuera de git); no exige una extracción nueva |
| Año base | 2024, el mismo de los ingresos. 2023 y 2025 sirven para comprobar estabilidad |
| Reparto | El costo de cada departamento se reparte entre las carreras **que toman sus ramos**, no según la facultad a la que pertenece |
| Qué cambia con la matrícula | Solo los honorarios por hora. La planta y los demás gastos quedan fijos |
| Variables nuevas | «Planta académica» y «Honorarios por hora», en %, dentro de Finanzas |
| Costos comunes | Rectoría y vicerrectorías no se reparten; se informan aparte, solo en la vista UCN |
| Pages | Por defecto **no se publica**; con la autorización de la DAI (D145) se incluye con `--con-costos` |

## Por qué no basta con restar el costo de cada facultad

El ingreso sigue a la carrera del estudiante. El costo, en cambio, queda en el departamento que dicta el ramo. Matemáticas, Física, Química y Teología dictan para toda la UCN: cargan el gasto, pero el arancel va a otras facultades.

Con una resta directa, la Facultad de Ciencias y el Instituto de Ciencias Religiosas aparecerían con un déficit que no es real, y las facultades que usan sus ramos se verían mejor de lo que están. Por eso el reparto es parte de esta propuesta y no una mejora posterior.

## Cálculo

### 1. Costo directo por departamento

Tres componentes por departamento, en pesos de 2024:

| Componente | Columnas | Comportamiento |
|---|---|---|
| Planta | las tres `rentas_*` | Fijo; lo mueve la variable «Planta académica» |
| Honorarios | las tres `honorarios_*` | Sigue a la matrícula; lo mueve «Honorarios por hora» |
| Otros | `total_costos` menos los dos anteriores | Fijo |

**Investigación:** la fuente registra aparte una parte de las rentas como investigación (`rentas_investigacion`). Se queda dentro de planta y resta en el margen, pero el documento la identifica en el campo `investigacion`, que es una parte de `planta` y nunca se suma de nuevo. Así la interfaz puede mostrarla separada. Las rentas sin distribuir pueden contener más investigación.

### 2. Reparto entre carreras

- **Peso:** las inscripciones de 2024 por carrera y departamento, ponderadas por créditos. Si un ramo no tiene créditos conocidos, se usa el promedio de su departamento.
- **Origen:** `neural_core.intento_asignatura` (carrera, periodo, NRC) unido a `neural_core.seccion` (departamento). Es agregado: no sale ninguna persona, y se suprimen las celdas con menos de 5 estudiantes.
- **Oficinas de facultad** (decanato y similares, que no dictan ramos): se reparten entre las carreras de esa facultad según su matrícula.
- **Cruce de nombres:** tabla revisable de los 47 departamentos de Banner a las secciones de la fuente de costos. 11 calzan tal cual; casi todos los demás son abreviaturas («DEPTO DE QUIMICA»). Los que no tengan par claro se listan y no se adivinan.

Resultado por carrera: `planta` (con su parte `investigacion`), `honorarios` y `otros`, anuales.

### 3. Costo del escenario

Para la carrera `p` en el año `a`:

```
costo[p,a] = planta[p] × (1 + planta_pct) + otros[p]
           + honorarios[p] × (matrícula[p,a] / matrícula_2024[p]) × (1 + honorarios_pct)
margen[p,a] = ingreso[p,a] − costo[p,a]
```

Se calcula en cada realización del Monte Carlo, así el margen tiene su rango igual que el ingreso.

**Matrícula base:** `matrícula_2024` es la del documento de ingresos, no la de estudiantes con ramos inscritos. En algunas carreras (Derecho es el caso más claro) muchos pagan arancel sin tomar ramos, y el ingreso y el costo por estudiante deben dividirse por el mismo número.

**Carreras sin datos en 2024** (`fuente = sin_datos`): su costo 0 significa «desconocido», no «gratis».

- Usan el costo **completo** por estudiante de su facultad (planta, honorarios y otros) o, si no hay, el de la UCN. Usar solo los honorarios dejaría la planta en 0 y exageraría el margen.
- Los honorarios siguen a la matrícula del escenario. La planta y los otros gastos usan la matrícula de la base en los dos casos, así un cambio de matrícula no los mueve.
- Llevan el mismo aviso que ya existe para los montos.
- Este costo es una estimación que se suma al costo conciliado con la fuente; por eso se informa cuánto pesa en el alcance.

## Qué se verá

- **Tarjeta arriba:** «Margen de docencia {año}», de la base al escenario.
- **«Por facultad y carrera»:** columnas de costo y margen. Se muestran por facultad; por carrera quedan detrás de un aviso, porque el reparto es más débil en grupos chicos.
- **«Separar investigación»:** opción apagada por defecto. Apagada, el margen incluye todo el costo directo. Encendida, muestra el margen sin la investigación identificada y esa parte en una línea aparte. Cambia solo la vista: no altera el escenario ni el cálculo.
- **Variables en Finanzas:** «Planta académica ±20 %» y «Honorarios por hora ±50 %». Solo en vista UCN, sede o facultad, porque un académico atiende a varias carreras.
- **Comparar dónde rinde:** columna «Δ margen».
- **Nota ⓘ:** «Costo directo de 2024 repartido según los ramos que toma cada carrera. No incluye rectoría ni vicerrectorías.»

## Lo que conviene saber antes de construirlo

- **El margen se moverá casi igual que el ingreso.** Los honorarios por hora son cerca de un octavo del costo directo, y el resto queda fijo. Si la matrícula baja, el costo casi no baja. Es un resultado útil, pero no hay que esperar que el costo compense.
- **No es la rentabilidad de una carrera.** Incluye investigación y gestión de los departamentos, porque la fuente deja gran parte de las rentas sin distribuir por función.
- **No sirve para decidir cierres.** Cerrar una carrera no elimina su parte de planta; esa parte pasa a las demás.
- **Cambios grandes:** con +20 % de matrícula puede hacer falta contratar planta. El modelo no lo hace solo; se refleja con la variable.
- **Postgrado, AFD y fondo basal** no entran en el margen de docencia.

## Datos y motor

| Capa | Cambio |
|---|---|
| Redes | `evaluation/quantum_costos.py` (documento y conciliación), tabla `neural_mart.quantum_costos` (migración 044) y la tabla de cruce de departamentos |
| Backend | `quantum/costos.py` puro, sin base de datos; dos tipos de variable contable; costo y margen en `ResultadoFinanzas` |
| Paquete | `costos` es un bloque opcional. El publicador lo **omite salvo que se pida** con una opción explícita |
| Frontend | Tarjeta, columnas, dos variables; si no hay costos, nada de esto aparece |
| Versión | El motor sube de versión. Si D141 aún no se publica, conviene subir una sola vez y publicar un solo paquete |

**Paridad con Pages:** la regla del repositorio pide que todo funcione en local y en Pages. Aquí la excepción es de datos, no de código: el mismo frontend muestra el margen si el paquete trae costos. Se recomendó no publicarlos, porque Pages usa un PIN compartido; la DAI decidió hacerlo (D145).

**Lo que corre el usuario:** la migración y la carga en la base local, porque requieren credenciales.

## Comprobaciones

- **Conciliación:** la suma repartida entre carreras, más lo no repartido, es igual al costo directo de la fuente, con 0 de diferencia.
- **Cobertura:** qué parte de las inscripciones de 2024 encuentra departamento y qué parte del costo queda sin repartir. Si más de un 5 % del costo directo queda sin repartir, se revisa el cruce antes de seguir.
- **Estabilidad:** el reparto con inscripciones de 2023 y de 2025 no debe cambiar el costo de una facultad en más de 10 %. Si cambia más, se informa junto a la cifra.
- **Estabilidad por carrera:** se informa, pero no es compuerta. Indica cuánto se puede confiar en las cifras por carrera.
- **Calce de códigos y nombres:** el informe no pasa si más de 20 % del costo directo queda fuera de las carreras del modelo, si menos de 80 % de las inscripciones encuentra departamento o si más de 1 % tiene un departamento desconocido. Evita aprobar un cruce que en realidad falló.
- **Motor:** sin variables de costo, la matrícula, los egresos y los ingresos son idénticos a hoy. Sin bloque de costos, el resultado es idéntico a la versión anterior.
- **Pages:** el paquete por defecto no contiene la palabra `costos`; una prueba lo comprueba.

## Etapas y tiempo

| Etapa | Contenido | Sesiones |
|---|---|---|
| 1 | Cruce de departamentos, reparto y conciliación, con informe. Aquí se decide si sigue | 1 |
| 2 | Motor, variables y resultado | 1 |
| 3 | Interfaz, verificación en local y en el motor del navegador | 1 |

Son unas 3 sesiones, más la carga de datos que corre el usuario entre la 1 y la 2.

## Auditoría previa al commit (15-12-2026)

| Control | Resultado |
|---|---|
| Documento contra la planilla de origen, por componente | 0 pesos de diferencia |
| Motor contra un recálculo independiente (base, y escenario con matrícula, planta y honorarios) | 0 pesos de diferencia |
| Suma de las dos sedes contra la UCN | 0 pesos de diferencia |
| Motor del navegador con el paquete sin costos | Mismas cifras de matrícula e ingreso; nada de costos en pantalla |
| Compilación de Pages | Termina y pasa la revisión de palabras prohibidas |

**Límite encontrado: el nivel del margen queda alto.** El ingreso es el arancel facturado (`reportes_deudas`). La planilla de ingresos y costos de 2024 registra entre 11 % y 13 % menos arancel en toda la UCN, según se sume o no el arancel sin crédito. La brecha es mayor en Derecho, donde muchos pagan sin tomar ramos. La pantalla lo dice en «Datos y avisos». La diferencia entre escenarios es más confiable que el monto.

**La investigación identificada es un mínimo.** La fuente deja gran parte de las rentas sin distribuir, y esa parte cambia de un año a otro.

**No hace falta un endpoint nuevo.** En local, el margen viaja en la respuesta de `ejecutar`. En Pages calcula el navegador con el paquete que ya entrega `/simulador/quantum/paquete`, que lleva costos solo si se publica con `--con-costos`. Para limitar quién los ve más adelante, haría falta una ruta y una habilidad propias en `wh-api`.

## Preguntas para la DAI

1. ¿Las `rentas_sin_distribuir` son de académicos que también hacen docencia? Hoy se tratan como planta.
2. ¿Por qué cambian tanto entre 2023 y 2025 las rentas por función y los gastos de funcionamiento?
3. ¿La planilla «Análisis de Ingresos y Costos» 2026 se cargará, y cuándo?
4. ¿Qué arancel debe usar el margen: el facturado o el que registra la planilla de ingresos y costos?
