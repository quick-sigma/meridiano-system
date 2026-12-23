---
name: meridiano-assets-git
description: Versionar y restaurar assets y documentos del canal MERIDIANO con el backend Git local de System (MCP snapshot_asset/list_versions/restore_version o scripts/asset_cli.py). Usar antes y después de modificar guiones, fuentes, PDFs, clips, voces, música, estrategias o campañas, y cuando pidan historial, versión, snapshot o revertir un cambio.
---

# meridiano-assets-git — versiones locales de assets

System versiona cualquier archivo del canal con un repositorio Git **bare** aislado en
`System/data/assets.git` cuyo work-tree es la raíz de `Canal/`. No se crea `.git` dentro de
`Canal/` ni se duplica el árbol de trabajo. El índice de versiones vive en SQLite
(`asset_versions`).

## Cuándo usarla

- Vas a modificar o acabas de modificar un guion, `FUENTES.md`, un PDF adjunto, una
  estrategia/campaña, un clip, una voz, música o cualquier archivo del canal.
- El director pide «versiona», «guarda una versión», «cómo estaba antes», «revierte»,
  «restaura».
- Necesitas auditar qué archivos tienen versiones.

## Herramientas MCP (`meridiano-system`)

| Acción | Herramienta |
|---|---|
| Crear versión de un archivo | `snapshot_asset(path, message="")` |
| Ver historial | `list_versions(path=…, project_id=…)` |
| Ver archivos versionados | `versioned_assets(project_id=…)` |
| Restaurar una versión | `restore_version(path, commit)` |
| Editar un documento de texto con auto-versionado | `write_document(path, content, message)` |

`path` es **relativo a la raíz del canal**, por ejemplo:
`Documentales/03_La_vida_como_sistema/GUION_LITERARIO_ES.md`,
`Musica/descubrimiento/descubrimiento_echoes_zeroproject.mp3.info.txt`,
`Brand/TRATADO_DEL_CANAL.md`.

## Flujo recomendado

### Editar un documento de texto (guion, tratado, preferencias, estrategia, FUENTES)
1. Léelo con `read_document(path)` (o por partes si es largo).
2. Si lo vas a modificar tú mismo con las herramientas normales de edición:
   ```text
   snapshot_asset(path, message="Antes de <motivo>")
   ... editar el archivo ...
   snapshot_asset(path, message="<qué cambió>")
   ```
   `write_document(path, content, message)` hace el snapshot del contenido anterior de forma
   automática, escribe el archivo y deja el estado listo para versionar.
3. Verifica el resultado con `read_document` o `list_versions`.

### Editar binarios (clips, voz, música, PDFs adjuntos)
- Los binarios no se editan con `write_document`.
- Antes de reemplazar/regenerar un archivo, crea una versión:
  `snapshot_asset("Videos/…/clip.mp4", message="Antes de regenerar")`.
- Al terminar, crea otra con el mensaje del cambio. Si el archivo no cambió, la herramienta
  responde `unchanged: true` y no duplica el commit.

### Restaurar
1. `list_versions(path)` → elige el `commit_hash` (o `short`) de la versión deseada.
2. `restore_version(path, commit)`.
   - Antes de sobrescribir, System guarda automáticamente el estado actual como versión
     «Auto: estado previo a restaurar» (si difiere de HEAD).
   - Escribe el contenido histórico y registra una nueva versión de trabajo.
   - **Es reversible**: puedes volver a la versión anterior restaurando su commit.
3. Comprueba el contenido restaurado (`read_document` o `get_asset` si son metadatos).

## Respaldo por CLI (si MCP no está disponible)

```bash
cd /media/pyramidbuilder/AlmacenamientoPrincipal/Canal/System
PY=/home/pyramidbuilder/.venvs/system/bin/python
$PY scripts/asset_cli.py snapshot <ruta-relativa> -m "mensaje"
$PY scripts/asset_cli.py versions <ruta-relativa>
$PY scripts/asset_cli.py restore  <ruta-relativa> <commit>
$PY scripts/asset_cli.py versions --json
```

## Reglas y límites

- **Archivos grandes (>150 MB):** Git guarda una copia completa por versión. Versiona
  videos de forma deliberada; para el día a día versiona guiones, fuentes, PDFs,
  documentos de marketing y sidecars. La herramienta devuelve un aviso si el archivo
  supera el umbral.
- **No** manipules `System/data/assets.git` a mano ni borres `System/data/`; usa siempre
  las herramientas/CLI. `data/` está ignorado por el repositorio del código.
- No hagas `git reset`/`gc --prune` en `assets.git`: el historial es la garantía de
  restauración.
- Un `restore_version` no cambia los archivos relacionados (p. ej. restaurar un guion no
  regenera la voz): si el cambio afecta a otro asset, versiónalo también.
- Si el destino está fuera de la raíz del canal, la herramienta lo rechaza.
- Al cerrar, informa ruta, commit corto (10 caracteres) y mensaje de cada versión creada.