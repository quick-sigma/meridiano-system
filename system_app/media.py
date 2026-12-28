"""Reproductores de audio y video con Qt Multimedia + formas de onda y anotaciones."""
from __future__ import annotations

import hashlib
import json
import subprocess
import wave
from pathlib import Path

from PyQt6.QtCore import QPointF, QRectF, QSizeF, Qt, QTimer, QUrl, pyqtSignal
from PyQt6.QtGui import QBrush, QColor, QFont, QPainter, QPainterPath, QPen, QPixmap
from PyQt6.QtMultimedia import QAudioOutput, QMediaPlayer
from PyQt6.QtMultimediaWidgets import QGraphicsVideoItem
from PyQt6.QtWidgets import (
    QFrame, QGraphicsPixmapItem, QGraphicsScene, QGraphicsView, QHBoxLayout, QLabel,
    QPushButton, QSizePolicy, QSlider, QVBoxLayout, QWidget,
)

from . import theme
from .async_tasks import run_async
from .icons import icon
from .native import waveform_peaks_s16
from .widgets import fmt_seconds, icon_button

AUDIO_EXTENSIONS = {".wav", ".mp3", ".m4a", ".flac", ".ogg", ".opus"}


_WAVE_CACHE_DIR: Path | None = None
_WAVE_BUCKETS = 150


def set_waveform_cache_dir(path: str | Path | None) -> None:
    """Directorio donde se cachean las envolventes (data/cache/waveforms)."""
    global _WAVE_CACHE_DIR
    _WAVE_CACHE_DIR = Path(path) if path else None


def _wave_cache_file(path: Path, buckets: int) -> Path | None:
    if _WAVE_CACHE_DIR is None:
        return None
    try:
        st = path.stat()
        raw = f"{path.resolve()}|{st.st_mtime_ns}|{st.st_size}|{buckets}".encode("utf-8")
        key = hashlib.sha1(raw).hexdigest()[:20]
        return _WAVE_CACHE_DIR / f"{key}.json"
    except OSError:
        return None


def load_cached_peaks(path: str | Path, buckets: int = _WAVE_BUCKETS) -> list[float] | None:
    p = Path(path)
    cf = _wave_cache_file(p, buckets)
    if cf is None or not cf.is_file():
        return None
    try:
        data = json.loads(cf.read_text(encoding="utf-8"))
        peaks = data.get("peaks") if isinstance(data, dict) else data
        if isinstance(peaks, list) and len(peaks) == buckets:
            return [float(v) for v in peaks]
    except Exception:
        return None
    return None


def _save_cached_peaks(path: Path, buckets: int, peaks: list[float]) -> None:
    cf = _wave_cache_file(path, buckets)
    if cf is None:
        return
    try:
        cf.parent.mkdir(parents=True, exist_ok=True)
        tmp = cf.with_suffix(".tmp")
        tmp.write_text(json.dumps({"path": str(path), "buckets": buckets, "peaks": [round(float(v), 5) for v in peaks]}),
                       encoding="utf-8")
        tmp.replace(cf)
    except Exception:
        pass


def _decode_pcm_s16(path: Path) -> tuple[bytes | None, int]:
    """Devuelve (bytes PCM s16le, canales) para WAV PCM16 o audio decodificado con ffmpeg."""
    try:
        if path.suffix.lower() == ".wav":
            with wave.open(str(path), "rb") as wf:
                if wf.getsampwidth() != 2:
                    return None, 1
                channels = max(1, int(wf.getnchannels()))
                raw = wf.readframes(wf.getnframes())
                return raw, channels
        proc = subprocess.run(
            ["ffmpeg", "-v", "error", "-i", str(path), "-ac", "1", "-ar", "8000", "-f", "s16le", "-"],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=25,
        )
        if proc.returncode != 0 or len(proc.stdout) < 4:
            return None, 1
        return proc.stdout, 1
    except Exception:
        return None, 1


