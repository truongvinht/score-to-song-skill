#!/usr/bin/env python3
"""Ode to Joy (Beethoven, Symphony No. 9; public domain) for piano with a band: the score-to-song template.

D major, 4/4, ♩ = 96 (no recording to sync to). Form, 36 played bars: intro (17-18, a low figure), verse (1-8:
A and A'), chorus (9-16: B and A'), verse again, chorus again, outro (19-20, with a rit. into the held D).
The tune is the melody line; chords per beat or half bar (_CH) are the harmony read from the score.
A piano accompaniment (bass, a chord tone, a high chord tone on every beat), a softer background piano a
third or sixth under the tune, strings, bass and drums are built on the chords. Nothing in the band reaches
the tune or sounds its pitch class; --verify re-reads the MIDI and checks the background renders 8-14 dB
under the tune.
Writes song_template.mid (General MIDI) and song_template.wav with band_engine.py (next to this script).
Usage: python3 song_template.py            python3 song_template.py --verify

To make a new song: copy this file to <song>.py next to band_engine.py and replace everything between the
"song data" markers (SHEET, SAME_TUNE, TWO_FOUR, _CH, CHORD_PCS, _PARTS, LEAP_OK, BG_OFF, RIT, the
song-specific asserts in _check / _check_arrangement), then the docstring.
"""
import bisect, os, sys
from fractions import Fraction

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import band_engine as P  # noqa: E402

PPQ, T16 = P.PPQ, P.T16
NAMES = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}

# ================================================================== song data (replace for a new song)
TITLE = "Ode to Joy (piano & band)"
BPM = 96
KEY = (2, 0)                            # (sharps, minor): D major. B-flat major would be (-2, 0)
# one bar per id, tokens name:sixteenths ("4/3" = triplet 8th, "1/2" = 32nd), "~" ties into the same pitch,
# "r" is a rest
SHEET = {
    # verse: A
    1: "F#5:4 F#5:4 G5:4 A5:4",
    2: "A5:4 G5:4 F#5:4 E5:4",
    3: "D5:4 D5:4 E5:4 F#5:4",
    4: "F#5:6 E5:2 E5:8",
    # A'
    8: "E5:6 D5:2 D5:8",
    # chorus: B
    9: "E5:4 E5:4 F#5:4 D5:4",
    10: "E5:4 F#5:2 G5:2 F#5:4 D5:4",
    11: "E5:4 F#5:2 G5:2 F#5:4 E5:4",
    12: "D5:4 E5:4 A4:8",
    # intro: a low figure
    17: "A4:4 F#4:4 G4:4 E4:4",
    18: "F#4:4 D4:4 E4:4 A4:4",
    # outro
    19: "F#5:4 E5:4 D5:4 E5:4",
    20: "D5:16",                                                      # fermata
}
SAME_TUNE = {5: 1, 6: 2, 7: 3, 13: 1, 14: 2, 15: 3, 16: 8}       # repeated phrases are written once
for _a, _b in SAME_TUNE.items():
    SHEET[_a] = SHEET[_b]
TWO_FOUR = set()                        # bar ids in 2/4 (8 sixteenths); others are 4/4

# chords as name:sixteenths (a bare name fills the bar)
_A, _B = "D:8 G:4 D:4", "A"
_CH = {1: _A, 2: _B, 3: "D", 4: "A", 5: _A, 6: _B, 7: "D", 8: "A:8 D:8",
       9: "A:8 D:8", 10: "A:4 D:12", 11: "A:4 D:8 A:4", 12: "D:4 A:12",
       13: _A, 14: _B, 15: "D", 16: "A:8 D:8", 17: "D:8 A:8", 18: "D:8 A:8", 19: "D:4 A:4 D:4 A:4", 20: "D"}
# name: (bass pitch class, chord pitch classes); slash chords keep their own bass
CHORD_PCS = {"D": (2, [2, 6, 9]), "G": (7, [7, 11, 2]), "A": (9, [9, 1, 4]), "Em": (4, [4, 7, 11])}

_PARTS = [("intro", [17, 18]), ("verse", list(range(1, 9))), ("chorus", list(range(9, 17))),
          ("verse2", list(range(1, 9))), ("chorus2", list(range(9, 17))), ("outro", [19, 20])]
