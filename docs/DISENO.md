# Diseño del programa — autoría y decisiones

**Diseño de producto, flujo y dirección:** Jaime Adolfo Crispi Torres (director del canal MERIDIANO).
**Implementación asistida:** OpenCode (código PyQt6, SQLite, Git local, documentación técnica).
**Versión:** 1.0 · diciembre de 2026.

Este documento deja constancia de que la arquitectura de información, la organización en
secciones y pestañas, el rol de cada sección, la memoria del canal, la edición manual y el
versionado local de assets son **decisiones de diseño de Jaime**, plasmadas en sus prompts
(ver `PROMPTS.md`). OpenCode tradujo esas decisiones a una implementación concreta y
propuso los detalles técnicos necesarios para que funcionaran.

## 1. Principios de diseño

1. **OpenCode sigue siendo el centro de producción.** La interfaz no intenta reemplazar el
   chat ni automatizar publicaciones: es el lugar donde se visualiza, se comenta, se
   corrige y se guarda la memoria. Todo lo que se escribe se exporta en texto plano a una
   bandeja que OpenCode puede leer.
2. **Todo editable manualmente.** Ningún dato descriptivo queda bloqueado: metadatos de
   assets, proyecto, guiones, documentos de marca, marketing, informes, comentarios,
   anotaciones, respuestas, identidad y recuerdos.
3. **Primero los proyectos.** El nivel superior muestra los episodios como tarjetas con su
   miniatura real; el detalle del proyecto se organiza con un sidebar de cuatro secciones
   (Contenido, Marketing, Previsualización, Comentarios y respuestas) y pestañas internas.
4. **Memoria al mismo nivel que los proyectos.** Identidad, descripción, Pedernal, tratado,
   preferencias y recuerdos forman un destino propio en la barra superior.
5. **Todo se guarda en disco y se puede revertir.** SQLite para el estado estructurado;
   Git local para versionar y restaurar assets y documentos; exportaciones legibles para
   OpenCode.
6. **Estética editorial coherente con MERIDIANO.** Paleta y tipografías del Tratado del
   Canal: obsidiana `#0B0F14`, pizarra `#1C2430`, ámbar `#F4A63A`, cobre `#C67B2E`, hueso
   `#F2EADF` y niebla `#9AA3AD`; Fraunces para display e Inter para texto.

## 2. Arquitectura de información

```text
┌──────────────────────────────────────────────────────────────────────────┐
│  Rail  │  Nivel superior                                                   │
│  ●     │  ● Proyectos  →  rejilla de tarjetas con miniatura del video      │
│  grid  │  ● Memoria    →  Recuerdos · Identidad · Pedernal · Tratado ·    │
│  book  │                  Preferencias                                     │
└──────────────────────────────────────────────────────────────────────────┘
                              │ clic en tarjeta
                              ▼
┌──────────────┬───────────────────────────────────────────────────────────┐
│ Sidebar      │  Cabecera del proyecto + acciones (Editar, Sincronizar)    │
│ del proyecto │  ┌─────────────────────────────────────────────────────┐  │
│              │  │ Pestañas de la sección activa                        │  │
│ 01 Contenido │  │                                                      │  │
│ 02 Marketing │  │  Contenido: lista · detalle/visor · comentarios      │  │
│ 03 Previsual.│  │  Marketing: pestañas + comentarios                   │  │
│ 04 Comentarios│ │  Previsualización: video + timeline + anotaciones   │  │
│              │  │  Comentarios y respuestas: bandeja + editor          │  │
│              │  └─────────────────────────────────────────────────────┘  │
└──────────────┴───────────────────────────────────────────────────────────┘
```

### 2.1. Sección Contenido

- **Patrón de tres paneles** en las pestañas de activos: lista filtrable (izquierda),
  detalle del activo (centro) y panel de comentarios (derecha). El panel de comentarios
  permite comentar el elemento seleccionado o cambiar a «Ver toda la sección».
- **Clips de video:** el detalle incluye reproductor embebido, póster de respaldo,
  procedencia/atribución, ficha técnica completa y acciones (editar metadatos, versiones,
  abrir archivo/carpeta, abrir fuente, copiar cita).
- **Clips de voz:** reproductor con forma de onda, texto narrado y ficha técnica de audio.
- **Música:** cabecera de mood, reproductor, uso en el episodio con desglose de cues,
  atribución/licencia y ficha técnica.
- **Papers y fuentes:** anotación destacada, estado del PDF (adjunto o solo enlace),
  acción para adjuntar PDF y metadatos de la fuente.
- **Guión:** sub-pestañas por archivo, visor Markdown tipografiado, edición en el lugar con
  guardado y versionado automático del contenido anterior.

### 2.2. Sección Marketing

Cuentas conectadas, redes sociales/publicaciones, estrategia de contenido (documentos
Markdown editables) y evaluaciones/informes IA (CRUD + exportación `.md`). El panel de
comentarios acompaña a las cuatro pestañas.

### 2.3. Sección Previsualización

Reproductor del video del episodio (export, Shorts o archivo elegido). Debajo, un timeline
con marcadores por color y el playhead. A la derecha, el compositor de anotaciones y la
lista de tarjetas. El botón «Dibujar zona» permite arrastrar un rectángulo sobre el
fotograma; la región se guarda normalizada y se dibuja como overlay cuando la anotación
está seleccionada o cerca de su instante.

### 2.4. Sección Comentarios y respuestas

Bandeja de comentarios de audiencia clasificados por tipo, con pestañas y contadores.
Selección de un comentario y editor de respuesta con plantillas, borrador, guardado como
respondido, archivo y copia al portapapeles.

