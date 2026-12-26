# Prompts y diseño del programa

> **Autoría del diseño:** Jaime Adolfo Crispi Torres (director del canal MERIDIANO).
> La idea, el diseño funcional, la organización en secciones y pestañas, las correcciones
> y las ampliaciones de este programa son suyas. OpenCode actuó como implementador
> (arquitectura de software, código PyQt6, SQLite y Git) bajo esas instrucciones.
>
> Este documento conserva **literalmente** los prompts originales y, a continuación,
> su versión **corregida y extendida** para dejar constancia clara de quién diseñó el
> programa y de cómo se tradujo el diseño a la primera versión.

---

## 1. Prompts originales (texto literal de Jaime)

### 1.1. Prompt inicial — diseño de System

```text
Quiero pasar a una fase mas profesional y crear un sistema que sirva de proyecto de portafolio para la creación de contenido.

Para ello crea una interfaz de escritorio en una nueva carpeta llamada System. La idea es que sigamos pudiendo utilizar opencode esta interfaz es para la comunicación, actualizaciones y visualizacion. Para ello vamos a organizar todo en pestañas con tabs. El nivel superior en proyectos que tengan el thumbnail del video al hacer click tenemos una interfaz con un sidebar con secciones, cada sección a su vez tiene pestañas

Categoria 1: Contenido. Contiene todos los contenidos que se usan como materia prima para el video y tiene una serie de pestañas:
- Clips de video, son todos los clips de video y si se clickean hay una vista previa. Metadatos: Creador, Fuente, Duración, Formato (todos los metadatos de video). Si son de creación propia, la fecha de creación una descripción etc. 
- Clips de voz, son todos los clips de voz tts generados con qwentts con todos los metadatos del audio.
- Musica: Todos los metadatos y atribuciones
- Papers y fuentes: Todas las fuentes anotadas y organizadas, si tienen pdf adjuntarlo si no poner el link
- Guión: El guión en markdown

Cada uno de estas categorias tienen una forma de adjuntar comentarios que se guardan en el disco para poder ejercer cambios, correcciones, o cualquier cosa que se me ocurra. 

Categoria 2: Marketing

Cuentas conectadas, redes sociales de publicación, estrategias de contenido, evaluaciones e informes pedidos a la IA se almacenaran aqui con pestañas para cada una

Categoria 3: Prevista. Una previsualizacion del video con posibilidad de anotaciones que puedes leer posteriormente

Categoria 4: Comentarios y respuestas. Comentarios clasificados por tipo de comentario y una interfaz donde pueda responder a cada uno.

Crea la interfaz en Python con PyQT subelo a github y crea una carpeta docs donde vallas poniendo mis prompts corregidos y extendidos para dejar claro que yo hice el diseño del programa, cualquier imagen que te adjunte ponla aqui igual.

Crea la primera version
```

### 1.2. Ampliación — nivel superior Memoria

```text
Tambien en un nivel superior pon memoria, para los recuerdos que te pido recordar, identidiad del canal, mascota, descripcion, el tratado del canal etc
```

### 1.3. Regla transversal — edición manual

```text
Todo editable manualmente
```

### 1.4. Decisión de publicación

```text
El repositorio es publico dado a que es un proyecto de portafolio
```

### 1.5. Persistencia y versionado de assets

```text
Usa sqlite como base de datos y crea un sistema de archivos con backend en git que permita hacer versiones de todos los assets y reversalas de manera local
```

### 1.6. Capa MCP y skills (v1.1)

```text
Crea skills para ocupar el sistema y una capa de mcp para hacerlo mas facil
```

### 1.7. Skill de arranque e integración de create-video (v1.2)

```text
Crea un skill para iniciar el sistema
```

```text
Y modifica la skill create video para añadir los flujos del nuevo sistema
```
### 1.8. Optimización con hilos, binding de C, perfilado y depuración (v1.3)

```text
Perfecto ahroa puedes optimizarlo con hilos para las cargas y con binding de C para subir su rendimiento perfilalo debuggealo y optimizalo meintras mas rapido valla mejor
```

### 1.9. Editor de guion con diseños visuales y adjuntos (v1.4)

