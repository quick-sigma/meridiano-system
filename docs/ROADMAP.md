# Roadmap y límites conocidos

> **v1.5.2 (atajos y velocidad en la previsualización):** reproductor con atajos de teclado (Espacio/K, ←/→ ±5 s, Shift+←/→ ±30 s, J/L ±10 s, M, +/− velocidad 0,5×–2× con indicador y 0 para 1×); **50 pruebas** en verde.
>
> **v1.5.1 (Scorecard exportable):** botón **Exportar** en la pestaña Scorecard (PNG del panel, PDF y HTML en `Marketing/INFORMES/`, versionados en Git local) + tool MCP `export_scorecard` (56 herramientas en total); 46 pruebas.
>
> **v1.5 (Marketing Scorecard):** pestaña Scorecard en Marketing con `scorecard.json` por campaña (`meridiano.scorecard/1`), score ponderado, metas con estado, referencias de industria, alertas, embudo, tendencia, piezas Shorts/TikTok, tráfico, línea de tiempo, comparador de campañas, edición manual persistente y 4 herramientas MCP nuevas (55 en total); 44 pruebas.
>
> **v1.4 (diseños visuales del guion):** editor de guion en pantalla dividida con selección de fragmentos, descripción visual, adjuntos de imagen/video versionados y exportación a la bandeja/MCP (51 herramientas) para que el modelo los lea asociados al trozo respectivo e implemente el diseño; 34 pruebas.
>
> **v1.3 (rendimiento):** perfilado + hilos para cargas (transacción única SQLite, ffprobe en paralelo, pestañas perezosas, formas de onda/pósters asíncronos) y binding de C (`_native.c` → `_native.so`) con benchmark reproducible en `docs/RENDIMIENTO.md`; 29 pruebas.

## Estado v1.0 (diciembre 2026)

Completado y verificado:

- Nivel superior **Proyectos** con miniaturas reales y estados; nivel superior **Memoria**.
- Secciones de proyecto con sidebar y pestañas: Contenido (5), Marketing (5 desde v1.5: Scorecard primero),
  Previsualización (visor + anotaciones), Comentarios y respuestas (7 vistas + editor).
- Indexación real del canal (4 episodios, 254–258 clips, 221 voces, 32 pistas de música,
  238 fuentes) y canal de demostración sintético autosuficiente.
- SQLite para estado + Git local (`assets.git`) para versionar y restaurar assets.
- Edición manual de metadatos, proyecto, documentos, marketing, memoria, anotaciones,
  respuestas y recuerdos; overrides persistentes.
- Bandeja de OpenCode en Markdown/JSON + memoria para OpenCode + CLI de assets.
- **v1.1:** servidor MCP local `meridiano-system` (43 herramientas, 3 recursos), 4 skills de
  OpenCode (incluida `iniciar-meridiano-system`), lanzador `scripts/start_system.py`, integración de
  `create-video` con System e instalador `scripts/install_opencode.py` (23 pruebas en verde).
- **v1.3:** rendimiento con hilos, pestañas perezosas, caché de ondas, binding de C y benchmark.
- **v1.4:** editor de guion con diseños visuales anclados a fragmentos, adjuntos de imagen/video,
  exportación a la bandeja y capa MCP ampliada a 51 herramientas (34 pruebas en verde).
- **v1.5:** Marketing Scorecard con `scorecard.json` por campaña, visualizaciones
  propias, edición manual persistente y capa MCP ampliada a 55 herramientas.
- **v1.5.1:** exportación del Scorecard a PNG/PDF/HTML desde la UI, PDF/HTML por MCP
  (`export_scorecard`) y versionado en Git local; **56 herramientas MCP** y 46 pruebas en verde.
- **v1.5.2:** atajos de teclado y velocidades 0,5×–2× en la previsualización; **50 pruebas** en verde.
- 50 pruebas automatizadas y capturas reproducibles.

## Próximos pasos sugeridos

1. **Reproducción y edición de audio/video más rica:** ✅ atajos de teclado y velocidades
   0,5×–2× (v1.5.2). Pendientes: salto fino ±1 s, captura de fotograma como miniatura de
   anotación y edición de audio/video.
2. **Versionado de assets grandes:** evaluar Git LFS o un backend content-addressed con
   umbral de tamaño, para que «Versionar todos los assets» sea práctico con videos de GB.
   Hoy Git guarda objetos completos y la interfaz avisa a partir de 150 MB.
3. **Automatización OpenCode ↔ System:** ✅ v1.1 con capa MCP (`meridiano-system`) y skills
   (`meridiano-system`, `meridiano-assets-git`, `meridiano-memoria`). Próximo paso: recursos MCP
   para documentos completos y suscripciones/notificaciones si el cliente lo soporta.
4. **Publicación real:** integración con YouTube Data API / TikTok Content Posting para
   publicar respuestas y piezas, manteniendo el modo actual de copiar y publicar manual.
5. **Biblioteca de versiones del proyecto:** vista global de todos los archivos versionados
   con diff de Markdown y restauración en lote.
6. **Visor PDF integrado** (hoy se abre con la aplicación del sistema) y descarga/caché de
   enlaces si el canal lo autoriza.
7. **Búsqueda global** (command palette) entre proyectos, fuentes, guiones y memoria.
8. **Exportación de informes** a PDF/HTML con la identidad visual de MERIDIANO.
9. **Multi-canal / multiidioma:** perfil de canal configurable y guiones EN con sus propias
   pestañas y métricas.
10. **Scorecard — ampliaciones:** ✅ exportación PNG/PDF/HTML (v1.5.1). Pendientes: importador
    CSV de checkpoints (YouTube Studio/TikTok), pruebas A/B de miniaturas, vistas por hora
    por pieza y coste en horas/ROI por campaña.

## Limitaciones honestas de la v1.0

- El Scorecard de marketing resume archivos locales (`CAMPANA.md`, línea base, checkpoints
  e informes): no consulta APIs de YouTube/TikTok; la proyección es lineal y los
  benchmarks son referencias orientativas. Lo que falta se muestra como «sin dato».
- No hay integración OAuth real con redes sociales: «Cuentas conectadas» es un registro de
  estado y enlaces; las respuestas se guardan para copiar/publicar.
- Las respuestas a comentarios de audiencia y las anotaciones no se envían solas a
  OpenCode: se exportan a la bandeja de texto/JSON.
- La extracción de publicaciones desde documentos puede requerir ajuste manual (todo es
  editable en «Redes sociales»).
- La sincronización con el canal es de solo lectura salvo al guardar documentos o adjuntar
  PDFs desde la propia app; los cambios externos se reflejan al pulsar Sincronizar.
- El rendimiento depende del sistema de archivos: en NTFS (HDD externo) la primera
  indexación tarda decenas de segundos; la caché de `ffprobe` y SQLite reducen las
  siguientes aperturas.
- El canal de demostración usa tonos en lugar de voces TTS reales; el canal real usa los
  WAV de Qwen3-TTS tal como están en disco.