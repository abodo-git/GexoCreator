"""Synthesized sound effects (numpy). 24 kHz mono float32 in [-1, 1]."""
import numpy as np

SR = 24000


def whoosh(dur=0.6, seed=1):
    n = int(SR * dur)
    rng = np.random.default_rng(seed)
    noise = rng.standard_normal(n)
    t = np.linspace(0, 1, n)
    # sweep: moving average window shrinks over time -> rising brightness
    out = np.zeros(n)
    for w, a, b in ((60, 0.0, 0.35), (25, 0.35, 0.7), (8, 0.7, 1.0)):
        k = np.ones(w) / w
        f = np.convolve(noise, k, mode="same")
        mask = ((t >= a) & (t < b)).astype(float)
        out += f * np.convolve(mask, np.ones(int(n * 0.1)) / int(n * 0.1), mode="same")
    env = np.sin(np.pi * t) ** 2
    out = out * env
    return (out / (np.abs(out).max() + 1e-9) * 0.5).astype(np.float32)


def pop(dur=0.18):
    n = int(SR * dur)
    t = np.arange(n) / SR
    f = 900 * np.exp(-t * 18) + 200
    ph = 2 * np.pi * np.cumsum(f) / SR
    return (np.sin(ph) * np.exp(-t * 22) * 0.5).astype(np.float32)


def chime(dur=1.2):
    n = int(SR * dur)
    t = np.arange(n) / SR
    out = sum(np.sin(2 * np.pi * f * t) * a for f, a in ((880, 1), (1318.5, .6), (1760, .35)))
    return (out * np.exp(-t * 3.5) * 0.25).astype(np.float32)


def mix_into(track, clip, at_sec, gain=1.0):
    i = int(at_sec * SR)
    if i >= len(track):
        return
    seg = clip[: len(track) - i] * gain
    track[i:i + len(seg)] += seg
