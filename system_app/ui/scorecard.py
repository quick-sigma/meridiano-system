"""Pestaña Scorecard de Marketing: resumen visual y graficable de la campaña.

Consume el JSON ``scorecard.json`` (generado desde CAMPANA.md, baseline,
checkpoints e informes) sin tocar los informes Markdown. Todos los gráficos se
dibujan con QPainter en la paleta de MERIDIANO (sin dependencias extra).
"""
from __future__ import annotations

import math
import re
from typing import Any, Callable

from PyQt6.QtCore import QBuffer, QByteArray, QIODevice, QPointF, QRectF, QSize, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QAction, QColor, QFont, QFontMetrics, QLinearGradient, QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import (
    QCheckBox, QComboBox, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QMenu,
    QPlainTextEdit, QPushButton, QScrollArea, QSizePolicy, QVBoxLayout, QWidget,
)

from .. import theme
from ..dialogs import BaseDialog
from ..widgets import (
    ElidedLabel, EmptyState, Toast, badge, clear_layout, eyebrow, friendly_date,
    hline, icon, make_button, make_combo,
)

# ------------------------------------------------------------------ formatos
def fnum(value: Any, decimals: int | None = None) -> str:
    if value is None or isinstance(value, bool):
        return "—"
    try:
        v = float(value)
    except (TypeError, ValueError):
        return str(value)
    if math.isnan(v) or math.isinf(v):
        return "—"
    if decimals is None:
        if abs(v) >= 100 or float(v).is_integer():
            decimals = 0
        else:
            decimals = 1
    s = f"{v:,.{decimals}f}"
    return s.replace(",", "\u00a7").replace(".", ",").replace("\u00a7", ".")


def fdate(iso: str | None) -> str:
    if not iso:
        return "—"
    try:
        from datetime import datetime
        dt = datetime.fromisoformat(str(iso).replace("Z", "+00:00"))
        return f"{dt.day} {['ene','feb','mar','abr','may','jun','jul','ago','sep','oct','nov','dic'][dt.month-1]} · {dt.strftime('%H:%M')}"
    except Exception:
        return str(iso)[:16]


STATUS_UI = {
    "cumplida": ("Cumplida", "green", theme.GREEN),
    "en_ritmo": ("En ritmo", "blue", theme.BLUE),
    "en_riesgo": ("En riesgo", "amber", theme.AMBER),
    "no_cumplida": ("No cumplida", "red", theme.RED),
    "sin_datos": ("Sin datos", "muted", theme.FAINT),
}
BAND_COLORS = {
    "fuerte": theme.GREEN, "en_curso": theme.AMBER, "en_riesgo": "#E8924E",
    "critica": theme.RED, "sin_datos": theme.FAINT,
}
BAND_LABELS = {
    "fuerte": "Fuerte", "en_curso": "En curso", "en_riesgo": "En riesgo",
    "critica": "Crítica", "sin_datos": "Sin datos",
}
ALERT_UI = {
    "alta": ("Alta", "red"), "media": ("Media", "amber"),
    "info": ("Info", "blue"), "ok": ("Señal", "green"),
}
PALETTE = [theme.AMBER, theme.BLUE, theme.GREEN, theme.PURPLE, theme.COPPER, "#7FB7C9", "#D98FB5", theme.FAINT]
TREND_LABELS = {
    "vistas_video": "Vistas", "ctr": "CTR", "retencion": "Retención",
    "suscriptores": "Subs", "shorts_vistas": "Shorts",
    "tiktok_seguidores": "TikTok", "trafico_externo": "Externo",
}


def _status_badge(status: str, size: int = 9) -> QLabel:
    label, tone, _color = STATUS_UI.get(status, ("Sin datos", "muted", theme.FAINT))
    return badge(label, tone, size, "2px 7px")


def _goal_current_text(g: dict) -> str:
    v = g.get("current")
    if v is None:
        return "—"
    unit = g.get("unit")
    if unit == "%":
        return f"{fnum(v, 1)} %"
    if g.get("kind") == "delta":
        return ("+" if v >= 0 else "−") + fnum(abs(v), 0)
    return fnum(v, 0)


def _goal_target_text(g: dict, prefix: str = "") -> str:
    v = g.get("target")
    if v is None:
        return "—"
    unit = g.get("unit")
    if unit == "%":
        return f"{prefix}≥ {fnum(v, 1)} %".strip()
    if g.get("kind") == "delta":
        return f"{prefix}+{fnum(v, 0)}".strip()
    return f"{prefix}≥ {fnum(v, 0)}".strip()


def _goal_plain_text(g: dict, field: str) -> str:
    v = g.get(field)
    if v is None:
        return "—"
    unit = g.get("unit")
    if unit == "%":
        return f"{fnum(v, 1)} %"
    if g.get("kind") == "delta" and field in ("current", "projected"):
        return ("+" if v >= 0 else "−") + fnum(abs(v), 0)
    if g.get("kind") == "delta" and field == "target":
        return f"+{fnum(v, 0)}"
    return fnum(v, 0)


def _fmt_trend_value(v: float | None, g: dict) -> str:
    if v is None:
        return "—"
    if g.get("unit") == "%":
        return f"{fnum(v, 1)} %"
    return fnum(v, 0)


# ------------------------------------------------------------------ widgets base
class Bar(QWidget):
    def __init__(self, value: float = 0.0, color: str = theme.AMBER, height: int = 6, parent=None):
        super().__init__(parent)
        self._value = max(0.0, min(1.0, float(value or 0.0)))
        self._color = color
        self.setFixedHeight(height)
        self.setMinimumWidth(24)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def set_value(self, value: float, color: str | None = None) -> None:
        self._value = max(0.0, min(1.0, float(value or 0.0)))
        if color:
            self._color = color
        self.update()

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        r = QRectF(0, 0, self.width(), self.height())
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor("#1B2532"))
        p.drawRoundedRect(r, self.height() / 2, self.height() / 2)
        if self._value > 0:
            w = max(self.height(), r.width() * self._value)
            p.setBrush(QColor(self._color))
            p.drawRoundedRect(QRectF(0, 0, min(w, r.width()), r.height()), r.height() / 2, r.height() / 2)
        p.end()


