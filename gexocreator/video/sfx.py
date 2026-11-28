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


def music_bed(dur, seed=7):
    """Soft ambient pad (Am - F - C - G, slow), 24 kHz mono. Synthesized, no licensing."""
    n = int(SR * dur)
    t = np.arange(n) / SR
    chords = [(220.0, 261.63, 329.63), (174.61, 220.0, 261.63), (261.63, 329.63, 392.0), (196.0, 246.94, 293.66)]
    out = np.zeros(n)
    seg = 4.0
    for i in range(int(dur / seg) + 1):
        a, b = int(i * seg * SR), min(n, int((i + 1) * seg * SR))
        if a >= n:
            break
        tt = t[a:b] - t[a]
        env = np.minimum(1, np.minimum(tt / 0.8, (seg - tt) / 0.8)).clip(0)
        for f in chords[i % 4]:
            out[a:b] += (np.sin(2 * np.pi * f * (t[a:b])) + 0.4 * np.sin(2 * np.pi * f * 2.003 * t[a:b])) * env
    out *= 0.5 + 0.5 * np.sin(2 * np.pi * 0.12 * t)   # slow swell
    return (out / (np.abs(out).max() + 1e-9) * 0.12).astype(np.float32)
