# DAI Quantum: escenario desde texto (D144)

**Estado:** aprobado por el usuario el 15-12-2026. Etapa 1 (local) construida; etapa 2 (Pages) construida y sin desplegar.

El usuario escribe un escenario en sus palabras («una reducción de 30 % en la gratuidad, una salida del gobierno de derecha») y una IA propone qué variables de Quantum mover, cuánto, dónde y desde cuándo. El usuario revisa, corrige y genera el escenario. La IA traduce y supone; **el motor calcula**.

## Reglas

| Tema | Regla |
|---|---|
| Dos orígenes | Cada sugerencia es **dicho** (el texto da la variable y la magnitud) o **supuesto** (la IA la infiere de un hecho). Se muestran separadas |
| Porqué | Toda sugerencia trae la frase de origen y una explicación de una frase. Un supuesto trae además una lectura alternativa cuando otra persona podría suponer lo contrario |
| Criterio del usuario | Si el texto fija una dirección o un valor, la IA lo respeta y solo completa lo que falta |
| Nulo | Lo que no tiene relación con las variables vuelve en «Sin variable», con su motivo. Nunca se fuerza una variable |
| Nada automático | Las sugerencias se aplican solo cuando el usuario presiona «Aceptar y generar escenario». Con ese clic se cargan y se calculan, sin más pasos |
| Conversación | Se puede seguir escribiendo («sube menos el arancel»). La IA recibe la propuesta vigente, con las ediciones del usuario, y devuelve la propuesta completa nueva |
| Aritmética | La hace el servidor. La IA dice «−30, relativo» y el servidor lo convierte en puntos con la base del alcance (49,7 % × −30 % = −14,9 puntos) |
| Fuera de rango | Se avisa y no se recorta: la sugerencia queda sin marcar hasta que el usuario la corrija |
| Variables contables | Arancel, gratuidad y becas no mueven la matrícula: por sí solas, menos gratuidad muestra más ingreso. La IA lo dice en el resumen y propone, como supuesto aparte, el efecto en la demanda o el abandono |
| Neutralidad política | Un cambio de gobierno se trata como un hecho hipotético. Sin juicios sobre partidos, gobiernos ni personas |
| Palabra en pantalla | «Supuesto», nunca «Proyección», para lo que infiere la IA |

## Qué recibe la IA

- El texto del usuario y la propuesta vigente.
- La vista (alcance, horizonte y años) y el catálogo: código, nombre, sede y facultad de cada carrera.
- Las variables disponibles con unidad, rango y tasa base.
- Cuánto ha variado cada variable en la UCN, solo en porcentajes y puntos: las franjas de D139, la variación anual de los ingresos, y la del arancel por estudiante (nominal) y de la cobertura de gratuidad entre los años del documento de finanzas. Una variable sin historia lo dice.

No recibe datos de estudiantes, montos en pesos, costos ni márgenes. La pantalla pide no escribir datos personales.

## Arquitectura

| Pieza | Qué hace |
|---|---|
| `quantum/sugerencias.py` | Sin base de datos. Arma el contexto, las instrucciones y el esquema de salida; convierte y valida la respuesta de la IA con `palancas.validar` y `finanzas.validar_finanzas` |
| `simulador/asistente_llm.py` | Única pieza que llama a la API (SDK de Anthropic). Salida con esquema JSON. Registra tokens y costo, nunca el texto |
| `GET /simulador/quantum/asistente` | `{disponible}`: hay clave configurada. No la muestra |
| `POST /simulador/quantum/asistente` | Recibe el texto, la vista y la propuesta vigente; devuelve la propuesta validada. No guarda nada |
| `Escenario.origen_texto` | Opcional. Conserva los textos, los supuestos y lo que quedó sin variable. No entra en la huella ni en el cálculo, y no se escribe cuando no existe |

`VERSION_MOTOR` no cambia: ninguna cifra cambia.

**Modelo:** `claude-opus-5-5`, configurable con `QUANTUM_ASISTENTE_MODELO`. Inferir supuestos pide criterio, a diferencia del resumen del Termómetro, que solo redacta. La clave es `ANTHROPIC_API_KEY`, la misma del Termómetro.

