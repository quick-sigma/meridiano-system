# MERIDIANO System

[English](README.en.md) · [Portafolio](https://pyramidbuilder-portfolio.pyramidbuilder1.workers.dev/)

**Estudio de escritorio para la producción de contenido del canal MERIDIANO.**
Interfaz en **Python + PyQt6**, persistencia en **SQLite** y sistema de archivos versionado
con **Git local**. Diseñado por **Jaime Adolfo Crispi Torres** como proyecto de portafolio.

![Inicio de MERIDIANO System](docs/capturas/01_inicio_proyectos.png)

> **Diseño:** Jaime Adolfo Crispi Torres · **Implementación asistida:** OpenCode ·
> **Versión:** 1.5.2 · Los prompts originales y su versión corregida/extendida están en
> [`docs/PROMPTS.md`](docs/PROMPTS.md).

---

## Qué es

MERIDIANO System es el lugar donde se **visualiza, comenta, corrige y recuerda** el trabajo
del canal, sin reemplazar a OpenCode: todo lo que se escribe o anota se guarda en disco y
se exporta a una **bandeja de texto plano** que OpenCode puede leer y ejecutar.

- **Nivel superior Proyectos:** tarjetas con la miniatura real del video, estado, duración,
  pregunta específica, capítulos y conteo de materia prima. Al hacer clic se entra al
  proyecto.
- **Nivel superior Memoria:** recuerdos del director, identidad y descripción del canal,
  ficha de Pedernal, tratado del canal y preferencias de contenido.
- **Proyecto con sidebar + pestañas:**
  1. **Contenido** — Clips de video · Clips de voz · Música · Papers y fuentes · Guión.
  2. **Marketing** — Scorecard · Cuentas conectadas · Redes sociales · Estrategia de
     contenido · Evaluaciones e informes IA.
  3. **Previsualización** — reproductor del video del episodio con anotaciones por tiempo
     y por zona dibujada sobre el fotograma.
  4. **Comentarios y respuestas** — comentarios de audiencia clasificados por tipo, con
     editor de respuesta, plantillas y estados.
- **Comentarios en todas las categorías de Contenido y Marketing**, por elemento
  seleccionado o por sección, guardados en SQLite y exportados a OpenCode.
- **Editor de guion con diseños visuales (v1.4):** al pulsar **Editar guion** se abre una
  pantalla dividida (guion editable + panel de diseños). Se selecciona un fragmento del
  guion y se crea un diseño visual con título, tipo, descripción y **adjuntos de imagen o
  video** (copiados a `Documentales/<ep>/diseno_visual/<id>/` y versionados en Git local).
  Los diseños quedan anclados al fragmento (cita, líneas y offsets que se reanclan al
  guardar el guion), se exportan a la bandeja de OpenCode y se leen con las herramientas
  MCP `list_script_designs` / `get_script_design` para implementarlos en el video.
- **Marketing Scorecard (v1.5):** nueva primera pestaña de Marketing que convierte los
  archivos de cada campaña (`CAMPANA.md`, `baseline_*.json`, `resultados/*.json` e
  informes) en un `scorecard.json` versionado con anillo de score, metas con estado
  (cumplida, en ritmo, en riesgo, no cumplida, sin datos), KPIs con referencias de
  industria, alertas accionables, embudo, tendencia entre checkpoints, rendimiento por
  pieza (Shorts/TikTok), fuentes de tráfico, línea de tiempo, comparador de campañas y
  veredicto del informe IA. Lo que falta se muestra como «sin dato»: nunca inventa
  cifras. Editable a mano (se conserva al regenerar) y sin tocar los informes Markdown.
  Ver [`docs/MARKETING_SCORECARD.md`](docs/MARKETING_SCORECARD.md).
- **Exportar Scorecard (v1.5.1):** botón **Exportar** en la pestaña Scorecard para guardar
  el **PNG del panel**, un **informe PDF** o **HTML** en `Marketing/INFORMES/` (versionado en
  Git local) y tool MCP `export_scorecard`; el informe resume score, metas, KPIs, alertas,
  piezas, tráfico y checkpoints sin modificar los informes Markdown originales.
- **Atajos y velocidad en la previsualización (v1.5.2):** clic en el video enfoca el
  reproductor y habilita **Espacio** o **K** (play/pausa), **←/→ ±5 s**,
  **Shift+←/→ ±30 s**, **J/L ±10 s**, **M** silenciar, **+/−** velocidad (0,5×–2×)
  con indicador clicable para volver a 1× y **0** para 1×. La ayuda está en la línea bajo
  el timeline y en el tooltip del reproductor.
- **Rendimiento (v1.3):** sincronización en una sola transacción SQLite + `ffprobe` en
  paralelo, pestañas perezosas, formas de onda y pósters en hilos (`QThreadPool`),
  caché de envolventes y **binding de C** (`_native.c` → `_native.so`) para el cálculo de
  formas de onda. Ver [`docs/RENDIMIENTO.md`](docs/RENDIMIENTO.md).
- **Capa MCP + skills para OpenCode (v1.1):** servidor MCP local `meridiano-system` con
  56 herramientas (bandeja, comentarios, anotaciones, diseños visuales de guion,
  scorecard de campaña, respuestas, informes, memoria, Git local y edición manual) y 4 skills (`iniciar-meridiano-system`, `meridiano-system`,
  `meridiano-assets-git`, `meridiano-memoria`) instalables con `scripts/install_opencode.py`. Ver
  [`docs/MCP.md`](docs/MCP.md).
- **Todo editable manualmente:** metadatos de cualquier asset, proyecto, guiones,
  tratado, preferencias, estrategias, informes, cuentas, publicaciones, comentarios,
  anotaciones, respuestas, identidad, Pedernal y recuerdos.
- **Git local de assets:** crear versiones, ver historial y **restaurar** cualquier archivo
  de forma reversible, desde la interfaz o con `scripts/asset_cli.py`.
- **Dos modos:** detecta automáticamente el canal real si `System/` vive dentro de `Canal/`;
  si se clona el repositorio suelto, usa un **canal de demostración sintético** incluido.

## Capturas

| Contenido · clips de video | Contenido · clips de voz |
|---|---|
| ![Clips](docs/capturas/02_contenido_clips.png) | ![Voz](docs/capturas/04_contenido_voz.png) |
| **Música y atribuciones** | **Papers y fuentes** |
| ![Música](docs/capturas/05_contenido_musica.png) | ![Fuentes](docs/capturas/06_contenido_papers.png) |
| **Guión Markdown editable** | **Marketing · cuentas y estrategia** |
| ![Guión](docs/capturas/07_contenido_guion.png) | ![Marketing](docs/capturas/09_marketing_estrategia.png) |
| **Marketing · Scorecard de campaña (demo)** | **Marketing · informes IA** |
| ![Scorecard](docs/capturas/17_marketing_scorecard.png) | ![Informes](docs/capturas/11_marketing_informes.png) |
| **Previsualización con anotación por zona** | **Comentarios y respuestas** |
| ![Previsualización](docs/capturas/12_previsualizacion_anotaciones.png) | ![Respuestas](docs/capturas/13_comentarios_respuestas.png) |
| **Memoria · identidad editable** | **Memoria · recuerdos y Pedernal** |
| ![Identidad](docs/capturas/14_memoria_identidad.png) | ![Recuerdos](docs/capturas/16_memoria_recuerdos.png) |

Todas las capturas (17) están en [`docs/capturas/`](docs/capturas/) y se regeneran con
`scripts/capture_screenshots.py`. Las capturas del canal real usan los assets privados del
director; las de demo usan el dataset sintético para mostrar comentarios, anotaciones e
informes con datos de ejemplo.

## Stack

- **PyQt6 / Qt 6** — widgets propios, tema oscuro editorial (obsidiana, ámbar, hueso),
  Fraunces + Inter (OFL), iconografía SVG propia, `QMediaPlayer` + `QGraphicsVideoItem`.
- **SQLite** (`system.sqlite3`, WAL) — proyectos, assets, overrides, comentarios,
  anotaciones, cuentas, informes, memorias, versiones y actividad.
- **Git local** (`assets.git`, repo *bare* aislado con work-tree = raíz del canal) —
  versiones reales y restauración reversible de archivos.
- **C nativo + hilos** — `system_app/_native.c` (gcc `-O3`, ctypes) para picos de forma
  de onda/RMS (~180× vs Python puro) con respaldo Python; `async_tasks.py` (QThreadPool)
  para no bloquear la interfaz.
- **MCP local (stdio)** — `mcp_server.py` + `system_app/mcp_layer.py` (FastMCP) expone
  System como herramientas para OpenCode, sin puertos abiertos.
- **ffprobe / ffmpeg** — metadatos de video y audio, pósters y formas de onda.

```mermaid
flowchart LR
    C["Canal/ · archivos reales"] --> I["ingest.py · indexación"]
    I --> DB[("SQLite")]
    U["Interfaz PyQt6"] <--> DB
    U --> G[("Git local · assets.git")]
    G -. work-tree .-> C
    U --> B["exports/opencode_inbox.md"]
    B --> O["OpenCode · lee y ejecuta"]
    O --> C
    O --> DB
    O <--> M["MCP local · meridiano-system"]
    M <--> DB
    M <--> G
```

Más detalle: [`docs/ARQUITECTURA.md`](docs/ARQUITECTURA.md).

## Instalación y uso

Requisitos: Linux, Python 3.10+, `ffmpeg`/`ffprobe` en el PATH.

```bash
git clone https://github.com/quick-sigma/meridiano-system.git
cd meridiano-system
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
./run.sh --demo          # modo demostración (autocontenido)
```

Para usar System desde OpenCode con la capa MCP y las skills:

```bash
.venv/bin/pip install -r requirements-mcp.txt
.venv/bin/python scripts/install_opencode.py
# reinicia OpenCode y prueba: «Usa overview e inbox del MCP meridiano-system»
```

Para usarlo con el canal real, coloca o clona el repositorio como `Canal/System/`:

```bash
cd /ruta/a/Canal/System
./run.sh                 # autodetecta Canal/ y usa System/data/
./run.sh --canal /otra/ruta/Canal --data-dir /otra/ruta/datos
```

- `./run.sh --version` muestra la versión.
- **Arranque verificado:** `python3 scripts/start_system.py` (skill `iniciar-meridiano-system`;
  usar `--dry-run`, `--status` o `--stop` para comprobar, ver estado o cerrar).
- La **primera carga** indexa los videos con `ffprobe` (con pantalla de progreso y caché);
  las siguientes son rápidas.
- El repositorio no contiene los assets privados del canal real ni bases de datos locales
  (`data/` y `data_demo/` están en `.gitignore`).

## Edición manual y actualización

- **Editar proyecto:** título, subtítulo, pregunta, estado, descripción, URL, duración y
  miniatura. Se guarda como override en SQLite.
- **Editar metadatos de un asset:** botón *Editar metadatos* en clips, voces, música y
  fuentes; incluye campos comunes y «Otros campos (clave: valor)» para cualquier metadato.
  Los overrides sobreviven a las resincronizaciones.
- **Editar guion y diseños visuales:** el guion se edita en pantalla dividida con su panel
  de diseños visuales (fragmento + descripción + imágenes/videos adjuntos); también se
  editan tratado, preferencias, estrategia/campaña y vía de difusión
  se editan en su visor Markdown. Al guardar, el contenido anterior se versiona
  automáticamente en Git; el historial permite restaurar.
- **Editar marketing:** cuentas, publicaciones, informes y comentarios tienen CRUD completo.
  El **Scorecard** se edita desde su pestaña (resumen, veredicto, acción recomendada y
  meta/peso/etiqueta de cada objetivo) sin tocar el informe Markdown original;
  *Regenerar* relee los archivos de la campaña y conserva las ediciones manuales.
- **Editar memoria:** recuerdos (CRUD + fijar), identidad y ficha de Pedernal.
- **Sincronizar:** vuelve a indexar el canal en segundo plano.

## SQLite + Git local

- `data/system.sqlite3`: 13 tablas (`kv`, `projects`, `assets`, `comments`, `annotations`,
  `script_designs`, `social_comments`, `accounts`, `reports`, `scorecards`, `memories`,
  `asset_versions`, `activity`).
- `data/assets.git`: repositorio Git *bare* aislado. Crear versión = commit real; restaurar
  = se guarda el estado actual como versión automática, se escribe el contenido histórico y
  se registra una nueva versión de trabajo. Nada se pierde y todo es reversible.
- **CLI:**

```bash
PY=.venv/bin/python
$PY scripts/asset_cli.py snapshot Documentales/01_El_viaje_del_silicio/GUION_LITERARIO_ES.md -m "Guion aprobado"
$PY scripts/asset_cli.py versions Documentales/01_El_viaje_del_silicio/GUION_LITERARIO_ES.md
$PY scripts/asset_cli.py restore  Documentales/01_El_viaje_del_silicio/GUION_LITERARIO_ES.md <commit>
$PY scripts/asset_cli.py inbox --print
$PY scripts/asset_cli.py export
$PY scripts/asset_cli.py sync --json
```

> Git guarda objetos completos: versionar videos de varios GB ocupa espacio similar al
> archivo. La interfaz avisa antes de versionar archivos >150 MB; para el día a día se
> versionan guiones, fuentes, PDFs, estrategias y documentos.

## Capa MCP y skills

- **Servidor MCP local `meridiano-system`** (`mcp_server.py`, transporte stdio, sin red):
  56 herramientas para contexto (`overview`, `inbox`, `list_projects`, `list_assets`,
  `list_script_designs`, `get_script_design`, `resolve_script_design`,
  `search`…), cierre de pendientes (`resolve_comment`, `resolve_annotation`,
  `reply_social_comment`), marketing y scorecard (`save_report`, `save_account`,
  `list_campaigns`, `get_scorecard`, `rebuild_scorecard`, `save_scorecard`, `export_scorecard`), memoria
  (`save_memory`, `update_identity`, `update_mascot`), versionado (`snapshot_asset`,
  `list_versions`, `restore_version`) y edición manual (`update_asset_metadata`,
  `update_project`, `write_document`, `attach_pdf`). Recursos `meridiano://inbox`,
  `meridiano://memoria`, `meridiano://overview`.
- **Skills** en `skills/` (copiadas a `~/.config/opencode/skills/`):
  - `iniciar-meridiano-system`: abrir/verificar/cerrar la interfaz (`scripts/start_system.py`).
  - `meridiano-system`: flujo diario de bandeja, comentarios, anotaciones y respuestas.
  - `meridiano-assets-git`: versionar/restaurar assets y documentos con Git local.
  - `meridiano-memoria`: recuerdos, identidad, Pedernal, tratado y preferencias.
- **Instalador idempotente:** `scripts/install_opencode.py` (con `--dry-run`, `--demo`,
  `--config`, `--skills-dir`); respalda `opencode.json` antes de registrar el servidor.
- Referencia completa de herramientas, ejemplos y seguridad: [`docs/MCP.md`](docs/MCP.md).

## Comunicación con OpenCode

Cada escritura regenera en `data/exports/`:

- `opencode_inbox.md` / `.json` — comentarios abiertos por sección, anotaciones de
  previsualización con tiempo y zona, comentarios de redes pendientes, memorias activas y
  metadatos editados manualmente.
- `memoria_para_opencode.md` — identidad del canal + recuerdos.
- `estado_sistema.json` — volcado completo bajo demanda.

Contrato completo y ejemplos de escritura en [`OPENCODE.md`](OPENCODE.md),
[`docs/OPENCODE.md`](docs/OPENCODE.md) y [`docs/MCP.md`](docs/MCP.md).

## Rendimiento

| Medida (canal demo, NVMe) | Antes v1.2 | Ahora v1.3 | Mejora |
|---|---:|---:|---:|
| Sincronización fría | 1,13 s | **0,26 s** | ~4,3× |
| Sincronización con caché | 0,34 s | **0,03 s** | ~10,5× |
| Retorno de `open_project()` | 1,42 s | **0,18 s** | ~8× |
| Forma de onda (4,4 M muestras, 150 buckets) | 366 ms (Python) | **2 ms (C)** | ~180× |

Detalle de metodología, perfilado, cambios y límites en [`docs/RENDIMIENTO.md`](docs/RENDIMIENTO.md).
Reproducible con `.venv/bin/python scripts/benchmark_system.py`; el binario nativo se compila
con `.venv/bin/python scripts/build_native.py` (si no hay gcc, se usa el respaldo Python).

## Pruebas

```bash
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/python -m pytest
```

50 pruebas cubren SQLite (CRUD, overrides persistentes, counts, versiones), Git local
(snapshot, restauración reversible, backup de cambios sin versionar, auto-versionado al
guardar, PDF adjunto, rutas fuera del canal), parsers de indexación (sidecars TASL,
tablas `FUENTES.md` heterogéneas, niveles, helpers), el flujo MCP completo por stdio
(`tests/test_mcp.py`) el instalador de skills/MCP (`tests/test_skills_install.py`), el lanzador de arranque
(`tests/test_start_system.py`), el binding C vs Python y la caché de ondas (`tests/test_native.py`),
los diseños visuales de guion, sus adjuntos, la bandeja y el editor en offscreen
(`tests/test_script_designs.py`) y el scorecard de campaña (`tests/test_scorecard.py`:
metas, checkpoints heterogéneos, score, alertas, edición manual y Git;
`tests/test_ui_scorecard.py`: widgets, edición y navegación en offscreen).

## Estructura

```text
System/
├── main.py · run.sh · mcp_server.py  # lanzadores de la app y del servidor MCP
├── system_app/                   # código de la aplicación
│   ├── app.py · theme.py · widgets.py · icons.py
│   ├── db.py · assets_fs.py · ingest.py · service.py · media.py
│   ├── marketing_scorecard.py    # scorecard de campañas (metas, score, alertas, JSON)
│   ├── comments_panel.py · dialogs.py · poster.py · paths.py
│   ├── native.py · _native.c     # binding C (ctypes) para formas de onda/RMS
│   ├── async_tasks.py            # QThreadPool + señales para cargas en segundo plano
│   ├── mcp_layer.py              # capa MCP local (56 herramientas + recursos)
│   └── ui/                       # pantallas (home, memoria, project, content, marketing, scorecard, preview, responses)
├── assets/                       # fuentes OFL, iconos, marca
├── demo_data/                    # canal sintético + build_demo.py
├── skills/                       # skills de OpenCode (4: inicio, sistema, Git, memoria)
├── scripts/                      # asset_cli.py · install_opencode.py · start_system.py · build_native.py · benchmark_system.py · capture_screenshots.py
├── tests/                        # pytest
├── docs/                         # prompts, diseño, arquitectura, manual, OpenCode, roadmap, capturas
├── OPENCODE.md · README.md · LICENSE · THIRD_PARTY_NOTICES.md
└── requirements*.txt · requirements-mcp.txt · pyproject.toml
```

## Documentación

- [`docs/PROMPTS.md`](docs/PROMPTS.md) — prompts originales de Jaime + versión corregida y extendida + autoría.
- [`docs/DISENO.md`](docs/DISENO.md) — autoría y decisiones de diseño del programa.
- [`docs/ARQUITECTURA.md`](docs/ARQUITECTURA.md) — diagramas, SQLite, Git local, indexación, UI.
- [`docs/MANUAL_DE_USO.md`](docs/MANUAL_DE_USO.md) — guía completa de uso.
- [`docs/OPENCODE.md`](docs/OPENCODE.md) — contrato con OpenCode, tablas y ejemplos.
- [`docs/MCP.md`](docs/MCP.md) — capa MCP local, herramientas, skills, instalación y seguridad.
- [`docs/MARKETING_SCORECARD.md`](docs/MARKETING_SCORECARD.md) — scorecard de campañas: esquema JSON, cálculo, alertas, benchmarks, UI y MCP.
- [`docs/SCRIPTVIZ.md`](docs/SCRIPTVIZ.md) — auditoría de guiones (scriptviz): CLI, scorecard, reglas, caché, versionado y calibración.
- [`docs/RENDIMIENTO.md`](docs/RENDIMIENTO.md) — perfilado, hilos, binding de C y resultados medidos.
- [`docs/ROADMAP.md`](docs/ROADMAP.md) — próximos pasos y límites honestos.
- [`docs/capturas/`](docs/capturas/) — capturas de la interfaz.
- [`docs/imagenes_adjuntas/`](docs/imagenes_adjuntas/) — carpeta para imágenes que adjunte el diseñador.

## Autoría y licencia

- **Diseño del programa, flujo, secciones, pestañas, memoria y reglas:** Jaime Adolfo
  Crispi Torres. Ver [`docs/PROMPTS.md`](docs/PROMPTS.md) y [`docs/DISENO.md`](docs/DISENO.md).
- **Implementación:** desarrollada con OpenCode a partir de ese diseño.
- **Código:** licencia MIT (ver [`LICENSE`](LICENSE)).
- **Fuentes:** Fraunces e Inter bajo SIL OFL 1.1 (ver `assets/fonts/OFL-*.txt`).
- **Canal de demostración:** contenido sintético original generado por `demo_data/build_demo.py`.
- **Terceros:** ver [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md).