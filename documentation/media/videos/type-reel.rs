// Setup: install Rust with Cargo and FFmpeg. See documentation/media/README.md.
// From the repo root: cargo run --release --locked --manifest-path documentation/media/Cargo.toml -- videos/type-reel landscape
// Four scenes share a frame counter: contours, a matrix, samples and the signature.
use crate::{
    stills::{brand, copy, header, FAMILY},
    Sheet,
};

fn size_for(s: &Sheet, word: &str, w: f64, h: f64, weight: f64) -> Option<f64> {
    [1024., 512., 256., 128., 64., 32.]
        .into_iter()
        .find(|&size| {
            let (_, lo, hi) = s.metrics(word, size, weight);
            hi - lo <= w && size <= h
        })
}

fn outline(
    s: &mut Sheet,
    word: &str,
    size: f64,
    x: f64,
    y: f64,
    color: &str,
    stroke: f64,
    weight: f64,
) {
    let (_, lo, hi) = s.metrics(word, size, weight);
    let path = s.text_path(
        word,
        x - (lo + hi) / 2.,
        y + s.cap * size / 2.,
        size,
        weight,
    );
    s.path(path, color, stroke);
}

pub fn draw(s: &mut Sheet) {
    let weight = (s.low + s.high) / 2.;
    let mut letters = Vec::new();
    let display = brand("glyphs")
        .as_array()
        .unwrap()
        .iter()
        .map(|glyph| glyph.as_str().unwrap().to_owned());
    for glyph in display.chain(FAMILY.chars().map(|ch| ch.to_string())) {
        if !glyph.trim().is_empty() && !letters.contains(&glyph) && s.covers(&glyph) {
            letters.push(glyph);
        }
    }
    assert!(!letters.is_empty(), "no display glyphs available");
    let w = s.measure();
    let h = (s.rows - 2.) * 64.;
    let cx = s.x(s.cols / 2.);
    let cy = s.y(s.rows / 2.);
    let mut samples: Vec<String> = ["Latin", "Arabic", "Hebrew"]
        .into_iter()
        .filter_map(|script| {
            s.words(script).into_iter().find(|word| {
                word.chars().count() > 1
                    && s.covers(word)
                    && size_for(s, word, w, h, weight).is_some()
            })
        })
        .collect();
    if samples.is_empty() {
        samples.clone_from(&letters);
    }
    for frame in 0..256usize {
        s.page(1. / 30.);
        header(s, 0., &[FAMILY, copy("url")]);
        match frame {
            0..64 => {
                let glyph = &letters[(frame / 16) % letters.len()];
                if let Some(size) = size_for(s, glyph, w * 0.85, h, weight) {
                    outline(s, glyph, size, cx, cy, "accent", 2., weight);
                    if frame % 16 >= 5 {
                        outline(s, glyph, size, cx, cy, "ink", 0., weight);
                    }
                }
            }
            64..128 => {
                let cols = if s.cols >= 20. { 6 } else { 3 };
                let active = (frame - 64) / 4 % (3 * cols);
                for i in 0..3 * cols {
                    let glyph = &letters[i % letters.len()];
                    if let Some(size) = size_for(s, glyph, w / cols as f64 * 0.85, h / 3., weight) {
                        let x = s.x(((i % cols) as f64 + 0.5) * s.cols / cols as f64);
                        let y = s.y(1. + ((i / cols) as f64 + 0.5) * (s.rows - 2.) / 3.);
                        let (color, stroke) = if i == active {
                            ("accent", 0.)
                        } else {
                            ("ink", 2.)
                        };
                        outline(s, glyph, size, x, y, color, stroke, weight);
                    }
                }
            }
            128..208 => {
                let beat = ((frame - 128) / 24).min(2);
                let word = &samples[beat % samples.len()];
                if let Some(size) = size_for(s, word, w * 0.94, h, weight)
                    .or_else(|| size_for(s, word, w, h, weight))
                {
                    let slide = 8usize.saturating_sub(frame - 128 - beat * 24);
                    outline(s, word, size, cx, cy + slide as f64 * 3., "ink", 0., weight);
                }
            }
            _ => {
                let mut lines: Vec<_> = FAMILY.split_whitespace().collect();
                if !lines.iter().all(|word| s.covers(word)) {
                    lines = vec![samples[0].as_str()];
                }
                let sizes = lines
                    .iter()
                    .map(|word| size_for(s, word, w, h / lines.len() as f64, weight))
                    .collect::<Option<Vec<_>>>();
                if let Some(size) = sizes.and_then(|values| values.into_iter().reduce(f64::min)) {
                    for (i, word) in lines.iter().enumerate() {
                        outline(
                            s,
                            word,
                            size,
                            cx,
                            cy + (i as f64 - (lines.len() - 1) as f64 / 2.) * size,
                            "ink",
                            0.,
                            weight,
                        );
                    }
                }
            }
        }
        s.rect(
            s.x(0.),
            s.y(s.rows),
            w * (frame + 1) as f64 / 256.,
            2.,
            "accent",
        );
    }
}
