# CLAUDE.md

This repo holds the source of one agent skill, `score-to-song`: sheet music in, MIDI + WAV out.
`score-to-song/SKILL.md` describes how the skill is used. This file is about changing it.

## Commands

Run from the repo root.

```bash
# smoke test (TC-01): render the template and verify it, in a throwaway folder
D=$(mktemp -d) && cp score-to-song/scripts/{band_engine,song_template}.py "$D" &&
  PYTHONDONTWRITEBYTECODE=1 python3 "$D/song_template.py" &&
  PYTHONDONTWRITEBYTECODE=1 python3 "$D/song_template.py" --verify

./install.sh    # copy the skill to ~/.claude/skills/score-to-song/
```

There is no build, linter or test runner. The test cases are in `score-to-song/TESTS.md`: TC-01 to TC-03b are
run by hand (TC-02 needs two edits to a template copy, TC-03b needs a page image), and TC-04 to TC-06 are
scenarios for a fresh agent with the skill loaded.

Don't run the template in place: it writes `.mid` and `.wav` next to itself.

`install.sh` copies, so run it again after an edit. It doesn't remove files that were deleted or renamed
in the source.

## Architecture

- `scripts/band_engine.py`: MIDI writer/reader and synth. The WAV preview picks voice and gain by track
  *name* (`GAINS`, `VOICES`), so a new or renamed track needs a `GAINS` entry.
- `scripts/song_template.py`: a complete song. It imports `band_engine` from its own folder, checks the
  transcription and arrangement at import, and `--verify` re-reads the written MIDI. Song data sits between
  the `song data` markers, but the song-specific asserts at the end of `_check` and `_check_arrangement`
  are outside them.
- `scripts/record_sync.py`: standalone tempo, beat-grid and harmony analysis of a recording.
- `scripts/staff_grid.py`: standalone; writes labelled staff crops from a page image.

Users copy `band_engine.py` and the template into their own song folders. A change to the engine's API can
break song scripts that already exist there.

## Constraints

- Python 3 and numpy. Pillow is used only by `staff_grid.py`. No mido and no soundfont.
- Decoding recordings uses `afconvert` (macOS) or `ffmpeg`.
- Don't loosen an assert to make a render pass.
- The bundled example stays public domain. Never commit scanned sheet music or recordings. Audio and MIDI
  are gitignored, but images and PDFs are not.

## Keep in sync

| When you change | Also update |
|---|---|
| Add or rename a script | Script table in `SKILL.md`, features and layout in `README.md`, `TESTS.md` |
| Add a file other than `SKILL.md`, `TESTS.md` or `scripts/*.py` | `install.sh`, which copies only those |
| Arrangement rules or constants (`BG_DROP`, the 8–14 dB gap, channels, programs) | `SKILL.md` section 3, the template's asserts, features in `README.md` |
| `GAINS` or the `piano()` voice in `band_engine.py` | Re-run TC-01; the dB gap in `TESTS.md` may move |
| The template's song or arrangement | Expected numbers in `TESTS.md` TC-01 and TC-02, the example in `README.md` |
| Section numbering in `SKILL.md` | Its own "Section N" references |