class ScoreRing(QWidget):
    def __init__(self, value: float | None = None, band: str = "sin_datos", parent=None):
        super().__init__(parent)
        self._value = value
        self._band = band
        self.setFixedSize(156, 156)

    def set_score(self, value: float | None, band: str) -> None:
        self._value = value
        self._band = band
        self.update()

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        size = min(self.width(), self.height())
        rect = QRectF((self.width() - size) / 2 + 13, (self.height() - size) / 2 + 13, size - 26, size - 26)
        p.setPen(QPen(QColor("#24303D"), 10, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        p.drawArc(rect, 225 * 16, -270 * 16)
        color = QColor(BAND_COLORS.get(self._band, theme.FAINT))
        if self._value is not None:
            span = int(-270 * 16 * max(0.0, min(100.0, float(self._value))) / 100.0)
            # pequeño arco mínimo para que se vea el inicio cuando el score es bajo
            p.setPen(QPen(color, 10, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.drawArc(rect, 225 * 16, span if span != 0 else -8)
        cx, cy = self.width() / 2, self.height() / 2
        # eyebrow
        f = theme.eyebrow_font(9)
        f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, 1.5)
        p.setFont(f)
        p.setPen(QColor(theme.FAINT))
        p.drawText(QRectF(0, cy - 46, self.width(), 16), Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter, "SCORE")
        # número
        txt = "—" if self._value is None else f"{int(round(float(self._value)))}"
        p.setFont(theme.display_font(40 if self._value is not None else 34, QFont.Weight.DemiBold))
        p.setPen(QColor(theme.TEXT if self._value is not None else theme.FAINT))
        p.drawText(QRectF(0, cy - 28, self.width(), 54), Qt.AlignmentFlag.AlignCenter, txt)
        # banda
        p.setFont(theme.font(10, QFont.Weight.Bold))
        p.setPen(color if self._value is not None else QColor(theme.FAINT))
        p.drawText(QRectF(0, cy + 26, self.width(), 16), Qt.AlignmentFlag.AlignCenter,
                   BAND_LABELS.get(self._band, "Sin datos").upper())
        p.end()


class Sparkline(QWidget):
    def __init__(self, values: list[float | None], color: str = theme.AMBER, width: int = 64, height: int = 22, parent=None):
        super().__init__(parent)
        self._values = values
        self._color = color
        self.setFixedSize(width, height)

    def paintEvent(self, event) -> None:
        pts = [float(v) for v in self._values if v is not None]
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        if len(pts) < 2:
            p.setPen(QPen(QColor("#2A3746"), 1.5, Qt.PenStyle.DotLine))
            p.drawLine(QPointF(2.0, self.height() / 2.0), QPointF(self.width() - 2.0, self.height() / 2.0))
            p.end()
            return
        lo, hi = min(pts), max(pts)
        rng = hi - lo or 1.0
        n = len(pts)
        xs = [3 + i * (self.width() - 6) / (n - 1) for i in range(n)]
        ys = [self.height() - 4 - (v - lo) / rng * (self.height() - 8) for v in pts]
        p.setPen(QPen(QColor(self._color), 1.7, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        for i in range(n - 1):
            p.drawLine(QPointF(xs[i], ys[i]), QPointF(xs[i + 1], ys[i + 1]))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(self._color))
        p.drawEllipse(QPointF(xs[-1], ys[-1]), 2.4, 2.4)
        p.end()


class KpiTile(QFrame):
    def __init__(self, goal: dict | None = None, info: dict | None = None, parent=None):
        super().__init__(parent)
        self.setProperty("role", "card-soft")
        self.setMinimumHeight(118)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(13, 11, 13, 10)
        lay.setSpacing(5)
        self._goal = goal
        if goal is not None:
            top = QHBoxLayout()
            top.setSpacing(4)
            name = QLabel(goal.get("label", goal.get("id", "")))
            name.setFont(theme.font(11, QFont.Weight.DemiBold))
            name.setStyleSheet(f"color:{theme.MUTED}; background:transparent;")
            top.addWidget(name, 1)
            top.addWidget(_status_badge(goal.get("status", "sin_datos"), 9))
            lay.addLayout(top)
            mid = QHBoxLayout()
            mid.setSpacing(4)
            val = QLabel(_goal_current_text(goal))
            val.setFont(theme.display_font(26, QFont.Weight.DemiBold))
            val.setStyleSheet(f"color:{theme.TEXT if goal.get('current') is not None else theme.FAINT}; background:transparent;")
            mid.addWidget(val)
            mid.addStretch(1)
            spark_vals = [t.get("value") for t in (goal.get("trend") or [])]
            spark_color = STATUS_UI.get(goal.get("status", "sin_datos"), ("", "", theme.FAINT))[2]
            mid.addWidget(Sparkline(spark_vals, spark_color), 0, Qt.AlignmentFlag.AlignBottom)
            lay.addLayout(mid)
            row = QHBoxLayout()
            row.setSpacing(4)
            tgt = QLabel("meta " + _goal_target_text(goal).replace("≥ ", "≥"))
            tgt.setFont(theme.font(10.5, QFont.Weight.DemiBold))
            tgt.setStyleSheet(f"color:{theme.MUTED}; background:transparent;")
            row.addWidget(tgt)
            row.addStretch(1)
            lay.addLayout(row)
            prog = goal.get("progress")
            color = STATUS_UI.get(goal.get("status", "sin_datos"), ("", "", theme.FAINT))[2]
            lay.addWidget(Bar(prog if prog is not None else 0.0, color, 5))
            sub_bits = []
            b = goal.get("baseline")
            if b is not None:
                sub_bits.append(f"Base {fnum(b, 0) if goal.get('unit') != '%' else fnum(b,1) + ' %'}")
            if goal.get("projected") is not None:
                sub_bits.append(f"Proy. {_goal_plain_text(goal, 'projected')}")
            sub = QLabel(" · ".join(sub_bits) or "Sin línea base")
            sub.setStyleSheet(f"color:{theme.FAINT}; font-size:10px; background:transparent;")
            lay.addWidget(sub)
            bench = (goal.get("benchmark") or {}).get("text") if goal.get("benchmark") else ""
            if bench:
                bl = ElidedLabel(bench)
                bl.setFont(theme.font(9.5))
                bl.setStyleSheet(f"color:#8E8A7E; background:transparent;")
                bl.setToolTip(bench)
                lay.addWidget(bl)
        else:
            info = info or {}
            top = QHBoxLayout()
            name = QLabel(info.get("label", ""))
            name.setFont(theme.font(11, QFont.Weight.DemiBold))
            name.setStyleSheet(f"color:{theme.MUTED}; background:transparent;")
            top.addWidget(name, 1)
            if info.get("badge"):
                top.addWidget(badge(info["badge"], info.get("tone", "muted"), 9, "2px 7px"))
            lay.addLayout(top)
            mid = QHBoxLayout()
            mid.setSpacing(4)
            val = QLabel(info.get("value", "—"))
            val.setFont(theme.display_font(26, QFont.Weight.DemiBold))
            val.setStyleSheet(f"color:{theme.TEXT if info.get('value') not in (None, '—') else theme.FAINT}; background:transparent;")
            mid.addWidget(val)
            mid.addStretch(1)
            lay.addLayout(mid)
            sub = QLabel(info.get("sub", ""))
            sub.setWordWrap(True)
            sub.setStyleSheet(f"color:{theme.MUTED}; font-size:10.5px; background:transparent;")
            lay.addWidget(sub)
            lay.addStretch(1)
            extra = QLabel(info.get("extra", ""))
            extra.setStyleSheet(f"color:{theme.FAINT}; font-size:10px; background:transparent;")
            extra.setWordWrap(True)
            lay.addWidget(extra)


# ------------------------------------------------------------------ gráficos
class FunnelWidget(QWidget):
    def __init__(self, stages: list[dict], parent=None):
        super().__init__(parent)
        self._stages = stages or []
        self.setMinimumHeight(max(120, len(self._stages) * 46 + 10))
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w = self.width()
        if not self._stages:
            p.setPen(QColor(theme.FAINT))
            p.setFont(theme.font(12))
            p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, "Sin datos de embudo en este checkpoint.")
            p.end()
            return
        label_w = 148
        val_w = 74
        x0 = label_w + 8
        x1 = max(x0 + 40, w - val_w - 4)
        max_val = max([float(s.get("value") or 0) for s in self._stages] + [1.0])
        max_log = math.log10(max_val + 1) or 1.0
        y = 4.0
        for st in self._stages:
            h = 44.0
            v = float(st.get("value") or 0)
            frac = (math.log10(max(v, 0) + 1) / max_log) if max_log > 0 else 0.0
            frac = max(0.05, min(1.0, frac))
            # etiqueta izquierda
            p.setFont(theme.font(11.5, QFont.Weight.DemiBold))
            p.setPen(QColor(theme.TEXT))
            fm = QFontMetrics(p.font())
            p.drawText(QRectF(0, y, label_w, 20), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                       fm.elidedText(st.get("label", ""), Qt.TextElideMode.ElideRight, label_w))
            # pista + barra
            track = QRectF(x0, y + 3, x1 - x0, 14)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("#141D27"))
            p.drawRoundedRect(track, 7, 7)
            bar_w = (x1 - x0) * frac
            grad = QLinearGradient(x0, 0, x0 + bar_w, 0)
            c = QColor(st.get("color", theme.AMBER))
            grad.setColorAt(0, c)
            c2 = QColor(c)
            c2.setAlpha(150)
            grad.setColorAt(1, c2)
            p.setBrush(grad)
            p.drawRoundedRect(QRectF(x0, y + 3, max(14.0, bar_w), 14), 7, 7)
            # valor a la derecha
            p.setFont(theme.display_font(15, QFont.Weight.DemiBold))
            p.setPen(QColor(theme.TEXT))
            p.drawText(QRectF(w - val_w - 4, y, val_w, 20), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                       str(st.get("display", fnum(v, 0))))
            # nota bajo la barra
            note = st.get("note") or ""
            if note:
                p.setFont(theme.font(10))
                p.setPen(QColor(theme.MUTED))
                fm2 = QFontMetrics(p.font())
                p.drawText(QRectF(x0, y + 21, x1 - x0, 16), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                           fm2.elidedText(note, Qt.TextElideMode.ElideRight, int(x1 - x0)))
            y += h
        p.end()


class TrendChart(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._points: list[tuple[str, float | None]] = []
        self._target: float | None = None
        self._color = theme.AMBER
        self._fmt: Callable[[float | None], str] = lambda v: fnum(v, 0)
        self._empty_text = "Sin datos para graficar."
        self.setMinimumHeight(188)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def set_series(self, points: list[tuple[str, float | None]], target: float | None,
                   color: str, fmt: Callable[[float | None], str]) -> None:
        self._points = points or []
        self._target = target
        self._color = color
        self._fmt = fmt
        self.update()

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h = self.width(), self.height()
        vals = [float(v) for _, v in self._points if v is not None]
        if self._target is not None:
            vals.append(float(self._target))
        if not self._points or not vals:
            p.setPen(QColor(theme.FAINT))
            p.setFont(theme.font(12))
            p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, self._empty_text)
            p.end()
            return
        left, right, top, bottom = 42.0, 12.0, 18.0, 26.0
        plot = QRectF(left, top, max(10.0, w - left - right), max(10.0, h - top - bottom))
        vmin = 0.0
        vmax = max(vals) * 1.12
        if vmax <= vmin:
            vmax = vmin + 1.0
        def y_of(v: float) -> float:
            return plot.bottom() - (v - vmin) / (vmax - vmin) * plot.height()
        # rejilla + etiquetas Y
        p.setFont(theme.font(9.5))
        for i in range(3):
            frac = i / 2.0
            yv = vmin + (vmax - vmin) * frac
            yy = y_of(yv)
            p.setPen(QPen(QColor("#1D2835"), 1, Qt.PenStyle.SolidLine))
            p.drawLine(QPointF(plot.left(), yy), QPointF(plot.right(), yy))
            p.setPen(QColor(theme.FAINT))
            p.drawText(QRectF(0, yy - 8, left - 6, 16), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                       self._fmt(yv).replace(" %", ""))
        # línea de meta
        if self._target is not None and vmin <= float(self._target) <= vmax:
            ty = y_of(float(self._target))
            pen = QPen(QColor(theme.AMBER_BRIGHT), 1.3, Qt.PenStyle.DashLine)
            p.setPen(pen)
            p.drawLine(QPointF(plot.left(), ty), QPointF(plot.right(), ty))
            p.setFont(theme.font(9.5, QFont.Weight.DemiBold))
            p.setPen(QColor(theme.AMBER_BRIGHT))
            label = "meta " + self._fmt(self._target)
            p.drawText(QRectF(plot.left() + 4, ty - 15, 160, 14), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, label)
        n = len(self._points)
        if n == 1:
            xs = [plot.center().x()]
        else:
            xs = [plot.left() + 10 + i * (plot.width() - 20) / (n - 1) for i in range(n)]
        pts = []
        for (label, raw), x in zip(self._points, xs):
            if raw is None:
                pts.append(None)
            else:
                pts.append(QPointF(x, y_of(float(raw))))
        # área bajo la curva
        seg = [pt for pt in pts if pt is not None]
        if len(seg) >= 2:
            path = QPainterPath()
            path.moveTo(seg[0].x(), plot.bottom())
            for pt in seg:
                path.lineTo(pt.x(), pt.y())
            path.lineTo(seg[-1].x(), plot.bottom())
            path.closeSubpath()
            c = QColor(self._color)
            grad = QLinearGradient(0, plot.top(), 0, plot.bottom())
            grad.setColorAt(0, QColor(c.red(), c.green(), c.blue(), 70))
            grad.setColorAt(1, QColor(c.red(), c.green(), c.blue(), 0))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(grad)
            p.drawPath(path)
        # línea (solo tramos continuos)
        p.setPen(QPen(QColor(self._color), 2.4, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        prev = None
        for pt in pts:
            if pt is not None and prev is not None:
                p.drawLine(prev, pt)
            prev = pt if pt is not None else None
        # puntos y etiquetas
        for i, ((label, raw), x) in enumerate(zip(self._points, xs)):
            # etiqueta X
            p.setFont(theme.font(10))
            p.setPen(QColor(theme.MUTED))
            p.drawText(QRectF(x - 38, plot.bottom() + 4, 76, 18), Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignTop, str(label))
            if raw is None:
                continue
            yy = y_of(float(raw))
            last = i == n - 1
            p.setPen(QPen(QColor(self._color), 2))
            p.setBrush(QColor(theme.AMBER_BRIGHT if last else theme.PANEL))
            rad = 4.8 if last else 4.0
            p.drawEllipse(QPointF(x, yy), rad, rad)
            p.setFont(theme.font(10, QFont.Weight.DemiBold))
            p.setPen(QColor(theme.TEXT))
            txt = self._fmt(raw)
            p.drawText(QRectF(x - 44, yy - 22, 88, 15), Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter, txt)
        p.end()


class PiecesBars(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._items: list[dict] = []
        self._source = "shorts"
        self._best_id: str | None = None
        self.setMinimumHeight(130)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def set_items(self, items: list[dict], source: str, best_id: str | None = None) -> None:
        self._items = items or []
        self._source = source
        self._best_id = best_id
        self.setMinimumHeight(max(112, len(self._items) * 42 + 12))
        self.updateGeometry()
        self.update()

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w = self.width()
        if not self._items:
            p.setPen(QColor(theme.FAINT))
            p.setFont(theme.font(12))
            p.drawText(self.rect().adjusted(6, 0, -6, 0), Qt.AlignmentFlag.AlignCenter,
                       "Sin datos de piezas en este checkpoint.")
            p.end()
            return
        max_v = max([float(i.get("vistas") or 0) for i in self._items] + [1.0])
        y = 4.0
        fm = QFontMetrics(theme.font(11.5, QFont.Weight.DemiBold))
        fm_small = QFontMetrics(theme.font(10))
        for i, it in enumerate(self._items):
            title = str(it.get("titulo_corto") or it.get("titulo") or it.get("display_id") or it.get("id") or f"Pieza {i+1}")
            best = (self._source == "shorts" and it.get("id") == self._best_id)
            if best:
                title = "★ " + title
            val = float(it.get("vistas") or 0)
            frac = max(0.03, min(1.0, val / max_v))
            # título (arriba a la izquierda)
            p.setFont(theme.font(11.5, QFont.Weight.DemiBold))
            p.setPen(QColor(theme.AMBER_BRIGHT if best else theme.TEXT))
            p.drawText(QRectF(2, y, w - 100, 17), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                       fm.elidedText(title, Qt.TextElideMode.ElideRight, int(w - 104)))
            # vistas (arriba a la derecha)
            p.setPen(QColor(theme.TEXT))
            p.drawText(QRectF(w - 98, y, 96, 17), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                       fnum(val, 0) + " vistas")
            # barra
            bar_y = y + 21
            bar_h = 8.0
            track = QRectF(2, bar_y, w - 124, bar_h)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor("#141D27"))
            p.drawRoundedRect(track, bar_h / 2, bar_h / 2)
            ret = it.get("retencion_pct")
            if ret is not None:
                rc = float(ret)
                color = theme.GREEN if rc >= 65 else (theme.AMBER if rc >= 50 else "#E8924E")
            elif self._source == "tiktok":
                color = theme.PURPLE
            else:
                color = theme.AMBER
            bw = max(bar_h, track.width() * frac)
            p.setBrush(QColor(color))
            p.drawRoundedRect(QRectF(2, bar_y, bw, bar_h), bar_h / 2, bar_h / 2)
            # métricas a la derecha de la barra
            p.setFont(theme.font(10, QFont.Weight.DemiBold))
            if ret is not None:
                p.setPen(QColor(color))
                subs = it.get("suscriptores")
                txt = f"ret. {fnum(rc, 1)} %"
                if subs:
                    txt += f" · +{fnum(subs, 0)} subs"
                p.drawText(QRectF(w - 118, bar_y - 3, 118, 14), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, txt)
            else:
                likes = it.get("likes")
                txt = f"♥ {fnum(likes, 0)}" if likes is not None else ""
                p.setPen(QColor(theme.MUTED))
                p.drawText(QRectF(w - 118, bar_y - 3, 118, 14), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, txt)
            y += 42.0
        p.end()


class TrafficBar(QWidget):
    def __init__(self, sources: list[dict], parent=None):
        super().__init__(parent)
        self._sources = sources or []
        rows = max(1, math.ceil(len(self._sources) / 2))
        self.setMinimumHeight(34 + rows * 22)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w = self.width()
        if not self._sources:
            p.setPen(QColor(theme.FAINT))
            p.setFont(theme.font(12))
            p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, "Sin datos de fuentes de tráfico.")
            p.end()
            return
        total = sum(float(s.get("pct") or 0) for s in self._sources) or 1.0
        bar = QRectF(2, 2, w - 4, 16)
        path = QPainterPath()
        path.addRoundedRect(bar, 8, 8)
        p.setClipPath(path)
        x = bar.left()
        for i, s in enumerate(self._sources):
            seg = (float(s.get("pct") or 0) / total) * bar.width()
            p.fillRect(QRectF(x, bar.top(), seg + 0.5, bar.height()), QColor(PALETTE[i % len(PALETTE)]))
            x += seg
        p.setClipping(False)
        # leyenda en dos columnas
        p.setFont(theme.font(10.5))
        col_w = w / 2.0
        for i, s in enumerate(self._sources):
            col, row = i % 2, i // 2
            lx = 2 + col * col_w
            ly = 30 + row * 22
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(PALETTE[i % len(PALETTE)]))
            p.drawRoundedRect(QRectF(lx, ly + 4, 9, 9), 2, 2)
            p.setPen(QColor(theme.MUTED))
            txt = f"{s.get('label', '')} {fnum(s.get('pct'), 1)} %"
            fm = QFontMetrics(p.font())
            p.drawText(QRectF(lx + 14, ly, col_w - 18, 17), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter,
                       fm.elidedText(txt, Qt.TextElideMode.ElideRight, int(col_w - 18)))
        p.end()


class TimelineWidget(QWidget):
    def __init__(self, data: dict, parent=None):
        super().__init__(parent)
        self._data = data
        self.setMinimumHeight(58)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        w, h = self.width(), self.height()
        campaign = self._data.get("campaign") or {}
        window = float(campaign.get("window_hours") or 168.0)
        snaps = self._data.get("snapshots") or []
        x0, x1 = 18.0, w - 18.0
        yy = 18.0
        p.setPen(QPen(QColor("#2A3746"), 2))
        p.drawLine(QPointF(x0, yy), QPointF(x1, yy))
        def xof(hours: float) -> float:
            return x0 + (x1 - x0) * max(0.0, min(1.0, hours / window if window else 0.0))
        captured_hours = []
        labels_to_draw: list[tuple[float, float, str, bool]] = []
        for s in snaps:
            h = s.get("hours_from_start")
            if h is None:
                continue
            captured_hours.append(float(h))
            x = xof(float(h))
            is_last = s is snaps[-1]
            is_base = s.get("kind") == "base"
            color = theme.AMBER_BRIGHT if is_last else (theme.FAINT if is_base else theme.BLUE)
            p.setPen(QPen(QColor(color), 2))
            p.setBrush(QColor(color if is_last else theme.PANEL))
            r = 6.0 if is_last else 4.2
            p.drawEllipse(QPointF(x, yy), r, r)
            labels_to_draw.append((x, float(h), str(s.get("label") or ""), is_last))
        # etiquetas sin solaparse: primero las importantes (última y posteriores), luego el resto
        labels_to_draw.sort(key=lambda t: (t[3], t[1]), reverse=True)
        placed: list[QRectF] = []
        p.setFont(theme.font(10))
        fm = QFontMetrics(p.font())
        for x, h, label, is_last in labels_to_draw:
            lw = max(32.0, float(fm.horizontalAdvance(label)) + 6.0)
            if h == 0:
                lx = max(2.0, x - 4.0)
            elif h >= window - 1:
                lx = min(w - lw - 2.0, x - lw + 4.0)
            else:
                lx = max(2.0, min(w - lw - 2.0, x - lw / 2.0))
            rect = QRectF(lx, yy + 9, lw, 16)
            if any(rect.intersects(r0.adjusted(-3, 0, 3, 0)) for r0 in placed):
                continue
            placed.append(rect)
            p.setFont(theme.font(10, QFont.Weight.DemiBold if is_last else QFont.Weight.Normal))
            p.setPen(QColor(theme.TEXT if is_last else theme.MUTED))
            p.drawText(rect, int(Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter), label)
        # checkpoints estándar no capturados (24/48/72/168 h)
        for mark in (24.0, 48.0, 72.0, window):
            if mark <= 0:
                continue
            if any(abs(mark - ch) <= 2.0 for ch in captured_hours):
                continue
            # no dibujar 24h/48h si ya están dentro de las horas capturadas con otro nombre? se muestran huecos
            x = xof(mark)
            p.setPen(QPen(QColor("#43546A"), 1.4, Qt.PenStyle.DotLine))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawEllipse(QPointF(x, yy), 3.8, 3.8)
            if mark == window:
                p.setFont(theme.font(10))
                p.setPen(QColor(theme.FAINT))
                p.drawText(QRectF(x - 60, yy + 9, 60, 16), Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, "7d")
        p.end()


# ------------------------------------------------------------------ tarjetas
def _card(title: str, subtitle: str | None = None) -> tuple[QFrame, QVBoxLayout, QHBoxLayout]:
    card = QFrame()
    card.setProperty("role", "card")
    lay = QVBoxLayout(card)
    lay.setContentsMargins(16, 13, 16, 13)
    lay.setSpacing(9)
    head = QHBoxLayout()
    head.setSpacing(8)
    ey = eyebrow(title)
    ey.setStyleSheet(f"color:{theme.AMBER}; background:transparent;")
    head.addWidget(ey)
    if subtitle:
        sub = QLabel(subtitle)
        sub.setStyleSheet(f"color:{theme.FAINT}; font-size:10.5px; background:transparent;")
        head.addWidget(sub)
    head.addStretch(1)
    lay.addLayout(head)
    return card, lay, head


class SummaryCard(QFrame):
    def __init__(self, data: dict, parent=None):
        super().__init__(parent)
        self.setProperty("role", "card")
        self.setStyleSheet(
            f"QFrame[role='card'] {{ background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 #141C24, stop:1 {theme.PANEL});"
            f"border:1px solid {theme.BORDER_SOFT}; border-radius:14px; }}"
        )
        root = QHBoxLayout(self)
        root.setContentsMargins(18, 14, 18, 14)
        root.setSpacing(14)
        score = data.get("score") or {}
        ring = ScoreRing(score.get("value"), score.get("band") or "sin_datos")
        root.addWidget(ring, 0, Qt.AlignmentFlag.AlignVCenter)

        mid = QVBoxLayout()
        mid.setSpacing(5)
        top = QHBoxLayout()
        top.setSpacing(6)
        top.addWidget(eyebrow("Resumen de campaña"))
        camp = data.get("campaign") or {}
        if camp.get("status"):
            top.addWidget(badge(camp["status"], "green" if camp["status"] == "ACTIVA" else "muted", 9, "2px 7px"))
        if camp.get("budget"):
            top.addWidget(badge(camp["budget"], "dark", 9, "2px 7px"))
        top.addStretch(1)
        mid.addLayout(top)
        verdict = data.get("verdict") or {}
        resumen = verdict.get("resumen") or "Sin resumen disponible."
        rl = QLabel(resumen)
        rl.setWordWrap(True)
        rl.setFont(theme.font(12.5))
        rl.setStyleSheet(f"color:{theme.TEXT}; background:transparent;")
        rl.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        mid.addWidget(rl)
        if verdict.get("veredicto"):
            vl = QLabel("Veredicto: " + verdict["veredicto"])
            vl.setWordWrap(True)
            vl.setFont(theme.font(11.5, QFont.Weight.DemiBold))
            vl.setStyleSheet(f"color:{theme.AMBER_BRIGHT}; background:transparent;")
            mid.addWidget(vl)
        accion = verdict.get("accion_recomendada") or ""
        if accion:
            box = QFrame()
            box.setObjectName("actionBox")
            box.setStyleSheet(
                f"QFrame#actionBox {{ background:{theme.PANEL_2}; border:none; border-left:3px solid {theme.AMBER}; border-radius:7px; }}"
            )
            bl = QVBoxLayout(box)
            bl.setContentsMargins(11, 7, 10, 7)
            bl.setSpacing(2)
            k = QLabel("ACCIÓN RECOMENDADA")
            k.setFont(theme.eyebrow_font(9))
            k.setStyleSheet(f"color:{theme.AMBER}; background:transparent;")
            a = QLabel(accion)
            a.setWordWrap(True)
            a.setFont(theme.font(12))
            a.setStyleSheet(f"color:{theme.TEXT}; background:transparent;")
            a.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
            bl.addWidget(k)
            bl.addWidget(a)
            mid.addWidget(box)
        if verdict.get("fuente"):
            fl = ElidedLabel("Fuente: " + str(verdict["fuente"]))
            fl.setStyleSheet(f"color:{theme.FAINT}; font-size:10.5px; background:transparent;")
            fl.setToolTip(str(verdict["fuente"]))
            mid.addWidget(fl)
        if verdict.get("manual"):
            ml = QLabel("Textos con edición manual")
            ml.setStyleSheet(f"color:{theme.AMBER}; font-size:10px; background:transparent;")
            mid.addWidget(ml)
        mid.addStretch(1)
        root.addLayout(mid, 1)

        # bloque derecho: último checkpoint
        right_host = QWidget()
        right_host.setFixedWidth(150)
        rl2 = QVBoxLayout(right_host)
        rl2.setContentsMargins(0, 0, 0, 0)
        rl2.setSpacing(3)
        latest = data.get("latest") or {}
        rl2.addWidget(eyebrow("Último dato", theme.FAINT))
        lv = QLabel(str(latest.get("label") or "Sin datos"))
        lv.setFont(theme.display_font(25, QFont.Weight.DemiBold))
        lv.setStyleSheet(f"color:{theme.TEXT}; background:transparent;")
        rl2.addWidget(lv)
        ld = QLabel(fdate(latest.get("captured_at")) if latest.get("captured_at") else "—")
        ld.setStyleSheet(f"color:{theme.MUTED}; font-size:11px; background:transparent;")
        rl2.addWidget(ld)
        if latest.get("window_pct") is not None:
            wp = float(latest["window_pct"])
            wrow = QHBoxLayout()
            wrow.setSpacing(5)
            wl = QLabel(f"Ventana {fnum(wp * 100, 1)} %")
            wl.setStyleSheet(f"color:{theme.MUTED}; font-size:10.5px; background:transparent;")
            wrow.addWidget(wl)
            wrow.addStretch(1)
            rl2.addLayout(wrow)
            rl2.addWidget(Bar(wp, theme.BLUE, 5))
            rem = latest.get("remaining_hours")
            if rem is not None:
                rm = QLabel(f"Faltan {fnum(rem, 1)} h de {fnum(camp.get('window_hours') or 168, 0)} h")
                rm.setStyleSheet(f"color:{theme.FAINT}; font-size:10px; background:transparent;")
                rl2.addWidget(rm)
        rl2.addStretch(1)
        root.addWidget(right_host, 0, Qt.AlignmentFlag.AlignTop)


class AlertsCard(QFrame):
    def __init__(self, alerts: list[dict], parent=None):
        super().__init__(parent)
        self.setProperty("role", "card")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 12, 16, 12)
        lay.setSpacing(7)
        h = QHBoxLayout()
        ey = eyebrow("Alertas y señales")
        ey.setStyleSheet(f"color:{theme.AMBER}; background:transparent;")
        h.addWidget(ey)
        h.addStretch(1)
        lay.addLayout(h)
        if not alerts:
            e = QLabel("Sin alertas: todas las reglas están dentro de rango.")
            e.setStyleSheet(f"color:{theme.MUTED}; font-size:12px; background:transparent;")
            lay.addWidget(e)
            return
        for a in alerts:
            sev = a.get("severity", "info")
            label, tone = ALERT_UI.get(sev, ("Info", "blue"))
            row = QFrame()
            row.setObjectName("alertRow")
            row.setStyleSheet(
                f"QFrame#alertRow {{ background:rgba(255,255,255,0.025); border:none; border-radius:7px; }}"
            )
            rl = QHBoxLayout(row)
            rl.setContentsMargins(8, 6, 10, 6)
            rl.setSpacing(8)
            b = badge(label, tone, 9, "2px 7px")
            rl.addWidget(b, 0, Qt.AlignmentFlag.AlignTop)
            t = QLabel(a.get("text", ""))
            t.setWordWrap(True)
            t.setFont(theme.font(12))
            t.setStyleSheet(f"color:{theme.TEXT}; background:transparent;")
            rl.addWidget(t, 1)
            lay.addWidget(row)


class GoalsCard(QFrame):
    def __init__(self, goals: list[dict], parent=None):
        super().__init__(parent)
        self.setProperty("role", "card")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 13, 16, 13)
        lay.setSpacing(7)
        h = QHBoxLayout()
        ey = eyebrow("Scorecard de metas")
        ey.setStyleSheet(f"color:{theme.AMBER}; background:transparent;")
        h.addWidget(ey)
        h.addStretch(1)
        note = QLabel("Baseline → actual → objetivo (7 días)")
        note.setStyleSheet(f"color:{theme.FAINT}; font-size:10.5px; background:transparent;")
        h.addWidget(note)
        lay.addLayout(h)
        grid = QGridLayout()
        grid.setHorizontalSpacing(8)
        grid.setVerticalSpacing(7)
        headers = ["META", "BASE", "ACTUAL", "OBJETIVO", "PROYECCIÓN", "PROGRESO", "ESTADO"]
        for c, txt in enumerate(headers):
            hl = QLabel(txt)
            hl.setFont(theme.eyebrow_font(9))
            hl.setStyleSheet(f"color:{theme.FAINT}; background:transparent;")
            hl.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter if c == 0 else Qt.AlignmentFlag.AlignCenter)
            grid.addWidget(hl, 0, c)
        if not goals:
            e = QLabel("Sin metas detectadas en CAMPANA.md ni ediciones manuales.")
            e.setStyleSheet(f"color:{theme.MUTED}; font-size:12px; background:transparent; padding:10px 0;")
            grid.addWidget(e, 1, 0, 1, len(headers))
        for r, g in enumerate(goals, start=1):
            name_box = QWidget()
            nl = QHBoxLayout(name_box)
            nl.setContentsMargins(0, 0, 0, 0)
            nl.setSpacing(5)
            nm = QLabel(g.get("label", g.get("id", "")))
            nm.setFont(theme.font(12, QFont.Weight.DemiBold))
            nm.setStyleSheet(f"color:{theme.TEXT}; background:transparent;")
            nm.setWordWrap(True)
            nl.addWidget(nm, 1)
            if g.get("manual"):
                nl.addWidget(badge("manual", "amber", 8, "1px 5px"), 0, Qt.AlignmentFlag.AlignTop)
            grid.addWidget(name_box, r, 0)
            def cell(txt: str, color: str = theme.TEXT, weight: QFont.Weight = QFont.Weight.Medium, align=Qt.AlignmentFlag.AlignCenter) -> QLabel:
                lab = QLabel(txt)
                lab.setFont(theme.font(11.5, weight))
                lab.setStyleSheet(f"color:{color}; background:transparent;")
                lab.setAlignment(align | Qt.AlignmentFlag.AlignVCenter)
                return lab
            grid.addWidget(cell(_goal_plain_text(g, "baseline"), theme.MUTED, align=Qt.AlignmentFlag.AlignRight), r, 1)
            grid.addWidget(cell(_goal_plain_text(g, "current"), theme.TEXT, QFont.Weight.DemiBold, Qt.AlignmentFlag.AlignRight), r, 2)
            grid.addWidget(cell(_goal_plain_text(g, "target").replace("+", "+") if g.get("kind") != "delta" else "+" + fnum(g.get("target") or 0, 0), theme.TEXT, align=Qt.AlignmentFlag.AlignRight), r, 3)
            grid.addWidget(cell(_goal_plain_text(g, "projected"), theme.MUTED, align=Qt.AlignmentFlag.AlignRight), r, 4)
            prog_host = QWidget()
            pl = QHBoxLayout(prog_host)
            pl.setContentsMargins(0, 0, 0, 0)
            pl.setSpacing(5)
            pr = g.get("progress")
            color = STATUS_UI.get(g.get("status", "sin_datos"), ("", "", theme.FAINT))[2]
            pl.addWidget(Bar(pr if pr is not None else 0.0, color, 6), 1)
            pct = QLabel("—" if pr is None else f"{int(round(float(pr) * 100))} %")
            pct.setFont(theme.font(10.5, QFont.Weight.DemiBold))
            pct.setStyleSheet(f"color:{theme.MUTED}; background:transparent;")
            pct.setFixedWidth(34)
            pct.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            pl.addWidget(pct)
            grid.addWidget(prog_host, r, 5)
            sb = _status_badge(g.get("status", "sin_datos"), 9)
            grid.addWidget(sb, r, 6, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            if r < len(goals):
                line = QFrame()
                line.setFixedHeight(1)
                line.setStyleSheet(f"background:{theme.BORDER_SOFT}; border:none;")
                grid.addWidget(line, r, 0, 1, len(headers))
        grid.setColumnStretch(0, 3)
        grid.setColumnStretch(1, 1)
        grid.setColumnStretch(2, 1)
        grid.setColumnStretch(3, 1)
        grid.setColumnStretch(4, 1)
        grid.setColumnStretch(5, 2)
        grid.setColumnStretch(6, 1)
        lay.addLayout(grid)
        # nota manual/proyección
        foot = QLabel("Proyección lineal al cierre de la ventana según el último tramo medido. Las filas marcadas «manual» tienen objetivo o peso editados a mano.")
        foot.setWordWrap(True)
        foot.setStyleSheet(f"color:{theme.FAINT}; font-size:10.5px; background:transparent;")
        lay.addWidget(foot)


class FunnelCard(QFrame):
    def __init__(self, stages: list[dict], parent=None):
        super().__init__(parent)
        self.setProperty("role", "card")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 13, 16, 13)
        lay.setSpacing(8)
        h = QHBoxLayout()
        ey = eyebrow("Embudo de conversión")
        ey.setStyleSheet(f"color:{theme.AMBER}; background:transparent;")
        h.addWidget(ey)
        h.addStretch(1)
        note = QLabel("escala logarítmica · cada 100 impresiones")
        note.setStyleSheet(f"color:{theme.FAINT}; font-size:10.5px; background:transparent;")
        h.addWidget(note)
        lay.addLayout(h)
        lay.addWidget(FunnelWidget(stages))
        lay.addStretch(1)


