# Virtua Grotesk Eval and Harness Plan

This document holds the audit of the current repository, the design for a Bitter Lesson aligned eval and harness system for Gemini Neon + Runebender + `agy`, and the step-by-step checklist to build and run it.

The target is a complete, consistent Latin, Arabic, Hebrew, and Japanese (Hiragana and Katakana) variable font ready for Google Fonts.

**Execution focus**: Finish **Regular (14 pt)** completely first across Latin, Arabic, Hebrew, and Japanese. Eli chooses every reference glyph. Once Regular is done and locked green, use Regular as the reference to complete Bold, Thin, Black, and the 144 pt masters.

## 1. Design Principle: Respect the Bitter Lesson

Good evals and tools amplify a strong multimodal model. Bad harnesses micromanage it.

- **Give Neon high-signal perception, not brittle micro-rules.** Do not write rigid formulas for every handle ratio or curve angle. Instead, give Neon Runebender's live geometry tools, thickness heatmaps, donor comparisons, and word proofs so the model can see and fix faults directly.
- **Keep hard checks physical and objective.** Enforce only properties that are always true for the font: master compatibility, 2-unit grid, zero kinks, zero overlaps, clean interpolation, HarfBuzz shaping and mark clearance, consistent stroke weight, and Google Fonts QA.
- **Optimize for outcome quality, not narrow proxies.** Pure pixel IoU against one reference drawing punishes valid width choices while missing small kinks or bad bevels. Pair structural gates with thickness-field consistency, tail outline error, and visual review.
- **Make every eval case small, readable, and hand-curated.** Every eval manifest, donor list, and proof sheet must be easy for Eli to open, inspect, prune, and clean up manually.
- **Match the eval harness to the production harness 1:1.** Measure Neon through the exact Runebender MCP and `agy` setup used for real drafting, not raw GLIF XML editing.
- **Use the dyadic grid where it helps, without over-constraining curves.** From `https://elih.net/blog/virtua-grotesk/`:
  - Enforce the **2-unit grid** (`off_2 == 0`) as a hard Tier 0 gate.
  - Keep the **8-unit grid** as the structural default for new drafts, bevels, and advances, reported as a soft metric (`on_8_pct`) so evals never punish optical 2-unit curve refinements (green Regular Latin itself sits at ~47% on-8).
  - **No popcount gates**: popcount is descriptive philosophy, not an automated verifier metric.
  - **Compact donor codec and bounded delta edits**: feed Neon compact `MOVE/LINE/CURVE/CLOSE` donor outlines (`sources/eval_harness.py codec`) and prefer bounded Runebender ops (`transform_points`, `set_point`, `adjust_width`) over rewriting whole outlines during repairs.

## 2. Current State Audit

### What already works well

- **Machine-readable design spec**: [CONTEXT.md](CONTEXT.md) defines the dyadic grid (`2` / `8`), chamfers (`16` / `8`), stem targets, weight extrapolation, and optical size settings in TOML blocks.
- **Clear review state machine**: Mark colors (`red`, `orange`, `yellow`, `green`, and `purple` for unreviewed AI drafts) are tracked in `STATUS.md` and enforced by `make check-changes`.
- **Strong existing Runebender CLI and MCP primitives**:
  - `runebender mcp --live` and `runebender agent serve` (headless unsaved session for evals).
  - `runebender thickness --json --reference <ref>` (2D local stroke weight heatmap).
  - `runebender spacing-scan` (ranked spacing proof strings and SVG review sheets).
  - `runebender check-proof` (compiles UFO/designspace and runs project shaping proofs).
  - `runebender compose` (anchor-driven composite proposals).
  - `runebender bolden --check` (learns and scores weight offset from approved controls).
  - `runebender proposal` (stages edits safely in `com.runebender.proposal.<task>` layers).
- **Strong `fgtools` and Fontspector QA**: `make test`, `make check-design`, `fgtools lint-curves`, `fgtools lint-glifs`, `fgtools corrections` (2,026 historical reviews from Git history), and `fgtools` word-thickness proofs.

### Concrete gaps holding back quality and speed

1. **Zero locked ground truth (`0 of 7352` green in `STATUS.md`).**
   - Regular currently has 449 yellow, 260 orange, 208 purple, 2 red, and 0 green glyphs.
   - The held-out benchmark manifest was removed in the Git history, and [sources/drawing_harness.py](sources/drawing_harness.py) warns that `sources/drawing-references/` holds unreviewed copies.
   - Without green anchor glyphs, neither `fgtools evaluate-drafting` nor composite promotion (`fgtools check-design --ready`) can run cleanly.

