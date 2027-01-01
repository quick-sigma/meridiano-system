# Plan de implementación — `scriptviz` v1.0 en la pestaña Guión de MERIDIANO System

**Estado:** aprobado por el director (1-ene-2027); Fases 1–6 completadas (documentación en `docs/SCRIPTVIZ.md`; calibración ECO_TTS documentada en su sección 8; pruebas de regresión en `scriptviz/tests/test_calibration.py`).

**Fase 3 (1-ene-2027):** `scriptviz/renderer.py` (`render_json`, `render_markdown`, `render_dashboard`, `write_artifacts` atómico), `scriptviz/cli.py` (`python -m scriptviz.cli audit --input ... --sources ... --lexicon ... --config ... --out ... --fail-on NONE|WARN|CRIT`, autodetección de fuentes/lexicón hermanos, códigos 0/1/2), plantilla `templates/dashboard.html.j2` autocontenida (6 vistas, filtros y paginado de 25, agrupación por regla/beat, accesos «Solo CRIT» y «Top UNMATCHED»). `audit_report.json` incluye `fingerprint` (mismo hash que usará la caché) y `beats` para timeline/esqueleto.
**Termómetro real EP05:** 634 hallazgos, de los cuales ECO_TTS = 554 (87,4 %) y CLAIM_SIN_FUENTE = 3 (0,5 %). EP07: ECO_TTS 235/291 (80,8 %). Pendiente de calibración en Fase 6 (ventana/stopwords/peso de eco).

## Decisiones confirmadas (1-ene-2027)
1. **Artefactos:** caché efímera en `System/data/auditorias/` cuya clave incluye hash de guion + `FUENTES.md` + `INVESTIGACION.md` + `tts_lexicon.json` + config + versión; guardado explícito versionado en `Documentales/<ep>/auditoria/` con el botón «Exportar / Guardar informe».
2. **Entrada por defecto:** `beats_es.json` si existe (respetando `tipo`, `words`, `wpm_estimate` y tiempos) y `GUION_LITERARIO_ES.md` como respaldo; si ambos difieren en conteo, se registra `CROSS_INPUT_WORD_COUNT` / `CROSS_INPUT_BEATS` (WARN) — implementado en `scriptviz.parser.cross_check`.
3. **Ubicación UI:** tercera subpestaña lateral en `GuionEditor` (Diseños · Auditoría · Comentarios), sin tocar la barra superior.
4. **Ejecución:** automática al abrir la subpestaña si no hay caché válida, manual/explícita al guardar (no en cada autosave) y botón "Reauditar".
5. **MCP `audit_script`:** segunda iteración, después de Fases 1–3 probadas con EP01–EP07 y `rules.yaml` calibrado.

### Ajustes adicionales aceptados
- **Caché:** la clave incluye el hash de las fuentes y del lexicón, no solo guion y reglas.
- **GANCHO_APLAZAMIENTO:** regla editorial propia con severidad y penalización propias (`editorial.hook_severity`, `hook_penalty_per_hit`, `hook_penalty_cap`), separada de `CONCEPTO_HUERFANO`; allowlist por episodio (`editorial.hook_allowlist`) para referencias legítimas.
- **Salto desde un hallazgo (Fase 5):** el `char_span` es relativo a `beat.text` (texto limpio del beat). Como el editor trabaja sobre el Markdown completo, el salto se hace en dos pasos: (a) localizar el bloque del beat por `beat_id` (encabezado `### Beat <id>`) en el guion abierto; (b) buscar dentro de su cita `>` la oración o fragmento de `quote` del hallazgo; si no hay coincidencia exacta (el guion cambió o se auditó el JSON), seleccionar el encabezado del beat y mostrar aviso. Los hallazgos llevarán `beat_id`, `char_span` y `quote` para hacer el salto robusto sin depender de offsets del archivo.
**Objetivo:** llevar la especificación `scriptviz` v1.0 (auditoría y telemetría de guiones TTS) a la pestaña **Guión** de MERIDIANO System como instrumento de diagnóstico local, determinista y offline, con CLI y panel nativo en la interfaz.