```text
Meridiano system necesita una actuaizacion un nuevo editor que permita señalar en el uion y crear diseños con descripciones visuales que permitan adjuntar imaen y video :o pono cuando se llame a editar uion una pantala dividida donde se puedan seleccionar partess del ion y adjuntar explicaciones sobre el diseño visual imaenes etc. y el modelo pueda leerlas asociados al trozo respectivo para poder implementarlas
```

> **Motivación del director:** «Me di cuenta de que a veces los LLM no eran muy buenos en diseño visual, así que hice un cambio que permite una dirección más clara».

### 1.10. Marketing Scorecard (v1.5)

> **Síntesis de la petición del director** (no es cita literal): construir un *Marketing
> Scorecard* que convierta los datos de las campañas en gráficos y un veredicto por
> episodio, sin romper la compatibilidad con los informes Markdown existentes (tabla
> `reports`, `Marketing/INFORMES/*.md` y pestaña «Evaluaciones e informes IA»), con un
> `scorecard.json` por campaña editable a mano, datos faltantes mostrados como «sin dato»
> y nunca inventados, pestaña gráfica propia en Marketing (score, KPIs, alertas, metas,
> embudo, tendencia, piezas, tráfico, línea de tiempo), pruebas, documentación,
> actualización de GitHub y del portafolio.

---

## 2. Prompt corregido y extendido (especificación v1.0 + ampliaciones v1.1, v1.2, v1.3, v1.4 y v1.5)

> **Nota de autoría.** Esta versión corrige ortografía y tecnicismos, ordena los requisitos
> y añade criterios de aceptación verificables. **No cambia el diseño ni la autoría:**
> todas las decisiones funcionales provienen de los prompts de la sección 1. Las
> concreciones técnicas (PyQt6, esquema SQLite, repositorio Git bare aislado, nombres de
> archivos) son la propuesta de implementación de OpenCode para cumplir ese diseño.

### 2.1. Objetivo

Crear **MERIDIANO System**, una aplicación de escritorio en Python + PyQt6 que sirva como
**proyecto de portafolio** y como centro de trabajo del canal de contenido: visualización,
comunicación con OpenCode, edición manual, versionado local de assets y memoria del canal.

### 2.2. Nivel superior y navegación

La aplicación tiene dos destinos en el nivel superior, accesibles desde una barra lateral
fina de navegación:

1. **Proyectos** — rejilla de tarjetas de proyecto; cada tarjeta muestra la **miniatura del
   video** (con estado, episodio y duración), título, pregunta específica, número de
   capítulos/palabras y métricas de materia prima. Al hacer clic se entra al proyecto.
2. **Memoria** — recuerdos del director, identidad del canal, descripción, mascota
   (Pedernal), tratado del canal y preferencias de contenido.

Dentro de un proyecto, la interfaz tiene un **sidebar de secciones** y cada sección se
organiza con **pestañas (tabs)** en la zona principal:

| Sección del sidebar | Pestañas |
|---|---|
| **01 Contenido** | Clips de video · Clips de voz · Música · Papers y fuentes · Guión |
| **02 Marketing** | Cuentas conectadas · Redes sociales · Estrategia de contenido · Evaluaciones e informes IA |
| **03 Previsualización** | Visor de video con anotaciones (tiempo y zona) y timeline de marcadores |
| **04 Comentarios y respuestas** | Bandeja clasificada por tipo (preguntas, correcciones, sugerencias, elogios, spam/otros, respondidos) con editor de respuesta |

### 2.3. Sección Contenido

Todos los activos se leen de la carpeta real del canal y se indexan en SQLite. Cada
categoría permite **comentarios** ligados al elemento seleccionado o a toda la sección,
guardados en disco y exportados a la bandeja de OpenCode.

- **Clips de video**
  - Lista todos los clips de `Videos/<episodio>/` e `Imagenes/<episodio>/`.
  - Al seleccionar un clip se muestra **vista previa reproducible** (con póster de respaldo).
  - Metadatos completos: creador/autor, fuente/URL, licencia, fecha, duración, formato,
    resolución, fps, códecs de video/audio, frecuencia de muestreo, canales, bitrate,
    tamaño, contenedor, píxel format, ruta, comprobante y atribución.
  - Si es de **creación propia**: creador MERIDIANO, fecha de creación, descripción,
    capítulo y origen «Creación propia». Si es material externo o archivo: procedencia,
    cambios, crédito en pantalla y cita sugerida (sidecar TASL).
  - Filtros por origen (propia, externa, archivo) y búsqueda.
