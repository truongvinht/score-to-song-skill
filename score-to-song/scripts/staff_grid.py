#!/usr/bin/env python3
"""Find the five-line staves on a sheet-music page and write zoomed crops with every line and space labelled.

Usage:
  python3 staff_grid.py PAGE.png OUTDIR [--clefs tb] [--scale 3] [--bars 0]
    --clefs   the clef of each staff in a system, top to bottom, repeated down the page:
              t = treble, b = bass, n = no labels (default "tb": a piano grand staff; "t" for a lead sheet)
    --scale   zoom factor of the crops (default 3)
    --bars N  also cut every system into N equal-width slices (0 = whole width only)
Prints each staff's line rows (y in page pixels) and the crop file names. Needs numpy and Pillow.
Staff lines are found as rows that are dark across most of the page width, so a page with skew, heavy
markup or very short staves may need its rows checked by eye: open the crop, and if a label sits between
two lines, the grid is off.
"""
import argparse, os

import numpy as np
from PIL import Image, ImageDraw

LETTERS = "CDEFGAB"
BOTTOM = {"t": ("E", 4), "b": ("G", 2)}         # the note on each clef's bottom line


def step_name(letter, octave, steps):
    i = LETTERS.index(letter) + 7 * octave + steps
    return f"{LETTERS[i % 7]}{i // 7}"


def find_staves(gray, thr=190):
    """[[y1..y5]] for each staff: rows dark across much of the inked width, five of them at an even spacing.
    Staff lines are often grey in scans, so 'dark' is < thr (not < 128); beams and markup are skipped because
    they don't repeat at the staff spacing."""
    dark = gray < thr
    cols = np.where(dark.mean(0) > 0.02)[0]
    x0, x1 = (cols[0], cols[-1]) if len(cols) else (0, gray.shape[1] - 1)
    frac = dark[:, x0:x1 + 1].mean(1)
    rows = np.where(frac > 0.3)[0]
    if len(rows) < 5:
        return [], (x0, x1)
    gaps = np.diff(rows)
    gaps = gaps[(gaps > 2) & (gaps < 40)]
    sp = int(np.bincount(gaps).argmax()) if len(gaps) else 0           # the most common line spacing
    have = set(rows.tolist())

    def near(y):
        return next((y + d for d in (0, -1, 1) if y + d in have), None)

    staves, used = [], -1
    for r in rows:
        if r <= used:
            continue
        ys = [r]
        for k in range(1, 5):
            y = near(ys[-1] + sp)
            if y is None:
                break
            ys.append(y)
        if len(ys) == 5:
            staves.append([float(y) for y in ys])
            used = ys[-1] + sp // 2
    return staves, (x0, x1)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("page")
    ap.add_argument("outdir")
    ap.add_argument("--clefs", default="tb")
    ap.add_argument("--scale", type=int, default=3)
    ap.add_argument("--bars", type=int, default=0)
    a = ap.parse_args()
    os.makedirs(a.outdir, exist_ok=True)
    im = Image.open(a.page).convert("RGB")
    gray = np.asarray(im.convert("L"), dtype=np.float32)
    staves, (x0, x1) = find_staves(gray)
    print(f"{a.page}: {len(staves)} staves, ink x {x0}-{x1}")
    if not staves:
        print("no staves found: crop by hand")
        return
    base = os.path.splitext(os.path.basename(a.page))[0]
    for k, ys in enumerate(staves):
        clef = a.clefs[k % len(a.clefs)]
        gap = (ys[-1] - ys[0]) / 4
        top, bot = int(ys[0] - 4.5 * gap), int(ys[-1] + 4.5 * gap)      # room for 3-4 ledger lines
        top, bot = max(top, 0), min(bot, gray.shape[0] - 1)
        crop = im.crop((x0, top, x1 + 1, bot)).resize(((x1 + 1 - x0) * a.scale, (bot - top) * a.scale), Image.LANCZOS)
        pad = 44
        out = Image.new("RGB", (crop.width + pad, crop.height), "white")
        out.paste(crop, (pad, 0))
        d = ImageDraw.Draw(out)
        if clef in BOTTOM:
            letter, octave = BOTTOM[clef]
            for s in range(-8, 17):                                     # 4 ledger positions each way
                y = (ys[-1] - s * gap / 2 - top) * a.scale
                if 0 <= y < out.height:
                    on_line = s % 2 == 0
                    d.text((2, y - 6), step_name(letter, octave, s), fill=(200, 0, 0) if on_line else (0, 0, 200))
                    if on_line and 0 <= s <= 8:
                        d.line((pad - 6, y, pad, y), fill=(200, 0, 0))
        name = os.path.join(a.outdir, f"{base}_staff{k + 1:02d}_{clef}.png")
        out.save(name)
        print(f"staff {k + 1} ({clef}): lines at y " + " ".join(f"{y:.0f}" for y in ys) + f" -> {name}")
        if a.bars:
            w = out.width - pad
            for j in range(a.bars):
                sl = out.crop((0, 0, pad, out.height))
                piece = out.crop((pad + j * w // a.bars, 0, pad + (j + 1) * w // a.bars, out.height))
                both = Image.new("RGB", (pad + piece.width, out.height), "white")
                both.paste(sl, (0, 0))
                both.paste(piece, (pad, 0))
                both.save(name[:-4] + f"_part{j + 1}.png")


if __name__ == "__main__":
    main()
