# Marketing Scorecard — resumen gráfico de campañas

> **v1.5.1.** Capa de análisis sobre los archivos reales de cada campaña (`CAMPANA.md`,
> `baseline_*.json`, `resultados/*.json` e informes). **No sustituye los informes
> Markdown**: los resume, los grafica y los versiona en un `scorecard.json` por campaña.

## 1. Qué resuelve

- Los informes Markdown cuentan la historia; el scorecard responde de un vistazo:
  ¿vamos bien?, ¿qué meta está en riesgo?, ¿qué pieza funciona?, ¿qué toca hacer?
- **Respeta la estructura existente:** la tabla `reports` de SQLite, la carpeta
  `Marketing/INFORMES/*.md`, la pestaña «Evaluaciones e informes IA» y los archivos de
  campaña no se modifican.
- **Nunca inventa cifras:** si un dato no está en los archivos, queda `null` y la
  interfaz muestra «sin dato» o «—».
- **Editable a mano** (resumen, veredicto, acción recomendada, meta y peso de cada
  objetivo) sin perder los cambios al regenerar.
- **Versionado** en Git local (`data/assets.git`) y cacheado en SQLite.

## 2. Archivos y esquema

Cada campaña vive en `Marketing/CAMPANA_EPxx_<NOMBRE>/`:

| Archivo | Origen | Uso |
|---|---|---|
| `CAMPANA.md` | Director | título, estado, inicio, ventana (7 días), presupuesto y bloque `## Objetivo` con las metas |
| `baseline_*.json` | Medición inicial | línea base previa a la campaña |
| `resultados/*.json` | Checkpoints (24 h, 48 h, 72 h, lanzamiento…) | progreso real |
| `scorecard.json` | Generado por System | resumen estructurado `meridiano.scorecard/1` (editable a mano) |

`scorecard.json` se guarda con esquema **`meridiano.scorecard/1`**:

| Campo | Contenido |
|---|---|
| `schema` | `"meridiano.scorecard/1"` |
| `generated_at` | marca de tiempo de la generación |
| `project_id` | `ep01`, `ep02`… |
| `campaign` | `episode`, `project_id`, `dir`, `title`, `project_title`, `doc`, `baseline_file`, `scorecard_file`, `status`, `start`, `end`, `window_hours`, `budget` |
| `latest` | último checkpoint con progreso: `label`, `captured_at`, `hours_from_start`, `window_pct`, `remaining_hours`, `kind` |
| `score` | `value` (0–100 o `null`), `band`, `n_goals`, `n_met`, `n_on_track`, `n_at_risk`, `n_missed`, `n_no_data` |
| `verdict` | `resumen`, `veredicto`, `accion_recomendada`, `fuente`, `fuente_md`, `fuente_id`, `manual` |
| `kpis` | vistas, impresiones, CTR, retención, duración media, suscriptores y delta, Shorts (vistas/likes), TikTok (seguidores/delta/vistas/likes), tráfico externo, Reddit/Quora/Spotify |
| `goals[]` | `id`, `label`, `kind` (`cumulative`/`rate`/`delta`), `unit`, `baseline`, `current`, `target`, `progress`, `projected`, `status`, `weight`, `benchmark`, `trend[]`, `manual` |
| `snapshots[]` | línea base y checkpoints normalizados (canal, video, shorts por pieza, TikTok, Reddit/Quora/Spotify, fuentes de tráfico) |
| `pieces` | `shorts[]`, `tiktok[]`, `best_short`, `worst_short` |
| `traffic` | `sources[]` (Sugeridos, Exploración, Búsqueda, Sitios externos…), `external_pct`, `target_external_pct` |
| `alerts[]` | `severity` (`alta`/`media`/`info`/`ok`), `id`, `text` |
| `benchmarks` | referencias orientativas por métrica |
| `manual` | ediciones manuales persistentes (ver §6) |
| `informes[]` | informes Markdown/SQLite del episodio que alimentan el veredicto |
| `source_files` | archivos leídos para construir el scorecard |

