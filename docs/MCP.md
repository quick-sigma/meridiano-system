# Capa MCP y skills de MERIDIANO System

La capa MCP convierte todo lo que System guarda (bandeja, comentarios, anotaciones,
respuestas, informes, scorecard de campañas, memoria y versiones Git locales) en **herramientas MCP** que
OpenCode puede llamar directamente, sin abrir la interfaz ni escribir SQL a mano.

```
OpenCode  ──MCP stdio──▶  mcp_server.py (meridiano-system)  ──▶  SQLite + Git local + exports/
   ▲                                                                       │
   └──────────────────────────  archivos reales de Canal/  ◀───────────────┘
```

## 1. Instalación

```bash
cd System
.venv/bin/pip install -r requirements-mcp.txt      # PyQt6 + markdown + mcp
.venv/bin/python scripts/install_opencode.py
```

El instalador (idempotente):

1. Copia las 4 skills de `System/skills/` a `~/.config/opencode/skills/`:
   - **`iniciar-meridiano-system`** — iniciar, verificar o cerrar la interfaz con
     `scripts/start_system.py` (`--status`, `--dry-run`, `--stop`, `--demo`).
   - **`meridiano-system`** — operar la bandeja y el flujo de trabajo diario.
   - **`meridiano-assets-git`** — versionar y restaurar assets/documentos.
   - **`meridiano-memoria`** — recuerdos, identidad, Pedernal, tratado y preferencias.
2. Registra el servidor MCP local `meridiano-system` en
   `~/.config/opencode/opencode.json` (respalda el archivo antes):
   ```json
   "meridiano-system": {
     "type": "local",
     "command": ["/ruta/al/venv/bin/python", "/ruta/a/Canal/System/mcp_server.py"],
     "enabled": true,
     "environment": {
       "MERIDIANO_CANAL": "/ruta/a/Canal",
       "MERIDIANO_DATA_DIR": "/ruta/a/Canal/System/data"
     }
   }
   ```
3. **Reinicia OpenCode** para que cargue el servidor y las skills nuevas.

La skill `create-video` (nivel usuario) está integrada con System: lee `inbox` en cada fase,
versiona entregables, resuelve comentarios/anotaciones y usa la memoria del canal. Su respaldo
previo a la integración es `~/.config/opencode/skills/create-video/SKILL.md.bak-20261223-sin-system`.

Opciones útiles: `--dry-run`, `--skills-dir`, `--config`, `--python`, `--channel`,
`--data-dir`, `--demo`, `--no-skills`, `--no-mcp`.

### Ejecución manual / otros clientes MCP

```bash
PY=/home/pyramidbuilder/.venvs/system/bin/python
$PY mcp_server.py                       # autodetecta canal real (si System está en Canal/) o demo
$PY mcp_server.py --demo                # canal de demostración
$PY mcp_server.py --canal /ruta/Canal --data-dir /ruta/datos
```

Transporte: **stdio** (JSON-RPC de MCP). El servidor no imprime nada en stdout fuera del
protocolo; los logs de FastMCP van a stderr. Carga SQLite/Git de forma perezosa en la
primera herramienta que lo necesita (no bloquea el handshake).

## 2. Herramientas expuestas (56)

En OpenCode se muestran con el prefijo del servidor MCP (`meridiano-system_<tool>`; en Code
Mode: `tools["meridiano-system"].<tool>`). Los nombres exactos pueden variar según la
versión de OpenCode: usa `overview` como primera llamada.

### Contexto y búsqueda
| Herramienta | Qué hace |
|---|---|
| `overview()` | Modo (real/demo), rutas, proyectos, pendientes, memorias y flujo recomendado. **Empieza siempre aquí.** |
| `list_projects(status=None)` | Proyectos con estado, pregunta, conteos, duración, URL y guiones. |
| `get_project(project_id)` | Detalle del proyecto: capítulos, scripts, export, campaña, baseline, publicaciones, informes, pendientes y resumen del `scorecard` (`score`, `band`, `rel_path`). |
| `list_assets(project_id, kind, query=None, limit=25, offset=0, only_used=None, level=None)` | Lista activos `clip`, `voice`, `music` o `paper` con resumen de metadatos. |
| `get_asset(asset_id)` | Ficha completa de un activo, incluidos overrides manuales. |
| `search(query, project_id=None, kinds=None, limit=15)` | Búsqueda global en proyectos, activos, comentarios, anotaciones, redes, informes, memorias y cuentas. |

