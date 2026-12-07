# DAI Simulador: docentes, aranceles, beneficios e ingresos (plan)

**Fecha:** 07-12-2026 · **Estado:** propuesta para discusión (nada construido) · **Encaja en:** fases 4 «Quantum Finance» y 5 «Quantum Capacity» de `docs/quantum/fase0-diagnostico.md`, sobre el motor de Escenarios (D132).

## 1. Qué se pide

Ampliar DAI Simulador para mover, además de las vacantes:

- la dotación de **profesores de planta y por hora** de cada facultad;
- el **precio del arancel**;
- los **beneficios** (gratuidad, becas, créditos).

Y ver cómo eso cambia:

- el **rendimiento** de los estudiantes;
- su **satisfacción** (el usuario dijo «felicidad»);
- la **matrícula**;
- los **ingresos** de la universidad, por ejemplo cuánto bajan si baja la matrícula.

## 2. Lo que hay en la base (verificado el 07-12-2026)

| Necesidad | Fuente | Grano | Estado en la base local | Observaciones |
|---|---|---|---|---|
| Académicos por jornada (planta / hora) y horas por función | `sigda.sigda_carga_academica_*` (`nom_jornada`, `hrs_disponibles`, docencia, investigación, gestión; unidad orgánica) | académico × periodo | Tabla creada, **0 filas**: hay que extraerla del warehouse | Trae RUT y nombre: se seudonimiza o agrega al extraer. Nunca se muestra un académico |
| Contrato y JCE de funcionarios | `vcm.sivcm_funcionario`, `sivcm_etl_funcionarios_carga_2` (`tipo_contrato`, `cod_jornada`, `jce`) | funcionario | 0 filas locales | Igual que SIGDA |
| Docente de cada sección | `neural_stg.ban_oferta_academica` / `neural_core.seccion_docente` | sección × docente (HMAC) | **Cargada** (272.706 filas, 201610–202650) | `tipo_profesor` es «Titular» / «No Titular»: es el **rol en la sección**, no el contrato (P14). No sirve para planta/hora |
| Horas directas por sección | `banner.oferta_profesor_f`, `ingresos_gastos.oferta_profesor_f` | sección × profesor | 0 filas locales (~66 mil / ~416 mil en el warehouse) | Base para la demanda de horas docentes |
| Personal académico del sistema | `bench.sies_personal_academico_f`, `bench.cned_personal_academico_f` | institución × año × contrato | **Cargada** (3.808 / 2.917 filas) | Solo nivel institución: sirve para comparar y conciliar, no por facultad |
| Encuesta docente | `banner.ban_encuesta_full` (pregunta, respuesta, cantidad por sección y docente) | sección × docente × pregunta | 0 filas locales (201510–202610 en el warehouse, 18 tipos) | Es lo más cercano a «satisfacción»: **con la docencia**, no felicidad. La semántica de las preguntas sigue abierta (P31) |
| Beneficios por estudiante | `neural_stg.banner_beneficios` | estudiante × programa × beneficio × año, con montos | **Cargada** (180.493 filas, desde 2017) | Montos corregidos después de la primera carga (D111, P97) |
| Arancel cobrado, rebajas y saldo | `banner.reportes_deudas` (arancel, rebajas por gratuidad, decil, becas internas y externas, CAE, FSCU, saldo) | estudiante × carrera × año | 0 filas locales | La pieza clave para el **arancel efectivo** por carrera. Trae nombres: solo agregados |
| Arancel publicado y vacantes oficiales | `bench.sies_carrera_registro_f`, `common.oferta_sies_d` (`arancel_anual`, `vacantes_semestre_*`) | carrera × año | 0 filas locales en `oferta_sies_d` | Arancel de lista, no el que paga cada estudiante |
| Ingresos y gastos de la UCN | Panel SES (MCP `salud_financiera`): ingresos y sus 9 componentes (recursos propios, gratuidad, CAE, aportes), remuneraciones académicas, JCE | institución × año (2012–2024) | Disponible | Solo total UCN: sirve para **conciliar**. 2023–24 tiene un quiebre contable (marcado) |
| Ingresos y gastos por unidad | `ingresos_gastos.*`, `bench.sies_finanzas_f` | unidad orgánica × año | Sin integrar, por verificar | Necesario para costos por facultad |
| Indicadores por unidad (RES-02) | MCP `res02_*`: matrícula, retención, aprobación, beneficios, gratuidad, **tasa de ocupación de vacantes** | facultad / departamento × año | Disponible | Conciliación y vacantes oficiales |

**Conclusión:** la información existe en la base institucional, pero la mitad no está extraída a Redes. Falta además una tabla que **cruce unidad orgánica (SIGDA) ↔ departamento (Banner) ↔ facultad ↔ programa**; RES-02 trae el cruce facultad → departamentos.

## 3. Arquitectura propuesta: dos capas sobre el motor de Escenarios

El motor de Escenarios ya proyecta, semestre a semestre y por carrera, la matrícula, los egresos y las salidas, con rangos Monte Carlo y palancas marcadas como «supuesto de efecto». Esto se monta encima, en dos capas que **no se mezclan**:

### Capa contable (reglas exactas, defendible)

Cuentas que se derivan de la matrícula proyectada sin suponer conductas:

- **Ingresos por arancel** = Σ por carrera y año, en tres grupos de estudiantes (proporciones medidas por carrera y año en `reportes_deudas` y beneficios):
  - **con gratuidad:** el Estado paga el arancel regulado;
  - **sin gratuidad:** paga el arancel efectivo (lista − rebajas), cubierto en parte por CAE o FSCU;
  - **con becas o rebajas:** su descuento es un ingreso no percibido.

  Si baja la matrícula, el ingreso baja exactamente según esta mezcla. Esto responde directamente la pregunta del usuario.
