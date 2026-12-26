# MERIDIANO System — contrato con OpenCode

Este archivo es para agentes OpenCode que trabajen en el canal MERIDIANO.
System es la interfaz de visualización, edición y comunicación; **OpenCode sigue siendo
quien ejecuta los cambios en el canal**.

## Capa MCP (recomendada)

El servidor MCP local **`meridiano-system`** expone System como herramientas (`overview`,
`inbox`, `list_assets`, `get_asset`, `list_script_designs`, `get_script_design`,
`resolve_script_design`, `resolve_comment`, `resolve_annotation`, `reply_social_comment`,
`save_memory`, `snapshot_asset`, `restore_version`, etc.) y las
skills `meridiano-system`, `meridiano-assets-git` y `meridiano-memoria` enseñan el flujo.
Instalación: `python scripts/install_opencode.py` (reiniciar OpenCode después).

Empieza con `overview()` y `inbox()`; si el MCP no está disponible, usa los archivos y la
CLI de abajo. Referencia completa: `docs/MCP.md`.

## Qué leer primero

1. `System/data/exports/opencode_inbox.md` (o `data_demo/` en modo demo): comentarios
   abiertos, anotaciones de previsualización con tiempo/zona, **diseños visuales del guion**
   (fragmento citado, líneas/offsets, descripción y adjuntos de imagen/video), comentarios
   de redes pendientes, memorias activas y metadatos editados manualmente.
2. `System/data/exports/memoria_para_opencode.md`: identidad del canal + recuerdos.
3. `System/data/exports/opencode_inbox.json`: la misma bandeja en JSON para procesarla.
4. `System/data/system.sqlite3`: estado estructurado (ver tablas en `docs/ARQUITECTURA.md`).
5. `System/docs/PROMPTS.md` y `System/docs/DISENO.md`: diseño original de Jaime.
6. `memory/preferencias_contenido.md` y `Brand/TRATADO_DEL_CANAL.md` (sección «Estructura de un episodio»): **arquitectura narrativa vigente** (Introducción ligera → Explicación por bits de concepto en 4 capas: versión original, explicación simple, ejemplo en primera persona y consecuencias → Out con síntesis y glosario). Consúltala **antes de escribir o revisar un guion**; el detalle operativo está en la skill `create-video` → `references/ARQUITECTURA_NARRATIVA.md`.

> En este repositorio público no existe `System/data/` (está ignorado por Git). Si trabajas
> dentro de `Canal/System`, la ruta real es `Canal/System/data/`; si trabajas con el clon
> público, usa `--demo` y `Canal/System/data_demo/`.

## Flujo recomendado

1. **Leer la bandeja** con la herramienta MCP `inbox()` (o `opencode_inbox.md` / SQLite).
2. **Ejecutar** los cambios pedidos en los archivos reales del canal (guiones, clips,
   fuentes, marketing, etc.) respetando el Tratado del Canal. Los diseños visuales del
   guion se leen con `list_script_designs(project_id)` o `inbox()['disenos_guion']`: cada
   uno trae la cita y su posición en el guion, la descripción visual y los adjuntos
   (imagen/video) en `attachments` con `rel_path` y `abs_path`; impleméntalos en la
   edición y ciérralos con `resolve_script_design(id, note)`.
3. **Versionar** los assets modificados con `snapshot_asset()` / `write_document()` del MCP
   o, como respaldo, con Git local:
   ```bash
   python scripts/asset_cli.py snapshot <ruta-relativa> -m "Motivo del cambio"
   ```
   Si el cambio se hizo desde la interfaz, el auto-versionado ya se encargó.
4. **Actualizar el estado** con las herramientas MCP (`resolve_comment`,
   `resolve_annotation`, `resolve_script_design`, `reply_social_comment`, `save_memory`) o,
   si no están disponibles, en SQLite:
   - comentario resuelto → `comments.status = 'resuelto'`;
   - anotación resuelta → `annotations.status = 'resuelto'`;
   - diseño visual implementado → `script_designs.status = 'implementado'`;
   - comentario de red respondido → `social_comments.status = 'respondido'`,
     `reply_body = '…'`, `replied_at = <ISO>`;
   - nueva memoria → insertar en `memories` (o pedir al director que la añada en Memoria).
5. **Regenerar la bandeja**: las herramientas MCP escriben por `SystemService`, que ya
   regenera la bandeja en cada cambio; por CLI: `python scripts/asset_cli.py inbox`.
6. **Responder al director** de forma breve: qué se hizo, qué falta y siguiente acción.

## Comandos útiles

```bash
cd System
PY=python   # o .venv/bin/python
$PY scripts/asset_cli.py versions <ruta> [--json]
$PY scripts/asset_cli.py snapshot <ruta> -m "mensaje"
$PY scripts/asset_cli.py restore <ruta> <commit>
$PY scripts/asset_cli.py inbox --print
$PY scripts/asset_cli.py export
$PY scripts/asset_cli.py sync --json
$PY scripts/asset_cli.py designs --project ep01 --json
```

## Reglas

- **No** publiques en YouTube/TikTok desde System: las respuestas y publicaciones se
  preparan en la interfaz; la publicación real la hace OpenCode o el director.
- **No** inventes datos: las fuentes y anotaciones provienen de `FUENTES.md` y los sidecars.
- **Todo cambio de archivo** debe poder rastrearse: usa el CLI de versiones antes de
  sobrescribir documentos importantes.
- Respeta la autoría del diseño: Jaime es el director y diseñador del programa; los
  prompts originales están en `docs/PROMPTS.md`.
- **No** subas a Git datos locales (`data/`, `data_demo/`, secretos ni assets privados del
  canal real).

Detalle completo del contrato, tablas y ejemplos en `docs/OPENCODE.md`; herramientas MCP y skills en `docs/MCP.md`.