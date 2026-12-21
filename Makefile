# The core commands for this project. Run `make` or `make help` for the list.
#
# Most targets run one command for fgtools (https://github.com/fontgarden/fgtools),
# the shared tools of Font.Garden projects. `.venv/bin/fgtools --help` lists
# every command, and `.venv/bin/fgtools <command> --help` lists its options.
# Make handles build dependencies and project entry points. Shared font
# operations live in fgtools.
#
# Each target has a comment above it: the first line is the command, and the
# lines after it say what it does. A line `##@ Title` starts a section of
# `make help`, and the text after `##` on the line of a target is its
# description there.

PYTHON = .venv/bin/python
FGTOOLS = .venv/bin/fgtools
LILUFO ?= lilufo
# The revision that diff, check-changes and render compare with:
# make diff BASE=<revision>
BASE = main
# Targets with the BUILD prerequisite build the fonts first. Use NO_BUILD=1
# to reuse fonts/ for those targets, for example make test NO_BUILD=1.
BUILD = $(if $(NO_BUILD),,build)
X_ANIMATIONS = $(wildcard documentation/media/x/animations/*.rs)
X_SCRIPTS = $(if $(ANIMATION),$(filter documentation/media/x/animations/$(ANIMATION).rs,$(X_ANIMATIONS)),$(X_ANIMATIONS))

##@ Help

# make help
# Prints each target that has a `## description`, under the `##@` section
# titles, then the note on NO_BUILD. It is the first target, so `make` alone
# runs it.
help: ## Print this list
	@awk -F ':.*## ' '/^##@ / {printf "\n%s\n", substr($$0, 5)} /^[a-z-]+:.*## / {printf "  make %-18s %s\n", $$1, $$2}' Makefile
	@echo
	@echo 'Use NO_BUILD=1 to reuse fonts/ for tests, proofs and media.'

##@ Setup

# make setup
# Installs every tool of the project, Python and Rust, at its pinned version
# into .venv/. Nothing is installed outside the project, so each project can
# use other versions.
#   Python: fgtools and gftools, from requirements.txt
#   Rust:   fontc and Fontspector, downloaded release binaries in .venv/bin/
#           DesignBot, which Cargo compiles from the commit that fgtools pins
#           into .venv/bin/. The first compile takes about two minutes and
#           needs the `cargo` command (https://rustup.rs).
# Setup names ffmpeg and Runebender if they are missing; they are installed
# once for the computer. Run it again after a change of requirements.txt.
setup: ## Install the pinned Python and Rust tools of the project into .venv/
	python3 -m venv .venv
	$(PYTHON) -m pip install -r requirements.txt
	# fgtools commits can share a package version. Verify the installed Git pin.
	@pin="$$(sed -n '/^fgtools @ /p' requirements.txt)"; \
	if ! $(PYTHON) -m pip freeze | grep -Fxq "$$pin"; then \
		$(PYTHON) -m pip install --no-deps --force-reinstall "$$pin" && \
		$(PYTHON) -m pip freeze | grep -Fx "$$pin"; \
	fi
	$(FGTOOLS) install-tools

# make venv
# Another name for `make setup`. The Google Fonts packager runs `make venv`
# when it builds the fonts with the environment of this project (--their-venv).
venv: setup

##@ Build and test

# make export-ufo
# Materializes temporary UFO + DesignSpace files from sources/VirtuaGrotesk.lilufo/
# into sources/.lilufo-build/ for fgtools/gftools compatibility.
export-ufo: ## Export temporary UFO + DesignSpace from sources/VirtuaGrotesk.lilufo/
	rm -rf sources/.lilufo-build
	$(LILUFO) export-designspace sources/VirtuaGrotesk.lilufo -o sources/.lilufo-build

# make build
# Builds the fonts with the recipe and metadata preferences in sources/config.yaml.
build: export-ufo ## Build the variable font and the static fonts into fonts/ with fontc
	$(FGTOOLS) build

# make test
# Builds, then runs every check. CI runs it on each push. Run it before a commit.
#   1. The repository: each file is in the folder where Font.Garden projects
#      keep it, and each file and `make` target that a document names exists.
#   2. The fonts, with Fontspector: the Google Fonts checks, the Font.Garden
#      checks and the checks of this font in sources/fontspector_checks.py.
# The Fontspector run uses the exclusions and reasons in [qa.exclude] of
# CONTEXT.md. Some Google Fonts checks need the internet.
# The reports are in output/qa/.
test: $(BUILD) ## Build, then run every check, except the known faults in CONTEXT.md
	$(PYTHON) sources/check_repository.py
	$(FGTOOLS) qa

# make test-google-fonts
# The Google Fonts checks of `make test` only.
test-google-fonts: $(BUILD) ## Build, then run only the Google Fonts checks
	$(FGTOOLS) qa --checks google-fonts

# make test-fontgarden
# The Font.Garden checks and the checks of this font, of `make test` only.
test-fontgarden: $(BUILD) ## Build, then run only the Font.Garden checks and the checks of this font
	$(FGTOOLS) qa --checks fontgarden

##@ Design work

# make status
# Counts the mark colors of the glyphs, which are their states, and writes
# the counts to STATUS.md.
status: ## Count the glyphs of each mark color into STATUS.md
	$(FGTOOLS) status

# make queue
# Lists the glyphs that are not green, with the glyphs that most composites
# wait on first.
queue: ## List the glyphs that are not green, the ones that most composites use first
	$(FGTOOLS) queue

# make qa-set GLYPHS="a-z"
# Runs deep CLI QA on a glyph set: G0/G1/G2 continuity, curvature comb,
# dyadic grid conformance, and Runebender thickness heatmap beside a reference font.
REF_FONT = reference-fonts/inter/Inter[opsz,wght].ttf
MASTER = Regular
qa-set: ## Deep CLI QA (G2, curvature comb, grid, heatmap): make qa-set GLYPHS="a-z"
	@test -n "$(GLYPHS)" || { echo 'Name the glyphs: make qa-set GLYPHS="a-z"' >&2; exit 2; }
	$(PYTHON) sources/eval_harness.py qa-set $(GLYPHS) --master "$(MASTER)" $(if $(wildcard $(REF_FONT)),--ref-font "$(REF_FONT)",) --out-dir output/evals/qa-set

# make triage
# Scans one master and script for Tier 0 bugs, weight outliers, curve flags,
# spacing anomalies and outdated composites.
SCRIPT = Latin
triage: ## Scan a master and script for outline, weight, spacing and composite issues
	$(PYTHON) sources/eval_harness.py triage --master "$(MASTER)" --script "$(SCRIPT)" --out-dir output/evals/triage

# make check-design GLYPHS="n a"
# Checks glyphs against the rules and the values in CONTEXT.md. Without
# GLYPHS, it checks every glyph that is not green.
check-design: ## Check glyphs against the rules of CONTEXT.md: make check-design GLYPHS="n a"
	$(FGTOOLS) check-design $(if $(GLYPHS),$(GLYPHS),--not-green)

# make check-changes
# Compares the sources with BASE. Run it after an agent edits glyphs. It fails
# when a green glyph changed, or when the contours of a glyph changed and the
# glyph is not purple. GLYPHS="n a" limits it to some glyphs.
check-changes: ## Check the source changes since main, or BASE=...: green glyphs unchanged, changed glyphs purple
	$(FGTOOLS) check-changes --base "$(BASE)" $(if $(GLYPHS),--glyphs "$(GLYPHS)",)

# make render GLYPHS="a n"
# Draws glyphs large in one picture for review: the change since BASE, the
# filled glyph, its points, the reference fonts and the glyph in a block of text.
render: ## Draw glyphs large for review into output/render/: make render GLYPHS="a n"
	@test -n "$(GLYPHS)" || { echo 'Name the glyphs: make render GLYPHS="a n"' >&2; exit 2; }
	$(FGTOOLS) render "$(GLYPHS)" --base "$(BASE)"
	$(MAKE) index

# make diff
# Builds BASE and the working tree, and compares the fonts with diffenator3.
# The reports are in output/diff/.
diff: ## Build main, or BASE=..., and the working tree, and compare them with diffenator3 into output/diff/
	$(FGTOOLS) diff --base "$(BASE)"
	$(MAKE) index

# make masters
# Run after edits to Regular or Bold at 14 pt. This runs the shared fgtools
# commands in dependency order: weight extremes, then optical size.
# Each drafting command handles preservation of hand corrections.
masters: ## Calculate Thin, Black and the 144 pt masters from Regular and Bold
	$(FGTOOLS) draft-weights --write
	$(FGTOOLS) draft-optical-size --write

# make reference-fonts
# Downloads the reference fonts that CONTEXT.md lists into reference-fonts/,
# which Git ignores. Runebender can show them beside this font.
reference-fonts: ## Download the reference fonts that CONTEXT.md lists into reference-fonts/
	$(FGTOOLS) fetch-reference-fonts --project

# make runebender
# Opens the LILUFO source in the desktop editor via the runebender CLI.
runebender: ## Open the LILUFO source in Runebender
	runebender sources/VirtuaGrotesk.lilufo &

##@ Proofs and media

# DesignBot renders the proof PDFs and the marketing media.
# Video rendering also uses ffmpeg. Git ignores the generated output/ folder.

# The shared review page lists only outputs that have already been rendered.
index: ## Refresh output/index.html from existing proofs, drawings and media
	$(PYTHON) sources/specimen_previews.py
	$(PYTHON) sources/proof_review.py --review-materials
	$(PYTHON) sources/specimen_previews.py index

site: index ## Package existing review outputs in output/site/
	$(PYTHON) sources/specimen_previews.py site

release-site: proofs specimen media x-animation ## Render a complete release and package the shared index
	$(MAKE) study-preview
	$(MAKE) site

study-preview: ## Assemble the seven completed landscape studies
	$(PYTHON) documentation/media/x/study_preview.py
	$(PYTHON) sources/specimen_previews.py
	$(PYTHON) sources/specimen_previews.py index --record-animation media/001-007-preview.mp4

formats: ## List layouts and canvases
	@ls documentation/media/images/*.rs documentation/media/carousels/*.rs documentation/media/videos/*.rs

proofs: $(BUILD) ## Render both the standard and family proof editions
standard-proofs: $(BUILD) ## Render only the standard Font.Garden proof editions
family-proofs: $(BUILD) ## Render only the multilingual Virtua Grotesk proof editions
proofs standard-proofs family-proofs:
	$(if $(filter proofs standard-proofs,$@),$(FGTOOLS) proofs $(PAGE))
	$(if $(filter proofs family-proofs,$@),$(PYTHON) sources/proof_review.py --build-proof $(PAGE))
	$(MAKE) index

specimen: $(BUILD) ## Render the print specimen, optionally selecting layouts with PAGE=...
	$(FGTOOLS) media --specimen $(PAGE)
	$(MAKE) index

x-animation: ## Render X clips, optionally selecting ANIMATION=weight-axis VARIANT=clean, grid or crt
	@set -e; scripts='$(X_SCRIPTS)'; \
	test -n "$$scripts" || { echo 'Unknown X animation: $(ANIMATION)' >&2; exit 2; }; \
	mkdir -p output/x; \
	for script in $$scripts; do \
		name=$$(basename "$$script" .rs); \
		.venv/bin/designbot "$$script" --output "output/x/$$name$(if $(filter-out clean,$(VARIANT)),-$(VARIANT)).mp4" $(if $(VARIANT),-- "variant=$(VARIANT)"); \
	done
	$(PYTHON) sources/specimen_previews.py
	$(PYTHON) sources/specimen_previews.py index $(if $(filter %/weight-axis.rs,$(X_SCRIPTS)),$(foreach variant,$(if $(VARIANT),$(VARIANT),clean grid crt),--record-animation x/weight-axis$(if $(filter-out clean,$(variant)),-$(variant)).mp4))

media: ## Render local specimen sources, optionally selecting FORMAT and CANVAS
	cargo run --release --locked --manifest-path documentation/media/Cargo.toml -- $(FORMAT) $(if $(CANVAS),--canvas $(CANVAS),)
	$(MAKE) index

##@ Housekeeping

# make clean
# Removes built fonts and generated output. Run the corresponding target
# to regenerate each artifact.
clean: ## Remove built fonts and generated review files.
	rm -rf fonts output

.PHONY: help
.PHONY: setup venv
.PHONY: build test test-google-fonts test-fontgarden
.PHONY: status queue qa-set triage check-design check-changes render diff masters reference-fonts runebender
.PHONY: release-site study-preview formats index site proofs standard-proofs family-proofs specimen x-animation media
.PHONY: clean
