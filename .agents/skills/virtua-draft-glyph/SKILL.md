---
name: virtua-draft-glyph
description: Draft new or repaired Virtua Grotesk glyphs using Nano Banana calibrated 3-glyph strips, runebender trace (img2bez), dyadic grid refitting, Runebender thickness heatmaps, and second-agent critique.
---

# Virtua Grotesk New-Glyph and Eval Workflow

Follow this workflow when adding missing glyphs (for example `GF_Latin_Plus`) or refining drafts in Virtua Grotesk. Focus on **Regular (14 pt)** first unless Eli names another master.

## 1. Anchor to Approved References

- Read `CONTEXT.md` and `EVALS.md`.
- Use Eli's green Regular Latin core reference glyphs (`H O n o e R G a c f r s t D E B V`) as the visual and numeric anchor (thickness median `96.0`, math axis `y=352`, 16-unit exposed bevels, 8-unit tight-junction flats).
- Inspect the nearest green donor outlines using the compact codec (`.venv/bin/python sources/eval_harness.py codec <donors> --master Regular`) or Runebender `read_glyph` so curves, flats, and terminals share one construction.
- For repairing existing glyphs, prefer bounded delta edits (`transform_points`, `set_point`, `adjust_width`) over rewriting whole outlines. Keep the 2-unit grid as a hard gate (`off_2 == 0`) and the 8-unit grid as the structural default (never add popcount checks).
- Run `.venv/bin/python sources/eval_harness.py triage --master Regular --script Latin` to refresh the ranked issue backlog (`output/evals/triage/triage.md`) before starting a repair batch.

## 2. Generate and Trace Calibrated 3-Glyph Strips (for New Organic Glyphs)

1. Render a pure black-on-white (`#000000` on `#FFFFFF`) style sheet of Eli's green core glyphs and a 3-slot template strip showing two untouched flanking references around an empty center slot (such as `n [ ] o`, `o [ ] o`, `H [ ] o`, or `H [ ] O`).
2. Invoke `image-generator` (Nano Banana) to draw ONLY the target glyph centered in the gap, matching Virtua's stroke weight, 45-degree bevels, flat terminals, and baseline, with no gray, labels, or gridlines.
3. Convert the generated image to PNG in `output/evals/` and trace it with Runebender:

```sh
runebender --json trace output/evals/gen-<glyph>.png \
  --mode strip --glyph <glyph> \
  --font sources/VirtuaGrotesk-Regular.ufo \
  --left-reference <LEFT> --right-reference <RIGHT> \
  --profile clean
```

## 3. Refit Cleanly onto the Dyadic Grid

- Use the calibrated trace as a proportion and weight blueprint, then build clean minimal cubic contours on the **8-unit structural grid** (2-unit subgrid only for small optical corrections or centered junction cuts).
- Match `CONTEXT.md`:
  - 16-unit 45-degree bevels on straight exposed corners; 8-unit flats at tight junctions and curve-to-curve merges (never acute points).
  - Axis-aligned extrema on bowls and arches.
  - Leftmost start point in Latin (ties broken at lowest point).
  - Advance widths and sidebearings on the 8-unit grid.
- Mark every AI draft **purple** in both `com.runebender.markLabel` (`purple`) and `public.markColor` (`0.54,0.44,0.88,1`).
- Register every new glyph in `contents.plist` and `public.glyphOrder` across all 8 masters with identical contour and point structure so `.venv/bin/fgtools lint-glifs` stays clean (other masters may hold Regular purple placeholders while working on Regular).

## 4. Verify with Thickness Heatmap, Render Proof, and Second-Agent Review

1. Run Tier 0 + Tier 1 thickness-heatmap verification beside `H O n o`:

```sh
.venv/bin/python sources/eval_harness.py verify H O n o <glyphs> \
  --masters Regular \
  --json-out output/evals/batch.json \
  --sheet-out output/evals/batch-sheet.png
```

2. Run `.venv/bin/fgtools render <glyphs> --master Regular --out output/render/batch.png` and read both PNGs directly to check weight consistency, text color, and reference-font fit.
3. Run `.venv/bin/fgtools lint-glifs`.
4. Send the rendered PNGs, thickness heatmap, JSON metrics, and GLIFs to an independent second-agent reviewer (`research` subagent) to return `pass` or `fault` with exact coordinates. Fix real faults and re-verify before handoff.
5. Run `make build`, `make status`, and `make proofs NO_BUILD=1`. Verify `http://127.0.0.1:8770/` and report every remaining visible note to Eli (a pass is not approval).

## 5. Japanese Hiragana and Katakana Extension Rules

- Anchor structure and proportions to `reference-fonts/ibmplexsansjp/IBMPlexSansJP-Regular.ttf` scaled to 1024 UPM, and match Virtua's Latin Regular core (`H O n o`, thickness `96`) at a Kana target thickness of **`88` units** (`168` in Bold) so dense multi-stroke Kana match Latin optical color.
- Use `1024` em-square advance width, vertical core span `y = -32..800` centered at `y = 384`, `16`-unit 45-degree chamfers on exposed straight corners, `8`-unit flats at tight junctions and curve landings, and flat terminals without calligraphic flares.
- Use `sources/eval_harness.py verify H O n o <kana-glyphs> --masters Regular` (which automatically calibrates Japanese Kana against `88` units and checks full-width `1024` advance, 2-unit grid, zero kinks, and zero overlaps) plus mixed `HOno あいうえお アイウエオ` visual proofs before handoff.
