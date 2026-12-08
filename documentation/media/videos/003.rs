// Setup: install Rust with Cargo and FFmpeg. See documentation/media/README.md.
// From the repo root: cargo run --release --locked --manifest-path documentation/media/Cargo.toml -- videos/003 portrait
// Case pairs exchange places in eight horizontal strips.
use crate::Sheet;
use designbot::kurbo::{Affine, BezPath, Line, ParamCurve, PathEl, Rect};

const STRIPS: usize = 8;
const BEAT: usize = 64;
const HOLD: usize = 32;

// Clip each closed contour to one horizontal half-plane. Curve fragments retain
// their original control geometry. The straight joins lie on the clipping line.
fn half_plane(path: &BezPath, boundary: f64, below: bool) -> BezPath {
    let bounds = path.control_box();
    let cut = Line::new((bounds.x0 - 1., boundary), (bounds.x1 + 1., boundary));
    let mut result = BezPath::new();
    for contour in path
        .elements()
        .split_inclusive(|el| matches!(el, PathEl::ClosePath))
    {
        let mut head = None;
        for seg in BezPath::from_vec(contour.to_vec()).segments() {
            let mut cuts: Vec<_> = seg
                .intersect_line(cut)
                .iter()
                .map(|hit| hit.segment_t)
                .filter(|&t| t > 0. && t < 1.)
                .collect();
            cuts.push(0.);
            cuts.push(1.);
            cuts.sort_by(f64::total_cmp);
            for pair in cuts.windows(2) {
                let (a, b) = (pair[0], pair[1]);
                if b - a < 1e-10 || (seg.eval((a + b) / 2.).y >= boundary) != below {
                    continue;
                }
                let part = seg.subsegment(a..b);
                if head.is_none() {
                    result.move_to(part.start());
                } else if head != Some(part.start()) {
                    result.line_to(part.start());
                }
                result.push(part.as_path_el());
                head = Some(part.end());
            }
        }
        if head.is_some() {
            result.close_path();
        }
    }
    result
}

pub fn draw(s: &mut Sheet) {
    let wide = s.width > s.height;
    let (top, bottom) = (s.y(0.5), s.y(s.rows - 0.5));
    let cell_width = s.measure() / if wide { 2. } else { 1. };
    let cell_height = (bottom - top) / if wide { 1. } else { 2. };
    let (size, designs) = [1024., 512., 256., 128., 64., 32.]
        .into_iter()
        .find_map(|size| {
            let mut designs = Vec::new();
            for pair in [["V", "v"], ["G", "g"]] {
                let mut design = BezPath::new();
                for (i, letter) in pair.iter().enumerate() {
                    let glyph = s.text_path(letter, 0., 0., size, s.high);
                    let bounds = glyph.control_box();
                    if bounds.width() > cell_width - 8. || bounds.height() > cell_height - 8. {
                        return None;
                    }
                    let x = s.x(0.) + cell_width * (0.5 + if wide { i as f64 } else { 0. });
                    let y = top + cell_height * (0.5 + if wide { 0. } else { i as f64 });
                    let placed =
                        Affine::translate((x - bounds.center().x, y - bounds.center().y)) * glyph;
                    for &el in placed.elements() {
                        design.push(el);
                    }
                }
                designs.push(design);
            }
            Some((size, designs))
        })
        .expect("case pairs must fit");
    let bounds: Rect = designs[0]
        .control_box()
        .union(designs[1].control_box())
        .inflate(1., 1.);
    let bands: Vec<Vec<_>> = designs
        .iter()
        .map(|design| {
            (0..STRIPS)
                .map(|i| {
                    let y = bounds.y0 + bounds.height() * i as f64 / STRIPS as f64;
                    half_plane(
                        &half_plane(design, y, true),
                        y + bounds.height() / STRIPS as f64,
                        false,
                    )
                })
                .collect()
        })
        .collect();
    let colors = ["ink", "accent"];
    for frame in 0..2 * BEAT {
        let (current, tick) = (frame / BEAT, frame % BEAT);
        s.page(1. / 30.);
        s.rect(0., 0., s.width, s.height, "ground");
        s.label("Virtua Grotesk", 0., 0., "ink", false, 16.);
        s.label("003", s.cols, 0., "ink", true, 16.);
        s.line(
            s.x(0.),
            s.y(s.rows),
            s.x(s.cols),
            s.y(s.rows),
            "secondary",
            2.,
        );
        s.label(
            &format!("{size} px / {}", s.high),
            0.,
            s.rows - 0.5,
            "ink",
            false,
            0.,
        );
        if tick < HOLD {
            s.path(designs[current].clone(), colors[current], 0.);
            continue;
        }
        for i in 0..STRIPS {
            let delay = 2 * if current == 0 { i } else { STRIPS - 1 - i };
            let t = ((tick as f64 - (HOLD + delay) as f64)
                / (BEAT - HOLD - 2 * (STRIPS - 1) - 1) as f64)
                .clamp(0., 1.);
            let t = t.powi(3) * (10. - 15. * t + 6. * t * t);
            for (design, offset) in [(current, -t), (1 - current, 1. - t)] {
                if offset.abs() >= 1. {
                    continue;
                }
                let dx = if current == 0 { offset } else { -offset } * s.width;
                s.path(
                    Affine::translate((dx, 0.)) * bands[design][i].clone(),
                    colors[design],
                    0.,
                );
            }
        }
    }
}
