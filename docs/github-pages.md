# Publicación en GitHub Pages (modo `pages`)

El Termómetro Institucional puede publicarse como sitio estático de **solo lectura**. En ese
modo no hay backend FastAPI, ni Google, ni herramientas de administración: los datos salen de
la API institucional **wh-api** (`GET /percepcion/*`) y el acceso es por clave (PIN).

El modo local (backend FastAPI + login de Google + Curación) no cambia.

> Para cualquier cambio de un módulo, siga la lista de `docs/pages-paridad.md`: todo debe funcionar en local y en Pages.

## Variables de entorno (se leen al compilar)

| Variable | Valor | Para qué |
| --- | --- | --- |
| `NEXT_PUBLIC_MODO` | `pages` | Activa el modo Pages. `npm run build:pages` ya la fija; sin ella el build es el modo local. |
| `NEXT_PUBLIC_API_BASE_URL` | URL de wh-api, sin `/` final | Base de `/percepcion/acceso` y `/percepcion/*`. |
| `NEXT_PUBLIC_BASE_PATH` | `/nombre-del-repo` (o vacío) | Sub-ruta de Pages. Configura `basePath` y `assetPrefix`. Debe empezar con `/`. |

Variables solo del script `build:pages`:

| Variable | Para qué |
| --- | --- |
| `PAGES_PERMITIR_LOCAL=1` | Permite compilar con una API en `localhost` / `http` (solo pruebas). Sin esto el script **se niega** a compilar si la URL está vacía, no es https o apunta a localhost / 127.0.0.1 / ::1. |
| `PAGES_FEEDBACK_URL` | URL externa del formulario de retroalimentación. Si no se define, el script **fuerza vacío** `NEXT_PUBLIC_PERCEPCION_FEEDBACK_URL`, para que nada de `frontend/.env.local` se filtre al sitio público. |

El script imprime solo el origen de la API efectiva.

Son `NEXT_PUBLIC_*`: quedan escritas en el JavaScript publicado. Nunca pongas secretos ahí.

## Compilar

```bash
cd frontend
NEXT_PUBLIC_API_BASE_URL=https://api.ejemplo.cl NEXT_PUBLIC_BASE_PATH=/boveda npm run build:pages
```

En Git Bash de Windows, antepón `MSYS_NO_PATHCONV=1` (si no, `/boveda` se convierte en una ruta de disco).

El resultado es una **carpeta estática** `frontend/out/` (HTML, JS y CSS). Se sirve tal cual desde
cualquier hosting estático; no hay servidor Node. El workflow «Publicar en GitHub Pages»
(`.github/workflows/pages.yml`) la compila y publica al llegar cambios a `main`, si pasan las pruebas (`pruebas.yml`).

## CORS en wh-api

El navegador llama a wh-api desde otro origen, así que el **origen de Pages** (por ejemplo
`https://usuario.github.io`, sin ruta) debe estar en `CORS_ORIGINS` de wh-api. Sin eso, todo
fallará como "error de red".

## Cabeceras de seguridad

Pages no permite cabeceras propias, así que el build agrega por `<meta>` un
`Content-Security-Policy` (`connect-src` = el origen de `NEXT_PUBLIC_API_BASE_URL`; scripts de
jsDelivr para ECharts; Google Fonts) y `referrer`. `script-src` y `style-src` llevan
`'unsafe-inline'` porque la exportación estática de Next incrusta scripts de arranque y los
componentes usan `style`. `frame-ancestors` **no** puede fijarse desde `<meta>` (el navegador lo
ignora): no hay protección contra incrustación (clickjacking) en Pages.

## Qué incluye y qué no

- Acceso: pantalla de clave -> `POST /percepcion/acceso`. El token (Bearer) vive en `sessionStorage`
  junto con su vencimiento; al vencer, o ante un 401/403 de cualquier consulta (en Neural, solo ante un 401), se borra y vuelve
  la pantalla de clave. "Salir" lo borra a mano. No se usan cookies.
