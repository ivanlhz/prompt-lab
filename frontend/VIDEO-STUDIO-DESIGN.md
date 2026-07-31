# Design spec: Video Studio (`/video`)

> Autor: diseñador (Opus 5), 2026-07-31. Feature F-019, rama `feature/video-ui-t2v`.
> Fuente de verdad del contrato: `docs/VIDEO_TEAM_PLAN.md` secciones 1.6 y 3.
> Este documento NO contiene codigo de componentes ni CSS suelto: describe, mapea a clases
> Tailwind existentes y a los tokens `app-*` de `frontend/src/index.css`, y para.
> Toda desviacion del frontend dev se apunta en su informe y la decide el techlead.

## Como leer este documento

Cada seccion 1 a 9 corresponde a un punto obligatorio de la seccion 4.3 del plan, en el mismo
orden. Las clases que aparecen entre comillas invertidas son literales: se usan tal cual. Cuando
digo "atomo Button primary" me refiero a `components/atoms/Button.tsx` con `variant="primary"`,
sin reescribirlo. Los mockups ASCII fijan proporciones y orden, no pixeles.

Convencion de terminos: "task" es la fila de `video_tasks` tal como la devuelve el contrato,
"queue" es la lista de tasks en pantalla, "media slot" es la caja `aspect-video` de la tarjeta.

---

## 0. Intencion de diseño (por que esta pantalla no es otra galeria)

Antes de las reglas, el criterio del que salen. Si el frontend dev tiene que decidir algo que no
esta escrito aqui, decide con esto.

**Quien.** Un solo operador en su escritorio, el mismo que ya usa la pantalla de experimentos de
imagen. No es un usuario anonimo: paga de su bolsillo cada clip.

**Que tiene que conseguir.** Componer un prompt y una configuracion, entender exactamente cuanto
va a costar ANTES de pulsar, lanzarlo, e irse. Volver mas tarde a una cola de clips revisables.

**Que debe sentir.** Una hoja de encargo de estudio de render, no un chat. Los dos miedos que
esta pantalla existe para desactivar son "acabo de quemar dinero sin querer" y "esto se ha
colgado". Todo elemento se justifica por reducir uno de los dos. Si un elemento no reduce
ninguno de los dos y no es el prompt, sobra.

**Vocabulario visual del dominio.** Sala de montaje: negro de pared, el violeta de la app como
unica luz de marca, ambar de piloto en espera, azul de cabezal de reproduccion, verde de render
terminado, gris desaturado de material caducado o descartado.

**Las dos firmas de esta pantalla.** Son los dos elementos que solo pueden existir aqui y que el
frontend dev no debe diluir:

1. **El contador de segundos.** El video es lo unico en Prompt Lab que se factura por segundo de
   salida. El bloque de coste no es un pie de formulario: es el segundo elemento con mas peso
   despues del prompt, con la lectura literal del contador (`$0.08/s x 8s = $0.64`) y con los
   controles que mueven ese numero (duracion y resolucion) pegados justo encima. Las opciones de
   resolucion llevan su propia tarifa impresa. El precio no se consulta, se lee mientras se
   configura.
2. **El reloj honesto.** Ninguna barra de progreso inventada. Una tarjeta en curso muestra tiempo
   transcurrido contando hacia arriba mas la espera tipica declarada por el modelo. La pantalla
   nunca afirma saber cuanto falta, porque no lo sabe.

**Los tres defaults que rechazo explicitamente.** (Si el resultado se parece a estos, algo se ha
perdido por el camino.)

| Default esperable | Que se hace en su lugar | Por que |
|---|---|---|
| Un modal "Generate video" y debajo una rejilla de miniaturas | Formulario permanente en columna izquierda, cola a la derecha | Se itera sobre los parametros entre tomas y hace falta ver la cola mientras se configura la siguiente |
| Spinner mas barra de progreso en las tasks en curso | Caja `aspect-video` reservada con shimmer indeterminado, reloj de tiempo transcurrido y espera tipica | El contrato dice que `progress` es `null` casi siempre: una barra seria mentira |
| Coste como linea gris pequeña bajo el boton | Bloque de coste dedicado, con borde, fijado sobre el CTA y siempre visible | Es la unica pantalla de la app con consecuencia economica por clic |

---

## 1. Layout de `/video`

### 1.1 Encaje en la app

- Ruta nueva `/video` en `frontend/src/App.tsx`, dentro del `<Route element={<AppLayout />}>`,
  al mismo nivel que `/settings`. `AppLayout` ya aporta el `Sidebar` fijo de `w-56` y el `main`
  con `ml-56`, asi que la pagina no gestiona margenes laterales.
- Item de navegacion en `organisms/Sidebar.tsx`: `{ to: "/video", label: "Video", icon: <IconVideo /> }`,
  colocado DESPUES de "Assets" y ANTES de "Settings". Justificacion: "Settings" es siempre el
  ultimo del rail; "Video" es un espacio de trabajo nuevo y entra al final del grupo de espacios
  de trabajo. No se toca el orden de los tres existentes.
- `IconVideo` en `atoms/Icons.tsx` con el formato exacto del fichero: `viewBox="0 0 256 256"`,
  `fill="currentColor"`, `aria-hidden`, un solo `<path>`. Motivo del glifo: claqueta o
  rectangulo con triangulo de reproduccion. No se mezcla con iconos de otro set ni con trazo
  (`stroke`), porque los cuatro iconos actuales son solidos.
- El estado activo del item lo da `NavItem` sin cambios (`bg-app-accent/15 text-app-accent`).

### 1.2 Estructura de la pagina

Raiz de la pagina: `flex flex-1 flex-col overflow-hidden`, igual que `Settings.tsx`.

**Cabecera.** `PageHeader.Root` con:

- `PageHeader.Title` con `title="Video Studio"` y
  `description="Text to video. Billed per second of output."`
- `PageHeader.Actions` con la **pastilla de presupuesto diario**, que es el unico sitio canonico
  donde vive el dato global de presupuesto: `$8.76 left today`, con el total como texto secundario.
  Clases: contenedor `flex items-center gap-2 rounded-lg border border-app-border bg-app-card px-3 py-1.5`,
  cifra `text-sm font-medium tabular-nums text-app-text`, resto `text-xs text-app-subtext`.
  El bloque de coste (seccion 3) NO repite el presupuesto salvo cuando la peticion actual lo pone
  en riesgo. Evita dos numeros de presupuesto compitiendo en pantalla.
- No hay `PageHeader.Left`: `/video` es un destino de primer nivel, no tiene "Back".

**Cuerpo.** Dos columnas, contenedor `flex-1 overflow-hidden p-6`:

```
grid gap-6 xl:grid-cols-[minmax(360px,400px)_1fr]
```

Por encima de `xl` (1280 px) el formulario ocupa una columna fija de 360 a 400 px y la cola toma
el resto. Con el sidebar de 224 px y el padding de 24 px, a 1280 px de viewport la cola recibe
unos 650 px, suficiente para dos tarjetas.

```
+--------+----------------------------------------------------------------+
| SIDE   | Video Studio            Text to video, billed per second        |
| BAR    |                                       [ $8.76 left today ]      |
| w-56   +----------------------------------------------------------------+
|        | +------------------------+ | Queue (12)      [All v] [Refresh] |
| Exper. | | ENGINE                 | | +---------------+ +--------------+|
| Histor.| |  Provider   Model      | | | Ready  Mock   | | Running      ||
| Assets | |  [ v ]      [ v ]      | | | +-----------+ | | +----------+ ||
| VIDEO  | |  Key ok, wait: minutes | | | | <video>   | | | | shimmer  | ||
| Settin.| |                        | | | | 16:9      | | | | 16:9     | ||
|        | | SHOT                   | | | +-----------+ | | +----------+ ||
|        | |  Prompt                | | | $0.42 actual  | | 3m 12s       ||
|        | |  +------------------+  | | +---------------+ +--------------+|
|        | |  |                  |  | | +---------------+ +--------------+|
|        | |  +------------------+  | | | Failed        | | Expired      ||
|        | |                        | | +---------------+ +--------------+|
|        | | OUTPUT                 | |                                   |
|        | |  Duration  [4][6][8]   | |         [ Prev ]  1/3  [ Next ]   |
|        | |  Resolution            | |                                   |
|        | |   [720p .05][1080p .08]| |                                   |
|        | |  Aspect 16:9  Audio on | |                                   |
|        | |                        | |                                   |
|        | | > Advanced             | |                                   |
|        | +------------------------+ |                                   |
|        | | $0.64  estimated       | |   <- pie fijo de la columna       |
|        | | $0.08/s x 8s, 1080p    | |                                   |
|        | | [    Generate video   ]| |                                   |
|        | +------------------------+ |                                   |
+--------+----------------------------------------------------------------+
```

