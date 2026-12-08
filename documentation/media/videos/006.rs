// Setup: install Rust with Cargo and FFmpeg. See documentation/media/README.md.
// From the repo root: cargo run --release --locked --manifest-path documentation/media/Cargo.toml -- videos/006 portrait
// Flatbed plotter. The nib follows the arc length of each outline in order.
use crate::Sheet;
use designbot::kurbo::{Affine, BezPath, ParamCurve, PathSeg, Point};

const FRAMES: usize = 128;
const TRACE: (usize, usize) = (24, 88);
const FILL: (usize, usize) = (88, 112);

fn ease(frame: usize, start: usize, end: usize) -> f64 {
    let t = ((frame as f64 - start as f64) / (end - start) as f64).clamp(0., 1.);
    t * t * (3. - 2. * t)
}

struct Segment {
    curve: PathSeg,
    start: f64,
    arc: Vec<f64>,
}

fn route(path: &BezPath) -> (Vec<Segment>, f64) {
    let mut route = Vec::new();
    let mut total = 0.;
    for curve in path.segments() {
        let steps = if matches!(curve, PathSeg::Line(_)) {
            1
        } else {
            16
        };
        let mut arc = vec![0.];
        let mut last = curve.start();
        for i in 1..=steps {
            let p = curve.eval(i as f64 / steps as f64);
            arc.push(arc[i - 1] + p.distance(last));
            last = p;
        }
        let length = arc[steps];
        if length > 0. {
            route.push(Segment {
                curve,
                start: total,
                arc,
            });
            total += length;
        }
    }
    (route, total)
}

fn trace(segments: &[Segment], distance: f64) -> (BezPath, Point) {
    let mut path = BezPath::new();
    let mut head = None;
    for s in segments {
        if Some(s.curve.start()) != head {
            path.move_to(s.curve.start());
        }
        let remaining = (distance - s.start).max(0.);
        if remaining >= *s.arc.last().unwrap() {
            path.push(s.curve.as_path_el());
            head = Some(s.curve.end());
        } else {
            let i = s.arc.partition_point(|&d| d < remaining).max(1);
            let fraction = (remaining - s.arc[i - 1]) / (s.arc[i] - s.arc[i - 1]);
            let t = (i as f64 - 1. + fraction) / (s.arc.len() - 1) as f64;
            let partial = s.curve.subsegment(0.0..t);
            path.push(partial.as_path_el());
            head = Some(partial.end());
            break;
        }
    }
    (path, head.expect("nonempty pen route"))
}

pub fn draw(s: &mut Sheet) {
    let weight = 500f64.clamp(s.low, s.high);
    let path = ["R", "g", "G"]
        .into_iter()
        .filter(|c| s.covers(c))
        .find_map(|c| {
            [1024., 512., 256., 128., 64., 32.]
                .into_iter()
                .find_map(|size| {
                    let path = s.text_path(c, 0., 0., size, weight);
                    let b = path.control_box();
                    (b.width() > 0.
                        && b.height() > 0.
                        && b.width() <= s.measure()
                        && b.height() <= (s.rows - 1.) * 64.)
                        .then_some(path)
                })
        })
        .expect("a display glyph must fit");
    let b = path.control_box();
    let cx = s.x((s.cols * if s.width > s.height { 0.58 } else { 0.5 }).round_ties_even());
    let cy = s.y((s.rows / 2.).round_ties_even());
    let path = Affine::translate((cx - b.center().x, cy - b.center().y)) * path;
    let b = path.control_box();
    let (segments, length) = route(&path);
    let family = "Virtua Grotesk";
    let (advance, left, _) = s.metrics(family, 32., s.low);
    let footer_x = s.x(0.) - left;
    let footer_y = s.y(s.rows - 0.5) + s.cap * 32.;
    for frame in 0..FRAMES {
        s.page(1. / 30.);
        s.rect(0., 0., s.width, s.height, "ground");
        let fill = 1. - ease(frame, 0, 24) + ease(frame, FILL.0, FILL.1);
        let cut = b.y0 + fill * b.height();
        if fill > 0. {
            s.path(path.clone(), "ink", 0.);
            if fill < 1. {
                s.rect(b.x0 - 1., cut, b.width() + 2., b.y1 - cut + 1., "ground");
            }
        }
        s.path(path.clone(), "#585858", 3.);
        if (TRACE.0..=TRACE.1).contains(&frame) {
            let (drawing, head) = trace(&segments, ease(frame, TRACE.0, TRACE.1) * length);
            s.line(0., head.y, s.width, head.y, "#585858", 2.);
            s.line(head.x, 0., head.x, s.height, "#585858", 2.);
            s.path(drawing, "accent", 6.);
            s.oval(head.x - 8., head.y - 8., 16., 16., "ink");
        } else if fill < 1. {
            if frame > TRACE.1 {
                let channel = |c: f64| (c + fill * (224. - c)).round_ties_even() as u8;
                let color = format!(
                    "#{:02x}{:02x}{:02x}",
                    channel(232.),
                    channel(197.),
                    channel(71.)
                );
                s.path(path.clone(), &color, 6. - 4. * fill);
            }
            s.line(b.x0 - 16., cut, b.x1 + 16., cut, "accent", 2.);
        }
        for (x, sx) in [(b.x0 - 16., 1.), (b.x1 + 16., -1.)] {
            for (y, sy) in [(b.y0 - 16., 1.), (b.y1 + 16., -1.)] {
                s.line(x, y, x + 8. * sx, y, "secondary", 2.);
                s.line(x, y, x, y + 8. * sy, "secondary", 2.);
            }
        }
        s.label("006", 0., 0., "secondary", false, 0.);
        if advance <= s.measure() {
            s.native_text(family, footer_x, footer_y, 32., s.low, "ink");
        }
    }
}
