#!/usr/bin/env python3
"""Find a recording's tempo, beat grid and per-beat harmony, to sync a sheet transcription to it.

Usage:
  python3 record_sync.py SONG.mp3                       tempo candidates + refined BPM + beat phase
  python3 record_sync.py SONG.mp3 --bpm 74.5 --from 0 --to 30
                                                        beat table (time, strength, bass pc, chroma) in a window
  python3 record_sync.py SONG.mp3 --bpm 74.5 --bass "D C# B A G A D D" --step 2
                                                        where a bass line (one note per STEP beats) fits best;
                                                        --tune does the same for the sung pitches (weaker: the
                                                        band masks the voice, so prefer --bass)

Decodes with afconvert (macOS) or ffmpeg into a temporary WAV, mono 22050 Hz. Needs numpy only.
"""
import argparse, os, shutil, subprocess, sys, tempfile, wave

import numpy as np

SR, HOP, NFFT = 22050, 512, 4096
PCS = ["C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"]
NAMES = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}


def decode(path):
    tmp = tempfile.mkdtemp()
    out = os.path.join(tmp, "a.wav")
    try:
        if shutil.which("afconvert"):
            subprocess.run(["afconvert", "-f", "WAVE", "-d", f"LEI16@{SR}", "-c", "1", path, out], check=True)
        elif shutil.which("ffmpeg"):
            subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-ac", "1", "-ar", str(SR), out], check=True)
        else:
            sys.exit("need afconvert or ffmpeg to decode")
        with wave.open(out) as w:
            x = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return x