### 1.3 Columna izquierda: la hoja de encargo

- Contenedor `flex h-full flex-col rounded-xl border border-app-border bg-app-card`, es decir el
  mismo lenguaje que el atomo `Card` pero sin su `p-4`, porque el padding lo ponen las dos zonas
  internas por separado.
- Zona de campos: `flex-1 space-y-6 overflow-y-auto p-4`. Scrollea sola, no arrastra la pagina.
- **Pie fijo**: `shrink-0 space-y-3 border-t border-app-border p-4`. Contiene el bloque de coste
  y el CTA. Esta es la decision de layout mas importante de la pantalla: el precio y el boton
  jamas se van de la vista por scroll. Un usuario no puede pulsar "Generate video" sin tener el
  precio delante, por construccion del layout y no por disciplina.
- La columna es `xl:sticky xl:top-0` respecto al scroll de pagina cuando la cola es mas larga.

### 1.4 Columna derecha: la cola

- Barra de la cola: `mb-4 flex flex-wrap items-center gap-3`, calcada de `organisms/TrialToolbar.tsx`.
  Titulo `text-lg font-semibold text-app-text` con el total (`Queue (12)`), un `Select` de filtro
  por estado (`className="w-auto min-w-[140px] px-2 py-1.5 text-xs"`, igual que el sort de trials)
  y a la derecha (`ml-auto`) un boton `secondary` de recarga manual.
- Rejilla: `grid gap-4 [grid-template-columns:repeat(auto-fill,minmax(320px,1fr))]`.
  Se usa `auto-fill` en vez de breakpoints porque el ancho real del contenedor depende del
  sidebar y de la columna del formulario, y los breakpoints de Tailwind miden el viewport, no el
  contenedor. 320 px de minimo garantiza un video de 320x180 legible.
- Paginacion identica a la de trials en `ExperimentDetail.tsx`: `nav` con `mt-4 flex items-center
  justify-center gap-3`, dos `Button variant="secondary"` y el contador en medio.
  Excepcion: los textos van en ingles (`Previous`, `Next`, `Page 1 of 3`), no en castellano como
  el codigo actual de trials.
- **No** se aplica el patron `content-visibility: auto` de `.trial-card-item`. Motivo: ese patron
  esta pensado para tarjetas con `<img>`, y un `<video>` dentro de un subarbol que el navegador
  puede saltarse tiene comportamiento poco predecible con `preload` y con la reproduccion. La cola
  esta paginada a 20 elementos, asi que no hace falta.

### 1.5 Responsive

| Ancho de viewport | Comportamiento |
|---|---|
| `>= 1280px` (`xl`) | Dos columnas. Formulario fijo a la izquierda con pie fijo, cola a la derecha con 2 o 3 tarjetas por fila. |
| `768px` a `1279px` | Una columna. El formulario pasa arriba a ancho completo y la cola debajo. El formulario deja de tener altura propia: el pie de coste deja de ser `sticky` interno y pasa a ser un bloque normal al final del formulario, porque el usuario ya lo tiene delante justo antes de hacer scroll a la cola. Dentro del formulario, los grupos ENGINE y OUTPUT se reparten en `md:grid-cols-2 md:gap-x-6` para no dejar una columna de campos de 700 px de ancho. |
| `< 768px` | Una columna, todo apilado, `p-4` en vez de `p-6`. El bloque de coste mas el CTA se convierten en una barra inferior fija: `sticky bottom-0 z-[2] border-t border-app-border bg-app-bg/95 backdrop-blur px-4 py-3` (mismo lenguaje que `PageHeader.Root`, invertido). La regla "no se puede pulsar Generate sin ver el precio" se mantiene en todos los anchos. La rejilla de la cola cae a una tarjeta por fila. |

---

## 2. Anatomia del formulario

Organismo `organisms/VideoGenerateForm.tsx`. Es un `<form>` real, con `onSubmit`, para que Enter
funcione y para que el navegador aporte semantica de agrupacion.

### 2.1 Orden y agrupacion

Cuatro grupos, en este orden, separados por `space-y-6`. Cada grupo lleva un encabezado
`text-xs font-semibold uppercase tracking-wide text-app-subtext` con `mb-3`. El encabezado en
mayusculas es la unica tipografia nueva de la pantalla y existe para diferenciar "titulo de grupo"
de "etiqueta de campo", que hoy comparten tamaño (`text-xs text-app-subtext` del atomo `Label`).

**Grupo A, ENGINE.** Va primero, antes que el prompt, aunque la tentacion sea empezar por el
prompt. Razon: el modelo elegido determina que controles de salida existen siquiera, y un
formulario que cambia de forma bajo el cursor despues de que el usuario ha escrito un prompt largo
es peor que uno que fija su forma antes. Para que no se sienta burocratico, ocupa dos filas:

1. Fila de dos `Select` en `grid grid-cols-2 gap-3`: `Provider` y `Model`.
   El de modelo se repuebla al cambiar de proveedor y selecciona el primero disponible.
2. Linea de identidad del modelo, una sola linea `text-xs text-app-subtext` con separadores
   `·`: estado de la clave, espera tipica (`typical_wait` del contrato, literal) y las pastillas
   de aviso que apliquen.
   - Pastilla `Mock` (solo si `is_mock`): `rounded-full bg-app-accent/10 px-2 py-0.5 text-[10px]
     font-medium text-purple-300`.
   - Pastilla `Key required` (si `key_configured` es `false`): igual con
     `bg-amber-400/10 text-amber-300`, seguida de un enlace a `/settings` (ver microcopy 8.4).
   - Pastilla `Deprecated` (si `deprecated_on` no es nulo): `bg-zinc-400/10 text-zinc-300`.
   - Si el modelo trae `notes`, van en una segunda linea del mismo estilo.

   El selector de `mode` (F-020 y F-021) entra al principio de este grupo, encima de provider y
   model, porque filtra la lista de modelos por `supports_i2v` o `supports_first_last`. En F-019
   no se renderiza: solo hay t2v y un selector de una sola opcion es ruido.

**Grupo B, SHOT.** El contenido.

1. `Prompt` (`Textarea` del sistema, `min-h-[140px] resize-y`). Es el control mas alto del
   formulario a proposito. Requerido.
2. Nada mas. El titulo y el prompt negativo NO viven aqui, viven en Advanced. En SHOT solo esta
   aquello sin lo cual no se puede generar.

**Grupo C, OUTPUT.** Lo que mueve el precio. Orden dentro del grupo: duracion, resolucion, aspect
ratio, audio, fps. Duracion y resolucion primero porque son los dos unicos multiplicadores del
coste, y quedan pegados al bloque de coste del pie.

**Grupo D, ADVANCED.** Colapsable, cerrado por defecto, con `<details>` nativo. El resumen es un
`<summary>` con `cursor-pointer list-none text-xs font-semibold uppercase tracking-wide
text-app-subtext hover:text-app-text` y un chevron que rota. `<details>` nativo y no un estado de
React: da plegado accesible por teclado gratis y sobrevive a un re-render.
Contenido, en este orden: `Negative prompt`, `Title`, `Cost ceiling for this run`.

### 2.2 Controles: que forma toma cada campo

