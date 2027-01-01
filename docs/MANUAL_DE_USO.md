# Manual de uso — MERIDIANO System v1.5.2

## 1. Instalación y arranque

Requisitos: Linux con Python 3.10+, `ffmpeg`/`ffprobe` en el PATH (para indexar medios,
pósters y formas de onda de MP3) y conexión a Internet solo para instalar dependencias.

```bash
cd System
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
./run.sh                    # dentro de Canal/System usa el canal real
./run.sh --demo             # usa el canal sintético demo_data/Canal
./run.sh --canal /ruta/al/Canal --data-dir /ruta/datos
```

- Si `System/` está dentro de la carpeta del canal real (con `Documentales/` y `Brand/`),
  la app lo detecta automáticamente y usa `System/data/` para SQLite, Git y exportaciones.
- Si se clona el repositorio suelto (sin el canal real), entra en **modo demo** y usa
  `System/data_demo/`. El repositorio es autosuficiente para probar la interfaz.
- La primera apertura analiza los videos con `ffprobe` (puede tardar; se muestra una
  pantalla de carga con progreso) y guarda la caché. Las siguientes aperturas son rápidas.
- `./run.sh --version` imprime la versión. También puede usarse `python main.py`.
- **Arranque verificado (recomendado):** `python3 scripts/start_system.py`; acepta `--demo`,
  `--status`, `--stop`, `--dry-run`, `--canal`, `--data-dir`, `--python`, `--wait` y
  `--min-free-mb`. Comprueba el intérprete con PyQt6, la pantalla y el espacio libre, evita
  duplicados y verifica la ventana con `wmctrl`; el log queda en `data/logs/system_ui.log`.
  La skill `iniciar-meridiano-system` describe este flujo para OpenCode.

## 2. Pantalla inicial: Proyectos

- **Hero:** título del sistema, estado del sistema (assets en SQLite, archivos versionados,
  pendientes en la bandeja, memorias) y botones **Bandeja** y **Sincronizar**.
- **Métricas:** proyectos, clips de video, clips de voz, fuentes y palabras de guion.
- **Buscador y filtros:** por estado (`Publicado`, `Programado`, `Listo para publicar`,
  `En producción`).
- **Tarjetas de proyecto:** miniatura real con chip de episodio, estado, duración, título,
  pregunta específica, capítulos, palabras, mood y conteo de clips/voces/fuentes. Clic en
  cualquier parte de la tarjeta abre el proyecto.
- **Sincronizar:** vuelve a indexar el canal en segundo plano y refresca la pantalla.

## 3. Nivel superior: Memoria

Se accede desde el icono **Memoria** de la barra izquierda. Pestañas:

1. **Recuerdos** — tarjetas de memoria con categoría, etiquetas, fijado y CRUD. Buscador y
   filtro por categoría. «Nueva memoria» abre un formulario (título, categoría, recuerdo,
   etiquetas, fijar). El panel derecho muestra el resumen y los archivos que lee OpenCode.
2. **Identidad del canal** — ficha editable con nombre, lema, lema EN, handle, URLs,
   voz, mascota, duración, idiomas, cadencia, tipografías, descripción, audiencia y
   propósito. «Guardar identidad» persiste en SQLite y exporta. «Leer de nuevo desde Brand»
   recarga los campos desde el Tratado sin guardar hasta que pulses Guardar. Debajo se
   muestra la paleta de marca.
3. **Pedernal** — imagen de referencia y ficha editable (nombre, especie, material, rasgos,
   esencia, personalidad, relación con la voz, usos, reglas de consistencia y prompt
   canónico). «Guardar ficha» persiste y exporta.
4. **Tratado del canal** — visor Markdown de `Brand/TRATADO_DEL_CANAL.md`. «Editar» abre
   el editor; «Guardar cambios» versiona el contenido anterior en Git y escribe el archivo.
   «Historial» permite crear versiones, restaurar y ver commits.
5. **Preferencias de contenido** — igual que el tratado, sobre
   `memory/preferencias_contenido.md`.

## 4. Página de proyecto

### 4.1. Sidebar y cabecera

