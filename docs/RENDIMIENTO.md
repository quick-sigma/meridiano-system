# Rendimiento: perfilado, hilos y binding de C

**Versión:** v1.3 (diciembre 2026) · **Objetivo:** reducir bloqueos del hilo de interfaz y
acelerar la sincronización, las formas de onda y la apertura de proyectos.

## 1. Entorno de medición

- Linux Mint, Python 3.12.3, PyQt6 6.12 / Qt 6.12, gcc 13.3.0.
- Código y datos de prueba en NVMe local (`/tmp`), para aislar el rendimiento del código
  del cuello de botella histórico del NTFS externo.
- Canal de demostración del repositorio (3 proyectos, 8 clips de video, 9 clips de voz,
  4 pistas de música, 11 fuentes).
- `scripts/benchmark_system.py` (mediana de 3 ejecuciones para sincronización/UI; 5 para C).
- Línea base: commit `060d1e0` (v1.2) sin estas optimizaciones, ejecutada en el mismo
  equipo con el mismo script de medición.

## 2. Cuellos de botella encontrados (antes)

| # | Dónde | Qué pasaba | Coste observado |
|---|---|---|---|
| 1 | `Store` / `sync_channel` | Una conexión y un `commit` SQLite por proyecto y categoría (≈15 commits por sincronización). En NTFS cada commit pesa cientos de ms. | ~80 % del tiempo de sincronización con caché |
| 2 | `ingest.py` | `ffprobe` se lanzaba en un pool por proyecto, de forma secuencial entre episodios. | Sondeo repetido y poco paralelo |
| 3 | `ContentSection.__init__` | Construía las 5 vistas (listas, reproductores, guion Markdown completo) al abrir el proyecto, aunque el director solo mirara una pestaña. | ~0,8–1,4 s por apertura |
| 4 | `VideoPlayer.__init__` | Crear `QMediaPlayer`/`QGraphicsVideoItem` la primera vez bloquea ~0,33 s el clic de apertura. | 0,33 s en el hilo GUI |
| 5 | `AudioPlayer.load` → `compute_peaks` | La forma de onda se calculaba en el hilo GUI: decodificación ffmpeg + bucle Python sobre millones de muestras. | ~0,36 s de Python puro + decodificación |
| 6 | `ClipView._build_detail` → `clip_poster` | `ffmpeg` síncrono en el hilo GUI para extraer el póster si no estaba en caché. | 0,1–1 s por clip nuevo |
| 7 | `paths.resolve_data_dir` | Hacía `mkdir` incluso en `--status`/`--dry-run`; en NTFS saturado podía bloquear. | Bloqueos intermitentes |

## 3. Optimizaciones implementadas

### 3.1. Hilos para cargas

- **Sincronización en segundo plano** (ya existía `BootstrapWorker`/`SyncWorker` en
  `QThread`) ahora con:
  - **precalentamiento compartido de `ffprobe`** (`_prewarm_probe_cache`): recolecta todos
    los videos y audios del canal y sondea solo los nuevos/modificados en un
    `ThreadPoolExecutor` (hasta 8 hilos) usando la caché `(mtime_ns, size)`.
  - **una única transacción SQLite** (`Store.apply_sync`) para proyectos + assets de todas
    las categorías, conservando overrides y limpiando obsoletos.
- **Pestañas perezosas** (`ContentSection`): solo se construye la pestaña activa; Voz,
  Música, Papers y Guión se crean la primera vez que se abren.
- **Reproductor de video diferido** (`QTimer.singleShot(0, _mount_player)`): el clic pinta
  la ficha y el título del clip al instante; el `QMediaPlayer` se monta en el siguiente
  ciclo del event loop. Un token de detalle invalida montajes pendientes si se cambia de
  clip o de sección.
- **Formas de onda asíncronas** (`AudioPlayer.load(..., async_peaks=True)`): el cálculo se
  ejecuta en `QThreadPool` (`system_app/async_tasks.py`, máximo 4 hilos) y el resultado
  vuelve al hilo GUI mediante señales encoladas. Mientras tanto se muestra una onda
  esqueleto; si la pista cambia, el token de carga descarta resultados viejos.
- **Caché en disco de envolventes** (`data/cache/waveforms/*.json`): clave = ruta + mtime +
  tamaño + buckets; una segunda escucha es instantánea.
- **Pósters de video asíncronos** (`poster.py` + `run_async`): si el póster no está en
  caché se muestra la miniatura del proyecto y se extrae con ffmpeg en segundo plano.
- **Cierre seguro**: callbacks comprueban tokens y capturan `RuntimeError` si el widget ya
  fue destruido.

### 3.2. Binding de C (`system_app/_native.c` → `_native.so` vía ctypes)

- `meridiano_waveform_peaks_s16(samples, n, channels, buckets, out, top)`: recorre las
  muestras PCM s16 una vez, calcula el pico absoluto por bucket y normaliza a 0..1.
- `meridiano_rms_s16(samples, n)`: RMS para diagnósticos.
- **Compilación:** `scripts/build_native.py` (gcc `-O3 -march=native -fPIC -shared`, con
  reintento sin `-march=native`). `system_app/native.py` compila automáticamente si el
  `.so` no existe o está desactualizado. Si no hay compilador, usa
  `waveform_peaks_python` (misma semántica, verificado por tests).