| Campo | Forma | Regla |
|---|---|---|
| `provider` | `Select` | Siempre visible. Incluye `mock` solo si `mock_enabled`. |
| `model` | `Select` | Siempre visible. Etiqueta = `label` del contrato. |
| `prompt` | `Textarea` | Siempre visible. Requerido para generar, no para estimar. |
| `duration` (`durations`) | Control segmentado de 3 o 4 opciones | Se usa segmentado y no `Select` porque cada paso cambia el precio: tiene que verse el abanico completo y cambiarse en un clic. |
| `duration` (`duration_range`) | `Range` del sistema mas `Input type="number"` a la derecha | Solo cuando `durations` es `null` (caso PiAPI `[4, 15]`). El numero es `w-20 text-center tabular-nums`. El `Range` ya esta estilado con el acento en `index.css`. |
| `resolution` | Control segmentado con tarifa impresa | Cada segmento en dos lineas: valor (`text-sm`) y tarifa (`text-[10px] tabular-nums text-app-subtext`, p. ej. `$0.08/s`). Es la firma de la pantalla. Si la resolucion esta en `unpriced_resolutions`, la segunda linea dice `no rate` en `text-amber-300`. |
| `aspect_ratio` | Segmentado si hay 2 o mas opciones, chip de solo lectura si hay 1 | Regla general de la seccion 2.3. |
| `audio` | Chip de solo lectura si `audio_mode` es `"always"`, interruptor si es opcional | El chip dice `Audio: always on`. |
| `fps` | Segmentado | Oculto entero si `fps_options` viene vacio. |
| `negative_prompt` | `Textarea` de `min-h-[72px]` en Advanced | Oculto entero si `supports_negative_prompt` es `false`. |
| `title` | `Input` en Advanced | Siempre visible, opcional. Usa `Label` con `optional`. |
| `max_cost_usd` | `Input type="number"` en Advanced, `step="0.25"` | Siempre visible. Placeholder = el techo global. Solo puede endurecer el techo (seccion 1.6 del plan), y eso se dice en el texto de ayuda. |

Control segmentado: es la unica pieza de interaccion nueva de la pantalla y se construye con
`<fieldset>` mas `<input type="radio">` y `<label>`, no con botones. Motivo: asi el grupo tiene
semantica de radiogroup y navegacion con flechas sin escribir un solo manejador de teclado.
Contenedor `flex flex-wrap gap-2`. Etiqueta de cada segmento: `min-h-9 cursor-pointer rounded-lg
border px-3 py-1.5 text-center text-sm transition-colors`, con el estado no seleccionado en
`border-app-border bg-app-input text-app-subtext hover:text-app-text` y el seleccionado en
`border-app-accent bg-app-accent/15 text-app-text`. Deshabilitado:
`opacity-50 cursor-not-allowed` y sin `hover`.
El foco visible NO puede depender del `:focus` del radio, que esta oculto: el `<label>` lleva
`has-[:focus-visible]:outline has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-offset-2
has-[:focus-visible]:outline-app-accent`.

### 2.3 Ocultar frente a deshabilitar

Dos reglas, y la diferencia entre ellas importa:

- **Se OCULTA** cuando la capacidad no existe para el modelo elegido: `fps` con `fps_options`
  vacio, `negative_prompt` con `supports_negative_prompt: false`, el interruptor de audio cuando
  `audio_mode` es `"always"`. Un control que jamas podra activarse con este modelo es ruido, y
  mostrarlo apagado invita al usuario a buscar como encenderlo.
- **Se DESHABILITA, siempre con el motivo escrito**, cuando la capacidad existe pero la
  combinacion actual de valores la prohibe. Es reversible: el usuario puede cambiar otra cosa y
  recuperarla, asi que tiene que verla.
- **Regla de la opcion unica**: cualquier array del spec con un solo elemento no se renderiza como
  control, sino como chip de solo lectura
  (`rounded-md bg-app-input px-2 py-1 text-xs text-app-subtext`). Ofrecer una eleccion que no
  existe es una mentira pequeña que erosiona la confianza en el resto del formulario.

Caso canonico de deshabilitado, y hay que resolverlo bien porque es el que mas confunde:
`forces_max_duration_at: ["1080p"]` con `forced_duration_value: 8`. Cuando la resolucion elegida
esta en esa lista:

1. El segmento de 8s pasa a seleccionado.
2. Los demas segmentos de duracion quedan deshabilitados.
3. Debajo del control aparece una linea `mt-1.5 text-xs text-amber-300` que **nombra el control
   culpable**, no solo el sintoma: `1080p locks duration to 8s on this model. Switch to 720p to
   pick another duration.` El usuario sabe que tocar para deshacerlo sin ir probando.
4. El precio del pie se actualiza en el mismo tick. Nunca se cambia un valor del usuario sin que
   el coste refleje el cambio a la vez.

Ademas: el frontend nunca cambia un valor en silencio. Cuando el backend normaliza algo, llega en
`normalization_notes` y se muestra en el bloque de coste (seccion 3.4), no se oculta.

### 2.4 CTA

Un solo boton, `Button variant="primary"` con `className="w-full"`, en el pie fijo bajo el bloque
de coste. Etiquetas segun estado en la seccion 8.2.
Deshabilitado (`disabled`) cuando: falta prompt, falta la clave del proveedor,
`cost_guard.would_block` es `true`, `budget.would_exceed` es `true`, o hay un submit en vuelo.
En todos esos casos el motivo esta escrito inmediatamente encima, dentro del bloque de coste, y
nunca solamente en un `title` ni en un tooltip.

No hay boton secundario "Estimate": la estimacion es automatica con debounce de 400 ms. Un boton
de estimar seria un paso que el usuario puede saltarse, y saltarselo es exactamente el fallo que
esta pantalla existe para evitar.

---

## 3. Bloque de coste

Molecula `molecules/CostEstimate.tsx`. Despues del prompt, es el elemento con mas peso visual de
la pantalla. Vive en el pie fijo de la columna izquierda, justo encima del CTA.

### 3.1 Anatomia

```
+--------------------------------------------------+
|  $0.64            estimated                      |   <- cifra + calificador
|  $0.08/s x 8s  ·  1080p  ·  audio on             |   <- desglose
|  ^ 1080p on this model requires 8s: 4s -> 8s     |   <- notas de normalizacion
|  Uses $0.64 of the $8.76 left today.             |   <- presupuesto, condicional
+--------------------------------------------------+
[              Generate video                      ]
```

1. **Cifra.** `text-3xl font-semibold tabular-nums text-app-text`. Es el unico tamaño tipografico
   nuevo del documento y se justifica porque es el unico numero heroe de la pantalla.
   `tabular-nums` no es cosmetico: la cifra se recalcula con debounce mientras el usuario ajusta
   controles, y sin cifras de ancho fijo el numero baila.
2. **Calificador.** A la derecha de la cifra, alineado a la linea base:
   `text-xs text-app-subtext`. Dice `estimated` mientras `is_estimate` sea `true`.
3. **Desglose.** `text-xs text-app-subtext tabular-nums`, separadores `·`. Sale de
   `cost_estimate`: `price_per_second`, `duration_seconds`, `resolution`, `audio`. Es la lectura
   del contador y por eso se escribe con el simbolo de multiplicacion, no como prosa.
4. **Notas de normalizacion.** Ver 3.4.
5. **Linea de presupuesto.** Condicional, ver 3.5.

Contenedor: `rounded-lg border border-app-border bg-app-bg/40 p-3`. Fondo ligeramente MAS oscuro
que la tarjeta que lo contiene, no mas claro: es una lectura, un display, no una superficie
elevada. Coherente con el criterio del sistema de que los inputs son hundidos.

### 3.2 Estados del bloque

| Estado | Cuando | Tratamiento |
|---|---|---|
| `idle` | Aun no hay modelo resuelto | Cifra en `text-app-subtext` mostrando `$--.--`, desglose con el texto de 8.3. Misma altura que el estado normal, sin salto. |
| `estimating` | Peticion de estimate en vuelo | La cifra ANTERIOR se mantiene con `opacity-60` y aparece un punto pulsante de 6 px en `bg-app-accent` junto al calificador. Nunca se sustituye la cifra por un spinner: un precio que desaparece mientras decides es peor que uno ligeramente viejo, y ademas evita un salto de layout. |
| `ok` | Estimate correcto, sin bloqueo | Tratamiento base. |
| `warning` | `cost_guard.warning` no nulo, tipicamente `no_pricing` | Contenedor a `border-amber-700/50 bg-amber-900/20`, texto de aviso en `text-amber-200`. El CTA sigue habilitado (el plan permite generar sin tarifa si el cliente no mando `max_cost_usd`). |
| `blocked` | `cost_guard.would_block` o `budget.would_exceed` | Contenedor a `border-red-700/50 bg-red-900/20`, motivo en `text-sm text-red-300`. Es exactamente el tratamiento del bloque de error de `Settings.tsx`, reutilizado a proposito para que un error se lea igual en toda la app. La cifra se mantiene visible: el usuario necesita ver cuanto se pasa. CTA deshabilitado. |

### 3.3 Coherencia con el guardarrail

El bloque distingue los dos niveles del guardarrail (plan 1.6) porque la accion correctiva es
distinta en cada uno:

- **Por generacion** (`cost_guard_exceeded`): la peticion concreta es demasiado cara. Se arregla
  bajando duracion o resolucion. La linea de bloqueo nombra el techo efectivo
  (`effective_ceiling_usd`) y, si el techo viene del campo `max_cost_usd` de Advanced y no del
  global, lo dice, porque si no el usuario busca el problema en el sitio equivocado.
- **Presupuesto diario** (`daily_budget_exceeded`): la peticion podria ser correcta pero hoy ya no
  queda. No se arregla tocando los controles. Se dice explicitamente que la ventana es de 24 horas
  deslizantes.

El bloque nunca es la unica señal: el CTA se deshabilita a la vez. Y el CTA nunca se deshabilita
sin que el bloque explique por que.

### 3.4 Notas de normalizacion

Se renderizan como lista, cada una precedida de un glifo `^` o de una flecha, en
`text-xs text-amber-300`, con `mt-2 space-y-1`. Se muestran todas, sin truncar: son la unica
constancia de que la peticion enviada no es exactamente la escrita.

Aparecen tanto en el estimate como, ya congeladas, en la tarjeta de la task creada.

**Aviso para el techlead**: en el contrato (seccion 3.2 del plan) las `normalization_notes` de
ejemplo estan redactadas en castellano (`"Resolucion '1080p' ... requiere 8s"`), pero toda la UI
esta en ingles. El frontend las pinta literales, no puede traducirlas. Recomiendo que el backend
las genere en ingles. Mientras eso no ocurra, quedan precedidas del encabezado ingles
`Adjusted for this model:` para que al menos el marco sea coherente.

### 3.5 Presupuesto restante

La pastilla de la cabecera es el sitio canonico. Dentro del bloque de coste, la linea de
presupuesto aparece solo en dos casos, para no duplicar informacion sin motivo:

1. Cuando la generacion actual consumiria mas del 25 % de `remaining_usd`.
2. Cuando `would_exceed` es `true` (y entonces el bloque esta en estado `blocked`).

Formato: `text-xs text-app-subtext`, con las cifras en `tabular-nums`.

---

## 4. La tarjeta de task en sus 6 estados

Organismo `organisms/VideoTaskCard.tsx`. Base: `rounded-xl border border-app-border bg-app-card p-4`,
es decir el atomo `Card`. Nada de `bg-gray-*`.

### 4.1 Anatomia fija (la regla anti salto)

**La tarjeta tiene la misma estructura en los seis estados. Lo unico que cambia es el contenido
de las filas, nunca que filas existen.** En particular, la fila 3 es SIEMPRE una caja
`aspect-video w-full overflow-hidden rounded-lg`, exista video o no. Cuando llega el `<video>`, se
mete en una caja que ya tenia exactamente ese tamaño: la tarjeta no se mueve ni un pixel y las
tarjetas de debajo tampoco. Esta es la razon de ser de la reserva: la cola se refresca por polling
y sin reserva la pagina saltaria bajo el cursor del usuario mientras lee otra tarjeta.

```
+---------------------------------------------+
| [Ready] [Mock]                     Delete   |  1  estado + mock | accion destructiva
| A red paper boat sailing across a puddle    |  2  titulo o prompt, 1 linea
| +-----------------------------------------+ |
| |                                         | |  3  MEDIA SLOT, aspect-video SIEMPRE
| |            (video / vacio / error)      | |
| +-----------------------------------------+ |
| gemini/veo-3.1-lite · 8s · 1080p · audio    |  4  meta
| $0.42 actual   est. $0.64                   |  5  coste
| 17:03 · 2m 41s      [Download] [Reuse]      |  6  tiempos + acciones
+---------------------------------------------+
```

- Fila 1: badge de estado a la izquierda, y pegado a el la pastilla `Mock` si `is_mock`. El mock
  se coloca AQUI y no sobre el video porque califica la ejecucion, no el resultado, y el usuario
  tiene que verlo antes de interpretar un coste de `$0.00`. A la derecha, borrado en dos pasos
  (`Delete` que pasa a `Confirm?`), el mismo patron que `TrialCard.tsx`, sin modal.
- Fila 2: `line-clamp-1 text-sm font-medium text-app-text`. Muestra `title` si existe, si no el
  `prompt`. Es un `<button>` que despliega el prompt completo EN SITIO
  (`whitespace-pre-wrap text-xs text-app-subtext`), no un modal. Motivo: la cola es una superficie
  de escaneo y un prompt de video de dos frases no merece un modal, y ademas `PromptModal.tsx`
  arrastra `bg-gray-900` y `border-gray-800`, deuda que la regla 10 del plan prohibe propagar.
- Fila 4: `text-[11px] text-app-subtext truncate`, separadores `·`.
- Fila 5: ver 4.3.
- Fila 6: hora de creacion y duracion real (`duration_ms`) en `text-[10px] text-app-subtext`, y a
  la derecha las acciones del estado.

### 4.2 Badges de estado

Forma comun: `rounded-full px-2 py-0.5 text-[10px] font-medium`, mismo molde que el badge de
`TrialCard`. Texto siempre presente: el color nunca es el unico portador del estado.

| Estado | Etiqueta | Clases | Punto |
|---|---|---|---|
| `queued` | `Queued` | `bg-amber-400/10 text-amber-300` | punto estatico |
| `running` | `Running` | `bg-sky-400/10 text-sky-300` | punto con `animate-pulse` |
| `completed` | `Ready` | `bg-green-400/10 text-green-300` | sin punto |
| `failed` | `Failed` | `bg-red-400/10 text-red-300` | sin punto |
| `expired` | `Expired` | `bg-zinc-400/10 text-zinc-300` | sin punto |
| `cancelled` | `Cancelled` | `bg-zinc-400/10 text-zinc-400` | sin punto |
| mock | `Mock` | `bg-app-accent/10 text-purple-300` | pastilla aparte |

`expired` y `cancelled` comparten familia de color a proposito (ambos son "material muerto") y se
distinguen por texto y por intensidad: `expired` usa `zinc-300` porque el usuario pago por el,
`cancelled` usa `zinc-400`, mas apagado, porque lo detuvo el.

### 4.3 Coste real frente a estimado

Una sola linea, fila 5, `text-xs tabular-nums`:

- Sin `cost_actual`: `Est. $0.64` en `text-app-subtext`.
- Con `cost_actual`: la cifra real en `text-app-text font-medium` seguida de
  `est. $0.64` en `text-app-subtext`. La real manda visualmente porque es la que se cobra.
- Si `cost_actual.cost_usd` es mayor que la estimacion, la cifra real va en `text-amber-300`. No
  es un error, es informacion que el usuario merece ver sin buscarla.
- Mock: `$0.00 (mock)` en `text-app-subtext`.

### 4.4 Los seis estados, uno a uno

Estilo comun del media slot vacio: `flex items-center justify-center rounded-lg border border-dashed
border-app-border bg-app-bg/40 text-center`. Fondo mas oscuro que la tarjeta, coherente con el
criterio de "hueco hundido" del bloque de coste.

**1. `queued`.** El submit ya ocurrio, el proveedor todavia no ha empezado.
- Media slot: caja vacia, `text-xs text-app-subtext` con `Waiting for the provider` y debajo el
  reloj transcurrido en `text-[11px] tabular-nums`.
- Sin shimmer. El shimmer significa "hay trabajo en marcha" y aqui todavia no lo hay. Reservar la
  animacion para `running` hace que la animacion signifique algo.
- Acciones: `Cancel`.

**2. `running`.**
- Media slot: misma caja mas una banda de shimmer indeterminada
  (`animate-pulse` sobre `bg-app-input/60`, o un barrido lateral lento). Encima, dos lineas
  centradas: reloj transcurrido en `text-sm tabular-nums text-app-text` y espera tipica en
  `text-[11px] text-app-subtext`, tomada literal de `typical_wait`.
- Barra determinada SOLO si `progress` llega no nulo, cosa que el contrato marca como excepcional.
  En ese caso, `h-1 rounded-full bg-app-accent` sobre `bg-app-input`. En cualquier otro caso,
  jamas.
- Debajo del slot, la linea de permanencia: `Safe to close this page. Generation continues on the
  server.` Esta afirmacion es cierta por arquitectura (el polling vive en `video_worker.py`, plan
  1.3), no es un consuelo vacio.
- Acciones: `Cancel`.

**3. `completed`.**
- Media slot: `<video>` con `controls`, `preload="metadata"`, `playsInline`, clases
  `h-full w-full bg-black object-contain`. `bg-black` porque no hay poster y sin fondo negro el
  primer frame parpadea sobre el fondo de la tarjeta.