- Rutas: `/` es el recibidor (un compartimento por módulo, de la lista `MODULOS_PAGES` en
  `PaginaPages.tsx`; la clave abre todos) y `/percepcion/` es el Termómetro. Ambas piden la clave.
- Pestañas visibles: Resumen, Alertas, Comparar y Conversación.
- Excluido (y fuera del bundle): Curación (calidad, revisión, temas, subtemas), Simulación,
  administración de marcas de contexto (crear/editar/borrar eventos), login de Google, dev-login y
  la regeneración del resumen semanal (`forzar`, que wh-api rechaza con 403).
- Piso de privacidad: wh-api oculta el detalle de celdas con pocos comentarios o menciones
  (`detalle_suprimido`); la interfaz lo muestra como "detalle oculto" en vez de números.

## DAI Neural en Pages

DAI Neural se publica en el sitio con el mismo acceso por clave (PIN), también de solo lectura.

### Qué se publica

- Respuestas **ya calculadas** de la Bóveda local, guardadas en el warehouse en las tablas
  `percepcion.neural_respuesta` (una fila por ruta y filtros) y `percepcion.neural_publicacion`
  (fecha y tamaño de la última publicación). Son equivalentes en JSON a las del modo local, no
  idénticas byte a byte (Postgres normaliza el orden de las claves).
- wh-api las lee con el mismo PIN (`GET /neural/*`, solo lectura). Solo se guardan las respuestas
  agregadas de las rutas públicas; además, el exportador revisa las claves (no los valores) de cada
  respuesta y aborta si encuentra alguna de identidad.
- Una combinación de filtros que no se exportó responde 404 y el sitio lo indica. Traslados se
  limita a rangos de años fijos (todo el período, últimos 10 y últimos 5 años).
- La declaración de confidencialidad se acepta solo en el navegador (`sessionStorage`); en Pages
  no queda registrada.

### Publicar los datos

El exportador es `scripts/publicar_warehouse_neural.py`. Los valores entre `<...>` son
marcadores: no escribas credenciales reales en la documentación ni en el historial.

```bash
cd backend
# 1) Prueba en seco: recolecta y revisa, no escribe nada
.venv/Scripts/python.exe ../scripts/publicar_warehouse_neural.py \
  --origen "postgresql+psycopg://<usuario>:<clave>@localhost:<puerto>/<base_neural>?options=-csearch_path%3Dneural_mart,neural_core,neural_meta" \
  --dry-run

# 2) Publicación real
.venv/Scripts/python.exe ../scripts/publicar_warehouse_neural.py \
  --origen "postgresql+psycopg://<usuario>:<clave>@localhost:<puerto>/<base_neural>?options=-csearch_path%3Dneural_mart,neural_core,neural_meta" \
  --destino "postgresql+psycopg://<usuario>:<clave>@<host_warehouse>:<puerto>/<base_warehouse>"
```

- `--origen`: URL de la base local de Neural, con `search_path` `neural_mart,neural_core,neural_meta`.
  También se puede dar con `NEURAL_DATABASE_URL`.
- `--destino`: URL del warehouse. También se puede dar con `NEURAL_WH_DATABASE_URL`.
- El script no imprime URLs ni credenciales. Rechaza origen y destino iguales.
- La escritura es una sola transacción: si algo falla, queda la publicación anterior.
- Al terminar imprime la cantidad de respuestas y de roles a los que copió permisos.
- Repite el comando después de cada corrida del pipeline de Neural.

**Bloqueos antes de reemplazar lo publicado** (Neural y Simulador). El exportador termina con código 1 y no publica nada si:

| Motivo | Qué hacer | Para continuar igual |
|---|---|---|
| Hay cambios sin commit en `backend/app`, `backend/sql` o `scripts`, o faltan commits de `origin/main` en esas carpetas | Actualiza la rama desde `origin/main` | `--permitir-codigo-distinto` |
| No se pudo consultar GitHub (`git fetch`) | Revisa la conexión | `--permitir-codigo-distinto` |
| Solo Simulador: el motor de Quantum es distinto del de `origin/main` | Fusiona primero a `main` y espera a Pages | `--permitir-codigo-distinto` |
| Alguna respuesta dice `disponible: false` | Termina de construir los datos (marts) | `--permitir-datos-incompletos` |
| Solo Neural: hay más de 10 % menos respuestas que las publicadas | Revisa qué filtros o programas faltan | `--permitir-datos-incompletos` |
| Solo Simulador: la `version_datos` es más antigua que la publicada, o falta una ruta ya publicada | Publica desde la base al día | `--permitir-datos-incompletos` |

