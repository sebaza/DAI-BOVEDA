-- Stage 0, round 2: unit-level income and costs, hourly fees, contracts, RUT formats and recent survey.
-- Aggregates only; identity columns appear only inside COUNT(DISTINCT ...), length() or join keys. Person counts < 5 suppressed.

-- R101 | resumen de ingresos y costos por anio y unidad (tabla ya agregada por unidad, sin personas)
SELECT anio_info, unidad_analisis, seccion_analisis, cod_unidad_organica, aranceles_pregrado, aranceles_postgrado, afd, fbd, total_ingresos, rentas_docencia, rentas_investigacion, rentas_sin_distribuir, honorarios_con_estudiantes, honorarios_sin_estudiantes, honorarios_sin_distribuir, gastos_funcionamiento, gastos_alumnos, gastos_bienestar, total_costos, margen, fuente FROM ingresos_gastos.resumen_ingresos_costos_f ORDER BY anio_info, unidad_analisis, seccion_analisis

-- R102 | aranceles de pregrado por credito y sin credito: anios y totales
SELECT 'por_credito' tabla, "Año_Info"::text anio, count(*) filas, sum("Monto a Recaudar") monto FROM ingresos_gastos."11_Aranc_Preg_por_Cred" GROUP BY 1, 2 UNION ALL SELECT 'no_credito', "Año_Info"::text, count(*), sum("Suma de Arancel") FROM ingresos_gastos."12_Aranc_Preg_No_Cred" GROUP BY 1, 2 ORDER BY 1, 2

-- R103 | honorarios de profesores por hora (PH_HONOR) por periodo academico y unidad organica
SELECT "PERIODO_ACADEMICO"::text periodo, "UNIDAD_ORG" unidad_org, count(DISTINCT "RUT") profesores, count(*) pagos, sum("MONTO_BOLETA") monto_boleta, count(DISTINCT "NRC") nrc_distintos FROM ingresos_gastos."PH_HONOR" GROUP BY 1, 2 HAVING count(DISTINCT "RUT") >= 5 ORDER BY 1, 2

-- R104 | PH_HONOR: totales por periodo academico
SELECT "PERIODO_ACADEMICO"::text periodo, count(DISTINCT "RUT") profesores, count(*) pagos, sum("MONTO_BOLETA") monto_boleta, min("PERIODO_PAGO")::text primer_pago, max("PERIODO_PAGO")::text ultimo_pago FROM ingresos_gastos."PH_HONOR" GROUP BY 1 ORDER BY 1

-- R105 | VCM funcionarios carga 2: cargas, fechas de contrato (para saber si es foto o historia)
SELECT left(timestamp_carga::text, 10) carga, count(*) filas, count(DISTINCT rut) personas, min(fecha_inicio)::text inicio_min, max(fecha_inicio)::text inicio_max, min(fecha_termino)::text termino_min, max(fecha_termino)::text termino_max FROM vcm.sivcm_etl_funcionarios_carga_2_full GROUP BY 1 ORDER BY 1

-- R106 | VCM: academicos por facultad, tipo de contrato y jornada (ultima carga)
WITH u AS (SELECT max(timestamp_carga) t FROM vcm.sivcm_etl_funcionarios_carga_2_full) SELECT facultad, tipo_contrato, tipo_academico, joranda jornada, count(DISTINCT rut) personas, sum(CASE WHEN jce::text ~ '^[0-9]+([.,][0-9]+)?$' THEN replace(jce::text, ',', '.')::numeric END) jce FROM vcm.sivcm_etl_funcionarios_carga_2_full, u WHERE timestamp_carga = u.t GROUP BY 1, 2, 3, 4 HAVING count(DISTINCT rut) >= 5 ORDER BY 1, 2, 3, 4

-- R107 | VCM: valores de tipo de contrato, tipo academico, estamento y jornada (ultima carga)
WITH u AS (SELECT max(timestamp_carga) t FROM vcm.sivcm_etl_funcionarios_carga_2_full) SELECT tipo_contrato, tipo_academico, cod_estamento, cod_jornada, joranda, count(DISTINCT rut) personas FROM vcm.sivcm_etl_funcionarios_carga_2_full, u WHERE timestamp_carga = u.t GROUP BY 1, 2, 3, 4, 5 HAVING count(DISTINCT rut) >= 5 ORDER BY 6 DESC

-- R108 | formato de RUT (solo longitudes y si trae digito verificador; nunca el valor)
SELECT 'sigda' fuente, length(regexp_replace(upper(rut::text), '[^0-9K]', '', 'g')) largo, bool_or(rut::text LIKE '%-%') con_guion, count(DISTINCT rut) n FROM sigda.sigda_carga_academica_general_vw_full GROUP BY 1, 2 UNION ALL SELECT 'oferta', length(regexp_replace(upper(rut_persona::text), '[^0-9K]', '', 'g')), bool_or(rut_persona::text LIKE '%-%'), count(DISTINCT rut_persona) FROM banner.oferta_profesor_f GROUP BY 1, 2 UNION ALL SELECT 'vcm', length(regexp_replace(upper(rut::text), '[^0-9K]', '', 'g')), bool_or(rut::text LIKE '%-%'), count(DISTINCT rut) FROM vcm.sivcm_etl_funcionarios_carga_2_full GROUP BY 1, 2 UNION ALL SELECT 'ph_honor', length(regexp_replace(upper("RUT"::text), '[^0-9K]', '', 'g')), bool_or("RUT"::text LIKE '%-%'), count(DISTINCT "RUT") FROM ingresos_gastos."PH_HONOR" GROUP BY 1, 2 ORDER BY 1, 2

