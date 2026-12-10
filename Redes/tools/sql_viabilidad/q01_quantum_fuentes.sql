-- Stage 0 of the staff / tuition / revenue simulator plan (docs/quantum/plan-docentes-finanzas.md).
-- Aggregates only. Identity columns (rut, names) appear only inside COUNT(DISTINCT ...) or join keys, never in the output.
-- Person counts below 5 are suppressed with HAVING. Run with tools/run_readonly_sql.py (read-only session).

-- R01 | columnas de las tablas candidatas (una fila por tabla)
SELECT table_schema, table_name, count(*) n_columnas, string_agg(column_name, ',' ORDER BY ordinal_position) columnas FROM information_schema.columns WHERE (table_schema = 'sigda' AND table_name LIKE 'sigda_carga_academica%') OR (table_schema = 'vcm' AND table_name IN ('sivcm_funcionario_full', 'sivcm_etl_funcionarios_carga_2_full', 'sivcm_etl_funcionarios_carga_full')) OR (table_schema = 'banner' AND table_name IN ('oferta_profesor_f', 'reportes_deudas', 'ban_encuesta', 'ban_encuesta_full')) OR (table_schema = 'common' AND table_name = 'oferta_sies_d') OR (table_schema = 'bench' AND table_name IN ('sies_carrera_registro_f', 'sies_finanzas_f', 'afd_f')) OR table_schema = 'ingresos_gastos' GROUP BY 1, 2 ORDER BY 1, 2

-- R02 | filas estimadas de las tablas de ingresos_gastos y bench (catalogo, sin leer filas)
SELECT n.nspname esquema, c.relname tabla, c.relkind tipo, c.reltuples::bigint filas_estimadas FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace WHERE n.nspname IN ('ingresos_gastos', 'sigda', 'vcm') OR (n.nspname = 'bench' AND c.relname LIKE ANY (ARRAY['sies_%', 'afd%', 'fondo_basal%'])) AND c.relkind IN ('r', 'v', 'm') ORDER BY 1, 2

-- R03 | SIGDA carga general: academicos por periodo y jornada
SELECT periodo, nom_jornada, cod_jornada, count(*) filas, count(DISTINCT rut) academicos FROM sigda.sigda_carga_academica_general_vw_full GROUP BY 1, 2, 3 HAVING count(DISTINCT rut) >= 5 ORDER BY 1, 2

-- R04 | SIGDA carga general: horas por periodo y jornada (solo valores numericos)
SELECT periodo, nom_jornada, count(DISTINCT rut) academicos, sum(CASE WHEN hrs_disponibles::text ~ '^[0-9]+([.,][0-9]+)?$' THEN replace(hrs_disponibles::text, ',', '.')::numeric END) hrs_disponibles, sum(CASE WHEN docencia::text ~ '^[0-9]+([.,][0-9]+)?$' THEN replace(docencia::text, ',', '.')::numeric END) hrs_docencia, sum(CASE WHEN investigacion::text ~ '^[0-9]+([.,][0-9]+)?$' THEN replace(investigacion::text, ',', '.')::numeric END) hrs_investigacion, sum(CASE WHEN gestion::text ~ '^[0-9]+([.,][0-9]+)?$' THEN replace(gestion::text, ',', '.')::numeric END) hrs_gestion FROM sigda.sigda_carga_academica_general_vw_full GROUP BY 1, 2 HAVING count(DISTINCT rut) >= 5 ORDER BY 1, 2

-- R05 | SIGDA: unidades organicas (para el cruce con departamentos y facultades)
SELECT cod_unidad_organica, nom_unidad_organica, cod_agrupacion, count(DISTINCT periodo) periodos, min(periodo) desde, max(periodo) hasta, count(DISTINCT rut) academicos FROM sigda.sigda_carga_academica_general_vw_full GROUP BY 1, 2, 3 HAVING count(DISTINCT rut) >= 5 ORDER BY 2

-- R06 | SIGDA: estado del plan de trabajo por periodo
SELECT periodo, nom_estado_pta, count(DISTINCT rut) academicos FROM sigda.sigda_carga_academica_general_vw_full GROUP BY 1, 2 HAVING count(DISTINCT rut) >= 5 ORDER BY 1, 2

-- R07 | VCM funcionarios (carga 2): tipo de contrato y jornada
SELECT tipo_contrato, cod_jornada, count(*) filas, sum(CASE WHEN jce::text ~ '^[0-9]+([.,][0-9]+)?$' THEN replace(jce::text, ',', '.')::numeric END) jce FROM vcm.sivcm_etl_funcionarios_carga_2_full GROUP BY 1, 2 HAVING count(*) >= 5 ORDER BY 3 DESC

