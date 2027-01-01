# scriptviz — auditoría y telemetría de guiones TTS

`scriptviz` es el instrumento de diagnóstico de MERIDIANO System para los guiones del canal:
produce un **scorecard auditable**, una **cola de verificación (claims)**, **hallazgos
trazables** y un **dashboard HTML autocontenido**. No es un oráculo de verdad ni un editor
autónomo: prioriza dónde mirar antes de sintetizar voz o renderizar el episodio.

- Código: `System/scriptviz/` (núcleo Python) + `System/system_app/scriptviz_service.py` (adaptador)
  + `System/system_app/ui/script_audit.py` (panel «Auditoría» en la pestaña Guión).
- Determinista y local: sin red ni LLM. Misma entrada + configuración + versión ⇒ misma salida
  (idéntico bit a bit en JSON/Markdown/dashboard salvo `generated_at`).
- Versión actual: `scriptviz 1.0.0`, schema `scriptviz.audit/1.0`.

## 1. Uso rápido

### CLI

```bash
cd System
~/.venvs/system/bin/python -m scriptviz.cli audit \
  --input ../Documentales/07_La_experiencia_disenada/GUION_LITERARIO_ES.md \
  --out dist/ep07 --fail-on NONE
```

Opciones:

| Opción | Descripción |
|---|---|
| `--input` | `beats_es.json` o `GUION_LITERARIO_ES.md` (obligatorio). |
| `--sources` | Lista de `FUENTES.md` / `INVESTIGACION.md`. Si se omite, se autodetectan junto al guion. |
| `--lexicon` | `tts_lexicon.json`; si se omite se autodetecta junto al guion. |
| `--config` | `rules.yaml` a mezclar con los valores por defecto. |
| `--tags` / `--concepts` | `tags.yaml` / `concepts.json` opcionales. |
| `--out` | Directorio de salida (por defecto `dist/<stem>`). |
| `--fail-on` | `NONE` (defecto), `WARN` o `CRIT`: devuelve código 1 si hay hallazgos de al menos esa severidad. |
| `--now` | Timestamp ISO para `generated_at` (pruebas/determinismo). |

Códigos de salida: `0` OK; `1` el gate `--fail-on` no se superó; `2` error de entrada o configuración.

Los tres artefactos se escriben de forma **atómica** (temporales en el mismo directorio +
`fsync` + `os.replace`): si falla el render o la escritura, los anteriores quedan intactos y no
se dejan temporales.

### Panel «Auditoría» en la UI

En la pestaña **Guión** del proyecto, el panel lateral derecho tiene ahora tres sub-pestañas:
**Diseños · Auditoría · Comentarios**.

- Al abrir **Auditoría** se lanza automáticamente la auditoría en segundo plano (`QThreadPool`,
  no bloquea la UI) si no hay caché válida para las entradas actuales.
- **Reauditar** ignora la caché y vuelve a calcular; **Guardar** crea una versión explícita
  en `Documentales/<ep>/auditoria/<stem>/vN_YYYYMMDD/` y la versiona en el Git local;
  el icono externo abre `dashboard.html` en el navegador.
- Vistas: **Resumen**, **Hallazgos** (paginados a 25, filtros por severidad y regla), **Ritmo**,
  **Esqueleto**, **Claims** (paginados a 25, filtros por estado de fuente y riesgo) y
  **Grafo y dispersión** (matriz concepto × capítulo e histograma de gaps por término).
- **Clic en un hallazgo, beat, claim o fila del esqueleto**: entra en modo edición del guion y
  selecciona el fragmento (bloque `### Beat <id>` + cita, tolerando marcas Markdown y espacios).
  Si el texto fue editado a mano y la cita ya no coincide, hace respaldo limpio: selecciona el
  encabezado del beat y muestra un aviso discreto (`exact` / `beat` / `not_found`). Si ni el
  beat existe, busca la cita en todo el guion o avisa sin lanzar error.
- Al **guardar el guion** (o restaurar una versión) la auditoría queda marcada como
  «Guion modificado · pulsa Reauditar»; no se relanza durante el guardado. Al reabrir la
  sub-pestaña se detecta el cambio de firma en disco y se recalcula.
