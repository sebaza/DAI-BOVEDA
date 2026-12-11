# DAI Quantum: variables por carrera, facultad o unidad, y comparación de dónde rinde un cambio (propuesta D140)

**Estado:** Implementada (11-12-2026), con un cambio de forma en A respecto de la propuesta.

- **A.** La selección múltiple vive en el selector de alcance de arriba: «Carrera» o «Facultad», como lista desplegable con casillas. Las variables se aplican a cada carrera elegida. Se quitó el selector de destino por variable.
  - Al cambiar el alcance, los cambios quedan guardados en la vista anterior como ajustes con destino propio.
  - Al volver a esa vista, reaparecen en los deslizadores. Así cada carrera conserva sus cambios.
  - Los ajustes fuera de la vista se conservan y se marcan «fuera de la vista».
  - Las fichas se agrupan por destino.
- **Escenarios.** «Guardar como nuevo» guarda los cambios como otro escenario, para variar sin pisar el anterior. El nombre se sugiere a partir de las variables activas.
- **B.** El barrido «Comparar dónde rinde» corre con `nucleo.barrido` y `POST /simulador/quantum/barrido`.
- **Verificación.** Se probó con datos reales en modo backend y con el motor del navegador, con los mismos resultados. En el navegador, 14 facultades tardan unos 5 s, en lotes de 4 con avance.
- **Motor.** Sigue en 1.6.0: para Pages basta reconstruir el frontend.

Hoy cada variable aparece una vez y se aplica a todo el alcance de la vista. El motor ya admite más:

- cada variable lleva su propio alcance: UCN, sedes, facultades o carreras (`palancas._indices`);
- la misma variable puede repetirse, hasta 50 en total (`MAX_PALANCAS`);
- dos variables de tasa sobre la misma carrera multiplican sus factores, y las financieras se suman.

Esta propuesta lleva eso a la interfaz y agrega una comparación automática.

## Resumen de la decisión propuesta

| Tema | Propuesta |
|---|---|
| A. Ajustes | Cada variable puede tener uno o varios **ajustes**: un valor (o una referencia histórica) y un destino. El destino puede ser «Todo el alcance», unas facultades o unidades, o unas carreras |
| «Unidades» | Son las facultades del catálogo: ahí ya están las escuelas e institutos («Escuela de Ingeniería», «Instituto de Ciencias Religiosas»). El motor no tiene otra capa |
| Bloqueo vacantes y matrícula nueva | Pasa a ser **por carrera**: se pueden usar las dos si sus destinos no comparten carreras (y años) |
| B. Comparar dónde rinde | Se elige una variable, un valor y cómo agrupar (por facultad o unidad, o por carrera, dentro del alcance de la vista). El simulador corre un escenario por grupo y ordena los resultados |
| Motor | Sin cambio de cálculo. B agrega una función de barrido en el núcleo (`nucleo.barrido`), que funciona igual en el backend y en el navegador |
| Versión | `VERSION_MOTOR` no cambia en A. B agrega una ruta y un mensaje del worker; si el núcleo cambia, la versión sube a 1.7.0 |

## A. Ajustes por variable

- **Fila de la variable:**
  - Sigue mostrando el ajuste principal, con destino «Todo el alcance», como hoy.
  - Un botón «Agregar ajuste para otras carreras» suma un ajuste con su propio destino.
  - El destino se elige en un selector con dos pestañas: facultades y unidades (lista con casillas), y carreras (buscador agrupado por facultad).
- **Datos de cada ajuste:**
  - Tiene su valor, unidad, aplicación (años) y referencia histórica.
  - La tasa base y la franja observada son las de **su destino**: se piden a `base(alcance)` del ajuste, con caché por alcance.
  - Los tramos de vacantes también son los de su destino.
- **Superposición:** si dos ajustes de tasa de la misma variable caen sobre una misma carrera, un aviso lo dice: «Los factores se multiplican».
- **Escenario enviado:** un elemento de `palancas` por ajuste, con su alcance. Los escenarios guardados con alcances distintos de la vista ya no se marcan como «no exactos»: se cargan como ajustes.
- **Resumen de variables activas:** el panel lista «Retención +5 puntos · Facultad de Medicina».

## B. Comparar dónde rinde un cambio

- **Panel nuevo, «Comparar dónde rinde»:**
  - Variable, valor (o referencia histórica) y agrupación: por facultad o unidad, o por carrera.
  - Los grupos son los del alcance de la vista.
- **Cálculo:**
  - Por cada grupo se corre la base con el ajuste aplicado solo a ese grupo, **sobre la base y sin otras variables**. Así la comparación no depende del escenario que se esté editando.
  - Usa los mismos números aleatorios que la base, y con eso la diferencia es estable con pocas realizaciones.
  - Se usan 100 realizaciones en vez de 500 (por confirmar con la medición).
- **Resultado:** una tabla ordenable con estas columnas por grupo:
  - ingresos base del grupo;
  - Δ matrícula del último año;
  - Δ egresos acumulados;
  - Δ ingreso por arancel del último año;
  - las mismas tres por cada 100 ingresos base del grupo. Así una facultad grande no gana solo por tamaño.
- **Paso a A:** cada fila tiene «Agregar al escenario», que crea ese ajuste en el escenario en edición.
- **Grupos que no aplican:** un grupo sin tramo de vacantes, o sin historia para la referencia, aparece en la tabla con su motivo y sin cifras.
- **Costo:**
  - Por facultad son unos 25 grupos, y por carrera hasta 61.
  - En el navegador, una corrida de 200 realizaciones tomó 0,7 s en la prueba de D137. Se mide antes de fijar las realizaciones.
  - La interfaz muestra el avance y permite cancelar.
  - En el backend, el barrido corre en una sola llamada.

## Pruebas (TDD)

- **Frontend (A):**
  - Los ajustes se convierten de ida y vuelta en `palancas` con su alcance.
  - Se cargan escenarios con alcances mixtos.
  - Bloqueo por carrera: se bloquea si hay intersección de carreras y años, y no se bloquea sin intersección.
  - Aviso de superposición.
- **Núcleo (B):**
  - `barrido` da, para cada grupo, la misma diferencia que una corrida completa con el ajuste en ese grupo (con las mismas realizaciones y semilla).
  - Los grupos sin tramo vuelven con su motivo.
  - El orden de los grupos es estable.
- **Paridad:** el barrido da el mismo resultado en el backend y en el paquete JSON.

## Paridad con Pages (`docs/pages-paridad.md`)

1. A es solo interfaz: funciona en Pages en cuanto se reconstruye.
2. B corre en el núcleo, así que el worker de Pyodide recibe un mensaje nuevo. Si cambia `VERSION_MOTOR`, hay que volver a publicar el paquete y reconstruir Pages juntos.
3. `wh-api` no cambia.

## Orden de trabajo

1. A, que deja lista la idea de ajuste con destino.
2. B, que reutiliza el ajuste para «Agregar al escenario».
