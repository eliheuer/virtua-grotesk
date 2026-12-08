# Virtua Grotesk

Virtua Grotesk is a typeface designed by Eli Heuer for Latin, Arabic and
Hebrew. It is a grid-based neo-grotesk drawn on a dyadic self-labeling grid
system: nested grids built on powers of two. The grid records drawing intent
and limits the number of possible points. The variable font has a weight axis
from Thin (100) to Black (900) and an optical size axis from 14 to 144 pt.

The description of the design, with its idea, its precedents and its rules,
is in [CONTEXT.md](CONTEXT.md).

![Virtua Grotesk letters and numerals at four weights](documentation/article/weight-specimen.svg)

The font is in development and is intended for Google Fonts. Run `make status` to generate
the glyph grading report. The release scope, open decisions and links to
the Google Fonts guide are in
[documentation/google-fonts.md](documentation/google-fonts.md). The design
background is in the article
[Virtua Grotesk: Grid Systems for Dataset Engineering](https://elih.net/blog/virtua-grotesk).

## The idea

### A system, not a set of drawings

A typeface is many drawings that work as one system. To design the system
and not the single object is an old modernist aim. Karl Gerstner argued for
it in *Designing Programmes* (1964). In practice it had limits: strict rules
made type stiff, because a rule cannot make the optical corrections that the
eye needs.

Virtua Grotesk keeps the system and keeps the corrections. Its grid records
which point is a default of the system and which point is a correction by
the designer.

### The precedent: LL Replica

The nearest precedent is LL Replica by Norm (Dimitri Bruni and Manuel Krebs),
released by Lineto in 2008. Three of its decisions matter here.

- **A coarse grid.** FontLab gives 700 units to the cap height. Norm used
  70, a step of 10 units, and every point and handle had to be on a step.
  Norm did not accept that a finer grid gives more freedom: fewer options
  made each decision larger and the design more its own.
- **A visible grid.** The corners are cut one grid step wide, with the same
  bevel on inside and outside joints. The constraint made the look, and the
  look shows the constraint.
- **Cut diagonals.** The ends of diagonal strokes are cut, so A, K and R
  have no pointed apex and the letters can be set tight.

From a distance Replica looks like a familiar grotesque. The differences
show at large sizes. Virtua has the same two scales: at 16 pixels its
16-unit chamfer is a quarter of a pixel, and at display sizes it is the
character of the face.

### What Virtua changes

Virtua uses powers of two where Replica uses tens, and two grids where
Replica uses one.

- The em is 1024 units, which is 2 to the power 10.
- Structural points are on the 8-unit grid. This is the default.
- An optical correction by the designer is on the 2-unit grid. Every point
  is on this grid.
- Corners are cut with a 16-unit chamfer, and a tip ends on a flat, never
  on an acute point.

A second system labels measurements. Every measurement is a sum of powers
of two, and the number of terms describes it. A 64-unit stem is too light
and a 128-unit stem is too heavy, so the Regular stem is 96 = 64 + 32.
Where 96 is too light, the font uses 112 = 64 + 32 + 16. More terms often
mark an optical adjustment. They are not a fault.

Spacing follows the same rule. Sidebearings and kerning use the 8-unit grid
by default, which gives the text a small set of recurring intervals.

### Sources as data

Most fonts were not made as training data: their points are where the
designer put them, and each font has its own habits. In Virtua the two
systems turn the drawing conventions into data, without extra labels.

- **Consistency.** The same stroke logic, chamfer sizes and start points
  recur in the whole glyph set. A model or an agent learns one design.
- **Measurable output.** A script can check the grids and the stroke
  values. The checks do not decide quality, but they give a draft an
  objective first test.
- **Clean interpolation.** The Regular stem is 96 and the Bold stem is 192.
  The weight between them has a 144-unit stem, also on the grid.

For this reason AI agents draft glyphs from the approved drawings, and a
small language model, Virtua-12M, is trained on the sources. New organic
glyphs can also be bootstrapped from calibrated 3-glyph raster strips
traced with `runebender trace` (`img2bez`), refitted onto the dyadic grid,
and verified with Runebender's thickness heatmap (`sources/eval_harness.py`)
and an independent second-agent critique. See [EVALS.md](EVALS.md) for the
evaluation harness and checklist. A draft is not a finished glyph. Eli Heuer
draws, corrects and approves every glyph.

### Scripts and weights

Latin, Arabic and Hebrew use the same grid, the same chamfer and the same
stroke logic. The upright variable font has weight masters at Thin (100), Regular (400),
Bold (700) and Black (900). Each weight has masters at 14 and 144 pt.
The 144 pt masters start with the drawing and spacing of the 14 pt masters.
An italic is planned.

### Sources

The main source of this chapter is the article
[Virtua Grotesk: Grid Systems for Dataset Engineering](https://elih.net/blog/virtua-grotesk).
The facts about Replica are from that article, from
[Fonts In Use](https://www.fontsinuse.com/typefaces/7436/ll-replica) and
from the Eye article
[Buying into the Norm cosmos](https://eyemagazine.com/feature/article/buying-into-the-norm-cosmos).

## Build

Install Python 3.13 or later, then run from the repository root:

```sh
make setup
make build
```

The build writes `fonts/variable/VirtuaGrotesk[opsz,wght].ttf` and nine static
fonts in `fonts/ttf/`. Git ignores `fonts/`. The editable sources are the two
UFO masters and the designspace in `sources/`.

## Work on the font

| Command | Use |
| --- | --- |
| `make runebender` | Open the sources in Runebender. Install it with `cargo install --locked --git https://github.com/fontgarden/runebender runebender`. |
| `make formats` | List the editable Virtua specimen sources. |
| `make media FORMAT=002 CANVAS=portrait NO_BUILD=1` | Rebuild portrait 002 beside its source using the specimen font snapshot and refresh the index. See the [standalone instructions](documentation/media/README.md). |
| `make index` | Refresh the shared review page at `output/index.html` from finished files. Start `.venv/bin/python sources/proof_review.py` to browse it at [localhost:8770](http://127.0.0.1:8770/). Add `--port 8771` when another family is open on 8770. |
| `make standard-proofs` | Render Print, Full and both grid editions in `output/proof/standard/`. |
| `make family-proofs` | Render the Virtua Grotesk editions with Latin, Arabic and Hebrew reading pages in `output/proof/`. |
| `make proofs` | Render both proof suites. Use `NO_BUILD=1` to reuse existing compiled fonts. |
| `make specimen PAGE=words` | Render the words layout in the print specimen. |
| `make site` | Package the existing proofs, media and review pages in `output/site/`. |
| `make release-site` | Render both proof suites, specimen and Virtua media, and package the full review site. |
| `make study-preview` | Recut the seven existing landscape studies. |
| `make x-animation` | Render each script in `documentation/media/x/animations/`. Use one file per animation, such as `weight-axis.rs`. Render a single clip with `make x-animation ANIMATION=weight-axis VARIANT=clean NO_BUILD=1`. The other variants are `grid` and `crt`. Browse the results in [X animations](http://127.0.0.1:8770/#x-animations). |
| `make media` | Render the local images, carousels and videos beside their sources in `documentation/media/`. Needs DesignBot, and `ffmpeg` for video. |
| `make render GLYPHS="a n"` | Draw glyphs large for review, with the change since `main`. |
| `.venv/bin/python sources/eval_harness.py verify <glyphs> --sheet-out output/evals/sheet.png` | Run Tier 0 gates and Runebender thickness-heatmap verification on glyphs and render a review sheet. |
| `make test` | Build, then check the repository and check the fonts with Fontspector. |
| `make help` | All commands. |

The design rules, with the values that the tools check, are also in
`CONTEXT.md`. The rules for work on the sources are in
[AGENTS.md](AGENTS.md), the evaluation harness plan is in
[EVALS.md](EVALS.md), and the new-glyph agent skill is in
[.agents/skills/virtua-draft-glyph/SKILL.md](.agents/skills/virtua-draft-glyph/SKILL.md).

## Mark colors

Each glyph has a mark color in each master. The color tells people and agents
what they can do with the glyph. The full policies are in
[CONTEXT.md](CONTEXT.md).

| Color | Meaning |
| --- | --- |
| Green | Approved by Eli. A reference for other glyphs. Frozen. |
| Yellow | Close. Needs small edits. |
| Orange | Better, not good enough. Keep the useful construction. |
| Red | Broken. Can be replaced. |
| Purple | AI drawing that Eli has not reviewed. |
| Blue | Composite that needs diagnosis. |
| Pink | Composite that needs small edits. |

Use green glyphs as drawing references. Where no green glyph has the
construction, use a yellow donor as described in [CONTEXT.md](CONTEXT.md).
The release target is every glyph green in every master.

## Tools

The source tools are shared by all Font.Garden fonts and are in
[fgtools](https://github.com/fontgarden/fgtools), with the
command `fgtools`. `make setup` installs them. The fonts are built with
fontc and checked with Fontspector. The guide is at https://font.garden/docs.

AI tools help with code, documentation and draft glyphs. Eli draws, reviews
and approves the glyphs.

## License

The font is licensed under the [SIL Open Font License, Version 1.1](OFL.txt).
The copyright holders are in [AUTHORS.txt](AUTHORS.txt) and the contributors
in [CONTRIBUTORS.txt](CONTRIBUTORS.txt). Report problems in
[GitHub issues](https://github.com/eliheuer/virtua-grotesk/issues).
