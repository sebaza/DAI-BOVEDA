# DAI Quantum: variable de titulación y salidas por tipo (propuesta D141)

**Estado:** Implementada (11-12-2026), motor 1.7.0. Verificada con datos reales en modo backend y con el motor del navegador, con cifras idénticas: Retención +3 «solo eliminación» da matrícula 2036 de 13.671,9 (13.847,2 con «ambas»); Titulación −5 da −684,9 titulados (−5,2 %). Titulación +5 rinde poco porque 44 carreras llegan al tope de 100 %. Se agregó la tarjeta «Titulados acumulados» arriba mientras la variable está activa. El usuario eligió que la eliminación académica vaya como opción dentro de Retención y Salida posterior.

Se agregan dos cosas al simulador de escenarios:

- **A. Titulación:** una variable nueva que mueve la proporción de egresados que se titula.
- **B. Salidas por tipo:** Retención de primer año y Salida posterior pueden actuar sobre ambas salidas (como hoy), solo sobre la eliminación académica o solo sobre el abandono.

El motor ya tiene los dos datos. Lo nuevo es poder moverlos.

## Resumen de la decisión propuesta

| Tema | Propuesta |
|---|---|
| A. Variable | «Titulación», en puntos (pp) de la proporción de egresados que se titula; rango ±20 puntos, con el resultado limitado a 0–100 % |
| A. Qué mueve | Solo los titulados (serie, cohortes y cifra «Titulados acumulados»). No cambia matrícula, egresos ni ingresos |
| A. Referencias | No tiene. La historia por año (D139) no guarda la titulación |
| B. Opción | Campo `afecta` en Retención y Salida posterior: `ambas` (por defecto), `eliminacion` o `abandono` |
| B. Referencias | Solo con `ambas`. La historia por año guarda las dos salidas juntas |
| Versión | `VERSION_MOTOR` 1.6.0 → 1.7.0. Hay que volver a publicar el paquete y reconstruir Pages |
| Escenarios guardados | Siguen iguales. `afecta` no se guarda cuando vale `ambas`, igual que `referencia` en D139, así la huella no cambia |

## A. Titulación

### Lo que ya existe

- Redes calcula por carrera `proporcion_enlazada`: los egresos enlazados a un título sobre todos los egresos. También calcula `rezago_sem`, la demora en semestres entre egreso y título (`Redes/evaluation/quantum_tasas.py`, `titulacion()`).
- El motor convierte los egresos del semestre `s` en `rezago[l] × prop_titulo` títulos en `s + l` (`motor.py`, `_titulados`).

### La variable

- **Forma:** `tipo = "titulacion"`, unidad `pp`, con `valor` entre −20 y +20.
- **Aplicación:** la proporción ajustada es `clip(prop_titulo + valor/100, 0, 1)`. Rige para los egresos ocurridos en los años en que la variable está activa, con su aplicación (desde el primer año, desde un año o gradual). Un título se proyecta según el año del egreso, no según el año del título.
- **Implementación:** un multiplicador nuevo por (año, carrera) sobre `prop_titulo` dentro de `_titulados`. No toca `alfa` ni los cinco eventos. Por eso la matrícula, los egresos y los ingresos no cambian, y la radiografía tampoco.
- **Alcance:** usa el alcance por carrera, facultad, sede o UCN, y la memoria por carrera de D140.
- **Descriptor:** la base es la proporción de egresados titulados del alcance, ponderada por egresos, sin franja observada. Un texto de una línea lo explica: «De cada 100 egresados, {x} se titulan.»
- **Avisos:**
  - Si `titulados` no es medible en el alcance, la variable queda deshabilitada con su motivo. Hoy los titulados ya se informan como «no medible» en ese caso.
  - Si el resultado se limita a 0 o 100 %, se usa el aviso existente «Se aplicó el máximo posible».
- **Comparar dónde rinde:** se agrega la columna «Titulados», `delta_titulados` en `FilaBarrido`, que solo se llena con esta variable. Sin ella, la tabla mostraría ceros.

### Límites que conviene decir en la interfaz

- Quien egresó antes del corte no se cuenta como titulado, así que los primeros años proyectados quedan bajos. Pasa también en la base y no cambia la diferencia.
- La proporción es acumulada sobre toda la historia de la carrera; no hay serie por año.

## B. Salidas por tipo en Retención y Salida posterior