- Sin autoplay. Varias tarjetas visibles a la vez arrancando video seria hostil, y ademas costoso
  en ancho de banda.
- Fila 5 con coste real. Fila 6 con `Download` (enlace `download` a `video_url`), `Open` (nueva
  pestaña) y `Reuse settings`.
- Si `expires_at_hint` esta a menos de 24 horas, se añade bajo la fila 6 una linea
  `text-[11px] text-amber-300` con el aviso de caducidad. El fichero local nuestro no caduca, pero
  el aviso previene la sorpresa cuando el enlace del proveedor deje de responder.

**4. `failed`.**
- Media slot: NO se colapsa. La misma caja `aspect-video` aloja el panel de error, con
  `border-red-700/50 bg-red-900/20` y el texto en `text-sm text-red-300`, centrado.
- El texto principal es el microcopy mapeado de `error_code` (seccion 8.5), no el `error` crudo.
  El crudo va en un `<details>` con `<summary>` `Details` y contenido
  `whitespace-pre-wrap text-[11px] text-app-subtext`, incluyendo el `code:` literal para poder
  buscarlo o pegarlo.
- Acciones: `Reuse settings` y `Delete`. **No hay boton de reintentar.** `Reuse settings` rellena
  el formulario con los mismos parametros y NO envia: el usuario vuelve a ver el precio y pulsa
  Generate el mismo. Un reintento de un clic en una pantalla que cobra por clic es una trampa.

**5. `expired`.**
- Significa que el proveedor ya no aloja el fichero y nosotros no llegamos a descargarlo. Si
  `video_url` existe, la task NO es `expired` para nosotros y se pinta como `completed`.
- Media slot: caja vacia con `The provider no longer hosts this file.` en `text-xs text-app-subtext`.
- El coste se sigue mostrando: el dinero se gasto igual y ocultarlo seria deshonesto.
- Acciones: `Reuse settings` y `Delete`.

**6. `cancelled`.**
- Media slot: caja vacia, mas apagada (`text-app-subtext` con `opacity-80`), con el texto de 8.5.
- **Obligatorio**: se muestra el aviso de facturacion que el backend deja en `error`
  ("el provider puede facturar la generacion igualmente", plan 3.7), traducido al ingles en 8.5,
  en `text-[11px] text-amber-300`. Es el unico caso en el que un estado no terminal por decision
  del usuario puede seguir costando dinero, asi que no se puede omitir.
- Acciones: `Reuse settings` y `Delete`.

### 4.5 Transiciones

Al pasar de `running` a `completed`, el media slot cambia de contenido sin cambiar de caja.
Transicion permitida: `transition-opacity duration-200` sobre el contenido entrante. Prohibido
animar altura, porque no cambia. Sin rebote ni escala: es una herramienta profesional, no una
celebracion.

---

## 5. La espera larga

Es el problema de producto especifico de esta pantalla. Veo tarda segundos o minutos, PiAPI puede
tardar horas.

### 5.1 Regla dura

**Nunca se dibuja una barra de progreso que el contrato no respalda.** El campo `progress` viene
`null` en la practica totalidad de los casos. Una barra inventada, o peor, una barra animada con
un porcentaje calculado a ojo desde el tiempo transcurrido, convierte una espera larga en una
mentira, y cuando la barra llega al 90 % y se queda ahi el usuario deja de creerse la pantalla
entera. Espera indeterminada, siempre, salvo `progress` no nulo.

### 5.2 Las tres señales honestas

En este orden de peso dentro de la tarjeta en curso:

1. **Estado**: el badge `Running` con su punto pulsante. Responde a "esta vivo".
2. **Tiempo transcurrido**: contador ascendente, `tabular-nums`, formato `3m 12s` por debajo de
   una hora y `1h 04m` por encima. Responde a "cuanto llevo esperando".
   Detalle de correccion importante: el contador se **deriva** de `submitted_at` o `created_at`
   comparado con la hora actual, no se acumula en un contador local. Asi, cuando el usuario vuelve
   de otra pestaña (el hook pausa el polling con `visibilitychange`), el numero es correcto de
   inmediato y no da un salto delator ni se queda corto.
3. **Espera tipica**: el `typical_wait` del spec del modelo, literal, en `text-[11px]
   text-app-subtext`. Responde a "es normal". Es la unica referencia legitima de duracion que
   tenemos, porque viene del backend y no de una suposicion del frontend.

### 5.3 El umbral de paciencia

Cuando el tiempo transcurrido supera los 15 minutos, la tarjeta añade una cuarta linea, en tono
tranquilo y en `text-[11px] text-app-subtext`, no en ambar ni en rojo:
`Still working. Long queues are normal for this provider.`
No es una alerta. No hay nada que el usuario pueda hacer y una alerta solo generaria ansiedad.
El limite duro lo pone el backend (`VIDEO_TASK_TIMEOUT_MINUTES`, 180 por defecto) y cuando salte,
la task pasara a `failed` con un codigo claro y su microcopy.

### 5.4 Permiso explicito para irse

Este es el mensaje que hace utilizable la espera larga, y va en tres sitios:

1. En la tarjeta en curso, bajo el media slot:
   `Safe to close this page. Generation continues on the server.`
2. En la barra de la cola, un contador agregado cuando hay tasks activas: `2 running`, en
   `text-xs text-sky-300`. Da el estado global de un vistazo al volver.
3. En el toast o linea de confirmacion inmediata tras el submit (seccion 8.2), que es el momento
   exacto en que el usuario decide si se queda mirando o se va.

Opcional y recomendado: mutar `document.title` a `(2) Video Studio` mientras haya tasks activas,
para que la pestaña informe sin estar delante. Se restaura al quedar todo terminal.

### 5.5 Reincorporacion

Al volver a `/video` o al reactivarse la pestaña, la cola se recarga una vez de inmediato antes de
reanudar el backoff. El usuario que vuelve nunca ve un estado viejo esperando al siguiente tick.
Esto tambien evita el peor caso de la espera larga: volver despues de dos horas y ver `Running` en
algo que acabo hace noventa minutos.

---

## 6. Tokens y clases exactas

### 6.1 Tokens nuevos: ninguno

**Esta pantalla no añade ninguna entrada `@theme` a `index.css`.** Es una decision, no una
omision. Todo lo que necesita existe ya: los tokens `app-*` para la estructura, y la paleta por
defecto de Tailwind (`amber`, `sky`, `green`, `red`, `zinc`) para los estados semanticos, que es
exactamente lo que el codigo actual ya hace (`text-green-400` para el guardado correcto en
`Settings.tsx`, `border-red-700/50 bg-red-900/20 text-red-300` para su bloque de error).

Declarar `--color-app-status-queued` y compañia crearia un segundo sistema semantico compitiendo
con el existente para beneficio de una sola pantalla. El momento correcto para promover esos seis
colores a tokens es cuando el vocabulario de estados se extienda al lado de imagenes y haya dos
consumidores. Hoy hay uno.

Tampoco se añade la regla `content-visibility` de `.trial-card-item` para las tarjetas de video,
por lo explicado en 1.4.

### 6.2 Mapa de elemento a clases

