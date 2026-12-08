// Setup: install Rust with Cargo and FFmpeg. See documentation/media/README.md.
// From the repo root: cargo run --release --locked --manifest-path documentation/media/Cargo.toml -- carousels/glyph portrait
use crate::{stills::*, Sheet};

pub fn draw(s: &mut Sheet) {
    let ufo = ufo();
    let facts = facts(s);
    for value in brand("glyphs").as_array().unwrap() {
        let value = value.as_str().unwrap();
        let ch = value.chars().next().unwrap();
        let glyph = ufo
            .default_layer()
            .iter()
            .find(|g| g.codepoints.contains(ch))
            .expect("source glyph");
        let advance = s.metrics(value, 1.0, s.low).0;
        let em = [1024.0, 512.0, 256.0]
            .into_iter()
            .find(|&em| {
                (s.cap - facts.descender) * em <= (s.rows - 2.0) * MODULE
                    && advance * em <= (s.cols - 1.0) * MODULE
            })
            .unwrap_or(256.0);
        let unit = em / facts.upm;
        let named = advance * em <= (s.cols - 3.0) * MODULE;
        let left = if named { 2.0 } else { 0.0 };
        let room = s.cols - 1.0 - left;
        let col = left + ((room - advance * em / MODULE) / 2.0).trunc();
        let x = s.x(col);
        let top = s.y(1.0);
        let baseline = top + s.cap * em;
        let bottom = baseline - facts.descender * em;
        s.page(0.0);
        header(
            s,
            0.0,
            &[
                FAMILY,
                &format!("{}  U+{:04X}", glyph.name(), ch as u32),
                &format!(
                    "1 px = {} unit{}",
                    1.0 / unit,
                    if unit == 1.0 { "" } else { "s" }
                ),
            ],
        );
        let step = MODULE * em / 1024.0;
        let mut gx = s.x(0.0);
        while gx <= s.x(s.cols) + 0.5 {
            s.line(gx, top, gx, bottom, "grid", 1.0);
            gx += step;
        }
        let mut gy = top;
        while gy <= bottom + 0.5 {
            s.line(s.x(0.0), gy, s.x(s.cols), gy, "grid", 1.0);
            gy += step;
        }
        for (label, ratio) in [
            ("Cap height", s.cap),
            ("x-height", facts.x_height),
            ("Baseline", 0.0),
            ("Descender", facts.descender),
        ] {
            let y = baseline - ratio * em;
            s.line(s.x(0.0), y, s.x(s.cols), y, "secondary", 2.0);
            let row = (y - s.y(0.0)) / MODULE;
            let drop = if ratio < 0.0 { -28.0 } else { 8.0 };
            if named {
                s.label(label, 0.0, row, "secondary", false, drop);
            }
            s.label(
                &(ratio * facts.upm).to_string(),
                s.cols,
                row,
                "secondary",
                true,
                drop,
            );
        }
        for gx in [x, x + advance * em] {
            s.line(gx, top, gx, bottom, "secondary", 2.0);
        }
        text(s, value, col, 1.0, em, s.low, Align::default());
        nodes(
            s,
            glyph,
            x,
            baseline,
            unit,
            if em >= 1024.0 { 12.0 } else { 8.0 },
            "accent",
            1.0,
            NodeOrder::HandlesFirst,
        );
        rule(s, s.rows - 1.0);
        s.label(
            &format!("Advance {}", advance * facts.upm),
            0.0,
            s.rows - 1.0,
            "secondary",
            false,
            16.0,
        );
        s.label(copy("url"), s.cols, s.rows - 1.0, "secondary", true, 16.0);
    }
}