-- R08 | VCM funcionario: planta y jornada
SELECT cod_planta, cod_jornada, count(*) filas FROM vcm.sivcm_funcionario_full GROUP BY 1, 2 HAVING count(*) >= 5 ORDER BY 3 DESC

-- R09 | oferta_profesor_f (banner): secciones, docentes y horas directas por anio y tipo_profesor
SELECT left(periodo::text, 4) anio, tipo_profesor, count(*) filas, count(DISTINCT periodo::text || '-' || nrc::text) secciones, count(DISTINCT rut_persona) docentes, sum(CASE WHEN horas_directas::text ~ '^[0-9]+([.,][0-9]+)?$' THEN replace(horas_directas::text, ',', '.')::numeric END) horas_directas FROM banner.oferta_profesor_f GROUP BY 1, 2 ORDER BY 1, 2

-- R10 | oferta_profesor_f (banner): departamentos (para el cruce)
SELECT departamento, count(DISTINCT left(periodo::text, 4)) anios, min(periodo) desde, max(periodo) hasta, count(DISTINCT periodo::text || '-' || nrc::text) secciones FROM banner.oferta_profesor_f GROUP BY 1 ORDER BY 1

-- R11 | oferta_profesor_f (ingresos_gastos): filas
SELECT count(*) filas FROM ingresos_gastos.oferta_profesor_f

-- R12 | formatos de periodo en SIGDA y en la oferta (para saber como cruzarlos)
SELECT 'sigda' fuente, periodo::text valor, count(*) filas FROM sigda.sigda_carga_academica_general_vw_full GROUP BY 1, 2 UNION ALL SELECT 'oferta', periodo::text, count(*) FROM banner.oferta_profesor_f GROUP BY 1, 2 ORDER BY 1, 2

-- R13 | horas directas atribuidas a la jornada SIGDA del docente (cruce por anio y RUT normalizado)
WITH s AS (SELECT DISTINCT left(periodo::text, 4) anio, regexp_replace(upper(rut::text), '[^0-9K]', '', 'g') r, nom_jornada FROM sigda.sigda_carga_academica_general_vw_full), o AS (SELECT left(periodo::text, 4) anio, regexp_replace(upper(rut_persona::text), '[^0-9K]', '', 'g') r, CASE WHEN horas_directas::text ~ '^[0-9]+([.,][0-9]+)?$' THEN replace(horas_directas::text, ',', '.')::numeric END h FROM banner.oferta_profesor_f) SELECT o.anio, coalesce(s.nom_jornada, '(sin cruce SIGDA)') jornada, count(DISTINCT o.r) docentes, sum(o.h) horas_directas FROM o LEFT JOIN s ON s.anio = o.anio AND s.r = o.r GROUP BY 1, 2 HAVING count(DISTINCT o.r) >= 5 ORDER BY 1, 2

-- R14 | reportes_deudas: cobertura y montos medios por anio
SELECT year, count(*) filas, count(DISTINCT rut) estudiantes, count(DISTINCT codcarrera) carreras, round(avg(total_deuda_aranceles)) arancel_medio, round(avg(rebaja_gratuidad)) reb_gratuidad, round(avg(rebaja_posicionamiento)) reb_posicionamiento, round(avg(rebaja_decil)) reb_decil, round(avg(rebaja_becas_externas)) reb_becas_ext, round(avg(rebaja_becas_internas)) reb_becas_int, round(avg(rebaja_cae)) reb_cae, round(avg(rebaja_fscu)) reb_fscu, round(avg(gratuidad_ucn)) gratuidad_ucn, round(avg(gratuidad)) gratuidad, round(avg(total_beneficios)) total_beneficios, round(avg(saldo_por_pagar)) saldo, round(100.0 * avg((rebaja_gratuidad > 0)::int), 1) pct_con_gratuidad, round(100.0 * avg((rebaja_cae > 0)::int), 1) pct_con_cae, sum(total_deuda_aranceles) arancel_total, sum(total_beneficios) beneficios_total, sum(saldo_por_pagar) saldo_total FROM banner.reportes_deudas GROUP BY 1 ORDER BY 1

-- R15 | reportes_deudas: filas por estudiante y anio (grano)
SELECT year, count(*) filas, count(DISTINCT regexp_replace(upper(rut::text), '[^0-9K]', '', 'g') || '-' || codcarrera::text) estudiante_carrera, max(c) max_filas_por_estudiante FROM (SELECT year, rut, codcarrera, count(*) OVER (PARTITION BY year, rut, codcarrera) c FROM banner.reportes_deudas) t GROUP BY 1 ORDER BY 1