### Documentos y bandeja
| Herramienta | Qué hace |
|---|---|
| `read_document(path, offset=0, max_chars=30000)` | Lee un documento de texto del canal (guiones, tratado, preferencias, FUENTES, estrategias…). |
| `write_document(path, content, message="", project_id=None)` | Guarda un documento de texto **auto-versionando** el contenido anterior en Git local. |
| `inbox(format="json"\|"markdown", include_resolved=False)` | Bandeja lista para trabajar: comentarios, anotaciones, **diseños visuales de guion** y redes pendientes (JSON) o el Markdown completo. |
| `export_state()` | Escribe `exports/estado_sistema.json` y devuelve la ruta. |

### Comentarios (Contenido y Marketing)
| Herramienta | Qué hace |
|---|---|
| `add_comment(project_id, section, target_type, target_id, target_label, body, kind="nota", author="OpenCode")` | Añade un comentario (se exporta a la bandeja). `kind`: `nota`, `correccion`, `idea`, `aprobacion`, `pregunta`. |
| `resolve_comment(comment_id, note="")` | Marca como resuelto; `note` se registra en `activity`. |
| `reopen_comment(comment_id)` | Reabre un comentario resuelto. |
| `delete_comment(comment_id, confirm=True)` | Elimina (solo con confirmación explícita). |

### Anotaciones de previsualización
| Herramienta | Qué hace |
|---|---|
| `list_annotations(project_id, include_resolved=False)` | Lista anotaciones con instante, tipo, zona y estado. |
| `add_annotation(project_id, t, body, kind="correccion", end_t=None, region=None)` | Añade una anotación en el segundo `t`; `region={x,y,w,h}` normalizada 0..1. |
| `resolve_annotation(annotation_id, note="")` | Marca resuelta. |
| `reopen_annotation(annotation_id)` | Reabre. |
| `delete_annotation(annotation_id, confirm=True)` | Elimina con confirmación explícita. |

### Diseños visuales de guion
| Herramienta | Qué hace |
|---|---|
| `list_script_designs(project_id, script_rel=None, include_done=False)` | Lista los diseños visuales del guion (abiertos por defecto): fragmento citado, líneas/offsets, descripción, estado y adjuntos con `rel_path`/`abs_path`. |
| `get_script_design(design_id)` | Ficha completa de un diseño y sus adjuntos. |
| `add_script_design(project_id, script_rel, quote="", title="", description="", kind="visual", start_offset=None, end_offset=None)` | Crea un diseño anclado a un fragmento del guion (`kind`: `visual`, `animacion`, `imagen`, `video`, `rotulo`, `transicion`, `grafico`, `mapa`, `otro`). |
| `update_script_design(design_id, title=None, description=None, kind=None, status=None, quote=None, start_offset=None, end_offset=None)` | Actualiza el diseño o reancla su fragmento. |
| `resolve_script_design(design_id, note="")` | Marca el diseño como **implementado** tras aplicarlo en la edición. |
| `reopen_script_design(design_id)` | Lo reabre. |
| `delete_script_design(design_id, confirm=True)` | Elimina el diseño y sus adjuntos copiados (requiere confirmación). |
| `attach_script_design_media(design_id, media_path)` | Copia una imagen o video local a `Documentales/<ep>/diseno_visual/<design_id>/`, lo versiona en Git y lo adjunta al diseño. |

### Comentarios de redes y respuestas
| Herramienta | Qué hace |
|---|---|
| `list_social_comments(project_id, status=None, kind=None)` | Lista comentarios de audiencia filtrados por estado/tipo. |
| `add_social_comment(project_id, author, body, platform="YouTube", kind="pregunta", target_label="", published_at=None, status="pendiente")` | Registra un comentario manualmente. |
| `reply_social_comment(comment_id, reply_body, mark_as="respondido")` | Guarda la respuesta y cambia el estado (`respondido`, `archivado`, `pendiente`). **No publica** en la plataforma. |