- Atajo existente de diseños: **Ctrl+Shift+D** (sin cambios).

## 2. Entradas y contrato de datos

- **Entrada principal**: `beats_es.json` (preferida por el adaptador de System: conserva `tipo`,
  `words`, `wpm_estimate`, tiempos y textos).
- **Alternativa**: parser de `GUION_LITERARIO_ES.md` (encabezados `## Capítulo N · título · rango`
  y `### Beat <id> · rango · N palabras`; texto en líneas `> `). En System, si se audita el JSON
  y existe el Markdown literario hermano, se compara con `cross_check` y las diferencias emiten
  avisos `CROSS_INPUT_WORD_COUNT` / `CROSS_INPUT_BEATS` (WARN) dentro de `warnings`.
- **Opcionales**: `FUENTES.md`, `INVESTIGACION.md`, `tts_lexicon.json`.
- Validaciones: IDs de capítulo/beat duplicados son error de parseo; avisos por palabras
  declaradas que difieren >5 % (`WORD_COUNT_MISMATCH`), beats vacíos o capítulos sin beats.
- Cada beat guarda oraciones con `start_char`/`end_char` exactos sobre `beat.text`; todo
  `Finding` y `Claim` referencia `beat_id` y `char_span` dentro de `[0, len(beat.text)]`.

## 3. Pipeline y módulos

| Módulo | Responsabilidad |
|---|---|
| `textnorm.py` | Normalización de análisis (minúsculas, sin acentos), tokens, segmentación de oraciones sensible a abreviaturas/iniciales/decimales, limpieza Markdown inline, SHA-256. |
| `models.py` | Dataclasses (`Script`, `Chapter`, `Beat`, `Sentence`) y JSON canónico (claves ordenadas, floats redondeados a 4). |
| `parser.py` | Carga JSON/Markdown, normaliza claves reales, valida estructura y offsets, `cross_check` entre representaciones. |
| `claims.py` | Cola de afirmaciones verificables: `DATE_ERA`, `QUANT_BOUND`, `ATTRIBUTION`, `UNLABELED_FIGURE`; marcadores de ilustración; cruce con fuentes (`MATCHED_CANDIDATE` / `UNMATCHED` / `NO_SOURCES_PROVIDED`). |
| `dispersion.py` | Timeline de tokens, lematización ligera (plural `s`), gaps en palabras y segundos, CV/Fano/burstiness, ecos TTS, n-gramas 2–4 con concentración por capítulo, histograma de gaps por término. |
| `classifier.py` | Función narrativa del beat (`ficha`, `historia`, `ejemplo_cotidiano`, `transicion_meta`, `concepto`); respeta `tipo` declarado (`intro`, `bit:<concepto>:<capa>`, `out:*`) y si no, heurísticas con confianza y `ambiguous`. |
| `graph.py` | Catálogo de conceptos (config, `bit:*` declarados o términos frecuentes), matriz concepto × capítulo, co-ocurrencia, huérfanos y promesas sin cobrar. |
| `linter.py` | Reglas deterministas traducidas a `Finding`. |
| `scorecard.py` | 6 subíndices acotados [0,100], techos anti-autoengaño y desglose de deducciones. |
| `audit.py` | Orquestador `run_audit()`; añade `fingerprint` (SHA-256 canónico sin `generated_at` ni el propio fingerprint). |
| `renderer.py` | `audit_report.json`, `reporte_auditoria.md`, `dashboard.html` (Jinja2, datos embebidos escapados) y `write_artifacts()` atómico. |
| `cli.py` | Subcomando `audit`, gate `--fail-on`, códigos 0/1/2. |
| `config.py` + `config/` | Carga y mezcla de `rules.yaml`, `tags.yaml`, `concepts.json`; `config_hash`. |

## 4. Reglas del linter

Cada `Finding` incluye: `id`, `rule_id`, `severity` (`CRIT|WARN|INFO`), `dimension`,
`chapter_id`, `beat_id`, `char_span`, `quote`, `evidence`, `action_hint`.

