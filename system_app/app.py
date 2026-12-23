"""Punto de entrada de MERIDIANO System (PyQt6)."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor, QFont, QIcon, QPalette
from PyQt6.QtWidgets import QApplication

from . import theme
from .icons import icon, pixmap
from .paths import make_dirs, resolve_channel_root, resolve_data_dir
from .ui.main_window import MainWindow


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="meridiano-system", description="MERIDIANO System — estudio de contenido (PyQt6 + SQLite + Git local)")
    parser.add_argument("--demo", action="store_true", help="Usar el canal de demostración incluido en demo_data/Canal")
    parser.add_argument("--canal", metavar="RUTA", help="Forzar la carpeta del canal (por defecto se autodetecta Canal/ o demo_data/Canal)")
    parser.add_argument("--data-dir", metavar="RUTA", help="Directorio de datos locales (SQLite, assets.git, exportaciones)")
    parser.add_argument("--version", action="store_true", help="Mostrar versión y salir")
    return parser.parse_args(argv)


def build_application(argv: list[str] | None = None) -> tuple[QApplication, argparse.Namespace]:
    args = parse_args(list(sys.argv[1:] if argv is None else argv))
    app = QApplication.instance() or QApplication(sys.argv[:1])
    app.setApplicationName("MERIDIANO System")
    app.setApplicationDisplayName("MERIDIANO System")
    app.setOrganizationName("MERIDIANO")
    theme.load_fonts()
    app.setFont(theme.font(13))
    pal = QPalette()
    pal.setColor(QPalette.ColorRole.Window, QColor(theme.BG))
    pal.setColor(QPalette.ColorRole.WindowText, QColor(theme.TEXT))
    pal.setColor(QPalette.ColorRole.Base, QColor(theme.BG_DEEP))
    pal.setColor(QPalette.ColorRole.AlternateBase, QColor(theme.PANEL_2))
    pal.setColor(QPalette.ColorRole.Text, QColor(theme.TEXT))
    pal.setColor(QPalette.ColorRole.Button, QColor(theme.PANEL_2))
    pal.setColor(QPalette.ColorRole.ButtonText, QColor(theme.TEXT))
    pal.setColor(QPalette.ColorRole.ToolTipBase, QColor(theme.PANEL_3))
    pal.setColor(QPalette.ColorRole.ToolTipText, QColor(theme.TEXT))
    pal.setColor(QPalette.ColorRole.PlaceholderText, QColor(theme.FAINT))
    pal.setColor(QPalette.ColorRole.Highlight, QColor(theme.COPPER))
    pal.setColor(QPalette.ColorRole.HighlightedText, QColor(theme.TEXT))
    pal.setColor(QPalette.ColorRole.BrightText, QColor(theme.AMBER_BRIGHT))
    app.setPalette(pal)
    app.setStyleSheet(theme.build_qss())
    app.setWindowIcon(QIcon(pixmap("layers", theme.AMBER, 64)))
    return app, args


def main(argv: list[str] | None = None) -> int:
    app, args = build_application(argv)
    if args.version:
        print("MERIDIANO System 1.0.0")
        return 0
    channel_root, is_demo = resolve_channel_root(args.canal, force_demo=args.demo)
    data_dir = resolve_data_dir(channel_root, is_demo, args.data_dir)
    make_dirs(data_dir)
    win = MainWindow(channel_root, data_dir, is_demo)
    win.center()
    win.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())