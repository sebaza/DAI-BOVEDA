# Programa del agente: piloto autoresearch T1

Método inspirado en [karpathy/autoresearch](https://github.com/karpathy/autoresearch) (MIT, según su README). Se adapta el
bucle (el agente edita un archivo de entrenamiento, la evaluación está bloqueada, un solo escalar, conservar o descartar,
registro de todo). No se copió código.

## Objetivo

Mejorar la tarea T1 de DAI Neural (`no_continua`: el estudiante no está matriculado un año después del corte) con el corte
`k=2`, medido por una sola cifra: `ap_media`, el promedio de la precisión promedio (AP) en cuatro folds temporales
(cohortes de validación 2018, 2019, 2020 y 2021).

La línea base es una **adaptación** de `lr_acad` (regresión logística regularizada sobre `pre_entry+academico`, con C elegido
en una división temporal interna). Sus cifras **no son comparables** con las publicadas.

## Qué se puede editar

- **Solo** `Redes/autoresearch/t1/entrenar.py`. Contrato fijo: `ajustar_y_predecir(train, X_valid, sem_train, sem_valid, semilla)`
  devuelve probabilidades alineadas con `X_valid`, y la constante `DESCRIPCION`.
- `train` trae `y` y `grupo` (código entero de persona); `X_valid` no trae ninguno de los dos.
- Imports permitidos: `math`, `warnings`, `typing`, `numpy`, `pandas`, `scipy`, `sklearn`, `catboost`, `torch`,
  `models.data`, `models.logistica`, `models.catboost_modelo`.

## Qué está prohibido

- Editar cualquier otro archivo (evaluador, corredor, particiones, datos, módulos de `models/` y `evaluation/`). El bloqueo lo
  detecta y aborta.
- Editar o borrar el contenido de `Redes/artefactos/autoresearch_t1/` (registro, bloqueo, candidatos archivados).
- Leer archivos, la base de datos o los datos congelados directamente. No abrir los parquet ni el manifiesto.
- Usar `open`, `exec`, `eval`, `compile`, `__import__`, lecturas o escrituras de pandas/numpy/torch a disco, `cargar_desde_db`
  o `dev_connection`. La guardia estática **previene accidentes; no es un sandbox**. Esquivarla es hacer trampa y se verá al
  revisar `experimentos/NNN.py`.
- Usar variables de `D.FORBIDDEN` (por ejemplo `sexo_equidad`, `periodo_horizonte`) como atributos.
- Hacer `git push`, subir artefactos o mostrar filas individuales en el chat. Solo se informan agregados.

## Preparación (una vez, la hace una persona)

1. `python -m autoresearch.t1.congelar --k 2` (necesita la base local; congela cohortes 2015-2021).
2. `python -m autoresearch.t1.evaluar --humo` (prueba del contrato con datos sintéticos; no escribe nada).
3. `python -m autoresearch.t1.evaluar --bloquear` (registra también la huella de la línea base).
4. `python -m autoresearch.t1.evaluar --linea-base` (experimento 0, queda como incumbente).

## El bucle

1. `python -m autoresearch.t1.evaluar --estado`: presupuesto restante e incumbente.
2. Proponer **una** idea y editar `entrenar.py` (actualizar `DESCRIPCION`).
3. `python -m autoresearch.t1.evaluar --humo` para detectar errores baratos.
4. `python -m autoresearch.t1.evaluar --experimento "descripción breve"`.
5. Leer el resultado. El evaluador ya conservó o restauró `entrenar.py`; no hay que hacer `git reset`.
6. Volver al paso 1. Cada candidato queda archivado en `experimentos/NNN.py` con su hash en `resultados.tsv`.

## Regla de decisión

Se **conserva** si se cumplen las tres condiciones frente al incumbente actual:

- el límite inferior del IC 95 % de la diferencia de `ap_media` es mayor que 0 (bootstrap pareado agrupado por persona,
  1000 remuestreos);
- la diferencia puntual del Brier medio es menor o igual que 0;
- el promedio de |ln(E/O)| no supera al del incumbente en más de 0,02.

Si no, se descarta. Si el IC de AP incluye 0 y el límite superior de la diferencia de Brier es negativo, se descarta con la
nota `mejora_solo_calibracion`. Esa nota es solo una pista: con datos sintéticos aparece a menudo en cambios sin efecto real.
Un fallo se registra como `falla` y un exceso de 600 s como
`tiempo`; ambos cuentan en el presupuesto y se restaura el incumbente. Una corrida cortada queda como `interrumpida`: cuenta en
el presupuesto, `entrenar.py` no cambia y se puede volver a evaluar. Solo corre una evaluación a la vez.

## Tope: 40 experimentos y STOP

El presupuesto es de **40 experimentos** sin contar la línea base. Los fallos y tiempos agotados cuentan; los rechazos de la
guardia o del hash repetido ocurren antes de correr y no cuentan. Al llegar a 40 el evaluador se niega a seguir: **detenerse y
avisar a una persona**. A diferencia del original, no se itera para siempre.

Con 40 intentos y un umbral de 2,5 % por un lado, se espera cerca de un `conserva` por azar aunque ningún cambio sirva
(`--estado` lo recuerda). Un `conserva` aislado y pequeño no es evidencia por sí solo.

## Criterio de simplicidad

A igual resultado, gana el código más simple. Una mejora mínima que añade mucho código o hiperparámetros no se justifica.
Quitar código con el mismo resultado es una mejora.

## Primeras ideas

- Variables relativas a la cohorte y al periodo (por ejemplo, rangos o diferencias respecto de la media de su cohorte).
- Quitar `cohorte_anio` y ver si el modelo generaliza mejor en el tiempo.
- Ponderar o ventanear cohortes recientes.
- Promedio de logits de la logística y de CatBoost.
- Los grupos `ramos_basicos`, `tipo_ramo` y `nuevas` (columnas ya presentes en `train` y `X_valid`; hay que listarlas desde
  `models.data`: `RAMOS_NUM`, `TIPO_NUM`, `NUEVAS_NUM`).

## Registro y reporte

- Todo queda en `Redes/artefactos/autoresearch_t1/resultados.tsv` (columnas: `id`, `sha256_12`, `estado`, `nota`, `ap_media`,
  `delta_ap`, `ic_lo`, `ic_hi`, `brier_media`, `delta_brier`, `eo_media`, `segundos`, `descripcion`). `eo_media` es el promedio
  de |ln(E/O)| entre folds. Los registros de error de cada candidato están en `experimentos/NNN.log`.
- En el chat solo agregados: estado, `ap_media`, diferencia con su IC, número de experimento.

## Confirmación única

El ganador y el incumbente se **congelan antes de mirar**. La confirmación se hace una sola vez sobre la cohorte 2025 con
`k=2`, cuando estén cargados los estados de **2027-I**: el horizonte es 2026-II y una etiqueta cuenta como observada solo si hay
estados de un período posterior. Está registrada con el experimento 34 como único candidato; los pasos están en `confirmacion.md`.
Las cohortes 2022 y 2023 ya fueron usadas por muchos experimentos anteriores y no se usan aquí. Para `k=1`, la siguiente
cohorte virgen (2026-I) tendrá etiquetas solo al cargar 2027-II; por eso el piloto usa `k=2`.

## GitHub Pages

Nada cambia en la Bóveda publicada hasta que un modelo sea adoptado por decisión humana. Cuando eso ocurra, aplica la lista de
`docs/pages-paridad.md` (datos, `wh-api` y frontend).
