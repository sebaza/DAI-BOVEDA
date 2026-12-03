# DAI Quantum: diagnóstico de la fase 0

**Fecha:** 02-12-2026 · **Alcance:** repositorio `DAI-BOVEDA` (backend, frontend, Redes) y repositorios hermanos `dai-portal`, `wh-api`, `wh-scripts` y `bi-react`, todos en lectura. · **Diseño de la fase 1:** [`2026-12-02-quantum-core-design.md`](../superpowers/specs/2026-12-02-quantum-core-design.md)

Etiquetas: **Confirmado** (visto en código o documentación), **No encontrado** (se buscó y no está), **No verificado** (mencionado pero sin acceso).

## 1. Diagnóstico técnico

| Pieza | Estado | Evidencia |
|---|---|---|
| Bóveda: FastAPI + SQLAlchemy 2, Next.js 16 / React 19, ECharts por CDN, acceso por módulo que falla cerrado | Confirmado | `README.md`, `backend/app/services/auth.py:211` |
| DAI Simulador (D131): módulo `simulador`, `GET /simulador/vacantes`, precálculo en Redes, mart `neural_mart.simulador_vacantes` | Confirmado | `backend/app/routers/simulador.py`, `Redes/evaluation/simulador_vacantes.py` |
| DAI Neural: el backend lee solo `neural_*` con una conexión de solo lectura y un timeout de 20 s | Confirmado | `backend/app/services/neural/db.py` |
| Torre de Control (`torre-backend` y `torre-frontend`, puertos 8011 y 8001) | **No verificado**: el repositorio no está en este equipo | solo se menciona en `README.md` y `docs/PERCEPCION_CONTRATO_WORKER.md` |
| `dai-portal` | Confirmado: **no es la Torre**. Es la plataforma «Ask» (preguntas en lenguaje natural que se traducen a SQL) con gobierno de datos; su tablero usa datos de ejemplo | `dai-portal/README.md`, `docs/modulos-portal.md` |
| Radar de postulaciones y Benchmarking | No encontrados en código. Probablemente son informes Power BI (`DEMRE-01`, `SIES-01..04`, `CNED`, `RNK-02`) incrustados en `bi-react` | `bi-react/src/container/Benchmark/moduleUtils.js` |
| BI asistida por IA | Confirmado en `dai-portal` (`/portal/preguntar`), marcada «en pausa» | `apps/api/app/routers/ask.py` |
| Mapa geográfico | No encontrado (no hay leaflet, mapbox ni d3-geo en los repositorios disponibles) | — |
| Persistencia de escenarios | No encontrada | — |
| Serie de matrícula activa por programa × año | No encontrada en Redes; en el warehouse existe `dai_indicadores.mv_matricula_carrera` (definición oficial) | `dai-portal/docs/warehouse/dai_indicadores.md` |

**Hallazgo de seguridad (fuera del alcance, para el responsable):**
- `bi-react/src/config.json` tiene versionados una URI de base de datos, secretos de sesión y el `clientSecret` de Power BI.
- `wh-api/README.md` trae un ejemplo de inicio de sesión con contraseña y JWT en texto plano.

Se recomienda rotar esas credenciales. Este documento no reproduce los valores.

## 2. Matriz de fuentes

