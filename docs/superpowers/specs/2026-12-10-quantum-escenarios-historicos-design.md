# DAI Quantum: escenarios anclados en lo que ya pasó en cada carrera (propuesta D139)

**Estado:** Implementada en backend e interfaz (D139, motor 1.6.0), revisada con datos reales en local (10-12-2026). Las dos preguntas están resueltas. Las referencias de A se aplican a retención de primer año y salida posterior. El egreso oportuno solo tiene franja (B). La salida posterior se estandariza por semestre y solo usa años con todos los semestres observados (sin eso, 2016–2019 aparecían hasta +96 %). El motor del navegador (Pyodide, como en Pages) da los mismos resultados que el backend. Falta publicar el paquete y reconstruir Pages.

Hoy, las variables de efecto de Quantum (retención de primer año, salida posterior, egreso oportuno) se mueven a mano: «+5 puntos» no dice si ese cambio es habitual, raro o nunca visto en la UCN. Esta propuesta suma dos cosas:

- **A. Escenarios históricos:** cada carrera repite su mejor año observado, su peor año o el promedio de sus últimos años.
- **B. Rango observado:** cada variable muestra la tasa base del alcance («81 % → 86 %») y la franja que la UCN realmente recorrió, y avisa cuando el escenario se sale de ella.

## Resumen de la decisión propuesta

| Tema | Propuesta |
|---|---|
| Datos nuevos | Un agregado anual por carrera y año de ingreso: `n` ingresos, retención a 2 semestres, egreso oportuno y salida posterior. Lo calcula Redes desde `neural_mart.snapshot_t3`, con la misma ventana y las mismas clases de desenlace que las tasas del motor |
| Cómo se usan | Como **desviación en puntos** frente a la tasa agrupada de la misma carrera, medida con la misma fórmula. El motor aplica esa desviación sobre su propia base, así que no depende de que la tasa anual cruda coincida con la del motor (que está suavizada hacia la facultad) |
| A en el motor | Un modo nuevo de variable, `referencia: "mejor" \| "peor" \| "reciente"`. El núcleo lo resuelve por carrera a un valor en puntos y lo aplica con el mismo método que hoy (`_resolver_f`). Así, cada carrera recibe su propio valor |
| B en el descriptor | `PalancaDescriptor` suma `base` (la tasa del alcance, ponderada por ingresos base) e `historico` (mínimo, máximo y años de la franja del alcance, en puntos) |
| Versión | `VERSION_MOTOR` 1.6.0. Hay que volver a publicar el paquete y reconstruir Pages |

## Datos: qué historia existe (hallazgos del 10-12-2026)

- Las tasas del motor no salen de SQL. Las calcula Python en Redes (`Redes/evaluation/quantum_tasas.py`), desde `neural_mart.snapshot_t3`, con la ventana 202120–202610 agrupada y suavizada hacia la facultad (m = 30). Se guardan en `neural_mart.quantum_tasas`.
- El mart tiene cohortes desde 2015 (`PRIMER_PERIODO = "201510"`).
- El backtest ya reconstruye tasas en tres orígenes (202010, 202110, 202210). Son ventanas móviles de 5 años, no tasas anuales, así que no sirven como historia año a año.
- `Paquete.serie` tiene conteos anuales por carrera (matrícula, ingresos, egresos, salidas), pero no tasas por cohorte.

### Qué se puede medir y desde cuándo

| Variable | Medida anual (por año de ingreso) | Cohortes con dato completo |
|---|---|---|
| Retención de primer año | 1 − salida acumulada (eliminación + deja la UCN) en `j = 1, 2`, la misma curva que resuelve la variable (`_curva`) | 2015–2025 |
| Salida posterior | Riesgo medio de salida en `j ≥ 3`, por año calendario | 2016–2025 |
| Egreso oportuno | Egreso acumulado hasta duración + 2 semestres | Solo cohortes maduras, por ejemplo 2015–2019 en una carrera de 10 semestres |
| Matrícula nueva | Variación anual de ingresos (ya está en `Paquete.serie`) | 2016–2026 |
| Arancel, gratuidad, becas | Fuera de esta propuesta: son variables contables con otra fuente (`quantum_finanzas`, 2017–2024) | — |

## Método propuesto

