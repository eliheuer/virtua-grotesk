//! Drawing coordinates start at the upper left. DesignBot uses a lower-left origin.
use designbot::{
    kurbo::{Affine, BezPath},
    prelude::*,
};
use harfrust::{font::Blob, Buffer, Feature, Font, ShapeOptions, ShaperFont};
use std::{collections::HashMap, path::PathBuf};
use ttf_parser::{Face, GlyphId, OutlineBuilder, Tag};

#[derive(Default)]
struct Outline(BezPath);
impl OutlineBuilder for Outline {
    fn move_to(&mut self, x: f32, y: f32) {
        self.0.move_to((x as f64, y as f64));
    }
    fn line_to(&mut self, x: f32, y: f32) {
        self.0.line_to((x as f64, y as f64));
    }
    fn quad_to(&mut self, x: f32, y: f32, a: f32, b: f32) {
        self.0.quad_to((x as f64, y as f64), (a as f64, b as f64));
    }
    fn curve_to(&mut self, x: f32, y: f32, a: f32, b: f32, c: f32, d: f32) {
        self.0.curve_to(
            (x as f64, y as f64),
            (a as f64, b as f64),
            (c as f64, d as f64),
        );
    }
    fn close(&mut self) {
        self.0.close_path();
    }
}

pub struct Sheet {
    pub width: f64,
    pub height: f64,
    pub rows: f64,
    pub cols: f64,
    pub cap: f64,
    pub low: f64,
    pub high: f64,
    pub font_path: PathBuf,
    pub canvas: Canvas,
    font: Blob,
    shaping_font: Font,
    left: f64,
    top: f64,
    pages: usize,
    lattice: bool,
    colors: HashMap<String, Color>,
    words: HashMap<String, Vec<String>>,
}
fn grid(length: i64, low: i64, high: i64) -> (f64, f64) {
    let mut count = length / 64;
    while count > 2 && (count % 2 != 0 || length - count * 64 < 48) {
        count -= 1;
    }
    let start = (length - count * 64) / 2;
    let first = (1..count).find(|i| start + i * 64 >= low).unwrap();
    let last = (1..count)
        .rev()
        .find(|i| start + i * 64 <= length - high)
        .unwrap();
    ((start + 64 * first) as f64, (last - first) as f64)
}
fn hex(s: &str) -> Color {
    let value = u32::from_str_radix(s.trim_start_matches('#'), 16).expect("RGB color");
    Color::rgb((value >> 16) as u8, (value >> 8) as u8, value as u8)
}
impl Sheet {
    pub fn new(
        config: &toml::Value,
        brand: &toml::Value,
        mut words: HashMap<String, Vec<String>>,
        font_path: PathBuf,
    ) -> Self {
        let w = config["width"].as_integer().unwrap();
        let h = config["height"].as_integer().unwrap();
        let safe = |side: &str| config["safe"][side].as_integer().unwrap();
        let (left, cols) = grid(w, safe("left"), safe("right"));
        let (top, rows) = grid(h, safe("top"), safe("bottom"));
        let font = Blob::from(std::fs::read(&font_path).expect("specimen font"));
        let shaping_font = Font::new(font.clone(), 0).expect("parse specimen font");
        let face = Face::parse(font.as_ref(), 0).unwrap();
        let cap = face.capital_height().unwrap() as f64 / face.units_per_em() as f64;
        let axis = face
            .variation_axes()
            .into_iter()
            .find(|a| a.tag == Tag::from_bytes(b"wght"))
            .unwrap();
        let mut colors = HashMap::from([
            ("secondary".into(), hex("808080")),
            ("grid".into(), hex("404040")),
        ]);
        for (key, value) in brand["colors"].as_table().unwrap() {
            colors.insert(key.clone(), hex(value.as_str().unwrap()));
        }
        words.entry("Latin".into()).or_default().splice(
            0..0,
            brand["text"]["words"]
                .as_array()
                .unwrap()
                .iter()
                .map(|v| v.as_str().unwrap().to_owned()),
        );
        Self {
            width: w as f64,
            height: h as f64,
            cols,
            rows,
            left,
            top,
            cap,
            low: axis.min_value as f64,
            high: axis.max_value as f64,
            canvas: Canvas::new(w as f64, h as f64),
            pages: 0,
            lattice: config
                .get("lattice")
                .and_then(|v| v.as_bool())
                .unwrap_or(false),
            font,
            shaping_font,
            font_path,
            colors,
            words,
        }
    }
    pub fn words(&self, script: &str) -> Vec<String> {
        self.words.get(script).cloned().unwrap_or_default()
    }
    pub fn x(&self, col: f64) -> f64 {
        self.left + col * 64.
    }
    pub fn y(&self, row: f64) -> f64 {
        self.top + row * 64.
    }
    pub fn measure(&self) -> f64 {
        self.cols * 64.
    }
    pub fn covers(&self, text: &str) -> bool {
        let face = Face::parse(self.font.as_ref(), 0).unwrap();
        text.chars()
            .all(|c| face.glyph_index(c).is_some() || matches!(c, '\u{200c}' | '\u{200d}'))
    }
    fn shape(
        &self,
        text: &str,
        size: f64,
        weight: f64,
        features: &[&str],
        outline: bool,
    ) -> (BezPath, f64, f64, f64) {
        let mut face = Face::parse(self.font.as_ref(), 0).unwrap();
        face.set_variation(Tag::from_bytes(b"wght"), weight as f32);
        face.set_variation(Tag::from_bytes(b"opsz"), size as f32);
        let instance = self
            .shaping_font
            .instance_builder()
            .variations([
                (harfrust::Tag::new(b"wght"), weight as f32),
                (harfrust::Tag::new(b"opsz"), size as f32),
            ])
            .build();
        let shaper = ShaperFont::new(&instance);
        let mut buffer = Buffer::new();
        buffer.push_str(text);
        buffer.guess_segment_properties();
        let features: Vec<Feature> = features.iter().map(|s| s.parse().unwrap()).collect();
        harfrust::shape(
            &shaper,
            &mut buffer,
            ShapeOptions::new().features(&features),
        )
        .expect("shape specimen text");
        let scale = size / face.units_per_em() as f64;
        let (mut path, mut advance) = (BezPath::new(), 0.);
        let (mut left, mut right) = (f64::INFINITY, f64::NEG_INFINITY);
        for (glyph, pos) in buffer.glyph_infos().iter().zip(buffer.glyph_positions()) {
            let x = advance + pos.x_offset as f64 * scale;
            let id = GlyphId(glyph.glyph_id as u16);
            if let Some(b) = shaper
                .glyph_extents(harfrust::GlyphId::new(glyph.glyph_id))
                .filter(|b| b.width != 0)
            {
                left = left.min(x + b.x_bearing as f64 * scale);
                right = right.max(x + (b.x_bearing + b.width) as f64 * scale);
            }
            if outline {
                let mut pen = Outline::default();
                face.outline_glyph(id, &mut pen);
                let a = Affine::new([scale, 0., 0., -scale, x, -(pos.y_offset as f64) * scale]);
                path.extend((a * pen.0).elements().iter().copied());
            }
            advance += pos.x_advance as f64 * scale;
        }
        if !left.is_finite() {
            left = 0.;
            right = 0.;
        }
        (path, advance, left, right)
    }
    pub fn metrics(&self, text: &str, size: f64, weight: f64) -> (f64, f64, f64) {
        let (_, a, l, r) = self.shape(text, size, weight, &[], false);
        (a, l, r)
    }
    pub fn text_path(&self, text: &str, x: f64, y: f64, size: f64, weight: f64) -> BezPath {
        self.text_path_features(text, x, y, size, weight, &[])
    }
    pub fn text_path_features(
        &self,
        text: &str,
        x: f64,
        y: f64,
        size: f64,
        weight: f64,
        features: &[&str],
    ) -> BezPath {
        Affine::translate((x, y)) * self.shape(text, size, weight, features, true).0
    }
    fn color(&self, c: &str) -> Color {
        self.colors.get(c).copied().unwrap_or_else(|| hex(c))
    }
    pub fn page(&mut self, duration: f64) {
        if self.pages > 0 {
            self.canvas.new_page();
        }
        self.pages += 1;
        if duration > 0. {
            self.canvas.frame_duration(duration);
        }
        self.canvas.background(self.color("ground"));
        if self.lattice {
            let mut x = self.left % 64.;
            while x < self.width {
                self.line(x, 0., x, self.height, "grid", 1.);
                x += 64.;
            }
            let mut y = self.top % 64.;
            while y < self.height {
                self.line(0., y, self.width, y, "grid", 1.);
                y += 64.;
            }
        }
    }
    pub fn rect(&mut self, x: f64, y: f64, w: f64, h: f64, c: &str) {
        let color = self.color(c);
        self.canvas
            .no_stroke()
            .fill(color)
            .rect(x, self.height - y - h, w, h);
    }
    pub fn oval(&mut self, x: f64, y: f64, w: f64, h: f64, c: &str) {
        let color = self.color(c);
        self.canvas
            .no_stroke()
            .fill(color)
            .oval(x, self.height - y - h, w, h);
    }
    pub fn line(&mut self, x: f64, y: f64, a: f64, b: f64, c: &str, stroke: f64) {
        let color = self.color(c);
        self.canvas
            .no_fill()
            .stroke(color)
            .stroke_width(stroke)
            .line(x, self.height - y, a, self.height - b);
    }
    pub fn path(&mut self, path: BezPath, c: &str, stroke: f64) {
        let color = self.color(c);
        if stroke > 0. {
            self.canvas.no_fill().stroke(color).stroke_width(stroke);
        } else {
            self.canvas.no_stroke().fill(color);
        }
        self.canvas
            .draw_path(Affine::new([1., 0., 0., -1., 0., self.height]) * path);
    }
    pub fn native_text(&mut self, text: &str, x: f64, y: f64, size: f64, weight: f64, c: &str) {
        self.draw_text(text, x, y, size, weight, c, false);
    }
    fn draw_text(
        &mut self,
        text: &str,
        x: f64,
        y: f64,
        size: f64,
        weight: f64,
        c: &str,
        tabular: bool,
    ) {
        let color = self.color(c);
        self.canvas
            .no_stroke()
            .fill(color)
            .font("Virtua Grotesk")
            .font_size(size)
            .clear_font_variations()
            .clear_font_features()
            .font_variation("wght", weight as f32)
            .font_variation("opsz", size as f32);
        if tabular {
            self.canvas.font_feature("tnum", 1);
        }
        self.canvas.text(text, x, self.height - y);
    }
    pub fn label(&mut self, text: &str, col: f64, row: f64, c: &str, right: bool, drop: f64) {
        let numeric = text.chars().any(|c| c.is_ascii_digit());
        let advance = if right {
            self.shape(
                text,
                24.,
                self.low,
                if numeric { &["tnum"] } else { &[] },
                false,
            )
            .1
        } else {
            0.
        };
        self.draw_text(
            text,
            self.x(col) - advance,
            self.y(row) + drop + 24. * self.cap,
            24.,
            self.low,
            c,
            numeric,
        );
    }
}
