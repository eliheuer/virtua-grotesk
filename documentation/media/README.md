# Virtua Specimen Sources

Each design has a Rust source beside its finished editions. Edit [videos/002.rs](videos/002.rs) to change the words, type size or timing of 002. Its portrait output is [videos/002_portrait.mp4](videos/002_portrait.mp4).

## Render the Image

Install the DesignBot CLI using the command under Additional Films below.
From `documentation/media/images`, run `designbot image-001.rs` to write
[image-001.png](images/image-001.png) beside its [source](images/image-001.rs).

Commit the Rust sources. The generated PNGs in this directory are Git-ignored.
To add a grid preview to the index, render it beside the clean PNG.

```sh
designbot image-001.rs --output image-001-grid.png -- grid
```

Run `make index` from the repository root to collect both renders.

## Render One Video Edition

Install Rust with Cargo and FFmpeg. On Debian or Ubuntu, also install the build prerequisites `build-essential pkg-config libfontconfig1-dev`. From the repository root, run:

```sh
cargo run --release --locked --manifest-path documentation/media/Cargo.toml -- videos/002 portrait
```

Cargo fetches the pinned DesignBot library and compiles the renderer on the first run. The command writes just the portrait movie. Omit `portrait` to render every 002 edition, or omit both arguments to render all videos and carousels. You can also use `make media FORMAT=002 CANVAS=portrait` from the repository root.

The optional Font.Garden review page collects the finished files with `make index`. Refreshing the index reads existing artwork.

## Browse the Artwork

| Source | Finished editions |
| --- | --- |
| [videos/001.rs](videos/001.rs) | [landscape](videos/001_landscape.mp4) · [portrait](videos/001_portrait.mp4) · [vertical](videos/001_vertical.mp4) |
| [videos/002.rs](videos/002.rs) | [landscape](videos/002_landscape.mp4) · [portrait](videos/002_portrait.mp4) · [vertical](videos/002_vertical.mp4) |
| [videos/003.rs](videos/003.rs) | [landscape](videos/003_landscape.mp4) · [portrait](videos/003_portrait.mp4) · [vertical](videos/003_vertical.mp4) |
| [videos/004.rs](videos/004.rs) | [landscape](videos/004_landscape.mp4) · [portrait](videos/004_portrait.mp4) · [vertical](videos/004_vertical.mp4) |
| [videos/005.rs](videos/005.rs) | [landscape](videos/005_landscape.mp4) · [portrait](videos/005_portrait.mp4) · [vertical](videos/005_vertical.mp4) |
| [videos/006.rs](videos/006.rs) | [landscape](videos/006_landscape.mp4) · [portrait](videos/006_portrait.mp4) · [vertical](videos/006_vertical.mp4) |
| [videos/007.rs](videos/007.rs) | [landscape](videos/007_landscape.mp4) · [portrait](videos/007_portrait.mp4) · [vertical](videos/007_vertical.mp4) |
| [videos/type-reel.rs](videos/type-reel.rs) | [landscape](videos/type-reel_landscape.mp4) · [portrait](videos/type-reel_portrait.mp4) · [vertical](videos/type-reel_vertical.mp4) |
| [videos/weight-axis.rs](videos/weight-axis.rs) | [vertical](videos/weight-axis_vertical.mp4) · [portrait](videos/weight-axis_portrait.mp4) · [landscape](videos/weight-axis_landscape.mp4) |
| [carousels/characters.rs](carousels/characters.rs) | [portrait](carousels/characters_portrait.pdf) |
| [carousels/glyph.rs](carousels/glyph.rs) | [portrait](carousels/glyph_portrait.pdf) · [square](carousels/glyph_square.pdf) |
| [Original X film](x/animations/weight-axis.rs) | [clean](x/animations/weight-axis.mp4) · [grid](x/animations/weight-axis-grid.mp4) · [CRT](x/animations/weight-axis-crt.mp4) |
| [Landscape montage](x/study_preview.py) | [Review cut](x/001-007-preview.mp4) |

## Inputs

[VirtuaGrotesk.ttf](VirtuaGrotesk.ttf) is the OFL variable font snapshot used by the videos and carousels. Image 001 reads the local variable font built by `make build` in `fonts/variable/`. Build the font and replace this snapshot when updating the collection. Pass `--font PATH` after Cargo’s `--` to try a different build. The glyph detail specimen also reads the Regular UFO.

[editions.toml](editions.toml) lists each design's editions and captions. [canvases.toml](canvases.toml) sets dimensions and safe areas. [brand.toml](brand.toml) provides colors and family copy. [words.toml](words.toml) provides the specimen word lists.

The layouts derive from fgtools revision `347f86d` under the [Apache license](LICENSE).

## Additional Films

The original X animation uses the standalone DesignBot CLI. Install its pinned version with `cargo install --locked --git https://github.com/eliheuer/designbot --rev 74447714fdf6f58ae7fc6b7a68ac1f9bbfc65c0f designbot-cli`. Run `designbot documentation/media/x/animations/weight-axis.rs` for the clean, grid and CRT editions, or append `-- variant=clean` for one edition.

The review montage assembles the seven finished landscape clips. Run `python3 documentation/media/x/study_preview.py` with FFmpeg's drawtext filter available.
