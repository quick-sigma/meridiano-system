---
name: meridiano-system
description: Operar MERIDIANO System desde OpenCode con la capa MCP (servidor meridiano-system): revisar la bandeja, atender comentarios, anotaciones de previsualización y diseños visuales del guion (con imágenes/video adjuntos), responder comentarios de audiencia, guardar informes, consultar o regenerar el scorecard de campañas de marketing y mantener el estado en SQLite. Usar cuando el director pida revisar System, la bandeja de OpenCode, comentarios, correcciones, anotaciones, diseños visuales del guion, respuestas, scorecard de marketing o el estado del canal.
---

# meridiano-system — operar el estudio desde OpenCode

MERIDIANO System es la interfaz de escritorio del canal (`Canal/System`, PyQt6 + SQLite +
Git local). OpenCode sigue siendo quien ejecuta los cambios: System los visualiza, los
comenta y los guarda en disco.

## Cuándo usarla

- «Revisa System», «mira la bandeja», «atiende los comentarios/anotaciones pendientes».
- Hay que corregir un clip, voz, música, fuente, guion, documento de marketing o informe.
- Hay que implementar **diseños visuales del guion** (fragmento citado + descripción + imágenes/video adjuntos).
- Hay que consultar, regenerar o editar el **Scorecard de marketing** de una campaña (score, metas, alertas, KPIs).
- Hay que responder comentarios de YouTube/TikTok (solo se guardan; no se publican solos).
- Hay que consultar el estado de proyectos, assets, versiones o memoria.

Skills relacionadas: `meridiano-assets-git` (versiones/restauración) y
`meridiano-memoria` (recuerdos, identidad, Pedernal, tratado).

## Transporte: MCP primero, CLI como respaldo

Servidor MCP local: **`meridiano-system`** (`Canal/System/mcp_server.py`, stdio).
En OpenCode sus herramientas aparecen con el prefijo del servidor
(`meridiano-system_overview`, `meridiano-system_inbox`, …; en Code Mode:
`tools["meridiano-system"].overview(...)`). Si el servidor no está cargado, usa la CLI:

```bash
cd /media/pyramidbuilder/AlmacenamientoPrincipal/Canal/System
PY=/home/pyramidbuilder/.venvs/system/bin/python
$PY scripts/asset_cli.py inbox --print
$PY scripts/asset_cli.py versions [ruta]
```

Instalación/verificación de MCP y skills: `System/scripts/install_opencode.py`
(y `docs/MCP.md`). Tras instalar, reiniciar OpenCode para que cargue el servidor.

## Flujo de trabajo estándar

1. **Contexto:** llama a `overview`. Si ya conoces el proyecto, `get_project(project_id)`.
2. **Bandeja:** `inbox()` devuelve JSON compacto con comentarios abiertos, anotaciones
   abiertas, diseños visuales del guion abiertos (`disenos_guion`), comentarios de redes
   pendientes y contadores. Usa `inbox(format="markdown")` solo si necesitas el texto completo.
3. **Triage:** agrupa por proyecto y tipo. Para cada elemento:
   - localiza el objetivo (activo, guion, documento, instante de video);
   - ejecuta el cambio real en los archivos del canal respetando el Tratado del Canal;
   - versiona (ver skill `meridiano-assets-git`) o usa `write_document`;
   - marca el estado con `resolve_comment` / `resolve_annotation` / `resolve_script_design` / `reply_social_comment`.
4. **Cierre:** vuelve a ejecutar `inbox()` y responde al director con una tabla breve:
   ID, qué se hizo, archivo/commit y qué queda pendiente o requiere su decisión.

## Mapa de herramientas MCP (`meridiano-system`)

| Necesidad | Herramientas |
|---|---|
| Contexto y proyectos | `overview`, `list_projects`, `get_project`, `search` |
| Activos | `list_assets(project_id, kind=clip\|voice\|music\|paper, query=…)`, `get_asset(asset_id)` |
| Documentos | `read_document(path, offset, max_chars)`, `write_document(path, content, message)` |
| Bandeja | `inbox(format="json"\|"markdown", include_resolved=False)`, `export_state` |
| Comentarios | `add_comment`, `resolve_comment(id, note)`, `reopen_comment`, `delete_comment(id, confirm=True)` |
| Anotaciones | `list_annotations`, `add_annotation`, `resolve_annotation`, `reopen_annotation`, `delete_annotation` |
| Diseños visuales de guion | `list_script_designs`, `get_script_design`, `add_script_design`, `update_script_design`, `resolve_script_design`, `reopen_script_design`, `delete_script_design`, `attach_script_design_media` |
| Redes | `list_social_comments`, `add_social_comment`, `reply_social_comment(id, reply_body, mark_as)` |
| Marketing | `list_reports`, `get_report`, `save_report`, `delete_report`, `list_accounts`, `save_account`, `delete_account` |
| Scorecard de campaña | `list_campaigns`, `get_scorecard(project_id, campaign_dir=None, rebuild=False)`, `rebuild_scorecard`, `save_scorecard(project_id, manual)`, `export_scorecard(project_id, format="pdf"\|"html")` |
| Memoria | `list_memories`, `save_memory`, `delete_memory`, `get_identity`, `update_identity`, `get_mascot`, `update_mascot` |
| Versiones Git | `snapshot_asset`, `list_versions`, `versioned_assets`, `restore_version` |
| Edición manual | `update_asset_metadata`, `update_project`, `attach_pdf` |