- **← Todos los proyectos** vuelve a la rejilla.
- Miniatura, título y pregunta del proyecto.
- Secciones: **01 Contenido**, **02 Marketing**, **03 Previsualización**,
  **04 Comentarios y respuestas**. Los badges indican número de assets y pendientes.
- **Editar proyecto** (cabecera): título, subtítulo, pregunta, estado, descripción, URL de
  YouTube, duración y ruta de miniatura. Se guarda como override en SQLite (no modifica
  archivos del canal).
- **Sincronizar**: reindexa el canal en segundo plano.
- **Bandeja OpenCode** (sidebar): abre la bandeja actual con contadores y texto completo.

### 4.2. Sección 01 · Contenido

Las cinco pestañas comparten el patrón **lista | detalle | comentarios**. La lista tiene
buscador y filtros; los resultados largos se paginan con «Mostrar más». Los comentarios
se guardan por elemento o por sección.

#### Clips de video

- Filtro: todos / solo creación propia / material externo / archivo.
- Cada fila muestra título, creador, duración y origen (Propia, Externa, Archivo).
- El detalle incluye:
  - **reproductor** con controles (play/pausa, barra de tiempo, volumen, pantalla completa,
    clic en el video para reproducir/pausar); si el backend falla se muestra un póster
    extraído con ffmpeg;
  - **Procedencia y atribución** para material externo (creador, fuente, licencia, fecha,
    crédito, cambios, cita sugerida, comprobante) o **Sobre esta creación** para clips
    propios (descripción, creador, fecha de creación, origen, licencia);
  - **Ficha técnica** con todos los metadatos del archivo (duración, formato, resolución,
    fps, códecs, frecuencia de audio, canales, bitrate, tamaño, contenedor, píxel format,
    creado, archivo, notas);
  - acciones: **Editar metadatos**, **Versiones**, **Abrir archivo**, iconos para abrir
    carpeta, abrir fuente, copiar atribución y restablecer overrides.
- **Editar metadatos** permite cambiar título, creador, fuente, licencia, fecha,
  descripción, crédito, cita, notas y cualquier otro campo escalar en «Otros campos
  (clave: valor)». Se guarda como override en SQLite; los campos técnicos se recalculan
  al reindexar.

#### Clips de voz

- Filtro por capítulo y búsqueda en beat, texto y capítulo.
- Detalle: reproductor con forma de onda, texto narrado (copiable), texto TTS si difiere,
  y ficha técnica de audio (beat, capítulo, voz, creador, motor, temperatura, duración,
  palabras, velocidad en palabras/s, fragmentos, muestreo, canales, resolución, códec,
  bitrate, tamaño, tiempo de generación, fecha, licencia, archivo, notas).
- Acciones: editar metadatos, versiones, abrir WAV, copiar texto, restablecer.

#### Música

- Biblioteca completa del canal, con filtro «Solo usadas en este episodio». Las pistas
  usadas se marcan con punto ámbar y número de cues.
- Detalle: cabecera de mood, reproductor, **Uso en este episodio** (cues con inicio y
  duración, total colocado, episodios según LICENCIAS), **Metadatos y atribución**
  (título, autor, descripción, fuente, licencia, mood, episodios, fecha, crédito, cita,
  cambios, comprobante, notas) y ficha técnica de audio.
- Acciones: editar metadatos, versiones, abrir audio, copiar atribución, restablecer.

#### Papers y fuentes

- Filtro por nivel A/B/C/sin nivel y búsqueda. Cada fila muestra código, nivel, título,
  grupo e indicador de PDF o enlace.
- Detalle: badges de código, nivel y estado de PDF; título; grupo; acciones **Abrir PDF**
  (si existe), **Abrir enlace**, **Editar fuente**, adjuntar/cambiar PDF, copiar enlace,
  versiones del PDF y restablecer; tarjeta de **Anotación · qué dato sostiene** (con
  «Valor narrado» si existe); tarjeta de PDF adjunto o aviso «Sin PDF adjunto» con botón
  para adjuntar; metadatos de la fuente.
- **Adjuntar PDF** abre un selector de archivo, copia el PDF a
  `Documentales/<episodio>/fuentes_pdf/`, actualiza la fuente y crea su versión inicial
  en Git local. Si no se adjunta PDF, se muestra el enlace de la fuente.

