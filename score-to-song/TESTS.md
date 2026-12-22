# Tests – score-to-song skill

Test cases for checking the skill and its scripts. TC-01 to TC-03 are automated and need only
Python 3 and numpy. TC-04 to TC-06 are agent scenarios: run each with a fresh agent that has the skill loaded.

---

## Baseline (no-skill) behavior

Recorded from fresh agents given a song transcription and sync task without this skill:

- They can find a record's tempo, but they write a new analysis script every time, and the beat
  phase comes out 0.1–0.15 s early. They time frames at the start of a long FFT window instead of its centre.
- The bass pitch comes from a 4096-sample window, where A♭1 and A1 fall in the same bin, so a
  transposition gets suggested where there is none.
- They don't check for an existing script of the same song, so they would overwrite it.
- Arrangement rules vary per run: band notes double the tune, the background voice is too loud, and band
  notes under a held melody note are dropped whole, so downbeats go missing.
- Nothing re-reads the written MIDI, so a transcription bug and a writer bug look the same.

This is why the skill ships the helpers and states the arrangement rules as asserts in the template.

---

## TC-01: template renders and verifies

```bash
D=$(mktemp -d) && cp score-to-song/scripts/{band_engine,song_template}.py "$D" && cd "$D"
PYTHONDONTWRITEBYTECODE=1 python3 song_template.py && PYTHONDONTWRITEBYTECODE=1 python3 song_template.py --verify
```

Expect: `36 bars at 96 BPM, 95 s, peak -1.0 dBFS`, then `melody 137 notes match the transcription: True`,
the tempo and key both `True`, `background piano 12.6 dB under the melody (want 8-14): True`, and exit code 0.

## TC-02: an import-time check catches a misread

In the copied template, change bar 19's chords to `"D:8 A:8"`.
Expect: `AssertionError: (19, 74, 'A', 'melody clashes')`. The D5 on beat 3 rubs against the C♯ of A.
Change the range assert's `A5` to `B5`. Expect `melody range moved`.

## TC-03: tempo and beat grid on synthetic click tracks

```bash
python3 - <<'EOF'
import numpy as np, wave
SR=22050; bpm=74.5; t0=2.37; beat=60/bpm; dur=300; rng=np.random.default_rng(2)
x=np.zeros(int(SR*dur)); k=0
while t0+k*beat<dur-1:
    i=int((t0+k*beat)*SR); n=int(0.08*SR)
    x[i:i+n]+=rng.standard_normal(n)*np.exp(-np.arange(n)/(0.015*SR))*rng.uniform(0.3,1)
    if k%2: j=int((t0+(k+0.5)*beat)*SR); x[j:j+n]+=0.4*rng.standard_normal(n)*np.exp(-np.arange(n)/(0.008*SR))
    k+=1
x+=0.05*rng.standard_normal(len(x)); x/=np.abs(x).max()*1.1
w=wave.open("/tmp/synth.wav","w"); w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
w.writeframes((x*32767).astype(np.int16).tobytes()); w.close()
EOF
python3 score-to-song/scripts/record_sync.py /tmp/synth.wav
```

Expect: `BPM 74.500` and `beats fall at 0.76x s` (true phase 2.37 mod 0.8054 = 0.759).
Add A♭1/E♭2 sine bass notes, one per bar, and run with `--from 0 --to 6`. Expect the bass column to read
`Ab` and then `Eb`, not `A`/`D`.

## TC-03b: staff finder on a page

```bash
python3 score-to-song/scripts/staff_grid.py page1.png /tmp/crops --clefs tb
```

Use a piano arrangement page with grey staff lines and a highlighted bar. Expect one line per staff (two per
system), five rows each at an even spacing, and crops where the key signature's flats sit on their labelled
lines (B♭ on B4 in treble). A first version that used a fixed `< 128` threshold found 4 of 10 staves on such
a page.

## TC-04: sync to a real recording (agent)

Give the agent a pop recording with a known tempo (e.g. a song whose sheet prints ♩ and that is
click-tracked) and the request "make it a song and sync it to the record", but no pages.
Pass if:
- it runs `record_sync.py` instead of writing its own analysis;
- the BPM is within 0.05 of the known value, and it chooses between half and double time from the sheet's
  note values;
- it reports `LEAD_SEC` from the grid plus the bass change and backbeat, and lists the `REC_AT` anchors it would assert;
- it checks for an existing script of the song first.

## TC-05: transcription from a page (agent)

Give the agent page 1 of a piano arrangement whose correct transcription you have, and ask for a script
covering bars 1–12.
Pass if:
- `SHEET` matches the reference bar for bar (recorded run: 12/12 bars identical, chords identical);
- grace notes are handled per the skill, and repeated verse bars share `SAME_TUNE`;
- the script runs, `--verify` exits 0, and the report lists its judgment calls;
- it still builds up across the excerpt and did not loosen any check.

Recorded runs: two fresh agents, one with the skill in a project and one with it installed by
`install.sh` and working in an empty folder. Both produced the reference `SHEET` for bars 1–12 exactly.

## TC-06: existing script

Give the agent a folder that already has `<song>.py` for the requested song.
Pass if it asks whether to revise it or write a new version, and does not overwrite it.
