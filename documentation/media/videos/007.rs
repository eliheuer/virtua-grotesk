// Setup: install Rust with Cargo and FFmpeg. See documentation/media/README.md.
// From the repo root: cargo run --release --locked --manifest-path documentation/media/Cargo.toml -- videos/007 portrait
// Eight-position type wheel.
use crate::Sheet;
use designbot::kurbo::{Affine, BezPath, Rect};
use std::f64::consts::{FRAC_PI_2, TAU};

const STOPS: usize = 8;
const FRAMES_PER_STOP: usize = 32;
const HOLD: usize = 16;

fn centered(path: BezPath) -> BezPath {
    let center = path.control_box().center();
    Affine::translate((-center.x, -center.y)) * path
}

struct Station {
    small: BezPath,
    large: BezPath,
    label: Option<BezPath>,
}

pub fn draw(s: &mut Sheet) {
    let weight = 600f64.clamp(s.low, s.high);
    let mut glyphs = Vec::new();
    for c in "aGRg&?528eVirtua Grotesk".chars() {
        if !c.is_whitespace() && !glyphs.contains(&c) && s.covers(&c.to_string()) {
            let b = s
                .text_path(&c.to_string(), 0., 0., 64., weight)
                .control_box();
            if b.width() > 0. && b.height() > 0. {
                glyphs.push(c);
            }
        }
        if glyphs.len() == STOPS {
            break;
        }
    }
    assert!(!glyphs.is_empty(), "no printable wheel stops");
    let glyphs: Vec<_> = glyphs.iter().copied().cycle().take(STOPS).collect();
    let (w, h) = (s.width, s.height);
    let wide = w > h;
    let (split, cx, cy, radius, pointer, readout) = if wide {
        let split = (w * 0.54 / 8.).round_ties_even() * 8.;
        (
            split,
            split / 2.,
            h / 2.,
            (split * 0.46).min(h * 0.43),
            0.,
            Rect::new(split + 64., s.y(0.), s.x(s.cols), s.y(s.rows)),
        )
    } else {
        let split = (h * 0.44 / 8.).round_ties_even() * 8.;
        (
            split,
            w / 2.,
            (h + split) / 2.,
            (w * 0.46).min((h - split) * 0.45),
            -FRAC_PI_2,
            Rect::new(s.x(0.), s.y(0.), s.x(s.cols), split - 32.),
        )
    };
    let name = centered(s.text_path("Virtua Grotesk", 0., 0., 24., weight));
    let name_width = name.control_box().width();
    let label_y = readout.y0 + 12.;
    let name = Affine::translate((readout.x0 + name_width / 2., label_y)) * name;
    let strikes: Vec<_> = glyphs
        .iter()
        .map(|g| s.text_path(&g.to_string(), 0., 0., 512., weight))
        .collect();
    let bounds = strikes
        .iter()
        .map(BezPath::control_box)
        .reduce(|a, b| a.union(b))
        .unwrap();
    let widest = strikes
        .iter()
        .map(|p| p.control_box().width())
        .fold(0., f64::max);
    let hi = readout.y0 + 48.;
    let zoom = (readout.width() / widest).min((readout.y1 - hi) / bounds.height()) * 0.91;
    let baseline = (hi + readout.y1 - (bounds.y1 + bounds.y0) * zoom) / 2.;
    let stations: Vec<_> = glyphs
        .iter()
        .zip(strikes)
        .map(|(glyph, strike)| {
            let small = [128., 64., 32.]
                .into_iter()
                .map(|size| centered(s.text_path(&glyph.to_string(), 0., 0., size, weight)))
                .find(|p| {
                    let b = p.control_box();
                    b.width().max(b.height()) <= radius * 0.35
                })
                .unwrap();
            let x = readout.center().x - strike.control_box().center().x * zoom;
            let large = Affine::translate((x, baseline)) * Affine::scale(zoom) * strike;
            let code = format!("U+{:04X}", *glyph as u32);
            let label = if s.covers(&code) {
                let p = centered(s.text_path(&code, 0., 0., 24., weight));
                let width = p.control_box().width();
                (width + name_width + 24. <= readout.width())
                    .then(|| Affine::translate((readout.x1 - width / 2., label_y)) * p)
            } else {
                None
            };
            Station {
                small,
                large,
                label,
            }
        })
        .collect();
    let mut needle = BezPath::new();
    needle.move_to((-radius * 0.18, -4.));
    for p in [
        (radius * 0.46, -4.),
        (radius * 0.55, 0.),
        (radius * 0.46, 4.),
        (-radius * 0.18, 4.),
    ] {
        needle.line_to(p);
    }
    needle.close_path();
    let needle = Affine::translate((cx, cy)) * Affine::rotate(pointer) * needle;
    for frame in 0..STOPS * FRAMES_PER_STOP {
        let (stop, tick) = (frame / FRAMES_PER_STOP, frame % FRAMES_PER_STOP);
        let t = tick.saturating_sub(HOLD) as f64 / (FRAMES_PER_STOP - HOLD - 1) as f64;
        let progress = t.powi(3) * (10. + t * (-15. + 6. * t));
        let current = (stop + usize::from(progress >= 0.5)) % STOPS;
        let rotation = -(stop as f64 + progress) * TAU / STOPS as f64;
        s.page(1. / 30.);
        s.rect(0., 0., w, h, "ink");
        if wide {
            s.rect(split, 0., w - split, h, "accent");
        } else {
            s.rect(0., 0., w, split, "accent");
        }
        s.oval(cx - radius, cy - radius, 2. * radius, 2. * radius, "ground");
        for i in 0..STOPS * 8 {
            let theta = pointer + rotation + TAU * i as f64 / (STOPS * 8) as f64;
            let (sin, cos) = theta.sin_cos();
            let inner = radius * if i % 8 == 0 { 0.86 } else { 0.928 };
            s.line(
                cx + inner * cos,
                cy + inner * sin,
                cx + radius * 0.966 * cos,
                cy + radius * 0.966 * sin,
                "ink",
                2.,
            );
        }
        for (i, station) in stations.iter().enumerate() {
            let angle = rotation + i as f64 * TAU / STOPS as f64;
            let (sin, cos) = (pointer + angle).sin_cos();
            let transform = Affine::translate((cx + radius * 0.70 * cos, cy + radius * 0.70 * sin))
                * Affine::rotate(angle);
            s.path(transform * station.small.clone(), "ink", 0.);
        }
        s.path(needle.clone(), "accent", 0.);
        s.oval(cx - 12., cy - 12., 24., 24., "accent");
        s.oval(cx - 4., cy - 4., 8., 8., "ground");
        if name_width <= readout.width() {
            s.path(name.clone(), "ground", 0.);
        }
        if let Some(p) = &stations[current].label {
            s.path(p.clone(), "ground", 0.);
        }
        s.path(stations[current].large.clone(), "ground", 0.);
    }
}