### Marketing y Scorecard
| Herramienta | Qué hace |
|---|---|
| `list_campaigns()` | Lista las campañas `Marketing/CAMPANA_EPxx_...` detectadas con episodio, proyecto, si tienen scorecard y `score`/`band` en caché. |
| `get_scorecard(project_id, campaign_dir=None, rebuild=False)` | Devuelve el scorecard de la campaña (`meridiano.scorecard/1`): score 0–100 y banda, metas con estado, KPIs, alertas, snapshots, piezas, tráfico e informes. `campaign_dir` permite consultar otra campaña; `rebuild=True` regenera antes. |
| `rebuild_scorecard(project_id, campaign_dir=None)` | Regenera `scorecard.json` desde `CAMPANA.md`, baseline, checkpoints e informes (conserva ediciones manuales) y lo versiona en Git local. |
| `save_scorecard(project_id, manual=None, campaign_dir=None)` | Guarda ediciones manuales (`resumen`, `veredicto`, `accion_recomendada`, `goals {id: {target, weight, label}}`) y regenera; `manual={}` borra los overrides. |
| `export_scorecard(project_id, format="pdf", campaign_dir=None, output_path=None, overwrite=False)` | Exporta el scorecard a **PDF** o **HTML** (por defecto en `Marketing/INFORMES/scorecard_EPxx_<fecha>.<ext>`), lo versiona en Git local y registra la actividad; `output_path` relativo se resuelve bajo la raíz del canal. El PNG del panel se exporta desde la UI. |
| `list_reports(project_id, include_body=False)` | Lista evaluaciones/informes IA (sin cuerpo por defecto). |
| `get_report(report_id)` | Informe completo con su Markdown. |
| `save_report(project_id, title, kind="informe_ia", summary="", body="", report_date="", report_id=None)` | Crea o actualiza un informe. |
| `delete_report(report_id, confirm=True)` | Elimina un informe (con confirmación). |
| `list_accounts()` / `save_account(...)` / `delete_account(account_id, confirm=True)` | Gestiona las cuentas conectadas del canal. |

### Memoria, identidad y mascota
| Herramienta | Qué hace |
|---|---|
| `list_memories(category=None, query=None)` | Lista recuerdos del director. |
| `save_memory(title, body, category="Dirección", tags="", pinned=False, memory_id=None, source="OpenCode")` | Crea o actualiza un recuerdo; se exporta a `memoria_para_opencode.md`. |
| `delete_memory(memory_id, confirm=True)` | Elimina un recuerdo (con confirmación). |
| `get_identity()` / `update_identity(patch)` | Lee o actualiza campos de la identidad del canal. |
| `get_mascot()` / `update_mascot(patch)` | Lee o actualiza la ficha de Pedernal. |

### Versiones Git locales y edición manual
| Herramienta | Qué hace |
|---|---|
| `snapshot_asset(path, message="", project_id=None)` | Crea una versión (commit Git local) de cualquier archivo del canal. Avisa si >150 MB. |
| `list_versions(path=None, project_id=None, limit=30)` | Historial de versiones de un archivo o proyecto. |
| `versioned_assets(project_id=None, limit=50)` | Archivos con al menos una versión registrada. |
| `restore_version(path, commit, project_id=None)` | Restaura de forma reversible: guarda el estado actual como versión automática y registra una nueva versión de trabajo. |
| `update_asset_metadata(asset_id, overrides=None, reset=False)` | Overrides manuales de metadatos de un activo (o restablecer originales). |
| `update_project(project_id, overrides)` | Overrides manuales de proyecto (`title`, `subtitle`, `question`, `status`, `description`, `youtube_url`, `thumbnail`…). |
| `attach_pdf(asset_id, pdf_path)` | Adjunta un PDF local a una fuente: lo copia a `fuentes_pdf/` y lo versiona. |

### Recursos MCP
- `meridiano://inbox` — bandeja Markdown.
- `meridiano://memoria` — identidad + recuerdos.
- `meridiano://overview` — resumen JSON.

## 3. Ejemplos de uso desde OpenCode

```text
Usa overview e inbox del MCP meridiano-system. Atiende los comentarios abiertos de EP03:
lee el objetivo, aplica la corrección, versiona y márcalos como resueltos.
```

```text
Consulta las anotaciones abiertas de EP01 y corrige el rótulo del instante 6.0 s
con la zona marcada. Luego marca la anotación como resuelta.
```

```text
Revisa los comentarios de audiencia pendientes de EP02, redacta respuestas en tono
MERIDIANO y guárdalas con reply_social_comment. No publiques nada todavía.
```

