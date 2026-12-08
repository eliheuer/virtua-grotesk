//! Install DesignBot as described in ../README.md.
//! Run make build from the repository root to refresh the variable font.
//! Run from this directory: designbot image-001.rs
//! Overlay preview: designbot image-001.rs --output image-001-grid.png -- grid
use designbot::prelude::*;

const SIZE: u32 = 2048;
const GRID_STEP: u32 = 64;
const GRID_MARGIN: u32 = 64;
const FAMILY: &str = "Virtua Grotesk";
const WEIGHT: f32 = 400.0;
const OPTICAL_SIZE: f32 = 14.0;

fn main() {
    let mut renderer = Renderer::new(SIZE, SIZE);
    renderer
        .load_font(find_up("fonts/variable/VirtuaGrotesk[opsz,wght].ttf"))
        .expect("Build the Virtua Grotesk variable font with make build");
    renderer
        .load_font(find_up("documentation/media/assets/HasubiMono-Regular.ttf"))
        .expect("Could not load the bundled Hasubi Mono font");
    let mut canvas = Canvas::new(f64::from(SIZE), f64::from(SIZE));
    let margin = f64::from(GRID_MARGIN);
    let ink = Color::rgb(255, 255, 255);

    canvas
        .background(Color::rgb(0, 0, 0))
        .no_stroke()
        .fill(ink)
        .font(FAMILY)
        .font_variation("wght", WEIGHT)
        .font_variation("opsz", OPTICAL_SIZE)
        .text_align(TextAlign::Left)
        .font_size(204.0);

    let rows = [
        "ABCDEFGHIJKLM",
        "NOPQRSTUVWXYZ",
        "abcdefghijklmnop",
        "qrstuvwxyz 012345",
        "6789 &@#$€£¥¢%",
        "©®™ !?.,:;… ‘’“”",
        r#"'"` ()[]{} /\| _-–—"#,
        "+−×÷=<>≤≥±*^~",
    ];
    for (row, text) in rows.iter().enumerate() {
        canvas.text(text, margin, 1760.0 - row as f64 * 224.0);
    }

    let right = f64::from(SIZE) - margin;
    let header = right - 24.0;
    canvas
        .font("Hasubi Mono")
        .font_size(32.0)
        .fill(Color::rgb(190, 190, 190))
        .text_align(TextAlign::Left)
        .text("Virtua Grotesk: Regular", margin, header)
        .text_align(TextAlign::Right)
        .text("font.garden/virtua-grotesk", right, header)
        .text_align(TextAlign::Left)
        .text(
            &format!("wght {WEIGHT}    opsz {OPTICAL_SIZE}"),
            margin,
            margin,
        )
        .text_align(TextAlign::Right)
        .text("1024 UPM    Variable TrueType", right, margin);

    if std::env::args().skip(1).any(|arg| arg == "grid") {
        Grid::unit(f64::from(GRID_STEP))
            .margin(f64::from(GRID_MARGIN))
            .color(Color::rgb(150, 48, 55))
            .center_lines(false)
            .draw(&mut canvas, f64::from(SIZE), f64::from(SIZE));
    }

    renderer.render_to_png(&canvas, "image-001.png").unwrap();
}