2. **Eval harness does not match the Runebender + `agy` workflow.**
   - `fgtools` `harnesses.toml` runs `claude`, `codex`, and `omp` on raw GLIF XML files without Runebender MCP, without visual proofs in the loop, and without `agy` / Gemini Neon.
   - [AGENTS.md](AGENTS.md) still references `agent_apply` and `review_proof`, while the Runebender MCP skills use `propose_edits`, `design_context` (`*.context.md`), and `DESIGN.md`.

3. **Incomplete weight and outline consistency checks.**
   - [CONTEXT.md](CONTEXT.md) has `[targets]` only for Regular (Latin, Hebrew, Arabic) and Bold Latin. Bold Arabic, Bold Hebrew, Thin, Black, and all 144 pt masters lack stroke targets.
   - `fgtools check-design` measures only axis-aligned horizontal and vertical spans plus bounding-box fill. It does not score 2D curve/diagonal weight consistency (where weight problems usually hide), bevel/tip rules, curve inflections, Arabic join seams, or interpolated intermediate weights.

4. **Synthetic eval tasks do not reflect real remaining work.**
   - Random point jitter (`displace()`) in `repair` is artificial. Real defects from the Git history (rejected `seen` v4, `samekh` v4, `hamzaabove-ar` Bold, Hebrew Bold drafts) are much better eval cases.
   - Most remaining work before Google Fonts is Bold transfer, relative derivation, outline/weight cleanup, composites/anchors, spacing/kerning, and clearing the remaining exclusions in [CONTEXT.md](CONTEXT.md) (`shape_languages`, `unreachable_subsetting`, and `uniE000` grid).

5. **Context noise and repo hygiene.**
   - [CONTEXT.md](CONTEXT.md) mixes drawing rules with marketing video rules. Splitting drawing context into a clean file for Runebender `design_context` keeps Neon focused on typography.
   - Unfinished media work in `documentation/media/` should stay separate from glyph commits so diffs and checks stay clean.

## 3. Weight Heatmap and Outline Quality System

Consistent apparent weight and clean outline quality across Latin, Arabic, Hebrew, and all weights has been a recurring struggle. Runebender's thickness heatmap solves this when used as both a visual tool and a numeric eval metric.

### How to use the thickness heatmap in evals and production

1. **Per-master reference calibration**:
   - Measure the approved green control glyphs in each master (`H`, `O`, `n`, `o` for Latin; approved stem/bowl controls for Arabic and Hebrew) with `runebender thickness --json`.
   - Record each script and master's target reference thickness and acceptable band (p10, median, p90, and max hotspot ratio relative to the control median).
2. **Numeric consistency score (no brittle handle rules)**:
   - For every drafted glyph, run `runebender thickness --json --reference <script_master_ref>` on the glyph outline (and on shaped words for Arabic joins and Latin/Hebrew pairs).
   - Flag three concrete failure modes automatically:
     - **Dark hotspots**: local thickness far above the reference band (common at diagonal joins, tight arches, Bold counters, and Arabic loops).
     - **Thin spots / pinches**: local thickness far below the reference band (common on curve quarters, shoulders, and bowl-to-stem transitions).
     - **Script-to-script or glyph-to-glyph drift**: glyph median thickness drifting away from the master's control median.
3. **Visual loop for Neon**:
   - Render every candidate next to 3 approved green donors with two aligned rows: black filled shapes and the Runebender thickness heatmap on the same `--reference` scale (matching `fgtools` `word_thickness.py`).
   - Neon inspects this image directly before finalizing its proposal. Because Neon can see bright/dark spots in the heatmap alongside the filled glyph, it can adjust curves holistically without rigid procedural formulas.
4. **Cross-weight interpolation sweep**:
   - Run the same thickness and kink check on compiled intermediate instances (`wght` 200, 300, 500, 550, 600, 800 and `opsz` 14, 72, 144) so weight consistency holds across the full variable space, not just at the drawn masters.

## 4. Target Architecture

### A. Unified Harness (`agy` + Gemini Neon + Runebender)

- **Interactive production**: Eli keeps Virtua Grotesk open in Runebender. Neon connects via `runebender mcp --live`, reads `design_context`, inspects with `analyze_glyph` + `proof` + thickness heatmap, stages edits with `propose_edits`, and surfaces only drafts that pass checks. Eli reviews proposals in Runebender and installs, nudges, or discards them.
- **Headless eval runs**: A thin runner prepares an isolated copy of `sources/`, starts `runebender agent serve` on that copy, invokes `agy -p --model <neon> --output-format json --sandbox` connected to that session, and scores the resulting proposals/UFOs.