Recursos MCP: `meridiano://inbox`, `meridiano://memoria`, `meridiano://overview`.

## Cómo interpretar cada tipo de pendiente

### Comentarios (`comments`)
- `section`: `content`, `marketing` o `preview`; `target_type`/`target_id` indican el objeto.
- En `content` con `target_type="asset"` el `target_id` es un ID de activo (`ep01:clip:…`,
  `ep01:voice:…`, `ep01:music:…`, `ep01:paper:…`): investígalo con `get_asset`.
- Con `target_type="script"` el `target_id` es la ruta relativa del guion: léela con
  `read_document` y edítala con `write_document` (auto-versiona).
- Con `target_type="doc"` es un documento de Marketing; `report` es un informe.
- `kind`: `correccion`, `idea`, `aprobacion`, `pregunta`, `nota`.

### Diseños visuales del guion (`script_designs`)
- `inbox()` los devuelve en `disenos_guion` (y en `opencode_inbox.md` → «Diseños visuales del guion abiertos»).
- Cada diseño trae `script_rel`, `quote` (fragmento exacto), `start_offset`/`end_offset`, `line_start`/`line_end`, `title`, `kind`, `description`, `status` y `attachments` (lista con `rel_path` relativo al canal, `abs_path`, `kind`: `imagen`/`video`, `size`, `exists`).
- Para implementarlo: lee el fragmento con `read_document(script_rel)`, revisa la descripción y las imágenes/video adjuntos, ejecuta el cambio real en el guion/beats/animaciones/montaje **asociado a ese trozo**, versiona y luego `resolve_script_design(id, note="…")`. Si el fragmento ya no existe, `anchor_ok` será `false`: consulta con el director antes de reubicarlo.
- Para añadir o completar diseños desde OpenCode: `add_script_design`, `update_script_design`, `attach_script_design_media`.

### Anotaciones de previsualización (`annotations`)
- `t` es el segundo del video; `region` (si existe) es `{x, y, w, h}` normalizado 0..1
  respecto al cuadro (px = x·ancho, py = y·alto).
- Tipos: `correccion`, `visual`, `audio`, `ritmo`, `idea`, `elogio`, `otro`.
- Si la anotación pide un cambio en el video (rótulo, crédito, subtítulo, corte), ejecuta
  la corrección en los archivos/scripts del episodio o prepárala para el pipeline; si es
  solo una Decision del director, documéntala. Al terminar, `resolve_annotation`.

### Comentarios de audiencia (`social_comments`)
- `reply_social_comment(comment_id, reply_body, mark_as="respondido")` guarda la respuesta.
- **No publica** en YouTube/TikTok. Si el director pide publicar, usa las skills de
  publicación con BrowserOS neo; si no, deja la respuesta lista para copiar.
- Tono: sereno, agradecido, preciso; no discutir; no prometer nada no verificado.

### Scorecard de marketing (`scorecards`)

- `list_campaigns()` descubre las carpetas `Marketing/CAMPANA_EPxx_...`; `get_scorecard(project_id)` devuelve el score (0–100 y banda), metas con estado (`cumplida`, `en_ritmo`, `en_riesgo`, `no_cumplida`, `sin_datos`), KPIs, alertas, piezas, tráfico, snapshots e informes.
- Si cambian los archivos de la campaña (`CAMPANA.md`, `baseline_*.json`, `resultados/*.json`), llama `rebuild_scorecard(project_id)`: regenera `scorecard.json`, lo versiona en Git local y **conserva** las ediciones manuales.
- Si el director dicta resumen/veredicto/acción o corrige una meta o peso, usa `save_scorecard(project_id, manual)`; `manual={}` borra los overrides y vuelve a los valores automáticos.
- Para entregar el scorecard como informe, usa `export_scorecard(project_id, format="pdf"\|"html")`: queda en `Marketing/INFORMES/` y versionado en Git local; el PNG del panel se exporta con el botón **Exportar** de la UI.
- Los informes Markdown (`reports`, `INFORMES/*.md`) no se tocan: el scorecard los resume y enlaza. Si un dato falta, queda «sin dato»; no lo rellenes con estimaciones.
- Detalle completo: `docs/MARKETING_SCORECARD.md`.

## Reglas de oro

- **Nunca** edites `System/data/system.sqlite3` a mano si la herramienta MCP/CLI existe:
  las tools regeneran la bandeja y registran actividad.
- **Nunca** borres comentarios/anotaciones sin pedido explícito; las tools exigen
  `confirm=True` y aun así deben usarse solo con autorización.
- **No** inventes acciones: si un comentario pide un dato, verifica en `FUENTES.md`.
- **No** inventes cifras en el scorecard: si un dato no está en los archivos de la campaña, queda «sin dato» o «—».
- Respeta la autoría del diseño (Jaime) y el Tratado del Canal.
- No toques `/tmp/opencode` de otros agentes ni procesos pesados ajenos.
- Cierra siempre informando qué IDs quedaron resueltos y qué commits se crearon.

## Arranque de la interfaz (si hace falta)

```bash
cd /media/pyramidbuilder/AlmacenamientoPrincipal/Canal/System && ./run.sh
```