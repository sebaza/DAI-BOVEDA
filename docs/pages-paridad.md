# Todo cambio de la Bóveda debe funcionar en local y en GitHub Pages

Las personas que dirigen la UCN usan la Bóveda desde GitHub Pages, con la clave (PIN). Pages es un sitio estático y no tiene el backend de FastAPI: lo que muestra llega desde `wh-api`, que entrega respuestas guardadas en el warehouse, o lo calcula el navegador. Por eso **una función que solo funciona en local no está terminada**. Esta guía dice qué hacer en cada capa para que un cambio funcione en los dos modos.

## Camino rápido

1. **Elija el patrón** con la tabla de la sección siguiente.
2. **Backend:** exponga los datos con una ruta `GET` de solo agregados.
3. **Publicador:** agregue la ruta a `RUTAS` del exportador del módulo y pruébelo con `--dry-run`.
4. **wh-api:** agregue la misma ruta (solo `GET`, con la misma habilidad del módulo).
5. **Frontend:** haga que el modo Pages muestre la función y use el transporte de Pages.
6. **Despliegue en este orden:** publicar datos → `wh-api` a `main` (Jenkins) → push del frontend (Pages).
7. **Verifique en Pages con la clave**, no solo en local.

## Qué patrón usar

| Si la función… | Patrón | Ejemplo |
|---|---|---|
| Muestra datos ya calculados, con un conjunto finito de consultas | **A. Respuestas publicadas**: el exportador llama a las rutas `GET` del backend y guarda cada respuesta; `wh-api` la devuelve tal cual | DAI Neural |
| Calcula con lo que elige el usuario (palancas, filtros libres, combinaciones infinitas) | **B. Motor en el navegador**: se publica un paquete JSON con los insumos y el mismo código Python corre en el navegador (Pyodide, Web Worker) | DAI Quantum (D137) |
| Necesita una clave secreta (por ejemplo, una IA) | **C. Intermediario en `wh-api`**: el navegador arma y valida; `wh-api` agrega la clave y las instrucciones publicadas, limita el uso y llama al servicio | Escenario desde texto (D144) |
| Escribe datos (guardar, comentar, auditar) | No hay servidor de escritura en Pages: se guarda en el navegador (`localStorage`) con exportar e importar en JSON | Escenarios guardados de Quantum |

No calcule en `wh-api`: es Node, no tiene numpy y cada cálculo cargaría el servidor de la UCN.

## Lista por capa

### Backend (`backend/`)

- [ ] La ruta es `GET`, con la misma autorización que el resto del módulo, y devuelve solo agregados (sin RUT, nombres, correos ni notas individuales).
- [ ] Patrón B: el cálculo vive en un núcleo **sin base de datos** (como `quantum/nucleo.py`): no importa sqlalchemy, `app.config`, `app.schemas` ni repositorios. Una prueba importa el núcleo con esos módulos bloqueados.
- [ ] Patrón B: el paquete es JSON (nunca pickle), con `formato` y `version_motor`, y el navegador rechaza un paquete de otra versión. Una prueba comprueba que el resultado es idéntico antes y después del viaje por JSON.
- [ ] El backend local usa el mismo núcleo: hay una sola implementación.

### Publicador (`scripts/publicar_warehouse_*.py`)

- [ ] La ruta está en `RUTAS`.
- [ ] `--dry-run` con datos reales pasa la revisión de claves de identidad. Si la revisión bloquea una clave legítima, se informa; no se debilita la revisión.
- [ ] Las credenciales del warehouse nunca se escriben en el repositorio (es público): van en variables de entorno o en un archivo fuera del repositorio.

### wh-api (repositorio `wh-api`)

- [ ] Rama nueva desde `origin/main` (el `main` local suele estar atrasado).
- [ ] La ruta sigue el patrón del módulo (`queries/<modulo>.js`): solo `GET`/`HEAD`, 403 sin la habilidad, 503 si el dato no está publicado.
- [ ] Respuestas grandes: `Cache-Control: private, no-cache` y `ETag` para responder 304.
- [ ] Pruebas con el pool simulado: `npm test`.

### Frontend (`frontend/`)