class TrendCard(QFrame):
    def __init__(self, goals: list[dict], snapshots: list[dict], parent=None):
        super().__init__(parent)
        self.setProperty("role", "card")
        self._goals = [g for g in goals if any(t.get("value") is not None for t in (g.get("trend") or []))]
        self._buttons: list[tuple[QPushButton, dict]] = []
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 13, 16, 13)
        lay.setSpacing(8)
        h = QHBoxLayout()
        ey = eyebrow("Tendencia por checkpoint")
        ey.setStyleSheet(f"color:{theme.AMBER}; background:transparent;")
        h.addWidget(ey)
        h.addStretch(1)
        lay.addLayout(h)
        self.chips_host = QWidget()
        chips = QHBoxLayout(self.chips_host)
        chips.setContentsMargins(0, 0, 0, 0)
        chips.setSpacing(4)
        for g in self._goals:
            b = QPushButton(TREND_LABELS.get(g.get("id"), g.get("label", g.get("id"))))
            b.setProperty("role", "seg")
            b.setCheckable(True)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setStyleSheet(
                f"QPushButton {{ background:transparent; border:none; border-radius:6px; padding:4px 8px;"
                f"color:{theme.MUTED}; font-size:10.5px; font-weight:600; }}"
                f"QPushButton:hover {{ color:{theme.TEXT}; }}"
                f"QPushButton:checked {{ background:{theme.PANEL_3}; color:{theme.AMBER_BRIGHT}; }}"
            )
            b.clicked.connect(lambda _=False, gg=g: self._select(gg))
            chips.addWidget(b)
            self._buttons.append((b, g))
        chips.addStretch(1)
        lay.addWidget(self.chips_host)
        self.chart = TrendChart()
        lay.addWidget(self.chart)
        self._summary = QLabel("")
        self._summary.setWordWrap(True)
        self._summary.setStyleSheet(f"color:{theme.MUTED}; font-size:10.5px; background:transparent;")
        lay.addWidget(self._summary)
        if self._goals:
            self._select(self._goals[0])
        else:
            self.chips_host.hide()
            self.chart._empty_text = "Sin checkpoints con datos; el gráfico aparecerá tras la primera medición."
            self.chart.update()

    def _select(self, goal: dict) -> None:
        for b, g in self._buttons:
            b.setChecked(g is goal)
        is_rate = goal.get("unit") == "%"
        is_delta = goal.get("kind") == "delta"
        points = [(str(t.get("label") or ""), t.get("value")) for t in (goal.get("trend") or [])]
        # en metas delta (suscriptores/seguidores) graficamos el total absoluto
        target = goal.get("target_raw") if is_delta else goal.get("target")
        color = STATUS_UI.get(goal.get("status", "sin_datos"), ("", "", theme.AMBER))[2]
        fmt = (lambda v: f"{fnum(v, 1)} %") if is_rate else (lambda v: fnum(v, 0))
        self.chart.set_series(points, target, color if goal.get("status") != "sin_datos" else theme.AMBER, fmt)
        src = f"Serie de {goal.get('label', '')}"
        if is_delta:
            src += " (total acumulado del canal; línea de meta = base + objetivo)"
        elif target is not None:
            src += f" (línea de meta: {fmt(target)})"
        self._summary.setText(src + ".")