Ejemplo abreviado:

```json
{
  "schema": "meridiano.scorecard/1",
  "project_id": "ep01",
  "campaign": {"episode": "EP01", "dir": "Marketing/CAMPANA_EP01_EL_VIAJE_DEL_SILICIO",
               "window_hours": 168.0, "budget": "0 USD", "scorecard_file": "Marketing/CAMPANA_EP01_EL_VIAJE_DEL_SILICIO/scorecard.json"},
  "score": {"value": 61.6, "band": "en_curso", "n_goals": 6, "n_met": 1, "n_on_track": 2,
            "n_at_risk": 1, "n_missed": 2, "n_no_data": 0},
  "goals": [{"id": "vistas_video", "current": 133.0, "target": 150.0, "projected": 312.0,
             "status": "en_ritmo", "weight": 1.0, "progress": 0.8867}],
  "alerts": [{"severity": "alta", "id": "ctr_muy_bajo", "text": "CTR …"}],
  "manual": {}
}
```

## 3. Fuentes y extracción

### 3.1 `CAMPANA.md`

- Encabezado: título (`# `), estado (`**Estado:** ACTIVA`), inicio
  (`**Inicio:** 23-dic-2026 10:00 (America/Santiago)`), ventana (`## Objetivo (7 días)` →
  168 h) y presupuesto (`0 USD`).
- Metas: se lee **solo el bloque `## Objetivo…`** (no la bitácora ni tablas de
  resultados) y se reconocen las metas en español del canal:

| ID | Patrón de ejemplo | Tipo |
|---|---|---|
| `vistas_video` | «≥150 vistas en 7 días» | acumulada |
| `ctr` | «CTR ≥3.5 %» | tasa |
| `retencion` | «retención media ≥15 %» | tasa |
| `suscriptores` | «+17 suscriptores» (42→59) | incremento desde la base |
| `shorts_vistas` | «≥1,500 vistas acumuladas en Shorts» | acumulada |
| `tiktok_seguidores` | «+30 seguidores nuevos en TikTok» | incremento desde la base |
| `trafico_externo` | «≥8 % de tráfico externo» | tasa |

Acepta `≥`, `>=`, `+`, `1.500` y `1,500` como miles, y decimales con punto o coma. Si una
meta no está en el texto, no aparece (salvo que se añada a mano con *Editar*).

### 3.2 Línea base y checkpoints

Los JSON de cada episodio son heterogéneos (EP01 0h/24h/48h/72h, EP02
lanzamiento/24h, EP03 solo línea base). El normalizador acepta:

- `youtube_canal` (suscriptores, vistas/horas 7d).
- Bloque de video (`youtube_ep01`, `youtube_ep02`, cualquier dict anidado con `vistas`,
  `impresiones`, `ctr_pct`, `retencion_pct` o `duracion_media`, `external_pct`,
  `fuentes_pct`).
- `youtube_shorts` o `youtube_shorts_epXX`: piezas por ID (los IDs se canonizan sin `-`
  ni `_`), totales explícitos o sumados de las piezas; los títulos se fusionan entre
  checkpoints.
- `tiktok`: objeto o lista, con `seguidores`, `total_vistas`/`vistas`, `total_likes`,
  `videos[]`.
- `reddit`, `quora`, `spotify`: contadores informativos.
- Si falta `retencion_pct` pero hay `duracion_media` como `"12:45 (27%)"`, se deriva 27 %.
- El tráfico externo sale de `external_pct` o de `fuentes_pct.sitios_externos_apps`; las
  fuentes se traducen a etiquetas legibles (Sugeridos, Exploración, Búsqueda, Sitios
  externos…).
- Las horas desde el inicio se calculan con `capturado_en` y el inicio de la campaña; los
  snapshots se ordenan cronológicamente y se clasifican en `base`, `lanzamiento` o
  `checkpoint`.

### 3.3 Informes

