-- Registra el módulo DAI Simulador en la Bóveda (lista de módulos que el lobby y las listas de acceso conocen).
--
-- NO da acceso a nadie: sin filas en boveda.accesos_modulo el módulo falla cerrado (los administradores globales abren todo módulo activo, como
-- en los demás módulos). El acceso se otorga con `python scripts/boveda_accesos.py dar-acceso simulador <correo> lector`.
-- Idempotente: se puede ejecutar más de una vez. Requiere haber aplicado 001_boveda_access.sql.

INSERT INTO boveda.modulos (id, nombre, descripcion, activo)
VALUES (
    'simulador',
    'DAI Simulador',
    'Simulación de decisiones institucionales (vacantes de admisión)',
    true
)
ON CONFLICT (id) DO NOTHING;
