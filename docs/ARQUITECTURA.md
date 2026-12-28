# Arquitectura técnica

## 1. Vista general

```mermaid
flowchart LR
    subgraph Canal["Canal/ (fuente de verdad de archivos)"]
        DOC["Documentales/*<br/>GUION*.md, FUENTES.md, beats_es.json"]
        VID["Videos/ · Imagenes/<br/>clips + sidecars .info.txt"]
        VOZ["audio/voz/beats/<br/>WAV + JSON"]
        MUS["Musica/<br/>pistas + .info.txt + LICENCIAS.md"]
        BRAND["Brand/ · memory/<br/>tratado, Pedernal, preferencias"]
        MKT["Marketing/<br/>estrategia, campañas, baseline"]
    end

    subgraph System["System/"]
        ING["ingest.py<br/>indexadores + ffprobe cache"]
        DB[("SQLite<br/>system.sqlite3")]
        GIT[("Git local<br/>assets.git (bare)")]
        EXP["exports/<br/>opencode_inbox.md · .json<br/>memoria_para_opencode.md"]
        UI["PyQt6 UI<br/>System"]
        CLI["scripts/asset_cli.py"]
    end

    Canal --> ING --> DB
    UI <--> DB
    UI -->|"guardar docs / snapshot / restore"| GIT
    UI --> EXP
    CLI <--> DB
    CLI <--> GIT
    GIT -. "work-tree = Canal/" .-> Canal
    UI -. "lee y escribe archivos" .-> Canal
    EXP -. "lee y ejecuta" .-> OC["OpenCode"]
```