- **Clips de voz**
  - Todos los WAV de `Documentales/<episodio>/audio/voz/` generados con Qwen3-TTS
    (`faster-qwen3-tts`), con su sidecar JSON y manifiesto.
  - Reproductor con **forma de onda** y todos los metadatos de audio: beat, capítulo,
    texto narrado, voz, motor, temperatura, duración, palabras, velocidad (palabras/s),
    fragmentos, muestreo, canales, resolución, códec, bitrate, tamaño, fecha y archivo.
  - Búsqueda y filtro por capítulo.
- **Música**
  - Biblioteca de `Musica/` con metadatos y atribuciones de `LICENCIAS.md` y sidecars.
  - Mood, autor, título, licencia, URL, fecha, crédito, cita sugerida, comprobante,
    episodios donde se usa, cues del episodio actual (inicio, duración y total) y ficha
    técnica de audio. Indica si la pista se usa en el episodio del proyecto.
- **Papers y fuentes**
  - Convierte las tablas de `FUENTES.md` en fuentes organizadas por grupo y nivel
    (A = primaria, B = revisión académica, C = prensa/contexto).
  - Cada fuente muestra título, anotación («qué dato sostiene»), valor narrado si existe,
    URL(s), código, fecha de consulta y notas.
  - **PDF adjunto:** si hay un PDF emparejado en el episodio se abre desde la ficha; si no,
    se muestra el enlace y se ofrece **Adjuntar PDF** (se copia a
    `Documentales/<episodio>/fuentes_pdf/` y se versiona en Git).
  - Filtro por nivel y búsqueda.
- **Guión**
  - Visor Markdown con pestañas para los guiones disponibles (`GUION_LITERARIO_ES.md`,
    `GUION_ES.md`, `GUION_EN.md`, etc.).
  - Edición manual en el visor, guardado en disco y **versionado automático en Git** del
    contenido anterior; historial y restauración desde la propia interfaz.

### 2.4. Marketing

- **Cuentas conectadas:** tarjetas de YouTube, TikTok, Reddit u otras, con estado, handle,
  URL, métricas y notas; altas, bajas y edición manual. Se guardan en SQLite.
- **Redes sociales:** publicaciones del episodio (video largo, Shorts, TikTok, etc.)
  detectadas de la campaña y editables; agrupadas por plataforma, con estado, enlace
  copiable y apertura externa.
- **Estrategia de contenido:** documentos de `Marketing/` (estrategia general, vías de
  difusión y campaña del episodio) en Markdown, con edición manual y versionado Git;
  posibilidad de crear documentos nuevos de estrategia.
- **Evaluaciones e informes IA:** repositorio de informes (evaluaciones, informes pedidos
  a la IA, análisis, actas) con título, tipo, fecha, resumen ejecutivo y cuerpo Markdown;
  alta, edición, borrado, exportación `.md`, copia y siembra automática de una línea base
  si existe `baseline_*.json` en la campaña.

### 2.5. Previsualización (corrección de «Prevista»)

- Reproductor del video del episodio: export final, Shorts o video elegido manualmente
  (selector de fuente guardado por proyecto).
- **Anotaciones** guardadas en SQLite y exportadas a la bandeja de OpenCode:
  - instante de tiempo (se toma del reproductor),
  - tipo (corrección, visual, audio, ritmo, idea, elogio, otro),
  - texto,
  - **zona opcional** dibujada arrastrando sobre el fotograma (coordenadas normalizadas
    x, y, w, h) que se dibuja como overlay en el video,
  - estado abierta/resuelta, edición y borrado.
- Timeline con marcadores por color; al hacer clic en un marcador o en una tarjeta se salta
  al instante correspondiente.
- La lista se actualiza al instante y OpenCode puede leer las anotaciones abiertas en
  `exports/opencode_inbox.md`.

### 2.6. Comentarios y respuestas

