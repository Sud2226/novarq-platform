"""Original music + sound design, synthesised per reel (no third-party recordings).

Produces a nostalgic lo-fi bed (pad, electric-piano arpeggio, bass, soft drums, vinyl hiss),
a tape-rewind effect for the time-travel beat, whooshes on cuts and a closing chime. Voice
clips (if any) are mixed on top with automatic ducking. Output: 48 kHz stereo WAV.
"""
from __future__ import annotations

import subprocess
from pathlib import Path

import numpy as np
from scipy.io import wavfile
from scipy.signal import butter, lfilter, sosfilt

SR = 48_000

# Chord progressions as MIDI notes (root position voicings, mid register)
PROGRESSIONS = [
    [[62, 66, 69, 73], [59, 62, 66, 69], [55, 59, 62, 66], [57, 61, 64, 67]],  # Dmaj7 Bm7 Gmaj7 A7
    [[60, 64, 67, 71], [57, 60, 64, 67], [53, 57, 60, 64], [55, 59, 62, 65]],  # Cmaj7 Am7 Fmaj7 G7
    [[64, 67, 71, 74], [60, 64, 67, 71], [62, 65, 69, 72], [59, 62, 66, 69]],  # Em7 Cmaj7 Dm7 Bm7
]


def midi_hz(n: float) -> float:
    return 440.0 * 2 ** ((n - 69) / 12)


def _env(n: int, attack: float, release: float) -> np.ndarray:
    a, r = max(1, int(attack * SR)), max(1, int(release * SR))
    e = np.ones(n, np.float32)
    e[:min(a, n)] = np.linspace(0, 1, min(a, n), dtype=np.float32)
    if r < n:
        e[-r:] *= np.linspace(1, 0, r, dtype=np.float32)
    return e


def _lowpass(x: np.ndarray, hz: float, order: int = 2) -> np.ndarray:
    b, a = butter(order, hz / (SR / 2), btype="low")
    return lfilter(b, a, x).astype(np.float32)


def _place(buf: np.ndarray, sig: np.ndarray, start: int, gain: float = 1.0) -> None:
    if start >= len(buf):
        return
    end = min(len(buf), start + len(sig))
    buf[start:end] += sig[: end - start] * gain


def synth_music(duration: float, seed: int = 0, bpm: float = 84.0) -> np.ndarray:
    rng = np.random.default_rng(seed)
    prog = PROGRESSIONS[seed % len(PROGRESSIONS)]
    n = int(duration * SR) + SR
    pad, keys, bass, drums = (np.zeros(n, np.float32) for _ in range(4))
    beat = 60.0 / bpm
    bar = 4 * beat
    t_bar = np.arange(int(bar * SR)) / SR
    for b in range(int(duration / bar) + 2):
        chord = prog[b % len(prog)]
        s0 = int(b * bar * SR)
        # pad: detuned saws, filtered, slow swell
        chunk = np.zeros_like(t_bar, dtype=np.float32)
        for note in chord:
            for det in (-0.08, 0.0, 0.08):
                f = midi_hz(note + det)
                chunk += (2 * ((t_bar * f) % 1.0) - 1).astype(np.float32)
        chunk = _lowpass(chunk / (len(chord) * 3), 1100) * _env(len(chunk), 0.9, 0.9)
        _place(pad, chunk, s0, 0.55)
        # bass on beats 1 and 3
        root = chord[0] - 24
        for k in (0, 2):
            ln = int(beat * 1.6 * SR)
            tb = np.arange(ln) / SR
            sig = np.sin(2 * np.pi * midi_hz(root) * tb).astype(np.float32) * np.exp(-tb * 2.2).astype(np.float32)
            _place(bass, sig * _env(ln, 0.01, 0.08), s0 + int(k * beat * SR), 0.6)
        # electric-piano arpeggio in swung eighths
        pattern = [0, 1, 2, 3, 2, 1, 3, 2]
        for k, idx in enumerate(pattern):
            on = (k * beat / 2) + (beat * 0.08 if k % 2 else 0)
            ln = int(beat * 1.2 * SR)
            tk = np.arange(ln) / SR
            f = midi_hz(chord[idx] + 12)
            vel = 0.55 + 0.25 * rng.random()
            sig = (np.sin(2 * np.pi * f * tk) + 0.35 * np.sin(4 * np.pi * f * tk) * np.exp(-tk * 9)) * np.exp(-tk * 3.2)
            _place(keys, sig.astype(np.float32) * _env(ln, 0.004, 0.1), s0 + int(on * SR), 0.16 * vel)
        # drums
        for k in range(4):
            st = s0 + int(k * beat * SR)
            if k in (0, 2) or (k == 3 and b % 2):
                ln = int(0.35 * SR)
                tk = np.arange(ln) / SR
                f = 50 + 70 * np.exp(-tk * 30)
                kick = np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-tk * 9)
                _place(drums, kick.astype(np.float32), st, 0.55)
            if k in (1, 3):
                ln = int(0.18 * SR)
                sn = rng.standard_normal(ln).astype(np.float32) * np.exp(-np.arange(ln) / SR * 22).astype(np.float32)
                _place(drums, _lowpass(sn, 3500), st, 0.20)
            for h in (0, 0.5):
                ln = int(0.05 * SR)
                hat = rng.standard_normal(ln).astype(np.float32) * np.exp(-np.arange(ln) / SR * 80).astype(np.float32)
                hat = hat - _lowpass(hat, 6000)
                _place(drums, hat, st + int(h * beat * SR), 0.07)
    hiss = _lowpass(rng.standard_normal(n).astype(np.float32), 5000) * 0.012
    crackle = np.zeros(n, np.float32)
    idx = rng.integers(0, n, size=int(duration * 9))
    crackle[idx] = rng.uniform(-0.25, 0.25, size=len(idx)).astype(np.float32)
    crackle = _lowpass(crackle, 2500)
    left = pad * 0.9 + keys * 1.1 + bass + drums + hiss + crackle
    right = pad * 1.1 + keys * 0.9 + bass + drums + hiss * 0.9 + crackle
    mix = np.stack([left, right], axis=1)[: int(duration * SR)]
    mix = np.tanh(mix * 1.2) * 0.8
    return (mix / (np.max(np.abs(mix)) + 1e-6) * 0.55).astype(np.float32)


