"""Pruebas de la extensión C (binding ctypes) y del respaldo Python."""
from __future__ import annotations

import math
import struct
import wave

from system_app import media, native


def pcm_sine(n: int, freq: float = 3.0, channels: int = 1, amp: int = 20000) -> bytes:
    vals = []
    for i in range(n):
        base = int(amp * math.sin(2 * math.pi * freq * i / n))
        for c in range(channels):
            vals.append(base if c == 0 else -base // 2)
    return struct.pack("<%dh" % len(vals), *vals)


def test_native_info_shape():
    info = native.native_info()
    assert set(info) >= {"available", "library", "source", "error", "compiler"}
    if info["compiler"]:
        b = native.build_native(force=False)
        assert b.get("ok") is True, b


def test_peaks_c_match_python():
    raw = pcm_sine(50_000, freq=7.0)
    py = native.waveform_peaks_python(raw, 150, 1)
    c = native.waveform_peaks_s16(raw, 150, 1)
    assert len(py) == len(c) == 150
    assert max(abs(a - b) for a, b in zip(py, c)) < 1e-12
    assert max(c) <= 1.0 and min(c) >= 0.0
    assert abs(max(c) - 1.0) < 1e-9


def test_peaks_stereo_silence_and_short_buffers():
    stereo = pcm_sine(10_000, channels=2)
    py = native.waveform_peaks_python(stereo, 64, 2)
    c = native.waveform_peaks_s16(stereo, 64, 2)
    assert max(abs(a - b) for a, b in zip(py, c)) < 1e-12
    assert native.waveform_peaks_s16(b"\x00\x00" * 5000, 32) == [0.0] * 32
    assert native.waveform_peaks_s16(b"", 12) == [0.0] * 12
    short = struct.pack("<hhh", 100, -32768, 500)
    peaks = native.waveform_peaks_s16(short, 12)
    assert len(peaks) == 12 and max(peaks) == 1.0
    fallback = native.waveform_peaks_s16(pcm_sine(1000), 20, prefer_native=False)
    assert fallback == native.waveform_peaks_python(pcm_sine(1000), 20, 1)


def test_rms_s16_matches_reference():
    raw = pcm_sine(20_000, amp=12345)
    vals = struct.unpack("<%dh" % (len(raw) // 2), raw)
    expected = math.sqrt(sum(v * v for v in vals) / len(vals)) / 32768.0
    assert abs(native.rms_s16(raw) - expected) < 1e-6
    assert native.rms_s16(b"") == 0.0


def test_compute_peaks_wav_with_cache(tmp_path):
    wav = tmp_path / "tono.wav"
    with wave.open(str(wav), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(24000)
        wf.writeframes(pcm_sine(24000, freq=5.0))
    cache_dir = tmp_path / "waveforms"
    media.set_waveform_cache_dir(cache_dir)
    try:
        p1 = media.compute_peaks(wav, 80, use_cache=True)
        assert len(p1) == 80 and abs(max(p1) - 1.0) < 1e-9
        cached = media.load_cached_peaks(wav, 80)
        assert cached is not None and len(cached) == 80
        assert max(abs(a - b) for a, b in zip(cached, p1)) < 1e-4
        files = list(cache_dir.glob("*.json"))
        assert len(files) == 1
        p2 = media.compute_peaks(wav, 80, use_cache=True)
        assert p2 == cached
        ref = native.waveform_peaks_python(pcm_sine(24000, freq=5.0), 80, 1)
        assert max(abs(a - b) for a, b in zip(ref, p1)) < 1e-5
    finally:
        media.set_waveform_cache_dir(None)
    assert media.compute_peaks(tmp_path / "no_existe.wav") == []