- **Demanda docente:**
  - **inscripciones esperadas por asignatura:** matrícula por carrera y semestre × patrón histórico de inscripción;
  - **secciones necesarias:** inscripciones ÷ cupo medio;
  - **horas docentes por departamento:** secciones × horas directas.
- **Costo docente** = horas por departamento × costo por hora según jornada (planta / hora), tomado de `ingresos_gastos` o, en su defecto, de las remuneraciones académicas del SES repartidas por horas. Si no hay costo por unidad, se muestra solo en horas y JCE.
- **Indicadores derivados:** estudiantes por JCE, % de horas dictadas por planta, ingreso por estudiante, margen docente aproximado.

### Capa conductual (efectos estimados, con rango, marcados como supuesto)

Cada palanca de esta capa entra al motor como un **ajuste de tasas** (como hoy «retención de primer año»), con su magnitud estimada y su incertidumbre:

| Efecto | Cómo se estima | Fuerza de la evidencia |
|---|---|---|
| Dotación docente → aprobación | Panel departamento × semestre (2016–2026): % de horas por planta y estudiantes por sección frente a la tasa de aprobación, con efectos fijos de asignatura y periodo. La aprobación pasa al motor vía T2 / retención | Media: hay variación entre departamentos y años, pero hay confusión, porque los ramos difíciles pueden tener otra dotación |
| Dotación docente → satisfacción con la docencia | El mismo panel con un índice de la encuesta docente | Media-baja: depende de aclarar P31 |
| Beneficios → retención | Diferencias observadas en T1 (D113) y en la pérdida de gratuidad (`perdio_gratuidad`) | Media: asociación medida, no causal |
| Arancel → matrícula y retención | **No hay variación de precio para identificarlo** (la mayoría tiene gratuidad; el arancel solo sube con el IPC). Se ofrece como elasticidad que fija el usuario, con un rango de la literatura | Baja: es un supuesto explícito, no una estimación |

**Regla de adopción:** cada efecto se estima en un periodo y se comprueba en otro, igual que en D130. Si no se sostiene, la palanca existe, pero con la magnitud en blanco y la marca «sin evidencia: usted fija el efecto».

## 4. Modelo de datos (Redes → `neural_mart`, solo agregados)

| Tabla | Grano | Contenido |
|---|---|---|
| `quantum_unidades` | departamento / unidad orgánica | cruce SIGDA ↔ Banner ↔ facultad ↔ programa (de RES-02 y los nombres) |
| `quantum_capacidad` | departamento × periodo | secciones, inscritos, horas directas, horas por jornada (planta / hora), JCE, estudiantes por JCE, n de académicos (suprimido si < 5) |
| `quantum_inscripcion` | programa × semestre de avance × asignatura | patrón de inscripción para convertir matrícula en demanda de secciones |
| `quantum_finanzas` | programa × año | arancel de lista, regulado y efectivo medio; mezcla de financiamiento (gratuidad, CAE, becas, pago directo); ingreso medio por estudiante |
| `quantum_satisfaccion` | departamento × periodo | índice de la encuesta docente (n mínimo por celda) |
| `quantum_efectos` | efecto × versión | magnitud, IC, periodo de estimación y comprobación, adoptado sí/no |

**Privacidad:**
- nunca se publica un académico, una sección ni un estudiante;
- RUT y nombres se descartan o se pasan por HMAC al extraer, como `docente_key`;
- las celdas con menos de 5 académicos se suprimen;
- no se publican remuneraciones individuales.

## 5. Etapas (cada una se entrega sola)

| Etapa | Contenido | Entrega |
|---|---|---|
| **0. Verificación de datos** | Extraer (solo lectura) SIGDA, `oferta_profesor_f`, `reportes_deudas`, `sies_carrera_registro_f` e `ingresos_gastos`; medir cobertura, años y definiciones; construir `quantum_unidades`; conciliar contra el SES y RES-02. Preguntas a la DAI: valores de `nom_jornada`, arancel regulado por carrera y semántica de la encuesta (P31) | Informe de datos con un «sí / no / parcial» por fuente |
| **1. Finanzas contables** | `quantum_finanzas` y la capa de ingresos en el motor; palancas: arancel (% de cambio) y cobertura de beneficios (% con gratuidad / beca), **sin efecto conductual**; salida: ingresos por arancel por año, base frente a escenario, con rango del Monte Carlo | Sección «Ingresos» en Escenarios. **Implementada (D134, 07-12-2026):** ver `Redes/docs/16_quantum_core.md`, sección 13; falta cargar la versión de datos y verificar en navegador |
| **2. Capacidad contable** | `quantum_inscripcion` y `quantum_capacidad`; demanda de secciones y horas por departamento según la matrícula del escenario; palanca: horas de planta / hora por facultad; salida: estudiantes por JCE, % planta, costo docente | Pestaña «Docentes» |
| **3. Efectos estimados** | Paneles, estimación con comprobación fuera del periodo y `quantum_efectos`; las palancas de dotación y beneficios se conectan a las tasas del motor | Efectos con IC y marca de evidencia |
| **4. Satisfacción** | `quantum_satisfaccion` y su efecto, si P31 se resuelve | Indicador de satisfacción con la docencia |

## 6. Límites que la página debe decir

- Los efectos de la capa conductual son **asociaciones**, no causas; el arancel no tiene evidencia propia.
- «Felicidad» no se mide: se mide la satisfacción con la docencia de la encuesta, por departamento.
- No considera salas ni laboratorios, ni cambios en el financiamiento del Estado (AFD, basal), salvo como supuesto.
- Los ingresos son los de aranceles; los totales de la UCN (SES) solo sirven para conciliar.