- Bandeja de comentarios de audiencia (YouTube, TikTok, Instagram, etc.) clasificados por
  **tipo**: pregunta, corrección, sugerencia, elogio, spam, otro.
- Pestañas: Todos, Preguntas, Correcciones, Sugerencias, Elogios, Spam/otros y Respondidos,
  con contadores.
- Selección de un comentario → ficha con autor, plataforma, pieza, fecha, tipo, estado y
  cuerpo; editor de respuesta con plantillas rápidas, guardado de borrador, «Guardar y
  marcar respondido», archivar/reabrir, copiar respuesta y eliminar.
- Alta/edición manual de comentarios. No publica en redes externas: prepara y guarda la
  respuesta para copiarla; el contrato con OpenCode queda en la bandeja.

### 2.7. Memoria (nivel superior)

- **Recuerdos:** CRUD de recuerdos (título, categoría, cuerpo, etiquetas, fijar arriba),
  búsqueda, filtro por categoría, exportación a `exports/memoria_para_opencode.md` y
  `exports/opencode_inbox.md`. Se siembran recuerdos fundacionales reales del canal.
- **Identidad del canal:** ficha editable con nombre, lema (ES/EN), descripción, audiencia,
  voz, mascota, duración, idiomas, cadencia, propósito, handle, URLs y paleta visual.
- **Pedernal:** imagen de referencia, esencia, personalidad, material, rasgos, relación con
  la voz, usos, reglas de consistencia y prompt canónico; todo editable.
- **Tratado del canal** (`Brand/TRATADO_DEL_CANAL.md`) y **Preferencias de contenido**
  (`memory/preferencias_contenido.md`): visor Markdown editable con historial Git.

### 2.8. Edición manual universal

Todo lo mostrado puede editarse desde la interfaz:

- metadatos descriptivos de clips, voces, música y fuentes (campos comunes + campos extra
  `clave: valor`); los metadatos técnicos derivados del archivo se recalculan al reindexar;
- guiones, tratado, preferencias, estrategias y campañas (archivos Markdown reales);
- proyecto (título, subtítulo, pregunta, estado, descripción, URL, miniatura, duración);
- cuentas, publicaciones, informes, comentarios, anotaciones, respuestas y recuerdos;
- identidad y ficha de Pedernal.

Los overrides de metadatos y de proyecto viven en SQLite, sobreviven a las resincronizaciones
y se listan en la bandeja de OpenCode.

### 2.9. Persistencia: SQLite + sistema de archivos versionado en Git local

- **SQLite** (`data/system.sqlite3` o `data_demo/system.sqlite3`): proyectos indexados,
  assets y overrides, comentarios, anotaciones, comentarios de redes, cuentas, informes,
  memorias, versiones Git de assets y actividad.
- **Git local de assets** (`data/assets.git`, repositorio *bare* aislado cuyo work-tree es
  la raíz del canal):
  - crear versión de cualquier asset/documento = `git add` + `git commit` real;
  - historial por archivo con commit, mensaje, tamaño, sha256, autor y fecha;
  - restaurar una versión = se guarda automáticamente el estado actual (si difiere), se
    escribe el contenido histórico con `git show <commit>:<ruta>` y se registra una nueva
    versión de trabajo; la restauración es reversible;
  - al guardar un Markdown editado en la app se versiona automáticamente el contenido
    anterior;
  - CLI (`scripts/asset_cli.py`) para `snapshot`, `versions`, `restore`, `inbox`, `export`
    y `sync`.
- **Bandeja de OpenCode:** archivos de texto generados en cada cambio:
  `exports/opencode_inbox.md`, `exports/opencode_inbox.json`,
  `exports/memoria_para_opencode.md` y `exports/estado_sistema.json`.

### 2.10. Comunicación con OpenCode

La interfaz no reemplaza a OpenCode: lo alimenta. Los comentarios, anotaciones, respuestas
pendientes, memorias y metadatos editados se exportan a texto plano legible; OpenCode los
lee, ejecuta cambios en el canal y puede actualizar estados en SQLite. El flujo está
descrito en `OPENCODE.md` y `docs/OPENCODE.md`.

### 2.11. Entrega, documentación y repositorio

