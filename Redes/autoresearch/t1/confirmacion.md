# Confirmación única del piloto T1 (cohorte 2025, `k=2`)

Decide si el experimento 34 reemplaza a la línea base del piloto en T1 `k=2`. Se hace **una sola vez**, con estudiantes que
ningún experimento vio. La sección «Confirmación única» de `programa.md` se corrigió al terminar la ronda, así que ese archivo ya
no coincide con el bloqueo local de los 40 experimentos. La versión que usó la ronda está en el commit 81e9718.

## Cuándo

**Al cargar los estados de 2027-I.** El snapshot marca una etiqueta como observada solo si su horizonte (202620) es anterior al
último período con estados (`pipelines/snapshots/rules.py`, `estado_muestra`). Antes de eso, `--congelar` responde «todavía no».

## Qué quedó fijado antes de ver los datos

El detalle y los hashes están en `confirmacion/PLAN.json`.

| Decisión | Valor |
|---|---|
| Candidato | Experimento 34, copiado en `confirmacion/candidato.py` |
| Comparación | Línea base del piloto (experimento 0), en `confirmacion/linea_base.py` |
| Población | Cohorte 2025, `k=2`, horizonte 202620. Los admitidos en 2025-II cierran un año después y quedan fuera |
| Entrenamiento | Cohortes 2015 a 2024 con etiqueta conocida al primer corte de la prueba, sin personas de la prueba |
| Se confirma si | IC 95 % de ΔAP sobre 0 (bootstrap por persona, 2.000 remuestreos), ΔBrier ≤ 0 y \|ln(E/O)\| no peor que la línea base en más de 0,02 |

La ROC-AUC y la captación en el 10 % y el 20 % de mayor riesgo se informan, pero no deciden.

## Pasos

El plan debe estar en git **antes** de congelar.

1. Cargar 2027-I y reconstruir los datos de T1: `python -m pipelines.snapshots.t1`,
   `python -m pipelines.snapshots.ramos_basicos` y `python -m pipelines.snapshots.tipo_ramo`.
2. Ubicarse en el commit donde se registró el plan. Si el código cambió desde entonces, los comandos se niegan a seguir: use una
   copia de trabajo aparte (`git worktree add ../confirmacion-t1 <commit>`) y **no vuelva a registrar**.
3. `python -m autoresearch.t1.confirmar --ensayo`: prueba completa con datos sintéticos; no escribe nada.
4. `python -m autoresearch.t1.confirmar --congelar`: necesita la base local. Muestra cuántos estudiantes hay en la prueba, nunca
   cuántos desertaron.
5. `python -m autoresearch.t1.confirmar --ejecutar`: escribe `confirmacion/RESULTADO.json` y muestra el veredicto. Si un modelo
   falla no se calcula nada y se puede reintentar. Con un resultado escrito ya no se repite.

`python -m autoresearch.t1.confirmar --estado` indica en qué paso está.

## Cómo leer el resultado

- **Confirmado:** el candidato puede proponerse como modelo de T1 `k=2`. Adoptarlo es una decisión humana y activa
  `docs/pages-paridad.md` (publicar datos, desplegar `wh-api` y subir el frontend).
- **No confirmado:** se conserva el modelo actual. No se prueba otro experimento de la ronda con esta cohorte.

La línea base es una adaptación de `lr_acad`, no el modelo publicado. Antes de adoptar hay que comparar también con el oficial.

Aplicada a cada cohorte de validación por separado, la regla se cumple en 3 de 4 (falla en 2020). Esa cuenta es optimista, porque
el candidato se eligió con esas mismas cohortes.

## Límites

- La unicidad se apoya en `RESULTADO.json` y en el historial de git. Borrar el archivo permitiría repetir, pero quedaría a la vista.
- El hash cubre el código, no la base: una corrección posterior de los datos históricos cambia el entrenamiento.
- Si las versiones de las bibliotecas cambian, se avisa y queda registrado; no se detiene.