| Fuente | Información | Granularidad | Cobertura | Actualización | Acceso | Calidad | Uso en Quantum | Estado |
|---|---|---|---|---|---|---|---|---|
| `banner.ban_estados_academicos` → `neural_core.evento_estado` | estado académico y causal por periodo | persona × programa × periodo | 201510–202610 | por extracción de Redes | Redes `WH_*` (solo lectura) | `E` incompleto desde 202420 (P75); sin sede por fila | tasas, stock inicial y series (fase 1) | Disponible |
| `banner.banner_admision` / `neural_core.postulacion_via` | postulantes, vía, puntajes, ponderado, matrícula | postulante × carrera × proceso | 111.733 filas; procesos recientes hasta 202610 | anual | Redes | solo está la admisión 2026 cerrada | vacantes vía D131 (fase 1), demanda (fase 2) | Disponible |
| `banner.banner_titulados` → `neural_core.titulacion` | fecha de titulación y semestres suspendidos | persona × carrera | por verificar | por extracción | Redes | el enlace con el episodio está por medir | titulados (fase 1) | Disponible; calidad por medir |
| `neural_mart.programa_traslados` | cambios de programa | transición | 2015– | por extracción | backend (solo lectura) | marca `ambiguo` | matriz de destinos (fase 1) | Disponible |
| `common.programa_d`, `neural_core.programa` | programa, facultad, sede, duración | programa | vigente | por extracción | Redes / backend | — | alcance y duración nominal | Disponible |
| `dai_indicadores.mv_matricula_carrera`, `mv_retencion_*`, `mv_brecha_duracion_*`, `mv_titulacion_oportuna_*` | indicadores oficiales | carrera × año | por verificar | vistas materializadas | warehouse, solo lectura | definición oficial | conciliación (fase 1) y metas (fase 6) | Disponible; sin integrar |
| `bench.sies_carrera_registro_f` | vacantes por semestre, arancel, costos y ponderaciones | carrera × año (SIES) | ~355 mil filas | anual | warehouse | por verificar si es una fila por año | vacantes oficiales (fase 2), aranceles (fase 4) | Disponible; sin integrar |
| `bench.demre_archivo_d_f`, `liscar_matricula_admision`, `mec.tabla_postulaciones_efectivas` | postulaciones nacionales y preferencias | postulante × proceso | ~5,9 M filas | anual | warehouse | — | demanda y competencia (fase 2) | Disponible; sin integrar |
| `bench.cned_*`, `bench.rk_*` | referentes del sistema | institución × año | por verificar | anual | warehouse | — | comparación con referentes (fase 6) | Disponible; sin integrar |
| `ingresos_gastos.*`, `bench.sies_finanzas_f`, `bench.fondo_basal_*`, `bench.afd_f` | aranceles por crédito, gastos ejecutados, financiamiento | unidad orgánica × año | por verificar | por verificar | warehouse | — | fase 4 | Disponible; sin integrar |
| `pde`, `pde25`, `softexpert.indicadores_*_v` | indicadores y metas del PDE | indicador × unidad | `pde25.pde25_indicador` vacío | por verificar | warehouse | metas 2025 no cargadas | fase 6 | Parcial |
| `banner.oferta_profesor_f`, `ingresos_gastos.oferta_profesor_f` | oferta docente | sección × profesor | ~66 mil / ~416 mil filas | por verificar | warehouse | sin salas ni laboratorios | fase 5 | Parcial (sin salas) |
| Radar, Benchmarking y mapa de la Torre | — | — | — | — | — | — | reutilización en las fases 2 y 6 | No verificado |
| Información financiera interna fuera del warehouse | — | — | — | — | — | — | fase 4 | No encontrada |

## 3. Inventario de modelos (DAI Neural)

| Tarea | Predice (unidad; horizonte) | Modelo conservado | ¿Sirve para escenarios? |
|---|---|---|---|
| T1 | no continuidad (episodio; 1 año desde el corte `k = 1, 2`) | `k = 1` `cb_acad` (CatBoost; `cb_ben_pit` desde la cohorte 2024), `k = 2` `lr_acad` | Fase 3: necesita al menos un semestre cursado; no aplica a cohortes futuras |
| T2 | reprobar un ramo (inscripción; el periodo) | `cb_c_nuevas_ramos_basicos_tipo_ramo` (D127) | Fase 5 (demanda por asignatura) y la parte «ramo más fácil» |
| T3 | tiempo a egreso con riesgos competitivos (`k = 0, 2, 4`; 10, 12 y 14 semestres) | `k = 0` `dt_lr_adm` (con datos de admisión), `k = 2, 4` `nn_gru` | `k = 0` ya se usa en D131 para cohortes futuras. En la fase 3 puede dar tasas por perfil de ingreso |
| T4 | cambio real de programa (trayectoria; 2 semestres) | clásicos (logística o CatBoost; D87) | Fase 3: tasas de traslado por perfil |
| T5 | eliminación académica (trayectoria; 2 semestres) | `lr_umb` (D126) | Fase 3 |
| T6 | primera matrícula en postgrado UCN tras egresar (1, 2 y 4 años) | `cox_perfil` | Fase 3: continuidad hacia el postgrado |

