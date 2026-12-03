-- Escenarios guardados y auditoría de ejecuciones de DAI Simulador (Quantum).
--
-- `simulador_escenario`: un escenario por fila, con los parámetros completos (`parametros`, jsonb), las versiones de datos y
-- de motor con que se guardó y la semilla, de modo que se pueda reproducir. Los no archivados los ve cualquier usuario del
-- módulo; los archivados solo su autor y los administradores (lo aplica el repositorio). `origen_id` enlaza una copia con
-- el escenario del que se duplicó.
-- `simulador_ejecucion`: una fila por ejecución entregada (quién, huella de escenario + datos + motor, cuándo). Si no se
-- puede escribir, la ejecución no se entrega (falla cerrado en el repositorio).
-- Permisos de `boveda_app`: sin DELETE (se archiva, no se borra; la auditoría no se edita). No hace nada si el rol no
-- existe (desarrollo con superusuario). Requiere 001_boveda_access.sql.
-- Idempotente: se puede ejecutar más de una vez.

CREATE TABLE IF NOT EXISTS boveda.simulador_escenario (
    id            uuid        PRIMARY KEY DEFAULT gen_random_uuid(),
    nombre        text        NOT NULL,
    descripcion   text,
    -- Minúsculas: la comparación de autoría no depende de cómo Google devuelve el correo.
    autor_correo  text        NOT NULL,
    creado        timestamptz NOT NULL DEFAULT now(),
    modificado    timestamptz NOT NULL DEFAULT now(),
    archivado     boolean     NOT NULL DEFAULT false,
    parametros    jsonb       NOT NULL,
    version_datos text        NOT NULL,
    version_motor text        NOT NULL,
    semilla       bigint      NOT NULL,
    realizaciones int         NOT NULL,
    origen_id     uuid        REFERENCES boveda.simulador_escenario (id)
);

CREATE TABLE IF NOT EXISTS boveda.simulador_ejecucion (
    id            bigserial   PRIMARY KEY,
    correo        text        NOT NULL,
    huella        text        NOT NULL,
    version_datos text        NOT NULL,
    escenario_id  uuid,
    cuando        timestamptz NOT NULL DEFAULT now()
);

DO $grants$
BEGIN
    IF EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'boveda_app') THEN
        GRANT USAGE ON SCHEMA boveda TO boveda_app;
        GRANT SELECT, INSERT, UPDATE ON TABLE boveda.simulador_escenario TO boveda_app;
        GRANT INSERT ON TABLE boveda.simulador_ejecucion TO boveda_app;
        GRANT USAGE ON SEQUENCE boveda.simulador_ejecucion_id_seq TO boveda_app;
    END IF;
END
$grants$;