---

## 0. Resumen de la integración

1. **Núcleo `scriptviz`** dentro de `System/scriptviz/`: parser, claims, dispersion, classifier, graph, linter, scorecard, renderer y CLI. Sin red, sin LLM, determinista.
2. **CLI** `python -m scriptviz.cli audit --input ... [--sources ...] [--lexicon ...] [--config ...] --out ... [--fail-on NONE|WARN|CRIT]` (contrato §5 de la especificación).
3. **Backend System**: capa delgada en `system_app/service.py` / `system_app/scriptviz_service.py` que localiza los archivos del episodio, ejecuta la auditoría y cachea el resultado por hash del guion + configuración.
4. **Pestaña Guión**: nueva subpestaña lateral **«Auditoría»** junto a «Diseños» y «Comentarios» en `GuionEditor` (`system_app/ui/script_editor.py`), con panel nativo PyQt6 (`system_app/ui/script_audit.py`) que muestra scorecard, timeline de ritmo, esqueleto de beats, cola de claims, grafo/dispersión y lista de hallazgos; clic en un hallazgo salta al fragmento del guion. Botón para exportar `dashboard.html`, `audit_report.json` y `reporte_auditoria.md`.
5. **Pruebas**: unitarias del núcleo (determinismo, offset coverage, techos del score, ausencia de fuentes, rendimiento) y de UI offscreen.

No se toca la pestaña de Contenido ni los archivos del guion: la auditoría es **solo lectura** salvo cuando el director pulsa «Guardar informe».

---

## 1. Ubicación y estructura de archivos

```text
System/
├── scriptviz/                         # paquete importable (python -m scriptviz.cli)
│   ├── __init__.py
│   ├── cli.py                         # CLI: audit; --fail-on; --out
│   ├── models.py                      # dataclasses + serialización canónica
│   ├── parser.py                      # entrada JSON/MD, normalización, oraciones, offsets
│   ├── claims.py                      # cola de afirmaciones verificables + cruce con fuentes
│   ├── dispersion.py                  # gaps, burstiness, ecos TTS, n-gramas
│   ├── classifier.py                  # función narrativa del beat
│   ├── graph.py                       # conceptos x capítulo, co-ocurrencia, huérfanos, callbacks
│   ├── linter.py                      # reglas deterministas -> Finding
│   ├── scorecard.py                   # 5 subíndices, techos, índice global explicable
│   ├── renderer.py                    # audit_report.json, reporte_auditoria.md, dashboard.html
│   ├── config/
│   │   ├── rules.yaml                 # umbrales, pesos, ventanas, techos, anchor_terms
│   │   ├── tags.yaml                  # patrones de clasificación de beats
│   │   └── concepts.json              # conceptos canónicos y alias/lemas
│   ├── templates/
│   │   └── dashboard.html.j2          # SPA autocontenida (sin CDN ni red)
│   └── tests/
│       ├── test_parser.py
│       ├── test_dispersion.py
│       ├── test_claims.py
│       ├── test_graph.py
│       ├── test_scorecard_caps.py
│       └── test_determinism_perf.py
├── system_app/
│   ├── scriptviz_service.py           # adaptador System <-> scriptviz (cache, rutas, export)
│   └── ui/
│       ├── script_audit.py            # AuditPanel (widgets nativos)
│       └── script_editor.py           # GuionEditor: tercera pestaña lateral
└── tests/
    └── test_ui_script_audit.py        # prueba offscreen del panel
```

**Decisión de layout:** la especificación propone `scriptviz/src/...`; para que `python -m scriptviz.cli` funcione desde `System/` sin manipular `PYTHONPATH`, los módulos viven directamente en `System/scriptviz/`. Se conservan nombres y responsabilidades de la especificación. (Alternativa: mantener `src/` y añadir un `pyproject.toml` editable; más fricción para el CLI local.)

---

## 2. Contratos de datos y adaptación a los guiones reales de MERIDIANO

