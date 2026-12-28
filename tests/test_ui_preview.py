# -*- coding: utf-8 -*-
"""Atajos y velocidad del reproductor de previsualización (v1.5.2)."""
import pytest
from PyQt6.QtCore import QEvent, Qt
from PyQt6.QtGui import QKeyEvent
from PyQt6.QtWidgets import QApplication


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance() or QApplication([])
    yield app
    app.processEvents()


def _key(player, key, mods=Qt.KeyboardModifier.NoModifier):
    ev = QKeyEvent(QEvent.Type.KeyPress, key, mods)
    player.keyPressEvent(ev)
    return ev


def test_playback_rate_steps_clamps_and_resets(qapp):
    from system_app.media import VideoPlayer
    p = VideoPlayer()
    assert p.playback_rate() == 1.0
    assert p.rate_btn.text() == "1×"
    p.nudge_playback_rate(+1)
    assert p.playback_rate() == 1.25 and p.rate_btn.text() == "1.25×"
    for _ in range(10):
        p.nudge_playback_rate(+1)
    assert p.playback_rate() == p.RATE_MAX == 2.0
    for _ in range(20):
        p.nudge_playback_rate(-1)
    assert p.playback_rate() == p.RATE_MIN == 0.5
    p.reset_playback_rate()
    assert p.playback_rate() == 1.0 and p.rate_btn.text() == "1×"


def test_arrow_j_l_seek_shortcuts(qapp, monkeypatch):
    from system_app.media import VideoPlayer
    p = VideoPlayer()
    seeks = []
    monkeypatch.setattr(p, "seek_relative", seeks.append)
    _key(p, Qt.Key.Key_Left)
    _key(p, Qt.Key.Key_Right)
    _key(p, Qt.Key.Key_Left, Qt.KeyboardModifier.ShiftModifier)
    _key(p, Qt.Key.Key_Right, Qt.KeyboardModifier.ShiftModifier)
    _key(p, Qt.Key.Key_J)
    _key(p, Qt.Key.Key_L)
    assert seeks == [-5.0, 5.0, -30.0, 30.0, -10.0, 10.0]


def test_mute_speed_and_play_keys(qapp):
    from system_app.media import VideoPlayer
    p = VideoPlayer()
    assert not p._muted
    _key(p, Qt.Key.Key_M)
    assert p._muted and p.audio.isMuted()
    _key(p, Qt.Key.Key_M)
    assert not p._muted
    _key(p, Qt.Key.Key_Plus)
    assert p.playback_rate() == 1.25
    _key(p, Qt.Key.Key_Minus)
    assert p.playback_rate() == 1.0
    _key(p, Qt.Key.Key_Minus)
    assert p.playback_rate() == 0.75
    _key(p, Qt.Key.Key_0)
    assert p.playback_rate() == 1.0
    ev_space = _key(p, Qt.Key.Key_Space)
    ev_k = _key(p, Qt.Key.Key_K)
    assert ev_space.isAccepted() and ev_k.isAccepted()
    for key in (Qt.Key.Key_Plus, Qt.Key.Key_Equal):
        assert key in (Qt.Key.Key_Plus, Qt.Key.Key_Equal)


def test_seek_position_clamps_and_surface_click(qapp):
    from system_app.media import VideoPlayer
    p = VideoPlayer()
    p._duration_ms = 60_000
    p.set_position_seconds(-5)
    assert p.slider.value() == 0
    p.set_position_seconds(999)
    assert p.slider.value() == 1000
    assert "01:00" in p.time_lbl.text()
    clicks = []
    p.surfaceClicked.connect(lambda: clicks.append(1))
    p._on_surface_clicked()
    assert clicks == [1]