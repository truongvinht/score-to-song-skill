#!/usr/bin/env python3
"""Standard MIDI File writer/reader and a small piano/strings/bass/drums synth for WAV previews.

numpy only (no mido, no soundfont). Song scripts import it:
    import band_engine as P
    P.write_midi(path, tracks, bpm, end_tick, title, key=(sharps, minor), tempos={tick: bpm})
    P.render_preview(path, tracks, bpm, end_tick, tempos=...)
tracks: [(name, channel, GM program or None, [(start_tick, dur_ticks, midi_note, velocity)])]
The preview picks a voice and gain by track name (GAINS): "Piano Melody", "Piano Accompaniment",
"Piano Background", "Strings", "Bass", "Drums" (GM drum notes 36 37 38 42 46 49 51).
"""
import struct, wave

import numpy as np

PPQ = 480
T16 = PPQ // 4                                              # ticks per sixteenth
SR = 44100
KICK, STICK, SNARE, HAT, OHAT, CRASH, RIDE = 36, 37, 38, 42, 46, 49, 51


# ------------------------------------------------------------------ Standard MIDI File writer
def vlq(n):
    out = [n & 0x7F]
    n >>= 7
    while n:
        out.append(0x80 | (n & 0x7F))
        n >>= 7
    return bytes(reversed(out))


def track_chunk(events):
    """events: (tick, order, bytes); note-offs (order 0) before note-ons (order 1) at the same tick."""
    data, last = b"", 0
    for tk, _, ev in sorted(events, key=lambda e: (e[0], e[1])):
        data += vlq(tk - last) + ev
        last = tk
    data += vlq(0) + b"\xff\x2f\x00"
    return b"MTrk" + struct.pack(">I", len(data)) + data


def meta(kind, payload):
    return b"\xff" + bytes([kind]) + vlq(len(payload)) + payload


def key_bytes(key):
    """The key-signature meta event for key = (sharps, minor); flats are negative sharps."""
    return b"\xff\x59\x02" + bytes([key[0] & 0xFF, key[1]])