- Los modelos (`.joblib`, `.pt`) y las predicciones individuales (`.npz`) viven solo en `Redes/artefactos/`, fuera de git, y nunca llegan a la API (D27).
- Las métricas están en `resultados_t*.json` y en MLflow.
- El registro de modelos conservados (`evaluation/modelos_conservados.py`) verifica que las predicciones se reproduzcan.
- **Ningún modelo se usa en la fase 1.** Las tasas son empíricas y los modelos entran en la fase 3 como proveedores de tasas.

## 4. Dependencias y riesgos

| Riesgo | Efecto | Mitigación |
|---|---|---|
| `E` incompleto desde 202420 | subestima la eliminación y sobreestima «dejó la UCN» en el reparto de causas | el reparto usa periodos ≤ 202410; la salida total no depende de `E` (ausencia de 2 periodos) |
| Matrícula de Quantum ≠ matrícula oficial | confusión con el SIES | conciliación con `mv_matricula_carrera` y aviso permanente |
| Tasas constantes en la base | no capta tendencias | backtest frente a la tendencia lineal; la fase 3 incorpora modelos |
| Las palancas de efecto no son causales | lectura causal indebida | marca «supuesto de efecto» y aviso en la interfaz y en las exportaciones |
| Carreras pequeñas | tasas ruidosas | contracción Beta hacia la facultad (`m = 30`) |
| Programas nuevos o cerrados | sin historia o con historia sesgada | la apertura y el cierre de programas quedan fuera de la fase 1; un programa sin 30 personas en riesgo usa las tasas de su facultad, marcado |
| Torre no disponible | sin reutilizar el mapa ni el radar | flujos con ECharts; integración pendiente del repositorio |
| Rol `boveda_app` sin UPDATE | no puede editar escenarios | migración 010 con permisos explícitos y mínimos (sin DELETE) |
| Cambio de definiciones en Redes | escenarios guardados que no se reproducen | `version_datos` inmutable en el mart; la API avisa si un escenario usa una versión antigua y ofrece reejecutarlo con la vigente |

## 5. Plan por etapas

| Fase | Contenido | Depende de |
|---|---|---|
| 0. Diagnóstico | este documento | — |
| **1. Quantum Core** | tasas, stock, series, motor, palancas de matrícula, vacantes (D131), retención y egreso, escenarios, backtest, página y CSV/JSON | Redes y la Bóveda. **Estado: implementada, con la verificación en navegador pendiente** (sección 8) |
| 2. Quantum Admissions | embudo postulación → matrícula, demanda, ocupación de vacantes, perfil de las cohortes, puntajes homologados PSU/PDT/PAES; absorbe la parte 3 de D131 (efecto en otras carreras) | `bench.demre_*`, `sies_carrera_registro_f`; radar de la Torre (pendiente) |
| 3. Quantum Neural | tasas por perfil desde T1, T3, T4 y T5; perfiles sintéticos agregados; parte 2 de D131 (ramo más fácil) con T2 | modelos conservados |
| 4. Quantum Finance | arancel publicado, regulado y efectivo; beneficios; ingresos percibidos | `ingresos_gastos`, `sies_finanzas_f` |
| 5. Quantum Capacity | demanda por asignatura, secciones y académicos | `oferta_profesor_f`, mallas; faltan datos de salas |
| 6. Quantum Optimizer | sensibilidad (tornado), metas PDE, Pareto y asistente | metas PDE cargadas |

## 6. Criterios de validación de la fase 1

