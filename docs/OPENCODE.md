# Integración con OpenCode

System no reemplaza a OpenCode: le entrega **contexto legible** y recibe de vuelta
**cambios ejecutados**. Esta es la especificación completa del contrato.

## 0. Capa MCP (vía recomendada)

El servidor MCP local `meridiano-system` envuelve este contrato en herramientas tipadas:

- **Contexto:** `overview`, `list_projects`, `get_project`, `list_assets`, `get_asset`, `search`.
- **Bandeja y documentos:** `inbox` (JSON/Markdown), `read_document`, `write_document`
  (auto-versiona), `export_state`.
- **Diseños visuales de guion:** `list_script_designs`, `get_script_design`,
  `add_script_design`, `update_script_design`, `resolve_script_design`,
  `reopen_script_design`, `delete_script_design`, `attach_script_design_media`.
- **Cierre de pendientes:** `resolve_comment`, `reopen_comment`, `resolve_annotation`,
  `reopen_annotation`, `reply_social_comment`, `save_report`, `save_memory`.
- **Edición y Git:** `update_asset_metadata`, `update_project`, `snapshot_asset`,
  `list_versions`, `versioned_assets`, `restore_version`, `attach_pdf`.

Instalación: `python scripts/install_opencode.py` (copia las skills y registra el servidor
en `~/.config/opencode/opencode.json`; reiniciar OpenCode). Referencia completa:
[`MCP.md`](MCP.md). Los archivos de la bandeja descritos abajo siguen siendo la fuente
legible y el respaldo cuando el MCP no está cargado.

## 1. Archivos de la bandeja

Todos viven en `System/data/exports/` (canal real) o `System/data_demo/exports/` (demo):

| Archivo | Cuándo se genera | Contenido |
|---|---|---|
| `opencode_inbox.md` | En cada escritura y al abrir la bandeja | Comentarios abiertos por sección, anotaciones abiertas con tiempo/zona, **diseños visuales de guion abiertos** (fragmento citado, líneas/offsets, descripción y adjuntos), comentarios de redes pendientes, memorias activas y overrides de metadatos |
| `opencode_inbox.json` | Igual | Misma información en JSON (campos completos: ids, fechas, estados, región) |
| `memoria_para_opencode.md` | Igual | Identidad del canal + recuerdos del director en Markdown |
| `estado_sistema.json` | Bajo demanda (`export` o botón) | Volcado completo de tablas y `kv` |

La bandeja se regenera aunque no haya cambios; los IDs permiten escribir de vuelta.

## 2. Formato de `opencode_inbox.md`

```markdown
## 1. Comentarios abiertos (N)
### Contenido
- [ ] **correccion** · EP01 · Clip · Título — Texto del comentario
  `cm_ab12cd34ef56` · Director · 2026-12-23 14:05 · estado: abierto
### Marketing
...
## 2. Anotaciones de previsualización abiertas (N)
### EP01 · Título
- [ ] **00:06.0** · correccion · zona x=0.58, y=0.66, w=0.34, h=0.20 — Texto
  `an_…` · estado: abierto
## 3. Diseños visuales del guion abiertos (N)
### EP01 · Título · `Documentales/01_…/GUION_LITERARIO_ES.md`
- [ ] **Título del diseño** · tipo: imagen · estado: abierto
  - Fragmento (líneas 24–31, offsets 812–1042): «texto citado del guion…»
  - Descripción visual: plano, animación, rótulo, referencias…
  - Adjuntos: `Documentales/01_…/diseno_visual/sd_…/ref.png` (imagen, 1,2 MB) · `…/clip.mp4` (video, 8,4 MB)
  - `sd_…` · Director · 2026-12-24 12:00 · ancla: ok
## 4. Comentarios de redes pendientes de respuesta (N)
- [ ] **YouTube** · EP01 · pregunta · **Autor**: texto
  `sc_…` · respuesta pendiente
## 5. Memorias activas (N)
- 📌 **Título** (Categoría) — cuerpo
## 6. Metadatos editados manualmente (N)
- **ep01** · Título (`ep01:clip:…`): title, notes
```

## 3. Esquema SQLite para escritura

Ruta: `data/system.sqlite3`. Todas las tablas usan `id TEXT` (prefijo por tipo:
`cm_` comentario, `an_` anotación, `sd_` diseño visual de guion, `ad_` adjunto de diseño,
`sc_` comentario social, `rp_` informe, `mem_` memoria, `ac_` cuenta, `ln_` enlace de
publicación) y timestamps ISO 8601 con zona local.