LEAP_OK = set()                         # bar ids whose last note may leap more than an octave to the next
BG_OFF = {"intro", "verse", "outro"}    # no background voice here, so the song builds
VEL = {"intro": 64, "verse": 70, "chorus": 84, "verse2": 76, "chorus2": 90, "outro": 66}
LOUD = ("chorus", "chorus2")            # backbeat drums, a bass note per beat
SOFT_DRUMS = ("verse2",)                # cross-stick
STRINGS_VEL = {"chorus": 44, "verse2": 36, "chorus2": 50}
LAST = 20                               # the final bar id (the held chord)
# rit. and fermatas: {16ths from the start of bar LAST (negative = earlier): fraction of BPM}; {} = steady
RIT = {-8: 0.92, -4: 0.8, 0: 0.62}
# ================================================================== end of song data

FORM = [b for name, ids in _PARTS for b in ids]
SECTION = dict(enumerate(name for name, ids in _PARTS for b in ids))


def midi(name):
    acc = name[1:-1]
    return 12 * (int(name[-1]) + 1) + NAMES[name[0]] + acc.count("#") - acc.count("b")


def tokens(bid):
    out = []
    for tok in SHEET[bid].split():
        tied = tok.endswith("~")
        nm, ln = tok.rstrip("~").split(":")
        out.append((None if nm == "r" else midi(nm), Fraction(ln), tied))
    return out


def bar_len(bid):
    return sum(ln for _, ln, _ in tokens(bid))


def want_len(bid):
    return 8 if bid in TWO_FOUR else 16


def chords(bid):
    parts = _CH[bid].split()
    if len(parts) == 1 and ":" not in parts[0]:
        return [(parts[0], want_len(bid))]
    return [(p.split(":")[0], int(p.split(":")[1])) for p in parts]


BAR_START, _t = [], 0
for _bid in FORM:
    BAR_START.append(_t)
    _t += want_len(_bid) * T16
END_TICK = _t


def parse():
    """[(start, midi, dur, bar_index)] with ties merged."""
    out, open_tie = [], False
    for i, bid in enumerate(FORM):
        t = Fraction(BAR_START[i])
        for n, ln, tied in tokens(bid):
            st, du = t, ln * T16
            assert st.denominator == 1 and du.denominator == 1, (bid, "not a whole tick")
            if n is not None:
                if open_tie:
                    s0, n0, d0, i0 = out[-1]
                    assert n0 == n and s0 + d0 == st, ("a tie joins different notes", bid, n0, n)
                    out[-1] = (s0, n0, d0 + int(du), i0)
                else:
                    out.append((int(st), n, int(du), i))
            else:
                assert not open_tie, ("a tie runs into a rest", bid)
            open_tie = tied
            t += du
    assert not open_tie, "a tie dangles past the end"
    return out


NOTES = parse()


def segments():
    for i, bid in enumerate(FORM):
        t = BAR_START[i]
        for ch, ln in chords(bid):
            yield t, ln * T16, i, ch
            t += ln * T16


SEGS = list(segments())
_SEG_START = [s[0] for s in SEGS]


def _index(t):
    return max(bisect.bisect_right(BAR_START, t) - 1, 0)


def chord_at(t):
    return SEGS[max(bisect.bisect_right(_SEG_START, t) - 1, 0)][3]


_TL = BAR_START[len(FORM) - 1 - FORM[::-1].index(LAST)]
TEMPOS = {_TL + k * T16: round(BPM * f, 2) for k, f in RIT.items()}


