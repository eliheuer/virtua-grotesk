"""Weight-heatmap verifier, dyadic-grid triage, compact codec, and Neon eval runner.

Designed around the Bitter Lesson and Virtua Grotesk's dyadic grid:
- Keep Tier 0 gates physical and minimal (compatibility, 2-unit grid, kinks, overlaps,
  interpolation sanity).
- Track the 8-unit structural grid and 8-unit advances as soft defaults (never a hard
  penalty on optical 2-unit curve corrections, and no popcount gates).
- Use Runebender's own thickness heatmap (`runebender thickness`) as both a numeric
  consistency signal and a visual proof that Eli and Neon inspect directly.
- Provide a compact MOVE/LINE/CURVE donor codec and bounded delta workflow for Neon.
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
    ('Thin', 'Japanese'): 56,
    ('Regular', 'Latin'): 96,
    ('Regular', 'Arabic'): 96,
    ('Regular', 'Hebrew'): 96,
    ('Regular', 'Japanese'): 88,
    ('Bold', 'Latin'): 192,
    ('Bold', 'Arabic'): 176,
    ('Bold', 'Hebrew'): 176,
    ('Bold', 'Japanese'): 168,
    ('Black', 'Latin'): 256,
    ('Black', 'Arabic'): 224,
    ('Black', 'Hebrew'): 224,
    ('Black', 'Japanese'): 216,
}


def script_of_glyph(glyph_name: str, rec: dict) -> str:
    """Classify glyph script, adding Japanese Kana detection where fgtools falls back to Latin."""
    unicodes = rec.get('unicodes') or []
    if any(0x3000 <= cp <= 0x30FF or 0x31F0 <= cp <= 0x31FF for cp in unicodes):
        return 'Japanese'
    base = glyph_name.split('.')[0]
    if base.endswith(('-hira', '-kata', '-kana')):
        return 'Japanese'
    return check_design.script_of(glyph_name, rec)


def is_small_kana(glyph_name: str) -> bool:
    """Small Kana (ぁぃぅぇぉっゃゅょゎヵヶ) and Kana marks use ~88% of full Kana stroke weight."""
    return (
        'small-hira' in glyph_name
        or 'small-kata' in glyph_name
        or glyph_name in {'voiced-kana', 'semivoiced-kana', 'voicedcomb-kana', 'semivoicedcomb-kana'}
    )


def is_small_glyph(glyph_name: str) -> bool:
    """Superiors, ordinals, small Kana, and spacing accents intentionally use lighter strokes."""
    return (
        glyph_name.endswith(('superior', 'inferior', 'comb', 'comb.alt', 'comb.narrow'))
        or is_small_kana(glyph_name)
        or glyph_name in {
            'ordfeminine', 'ordmasculine', 'acute', 'grave', 'circumflex', 'caron',
            'dieresis', 'tilde', 'macron', 'breve', 'dotaccent', 'ring', 'cedilla',
            'ogonek', 'hungarumlaut', 'commaaccent',
        }
    )


def thickness_reference(master: str, script: str, contract: dict, glyph_name: str = '') -> float:
    base_master = master.replace(' 144pt', '')
    table = contract.get('thickness', {}).get(base_master, {})
    base = float(table[script]) if script in table else float(DEFAULT_THICKNESS_REF.get((base_master, script), 96))
    if glyph_name and is_small_kana(glyph_name):
        return round(base * 0.88, 1)
    if glyph_name and is_small_glyph(glyph_name):
        return round(base * 0.78, 1)
    return base


def glyph_svg_path(ufo_path: Path, glyph_name: str, layer: str = 'glyphs') -> str:
    gs = GlyphSet(str(ufo_path / layer))
    if glyph_name not in gs:
        return ''
    pen = SVGPathPen(gs)
    gs[glyph_name].draw(pen)
    return pen.getCommands()


def measure_thickness(ufo_path: Path, glyph_name: str, reference: float,
                      out_png: Path | None = None, layer: str = 'glyphs') -> dict | None:
    """Measure local stroke thickness via Runebender's thickness command.

    Uses exact unclamped numeric `stats` from `runebender --json thickness` when available,
    skipping PNG rendering when `out_png` is omitted. Falls back to decoding the Gray palette
    PNG only for older Runebender binaries that do not emit `stats`.
    """
    commands = glyph_svg_path(ufo_path, glyph_name, layer=layer)
    if not commands:
        return None
    with tempfile.TemporaryDirectory(prefix='vg-thick-') as tmp:
        path_file = Path(tmp) / 'outline.path'
        path_file.write_text(commands)
        cmd = [
            check_design.runebender(), '--json', 'thickness', str(path_file),
            '--reference', str(reference), '--units-per-em', '1024',
        ]
        png_file = out_png
        if png_file is not None:
            png_file.parent.mkdir(parents=True, exist_ok=True)
            cmd.extend(['--out', str(png_file)])
        run = subprocess.run(cmd, capture_output=True, text=True)
        if run.returncode != 0 and png_file is None:
            # Older Runebender binaries required --out; retry with a temp PNG.
            png_file = Path(tmp) / 'heatmap.png'
            run = subprocess.run(
                cmd + ['--out', str(png_file)],
                capture_output=True, text=True, check=True,
            )
        elif run.returncode != 0:
            raise subprocess.CalledProcessError(run.returncode, cmd, run.stdout, run.stderr)
        meta = json.loads(run.stdout)
        stats = meta.get('stats')
        if stats:
            return {
                'reference': stats['reference'],
                'min': stats['min'],
                'p10': stats['p10'],
                'median': stats['median'],
                'p90': stats['p90'],
                'max': stats['max'],
                'med_ratio': stats['med_ratio'],
                'thin_pct': stats['thin_pct'],
                'hot_pct': stats['hot_pct'],
                'samples': stats['samples'],
                'origin': meta['origin'],
                'cell': meta['cell'],
            }
        assert png_file is not None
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
        script = script_of_glyph(name, first)
        interp_issues = check_interpolation(root, name, data) if ('Regular' in masters and 'Bold' in masters) else []
        # Always verify structural compatibility across every master in the designspace,
        # not only the subset passed via --masters.
        compat = all(
            name in data[m] and data[m][name]['point_types'] == data[all_masters[0]][name]['point_types']
            for m in all_masters[1:]
        )

        master_reports = {}
        tier0_failures = []
        tier1_warnings = []
        if not compat:
            tier0_failures.append('incompatible point structure across masters')
        tier0_failures.extend(f'interpolation: {msg}' for msg in interp_issues)
        if 'Regular' in masters and 'Bold' in masters and name in data['Regular'] and name in data['Bold']:
            if data['Regular'][name]['contours'] and data['Regular'][name]['sha256'] == data['Bold'][name]['sha256']:
                tier1_warnings.append('Bold is a byte-identical clone of Regular (not yet drafted)')

        for master in masters:
            rec = data[master][name]
            ufo = src.ufo(master, root)
            analysis = check_design.analyze(master, rec, root=root)
            kinks = analysis['nodes']['kink']
            off2 = rec['off_2_points']
            off8 = rec['off_8_points']
            curves = len(lint_glyph(evaluate_drafting.glif_path(root, master, name), name)) if rec['contours'] else 0
            overlap = has_contour_overlap(ufo, name) if rec['contours'] else False
            ref_w = thickness_reference(master, script, contract, name)
            thick = measure_thickness(ufo, name, ref_w) if rec['contours'] else None

            mixed = bool(rec['contours'] and rec['components'])
            if off2:
                tier0_failures.append(f'{master}: {off2} points off 2-unit grid')
            if kinks:
                tier0_failures.append(f'{master}: {kinks} kink(s)')
            if overlap:
                tier0_failures.append(f'{master}: overlapping contours')
            if mixed:
                tier0_failures.append(f'{master}: mixed contours and components')
            if thick and name not in {'period', 'periodcentered', 'bullet', 'uni30FB', 'ellipsis'}:
                if abs(thick['med_ratio'] - 1.0) > 0.15:
                    pct = round((thick['med_ratio'] - 1.0) * 100)
                    tier1_warnings.append(f"{master}: median thickness {thick['median']} ({pct:+d}% vs ref {ref_w:g})")
                if thick['hot_pct'] >= 35.0:
                    tier1_warnings.append(f"{master}: heavy hotspot {thick['hot_pct']}% >= 1.15x ref")
                if thick['thin_pct'] >= 30.0:
                    tier1_warnings.append(f"{master}: thin stroke {thick['thin_pct']}% <= 0.85x ref")
            if script == 'Japanese':
                if not is_small_glyph(name) and int(round(analysis['width'])) != 1024:
                    tier1_warnings.append(f"{master}: full-width Kana advance {analysis['width']:g} != 1024")
                if rec['contours']:
                    polys = decomposed_polygons(ufo, name)
                    xs = [x for c in polys for x, _ in c]
                    ys = [y for c in polys for _, y in c]
                    if xs and ys:
                        if min(xs) < 32 or max(xs) > 992:
                            tier1_warnings.append(f"{master}: Kana horizontal bounds [{min(xs):.0f}, {max(xs):.0f}] exceed [32, 992]")
                        if min(ys) < -80 or max(ys) > 848:
                            tier1_warnings.append(f"{master}: Kana vertical bounds [{min(ys):.0f}, {max(ys):.0f}] exceed [-80, 848]")
            # Detect jagged micro-line trace stubs (< 6 units) on contour outlines.
            short_stubs = 0
            if rec['contours']:
                gs = GlyphSet(str(ufo / 'glyphs'))
                rpen = RecordingPen()
                gs[name].draw(rpen)
                cur_pt = None
                start_pt = None
                for op, pts in rpen.value:
                    if op == 'moveTo':
                        cur_pt = start_pt = pts[0]
                    elif op == 'lineTo' and cur_pt is not None:
                        if 0.0 < math.hypot(pts[0][0] - cur_pt[0], pts[0][1] - cur_pt[1]) < 6.0:
                            short_stubs += 1
                        cur_pt = pts[0]
                    elif op == 'curveTo':
                        cur_pt = pts[-1]
                    elif op == 'closePath' and cur_pt is not None and start_pt is not None:
                        if 0.0 < math.hypot(start_pt[0] - cur_pt[0], start_pt[1] - cur_pt[1]) < 6.0:
                            short_stubs += 1
            if short_stubs >= 3:
                tier1_warnings.append(f"{master}: {short_stubs} micro-line stubs (< 6u)")

            m_rep = {
                'mark_name': rec['color']['name'],
                'mark_label': rec['color'].get('label'),
                'width': analysis['width'],
                'width_on_8': analysis.get('width_on_8', int(analysis['width']) % 8 == 0),
                'stem': analysis.get('stem'),
                'bar': analysis.get('bar'),
                'points_total': analysis['grid']['points'],
                'on_8_pct': round(100.0 * analysis['grid']['on_8'] / max(1, analysis['grid']['points']), 1),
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


def decomposed_polygons(ufo_path: Path, glyph_name: str) -> list[list[tuple[float, float]]]:
    """Flatten a glyph (including any components) into polygons for filled rendering."""
    from fontTools.pens.recordingPen import DecomposingRecordingPen
    gs = GlyphSet(str(ufo_path / 'glyphs'))
    if glyph_name not in gs:
        return []
    rec = DecomposingRecordingPen(gs)
    gs[glyph_name].draw(rec)
    pen = evaluate_drafting.Polygons()
    rec.replay(pen)
    return pen.contours


def glyph_x_offset(ufo_path: Path, glyph_name: str, scale: float, cell_w: int) -> tuple[float, float]:
    """Center a glyph horizontally inside cell_w, shrinking scale only if the ink box exceeds cell_w."""
    contours = decomposed_polygons(ufo_path, glyph_name)
    xs = [x for c in contours for x, _ in c]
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
    tile = Image.new('RGBA', (cell_w, cell_h), (0, 0, 0, 0))
    contours = decomposed_polygons(ufo_path, glyph_name)
    if not contours:
        return tile, scale, cell_w / 2.0
    eff_scale, x_off = glyph_x_offset(ufo_path, glyph_name, scale, cell_w)
    mask = Image.new('1', (cell_w, cell_h), 0)
    for contour in contours:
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

                ref_w = thickness_reference(master, script, contract, name)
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


def glyph_codec(ufo_path: Path, glyph_name: str, layer: str = 'glyphs') -> str:
    """Compact MOVE/LINE/CURVE/CLOSE outline format (Section 05) for low-token LLM reading."""
    gs = GlyphSet(str(ufo_path / layer))
    if glyph_name not in gs:
        return f'# {glyph_name}: missing'
    gpath = ufo_path / layer / gs.contents[glyph_name]
    text = gpath.read_text()
    adv = evaluate_drafting.parse(text)['advance']
    rec = RecordingPen()
    gs[glyph_name].draw(rec)

    def fmt_pt(x, y):
        xi, yi = round(x), round(y)
        tag = ''
        if xi % 2 != 0 or yi % 2 != 0:
            tag = '!'
        elif xi % 8 != 0 or yi % 8 != 0:
            tag = '*'
        return f'{xi} {yi}{tag}'

    lines = [f'GLYPH {glyph_name} ADV {adv:g}  (* = 2-unit optical, ! = off-2)']
    for op, pts in rec.value:
        if op == 'moveTo':
            lines.append(f'  MOVE {fmt_pt(*pts[0])}')
        elif op == 'lineTo':
            lines.append(f'  LINE {fmt_pt(*pts[0])}')
        elif op == 'curveTo':
            lines.append('  CURVE ' + ' | '.join(fmt_pt(x, y) for x, y in pts))
        elif op == 'closePath':
            lines.append('  CLOSE')
    return '\n'.join(lines)


def triage_master(master: str, script: str, out_dir: Path, root: Path = ROOT) -> dict:
    """Scan all contour + composite + spacing issues for one master and script."""
    out_dir = out_dir.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    src = project.load(root)
    contract = src.design()
    data = source_inventory.load_master(root, master, contract)
    ufo = src.ufo(master, root)

    contour_names = sorted(
        name for name, rec in data.items()
        if rec['contours'] and script_of_glyph(name, rec) == script
    )
    report = verify_glyphs(contour_names, [master], root=root)

    # Spacing scan via Runebender
    sp_run = subprocess.run(
        [check_design.runebender(), 'spacing-scan', str(ufo), '--json', '--limit', '50'],
        capture_output=True, text=True,
    )
    spacing_rows = []
    if sp_run.returncode == 0 and sp_run.stdout.strip():
        sp_json = json.loads(sp_run.stdout)
        spacing_rows = [
            row for row in sp_json.get('rows', [])
            if row['glyph'] in data and script_of_glyph(row['glyph'], data[row['glyph']]) == script
        ]

    # Composite anchor recipe drift via Runebender compose
    comp_run = subprocess.run(
        [check_design.runebender(), 'compose', str(ufo), '--json'],
        capture_output=True, text=True,
    )
    outdated_composites = []
    if comp_run.returncode == 0 and comp_run.stdout.strip():
        comp_json = json.loads(comp_run.stdout)
        for name in comp_json.get('proposed', []):
            if name in data and script_of_glyph(name, data[name]) == script:
                outdated_composites.append(name)

    # Accent prediction drift via fgtools check-accents
    acc_run = subprocess.run(
        ['.venv/bin/fgtools', 'check-accents', '--master', master],
        cwd=root, capture_output=True, text=True,
    )
    accent_lines = [line.strip() for line in acc_run.stdout.splitlines() if line.strip()]

    # Bucket contour issues by severity
    p0_green = []
    p0_other = []
    p1_weight = []
    p2_curves = []
    adv_off8 = []

    for g in report['glyphs']:
        m = g['masters'][master]
        is_green = m['mark_name'] == 'green'
        if not g['tier0_pass']:
            (p0_green if is_green else p0_other).append(g)
        elif g['tier1_warnings']:
            p1_weight.append(g)
        elif m['curve_flags'] > 0 and not is_green:
            p2_curves.append(g)
        if not m['width_on_8']:
            adv_off8.append({'glyph': g['glyph'], 'mark': m['mark_name'], 'width': m['width']})

    # Render contact sheet of all flagged contour glyphs (P0 + P1 + top P2)
    flagged = p0_green + p0_other + p1_weight + p2_curves
    sheet_path = None
    if flagged:
        flagged_report = {
            'summary': {
                'total': len(flagged),
                'tier0_pass': sum(1 for g in flagged if g['tier0_pass']),
                'tier1_clean': sum(1 for g in flagged if g['tier0_pass'] and not g['tier1_warnings']),
                'masters_checked': [master],
            },
            'glyphs': flagged,
        }
        sheet_path = render_contact_sheet(
            flagged_report,
            out_dir / f'triage-{master.lower()}-{script.lower()}-sheet.png',
            title=f'Triage Flagged: {master} {script} ({len(flagged)} glyphs)',
            masters=[master],
            root=root,
        )

    # Summary stats across all contour glyphs in this script
    on8_vals = [g['masters'][master]['on_8_pct'] for g in report['glyphs']]
    med_vals = [g['masters'][master]['thickness']['median'] for g in report['glyphs']
                if g['masters'][master].get('thickness')]
    summary = {
        'master': master,
        'script': script,
        'total_contours': len(contour_names),
        'green_contours': sum(1 for g in report['glyphs'] if g['masters'][master]['mark_name'] == 'green'),
        'tier0_pass': report['summary']['tier0_pass'],
        'weight_clean': report['summary']['tier1_clean'],
        'mean_on_8_pct': round(float(np.mean(on8_vals)), 1) if on8_vals else None,
        'median_thickness': round(float(np.median(med_vals)), 1) if med_vals else None,
        'p0_green_regressions': [g['glyph'] for g in p0_green],
        'p0_non_green_tier0': [g['glyph'] for g in p0_other],
        'p1_weight_outliers': [g['glyph'] for g in p1_weight],
        'p2_curve_flags_non_green': [g['glyph'] for g in p2_curves],
        'advances_off_8': len(adv_off8),
        'spacing_anomalies': len(spacing_rows),
        'outdated_composites': len(outdated_composites),
    }

    triage_data = {
        'summary': summary,
        'p0_green': p0_green,
        'p0_other': p0_other,
        'p1_weight': p1_weight,
        'p2_curves': p2_curves,
        'advances_off_8': adv_off8,
        'spacing_scan': spacing_rows,
        'outdated_composites': outdated_composites,
        'check_accents': accent_lines,
        'all_contours': report['glyphs'],
        'sheet': str(sheet_path) if sheet_path else None,
    }
    (out_dir / 'triage.json').write_text(json.dumps(triage_data, indent=2) + '\n')

    # Write concise Markdown backlog
    md = [
        f'# {master} {script} Issue Triage',
        '',
        f"- Contour glyphs scanned: **{summary['total_contours']}** ({summary['green_contours']} green)",
        f"- Tier 0 pass: **{summary['tier0_pass']}/{summary['total_contours']}**, Weight clean: **{summary['weight_clean']}/{summary['total_contours']}**",
        f"- Median thickness: **{summary['median_thickness']} u**, Mean 8-unit grid share: **{summary['mean_on_8_pct']}%**, Advances off-8: **{summary['advances_off_8']}**",
        f"- Spacing anomalies (`runebender spacing-scan`): **{summary['spacing_anomalies']}**, Outdated composites (`runebender compose`): **{summary['outdated_composites']}**",
        '',
    ]
    if p0_green:
        md.append('## P0: Green regressions (fix first)')
        for g in p0_green:
            md.append(f"- `{g['glyph']}`: {'; '.join(g['tier0_failures'])}")
        md.append('')
    if p0_other:
        md.append('## P0: Non-green Tier 0 defects (off-2, kinks, overlaps)')
        for g in p0_other:
            m = g['masters'][master]
            md.append(f"- `{g['glyph']}` ({m['mark_name']}): {'; '.join(g['tier0_failures'])}")
        md.append('')
    if p1_weight:
        md.append('## P1: Weight-heatmap outliers')
        for g in p1_weight:
            m = g['masters'][master]
            md.append(f"- `{g['glyph']}` ({m['mark_name']}): {'; '.join(g['tier1_warnings'])}")
        md.append('')
    if p2_curves:
        md.append('## P2: Non-green curve-lint flags')
        for g in p2_curves:
            m = g['masters'][master]
            t = m['thickness']
            md.append(f"- `{g['glyph']}` ({m['mark_name']}): {m['curve_flags']} curve flag(s), med {t['median']} u, on-8 {m['on_8_pct']}%")
        md.append('')
    if spacing_rows:
        md.append('## P3: Spacing anomalies')
        for row in spacing_rows:
            md.append(f"- `{row['glyph']}` {row['side']}: {row['bearing']:g} vs `{row['reference']}` {row['reference_bearing']:g} (`{row['text']}`)")
        md.append('')
    if outdated_composites:
        md.append(f'## P3: Outdated composites ({len(outdated_composites)})')
        md.append(', '.join(f'`{n}`' for n in outdated_composites))
        md.append('')
    (out_dir / 'triage.md').write_text('\n'.join(md))
    return triage_data


def cubic_curvature_samples(p0, p1, p2, p3, steps: int = 32):
    """Return list of (x, y, nx, ny, kappa) along a cubic Bezier segment."""
    x0, y0 = p0
    x1, y1 = p1
    x2, y2 = p2
    x3, y3 = p3
    out = []
    for i in range(steps + 1):
        t = i / steps
        mt = 1.0 - t
        x = mt**3 * x0 + 3 * mt**2 * t * x1 + 3 * mt * t**2 * x2 + t**3 * x3
        y = mt**3 * y0 + 3 * mt**2 * t * y1 + 3 * mt * t**2 * y2 + t**3 * y3
        dx = 3 * mt**2 * (x1 - x0) + 6 * mt * t * (x2 - x1) + 3 * t**2 * (x3 - x2)
        dy = 3 * mt**2 * (y1 - y0) + 6 * mt * t * (y2 - y1) + 3 * t**2 * (y3 - y2)
        ddx = 6 * mt * (x2 - 2 * x1 + x0) + 6 * t * (x3 - 2 * x2 + x1)
        ddy = 6 * mt * (y2 - 2 * y1 + y0) + 6 * t * (y3 - 2 * y2 + y1)
        speed2 = dx * dx + dy * dy
        if speed2 < 1e-9:
            continue
        speed = math.sqrt(speed2)
        kappa = (dx * ddy - dy * ddx) / (speed2 * speed)
        # Leftward unit normal
        nx, ny = -dy / speed, dx / speed
        out.append((x, y, nx, ny, kappa))
    return out


def analyze_curvature_comb(ufo_path: Path, glyph_name: str, layer: str = 'glyphs') -> dict:
    """Compute exact cubic curvature comb samples, inflections, and curvature spikes."""
    gs = GlyphSet(str(ufo_path / layer))
    if glyph_name not in gs:
        return {'segments': [], 'inflections': [], 'spikes': [], 'max_abs_kappa': 0.0}
    rec = RecordingPen()
    gs[glyph_name].draw(rec)
    segments = []
    inflections = []
    spikes = []
    max_k = 0.0
    start = cur = None
    for op, pts in rec.value:
        if op == 'moveTo':
            start = cur = pts[0]
        elif op == 'lineTo':
            segments.append(('line', [cur, pts[0]]))
            cur = pts[0]
        elif op == 'curveTo':
            samples = cubic_curvature_samples(cur, pts[0], pts[1], pts[2], steps=28)
            segments.append(('curve', samples))
            # Detect interior inflection points (sign change in kappa with non-trivial magnitude)
            prev_sign = 0
            for idx, (x, y, nx, ny, k) in enumerate(samples):
                ak = abs(k)
                if ak > max_k:
                    max_k = ak
                if ak > 0.060:
                    spikes.append({'x': round(x, 1), 'y': round(y, 1), 'kappa': round(k, 5)})
                if ak > 2e-4:
                    sign = 1 if k > 0 else -1
                    if prev_sign != 0 and sign != prev_sign:
                        inflections.append({'x': round(x, 1), 'y': round(y, 1)})
                    prev_sign = sign
            cur = pts[2]
        elif op == 'closePath' and cur is not None and start is not None and cur != start:
            segments.append(('line', [cur, start]))
            cur = start
    # Collapse nearby spikes within 16 font units
    dedup_spikes = []
    for sp in spikes:
        if not any(math.hypot(sp['x'] - o['x'], sp['y'] - o['y']) < 16 for o in dedup_spikes):
            dedup_spikes.append(sp)
    return {
        'segments': segments,
        'inflections': inflections,
        'spikes': dedup_spikes,
        'max_abs_kappa': round(max_k, 5),
    }


def reference_glyph_svg(ref_ttf: Path, char: str, weight: float = 400.0,
                        target_xheight: float = 576.0) -> tuple[str, float, float] | None:
    """Extract a normalized SVG path (scaled to Virtua's x-height) and its reference stem from a TTF."""
    from fontTools.pens.transformPen import TransformPen
    from fontTools.ttLib import TTFont
    from fontTools.varLib.instancer import instantiateVariableFont

    with TTFont(ref_ttf) as font:
        if 'fvar' in font:
            axes = {a.axisTag: a.defaultValue for a in font['fvar'].axes}
            if 'wght' in axes:
                axes['wght'] = weight
            if 'opsz' in axes:
                axes['opsz'] = 14.0
            font = instantiateVariableFont(font, axes, inplace=False)
        cmap = font.getBestCmap()
        gname = cmap.get(ord(char))
        if not gname:
            return None
        os2 = font['OS/2']
        ref_xh = getattr(os2, 'sxHeight', None) or round(font['head'].unitsPerEm * 0.52)
        scale = target_xheight / float(ref_xh)
        gset = font.getGlyphSet()
        pen = SVGPathPen(gset)
        gset[gname].draw(TransformPen(pen, (scale, 0, 0, scale, 0, 0)))
        cmds = pen.getCommands()
        # Measure control 'n' or 'o' stem width in the reference font for normalized ±20% scale
        ctrl_name = cmap.get(ord('n')) or cmap.get(ord('H'))
        ctrl_cmds = ''
        if ctrl_name:
            cpen = SVGPathPen(gset)
            gset[ctrl_name].draw(TransformPen(cpen, (scale, 0, 0, scale, 0, 0)))
            ctrl_cmds = cpen.getCommands()
        return cmds, scale, ctrl_cmds


def measure_svg_thickness(commands: str, reference: float, out_png: Path | None = None) -> dict | None:
    """Measure Runebender thickness directly on an SVG path string."""
    if not commands:
        return None
    with tempfile.TemporaryDirectory(prefix='vg-svgthick-') as tmp:
        pfile = Path(tmp) / 'outline.path'
        png = out_png if out_png is not None else Path(tmp) / 'heat.png'
        pfile.write_text(commands)
        if out_png is not None:
            out_png.parent.mkdir(parents=True, exist_ok=True)
        run = subprocess.run(
            [check_design.runebender(), '--json', 'thickness', str(pfile),
             '--reference', str(reference), '--units-per-em', '1024', '--out', str(png)],
            capture_output=True, text=True, check=True,
        )
        meta = json.loads(run.stdout)
        im = np.array(Image.open(png))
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
        'reference': round(reference, 1),
        'p10': round(float(np.percentile(widths, 10)), 1),
        'median': round(med, 1),
        'p90': round(float(np.percentile(widths, 90)), 1),
        'med_ratio': round(med / reference, 3),
        'thin_pct': round(float((ratio <= 0.85).mean() * 100.0), 1),
        'hot_pct': round(float((ratio >= 1.15).mean() * 100.0), 1),
        'origin': meta['origin'],
        'cell': meta['cell'],
    }