| Elemento | Clases |
|---|---|
| Fondo de pagina | heredado de `AppLayout`, `bg-app-bg` (`#0f0f12`) |
| Cabecera | `PageHeader.Root` sin cambios (`border-b border-app-border bg-app-bg/95 backdrop-blur`) |
| Titulo de pagina | `PageHeader.Title`, ya es `text-xl font-semibold text-app-text` |
| Pastilla de presupuesto | `rounded-lg border border-app-border bg-app-card px-3 py-1.5` |
| Cuerpo | `flex-1 overflow-hidden p-6` (`p-4` por debajo de `md`) |
| Rejilla de dos columnas | `grid gap-6 xl:grid-cols-[minmax(360px,400px)_1fr]` |
| Panel del formulario | `flex h-full flex-col rounded-xl border border-app-border bg-app-card` |
| Zona de campos | `flex-1 space-y-6 overflow-y-auto p-4` |
| Pie fijo del formulario | `shrink-0 space-y-3 border-t border-app-border p-4` |
| Encabezado de grupo | `mb-3 text-xs font-semibold uppercase tracking-wide text-app-subtext` |
| Etiqueta de campo | atomo `Label` (`block text-xs font-medium text-app-subtext mb-1`) |
| Campo de texto | atomo `Input` |
| Prompt | atomo `Textarea` con `min-h-[140px] resize-y` |
| Desplegable | atomo `Select` |
| Slider | atomo `Range` |
| Segmento sin seleccionar | `min-h-9 rounded-lg border border-app-border bg-app-input px-3 py-1.5 text-sm text-app-subtext hover:text-app-text` |
| Segmento seleccionado | `border-app-accent bg-app-accent/15 text-app-text` |
| Segmento deshabilitado | `opacity-50 cursor-not-allowed` |
| Tarifa dentro del segmento | `text-[10px] tabular-nums text-app-subtext` |
| Chip de solo lectura | `rounded-md bg-app-input px-2 py-1 text-xs text-app-subtext` |
| Bloque de coste | `rounded-lg border border-app-border bg-app-bg/40 p-3` |
| Cifra de coste | `text-3xl font-semibold tabular-nums text-app-text` |
| Desglose de coste | `text-xs tabular-nums text-app-subtext` |
| Nota de normalizacion | `text-xs text-amber-300` |
| Bloque de coste, aviso | `border-amber-700/50 bg-amber-900/20` con texto `text-amber-200` |
| Bloque de coste, bloqueado | `border-red-700/50 bg-red-900/20` con texto `text-sm text-red-300` |
| CTA | atomo `Button variant="primary"` con `w-full` |
| Barra de la cola | `mb-4 flex flex-wrap items-center gap-3` |
| Titulo de la cola | `text-lg font-semibold text-app-text` |
| Rejilla de la cola | `grid gap-4 [grid-template-columns:repeat(auto-fill,minmax(320px,1fr))]` |
| Tarjeta de task | `rounded-xl border border-app-border bg-app-card p-4` (atomo `Card`) |
| Badge de estado | `rounded-full px-2 py-0.5 text-[10px] font-medium` mas su par de color (4.2) |
| Media slot | `aspect-video w-full overflow-hidden rounded-lg` |
| Media slot vacio | `flex items-center justify-center border border-dashed border-app-border bg-app-bg/40` |
| Video | `h-full w-full bg-black object-contain` |
| Meta de la tarjeta | `truncate text-[11px] text-app-subtext` |
| Coste de la tarjeta | `text-xs tabular-nums` |
| Marcas de tiempo | `text-[10px] text-app-subtext` |
| Panel de error | `border-red-700/50 bg-red-900/20 text-sm text-red-300` |
| Foco visible | `focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-app-accent` |

### 6.3 Radios, espaciado y tipografia

**Radios**, respetando la escala ya presente en el codigo:

| Uso | Radio |
|---|---|
| Tarjetas y paneles | `rounded-xl` (12 px), igual que el atomo `Card` |
| Controles, media slot, bloques internos | `rounded-lg` (8 px), igual que `Input`, `Select`, `Button` |
| Chips de solo lectura | `rounded-md` |
| Badges de estado y puntos | `rounded-full` |

No se mezclan radios grandes en elementos pequeños: un chip de 20 px de alto con `rounded-xl`
parece una pildora deformada.

**Espaciado.** Base de 4 px (la de Tailwind). Escala en uso:
`gap-2` entre elementos hermanos pequeños (segmentos, chips), `gap-3` entre campos de una fila,
`space-y-4` entre campos de un grupo, `space-y-6` entre grupos, `gap-4` en la rejilla de la cola,
`gap-6` entre las dos columnas, `p-4` dentro de tarjetas y paneles, `p-6` de la pagina.
Padding simetrico siempre.

**Tipografia.** Se reutiliza la escala que ya existe, con una sola incorporacion:

| Rol | Clases | Origen |
|---|---|---|
| Titulo de pagina | `text-xl font-semibold` | `PageHeader.Title` |
| Titulo de seccion | `text-lg font-semibold` | `TrialToolbar` |
| Encabezado de grupo | `text-xs font-semibold uppercase tracking-wide` | nuevo, justificado en 2.1 |
| Etiqueta de campo | `text-xs font-medium` | atomo `Label` |
| Cuerpo y controles | `text-sm` | `Input`, `Button` |
| Meta | `text-[11px]` | `TrialCard` |
| Micro (badges, marcas de tiempo) | `text-[10px]` | `TrialCard` |
| **Cifra de coste** | `text-3xl font-semibold tabular-nums` | **nuevo**, unico numero heroe |

`tabular-nums` es obligatorio en todo numero que se actualice en vivo o que se lea en columna:
coste, tarifa por segundo, duracion, reloj transcurrido, presupuesto.

**Profundidad.** Una sola estrategia, la del sistema actual: bordes de 1 px mas desplazamientos
muy pequeños de luminosidad entre superficies (`#0f0f12` fondo, `#1c1c21` tarjeta, `#25252b`
input). Ninguna sombra nueva. La unica sombra permitida es la que ya define el atomo `Card` con
`accent`, y esta pantalla no la usa.

---

## 7. Estados de imagen (F-020 y F-021)

Organismo `organisms/VideoImageInput.tsx`. No se reutiliza `ImageUploader.tsx` tal cual, por la
regla 10 del plan (arrastra `bg-gray-*`), pero si se reutiliza su comportamiento.

### 7.1 Forma

**La zona de subida tiene `aspect-video`, la misma caja que el media slot de la tarjeta.** Rima
sistemica deliberada: la entrada se previsualiza con la forma de la salida, y el usuario ve de
inmediato si su imagen encaja en el encuadre o va a recortarse.

Contenedor: `flex aspect-video w-full items-center justify-center rounded-lg border border-dashed
border-app-border bg-app-bg/40 transition-colors`.

### 7.2 Un uploader (i2v, F-020)

Va en el grupo SHOT, encima del prompt: la imagen es el sujeto y el prompt describe que le pasa.
Etiqueta `Source image`.

### 7.3 Dos uploaders (first + last, F-021)

`grid grid-cols-2 gap-3` con una relacion visual explicita entre ambos:

```
+----------------+   ->   +----------------+
|  First frame   |        |   Last frame   |
|   (preview)    |        |   (empty)      |
+----------------+        +----------------+
```

- Etiquetas `First frame` y `Last frame`.
- Conector: una flecha `->` centrada verticalmente en el hueco entre los dos, `text-app-subtext`,
  `aria-hidden` (la relacion ya la dicen las etiquetas). Por debajo de `sm` los uploaders se
  apilan y la flecha rota a vertical.
- El uploader de `Last frame` esta **deshabilitado hasta que existe el primero**, con el motivo
  escrito debajo. Es el caso canonico de "deshabilitar con motivo" de la seccion 2.3.
- En cuanto ambos existen y el modelo es Veo con `first_last_forces_duration`, aparece de
  inmediato la nota de los 8 segundos forzados, en el mismo tratamiento de nota de normalizacion
  (`text-xs text-amber-300`), y la duracion se bloquea en 8s como en 2.3.

### 7.4 Estados de cada uploader

| Estado | Tratamiento |
|---|---|
| `empty` | Borde discontinuo, icono opcional y microcopy 8.6. `hover:border-app-subtext`. |
| `dragover` | `border-app-accent bg-app-accent/5`. El unico cambio es el color del borde y un tinte, sin escalado ni sombra. |
| `uploading` | La caja MANTIENE su tamaño. Nombre de fichero truncado y **barra de progreso determinada real**, `h-1 rounded-full bg-app-accent`. Aqui si esta permitida una barra, y no contradice la seccion 5: el progreso de una subida es medible de verdad (bytes enviados sobre bytes totales), a diferencia del progreso de una generacion, que no lo es. |
| `ready` | Previsualizacion `h-full w-full object-cover`, y superpuesta abajo una franja `bg-black/60 px-2 py-1 text-[10px] text-white` con nombre, dimensiones (`1920x1080`) y peso. Boton de quitar arriba a la derecha, `rounded-md bg-black/60 p-1 text-white hover:bg-black/80`, con `aria-label`. |
| `error` | La caja pasa a `border-red-700/50 bg-red-900/20` y muestra el microcopy mapeado del codigo (`unsupported_image_format`, `upload_too_large`, `public_url_unavailable`) en `text-xs text-red-300`, mas `Try another file`. La imagen anterior, si la habia, se conserva: un fallo de subida no destruye lo que ya funcionaba. |

Nota de coherencia para F-020: cuando el proveedor no acepta imagen local (`accepts_local_image:
false`, PiAPI), el backend sube la imagen a un alojamiento publico. Eso merece una linea de aviso
bajo el uploader, no silencio, porque el usuario esta publicando un fichero suyo en un tercero.
Microcopy en 8.6.