Con `--dry-run`, los problemas de código son solo avisos, una respuesta `disponible: false` igual termina con código 1 y las
comparaciones con lo ya publicado no se hacen, porque no se consulta el destino.

Al compilar el frontend desde Git Bash de Windows, antepón `MSYS_NO_PATHCONV=1` a `npm run build:pages`
(ver «Compilar»).

### Orden de despliegue (obligatorio)

1. **Publicar los datos** (comando anterior).
2. **Desplegar wh-api** con la ruta `/neural`.
3. **Subir el frontend** (push a Pages).

Si el frontend queda en línea antes que wh-api, wh-api responde 403 a `/neural/*` y Neural no
carga. Datos antes que wh-api no causa problemas. Si wh-api corre sin datos o sin permiso de lectura
sobre las tablas, Neural muestra «Los datos de DAI Neural aún no están publicados.».

### Verificación posterior

- La salida del exportador muestra una cantidad de roles con permisos copiados distinta de cero.
- El rol que usa wh-api puede hacer `SELECT` sobre `percepcion.neural_respuesta` y
  `percepcion.neural_publicacion`.
- `GET /neural/publicacion` con un token del PIN (`Authorization: Bearer ...`) responde 200 con la
  fecha y la cantidad de respuestas.
- En el sitio, Neural carga y muestra «Datos publicados el …».
- Prueba una combinación no publicada a propósito: debe mostrar «Esta combinación no está
  publicada en el sitio».

## DAI Simulador en Pages

DAI Simulador (Vacantes) se publica con el mismo acceso por clave (PIN), de solo lectura. DAI Quantum se publica solo como el paquete JSON de insumos de su motor (`GET /simulador/quantum/paquete`, D137): el navegador
calcula con el mismo motor Python; no hay escenarios guardados ni auditoría de servidor en Pages.

### Qué se publica

- La respuesta **ya calculada** de `GET /simulador/vacantes` de la Bóveda local, guardada en el
  warehouse en `percepcion.simulador_respuesta` (una fila: ruta `/simulador/vacantes`, consulta
  vacía) y `percepcion.simulador_publicacion` (fecha y tamaño de la última publicación).
- wh-api la lee con el mismo PIN (`GET /simulador/vacantes`, solo lectura). El exportador revisa las
  claves (no los valores) y aborta si encuentra alguna de identidad.
- Con la misma corrida se guarda la respuesta de `GET /simulador/quantum/paquete` (ruta `/simulador/quantum/paquete`, consulta vacía): los insumos de la versión de datos vigente de Quantum, con la misma revisión de claves de identidad.
- Las tablas reciben los mismos permisos `SELECT` que `percepcion.percepcion_hecho_diario`.

### Publicar los datos

El exportador es `scripts/publicar_warehouse_simulador.py`. Los valores entre `<...>` son
marcadores: no escribas credenciales reales en la documentación ni en el historial.

```bash
cd backend
# 1) Prueba en seco: recolecta y revisa, no escribe nada
.venv/Scripts/python.exe ../scripts/publicar_warehouse_simulador.py \
  --origen "postgresql+psycopg://<usuario>:<clave>@localhost:<puerto>/<base_neural>?options=-csearch_path%3Dneural_mart,neural_core,neural_meta" \
  --con-costos --dry-run

# 2) Publicación real
.venv/Scripts/python.exe ../scripts/publicar_warehouse_simulador.py \
  --origen "postgresql+psycopg://<usuario>:<clave>@localhost:<puerto>/<base_neural>?options=-csearch_path%3Dneural_mart,neural_core,neural_meta" \
  --con-costos --destino "postgresql+psycopg://<usuario>:<clave>@<host_warehouse>:<puerto>/<base_warehouse>"
```