def compute_peaks(path: str | Path, buckets: int = _WAVE_BUCKETS, use_cache: bool = False) -> list[float]:
    """Calcula una envolvente compacta (0..1) usando la extensión C (ctypes) con respaldo Python.

    use_cache=True lee/escribe data/cache/waveforms (clave: ruta + mtime + tamaño + buckets).
    """
    p = Path(path)
    if not p.is_file():
        return []
    if use_cache:
        cached = load_cached_peaks(p, buckets)
        if cached is not None:
            return cached
    raw, channels = _decode_pcm_s16(p)
    if not raw:
        return []
    peaks = waveform_peaks_s16(raw, buckets, channels)
    # Si hay menos muestras que buckets, la extensión ya devuelve la longitud pedida;
    # rellenamos/recortamos por seguridad.
    if len(peaks) != buckets:
        peaks = (peaks + [0.0] * buckets)[:buckets] if len(peaks) < buckets else peaks[:buckets]
    if use_cache and peaks:
        _save_cached_peaks(p, buckets, peaks)
    return peaks


class WaveformWidget(QWidget):
    seekRequested = pyqtSignal(float)

    def __init__(self, parent=None, height: int = 56, mini: bool = False):
        super().__init__(parent)
        self.peaks: list[float] = []
        self.progress = 0.0
        self.loading = False
        self.mini = mini
        self.setMinimumHeight(height)
        self.setMaximumHeight(height)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self._dragging = False

    def set_peaks(self, peaks: list[float]) -> None:
        self.peaks = peaks
        self.loading = False
        self.update()

    def set_loading(self, loading: bool) -> None:
        self.loading = bool(loading)
        if self.loading:
            # onda esqueleto mientras el hilo calcula la envolvente real (nunca la pista anterior)
            self.peaks = [0.10 + 0.07 * (0.5 + 0.5 * ((i * 37) % 11) / 11.0) for i in range(150)]
        self.update()

    def set_progress(self, fraction: float) -> None:
        self.progress = max(0.0, min(1.0, fraction))
        self.update()

    def _fraction(self, x: float) -> float:
        return max(0.0, min(1.0, x / max(1, self.width())))

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._dragging = True
            self.seekRequested.emit(self._fraction(event.position().x()))
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        if self._dragging:
            self.seekRequested.emit(self._fraction(event.position().x()))
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        self._dragging = False
        super().mouseReleaseEvent(event)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h = self.width(), self.height()
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#0E151D"))
        p.drawRoundedRect(QRectF(0, 0, w, h), 9, 9)
        peaks = self.peaks
        if not peaks:
            # onda decorativa vacía
            peaks = [0.10 + 0.05 * ((i * 7) % 5) / 5 for i in range(90)]
        n = len(peaks)
        pad_x = 8
        usable = max(1, w - pad_x * 2)
        step = usable / n
        bar_w = max(1.5, min(5.0, step * 0.62))
        mid = h / 2.0
        max_amp = (h / 2.0) - 8
        played_x = self.progress * w
        for i, v in enumerate(peaks):
            x = pad_x + i * step
            amp = max(1.5, (v ** 0.72) * max_amp)
            if x + bar_w / 2 <= played_x:
                color = QColor(theme.AMBER)
            elif x <= played_x + step:
                color = QColor(theme.AMBER_BRIGHT)
            else:
                color = QColor("#33465A")
            p.setBrush(color)
            p.drawRoundedRect(QRectF(x, mid - amp, bar_w, amp * 2), bar_w / 2, bar_w / 2)
        # cabezal
        if self.progress > 0.005:
            px = max(2.0, min(w - 2.0, played_x))
            p.setPen(QPen(QColor(theme.AMBER_BRIGHT), 1.5))
            p.drawLine(QPointF(px, 5), QPointF(px, h - 5))
        p.end()