- Código en Python con **PyQt6** dentro de la carpeta `System/`.
- Repositorio **público** en GitHub como pieza de portafolio.
- Carpeta `docs/` con prompts originales, prompts corregidos y extendidos, autoría del
  diseño, arquitectura, manual, flujo OpenCode, roadmap, capturas y espacio para imágenes
  adjuntas.
- Canal de demostración sintético incluido para que el repositorio funcione sin los assets
  privados del canal real.

### 2.12. Criterios de aceptación v1.0

1. `python main.py` (o `./run.sh`) abre la interfaz con el tema MERIDIANO.
2. Nivel superior: Proyectos con miniaturas reales + Memoria.
3. Proyecto: sidebar de 4 secciones y pestañas internas según la tabla anterior.
4. Se listan clips, voces, música, fuentes y guiones reales del canal con sus metadatos;
   la música distingue pistas usadas en el episodio; las fuentes con PDF lo abren y las
   que no lo tienen muestran el enlace.
5. Comentarios por elemento/sección guardados en disco y exportados a la bandeja.
6. Marketing con cuentas, publicaciones, estrategia editable e informes.
7. Previsualización reproducible con anotaciones por tiempo y zona, persistidas y exportadas.
8. Comentarios de audiencia clasificados por tipo con respuesta guardada.
9. Memoria editable con recuerdos, identidad, Pedernal, tratado y preferencias.
10. Edición manual de metadatos, proyecto y documentos con persistencia.
11. SQLite operativo y versionado/restauración Git local funcionando (UI + CLI + tests).
12. Pruebas automatizadas en verde y documentación completa en `docs/`.

### 2.13. Capa MCP y skills para OpenCode (v1.1)

**Diseño solicitado por Jaime:** facilitar el uso de System desde OpenCode mediante
*skills* que enseñan el flujo de trabajo y una *capa MCP* que expone el estado y las
operaciones de System como herramientas invocables.

- **Servidor MCP local `meridiano-system`** (`mcp_server.py`, `system_app/mcp_layer.py`,
  transporte stdio, sin puertos abiertos):
  - contexto y búsqueda: `overview`, `list_projects`, `get_project`, `list_assets`,
    `get_asset`, `search`;
  - documentos y bandeja: `read_document`, `write_document` (auto-versiona), `inbox`
    (JSON o Markdown), `export_state`;
  - comentarios: `add_comment`, `resolve_comment`, `reopen_comment`, `delete_comment`;
  - anotaciones de previsualización: `list_annotations`, `add_annotation`,
    `resolve_annotation`, `reopen_annotation`, `delete_annotation`;
  - audiencia y respuestas: `list_social_comments`, `add_social_comment`,
    `reply_social_comment`;
  - marketing: `list_reports`, `get_report`, `save_report`, `delete_report`,
    `list_accounts`, `save_account`, `delete_account`;
  - memoria: `list_memories`, `save_memory`, `delete_memory`, `get_identity`,
    `update_identity`, `get_mascot`, `update_mascot`;
  - Git local y edición manual: `snapshot_asset`, `list_versions`, `versioned_assets`,
    `restore_version`, `update_asset_metadata`, `update_project`, `attach_pdf`;
  - recursos `meridiano://inbox`, `meridiano://memoria`, `meridiano://overview`.
  - Las operaciones destructivas (`delete_*`) exigen `confirm=True`; las rutas se validan
    dentro de la raíz del canal; `write_document` solo acepta extensiones de texto.
- **Tres skills** en `System/skills/` e instaladas en `~/.config/opencode/skills/`:
  1. `meridiano-system` — operar la bandeja y el flujo diario (comentarios, anotaciones,
     respuestas, informes).
  2. `meridiano-assets-git` — versionar y restaurar assets/documentos con Git local.
  3. `meridiano-memoria` — recuerdos, identidad, Pedernal, tratado y preferencias.
- **Instalador idempotente** `scripts/install_opencode.py`: copia las skills, registra el
  servidor en `~/.config/opencode/opencode.json` (con respaldo), resuelve rutas real/demo e
  imprime la indicación de reiniciar OpenCode. Ejecutable con `--dry-run`.
