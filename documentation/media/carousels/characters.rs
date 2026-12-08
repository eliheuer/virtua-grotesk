// Setup: install Rust with Cargo and FFmpeg. See documentation/media/README.md.
// From the repo root: cargo run --release --locked --manifest-path documentation/media/Cargo.toml -- carousels/characters portrait
use crate::{stills::*, Sheet};

const GROUPS: [(&str, &str, bool); 5] = [
    ("Capital letters", "ABCDEFGHIJKLMNOPQRSTUVWXYZ", false),
    ("Small letters", "abcdefghijklmnopqrstuvwxyz", false),
    (
        "Figures and punctuation",
        "0123456789.,:;!?&@#$%()[]{}/*+-=<>",
        false,
    ),
    ("Arabic", "ابتثجحخدذرزسشصضطظعغفقكلمنهوي", true),
    ("Hebrew", "אבגדהוזחטיכלמנסעפצקרשתךםןףץ", true),
];

pub fn draw(s: &mut Sheet) {
    let across = (s.cols / 2.0) as usize;
    let down = ((s.rows - 2.0) / 2.0) as usize;
    for (title, characters, rtl) in GROUPS {
        let glyphs: Vec<_> = characters
            .chars()
            .map(|c| c.to_string())
            .filter(|v| s.covers(v))
            .collect();
        for page in glyphs.chunks(across * down) {
            s.page(0.0);
            header(
                s,
                0.0,
                &[
                    FAMILY,
                    title,
                    "64 px",
                    &format!("{} characters", glyphs.len()),
                ],
            );
            for (i, ch) in page.iter().enumerate() {
                let column = if rtl {
                    across - 1 - i % across
                } else {
                    i % across
                };
                let row = (1 + i / across * 2) as f64;
                if i % across == 0 {
                    rule(s, row);
                }
                let advance = s.metrics(ch, 64.0, s.low).0;
                let col = (column * 2) as f64 + (2.0 * MODULE - advance) / (2.0 * MODULE);
                text(s, ch, col, row + 0.5, 64.0, s.low, Align::default());
            }
            rule(s, (1 + page.len().div_ceil(across) * 2) as f64);
            footer(s);
        }
    }
}
