---
name: score-to-song
description: Use when the user sends sheet music (a staff piano arrangement or jianpu/numbered notation, as images or PDF), optionally with a recording (mp3/wav) of the song, and wants it as a playable song file: a MIDI plus a WAV with piano melody and a band ("make this a wav", "turn this score into a song", "piano and band version", "sync it to the record").
---

# Score → song (piano + band, MIDI + WAV)

The result is one Python script per song, `<song>.py`, in the user's working folder. It holds the
transcription as data, checks it at import, and writes `<song>.mid` (General MIDI) and `<song>.wav`.
The sheet is the source of truth for the notes. A recording, when there is one, is the source of truth for
tempo, key, form and (for jianpu) chords.

Bundled scripts are in `scripts/` next to this file. Run them with `python3`. They need numpy, and
`staff_grid.py` also needs Pillow.

| Script | What it is |
|---|---|
| `scripts/band_engine.py` | MIDI writer/reader, piano/strings/bass/drums synth, `render_preview`, `wav_stats` |
| `scripts/song_template.py` | A complete song (Ode to Joy) showing the data layout, the arrangement and every check |
| `scripts/record_sync.py` | Tempo, beat grid, per-beat bass/chroma table and section finder for a recording |
| `scripts/staff_grid.py` | Finds the staves on a page and writes zoomed crops with every line and space labelled |

## 0. Set up

1. Check whether the song already has a script in the folder (`grep -l` the title and its romanised
   form in `*.py`). If it does, ask whether to revise it or write a new version. Never overwrite one silently.
2. Copy `band_engine.py` into the folder if it isn't there yet. Then copy `song_template.py` to
   `<song>.py` (pinyin/ASCII name). If the folder already has song scripts, model on the closest one instead.
   Section 3 still wins over older habits.
3. Read the template once: everything between the `song data` markers gets replaced, and so do the
   song-specific asserts at the end of `_check` and `_check_arrangement`.

## 1. Read the sheet

- Header: title and credits, key signature (→ `KEY = (sharps, minor)`), metre and every metre change
  (`TWO_FOUR` or a similar set), printed tempo, bar count.
- Form: repeats, 1st/2nd endings, D.S./D.C., coda, fine. `_PARTS` lists the *played* bar order by section.
  Print `len(FORM)` and assert it.
- Notes: run `python3 <skill dir>/scripts/staff_grid.py page.png crops/ --clefs tb --bars 2` (use
  `--clefs t` for a lead sheet) and read each bar from the labelled crops, not from the thumbnail. Check that
  each page's staff count is plausible, and that a known note sits on its label (the key signature's flats
  and sharps are on the lines and spaces they name). If a label sits between two lines, the grid is off.
  For jianpu there is no grid: zoom in on each line. Each bar is `name:sixteenths` tokens
  (`4/3` triplet 8th, `1/2` 32nd; `~` ties into the same pitch; `r` rest). For jianpu, note which octave
  `1` is and the dots above and below.
- The melody is the *tune*: the top line of the right hand. Octave doublings, cue-size or bracketed fills
  and high decorations are not melody. Pickups into the next phrase and sung 32nd figures are melody.
- Markup on the page (highlighter, handwritten notes, red circles) isn't music: read the print under it.
- Grace notes: drop them. If one carries a syllable, take a 32nd from the note next to it.
- A printed bar that is a 16th too long or short: fix it to the metre and say so in the docstring.
- An arc at the start of a bar is usually a tie end, not a fermata. Fermatas and rit. go in
  `RIT = {16ths from the last bar's start: fraction of BPM}`, which becomes the MIDI tempo map.
- Chords per half bar (or per beat where the left hand changes): read them from the left hand's bass and
  chord tones. Slash chords keep the printed bass. Every name goes in `CHORD_PCS`.
- Repeated lyric lines (verse 1 and 2, the last chorus) should read the same. Write them once and map
  them in `SAME_TUNE`. This is what catches misread notes.

When a check rejects a bar, zoom into that bar again before you change the check.

## 2. With a recording: sync to it

```bash
S=<skill dir>/scripts/record_sync.py
python3 $S song.mp3                                  # tempo candidates, refined BPM, beat-grid phase
python3 $S song.mp3 --bpm 74.5 --from 0 --to 40      # per-beat table: onset, bass pc, chroma
python3 $S song.mp3 --bpm 74.5 --bass "D C# B A G A D E" --step 2   # where a section's bass line sits
```