**Errores:** sin clave, 503 y el cuadro no aparece. Si la IA rechaza, se corta o no responde, un mensaje fijo lo dice y el escenario en edición no cambia.

## Pantalla

1. Sobre el panel, en «Escenarios» y en «Campus», un bloque «Describir un escenario», abierto al entrar, con el cuadro de texto, dos ejemplos y «Sugerir variables».
2. La respuesta aparece en tres grupos: **Dicho por usted**, **Supuestos de la IA** y **Sin variable**. Cada sugerencia tiene casilla, variable, valor editable, alcance, años y porqué.
3. «Aceptar y generar escenario» carga las sugerencias marcadas en el panel de variables y calcula. La pestaña no cambia: en «Campus» se mueven las columnas. Si ya había variables puestas, el botón avisa que las reemplaza.
4. Un escenario generado muestra «Creado desde texto», con sus supuestos. Queda igual al guardarlo y exportarlo.

## Etapa 2: Pages

Pages no tiene FastAPI y la clave no puede ir en el navegador ni en el repositorio público. Por eso el trabajo se reparte:

1. **Publicador:** guarda `/simulador/quantum/asistente/contexto` junto con el paquete y con la misma versión de datos. Lleva las instrucciones, el catálogo, el esquema y la historia en porcentajes, sin costos.
2. **`wh-api`:** `GET /simulador/quantum/asistente` dice si está disponible. `POST /simulador/quantum/asistente/consulta` es la única escritura abierta al PIN. Las instrucciones las pone el servidor, así que el navegador no puede cambiarlas. Llama a OpenAI (`gpt-6.2-sol`) con la clave que `wh-api` ya tiene, por decisión del usuario; en local se sigue usando Claude.
3. **Navegador:** arma el mensaje y valida la respuesta con `sugerencias.py` en Pyodide, el mismo código que en local.

| Protección | Valor |
|---|---|
| Uso | 20 consultas por hora y 60 por día para todo el sitio, configurables; 3 a la vez |
| Largo | 1.000 caracteres por texto y 30.000 por mensaje |
| Tiempo | 55 s, sin reintentos, para no pagar dos veces |
| Versión | Si los datos se volvieron a publicar con la página abierta, se pide recargar antes de pagar la consulta |

Los topes de uso se cuentan en memoria y vuelven a cero al reiniciar `wh-api`: el límite firme es el gasto mensual de la clave. Despliegue y verificación, en `docs/github-pages.md`.

**Prueba conjunta (15-12-2026):** sitio exportado, rutas reales de `wh-api`, datos locales e IA simulada. La IA recibió las mismas instrucciones y los mismos datos que en local; la propuesta, la generación del escenario, el rechazo y el límite de uso funcionaron. Falta probarlo con la IA real: las tres consultas de más abajo fueron con Claude, no con OpenAI.

## Pruebas

- Conversión relativa a puntos con la base del alcance; valor fuera de rango sin recortar; carrera inexistente; choque entre vacantes y matrícula nueva.
- El contexto no contiene montos, costos ni claves de identidad.
- La huella y el cálculo de un escenario no cambian con `origen_texto`.
- La llamada a la API se prueba con un cliente simulado: rechazo, corte, error de red y respuesta inválida.
- Frontend: de sugerencias marcadas a escenario, edición de valores, textos y estados del bloque.

## Prueba con la IA real (15-12-2026)

Tres consultas en local, de 20 a 25 s cada una, con `claude-opus-5-5`:

| Texto | Resultado |
|---|---|
| Gratuidad −30 % y salida del gobierno | Gratuidad bien convertida, pero el cambio de gobierno quedó nulo por falta de detalle. Se corrigió la regla de eventos |
| Lo mismo, más «que gane Colo-Colo» | El cambio de gobierno trajo dos supuestos; el fútbol quedó nulo |
| «Haría subir los aranceles y el interés por las carreras industriales» | Respetó la dirección del usuario (de −5 % a +5 %) y eligió tres carreras industriales del catálogo |

En la tercera, +5 % para esas carreras se sumó al −5 % de toda la UCN y las dejó en 0 %. Se agregó una regla para que la IA lo considere; **esa regla no se ha probado con la IA real**.