### B. Four-Tier Verifier Stack

| Tier | Role | Checks |
| --- | --- | --- |
| **Tier 0: Hard Gates** | Binary pass/fail (must be 100%) | Master compatibility (contours, points, types, start points, components, anchors); 2-unit grid (`off_2 == 0`); zero kinks; zero overlaps; zero mixed contour+component glyphs; interpolation safety across `wght` and `opsz`; HarfBuzz shaping and mark clearance (`runebender check-proof` + Fontspector checks). |
| **Tier 1: Weight & Outline Metrics** | Continuous numeric quality signals | Runebender thickness heatmap stats (p10/median/p90, hotspot/thinspot excursions vs script controls, with small-glyph scaling for superiors/accents); soft dyadic metrics (`on_8_pct`, 8-unit advances); curve fairness (`fgtools lint-curves` inflections/joins); Arabic join continuity; word-strip color consistency; spacing anomaly score (`runebender spacing-scan`); held-out p95 Hausdorff distance + edge alignment drift. |
| **Tier 2: Calibrated Visual Critic** | Second-agent multimodal review | Structured JSON review of the standardized contact sheet (filled glyph + donors, points/grid, thickness heatmap, word strip at 400/550/700). Calibrated against Eli's past rejections in `fgtools corrections` (target >85% recall on Eli's rejections). |
| **Tier 3: Human Flywheel** | Eli's review updates the evals | Every manual rejection or fix in Runebender can be saved into the eval suite as a regression case. |

### C. Clean, Hand-Reviewable Eval Suites (Regular First)

Each suite is a small plain-text manifest (TOML or JSON) plus a visual contact sheet so Eli can review, pick references, and clean up the cases directly. Start with Regular (14 pt); add Bold transfer once Regular is complete.

1. **Suite 1 (Regular): Construction & Relative Derivation**
   - Regular glyphs derived from Eli's chosen green reference glyphs (for example `n -> h, m, u`, `d -> b, p, q`, Arabic positional forms, Hebrew structural relatives).
   - Verifies that Neon transfers proportions, bevels, and thickness-heatmap weight cleanly.
2. **Suite 2 (Regular): Real-World Outline Repair (Git History Replay)**
   - 10 to 15 real historical failed Regular drafts from the Git history paired with Eli's fixed outlines.
   - Tests whether Neon spots and fixes real curve, weight, and proportion defects rather than synthetic point jitter.
3. **Suite 3 (Regular): Composites, Anchors, and Multi-Script Shaping**
   - Manifest for `runebender check-proof` covering Regular Latin diacritics, Hebrew nikud, and Arabic joining, vowels, and ligatures.
   - Scored by zero mark collisions, clean HarfBuzz shaping, and anchor recipe agreement (`runebender compose`).
4. **Suite 4 (Regular): Spacing and Kerning Rhythm**
   - Held-out Regular word lists across Latin, Arabic, and Hebrew using `runebender spacing-scan` and Runebender's `spacing-pass` / `kerning-pass` workflows.
5. **Suite 5 (Phase 2, after Regular is done): Weight Transfer (`Regular -> Bold`, then extremes)**
   - Uses finished Regular + Eli's Bold controls to evaluate Bold transfer across Latin, Arabic, and Hebrew.

### D. Weekly Progress Metrics (Regular First)

1. **Eli first-pass acceptance rate**: percent of Neon proposals promoted without contour rework (tracked via `fgtools corrections`).
2. **Regular contour green burn-down**: 112 of 279 Latin/symbol contour glyphs are already green; Arabic (151) and Hebrew (47) contour glyphs are next, followed by Regular composites via `runebender compose`.
3. **Google Fonts QA burn-down**: clearing the remaining exclusions in [CONTEXT.md](CONTEXT.md) (`shape_languages`, `unreachable_subsetting`, `uniE000` grid).

---

## 5. Step-by-Step Working Checklist

Work through these phases in order on **Regular (14 pt)** first. Every phase has a manual review checkpoint for Eli before moving on.

### Phase 1: Clean Regular Baseline and Eli's Reference Set