- El binario `.so` no se versiona (`.gitignore`); el código C y el constructor sí.

```bash
python3 scripts/build_native.py            # compila o recompila si cambió el .c
python3 scripts/build_native.py --force
```

### 3.3. Correcciones de depuración

- `resolve_data_dir()` ya no crea directorios: `--status`/`--dry-run`/`--stop` y las lecturas
  no escriben en disco (evita bloqueos en NTFS lento).
- `WaveformWidget.set_loading(True)` limpia la onda anterior (no muestra la pista previa
  mientras carga la nueva).
- `start_system.py` detecta instancias por `--data-dir`/modo, no confunde la app real con
  pruebas o demo.
- Las tareas asíncronas se mantienen vivas en un registro activo hasta su entrega y se
  eliminan al terminar (sin fugas de `QRunnable`/señales).

## 4. Resultados medidos

### 4.1. Sincronización del canal (demo, NVMe)

| Escenario | Antes (v1.2) | Después (v1.3) | Mejora |
|---|---:|---:|---:|
| Sincronización fría (incluye `ffprobe` de medios nuevos) | 1,126 s | **0,264 s** (0,260–0,282) | **~4,3×** |
| Sincronización con caché (arranque recurrente) | 0,344 s | **0,033 s** (0,030–0,037) | **~10,5×** |
| Commits SQLite por sincronización | 15 | **1** | 15× menos |

> En la primera medición de la sesión la base dio 0,772 s / 0,174 s; hay variación por
> caché de páginas y carga del equipo, pero la mejora se mantiene en todos los muestreos.
> En NTFS el ahorro es mayor porque cada `commit` evitado cuesta cientos de milisegundos.

### 4.2. Apertura de proyecto en la interfaz (demo, offscreen)

| Métrica | Antes (v1.2) | Después (v1.3) | Mejora |
|---|---:|---:|---:|
| `open_project()` retorna (clic) | 1,415 s | **0,176 s** | **~8,0×** |
| `open_project()` + reproductor montado y tareas de fondo listas | 1,415 s | **0,273–0,569 s** | **2,5–5,2×** |
| Reapertura del mismo proyecto | 0,921 s | ~0,25–0,40 s | ~2,3–3,7× |
| Construcción de pestaña Voz (perezosa) | — | 90–103 ms | solo al abrirla |
| Construcción de pestaña Música (perezosa) | — | 95–180 ms | solo al abrirla |
| Construcción de pestaña Papers (perezosa) | — | 100–212 ms | solo al abrirla |
| Construcción de pestaña Guión (Markdown completo) | — | 67–71 ms | solo al abrirla |
| Espera de forma de onda (tarea en hilo) | 0 ms de UI, pero ~360 ms bloqueado | 25–60 ms en hilo sin bloquear | UI libre |

La pestaña activa al abrir el proyecto se pinta de inmediato; el coste del reproductor
(`QMediaPlayer`) se desplaza al siguiente ciclo del event loop y las pestañas restantes
solo se pagan cuando el director entra en ellas.

### 4.3. Forma de onda: Python vs C

Sobre 4 400 000 muestras s16 (8,8 MB, ~9 min a 8 kHz), 150 buckets:

| Implementación | Tiempo | Notas |
|---|---:|---|
| Python puro (`waveform_peaks_python`) | **366 ms** | Bucle por muestra en Python |
| C vía ctypes (`waveform_peaks_s16`) | **2,0 ms** (mediana; 4–18 ms en frío) | Incluye copia a buffer C; `-O3 -march=native` |
| Aceleración | **~180×** (rango observado 26–183×) | Resultados idénticos (`equal=True`, error < 1e-12) |

La decodificación de MP3 con `ffmpeg` sigue siendo necesaria para formatos comprimidos,
pero ocurre en un hilo y su resultado se cachea; los WAV PCM se leen y procesan directo.

## 5. Cómo reproducir

```bash
cd System
.venv/bin/python scripts/build_native.py --force
.venv/bin/python scripts/benchmark_system.py            # resumen
.venv/bin/python scripts/benchmark_system.py --json     # datos completos
.venv/bin/python -m pytest -q                          # 29 pruebas
```

El benchmark no toca `data/` real: usa el canal demo y directorios temporales en `/tmp`.

## 6. Límites honestos

- La inicialización del backend multimedia de Qt (`QMediaPlayer`/FFmpeg) cuesta ~0,3 s la
  primera vez en el proceso; se difiere para no bloquear el clic, no se elimina.
- `QMediaPlayer.setSource()` y el primer `AudioPlayer` pueden costar ~0,1–0,3 s en el hilo
  GUI la primera vez que se abre Voz/Música; las siguientes selecciones son rápidas.
- El binding C acelera el cálculo de la envolvente, no el sondeo `ffprobe`/`ffmpeg` (que
  depende de procesos externos y del disco).
- En el disco externo NTFS (FUSE) la escritura sigue siendo lenta por hardware/driver; por
  eso las optimizaciones evitan commits y escrituras innecesarias, y la caché de ondas vive
  en `data/cache/`.
- Las pruebas de rendimiento son orientativas y dependen de la carga del equipo; los tests
  automáticos validan corrección (C vs Python, caché, `apply_sync`, hilos), no umbrales de
  tiempo.