def render_curvature_comb_tile(ufo_path: Path, glyph_name: str, analysis: dict, comb: dict,
                               scale: float, cell_w: int, cell_h: int, baseline_y: int) -> Image.Image:
    """Render outline, signed curvature comb teeth, continuity badges, and dyadic grid points."""
    tile = Image.new('RGB', (cell_w, cell_h), (252, 252, 249))
    draw = ImageDraw.Draw(tile)
    eff_scale, x_off = glyph_x_offset(ufo_path, glyph_name, scale, cell_w)

    def to_px(x, y):
        return (x * eff_scale + x_off, baseline_y - y * eff_scale)

    # Baseline and x-height guides
    draw.line([(4, baseline_y), (cell_w - 4, baseline_y)], fill=(230, 230, 224), width=1)
    xh_y = round(baseline_y - 576 * eff_scale)
    draw.line([(4, xh_y), (cell_w - 4, xh_y)], fill=(236, 236, 230), width=1)

    # Draw curvature comb teeth (clamped to avoid covering neighboring cards)
    comb_gain = 1800.0 * eff_scale
    max_tooth = 30.0
    for kind, data in comb['segments']:
        if kind == 'line':
            draw.line([to_px(*data[0]), to_px(*data[1])], fill=(45, 45, 50), width=2)
        else:
            if len(data) < 2:
                continue
            pts_px = [to_px(x, y) for x, y, _, _, _ in data]
            tips_px = []
            for x, y, nx, ny, k in data:
                tooth = max(-max_tooth, min(max_tooth, k * comb_gain))
                # Plot comb outward along normal (flip y for image coords)
                px, py = to_px(x, y)
                tx = px + nx * tooth
                ty = py - ny * tooth
                tips_px.append((tx, ty))
                col = (64, 132, 214) if k >= 0 else (204, 102, 54)
                draw.line([(px, py), (tx, ty)], fill=col, width=1)
            # Outer envelope of comb
            if len(tips_px) >= 2:
                draw.line(tips_px, fill=(80, 140, 200), width=1)
            draw.line(pts_px, fill=(35, 35, 40), width=2)

    # Plot on-curve points colored by dyadic grid level (green=8, blue=2, red=off-2)
    gs = GlyphSet(str(ufo_path / 'glyphs'))
    gtext = (ufo_path / 'glyphs' / gs.contents[glyph_name]).read_text()
    import re as _re
    for m in _re.finditer(r'<point\s+([^>]+)/>', gtext):
        attrs = m.group(1)
        if 'type=' not in attrs:
            continue
        xm = _re.search(r'x="([-\d.]+)"', attrs)
        ym = _re.search(r'y="([-\d.]+)"', attrs)
        if not xm or not ym:
            continue
        x, y = float(xm.group(1)), float(ym.group(1))
        px, py = to_px(x, y)
        on2 = (abs(x - round(x)) < 1e-6 and abs(y - round(y)) < 1e-6 and round(x) % 2 == 0 and round(y) % 2 == 0)
        on8 = on2 and (round(x) % 8 == 0 and round(y) % 8 == 0)
        col = (40, 152, 86) if on8 else ((56, 118, 214) if on2 else (216, 44, 44))
        draw.rectangle([px - 2, py - 2, px + 2, py + 2], fill=col)

    # Highlight Runebender continuity issues (kink = red circle, G1 jump >= 0.15 = amber circle)
    for issue in analysis['nodes']['issues']:
        px, py = to_px(issue['x'], issue['y'])
        if issue['level'] == 'kink':
            draw.ellipse([px - 6, py - 6, px + 6, py + 6], outline=(220, 32, 32), width=2)
        elif issue['level'] == 'g1' and issue.get('curvature_jump', 0) >= 0.12:
            draw.ellipse([px - 5, py - 5, px + 5, py + 5], outline=(218, 134, 24), width=2)

    # Highlight interior inflections (purple dot)
    for inf in comb['inflections']:
        px, py = to_px(inf['x'], inf['y'])
        draw.ellipse([px - 4, py - 4, px + 4, py + 4], outline=(146, 64, 204), width=2)

    return tile