| Tabla | Columnas relevantes | Escritura típica desde OpenCode |
|---|---|---|
| `comments` | `id, project_id, section, target_type, target_id, target_label, kind, author, body, status ('abierto'/'resuelto'), created_at, updated_at` | Marcar `status='resuelto'` y actualizar `updated_at` tras aplicar el cambio |
| `annotations` | `id, project_id, t, end_t, kind, body, region_json, status ('abierto'/'resuelto'), created_at, updated_at` | Marcar resuelta; `region_json` es `{"x":0-1,"y":0-1,"w":0-1,"h":0-1}` o `NULL` |
| `script_designs` | `id, project_id, script_rel, quote, start_offset, end_offset, line_start, line_end, title, kind, description, attachments_json, status ('abierto'/'implementado'/'descartado'), anchor_ok, author, created_at, updated_at` | Leer los abiertos con `list_script_designs(project_id)` o `inbox()['disenos_guion']`; tras implementar en el video, `resolve_script_design(id, note)`. `attachments_json` es una lista de `{id, name, rel_path, kind: imagen\|video, mime, size, added_at}` relativa a la raíz del canal. Los offsets se reanclan solos al guardar el guion |
| `social_comments` | `id, project_id, platform, author, body, kind, target_label, published_at, status ('pendiente'/'respondido'/'archivado'), reply_body, replied_at, …` | Guardar `reply_body`, `status='respondido'`, `replied_at`; o `archivado` |
| `reports` | `id, project_id, title, kind ('evaluacion'/'informe_ia'/'analisis'/'acta'/'otro'), report_date, summary, body, …` | Insertar informes generados por IA para que aparezcan en Marketing → Informes |
| `memories` | `id, title, category, body, tags, pinned (0/1), source, …` | Añadir recuerdos pedidos por el director (idealmente con `source='OpenCode'`) |
| `asset_versions` | índice de versiones Git; se escribe desde `SystemService`, no a mano | Usar el CLI en su lugar |
| `activity` | bitácora de acciones | Solo lectura |

La interfaz lee SQLite en cada refresco/acción; si OpenCode modifica la base mientras la
app está abierta, basta con cambiar de sección/pestaña o volver a entrar para verlo.
Después de escribir, ejecuta `python scripts/asset_cli.py inbox` para refrescar la bandeja.

### Ejemplo con `sqlite3`

```bash
DB=System/data/system.sqlite3
# resolver un comentario
sqlite3 "$DB" "UPDATE comments SET status='resuelto', updated_at=datetime('now','localtime') WHERE id='cm_ab12cd34ef56';"
# registrar respuesta a un comentario de YouTube
sqlite3 "$DB" "UPDATE social_comments SET reply_body='¡Gracias!', status='respondido', replied_at=datetime('now','localtime') WHERE id='sc_…';"
# añadir una memoria
sqlite3 "$DB" "INSERT INTO memories(id,title,category,body,tags,pinned,source,created_at,updated_at) VALUES('mem_manual01','Título','Guion','Cuerpo','tag',0,'OpenCode',datetime('now','localtime'),datetime('now','localtime'));"
python System/scripts/asset_cli.py inbox
```

## 4. Mapeo de comentarios → acciones

| `section` | `target_type` / `target_id` | Acción esperada |
|---|---|---|
| `content` | `asset` / `ep01:clip:<rel_path>` | Editar/reemplazar el clip, su sidecar, crédito o metadatos; si es un cambio de metadato, también puede hacerse desde System |
| `content` | `asset` / `ep01:voice:<rel_path>` | Regenerar voz (Qwen3-TTS) o corregir texto/sidecar |
| `content` | `asset` / `ep01:music:<rel_path>` | Corregir atribución, licencia, uso o cue |
| `content` | `asset` / `ep01:paper:<código>:<seq>` | Verificar/actualizar fuente, anotación o PDF |
| `content` | `script` / `<rel_path del GUION_*.md>` | Editar guion; versionar antes/después con el CLI |
| `marketing` | `section` / `marketing:*`, `doc` / `<rel_path>`, `report` / `<id>` | Ajustar estrategia, campaña, cuentas, publicaciones o informes |
| `preview` (anotaciones) | `project_id` + `t` + `region_json` | Corregir el video/edición en ese instante; si hay zona, atender el área señalada |
| `script_designs` (diseños visuales) | `script_rel` + `quote`/`start_offset`/`end_offset` + `line_start`/`line_end` | Implementar en la edición el diseño descrito **para ese trozo exacto del guion**; las imágenes/video de referencia están en `attachments` (ruta relativa al canal y `abs_path`); al terminar, `resolve_script_design(id, note)` |

Las anotaciones con `region_json` usan coordenadas normalizadas respecto al cuadro del
video: `x` e `y` desde la esquina superior izquierda, `w` y `h` como fracciones del ancho
y alto. En píxeles: `px = x * ancho`, `py = y * alto`.

## 5. Versionado desde OpenCode

```bash
cd System
PY=/ruta/al/venv/python
# antes de modificar un documento importante
$PY scripts/asset_cli.py snapshot Documentales/01_.../GUION_LITERARIO_ES.md -m "Antes de correcciones de OpenCode"
# tras modificarlo
$PY scripts/asset_cli.py snapshot Documentales/01_.../GUION_LITERARIO_ES.md -m "Correcciones aplicadas: <resumen>"
# consultar y revertir si algo sale mal
$PY scripts/asset_cli.py versions Documentales/01_.../GUION_LITERARIO_ES.md
$PY scripts/asset_cli.py restore  Documentales/01_.../GUION_LITERARIO_ES.md <commit>
```

`restore` es reversible: guarda el estado actual como versión automática antes de
restaurar. El repositorio Git de assets es `System/data/assets.git`; no confundir con el
repositorio del código en `System/.git`.

## 6. Reglas de convivencia

- System no publica en redes ni envía correos; solo prepara contenido y estados.
- No editar `assets.git` a mano ni borrar `system.sqlite3` con la app abierta.
- Al responder al director, distinguir lo hecho (con IDs y commits) de lo pendiente.
- Mantener siempre la autoría del diseño: ver `docs/PROMPTS.md`.