1. **Agregado anual en Redes.** Por carrera y año: `n` ingresos y las tres medidas de la tabla, calculadas con las clases de `clasificar` y sin el periodo 202610 en el egreso (D133). El reparto entre eliminación y deja la UCN no importa aquí: la retención usa la salida total.
2. **Desviación, no nivel.** Para cada carrera, la desviación de un año es `medida_año − medida_agrupada`, y las dos se calculan con la misma fórmula sobre los mismos datos crudos. El motor suma esa desviación a su tasa base. Así un año malo de una carrera chica se lee como «4 puntos bajo lo habitual», y no como una tasa absoluta que choca con la base suavizada.
3. **Carreras chicas.** Un año con menos de 30 ingresos no entra en la franja de la carrera (el mismo `MIN_RIESGO` del motor). Una carrera con menos de 3 años válidos usa las desviaciones de su facultad. Esto también evita publicar celdas de pocas personas.
4. **A: referencias.**
   - `mejor`: el año de mayor retención (o de menor salida, o de mayor egreso).
   - `peor`: el contrario.
   - `reciente`: el promedio de los últimos 3 años válidos.

   Cada carrera del alcance recibe su propia desviación. Las demás reglas de la variable (alcance, aplicación desde el primer año) no cambian.
5. **B: franja del alcance.**
   - Desviación anual del alcance: el promedio de las desviaciones de sus carreras en ese año, ponderado por ingresos.
   - Franja mostrada: el mínimo y el máximo de esas desviaciones.
   - Tasa base mostrada: la de la curva del motor sin cambios (`f = 1`), ponderada por ingresos base.

   Todo se calcula en `nucleo.base()` con los `Insumos` del paquete, así que funciona igual en Pyodide.
6. **Aviso.** Un valor manual fuera de la franja agrega `fuera_de_lo_observado:<tipo>`: «La UCN no ha visto un cambio así entre {desde} y {hasta}». No bloquea el escenario.

## Cómo se vería

- **Fila de la variable:** «Retención de primer año ⓘ · +5 puntos (UCN: 81 % → 86 %)».
- **Deslizador:** una franja sombreada con lo observado, por ejemplo de −4 a +3 puntos.
- **Selector de referencia:** junto al campo, con las opciones «Manual», «Mejor año de cada carrera», «Peor año de cada carrera» y «Promedio últimos 3 años». Con una referencia elegida, el campo numérico se desactiva y muestra el promedio resultante en el alcance.

## Límites que quedan declarados

- **Pandemia:** las cohortes 2020 y 2021 están afectadas. Por eso no entran en las referencias de A (pregunta 1), aunque sí aparecen marcadas en la franja de B.
- **Egreso oportuno:** tiene pocos años maduros. Además, las tasas de egreso cambiaron después de 2022 (D133), así que su franja es la menos firme.
- **Sin correlación entre variables:** «mejor año» se elige por variable, de modo que la retención y el egreso pueden venir de años distintos. Es una cota optimista o pesimista, no un año que haya ocurrido.
- **El rango de Monte Carlo** sigue midiendo solo la incertidumbre de las tasas, no la de la referencia.

## Pruebas (TDD)

- **Redes:** el agregado anual coincide con un cálculo a mano en una cohorte pequeña. Un año con `n < 30` queda fuera. Las claves de persona quedan bloqueadas (`CLAVES_DE_PERSONA`).
- **Núcleo:**
  - `referencia: "mejor"` da un valor distinto por carrera.
  - Una carrera sin historia usa la de su facultad.
  - La paridad entre la base de datos y el paquete JSON es idéntica en los 78 alcances.
- **Descriptor:** `base` y `historico` cuadran con la curva del motor. El aviso fuera de franja aparece solo fuera de ella.
- **Frontend:** la lectura «81 % → 86 %», la franja del deslizador y el selector de referencia.

## Paridad con Pages (`docs/pages-paridad.md`)

1. Redes: exportar el agregado anual a `neural_mart.quantum_tasas` (documento nuevo, solo agregados).
2. Backend: `Insumos`, `serializacion` y el paquete lo incluyen. Motor 1.6.0.
3. Publicar el paquete en el Warehouse; `wh-api` no cambia porque la ruta es la misma.
4. Reconstruir Pages a continuación, porque un paquete y un motor de versiones distintas se rechazan.

## Preguntas para revisar

1. **Años de pandemia (resuelta el 10-12-2026):** las cohortes 2020 y 2021 se excluyen de «mejor año», «peor año» y «promedio últimos 3 años». Siguen en la franja del deslizador, con otra marca. Lo decidió el usuario.
2. **Egreso oportuno (resuelta el 10-12-2026):** queda fuera de las referencias de A. Solo muestra su franja en B, marcada como poco firme, porque tiene pocas cohortes maduras y las tasas de egreso cambiaron después de 2022. Se revisa cuando haya cohortes maduras posteriores a 2022. Lo decidió el usuario.
