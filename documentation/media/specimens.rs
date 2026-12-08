//! Rebuild individual editions or the full specimen collection from the repository font.
use designbot::prelude::Renderer;
use std::{
    collections::HashMap,
    env, fs,
    path::{Path, PathBuf},
    process::Command,
};
mod sheet;
pub use sheet::Sheet;
#[path = "videos/001.rs"]
mod specimen_001;
#[path = "videos/002.rs"]
mod specimen_002;
#[path = "videos/003.rs"]
mod specimen_003;
#[path = "videos/004.rs"]
mod specimen_004;
#[path = "videos/005.rs"]
mod specimen_005;
#[path = "videos/006.rs"]
mod specimen_006;
#[path = "videos/007.rs"]
mod specimen_007;
#[path = "carousels/characters.rs"]
mod specimen_characters;
#[path = "carousels/glyph.rs"]
mod specimen_glyph;
#[path = "videos/type-reel.rs"]
mod specimen_type_reel;
#[path = "videos/weight-axis.rs"]
mod specimen_weight_axis;
mod stills;
const DESIGNS: &[(&str, fn(&mut Sheet))] = &[
    ("carousels/characters", specimen_characters::draw),
    ("carousels/glyph", specimen_glyph::draw),
    ("videos/001", specimen_001::draw),
    ("videos/002", specimen_002::draw),
    ("videos/003", specimen_003::draw),
    ("videos/004", specimen_004::draw),
    ("videos/005", specimen_005::draw),
    ("videos/006", specimen_006::draw),
    ("videos/007", specimen_007::draw),
    ("videos/type-reel", specimen_type_reel::draw),
    ("videos/weight-axis", specimen_weight_axis::draw),
];
type Result<T> = std::result::Result<T, Box<dyn std::error::Error>>;
fn config<T: std::str::FromStr>(path: &Path) -> Result<T>
where
    T::Err: std::error::Error + 'static,
{
    Ok(fs::read_to_string(path)?.parse()?)
}
fn run() -> Result<()> {
    let media = Path::new(env!("CARGO_MANIFEST_DIR"));
    let formats: toml::Value = config(&media.join("editions.toml"))?;
    let canvases: toml::Value = config(&media.join("canvases.toml"))?;
    let brand: toml::Value = config(&media.join("brand.toml"))?;
    let words: HashMap<String, Vec<String>> =
        toml::from_str(&fs::read_to_string(media.join("words.toml"))?)?;
    let mut font = media.join("VirtuaGrotesk.ttf");
    let mut selected_canvas = None;
    let mut designs = Vec::new();
    let mut args = env::args().skip(1);
    while let Some(arg) = args.next() {
        match arg.as_str() {
            "--font" => {
                font = PathBuf::from(args.next().ok_or("missing font path")?).canonicalize()?
            }
            "--canvas" => selected_canvas = Some(args.next().ok_or("missing canvas name")?),
            _ if canvases["canvas"].get(&arg).is_some() => selected_canvas = Some(arg),
            _ => designs.push(arg),
        }
    }
    let matches =
        |selection: &str, id: &str| id == selection || id.split('/').any(|part| part == selection);
    for selection in &designs {
        if !DESIGNS.iter().any(|(id, _)| matches(selection, id)) {
            return Err(format!("unknown specimen: {selection}").into());
        }
    }
    let mut rendered = 0;
    for &(id, draw) in DESIGNS {
        if !designs.is_empty() && !designs.iter().any(|s| matches(s, id)) {
            continue;
        }
        let (folder, name) = id.split_once('/').unwrap();
        for edition in formats[name]["canvases"]
            .as_array()
            .ok_or("missing canvases")?
        {
            let edition = edition.as_str().unwrap();
            if selected_canvas
                .as_deref()
                .is_some_and(|selected| selected != edition)
            {
                continue;
            }
            let dir = media.join(folder);
            let temp = tempfile::Builder::new()
                .prefix(".render-")
                .tempdir_in(&dir)?;
            let stem = format!("{name}_{edition}");
            println!("Rendering {folder}/{stem}");
            let mut sheet = Sheet::new(
                &canvases["canvas"][edition],
                &brand,
                words.clone(),
                font.clone(),
            );
            let mut renderer = Renderer::new(sheet.width as u32, sheet.height as u32);
            renderer.load_font(&font)?;
            draw(&mut sheet);
            let target = |ext: &str| {
                temp.path()
                    .join(format!("{stem}.{ext}"))
                    .to_string_lossy()
                    .into_owned()
            };
            match folder {
                "videos" => {
                    let silent = temp.path().join("silent.mp4");
                    renderer.render_to_mp4(&sheet.canvas, silent.to_str().unwrap())?;
                    let status = Command::new("ffmpeg")
                        .args(["-nostdin", "-loglevel", "error", "-i"])
                        .arg(&silent)
                        .args([
                            "-f",
                            "lavfi",
                            "-i",
                            "anullsrc=r=48000:cl=stereo",
                            "-shortest",
                            "-c:v",
                            "copy",
                            "-c:a",
                            "aac",
                            "-movflags",
                            "+faststart",
                        ])
                        .arg(target("mp4"))
                        .status()?;
                    if !status.success() {
                        return Err("FFmpeg audio mux failed".into());
                    }
                    fs::remove_file(silent)?;
                }
                "carousels" => {
                    renderer.render_to_pdf(&sheet.canvas, &target("pdf"))?;
                    renderer.render_to_png(&sheet.canvas, &target("png"))?;
                }
                _ => renderer.render_to_png(&sheet.canvas, &target("png"))?,
            }
            let products: Vec<_> = fs::read_dir(temp.path())?.collect::<std::io::Result<_>>()?;
            if products.is_empty() {
                return Err(format!("no outputs for {stem}").into());
            }
            let names: Vec<_> = products.iter().map(|p| p.file_name()).collect();
            for p in products {
                fs::rename(p.path(), dir.join(p.file_name()))?;
            }
            if folder == "carousels" {
                for entry in fs::read_dir(&dir)? {
                    let entry = entry?;
                    let n = entry.file_name();
                    let s = n.to_string_lossy();
                    if s.strip_prefix(&format!("{stem}_"))
                        .and_then(|s| s.strip_suffix(".png"))
                        .is_some_and(|s| s.len() == 4 && s.bytes().all(|b| b.is_ascii_digit()))
                        && !names.contains(&n)
                    {
                        fs::remove_file(entry.path())?;
                    }
                }
            }
            rendered += 1;
        }
    }
    if rendered == 0 {
        return Err("no matching canvas".into());
    }
    Ok(())
}
fn main() -> Result<()> {
    run()
}