def qa_glyph_set(glyph_names: list[str], master: str, out_dir: Path,
                 ref_font: Path | None = None, root: Path = ROOT) -> dict:
    """Deep CLI QA for a glyph set: G0/G1/G2 continuity, curvature comb, dyadic grid, and weight vs reference."""
    out_dir = out_dir.resolve()
    out_dir.mkdir(parents=True, exist_ok=True)
    src = project.load(root)
    contract = src.design()
    data = source_inventory.load_master(root, master, contract)
    ufo = src.ufo(master, root)

    # Calibrate reference font's 'n' stem if a reference TTF was supplied
    ref_stem = 96.0
    ref_label = ref_font.stem if ref_font else None
    if ref_font is not None and ref_font.exists():
        sample_n = reference_glyph_svg(ref_font, 'n')
        if sample_n:
            # Find reference font's own median thickness on 'n' using initial probe 96
            probe = measure_svg_thickness(sample_n[0], 96.0)
            if probe:
                ref_stem = probe['median']

    rows = []
    for name in glyph_names:
        if name not in data:
            continue
        rec = data[name]
        script = check_design.script_of(name, rec)
        analysis = check_design.analyze(master, rec, root=root)
        comb = analyze_curvature_comb(ufo, name)
        ref_w = thickness_reference(master, script, contract, name)
        thick = measure_thickness(ufo, name, ref_w) if rec['contours'] else None
        curves = len(lint_glyph(evaluate_drafting.glif_path(root, master, name), name)) if rec['contours'] else 0
        overlap = has_contour_overlap(ufo, name) if rec['contours'] else False

        nodes = analysis['nodes']
        g1_issues = [i for i in nodes['issues'] if i['level'] == 'g1']
        max_g1_jump = max((i.get('curvature_jump', 0.0) for i in g1_issues), default=0.0)
        off2 = rec['off_2_points']
        off8 = rec['off_8_points']
        pts_total = analysis['grid']['points']
        on8_pct = round(100.0 * analysis['grid']['on_8'] / max(1, pts_total), 1)

        # Optional reference-font normalized thickness comparison (for translating weight distribution)
        ref_thick = None
        ref_char = chr(rec['unicodes'][0]) if rec.get('unicodes') else (name if len(name) == 1 else '')
        if ref_font is not None and ref_font.exists() and ref_char:
            rsvg = reference_glyph_svg(ref_font, ref_char)
            if rsvg:
                ref_thick = measure_svg_thickness(rsvg[0], ref_stem)

        issues = []
        severity = 0
        if off2:
            issues.append(f'{off2} off-2 grid')
            severity += 100
        if nodes['kink']:
            issues.append(f"{nodes['kink']} kink(s)")
            severity += 100
        if overlap:
            issues.append('overlap')
            severity += 100
        if max_g1_jump >= 0.20:
            issues.append(f'G1 jump {max_g1_jump:.2f}')
            severity += 30
        elif g1_issues:
            issues.append(f"{len(g1_issues)} mild G1 (max {max_g1_jump:.2f})")
            severity += 10
        if comb['spikes']:
            issues.append(f"{len(comb['spikes'])} curv spike(s) (max {comb['max_abs_kappa']:.3f})")
            severity += 25
        if comb['inflections']:
            issues.append(f"{len(comb['inflections'])} inflection(s)")
            severity += 15
        if thick and abs(thick['med_ratio'] - 1.0) > 0.12:
            pct = round((thick['med_ratio'] - 1.0) * 100)
            issues.append(f"weight {thick['median']} ({pct:+d}% vs {ref_w:g})")
            severity += 20
        if thick and thick['hot_pct'] >= 25.0:
            issues.append(f"hot {thick['hot_pct']}%")
            severity += 15
        if curves:
            issues.append(f'{curves} curve-lint')
            severity += 10

        rows.append({
            'glyph': name,
            'mark': rec['color']['name'],
            'severity': severity,
            'issues': issues,
            'width': analysis['width'],
            'width_on_8': analysis.get('width_on_8', int(analysis['width']) % 8 == 0),
            'off_2': off2,
            'off_8': off8,
            'on_8_pct': on8_pct,
            'kinks': nodes['kink'],
            'g1': nodes['g1'],
            'g2': nodes['g2'],
            'g3': nodes['g3'],
            'g1_line': nodes['g1_line'],
            'max_g1_jump': round(max_g1_jump, 3),
            'node_issues': nodes['issues'],
            'max_curvature': round(analysis['max_curvature'], 5),
            'comb_max_kappa': comb['max_abs_kappa'],
            'inflections': comb['inflections'],
            'spikes': comb['spikes'],
            'curve_lint': curves,
            'overlap': overlap,
            'thickness': thick,
            'ref_thickness': ref_thick,
            '_analysis': analysis,
            '_comb': comb,
        })

    # Render full 3-band QA contact sheet:
    # Top: Filled (+ Ref font if given), Middle: Thickness Heatmap (+ Ref heatmap), Bottom: Curvature Comb + Dyadic Points
    cols = 4
    scale = 0.145
    tile_w = 184
    tile_h = 176
    baseline_y = 132
    has_ref = ref_font is not None and ref_font.exists()
    card_w = (tile_w * 2 + 28) if has_ref else (tile_w + 24)
    card_h = tile_h * 3 + 92
    margin, header_h = 24, 56
    n_rows = max(1, math.ceil(len(rows) / cols))
    img_w = margin * 2 + cols * card_w + (cols - 1) * 16
    img_h = header_h + margin * 2 + n_rows * card_h + (n_rows - 1) * 16

    sheet = Image.new('RGB', (img_w, img_h), (248, 247, 243))
    draw = ImageDraw.Draw(sheet)
    font_title = ImageFont.load_default(20)
    font_head = ImageFont.load_default(14)
    font_small = ImageFont.load_default(11)
    clean_count = sum(1 for r in rows if r['severity'] == 0)
    hdr = f"QA Set ({master}, {len(rows)} glyphs) | Clean: {clean_count}/{len(rows)}"
    if ref_label:
        hdr += f" | Ref: {ref_label} (stem {ref_stem:g}u)"
    draw.text((margin, 16), hdr, fill=(25, 25, 25), font=font_title)

    with tempfile.TemporaryDirectory(prefix='vg-qaset-') as tmp:
        tmp_dir = Path(tmp)
        for idx, r in enumerate(rows):
            ri, ci = divmod(idx, cols)
            x0 = margin + ci * (card_w + 16)
            y0 = header_h + margin + ri * (card_h + 16)
            sev = r['severity']
            if sev >= 100:
                border, badge = (196, 56, 48), 'FAIL'
            elif sev >= 20:
                border, badge = (198, 122, 24), 'CHECK'
            elif sev > 0:
                border, badge = (150, 140, 60), 'MINOR'
            else:
                border, badge = (46, 138, 86), 'CLEAN'
            draw.rounded_rectangle([x0, y0, x0 + card_w, y0 + card_h], radius=6,
                                   fill=(255, 255, 255), outline=border, width=2)
            draw.text((x0 + 10, y0 + 8),
                      f"{r['glyph']}  G2:{r['g2']} G1:{r['g1']} k:{r['kinks']} on8:{r['on_8_pct']:g}%",
                      fill=(20, 20, 20), font=font_head)
            draw.text((x0 + card_w - 58, y0 + 8), badge, fill=border, font=font_head)

            # Row 1: Virtua filled (left) + Ref filled (right, if ref_font)
            y_r1 = y0 + 30
            y_r2 = y_r1 + tile_h + 2
            y_r3 = y_r2 + tile_h + 2
            mx = x0 + 10
            draw.line([(mx + 4, y_r1 + baseline_y), (mx + tile_w - 4, y_r1 + baseline_y)], fill=(230, 230, 224))
            filled, eff_scale, x_off = render_filled_tile(ufo, r['glyph'], scale, tile_w, tile_h, baseline_y)
            sheet.paste(filled, (mx, y_r1), filled)

            # Row 2: Virtua thickness heatmap
            draw.line([(mx + 4, y_r2 + baseline_y), (mx + tile_w - 4, y_r2 + baseline_y)], fill=(230, 230, 224))
            ref_w = thickness_reference(master, 'Latin', contract, r['glyph'])
            h_png = tmp_dir / f'v_{idx}.png'
            thick = measure_thickness(ufo, r['glyph'], ref_w, out_png=h_png)
            if thick and h_png.exists():
                with Image.open(h_png) as raw:
                    px_scale = eff_scale * thick['cell']
                    heat = raw.resize((max(1, round(raw.width * px_scale)),
                                       max(1, round(raw.height * px_scale))), Image.Resampling.LANCZOS)
                ox, oy = thick['origin']
                sheet.paste(heat, (round(mx + x_off + ox * eff_scale),
                                   round(y_r2 + baseline_y - oy * eff_scale)), heat)

            # Reference font filled + heatmap on right column if present
            ref_char = chr(data[r['glyph']]['unicodes'][0]) if data[r['glyph']].get('unicodes') else (r['glyph'] if len(r['glyph']) == 1 else '')
            if has_ref and ref_char:
                rx = mx + tile_w + 8
                rsvg = reference_glyph_svg(ref_font, ref_char)
                if rsvg:
                    rcmds = rsvg[0]
                    rh_png = tmp_dir / f'ref_{idx}.png'
                    rth = measure_svg_thickness(rcmds, ref_stem, out_png=rh_png)
                    if rth and rh_png.exists():
                        with Image.open(rh_png) as raw:
                            px_scale = scale * rth['cell']
                            rheat = raw.resize((max(1, round(raw.width * px_scale)),
                                                max(1, round(raw.height * px_scale))), Image.Resampling.LANCZOS)
                        # Center reference heatmap horizontally in right tile
                        rw_px = rheat.width
                        rx_pos = round(rx + (tile_w - rw_px) / 2.0)
                        ry_pos = round(y_r2 + baseline_y - rth['origin'][1] * scale)
                        draw.line([(rx + 4, y_r1 + baseline_y), (rx + tile_w - 4, y_r1 + baseline_y)], fill=(230, 230, 224))
                        draw.line([(rx + 4, y_r2 + baseline_y), (rx + tile_w - 4, y_r2 + baseline_y)], fill=(230, 230, 224))
                        # Black silhouette from heatmap alpha mask for Row 1!
                        alpha = rheat.getchannel('A')
                        sil = Image.new('RGBA', rheat.size, (45, 45, 52, 255))
                        sheet.paste(sil, (rx_pos, round(y_r1 + baseline_y - rth['origin'][1] * scale)), alpha)
                        sheet.paste(rheat, (rx_pos, ry_pos), rheat)

            # Row 3: Curvature comb + continuity + dyadic grid points (full card width or centered)
            comb_w = card_w - 20
            comb_tile = render_curvature_comb_tile(
                ufo, r['glyph'], r['_analysis'], r['_comb'], scale, comb_w, tile_h, baseline_y
            )
            sheet.paste(comb_tile, (mx, y_r3))

            # Footer captions
            t = r['thickness']
            line1 = f"med {t['median']} ({t['p10']:g}-{t['p90']:g}) hot {t['hot_pct']}%  maxK {r['comb_max_kappa']:.4f}" if t else 'empty'
            if r['ref_thickness']:
                rt = r['ref_thickness']
                line1 += f"  | ref med {rt['median']} hot {rt['hot_pct']}%"
            line2 = '; '.join(r['issues'][:3]) if r['issues'] else 'clean: 0 kinks, 0 off-2, smooth comb'
            draw.text((x0 + 10, y0 + card_h - 46), line1[:62], fill=(45, 45, 45), font=font_small)
            draw.text((x0 + 10, y0 + card_h - 26), line2[:62], fill=border if r['issues'] else (60, 120, 80), font=font_small)

    sheet_path = out_dir / 'qa-set-sheet.png'
    sheet.save(sheet_path)

    # Strip internal objects before saving JSON
    clean_rows = [{k: v for k, v in r.items() if not k.startswith('_')} for r in rows]
    ranked = sorted(clean_rows, key=lambda r: (-r['severity'], r['glyph']))
    summary = {
        'master': master,
        'total': len(clean_rows),
        'clean': clean_count,
        'tier0_fail': sum(1 for r in clean_rows if r['severity'] >= 100),
        'needs_work': sum(1 for r in clean_rows if 20 <= r['severity'] < 100),
        'minor': sum(1 for r in clean_rows if 0 < r['severity'] < 20),
        'reference_font': str(ref_font) if ref_font else None,
        'sheet': str(sheet_path),
    }
    report = {'summary': summary, 'ranked': ranked, 'glyphs': clean_rows}
    (out_dir / 'qa-set.json').write_text(json.dumps(report, indent=2) + '\n')

    # Write crisp Markdown QA report
    md = [
        f"# QA Set Report ({master}, {len(clean_rows)} glyphs)",
        '',
        f"- Clean: **{clean_count}/{len(clean_rows)}**, Tier 0 fail: **{summary['tier0_fail']}**, Check/Needs work: **{summary['needs_work']}**, Minor: **{summary['minor']}**",
        f"- Reference font comparison: `{ref_label or 'none'}`",
        '',
        '| Glyph | Status | Med u | Hot% | G2 | G1 (max jump) | Kinks | Spikes | Infl | Off-2 | On-8% | Issues |',
        '| --- | --- | ---: | ---: | ---: | --- | ---: | ---: | ---: | ---: | ---: | --- |',
    ]
    for r in ranked:
        st = 'FAIL' if r['severity'] >= 100 else ('CHECK' if r['severity'] >= 20 else ('MINOR' if r['severity'] > 0 else 'CLEAN'))
        t = r['thickness']
        med = f"{t['median']:.1f}" if t else '-'
        hot = f"{t['hot_pct']:.1f}%" if t else '-'
        g1s = f"{r['g1']} ({r['max_g1_jump']:.2f})" if r['g1'] else '0'
        md.append(f"| `{r['glyph']}` | {st} | {med} | {hot} | {r['g2']} | {g1s} | {r['kinks']} | {len(r['spikes'])} | {len(r['inflections'])} | {r['off_2']} | {r['on_8_pct']}% | {'; '.join(r['issues'])} |")
    (out_dir / 'qa-set.md').write_text('\n'.join(md) + '\n')
    return report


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
        '- Prefer bounded delta edits (`transform_points`, `set_point`, `adjust_width`) over rewriting whole outlines when repairing existing glyphs.',
        '- Hard Tier 0 rules: 100% on the 2-unit grid, 0 kinks, 0 overlapping contours.',
        '- Default new structural coordinates, bevels (16 exposed / 8 tight), and advances to the 8-unit grid; use the 2-unit subgrid only for fine optical curve adjustments.',
        '- Use Runebender tools to inspect donors and verify your result: call MCP tools if available, '
        'or run `runebender agent call analyze_glyph --font sources/VirtuaGrotesk-Regular.ufo --args \'{"glyph":"..."}\'`, '
        '`runebender proof`, and `runebender thickness --json --reference 96 --out proofs/<glyph>-heat.png <path>` and read the rendered PNG.',
        '- Submit your finished drawing for each glyph using `propose_edits` (or write it cleanly into `sources/`).',
        '- Check every glyph with `analyze_glyph` (0 kinks, on 2-unit grid) and inspect a `proof` beside its donors before stopping.',
    ])
    # Append compact MOVE/LINE/CURVE donor codec for named donors (Section 05: low-token LLM reference)
    donor_names = []
    for case in cases:
        for dname in case.get('from', []):
            if dname not in donor_names:
                donor_names.append(dname)
    if donor_names:
        lines.extend(['', '## Compact donor outlines (MOVE/LINE/CURVE codec)', '', '```text'])
        for dname in donor_names:
            lines.append(glyph_codec(dst_ufo, dname))
            lines.append('')
        lines.append('```')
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

    tr = sub.add_parser('triage', help='Scan a master + script for Tier 0, thickness, curve, spacing, and composite issues')
    tr.add_argument('--master', default='Regular')
    tr.add_argument('--script', default='Latin', choices=['Latin', 'Arabic', 'Hebrew', 'Japanese', 'Symbol'])
    tr.add_argument('--out-dir', type=Path, default=OUTPUT_DIR / 'triage')

    cd = sub.add_parser('codec', help='Print compact MOVE/LINE/CURVE outline codec for glyphs')
    cd.add_argument('glyphs', nargs='+')
    cd.add_argument('--master', default='Regular')

    qa = sub.add_parser('qa-set', help='Deep CLI QA for a glyph set: G0/G1/G2 continuity, curvature comb, dyadic grid, and weight vs reference font')
    qa.add_argument('glyphs', nargs='+', help='Glyph names, or "a-z" / "A-Z"')
    qa.add_argument('--master', default='Regular')
    qa.add_argument('--ref-font', type=Path, help='Optional reference TTF for side-by-side normalized weight distribution')
    qa.add_argument('--out-dir', type=Path, default=OUTPUT_DIR / 'qa-set')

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
    if args.command == 'triage':
        data = triage_master(args.master, args.script, args.out_dir)
        print(json.dumps(data['summary'], indent=2))
        return 0
    if args.command == 'codec':
        ufo = project.load(ROOT).ufo(args.master)
        for name in args.glyphs:
            print(glyph_codec(ufo, name))
            print()
        return 0
    if args.command == 'qa-set':
        expanded = []
        for token in args.glyphs:
            if token == 'a-z':
                expanded.extend(list('abcdefghijklmnopqrstuvwxyz'))
            elif token == 'A-Z':
                expanded.extend(list('ABCDEFGHIJKLMNOPQRSTUVWXYZ'))
            else:
                expanded.append(token)
        rep = qa_glyph_set(expanded, args.master, args.out_dir, ref_font=args.ref_font)
        print(json.dumps(rep['summary'], indent=2))
        return 0
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