#### Guión

- Sub-pestañas para los guiones disponibles del episodio.
- Visor Markdown con tipografía editorial; barra con nombre de archivo, palabras, líneas y
  fecha; botones **Historial** y **Editar guion**.
- El panel lateral derecho tiene dos pestañas: **Diseños** (diseños visuales del guion) y
  **Comentarios** (asociados a cada archivo de guion). En modo lectura, al hacer clic en un
  diseño se busca y resalta su fragmento en el texto.
- **Editar guion** abre una **pantalla dividida**: a la izquierda el Markdown fuente
  editable y a la derecha el panel de **Diseños visuales** (se cambia automáticamente a
  esa pestaña).
  1. **Selecciona un fragmento** del guion en el editor (se muestra abajo: líneas y
     palabras seleccionadas).
  2. Pulsa **«Nuevo con selección»** (o **Ctrl+Shift+D**, o clic derecho → *Crear diseño
     visual con la selección*). El diseño queda anclado a esa cita exacta con sus líneas y
     offsets; los diseños existentes se resaltan en ámbar sobre el texto y al elegir una
     tarjeta se selecciona su fragmento.
  3. En el detalle del diseño escribe **título**, **tipo** (diseño visual, animación,
     imagen, video, rótulo, transición, gráfico, mapa, otro), **estado** (abierto,
     implementado, descartado) y **descripción visual** (plano, encuadre, animación,
     rótulo, referencias…). **Guardar** actualiza la bandeja de OpenCode.
  4. **Adjuntar imagen o video:** botones **Imagen** / **Video** (o arrastra archivos al
     editor). El archivo se copia a `Documentales/<episodio>/diseno_visual/<id>/`, se
     versiona en Git local (hasta 150 MB) y aparece como miniatura/póster con botones para
     abrirlo o quitarlo. Doble clic en la miniatura abre el archivo.
  5. **Implementado / Reabrir** cambia el estado; **Eliminar** borra el diseño y sus copias.
     Al guardar el guion, los diseños se **reanclan** automáticamente a su cita; si un
     fragmento desaparece se marca «ancla perdida» para revisarlo.
- **Guardar cambios** del guion versiona automáticamente el contenido anterior en Git,
  escribe el archivo, reancla los diseños y recarga la vista.
- Todo diseño abierto se exporta en `opencode_inbox.md` (sección «Diseños visuales del
  guion abiertos») y `opencode_inbox.json` (`disenos_guion_abiertos`), con la cita, las
  líneas, la descripción y las rutas de los adjuntos, para que OpenCode los lea asociados
  al trozo respectivo y los implemente. MCP: `list_script_designs`, `get_script_design`,
  `resolve_script_design`, etc.

##### Auditoría del guion (scriptviz)

La sub-pestaña lateral **Auditoría** (entre Diseños y Comentarios) ejecuta en segundo plano
la auditoría determinista del guion (scorecard de 6 subíndices, hallazgos, cola de claims,
ritmo, esqueleto y grafo/dispersión) sin bloquear la interfaz. **Reauditar** ignora la caché;
**Guardar** crea una versión versionada en `Documentales/<ep>/auditoria/<guion>/vN_YYYYMMDD/`;
el botón externo abre `dashboard.html` en el navegador. Al hacer clic en un hallazgo, beat o
claim se abre el editor y se selecciona el fragmento (si el guion cambió a mano, enfoca el
beat y avisa). Al guardar el guion la auditoría queda marcada como desactualizada hasta
pulsar **Reauditar** o reabrir la sub-pestaña. Detalle completo, CLI (`python -m scriptviz.cli
audit ... --fail-on NONE|WARN|CRIT`), criterios de `rules.yaml` y calibración: ver
[`SCRIPTVIZ.md`](SCRIPTVIZ.md).

### 4.3. Sección 02 · Marketing

Cinco pestañas, con **Scorecard** en primer lugar:

- **Scorecard:** resumen gráfico de la campaña del episodio (o de otra elegida en el
  selector de campañas). Cabecera con selector, **Regenerar** (relee `CAMPANA.md`,
  `baseline_*.json`, `resultados/*.json` e informes), **Editar** (resumen, veredicto,
  acción recomendada y meta/peso/etiqueta de cada objetivo) y **Abrir informe**. Muestra
  anillo de score, alertas, KPIs con referencias de industria, tabla de metas con estado y
  proyección, embudo, tendencia entre checkpoints (con selector de métrica), barras por
  pieza (Shorts/TikTok), fuentes de tráfico, línea de tiempo de checkpoints, comparador
  de campañas del canal e informes fuente. Si el proyecto no tiene campaña, avisa y
  permite abrir otra; si falta un dato se muestra «sin dato» o «—». El resultado se guarda
  en `Marketing/CAMPANA_EPxx_.../scorecard.json` (versionado en Git local) y las
  ediciones manuales se conservan al regenerar. Detalle en `docs/MARKETING_SCORECARD.md`.
- **Cuentas conectadas:** tarjetas por plataforma con estado, nombre, handle, métricas,
  notas y URL; «Añadir cuenta», editar y eliminar. Se comparten entre proyectos.
- **Redes sociales:** publicaciones del episodio agrupadas por plataforma, con tipo
  (video largo, Short, Short vertical, post…), estado, enlace copiable, abrir, editar,
  eliminar y añadir. Los enlaces iniciales se detectan de README, UPLOAD_PENDING,
  descripción de export, Shorts y campaña.
- **Estrategia de contenido:** lista de documentos de `Marketing/` (campaña del episodio,
  estrategia general, vías de difusión) + botón `+` para crear un documento nuevo. El
  editor Markdown permite editar y guardar con versionado Git e historial.
- **Evaluaciones e informes IA:** lista de informes + «Nuevo informe». Cada informe tiene
  título, tipo (Evaluación, Informe IA, Análisis, Acta, Otro), fecha, resumen ejecutivo y
  cuerpo Markdown; se puede editar, exportar `.md`, copiar Markdown o eliminar. Si existe
  un `baseline_*.json` de campaña se siembra automáticamente una «Línea base de campaña».

### 4.4. Sección 03 · Previsualización

- **Fuente:** selector con el export final, Shorts y video elegido manualmente (si está
  disponible). «Elegir video…» permite cargar cualquier MP4/MOV/MKV/WebM/M4V; la elección
  se recuerda por proyecto. «Abrir carpeta» abre la carpeta del video.
- **Reproductor:** play/pausa, barra de tiempo, tiempo actual/total, volumen, pantalla
  completa y **velocidad** (0,5×–2×; el indicador vuelve a 1× al pulsarlo). Clic en el
  video alterna reproducción y enfoca el reproductor para usar los atajos: **Espacio** o
  **K** play/pausa, **←/→** ±5 s, **Shift+←/→** ±30 s, **J/L** ±10 s, **M** silenciar,
  **+/−** velocidad y **0** para 1×.
- **Timeline de anotaciones:** marcadores por color según tipo (corrección, visual, audio,
  ritmo, idea, elogio, otro); el marcador seleccionado se agranda con anillo ámbar. Clic en
  un marcador salta a su instante y lo selecciona; clic en la pista busca ese instante.
- **Compositor (derecha):**
  1. Posiciona el video en el instante deseado.
  2. Elige el tipo y escribe la nota.
  3. Opcionalmente pulsa **Dibujar zona** (pausa el video) y arrastra sobre el fotograma
     para marcar un rectángulo; se muestra la zona en porcentajes y se puede quitar con ×.
  4. Pulsa **Anotar**. La anotación se guarda en SQLite, aparece en la lista y se exporta
     a la bandeja de OpenCode.
- **Lista de anotaciones:** muestra instante, tipo, estado, texto, zona y fecha. Cada
  tarjeta permite saltar al instante, editar, marcar como resuelta/reabrir, eliminar. La
  anotación seleccionada (o cercana al instante actual) dibuja su zona como overlay sobre
  el video.

### 4.5. Sección 04 · Comentarios y respuestas

- Pestañas con contadores: **Todos**, **Preguntas**, **Correcciones**, **Sugerencias**,
  **Elogios**, **Spam / otros**, **Respondidos**. Buscador por autor, texto, pieza o
  respuesta.
