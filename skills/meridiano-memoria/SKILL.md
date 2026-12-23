---
name: meridiano-memoria
description: Consultar y actualizar la memoria de MERIDIANO System (recuerdos del director, identidad del canal, descripción, mascota Pedernal, tratado y preferencias de contenido) usando MCP o los documentos versionados. Usar cuando el director diga «recuerda que…», pregunte qué prefiere o cómo es la marca, o pida cambiar identidad, lema, tratado o preferencias.
---

# meridiano-memoria — recuerdos, identidad y tratado

La memoria del canal vive en dos capas que deben mantenerse coherentes:

1. **System (SQLite + exportaciones):** recuerdos del director, identidad editable y
   ficha de Pedernal. Se consulta al instante con MCP.
2. **Documentos del canal (Markdown versionado en Git local):**
   - `Brand/TRATADO_DEL_CANAL.md` — constitución editorial y de marca.
   - `Brand/IDENTIDAD_MASCOTA.md` — Pedernal.
   - `memory/preferencias_contenido.md` — preferencias del director.
   - `Marketing/ESTRATEGIA_MARKETING_COSTO_0.md`, etc. — estrategia.

## Cuándo usarla

- «Recuerda que…», «quedamos en que…», «apunta esto para siempre».
- «¿Qué preferencias tenía para el tono / la voz / la música / el cierre?».
- «¿Cómo es Pedernal?», «¿cuál es el lema/descripción del canal?».
- Cambios de identidad, lema, descripción, paleta, voz, mascota o reglas editoriales.
- Antes de guionizar o producir: consulta preferencias y tratado.

## Herramientas MCP (`meridiano-system`)

| Necesidad | Herramienta |
|---|---|
| Leer recuerdos | `list_memories(category=…, query=…)` |
| Buscar en todo | `search(query, kinds=["memory", …])` |
| Crear/actualizar recuerdo | `save_memory(title, body, category, tags, pinned, memory_id=…)` |
| Borrar recuerdo | `delete_memory(memory_id, confirm=True)` (solo si el director lo pide) |
| Identidad | `get_identity()`, `update_identity(patch)` |
| Mascota | `get_mascot()`, `update_mascot(patch)` |
| Documentos | `read_document(path, offset, max_chars)`, `write_document(path, content, message)` |
| Exportación | `inbox(format="markdown")`, `export_state()` |

Recursos MCP: `meridiano://memoria`, `meridiano://inbox`, `meridiano://overview`.
Archivos exportados: `System/data/exports/memoria_para_opencode.md`,
`System/data/exports/opencode_inbox.md`.

## Flujos

### A. «Recuerda que…» / guardar una preferencia
1. Busca antes para no duplicar: `list_memories(query="<palabras clave>")`.
2. Formula un recuerdo **atómico y accionable**:
   - `title`: frase corta y buscable (p. ej. «Cierre con pregunta abierta»).
   - `body`: la regla completa con matiz, sin ambigüedad.
   - `category`: Marca, Producción, Guion, Voz, Edición, Marketing, Operación, Dirección.
   - `tags`: coma-separados.
   - `pinned=True` solo para reglas nucleares.
3. `save_memory(...)` (si actualizas, pasa `memory_id`).
4. Si la regla es **editorial y permanente**, reflájala también en
   `memory/preferencias_contenido.md` (y en `Brand/TRATADO_DEL_CANAL.md` si cambia la
   constitución) con `write_document` para que quede versionada en Git.
5. Confirma al director con el título del recuerdo y la ruta del documento actualizado.

### B. Consultar preferencias antes de producir
1. `list_memories()` y `search(query=…)`.
2. Lee `memory/preferencias_contenido.md` y las secciones relevantes del tratado con
   `read_document` (por partes si hace falta).
3. Si hay conflicto entre un recuerdo nuevo y un documento antiguo, **prevalece el
   recuerdo más reciente del director**, pero actualiza el documento para que no quede
   desactualizado; avísalo en la respuesta.

### C. Cambiar identidad o Pedernal
- Usa `update_identity({"tagline": "...", ...})` o `update_mascot({"personality": "..."})`
  **solo con los campos que cambian**; no reemplaces toda la ficha a ciegas.
- Los cambios quedan en SQLite y se exportan a `memoria_para_opencode.md`.
- Si el cambio afecta al tratado o a las reglas de consistencia de Pedernal, actualiza
  también el Markdown correspondiente con `write_document`.

### D. Editar el tratado o las preferencias
- `read_document` → `write_document` (auto-versiona en Git) → `list_versions` para
  confirmar el commit.
- No reescribas secciones buenas sin necesidad: edita quirúrgicamente y conserva la voz
  del director.

## Qué NO guardar como recuerdo

- Secretos, contraseñas, tokens, RUT, teléfonos, direcciones ni datos personales sensibles.
- Estados efímeros («hoy toca renderizar»), logs o volcados.
- Suposiciones no verificadas: si no estás seguro, pregunta o márcalo como propuesta.
- Duplicados: si ya existe, actualiza el recuerdo existente.

## Respaldo sin MCP

```bash
cd /media/pyramidbuilder/AlmacenamientoPrincipal/Canal/System
PY=/home/pyramidbuilder/.venvs/system/bin/python
cat data/exports/memoria_para_opencode.md
$PY scripts/asset_cli.py snapshot Brand/TRATADO_DEL_CANAL.md -m "Cambio en el tratado"
```