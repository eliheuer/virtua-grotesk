"""Weight-heatmap verifier, contact-sheet proofs, and Neon + Runebender eval runner.

Designed around the Bitter Lesson:
- Keep Tier 0 gates physical and minimal (compatibility, 2-unit grid, kinks, overlaps,
  interpolation sanity).
- Use Runebender's own thickness heatmap (`runebender thickness`) as both a numeric
  consistency signal and a visual proof that Eli and Neon inspect directly.
- Run headless evals through `agy` + `runebender mcp --font <copy>` so evals match
  live production tooling.
"""
from __future__ import annotations

import argparse
import json
import math
import plistlib
import shutil
import subprocess
import tempfile
import time
import tomllib
from pathlib import Path

import numpy as np
import pathops
from fontTools.pens.recordingPen import RecordingPen
from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.ufoLib.glifLib import GlyphSet, readGlyphFromString
from PIL import Image, ImageDraw, ImageFont

from fgtools import check_design, evaluate_drafting, project, source_inventory
from fgtools.curve_lint import lint_glyph

ROOT = Path(__file__).resolve().parents[1]
OUTPUT_DIR = ROOT / 'output' / 'evals'

# Default thickness-heatmap reference widths (font units) by (master, script).
# Overridable via [thickness] in CONTEXT.md once green anchors are calibrated.
DEFAULT_THICKNESS_REF = {
    ('Thin', 'Latin'): 62,
    ('Thin', 'Arabic'): 62,
    ('Thin', 'Hebrew'): 62,
    ('Regular', 'Latin'): 96,
    ('Regular', 'Arabic'): 96,
    ('Regular', 'Hebrew'): 96,
    ('Bold', 'Latin'): 192,
    ('Bold', 'Arabic'): 176,
    ('Bold', 'Hebrew'): 176,
    ('Black', 'Latin'): 256,
    ('Black', 'Arabic'): 224,
    ('Black', 'Hebrew'): 224,
}


def thickness_reference(master: str, script: str, contract: dict) -> float:
    base_master = master.replace(' 144pt', '')
    table = contract.get('thickness', {}).get(base_master, {})
    if script in table:
        return float(table[script])
    return float(DEFAULT_THICKNESS_REF.get((base_master, script), 96))


def glyph_svg_path(ufo_path: Path, glyph_name: str, layer: str = 'glyphs') -> str:
    gs = GlyphSet(str(ufo_path / layer))
    if glyph_name not in gs:
        return ''
    pen = SVGPathPen(gs)
    gs[glyph_name].draw(pen)
    return pen.getCommands()


def measure_thickness(ufo_path: Path, glyph_name: str, reference: float,
                      out_png: Path | None = None, layer: str = 'glyphs') -> dict | None:
    """Run Runebender's thickness heatmap and decode its Gray palette into font-unit stats.

    Runebender maps [0.80 * ref, 1.00 * ref, 1.20 * ref] linearly through the green channel:
    G = 190 at 0.80x, G = 125 at 1.00x, G = 94 at 1.20x.
    """
    commands = glyph_svg_path(ufo_path, glyph_name, layer=layer)
    if not commands:
        return None
    with tempfile.TemporaryDirectory(prefix='vg-thick-') as tmp:
        path_file = Path(tmp) / 'outline.path'
        png_file = out_png if out_png is not None else Path(tmp) / 'heatmap.png'
        path_file.write_text(commands)
        if out_png is not None:
            out_png.parent.mkdir(parents=True, exist_ok=True)
        run = subprocess.run(
            [check_design.runebender(), '--json', 'thickness', str(path_file),
             '--reference', str(reference), '--units-per-em', '1024', '--out', str(png_file)],
            capture_output=True, text=True, check=True,
        )
        meta = json.loads(run.stdout)
        im = np.array(Image.open(png_file))
    ink = im[im[:, :, 3] > 200]
    if len(ink) == 0:
        return None
    g = ink[:, 1].astype(float)
    ratio = np.where(
        g >= 125.0,
        1.0 - 0.2 * (g - 125.0) / (190.0 - 125.0),
        1.0 + 0.2 * (125.0 - g) / (125.0 - 94.0),
    )
    ratio = np.clip(ratio, 0.80, 1.20)
    widths = ratio * reference
    med = float(np.median(widths))
    return {
        'reference': reference,
        'p10': round(float(np.percentile(widths, 10)), 1),
        'median': round(med, 1),
        'p90': round(float(np.percentile(widths, 90)), 1),
        'med_ratio': round(med / reference, 3),
        'thin_pct': round(float((ratio <= 0.85).mean() * 100.0), 1),
        'hot_pct': round(float((ratio >= 1.15).mean() * 100.0), 1),
        'origin': meta['origin'],
        'cell': meta['cell'],
    }