class AudioPlayer(QFrame):
    def __init__(self, parent=None, height: int = 56, show_volume: bool = True):
        super().__init__(parent)
        self.setStyleSheet(f"QFrame {{ background:{theme.PANEL}; border:1px solid {theme.BORDER_SOFT}; border-radius:14px; }}")
        self.player = QMediaPlayer(self)
        self.audio = QAudioOutput(self)
        self.player.setAudioOutput(self.audio)
        self.audio.setVolume(0.85)
        self._duration = 0
        self._path = ""
        self._muted = False
        self._build(height, show_volume)
        self.player.positionChanged.connect(self._on_position)
        self.player.durationChanged.connect(self._on_duration)
        self.player.playbackStateChanged.connect(self._on_state)
        self.player.errorOccurred.connect(self._on_error)
        self.player.mediaStatusChanged.connect(self._on_status)

    def _build(self, height: int, show_volume: bool) -> None:
        lay = QHBoxLayout(self)
        lay.setContentsMargins(10, 8, 12, 8)
        lay.setSpacing(10)
        self.play_btn = icon_button("play", "Reproducir / pausar", "#1A1206", 18, self.toggle, role="icon")
        self.play_btn.setFixedSize(38, 38)
        self.play_btn.setStyleSheet(
            f"QPushButton {{ background:{theme.AMBER}; border:none; border-radius:19px; padding:0; }}"
            f"QPushButton:hover {{ background:{theme.AMBER_BRIGHT}; }}"
        )
        lay.addWidget(self.play_btn)
        self.wave = WaveformWidget(self, height=height)
        self.wave.seekRequested.connect(self._seek_fraction)
        lay.addWidget(self.wave, 1)
        self.time_lbl = QLabel("00:00 / 00:00")
        self.time_lbl.setFont(theme.font(11, weight=QFont.Weight.Medium))
        self.time_lbl.setStyleSheet(f"color:{theme.MUTED}; border:none; background:transparent;")
        self.time_lbl.setMinimumWidth(88)
        self.time_lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        lay.addWidget(self.time_lbl)
        if show_volume:
            self.vol_btn = icon_button("volume", "Silenciar", theme.MUTED, 16, self.toggle_mute, role="icon")
            lay.addWidget(self.vol_btn)
        else:
            self.vol_btn = None

    def load(self, path: str, peaks: list[float] | None = None, async_peaks: bool = True,
             buckets: int = 150) -> None:
        """Carga un audio. La forma de onda se calcula en segundo plano (y se cachea en disco)."""
        self.player.stop()
        self._load_token = getattr(self, "_load_token", 0) + 1
        token = self._load_token
        self._path = path
        self._duration = 0
        p = Path(path)
        if not p.is_file():
            self.time_lbl.setText("No disponible")
            self.wave.set_loading(False)
            self.wave.set_peaks([])
            return
        self.wave.set_progress(0.0)
        self.time_lbl.setText("00:00 / 00:00")
        self.play_btn.setIcon(icon("play", "#1A1206", 18))
        if peaks is not None:
            self.wave.set_peaks(peaks)
        elif async_peaks:
            cached = load_cached_peaks(p, buckets)
            if cached is not None:
                self.wave.set_peaks(cached)
            else:
                self.wave.set_loading(True)
                run_async(compute_peaks, path, buckets, True, on_done=lambda res: self._apply_peaks(token, res))
        else:
            self.wave.set_loading(True)
            self.wave.set_peaks(compute_peaks(p, buckets, True))
        self.player.setSource(QUrl.fromLocalFile(str(p)))

    def _apply_peaks(self, token: int, peaks: list[float] | None) -> None:
        if token != getattr(self, "_load_token", -1):
            return
        try:
            self.wave.set_peaks(peaks or [])
        except RuntimeError:
            pass

    def toggle(self) -> None:
        if self.player.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
            self.player.pause()
        else:
            if self.player.mediaStatus() in (QMediaPlayer.MediaStatus.EndOfMedia, QMediaPlayer.MediaStatus.NoMedia) or self.player.position() >= max(0, self._duration - 80):
                if self.player.mediaStatus() != QMediaPlayer.MediaStatus.NoMedia:
                    self.player.setPosition(0)
            self.player.play()

    def play(self) -> None:
        self.player.play()

    def pause(self) -> None:
        self.player.pause()

    def stop(self) -> None:
        self.player.stop()
        self.wave.set_progress(0.0)
        self.play_btn.setIcon(icon("play", "#1A1206", 18))
        self.time_lbl.setText(f"00:00 / {fmt_seconds(self._duration / 1000) if self._duration else '00:00'}")

    def _seek_fraction(self, fraction: float) -> None:
        if self._duration > 0:
            self.player.setPosition(int(max(0.0, min(1.0, fraction)) * self._duration))

    def _on_position(self, pos_ms: int) -> None:
        if self._duration > 0:
            frac = max(0.0, min(1.0, pos_ms / self._duration))
            self.wave.set_progress(frac)
            self.time_lbl.setText(f"{fmt_seconds(pos_ms / 1000)} / {fmt_seconds(self._duration / 1000)}")

    def _on_duration(self, dur_ms: int) -> None:
        self._duration = max(0, dur_ms)
        if self._duration:
            self.time_lbl.setText(f"{fmt_seconds(self.player.position() / 1000)} / {fmt_seconds(self._duration / 1000)}")

    def _on_state(self, state: QMediaPlayer.PlaybackState) -> None:
        playing = state == QMediaPlayer.PlaybackState.PlayingState
        self.play_btn.setIcon(icon("pause" if playing else "play", "#1A1206", 18))

    def _on_error(self, error, error_string: str) -> None:
        if error != QMediaPlayer.Error.NoError:
            self.time_lbl.setToolTip(error_string or "Error de reproducción")

    def _on_status(self, status: QMediaPlayer.MediaStatus) -> None:
        if status == QMediaPlayer.MediaStatus.EndOfMedia:
            self.play_btn.setIcon(icon("play", "#1A1206", 18))

    def toggle_mute(self) -> None:
        self._muted = not self._muted
        self.audio.setMuted(self._muted)
        if self.vol_btn:
            self.vol_btn.setIcon(icon("volume-x" if self._muted else "volume", theme.MUTED, 16))


