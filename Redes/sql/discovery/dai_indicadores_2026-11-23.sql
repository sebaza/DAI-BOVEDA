-- Discovery of the official SIES indicators in dai_indicadores (read-only, aggregates only).
-- Plan: docs/superpowers/plans/2026-11-23-neural-historico-conciliable-etapa1.md, task 1.

-- R01 | relations in schema dai_indicadores
SELECT c.relname, c.relkind
FROM pg_class c
WHERE c.relnamespace = 'dai_indicadores'::regnamespace
  AND c.relkind IN ('v', 'm', 'r')
ORDER BY c.relname

-- R02 | columns of retention, enrollment and graduation relations
SELECT c.relname, string_agg(a.attname || ':' || format_type(a.atttypid, a.atttypmod), ', ' ORDER BY a.attnum) AS columnas
FROM pg_class c
JOIN pg_attribute a ON a.attrelid = c.oid AND a.attnum > 0 AND NOT a.attisdropped
WHERE c.relnamespace = 'dai_indicadores'::regnamespace
  AND c.relkind IN ('v', 'm', 'r')
  AND (c.relname ILIKE '%reten%' OR c.relname ILIKE '%matric%' OR c.relname ILIKE '%titul%' OR c.relname ILIKE '%oportun%')
GROUP BY c.relname
ORDER BY c.relname

-- R03 | UCN retention level labels
SELECT nivel_global, nivel, subnivel, count(*) AS filas, sum(cohorte_n) AS n
FROM dai_indicadores.mv_retencion_carrera
WHERE cod_inst = '91' AND cohorte BETWEEN 2022 AND 2025
GROUP BY 1, 2, 3
ORDER BY 1, 2, 3

-- R04 | UCN pregrado first-year retention by cohort (program view summed vs institution view)
SELECT r.cohorte, sum(r.cohorte_n) AS cohorte_n, sum(r.retenidos_1) AS retenidos_1,
       round(100.0 * sum(r.retenidos_1) / nullif(sum(r.cohorte_n), 0), 2) AS pct,
       count(DISTINCT r.cod_carrera) AS carreras
FROM dai_indicadores.mv_retencion_carrera r
WHERE r.cod_inst = '91' AND r.nivel_global = 'Pregrado' AND r.cohorte BETWEEN 2014 AND 2025
GROUP BY r.cohorte
ORDER BY r.cohorte

-- R05 | UCN institution retention view
SELECT cohorte, cohorte_n, retenidos_1, round(100.0 * retenidos_1 / nullif(cohorte_n, 0), 2) AS pct
FROM dai_indicadores.mv_retencion_inst
WHERE cod_inst = '91' AND cohorte BETWEEN 2014 AND 2025
ORDER BY cohorte

-- R06 | UCN pregrado enrollment by year
SELECT cat_periodo, sum(matriculados) AS matriculados, sum(matricula_primer_anio) AS primer_anio, count(DISTINCT cod_carrera) AS carreras
FROM dai_indicadores.mv_matricula_carrera
WHERE cod_inst = '91' AND nivel_global = 'Pregrado'
GROUP BY cat_periodo
ORDER BY cat_periodo

-- R07 | UCN pregrado timely graduation by cohort
SELECT cohorte, min(anio_oportuno) AS anio_min, max(anio_oportuno) AS anio_max, sum(cohorte_n) AS cohorte_n,
       sum(titulados_oportunos) AS oportunos, sum(titulados_total) AS titulados,
       min(dur_anios) AS dur_min, max(dur_anios) AS dur_max
FROM dai_indicadores.mv_titulacion_oportuna_carrera
WHERE cod_inst = '91' AND nivel_global = 'Pregrado'
GROUP BY cohorte
ORDER BY cohorte

-- R08 | sample of UCN pregrado program codes in SIES
SELECT cod_carrera, nomb_carrera, count(*) AS filas
FROM dai_indicadores.mv_retencion_carrera
WHERE cod_inst = '91' AND nivel_global = 'Pregrado' AND cohorte = 2019
GROUP BY 1, 2
ORDER BY 2
LIMIT 15

-- R09 | timely graduation definition (view text, head)
SELECT substr(pg_get_viewdef('dai_indicadores.mv_titulacion_oportuna_carrera'::regclass), 1, 3500) AS def

-- R10 | Banner-to-SIES program mapping table in the warehouse
SELECT count(*) AS filas, count(DISTINCT cod_banner) AS banner, count(DISTINCT codigo_sies) AS sies,
       min(codigo_sies) AS ejemplo_min, max(codigo_sies) AS ejemplo_max
FROM common.programa_catalogos_d

-- R11 | mapping sample for known programs
SELECT cod_banner, codigo_sies, count(*) AS catalogos
FROM common.programa_catalogos_d
WHERE cod_banner::text IN ('8616', '8613', '8373', '8376', '8516', '8633')
GROUP BY 1, 2
ORDER BY 1, 2

-- R12 | UCN pregrado sede labels in the SIES program views
SELECT region_sede, count(DISTINCT cod_carrera) AS carreras, sum(cohorte_n) AS n
FROM dai_indicadores.mv_retencion_carrera
WHERE cod_inst = '91' AND nivel_global = 'Pregrado'
GROUP BY 1
ORDER BY 1
