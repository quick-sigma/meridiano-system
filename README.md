# MERIDIANO System

**Estudio de escritorio para la producción de contenido del canal MERIDIANO.**
Interfaz en **Python + PyQt6**, persistencia en **SQLite** y sistema de archivos versionado
con **Git local**. Diseñado por **Jaime Adolfo Crispi Torres** como proyecto de portafolio.

![Inicio de MERIDIANO System](docs/capturas/01_inicio_proyectos.png)

> **Diseño:** Jaime Adolfo Crispi Torres · **Implementación asistida:** OpenCode ·
> **Versión:** 1.0 · Los prompts originales y su versión corregida/extendida están en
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
  2. **Marketing** — Cuentas conectadas · Redes sociales · Estrategia de contenido ·
     Evaluaciones e informes IA.
  3. **Previsualización** — reproductor del video del episodio con anotaciones por tiempo
     y por zona dibujada sobre el fotograma.
  4. **Comentarios y respuestas** — comentarios de audiencia clasificados por tipo, con
     editor de respuesta, plantillas y estados.
- **Comentarios en todas las categorías de Contenido y Marketing**, por elemento
  seleccionado o por sección, guardados en SQLite y exportados a OpenCode.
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
| **Previsualización con anotación por zona** | **Comentarios y respuestas** |
| ![Previsualización](docs/capturas/12_previsualizacion_anotaciones.png) | ![Respuestas](docs/capturas/13_comentarios_respuestas.png) |
| **Memoria · identidad editable** | **Memoria · recuerdos y Pedernal** |
| ![Identidad](docs/capturas/14_memoria_identidad.png) | ![Recuerdos](docs/capturas/16_memoria_recuerdos.png) |

Todas las capturas (16) están en [`docs/capturas/`](docs/capturas/) y se regeneran con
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

Para usarlo con el canal real, coloca o clona el repositorio como `Canal/System/`:

```bash
cd /ruta/a/Canal/System
./run.sh                 # autodetecta Canal/ y usa System/data/
./run.sh --canal /otra/ruta/Canal --data-dir /otra/ruta/datos
```

- `./run.sh --version` muestra la versión.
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
- **Editar documentos:** guión, tratado, preferencias, estrategia/campaña y vía de difusión
  se editan en su visor Markdown. Al guardar, el contenido anterior se versiona
  automáticamente en Git; el historial permite restaurar.
- **Editar marketing:** cuentas, publicaciones, informes y comentarios tienen CRUD completo.
- **Editar memoria:** recuerdos (CRUD + fijar), identidad y ficha de Pedernal.
- **Sincronizar:** vuelve a indexar el canal en segundo plano.

## SQLite + Git local

- `data/system.sqlite3`: 11 tablas (`kv`, `projects`, `assets`, `comments`, `annotations`,
  `social_comments`, `accounts`, `reports`, `memories`, `asset_versions`, `activity`).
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

## Comunicación con OpenCode

Cada escritura regenera en `data/exports/`:

- `opencode_inbox.md` / `.json` — comentarios abiertos por sección, anotaciones de
  previsualización con tiempo y zona, comentarios de redes pendientes, memorias activas y
  metadatos editados manualmente.
- `memoria_para_opencode.md` — identidad del canal + recuerdos.
- `estado_sistema.json` — volcado completo bajo demanda.

Contrato completo y ejemplos de escritura en [`OPENCODE.md`](OPENCODE.md) y
[`docs/OPENCODE.md`](docs/OPENCODE.md).

## Pruebas

```bash
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/python -m pytest
```

16 pruebas cubren SQLite (CRUD, overrides persistentes, counts, versiones), Git local
(snapshot, restauración reversible, backup de cambios sin versionar, auto-versionado al
guardar, PDF adjunto, rutas fuera del canal) y parsers de indexación (sidecars TASL,
tablas `FUENTES.md` heterogéneas, niveles, helpers).

## Estructura

```text
System/
├── main.py · run.sh              # lanzador
├── system_app/                   # código de la aplicación
│   ├── app.py · theme.py · widgets.py · icons.py
│   ├── db.py · assets_fs.py · ingest.py · service.py · media.py
│   ├── comments_panel.py · dialogs.py · poster.py · paths.py
│   └── ui/                       # pantallas (home, memoria, project, content, marketing, preview, responses)
├── assets/                       # fuentes OFL, iconos, marca
├── demo_data/                    # canal sintético + build_demo.py
├── scripts/                      # asset_cli.py · capture_screenshots.py
├── tests/                        # pytest
├── docs/                         # prompts, diseño, arquitectura, manual, OpenCode, roadmap, capturas
├── OPENCODE.md · README.md · LICENSE · THIRD_PARTY_NOTICES.md
└── requirements*.txt · pyproject.toml
```

## Documentación

- [`docs/PROMPTS.md`](docs/PROMPTS.md) — prompts originales de Jaime + versión corregida y extendida + autoría.
- [`docs/DISENO.md`](docs/DISENO.md) — autoría y decisiones de diseño del programa.
- [`docs/ARQUITECTURA.md`](docs/ARQUITECTURA.md) — diagramas, SQLite, Git local, indexación, UI.
- [`docs/MANUAL_DE_USO.md`](docs/MANUAL_DE_USO.md) — guía completa de uso.
- [`docs/OPENCODE.md`](docs/OPENCODE.md) — contrato con OpenCode, tablas y ejemplos.
- [`docs/ROADMAP.md`](docs/ROADMAP.md) — próximos pasos y límites honestos de la v1.0.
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