- `--origen`: URL de la base local que tiene el mart `simulador_vacantes` (la misma de Neural). También
  se puede dar con `SIMULADOR_DATABASE_URL` (o, si no existe, `NEURAL_DATABASE_URL`).
- `--destino`: URL del warehouse. También se puede dar con `SIMULADOR_WH_DATABASE_URL`.
- `--esquema`: esquema de destino (por defecto `percepcion`).
- El script no imprime URLs ni credenciales. Rechaza origen y destino iguales.
- La escritura es una sola transacción (DDL `backend/sql/011_simulador_publicacion_warehouse.sql`,
  permisos, borrado e inserción): si algo falla, queda la publicación anterior.
- Repite el comando después de cada corrida de `python -m evaluation.simulador_vacantes` (Redes).
- Tiene los mismos bloqueos que el exportador de Neural (ver «Bloqueos antes de reemplazar lo publicado»).
- **Si cambió el motor de Quantum** (`VERSION_MOTOR`): fusiona a `main`, espera a que termine el workflow de Pages y publica
  enseguida. Entre ambos pasos, Pages rechaza el paquete anterior.

### Orden de despliegue (obligatorio)

1. **Publicar los datos** (comando anterior).
2. **Desplegar wh-api** con la ruta `/simulador/vacantes`: merge a `main` (Jenkins despliega `main`).
3. **Subir el frontend** (push a Pages).

Si el frontend queda en línea antes que wh-api, wh-api responde 403 a `/simulador/vacantes` y el
simulador muestra «Tu cuenta no tiene acceso a DAI Simulador.». Datos antes que wh-api no causa problemas.

### Verificación posterior

- La salida del exportador muestra una cantidad de roles con permisos copiados distinta de cero.
- El rol que usa wh-api puede hacer `SELECT` sobre `percepcion.simulador_respuesta` y
  `percepcion.simulador_publicacion`.
- `GET /simulador/vacantes` con un token del PIN (`Authorization: Bearer ...`) responde 200 con el
  JSON de Vacantes (`disponible: true`).
- En el sitio, DAI Simulador carga Vacantes sin mensaje de error.

### DAI Quantum en Pages

La pestaña «Escenarios» funciona en Pages con las palancas en vivo, sin servidor de cálculo (D137): el navegador corre el **mismo motor Python** del backend.

