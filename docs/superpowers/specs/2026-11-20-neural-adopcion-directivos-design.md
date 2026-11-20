# DAI Neural para directivos: entrada, comparación, enlace e impresión (diseño)

**Fecha:** 20-11-2026 · **Estado:** aprobado por el usuario («Apruebo los seis»), pendiente de plan.
**Base:** auditoría de adopción del 20-11-2026 sobre la Bóveda local (`/neural`, pestaña Histórico).

## Intención
El usuario quiere que vicerrectores y directores usen DAI Neural por su cuenta. Hoy el contenido es sólido: cada bloque responde una pregunta, da un número clave y dice cómo usarlo. Lo que falla es la entrada:
- El encabezado habla de modelos.
- La primera pantalla no tiene cifras.
- Las cifras no tienen referencia.
- No se puede mandar a un director la vista de su programa.
- No hay una salida limpia para un consejo o un informe.

## Objetivos / no objetivos / antiobjetivos
- **Objetivos:** los seis cambios de la sección «Decisiones», en el modo local y en GitHub Pages.
- **No objetivos:**
  - Cambios en el backend, en los modelos, en las cifras, en el exportador o en wh-api.
  - Nuevas combinaciones publicadas.
  - Rediseñar los bloques de las pestañas.
- **Antiobjetivos:**
  - Listas por estudiante, nombres o RUT.
  - Ocultar la marca «pocos casos» o las advertencias.
  - Comparaciones que sugieran un ranking de programas.
  - Un enlace que salte la casilla de aceptación o el PIN.

## Restricciones
- Solo frontend (`frontend/src`).
- En Pages, cada consulta debe ser una que el exportador ya publicó. Por ejemplo, la comparación con la UCN usa `GET /neural/historico` sin parámetros, que está publicado. No se agrega ninguna consulta nueva.
- `next.config` usa `output: "export"` y `trailingSlash: true` en Pages. El estado en la dirección no puede depender del servidor.
- La revisión del bundle público en `.github/workflows/pages.yml` debe seguir pasando: nada de `curacion`, `forzar`, `dev-login` ni `accounts.google.com`.
- Los textos nuevos van en español neutro, centralizados en `lib/neuralLenguaSimple.ts`.
- Sin desborde a 375 px y con objetivos táctiles de al menos 44 px en los controles nuevos.
- Se conservan los finales de línea de cada archivo.
- Los códigos T1–T6 se muestran siempre junto a su nombre en español (spec 2026-11-18, ítem 7).

## Enfoques considerados
- **A. Cambios dentro de los componentes existentes de Neural (elegido).** El panel (`NeuralPanel`), Histórico (`NeuralLoQuePaso`), la etiqueta de modelo (`NeuralModeloEtiqueta`) y un estilo de impresión. Es el camino más corto, usa lo que ya existe y funciona igual en los dos modos.
- **B. Una página «Resumen para directivos» separada**, con las cifras clave de todas las pestañas. Descartado por ahora: duplica Histórico y obliga a mantener dos vistas.
- **C. Un PDF generado en el servidor.** Descartado: necesita backend y no funciona en Pages. La impresión del navegador cubre el caso.

## Decisiones (del usuario)
1. **Un encabezado orientado a decisiones.**
   - El texto principal pasa de «Qué tan bien pueden los modelos anticipar…» a uno que diga dónde y cuándo se pierden estudiantes, qué viene y cuánto confiar.
   - Las insignias («Solo lectura», «Sin nombres ni listas de estudiantes») y el glosario plegado quedan en una línea compacta.
   - En Pages se mantiene la línea «Datos publicados el …».
2. **«Lo esencial» en la primera pantalla.**
   - En Histórico, «Lo esencial» aparece antes de los textos de ayuda.
   - El propósito de la pestaña queda en una frase, y «Cómo leerla» pasa a un desplegable.
   - En una pantalla de escritorio de 1366×768, las tres cifras se ven sin desplazarse.
