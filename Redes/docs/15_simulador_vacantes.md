# Simulador de vacantes: método, supuestos y validación

**Versión:** 0.2 · 02-12-2026 · Decisión D131 (`00_plan.md`). Diseño: `docs/superpowers/specs/2026-12-02-neural-simulador-vacantes-design.md` (§6.1).

## 1. Qué responde

Si una carrera abre o cierra vacantes de admisión 2027 en pasos de 5 personas, ¿cuántos estudiantes más (o menos) siguen, egresan y salen cada año, frente a mantener las vacantes de 2026? Solo agregados: ninguna cifra por postulante o estudiante.

## 2. Método

1. **Grupo de postulantes:** admisión 2026 (`202610`). La admisión simulada es la de 2027; la cohorte entra en 202710.
2. **Quiénes se suman:** postulantes de la lista regular (`LS`, `LE`) que no se matricularon en la carrera, en orden de puntaje ponderado.
3. **Cuántos de cada llamado aceptan (regla corregida el 02-12-2026):** la lista de espera se llama hasta llenar las vacantes. La tasa de aceptación `a` de la carrera es matriculados `LE` / filas `LE` con `ponderado` igual o mayor al del último matriculado `LE` de ese año, sumando 2023–2026. Con menos de 30 filas se usa la de la facultad y luego la de la UCN. Para +N se recorre el pool por puntaje dando peso `a` a cada postulante hasta que los pesos suman N (el último recibe la fracción que falta). El tramo `+5j` es la porción de peso acumulado `(5(j−1), 5j]`; un postulante repartido entre dos tramos aporta su fracción a cada uno. Si el pool se agota, lo que falta se informa como **vacantes sin llenar**.
4. **Quiénes salen:** al reducir vacantes salen los matriculados regulares de 2026 de menor puntaje, con su propia predicción y peso 1.
5. **Modelo:** T3 `k = 0` conservado (`dt_lr_adm`), con el ajuste de D130. Predice egreso, salida y continuidad por semestre; el año *Y* corresponde a u = 2(Y − 2027) + 2, mientras u ≤ min(duración nominal + 4, 20).
6. **Tramos:** incrementos de 5 personas, hasta 6 por lado. La página suma los tramos hasta el cambio elegido.
7. **Rango:** semiancho de D129 (error histórico del modelo, suma lineal) más la variación de muestreo (suma cuadrática), con las personas efectivas `n = Σw`. Es aproximado, no una garantía del 95 %.
8. **Tramo extrapolado:** cuando necesita más postulantes que la mayor zona llamada `LE` de la carrera (en filas) en cualquiera de esos años.
9. **Traslados:** los adicionales que ya estaban en otra carrera de la UCN suman en la carrera, pero no en la facultad ni en la UCN; con pesos fraccionarios se cuentan con su peso.
10. **Perfil:** acumulado y ponderado por `w`; no se muestra bajo 10 personas efectivas. El tipo de colegio se muestra con su nombre (por ejemplo «Humanista científico diurno»), tomado del texto del registro de admisión.

### Corrección del 02-12-2026

La primera versión medía la tasa de matrícula por bandas de 10 posiciones contadas desde el tope de la zona llamada. Esa zona la ocupan seleccionados que rechazaron el cupo (`LS` `N`), de modo que las bandas del tope daban 1–2 % y abrir 10 vacantes en Ingeniería Civil Industrial de Coquimbo rendía +0,06 estudiantes. Se reemplazó por la regla del punto 3.

## 3. Supuestos y límites

- Se supone que los postulantes de 2027 se parecerán a los de 2026.
- Cada vacante adicional se llena mientras alcancen los postulantes; solo una parte de los llamados acepta.
- No considera la capacidad de la carrera (secciones, docentes, salas) ni el efecto en otras carreras.
- El modelo se entrenó con estudiantes que se matricularon; para quienes no lo hicieron es una aproximación.
- El ajuste de D130 no se aplica a la historia de 2018–2020 usada en la validación.

## 4. Paridad con el snapshot

Las filas del simulador coinciden con las del snapshot en 2.393 de 2.393 matriculados regulares (100 %, diferencia máxima de predicción 0,0). Las columnas `mm_*` se guardan en 32 bits; sin emular ese redondeo no coinciden.

## 5. Validación

Se comparan, en las cohortes 2018–2020 y horizontes de 8, 12 y 16 semestres, lo esperado por el modelo con lo observado, en dos grupos: admitidos por lista de espera y el 10 % de menor puntaje entre los matriculados. Una celda es (carrera, horizonte, cantidad) con al menos 30 personas. La corrección de la tasa no cambia esta validación (no usa tasas de aceptación).

| Grupo | Personas | Carreras evaluadas | Celdas | Fuera del rango |
|---|---|---|---|---|
| Lista de espera | 295 | 0 (ninguna llega a 30) | 0 | no aplica |
| 10 % de menor puntaje | 680 | 7 | 28 | 0 |

Totales de la lista de espera: dentro del rango en 6 de 6 celdas. El aviso de validación del módulo queda en `false`.

## 6. Tasa de aceptación

| Nivel | Filas `LE` | Matriculados | Tasa |
|---|---|---|---|
| UCN (2023–2026) | 357 | 74 | 20,7 % |

De 46 carreras con tramos positivos: 2 usan su propia tasa, 10 la de su facultad y 34 la de la UCN. Solo 2 carreras tienen 30 o más filas propias.

## 7. Preocupaciones

- Casi todos los tramos positivos (143 de 146) quedan marcados como extrapolados: la mayor zona llamada `LE` de una carrera es de pocas decenas de filas y un tramo de +5 necesita unas 25 personas a esa tasa.
- 36 carreras tienen algún tramo con vacantes sin llenar (el pool se agota).
- La prueba por carrera del grupo de lista de espera está vacía; solo se validaron los totales.
- Un matriculado regular de 2026 del programa 8273 no tiene puntaje ni fila en `snapshot_t3`, de modo que el modelo no lo puntuó y no puede salir en una reducción.
- El JSON precalculado pesa 1,4 MB sin comprimir.