- Se combinan los informes de SQLite (`reports`) y los `.md` de `Marketing/INFORMES/`,
  deduplicados y **filtrados por episodio** para evitar contaminación cruzada entre
  campañas.
- Del informe más reciente relevante se extraen resumen ejecutivo, veredicto y acción
  recomendada (o «conclusión»/«recomendación»), guardando `fuente_id` / `fuente_md`.
- Si no hay informe, el resumen y la acción se redactan a partir del score y de la
  primera alerta. Los informes Markdown nunca se reescriben.

## 4. Cálculo

### 4.1 Metas y estado

- **Acumuladas e incrementos:** `current` frente a `target`.
  - En incrementos (`suscriptores`, `tiktok_seguidores`) se compara la diferencia con la
    línea base (`baseline` → `current` = incremento).
  - `projected`: proyección lineal al final de la ventana (168 h). Con dos o más
    checkpoints se usa la velocidad del último tramo; con un solo checkpoint, la
    velocidad media desde la línea base; si el checkpoint ya está al final de la ventana
    o no hay base, se usa el valor actual.
- **Tasas** (`ctr`, `retencion`, `trafico_externo`): `projected` = valor actual.

| Estado | Condición |
|---|---|
| `cumplida` | `current ≥ target` |
| `en_ritmo` | no cumplida, pero `projected ≥ target` |
| `en_riesgo` | avance `≥ 50 %` o `projected ≥ 75 %` de la meta |
| `no_cumplida` | ni lo anterior |
| `sin_datos` | falta la meta, el dato actual o un checkpoint posterior a la base |

### 4.2 Score y bandas

El score es la media ponderada del avance acotado a `[0, 1]` por el peso de cada meta
(peso por defecto `1.0`, modificable a mano), en escala 0–100 con un decimal:

`score = 100 × Σ(peso × avance_acotado) / Σ(peso)`

Sin checkpoint posterior a la línea base el score es `null` y la banda `sin_datos`.

| Banda | Score |
|---|---|
| `fuerte` | ≥ 75 |
| `en_curso` | ≥ 55 |
| `en_riesgo` | ≥ 35 |
| `critica` | < 35 |
| `sin_datos` | sin score |

### 4.3 Referencias de industria (orientativas)

| Métrica | Referencia mostrada | Fuente |
|---|---|---|
| Vistas video largo (1.er mes) | 180 vistas | vidIQ 2026 |
| Vistas 1.er Short | 1.362 vistas | vidIQ 2026 |
| CTR documental | 3–5 % | Vaatik 2026 |
| Retención media | ≥ 15 % | Estrategia interna |
| Retención Shorts | 65–75 % | Industria |
| Suscriptores nuevos/mes | 10–100 | ContentStudio |

Son referencias para comparar, no promesas ni garantías: cada campaña se evalúa contra
las metas de su propio `CAMPANA.md`.

### 4.4 Alertas

Reglas derivadas de la estrategia del canal; se ordenan por severidad (`alta`, `media`,
`info`, `ok`):

| ID | Severidad | Condición |
|---|---|---|
| `sin_checkpoint` | info | aún no hay checkpoint posterior a la línea base |
| `ctr_muy_bajo` | alta | CTR < 2.0 %: probar una sola variable de empaquetado |
| `ctr_bajo_meta` | media | CTR por debajo de la meta de la campaña (3.5 % por defecto) |
| `retencion_baja` | alta | retención media < 15 % |
| `shorts_retencion_baja` | media | uno o más Shorts con retención < 50 % |
| `mejor_short` | ok | mejor Short por vistas: reforzar su formato |
| `externo_bajo` | media | tráfico externo por debajo de la meta (si existe) |
| `suscriptores` | media | meta de suscriptores en riesgo o no cumplida |
| `tiktok_seguidores` | media | meta de seguidores TikTok en riesgo o no cumplida |
| `shorts_vistas` | media | meta de vistas en Shorts en riesgo o no cumplida |

