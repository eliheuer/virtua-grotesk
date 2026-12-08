// Setup: install Rust with Cargo and FFmpeg. See documentation/media/README.md.
// From the repo root: cargo run --release --locked --manifest-path documentation/media/Cargo.toml -- videos/004 portrait
// Mechanical counter.
use crate::Sheet;
use designbot::kurbo::{Affine, BezPath, Rect};

const DWELLS: [usize; 10] = [32, 24, 24, 24, 24, 32, 24, 24, 24, 24];
const TRAVEL: usize = 16;

struct Figures {
    size: f64,
    paths: Vec<BezPath>,
}

impl Figures {
    fn fit(s: &Sheet, w: f64, h: f64) -> Self {
        [1024., 512., 256., 128., 64., 32.]
            .into_iter()
            .find_map(|size| {
                let paths: Vec<_> = (0..10)
                    .map(|digit| {
                        s.text_path_features(&digit.to_string(), 0., 0., size, s.high, &["tnum"])
                    })
                    .collect();
                paths
                    .iter()
                    .all(|path| {
                        let b = path.control_box();
                        b.width() <= w && b.height() <= h
                    })
                    .then_some(Self { size, paths })
            })
            .expect("counter figures must fit")
    }
    fn print(&self, s: &mut Sheet, digit: usize, x: f64, y: f64, color: &str) {
        let path = &self.paths[digit];
        let offset = (
            x - path.control_box().center().x,
            y + self.size * s.cap / 2.,
        );
        s.path(Affine::translate(offset) * path.clone(), color, 0.);
    }
}

pub fn draw(s: &mut Sheet) {
    let wide = s.width > s.height;
    let (x0, x1, y0, y1) = (s.x(0.), s.x(s.cols), s.y(0.), s.y(s.rows));
    let (edge, hero, reg, cols, rows) = if wide {
        let edge = s.x((s.cols * 0.57).round_ties_even());
        (
            edge,
            Rect::new(x0, y0 + 32., edge - 32., y1 - 32.),
            Rect::new(edge + 32., y0 + 128., x1, y1 - 64.),
            2.,
            5.,
        )
    } else {
        let edge = s.y((s.rows * 0.73).round_ties_even());
        (
            edge,
            Rect::new(x0, y0 + 32., x1, edge),
            Rect::new(x0, edge + 32., x1, y1 - 32.),
            5.,
            2.,
        )
    };
    let (cw, ch) = (reg.width() / cols, reg.height() / rows);
    let cell = |i: usize| {
        let (index, side) = if i < 5 {
            (i as f64, 0.)
        } else {
            ((9 - i) as f64, 1.)
        };
        if wide {
            (side, index)
        } else {
            (index, side)
        }
    };
    let large = Figures::fit(s, hero.width(), hero.height());
    let small = Figures::fit(s, cw * 0.8, ch * 0.75);
    let ink_radius = large
        .paths
        .iter()
        .map(|p| {
            let b = p.control_box();
            let mid = large.size * s.cap / 2.;
            (b.y0 + mid).abs().max((b.y1 + mid).abs())
        })
        .fold(0., f64::max);
    let distance = hero.height() / 2. + ink_radius + 1.;
    for (pos, dwell) in DWELLS.into_iter().enumerate() {
        for tick in 0..dwell {
            let next = (pos + 1) % 10;
            let t = ((tick as f64 - (dwell - TRAVEL) as f64) / (TRAVEL - 1) as f64).clamp(0., 1.);
            let travel = t.powi(3) * (10. + t * (-15. + 6. * t));
            s.page(1. / 30.);
            s.rect(0., 0., s.width, s.height, "ink");
            if t < 1. {
                large.print(
                    s,
                    pos,
                    hero.center().x,
                    hero.center().y - distance * travel,
                    "ground",
                );
            }
            if t > 0. {
                large.print(
                    s,
                    next,
                    hero.center().x,
                    hero.center().y + distance * (1. - travel),
                    "ground",
                );
            }
            s.rect(0., 0., s.width, hero.y0, "ink");
            s.rect(0., hero.y1, s.width, s.height - hero.y1, "ink");
            if wide {
                s.rect(edge, 0., s.width - edge, s.height, "ground");
            } else {
                s.rect(0., edge, s.width, s.height - edge, "ground");
            }
            let ((a, b), (c, d)) = (cell(pos), cell(next));
            let (px, py) = (
                reg.x0 + (a + (c - a) * travel) * cw,
                reg.y0 + (b + (d - b) * travel) * ch,
            );
            s.rect(px, py, cw, ch, "accent");
            for i in 0..10 {
                let (a, b) = cell(i);
                let (x, y) = (reg.x0 + (a + 0.5) * cw, reg.y0 + (b + 0.5) * ch);
                let color = if x >= px && x < px + cw && y >= py && y < py + ch {
                    "ground"
                } else {
                    "ink"
                };
                small.print(s, i, x, y, color);
            }
            let row = if wide { 0. } else { s.rows - 0.375 };
            s.label("Virtua Grotesk", 0., 0., "ground", false, 0.);
            s.label(
                &format!("{} / {} px   {}", large.size, small.size, s.high),
                (reg.x0 - x0) / 64.,
                row,
                "ink",
                false,
                0.,
            );
            s.label("004", s.cols, row, "ink", true, 0.);
        }
    }
}