- **Entrada preferida:** `beats_es.json` del episodio, porque ya trae capítulos, beats, textos, tiempos y el campo `tipo` (`intro`, `bit:<concepto>:<capa>`, `out:sintesis`, ...).
- **Normalizador de claves reales → contrato de la especificación:**
  - `metadata.wpm_target` ← `wpm_estimate` (por defecto 125).
  - `metadata.pause_between_beats_s` / `pause_between_chapters_s` ← pausas declaradas (por defecto 0.45 s / 2.0 s).
  - `beat.word_count_declared` ← `words`; `beat.start_s/end_s` ← `start_s/end_s`.
  - `beat.tipo` se expone como `declared_function` para el clasificador (si existe, se usa como etiqueta base y la heurística solo rellena `ambiguous`).
- **Entrada alternativa:** parser de `GUION_LITERARIO_ES.md` con la convención real del canal (`## Capítulo N · título · rango` y `### Beat <id> · rango · ...` + cita `> `). Si el Markdown no permite recuperar la estructura con seguridad, el parser emite aviso explícito y sugiere usar `beats_es.json`.
- **Fuentes opcionales:** `FUENTES.md` e `INVESTIGACION.md` del episodio; `tts_lexicon.json`; `CITAS_EN_PANTALLA.md` como apoyo de cruce (solo lectura, sin mutar).
- **Salida canónica:** `audit_report.json` con `schema: "scriptviz.audit/1.0"`, `tool_version`, `generated_at` (zona horaria explícita), `input_hash` (SHA-256 del texto normalizado), `config_hash`. JSON serializado con `sort_keys=True`, floats redondeados a 4 decimales, listas ordenadas por claves estables.
- **Determinismo:** misma entrada + config + versión ⇒ bytes idénticos excepto `generated_at`; para pruebas se inyecta `--now` / variable `SCRIPTVIZ_NOW` y se compara el resto.

---

## 3. Fases

### Fase 1 — Núcleo y contratos (base)
- `models.py`: dataclasses `Beat`, `Chapter`, `Script`, `Claim`, `Finding`, `Scorecard`, `AuditReport`; conversión a dict canónico.
- `parser.py`:
  - carga `beats_es.json` y `GUION_LITERARIO_ES.md`;
  - valida IDs duplicados de capítulo/beat (error de parseo con ruta y línea);
  - calcula `word_count_actual`, emite `WARN` si difiere >5 % de `word_count_declared`;
  - segmentación de oraciones ES sensible a abreviaturas (`Dr.`, `s.`, `p. ej.`, `etc.`, siglos, números escritos) con offsets exactos por oración;
  - `normalize_text` para análisis (minúsculas, sin acentos para índices, espacios colapsados) separado del texto original para offsets.
- `config/rules.yaml` y `config/tags.yaml` por defecto, cargados con PyYAML (ya disponible en el entorno); `success` incluso si faltan archivos de config (se usan defaults internos y se avisa). `anchor_terms` por defecto: conceptos del episodio + términos técnicos frecuentes.
- **Pruebas:** parser con EP05 y EP07 reales; offsets válidos; IDs duplicados fallan; guion sin `beats_es.json` cae al parser Markdown.

### Fase 2 — Análisis
- `claims.py`:
  - extracción de candidatos por patrones (fechas/siglos, cantidades/unidades, atribuciones/apellidos, cifras sin marcador de ilustración);
  - tipo + riesgo por defecto según §3.2; `source_status` MATCHED_CANDIDATE / UNMATCHED / NO_SOURCES_PROVIDED;
  - tokenización de `FUENTES.md` / `INVESTIGACION.md` (años, entidades, términos) y emparejamiento robusto con normalización; sin fuentes ⇒ `NO_SOURCES_PROVIDED` y verifiability `N/A` (renormalización de pesos, no 100 artificial).
- `dispersion.py`:
  - índice de posiciones de palabra por lema normalizado (stemming ligero configurable);
  - gaps, `CV = σ/μ`, índice de Fano/burstiness; ecos TTS por `window_words` (35) y `window_s` (15 s) excluyendo stopwords y `anchor_terms`;
  - n-gramas 2–4: frecuencia global y concentración por capítulo.