- **Canal/** es la fuente de verdad de los archivos (videos, audio, guiones, fuentes).
- **SQLite** guarda el índice estructurado, los overrides manuales y todo lo creado desde
  la interfaz (comentarios, anotaciones, informes, memorias…).
- **Git local** (`assets.git`) versiona y restaura archivos reales del canal sin duplicar
  el árbol de trabajo ni crear un `.git` dentro de `Canal/`.
- **OpenCode** consume la bandeja en texto plano y la base SQLite.

## 2. Estructura del repositorio

```text
System/
├── main.py                    # lanzador
├── run.sh                     # lanzador con detección de entorno
├── system_app/
│   ├── app.py                 # QApplication, argparse, paleta, QSS
│   ├── paths.py               # resolución canal real / demo y data dir
│   ├── db.py                  # Store SQLite (esquema + CRUD)
│   ├── assets_fs.py           # GitAssetFS + AssetVersionService
│   ├── ingest.py              # indexación del canal (ffprobe, TTS, fuentes, música)
│   ├── service.py             # fachada de negocio, seeds, bandeja OpenCode
│   ├── poster.py              # pósters de clips con ffmpeg y caché
│   ├── media.py               # AudioPlayer, VideoPlayer, VideoSurface, waveform
│   ├── comments_panel.py      # panel de comentarios reutilizable
│   ├── script_designs.py      # anclaje de citas y helpers de diseños visuales
│   ├── marketing_scorecard.py # scorecard de campaña (extracción, score, alertas, JSON)
│   ├── dialogs.py             # diálogos modales del tema
│   ├── widgets.py / theme.py  # sistema visual
│   ├── icons.py               # iconos SVG propios
│   ├── native.py · _native.c  # binding C (ctypes) para formas de onda/RMS
│   ├── async_tasks.py         # QThreadPool + puente de señales al hilo GUI
│   ├── mcp_layer.py           # servidor MCP local (herramientas + recursos)
│   └── ui/
│       ├── main_window.py     # ventana, rail, carga, sincronización, InboxDialog
│       ├── home.py            # nivel superior Proyectos
│       ├── memory.py          # nivel superior Memoria
│       ├── project.py         # shell de proyecto con sidebar
│       ├── content*.py        # sección Contenido y sus 5 pestañas
│       ├── marketing.py       # sección Marketing (5 pestañas)
│       ├── scorecard.py       # Scorecard de campaña (widgets QPainter, edición)
│       ├── preview.py         # previsualización + anotaciones
│       ├── responses.py       # comentarios y respuestas
│       ├── doc_editor.py      # visor/editor Markdown con historial Git
│       ├── script_editor.py   # editor de guion en pantalla dividida + diseños visuales
│       ├── versions.py        # diálogo de versiones y restauración
│       └── tabbar.py          # barra de pestañas
├── assets/
│   ├── fonts/                 # Fraunces, Inter + licencias OFL
│   ├── icons/                 # (reservado)
│   └── brand/                 # avatar, Pedernal, banner
├── demo_data/
│   ├── build_demo.py          # generador determinista del canal de demostración
│   └── Canal/                 # canal de demostración sintético (~4 MB)
├── skills/                    # skills de OpenCode (iniciar-, system, -assets-git, -memoria)
├── mcp_server.py              # lanzador del servidor MCP local (stdio)
├── scripts/
│   ├── asset_cli.py           # CLI de snapshot / versions / restore / inbox
│   ├── install_opencode.py    # instala skills + registra MCP en opencode.json
│   ├── start_system.py        # arranque verificado de la interfaz (status/stop/dry-run)
│   ├── build_native.py        # compila system_app/_native.so (gcc)
│   ├── benchmark_system.py    # benchmark reproducible (sync/UI/nativo)
│   └── capture_screenshots.py # generador de capturas para docs
├── tests/                     # pytest (Store, GitAssetFS, parsers)
├── docs/                      # prompts, diseño, arquitectura, manual, capturas…
├── requirements.txt
├── pyproject.toml
├── OPENCODE.md
└── README.md
```

## 3. Resolución de rutas y modos

`system_app/paths.py`:

- Si `System/` está dentro de un canal real (existen `../Documentales` y `../Brand`), se
  usa esa raíz y `data/` como directorio de datos.
- Si no, se usa `demo_data/Canal` y `data_demo/` (canal sintético incluido en el repo).
- `--canal`, `--demo` y `--data-dir` (o variables `MERIDIANO_CANAL` / `MERIDIANO_DATA_DIR`)
  permiten forzar rutas.

## 4. Indexación (`ingest.py`)

`sync_channel(store, root, data_dir, progress)` recorre `Documentales/*` y, por episodio:

1. **Proyecto** (`proyecto.json` + `beats_es.json` + `GUION_ES.md` + `README.md`):
   id `epNN`, título, subtítulo, pregunta específica, descripción, estado inferido
   (`Publicado`, `Programado`, `Listo para publicar`, `Exportado`, `En producción`),
   URLs de YouTube, miniatura, export, candidatos de video (export + Shorts), scripts,
   capítulos y mood.
2. **Clips** (`Videos/<ep>/`, `Imagenes/<ep>/`): `ffprobe` con caché por `(mtime, size)` en
   `data/cache/media_probe.json` (paralelo con `ThreadPoolExecutor`), sidecar `.info.txt`
   (TASL) y heurística de creación propia vs material externo/archivo.
3. **Voz** (`audio/voz/**/*.wav` + `.json` + manifiesto): wave header + sidecar; texto,
   capítulo, beat, palabras, wps, chunks, motor, voz, temperatura.
4. **Música** (`Musica/**` + `.info.txt` + `LICENCIAS.md` + cues del episodio):
   mood, autoría, licencia, comprobante, uso en el episodio y desglose de cues. Los cues
   se normalizan desde distintos formatos del canal (`music_cues_resolved.json`,
   `music_cues.json` con `versions.es.cues`, timecodes o segundos).
5. **Papers** (`FUENTES.md`): parser de tablas Markdown heterogéneas. Reconoce columnas
   por nombre (código, fuente, dato, valor narrado, URL, consulta, nivel/confianza),
   empareja PDFs del episodio por solapamiento de palabras y normaliza niveles A/B/C.

Cada sincronización hace `replace_assets` conservando la columna `overrides_json` de los
assets existentes. Los assets que ya no están en disco se eliminan del índice.

## 5. Base de datos SQLite (`db.py`)

Archivo: `data/system.sqlite3` (o `data_demo/system.sqlite3`), `journal_mode=WAL`.

| Tabla | Contenido |
|---|---|
| `kv` | identidad, ficha de Pedernal, flags de siembra, publicaciones por proyecto, vídeo elegido en Previsualización |
| `projects` | proyecto indexado (`data_json`) + overrides manuales (`overrides_json`) |
| `assets` | activos indexados (`kind` = `clip`, `voice`, `music`, `paper`) + overrides manuales; índice por `(project_id, kind)` |
| `comments` | comentarios por proyecto/sección/elemento (`section`, `target_type`, `target_id`, `target_label`, `kind`, `author`, `body`, `status`) |
| `annotations` | anotaciones de previsualización (`t`, `end_t`, `kind`, `body`, `region_json`, `status`) |
| `script_designs` | diseños visuales anclados al guion (`project_id`, `script_rel`, `quote`, `start_offset`, `end_offset`, `line_start`, `line_end`, `title`, `kind`, `description`, `attachments_json`, `status`, `anchor_ok`, `author`) |
| `scorecards` | caché/índice del scorecard por proyecto (`project_id`, `rel_path`, `data_json`, `updated_at`); la fuente de verdad es `Marketing/CAMPANA_EPxx_.../scorecard.json` |
| `social_comments` | comentarios de audiencia (`platform`, `author`, `body`, `kind`, `target_label`, `status`, `reply_body`, `replied_at`) |
| `accounts` | cuentas conectadas del canal |
| `reports` | evaluaciones e informes IA (`title`, `kind`, `report_date`, `summary`, `body`) |
| `memories` | recuerdos (`title`, `category`, `body`, `tags`, `pinned`, `source`) |
| `asset_versions` | índice de versiones Git (`rel_path`, `commit_hash`, `message`, `size`, `sha256`, `auto`, `author`, `created_at`) |
| `activity` | bitácora local de acciones |

Las conexiones son de vida corta (`with store.connect()`), lo que evita problemas de
concurrencia entre el hilo de interfaz y los hilos de carga/sincronización. El esquema se
crea una sola vez; `journal_mode=WAL` se configura en la inicialización.

## 6. Sistema de archivos versionado con Git (`assets_fs.py`)

### 6.1. `GitAssetFS`

- Repositorio **bare** en `data/assets.git`; `work-tree` = raíz del canal.
- No se crea `.git` dentro de `Canal/`: el repositorio de assets es independiente del
  control de versiones del código de `System/`.
- Operaciones:
  - `snapshot(path, message)` → `git add -f -- <rel>` + `git commit -m … -- <rel>`.
    Si el archivo no difiere del último commit, devuelve `unchanged=True` sin duplicar.
  - `file_at(commit, rel)` → `git show <commit>:<rel>`.
  - `restore(commit, rel, backup_current=True)` → si el estado actual difiere de `HEAD`,
    crea un snapshot automático «Auto: estado previo a restaurar»; después escribe el
    contenido histórico con `git show` en un archivo temporal y lo mueve con `os.replace`.
  - `log(rel)` → historial Git.

### 6.2. `AssetVersionService` y `SystemService`

- Registran cada versión en `asset_versions` con commit, tamaño, sha256, autor, mensaje,
  `auto` y fecha.
- `SystemService.versions(rel_path)` lista versiones; `snapshot_asset(...)` crea una;
  `restore_version(rel, commit, ...)` restaura y registra la nueva versión de trabajo.
- `save_text_file(rel, content, ...)` (guiones, tratado, preferencias, estrategias) crea
  automáticamente un snapshot del contenido anterior antes de sobrescribir. Si el archivo
  tiene diseños visuales asociados, **reancla** sus citas (offsets y líneas) al texto nuevo.
- `attach_pdf(...)` copia el PDF a `Documentales/<ep>/fuentes_pdf/`, actualiza el override
  de la fuente y crea la versión inicial del PDF en Git.
- **Diseños visuales de guion (`script_designs`):** el editor (`ui/script_editor.py`) crea
  un diseño por fragmento seleccionado; `SystemService.attach_design_media` copia la
  imagen o el video a `Documentales/<ep>/diseno_visual/<id>/` (versionado si ≤150 MB) y
  `export_inbox` publica los diseños abiertos en la bandeja (MD+JSON) para OpenCode.
- **Scorecard de campaña (`marketing_scorecard.py`):** `SystemService.get_scorecard`,
  `rebuild_scorecard` y `save_scorecard_manual` extraen las metas de `CAMPANA.md`,
  normalizan `baseline_*.json` y `resultados/*.json` (esquemas heterogéneos entre
  episodios), cruzan los informes Markdown filtrando por episodio y generan
  `Marketing/CAMPANA_EPxx_.../scorecard.json` (esquema `meridiano.scorecard/1`),
  versionándolo en Git local y cacheándolo en `scorecards`. Los overrides manuales viven
  dentro del propio JSON (`manual`) y sobreviven a regenerar. Detalle:
  `docs/MARKETING_SCORECARD.md`.

### 6.3. Flujo de restauración reversible

```mermaid
sequenceDiagram
    participant U as Director (UI/CLI)
    participant S as SystemService
    participant G as GitAssetFS
    participant DB as SQLite
    U->>S: restore_version(rel, commit_v1)
    S->>G: restore(commit_v1, rel)
    G->>G: snapshot(estado actual) si difiere de HEAD → commit_backup
    G->>G: git show commit_v1:rel → archivo temporal → os.replace
    S->>DB: registra commit_backup como AUTO (si existió)
    S->>G: snapshot(contenido restaurado) → commit_restore
    S->>DB: registra commit_restore
    S-->>U: nueva versión de trabajo (reversible)
```

### 6.4. Límites conocidos

- Git guarda objetos completos por versión; para videos de varios GB cada snapshot ocupa
  espacio similar al archivo y puede tardar. La UI avisa antes de versionar archivos
  >150 MB y la CLI está disponible para operaciones por lotes.
- Los archivos de datos de `data/` y `data_demo/` no se versionan en el repositorio del
  código (`.gitignore`).

## 7. Interfaz PyQt6

- **Arranque:** `MainWindow` muestra `LoadingPage`; un `BootstrapWorker(QThread)` abre
  SQLite, ejecuta `sync_channel`, crea el servicio (`service_bootstrap`) y devuelve el
  control al hilo de UI. Si se pasa `preloaded_service` (tests/capturas) se salta la carga.
- **Tema:** `theme.py` carga Fraunces/Inter, define la paleta del tratado y un QSS con
  scrollbars personalizadas, botones, chips, inputs, sliders y paneles. La paleta oscura
  se fija también con `QPalette` para evitar fondos nativos claros.
- **Componentes propios:** `VideoSurface(QGraphicsView)` con `QGraphicsVideoItem` y
  overlays de regiones; `VideoPlayer` con controles; `AudioPlayer` con `WaveformWidget`
  (envolvente calculada desde WAV o vía ffmpeg); `MarkdownView` con CSS editorial;
  `CommentsPanel`; `AnnotationTimeline`; `ProjectThumb`; `MeridianMark`.
- **Hilos:** carga inicial y sincronización corren en `QThread`; la UI solo se actualiza
  en el hilo principal mediante señales.
- **Multimedia:** `QMediaPlayer` + `QAudioOutput`; backend FFmpeg de Qt 6. Si un video no
  se puede reproducir, se muestra el póster extraído con ffmpeg y se informa del error.

## 8. Contrato con OpenCode

Cada escritura relevante llama a `SystemService.export_inbox()`, que genera:

- `exports/opencode_inbox.md` — legible por humanos/agentes: comentarios abiertos por
  sección, anotaciones abiertas con tiempo/zona, comentarios de redes pendientes, memorias
  activas y metadatos editados manualmente.
- `exports/opencode_inbox.json` — misma información estructurada.
- `exports/memoria_para_opencode.md` — identidad + recuerdos.
- `exports/estado_sistema.json` — volcado completo bajo demanda (`export_full_snapshot`).

La CLI (`scripts/asset_cli.py`) permite a OpenCode o al director operar sin interfaz.

## 8.1. Capa MCP y skills

- `mcp_server.py` → `system_app.mcp_layer:main` inicia un servidor **FastMCP** por stdio
  (sin puertos ni red). `CanalContext` carga SQLite/Git de forma perezosa en la primera
  herramienta; si la base está vacía, indexa el canal una vez.
- 56 herramientas agrupadas en: contexto (`overview`, `list_projects`, `get_project`,
  `list_assets`, `get_asset`, `search`), documentos/bandeja (`read_document`,
  `write_document`, `inbox`, `export_state`), comentarios, anotaciones, diseños visuales
  de guion, redes, marketing y scorecard (`list_campaigns`, `get_scorecard`,
  `rebuild_scorecard`, `save_scorecard`, informes y cuentas), memoria/identidad/mascota, y
  Git local/edición manual (`snapshot_asset`, `list_versions`, `versioned_assets`,
  `restore_version`, `update_asset_metadata`, `update_project`, `attach_pdf`). Recursos:
  `meridiano://inbox`, `meridiano://memoria`, `meridiano://overview`.
- Las herramientas escriben a través de `SystemService`, por lo que cada cambio actualiza
  SQLite y regenera la bandeja de OpenCode. Las rutas se validan dentro de la raíz del canal;
  `write_document` solo admite extensiones de texto; `delete_*` exige `confirm=True`.
- `scripts/install_opencode.py` copia `skills/*` a `~/.config/opencode/skills/` y registra
  `meridiano-system` en `mcp.servers` de `opencode.json` con respaldo previo.
- Referencia y ejemplos: `docs/MCP.md`. Pruebas: `tests/test_mcp.py` (cliente MCP real por
  stdio contra un canal temporal) y `tests/test_skills_install.py`.

## 9. Pruebas y calidad

- `pytest` (50 pruebas): `tests/test_store.py` (CRUD y overrides), `tests/test_versions.py`
  (snapshot, restauración reversible, backup de cambios sin versionar, guardado con
  auto-versionado, PDF adjunto, rutas fuera del canal), `tests/test_ingest.py` (parsers de
  sidecars, tablas FUENTES heterogéneas, niveles, helpers y matching de carpetas de
  campaña), `tests/test_mcp.py` (flujo MCP completo por stdio, incluido el scorecard),
  `tests/test_skills_install.py` (frontmatter de skills e instalador idempotente),
  `tests/test_start_system.py` (skill de arranque y `--dry-run` del lanzador),
  `tests/test_native.py` (binding C vs Python, RMS, caché de formas de onda y `apply_sync`
  en `test_store.py`), `tests/test_script_designs.py` (diseños visuales, adjuntos, bandeja
  y editor offscreen), `tests/test_scorecard.py` (metas, snapshots heterogéneos, score,
  alertas, edición manual, Git y bandeja) y `tests/test_ui_scorecard.py` (pestaña
  Scorecard, widgets y edición en offscreen).
- `scripts/capture_screenshots.py` reproduce las capturas de `docs/capturas/` en modo real
  o demo.
- `scripts/asset_cli.py` permite verificar el versionado desde terminal.