-- R109 | horas directas de la oferta por jornada SIGDA, cruzando sin digito verificador (2018-2021)
WITH s AS (SELECT left(periodo::text, 4) anio, regexp_replace(upper(rut::text), '[^0-9K]', '', 'g') r, min(nom_jornada) nom_jornada FROM sigda.sigda_carga_academica_general_vw_full GROUP BY 1, 2), o AS (SELECT left(periodo::text, 4) anio, regexp_replace(upper(rut_persona::text), '[^0-9K]', '', 'g') r, CASE WHEN horas_directas::text ~ '^[0-9]+([.,][0-9]+)?$' THEN replace(horas_directas::text, ',', '.')::numeric END h FROM banner.oferta_profesor_f WHERE left(periodo::text, 4) BETWEEN '2018' AND '2021') SELECT o.anio, coalesce(s.nom_jornada, s2.nom_jornada, '(sin cruce SIGDA)') jornada, count(DISTINCT o.r) docentes, sum(o.h) horas_directas FROM o LEFT JOIN s ON s.anio = o.anio AND s.r = o.r LEFT JOIN s s2 ON s.r IS NULL AND s2.anio = o.anio AND s2.r = left(o.r, length(o.r) - 1) GROUP BY 1, 2 HAVING count(DISTINCT o.r) >= 5 ORDER BY 1, 2

-- R110 | horas directas de la oferta por tipo de contrato VCM (ultima carga), cruzando con y sin digito
WITH u AS (SELECT max(timestamp_carga) t FROM vcm.sivcm_etl_funcionarios_carga_2_full), v AS (SELECT regexp_replace(upper(rut::text), '[^0-9K]', '', 'g') r, min(tipo_contrato) tipo_contrato, min(joranda) jornada FROM vcm.sivcm_etl_funcionarios_carga_2_full, u WHERE timestamp_carga = u.t GROUP BY 1), o AS (SELECT left(periodo::text, 4) anio, regexp_replace(upper(rut_persona::text), '[^0-9K]', '', 'g') r, CASE WHEN horas_directas::text ~ '^[0-9]+([.,][0-9]+)?$' THEN replace(horas_directas::text, ',', '.')::numeric END h FROM banner.oferta_profesor_f WHERE left(periodo::text, 4) >= '2024') SELECT o.anio, coalesce(v.tipo_contrato, v2.tipo_contrato, '(sin cruce VCM)') tipo_contrato, coalesce(v.jornada, v2.jornada) jornada, count(DISTINCT o.r) docentes, sum(o.h) horas_directas FROM o LEFT JOIN v ON v.r = o.r LEFT JOIN v v2 ON v.r IS NULL AND v2.r = left(o.r, length(o.r) - 1) GROUP BY 1, 2, 3 HAVING count(DISTINCT o.r) >= 5 ORDER BY 1, 2, 3

-- R111 | SIGDA: horas por academico sin duplicar filas (maximo por persona y periodo), por jornada
WITH p AS (SELECT periodo, rut, min(nom_jornada) nom_jornada, max(CASE WHEN hrs_disponibles::text ~ '^[0-9]+([.,][0-9]+)?$' THEN replace(hrs_disponibles::text, ',', '.')::numeric END) hrs, max(CASE WHEN docencia::text ~ '^[0-9]+([.,][0-9]+)?$' THEN replace(docencia::text, ',', '.')::numeric END) doc FROM sigda.sigda_carga_academica_general_vw_full GROUP BY 1, 2) SELECT periodo, nom_jornada, count(*) academicos, round(avg(hrs), 1) hrs_media, round(avg(doc), 1) docencia_media, round(percentile_cont(0.5) WITHIN GROUP (ORDER BY doc)::numeric, 1) docencia_mediana FROM p GROUP BY 1, 2 HAVING count(*) >= 5 ORDER BY 1, 2

-- R112 | encuesta (tabla corta): periodos y tipos
SELECT periodo, cod_tipo_encuesta, count(*) filas, sum(cantidad) respuestas FROM banner.ban_encuesta GROUP BY 1, 2 ORDER BY 1, 2

-- R113 | encuesta completa, solo periodos desde 202310: cobertura por periodo y tipo
SELECT periodo, cod_tipo_encuesta, tipo_encuesta, count(DISTINCT nrc) secciones, sum(cantidad) respuestas FROM banner.ban_encuesta_full WHERE periodo::text >= '202310' GROUP BY 1, 2, 3 ORDER BY 1, 2

-- R114 | encuesta ENC_TRA5: preguntas (desde 202310)
SELECT cod_area_pregunta, area_pregunta, cod_pregunta, left(pregunta::text, 160) pregunta, count(DISTINCT periodo) periodos, min(periodo) desde, max(periodo) hasta FROM banner.ban_encuesta_full WHERE cod_tipo_encuesta = 'ENC_TRA5' AND periodo::text >= '202310' GROUP BY 1, 2, 3, 4 ORDER BY 1, 3

-- R115 | beneficios economicos por carrera (tabla agregada)
SELECT * FROM ingresos_gastos.benef_econom ORDER BY 1