| Regla | Umbral (por defecto) | Dimensión |
|---|---|---|
| `BEAT_MUY_LARGO` | WARN >220 palabras; CRIT >260 o >1,75× la media | `pacing_tts` |
| `MONOTONIA_FUNCIONAL` | WARN ≥3 beats seguidos con misma etiqueta (≥4 en `concepto`/`ficha`) | `pacing_tts` |
| `ORACION_ASFIXIANTE` | WARN >32 palabras; CRIT >45 | `pacing_tts` |
| `DENSIDAD_PUNTUACION` | WARN `(, ; :) / palabras * 100 > 10` | `pacing_tts` |
| `ECO_TTS` | mismo lema dentro de la ventana (25 palabras / 10 s; ancla: 12 palabras / 5 s) | `lexical_health` |
| `CLAIM_SIN_FUENTE` | claim `UNMATCHED` cuando hay fuentes; CRIT si el claim es CRIT, si no WARN | `verifiability` |
| `CONCEPTO_HUERFANO` | concepto con frecuencia total 1 (severidad configurable, por defecto INFO) | `concept_cohesion` |
| `SIN_CIERRE_PUENTE` | INFO si el último beat del capítulo no tiene pregunta ni marcador de cierre | `linter_cleanliness` |
| `GANCHO_APLAZAMIENTO` | regla editorial propia (lista negra anti-IA); severidad y allowlist configurables | `editorial_discipline` |

`GANCHO_APLAZAMIENTO` está **separada** de `CONCEPTO_HUERFANO` y de `concept_cohesion`: tiene su
propia dimensión y penalización (`editorial.hook_penalty_per_hit`, tope `hook_penalty_cap`) y
`editorial.hook_allowlist` (patrones por beat para referencias legítimas). Los hallazgos
editoriales se excluyen de `linter_cleanliness`.

## 5. Scorecard (explicable, sin score opaco)

6 subíndices en [0, 100] (100 = sin hallazgos en esa dimensión):

| Dimensión | Peso | Fórmula |
|---|---:|---|
| `pacing_tts` | 0.22 | `100 − min(100, (Σ peso_severidad / palabras * 1000) * 4.0)` |
| `lexical_health` | 0.18 | `100 − min(100, ((ecos + términos_burstiness + ngramas_saturados) / palabras * 1000) * 1.0)` |
| `verifiability` | 0.18 | `100 − min(100, Σ penalización de claims UNMATCHED según riesgo)`; **N/A** si no hay fuentes |
| `concept_cohesion` | 0.17 | `100 − min(100, huérfanos * penalización + promesas_sin_cobrar * penalización)` |
| `editorial_discipline` | 0.10 | `100 − min(tope, nº ganchos * penalización_por_gancho)` |
| `linter_cleanliness` | 0.15 | `100 − min(100, (Σ peso_severidad / palabras * 1000) * 0.5)`; excluye `GANCHO_APLAZAMIENTO` |

- Pesos de severidad de densidad: `CRIT=3`, `WARN=1`, `INFO=0.25`.
- Penalizaciones directas (`scoring`): `critical_penalty=12`, `warning_penalty=4`, `info_penalty=1`.
- Global = media ponderada de subíndices disponibles; si `verifiability` es N/A los pesos se
  renormalizan (`na_weighting: renormalize`) y `weights_used` queda en el reporte.
- **Techo anti-autoengaño**: si hay ≥1 CRIT en `pacing_tts` o `verifiability`, el global no
  supera `cap_with_critical=85`; se registra en `caps_applied` (motivo, antes/después, si redujo).
- Bandas: `solido ≥ 85`, `atencion ≥ 70`, `en_riesgo ≥ 50`, `critico < 50`.
- Todo subíndice incluye `formula`, `weight`, `weight_used`, `deduction` y `breakdown` con
  puntos por regla/métrica; el markdown y el dashboard muestran el desglose.

## 6. Configuración (`config/rules.yaml`, `tags.yaml`, `concepts.json`)

- `rules.yaml`: pesos, bandas, penalizaciones, umbrales de ritmo, ventana de eco, anchors,
  pesos de densidad, grafo, reglas editoriales, claims y `anchor_terms` explícitos.