class PiecesCard(QFrame):
    def __init__(self, pieces: dict, parent=None):
        super().__init__(parent)
        self.setProperty("role", "card")
        self._pieces = pieces or {}
        self._source = "shorts"
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 13, 16, 13)
        lay.setSpacing(8)
        h = QHBoxLayout()
        h.setSpacing(6)
        ey = eyebrow("Piezas")
        ey.setStyleSheet(f"color:{theme.AMBER}; background:transparent;")
        h.addWidget(ey)
        h.addStretch(1)
        self.btn_shorts = QPushButton("Shorts YouTube")
        self.btn_tiktok = QPushButton("TikTok")
        for b in (self.btn_shorts, self.btn_tiktok):
            b.setCheckable(True)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setStyleSheet(
                f"QPushButton {{ background:transparent; border:none; border-radius:6px; padding:4px 8px;"
                f"color:{theme.MUTED}; font-size:10.5px; font-weight:600; }}"
                f"QPushButton:hover {{ color:{theme.TEXT}; }}"
                f"QPushButton:checked {{ background:{theme.PANEL_3}; color:{theme.AMBER_BRIGHT}; }}"
            )
            h.addWidget(b)
        lay.addLayout(h)
        self.btn_shorts.clicked.connect(lambda: self._show("shorts"))
        self.btn_tiktok.clicked.connect(lambda: self._show("tiktok"))
        self.bars = PiecesBars()
        lay.addWidget(self.bars)
        self.note = QLabel("")
        self.note.setWordWrap(True)
        self.note.setStyleSheet(f"color:{theme.FAINT}; font-size:10.5px; background:transparent;")
        lay.addWidget(self.note)
        has_tk = bool(self._pieces.get("tiktok"))
        if not has_tk:
            self.btn_tiktok.setEnabled(False)
            self.btn_tiktok.setToolTip("Sin videos de TikTok con datos en los checkpoints")
        self._show("shorts")

    def _show(self, source: str) -> None:
        self._source = source
        self.btn_shorts.setChecked(source == "shorts")
        self.btn_tiktok.setChecked(source == "tiktok")
        if source == "shorts":
            items = self._pieces.get("shorts") or []
            self.bars.set_items(items, "shorts", self._pieces.get("best_short"))
            self.note.setText("Retención «se quedaron»: referencia 65–75 %. ★ = mejor Short por vistas. Barra verde ≥65 %, ámbar 50–65 %, naranja <50 %.")
        else:
            items = self._pieces.get("tiktok") or []
            self.bars.set_items(items, "tiktok", None)
            self.note.setText("Vistas y «me gusta» por video de TikTok en el último checkpoint con datos.")