# ------------------------------------------------------------------ checks (run at import)
def _check():
    for bid in SHEET:
        assert bar_len(bid) == want_len(bid), (bid, "bar total", bar_len(bid))
        assert sum(ln for _, ln in chords(bid)) == want_len(bid), (bid, "chords don't fill the bar")
        assert all(ch in CHORD_PCS for ch, _ in chords(bid)), (bid, chords(bid))
    assert set(_CH) == set(SHEET), set(_CH) ^ set(SHEET)
    assert all(b in SHEET for b in FORM)
    for a, b in zip(NOTES, NOTES[1:]):                   # legato leaps over an octave are misreads
        assert b[0] != a[0] + a[2] or abs(b[1] - a[1]) <= 12 or FORM[a[3]] in LEAP_OK, \
            ("leap over an octave", FORM[a[3]], a[1], b[1])
    for t, n, d, i in NOTES:                             # long notes on a beat don't rub a semitone over the chord
        if d >= 4 * T16 and (t - BAR_START[i]) % (4 * T16) == 0:
            pcs = CHORD_PCS[chord_at(t)][1]
            assert n % 12 in pcs or all((n - c) % 12 not in (1, 11) for c in pcs), \
                (FORM[i], n, chord_at(t), "melody clashes")
    # song-specific: the range, the form and the close (a misread octave or a lost bar shows up here)
    lo, hi = min(n for _, n, _, _ in NOTES), max(n for _, n, _, _ in NOTES)
    assert (lo, hi) == (midi("D4"), midi("A5")), ("melody range moved", lo, hi)
    assert len(FORM) == 36 and FORM.count(9) == 2
    assert NOTES[-1][1] == midi("D5") and NOTES[-1][0] + NOTES[-1][2] == END_TICK and chord_at(END_TICK - 1) == "D"


_check()

BASE = os.path.join(HERE, os.path.splitext(os.path.basename(__file__))[0])

# ------------------------------------------------------------------ arrangement (piano + band)
Q, E8 = 4 * T16, 2 * T16
BG_DROP = 22                            # background piano at least this much softer than the tune
BG_INTERVALS = (3, 4, 8, 9, 5, 7)       # a third or sixth below the tune, else a fourth or fifth
BG_LOW = 55                             # G3: lower would sit in the left hand's register


def tones(name, low):
    return sorted(low + (p - low) % 12 for p in CHORD_PCS[name][1])


def bass_note(name, low):
    return low + (CHORD_PCS[name][0] - low) % 12


def chord_tone_from(name, low):
    """The lowest chord tone at or above low."""
    return min(low + (p - low) % 12 for p in CHORD_PCS[name][1])


def below_melody(notes):
    """Keep band notes under the tune and off its pitch class: a note is cut off where the tune reaches it
    (or goes under it); it is dropped only if less than a 16th is left."""
    out = []
    for st, du, n, v in notes:
        end = st + du
        for t, m, d, _ in NOTES:
            if t >= end:
                break
            if t + d > st and (m <= n or (m - n) % 12 == 0):
                end = min(end, max(t, st))
        if end - st >= T16:
            out.append((st, end - st, n, v))
    return out


def _fit(st, du, n, ch):
    """n, or when the tune sounds its pitch class (or goes under it) meanwhile, the nearest other chord tone
    that stays clear for the whole note, so the beat keeps its bass."""
    near = sorted((p for p in range(n - 7, n + 6) if p % 12 in CHORD_PCS[ch][1]), key=lambda p: (abs(p - n), p))
    return next((p for p in [n] + near if below_melody([(st, du, p, 0)]) == [(st, du, p, 0)]), n)


def melody_track():
    out = []
    for t, n, d, i in NOTES:
        v = VEL[SECTION[i]] + (6 if (t - BAR_START[i]) % Q == 0 else 0)
        out.append((t, d if t + d == END_TICK else max(d - 10, 30), n, min(v, 112)))
    return out


def background_track():
    """A second, much softer piano voice: a chord tone a third/sixth below each tune note of an 8th or longer."""
    out, mel = [], {t: v for t, d, n, v in melody_track()}
    for t, n, d, i in NOTES:
        if SECTION[i] in BG_OFF or d < E8:
            continue
        pcs = CHORD_PCS[chord_at(t)][1]
        k = next((k for k in BG_INTERVALS if (n - k) % 12 in pcs), None)
        if k is not None and n - k >= BG_LOW:
            out.append((t, d if t + d == END_TICK else max(d - 10, 30), n - k, mel[t] - BG_DROP))
    return below_melody(out)


