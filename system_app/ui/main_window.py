"""Ventana principal, navegación superior (Proyectos / Memoria), carga y sincronización."""
from __future__ import annotations

import sys
from pathlib import Path

from PyQt6.QtCore import QRectF, QSize, Qt, QThread, QTimer, QUrl, pyqtSignal
from PyQt6.QtGui import QColor, QDesktopServices, QFont, QGuiApplication, QPainter, QPen, QPixmap
from PyQt6.QtWidgets import (
    QApplication, QFrame, QHBoxLayout, QLabel, QProgressBar, QStackedWidget, QToolButton,
    QVBoxLayout, QWidget,
)

from .. import theme
from ..db import Store
from ..ingest import sync_channel
from ..paths import make_dirs
from ..service import service_bootstrap
from ..widgets import MarkdownView, Toast, badge, eyebrow, icon_button, icon, make_button, pixmap
from .home import HomePage
from .memory import MemoryPage
from .project import ProjectPage
from ..dialogs import BaseDialog


class BootstrapWorker(QThread):
    progress = pyqtSignal(str)
    finishedOk = pyqtSignal(object)
    failed = pyqtSignal(str)

    def __init__(self, channel_root: Path, data_dir: Path, is_demo: bool, parent=None):
        super().__init__(parent)
        self.channel_root = Path(channel_root)
        self.data_dir = Path(data_dir)
        self.is_demo = is_demo

    def run(self) -> None:
        try:
            self.progress.emit("Abriendo base de datos SQLite…")
            store = Store(self.data_dir)
            counts = sync_channel(store, self.channel_root, self.data_dir, self.progress.emit)
            self.progress.emit("Preparando memorias y bandeja de OpenCode…")
            service = service_bootstrap(store, self.channel_root, self.data_dir, self.is_demo)
            self.finishedOk.emit({"store": store, "service": service, "counts": counts})
        except Exception as exc:  # pragma: no cover - reportado en UI
            self.failed.emit(f"{type(exc).__name__}: {exc}")


class SyncWorker(QThread):
    finishedOk = pyqtSignal(object)
    failed = pyqtSignal(str)

    def __init__(self, service, parent=None):
        super().__init__(parent)
        self.service = service

    def run(self) -> None:
        try:
            counts = sync_channel(self.service.store, self.service.root, self.service.data_dir)
            self.service.export_inbox()
            self.finishedOk.emit(counts)
        except Exception as exc:
            self.failed.emit(f"{type(exc).__name__}: {exc}")


class MeridianMark(QWidget):
    """Marca vectorial propia: esfera-meridiano con chispa ámbar."""
    def __init__(self, size: int = 42, parent=None):
        super().__init__(parent)
        self.setFixedSize(size, size)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        s = self.width()
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#131C25"))
        p.drawEllipse(1, 1, s - 2, s - 2)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor(theme.AMBER), 1.6))
        p.drawEllipse(QRectF(6.5, 6.5, s - 13, s - 13))
        pen = QPen(QColor(242, 234, 223, 170), 1.3)
        p.setPen(pen)
        p.drawEllipse(QRectF(s * 0.28, 6, s * 0.44, s - 12))
        p.drawLine(int(s / 2), 6, int(s / 2), s - 6)
        p.drawLine(6, int(s / 2), s - 6, int(s / 2))
        p.setPen(QPen(QColor(theme.AMBER_BRIGHT), 1.4))
        p.drawArc(13, int(s * 0.28), s - 26, int(s * 0.44), 0, 180 * 16)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(theme.AMBER_BRIGHT))
        p.drawEllipse(QRectF(s * 0.62, s * 0.24, 5, 5))
        p.end()


class RailButton(QToolButton):
    def __init__(self, icon_name: str, text: str, parent=None):
        super().__init__(parent)
        self._icon_name = icon_name
        self.setText(text)
        self.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
        self.setCheckable(True)
        self.setFixedSize(64, 60)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setIconSize(QSize(21, 21))
        self.setFont(theme.font(9.5, QFont.Weight.DemiBold))
        self.setStyleSheet(
            f"QToolButton {{ color:{theme.MUTED}; background:transparent; border:1px solid transparent; border-radius:12px; padding:5px 2px 3px 2px; }}"
            f"QToolButton:hover {{ color:{theme.TEXT}; background:{theme.PANEL_2}; }}"
            f"QToolButton:checked {{ color:{theme.AMBER_BRIGHT}; background:rgba(244,166,58,0.11); border:1px solid rgba(244,166,58,0.28); }}"
        )
        self.set_active(False)

    def set_active(self, active: bool) -> None:
        self.setChecked(active)
        self.setIcon(icon(self._icon_name, theme.AMBER_BRIGHT if active else theme.MUTED, 21))