class TrafficCard(QFrame):
    def __init__(self, traffic: dict, kpis: dict, parent=None):
        super().__init__(parent)
        self.setProperty("role", "card")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 13, 16, 13)
        lay.setSpacing(8)
        ey = eyebrow("Fuentes de tráfico")
        ey.setStyleSheet(f"color:{theme.AMBER}; background:transparent;")
        lay.addWidget(ey)
        sources = (traffic or {}).get("sources") or []
        lay.addWidget(TrafficBar(sources))
        ext = (traffic or {}).get("external_pct")
        target = (traffic or {}).get("target_external_pct")
        row = QHBoxLayout()
        row.setSpacing(6)
        k = QLabel("Tráfico externo")
        k.setStyleSheet(f"color:{theme.MUTED}; font-size:11px; background:transparent;")
        row.addWidget(k)
        if ext is not None:
            v = QLabel(f"{fnum(ext, 1)} %")
            v.setFont(theme.font(13, QFont.Weight.DemiBold))
            v.setStyleSheet(f"color:{theme.TEXT}; background:transparent;")
            row.addWidget(v)
            if target is not None:
                target_lbl = f"meta ≥ {fnum(target, 1)} %".replace(".", ",")
                ok = ext >= float(target)
                row.addWidget(badge("cumple" if ok else "bajo meta", "green" if ok else "amber", 9, "2px 7px"))
                tl = QLabel(target_lbl)
                tl.setStyleSheet(f"color:{theme.FAINT}; font-size:10.5px; background:transparent;")
                row.addWidget(tl)
            elif kpis.get("external_from"):
                fr = QLabel(f"último dato: {kpis['external_from']}")
                fr.setStyleSheet(f"color:{theme.FAINT}; font-size:10.5px; background:transparent;")
                row.addWidget(fr)
        else:
            v = QLabel("sin dato")
            v.setStyleSheet(f"color:{theme.FAINT}; font-size:11px; background:transparent;")
            row.addWidget(v)
            if target is not None:
                tl = QLabel(f"meta ≥ {fnum(target, 1)} %".replace(".", ","))
                tl.setStyleSheet(f"color:{theme.FAINT}; font-size:10.5px; background:transparent;")
                row.addWidget(tl)
        row.addStretch(1)
        lay.addLayout(row)
        note = QLabel("Mezcla de fuentes del video largo en el último checkpoint que la reporta.")
        note.setWordWrap(True)
        note.setStyleSheet(f"color:{theme.FAINT}; font-size:10.5px; background:transparent;")
        lay.addWidget(note)
        lay.addStretch(1)