def spectrum(x, nfft):
    """|STFT| with frame i centred on sample i*HOP, so frame times are i/fps() for every nfft."""
    x = np.pad(x, (nfft // 2, nfft // 2))
    win = np.hanning(nfft).astype(np.float32)
    n = 1 + (len(x) - nfft) // HOP
    frames = np.lib.stride_tricks.as_strided(x, (n, nfft), (x.strides[0] * HOP, x.strides[0]))
    out = np.empty((n, nfft // 2 + 1), np.float32)
    for i in range(0, n, 2048):                                               # chunks keep memory low
        out[i:i + 2048] = np.abs(np.fft.rfft(frames[i:i + 2048] * win, axis=1))
    return out


def onset_env(S):
    L = np.log1p(100 * S)
    flux = np.maximum(L[1:] - L[:-1], 0).sum(1)
    flux = np.concatenate([[0], flux])
    flux -= np.convolve(flux, np.ones(16) / 16, "same")                       # remove the slow level
    return np.maximum(flux, 0)


def fps():
    return SR / HOP


def tempo_candidates(env, lo=50, hi=180):
    e = env - env.mean()
    ac = np.correlate(e, e, "full")[len(e) - 1:]
    out = []
    for bpm in np.arange(lo, hi, 0.5):
        lag = 60 * fps() / bpm
        i = int(lag)
        out.append((ac[i] + (ac[i + 1] - ac[i]) * (lag - i), bpm))
    out.sort(reverse=True)
    picked = []
    for s, b in out:
        if all(abs(b - p) > 2 for _, p in picked):
            picked.append((s, b))
        if len(picked) == 5:
            break
    return picked


def comb(env, bpm):
    """(score, phase_sec): how well a steady beat grid at bpm fits the whole record, and where its beats fall."""
    period = 60 * fps() / bpm
    k = np.arange(int((len(env) - 1) / period))
    best = (-1, 0)
    for ph in np.arange(0, period, 0.25):
        idx = (ph + k * period).astype(int)
        s = env[idx].sum()
        if s > best[0]:
            best = (s, ph / fps())
    return best


def refine(env, bpm, span=1.5):
    """Best steady-grid tempo near bpm: a coarse pass, then a fine one (0.005 BPM; 0.01 BPM drifts ~0.04 s in 5 min)."""
    for step in (0.05, 0.005):
        bpm = max((comb(env, b)[0], b) for b in np.arange(bpm - span, bpm + span + 1e-9, step))[1]
        span = 0.06
    return bpm


def fold(S, nfft, lo, hi):
    f = np.fft.rfftfreq(nfft, 1 / SR)
    ok = (f > lo) & (f < hi)
    pc = (np.round(12 * np.log2(f[ok] / 440)) + 9) % 12
    M = np.zeros((len(S), 12), np.float32)
    for p in range(12):
        M[:, p] = S[:, ok][:, pc == p].sum(1)
    return M


def fit_grid(env, bpm, phase):
    """Sub-frame tempo and phase: find the onset peak near each grid beat (parabolic interpolation), keep the
    strong ones, and fit a straight line beat_time = phase + k * period through them (two passes)."""
    for _ in range(2):
        period = 60 / bpm * fps()
        ks, ts, ws = [], [], []
        for k in range(int((len(env) - 3 - phase * fps()) / period)):
            c = int(round(phase * fps() + k * period))
            if c < 3:
                continue
            i = c - 2 + int(np.argmax(env[c - 2:c + 3]))
            if not 1 <= i < len(env) - 1:
                continue
            y0, y1, y2 = env[i - 1], env[i], env[i + 1]
            d = 0.5 * (y0 - y2) / (y0 - 2 * y1 + y2) if (y0 - 2 * y1 + y2) < 0 else 0.0
            ks.append(k), ts.append((i + d) / fps()), ws.append(y1)
        ks, ts, ws = np.array(ks), np.array(ts), np.array(ws)
        keep = ws > np.median(ws)
        slope, icpt = np.polyfit(ks[keep], ts[keep], 1, w=ws[keep])
        bpm, phase = 60 / slope, icpt
    return bpm, phase


def chroma(x):
    """(C, B): per-frame pitch-class energy 100-2000 Hz, and bass 40-260 Hz from a long window
    (16384 samples = 1.3 Hz bins: Ab1 52 Hz and A1 55 Hz must land in different classes)."""
    C = fold(spectrum(x, NFFT), NFFT, 100, 2000)
    B = fold(spectrum(x, 16384), 16384, 40, 260)
    n = min(len(C), len(B))
    return C[:n], B[:n]


def pc_of(name):
    return (NAMES[name[0]] + name[1:].count("#") - name[1:].count("b")) % 12


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("audio")
    ap.add_argument("--bpm", type=float, help="use this tempo (skip the search, still refined unless --exact)")
    ap.add_argument("--exact", action="store_true", help="use --bpm as given (by default it is refined within +-1.5)")
    ap.add_argument("--min", dest="lo", type=float, default=50, help="slowest quarter-note BPM to pick (default 50)")
    ap.add_argument("--max", dest="hi", type=float, default=140, help="fastest quarter-note BPM to pick (default 140)")
    ap.add_argument("--from", dest="t0", type=float, help="print the beat table from this second")
    ap.add_argument("--to", dest="t1", type=float, default=None)
    ap.add_argument("--tune", help='sung pitches, one per STEP beats, e.g. "G4 G4 F4 Eb4" (octave ignored, r = skip)')
    ap.add_argument("--bass", help='bass notes (chord roots / slash basses), one per STEP beats, e.g. "Eb D C Bb"')
    ap.add_argument("--step", type=float, default=1, help="beats per --tune/--bass note (default 1)")
    a = ap.parse_args()

    x = decode(a.audio)
    env = onset_env(spectrum(x, 1024))                                        # short window: sharp attacks
    print(f"{a.audio}: {len(x) / SR:.1f} s")
    if a.bpm is None:
        cands = tempo_candidates(env)
        print("tempo candidates (autocorrelation; halves/doubles are the same grid):",
              ", ".join(f"{b:g}" for _, b in cands))
        inside = [b for _, b in cands if a.lo <= b <= a.hi] or [cands[0][1]]
        bpm = refine(env, inside[0])
    else:
        bpm = a.bpm if a.exact else refine(env, a.bpm)
    score, phase = comb(env, bpm)
    if not a.exact:
        bpm, phase = fit_grid(env, bpm, phase)
    phase %= 60 / bpm
    beat = 60 / bpm
    print(f"BPM {bpm:.3f}; beats fall at {phase:.3f} s + n * {beat:.4f} s "
          "(which beat is the downbeat: match the sheet's first bar with --tune or the bass column)")

    C, B = chroma(x)
    times = phase + beat * np.arange(int((len(x) / SR - phase) / beat))

    def beat_slice(M, t):
        i0, i1 = int(t * fps()), int((t + beat) * fps())
        return M[i0:max(i1, i0 + 1)].mean(0)

    for label, seq, M in (("tune", a.tune, C), ("bass", a.bass, B)):
        if not seq:
            continue
        want = [None if n == "r" else pc_of(n) for n in seq.split()]
        nb = max(1, int(round(a.step)))
        span = nb * beat
        res = []
        for start in times:
            if start + len(want) * span > len(x) / SR:
                break
            s, k = 0.0, 0
            for j, p in enumerate(want):
                if p is None:
                    continue
                c = np.mean([beat_slice(M, start + j * span + i * beat) for i in range(nb)], 0)
                s += c[p] / (c.sum() + 1e-9)
                k += 1
            res.append((s / max(1, k), start))
        res.sort(reverse=True)
        print(f"{label} fits best at (score@s):", ", ".join(f"{s:.3f}@{t:.2f}" for s, t in res[:6]))

    if a.t0 is not None:
        t1 = a.t1 if a.t1 is not None else a.t0 + 20
        print("   time  beat  onset  bass  chroma (strongest first)")
        mx = env.max()
        for i, t in enumerate(times):
            if a.t0 <= t <= t1:
                c, b = beat_slice(C, t), beat_slice(B, t)
                top = " ".join(PCS[p] for p in np.argsort(c)[::-1][:4])
                print(f"{t:7.2f}  {i:4d}  {env[int(t * fps())] / mx:5.2f}  {PCS[int(np.argmax(b))]:>4}  {top}")


if __name__ == "__main__":
    main()