class LoadingPage(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.setSpacing(12)
        mark = MeridianMark(64)
        lay.addWidget(mark, 0, Qt.AlignmentFlag.AlignHCenter)
        er = eyebrow("MERIDIANO · SYSTEM")
        er.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(er)
        title = QLabel("Preparando el estudio")
        title.setFont(theme.display_font(34, QFont.Weight.DemiBold))
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(title)
        self.msg = QLabel("Indexando clips, voz, música, fuentes y memoria…")
        self.msg.setStyleSheet(f"color:{theme.MUTED}; font-size:13px;")
        self.msg.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(self.msg)
        self.bar = QProgressBar()
        self.bar.setRange(0, 0)
        self.bar.setFixedWidth(300)
        self.bar.setFixedHeight(6)
        lay.addSpacing(6)
        lay.addWidget(self.bar, 0, Qt.AlignmentFlag.AlignHCenter)
        foot = QLabel("La primera vez se analizan los videos con ffprobe y se guarda la caché; las siguientes aperturas son rápidas.")
        foot.setAlignment(Qt.AlignmentFlag.AlignCenter)
        foot.setWordWrap(True)
        foot.setMaximumWidth(520)
        foot.setStyleSheet(f"color:{theme.FAINT}; font-size:11.5px;")
        lay.addSpacing(6)
        lay.addWidget(foot, 0, Qt.AlignmentFlag.AlignHCenter)

    def set_message(self, text: str) -> None:
        self.msg.setText(text)


class InboxDialog(BaseDialog):
    def __init__(self, parent, service, counts: dict):
        super().__init__(parent, "Bandeja de OpenCode", "Comunicación e instrucciones en texto plano para que OpenCode lea y ejecute los cambios.", 860, 760)
        self.service = service
        service.export_inbox()
        path = service.exports_dir / "opencode_inbox.md"
        text = path.read_text(encoding="utf-8") if path.exists() else "_Sin bandeja generada._"
        info = QFrame()
        info.setProperty("role", "notice")
        il = QHBoxLayout(info)
        il.setContentsMargins(12, 9, 10, 9)
        il.setSpacing(8)
        p = QLabel(str(path))
        p.setStyleSheet(f"color:{theme.AMBER_BRIGHT}; font-size:11px;")
        p.setFont(theme.font(11, QFont.Weight.Medium, "DejaVu Sans Mono"))
        p.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        il.addWidget(p, 1)
        cb = make_button("Copiar", "copy", "ghost", color=theme.AMBER_BRIGHT, icon_size=13, on_click=lambda: self._copy(text))
        cb.setStyleSheet("QPushButton { padding:4px 8px; font-size:11px; }")
        il.addWidget(cb)
        self.body.addWidget(info)
        counts_lbl = QLabel(f"{counts.get('comentarios', 0)} comentarios abiertos · {counts.get('anotaciones', 0)} anotaciones abiertas · "
                            f"{counts.get('redes', 0)} respuestas pendientes · {counts.get('memorias', 0)} memorias")
        counts_lbl.setStyleSheet(f"color:{theme.MUTED}; font-size:11.5px;")
        self.body.addWidget(counts_lbl)
        self.view = MarkdownView(padding=18)
        self.view.set_markdown(text)
        self.body.addWidget(self.view, 1)
        self.footer.addWidget(make_button("Abrir carpeta de exportaciones", "folder", "outline", color=theme.MUTED, icon_size=14,
                                          on_click=lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(service.exports_dir)))))
        self.footer.addStretch(1)
        self.footer.addWidget(make_button("Cerrar", "check", "primary", color="#1A1206", icon_size=14, on_click=self.accept))

    def _copy(self, text: str) -> None:
        QGuiApplication.clipboard().setText(text)
        Toast.show(self, "Bandeja copiada al portapapeles")