class ReportsFooterCard(QFrame):
    reportRequested = pyqtSignal(str)
    allReportsRequested = pyqtSignal()

    def __init__(self, informes: list[dict], verdict: dict, source_files: list[str], parent=None):
        super().__init__(parent)
        self.setProperty("role", "card")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 12, 16, 12)
        lay.setSpacing(7)
        h = QHBoxLayout()
        ey = eyebrow("Informes de la campaña")
        ey.setStyleSheet(f"color:{theme.AMBER}; background:transparent;")
        h.addWidget(ey)
        h.addStretch(1)
        b_all = make_button("Ver todos los informes", "arrow-up-right", "ghost", color=theme.MUTED, icon_size=13, on_click=self.allReportsRequested.emit)
        b_all.setStyleSheet("QPushButton { padding:4px 8px; font-size:11px; }")
        h.addWidget(b_all)
        lay.addLayout(h)
        if not informes:
            e = QLabel("Aún no hay informes Markdown ni evaluaciones registradas para esta campaña.")
            e.setStyleSheet(f"color:{theme.MUTED}; font-size:12px; background:transparent;")
            lay.addWidget(e)
        for r in informes[:4]:
            row = QHBoxLayout()
            row.setSpacing(8)
            d = QLabel(str(r.get("report_date") or "—"))
            d.setStyleSheet(f"color:{theme.FAINT}; font-size:10.5px; background:transparent;")
            d.setFixedWidth(80)
            row.addWidget(d)
            title = ElidedLabel(str(r.get("title") or "Informe"))
            title.setFont(theme.font(11.5))
            title.setStyleSheet(f"color:{theme.TEXT}; background:transparent;")
            title.setToolTip(str(r.get("title") or ""))
            row.addWidget(title, 1)
            if r.get("id"):
                b = make_button("Abrir", "file", "ghost", color=theme.AMBER_BRIGHT, icon_size=13,
                                on_click=lambda _=False, rid=r["id"]: self.reportRequested.emit(rid))
                b.setStyleSheet("QPushButton { padding:3px 8px; font-size:10.5px; }")
                row.addWidget(b)
            else:
                tag = QLabel("Markdown")
                tag.setStyleSheet(f"color:{theme.FAINT}; font-size:10px; background:transparent;")
                row.addWidget(tag)
            lay.addLayout(row)
        sep = QLabel("")
        sep.setFixedHeight(1)
        sep.setStyleSheet(f"background:{theme.BORDER_SOFT};")
        lay.addWidget(sep)
        note = QLabel(f"Resumen automático de {len(source_files)} archivos de la campaña. "
                      "La lectura completa, matices y citas siguen en los informes Markdown; aquí se resume y grafica, sin sustituirlos.")
        note.setWordWrap(True)
        note.setStyleSheet(f"color:{theme.FAINT}; font-size:10.5px; background:transparent;")
        lay.addWidget(note)


# ------------------------------------------------------------------ diálogo de edición
class ScorecardEditDialog(BaseDialog):
    def __init__(self, parent, data: dict):
        super().__init__(parent, "Editar scorecard",
                         "Los textos y metas manuales se conservan al regenerar el scorecard. Deja un objetivo o peso vacío para usar el valor automático.", 720, 760)
        self._data = data
        manual = data.get("manual") or {}
        verdict = data.get("verdict") or {}
        self._manual = manual
        # textos
        self.chk_auto = QCheckBox("Quitar edición manual de textos (volver a resumen/acción automáticos)")
        has_text_manual = bool(manual.get("resumen") or manual.get("veredicto") or manual.get("accion_recomendada"))
        self.chk_auto.setChecked(False)
        self.chk_auto.setStyleSheet(f"color:{theme.TEXT}; font-size:12px;")
        self.body.addWidget(self.chk_auto)
        def _lbl(t: str) -> QLabel:
            l = QLabel(t)
            l.setFont(theme.font(11, QFont.Weight.DemiBold))
            l.setStyleSheet(f"color:{theme.MUTED};")
            return l
        self.body.addWidget(_lbl("Resumen de campaña"))
        self.ed_resumen = QPlainTextEdit(str(manual.get("resumen") or verdict.get("resumen") or ""))
        self.ed_resumen.setFixedHeight(78)
        self.body.addWidget(self.ed_resumen)
        self.body.addWidget(_lbl("Veredicto (opcional; una frase)"))
        self.ed_veredicto = QPlainTextEdit(str(manual.get("veredicto") or verdict.get("veredicto") or ""))
        self.ed_veredicto.setFixedHeight(48)
        self.body.addWidget(self.ed_veredicto)
        self.body.addWidget(_lbl("Acción recomendada"))
        self.ed_accion = QPlainTextEdit(str(manual.get("accion_recomendada") or verdict.get("accion_recomendada") or ""))
        self.ed_accion.setFixedHeight(56)
        self.body.addWidget(self.ed_accion)
        self.chk_auto.toggled.connect(self._toggle_auto)
        self._toggle_auto(False)
        # metas
        self.body.addWidget(hline(theme.BORDER_SOFT))
        self.body.addWidget(_lbl("Metas: objetivo manual y peso (vacío = automático)"))
        self._goal_edits: dict[str, tuple[QLineEdit, QLineEdit, dict]] = {}
        mg_manual = manual.get("goals") if isinstance(manual.get("goals"), dict) else {}
        grid = QGridLayout()
        grid.setHorizontalSpacing(8)
        grid.setVerticalSpacing(5)
        for c, txt in enumerate(("META", "AUTO", "OBJETIVO MANUAL", "PESO")):
            hl = QLabel(txt)
            hl.setFont(theme.eyebrow_font(9))
            hl.setStyleSheet(f"color:{theme.FAINT};")
            grid.addWidget(hl, 0, c)
        for r, g in enumerate(data.get("goals") or [], start=1):
            gid = g["id"]
            nm = QLabel(g.get("label", gid))
            nm.setFont(theme.font(11.5, QFont.Weight.DemiBold))
            nm.setStyleSheet(f"color:{theme.TEXT};")
            grid.addWidget(nm, r, 0)
            auto = QLabel(f"{_goal_plain_text(g, 'target')} · peso {fnum(g.get('weight', 1), 0)}")
            auto.setStyleSheet(f"color:{theme.FAINT}; font-size:11px;")
            grid.addWidget(auto, r, 1)
            m = mg_manual.get(gid) if isinstance(mg_manual.get(gid), dict) else {}
            et = QLineEdit("" if m.get("target") is None else str(m.get("target")))
            et.setPlaceholderText("auto")
            et.setFixedWidth(86)
            ew = QLineEdit("" if m.get("weight") is None else str(m.get("weight")))
            ew.setPlaceholderText("auto")
            ew.setFixedWidth(64)
            grid.addWidget(et, r, 2)
            grid.addWidget(ew, r, 3)
            self._goal_edits[gid] = (et, ew, g)
        grid.setColumnStretch(0, 1)
        self.body.addLayout(grid)
        self.error_lbl = QLabel("")
        self.error_lbl.setStyleSheet(f"color:{theme.RED}; font-size:11.5px;")
        self.error_lbl.hide()
        self.body.addWidget(self.error_lbl)
        self._result_manual: dict | None = None
        self.add_footer("Guardar cambios", self._accept)

    def _toggle_auto(self, checked: bool) -> None:
        for w in (self.ed_resumen, self.ed_veredicto, self.ed_accion):
            w.setEnabled(not checked)

    def _accept(self) -> None:
        manual: dict[str, Any] = {}
        if not self.chk_auto.isChecked():
            for key, widget in (("resumen", self.ed_resumen), ("veredicto", self.ed_veredicto), ("accion_recomendada", self.ed_accion)):
                txt = widget.toPlainText().strip()
                if txt:
                    manual[key] = txt
        goals_manual: dict[str, dict] = {}
        for gid, (et, ew, g) in self._goal_edits.items():
            item: dict[str, Any] = {}
            t = et.text().strip().replace(",", ".")
            w = ew.text().strip().replace(",", ".")
            if t:
                try:
                    tv = float(t)
                    if tv <= 0:
                        raise ValueError
                    if g.get("kind") == "rate" and tv > 100:
                        raise ValueError
                    item["target"] = tv
                except ValueError:
                    self._show_error(f"Objetivo inválido para «{g.get('label', gid)}»: usa un número positivo.")
                    return
            if w:
                try:
                    wv = float(w)
                    if wv <= 0:
                        raise ValueError
                    item["weight"] = wv
                except ValueError:
                    self._show_error(f"Peso inválido para «{g.get('label', gid)}»: usa un número positivo.")
                    return
            if item:
                goals_manual[gid] = item
        if goals_manual:
            manual["goals"] = goals_manual
        self._result_manual = manual
        self.accept()

    def _show_error(self, text: str) -> None:
        self.error_lbl.setText(text)
        self.error_lbl.show()

    def manual(self) -> dict:
        return self._result_manual or {}


# ------------------------------------------------------------------ pestaña
def build_funnel_stages(data: dict) -> list[dict]:
    k = data.get("kpis") or {}
    stages: list[dict] = []
    imp = k.get("impresiones")
    views = k.get("vistas_video")
    if imp is not None:
        stages.append({"label": "Impresiones", "value": float(imp), "display": fnum(imp, 0), "color": theme.BLUE,
                       "note": "miniaturas mostradas"})
    if views is not None:
        bits = []
        if imp and imp > 0:
            bits.append(f"{fnum(views / imp * 100, 1)} % de impresiones")
        ctr = k.get("ctr_pct")
        if ctr is not None:
            bits.append(f"CTR {fnum(ctr, 1)} %")
        stages.append({"label": "Vistas del video", "value": float(views), "display": fnum(views, 0),
                       "color": theme.AMBER, "note": " · ".join(bits)})
    ret = k.get("retencion_pct")
    if ret is not None:
        dur = k.get("duracion_media") or ""
        stages.append({"label": "Retención media", "value": float(ret), "display": f"{fnum(ret, 1)} %",
                       "color": theme.GREEN, "note": (f"{dur} vistos de media" if dur else "Retención media")})
    delta = k.get("suscriptores_delta")
    if delta is not None:
        subs = k.get("suscriptores")
        note = f"canal: {fnum(subs, 0)} suscriptores" if subs is not None else "desde la línea base"
        stages.append({"label": "Suscriptores nuevos", "value": float(max(delta, 0)), "display": ("+" if delta >= 0 else "") + fnum(delta, 0),
                       "color": theme.PURPLE, "note": note})
    return stages


def build_kpi_items(data: dict) -> list[tuple[str, Any]]:
    goals = data.get("goals") or []
    k = data.get("kpis") or {}
    items: list[tuple[str, Any]] = [("goal", g) for g in goals]
    goal_ids = {g.get("id") for g in goals}
    ext_from = k.get("external_from")
    extras = [
        ("impresiones", lambda: {"label": "Impresiones", "value": fnum(k.get("impresiones"), 0),
                                 "sub": f"CTR {fnum(k.get('ctr_pct'), 1)} % · {fnum(k.get('vistas_video'), 0)} vistas",
                                 "extra": "Exposición del video largo"}),
        ("tiktok_vistas", lambda: {"label": "Vistas TikTok", "value": fnum(k.get("tiktok_vistas"), 0),
                                   "sub": f"{fnum(k.get('tiktok_likes'), 0)} me gusta · {k.get('tiktok_delta') if k.get('tiktok_delta') is not None else '—'} seguidores nuevos",
                                   "extra": f"Perfil con {fnum(k.get('tiktok_seguidores'), 0)} seguidores"}),
        ("trafico_externo", lambda: {"label": "Tráfico externo", "value": (f"{fnum(k.get('external_pct'), 1)} %" if k.get("external_pct") is not None else "—"),
                                     "sub": (f"Último dato: checkpoint {ext_from}" if ext_from else "Sin dato de tráfico externo"),
                                     "extra": "Reddit, Quora, Spotify y otros"}),
    ]
    for key, fn in extras:
        if len(items) >= 8:
            break
        if key in goal_ids:
            continue
        info = fn()
        if key == "tiktok_vistas" and k.get("tiktok_vistas") is None:
            continue
        items.append(("info", info))
    return items[:8]


