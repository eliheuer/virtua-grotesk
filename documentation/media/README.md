# Virtua specimen sources

Open an image or movie directly in this folder. Its sibling Python or Rust file contains the design. For example, edit `videos/002.py` to change `videos/002_portrait.mp4`. All commands below run from the repository root.

## Browse the artwork

| Source | Finished editions |
| --- | --- |
| [videos/001.py](videos/001.py) | [landscape](videos/001_landscape.mp4) · [portrait](videos/001_portrait.mp4) · [vertical](videos/001_vertical.mp4) |
| [videos/002.py](videos/002.py) | [landscape](videos/002_landscape.mp4) · [portrait](videos/002_portrait.mp4) · [vertical](videos/002_vertical.mp4) |
| [videos/003.py](videos/003.py) | [landscape](videos/003_landscape.mp4) · [portrait](videos/003_portrait.mp4) · [vertical](videos/003_vertical.mp4) |
| [videos/004.py](videos/004.py) | [landscape](videos/004_landscape.mp4) · [portrait](videos/004_portrait.mp4) · [vertical](videos/004_vertical.mp4) |
| [videos/005.py](videos/005.py) | [landscape](videos/005_landscape.mp4) · [portrait](videos/005_portrait.mp4) · [vertical](videos/005_vertical.mp4) |
| [videos/006.py](videos/006.py) | [landscape](videos/006_landscape.mp4) · [portrait](videos/006_portrait.mp4) · [vertical](videos/006_vertical.mp4) |
| [videos/007.py](videos/007.py) | [landscape](videos/007_landscape.mp4) · [portrait](videos/007_portrait.mp4) · [vertical](videos/007_vertical.mp4) |
| [videos/type-reel.py](videos/type-reel.py) | [landscape](videos/type-reel_landscape.mp4) · [portrait](videos/type-reel_portrait.mp4) · [vertical](videos/type-reel_vertical.mp4) |
| [videos/weight-axis.py](videos/weight-axis.py) | [vertical](videos/weight-axis_vertical.mp4) · [portrait](videos/weight-axis_portrait.mp4) · [landscape](videos/weight-axis_landscape.mp4) |
| [images/construction.py](images/construction.py) | [square](images/construction_square.png) · [landscape](images/construction_landscape.png) |
| [images/link-card.py](images/link-card.py) | [card](images/link-card_card.png) |
| [images/nameplate.py](images/nameplate.py) | [square](images/nameplate_square.png) · [portrait](images/nameplate_portrait.png) · [vertical](images/nameplate_vertical.png) |
| [images/release.py](images/release.py) | [portrait](images/release_portrait.png) · [square](images/release_square.png) · [landscape](images/release_landscape.png) · [vertical](images/release_vertical.png) |
| [images/scripts.py](images/scripts.py) | [portrait](images/scripts_portrait.png) · [square](images/scripts_square.png) |
| [images/text.py](images/text.py) | [portrait](images/text_portrait.png) · [square](images/text_square.png) |
| [images/weights.py](images/weights.py) | [portrait](images/weights_portrait.png) · [square](images/weights_square.png) |
| [images/words.py](images/words.py) | [portrait](images/words_portrait.png) · [square](images/words_square.png) · [landscape](images/words_landscape.png) · [vertical](images/words_vertical.png) |
| [carousels/characters.py](carousels/characters.py) | [portrait](carousels/characters_portrait.pdf) |
| [carousels/glyph.py](carousels/glyph.py) | [portrait](carousels/glyph_portrait.pdf) · [square](carousels/glyph_square.pdf) |
| [Original X film](x/animations/weight-axis.rs) | [clean](x/animations/weight-axis.mp4) · [grid](x/animations/weight-axis-grid.mp4) · [CRT](x/animations/weight-axis-crt.mp4) |
| [Landscape montage](x/study_preview.py) | [Review cut](x/001-007-preview.mp4) |

## Render one edition

Use Python 3.11 or newer, Rust with Cargo, FFmpeg, and the Linux fontconfig development headers. On Debian or Ubuntu install ffmpeg, pkg-config, libfontconfig1-dev and python3-venv. With Cargo on PATH:

```sh
python3 -m venv .venv-specimens
. .venv-specimens/bin/activate
pip install fonttools==4.68.0 uharfbuzz==0.57.0 skia-pathops==0.9.2
cargo install --locked --git https://github.com/eliheuer/designbot --rev 74447714fdf6f58ae7fc6b7a68ac1f9bbfc65c0f designbot-cli
python documentation/media/render.py videos/002 portrait
```

The runner writes the selected edition beside the source. The stills, carousels and motion studies use the same command. Omit the canvas to render every configured size of one design. The first DesignBot run needs network access to compile its dependencies.

## Inputs

VirtuaGrotesk.ttf is the pinned OFL variable font used for the checked-in media. After changing the font, build it and replace this snapshot when you want to update the specimens. Use --font PATH to try a different build first. The construction drawing also reads the Regular UFO. Formats and captions are in formats.toml, colors and family text in brand.toml. The local layout helpers and Rust plotter derive from fgtools revision 347f86d and are distributed under the included Apache license. The Plex caption face includes its own OFL license.

## Additional films

Run `designbot documentation/media/x/animations/weight-axis.rs` for the clean, grid and CRT films, or append `-- variant=clean` for one edition. Run `python documentation/media/x/study_preview.py` to assemble the seven existing landscape clips.

The font project's optional proof index collects these finished files with `make index`. The standalone render command works independently of that index.