- **Pruebas**: `tests/test_mcp.py` (servidor MCP real por stdio sobre un canal temporal) y
  `tests/test_skills_install.py` (frontmatter de skills e instalador).
- **Criterios de aceptación v1.1:** OpenCode descubre `meridiano-system_overview`,
  `meridiano-system_inbox` y el resto de herramientas; las skills aparecen disponibles;
  el flujo completo (leer bandeja → ejecutar → versionar → resolver → responder) se puede
  hacer solo con MCP y queda documentado en `docs/MCP.md`.
### 2.14. Skill de arranque e integración de `create-video` (v1.2)

**Diseño solicitado por Jaime:** una skill para iniciar System y la integración de los flujos
de System dentro de la skill maestra de producción `create-video`.

- **Skill `iniciar-meridiano-system`** (en `System/skills/` e instalada en
  `~/.config/opencode/skills/`):
  - usa `scripts/start_system.py`, un lanzador verificable que elige el Python con PyQt6,
    comprueba pantalla (`DISPLAY`/`WAYLAND_DISPLAY` + `XAUTHORITY`), exige un mínimo de
    espacio libre en `/`, evita instancias duplicadas, lanza `main.py` desacoplado con PID y
    log (`data/logs/system_ui.log`) y verifica la ventana con `wmctrl`.
  - opciones: `--status`, `--stop`, `--dry-run`, `--demo`, `--canal`, `--data-dir`,
    `--python`, `--wait`, `--min-free-mb`.
  - la skill explica el flujo (estado → iniciar → diagnosticar fallos → no duplicar → no cerrar
    sin permiso) y los cuidados de disco/temperatura.
- **Skill `create-video` modificada** (respaldo `SKILL.md.bak-20261223-sin-system`):
  - descripción y contexto obligatorio ampliados con System, MCP y skills de apoyo;
  - sección «Flujos con MERIDIANO System (obligatorios en todas las fases)» con reglas de
    integración (leer `inbox`, versionar antes/después, resolver comentarios/anotaciones,
    memoria, no publicar desde System) y tabla fase → flujo en System;
  - cada fase (0–12) incluye un bloque **System** con las acciones concretas (arranque,
    guion/fuentes, voz, timeline, assets/créditos, animaciones, montaje, export/QA con
    anotaciones, miniatura, documentación, publicación, Shorts y cierre/memoria).
- **Pruebas:** `tests/test_start_system.py` (skill y `--dry-run` del lanzador);
  total 23 pruebas en verde.
### 2.15. Rendimiento: hilos, binding de C, perfilado y depuración (v1.3)

**Diseño solicitado por Jaime:** optimizar System con hilos para las cargas y un binding de
C para aumentar el rendimiento, perfilando, depurando y mejorando de forma medible.

- **Perfilado previo** (cProfile + medición de tiempos): commits SQLite por proyecto/categoría,
  `ffprobe` secuencial entre proyectos, construcción ansiosa de las 5 pestañas de Contenido,
  inicialización de `QMediaPlayer` en el clic, forma de onda en Python puro + decodificación
  ffmpeg en el hilo GUI, extracción síncrona de pósters y `mkdir` en `resolve_data_dir`.
- **Hilos para cargas:**
  - `Store.apply_sync`: una sola transacción SQLite por sincronización (antes ~15 commits);
  - `_prewarm_probe_cache`: sondeo `ffprobe` compartido en `ThreadPoolExecutor` (hasta 8);
  - `ContentSection` con pestañas perezosas (solo se construye la activa);
  - reproductor de video diferido con `QTimer.singleShot(0)` y token de detalle;
  - `async_tasks.run_async` sobre `QThreadPool` (máx. 4 hilos, puente con señales al hilo GUI)
    para formas de onda y pósters;
  - caché en disco de envolventes (`data/cache/waveforms`).
- **Binding de C:** `system_app/_native.c` (picos PCM s16 normalizados + RMS) compilado a
  `_native.so` con `scripts/build_native.py` (gcc `-O3 -march=native`), cargado con ctypes;
  respaldo en Python puro equivalente.
- **Depuración:** `resolve_data_dir` sin efectos de escritura; limpieza de onda anterior al
  cargar otra pista; invalidación de tareas asíncronas obsoletas; detección de instancias por
  data-dir; pruebas C vs Python.