- `classifier.py`: etiquetas `ficha | historia | ejemplo_cotidiano | transicion_meta | concepto` con puntaje de confianza; si `declared_function` (`tipo`) está presente se respeta y se detecta `ambiguous` (empate o bajo umbral). Nota editorial: las frases prospectivas («veremos después») se marcan como `transicion_meta` y el linter las reporta como `GANCHO_APLAZAMIENTO` (regla anti-IA vigente).
- `graph.py`: matriz concepto × capítulo (frecuencia y primera aparición), co-ocurrencia por beat, huérfanos (frecuencia total = 1), promesas sin cobrar (frase prospectiva sin reaparición del término asociado en la ventana esperada).
- `linter.py`: las 8 reglas mínimas de §3.6 + `GANCHO_APLAZAMIENTO`; cada `Finding` con `rule_id`, `severity`, `chapter_id`, `beat_id`, `char_span`, `evidence`, `action_hint`. Validación final: 100 % de offsets dentro de `[0, len(beat.text)]`.
- `scorecard.py`: 5 subíndices acotados [0,100] con pesos de `rules.yaml`; techos por severidad (al menos 1 `CRIT` en `verifiability` o `pacing_tts` ⇒ global ≤ techo configurable, por defecto 85); siempre exponer vector de subíndices, conteos CRIT/WARN/INFO, y desglose de qué regla restó puntos y cuánto (anti-score opaco).
- **Pruebas:** fixtures pequeños para cada regla; `test_scorecard_caps.py` verifica techos; `test_dispersion.py` verifica gaps/CV/ecos y anchor terms; `test_determinism_perf.py` corre EP05 (~11.400 palabras / ~67 beats) dos veces con hashes iguales y mide <2 s en CPU estándar; ausencia de fuentes no aborta.

### Fase 3 — Renderer y CLI
- `renderer.py`:
  - `audit_report.json` (contrato completo);
  - `reporte_auditoria.md` (resumen ejecutivo, top 10 hallazgos, tabla por capítulo, scorecard explicado);
  - `dashboard.html` autocontenido (plantilla Jinja2 inline con CSS/JS embebidos, sin CDN) con las 5 vistas de §4: Scorecard & Gate, Timeline de ritmo, Esqueleto, Cola de verificación, Grafo y dispersión.
- `cli.py`: subcomando `audit` con las banderas de §5; `--fail-on` devuelve código distinto de 0 con `CRIT`/`WARN`; imprime resumen en consola y escribe los 3 artefactos en `--out`.
- **Pruebas:** golden files para JSON/MD (sin timestamps), smoke de HTML (válido, sin recursos externos), exit codes.

### Fase 4 — Backend System
- `system_app/scriptviz_service.py`:
  - `audit_project_script(project_id, script_rel, scope='all')`: localiza `beats_es.json` hermano o usa Markdown; adjunta `FUENTES.md`, `INVESTIGACION.md`, `tts_lexicon.json`; ejecuta el núcleo determinista.
  - **Caché en disco:** `System/data/auditorias/<project_id>/<script_stem>/<input_hash>/` con `audit_report.json` etc. Invalidación por hash del guion + config + versión de reglas. No ensucia el repo ni los assets del canal.
  - `save_audit_report(...)`: guarda `audit_report.json`, `reporte_auditoria.md` y `dashboard.html` en `Documentales/<ep>/auditoria/<script_stem>/` usando `service.write_document` (con versionado Git), solo por acción explícita del director.
  - Sin dependencia de LLM ni red; errores con mensaje claro (archivo faltante, JSON inválido, IDs duplicados).
- Opcional (si el director lo aprueba): herramienta MCP `audit_script` en `mcp_layer.py` para que OpenCode pueda lanzar la auditoría de un episodio y recibir el resumen sin abrir la UI.