- Al seleccionar un comentario se muestra su ficha (autor, plataforma, pieza, fecha, tipo,
  estado) y el editor **Tu respuesta**:
  - plantillas: Agradecer, Pedir detalle, Aclarar con fuente, Invitar al video;
  - **Guardar borrador**, **Guardar y marcar respondido**, **Copiar respuesta**;
  - **Archivar** / **Reabrir**; editar o eliminar el comentario.
- Si cambias de comentario con un borrador sin guardar, se guarda automáticamente como
  borrador.
- «Añadir comentario» permite registrar manualmente comentarios de cualquier plataforma.
- System **no publica** en YouTube/TikTok: guarda la respuesta para copiarla en la
  plataforma; la bandeja de OpenCode incluye los pendientes.

## 5. Comentarios y bandeja de OpenCode

- **Panel de comentarios** (Contenido y Marketing): escribe el texto, elige tipo (Nota,
  Corrección, Idea, Aprobación, Pregunta) y pulsa **Comentar** (o `Ctrl+Enter`). El
  comentario se asocia al elemento seleccionado. El enlace «Ver toda la sección» muestra
  todos los comentarios de la sección y permite añadir comentarios de sección.
- Cada tarjeta permite editar, marcar como resuelto/reabrir o eliminar.
- **Bandeja de OpenCode** (botón en sidebar/hero/ventana Memoria): muestra
  `exports/opencode_inbox.md` con contadores y botón para copiar o abrir la carpeta.
- Archivos generados en `data/exports/` (o `data_demo/exports/`):
  - `opencode_inbox.md` y `.json` — comentarios abiertos, anotaciones abiertas, comentarios
    de redes pendientes, memorias y overrides;
  - `memoria_para_opencode.md` — identidad + recuerdos;
  - `estado_sistema.json` — volcado completo bajo demanda (botón/CLI).

## 6. Versionado local de assets (Git)

### Desde la interfaz

- **Versiones** (en clips, voces, música, PDFs de fuentes y en Historial de documentos):
  - Crear versión: escribe un mensaje y pulsa **Crear versión**. Se hace un commit real en
    `data/assets.git`. Si el archivo no cambió desde la última versión, no se duplica.
  - Historial: lista de commits con hash corto, mensaje, fecha, autor, tamaño y sha256.
  - **Restaurar**: pide confirmación; guarda automáticamente el estado actual si difiere,
    escribe el contenido de la versión elegida, crea una nueva versión de trabajo y
    recarga la vista. Puedes deshacer restaurando la versión anterior.
- En **Guión**, **Tratado**, **Preferencias**, **Estrategia/Campaña** y **Redes** (documentos),
  al guardar una edición se versiona automáticamente el contenido anterior.

### Desde la terminal (también para OpenCode)

```bash
PY=python            # o .venv/bin/python
$PY scripts/asset_cli.py designs --project ep01        # diseños visuales abiertos del guion
$PY scripts/asset_cli.py snapshot Documentales/01_El_viaje_del_silicio/GUION_LITERARIO_ES.md -m "Guion aprobado"
$PY scripts/asset_cli.py versions Documentales/01_El_viaje_del_silicio/GUION_LITERARIO_ES.md
$PY scripts/asset_cli.py restore  Documentales/01_El_viaje_del_silicio/GUION_LITERARIO_ES.md <commit>
$PY scripts/asset_cli.py --demo versions
$PY scripts/asset_cli.py inbox --print
$PY scripts/asset_cli.py export
$PY scripts/asset_cli.py sync --json
```

Los comandos aceptan `--canal`, `--demo` y `--data-dir` antes del subcomando.

**Consejo para archivos grandes:** cada versión de un video de varios GB ocupa espacio
similar al archivo. Versiona videos de forma deliberada (la interfaz avisa a partir de
150 MB); para el día a día versiona guiones, fuentes, PDFs, estrategias y documentos.

## 7. Copias de seguridad y datos locales

- Todo el estado local está en `System/data/` (canal real) o `System/data_demo/` (demo):
  - `system.sqlite3` (+ WAL) — base de datos;
  - `assets.git/` — repositorio Git de assets;
  - `exports/` — bandeja de OpenCode y memoria;
  - `cache/media_probe.json` — caché de ffprobe;
  - `thumbs/` — pósters extraídos.