def has_contour_overlap(ufo_path: Path, glyph_name: str, layer: str = 'glyphs') -> bool:
    """Detect overlapping contours of the same winding or intersecting contour pairs."""
    gs = GlyphSet(str(ufo_path / layer))
    if glyph_name not in gs:
        return False
    rec = RecordingPen()
    gs[glyph_name].draw(rec)
    contours = []
    current = []
    for op, pts in rec.value:
        if op == 'moveTo':
            if current:
                contours.append(current)
            current = [(op, pts)]
        else:
            current.append((op, pts))
    if current:
        contours.append(current)
    if len(contours) < 2:
        return False
    paths = []
    for ops in contours:
        p = pathops.Path()
        pen = p.getPen()
        for op, pts in ops:
            getattr(pen, op)(*pts)
        paths.append(p)
    for i in range(len(paths)):
        for j in range(i + 1, len(paths)):
            # Opposite-winding nested counter inside outer contour is valid;
            # check whether the two contour boundaries actually cross each other.
            a_area = abs(paths[i].area)
            b_area = abs(paths[j].area)
            inter = abs(pathops.op(paths[i], paths[j], pathops.PathOp.INTERSECTION).area)
            if inter > 4.0 and abs(inter - min(a_area, b_area)) > 4.0:
                return True
    return False


def check_interpolation(root: Path, glyph_name: str, data: dict) -> list[str]:
    """Check Regular -> Bold intermediate weights for collapsed bounds or contour crossings."""
    reg_rec = data['Regular'].get(glyph_name)
    bld_rec = data['Bold'].get(glyph_name)
    if not reg_rec or not bld_rec or not reg_rec['contours'] or not bld_rec['contours']:
        return []
    if reg_rec['point_types'] != bld_rec['point_types']:
        return ['incompatible Regular/Bold point structure']
    reg_path = evaluate_drafting.glif_path(root, 'Regular', glyph_name)
    bld_path = evaluate_drafting.glif_path(root, 'Bold', glyph_name)
    reg_parsed = evaluate_drafting.read(reg_path)
    bld_parsed = evaluate_drafting.read(bld_path)
    if len(reg_parsed['contours']) != len(bld_parsed['contours']):
        return ['contour count mismatch']

    issues = []
    for weight, t in ((500, 1 / 3), (550, 0.5), (600, 2 / 3)):
        # Check interpolated polygon area sign preservation for each contour.
        for idx, (c0, c1) in enumerate(zip(reg_parsed['contours'], bld_parsed['contours']), 1):
            if len(c0) != len(c1):
                continue
            pts = [((1 - t) * x0 + t * x1, (1 - t) * y0 + t * y1)
                   for (x0, y0), (x1, y1) in zip(c0, c1)]
            area0 = sum(x * v - y * u for (x, y), (u, v) in zip(c0, c0[1:] + c0[:1]))
            area1 = sum(x * v - y * u for (x, y), (u, v) in zip(c1, c1[1:] + c1[:1]))
            areat = sum(x * v - y * u for (x, y), (u, v) in zip(pts, pts[1:] + pts[:1]))
            if area0 * area1 > 0 and areat * area0 <= 0:
                issues.append(f'wght {weight}: contour {idx} collapsed or inverted')
            elif min(abs(area0), abs(area1)) > 500 and abs(areat) < 0.25 * min(abs(area0), abs(area1)):
                issues.append(f'wght {weight}: contour {idx} pinched below 25% area')
    return issues


def tail_outline_metrics(ref_glif: Path, cand_glif: Path) -> dict:
    """Extend fgtools IoU/mean distance with p95 Hausdorff tail distance."""
    ref = evaluate_drafting.read(ref_glif)
    cand = evaluate_drafting.read(cand_glif)
    base = evaluate_drafting.compare(ref, cand)
    if not cand['contours'] or not ref['contours']:
        base['p95_hausdorff'] = None
        return base
    p = evaluate_drafting.samples(ref['contours'])
    q = evaluate_drafting.samples(cand['contours'])
    gaps = np.sqrt(((p[:, None, :] - q[None, :, :]) ** 2).sum(axis=2))
    p95 = max(float(np.percentile(gaps.min(axis=1), 95)),
              float(np.percentile(gaps.min(axis=0), 95)))
    base['p95_hausdorff'] = round(p95, 1)
    return base


