//! Typography and source-outline details shared by Virtua's stills and carousels.
use crate::Sheet;
use designbot::norad::{Glyph, PointType};
use std::{collections::HashMap, path::PathBuf, sync::OnceLock};

pub const FAMILY: &str = "Virtua Grotesk";
pub const MODULE: f64 = 64.0;

pub fn media() -> PathBuf {
    PathBuf::from(env!("CARGO_MANIFEST_DIR"))
}

pub fn brand(key: &str) -> &'static toml::Value {
    static DOC: OnceLock<toml::Value> = OnceLock::new();
    &DOC.get_or_init(|| include_str!("brand.toml").parse().expect("brand.toml"))["text"][key]
}

pub fn copy(key: &str) -> &'static str {
    brand(key).as_str().expect("a string in brand.toml")
}

pub fn rule(s: &mut Sheet, row: f64) {
    s.line(s.x(0.0), s.y(row), s.x(s.cols), s.y(row), "grid", 2.0);
}

pub fn header(s: &mut Sheet, row: f64, fields: &[&str]) {
    rule(s, row);
    for (i, text) in fields.iter().enumerate() {
        let right = i > 0 && i + 1 == fields.len();
        s.label(
            text,
            if right { s.cols } else { 4.0 * i as f64 },
            row,
            "secondary",
            right,
            16.0,
        );
    }
}

pub fn footer(s: &mut Sheet) {
    header(s, s.rows - 1.0, &[copy("url")]);
}

#[derive(Default, Clone, Copy)]
pub struct Align {
    pub right: bool,
    pub optical: bool,
    pub outline: bool,
    pub drop: f64,
}

pub fn text(s: &mut Sheet, value: &str, col: f64, row: f64, size: f64, weight: f64, style: Align) {
    let (advance, left, right) = s.metrics(value, size, weight);
    let offset = match (style.right, style.optical) {
        (true, true) => right,
        (true, false) => advance,
        (false, true) => left,
        _ => 0.0,
    };
    let x = s.x(col) - offset;
    let baseline = s.y(row) + style.drop + size * s.cap;
    if style.outline {
        s.path(s.text_path(value, x, baseline, size, weight), "ink", 0.0);
    } else {
        s.native_text(value, x, baseline, size, weight, "ink");
    }
}

/// Choose the closest ink width that fits, including two-word settings.
pub fn fit(
    s: &Sheet,
    script: &str,
    measure: f64,
    size: f64,
    weight: f64,
    used: &[String],
) -> String {
    let mut metrics = HashMap::<String, f64>::new();
    let mut ink = |word: &str| {
        *metrics.entry(word.to_owned()).or_insert_with(|| {
            let (_, left, right) = s.metrics(word, size, weight);
            right - left
        })
    };
    let avoid = brand("avoid").as_array().unwrap();
    let mut words: Vec<_> = s
        .words(script)
        .into_iter()
        .filter(|w| {
            s.covers(w)
                && !used.contains(w)
                && !avoid.iter().any(|ch| w.contains(ch.as_str().unwrap()))
        })
        .collect();
    let mut best: Option<(f64, String)> = words
        .iter()
        .map(|w| (ink(w), w.clone()))
        .filter(|v| v.0 <= measure)
        .max_by(|a, b| a.partial_cmp(b).unwrap());
    if best
        .as_ref()
        .map_or(true, |(width, _)| *width < measure * 0.97)
    {
        words.sort_by(|a, b| ink(a).total_cmp(&ink(b)));
        let space = s.metrics(" ", size, weight).0;
        for first in &words {
            let rest = measure - ink(first) - space;
            if rest <= 0.0 {
                break;
            }
            let n = words.partition_point(|w| ink(w) <= rest);
            if n == 0 {
                continue;
            }
            // In a width tie the original design chooses the lexically last word.
            let Some(widest) = words[..n].iter().rev().find(|w| *w != first) else {
                continue;
            };
            let width = ink(widest);
            let start = words[..n].partition_point(|w| ink(w) < width);
            let end = words[..n].partition_point(|w| ink(w) <= width);
            let second = words[start..end]
                .iter()
                .filter(|w| *w != first)
                .max()
                .unwrap();
            let pair = format!("{first} {second}");
            let candidate = (ink(&pair), pair);
            if candidate.0 <= measure
                && !used.contains(&candidate.1)
                && best.as_ref().map_or(true, |b| candidate > *b)
            {
                best = Some(candidate);
            }
        }
    }
    best.expect("at least one specimen word must fit").1
}

