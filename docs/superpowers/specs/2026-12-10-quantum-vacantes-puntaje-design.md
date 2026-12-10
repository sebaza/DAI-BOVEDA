# DAI Quantum: los estudiantes que entran por vacantes extra siguen su propia trayectoria (propuesta D138)

**Estado:** Implementada (D138, motor 1.5.0; aceptada la mezcla en la cohorte por el usuario, 10-12-2026; el estrato aparte queda descartado). La pregunta 2 (mostrar las cifras de los adicionales de D131) sigue abierta.

Hoy, la variable «vacantes» de Quantum solo cambia **cuántos** entran (`delta − vacantes_sin_llenar`, `palancas.py`). Los adicionales siguen las tasas promedio de la carrera. Pero son postulantes de la lista de espera con menor puntaje, y D131 ya predice su trayectoria propia con el modelo T3. Esta propuesta usa esa trayectoria en Quantum, de modo que abrir vacantes cambie también la retención y el egreso de la cohorte.

## Resumen de la decisión propuesta

| Tema | Propuesta |
|---|---|
| Qué cambia | Al usar «vacantes», la cohorte de cada año con adicionales mezcla dos trayectorias: los ingresos base con las tasas de la carrera y los adicionales con la curva de D131 |
| Cómo | Multiplicadores de tasa por (semestre, carrera, `j`) sobre la cohorte que tiene adicionales, el mismo mecanismo que ya usan las variables de retención. El motor no cambia de estructura |
| Costo de cálculo | Ninguno apreciable: son los mismos arreglos `mult` |
| Versión | `VERSION_MOTOR` 1.5.0: hay que volver a publicar el paquete y reconstruir Pages |

## Por qué importa (datos reales, versión q202612031430)

Supervivencia tras 2 semestres de los adicionales del tramo +5, D131 frente a Quantum, en 42 carreras con al menos 1 adicional efectivo:

| Medida | Valor |
|---|---|
| Mediana de la diferencia (D131 − Quantum) | −1,2 pp |
| Percentil 10 / 90 | −7,0 pp / +2,1 pp |
| Carreras donde D131 predice menos retención | 25 de 42 |
| Casos extremos | 8233: 82 % frente a 92 %; 8623: 77 % frente a 86 % |

El efecto promedio es chico, pero en algunas carreras es de 7 a 10 pp en el primer año, y se acumula hasta el egreso.

Las dos medidas son comparables: en D131 el año *Y* corresponde a u = 2(Y − 2027) + 2 semestres (`15_simulador_vacantes.md`, regla 5), y en Quantum se usó la supervivencia de `j = 1` y `j = 2` con las tasas medias de la carrera.

## Método propuesto

1. **Trayectoria de los adicionales.** Del tramo elegido de cada carrera se toman, por año, `siguen`, `egresados` y `salidas` esperados, divididos por `n` (adicionales efectivos). Resultado: la supervivencia S_d(u) y la parte de las salidas que es egreso, en semestres pares u = 2, 4, …, hasta min(duración nominal + 4, 20).
2. **Semestres impares.** El riesgo de cada año se reparte en partes iguales entre sus dos semestres (interpolación geométrica de la supervivencia).
3. **Mezcla en la cohorte.** Para la cohorte de un año con N_b ingresos base y Δ adicionales, la supervivencia objetivo es S(u) = (N_b·S_q(u) + Δ·S_d(u)) / (N_b + Δ), donde S_q es la de Quantum. El riesgo condicional del semestre u se obtiene de S(u)/S(u−1). El multiplicador del semestre es el cociente entre ese riesgo y el de Quantum, repartido entre egreso y salidas según la proporción de D131. Se aplica en `mult[s, p, j]` solo para los `s` en que el slot `j` contiene esa cohorte.
4. **Después del horizonte de D131:** sin multiplicador (tasas de la carrera).
5. **Tramos negativos (cerrar vacantes):** D131 saca a los matriculados regulares de menor puntaje con su propia predicción. Se usa la misma fórmula con Δ negativo, que deja en la cohorte a quienes tienen mejor trayectoria.
6. **Cohortes 2028 en adelante:** se reutiliza la curva de 2027. Ese supuesto ya está declarado («La curva de matrícula esperada por tramo de vacantes (D131) se supone estable después de 2027»); se amplía a la trayectoria.
7. **Rango:** el rango de Monte Carlo de Quantum no incluye el error de la curva de D131 (su semiancho de D129). Se declara como supuesto y no se suma.

## Alternativa descartada

**Un estrato aparte para los adicionales**, como «programas» extra dentro del motor. Es exacto, pero duplica el estado, complica los traslados, los destinos y la radiografía, y pide más cálculo en el navegador. La mezcla da la misma trayectoria esperada de la cohorte; solo pierde la separación entre adicionales y base dentro del motor, que no se informa en ninguna parte.

## Límites que quedan declarados

- **La validación de D131 en lista de espera es débil:** ninguna carrera llega a 30 personas. Solo se comprobaron los totales (6 de 6 celdas dentro del rango) y el 10 % de menor puntaje (28 celdas, 0 fuera).
- **D131 modela la admisión 2027** con los postulantes de 2026.
- **Quienes no se matricularon** se aproximan con un modelo entrenado en quienes sí lo hicieron.
- **Capacidad de la carrera** (docentes, salas): sigue fuera; es la etapa 2.

## Pruebas (TDD)

- Con Δ = 0, o si la curva de D131 es igual a la de la carrera, el resultado es idéntico al de la versión 1.4.0 (bit a bit con la misma semilla).
- La trayectoria esperada de la cohorte mezclada reproduce S(u) en u = 2, 4, … (prueba determinista con tasas medias).
- Tramo negativo: la cohorte que queda tiene mejor supervivencia que con tasas promedio cuando D131 lo indica.
- Fuera del horizonte de D131 no hay multiplicador.
- Paridad local–Pages: el paquete lleva las curvas de los tramos (hoy solo trae `delta` y `vacantes_sin_llenar`).

## Paridad con Pages (`docs/pages-paridad.md`)

1. El paquete JSON debe incluir las curvas de los tramos: sube `formato`.
2. `VERSION_MOTOR` sube a 1.5.0: hay que volver a publicar el paquete **y** reconstruir Pages. `pages.yml` no se activa con cambios en `backend/`, así que se debe forzar el workflow o agregar la carpeta del motor a `paths`.

## Preguntas para revisar

1. ¿Se acepta la mezcla (multiplicadores sobre la cohorte) en vez del estrato aparte?
2. ¿Se muestra en la interfaz cuánto cambia el resultado por el puntaje, por ejemplo «de los N adicionales, se espera que egresen X», tomado de D131?