### 2.5. Nivel superior Memoria

- **Recuerdos:** tarjetas con categoría, etiquetas, fijado y CRUD; búsqueda y filtro;
  exportación a la bandeja de OpenCode.
- **Identidad del canal:** cabecera visual + formulario completo + paleta.
- **Pedernal:** imagen de referencia + ficha editable + prompt canónico.
- **Tratado del canal** y **Preferencias de contenido:** documentos Markdown editables
  con historial Git.

## 3. Decisiones de experiencia de usuario

- **Paleta y tipografía del tratado** para que la herramienta se sienta parte de MERIDIANO
  y no un panel genérico.
- **Densidad controlada:** listas con paginación («Mostrar más»), búsqueda inmediata y
  filtros por origen/nivel/capítulo para manejar cientos de assets sin degradar la interfaz.
- **Feedback constante:** toasts tras guardar, versionar, restaurar, comentar o anotar.
- **Acciones destructivas protegidas:** confirmaciones propias con explicación de qué se
  borra y qué no (p. ej. eliminar un comentario no afecta la plataforma real).
- **Diálogos de edición agrupados:** metadatos comunes + «Otros campos (clave: valor)» para
  editar cualquier metadato sin perder los campos técnicos derivados del archivo.
- **Estados vacíos explicativos:** cada sección explica qué aparecerá cuando existan datos
  y ofrece la acción principal.

## 4. Límites deliberados de la v1.0

- No publica en YouTube/TikTok ni envía respuestas a APIs externas: prepara y guarda el
  texto para copiarlo o para que OpenCode lo use.
- Las cuentas conectadas son un registro de estado, no una integración OAuth.
- La restauración Git de videos muy grandes puede tardar y ocupar espacio (Git guarda
  objetos completos); la interfaz avisa a partir de 150 MB por archivo.
- No se versionan automáticamente todos los assets al instalar: el versionado es por
  archivo/documento (manual o automático al editar desde la app o vía CLI).

Ver `ROADMAP.md` para la evolución propuesta.

## 5. Ampliación v1.1 — capa MCP y skills

A pedido de Jaime se añadió una capa de comunicación directa entre OpenCode y System:

- **Capa MCP local `meridiano-system`**: las operaciones que antes se hacían leyendo la
  bandeja y escribiendo SQLite a mano ahora son herramientas MCP con validación y
  confirmaciones (`delete_*` exige `confirm=True`).
- **Tres skills** que documentan el flujo de trabajo: operar la bandeja, versionar/restaurar
  assets y mantener la memoria del canal.
- El diseño sigue siendo de Jaime; la implementación de la capa MCP y las skills fue
  desarrollada con OpenCode siguiendo sus prompts (`docs/PROMPTS.md`, sección 1.6 y 2.13).


## 6. Ampliación v1.2 — skill de arranque e integración de create-video

A pedido de Jaime se añadió la skill `iniciar-meridiano-system` (con `scripts/start_system.py`)
para abrir y verificar la interfaz de forma reproducible, y se integraron los flujos de System
dentro de la skill maestra `create-video` (contexto, reglas de integración, tabla fase → System
y bloques System en las fases 0–12). Ver `docs/PROMPTS.md` secciones 1.7 y 2.14.


## 7. Ampliación v1.3 — rendimiento con hilos y C

A pedido de Jaime se perfiló y optimizó System: cargas en hilos (sincronización con
`ThreadPoolExecutor`, transacción SQLite única, pestañas perezosas, `QThreadPool` para
formas de onda y pósters), binding de C compilado con gcc (`_native.c`) para el cálculo
de envolventes y benchmark reproducible. Evidencia y límites en `docs/RENDIMIENTO.md`.
Ver `docs/PROMPTS.md` secciones 1.8 y 2.15.


## 8. Ampliación v1.4 — editor de guion con diseños visuales

A pedido de Jaime, porque a veces los modelos LLM no son buenos en diseño visual y hacía falta
una dirección más clara: al pulsar **Editar guion** se abre una pantalla dividida para
seleccionar fragmentos del guion y crear **diseños visuales** con título, tipo, descripción y
adjuntos de imagen/video. Cada diseño queda anclado al trozo exacto del guion (cita, líneas y
offsets que se reanclan al guardar) y se exporta a la bandeja y a la capa MCP para que el
modelo lo lea asociado a ese fragmento e implemente lo descrito.
Ver `docs/PROMPTS.md` secciones 1.9 y 2.16.


## 9. Ampliación v1.5 — Marketing Scorecard

El **Scorecard** (petición del director) añade una capa de lectura ejecutiva sobre las
campañas sin tocar los informes Markdown. Cada `Marketing/CAMPANA_EPxx_.../` gana un
`scorecard.json` versionado (`meridiano.scorecard/1`) con score ponderado, metas con
estado, KPIs con referencias de industria, alertas, embudo, tendencia entre checkpoints,
rendimiento por pieza (Shorts/TikTok), fuentes de tráfico, línea de tiempo y veredicto
tomado del informe IA. Decisiones de diseño: la fuente de verdad es el JSON de la
campaña (SQLite solo cachea en `scorecards`); regenerar conserva las ediciones manuales y
nunca sobrescribe informes; lo que falta se muestra como «sin dato»; la pestaña Scorecard
es la primera de Marketing y permite comparar todas las campañas del canal. Ver
`docs/MARKETING_SCORECARD.md` y `docs/PROMPTS.md` secciones 1.10 y 2.17.
