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


MOODS = ("calm", "upbeat")
BED_RMS_DB = -23.0     # level of the bed on its own, in the gaps between narration; it ducks about 6 dB under the voice


def _pad(t, freqs, env):
    return sum(np.sin(2 * np.pi * f * t) + 0.4 * np.sin(2 * np.pi * f * 2.003 * t) for f in freqs) * env


def music_bed(dur, mood="calm", seed=7):
    """Synthesized backing track (no licensing), 24 kHz mono, scaled to a fixed RMS (BED_RMS_DB) so every
    mood sits at the same loudness. calm: slow Am-F-C-G pad. upbeat: C-G-Am-F, two-second chords with a
    soft plucked eighth-note pulse at 112 bpm."""
    n = int(SR * dur)
    t = np.arange(n) / SR
    out = np.zeros(n)
    if mood == "upbeat":
        chords = [(261.63, 329.63, 392.0), (196.0, 246.94, 293.66), (220.0, 261.63, 329.63), (174.61, 220.0, 261.63)]
        seg, beat = 2.0, 60.0 / 112 / 2
    else:
        chords = [(220.0, 261.63, 329.63), (174.61, 220.0, 261.63), (261.63, 329.63, 392.0), (196.0, 246.94, 293.66)]
        seg, beat = 4.0, 0
    ov = 0.4                                   # chords crossfade over 0.8 s: no dip at the change
    for i in range(int(dur / seg) + 1):
        a, b = max(0, int((i * seg - ov) * SR)), min(n, int(((i + 1) * seg + ov) * SR))
        if a >= n:
            break
        x = t[a:b] - i * seg
        env = np.clip((x + ov) / (2 * ov), 0, 1) * np.clip((seg + ov - x) / (2 * ov), 0, 1)
        out[a:b] += _pad(t[a:b], chords[i % 4], env) * (0.5 if beat else 1.0)
        if beat:
            for k in range(int(seg / beat)):
                f = chords[i % 4][k % 3] * 2
                u = x - k * beat
                m = u >= 0
                out[a:b][m] += 1.6 * np.sin(2 * np.pi * f * u[m]) * np.exp(-u[m] * 6) * np.minimum(1, u[m] / 0.012)
    out *= 0.88 + 0.12 * np.sin(2 * np.pi * 0.12 * t)   # slow swell, never down to silence
    rms = np.sqrt(np.mean(out ** 2)) + 1e-9
    return (out / rms * 10 ** (BED_RMS_DB / 20)).astype(np.float32)