3. **Comparación con la UCN.**
   - Con una facultad o un programa elegidos, las cifras en porcentaje de «Lo esencial» muestran al lado el valor de toda la UCN, por ejemplo «UCN: 94 %».
   - Las cifras absolutas, como los eliminados del año, no se comparan.
   - Si la respuesta de la UCN falla, la tarjeta se muestra igual, sin la comparación.
4. **Enlace directo a una vista.**
   - La pestaña, la facultad y el programa quedan en la dirección de la página. Al abrir esa dirección, Neural muestra esa vista después de la aceptación (y del PIN en Pages).
   - Un botón «Copiar enlace a esta vista» copia la dirección y confirma con un aviso breve accesible.
   - Un código de programa que la pestaña no lista se resuelve con la regla existente de `resolverFiltro`.
5. **Imprimir o guardar en PDF.**
   - Un botón «Imprimir o guardar en PDF» llama a la impresión del navegador.
   - Un estilo de impresión oculta la cabecera, la navegación, las pestañas y los botones, usa fondo claro y muestra la pestaña activa con su población, la fecha y la marca «pocos casos».
6. **Menos jerga.**
   - La etiqueta visible de cada bloque deja de mostrar el nombre del algoritmo: «T1 · Continuidad · corte al 1.er semestre».
   - El nombre del modelo, por ejemplo «CatBoost (ingreso + agregados)», pasa a una fila «Modelo» dentro de «Cómo se calculó».
   - La pestaña «Modelos» conserva los nombres técnicos, porque ahí el algoritmo es el tema.

## Detalles resueltos tras la revisión del constructor (decisiones de Claude; el usuario las puede corregir)
1. **Alcance de la etiqueta sin algoritmo:** se aplica en todos los lugares que usan `textoModelo` y `EtiquetaModelo`, incluidas Histórico y Proyecciones. La pestaña Modelos, que tiene sus propios componentes, no cambia.
2. **Qué guarda el enlace:**
   - Guarda la pestaña y la población compartida: la facultad por su nombre, tal como la guarda la selección, y el programa por su código. No guarda el tema de Histórico.
   - Un nombre o un código que la pestaña no lista se resuelve con `resolverFiltro`, y se muestran sus notas actuales, sin un aviso nuevo.
3. **Cuándo se actualiza la dirección:**
   - La dirección se actualiza en vivo con `replaceState` en cada cambio de pestaña o de población. No agrega entradas al historial, así que «Atrás» sale de Neural como hoy.
   - Abrir un enlace a una pestaña la marca como visitada y la monta directamente.
4. **Comparación con la UCN:**
   - Solo en las dos tarjetas en porcentaje, «Siguieron al año siguiente» y «Bajas en el primer año».
   - Va en texto plano («UCN: 94 %»), sin flechas ni colores de mejor o peor, para no sugerir un ranking.
   - Se oculta cuando la población ya es Toda la UCN o cuando la UCN no tiene esa cifra.
   - Si la cifra de la UCN tiene pocos casos, lleva la misma marca «pocos casos».
5. **Impresión:**
   - El estilo de impresión cambia las variables de color de la página a un tema claro, para que los textos y los gráficos que las usan se lean en papel. Los gráficos no se rediseñan.
   - La fecha impresa es la de impresión. En Pages se agrega también «Datos publicados el …».
6. **«Cómo leerla» en un desplegable:** se aplica en todas las pestañas, porque `Proposito` es común.

## Lo que queda al constructor
- **El texto exacto del encabezado y del propósito corto.** Debe ser español neutro y no prometer predicciones por estudiante.
- **Los nombres de los parámetros de la dirección.** Por ejemplo `?vista=`, `&facultad=`, `&programa=`.
- **Cómo se leen y escriben esos parámetros.** Recomendación: `window.location` con `history.replaceState`, para no necesitar `useSearchParams` ni un límite de Suspense en la exportación estática.

- **Dónde van los botones «Copiar enlace» e «Imprimir».** Por ejemplo, en la línea del encabezado.
- **Cómo se ve la comparación** dentro de la tarjeta.
