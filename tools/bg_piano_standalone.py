"""Original brooding piano loop (C minor, slow, deep bass + sparse high arpeggio). Deterministic."""
import numpy as np

SR = 44100


def _midi(n):
    return 440.0 * 2 ** ((n - 69) / 12)


def _note(n, dur, vel=0.5, rng=None):
    f = _midi(n)
    t = np.arange(int(SR * dur)) / SR
    y = np.zeros_like(t)
    for k in range(1, 9):
        fk = f * k * np.sqrt(1 + 0.0004 * k * k)
        if fk > 7000:
            break
        amp = 1.0 / (k ** 1.15)
        dec = (1.4 + 3.2 / k) * (1.6 if n < 48 else 1.0 if n < 72 else 0.7)
        y += amp * np.sin(2 * np.pi * fk * t + k) * np.exp(-t * dec / (1 + 0.6 * (n - 36) / 48))
    att = np.minimum(1, t / 0.006)
    y *= att
    nz = rng.standard_normal(len(t)) * np.exp(-t * 60) * 0.05
    return (y + nz) * vel


def build(bars=32, bpm=62):
    rng = np.random.default_rng(7)
    beat = 60.0 / bpm
    total = bars * 4 * beat + 6
    out = np.zeros(int(SR * total))

    def put(n, start_beat, dur_beats, vel):
        s = int(start_beat * beat * SR)
        y = _note(n, dur_beats * beat + 2.5, vel, rng)
        e = min(len(out), s + len(y))
        out[s:e] += y[: e - s]

    # C minor: Cm | Ab | Fm | G   (4 bars each, repeated)
    prog = [
        (36, [60, 63, 67, 72]),   # Cm
        (32, [60, 63, 68, 72]),   # Ab
        (29, [60, 65, 68, 72]),   # Fm
        (31, [59, 62, 67, 71]),   # G
    ]
    mel = [  # sparse melody, (bar%4, beat, note, dur)
        [(0, 0, 79, 3), (0, 3, 75, 1)], [(1, 0, 77, 2), (1, 2, 75, 2)],
        [(2, 0, 72, 2), (2, 2, 75, 2)], [(3, 0, 74, 3), (3, 3, 71, 1)],
    ]
    for b in range(bars):
        bass, chord = prog[b % 4]
        bt = b * 4
        put(bass, bt, 4, 0.85)
        put(bass + 12, bt + 0.02, 4, 0.35)
        # slow broken-chord arpeggio, eighth notes
        pat = [0, 1, 2, 3, 2, 1, 2, 1]
        for i, p in enumerate(pat):
            put(chord[p], bt + i * 0.5, 1.5, 0.22 + 0.04 * (i % 2 == 0))
        if (b // 4) % 2 == 1 or b >= 8:
            for (_, bb, nn, dd) in mel[b % 4]:
                if b % 8 >= 4 or b >= 16:
                    put(nn, bt + bb, dd, 0.34)
    # simple reverb: feedback delays
    rev = out.copy()
    for d, g in [(0.083, 0.38), (0.131, 0.33), (0.197, 0.28), (0.271, 0.22), (0.37, 0.16)]:
        k = int(d * SR)
        rev[k:] += out[:-k] * g
    out = out * 0.7 + rev * 0.55
    # gentle low-pass for warmth
    a = 0.55
    for i in range(1, len(out)):
        out[i] = a * out[i] + (1 - a) * out[i - 1] if False else out[i]
    out /= np.max(np.abs(out)) + 1e-9
    return (out * 0.9).astype(np.float32)


if __name__ == "__main__":
    import soundfile as sf, sys
    sf.write(sys.argv[1], build(), SR)
