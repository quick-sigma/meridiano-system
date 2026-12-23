# Preferencias de contenido — MERIDIANO (director: Jaime)

**Última actualización:** 22-dic-2026 · Fuente: conversación de diseño del canal y correcciones del director.
Este archivo es la referencia rápida de **qué quiere Jaime en el contenido**. Ante una duda editorial, se aplica esto; si hay conflicto con `Brand/TRATADO_DEL_CANAL.md`, se actualiza el tratado.

## Marca y tono
- **Canal:** **MERIDIANO** (al director le gusta el nombre). Lema: **«Preguntas específicas. Historias inmensas.»**
- **Documentales generales**, no solo de tecnología: ciencia, historia, tecnología, naturaleza, industria, arte… **No encasillar la marca en un dominio** (ni en el silicio). La identidad general vive en `Brand/`; el arte temático de cada episodio en `Documentales/<ep>/`.
- **Alta calidad, tono sereno, riguroso, curioso y cinematográfico.** Sin sensacionalismo, sin gritos, sin clickbait, sin humor forzado.
- **Voz:** «El Cronista» (barítono cálido, pausado ~120–125 palabras/min, español neutro latinoamericano; inglés neutro con la misma voz clonada). Nunca condescendiente.
- **Una pregunta muy específica por episodio**, formulable en una frase, respondida desde cero.
- **Cierre obligatorio:** «esta es una historia en desarrollo…» + avance del siguiente episodio.
- **Precisión conceptual:** **los procesadores no piensan.** Ejecutan instrucciones. Evitar antropomorfismos del tipo «máquina que piensa», «mente», «decide»; describir lo que realmente hace el hardware.

## Rigor
- 2–3 fuentes independientes por cifra relevante; `FUENTES.md` con URL, fecha y nivel de confianza.
- Distinguir **hechos verificados** de **claims de proveedores** (se narran como anuncios/claims).
- Lo no verificado se marca `[VERIFICAR]` en las notas del beat, nunca en el texto narrado.
- El contenido que ya está bien **se conserva**; las reestructuraciones no tiran contenido bueno.

## Estructura narrativa preferida
- **Pocos capítulos y largos** (no muchos capítulos cortos).
- Documental de procesadores (**1 h 10 min**), 3 capítulos:
  1. **Fabricación: de la arena al empaquetado** — 20 min.
  2. **Evolución de las arquitecturas + invención y evolución de la GPU** — 30 min.
  3. **La IA en el diseño de chips** — 20 min.
- Cada capítulo se divide internamente en **beats** (~110–150 palabras cada uno) con tiempo estimado.
- **Más directivas visuales:** cada beat lleva varias directivas concretas (plano, movimiento de cámara, gráfico animado, rótulo en pantalla, material real/stock con búsqueda, transición, sonido), no una sola línea genérica.
- Guion **TTS-ready**: números escritos en palabras, frases claras, pausas; `beats_es.json` para el pipeline y `tts_lexicon.json` para pronunciación de siglas/nombres extranjeros.

## Idioma
- **Español original** + **versión en inglés propia** (no traducción literal), con la misma voz clonada; subtítulos SRT/VTT en ambos.

## Imagen y video
- **Cuerpo del documental = material real**: clips de apoyo de YouTube (con crédito al creador; se consiguen con **BrowserOS neo**), archivo histórico, fotos de dominio público/Creative Commons, stock con licencia y gráficos/animaciones propios (FilmCraft, Remotion, SVG).
- **Prohibido usar imágenes o videos generados con IA dentro del documental.**
- **Imágenes con IA (Magnific) solo para marca y marketing**: miniaturas, banners, avatar, mascota, portadas.
- **Créditos siempre:** en pantalla, en la descripción y en `Creditos/REGISTRO_CREDITOS.csv` + `CREDITS.md` del episodio; comprobantes de licencia; citas TASL para imágenes; créditos de video con URL y timestamp; música registrada en `Musica/LICENCIAS.md`.
- **Mascota:** Pedernal (búho de pedernal oscuro, ojos ámbar, gafas de latón, bufanda ocre); es la cara de El Cronista. Mantener consistencia estricta.

## Música y sonido
- **Solo música sin copyright** (propias, CC0/dominio público, CC-BY con atribución, YouTube Audio Library/Pixabay verificados), instrumental y registrada antes de usarse.
- La biblioteca musical y de SFX es **reutilizable entre episodios**.
- Mezcla: voz ≈ −19 dBFS RMS; música bajo la voz ≤ −34 dBFS RMS (ducking 10–15 dB); master −17 a −19 LUFS; true peak < −1 dBFS.