- [x] **1.1 Separate dirty media work from glyph work**: committed the pending `documentation/media/` Rust migration in `2b95cbf6b`.
- [x] **1.2 Resolve mark-color conflicts (Option A)**: synced `public.markColor` to green (`0,1,0,1`) on the 125 Regular and 109 Bold glyphs where `com.runebender.markLabel` was already `green`, and refreshed `STATUS.md` (`125` green in Regular, `0` conflicts in Regular).
- [x] **1.3 Eli picks the Regular reference glyphs**: Eli locked Regular Latin first with 17 green core glyphs: `H O n o e R G a c f r s t D E B V` (all 17 green, Tier 0 17/17, Weight clean 17/17).
- [x] **1.4 Calibrate Regular weight-heatmap baselines**: measured Eli's 17 Regular Latin core glyphs (`output/evals/latin-regular-core17.png`): median `96.0` (range `90.1` to `103.4`), p10 `88.0`, p90 `115.2`, max hotspot `21.6%`. Also verified the other 45 green Regular Latin glyphs (`44/45` clean; caught 2 off-2 points and 2 kinks on green `y`).
- [ ] **1.5 Refresh Regular drawing references**: update `sources/drawing-references/DrawingReference-Regular.ufo` to hold only Eli's 17 Latin core reference glyphs (and add `[thickness.Regular] Latin = 96` to [CONTEXT.md](CONTEXT.md)).

### Phase 2: Unify the Neon + Runebender Harness (Regular)

- [x] **2.1 Align Runebender context, agent rules, and new-glyph skill**: confirmed `runebender agent call design_context` loads [CONTEXT.md](CONTEXT.md) automatically; updated [AGENTS.md](AGENTS.md) to use `propose_edits` and thickness-heatmap verification; added [.agents/skills/virtua-draft-glyph/SKILL.md](.agents/skills/virtua-draft-glyph/SKILL.md) documenting the Nano Banana + `runebender trace` + heatmap + second-agent critique loop.
- [ ] **2.2 Verify live `agy` + Runebender MCP loop on Regular**: connect `agy` (using Gemini Neon) to the open Runebender Regular session, verify `design_context`, `analyze_glyph`, `proof`, `propose_edits`, and `editor_review` work end-to-end on one Regular glyph.
- [x] **2.3 Build headless eval runner for `agy` + Runebender MCP**: implemented `run-latin` in [sources/eval_harness.py](sources/eval_harness.py) and ran a live 1-glyph smoke test (`Regular F` from `E`: Tier 0 PASS, IoU `0.929`, thickness median `99.7` vs `99.7` in 47s).

### Phase 3: Weight Heatmap and Verifier Layer (Regular)

- [x] **3.1 Build the thickness-heatmap evaluator**: implemented in [sources/eval_harness.py](sources/eval_harness.py) (`measure_thickness` + `render_contact_sheet`), consuming Runebender's exact unclamped numeric `stats` from `runebender --json thickness` (skipping PNG encoding when only stats are needed, with Gray-palette fallback for older binaries).
- [x] **3.2 Build the Tier 0 + Tier 1 verifier command**: implemented `verify` in [sources/eval_harness.py](sources/eval_harness.py) (all-8-master structural compatibility, 2-unit grid, kinks, contour overlaps, exact thickness stats, micro-line trace stub check `< 6u`, Kana em-box bounds, zero-delta Bold clone check, `lint-curves`, and p95 Hausdorff tail distance).
- [x] **3.3 Check verifier on Eli's chosen Regular reference glyphs**: verified 0 false positives on all 17 Regular Latin core glyphs (`output/evals/latin-regular-core17.png`), 44/45 on the other green Regular Latin glyphs (`output/evals/latin-regular-heldout-pool.png`, catching `y`), and 1/1 live `agy` smoke test (`output/evals/smoke-F/comparison.png`, Regular `F` from `E`: Tier 0 PASS, IoU `0.929`, thickness median `99.7` vs `99.7` in 47s).
- [x] **3.4 Run full Regular Latin issue triage**: added `triage` and `codec` commands to [sources/eval_harness.py](sources/eval_harness.py) (with small-glyph scaling, mixed contour+component detection, `on_8_pct` soft dyadic profile, `runebender spacing-scan`, and `runebender compose`). Scanned all 106 Regular Latin contours (`output/evals/triage-regular-latin/triage.md`): caught green regression `y`, mixed contour+component glyphs (`Tbar`, `tbar`, `mu`, `napostrophe`), thin superiors (`zerosuperior` to `ninesuperior`), curve flags (`ae`, `eth`, `oe`), `ordmasculine`/`ordfeminine` scale, `I` spacing, and 36 outdated composites.

### Phase 4: Curate Regular Eval Suites (Eli Reviewed)