class VideoSurface(QGraphicsView):
    """Superficie de video con overlays de anotaciones (regiones normalizadas)."""
    regionDrawn = pyqtSignal(dict)
    clicked = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._scene = QGraphicsScene(self)
        self.setScene(self._scene)
        self.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        self.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setStyleSheet("background:#05080B; border:none;")
        self.setMinimumHeight(240)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setBackgroundBrush(QBrush(QColor("#05080B")))

        self.video_item = QGraphicsVideoItem()
        self.video_item.setZValue(1)
        self.video_item.setSize(QSizeF(1280, 720))
        self._scene.addItem(self.video_item)
        self._placeholder_item: QGraphicsPixmapItem | None = None
        self._placeholder_pm: QPixmap | None = None
        self._scene.setSceneRect(0, 0, 1280, 720)
        self._video_size = QSizeF(1280, 720)
        self.video_item.nativeSizeChanged.connect(self._on_native_size)

        self.overlays: list[dict] = []
        self._region_mode = False
        self._drawing = False
        self._start_scene = QPointF()
        self._pending_rect: QRectF | None = None

    # fachada para que el reproductor conecte su salida
    def videoItem(self) -> QGraphicsVideoItem:
        return self.video_item

    def _layout_placeholder(self) -> None:
        if self._placeholder_item is not None and self._placeholder_pm is not None and not self._placeholder_pm.isNull():
            w = max(2, int(round(self._video_size.width())))
            h = max(2, int(round(self._video_size.height())))
            pm = self._placeholder_pm.scaled(w, h, Qt.AspectRatioMode.KeepAspectRatioByExpanding, Qt.TransformationMode.SmoothTransformation)
            pm = pm.copy((pm.width() - w) // 2, (pm.height() - h) // 2, w, h)
            self._placeholder_item.setPixmap(pm)
            self._placeholder_item.setPos(0, 0)

    def set_placeholder(self, pixmap: QPixmap | None) -> None:
        if self._placeholder_item is not None:
            self._scene.removeItem(self._placeholder_item)
            self._placeholder_item = None
        self._placeholder_pm = None
        if pixmap is not None and not pixmap.isNull():
            self._placeholder_pm = pixmap
            self._placeholder_item = QGraphicsPixmapItem()
            self._placeholder_item.setZValue(0)
            self._scene.addItem(self._placeholder_item)
        self._scene.setSceneRect(0, 0, self._video_size.width(), self._video_size.height())
        self._layout_placeholder()
        self.fitInView(self._scene.sceneRect(), Qt.AspectRatioMode.KeepAspectRatio)

    def _on_native_size(self, size: QSizeF) -> None:
        if size.width() > 0 and size.height() > 0:
            self._video_size = size
            self.video_item.setSize(size)
            self.video_item.setPos(0, 0)
            self._scene.setSceneRect(0, 0, size.width(), size.height())
            self._layout_placeholder()
            self.fitInView(self._scene.sceneRect(), Qt.AspectRatioMode.KeepAspectRatio)

    def set_overlays(self, overlays: list[dict]) -> None:
        self.overlays = overlays or []
        self.viewport().update()

    def set_region_mode(self, enabled: bool) -> None:
        self._region_mode = enabled
        self.viewport().setCursor(Qt.CursorShape.CrossCursor if enabled else Qt.CursorShape.ArrowCursor)
        if not enabled:
            self._pending_rect = None
            self.viewport().update()

    def clear_pending(self) -> None:
        self._pending_rect = None
        self.viewport().update()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if not self._scene.sceneRect().isEmpty():
            self.fitInView(self._scene.sceneRect(), Qt.AspectRatioMode.KeepAspectRatio)

    def _clamp_scene(self, pt: QPointF) -> QPointF:
        r = self._scene.sceneRect()
        return QPointF(max(r.left(), min(r.right(), pt.x())), max(r.top(), min(r.bottom(), pt.y())))

    def mousePressEvent(self, event) -> None:
        if self._region_mode and event.button() == Qt.MouseButton.LeftButton:
            self._drawing = True
            self._start_scene = self._clamp_scene(self.mapToScene(event.position().toPoint()))
            self._pending_rect = QRectF(self._start_scene, self._start_scene)
            self.viewport().update()
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        if self._drawing:
            cur = self._clamp_scene(self.mapToScene(event.position().toPoint()))
            self._pending_rect = QRectF(self._start_scene, cur).normalized()
            self.viewport().update()
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        if self._drawing and event.button() == Qt.MouseButton.LeftButton:
            self._drawing = False
            rect = self._pending_rect.normalized() if self._pending_rect else QRectF()
            sr = self._scene.sceneRect()
            if rect.width() >= sr.width() * 0.015 and rect.height() >= sr.height() * 0.015:
                norm = {
                    "x": round((rect.left() - sr.left()) / sr.width(), 4),
                    "y": round((rect.top() - sr.top()) / sr.height(), 4),
                    "w": round(rect.width() / sr.width(), 4),
                    "h": round(rect.height() / sr.height(), 4),
                }
                self.regionDrawn.emit(norm)
            else:
                self._pending_rect = None
                self.viewport().update()
            event.accept()
            return
        if not self._region_mode and event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mouseReleaseEvent(event)

    def drawForeground(self, painter: QPainter, rect: QRectF) -> None:
        super().drawForeground(painter, rect)
        sr = self._scene.sceneRect()
        if sr.isEmpty():
            return
        painter.save()
        font = QFont("Inter")
        font.setPixelSize(max(10, int(sr.width() * 0.020)))
        font.setBold(True)
        painter.setFont(font)
        items = []
        for o in self.overlays:
            r = o.get("rect")
            if not r:
                continue
            rr = QRectF(sr.left() + r["x"] * sr.width(), sr.top() + r["y"] * sr.height(),
                        r["w"] * sr.width(), r["h"] * sr.height())
            items.append((rr, o))
        if self._pending_rect is not None and not self._pending_rect.isEmpty():
            rr = self._pending_rect.normalized()
            fill = QColor(theme.AMBER)
            fill.setAlpha(32)
            painter.setBrush(fill)
            pen = QPen(QColor(theme.AMBER_BRIGHT), max(2.0, sr.width() * 0.0025), Qt.PenStyle.DashLine)
            painter.setPen(pen)
            painter.drawRoundedRect(rr, 6, 6)
        for rr, o in items:
            selected = bool(o.get("selected"))
            color = QColor(o.get("color") or (theme.AMBER_BRIGHT if selected else "#77AEF5"))
            fill = QColor(color)
            fill.setAlpha(58 if selected else 22)
            painter.setBrush(fill)
            pen = QPen(color, max(2.2, sr.width() * (0.0035 if selected else 0.0022)))
            if not selected and o.get("resolved"):
                pen.setStyle(Qt.PenStyle.DotLine)
            painter.setPen(pen)
            painter.drawRoundedRect(rr, 7, 7)
            label_text = o.get("label") or ""
            if label_text:
                fm = painter.fontMetrics()
                tw = fm.horizontalAdvance(label_text) + 16
                th = fm.height() + 8
                lx = rr.left()
                ly = max(sr.top() + 4, rr.top() - th - 2)
                tag = QRectF(lx, ly, tw, th)
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(QColor(11, 15, 20, 225))
                painter.drawRoundedRect(tag, 5, 5)
                painter.setPen(color)
                painter.drawText(tag.adjusted(8, 0, -4, 0), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, label_text)
        painter.restore()


class VideoPlayer(QFrame):
    """Reproductor embebido (QMediaPlayer + VideoSurface) con controles propios."""
    positionChanged = pyqtSignal(float)
    durationChanged = pyqtSignal(float)
    playingChanged = pyqtSignal(bool)
    errorOccurred = pyqtSignal(str)
    regionDrawn = pyqtSignal(dict)
    surfaceClicked = pyqtSignal()
    RATE_MIN = 0.5
    RATE_MAX = 2.0
    RATE_STEP = 0.25

    def __init__(self, parent=None, show_controls: bool = True):
        super().__init__(parent)
        self.setStyleSheet(f"QFrame {{ background:{theme.PANEL}; border:1px solid {theme.BORDER_SOFT}; border-radius:14px; }}")
        self.player = QMediaPlayer(self)
        self.audio = QAudioOutput(self)
        self.audio.setVolume(0.9)
        self.player.setAudioOutput(self.audio)
        self.surface = VideoSurface(self)
        self.player.setVideoOutput(self.surface.videoItem())
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setToolTip("Atajos del reproductor: Espacio/K, ←/→, Shift+←/→, J/L, M, +/−, 0")
        self.surface.regionDrawn.connect(self.regionDrawn.emit)
        self.surface.clicked.connect(self._on_surface_clicked)
        self._duration_ms = 0
        self._dragging = False
        self._muted = False
        self._path = ""
        self._rate = 1.0
        self._syncing_slider = False

        root = QVBoxLayout(self)
        root.setContentsMargins(1, 1, 1, 1)
        root.setSpacing(0)
        root.addWidget(self.surface, 1)
        self.controls = QWidget()
        self.controls.setStyleSheet(f"background:{theme.PANEL}; border-top:1px solid {theme.BORDER_SOFT}; border-bottom-left-radius:13px; border-bottom-right-radius:13px;")
        cl = QHBoxLayout(self.controls)
        cl.setContentsMargins(12, 8, 14, 8)
        cl.setSpacing(10)
        self.play_btn = icon_button("play", "Reproducir / pausar (espacio)", "#1A1206", 17, self.toggle_play)
        self.play_btn.setFixedSize(34, 34)
        self.play_btn.setStyleSheet(
            f"QPushButton {{ background:{theme.AMBER}; border:none; border-radius:17px; padding:0; }}"
            f"QPushButton:hover {{ background:{theme.AMBER_BRIGHT}; }}"
        )
        cl.addWidget(self.play_btn)
        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setRange(0, 1000)
        self.slider.setCursor(Qt.CursorShape.PointingHandCursor)
        self.slider.sliderPressed.connect(self._slider_pressed)
        self.slider.sliderReleased.connect(self._slider_released)
        self.slider.sliderMoved.connect(self._slider_moved)
        cl.addWidget(self.slider, 1)
        self.time_lbl = QLabel("00:00 / 00:00")
        self.time_lbl.setFont(theme.font(11, QFont.Weight.Medium))
        self.time_lbl.setStyleSheet(f"color:{theme.MUTED}; border:none; background:transparent;")
        self.time_lbl.setMinimumWidth(92)
        self.time_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        cl.addWidget(self.time_lbl)
        self.rate_btn = QPushButton("1×")
        self.rate_btn.setFlat(True)
        self.rate_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.rate_btn.setFixedWidth(44)
        self.rate_btn.setToolTip("Velocidad de reproducción ( + / − ) · clic para 1×")
        self._update_rate_label()
        self.rate_btn.clicked.connect(self.reset_playback_rate)
        cl.addWidget(self.rate_btn)
        self.vol_btn = icon_button("volume", "Silenciar (M)", theme.MUTED, 16, self.toggle_mute)
        cl.addWidget(self.vol_btn)
        self.fs_btn = icon_button("zoom", "Pantalla completa", theme.MUTED, 15, self.toggle_fullscreen)
        cl.addWidget(self.fs_btn)
        root.addWidget(self.controls)
        if not show_controls:
            self.controls.hide()

        self.player.positionChanged.connect(self._on_position)
        self.player.durationChanged.connect(self._on_duration)
        self.player.playbackStateChanged.connect(self._on_state)
        self.player.errorOccurred.connect(self._on_error)
        self.player.mediaStatusChanged.connect(self._on_media_status)
        self._fullscreen = False

    def load(self, path: str | Path, placeholder: QPixmap | None = None, autoplay: bool = False) -> None:
        self.player.stop()
        self._path = str(path)
        self._duration_ms = 0
        self._syncing_slider = True
        self.slider.setRange(0, 1000)
        self.slider.setValue(0)
        self._syncing_slider = False
        self.time_lbl.setText("00:00 / 00:00")
        self.surface.set_placeholder(placeholder)
        p = Path(path)
        if not p.is_file():
            self._emit_error(f"No se encontró el video: {p.name}")
            return
        self.player.setSource(QUrl.fromLocalFile(str(p)))
        if autoplay:
            QTimer.singleShot(150, self.player.play)

    def unload(self) -> None:
        self.player.stop()
        self.player.setSource(QUrl())
        self._path = ""
        self._duration_ms = 0

    def _emit_error(self, msg: str) -> None:
        self.time_lbl.setText("Sin video")
        self.time_lbl.setToolTip(msg)
        self.errorOccurred.emit(msg)

    def toggle_play(self) -> None:
        if not self._path:
            return
        if self.player.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
            self.player.pause()
        else:
            if self.player.mediaStatus() == QMediaPlayer.MediaStatus.EndOfMedia:
                self.player.setPosition(0)
            self.player.play()

    def play(self) -> None:
        if self._path:
            self.player.play()

    def pause(self) -> None:
        self.player.pause()

    def stop(self) -> None:
        self.player.stop()

    def set_position_seconds(self, seconds: float) -> None:
        ms = int(max(0.0, seconds) * 1000)
        if self._duration_ms:
            ms = min(ms, self._duration_ms)
        self.player.setPosition(ms)
        self._update_time(ms)

    def current_seconds(self) -> float:
        return self.player.position() / 1000.0

    def duration_seconds(self) -> float:
        if self._duration_ms:
            return self._duration_ms / 1000.0
        return 0.0

    def playback_rate(self) -> float:
        return self._rate

    def set_playback_rate(self, rate: float) -> None:
        self._rate = round(max(self.RATE_MIN, min(self.RATE_MAX, float(rate))), 2)
        self.player.setPlaybackRate(self._rate)
        self._update_rate_label()

    def reset_playback_rate(self) -> None:
        self.set_playback_rate(1.0)

    def nudge_playback_rate(self, direction: int) -> None:
        step = self.RATE_STEP if direction > 0 else -self.RATE_STEP
        self.set_playback_rate(self._rate + step)

    def _update_rate_label(self) -> None:
        if not hasattr(self, "rate_btn"):
            return
        self.rate_btn.setText(f"{self._rate:g}×")
        color = theme.AMBER_BRIGHT if abs(self._rate - 1.0) > 1e-6 else theme.MUTED
        self.rate_btn.setStyleSheet(
            f"QPushButton {{ color:{color}; background:transparent; border:none; font-size:11px; font-weight:600; padding:2px 4px; }}"
            f"QPushButton:hover {{ color:{theme.AMBER_BRIGHT}; }}"
        )

    def seek_relative(self, seconds: float) -> None:
        self.set_position_seconds(self.current_seconds() + seconds)
        self.positionChanged.emit(self.current_seconds())

    def set_volume(self, value: float) -> None:
        self.audio.setVolume(max(0.0, min(1.0, value)))

    def toggle_mute(self) -> None:
        self._muted = not self._muted
        self.audio.setMuted(self._muted)
        self.vol_btn.setIcon(icon("volume-x" if self._muted else "volume", theme.MUTED, 16))

    def set_region_mode(self, enabled: bool) -> None:
        self.surface.set_region_mode(enabled)

    def toggle_fullscreen(self) -> None:
        win = self.window()
        if win is None:
            return
        if not self._fullscreen:
            self._normal_fullscreen_state = win.isFullScreen()
            win.showFullScreen()
        else:
            if getattr(self, "_normal_fullscreen_state", False):
                win.showFullScreen()
            else:
                win.showNormal()
        self._fullscreen = not self._fullscreen

    def _on_surface_clicked(self) -> None:
        self.setFocus(Qt.FocusReason.MouseFocusReason)
        self.surfaceClicked.emit()

    def keyPressEvent(self, event) -> None:
        key = event.key()
        mods = event.modifiers()
        if key == Qt.Key.Key_Space:
            self.toggle_play()
            event.accept()
            return
        if self._fullscreen and key == Qt.Key.Key_Escape:
            self.toggle_fullscreen()
            event.accept()
            return
        if key in (Qt.Key.Key_Left, Qt.Key.Key_Right):
            step = 30.0 if (mods & Qt.KeyboardModifier.ShiftModifier) else 5.0
            self.seek_relative(-step if key == Qt.Key.Key_Left else step)
            event.accept()
            return
        if key == Qt.Key.Key_J:
            self.seek_relative(-10.0)
            event.accept()
            return
        if key == Qt.Key.Key_L:
            self.seek_relative(10.0)
            event.accept()
            return
        if key == Qt.Key.Key_K:
            self.toggle_play()
            event.accept()
            return
        if key == Qt.Key.Key_M:
            self.toggle_mute()
            event.accept()
            return
        if key in (Qt.Key.Key_Plus, Qt.Key.Key_Equal):
            self.nudge_playback_rate(+1)
            event.accept()
            return
        if key in (Qt.Key.Key_Minus, Qt.Key.Key_Underscore):
            self.nudge_playback_rate(-1)
            event.accept()
            return
        if key == Qt.Key.Key_0:
            self.reset_playback_rate()
            event.accept()
            return
        super().keyPressEvent(event)

    def _slider_pressed(self) -> None:
        self._dragging = True

    def _slider_moved(self, value: int) -> None:
        if self._duration_ms:
            ms = int(value / 1000 * self._duration_ms)
            self._update_time(ms, from_slider=True)

    def _slider_released(self) -> None:
        self._dragging = False
        if self._duration_ms:
            ms = int(self.slider.value() / 1000 * self._duration_ms)
            if self.player.mediaStatus() == QMediaPlayer.MediaStatus.EndOfMedia and ms < self._duration_ms - 500:
                pass
            self.player.setPosition(ms)

    def _update_time(self, ms: int, from_slider: bool = False) -> None:
        self.time_lbl.setText(f"{fmt_seconds(ms / 1000)} / {fmt_seconds(self._duration_ms / 1000)}")
        if not from_slider and not self._dragging and self._duration_ms > 0:
            self._syncing_slider = True
            self.slider.setValue(int(max(0.0, min(1.0, ms / self._duration_ms)) * 1000))
            self._syncing_slider = False

    def _on_position(self, ms: int) -> None:
        self._update_time(ms)
        self.positionChanged.emit(ms / 1000.0)

    def _on_duration(self, ms: int) -> None:
        self._duration_ms = max(0, ms)
        self._update_time(self.player.position())
        self.durationChanged.emit(self._duration_ms / 1000.0)

    def _on_state(self, state: QMediaPlayer.PlaybackState) -> None:
        playing = state == QMediaPlayer.PlaybackState.PlayingState
        self.play_btn.setIcon(icon("pause" if playing else "play", "#1A1206", 17))
        self.playingChanged.emit(playing)

    def _on_media_status(self, status: QMediaPlayer.MediaStatus) -> None:
        if status == QMediaPlayer.MediaStatus.EndOfMedia:
            self.play_btn.setIcon(icon("play", "#1A1206", 17))
        if status == QMediaPlayer.MediaStatus.InvalidMedia:
            self._emit_error("El backend multimedia no pudo abrir el archivo.")

    def _on_error(self, error, error_string: str) -> None:
        if error != QMediaPlayer.Error.NoError:
            self._emit_error(error_string or "Error al reproducir el video.")

    def shutdown(self) -> None:
        try:
            self.player.stop()
            self.player.setVideoOutput(None)
            self.player.setSource(QUrl())
        except Exception:
            pass