- **Evidencia:** `scripts/benchmark_system.py` y `docs/RENDIMIENTO.md`; 29 pruebas en verde.

### 2.16. Editor de guion con diseños visuales, adjuntos de imagen/video y lectura por el modelo (v1.4)

**Diseño solicitado por Jaime:** un nuevo editor que permita señalar en el guion y crear diseños
con descripciones visuales que permitan adjuntar imagen y video; al pulsar Editar guion, una
pantalla dividida para seleccionar partes del guion y adjuntar explicaciones sobre el diseño
visual, imágenes, etc., y que el modelo pueda leerlas asociadas al trozo respectivo para
implementarlas.

**Motivación:** a veces los modelos LLM no son suficientemente buenos en diseño visual; este
cambio permite dar una **dirección más clara**, anclada al texto exacto del guion y con
referencias visuales adjuntas.

- **Pantalla dividida al editar guion:** editor Markdown a la izquierda; panel derecho con
  pestañas **Diseños** y **Comentarios** (en edición se abre automáticamente Diseños).
- **Selección de fragmentos:** se selecciona texto y se crea un diseño con **Nuevo con
  selección** (Ctrl+Shift+D o menú contextual). El diseño guarda la cita exacta, las líneas y
  los offsets; los fragmentos con diseño se resaltan en el editor y las tarjetas permiten
  volver a seleccionar su trozo. Al guardar el guion los anclajes se **reanclan** solos; si
  una cita desaparece se marca «ancla perdida».
- **Detalle del diseño:** título, tipo (diseño visual, animación, imagen, video, rótulo,
  transición, gráfico, mapa, otro), estado (abierto, implementado, descartado) y descripción
  visual. Botones **Implementado/Reabrir**, **Guardar** y **Eliminar**.
- **Adjuntos de imagen y video:** se copian a
  `Documentales/<ep>/diseno_visual/<id>/` y se versionan en Git local (≤150 MB); se muestran
  con miniatura/póster cacheado, se abren con doble clic y se pueden quitar. También se puede
  arrastrar un archivo al editor.
- **Lectura por el modelo:** tabla SQLite `script_designs` (prefijo `sd_`); exportación a
  `opencode_inbox.md` (sección «Diseños visuales del guion abiertos») y
  `opencode_inbox.json` (`disenos_guion_abiertos`) con cita, líneas, descripción y adjuntos
  (ruta relativa y absoluta); 8 herramientas MCP nuevas (total 51: `list_script_designs`,
  `get_script_design`, `add_script_design`, `update_script_design`,
  `resolve_script_design`, `reopen_script_design`, `delete_script_design`,
  `attach_script_design_media`), `inbox()['disenos_guion']`, búsqueda y
  `scripts/asset_cli.py designs`. Skills `meridiano-system` y `create-video` actualizadas.
- **Pruebas:** `tests/test_script_designs.py` (anclaje/reanclaje, CRUD, adjuntos, bandeja,
  CLI/MCP y editor offscreen) + ampliación de `tests/test_mcp.py`; total 34 pruebas en verde.
### 2.17. Marketing Scorecard — resumen gráfico de campañas sin romper los informes Markdown (v1.5)

**Diseño solicitado por Jaime:** un scorecard de marketing con gráficos que resuma cada
campaña sin romper la compatibilidad con los informes Markdown existentes (tabla
`reports`, `Marketing/INFORMES/*.md` y pestaña «Evaluaciones e informes IA»); un
`scorecard.json` por campaña editable a mano; datos faltantes como «sin dato», nunca
inventados; pestaña gráfica propia, pruebas, documentación, GitHub y portafolio
actualizados.

- **Archivo por campaña:** `Marketing/CAMPANA_EPxx_.../scorecard.json` con esquema
  `meridiano.scorecard/1` (score, banda, veredicto, metas, KPIs, snapshots, piezas,
  tráfico, alertas, benchmarks, informes y `manual`). Versionado en Git local; SQLite
  añade la tabla `scorecards` solo como índice/caché. Los informes Markdown no se tocan.
