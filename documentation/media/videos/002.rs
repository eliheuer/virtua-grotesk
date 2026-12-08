// Setup: install Rust with Cargo and FFmpeg. See documentation/media/README.md.
// From the repo root: cargo run --release --locked --manifest-path documentation/media/Cargo.toml -- videos/002 portrait
// Four concepts in three scripts. Each plate occupies 64 frames at 30 fps.
use crate::Sheet;
use designbot::kurbo::{Affine, BezPath, PathEl, Rect};

const PLATES: [[&str; 5]; 4] = [
    ["Form", "شكل", "צורה", "Contour", "Shape"],
    ["Line", "خط", "קו", "Stroke", "Trace"],
    ["Space", "فراغ", "חלל", "Counter", "Interval"],
    ["Rhythm", "إيقاع", "קצב", "Tempo", "Repeat"],
];

// Include Bézier controls in the fitting box, as in the original broadside.
fn control_box(path: &BezPath) -> Option<Rect> {
    let mut bounds = None::<Rect>;
    let mut include = |p| bounds = Some(bounds.map_or(Rect::from_points(p, p), |b| b.union_pt(p)));
    for el in path.elements() {
        match *el {
            PathEl::MoveTo(p) | PathEl::LineTo(p) => include(p),
            PathEl::QuadTo(a, b) => {
                include(a);
                include(b);
            }
            PathEl::CurveTo(a, b, c) => {
                include(a);
                include(b);
                include(c);
            }
            PathEl::ClosePath => {}
        }
    }
    bounds
}

fn ease(t: f64) -> f64 {
    let t = t.clamp(0.0, 1.0);
    t.powi(3) * (t * (6.0 * t - 15.0) + 10.0)
}

pub fn draw(s: &mut Sheet) {
    let width = s.width;
    let left = s.x(0.0);
    let right = s.x(s.cols);
    let top = s.y(0.0);
    let band = (s.y(s.rows) - top) / 3.0;
    let weight = 650.0_f64.clamp(s.low, s.high);
    let words: Vec<_> = PLATES
        .iter()
        .flat_map(|p| [(p[0], p[0]), (p[1], p[3]), (p[2], p[4])])
        .map(|(word, fallback)| {
            [word, fallback]
                .into_iter()
                .find(|w| s.covers(w))
                .expect("002 needs a covered word for each band")
        })
        .collect();

    // Fit all twelve runs together so every script shares one type size for the whole film.
    let runs = (3..=64)
        .rev()
        .find_map(|step| {
            let size = (8 * step) as f64;
            words
                .iter()
                .enumerate()
                .map(|(i, text)| {
                    let path = s.text_path(text, 0.0, 0.0, size, weight);
                    let bounds = control_box(&path)?;
                    if bounds.width() > right - left || bounds.height() > 0.82 * band {
                        return None;
                    }
                    let rtl = text
                        .chars()
                        .any(|ch| ('\u{0590}'..='\u{08ff}').contains(&ch));
                    let x = if rtl {
                        right - bounds.x1
                    } else {
                        left - bounds.x0
                    };
                    let y = top + band * ((i % 3) as f64 + 0.5) - bounds.center().y;
                    Some((Affine::translate((x, y)) * path, rtl))
                })
                .collect::<Option<Vec<_>>>()
        })
        .expect("002 exceeds the safe area");
    let cuts = [0.0, top + band, top + 2.0 * band, s.height];
    for frame in 0..PLATES.len() * 64 {
        s.page(1.0 / 30.0);
        let plate = frame / 64;
        for row in 0..3 {
            s.rect(
                0.0,
                cuts[row],
                width,
                cuts[row + 1] - cuts[row],
                ["ink", "accent", "ground"][row],
            );
            let (current, rtl) = &runs[plate * 3 + row];
            let next = &runs[((plate + 1) % PLATES.len()) * 3 + row].0;
            let phase = ease(((frame % 64) as f64 - 24.0 - row as f64 * 4.0) / 28.0);
            let direction = if *rtl || row == 1 { 1.0 } else { -1.0 };
            for (path, fraction) in [(current, phase), (next, phase - 1.0)] {
                let shift = direction * width * fraction;
                if shift.abs() < width {
                    s.path(
                        Affine::translate((shift, 0.0)) * path.clone(),
                        ["ground", "ground", "ink"][row],
                        0.0,
                    );
                }
            }
        }
    }
}