-- R16 | reportes_deudas por carrera, anios 2023 y 2024 (celdas de 5 o mas estudiantes)
SELECT year, codcarrera, sede, count(DISTINCT rut) estudiantes, round(avg(total_deuda_aranceles)) arancel_medio, round(avg(total_beneficios)) beneficios_medio, round(avg(saldo_por_pagar)) saldo_medio, round(100.0 * avg((rebaja_gratuidad > 0)::int), 1) pct_gratuidad FROM banner.reportes_deudas WHERE year::text IN ('2023', '2024') GROUP BY 1, 2, 3 HAVING count(DISTINCT rut) >= 5 ORDER BY 1, 2

-- R17 | encuesta: cobertura por anio y tipo de encuesta
SELECT left(periodo::text, 4) anio, cod_tipo_encuesta, tipo_encuesta, count(DISTINCT periodo::text || '-' || nrc::text) secciones, count(DISTINCT rut_profesor) docentes, sum(cantidad) respuestas FROM banner.ban_encuesta_full GROUP BY 1, 2, 3 ORDER BY 1, 2

-- R18 | encuesta: preguntas por tipo (cuantas y en que periodos)
SELECT cod_tipo_encuesta, tipo_encuesta, count(DISTINCT cod_pregunta) preguntas, count(DISTINCT cod_area_pregunta) areas, min(periodo) desde, max(periodo) hasta, count(DISTINCT periodo) periodos FROM banner.ban_encuesta_full GROUP BY 1, 2 ORDER BY 1

-- R19 | encuesta: texto de las preguntas de los dos tipos con mas respuestas
WITH top AS (SELECT cod_tipo_encuesta FROM banner.ban_encuesta_full GROUP BY 1 ORDER BY sum(cantidad) DESC NULLS LAST LIMIT 2) SELECT e.cod_tipo_encuesta, e.cod_area_pregunta, e.area_pregunta, e.cod_pregunta, left(e.pregunta::text, 160) pregunta, count(DISTINCT e.periodo) periodos, min(e.periodo) desde, max(e.periodo) hasta FROM banner.ban_encuesta_full e JOIN top USING (cod_tipo_encuesta) GROUP BY 1, 2, 3, 4, 5 ORDER BY 1, 2, 4

-- R20 | encuesta: escala de respuestas de los dos tipos con mas respuestas
WITH top AS (SELECT cod_tipo_encuesta FROM banner.ban_encuesta_full GROUP BY 1 ORDER BY sum(cantidad) DESC NULLS LAST LIMIT 2) SELECT e.cod_tipo_encuesta, e.tipo_respuesta, e.cod_respuesta, e.sec_respuesta, left(e.respuesta::text, 60) respuesta, sum(e.cantidad) cantidad FROM banner.ban_encuesta_full e JOIN top USING (cod_tipo_encuesta) GROUP BY 1, 2, 3, 4, 5 ORDER BY 1, 2, 4

-- R21 | oferta SIES de la UCN: arancel y vacantes por anio
SELECT year, codigo_ies, count(*) carreras, count(arancel_anual) con_arancel, round(avg(arancel_anual)) arancel_medio, sum(vacantes_semestre_uno) vacantes_s1, sum(vacantes_semestre_dos) vacantes_s2, sum(matricula_anual) matricula_anual FROM common.oferta_sies_d WHERE nombre_ies ILIKE '%CAT_LICA DEL NORTE%' GROUP BY 1, 2 ORDER BY 1, 2

-- R22 | oferta SIES de la UCN: carreras del ultimo anio
SELECT year, codigo_carrera, nombre_carrera, jornada, arancel_anual, vacantes_semestre_uno, vacantes_semestre_dos, matricula_anual FROM common.oferta_sies_d WHERE nombre_ies ILIKE '%CAT_LICA DEL NORTE%' AND year = (SELECT max(year) FROM common.oferta_sies_d WHERE nombre_ies ILIKE '%CAT_LICA DEL NORTE%') ORDER BY nombre_carrera

-- R23 | sies_carrera_registro_f y sies_finanzas_f: filas por id_tiempo
SELECT 'carrera_registro' tabla, id_tiempo, count(*) filas FROM bench.sies_carrera_registro_f GROUP BY 1, 2 UNION ALL SELECT 'finanzas', id_tiempo, count(*) FROM bench.sies_finanzas_f GROUP BY 1, 2 ORDER BY 1, 2
