// Setup: install Rust with Cargo and FFmpeg. See documentation/media/README.md.
// From the repo root: cargo run --release --locked --manifest-path documentation/media/Cargo.toml -- videos/001 landscape
// G moves between the weight extremes on one baseline.
use crate::Sheet;
use std::f64::consts::PI;

pub fn draw(s: &mut Sheet) {
    let left = s.x(0.0);
    let right = s.x(s.cols);
    let middle = (left + right) / 2.0;
    let rail = s.y(s.rows - 1.0);
    let size = ((s.measure() * 1.12).min((rail - s.y(1.0)) * 0.98) / 8.0).round_ties_even() * 8.0;
    let baseline = s.y(s.rows * 0.47) + size * s.cap / 2.0;

    for frame in 0..180 {
        let t = (((frame % 90) as f64 - 18.0) / 58.0).clamp(0.0, 1.0);
        let mut phase = (1.0 - (PI * t).cos()) / 2.0;
        if frame >= 90 {
            phase = 1.0 - phase;
        }
        let weight = (s.low + phase * (s.high - s.low)).round_ties_even();
        s.page(1.0 / 30.0);
        s.label("Virtua Grotesk", 0.0, 0.0, "ink", false, 16.0);
        s.label("001", s.cols, 0.0, "secondary", true, 16.0);
        let (_, lo, hi) = s.metrics("G", size, weight);
        s.path(
            s.text_path("G", middle - (lo + hi) / 2.0, baseline, size, weight),
            "ink",
            0.0,
        );
        s.line(left, rail, right, rail, "secondary", 2.0);
        for i in 0..9 {
            let x = left + (right - left) * i as f64 / 8.0;
            s.line(
                x,
                rail,
                x,
                rail + if i % 4 == 0 { 14.0 } else { 7.0 },
                "secondary",
                2.0,
            );
        }
        s.rect(
            left + phase * (right - left) - 3.0,
            rail - 15.0,
            6.0,
            30.0,
            "accent",
        );
        s.label("wght", 0.0, s.rows - 1.0, "secondary", false, 24.0);
        s.label(
            &format!("{weight:.0}"),
            s.cols,
            s.rows - 1.0,
            "ink",
            true,
            24.0,
        );
    }
}