**Cómo corre.** Un Web Worker (`frontend/src/workers/quantumMotor.worker.ts`) carga [Pyodide](https://pyodide.org) 0.28.3 desde jsDelivr (versión fija), instala `numpy` y `pydantic`, escribe en su sistema de archivos virtual los módulos de `frontend/public/quantum-py/` y arma los insumos con `serializacion.insumos_de_json`. Después responde `base`, `ejecutar`, `validacion` y las exportaciones CSV/JSON llamando a `nucleo`; el protocolo está en `frontend/src/lib/quantumMotorProtocolo.ts` (si llegan varias `ejecutar` mientras se calcula una, solo corre la más nueva). La primera visita muestra «Preparando el motor en su navegador…» (unos 2 s de descarga más ~3,5 s del primer cálculo con 500 realizaciones; mover una palanca después tarda ~1,7 s).

**Fuentes Python.** `frontend/scripts/copiar-quantum-py.mjs` copia a `frontend/public/quantum-py/` (no se versiona) solo los módulos del núcleo sin base de datos, con un `manifest.json` y un hash que invalida la caché del navegador. Corre solo antes de `npm run dev`, `npm run build` y `npm run build:pages`. Nunca copia `servicio.py` ni `escenarios.py`; la prueba `src/lib/__pruebas__/quantumPy.test.ts` (`npm run test:lib`) falla si un módulo copiado importa algo que no se copia o una biblioteca fuera de la estándar, numpy y pydantic. Si el núcleo del backend agrega un módulo, súmelo a `ARCHIVOS` en `frontend/scripts/quantumPy.cjs`.

**Datos.** El navegador baja `GET ${NEXT_PUBLIC_API_BASE_URL}/simulador/quantum/paquete` de wh-api con el token del PIN (igual que `/simulador/vacantes`; ~2,4 MB, con `ETag`, así que las visitas siguientes revalidan por la caché normal del navegador). Si el paquete es de otra versión del motor, el sitio muestra «El paquete de datos no corresponde a esta versión del motor.»: hay que volver a publicar los datos con el motor vigente.

**Escenarios guardados.** Viven en `localStorage` del navegador (clave `boveda-dai-quantum-escenarios-v1`), con autor «Este navegador»; cada persona edita y archiva los suyos. Para compartirlos están «Exportar escenarios» e «Importar escenarios» (archivo JSON). Un escenario guardado con otra versión de datos se calcula con la vigente y la pantalla lo avisa.

**Vista «Campus» (D143).** Los modelos 3D son archivos propios del sitio (`/campus/antofagasta.glb`, 4,3 MB, y `/campus/coquimbo.glb`, 1,5 MB) y three.js va en el build: no usan la CDN ni cambian la CSP. Se descargan solo cuando la sección se acerca a la pantalla, y solo las sedes que se muestran (al abrir, las dos). Las cifras las calcula el motor del navegador: no hay datos nuevos que publicar ni rutas nuevas en wh-api. Verificación: en DAI Simulador, pestaña «Campus», el mapa muestra las columnas de las dos sedes y cambian al mover una variable. Si el paquete lleva costos (D145), la medida dice «Ingreso y costo» y aparece «Ver investigación aparte»; si no, dice «Ingreso por arancel». Por facultad o por unidad (D146): se agrupa en el navegador con las mismas carreras, sin datos ni rutas nuevas. Abre en «Ingreso y costo» y muestra el cambio del margen en M$ y en porcentaje (D148): lo calcula el navegador, así que basta subir el frontend.

**CSP.** Se agregaron `'wasm-unsafe-eval'` en `script-src` (WebAssembly de Pyodide), `https://cdn.jsdelivr.net` en `connect-src` (`.wasm`, índice y ruedas de numpy/pydantic) y `worker-src 'self'` (el worker es un archivo propio del build). Detalle en `cspPages()` de `frontend/src/app/layout.tsx`.

**Referencia con crecimiento y total oficial (D149).** Subir solo el frontend muestra la referencia con crecimiento de ingresos y las frases nuevas de los gráficos (el motor sigue en 1.9.0 y calcula la referencia en el navegador). El total oficial de la UCN exige datos nuevos: ejecute `python -m evaluation.quantum_documento --solo-oficial <versión>` (en `Redes/`) y después, con la rama ya integrada en `main` (el publicador rechaza un motor distinto del de `main`), vuelva a publicar el paquete del Simulador; mientras tanto la página avisa que los rombos oficiales no son el total.

**Por qué cambia (D150).** Subir solo el frontend muestra la sección «Por qué cambia» con el aporte de cada variable: el navegador calcula las contribuciones con el mismo núcleo (el motor sigue en 1.9.0), así que no hay que volver a publicar el paquete ni desplegar `wh-api`.

**Salud financiera de la UCN y variables AFD y FBD (D151).** El panel «Salud financiera de la UCN» y las dos variables nuevas necesitan los totales de la planilla «Análisis de Ingresos y Costos» (`meta.institucional` de `neural_mart.quantum_costos`), que viajan solo con los costos. Orden: (1) integrar la rama en `main` (el publicador rechaza un motor distinto del de `main`) y actualizar la carpeta local; (2) cargar los totales en la versión de costos ya publicada: `python -m evaluation.quantum_costos --solo-institucional` (en `Redes/`; sin versión toma la última; solo lee `--fuente` y actualiza una clave de la fila `meta`; imprime la versión y los años, no los montos); (3) reiniciar el backend local (guarda en memoria cada versión); (4) volver a publicar el paquete del Simulador **con `--con-costos`**; (5) subir el frontend. No hay que desplegar `wh-api`. Sin el paso 2 o sin `--con-costos` el panel queda oculto y las variables no se ofrecen. Verificación en Pages: en la pestaña «Finanzas» (D152; en D151 el panel estaba en «Escenarios») aparece «Salud financiera de la UCN» bajo la cadena y la tabla por facultad, con dos años de referencia, y en la UCN las variables «Aporte Fiscal Directo (AFD)» y «Fondo Basal por Desempeño (FBD)»; las cifras coinciden con las de local para el mismo escenario.

**Pestaña «Finanzas» (D152).** Une el ingreso por arancel, el margen de docencia y el resultado de toda la UCN con el mismo escenario. No hay ruta, dato ni paquete nuevo: basta subir el frontend, porque los costos y los totales de la planilla ya están publicados con `--con-costos` (D151). Sin ellos la pestaña muestra un aviso neutro en vez de la cadena. Verificación en Pages: la tercera pestaña «Finanzas» muestra la cascada del ingreso al resultado, la tabla por facultad y «Salud financiera de la UCN»; el resumen trae la tarjeta «Resultado UCN», y las cifras coinciden con las de local para el mismo escenario.

**«Qué cambia con el escenario» (D153).** Tarjeta de la pestaña «Finanzas» con dos gráficos de la diferencia con la base: el cambio por año y qué variable mueve el resultado. No hay ruta, dato ni paquete nuevo y no hay que desplegar `wh-api`: basta subir el frontend. Verificación en Pages: en «Finanzas», antes de la cascada (desde D155, después de ella), aparece «Qué cambia con el escenario»; con un escenario movido muestra las dos secciones y las cifras coinciden con las de local para el mismo escenario y el mismo año de referencia; sin cambios pide mover una variable en «Escenarios».

**Lectura para quien lo ve por primera vez (D154).** Reordena y rotula lo que ya hay en «Escenarios», «Finanzas» y «Campus» (tarjetas del resumen, frases de lectura, leyendas, la sección «El recorrido de una generación»). No hay ruta, dato ni paquete nuevo y no hay que desplegar `wh-api`: basta subir el frontend. Verificación en Pages: en «Escenarios», al final, la sección «El recorrido de una generación» con su frase visible y el selector «Cantidades» / «Porcentajes»; las dos tarjetas se titulan «Cuántos siguen y cuántos salen en cada semestre» y «Cuánto paga esa generación y quién lo paga»; a 390 px de ancho ninguno de los dos dibujos se desplaza de lado; y las cifras coinciden con las de local para el mismo escenario.

**Orden del tablero (D155).** Reordena y compacta lo que ya hay: «Por qué cambia» justo bajo el resumen, «Finanzas» de las cifras completas a lo que cambia, un gráfico nuevo «Ingresos y costos por año (M$)» en «Salud financiera de la UCN» y la tabla «Ingreso, costo y margen por facultad». No hay ruta, dato ni paquete nuevo y no hay que desplegar `wh-api`: basta subir el frontend. Verificación en Pages, con la clave: (1) en las tres pestañas, «Por qué cambia» está justo bajo el resumen, con la frase y la lista «variable · efecto», y «Ver el paso a paso» cerrado, que sigue como lo dejó mientras mueve variables; (2) en «Escenarios», las dos tarjetas de arriba tienen la misma altura sin hueco, con los ejes alineados abajo, el selector «Base | Escenario» junto al título y, debajo de ambas, la definición de la base y «Cómo leer estos gráficos»; (3) en «Finanzas», el orden es referencia y año, «Salud financiera de la UCN» (con «Ingresos y costos por año (M$)» a la izquierda de «Resultado por año» en pantalla ancha), la cascada, «Qué cambia con el escenario» y la tabla por facultad; con un escenario movido, la tabla muestra base y escenario de cada medida, y sin cambios, una sola columna; (4) «Describir un escenario» empieza cerrado; (5) a 390 px de ancho nada se desplaza de lado salvo las tablas; y (6) las cifras coinciden con las de local para el mismo escenario y el mismo año de referencia.

**Cascada con una sola barra por paso (D156).** En «Finanzas», «Del ingreso por arancel al resultado de la UCN» muestra la base en gris y solo el cambio en color, con la suma al lado. No hay ruta, dato ni paquete nuevo: basta subir el frontend. Verificación en Pages: al mover una variable, cada paso tiene una sola barra y los pasos que no cambian quedan solo en gris con su monto.

**Orden de despliegue.** (1) Publicar los datos con `scripts/publicar_warehouse_simulador.py` (guarda también el paquete de Quantum); (2) desplegar wh-api con la ruta `/simulador/quantum/paquete`; (3) subir el frontend. Con el frontend antes que wh-api, «Escenarios» muestra «Los datos de DAI Quantum aún no están publicados para este módulo.» (404) o «Tu cuenta no tiene acceso a DAI Simulador.» (403).

**Costo, margen e investigación (D142 y D145).** La DAI autorizó el 15-12-2026 mostrarlos en Pages. El publicador los incluye **solo con `--con-costos`**; sin esa opción el paquete no los lleva y el sitio los oculta.

- **Qué se publica:** costo directo por carrera (planta, honorarios por hora, otros y la parte de investigación) y los totales sin asignar. Son agregados: ninguna persona ni sueldo.
- **Quién lo ve:** toda persona con el PIN. También puede descargar el paquete con las cifras por carrera.
- **Comprobar antes de escribir:** la salida dice `Costs per program: INCLUDED`. Si la base local no tiene costos, no se publica nada.
- **Quitarlos:** publicar de nuevo sin `--con-costos`. No hace falta cambiar `wh-api` ni el frontend.

**Conteos de menos de 10 estudiantes.** El publicador los suma a otros antes de publicar (`scripts/_agrupar_simulador.py`) y se niega si queda un conteo directo de 1 a 9. No tiene opción para apagarlo y no cambia la base ni la Bóveda local.

- **Alcance:** reduce la exposición directa de grupos chicos; no es una anonimización completa. Las tasas se publican exactas y pueden permitir estimaciones. El paquete sigue detrás del PIN.
- **Qué cambia en Pages:** las carreras que hoy tienen menos de 10 estudiantes o ingresos aparecen dentro de «Otras carreras», y los semestres y años con menos de 10 se suman a otros sin cambiar los totales de la UCN. Las cifras de Pages difieren levemente de las locales.
- **Qué no se publica:** egresos y salidas por carrera y año, insumos de la validación, perfil de quienes entran por vacantes y la respuesta antigua de Vacantes.
- **Vacantes:** se mantienen todos los pasos. Un paso de 5 es un cambio hipotético de cupos, no un conteo de estudiantes. Las carreras que pasan a «Otras carreras» no tienen esta variable.
- **Comprobar:** la salida dice `No direct count under 10 left`.

**Estudiantes por profesor de planta (D158).** El motor no cambia (sigue en 1.10.0): el indicador viaja en los datos de costos. Orden: (1) cargar la planta en la base local (`python -m evaluation.quantum_docentes --extraer RUTA.xlsx` y luego `--cargar`, en `Redes/`) y reiniciar el backend local; (2) fusionar y esperar a que Pages publique el frontend; (3) publicar los datos con `--con-costos`. En otro orden nada se rompe: Pages sigue funcionando y solo oculta el indicador hasta que lleguen los datos. No hay que desplegar `wh-api`.

**Estudiantes por profesor en el mapa (D159).** Es solo frontend: los datos ya llegaron con D158. Basta fusionar y esperar a que Pages publique el frontend; no hay que publicar datos ni desplegar `wh-api`. Si el paquete publicado no trae planta, la opción no aparece y el resto se ve como siempre.

**Carreras nuevas (D147, motor 1.9.0).** El paquete cambia de versión: hay que volver a publicarlo, con `--con-costos` si los costos ya están en Pages, y subir el frontend. Mientras solo esté una de las dos partes, Pages muestra «El paquete de datos no corresponde a esta versión del motor.», así que conviene hacerlas seguidas. Se publica desde una carpeta que ya tenga el motor 1.9.0.

**Matrícula registrada (D157, motor 1.10.0).** Cambian el motor y los datos. Orden: (1) cargar la versión nueva en la base local (`python -m evaluation.quantum_matricula --cargar VERSION`, en `Redes/`) y reiniciar el backend local; (2) fusionar a `main` y esperar a que Pages termine; (3) publicar el paquete enseguida desde una carpeta con el motor 1.10.0, con `--con-costos`. Entre (2) y (3) Pages muestra «El paquete de datos no corresponde a esta versión del motor.». No hay que desplegar `wh-api`. Verificación: matrícula 2026 = 12.159 en la UCN, 712 en Derecho Antofagasta y 761 en Derecho Coquimbo.

**Escenario desde texto (D144).** El cuadro «Describir un escenario» funciona en Pages con `wh-api` como intermediario: la clave de la IA vive solo en ese servidor.

| Paso | Dónde | Qué ocurre |
|---|---|---|
| 1 | Navegador | `GET /simulador/quantum/asistente` dice si está disponible. Ante cualquier falla, el cuadro no aparece y la página sigue igual |
| 2 | Navegador (Pyodide) | `sugerencias.py` arma la vista, los textos y la propuesta vigente |
| 3 | `wh-api` | `POST /simulador/quantum/asistente/consulta` agrega las instrucciones publicadas y la clave, aplica los límites y llama a la IA |
| 4 | Navegador (Pyodide) | `sugerencias.py` convierte y valida la respuesta, con el mismo código que en local |

- **Datos:** el exportador guarda además `/simulador/quantum/asistente/contexto` (instrucciones, catálogo, esquema e historia en porcentajes). Nunca lleva montos; ofrece las variables de planta y honorarios solo si el paquete lleva costos. Si su versión de datos no es la del paquete, no se publica nada.
- **Variables de `wh-api`:** `OPENAI_API_KEY` (la que ya tiene), `QUANTUM_ASISTENTE_MODELO` (`gpt-6.2-sol`), `QUANTUM_ASISTENTE_MAX_HORA` (20) y `QUANTUM_ASISTENTE_MAX_DIA` (60; con 0 se apaga). En local el asistente usa Claude; en Pages, OpenAI. Las instrucciones y la validación son las mismas, pero los supuestos pueden variar.
- **Límite de gasto:** los topes son para todo el sitio, porque el PIN es compartido, y se cuentan en memoria: vuelven a cero al reiniciar `wh-api`. Fije también un límite de gasto mensual en el proyecto de OpenAI; vale para todo lo que use esa clave.
- **Privacidad:** el texto va al proveedor de IA; `wh-api` no lo guarda ni lo registra.
- **Orden:** (1) publicar los datos, (2) desplegar `wh-api` (la clave ya existe, así que el asistente queda activo), (3) subir el frontend. En otro orden nada se rompe: el cuadro queda oculto hasta que estén las tres partes.
- **Verificar:** con el PIN, el cuadro aparece en «Escenarios» y «Una reducción de 30 % en la gratuidad», con alcance UCN, muestra 49,7 % → 34,8 %. Esa prueba gasta una consulta.

**Probar el motor del navegador en local.** Con la API local en marcha, inicie el frontend con `NEXT_PUBLIC_QUANTUM_MOTOR=navegador` (por ejemplo `NEXT_PUBLIC_QUANTUM_MOTOR=navegador npm run dev`, o `$env:NEXT_PUBLIC_QUANTUM_MOTOR="navegador"` en PowerShell; hay que reiniciar el servidor de desarrollo porque la variable se incorpora al compilar). El motor queda en el navegador y baja el paquete de `GET /simulador/quantum/paquete` de la API local con la sesión local; sin el indicador, el modo local sigue usando el servidor como siempre. La CDN de Pyodide exige conexión a internet.

**Verificación posterior.** Con un token del PIN, `GET /simulador/quantum/paquete` responde 200 con `formato` y `version_motor`; en el sitio, la pestaña «Escenarios» muestra los pasos de preparación una vez, calcula la línea base y recalcula al mover una palanca; el paquete compilado no debe contener `curacion`, `forzar`, `dev-login` ni `accounts.google.com` (lo revisa `.github/workflows/pages.yml`).