- `tags.yaml`: patrones regex por etiqueta narrativa y `ambiguous_threshold`.
- `concepts.json`: catálogo `concepts` + `aliases`; si está vacío el grafo usa `bit:<concepto>:`
  de los beats o, en su defecto, los términos de contenido más frecuentes (`auto_concepts_max`).
- Cada cambio en estos archivos altera `config_hash` y por tanto la firma de caché.
- `anchor_terms` explícitos (regex) se suman a los **anchors automáticos** del episodio:
  los `anchor_top_terms=12` lemas de contenido más frecuentes con al menos
  `anchor_top_min_occurrences=8` apariciones (guardados en `dispersion.auto_anchor_terms`).

## 7. Caché y versionado en System (`scriptviz_service.py`)

- Caché: `System/data/auditorias/<project>/<input_stem>/<fingerprint>/` con los 3 artefactos y
  `manifest.json` (schema `scriptviz.cache-manifest/1`).
- `input_signature` (clave): SHA-256 canónico de los SHA-256 de guion, alternativa, fuentes y
  lexicón detectados + `config_hash` + `tool_version` + `schema` + `adapter_version` +
  `engine_hash` (código de `scriptviz/`, plantilla, config y el propio adaptador).
- `manifest.json` guarda además `sha256`, `size`, `mtime_ns`/`mtime_iso` de cada archivo
  detectado y los hashes de los artefactos. Un acierto de caché verifica firma, nombre de
  carpeta = fingerprint y SHA-256 de los tres artefactos; si algo falta o no coincide, reaudita.
- Guardado explícito: `Documentales/<ep>/auditoria/<input_stem>/vN_YYYYMMDD/` con los tres
  artefactos + `manifest.json` (`scriptviz.saved-manifest/1`, incluye `previous_fingerprint`).
  - Si el fingerprint coincide con la última versión guardada, **no duplica**:
    `saved=False, deduplicated=True`.
  - Si no, crea `v(N+1)_<fecha>` (mismo día ⇒ v2, v3…) usando `write_artifacts()` atómico y
    versiona los 4 archivos en el Git local (`snapshot_asset`). Si Git falla, los archivos
    quedan guardados y el error se informa en `snapshot_errors`.
- El `fingerprint` del reporte es el mismo que queda en `audit_report.json`, en el manifiesto
  de caché, en el manifiesto guardado y en la UI; permite comparar dos auditorías sin ruido de
  timestamps.

## 8. Calibración (Fase 6, 1-ene-2027)

Problema detectado antes de calibrar: `ECO_TTS` representaba ~80–88 % de todos los hallazgos
(EP05: 554 de 634; EP07: 235 de 291) y aplastaba `lexical_health` (50–66) en episodios sanos.

Análisis sobre EP01–EP07 (2.583 ecos):
- 100 % de los ecos caían dentro de 35 palabras; 33 % a ≤10 palabras, 32 % a 11–20, 25 % a
  21–30 y 10 % en el borde 31–35 palabras (~15–17 s a 125 ppm).
- Los términos más repetidos eran vocabulario temático del episodio (`sistema`, `modelo`,
  `mundo`, `objeto`, `célula`, `proteína`, `silicio`, `chip`, `clave`, `dato`…) más palabras
  numéricas/unidades (`novecientos`, `millones`, `hora`, `metro`, `segundo`, `año`).

Cambios aplicados **solo en `rules.yaml` y el cálculo de ecos** (sin tocar pesos ni fórmulas
del scorecard):
1. Ventana de eco: **35 palabras / 15 s → 25 palabras / 10 s** (≈ dos frases a 125 ppm); las
   anclas usan la mitad (12 palabras / 5 s).
2. **Términos ancla automáticos**: los 12 lemas de contenido más frecuentes del episodio
   (≥8 apariciones) no disparan `ECO_TTS` por frecuencia global, solo por proximidad extrema.
   Los `anchor_terms` explícitos siguen sumándose.