pub fn lines(s: &Sheet, text: &str, size: f64, weight: f64) -> Vec<String> {
    let width = |v: &str| s.metrics(v, size, weight).0;
    let wrap = |limit: f64| {
        let mut lines = Vec::new();
        let mut line = String::new();
        for word in text.split_whitespace() {
            if line.is_empty() {
                line = word.to_owned();
                continue;
            }
            let trial = format!("{line} {word}");
            if width(&trial) > limit {
                lines.push(std::mem::replace(&mut line, word.to_owned()));
            } else {
                line = trial;
            }
        }
        if !line.is_empty() {
            lines.push(line);
        }
        lines
    };
    let mut lines = wrap(s.measure());
    for step in 1..=12 {
        if lines.len() < 2 || width(lines.last().unwrap()) >= s.measure() / 2.0 {
            break;
        }
        let trial = wrap(s.measure() - 16.0 * step as f64);
        if trial.len() == lines.len() {
            lines = trial;
        }
    }
    lines
}

pub fn ufo() -> designbot::norad::Font {
    designbot::norad::Font::load(media().join("../../sources/VirtuaGrotesk-Regular.ufo"))
        .expect("load the Regular UFO for its original cubic construction points")
}

pub enum NodeOrder {
    HandlesFirst,
    ContourOrder,
}

pub fn nodes(
    s: &mut Sheet,
    glyph: &Glyph,
    x: f64,
    baseline: f64,
    scale: f64,
    diameter: f64,
    handles: &str,
    width: f64,
    order: NodeOrder,
) {
    for contour in &glyph.contours {
        let points = &contour.points;
        let handle = |s: &mut Sheet, i: usize| {
            let p = &points[i];
            if p.typ != PointType::OffCurve {
                return;
            }
            for n in [
                &points[(i + points.len() - 1) % points.len()],
                &points[(i + 1) % points.len()],
            ] {
                if n.typ != PointType::OffCurve {
                    s.line(
                        x + p.x * scale,
                        baseline - p.y * scale,
                        x + n.x * scale,
                        baseline - n.y * scale,
                        handles,
                        width,
                    );
                }
            }
        };
        let mark = |s: &mut Sheet, i: usize| {
            let p = &points[i];
            let left = x + p.x * scale - diameter / 2.0;
            let top = baseline - p.y * scale - diameter / 2.0;
            if p.typ == PointType::OffCurve {
                s.oval(left, top, diameter, diameter, "accent");
            } else {
                s.rect(left, top, diameter, diameter, "accent");
            }
        };
        match order {
            NodeOrder::HandlesFirst => {
                for i in 0..points.len() {
                    handle(s, i);
                }
                for i in 0..points.len() {
                    mark(s, i);
                }
            }
            NodeOrder::ContourOrder => {
                for i in 0..points.len() {
                    handle(s, i);
                    mark(s, i);
                }
            }
        }
    }
}

pub struct Facts {
    pub upm: f64,
    pub descender: f64,
    pub x_height: f64,
    pub version: String,
    pub glyph_count: u16,
    pub character_count: usize,
}

pub fn facts(s: &Sheet) -> Facts {
    use ttf_parser::{Face, Tag};
    let bytes = std::fs::read(&s.font_path).expect("read specimen font");
    let face = Face::parse(&bytes, 0).expect("parse specimen font");
    let upm = f64::from(face.units_per_em());
    let head = face.raw_face().table(Tag::from_bytes(b"head")).unwrap();
    let version = i32::from_be_bytes(head[4..8].try_into().unwrap()) as f64 / 65536.0;
    let mut codes = std::collections::HashSet::new();
    for table in face
        .tables()
        .cmap
        .unwrap()
        .subtables
        .into_iter()
        .filter(|t| t.is_unicode())
    {
        table.codepoints(|cp| {
            if table.glyph_index(cp).is_some() {
                codes.insert(cp);
            }
        });
    }
    Facts {
        upm,
        descender: f64::from(face.tables().hhea.descender) / upm,
        x_height: f64::from(face.x_height().unwrap()) / upm,
        version: format!("Version {version:.3}"),
        glyph_count: face.number_of_glyphs(),
        character_count: codes.len(),
    }
}