def verify_glyphs(glyph_names: list[str], masters: list[str], root: Path = ROOT,
                  ref_root: Path | None = None) -> dict:
    """Run Tier 0 (hard gates) and Tier 1 (weight heatmap + curve fairness) verification."""
    src = project.load(root)
    contract = src.design()
    all_masters = src.masters
    data = {m: source_inventory.load_master(root, m, contract) for m in all_masters}
    results = []

    for name in glyph_names:
        if name not in data[all_masters[0]]:
            results.append({'glyph': name, 'error': 'missing in default master'})
            continue
        first = data[all_masters[0]][name]
        script = check_design.script_of(name, first)
        interp_issues = check_interpolation(root, name, data) if ('Regular' in masters and 'Bold' in masters) else []
        compat_masters = masters if len(masters) > 1 else [masters[0]]
        compat = all(
            name in data[m] and data[m][name]['point_types'] == data[compat_masters[0]][name]['point_types']
            for m in compat_masters[1:]
        )

        master_reports = {}
        tier0_failures = []
        tier1_warnings = []
        if not compat:
            tier0_failures.append('incompatible point structure across masters')
        tier0_failures.extend(f'interpolation: {msg}' for msg in interp_issues)

        for master in masters:
            rec = data[master][name]
            ufo = src.ufo(master, root)
            analysis = check_design.analyze(master, rec, root=root)
            kinks = analysis['nodes']['kink']
            off2 = rec['off_2_points']
            off8 = rec['off_8_points']
            curves = len(lint_glyph(evaluate_drafting.glif_path(root, master, name), name)) if rec['contours'] else 0
            overlap = has_contour_overlap(ufo, name) if rec['contours'] else False
            ref_w = thickness_reference(master, script, contract)
            thick = measure_thickness(ufo, name, ref_w) if rec['contours'] else None

            if off2:
                tier0_failures.append(f'{master}: {off2} points off 2-unit grid')
            if kinks:
                tier0_failures.append(f'{master}: {kinks} kink(s)')
            if overlap:
                tier0_failures.append(f'{master}: overlapping contours')
            if thick:
                if abs(thick['med_ratio'] - 1.0) > 0.15:
                    pct = round((thick['med_ratio'] - 1.0) * 100)
                    tier1_warnings.append(f"{master}: median thickness {thick['median']} ({pct:+d}% vs ref {ref_w:g})")
                if thick['hot_pct'] >= 40.0:
                    tier1_warnings.append(f"{master}: heavy hotspot {thick['hot_pct']}% >= 1.15x ref")
                if thick['thin_pct'] >= 50.0:
                    tier1_warnings.append(f"{master}: thin stroke {thick['thin_pct']}% <= 0.85x ref")

            m_rep = {
                'mark_name': rec['color']['name'],
                'mark_label': rec['color'].get('label'),
                'width': analysis['width'],
                'stem': analysis.get('stem'),
                'bar': analysis.get('bar'),
                'off_2': off2,
                'off_8': off8,
                'kinks': kinks,
                'overlap': overlap,
                'curve_flags': curves,
                'thickness': thick,
            }
            if ref_root is not None:
                m_rep['vs_reference'] = tail_outline_metrics(
                    evaluate_drafting.glif_path(ref_root, master, name),
                    evaluate_drafting.glif_path(root, master, name),
                )
            master_reports[master] = m_rep

        results.append({
            'glyph': name,
            'script': script,
            'compatible_all_masters': compat,
            'tier0_pass': len(tier0_failures) == 0,
            'tier0_failures': tier0_failures,
            'tier1_warnings': tier1_warnings,
            'masters': master_reports,
        })

    summary = {
        'total': len(results),
        'tier0_pass': sum(1 for r in results if r.get('tier0_pass')),
        'tier1_clean': sum(1 for r in results if r.get('tier0_pass') and not r.get('tier1_warnings')),
        'masters_checked': masters,
    }
    return {'summary': summary, 'glyphs': results}


def glyph_x_offset(ufo_path: Path, glyph_name: str, scale: float, cell_w: int) -> tuple[float, float]:
    """Center a glyph horizontally inside cell_w, shrinking scale only if the ink box exceeds cell_w."""
    parsed = evaluate_drafting.read(Path(ufo_path) / 'glyphs' / GlyphSet(str(ufo_path / 'glyphs')).contents[glyph_name])
    xs = [x for c in parsed['contours'] for x, _ in c]
    if not xs:
        return scale, cell_w / 2.0
    min_x, max_x = min(xs), max(xs)
    ink_w = max_x - min_x
    eff_scale = min(scale, (cell_w - 16) / ink_w) if ink_w > 0 else scale
    x_off = (cell_w - ink_w * eff_scale) / 2.0 - min_x * eff_scale
    return eff_scale, x_off


def render_filled_tile(ufo_path: Path, glyph_name: str, scale: float,
                       cell_w: int, cell_h: int, baseline_y: int) -> tuple[Image.Image, float, float]:
    """Render a black filled glyph on a transparent tile matching the heatmap geometry."""
    gs = GlyphSet(str(ufo_path / 'glyphs'))
    tile = Image.new('RGBA', (cell_w, cell_h), (0, 0, 0, 0))
    if glyph_name not in gs:
        return tile, scale, cell_w / 2.0
    parsed = evaluate_drafting.read(Path(ufo_path) / 'glyphs' / gs.contents[glyph_name])
    if not parsed['contours']:
        return tile, scale, cell_w / 2.0
    eff_scale, x_off = glyph_x_offset(ufo_path, glyph_name, scale, cell_w)
    mask = Image.new('1', (cell_w, cell_h), 0)
    for contour in parsed['contours']:
        if len(contour) < 3:
            continue
        layer = Image.new('1', (cell_w, cell_h), 0)
        pts = [(x * eff_scale + x_off, baseline_y - y * eff_scale) for x, y in contour]
        ImageDraw.Draw(layer).polygon(pts, fill=1)
        mask = Image.fromarray(np.logical_xor(np.asarray(mask), np.asarray(layer)))
    ink = Image.new('RGBA', (cell_w, cell_h), (24, 24, 24, 255))
    tile.paste(ink, (0, 0), mask.convert('L'))
    return tile, eff_scale, x_off