1. Las pruebas de conservación pasan en todos los escenarios de prueba, incluidas pruebas por propiedades con palancas aleatorias.
2. Reproducibilidad: el mismo escenario y la misma semilla dan resultados idénticos byte a byte en el JSON.
3. Backtest (orígenes 202010, 202110 y 202210): WAPE, MAE, sesgo y cobertura publicados. En la UCN, a 2 años o más, el motor gana a la persistencia en matrícula activa y egresos; si no gana, hay un aviso destacado.
4. Cobertura del rango 5–95 % ≥ 80 % en la UCN, o rango ensanchado y declarado.
5. Diferencia con `mv_matricula_carrera` medida y publicada.
6. Seguridad:
   - sin acceso al módulo → 403;
   - sin base de datos → la petición se niega;
   - solo el autor edita;
   - auditoría obligatoria;
   - prueba de que ninguna respuesta tiene campos fuera de la lista permitida ni stock por (carrera, `j`).

## 7. Archivos que se crean o modifican (fase 1)

| Archivo | Cambio |
|---|---|
| `Redes/evaluation/quantum_tasas.py` | nuevo: tasas, stock, series, traslados, titulación y entradas del backtest |
| `Redes/pipelines/marts/quantum_tasas.py` | nuevo: escritura por versión al mart |
| `Redes/sql/core/042_quantum_tasas.sql` | nueva tabla del mart |
| `Redes/tools/exportar_resumen_modelos.py` | carga el JSON nuevo |
| `Redes/tests/unit/test_quantum_tasas.py`, `test_quantum_mart.py` | nuevos |
| `Redes/docs/16_quantum_core.md`, `Redes/docs/00_plan.md` | método y D132 |
| `backend/requirements.txt` | `numpy` |
| `backend/app/services/simulador/quantum/{datos,motor,palancas,validacion,escenarios,schemas}.py` | nuevos |
| `backend/app/routers/simulador.py` | rutas `/quantum/*` |
| `backend/sql/010_simulador_escenarios.sql` | tablas de escenarios y auditoría, con permisos |
| `backend/tests/test_quantum_motor.py`, `test_quantum_palancas.py`, `test_quantum_api.py`, `test_quantum_escenarios.py` | nuevos |
| `frontend/src/app/simulador/page.tsx` | pestañas |
| `frontend/src/components/SimuladorQuantum*.tsx` | nuevos |
| `frontend/src/lib/quantum{,Api,Graficos,Textos}.ts` y `__pruebas__/quantum*.test.ts` | nuevos |
| `README.md` | sección del simulador y migración 010 |

## 8. Estado de la fase 1 (02-12-2026)

Decisión D132 en `Redes/docs/00_plan.md` (estado «Implementado»); método y validación en `Redes/docs/16_quantum_core.md`.

**Entregado**

- Redes: tasas empíricas por programa y semestre desde el ingreso, stock inicial, series, traslados, titulación y entradas del backtest (`evaluation/quantum_tasas.py`, `evaluation/quantum_documento.py`); mart versionado `neural_mart.quantum_tasas` (migración 042, solo INSERT).
- Backend: motor de cohortes con Monte Carlo (`numpy`), palancas, validación y ensanchado de rangos, repositorio de escenarios con auditoría, rutas `/simulador/quantum/*`; migración `backend/sql/010_simulador_escenarios.sql`.
- Frontend: pestaña «Escenarios» (palancas, matrícula por año con rango, flujos, matriz de cohortes, exportación CSV y JSON).
- Backtest en datos de desarrollo (`q202612022159`): el motor gana a la persistencia en el origen 202210 a 2 o más años; rangos ensanchados; la cobertura sin ensanchar es 0 (cifras y límites en `16_quantum_core.md`).

**Pendiente**

- Verificación en navegador de la pestaña «Escenarios»: la migración 010 no está aplicada en el esquema `boveda` local de desarrollo y aplicarla es decisión del dueño (solo con su autorización; sin DELETE en los permisos).
- Cargar una versión del documento en el mart de producción cuando el dueño lo decida.
- Corregir aguas arriba los estados `E` que faltan desde 202420, que distorsionan la serie de salidas.
- Sin reingreso en el motor y con historia truncada por la izquierda antes de 2022 (límites de la fase 1, ver el método).
- Las fases 2 a 6 siguen sin iniciar.