- [x] **4.1 Draft Suite 1 (Regular Latin Relatives) and Suite 2 (Regular Latin Git Repair)**: saved 12 relative cases + 8 verified real Git-history repair cases + spacing controls in [sources/held-out-glyphs.toml](sources/held-out-glyphs.toml) (ready for Eli to prune as we go).
- [x] **4.2 Verify baseline deltas on Suite 2 (Regular Latin Git Repair)**: all 8 cases (`d`, `b`, `M`, `W`, `X`, `v`, `w`, `a`) confirmed to have real historical outline defects (IoU `0.555` to `0.883`, p95 Hausdorff `12.4` to `41.1`).
- [x] **4.3 Validate new-glyph bootstrap workflow on `GF_Latin_Plus`**: generated calibrated 3-glyph strips with Nano Banana (`image-generator`) from Eli's 17 Regular Latin core glyphs, traced with `runebender trace --mode strip` (`img2bez`), refitted onto the 8-unit dyadic grid, verified with thickness heatmaps and independent second-agent review, and added `pi`, `infinity`, `partialdiff`, and `integral` as purple drafts across all 8 masters (`make build` and `make proofs` clean).
- [x] **4.4 Validate Japanese Kana harness pass (174 basic Hiragana + Katakana)**: calibrated Regular Japanese (`88`u, small Kana `0.88x`) from IBM Plex Sans JP (OFL), added Japanese rules to [CONTEXT.md](CONTEXT.md) and [SKILL.md](.agents/skills/virtua-draft-glyph/SKILL.md), fixed script classification, vacuous single-master compatibility, em-box bounds, micro-stub detection, tighter weight thresholds (`hot >= 35%`, `thin >= 30%`), and `--script Japanese` triage in [sources/eval_harness.py](sources/eval_harness.py), and recorded a curated Kana review subset in [sources/held-out-glyphs.toml](sources/held-out-glyphs.toml). Key takeaway: algorithmic translation gets rectilinear Katakana close to Virtua's chamfered aesthetic, while curved Hiragana loops and componentized dakuten/handakuten need deliberate Virtua bevel construction and manual Regular approval before Bold transfer.
- [ ] **4.3 Draft Suite 3 (Regular Shaping and Composites)** as a `runebender check-proof` JSON manifest covering Regular Latin diacritics, Hebrew nikud, and Arabic joins/vowels/ligatures.
- [ ] **4.4 Draft Suite 4 (Regular Spacing and Kerning)** with held-out Regular word lists scored by `runebender spacing-scan` and word proofs.
- [ ] **4.5 Eli manual review and cleanup of Regular eval suites**: Eli reviews every case in Suites 1 to 4 and drops any weak or ambiguous case.

### Phase 5: Calibrate Critic and Run Baseline Neon Benchmark on Regular

- [ ] **5.1 Calibrate the Tier 2 multimodal critic**: run Neon as a visual critic on historical Regular accepted vs rejected purple drafts using the thickness + filled contact sheet; verify >85% recall on Eli's rejections.
- [ ] **5.2 Run baseline Regular evals with Neon + Runebender**: run Suites 1 to 4 through `agy` + Neon, record scores, failure modes, wall time, and cost.
- [ ] **5.3 Inspect failure traces and refine tools (not micro-rules)**: improve sensory tools or context clarity where Neon struggles, and re-run to confirm lift.

### Phase 6: Finish Regular, Then Expand to Bold and All Masters

- [ ] **6.1 Finish Regular contours in dependency batches (`make queue`)**: Neon drafts Regular proposals in Runebender (self-checked with Tier 0/1/2 + thickness heatmap) -> Eli reviews and approves green in Runebender.
- [ ] **6.2 Finish Regular composites, spacing, kerning, and shaping**: run `runebender compose`, `runebender spacing-scan`, and `runebender check-proof` until Regular is 100% green and weight-consistent across Latin, Arabic, and Hebrew.
- [ ] **6.3 Expand to Bold (Suite 5) and propagate remaining masters**: use completed Regular as the reference for Bold, run `make masters` for Thin, Black, and 144 pt, and run the thickness-heatmap sweep across all 8 masters.
- [ ] **6.4 Clear Google Fonts blockers**: resolve `uniE000` grid, `googlefonts/glyphsets/shape_languages`, and `googlefonts/metadata/unreachable_subsetting` in [CONTEXT.md](CONTEXT.md), then verify `make test` and `fgtools qa --package` per [documentation/google-fonts.md](documentation/google-fonts.md).