def whoosh(seconds: float = 0.6, seed: int = 0) -> np.ndarray:
    rng = np.random.default_rng(seed)
    n = int(seconds * SR)
    noise = rng.standard_normal(n).astype(np.float32)
    out = np.zeros(n, np.float32)
    steps = 12
    for i in range(steps):  # band sweep
        a, b = i * n // steps, (i + 1) * n // steps
        lo = 300 + 3000 * (i / steps)
        sos = butter(2, [lo / (SR / 2), min(0.99, (lo * 2.2) / (SR / 2))], btype="band", output="sos")
        out[a:b] = sosfilt(sos, noise[a:b])
    e = np.sin(np.linspace(0, np.pi, n)) ** 2
    return out * e.astype(np.float32) * 0.5


def rewind(seconds: float = 2.4, seed: int = 1) -> np.ndarray:
    """Tape-rewind style effect: fast descending warble + chattering noise."""
    rng = np.random.default_rng(seed)
    n = int(seconds * SR)
    t = np.arange(n) / SR
    f = 1800 * np.exp(-t * 1.1) + 200 + 120 * np.sin(2 * np.pi * 14 * t)
    tone = np.sin(2 * np.pi * np.cumsum(f) / SR) * 0.25
    chatter = rng.standard_normal(n) * (0.5 + 0.5 * np.sign(np.sin(2 * np.pi * 22 * t))) * 0.18
    sig = (tone + _lowpass(chatter.astype(np.float32), 4000)).astype(np.float32)
    return sig * _env(n, 0.05, 0.5)


def chime(seed: int = 2) -> np.ndarray:
    n = int(2.5 * SR)
    t = np.arange(n) / SR
    sig = sum(np.sin(2 * np.pi * f * t) * a * np.exp(-t * d) for f, a, d in ((1318.5, 0.5, 2.2), (1975.5, 0.25, 3.0), (2637.0, 0.12, 4.0)))
    return sig.astype(np.float32) * 0.35


def load_audio(path: str | Path) -> np.ndarray:
    """Decode any audio file to mono float32 at 48 kHz via ffmpeg."""
    raw = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", str(path), "-f", "f32le", "-ac", "1", "-ar", str(SR), "-"],
        check=True, capture_output=True,
    ).stdout
    return np.frombuffer(raw, np.float32).copy()


def build_mix(duration: float, scene_starts: list[float], voice_clips: list[tuple[float, np.ndarray]],
              rewind_at: float | None, end_at: float | None, seed: int = 0,
              music: np.ndarray | None = None) -> np.ndarray:
    n = int(duration * SR)
    bed = music if music is not None else synth_music(duration + 0.5, seed)
    if len(bed) < n:
        bed = np.pad(bed, ((0, n - len(bed)), (0, 0)))
    bed = bed[:n].copy()
    # intro filter sweep for the hook, then open up
    sweep = min(n, int(2.8 * SR))
    for ch in range(2):
        lp = _lowpass(bed[:sweep, ch], 700)
        mixk = np.linspace(1, 0, sweep, dtype=np.float32) ** 1.5
        bed[:sweep, ch] = lp * mixk + bed[:sweep, ch] * (1 - mixk)
    fx = np.zeros(n, np.float32)
    for i, st in enumerate(scene_starts[1:], 1):
        _place(fx, whoosh(0.55, seed + i), max(0, int((st - 0.3) * SR)), 0.6)
    if rewind_at is not None:
        _place(fx, rewind(2.6, seed), int(rewind_at * SR), 0.8)
    if end_at is not None:
        _place(fx, chime(seed), int(end_at * SR), 0.7)
        fade = min(n, int(3.0 * SR))
        bed[-fade:] *= np.linspace(1, 0, fade, dtype=np.float32)[:, None]
    voice = np.zeros(n, np.float32)
    for start, clip in voice_clips:
        _place(voice, clip, int(start * SR), 1.0)
    # ducking envelope from voice activity
    act = (np.abs(voice) > 0.02).astype(np.float32)
    k = int(0.25 * SR)
    act = np.convolve(act, np.ones(k, np.float32) / k, mode="same")
    duck = 1.0 - 0.62 * np.clip(act * 3, 0, 1)
    mix = bed * duck[:, None] + fx[:, None] * 0.9 + voice[:, None] * 0.95
    peak = np.max(np.abs(mix)) + 1e-6
    return (mix / peak * 0.89).astype(np.float32)


def write_wav(path: str | Path, stereo: np.ndarray) -> None:
    wavfile.write(str(path), SR, (np.clip(stereo, -1, 1) * 32767).astype(np.int16))