class ScorecardTab(QWidget):
    reportRequested = pyqtSignal(str)
    openReportsRequested = pyqtSignal()
    scorecardSaved = pyqtSignal()

    def __init__(self, service, project: dict, parent=None):
        super().__init__(parent)
        self.service = service
        self.store = service.store
        self.project = project
        self.pid = project["id"]
        self._campaigns: list[dict] = []
        self._campaign: dict | None = None
        self._data: dict | None = None
        self._busy = False
        self._build()
        QTimer.singleShot(0, self._initial_load)

    def _build(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 4, 0, 0)
        root.setSpacing(9)
        top = QHBoxLayout()
        top.setSpacing(8)
        self.combo = QComboBox()
        self.combo.setMinimumWidth(250)
        self.combo.currentIndexChanged.connect(self._on_combo)
        top.addWidget(self.combo)
        top.addStretch(1)
        self.btn_rebuild = make_button("Regenerar", "refresh", "outline", color=theme.MUTED, icon_size=14, on_click=self._on_rebuild)
        self.btn_edit = make_button("Editar", "pen", "outline", color=theme.AMBER_BRIGHT, icon_size=14, on_click=self._on_edit)
        self.btn_export = make_button("Exportar", "download", "outline", color=theme.AMBER_BRIGHT, icon_size=14, on_click=self._on_export)
        self.btn_report = make_button("Abrir informe", "file", "primary", color="#1A1206", icon_size=14, on_click=self._on_open_report)
        for b in (self.btn_rebuild, self.btn_edit, self.btn_export, self.btn_report):
            b.setStyleSheet(b.styleSheet() + " QPushButton { padding:6px 11px; font-size:11.5px; }")
            top.addWidget(b)
        root.addLayout(top)
        title_row = QHBoxLayout()
        title_row.setSpacing(10)
        self.title_lbl = QLabel("Scorecard de campaña")
        self.title_lbl.setFont(theme.display_font(20, QFont.Weight.DemiBold))
        self.title_lbl.setStyleSheet(f"color:{theme.TEXT}; background:transparent;")
        title_row.addWidget(self.title_lbl)
        self.meta_lbl = QLabel("")
        self.meta_lbl.setStyleSheet(f"color:{theme.MUTED}; font-size:11.5px; background:transparent;")
        self.meta_lbl.setWordWrap(True)
        title_row.addWidget(self.meta_lbl, 1)
        root.addLayout(title_row)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.host = QWidget()
        self.content = QVBoxLayout(self.host)
        self.content.setContentsMargins(0, 2, 8, 12)
        self.content.setSpacing(11)
        self.scroll.setWidget(self.host)
        root.addWidget(self.scroll, 1)
        self._set_buttons(False)

    def _set_buttons(self, has_data: bool, can_edit: bool | None = None) -> None:
        self.btn_rebuild.setEnabled(bool(self._campaigns) and not self._busy)
        self.btn_edit.setEnabled(bool(has_data) and not self._busy)
        self.btn_export.setEnabled(bool(has_data) and not self._busy)
        self.btn_report.setEnabled(bool(has_data) and not self._busy)

    def _initial_load(self) -> None:
        self._reload_campaigns()

    def _reload_campaigns(self) -> None:
        try:
            self._campaigns = self.service.list_campaigns() or []
        except Exception as exc:
            self._campaigns = []
            self._show_error(f"No se pudieron listar las campañas: {exc}")
            return
        self.combo.blockSignals(True)
        self.combo.clear()
        selected = None
        for i, c in enumerate(self._campaigns):
            title = re.sub(r"^Campaña\s+", "", str(c.get("title") or ""))
            self.combo.addItem(f"{c.get('episode', '')} · {title}"[:58], c.get("dir"))
            if c.get("project_id") == self.pid:
                selected = i
        if self._campaigns and selected is None:
            # el proyecto actual no tiene campaña: mostrar aviso y dejar el selector para ver otra
            ep = self.project.get("episode") or self.pid.upper()
            self.combo.insertItem(0, f"— {ep} sin campaña · ver otra —", "")
            selected = 0
        elif selected is None:
            selected = 0
        if self._campaigns:
            self.combo.setCurrentIndex(selected)
        self.combo.blockSignals(False)
        if not self._campaigns:
            self._campaign = None
            self._data = None
            self.title_lbl.setText("Scorecard de campaña")
            self.meta_lbl.setText("")
            self._set_buttons(False)
            empty = QWidget()
            el = QVBoxLayout(empty)
            el.setContentsMargins(0, 30, 0, 0)
            es = EmptyState("chart", "Sin campaña de marketing para este proyecto",
                            "El scorecard aparece cuando existe Marketing/CAMPANA_EPxx_.../ con CAMPANA.md, baseline_*.json o resultados/checkpoint_*.json. "
                            "Los informes Markdown siguen disponibles en la pestaña «Evaluaciones e informes IA».",
                            "Volver a buscar", "refresh")
            es.actionClicked.connect(self._reload_campaigns)
            el.addWidget(es)
            clear_layout(self.content)
            self.content.addWidget(empty)
            self.content.addStretch(1)
            return
        self._load_campaign(selected)

    def _on_combo(self, index: int) -> None:
        if 0 <= index < self.combo.count():
            self._load_campaign(index)

    def _show_no_campaign_for_project(self) -> None:
        self._campaign = None
        self._data = None
        ep = self.project.get("episode") or self.pid.upper()
        self.title_lbl.setText(f"Scorecard · {ep}")
        self.meta_lbl.setText("Este proyecto aún no tiene campaña en Marketing/ · puedes elegir otra campaña en el selector")
        self._set_buttons(False)
        self.btn_rebuild.setEnabled(False)
        clear_layout(self.content)
        box = QFrame()
        box.setProperty("role", "card")
        bl = QVBoxLayout(box)
        bl.setContentsMargins(22, 26, 22, 26)
        bl.setSpacing(8)
        t = QLabel(f"{ep} todavía no tiene campaña de marketing")
        t.setFont(theme.display_font(18, QFont.Weight.DemiBold))
        t.setAlignment(Qt.AlignmentFlag.AlignCenter)
        bl.addWidget(t)
        m = QLabel("Cuando exista Marketing/CAMPANA_EPxx_.../ con CAMPANA.md, baseline_*.json o resultados/checkpoint_*.json, "
                   "el scorecard aparecerá aquí automáticamente. También puedes abrir otra campaña desde el selector de arriba.")
        m.setWordWrap(True)
        m.setAlignment(Qt.AlignmentFlag.AlignCenter)
        m.setStyleSheet(f"color:{theme.MUTED}; font-size:12.5px;")
        bl.addWidget(m)
        self.content.addWidget(box)
        self.content.addStretch(1)

    def _load_campaign(self, index: int, rebuild: bool = False) -> None:
        if index < 0 or index >= self.combo.count():
            return
        data_dir = self.combo.itemData(index)
        camp = next((c for c in self._campaigns if c.get("dir") == data_dir), None)
        if camp is None:
            self._show_no_campaign_for_project()
            return
        self._campaign = camp
        try:
            data = self.service.get_scorecard(camp.get("project_id", self.pid), campaign_dir=camp.get("dir"), rebuild=rebuild)
        except Exception as exc:
            self._data = None
            self._show_error(f"No se pudo cargar el scorecard: {exc}")
            self._set_buttons(False)
            return
        if not data:
            self._data = None
            self._show_error("No se pudo generar el scorecard de esta campaña.")
            self._set_buttons(False)
            return
        self._data = data
        self._render(data)

    def _show_error(self, message: str) -> None:
        clear_layout(self.content)
        box = QFrame()
        box.setProperty("role", "card")
        bl = QVBoxLayout(box)
        bl.setContentsMargins(18, 16, 18, 16)
        bl.setSpacing(8)
        ic = QLabel()
        from ..widgets import pixmap
        ic.setPixmap(pixmap("alert", theme.AMBER, 24))
        bl.addWidget(ic)
        t = QLabel("No se pudo mostrar el scorecard")
        t.setFont(theme.display_font(18, QFont.Weight.DemiBold))
        bl.addWidget(t)
        m = QLabel(message)
        m.setWordWrap(True)
        m.setStyleSheet(f"color:{theme.MUTED}; font-size:12px;")
        bl.addWidget(m)
        self.content.addWidget(box)
        self.content.addStretch(1)

    def _render(self, data: dict) -> None:
        camp = data.get("campaign") or {}
        latest = data.get("latest") or {}
        self.title_lbl.setText(str(camp.get("title") or "Scorecard de campaña"))
        meta_bits = []
        if camp.get("episode"):
            meta_bits.append(str(camp["episode"]))
        if camp.get("status"):
            meta_bits.append(str(camp["status"]).capitalize())
        if latest.get("label"):
            s = f"Último dato: {latest['label']}"
            if latest.get("captured_at"):
                s += f" ({fdate(latest['captured_at'])})"
            if latest.get("window_pct") is not None:
                s += f" · ventana {fnum(float(latest['window_pct']) * 100, 1)} %"
            if latest.get("remaining_hours") is not None:
                s += f" · faltan {fnum(latest['remaining_hours'], 1)} h"
            meta_bits.append(s)
        else:
            meta_bits.append("Sin checkpoint posterior a la línea base")
        self.meta_lbl.setText("  ·  ".join(meta_bits))
        self._set_buttons(True)

        clear_layout(self.content)
        add = self.content.addWidget
        add(SummaryCard(data))
        add(self._timeline_card(data))
        add(AlertsCard(data.get("alerts") or []))
        # grid de KPIs
        grid_card = QFrame()
        grid_card.setProperty("role", "card")
        gl = QVBoxLayout(grid_card)
        gl.setContentsMargins(16, 13, 16, 13)
        gl.setSpacing(9)
        gh = QHBoxLayout()
        ey = eyebrow("Indicadores clave")
        ey.setStyleSheet(f"color:{theme.AMBER}; background:transparent;")
        gh.addWidget(ey)
        gh.addStretch(1)
        leg = QLabel("● cumple   ● en ritmo   ● en riesgo   ● no cumple")
        leg.setStyleSheet(f"color:{theme.FAINT}; font-size:10.5px; background:transparent;")
        gh.addWidget(leg)
        gl.addLayout(gh)
        grid = QGridLayout()
        grid.setHorizontalSpacing(9)
        grid.setVerticalSpacing(9)
        items = build_kpi_items(data)
        for i, (kind, payload) in enumerate(items):
            tile = KpiTile(goal=payload if kind == "goal" else None, info=payload if kind == "info" else None)
            grid.addWidget(tile, i // 4, i % 4)
        for c in range(4):
            grid.setColumnStretch(c, 1)
        gl.addLayout(grid)
        add(grid_card)
        add(GoalsCard(data.get("goals") or []))
        row1 = QHBoxLayout()
        row1.setSpacing(11)
        funnel_card = FunnelCard(build_funnel_stages(data))
        trend_card = TrendCard(data.get("goals") or [], data.get("snapshots") or [])
        row1.addWidget(funnel_card, 1)
        row1.addWidget(trend_card, 1)
        add(_wrap_layout(row1)) if False else None
        w1 = QWidget(); w1.setLayout(row1); add(w1)
        row2 = QHBoxLayout()
        row2.setSpacing(11)
        pieces_card = PiecesCard(data.get("pieces") or {})
        traffic_card = TrafficCard(data.get("traffic") or {}, data.get("kpis") or {})
        row2.addWidget(pieces_card, 5)
        row2.addWidget(traffic_card, 4)
        w2 = QWidget(); w2.setLayout(row2); add(w2)
        if len(self._campaigns) > 1:
            add(self._comparison_card())
        footer = ReportsFooterCard(data.get("informes") or [], data.get("verdict") or {}, data.get("source_files") or [])
        footer.reportRequested.connect(self.reportRequested.emit)
        footer.allReportsRequested.connect(self.openReportsRequested.emit)
        add(footer)
        self.content.addStretch(1)

    def _comparison_card(self) -> QFrame:
        card, lay, head = _card("Campañas del canal", "score y último checkpoint de cada episodio")
        grid = QGridLayout()
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(6)
        for c, txt in enumerate(("EPISODIO", "CAMPAÑA", "SCORE", "ÚLTIMO DATO", "")):
            hl = QLabel(txt)
            hl.setFont(theme.eyebrow_font(9))
            hl.setStyleSheet(f"color:{theme.FAINT}; background:transparent;")
            grid.addWidget(hl, 0, c)
        current_dir = (self._campaign or {}).get("dir")
        for r, c in enumerate(self._campaigns, start=1):
            try:
                d = self.service.get_scorecard(c.get("project_id", ""), campaign_dir=c.get("dir"))
            except Exception:
                d = None
            sc = (d or {}).get("score") or {}
            band = sc.get("band") or "sin_datos"
            ep_lbl = QLabel(str(c.get("episode") or "—"))
            ep_lbl.setFont(theme.font(11.5, QFont.Weight.Bold))
            ep_lbl.setStyleSheet(f"color:{theme.AMBER_BRIGHT}; background:transparent;")
            grid.addWidget(ep_lbl, r, 0)
            title = ElidedLabel(str(c.get("title") or ""))
            title.setFont(theme.font(11.5))
            title.setStyleSheet(f"color:{theme.TEXT}; background:transparent;")
            grid.addWidget(title, r, 1)
            if sc.get("value") is not None:
                sv = QLabel(f"{fnum(sc['value'], 0)}/100 · {BAND_LABELS.get(band, band)}")
                sv.setFont(theme.font(11.5, QFont.Weight.DemiBold))
                sv.setStyleSheet(f"color:{BAND_COLORS.get(band, theme.MUTED)}; background:transparent;")
            else:
                sv = QLabel("— sin checkpoint")
                sv.setStyleSheet(f"color:{theme.FAINT}; font-size:11px; background:transparent;")
            grid.addWidget(sv, r, 2)
            latest_lbl = QLabel(str((d or {}).get("latest", {}).get("label") or "—") if d else "—")
            latest_lbl.setStyleSheet(f"color:{theme.MUTED}; font-size:11px; background:transparent;")
            grid.addWidget(latest_lbl, r, 3)
            if c.get("dir") == current_dir:
                here = QLabel("viendo")
                here.setStyleSheet(f"color:{theme.FAINT}; font-size:10.5px; background:transparent;")
                grid.addWidget(here, r, 4)
            else:
                b = make_button("Ver", "arrow-up-right", "ghost", color=theme.AMBER_BRIGHT, icon_size=13,
                                on_click=lambda _=False, dd=c.get("dir"): self._select_campaign_by_dir(dd))
                b.setStyleSheet("QPushButton { padding:3px 8px; font-size:10.5px; }")
                grid.addWidget(b, r, 4)
        grid.setColumnStretch(1, 1)
        lay.addLayout(grid)
        return card

    def _select_campaign_by_dir(self, target_dir: str) -> None:
        for i in range(self.combo.count()):
            if self.combo.itemData(i) == target_dir:
                self.combo.setCurrentIndex(i)
                return

    def _timeline_card(self, data: dict) -> QFrame:
        card = QFrame()
        card.setProperty("role", "card")
        lay = QVBoxLayout(card)
        lay.setContentsMargins(16, 11, 16, 10)
        lay.setSpacing(4)
        h = QHBoxLayout()
        ey = eyebrow("Línea de tiempo")
        ey.setStyleSheet(f"color:{theme.AMBER}; background:transparent;")
        h.addWidget(ey)
        h.addStretch(1)
        latest = data.get("latest") or {}
        camp = data.get("campaign") or {}
        bits = []
        if latest.get("window_pct") is not None:
            bits.append(f"Ventana {fnum(float(latest['window_pct']) * 100, 1)} %")
        if latest.get("remaining_hours") is not None:
            bits.append(f"faltan {fnum(latest['remaining_hours'], 1)} h")
        if camp.get("end"):
            bits.append(f"cierre {fdate(camp.get('end'))}")
        note = QLabel("  ·  ".join(bits))
        note.setStyleSheet(f"color:{theme.FAINT}; font-size:10.5px; background:transparent;")
        h.addWidget(note)
        lay.addLayout(h)
        lay.addWidget(TimelineWidget(data))
        return card

    def _on_rebuild(self) -> None:
        if not self._campaign or self._busy:
            return
        self._busy = True
        self._set_buttons(True)
        try:
            self.service.rebuild_scorecard(self._campaign.get("project_id", self.pid), campaign_dir=self._campaign.get("dir"))
            self._busy = False
            self._load_campaign(max(0, self.combo.currentIndex()))
            Toast.show(self, "Scorecard regenerado desde los archivos de la campaña")
            self.scorecardSaved.emit()
        except Exception as exc:
            self._busy = False
            self._set_buttons(bool(self._data))
            Toast.show(self, f"No se pudo regenerar: {exc}", "error", 4200)

    def _on_edit(self) -> None:
        if not self._data or not self._campaign:
            return
        dlg = ScorecardEditDialog(self, self._data)
        if dlg.exec():
            manual = dlg.manual()
            try:
                data = self.service.save_scorecard_manual(self._campaign.get("project_id", self.pid), manual,
                                                         campaign_dir=self._campaign.get("dir"))
            except Exception as exc:
                Toast.show(self, f"No se pudo guardar: {exc}", "error", 4200)
                return
            self._data = data
            self._render(data)
            Toast.show(self, "Scorecard actualizado · cambio versionado en Git local")
            self.scorecardSaved.emit()

    def _on_export(self) -> None:
        if not self._data or not self._campaign:
            return
        menu = QMenu(self)
        for label, handler in (
            ("PNG del panel (.png)", self._export_png),
            ("Informe PDF (.pdf)", lambda: self._export_report("pdf")),
            ("Informe HTML (.html)", lambda: self._export_report("html")),
        ):
            act = QAction(label, menu)
            act.triggered.connect(lambda _checked=False, h=handler: h())
            menu.addAction(act)
        menu.exec(self.btn_export.mapToGlobal(self.btn_export.rect().bottomLeft()))

    def _export_png(self):
        """Captura el panel completo del Scorecard y lo guarda/versiona como PNG."""
        if not self._data or not self._campaign:
            return None
        try:
            self.content.activate()
            self.host.adjustSize()
            pix = self.host.grab()
            if pix.isNull():
                raise RuntimeError("no se pudo capturar el panel")
            ba = QByteArray()
            buf = QBuffer(ba)
            buf.open(QIODevice.OpenModeFlag.WriteOnly)
            ok = pix.save(buf, "PNG")
            buf.close()
            if not ok:
                raise RuntimeError("no se pudo codificar el PNG")
            res = self.service.save_scorecard_png(
                self._campaign.get("project_id", self.pid), bytes(ba),
                campaign_dir=self._campaign.get("dir"),
            )
            Toast.show(self, f"PNG exportado · {res.get('rel_path') or res.get('path')}")
            return res
        except Exception as exc:
            Toast.show(self, f"No se pudo exportar el PNG: {exc}", "error", 4500)
            return None

    def _export_report(self, fmt: str):
        """Exporta el informe del Scorecard a PDF o HTML y lo versiona en Git local."""
        if not self._data or not self._campaign:
            return None
        try:
            res = self.service.export_scorecard(
                self._campaign.get("project_id", self.pid), fmt=fmt,
                campaign_dir=self._campaign.get("dir"),
            )
            Toast.show(self, f"{fmt.upper()} exportado · {res.get('rel_path') or res.get('path')}")
            return res
        except Exception as exc:
            Toast.show(self, f"No se pudo exportar el {fmt.upper()}: {exc}", "error", 4500)
            return None

    def _on_open_report(self) -> None:
        data = self._data or {}
        rid = (data.get("verdict") or {}).get("fuente_id") or ""
        if not rid:
            for r in data.get("informes") or []:
                if r.get("id"):
                    rid = r["id"]
                    break
        if rid:
            self.reportRequested.emit(rid)
        else:
            self.openReportsRequested.emit()

    def refresh(self, *_args) -> None:
        if self._campaigns:
            self._load_campaign(max(0, self.combo.currentIndex()))

    def stop(self) -> None:
        pass


def _wrap_layout(layout) -> QWidget:
    w = QWidget()
    w.setLayout(layout)
    return w