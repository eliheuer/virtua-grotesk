// Setup: install Rust with Cargo and FFmpeg. See documentation/media/README.md.
// From the repo root: cargo run --release --locked --manifest-path documentation/media/Cargo.toml -- videos/weight-axis vertical
// One grid step per frame. The scale holds at both ends before reversing.
use crate::{
    stills::{fit, header, FAMILY},
    Sheet,
};

pub fn draw(s: &mut Sheet) {
    const SIZE: f64 = 256.;
    const FRAMES: usize = 256;
    let width = s.measure();
    let step = 8. * (width / (8. * 112.)).ceil();
    let up = (width / step).floor() as usize;
    let hold = (FRAMES - 2 * up) / 2;
    let row = 6.;
    let rail = s.y(row);
    let word = fit(s, "Latin", width, SIZE, s.high, &[]);
    for frame in 0..FRAMES {
        let position = if frame < up {
            frame as f64 * step
        } else if frame < up + hold {
            width
        } else if frame < 2 * up + hold {
            width - (frame - up - hold) as f64 * step
        } else {
            0.
        };
        let weight = s.low + (s.high - s.low) * position / width;
        s.page(1. / 30.);
        header(
            s,
            0.,
            &[
                FAMILY,
                &format!("Wght {:.0}", weight.round_ties_even()),
                "256 px",
            ],
        );
        let (_, left, _) = s.metrics(&word, SIZE, weight);
        s.native_text(
            &word,
            s.x(0.) - left,
            s.y(1.) + s.cap * SIZE,
            SIZE,
            weight,
            "ink",
        );
        s.line(s.x(0.), rail, s.x(s.cols), rail, "secondary", 2.);
        for value in (100..=900).step_by(100) {
            let col = s.cols * (value as f64 - s.low) / (s.high - s.low);
            s.line(s.x(col), rail, s.x(col), rail + 16., "secondary", 2.);
            s.label(
                &value.to_string(),
                col,
                row,
                "secondary",
                value as f64 == s.high,
                24.,
            );
        }
        s.rect(s.x(0.) + position - 8., rail - 8., 16., 16., "accent");
    }
}