## Activos, carpetas y reutilización
- Todo asset se busca con **BrowserOS neo** y se guarda en la estructura del canal (`Musica/`, `Videos/`, `Imagenes/`, `SFX/`, `Resources/`, `Creditos/`) con créditos y licencias, para **reutilizarlo** (música, plantillas, gráficos, SFX).
- Skills propias: `musica-sin-copyright`, `imagenes-gratis-atribucion`, `videos-apoyo-youtube`; helper `canal_cita.py` para guardar la cita TASL y registrar el asset.

## Temas e ideas (abiertos, no solo tecnología)
- El canal alterna dominios: historia, ciencia, naturaleza, industria, economía, arte…
- Ideas candidatas ya anotadas: acero inoxidable y por qué a veces sí se oxida; resonancia magnética; litio de las baterías; sincronización de relojes; libros de 800 páginas; aviones y fallos de motor; edad de los fósiles.
- Criterio de selección: debe poder formularse una **pregunta específica** y respondible en una frase concreta; si no, se descarta o se afila.

## Cómo dirigir el trabajo
- Jaime es el director: da correcciones concretas (estructura, tono, número de capítulos, directivas visuales) y espera que se apliquen de forma completa.
- Valora evidencia medida y entregables verificables; se separa la marca del episodio; se evita encasillar el canal.


## Cuidado del PC y temperatura (regla operativa, dic-2026)
- **Jaime pide trabajar de forma cuidadosa y conservadora con el hardware.** El 22-dic-2026 la generación de voz TTS llevó la **CPU a 94 °C** (paquete; núcleos 82–94 °C, límite 100 °C) y la **GPU a 83 °C** con 97 % de uso; el chipset a 82 °C. Hay que evitarlo.
- **Antes de cargas pesadas** (TTS, render, Blender, compilaciones): mirar temperaturas con `sensors` y `nvidia-smi --query-gpu=temperature.gpu,utilization.gpu,power.draw --format=csv,noheader`.
- **Modo conservador para TTS (Qwen3-TTS u otros):**
  - Pausar si GPU ≥ 72–74 °C **o** CPU (paquete) ≥ 82 °C; esperar a que baje a GPU ≤ 67 °C y CPU ≤ 75 °C antes de seguir.
  - Pausas fijas: ~2–3 s entre fragmentos y 6–8 s entre beats; fragmentos cortos (≤ 26–30 palabras).
  - Limitar hilos de CPU (`OMP_NUM_THREADS=2`, `MKL_NUM_THREADS=2`), ejecutar con `nice` y no lanzar bucles automáticos que reinicien procesos sin control.
  - Si en ~2–3 minutos no enfría, **detener y avisar** con las temperaturas medidas; no insistir.
- **Si Jaime dice que el PC va lento, caliente o “le estamos dando muy duro”: detener primero el proceso pesado, medir y reportar temperaturas; luego proponer cómo seguir.**
## Cobertura visual: NUNCA una pantalla vacía (regla operativa, 23-dic-2026)
- **Corrección del director:** en EP01 quedaron fases donde solo se veía el fondo obsidiana con subtítulos (p. ej., «en dos mil veinticinco China concentró…»). **Prohibido:** ninguna pantalla debe quedarse con el fondo desnudo; siempre tiene que haber algo en pantalla (animación propia, clip, imagen, tarjeta, gráfico o rótulo).
- **Regla de edición:** la cobertura visual debe ser **100 % del timeline**: cada beat se cubre completo desde su inicio hasta el inicio del siguiente beat (incluidos los huecos entre beats); las tarjetas cubren intro y transiciones de capítulo sin dejar huecos; el cierre cubre el final. Si el material real no alcanza, **extender la animación propia** (renderizarla a la duración exacta del tramo, con arranque suave y movimiento ambiental en la cola) antes que dejar fondo.
- **QA obligatorio:** muestrear el timeline cada ≤2 s y comprobar que no hay tramos >0,8 s con solo fondo (p. ej., medir cobertura de V3+V2 y/o detectar frames de fondo plano); revisar también los huecos entre beats y antes/después de las tarjetas.
- **Cargas largas (lección EP02, dic-2026):** renderizar animaciones propias con **1 worker** afinado (`taskset -c 2 nice -n 15`), `GFX_SS=1.0`, pequeña pausa por fotograma (`GFX_PACE_MS=8`) y vigilante térmico (pausa ≥89 °C, reanuda ≤84 °C): así se sostuvieron ~27–33 fps con CPU 63–89 °C. No compaginar TTS con render ni con otros procesos pesados. Los exports/mux que duren >10 min (p. ej. AAC + faststart) deben lanzarse **desacoplados** (`setsid nohup`) con log y verificación posterior; un timeout corto puede dejar el MP4 truncado.
