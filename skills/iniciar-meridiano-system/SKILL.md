---
name: iniciar-meridiano-system
description: Iniciar, comprobar o cerrar la interfaz de escritorio MERIDIANO System (PyQt6) con scripts/start_system.py, verificando intérprete con PyQt6, pantalla, espacio libre, log y ventana. Usar cuando el director pida «abre System», «inicia el sistema», «arranca la interfaz», «¿está abierto System?» o «cierra System».
---

# iniciar-meridiano-system — arrancar la interfaz de MERIDIANO System

System es la aplicación de escritorio del canal (`Canal/System`, PyQt6 + SQLite + Git local).
Este flujo la abre de forma verificable y sin dejar procesos duplicados ni errores silenciosos.

## Cuándo usarla

- «Abre System», «inicia el sistema», «arranca la interfaz», «abre el estudio».
- «¿Está abierto System?», «cierra System».
- Después de instalar dependencias, limpiar disco o cambiar la configuración, para comprobar
  que la interfaz arranca de verdad.

## Comando principal

```bash
cd /media/pyramidbuilder/AlmacenamientoPrincipal/Canal/System
python3 scripts/start_system.py --status   # 1) ¿ya está abierta?
python3 scripts/start_system.py            # 2) iniciar canal real
# o
python3 scripts/start_system.py --demo     #    iniciar con el canal de demostración
```

`scripts/start_system.py` solo usa la biblioteca estándar de Python 3; por eso puede
ejecutarse con `python3` del sistema aunque PyQt6 viva en otro entorno. Él mismo busca un
intérprete con `PyQt6` y `markdown` (`--python`, `MERIDIANO_PYTHON`, `.venv/bin/python`,
`~/.venvs/system/bin/python`, `sys.executable`, `python3`).

### Opciones útiles

| Opción | Efecto |
|---|---|
| `--status` | Muestra `RUNNING pid=…` o `STOPPED` (no lanza nada). |
| `--stop` | Cierra limpiamente la instancia de System (SIGTERM y, si no responde, SIGKILL). |
| `--dry-run` | Muestra intérprete, canal, datos, log, pantalla y espacio libre sin iniciar. |
| `--demo` | Usa `demo_data/Canal` y `data_demo/`. |
| `--canal RUTA` / `--data-dir RUTA` | Fuerzan canal o directorio de datos. |
| `--wait N` | Segundos máximos para verificar el arranque (def. 20). |
| `--min-free-mb N` | Espacio libre mínimo exigido en `/` en MB (def. 1024). |
| `--python RUTA` | Fuerza el intérprete con PyQt6. |

## Flujo paso a paso para el agente

1. **Comprobar estado** con `--status`.
   - Si responde `RUNNING pid=…`, **no lances otra instancia**: informa al director que ya
     está abierta (PID y log) y sigue con lo que pidió.
2. **Iniciar** con `python3 scripts/start_system.py` (canal real) o `--demo`.
   - Éxito esperado:
     ```text
     STARTED pid=2368559 modo=canal real ventana=si canal=… datos=… log=…
     ```
   - El script lanza `main.py` desacoplado (`start_new_session=True`), guarda el PID en
     `<datos>/system_ui.pid` y el log en `<datos>/logs/system_ui.log`.
   - Verifica que el proceso siga vivo y, si existe `wmctrl`, que aparezca la ventana
     `MERIDIANO System · Estudio de contenido`.
3. **Si falla**, lee el error y el final del log (`<datos>/logs/system_ui.log`) y actúa:

   | Mensaje | Causa / solución |
   |---|---|
   | `no se encontró un intérprete con PyQt6` | Instala dependencias: `.venv/bin/pip install -r requirements.txt` o usa `--python /home/pyramidbuilder/.venvs/system/bin/python`. |
   | `no hay sesión gráfica` | Ejecutar desde la sesión de escritorio local (DISPLAY=:0, XAUTHORITY=~/.Xauthority) o pedir al director que abra sesión gráfica. No usar `--demo` como excusa. |
   | `poco espacio libre en /` | Bajar temporalmente `--min-free-mb` solo si es seguro, o liberar espacio primero; no iniciar si `/` está al 100 %. |
   | `System terminó al arrancar (código N)` | El log muestra la traza Python/Qt. No reintentar en bucle: corregir la causa (dependencia, ruta, base de datos bloqueada). |
   | `NOTA: … wmctrl no detectó la ventana` | El proceso está vivo; espera unos segundos y comprueba con `--status` o `wmctrl -l`. |

4. **Tras arrancar**, si el director lo pidió o es parte del trabajo, consulta el estado con
   la capa MCP (`overview` / `inbox`) y continúa el flujo de la skill `meridiano-system`.
   No cierres la interfaz salvo que el director lo pida o sea necesario para resolver un error.
5. **Cerrar** (solo si lo piden): `python3 scripts/start_system.py --stop` y confirma con
   `--status` → `STOPPED`.

## Reglas y cuidados

- **No dupliques instancias**: si `--status` dice `RUNNING`, no lances otra.
- **No uses `--stop` a la ligera**: el director puede estar usando la interfaz; si hay dudas,
  pregunta. Nunca mates procesos de System de otros proyectos/agentes.
- Antes de cargas pesadas (primera indexación, TTS, render), recuerda la regla térmica y de
  disco: si `/` tiene poco espacio o la CPU/GPU está caliente, avisa y prioriza liberar o
  enfriar. La interfaz en sí es ligera; la primera indexación con `ffprobe` puede tardar.
- Si el canal no está en `Canal/System`, el script cae en modo demo; indícalo claramente.
- No edites `system_ui.pid` ni `system_ui.log` a mano.

## Archivos relacionados

- `scripts/start_system.py` — lanzador verificable (status/stop/dry-run).
- `main.py` / `run.sh` — entrypoint y lanzador simple de la app.
- `data/logs/system_ui.log` (o `data_demo/logs/system_ui.log`) — log de la última ejecución.
- `docs/MCP.md` y skills `meridiano-system`, `meridiano-assets-git`, `meridiano-memoria`.