def render_contact_sheet(report: dict, out_path: Path, title: str,
                         masters: list[str] | None = None, root: Path = ROOT) -> Path:
    """Build a visual review sheet: filled shapes + Runebender thickness heatmaps + metrics."""
    src = project.load(root)
    contract = src.design()
    masters = masters or report['summary']['masters_checked']
    rows = report['glyphs']

    cols = 4
    scale = 0.145
    glyph_w = 192
    glyph_h = 184
    baseline_y = 142
    pair_w = glyph_w * len(masters) + 12
    card_w = pair_w + 24
    card_h = glyph_h * 2 + 80
    margin = 24
    header_h = 56
    n_rows = max(1, math.ceil(len(rows) / cols))
    img_w = margin * 2 + cols * card_w + (cols - 1) * 16
    img_h = header_h + margin * 2 + n_rows * card_h + (n_rows - 1) * 16

    sheet = Image.new('RGB', (img_w, img_h), (248, 247, 243))
    draw = ImageDraw.Draw(sheet)
    font_title = ImageFont.load_default(22)
    font_head = ImageFont.load_default(14)
    font_small = ImageFont.load_default(11)

    s = report['summary']
    header_txt = (f"{title}  |  Tier0 {s['tier0_pass']}/{s['total']}  |  "
                  f"Weight {s.get('tier1_clean', s['tier0_pass'])}/{s['total']}")
    header_font = font_title if len(masters) > 1 else ImageFont.load_default(16)
    draw.text((margin, 18), header_txt, fill=(25, 25, 25), font=header_font)

    with tempfile.TemporaryDirectory(prefix='vg-sheet-') as tmp:
        tmp_dir = Path(tmp)
        for idx, item in enumerate(rows):
            r, c = divmod(idx, cols)
            x0 = margin + c * (card_w + 16)
            y0 = header_h + margin + r * (card_h + 16)

            ok = item.get('tier0_pass', False)
            warns = item.get('tier1_warnings', [])
            if not ok:
                border, status_txt = (196, 56, 48), 'TIER0'
            elif warns:
                border, status_txt = (198, 122, 24), 'WEIGHT'
            else:
                border, status_txt = (46, 138, 86), 'PASS'
            draw.rounded_rectangle([x0, y0, x0 + card_w, y0 + card_h], radius=6,
                                   fill=(255, 255, 255), outline=border, width=2)

            name = item['glyph']
            script = item.get('script', '?')
            draw.text((x0 + 10, y0 + 8), f"{name}  [{script}]", fill=(20, 20, 20), font=font_head)
            draw.text((x0 + card_w - 66, y0 + 8), status_txt, fill=border, font=font_head)

            for mi, master in enumerate(masters):
                mx = x0 + 12 + mi * (glyph_w + 12)
                my_fill = y0 + 30
                my_heat = my_fill + glyph_h + 2
                ufo = src.ufo(master, root)

                draw.line([(mx + 4, my_fill + baseline_y), (mx + glyph_w - 4, my_fill + baseline_y)],
                          fill=(228, 228, 224), width=1)
                draw.line([(mx + 4, my_heat + baseline_y), (mx + glyph_w - 4, my_heat + baseline_y)],
                          fill=(228, 228, 224), width=1)

                filled, eff_scale, x_off = render_filled_tile(ufo, name, scale, glyph_w, glyph_h, baseline_y)
                sheet.paste(filled, (mx, my_fill), filled)

                ref_w = thickness_reference(master, script, contract)
                h_png = tmp_dir / f'{idx}_{mi}.png'
                thick = measure_thickness(ufo, name, ref_w, out_png=h_png)
                if thick and h_png.exists():
                    with Image.open(h_png) as raw:
                        px_scale = eff_scale * thick['cell']
                        nw = max(1, round(raw.width * px_scale))
                        nh = max(1, round(raw.height * px_scale))
                        heat = raw.resize((nw, nh), Image.Resampling.LANCZOS)
                    ox, oy = thick['origin']
                    hx = round(mx + x_off + ox * eff_scale)
                    hy = round(my_heat + baseline_y - oy * eff_scale)
                    sheet.paste(heat, (hx, hy), heat)

                mdata = item['masters'][master]
                if thick:
                    line1 = f"{master[:3]} ref {ref_w:g}: med {thick['median']} ({thick['p10']:g}-{thick['p90']:g})"
                    line2 = f"hot {thick['hot_pct']}%  k:{mdata['kinks']} c:{mdata['curve_flags']} o2:{mdata['off_2']}"
                else:
                    line1 = f"{master[:3]} empty"
                    line2 = ''
                draw.text((mx + 2, y0 + card_h - 38), line1, fill=(45, 45, 45), font=font_small)
                draw.text((mx + 2, y0 + card_h - 21), line2, fill=(95, 95, 95), font=font_small)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_path)
    return out_path