class MainWindow(QWidget):
    def __init__(self, channel_root: Path, data_dir: Path, is_demo: bool, preloaded_service=None, parent=None):
        super().__init__(parent)
        self.channel_root = Path(channel_root)
        self.data_dir = Path(data_dir)
        self.is_demo = is_demo
        self.service = preloaded_service
        self.store = preloaded_service.store if preloaded_service else None
        self._threads: list[QThread] = []
        self._project_page: ProjectPage | None = None
        self._mem_refreshed_once = False
        self.setWindowTitle("MERIDIANO System · Estudio de contenido")
        self.setMinimumSize(1280, 820)
        self.resize(1600, 990)
        self._build_shell()
        if preloaded_service is not None:
            self._after_boot(preloaded_service)
        else:
            self._start_bootstrap()

    # ------------------------------------------------------------------ shell
    def _build_shell(self) -> None:
        root = QHBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        self.rail = QFrame()
        self.rail.setProperty("role", "rail")
        self.rail.setFixedWidth(80)
        rl = QVBoxLayout(self.rail)
        rl.setContentsMargins(8, 14, 8, 12)
        rl.setSpacing(8)
        rl.addWidget(MeridianMark(40), 0, Qt.AlignmentFlag.AlignHCenter)
        rl.addSpacing(10)
        self.nav_projects = RailButton("grid", "Proyectos")
        self.nav_projects.clicked.connect(self._on_nav_projects)
        rl.addWidget(self.nav_projects, 0, Qt.AlignmentFlag.AlignHCenter)
        self.nav_memory = RailButton("book", "Memoria")
        self.nav_memory.clicked.connect(self.go_memory)
        rl.addWidget(self.nav_memory, 0, Qt.AlignmentFlag.AlignHCenter)
        rl.addStretch(1)
        folder_btn = icon_button("folder", "Abrir carpeta de datos (SQLite, Git, exportaciones)", theme.FAINT, 16,
                                 lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.data_dir))))
        rl.addWidget(folder_btn, 0, Qt.AlignmentFlag.AlignHCenter)
        ver = QLabel("v1.5.2")
        ver.setStyleSheet(f"color:{theme.FAINT}; font-size:9.5px; font-weight:700;")
        ver.setAlignment(Qt.AlignmentFlag.AlignCenter)
        rl.addWidget(ver)
        root.addWidget(self.rail)

        self.stack = QStackedWidget()
        root.addWidget(self.stack, 1)
        self.loading = LoadingPage()
        self.stack.addWidget(self.loading)  # 0
        self.home: HomePage | None = None
        self.project_holder = QWidget()
        self.project_lay = QVBoxLayout(self.project_holder)
        self.project_lay.setContentsMargins(0, 0, 0, 0)
        self.project_lay.setSpacing(0)
        self.stack.addWidget(self.project_holder)  # 1
        self.memory: MemoryPage | None = None
        self.stack.addWidget(QWidget())  # placeholder memoria 2
        self._mem_index = 2
        self._set_nav(None)

    def _set_nav(self, active: str | None) -> None:
        self.nav_projects.set_active(active == "projects")
        self.nav_memory.set_active(active == "memory")

    def center(self) -> None:
        screen = QGuiApplication.primaryScreen()
        if screen is None:
            return
        geo = screen.availableGeometry()
        self.resize(min(1640, max(1280, geo.width() - 80)), min(1020, max(820, geo.height() - 70)))
        self.move(geo.center().x() - self.width() // 2, geo.center().y() - self.height() // 2)

    # -------------------------------------------------------------- bootstrap
    def _start_bootstrap(self) -> None:
        self.stack.setCurrentIndex(0)
        make_dirs(self.data_dir)
        worker = BootstrapWorker(self.channel_root, self.data_dir, self.is_demo, self)
        worker.progress.connect(self.loading.set_message)
        worker.finishedOk.connect(self._on_boot_ok)
        worker.failed.connect(self._on_boot_failed)
        worker.finished.connect(lambda: self._threads.remove(worker) if worker in self._threads else None)
        self._threads.append(worker)
        worker.start()

    def _on_boot_ok(self, payload: dict) -> None:
        service = payload["service"]
        self._after_boot(service)

    def _on_boot_failed(self, message: str) -> None:
        self.loading.set_message("No se pudo preparar el sistema: " + message)
        self.loading.bar.hide()

    def _after_boot(self, service) -> None:
        self.service = service
        self.store = service.store
        try:
            from ..media import set_waveform_cache_dir
            set_waveform_cache_dir(service.data_dir / "cache" / "waveforms")
        except Exception:
            pass
        self._create_pages()
        self.go_home()

    def _project_holder_index(self) -> int:
        return 1

    def _create_pages(self) -> None:
        old = self.stack.widget(self._mem_index)  # placeholder de memoria
        self.stack.removeWidget(old)
        old.deleteLater()
        self.home = HomePage(self.service, self.channel_root, self)
        self.home.projectOpened.connect(self.open_project)
        self.home.syncRequested.connect(self.sync_all)
        self.home.inboxRequested.connect(self.show_inbox)
        self.stack.insertWidget(1, self.home)            # [loading, home, project_holder]
        self.memory = MemoryPage(self.service, self.channel_root, self)
        self.memory.inboxRequested.connect(self.show_inbox)
        self.stack.addWidget(self.memory)                 # [loading, home, project_holder, memoria]
        self._mem_index = self.stack.indexOf(self.memory)

    # ----------------------------------------------------------- navegación
    def _on_nav_projects(self) -> None:
        if self.home is not None:
            self.go_home()

    def go_home(self) -> None:
        if self._project_page is not None:
            self._project_page.stop_media()
        if self.home is None:
            return
        self.home.refresh()
        self.stack.setCurrentWidget(self.home)
        self._set_nav("projects")

    def open_project(self, pid: str) -> None:
        if self.service is None:
            return
        if self._project_page is not None:
            old = self._project_page
            self._project_page = None
            old.stop_media()
            self.project_lay.removeWidget(old)
            old.hide()
            old.setParent(None)
            old.deleteLater()
        page = ProjectPage(self.service, self.channel_root, pid, self.project_holder)
        page.backRequested.connect(self.go_home)
        page.inboxRequested.connect(self.show_inbox)
        page.projectChanged.connect(lambda _pid: self.home.refresh() if self.home else None)
        page.syncRequested.connect(lambda _pid: self.sync_all(project_page=page))
        self._project_page = page
        self.project_lay.addWidget(page)
        self.stack.setCurrentWidget(self.project_holder)
        self._set_nav("projects")

    def go_memory(self) -> None:
        if self.memory is None:
            return
        if self._project_page is not None:
            self._project_page.stop_media()
        if not self._mem_refreshed_once:
            self.memory.refresh_all()
            self._mem_refreshed_once = True
        else:
            self.memory.refresh_memories()
        self.stack.setCurrentWidget(self.memory)
        self._set_nav("memory")

    # --------------------------------------------------------------- inbox
    def _inbox_counts(self) -> dict:
        store = self.store
        projects = store.get_projects()
        comments = [c for c in store.list_comments() if c["status"] != "resuelto"]
        anns = sum(len([a for a in store.list_annotations(p["id"]) if a["status"] != "resuelto"]) for p in projects)
        redes = sum(len([s for s in store.list_social_comments(p["id"]) if s["status"] == "pendiente"]) for p in projects)
        return {"comentarios": len(comments), "anotaciones": anns, "redes": redes,
                "memorias": len(store.list_memories())}

    def show_inbox(self) -> None:
        if self.service is None:
            return
        dlg = InboxDialog(self, self.service, self._inbox_counts())
        dlg.exec()
        if self._project_page is not None:
            self._project_page.update_counts()

    # -------------------------------------------------------------- sync all
    def sync_all(self, project_page: ProjectPage | None = None) -> None:
        if self.service is None:
            return
        if self._project_page is not None:
            self._project_page.sync_btn.setEnabled(False)
            self._project_page.sync_btn.setText("Sincronizando…")
        worker = SyncWorker(self.service, self)
        def done(counts):
            if self.home:
                self.home.sync_finished()
            if self.memory:
                self.memory.refresh_memories()
            if self._project_page is not None:
                self._project_page.refresh_after_sync()
            Toast.show(self, f"Sincronización completa · {counts.get('clip', 0)} clips · {counts.get('voice', 0)} voces · {counts.get('paper', 0)} fuentes")
        def fail(msg):
            if self.home:
                self.home.sync_finished()
            Toast.show(self, f"No se pudo sincronizar: {msg}", "error", 4500)
        worker.finishedOk.connect(done)
        worker.failed.connect(fail)
        worker.finished.connect(lambda: self._threads.remove(worker) if worker in self._threads else None)
        self._threads.append(worker)
        worker.start()

    def closeEvent(self, event) -> None:
        if self._project_page is not None:
            self._project_page.stop_media()
        for t in list(self._threads):
            try:
                t.quit()
                t.wait(1500)
            except Exception:
                pass
        super().closeEvent(event)