def tempo_bytes(bpm):
    return b"\xff\x51\x03" + struct.pack(">I", int(60_000_000 // bpm))[1:]


def write_midi(path, tracks, bpm, end_tick, title, key=(0, 0), tempos=None, timesig=(4, 2, 24)):
    """Type-1 GM file: conductor track (title, tempo, time signature, key = (sharps, minor)) + one track per
    part. tempos: optional {tick: bpm} changes after the opening bpm (rit., fermatas); timesig: (numerator,
    log2 denominator, MIDI clocks per click), 4/4 by default."""
    conductor = [(0, 0, meta(0x03, title.encode())),
                 (0, 0, tempo_bytes(bpm)),
                 (0, 0, meta(0x58, bytes([timesig[0], timesig[1], timesig[2], 8]))),
                 (0, 0, key_bytes(key)),
                 (end_tick, 0, meta(0x01, b"end"))]
    conductor += [(tk, 0, tempo_bytes(b)) for tk, b in sorted((tempos or {}).items()) if tk > 0]
    chunks = [track_chunk(conductor)]
    for name, ch, prog, notes in tracks:
        ev = [(0, 0, meta(0x03, name.encode()))]
        if prog is not None:
            ev.append((0, 0, bytes([0xC0 | ch, prog])))
        ev.append((0, 0, bytes([0xB0 | ch, 7, 100 if ch == 0 else (70 if ch in (1, 2, 4) else 90)])))
        ev.append((0, 0, bytes([0xB0 | ch, 91, 40])))                  # a little reverb
        for st, du, n, v in notes:
            ev.append((st, 1, bytes([0x90 | ch, n, v])))
            ev.append((st + du, 0, bytes([0x80 | ch, n, 0])))
        chunks.append(track_chunk(ev))
    with open(path, "wb") as f:
        f.write(b"MThd" + struct.pack(">IHHH", 6, 1, len(chunks), PPQ) + b"".join(chunks))


def read_midi(path):
    """Minimal SMF reader for verification: (format, ppq, {track_name: [(tick, note, vel)]}) of note-ons."""
    data = open(path, "rb").read()
    assert data[:4] == b"MThd"
    fmt, ntr, ppq = struct.unpack(">HHH", data[8:14])
    pos, out = 14, {}

    def var(p):
        v = 0
        while True:
            c = data[p]
            p += 1
            v = (v << 7) | (c & 0x7F)
            if c < 0x80:
                return v, p

    for _ in range(ntr):
        assert data[pos:pos + 4] == b"MTrk"
        ln = struct.unpack(">I", data[pos + 4:pos + 8])[0]
        p, end, tk, name, notes, status = pos + 8, pos + 8 + ln, 0, "", [], 0
        while p < end:
            d, p = var(p)
            tk += d
            if data[p] == 0xFF:
                kind = data[p + 1]
                l, p = var(p + 2)
                if kind == 0x03:
                    name = data[p:p + l].decode()
                p += l
                continue
            if data[p] & 0x80:
                status, p = data[p], p + 1
            hi = status & 0xF0
            if hi in (0xC0, 0xD0):
                p += 1
            else:
                a, b = data[p], data[p + 1]
                p += 2
                if hi == 0x90 and b > 0:
                    notes.append((tk, a, b))
        out[name or f"track{len(out)}"] = notes
        pos = end
    return fmt, ppq, out


# ------------------------------------------------------------------ synth helpers
def tt(d):
    return np.arange(int(d * SR)) / SR


def put(buf, t, sig, vol=1.0):
    i = int(t * SR)
    j = min(len(buf), i + len(sig))
    if 0 <= i < len(buf) and j > i:
        buf[i:j] += sig[:j - i] * vol


def env(d, a=0.004, dec=6.0, rel=0.02):
    t = tt(d)
    e = np.exp(-t * dec) * np.minimum(1, t / a)
    r = int(rel * SR)
    if 0 < r < len(e):
        e[-r:] *= np.linspace(1, 0, r)
    return e


def noise(d, rate=12000, seed=0):
    rs = np.random.RandomState(seed)
    n = int(d * SR)
    k = SR / rate
    v = rs.uniform(-1, 1, int(n / k) + 2)
    return v[(np.arange(n) / k).astype(int)]


def smooth(x, k):
    return np.convolve(x, np.ones(k) / k, mode="same")


def tri(f, d):
    ph = (tt(d) * f) % 1
    return 4 * np.abs(ph - 0.5) - 1


def kick():
    d = 0.16
    f = np.linspace(160, 42, int(d * SR))
    return np.sin(2 * np.pi * np.cumsum(f) / SR) * env(d, 0.001, 22)


def snare():
    return (noise(0.14, 9000, 1) * 0.8 + tri(190, 0.14) * 0.4) * env(0.14, 0.001, 26)


def hat():
    n = noise(0.04, 22050, 2)
    return (n - smooth(n, 3)) * env(0.04, 0.001, 90)


# ------------------------------------------------------------------ voices
def tsec(tk, bpm, tempos=None):
    """Seconds at tick tk: one bpm, or with a {tick: bpm} map of later tempo changes."""
    if not tempos:
        return tk / T16 * (60 / bpm / 4)
    t, last, cur = 0.0, 0, bpm
    for at, b in sorted(tempos.items()):
        if at >= tk:
            break
        t += (at - last) / T16 * (60 / cur / 4)
        last, cur = at, b
    return t + (tk - last) / T16 * (60 / cur / 4)


def piano(n, dur, vel):
    f = 440 * 2 ** ((n - 69) / 12)
    t = np.arange(int((dur + 0.35) * SR)) / SR
    bright = 0.6 + 0.6 * vel / 127
    sig = np.zeros_like(t)
    for k in range(1, 9):
        fk = k * f * np.sqrt(1 + 0.0004 * k * k)
        if fk > SR / 2.2:
            break
        dec = (0.9 + 0.5 * k) * (f / 262) ** 0.35
        sig += np.sin(2 * np.pi * fk * t + k) * (bright ** k) / k ** 1.3 * np.exp(-t * dec)
    sig *= np.minimum(1, t / 0.003)
    rel = np.clip(1 - (t - dur) / 0.25, 0, 1)               # damper after the key is released
    sig *= np.where(t < dur, 1, rel)
    ham = noise(0.02, 22050, n) * np.exp(-np.arange(int(0.02 * SR)) / SR * 200) * 0.15
    sig[:len(ham)] += ham
    return sig * (vel / 127)


def string_pad(n, dur, vel):
    f = 440 * 2 ** ((n - 69) / 12)
    t = np.arange(int((dur + 0.4) * SR)) / SR
    saw = sum(np.sin(2 * np.pi * f * k * (1 + 0.003 * (j - 1)) * t) / k for k in range(1, 6) for j in range(3))
    e = np.minimum(1, t / 0.35) * np.where(t < dur, 1, np.clip(1 - (t - dur) / 0.4, 0, 1))
    return smooth(saw, 6) * e * (vel / 127) * 0.25


def bass_tone(n, dur, vel):
    f = 440 * 2 ** ((n - 69) / 12)
    t = np.arange(int((dur + 0.08) * SR)) / SR
    s = np.sin(2 * np.pi * f * t) + 0.35 * np.sin(4 * np.pi * f * t) * np.exp(-t * 8)
    return (s * np.exp(-t * 1.2) * np.minimum(1, t / 0.005)
            * np.where(t < dur, 1, np.clip(1 - (t - dur) / 0.08, 0, 1)) * (vel / 127))


def drum_hit(n, vel):
    v = vel / 127
    if n == KICK:
        return kick() * v
    if n == SNARE:
        return snare() * v
    if n in (HAT, STICK):
        return hat() * v * 0.8
    if n == OHAT:
        nn = noise(0.25, 22050, 3)
        return (nn - smooth(nn, 3)) * env(0.25, 0.001, 12) * v
    if n == RIDE:
        nn = noise(0.5, 22050, 4)
        return (nn - smooth(nn, 4)) * env(0.5, 0.001, 7) * v * 0.5
    nn = noise(1.6, 16000, 5)                               # crash
    return nn * env(1.6, 0.001, 2.4) * v * 0.6


GAINS = {"Piano Melody": 0.32, "Piano Accompaniment": 0.16, "Piano Background": 0.11, "Strings": 0.07,
         "Bass": 0.30, "Drums": 0.42}
VOICES = {"Drums": None, "Strings": string_pad, "Bass": bass_tone}   # anything else: piano


def render_preview(path, tracks, bpm, end_tick, tempos=None, voices=None):
    """Mix the tracks with the built-in synth (voice and gain by track name) into a mono 16-bit WAV.
    voices: optional {track_name: fn(midi, dur_sec, vel) -> np.ndarray} for other instruments."""
    vo = dict(VOICES, **(voices or {}))
    mix = np.zeros(int((tsec(end_tick, bpm, tempos) + 3.0) * SR))
    for name, ch, prog, notes in tracks:
        g = GAINS[name]
        fn = vo.get(name, piano)
        for st, du, n, v in notes:
            t = tsec(st, bpm, tempos)
            d = tsec(st + du, bpm, tempos) - t
            put(mix, t, drum_hit(n, v) if ch == 9 else fn(n, d, v), g)
    rev = np.zeros_like(mix)                                # tiny room reverb
    for dly, a in ((0.031, 0.25), (0.047, 0.2), (0.071, 0.15), (0.113, 0.1)):
        i = int(dly * SR)
        rev[i:] += mix[:-i] * a
    mix = mix + rev
    mix /= np.abs(mix).max() / 0.89
    fade = int(2.0 * SR)
    mix[-fade:] *= np.linspace(1, 0, fade)
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((mix * 32767).astype(np.int16).tobytes())


def wav_stats(path):
    """(seconds, peak dBFS, RMS dBFS) of a 16-bit WAV, for checking a render without ffmpeg."""
    with wave.open(path) as w:
        x = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float64) / 32768
        sec = w.getnframes() / w.getframerate()
    return sec, 20 * np.log10(np.abs(x).max() + 1e-12), 20 * np.log10(np.sqrt((x ** 2).mean()) + 1e-12)