## 5. Pestaña Scorecard (interfaz)

Marketing pasa a tener cinco pestañas, con **Scorecard** en primer lugar:

`Scorecard · Cuentas conectadas · Redes sociales · Estrategia de contenido · Evaluaciones e informes IA`

- **Cabecera:** selector de campañas (permite ver cualquier `CAMPANA_EPxx` aunque no sea
  la del proyecto actual; si el proyecto no tiene campaña se muestra una tarjeta
  explicativa y el selector sigue disponible), botones **Regenerar**, **Editar** y
  **Abrir informe**.
- **Resumen:** veredicto del informe IA + anillo de score (`ScoreRing`) + chips de metas y
  severidad.
- **Alertas:** tarjetas con color según severidad.
- **KPIs:** mosaicos con valor, delta desde la línea base y referencia de industria.
- **Metas:** tabla con base, actual, meta, barras de avance, estado, proyección y peso;
  las metas editadas a mano llevan marca.
- **Embudo:** impresiones → vistas → retención → suscriptores.
- **Tendencia:** gráfico de líneas entre checkpoints con chips para elegir métrica
  (vistas, CTR, retención, suscriptores, Shorts, TikTok…).
- **Piezas:** barras horizontales de Shorts o TikTok (la mejor pieza se destaca).
- **Tráfico:** barras por fuente de tráfico con meta de externo.
- **Línea de tiempo:** checkpoints sobre la ventana de 7 días con las horas restantes.
- **Campañas del canal:** comparador con score y último checkpoint de cada
  `CAMPANA_EPxx`, con botón **Ver**.
- **Informes y fuentes:** accesos a los informes que alimentan el veredicto y archivos
  leídos.

Los widgets (`ScoreRing`, `KpiTile`, `Sparkline`, `Bar`, `FunnelWidget`, `TrendChart`,
`PiecesBars`, `TrafficBar`, `TimelineWidget`) se dibujan con `QPainter` y el tema oscuro
de MERIDIANO; los colores de estado son ámbar/verde/azul/rojo consistentes con el resto
de System.

## 6. Edición manual y regeneración

`scorecard.json` incluye un bloque `manual` que sobrevive a todas las regeneraciones:

```json
"manual": {
  "resumen": "texto libre",
  "veredicto": "texto libre",
  "accion_recomendada": "texto libre",
  "goals": {"ctr": {"target": 4.2, "weight": 2, "label": "CTR con miniatura B"}}
}
```

- **Editar** abre un diálogo con los tres textos y, por cada meta, meta numérica, peso
  (mayor que 0) y etiqueta. Los valores inválidos se rechazan.
- **Regenerar** relee `CAMPANA.md`, la línea base, los checkpoints y los informes;
  conserva `manual` si no se pasa uno nuevo. Enviar `manual={}` (o vaciarlo desde la
  interfaz) borra los overrides y vuelve a los valores automáticos.
- Cada guardado/regeneración **versiona** el `scorecard.json` anterior en Git local con
  mensajes como «Scorecard inicial», «Scorecard regenerado» o «Scorecard editado a mano».
- `scorecards` en SQLite es solo índice/caché del JSON; la fuente de verdad es el archivo
  de la campaña. La bandeja de OpenCode incluye los scorecards (JSON y sección
  «6. Scorecards de campaña»).

## 7. Capa MCP y bandeja

Herramientas nuevas (total 55):

| Herramienta | Qué hace |
|---|---|
| `list_campaigns()` | Lista las `CAMPANA_EPxx` detectadas con su proyecto, si tienen scorecard y score/banda en caché. |
| `get_scorecard(project_id, campaign_dir=None, rebuild=False)` | Devuelve el scorecard del proyecto (o de otra campaña con `campaign_dir`); `rebuild=True` lo regenera antes. Error si no hay campaña. |
| `rebuild_scorecard(project_id, campaign_dir=None)` | Regenera `scorecard.json` desde los archivos (conserva ediciones manuales) y lo versiona en Git. |
| `save_scorecard(project_id, manual=None, campaign_dir=None)` | Guarda ediciones manuales y regenera; `manual={}` borra overrides. |

