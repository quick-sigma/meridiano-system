# Avisos de terceros

MERIDIANO System (código y diseño de interfaz) se distribuye bajo licencia MIT.
Este archivo acredita las dependencias y recursos de terceros incluidos en el repositorio.

## Fuentes tipográficas (SIL Open Font License 1.1)

- **Fraunces** — Copyright 2018 The Fraunces Project Authors (https://github.com/undercasetype/Fraunces).
  Archivo de licencia: `assets/fonts/OFL-Fraunces.txt`.
- **Inter** — Copyright 2016 The Inter Project Authors (https://github.com/rsms/inter).
  Archivo de licencia: `assets/fonts/OFL-Inter.txt`.

Ambas familias se usan conforme al Tratado del Canal (display + texto).

## Bibliotecas de software

- **PyQt6** (Riverbank Computing) — GPL v3 / licencia comercial de Riverbank. El proyecto usa PyQt6 como dependencia del entorno; quien redistribuya el binario debe cumplir su licencia.
- **Qt 6** (The Qt Company) — LGPL v3 / GPL v3.
- **Python-Markdown** (Waylan limberg y colaboradores) — BSD 3-Clause.
- **Pillow** (uso solo para generar el canal de demostración y capturas) — HPND.
- **pytest** (uso solo en desarrollo) — MIT.
- **MCP Python SDK** (`mcp`, uso en la capa MCP local) — MIT.

## Iconografía

Los iconos de `system_app/icons.py` son trazos SVG propios inspirados en el lenguaje
lineal de proyectos como Lucide (https://lucide.dev, licencia ISC/MIT). No se copiaron
archivos binarios ni paquetes de iconos.

## Contenido del canal de demostración

Todo `demo_data/Canal/` (portadas, videos, voces sintéticas de ejemplo, música ambiental,
textos, PDFs y campañas) es contenido sintético original generado por `demo_data/build_demo.py`
para este repositorio. Puede reutilizarse libremente como ejemplo (CC0 1.0).

## Marca MERIDIANO y assets del canal real

Las imágenes de `assets/brand/` (avatar de MERIDIANO, referencia de Pedernal y banner)
provienen del canal MERIDIANO del director del proyecto y se incluyen como parte del
portafolio. Los assets reales del canal (videos, música, fuentes, miniaturas de episodios)
no se incluyen en el repositorio: viven en la carpeta `Canal/` del equipo y se enlazan
en tiempo de ejecución.