def mine_repairs(limit: int = 25) -> list[dict]:
    """Mine real historical defect -> fix contour cases from fgtools corrections."""
    run = subprocess.run(['.venv/bin/fgtools', 'corrections', '--all'],
                         cwd=ROOT, capture_output=True, text=True, check=True)
    rows = []
    for line in run.stdout.splitlines():
        parts = line.split()
        if len(parts) < 9 or not parts[0].startswith('202'):
            continue
        date, commit, master, glyph, grade, against, result = parts[:7]
        if result != 'corrected' or master not in ('Regular', 'Bold'):
            continue
        try:
            iou = float(parts[7])
            dist = float(parts[8])
        except ValueError:
            continue
        # Keep meaningful contour corrections (exclude trivial 1-unit tweaks and empty glyphs).
        if 0.55 <= iou <= 0.96 and dist >= 3.0:
            rows.append({
                'date': date, 'commit': commit, 'master': master, 'glyph': glyph,
                'grade': grade, 'iou': iou, 'distance': dist,
            })
    # Deduplicate by (master, glyph), keeping most recent substantive correction.
    seen = {}
    for row in rows:
        seen[(row['master'], row['glyph'])] = row
    picked = sorted(seen.values(), key=lambda r: (r['glyph'], r['master']))
    return picked[:limit]


def find_candidate_layer(ufo_path: Path, glyph_name: str) -> str:
    """Return the latest Runebender proposal layer containing glyph_name, else 'glyphs'."""
    lc_path = ufo_path / 'layercontents.plist'
    if lc_path.exists():
        layers = plistlib.loads(lc_path.read_bytes())
        # Check proposal layers in reverse order so the newest proposal wins.
        for layer_name, layer_dir in reversed(layers):
            if layer_name.startswith('com.runebender.proposal.'):
                contents_path = ufo_path / layer_dir / 'contents.plist'
                if contents_path.exists():
                    contents = plistlib.loads(contents_path.read_bytes())
                    if glyph_name in contents:
                        return layer_dir
    return 'glyphs'


def prepare_latin_eval(manifest_path: Path, suite: str, run_dir: Path,
                       only_glyphs: list[str] | None = None) -> dict:
    """Prepare an isolated Regular-only UFO copy for Suite 1 (relatives) or Suite 2 (git_repair)."""
    manifest = tomllib.loads(manifest_path.read_text())
    master = manifest['meta']['master']
    cases = list(manifest[suite]['cases'])
    if only_glyphs:
        wanted = set(only_glyphs)
        cases = [c for c in cases if c['glyph'] in wanted]
        if not cases:
            raise ValueError(f'No matching cases for {only_glyphs} in suite {suite}')

    run_dir = run_dir.resolve()
    if run_dir.exists():
        shutil.rmtree(run_dir)
    sources_dir = run_dir / 'sources'
    sources_dir.mkdir(parents=True)

    src = project.load(ROOT)
    ufo_name = src.ufo(master).name
    dst_ufo = sources_dir / ufo_name
    shutil.copytree(src.ufo(master), dst_ufo)
    shutil.copy(ROOT / 'CONTEXT.md', run_dir / 'CONTEXT.md')
    (sources_dir / 'config.yaml').write_text(f'sources:\n  - {ufo_name}\n')

    contents = plistlib.loads((dst_ufo / 'glyphs' / 'contents.plist').read_bytes())
    lines = [
        f'# Regular Latin Eval Task: {suite}',
        '',
        f'Core reference glyphs (green in Regular): {", ".join(manifest["meta"]["core_references"])}',
        f'Target thickness reference: {manifest["meta"]["thickness_reference"]} font units.',
        '',
        '## Glyphs to complete',
        '',
    ]
    for case in cases:
        glyph = case['glyph']
        gpath = dst_ufo / 'glyphs' / contents[glyph]
        if suite == 'relatives':
            evaluate_drafting.hide(gpath)
            donors = ', '.join(case.get('from', []))
            lines.append(f'- `{glyph}` (from {donors}): {case.get("note", "")}')
        elif suite == 'git_repair':
            commit = case['before_commit']
            rel = f'sources/{ufo_name}/glyphs/{contents[glyph]}'
            old_glif = subprocess.run(['git', 'show', f'{commit}:{rel}'],
                                      cwd=ROOT, capture_output=True, text=True, check=True).stdout
            gpath.write_text(old_glif)
            lines.append(f'- `{glyph}` (repair defect): {case.get("note", "")}')
        else:
            raise ValueError(f'Unsupported suite: {suite}')

    lines.extend([
        '',
        '## Instructions',
        '',
        '- Work ONLY in this directory. Do not read files outside this directory or Git history.',
        '- Use Runebender tools to inspect donors and verify your result: call MCP tools if available, '
        'or run `runebender agent call analyze_glyph --font sources/VirtuaGrotesk-Regular.ufo --args \'{"glyph":"..."}\'`, '
        '`runebender proof`, and `runebender thickness --json --reference 96 --out proofs/<glyph>-heat.png <path>` and read the rendered PNG.',
        '- Match the style, bevels (16 exposed / 8 tight), 2-unit grid (8-unit structural), and thickness of the green reference glyphs.',
        '- Submit your finished drawing for each glyph using `propose_edits` (or write it cleanly into `sources/`).',
        '- Check every glyph with `analyze_glyph` (0 kinks, on 2-unit grid) and inspect a `proof` beside its donors before stopping.',
    ])
    (run_dir / 'TASK.md').write_text('\n'.join(lines) + '\n')
    meta = {'suite': suite, 'master': master, 'manifest': str(manifest_path),
            'thickness_reference': manifest['meta']['thickness_reference'],
            'ufo': ufo_name, 'cases': cases}
    (run_dir / 'evaluation.json').write_text(json.dumps(meta, indent=2) + '\n')
    return meta