- `get_project` añade `campaign` y un resumen `scorecard` (`rel_path`, `updated_at`,
  `score`, `band`).
- Bandeja: `opencode_inbox.json` incluye `scorecards`; `opencode_inbox.md` incluye
  `## 6. Scorecards de campaña`.
- Flujo sugerido: `list_campaigns` → `get_scorecard` → actuar sobre las alertas y metas
  en riesgo → si cambian los archivos, `rebuild_scorecard`; si el director dicta un
  veredicto o ajusta una meta, `save_scorecard`.

## 7.1 Exportar el scorecard (v1.5.1)

- **En la UI:** botón **Exportar** en la pestaña Scorecard → **PNG del panel** (captura del
  panel completo), **Informe PDF** o **Informe HTML**. Se guardan por defecto en
  `Marketing/INFORMES/scorecard_EPxx_<AAAAMMDD-HHMMSS>.{png,pdf,html}` y se versionan en Git local.
- **Por MCP:** `export_scorecard(project_id, format="pdf"|"html", campaign_dir=None,
  output_path=None, overwrite=False)`; el PNG se exporta desde la UI.
- **Contenido del informe:** cabecera de campaña, score y banda, resumen/veredicto/acción,
  metas con estado y peso, KPIs, alertas, piezas Shorts/TikTok, fuentes de tráfico y
  checkpoints; al pie, esquema, nº de archivos fuente y límites. No inventa cifras ni
  modifica los informes Markdown originales (`INFORMES/*.md`).
- **Pruebas:** `test_scorecard.py` (9) cubre HTML/PDF/PNG, versionado y `overwrite`;
  `test_ui_scorecard.py` (3) exporta PNG/PDF/HTML desde la pestaña; `test_mcp.py` prueba
  `export_scorecard` por stdio.

## 8. Límites honestos

- **Sin conexión a APIs:** las métricas deben existir en `baseline_*.json` o
  `resultados/*.json`; si faltan, quedan vacías. No hay scraping ni OAuth.
- **Proyección lineal simple:** sirve para ordenar prioridades, no para predecir campañas
  con estacionalidad o cambios de algoritmo.
- **Parser de metas en español:** cubre las fórmulas documentadas en §3.1; una redacción
  nueva puede requerir añadir el patrón o editar la meta a mano.
- **Benchmarks orientativos:** provienen de referencias públicas 2026 y de la estrategia
  interna; no son garantías.
- **Veredicto desde Markdown:** la extracción de resumen/veredicto/acción es heurística;
  el informe original siempre prevalece y se enlaza como fuente.
- **Redes secundarias:** Reddit, Quora y Spotify se muestran como contadores
  informativos, sin metas ni score.
- **Sin atribución económica:** el presupuesto se muestra como dato; no hay cálculo de
  ROI ni coste por hora.

## 9. Pruebas

- `tests/test_scorecard.py` (9 pruebas): parseo de metas de EP01–EP03, normalización de
  snapshots heterogéneos, evaluación de metas/score/alertas/veredicto, aislamiento de
  informes por episodio, overrides manuales, campaña sin checkpoint, validación del
  esquema y persistencia en servicio + Git + bandeja + borrado de overrides.
- `tests/test_ui_scorecard.py` (3 pruebas, `QT_QPA_PLATFORM=offscreen`): render del panel,
  widgets gráficos, cambio de métrica/piezas, diálogo de edición, salto a informes y
  proyecto sin campaña con selector.
- `tests/test_mcp.py`: flujo MCP real por stdio con `list_campaigns`, `get_scorecard`,
  `rebuild_scorecard`, `save_scorecard`, `export_scorecard` y `get_project.scorecard`.
- Captura reproducible: `scripts/capture_screenshots.py --mode demo` genera
  `docs/capturas/17_marketing_scorecard.png`.