-- DAI Neural 036: block "generaciones" (outcome of every entry cohort, section 1 of "Histórico") of neural_mart.vista_historica.
-- Widens the CHECK on the block name; the table keeps its shape (one row per block and filter, content as JSON).
-- AGGREGATES ONLY: no person key, no row-level data. Idempotent: safe to run more than once.
ALTER TABLE neural_mart.vista_historica DROP CONSTRAINT IF EXISTS vista_historica_bloque_check;
ALTER TABLE neural_mart.vista_historica
    ADD CONSTRAINT vista_historica_bloque_check CHECK (bloque IN (
        'meta', 'trayectoria', 'generaciones', 'semestres', 'siguieron', 'por_facultad', 'eliminados', 'alcance',
        'perfil_ingreso', 'primer_semestre', 'ramos_reprobados', 'ramos_esperado', 'cuellos_botella',
        'semestre_malla', 'causales_programa', 'tiempo_egreso', 'senales', 'esperar_semestre'));