- The helper decodes with afconvert (macOS) or ffmpeg. On synthetic click tracks it gets the BPM within 0.02
  and the beats within ~10 ms. It picks the strongest candidate between `--min 50` and `--max 140`.
  Decide half or double time from the sheet's note values (a ballad at ♩=54 is not 108).
  `--bpm X` is refined by ±1.5 unless you add `--exact`.
- Beat 0 of the grid may fall before the music starts. The downbeat is the grid beat where the bass
  changes and the phrase starts; the snare falls on 2 and 4.
- `--bass` finds where a section sits and may rank a later pass above the first. Any pass fixes the
  downbeat; count bars from there. `--tune` is weaker, because the band masks the voice.
- Key: start from the printed key. A near-tie with the key a fifth away is the same key. Transpose only
  when a shifted copy of the printed scale and chords clearly fits better.
- Single beats in the bass column often show the fifth or a passing note. Read chords from bass and chroma
  together, voted per half bar over every pass of the section, never from the bass column alone.
- Form: records cut, add and repeat sections (their own intro, a shorter interlude, a fade-out). Follow
  the record's form, but end on the score's own close unless the user wants the record's ending. If the
  record's own intro is long, cut it to one or two bars from the score.
- Constants to add: `BPM` (the record's, 3 decimals), `LEAD_SEC` (the first downbeat; lead with rests
  or shift the first bar), `TRANSPOSE`, and `REC_AT = {section: seconds}`, asserted against the bar
  timeline to ±0.1 s. Measure these values; never copy them from another script.

Without a recording, use the printed tempo. If none is printed, choose one and say so.

## 3. Arrangement rules (the template asserts them)

- Tracks: Piano Melody ch0, Piano Accompaniment ch1, Strings ch2 (GM 48), Bass ch3 (GM 33),
  Piano Background ch4, Drums ch9.
- Nothing in the band reaches the melody or sounds its pitch class at the same time. `below_melody` cuts
  a note short where the tune arrives and drops it only if less than a 16th is left. `_fit` swaps a
  clashing left-hand note for the nearest clear chord tone, so no beat loses its bass.
- Where the tune dips low (an intro line around B♭3), the band moves down or thins out for those bars,
  rather than failing the check.
- Background piano: a chord tone a third or sixth under the tune, at least `BG_DROP` (22) velocity softer,
  off in the intro and first verse. `--verify` measures it 8–14 dB under the melody.
- Build-up: a sparse intro and first verse (no drums, no bass in the intro), fuller choruses, a crash on
  each chorus downbeat, fills into sections, no drums in the outro, and a held final chord.
- For an excerpt (only part of a song), still build up: the intro and first phrase are bare, and the
  later phrases get strings, cross-stick and the background piano (split a long verse into `verse`/`verse2`
  if needed). Skip checks for sections that aren't there. If the last bar ends on pickups into the next
  phrase, drop them, hold the bar's chord and add a bar of that chord as the close.

## 4. Render and verify

```bash
PYTHONDONTWRITEBYTECODE=1 python3 <song>.py            # writes .mid + .wav, prints bars, BPM, length, peak/RMS
PYTHONDONTWRITEBYTECODE=1 python3 <song>.py --verify   # re-reads the .mid: melody == transcription, tempo, key, bg gap
```

Both must succeed. The import-time asserts are the transcription checks; don't loosen one to make it pass.

## 5. Report

Tell the user:
- the files, the length, the BPM (printed or the record's) and the played form;
- every judgment call: dropped grace notes, fixed bar totals, chords you chose, misreads you corrected,
  and how the record's form differs from the score's;
- that `--verify` proves the MIDI matches the transcription, not that the transcription matches the page.
  Ask them to listen through once.

Don't commit unless asked.

## Common mistakes

| Mistake | Fix |
|---|---|
| Guessed the tempo although a recording exists | Run `record_sync.py`; sync the BPM, downbeat and form |
| Played a bracketed fill or an arranger's decoration as melody | The melody is what is sung |
| Background voice as loud as the tune | `BG_DROP`; the 8–14 dB check |
| Band notes dropped under the tune, so downbeats go missing | Cut short and substitute (`below_melody`, `_fit`) |
| A verse misread differently in its repeats | `SAME_TUNE`; zoom in again |
| Ended on a live coda or ad-lib | End on the score's own close |
| Copied `LEAD_SEC`/BPM from another song script | Measure every value from this record |