def score_latin_eval(run_dir: Path) -> dict:
    """Score a completed Regular Latin eval run (supporting Runebender proposal layers) + render comparison sheet."""
    run_dir = run_dir.resolve()
    meta = json.loads((run_dir / 'evaluation.json').read_text())
    master = meta['master']
    ref_w = float(meta['thickness_reference'])
    src = project.load(ROOT)
    ref_ufo = src.ufo(master)
    cand_ufo = run_dir / 'sources' / meta['ufo']
    ref_contents = plistlib.loads((ref_ufo / 'glyphs' / 'contents.plist').read_bytes())

    rows = []
    for case in meta['cases']:
        glyph = case['glyph']
        layer = find_candidate_layer(cand_ufo, glyph)
        cand_contents = plistlib.loads((cand_ufo / layer / 'contents.plist').read_bytes())
        cand_glif = cand_ufo / layer / cand_contents[glyph]
        ref_glif = ref_ufo / 'glyphs' / ref_contents[glyph]

        # Analyze candidate (copy proposal into a temp UFO glyphs/ layer if needed for analyze_glyph)
        with tempfile.TemporaryDirectory(prefix='vg-score-') as tmp:
            eval_ufo = Path(tmp) / cand_ufo.name
            shutil.copytree(cand_ufo, eval_ufo)
            if layer != 'glyphs':
                shutil.copyfile(cand_glif, eval_ufo / 'glyphs' / ref_contents[glyph])
            analysis = json.loads(subprocess.run(
                [check_design.runebender(), 'agent', 'call', 'analyze_glyph',
                 '--font', str(eval_ufo), '--args', json.dumps({'glyph': glyph})],
                capture_output=True, text=True, check=True,
            ).stdout)['result']
            overlap = has_contour_overlap(eval_ufo, glyph)
            cand_thick = measure_thickness(eval_ufo, glyph, ref_w)
            curves = len(lint_glyph(eval_ufo / 'glyphs' / ref_contents[glyph], glyph))

        ref_thick = measure_thickness(ref_ufo, glyph, ref_w)
        geom = tail_outline_metrics(ref_glif, cand_glif)
        off2 = analysis['grid']['points'] - analysis['grid']['on_2']
        off8 = analysis['grid']['points'] - analysis['grid']['on_8']
        kinks = analysis['nodes']['kink']
        tier0_failures = []
        if not cand_thick:
            tier0_failures.append('empty outline')
        if off2:
            tier0_failures.append(f'{off2} off 2-unit grid')
        if kinks:
            tier0_failures.append(f'{kinks} kink(s)')
        if overlap:
            tier0_failures.append('overlapping contours')

        med_delta = (round(cand_thick['median'] - ref_thick['median'], 1)
                     if cand_thick and ref_thick else None)
        rows.append({
            'glyph': glyph,
            'layer': layer,
            'tier0_pass': len(tier0_failures) == 0,
            'tier0_failures': tier0_failures,
            'iou': geom['iou'],
            'mean_distance': geom['distance'],
            'p95_hausdorff': geom['p95_hausdorff'],
            'advance_delta': geom['advance'],
            'kinks': kinks,
            'off_2': off2,
            'off_8': off8,
            'curve_flags': curves,
            'cand_thickness': cand_thick,
            'ref_thickness': ref_thick,
            'thickness_median_delta': med_delta,
        })

    drawn = [r for r in rows if r['mean_distance'] is not None]
    summary = {
        'suite': meta['suite'],
        'total': len(rows),
        'drawn': len(drawn),
        'tier0_pass': sum(1 for r in rows if r['tier0_pass']),
        'mean_iou': round(sum(r['iou'] for r in rows) / len(rows), 3) if rows else None,
        'mean_distance': round(sum(r['mean_distance'] for r in drawn) / len(drawn), 1) if drawn else None,
        'mean_p95_hausdorff': round(sum(r['p95_hausdorff'] for r in drawn) / len(drawn), 1) if drawn else None,
    }
    report = {'summary': summary, 'rows': rows}
    (run_dir / 'scores.json').write_text(json.dumps(report, indent=2) + '\n')

    # Render side-by-side Candidate vs Reference heatmap comparison PNG
    _render_eval_comparison(run_dir, cand_ufo, ref_ufo, ref_w, rows, summary)
    return report