def piano_left():
    """On every beat: the bass, a chord tone above it, then a high chord tone (16th, 16th, 8th, pedalled to
    the end of the beat). 2/4 bars hold bass and chord; the last bar rings."""
    out = []
    for t, ln, i, ch in SEGS:
        lo = bass_note(ch, 36)                                         # C2..B2
        mid, top = chord_tone_from(ch, lo + 5), chord_tone_from(ch, lo + 14)
        if FORM[i] == LAST:
            out += [(t, ln, n, 56) for n in (lo - 12, lo, mid, top)]
            continue
        if FORM[i] in TWO_FOUR:
            out += [(t, ln - 20, n, 54) for n in (lo, mid)]
            continue
        for b in range(ln // Q):
            tb = t + b * Q
            out += [(tb, Q - 10, _fit(tb, Q - 10, lo, ch), 58),
                    (tb + T16, Q - T16 - 10, _fit(tb + T16, Q - T16 - 10, mid, ch), 46),
                    (tb + 2 * T16, E8 - 10, _fit(tb + 2 * T16, E8 - 10, top, ch), 50)]
    return below_melody(out)


def strings_track():
    out = []
    for t, ln, i, ch in SEGS:
        v = STRINGS_VEL.get(SECTION[i])
        if v:
            out += [(t, ln - 10, n, v) for n in tones(ch, 55)]
    return below_melody(out)


def bass_track():
    """A held root in the verses, one per beat in the loud sections; none in the intro; the last chord rings."""
    out = []
    for t, ln, i, ch in SEGS:
        sec, n = SECTION[i], bass_note(ch, 31)                         # G1..F#2
        if sec == "intro":
            continue
        if sec in LOUD and FORM[i] not in TWO_FOUR:
            out += [(t + b * Q, Q - 20, n, 82 if b == 0 else 72) for b in range(ln // Q)]
        else:
            out.append((t, ln if t + ln == END_TICK else ln - 20, n, 76))
    return below_melody(out)


def drum_track():
    """Cross-stick in SOFT_DRUMS sections, a backbeat in LOUD ones, a fill in the bar before a loud section,
    a crash where it starts. No drums in the intro, the first verse or the outro."""
    out = []
    for i, bid in enumerate(FORM):
        t0, sec, ln = BAR_START[i], SECTION[i], want_len(bid) * T16
        loud = sec in LOUD
        if sec in SOFT_DRUMS or loud:
            for beat in range(ln // Q):
                tb = t0 + beat * Q
                if beat % 2 == 0:
                    out.append((tb, 60, P.KICK, 80 if loud else 64))
                if loud and beat == 2:
                    out.append((tb + E8 + T16, 60, P.KICK, 58))
                if beat % 2 == 1:
                    out.append((tb, 60, P.SNARE if loud else P.STICK, 76 if loud else 54))
                out += [(tb, 60, P.HAT, 46 if loud else 38), (tb + E8, 60, P.HAT, 32)]
        nxt = SECTION.get(i + 1)
        if nxt in LOUD and nxt != sec and (sec in SOFT_DRUMS or sec in LOUD):      # fill into a loud section
            fb = t0 + ln - Q
            out = [e for e in out if not (fb <= e[0] < t0 + ln)]
            out += [(fb + k * T16, 40, P.SNARE, 56 + 8 * k) for k in range(4)]
        if loud and SECTION.get(i - 1) != sec:
            out.append((t0, 240, P.CRASH, 92))
    return [(st, min(du, END_TICK - st), n, v) for st, du, n, v in out]


TRACKS = [("Piano Melody", 0, 0, melody_track()), ("Piano Accompaniment", 1, 0, piano_left()),
          ("Piano Background", 4, 0, background_track()), ("Strings", 2, 48, strings_track()),
          ("Bass", 3, 33, bass_track()), ("Drums", 9, None, drum_track())]
TRACKS = [tr for tr in TRACKS if tr[3]]                 # an excerpt may leave a part empty
TRACK = {name: notes for name, ch, prog, notes in TRACKS}


def _check_arrangement():
    for name in ("Piano Accompaniment", "Piano Background", "Strings", "Bass"):   # under the tune, never on it
        for t, n, d, i in NOTES:
            sound = [m for st, du, m, v in TRACK.get(name, []) if st < t + d and st + du > t]
            assert not sound or max(sound) < n, (name, FORM[i], t, n, max(sound), "reaches the tune")
            assert all((n - m) % 12 for m in sound), (name, FORM[i], t, n, "sounds the tune's pitch")
    for name, ch, prog, notes in TRACKS:
        for st, du, n, v in notes:
            assert du > 0 and st + du <= END_TICK, (name, st, du, "bad length or rings past the end")
    mel = {t: v for t, d, n, v in TRACK["Piano Melody"]}
    for st, du, n, v in TRACK.get("Piano Background", []):
        assert v <= mel[st] - BG_DROP and n % 12 in CHORD_PCS[chord_at(st)][1], ("background note", st, n, v)
        assert SECTION[_index(st)] not in BG_OFF, "background voice where BG_OFF says none"
    assert all(n <= 50 for st, du, n, v in TRACK.get("Bass", [])), "the bass stays at or below D3"
    assert not [st for st, du, n, v in TRACK.get("Drums", []) if SECTION[_index(st)] in ("intro", "verse", "outro")], \
        "intro, first verse and outro have no drums"
    # song-specific: crashes on each chorus downbeat; every beat of the accompaniment keeps a bass note
    crashes = [FORM[_index(st)] for st, du, n, v in TRACK.get("Drums", []) if n == P.CRASH]
    assert crashes == [9, 9], crashes
    lows = {st for st, du, n, v in TRACK["Piano Accompaniment"] if n <= 52}   # C2-E3: the bass or its stand-in
    missing = [t for t in range(0, END_TICK, Q) if t not in lows and FORM[_index(t)] != LAST]
    assert not missing, ("beats without a bass note", [(FORM[_index(t)], (t - BAR_START[_index(t)]) // Q) for t in missing])


_check_arrangement()


def main():
    P.write_midi(BASE + ".mid", TRACKS, BPM, END_TICK + 2 * PPQ, TITLE, key=KEY, tempos=TEMPOS)
    P.render_preview(BASE + ".wav", TRACKS, BPM, END_TICK, tempos=TEMPOS)
    sec, peak, rms = P.wav_stats(BASE + ".wav")
    print("wrote", BASE + ".mid,", BASE + ".wav",
          f"({len(FORM)} bars at {BPM} BPM, {sec:.0f} s, peak {peak:.1f} dBFS, RMS {rms:.1f} dBFS)")
    print("tracks:", ", ".join(f"{n} {len(v)}" for n, v in TRACK.items()))


# ------------------------------------------------------------------ verification
def background_gap():
    """RMS of the tune minus the background voice (dB), over the stretches where the background plays."""
    import numpy as np
    if "Piano Background" not in TRACK:
        return None
    n = int((P.tsec(END_TICK, BPM, TEMPOS) + 3) * P.SR)
    mask, rms = np.zeros(n, bool), []
    for name in ("Piano Melody", "Piano Background"):
        mix = np.zeros(n)
        for st, du, m, v in TRACK[name]:
            t0, t1 = P.tsec(st, BPM, TEMPOS), P.tsec(st + du, BPM, TEMPOS)
            P.put(mix, t0, P.piano(m, t1 - t0, v), P.GAINS[name])
            if name == "Piano Background":
                mask[int(t0 * P.SR):int(t1 * P.SR)] = True
        rms.append(mix)
    return 20 * np.log10(np.sqrt((rms[0][mask] ** 2).mean()) / np.sqrt((rms[1][mask] ** 2).mean()))


def verify():
    """Re-read the written MIDI: melody == the transcription, tempo (+ rit.), key, background 8-14 dB down."""
    if not os.path.exists(BASE + ".mid"):
        print("no", BASE + ".mid yet")
        return False
    fmt, ppq, tracks = P.read_midi(BASE + ".mid")
    data = open(BASE + ".mid", "rb").read()
    tempo_ok = data.count(b"\xff\x51\x03") == 1 + len([t for t in TEMPOS if t > 0]) and P.tempo_bytes(BPM) in data
    key_ok = P.key_bytes(KEY) in data
    mel = [(tk, n) for tk, n, v in tracks.get("Piano Melody", [])] == [(t, n) for t, n, d, i in NOTES]
    print(f"format {fmt}, {ppq} PPQ: " + ", ".join(f"{k} ({len(v)} notes)" for k, v in tracks.items() if v))
    print(f"melody {len(NOTES)} notes match the transcription: {mel}; tempo {BPM} (+{len(TEMPOS)} changes): "
          f"{tempo_ok}; key {KEY}: {key_ok}")
    gap = background_gap()
    gap_ok = gap is None or 8 <= gap <= 14
    print("no background piano: level check skipped" if gap is None else
          f"background piano {gap:.1f} dB under the melody (want 8-14): {gap_ok}")
    return mel and tempo_ok and key_ok and gap_ok


if __name__ == "__main__":
    if "--verify" in sys.argv:
        sys.exit(0 if verify() else 1)
    main()