- [ ] `PaginaPages.tsx` muestra la función en el modo Pages; no basta con la rama protegida de la página local.
- [ ] El código del modo Pages no importa nada solo local (por ejemplo `session.ts`, que contiene `dev-login`).
- [ ] El bundle no contiene `curacion`, `forzar`, `dev-login` ni `accounts.google.com`: `pages.yml` rechaza el build si aparecen (cuidado con nombres de variables).
- [ ] Si se carga algo externo (CDN, WebAssembly, workers), la CSP de `cspPages()` en `src/app/layout.tsx` lo permite, con su motivo en el comentario.
- [ ] Patrón B: se puede probar el motor del navegador en local con `NEXT_PUBLIC_QUANTUM_MOTOR=navegador` (o el indicador equivalente del módulo) antes de desplegar.
- [ ] `npm run test:lib`, `npx tsc --noEmit`, `npm run build` y `npm run build:pages` pasan.

### Documentación

- [ ] Sección del módulo en `docs/github-pages.md`: qué se publica, cómo publicar y cómo verificar.
- [ ] Si cambia lo que se publica o quién lo ve, una decisión nueva en `Redes/docs/00_plan.md`.

## Orden de despliegue

| Paso | Qué | Si se salta |
|---|---|---|
| 1 | Publicar los datos (`--dry-run` y después la publicación real) | Pages muestra «aún no están publicados» (503) |
| 2 | `wh-api` a `main` (Jenkins despliega) | Pages recibe 404 o 403 en la ruta nueva |
| 3 | Push del frontend a `main` (workflow «Publicar en GitHub Pages») | Pages sigue mostrando la versión anterior |

Publicar datos antes que `wh-api` no causa problemas; el frontend antes que `wh-api` sí.

## Verificación en Pages

- [ ] El workflow de Pages terminó en verde. Antes de publicar corre las pruebas del backend y del frontend (`pruebas.yml`); si fallan, el sitio no cambia.
- [ ] Con la clave, la función carga sin mensajes de error.
- [ ] Las cifras de Pages coinciden con las de local para el mismo escenario (en Quantum: matrícula 2036 = 12.909,6 en la base UCN a 10 años de la versión q202612171722 con el motor 1.10.0). Desde que el publicador suma a otros los conteos de menos de 10 estudiantes, la matrícula de la UCN en Pages difiere en menos de 0,1 % de la local.
- [ ] En la pestaña de red, la página no llama a rutas que solo existen en el backend local.

## Trampas conocidas

| Trampa | Qué hacer |
|---|---|
| Pages se reconstruye solo si cambia `frontend/**` o el motor de Quantum (`backend/app/services/simulador/quantum/**`), pero el paquete de datos se publica a mano | Si sube `VERSION_MOTOR`: fusione a `main`, espere a Pages y publique el paquete enseguida. El publicador rechaza un motor distinto del de `main` |
| `wh-api` no comprime las respuestas | El paquete de Quantum pesa 2,4 MB sin gzip (≈0,5 MB comprimido); confirme la compresión en el servidor de la UCN |
| El token del PIN solo permite `GET`/`HEAD` en `wh-api`, salvo `POST /simulador/quantum/asistente/consulta` | Toda escritura en Pages va al navegador. Una excepción nueva se abre por ruta exacta, con tope de largo y límite de uso |
| Cada publicación del Simulador reemplaza todas sus rutas en una transacción | Publique desde una base local al día: también republica Vacantes |
| Publicar desde una rama atrasada o con datos a medio construir reemplazaba datos buenos | Los publicadores de Neural y Simulador lo bloquean; el de Percepción todavía no (ver `docs/github-pages.md`) |
| La red del warehouse es interna (`172.16.…`) | Publique desde la red de la UCN o con VPN |

## Referencias

- `docs/github-pages.md`: variables, CSP, CORS y la sección de cada módulo.
- `Redes/docs/00_plan.md`: D137 (Quantum en Pages) y las decisiones de publicación.
- `Redes/docs/16_quantum_core.md`: núcleo, paquete y motor en el navegador.
- `scripts/publicar_warehouse_neural.py` y `scripts/publicar_warehouse_simulador.py`: exportadores.