---

## 8. Microcopy (English)

Todo el texto visible de la interfaz va en ingles, como el resto de la app. Reglas de redaccion:

- Frase completa con punto en avisos y errores; sin punto en etiquetas y botones.
- Un error dice **que ha pasado** y despues **que hacer**. Nunca culpa al usuario.
- El `code` crudo no aparece en la linea principal: vive en el `Details`.
- Nada de signos de exclamacion. Nada de "Oops".
- Sentence case en botones y etiquetas (`Generate video`, no `Generate Video`).

### 8.1 Cabecera y navegacion

| Elemento | Texto |
|---|---|
| Nav item | `Video` |
| Titulo de pagina | `Video Studio` |
| Descripcion | `Text to video. Billed per second of output.` |
| Pastilla de presupuesto | `$8.76 left today` / secundario: `of $10.00` |
| Presupuesto agotado | `Daily budget spent` |

### 8.2 Formulario

| Elemento | Texto |
|---|---|
| Grupo A | `Engine` |
| Grupo B | `Shot` |
| Grupo C | `Output` |
| Grupo D | `Advanced` |
| Provider | `Provider` |
| Model | `Model` |
| Linea de identidad | `Typical wait: {typical_wait}` |
| Prompt | `Prompt` |
| Placeholder de prompt | `Describe the shot: subject, action, camera move, lighting.` |
| Duration | `Duration` |
| Sufijo de duracion | `s` |
| Resolution | `Resolution` |
| Tarifa por segmento | `$0.08/s` |
| Sin tarifa | `no rate` |
| Aspect ratio | `Aspect ratio` |
| Audio (fijo) | `Audio: always on` |
| Audio (opcional) | `Generate audio` |
| Frame rate | `Frame rate` |
| Negative prompt | `Negative prompt` |
| Placeholder | `What to keep out of the shot.` |
| Title | `Title` (con el `(optional)` del atomo `Label`) |
| Placeholder de title | `A short label for the queue` |
| Cost ceiling | `Cost ceiling for this run` |
| Ayuda del ceiling | `Can only lower the {max_cost_usd} limit, never raise it.` |
| CTA por defecto | `Generate video` |
| CTA enviando | `Submitting...` |
| CTA sin prompt | `Generate video` (deshabilitado, motivo arriba) |
| Confirmacion tras submit | `Queued. You can leave this page, generation continues on the server.` |

### 8.3 Bloque de coste

| Situacion | Texto |
|---|---|
| Sin modelo resuelto | `Pick a model to see the price.` |
| Calificador | `estimated` |
| Desglose | `{price}/s x {duration}s · {resolution} · audio on` |
| Sin audio | `... · no audio` |
| Estimando | `updating` |
| Encabezado de notas | `Adjusted for this model:` |
| Consumo alto del presupuesto | `Uses ${cost} of the ${remaining} left today.` |
| Sin tarifa registrada (aviso) | `No published rate for this resolution. This run will be billed by the provider at an unknown price.` |
| Coste real por encima | `The provider billed more than the estimate.` |

### 8.4 Claves y proveedores

| Situacion | Texto |
|---|---|
| Pastilla | `Key required` |
| Motivo bajo el CTA | `Add your {PROVIDER} key in Settings to use this model.` |
| Enlace | `Open Settings` |
| Pastilla mock | `Mock` |
| Nota del mock | `Mock provider. No API call, no cost, returns a sample file.` |
| Modelo obsoleto | `Deprecated on {date}.` |

### 8.5 Errores, uno por cada `code` del contrato

Todos aparecen dentro del bloque de coste (si ocurren al estimar o al enviar) o en el media slot
de la tarjeta (si son el `error_code` de una task fallida).

| `code` | Texto visible |
|---|---|
| `unknown_provider` | `That provider is not available. Reload the page to refresh the model list.` |
| `unknown_model` | `That model is not available anymore. Pick another one from the list.` |
| `invalid_resolution` | `This model does not support that resolution. Pick one of the listed options.` |
| `invalid_duration` | `This model does not support that duration. Pick one of the listed options.` |
| `unsupported_mode` | `This model cannot do that. Choose a different model or a different mode.` |
| `missing_image` | `This mode needs a source image. Add one before generating.` |
| `provider_key_missing` | `No API key for this provider. Add it in Settings and try again.` |
| `cost_guard_exceeded` | `This run would cost ${cost}, over your ${ceiling} per run limit. Shorten the clip or lower the resolution.` |
| `daily_budget_exceeded` | `This run would go over your ${budget} daily budget. ${remaining} is left in the current 24 hour window.` |
| `no_pricing` | `No published rate for this resolution, so the cost cannot be checked against your limit. Remove the cost ceiling to run anyway.` |
| `submit_failed` | `The provider rejected the request. Nothing was charged. Check the details below and try again.` |
| `public_url_unavailable` | `This provider needs a public image URL and the upload host is not configured. Add Cloudinary credentials in Settings.` |
| `unsupported_image_format` | `That file type is not supported. Use PNG, JPEG or WebP.` |
| `upload_too_large` | `That image is too large. Use a file under the size limit and try again.` |
| `task_not_found` | `This generation is no longer in the queue. It may have been deleted.` |
| `mock_fixture_missing` | `Mock mode has no sample files. Point VIDEO_MOCK_FIXTURES_DIR at a folder with at least one MP4.` |
| `submit_interrupted` | `The server restarted before this request reached the provider. Nothing was charged. Submit it again.` |
| Array de FastAPI | `Some values are not valid: {first message}.` |
| Codigo desconocido | `Something went wrong. See the details below.` |
| Red caida | `Cannot reach the server. Your generations keep running, this page will catch up when the connection returns.` |

### 8.6 Cola, tarjetas y uploaders

| Elemento | Texto |
|---|---|
| Titulo de la cola | `Queue ({total})` |
| Activas | `{n} running` |
| Filtro | `All statuses` / `Queued` / `Running` / `Ready` / `Failed` / `Expired` / `Cancelled` |
| Recargar | `Refresh` |
| Paginacion | `Previous` / `Next` / `Page {n} of {m}` |
| Vacio (sin nada) | `No videos yet. Your first generation will show up here.` |
| Vacio (con filtro) | `No videos with that status.` |
| Badges | `Queued` / `Running` / `Ready` / `Failed` / `Expired` / `Cancelled` |
| Slot en cola | `Waiting for the provider` |
| Slot en curso | `{elapsed}` mas `Typical wait: {typical_wait}` |
| Permanencia | `Safe to close this page. Generation continues on the server.` |
| Umbral de paciencia | `Still working. Long queues are normal for this provider.` |
| Slot caducado | `The provider no longer hosts this file.` |
| Slot cancelado | `Cancelled before it finished.` |
| Aviso de cancelacion | `Cancelling only stops polling here. The provider may still bill this generation.` |
| Coste estimado | `Est. ${cost}` |
| Coste real | `${actual} actual` mas `est. ${estimate}` |
| Coste mock | `$0.00 (mock)` |
| Caducidad proxima | `The provider copy expires {when}. Download it if you want to keep it.` |
| Acciones | `Download` / `Open` / `Cancel` / `Reuse settings` / `Delete` / `Confirm?` |
| Detalles de error | `Details` |
| Uploader vacio | `Drop an image here or click to choose` |
| Formatos aceptados | `PNG, JPEG or WebP` |
| Uploader subiendo | `Uploading {filename}...` |
| Quitar imagen | `Remove image` |
| Segundo uploader bloqueado | `Add the first frame before the last one.` |
| Aviso de subida publica | `This provider needs a public URL, so the image is uploaded to your image host before generating.` |
| Nota de 8 segundos | `First and last frame runs are always 8s on this model.` |
| Reproductor | `Generated video` (para `aria-label`) |

---

## 9. Accesibilidad

### 9.1 Contraste verificado

Ratios calculados sobre los valores reales de `index.css`. Umbrales: 4.5 para texto normal,
3.0 para texto grande y para indicadores de interfaz.