### Fase 5 — Interfaz: pestaña Guión
- En `GuionEditor` (`system_app/ui/script_editor.py`): ampliar `side_tabs` de `["Diseños · N", "Comentarios"]` a `["Diseños · N", "Auditoría", "Comentarios"]` (o «Auditoría» al final; se propone **Diseños · Auditoría · Comentarios**); añadir un botón discreto «Auditar guion» en la barra superior del guion y ejecutar automáticamente si hay caché válida. La edición en curso no bloquea: si hay cambios sin guardar, el panel muestra la última auditoría del texto guardado con aviso «guion modificado sin guardar».
- Nuevo `system_app/ui/script_audit.py`:
  - Ejecuta la auditoría en un hilo de fondo (patrón de `system_app/async_tasks.py` + `QTimer` o `threading.Thread` con señal de vuelta) para no congelar la UI; spinner y estado vacío.
  - **Cabecera:** score global (banda/tono), 5 subíndices como barras, techos activos y conteo CRIT/WARN/INFO; chips de filtro por severidad.
  - **Vista resumen (nativa):** tarjetas de capítulo y los top hallazgos; al pulsar un hallazgo, emite señal `locateRequested(beat_id, quote)` para seleccionar el fragmento en el editor (modo edición) o buscarlo en la vista Markdown.
  - **Vista Timeline:** barras horizontales por beat (proporcionales a `est_seconds`), color por función narrativa, línea de media y umbral; tooltip con palabras y alertas.
  - **Vista Esqueleto:** tabla/lista por beat (`beat_id | duración | etiqueta | 1ª oración | última oración | badges`), filtrable por capítulo y severidad.
  - **Vista Claims:** filtros por tipo y `source_status`, contexto del beat; cada fila enlaza al offset.
  - **Vista Grafo/Dispersión:** matriz concepto × capítulo (celdas de calor con conteo) e histograma de gaps del término seleccionado (selección desde lista de conceptos).
  - **Exportar:** botones «Abrir dashboard HTML» (abre el `dashboard.html` temporal con `QDesktopServices.openUrl`, ya que el entorno no tiene PyQt6-WebEngine), «Guardar informe en el episodio» (llama a `save_audit_report`, pide confirmación) y «Copiar ruta JSON».
  - Tema y widgets reutilizados de `system_app.theme` / `system_app.widgets` (cards, badges, botones, EmptyState, Toast) para integración visual coherente.
- **Rendimiento UI:** la auditoría en <2 s en CPU para un guion tipo EP05; no se lanza al abrir la pestaña hasta que el usuario entra en «Auditoría» (o al pulsar «Auditar guion»).
- **Pruebas:** `tests/test_ui_script_audit.py` offscreen con un guion fixture; verifica render de scorecard, filtros, que click en hallazgo entra en modo edición y selecciona el texto, y que el export escribe archivos; `pytest` completo de System sigue pasando.

### Fase 6 — QA, calibración y documentación
- Correr la auditoría sobre EP01–EP07 (los que tengan `beats_es.json` / guion) y revisar que los hallazgos tengan sentido editorial: umbrales de duración de beat (220/260 palabras), oraciones >32/45, densidad de puntuación >10, ecos TTS, huérfanos, claims.
- Ajustar solo `config/rules.yaml` (umbrales/pesos documentados) y `config/tags.yaml`; no tocar la lógica para «hacer pasar» un episodio.
- Documentar en `System/docs/SCRIPTVIZ.md` (especificación implementada, CLI, configuración, interpretación de métricas y límites: es un instrumento de diagnóstico, no un oráculo) y añadir referencia en `System/docs/MANUAL_DE_USO.md` y `System/README.md`.
- Verificación final: `pytest` de `System/`, prueba real del CLI `python -m scriptviz.cli audit` sobre EP05/EP07 con `--fail-on NONE` y con `--fail-on CRIT`, y prueba manual de la pestaña Guión con `scripts/start_system.py`.

---

## 4. Criterios de aceptación (especificación §6 + UI)

