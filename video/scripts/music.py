"""Synthesize the AEGIS demo-video music bed with numpy (no samples, no scipy):
warm additive pads (Fmaj7 - Am7 - Bbmaj7 - Csus), soft bass, sparse piano-like plucks,
slow crossfades, fade in/out. 16-bit stereo WAV.

usage: cd agent && uv run python ../video/scripts/music.py --seconds 240 --out ../video/public/music.wav
"""
import argparse
import wave
import numpy as np

SR = 44100


def note_freq(semi_from_a4: int) -> float:
    return 440.0 * 2 ** (semi_from_a4 / 12)


# midi -> freq helper
def f(midi: int) -> float:
    return 440.0 * 2 ** ((midi - 69) / 12)


def env(n: int, a: float, r: float, total_s: float) -> np.ndarray:
    """attack/release envelope over total_s seconds (samples a,r in seconds)."""
    t = np.linspace(0, total_s, n, endpoint=False)
    e = np.minimum(t / max(a, 1e-3), 1.0) * np.minimum((total_s - t) / max(r, 1e-3), 1.0)
    return np.clip(e, 0, 1)


def pad_tone(freq: float, dur_s: float, amp: float, detune: float = 0.0) -> np.ndarray:
    n = int(SR * dur_s)
    t = np.linspace(0, dur_s, n, endpoint=False)
    # additive: fundamental + soft harmonics (mellow), two slightly detuned voices
    sig = np.sin(2 * np.pi * freq * t)
    sig += 0.35 * np.sin(2 * np.pi * freq * 2 * t + 0.7)
    sig += 0.12 * np.sin(2 * np.pi * freq * 3 * t + 1.9)
    sig2 = np.sin(2 * np.pi * (freq * (1 + detune)) * t + 2.1)
    sig2 += 0.35 * np.sin(2 * np.pi * freq * 2 * (1 + detune) * t)
    return amp * env(n, 2.5, 3.0, dur_s) * (sig + 0.8 * sig2) / 1.8


def pluck(freq: float, dur_s: float = 2.2, amp: float = 0.2) -> np.ndarray:
    n = int(SR * dur_s)
    t = np.linspace(0, dur_s, n, endpoint=False)
    e = np.exp(-t * 2.2) * np.minimum(t / 0.004, 1.0)  # fast attack, exponential decay
    sig = np.sin(2 * np.pi * freq * t)
    sig += 0.4 * np.sin(2 * np.pi * freq * 2 * t) * np.exp(-t * 3.5)
    sig += 0.15 * np.sin(2 * np.pi * freq * 3.01 * t) * np.exp(-t * 5)
    return amp * e * sig


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seconds", type=float, default=240)
    ap.add_argument("--out", default="../video/public/music.wav")
    a = ap.parse_args()
    total = int(SR * a.seconds)
    mix = np.zeros(total, dtype=np.float64)

    rng = np.random.default_rng(7)
    # Fmaj7, Am7, Bbmaj7, C(add9) — midi notes
    chords = [
        [53, 57, 60, 64, 69],   # F3 A3 C4 E4 A4  (Fmaj7)
        [57, 60, 64, 67, 72],   # A3 C4 E4 G4 C5  (Am7)
        [46, 53, 57, 60, 65],   # Bb2 F3 A3 C4 F4 (Bbmaj7)
        [48, 55, 57, 62, 64],   # C3 G3 A3 D4 E4  (Csus/add)
    ]
    chord_s = 10.0
    n_chords = int(np.ceil(a.seconds / chord_s)) + 1
    for ci in range(n_chords):
        start = ci * chord_s
        if start >= a.seconds:
            break
        chord = chords[ci % 4]
        dur = min(chord_s + 3.0, a.seconds - start)  # overlap into next for crossfade
        n = int(SR * dur)
        if n <= 0:
            continue
        seg = np.zeros(n)
        for midi in chord:
            seg += pad_tone(f(midi), dur, amp=0.055, detune=0.0015)
        # bass root, one octave down, quiet
        seg += pad_tone(f(chord[0] - 12), dur, amp=0.05)
        # sparse plucks on chord tones, humanized timing
        for _ in range(rng.integers(3, 6)):
            midi = int(chord[rng.integers(0, len(chord))] + 12)
            at = start + float(rng.uniform(0.5, dur - 2.5))
            i0 = int(at * SR)
            p = pluck(f(midi), amp=float(rng.uniform(0.05, 0.11)))
            i1 = min(i0 + len(p), total)
            if i0 < total:
                mix[i0:i1] += p[: i1 - i0]
        i0 = int(start * SR)
        i1 = min(i0 + n, total)
        mix[i0:i1] += seg[: i1 - i0]

    # gentle master shaping: soft clip + fades + normalize
    mix = np.tanh(mix * 1.2) / 1.2
    fi, fo = int(SR * 2), int(SR * 5)
    mix[:fi] *= np.linspace(0, 1, fi)
    mix[-fo:] *= np.linspace(1, 0, fo)
    peak = np.max(np.abs(mix)) or 1.0
    mix = mix / peak * 0.55

    # wide-ish stereo: slight delay + level difference on right
    d = int(SR * 0.012)
    right = np.concatenate([np.zeros(d), mix[:-d]]) * 0.92 + mix * 0.08
    left = mix * 0.92 + right * 0.08
    stereo = np.stack([left, right], axis=1)
    pcm = (np.clip(stereo, -1, 1) * 32767).astype("<i2")
    with wave.open(a.out, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())
    print("wrote", a.out, f"{a.seconds}s peak={peak:.2f}")


if __name__ == "__main__":
    main()
