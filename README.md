# score-to-song-skill

An AI coding-agent skill that turns sheet music into a playable song. You give it a photo, scan or PDF of a
piano arrangement or a jianpu (numbered notation) sheet, and optionally a recording of the song. You get a
General MIDI file plus a WAV preview: the melody on piano, with a piano accompaniment, a soft background
piano, strings, bass and drums.

## Features

- **Transcription as data.** Every bar becomes a line of `name:sixteenths` tokens in one Python script per
  song, so a wrong note is a one-word fix and the whole song re-renders in seconds.
- **Import-time checks.** Bar totals for every metre, ties, the melody range, octave leaps, repeated phrases
  that must read the same, melody against chords, and the form length. Misreads fail loudly, not silently.
- **An arrangement that stays out of the tune's way.** No band note reaches the melody or doubles its pitch.
  Clashing notes are cut short or swapped for another chord tone, so no beat loses its bass. The background
  piano sits 8–14 dB under the melody.
- **Sync to a recording.** `record_sync.py` finds the tempo (to about 0.02 BPM), the beat grid (to about
  10 ms) and a per-beat bass/chroma table, and locates sections by their bass line. The song can then
  follow the record's tempo, key and form.
- **Self-verifying.** `--verify` re-reads the written MIDI and checks the melody note for note against the
  transcription, plus the tempo map, key signature and background level.
- **Reads pages with a grid.** `staff_grid.py` finds every staff and writes zoomed crops with each line and
  space labelled (E4, F4, G4 …), so pitches are read, not guessed.
- **No heavy dependencies.** Python 3 and numpy (plus Pillow for `staff_grid.py`). MIDI and audio are written by the bundled `band_engine.py`
  (no mido, no soundfont). Decoding an mp3 needs `afconvert` (macOS) or `ffmpeg`.

## Installation

Run the included install script to copy the skill into `~/.claude/skills/`:

```bash
./install.sh
```

Or copy it manually into your agent's skills directory:

```bash
cp -r score-to-song/ <your-agent-skills-dir>/score-to-song/
```

## Usage

Trigger the skill with a slash command, or send the sheet with a natural-language request:

```
/score-to-song
```

or

```
Make this score a wav            (with the page images attached)
Piano and band version of this song, sync it to "song.mp3"
```

The agent will:
1. Check the folder for an existing script of the song, then copy `band_engine.py` and the template.
2. Read the sheet: key, metre, tempo, form (repeats, endings, D.S./coda), and every bar of the tune and
   its chords.
3. With a recording: measure the tempo, downbeat, key and form, and anchor sections to record time.
4. Write `<song>.py`, render `<song>.mid` and `<song>.wav`, and run `--verify`.
5. Report the form, the tempo and every judgment call (grace notes, fixed bars, chosen chords).

### Example

The bundled template plays Ode to Joy (public domain):

```bash
mkdir -p /tmp/demo && cp score-to-song/scripts/{band_engine,song_template}.py /tmp/demo/ && cd /tmp/demo
python3 song_template.py            # writes song_template.mid + .wav (36 bars, 95 s)
python3 song_template.py --verify   # melody 137 notes match the transcription: True ...
```

A song's data looks like this:

```python
BPM = 96
KEY = (2, 0)                                   # D major
SHEET = {
    1: "F#5:4 F#5:4 G5:4 A5:4",
    2: "A5:4 G5:4 F#5:4 E5:4",
    4: "F#5:6 E5:2 E5:8",
    ...
}
SAME_TUNE = {5: 1, 6: 2, 7: 3}                 # repeated phrases are written once
_CH = {1: "D:8 G:4 D:4", 2: "A", ...}          # chords per half bar / beat
_PARTS = [("intro", [17, 18]), ("verse", list(range(1, 9))), ("chorus", list(range(9, 17))), ...]
```

## Repository layout

```
score-to-song/
  SKILL.md                 the skill: workflow, sync, arrangement rules, report
  TESTS.md                 baseline behaviour and test cases
  scripts/
    band_engine.py         MIDI writer/reader + synth (piano, strings, bass, drums)
    song_template.py       a complete song script to copy
    record_sync.py         tempo / beat grid / chord-table helper for recordings
    staff_grid.py          finds staves on a page, writes labelled zoomed crops (needs Pillow)
install.sh
```

## License

[MIT](LICENSE)

The MIT license covers this software only. Sheet music, recordings and the songs generated from them remain
subject to their own copyrights; only use material you have the right to use.