1. 100 % de `Finding` y `Claim` con `beat_id` válido y `char_span` dentro de `[0, len(beat.text)]` (test automático sobre EP01–EP07).
2. Términos en `anchor_terms` no disparan `ECO_TTS` por frecuencia global, solo por proximidad extrema configurada.
3. Sin `FUENTES.md`/`INVESTIGACION.md`: el pipeline termina con `NO_SOURCES_PROVIDED`; `verifiability` queda `N/A` o renormalizado (no 100), y se indica en el informe.
4. Auditoría de ~11.500 palabras / 67 beats en <2 s en CPU estándar (medido en test).
5. Determinismo bit-a-bit de JSON/MD con la misma entrada, configuración y versión (salvo `generated_at` explícito e inyectable).
6. La UI muestra scorecard, timeline, esqueleto, claims y grafo/dispersión; el clic en un hallazgo navega al fragmento; exportar no modifica el guion; guardar informe versiona en Git local.
7. El CLI respeta `--fail-on` y devuelve códigos de salida coherentes.
8. Suite completa de System en verde (`~/.venvs/system/bin/python -m pytest`).

---

## 5. Riesgos y mitigaciones

| Riesgo | Mitigación |
|---|---|
| Guiones Markdown con convenciones ligeramente distintas entre EP01–EP07 | Parser con patrones reales observados + `beats_es.json` como fuente preferida; aviso claro si el MD no es parseable; tests con varios episodios reales. |
| Falsos positivos en claims (siglos, unidades, nombres) | Riesgo por defecto `WARN`; cola de sospechas, nunca dictamen de verdad; pruebas con textos reales y ajuste de patrones en `rules.yaml`. |
| Clasificador heurístico ambiguo | Respetar `tipo` declarado cuando existe; exponer confianza y `ambiguous`. |
| `anchor_terms` y `concepts.json` no definidos en la especificación | Defaults derivados de los conceptos del episodio + lista blanca configurable; documentar. |
| Sin PyQt6-WebEngine en el entorno | Panel nativo en PyQt6 + `dashboard.html` exportable que se abre en el navegador del sistema. |
| Score percibido como «nota» opaca | Vector de subíndices, desglose de penalizaciones, techos visibles y conteos brutos siempre presentes. |
| Regla anti-IA vs. spec de «promesas sin cobrar» | Se detectan como `GANCHO_APLAZAMIENTO` (cumplimiento de la política del canal) además de la regla de callbacks. |
| Coste de integración en `GuionEditor` (1.239 líneas, muchos estados) | Añadir componente aislado con señal `locateRequested`; no cambiar lógica existente de edición/guardado; pruebas offscreen. |
| Pesos/umbrales sin calibrar | Valores iniciales de la especificación en `rules.yaml`; calibración en Fase 6 solo por configuración y documentada. |

---

## 6. Decisiones que necesito confirmar antes de codificar

1. **Dónde guardar los artefactos por defecto:** mi recomendación es caché en `System/data/auditorias/...` (no versionado, rápido) y que «Guardar informe» escriba en `Documentales/<ep>/auditoria/<guion>/` versionado en Git. ¿De acuerdo, o quieres que siempre se escriba en el episodio?
2. **Qué entrada usar por defecto:** ¿`beats_es.json` cuando exista (recomendado) y Markdown como alternativa, o priorizar siempre el `.md`?
3. **Dónde va la pestaña:** ¿tercera subpestaña lateral del guion («Diseños · Auditoría · Comentarios») con botón «Auditar guion», o prefieres una pestaña superior nueva dentro de la sección Contenido?
4. **Ejecución automática:** ¿auditar solo al pulsar el botón, o también automáticamente al abrir «Auditoría» y tras guardar el guion (recomendado: al abrir la subpestaña y tras guardar, con caché)?
5. **Alcance extra:** ¿incluyo la herramienta MCP `audit_script` y el guardado del informe vía `write_document` en esta misma entrega, o lo dejo para una segunda iteración?

---

## 7. Orden de ejecución propuesto

1. Fase 1 (núcleo + parser + config + tests) → validar con EP05 y EP07.
2. Fase 2 (análisis + linter + scorecard + tests) → revisar top hallazgos con el director.
3. Fase 3 (renderer + CLI + tests) → probar CLI real.
4. Fase 4 (adaptador System + caché + guardar informe).
5. Fase 5 (panel «Auditoría» en pestaña Guión + tests offscreen + prueba manual).
6. Fase 6 (calibración, documentación, suite completa).