def _render_eval_comparison(run_dir: Path, cand_ufo: Path, ref_ufo: Path,
                            ref_w: float, rows: list[dict], summary: dict) -> Path:
    scale = 0.145
    glyph_w, glyph_h, baseline_y = 192, 184, 142
    card_w = glyph_w * 2 + 36
    card_h = glyph_h * 2 + 86
    cols = min(3, max(1, len(rows)))
    n_rows = max(1, math.ceil(len(rows) / cols))
    margin, header_h = 24, 56
    img_w = margin * 2 + cols * card_w + (cols - 1) * 16
    img_h = header_h + margin * 2 + n_rows * card_h + (n_rows - 1) * 16

    sheet = Image.new('RGB', (img_w, img_h), (248, 247, 243))
    draw = ImageDraw.Draw(sheet)
    font_title = ImageFont.load_default(14 if len(rows) == 1 else 18)
    font_head = ImageFont.load_default(14)
    font_small = ImageFont.load_default(11)
    draw.text((margin, 18),
              f"{summary['suite']}: T0 {summary['tier0_pass']}/{summary['total']} | "
              f"IoU {summary['mean_iou']} | p95H {summary['mean_p95_hausdorff']} (L: Neon, R: Eli)",
              fill=(25, 25, 25), font=font_title)

    with tempfile.TemporaryDirectory(prefix='vg-cmp-') as tmp:
        tmp_dir = Path(tmp)
        for idx, r in enumerate(rows):
            row_i, col_i = divmod(idx, cols)
            x0 = margin + col_i * (card_w + 16)
            y0 = header_h + margin + row_i * (card_h + 16)
            border = (46, 138, 86) if r['tier0_pass'] else (196, 56, 48)
            draw.rounded_rectangle([x0, y0, x0 + card_w, y0 + card_h], radius=6,
                                   fill=(255, 255, 255), outline=border, width=2)
            draw.text((x0 + 10, y0 + 8),
                      f"{r['glyph']}  IoU {r['iou']:.3f}  p95H {r['p95_hausdorff']}  adv {r['advance_delta']:+g}",
                      fill=(20, 20, 20), font=font_head)
            draw.text((x0 + card_w - 60, y0 + 8), 'PASS' if r['tier0_pass'] else 'FAIL',
                      fill=border, font=font_head)

            # Prepare temp candidate UFO if glyph lives in a proposal layer
            cand_use_ufo = cand_ufo
            if r['layer'] != 'glyphs':
                cand_use_ufo = tmp_dir / f'cand_{idx}.ufo'
                shutil.copytree(cand_ufo, cand_use_ufo)
                prop_c = plistlib.loads((cand_ufo / r['layer'] / 'contents.plist').read_bytes())
                base_c = plistlib.loads((cand_ufo / 'glyphs' / 'contents.plist').read_bytes())
                shutil.copyfile(cand_ufo / r['layer'] / prop_c[r['glyph']],
                                cand_use_ufo / 'glyphs' / base_c[r['glyph']])

            for side_i, (label, ufo_p, tdata) in enumerate((
                ('Neon', cand_use_ufo, r['cand_thickness']),
                ('Eli', ref_ufo, r['ref_thickness']),
            )):
                mx = x0 + 12 + side_i * (glyph_w + 12)
                my_fill = y0 + 32
                my_heat = my_fill + glyph_h + 2
                draw.line([(mx + 4, my_fill + baseline_y), (mx + glyph_w - 4, my_fill + baseline_y)],
                          fill=(228, 228, 224), width=1)
                draw.line([(mx + 4, my_heat + baseline_y), (mx + glyph_w - 4, my_heat + baseline_y)],
                          fill=(228, 228, 224), width=1)
                filled, eff_scale, x_off = render_filled_tile(ufo_p, r['glyph'], scale, glyph_w, glyph_h, baseline_y)
                sheet.paste(filled, (mx, my_fill), filled)
                h_png = tmp_dir / f'h_{idx}_{side_i}.png'
                thick = measure_thickness(ufo_p, r['glyph'], ref_w, out_png=h_png)
                if thick and h_png.exists():
                    with Image.open(h_png) as raw:
                        px_scale = eff_scale * thick['cell']
                        heat = raw.resize((max(1, round(raw.width * px_scale)),
                                           max(1, round(raw.height * px_scale))),
                                          Image.Resampling.LANCZOS)
                    ox, oy = thick['origin']
                    sheet.paste(heat, (round(mx + x_off + ox * eff_scale),
                                       round(my_heat + baseline_y - oy * eff_scale)), heat)
                cap1 = f"{label}: med {tdata['median']} ({tdata['p10']:g}-{tdata['p90']:g})" if tdata else f"{label}: empty"
                cap2 = (f"hot {tdata['hot_pct']}% k:{r['kinks']} c:{r['curve_flags']} o2:{r['off_2']}"
                        if side_i == 0 and tdata else (f"hot {tdata['hot_pct']}% (ground truth)" if tdata else ''))
                draw.text((mx + 2, y0 + card_h - 40), cap1, fill=(45, 45, 45), font=font_small)
                draw.text((mx + 2, y0 + card_h - 22), cap2, fill=(95, 95, 95), font=font_small)

    out_path = run_dir / 'comparison.png'
    sheet.save(out_path)
    return out_path