- **Extracción:** `marketing_scorecard.py` lee encabezado y bloque `## Objetivo` de
  `CAMPANA.md` (metas en español: vistas, CTR, retención, suscriptores, Shorts, TikTok y
  tráfico externo), normaliza `baseline_*.json` y `resultados/*.json` heterogéneos
  (Shorts por ID canonizado, TikTok objeto/lista, retención derivada de `duracion_media`,
  fuentes de tráfico traducidas) y cruza informes SQLite/`.md` filtrando por episodio.
- **Cálculo:** avance por meta (incrementos medidos desde la línea base), proyección
  lineal a la ventana de 7 días (último tramo entre checkpoints o velocidad media desde
  la base), estados `cumplida` / `en_ritmo` / `en_riesgo` / `no_cumplida` / `sin_datos`,
  score = media ponderada de avances acotados × 100 (bandas `fuerte` ≥75, `en_curso` ≥55,
  `en_riesgo` ≥35, `critica` <35, `sin_datos`). Sin checkpoint posterior a la base no hay
  score. Referencias orientativas por métrica (vidIQ, Vaatik, ContentStudio, estrategia
  interna) y reglas de alerta (CTR <2 %, retención <15 %, Shorts con retención <50 %,
  externo bajo meta, metas de seguidores/Shorts en riesgo, mejor Short, sin checkpoint).
- **Interfaz:** Marketing pasa a 5 pestañas con **Scorecard** primero (Score ring, KPIs,
  alertas, metas con barras y proyección, embudo, tendencia con selector de métrica,
  piezas Shorts/TikTok, tráfico por fuente, línea de tiempo de checkpoints, comparador de
  campañas del canal e informes/fuentes). Selector de campañas entre episodios, tarjeta
  explicativa si el proyecto no tiene campaña, botones **Regenerar**, **Editar** y **Abrir
  informe**. Widgets dibujados con `QPainter` en el tema oscuro.
- **Edición manual:** el bloque `manual` del JSON guarda resumen, veredicto, acción
  recomendada y overrides de meta/peso/etiqueta por objetivo; regenerar lo conserva y
  `manual={}` lo limpia. Cada guardado/regeneración versiona el JSON anterior en Git.
- **MCP y bandeja:** 4 herramientas nuevas (total 55): `list_campaigns`, `get_scorecard`,
  `rebuild_scorecard`, `save_scorecard`; `get_project` incluye `campaign` y resumen
  `scorecard`; la bandeja añade `scorecards` (JSON) y «6. Scorecards de campaña» (MD).
- **Pruebas y documentación:** `tests/test_scorecard.py` (8), `tests/test_ui_scorecard.py`
  (2) y ampliación de `tests/test_mcp.py`; total 44 pruebas en verde. Nueva guía
  `docs/MARKETING_SCORECARD.md`, captura `17_marketing_scorecard.png` (demo) y
  actualización de README, arquitectura, manual, diseño, roadmap, MCP y skill
  `meridiano-system`.

---

## 3. Correcciones editoriales aplicadas al prompt

| Texto original | Corrección | Motivo |
|---|---|---|
| «Categoria» | «Categoría» | Ortografía |
| «Prevista» (Categoría 3) | «Previsualización» | Se conserva la intención: vista previa del video con anotaciones |
| «qwentts» | «Qwen3-TTS» | Nombre correcto del motor de voz del canal |
| «Musica» | «Música» | Ortografía |
| «identidiad» | «Identidad» | Ortografía |
| «vallas» | «Vayas» | Ortografía |
| «reversalas» | «Revertirlas» | Precisión técnica: restaurar versiones anteriores |
| «subelo» | «Súbelo» | Ortografía |
| «PyQT» | «PyQt6» | La implementación usa PyQt6 (Qt 6) |
| «mcp» / «mas facil» | «MCP» / «más fácil» | Sigla y ortografía |

Ninguna corrección altera el diseño original de Jaime; solo fija la terminología.

## 4. Imágenes adjuntas

En esta conversación no se adjuntaron imágenes al prompt. Cualquier imagen que Jaime
adjunte en el futuro se guardará en `docs/imagenes_adjuntas/` (ver el README de esa carpeta)
y se referenciará desde este documento, manteniendo la carpeta `docs/` como archivo único
del diseño.