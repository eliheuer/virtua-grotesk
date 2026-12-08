# Worklog

## 2026-12-08

- Committed the Rust media specimen migration (`2b95cbf6b`).
- Resolved the `com.runebender.markLabel` vs `public.markColor` conflict (Option A: 125 Regular and 109 Bold green glyphs synced) and locked Eli's 17 Regular Latin core reference glyphs (`H O n o e R G a c f r s t D E B V`, thickness median `96.0`).
- Added `EVALS.md`, `sources/eval_harness.py` (Tier 0 gates, Runebender thickness heatmap evaluator, headless `agy` eval runner), `sources/held-out-glyphs.toml`, and `.agents/skills/virtua-draft-glyph/SKILL.md`.
- Added the first 4 missing non-composite `GF_Latin_Plus` glyphs (`pi`, `infinity`, `partialdiff`, `integral`) as purple drafts across all 8 masters using Nano Banana calibrated strips, `runebender trace` (`img2bez`), thickness heatmaps, and second-agent review.
- Open: Eli reviews the 4 new `GF_Latin_Plus` glyphs in Runebender (`http://127.0.0.1:8770/`) and picks the next Regular Latin batch.

## 2026-11-19

- Added the grade axis and tighter display spacing.
- Added `make masters` and verified that it preserves hand corrections. Fixed display advances across grades.
- Updated the Full Proof for optical sizing and grade.
- Simplified agent instructions and moved the generated grading report out of Git.
- Open: review Black display kerning and Arabic joins. Choose approved drawing controls for the drafting evaluator.