### Lo que ya existe

- `alfa` guarda la eliminación académica (columna 2) y el abandono, «dejó la UCN» (columna 3), por separado.
- La parte que es eliminación es una proporción fija por carrera, acercada a la de su facultad, calculada con datos hasta octubre de 2024 (`CAUSA_HASTA`).
- Hoy las dos variables multiplican las dos columnas con el mismo factor (`_EVENTOS_SALIDA = (2, 3)`).

### La opción

- **Campo:** `Palanca.afecta` toma `ambas`, `eliminacion` o `abandono`. Solo vale en `retencion_primer_anio` y `salida_posterior`; en las demás variables se rechaza.
- **Eventos que mueve:** `ambas` → (2, 3); `eliminacion` → (2,); `abandono` → (3,).
  - `_curva`, `_resolver_f`, `_aplicar_factor` y `_tope_factor` reciben los eventos en vez de deducirlos del tipo.
  - La meta de Retención sigue en puntos de retención. Para alcanzarla se resuelve el factor solo sobre la salida elegida.
- **Saturación:** si la salida elegida no alcanza para la meta, se aplica el máximo posible con el aviso `saturada` que ya existe. Por ejemplo, la eliminación puede no bastar para +5 puntos de retención.
- **Referencias:** con `eliminacion` o `abandono`, la referencia histórica y la franja observada se deshabilitan. La validación rechaza `referencia` si `afecta ≠ ambas`.
- **Descriptor:** la base gana `parte_eliminacion`, la proporción de las salidas que es eliminación académica en el alcance, ponderada por la matrícula en riesgo. La interfaz la muestra en una línea: «Eliminación académica: {x} % de las salidas.»
- **Interfaz:**
  - Un selector compacto «Afecta a» bajo el valor de la variable, con las opciones «Ambas», «Solo eliminación académica» y «Solo abandono». «Ambas» va por defecto.
  - La ficha muestra el tipo si no es «Ambas»: «Retención +3 puntos (eliminación) · …».
  - Las dos variables guardan su `afecta` en la memoria por carrera de D140.
- **Comparar dónde rinde:** la plantilla de la variable acepta `afecta`.

## Versión, paquete y Pages

- **Versión del motor:** `VERSION_MOTOR` pasa a 1.7.0, porque cambian `palancas.py`, `motor.py` y los descriptores.
- **Paquete:** no gana datos nuevos (`prop_titulo` y la separación ya viajan en él), pero sube de versión. Hay que volver a publicarlo.
- **Despliegue, en el orden de `docs/pages-paridad.md`:**
  1. Publicar el paquete con `publicar_warehouse_simulador.py`.
  2. Fusionar a `main`: `pages.yml` reconstruye el frontend con el motor nuevo.

  Entre los dos pasos, Pages muestra el aviso de versión. Conviene hacerlos seguidos.
- **`wh-api`:** sin cambios.
- **Redes:** sin cambios. La historia por año no gana medidas.

## Pruebas

- **Backend:**
  - **Titulación:** +10 puntos sube los titulados y deja iguales la matrícula, los egresos y los ingresos. El tope en 100 % produce el aviso. El año de aplicación rige sobre el año de egreso. Un alcance sin titulados medibles se rechaza.
  - **`afecta`:**
    - Con `eliminacion`, solo cambia la columna 2 y con `abandono`, solo la 3.
    - `ambas` da el mismo resultado que hoy, con huella idéntica.
    - La meta de retención se alcanza o satura con aviso.
    - `referencia` junto con `afecta ≠ ambas` se rechaza.
  - **Paquete y barrido:**
    - El paquete hace el viaje por JSON con resultados idénticos.
    - El barrido acepta `titulacion` y `afecta`, y llena `delta_titulados`.
- **Frontend (lib):** orden y unidad de la variable nueva; texto de la ficha con «Afecta a»; referencia deshabilitada si no es «Ambas»; viaje de ida y vuelta de `afecta` en escenarios y en la memoria por carrera.
- **Navegador:** la misma cifra en modo backend y en el motor del navegador (Pyodide) para un escenario con las dos opciones.

## Orden sugerido

1. B (salidas por tipo), que reutiliza la maquinaria de tasas existente.
2. A (titulación), que agrega el multiplicador nuevo y la columna del barrido.
3. Un solo cambio de versión (1.7.0) al final, con una publicación del paquete.