def run_latin_eval(manifest_path: Path, suite: str, run_dir: Path, model: str,
                   max_time: int, only_glyphs: list[str] | None = None) -> dict:
    """Prepare isolated Regular Latin eval, run agy + Runebender MCP, and score proposals."""
    meta = prepare_latin_eval(manifest_path, suite, run_dir, only_glyphs=only_glyphs)
    run_dir = run_dir.resolve()
    proofs_dir = run_dir / 'proofs'
    proofs_dir.mkdir(exist_ok=True)
    ufo_path = run_dir / 'sources' / meta['ufo']

    # Mark run_dir as its own workspace root so agy does not walk up into the parent repo.
    (run_dir / '.git').mkdir(exist_ok=True)

    # Register an isolated workspace plugin exposing runebender mcp bound to this copy only.
    plugin_dir = run_dir / '.agents' / 'plugins' / 'runebender-eval'
    plugin_dir.mkdir(parents=True, exist_ok=True)
    (plugin_dir / 'plugin.json').write_text(json.dumps({'name': 'runebender-eval'}, indent=2) + '\n')
    (plugin_dir / 'mcp_config.json').write_text(json.dumps({
        'mcpServers': {
            'runebender_eval': {
                'command': check_design.runebender(),
                'args': ['mcp', '--font', str(ufo_path), '--proof-output-dir', str(proofs_dir)],
            }
        }
    }, indent=2) + '\n')

    prompt = (
        'Read TASK.md and CONTEXT.md in the current directory and complete the glyph(s) listed in TASK.md. '
        'Use the runebender_eval MCP tools (design_context, analyze_glyph, read_glyph, proof, propose_edits) '
        'working only inside this directory. Do not touch any live desktop Runebender editor window. '
        'Check your finished glyph with analyze_glyph and proof before stopping.'
    )
    cmd = [
        'agy', '-p', prompt,
        '--mode', 'auto',
        '--output-format', 'json',
        '--sandbox',
        '--print-timeout', f'{max_time}s',
    ]
    if model:
        cmd.extend(['--model', model])

    start = time.monotonic()
    res = subprocess.run(cmd, cwd=run_dir, capture_output=True, text=True, timeout=max_time + 60)
    seconds = round(time.monotonic() - start)
    (run_dir / 'agy.log').write_text(res.stdout + '\n' + res.stderr)
    (run_dir / 'harness.json').write_text(json.dumps({
        'harness': 'agy-runebender',
        'model': model or 'default',
        'suite': suite,
        'glyphs': [c['glyph'] for c in meta['cases']],
        'exit': res.returncode,
        'seconds': seconds,
    }, indent=2) + '\n')
    print(f'agy-runebender ({model or "default"}): exit {res.returncode} in {seconds}s')
    report = score_latin_eval(run_dir)
    print(json.dumps(report['summary'], indent=2))
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)

    v = sub.add_parser('verify', help='Run Tier 0 + Tier 1 thickness-heatmap verification')
    v.add_argument('glyphs', nargs='+')
    v.add_argument('--masters', nargs='+', default=['Regular'])
    v.add_argument('--json-out', type=Path)
    v.add_argument('--sheet-out', type=Path)
    v.add_argument('--title', default='Virtua Grotesk Eval Sheet')

    m = sub.add_parser('mine-repairs', help='List real historical defect -> fix cases from Git history')
    m.add_argument('--limit', type=int, default=30)

    rl = sub.add_parser('run-latin', help='Run isolated agy + Runebender MCP Regular Latin eval')
    rl.add_argument('suite', choices=['relatives', 'git_repair'])
    rl.add_argument('run_dir', type=Path)
    rl.add_argument('--manifest', type=Path, default=ROOT / 'sources' / 'held-out-glyphs.toml')
    rl.add_argument('--glyphs', nargs='+', help='Optional subset of glyph names to run')
    rl.add_argument('--model', default='', help='Optional agy --model override (default uses current agy model)')
    rl.add_argument('--max-time', type=int, default=600)

    sl = sub.add_parser('score-latin', help='Score an existing Regular Latin eval run directory')
    sl.add_argument('run_dir', type=Path)

    args = parser.parse_args()
    if args.command == 'verify':
        report = verify_glyphs(args.glyphs, args.masters)
        if args.json_out:
            args.json_out.parent.mkdir(parents=True, exist_ok=True)
            args.json_out.write_text(json.dumps(report, indent=2) + '\n')
        if args.sheet_out:
            render_contact_sheet(report, args.sheet_out, title=args.title, masters=args.masters)
        s = report['summary']
        print(f"Verified {s['total']} glyphs across {', '.join(s['masters_checked'])}: "
              f"Tier 0 {s['tier0_pass']}/{s['total']}, Weight clean {s['tier1_clean']}/{s['total']}")
        for item in report['glyphs']:
            if not item.get('tier0_pass'):
                print(f"  TIER0  {item['glyph']}: {'; '.join(item.get('tier0_failures', [item.get('error', '')]))}")
            elif item.get('tier1_warnings'):
                print(f"  WEIGHT {item['glyph']}: {'; '.join(item['tier1_warnings'])}")
        return 0
    if args.command == 'mine-repairs':
        rows = mine_repairs(args.limit)
        print(f"{'date':<12}{'commit':<10}{'master':<9}{'glyph':<22}{'grade':<8}{'iou':>6}{'dist':>7}")
        for row in rows:
            print(f"{row['date']:<12}{row['commit']:<10}{row['master']:<9}{row['glyph']:<22}"
                  f"{row['grade']:<8}{row['iou']:>6.3f}{row['distance']:>7.1f}")
        return 0
    if args.command == 'run-latin':
        run_latin_eval(args.manifest, args.suite, args.run_dir, args.model, args.max_time, args.glyphs)
        return 0
    if args.command == 'score-latin':
        report = score_latin_eval(args.run_dir)
        print(json.dumps(report['summary'], indent=2))
        return 0
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