| Par | Sobre `#0f0f12` | Sobre `#1c1c21` | Veredicto |
|---|---|---|---|
| `app-text` `#f4f4f5` | 17.41 | 15.44 | AA y AAA |
| `app-subtext` `#a1a1aa` | 7.47 | 6.62 | AA y AAA |
| `app-accent` `#a855f7` | 4.84 | 4.29 | Ver 9.2 |
| `app-subtext` sobre el media slot `bg-app-bg/40` | 6.25 | 6.25 | AA |
| `amber-300` sobre `bg-amber-400/10` en tarjeta | 11.08 | 9.60 | AA |
| `sky-300` sobre `bg-sky-400/10` en tarjeta | 9.95 | 8.56 | AA |
| `green-300` sobre `bg-green-400/10` en tarjeta | 11.49 | 9.94 | AA |
| `red-300` sobre `bg-red-400/10` en tarjeta | 8.94 | 7.79 | AA |
| `zinc-300` sobre `bg-zinc-400/10` en tarjeta | 11.25 | 9.78 | AA |
| `zinc-400` sobre `bg-zinc-400/10` en tarjeta | 6.49 | 5.64 | AA |
| `purple-300` sobre `bg-app-accent/10` en tarjeta | 9.88 | 8.61 | AA |
| `red-300` sobre `bg-red-900/20` en tarjeta | 8.43 | 8.43 | AA |
| `amber-200` sobre `bg-amber-900/20` en tarjeta | 12.48 | 12.48 | AA |
| `app-accent` como borde sobre `bg-app-input` | 3.85 | 3.85 | AA para interfaz |

Todos los pares de la seccion 6 estan en esta tabla. Colores explicitamente **prohibidos** en esta
pantalla: `zinc-500` `#71717a` (3.51 sobre tarjeta, falla para texto) y cualquier `*-600` o mas
oscuro como color de texto.

### 9.2 Dos avisos honestos sobre el acento

1. `text-app-accent` sobre `bg-app-card` da 4.29, por debajo de 4.5. **No se usa el acento como
   color de texto pequeño sobre tarjeta.** Sobre el fondo de pagina si (4.84). Donde haga falta
   texto con sabor violeta sobre tarjeta, se usa `purple-300` `#d8b4fe` (9.60). Por eso la
   pastilla `Mock` lleva `text-purple-300` y no `text-app-accent`. Como color de borde, de fondo
   tintado o de indicador de foco, el acento es correcto en todas partes (supera 3.0).
2. **Deuda preexistente que esta feature NO arregla, para conocimiento del techlead**: el atomo
   `Button variant="primary"` pinta `text-white` sobre `bg-app-accent` `#a855f7`, que da 3.96 y
   por tanto no llega a AA para texto normal. Afecta a toda la app, no solo a `/video`. El arreglo
   minimo, si se quiere abordar, es intercambiar base y hover del atomo (blanco sobre
   `#9333ea` da 5.38, que si cumple). No lo hace F-019: cambiar un atomo compartido dentro de una
   feature de video seria un cambio de alcance encubierto. Se deja anotado.

### 9.3 Foco visible

El sistema actual solo resuelve el foco de campos de texto (`focus:border-app-accent
focus:ring-1 focus:ring-app-accent/40`, que sobre `bg-app-input` da 3.85 y es valido).
Botones y tarjetas se quedan hoy con el anillo por defecto del navegador.

Para esta pantalla, todo elemento enfocable lleva
`focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2
focus-visible:outline-app-accent`. Verificado: el acento da 4.84 sobre el fondo de pagina y 4.29
sobre tarjeta, ambos por encima del 3.0 exigido a un indicador de foco.
Se usa `focus-visible` y no `focus` para que el anillo no aparezca al hacer clic con raton.
Recomendacion (decide el techlead): mover esa misma linea al atomo `Button` para arreglarlo en
toda la app de una vez.

Orden de tabulacion: es el del DOM y el DOM sigue el orden de lectura. Ningun `tabindex` positivo.
El pie fijo del formulario va DESPUES de los campos en el DOM, que es donde el usuario espera
encontrar el boton.

### 9.4 El reproductor

- Se usan los **controles nativos** (`controls`). No se construye un reproductor propio: los
  controles nativos ya son accesibles por teclado y estan etiquetados y traducidos por el sistema
  operativo, y cualquier reimplementacion seria peor.
- El elemento lleva `aria-label` descriptivo: `Generated video: {title o primeros 60 caracteres
  del prompt}`. Sin eso, un lector de pantalla anuncia solo "reproductor de video".
- Los botones propios (`Download`, `Open`, `Delete`) van en la fila de acciones, **fuera** del
  media slot. Nunca superpuestos al video: taparian la barra de controles nativa y crearian una
  zona donde un clic hace algo distinto de lo que parece.
- Sin `autoplay`. Un video que arranca solo, con audio, en una rejilla de varias tarjetas es
  hostil, y ademas ignora la preferencia del usuario.

### 9.5 Anuncios y region viva

- La cola NO es una region viva. Marcar la lista entera como `aria-live` haria que cada tick de
  polling reanunciase todo.
- En su lugar, un unico anunciador visualmente oculto (`sr-only`) con `aria-live="polite"`, que
  se actualiza **solo en transiciones terminales**: `Video ready: {title}`, `Generation failed:
  {title}`, `Generation cancelled: {title}`.
- El reloj de tiempo transcurrido lleva `aria-hidden="true"`. Un numero que cambia cada segundo
  dentro de una region viva es inutilizable con lector de pantalla.
- El bloque de coste lleva `role="status"`. Anuncia el precio nuevo cuando se estabiliza, no
  durante el estado `estimating`, para no leer precios intermedios mientras el usuario teclea.

### 9.6 Movimiento

Hay animaciones que duran horas (el shimmer de una task en curso), asi que respetar la preferencia
del sistema no es opcional:

- Shimmer del media slot y punto pulsante del badge: `motion-reduce:animate-none`.
- Con movimiento reducido, el estado en curso se comunica solo con el badge, el texto y el reloj,
  que ya son suficientes por si mismos. Ninguna informacion vive unicamente en la animacion.
- Transiciones de color: `transition-colors` con la duracion por defecto, como el resto de la app.
  Sin rebote, sin escalado, sin resortes.

### 9.7 Reglas transversales

- **El color nunca es el unico portador de significado.** Cada badge lleva texto. Cada campo
  bloqueado lleva su motivo escrito. Cada bloque de coste bloqueado lleva su frase.
- Los controles segmentados son `<fieldset>` con `<legend>` (la etiqueta del campo) y radios
  nativos: agrupacion y navegacion con flechas gratis.
- Areas de pulsacion: `min-h-9` (36 px) en segmentos y botones pequeños de la tarjeta.
- El texto puede escalar al 200 % sin que se rompa nada: no hay alturas fijas en pixeles salvo la
  reserva `aspect-video`, que es proporcional por definicion.
- El borrado en dos pasos (`Delete` que pasa a `Confirm?`) cambia el nombre accesible del boton,
  que se anuncia al recibir foco. Matiz sobre el patron actual de `TrialCard`: el estado
  `Confirm?` no debe expirar por temporizador mientras el boton tenga el foco, porque un usuario
  de teclado o de lector de pantalla puede tardar mas de tres segundos en confirmar.
- Los enlaces de descarga son `<a download>` reales, no `<button>` con JavaScript: menu
  contextual, "abrir en pestaña nueva" y gestor de descargas siguen funcionando.

---

## Apendice: notas para el techlead

1. **`normalization_notes` en castellano.** El contrato las ejemplifica en castellano y la UI esta
   en ingles. El frontend las pinta literales. Recomiendo generarlas en ingles en el backend
   (seccion 3.4 de este documento).
2. **Contraste del boton primario.** Blanco sobre `#a855f7` da 3.96 y no cumple AA para texto
   normal. Afecta a toda la app. F-019 no lo toca. Arreglo minimo documentado en 9.2.
3. **Foco visible en el atomo `Button`.** Hoy no lo tiene. Esta pantalla lo añade en sus propias
   llamadas. Promoverlo al atomo arreglaria la app entera con una linea, pero es un cambio
   transversal y lo decide el techlead.
4. **Cero tokens nuevos.** Decision razonada en 6.1. Si en el futuro el lado de imagenes adopta el
   mismo vocabulario de estados, ese es el momento de promover los seis colores a entradas
   `@theme`.
5. **Paginacion en ingles.** La paginacion de trials en `ExperimentDetail.tsx` esta en castellano
   (`Anterior`, `Siguiente`, `Pagina X de Y`) mientras el resto de la app esta en ingles. La cola
   de video usa ingles. Queda la inconsistencia en la pantalla de experimentos, fuera del alcance
   de F-019.