- Para respaldar: copia esa carpeta. Para empezar de cero en demo: borra
  `data_demo/` y vuelve a abrir.
- Los archivos originales del canal viven en `Canal/` y no se duplican en `data/`.

## 8. Solución de problemas

| Síntoma | Causa / solución |
|---|---|
| «No se encontró un entorno con PyQt6» | Crea el entorno: `python3 -m venv .venv && .venv/bin/pip install -r requirements.txt` |
| La primera carga tarda | Se están analizando los videos con `ffprobe`; se guarda caché para las siguientes veces |
| Un video no se reproduce dentro de la app | Se muestra el póster; usa «Abrir archivo»/«Abrir carpeta» con el reproductor del sistema |
| No aparece sonido en la vista previa | Revisa el icono de volumen del reproductor o el audio del sistema |
| Un clip no aparece en la lista | Pulsa Sincronizar; verifica que esté en `Videos/<episodio>/` o `Imagenes/<episodio>/` |
| Una fuente no muestra PDF | Adjúntalo con el clip; si ya existe en `Documentales/<ep>/fuentes_pdf/`, se empareja por palabras del título |
| El historial no muestra versiones | Crea la primera versión o guarda una edición desde la app (se versiona el estado anterior) |
| La restauración de un video grande tarda | Git guarda una copia completa por versión; es normal en archivos muy grandes |

## 9. Privacidad y publicación

- La aplicación funciona 100 % en local: no envía datos a Internet ni requiere cuenta.
- El repositorio de GitHub es público (portafolio) y contiene solo código, documentación,
  fuentes tipográficas con licencia, assets de marca mínimos y el canal de demostración
  sintético. **No contiene** los videos, músicas, guiones ni fuentes reales del canal, ni
  la base SQLite local (`data/` está ignorado por Git).

## 10. Capa MCP y skills (OpenCode)

System puede usarse desde OpenCode sin abrir la interfaz gracias a la capa MCP local:

```bash
cd System
.venv/bin/pip install -r requirements-mcp.txt
.venv/bin/python scripts/install_opencode.py
# reinicia OpenCode
```

- El instalador copia las skills `iniciar-meridiano-system`, `meridiano-system`,
  `meridiano-assets-git` y `meridiano-memoria` a `~/.config/opencode/skills/` y agrega el servidor local
  `meridiano-system` a `~/.config/opencode/opencode.json` (con respaldo previo).
- En OpenCode, pide por ejemplo: «Usa overview e inbox del MCP `meridiano-system` y atiende
  los comentarios abiertos». Las herramientas aparecen con el prefijo del servidor
  (`meridiano-system_overview`, `meridiano-system_inbox`, …).
- `scripts/install_opencode.py --dry-run` muestra qué haría sin tocar nada; `--demo`
  registra el servidor contra el canal de demostración.
- Referencia completa de las 56 herramientas y recursos: `docs/MCP.md` (incluye
  `list_campaigns`, `get_scorecard`, `rebuild_scorecard` y `save_scorecard`).


## 11. Rendimiento y diagnóstico

- **Compilar la extensión C** (opcional; se compila sola al primer uso si hay gcc):
  `python3 scripts/build_native.py --force` → `system_app/_native.so`. Si no hay compilador,
  System usa el respaldo en Python sin romperse.
- **Benchmark reproducible:** `python3 scripts/benchmark_system.py` (sync fría/caché,
  apertura de proyecto, pestañas y forma de onda Python vs C). Resultados y metodología:
  `docs/RENDIMIENTO.md`.
- **Caché de formas de onda:** `data/cache/waveforms/*.json`; se puede borrar sin riesgo
  (se regenera). **Caché de `ffprobe`:** `data/cache/media_probe.json`.
- **Si la interfaz parece lenta:** revisa `data/logs/system_ui.log`, el espacio libre en `/`
  y que no haya procesos pesados (TTS/render) compitiendo por CPU. Las formas de onda y
  pósters se calculan en hilos; el primer `QMediaPlayer` del proceso tarda ~0,3 s una sola vez.