```text
Recuerda que el cierre siempre debe terminar con «esta es una historia en desarrollo…».
Guárdalo como memoria fijada y refléjalo en memory/preferencias_contenido.md.
```

```text
Versiona el guion de EP03 antes de que lo edite y, al terminar, muéstrame el historial
y el diff de mensajes de versión.
```

```text
Consulta el scorecard de EP01 con get_scorecard, explícame las metas en riesgo y las
alertas, y propón la acción de la semana. Si añadí un checkpoint nuevo en resultados/,
regenera primero con rebuild_scorecard.
```

## 4. Flujo recomendado para agentes

1. `overview()` → `inbox()`.
2. Para cada pendiente: `get_asset` / `get_project` / `read_document`.
3. Ejecutar el cambio real en `Canal/` respetando el Tratado.
4. Versionar: `write_document` (auto y reancla los diseños del guion) o `snapshot_asset` antes/después de binarios.
5. Cerrar el estado: `resolve_comment`, `resolve_annotation`, `resolve_script_design`, `reply_social_comment`.
6. Campañas: `list_campaigns()` → `get_scorecard(project_id)`; si hay checkpoints nuevos,
   `rebuild_scorecard`; si el director dicta veredicto o ajusta una meta, `save_scorecard`.
7. `inbox()` de nuevo y respuesta breve al director (IDs + commits + pendientes).

## 5. Seguridad y límites

- Todo es **local**: no hay puertos abiertos ni conexión a Internet; el servidor habla por
  stdin/stdout con el cliente MCP.
- `write_document` solo acepta extensiones de texto y rutas dentro de la raíz del canal;
  `read_document` aplica la misma restricción.
- Las herramientas destructivas (`delete_*`) exigen `confirm=True`.
- `reply_social_comment` no publica en YouTube/TikTok; guarda la respuesta.
- `snapshot_asset`/`restore_version` modifican el repositorio `data/assets.git`, nunca el
  repositorio del código (`System/.git`).
- El servidor no ejecuta `sync_channel` si la base ya tiene proyectos; si está vacía, la
  indexa una vez al primer uso.

## 6. Pruebas y verificación

```bash
cd System
.venv/bin/python -m pytest -q                # incluye tests/test_mcp.py (stdio real)
.venv/bin/python scripts/install_opencode.py --dry-run
```

`tests/test_mcp.py` levanta un servidor MCP real por stdio contra un canal temporal y
verifica: overview, proyectos, activos, búsqueda, edición de metadatos, lectura/escritura
de documentos con auto-versionado y restauración, comentarios, bandeja, anotaciones,
diseños visuales de guion (crear, adjuntar imagen, listar, resolver, reabrir y eliminar),
scorecard de campaña (`list_campaigns`, `get_scorecard`, `rebuild_scorecard`,
`save_scorecard`, `export_scorecard`, `get_project.scorecard`), respuestas de audiencia, informes, cuentas,
memorias, identidad, Pedernal y exportación.
`tests/test_script_designs.py` cubre anclaje/reanclaje de citas, adjuntos, bandeja y el
flujo del editor de guion en modo offscreen. `tests/test_scorecard.py` y
`tests/test_ui_scorecard.py` cubren el scorecard (metas, checkpoints heterogéneos, score,
alertas, edición manual, Git, widgets y navegación).

## 7. Solución de problemas

| Síntoma | Causa / solución |
|---|---|
| OpenCode no muestra las herramientas `meridiano-system_*` | Reinicia OpenCode tras ejecutar el instalador. Verifica `mcp.servers.meridiano-system` en `opencode.json`. |
| Error «No module named mcp» | Usa el Python del venv con `pip install -r requirements-mcp.txt`; vuelve a ejecutar el instalador. |
| «Project not found» | Llama primero a `list_projects`; los IDs son `ep01`, `ep02`, … |
| `overview` tarda la primera vez | Está indexando el canal en SQLite (solo ocurre si la base está vacía). |
| Quieres probar sin tocar el canal real | `install_opencode.py --demo` o `python mcp_server.py --demo`. |
| Las herramientas no reflejan cambios hechos en la GUI | La GUI escribe en la misma base SQLite; vuelve a llamar `inbox`/`list_assets`. |