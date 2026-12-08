// Setup: install Rust with Cargo and FFmpeg. See documentation/media/README.md.
// From the repo root: cargo run --release --locked --manifest-path documentation/media/Cargo.toml -- videos/005 portrait
// Stacked impressions rock around a stationary title.
use crate::Sheet;
use designbot::kurbo::Affine;
use std::f64::consts::TAU;

const FRAMES: usize = 128;
const SHEETS: usize = 12;
const THROW: f64 = 96.;

pub fn draw(s: &mut Sheet) {
    let wide = s.width > s.height;
    let tall = s.height > 1.5 * s.width;
    let weight = 500f64.clamp(s.low, s.high);
    let max_width = s.measure() * if wide { 0.60 } else { 0.98 };
    let max_height = (s.rows - if wide || tall { 1. } else { 3. }) * 64.;
    let path = ["&", "a", "g", "G"]
        .into_iter()
        .filter(|c| s.covers(c))
        .find_map(|c| {
            [1024., 512., 256., 128., 64., 32.]
                .into_iter()
                .find_map(|size| {
                    let shape = s.text_path(c, 0., 0., size, weight);
                    let b = shape.control_box();
                    (b.width() > 0.
                        && b.height() > 0.
                        && b.width() <= max_width
                        && b.height() <= max_height)
                        .then_some(shape)
                })
        })
        .expect("display glyph must fit");
    let cx = s.x((s.cols * if wide { 0.69 } else { 0.5 }).round_ties_even());
    let cy = s.y((s.rows * if wide { 0.5 } else { 0.4 }).round_ties_even());
    let center = path.control_box().center();
    let path = Affine::translate((cx - center.x, cy - center.y)) * path;
    let lines: &[&str] = if tall {
        &["Virtua Grotesk"]
    } else {
        &["Virtua", "Grotesk"]
    };
    let title_width = s.measure() * if wide { 0.37 } else { 1. };
    let title_size = [128., 64., 32.].into_iter().find(|&size| {
        lines.iter().all(|line| {
            let (_, l, r) = s.metrics(line, size, weight);
            r - l <= title_width
        })
    });
    let mut titles = Vec::new();
    if let Some(size) = title_size {
        for (i, line) in lines.iter().enumerate() {
            let row = s.rows - (lines.len() - i) as f64 * size / 64.;
            let left = s.metrics(line, size, weight).1;
            titles.push((*line, s.x(0.) - left, s.y(row) + s.cap * size, size));
        }
    }
    for frame in 0..FRAMES {
        let angle = TAU * frame as f64 / FRAMES as f64;
        s.page(1. / 30.);
        s.rect(0., 0., s.width, s.height, "ink");
        for layer in (0..=SHEETS).rev() {
            let z = layer as f64 / SHEETS as f64 - 0.5;
            let plate =
                Affine::translate((z * THROW * angle.cos(), z * THROW * 0.65 * angle.sin()))
                    * path.clone();
            s.path(
                plate.clone(),
                if layer == 0 { "accent" } else { "ground" },
                0.,
            );
            s.path(plate, if layer == 0 { "ground" } else { "ink" }, 2.);
        }
        for &(line, x, y, size) in &titles {
            s.native_text(line, x, y, size, weight, "ground");
        }
        s.label("005", 0., 0., "ground", false, 0.);
    }
}