3. **Stopwords ampliadas**: numerales/ordinales, fechas escritas (`novecientos`, `ochocientos`…),
   unidades de tiempo/medida (`hora`, `año`, `metro`, `segundo`, `minuto`…) y palabras vacías
   residuales; las stopwords se lematizan antes de comparar (corrige plurales como `millones`).

### Antes y después (misma entrada; `now` fijo)

| Episodio | Global antes → después | `lexical_health` antes → después | Ecos antes → después |
|---|---:|---:|---:|
| EP01 | 64,6 → **67,8** | 70,3 → **83,1** | 237 → **133** |
| EP02 | 61,1 → **64,6** | 51,9 → **68,5** | 508 → **331** |
| EP03 | 81,5 → **84,9** | 74,0 → **87,3** | 202 → **96** |
| EP04 | 70,4 → **75,0** | 52,2 → **75,8** | 599 → **301** |
| EP05 | 71,5 → **76,0** | 51,0 → **68,6** | 554 → **353** |
| EP06 | 78,7 → **83,1** | 57,6 → **75,0** | 248 → **144** |
| EP07 | 79,4 → **82,7** | 66,5 → **77,1** | 235 → **159** |
| **Total** | — | — | 2.583 → **1.517 (−41,3 %)** |

Lectura honesta:
- El score global sube 3–5 puntos y `lexical_health` deja de estar en 50–66, pero sigue
  discriminando (68,5–87,3) y no oculta los demás problemas: EP01/EP02 siguen en `en_riesgo`
  por `verifiability` (claims sin fuente) y `pacing_tts`; EP04 arrastra ritmo (76 oraciones
  largas) y ganchos; EP05 conserva ritmo y ganchos.
- ⚠️ **Los claims no se recalibraron en esta fase**: verificar los umbrales de `DATE_ERA` /
  `UNLABELED_FIGURE` (p. ej. «millones» sin hedge) antes de usar `verifiability` como nota.
- ⚠️ Los anchors automáticos incluyen algunos verbos frecuentes (`hacer`, `aparece`) por
  frecuencia; si molestan en un episodio concreto, baja `anchor_top_terms` o ajusta stopwords.
- Próximo paso recomendado: revisar el borde 21–25 palabras y los n-gramas saturados; no tocar
  pesos del scorecard hasta tener más episodios auditados.

## 9. Pruebas

```bash
cd System
~/.venvs/system/bin/python -m pytest scriptviz/tests tests/test_scriptviz_service.py tests/test_ui_script_audit.py -q
~/.venvs/system/bin/python -m pytest -q   # suite completa
```

- `scriptviz/tests/test_parser.py`: JSON/Markdown, oraciones/offsets, cruce EP07/EP04.
- `test_claims.py`, `test_dispersion.py`, `test_classifier_graph.py`, `test_linter.py`,
  `test_scorecard_caps.py`: reglas y scorecard.
- `test_renderer_cli.py`: CLI, `--fail-on`, atómicidad, determinismo, dashboard escapado.
- `test_audit_perf.py`: EP07/EP05 (determinismo, offsets, <2 s).
- `tests/test_scriptviz_service.py`: preferencia JSON+contraste MD, caché/invalidación,
  corrupción, versión guardada, dedup y Git local.
- `tests/test_ui_script_audit.py`: panel no bloqueante, 6 vistas, filtros, clic→localización,
  respaldo `beat`, stale/reauditar, guardar/dedup.
- `test_calibration.py`: regresión de la calibración (anchors automáticos, stopwords, borde
  de ventana y EP07 real si está presente).

## 10. Límites conocidos

- El clasificador y el grafo son heurísticos; se apoyan en `tipo` declarado cuando existe.
- La cola de claims es de sospechas, no dictamina veracidad; `MATCHED_CANDIDATE` solo indica
  coincidencia léxica con fuentes.
- `dashboard.html` no se embebe en Qt (no hay PyQt6-WebEngine): se abre en el navegador; el
  panel nativo replica las vistas principales.
- La caché y los manifiestos no se versionan en Git (viven en `System/data/auditorias/`);
  solo el guardado explícito en `Documentales/<ep>/auditoria/` se versiona.