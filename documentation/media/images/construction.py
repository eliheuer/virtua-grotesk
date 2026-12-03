# Setup: see documentation/media/README.md (Python, DesignBot and FFmpeg).
# From the repo root: python documentation/media/render.py images/construction square
"""Compare the silhouette and original cubic drawing of the Regular capital G."""
from fontTools.pens.pointPen import PointToSegmentPen
from layout import OutlinePen


def draw(sheet, job):
    outline = job.outline('G')
    if not outline or not outline['contours']:
        return 'the Regular source has no outlines for G'
    contours = outline['contours']
    on_curve = [point for contour in contours for point, kind in contour if kind]
    x_min, x_max = min(p[0] for p in on_curve), max(p[0] for p in on_curve)
    y_min, y_max = min(p[1] for p in on_curve), max(p[1] for p in on_curve)

    size = 1024 if sheet.cols >= 24 else 512
    scale = size / job.type.upm
    unit = sheet.grid['unit']
    sheet.page()
    sheet.header(job.family, 'G  /  U+0047', f'Regular  /  {sheet.size(size)}')

    footer = sheet.rows - (0.5 if size == 1024 else 1)
    top = sheet.y(0.75 if size == 1024 else 1)
    bottom = sheet.y(footer) - 2 * unit
    baseline = top + round(((bottom - top) + (y_max + y_min) * scale) / (2 * unit)) * unit
    for index, label in enumerate(('Silhouette', 'Bézier construction')):
        start = (index * sheet.cols) // 2
        end = ((index + 1) * sheet.cols) // 2
        width = sheet.x(end) - sheet.x(start)
        x = sheet.x(start) + round((width - (x_min + x_max) * scale) / (2 * unit)) * unit
        pen = OutlinePen({}, scale, x, baseline)
        points = PointToSegmentPen(pen)
        for contour in contours:
            points.beginPath()
            for point, kind in contour:
                points.addPoint(point, segmentType=kind)
            points.endPath()
        sheet.path(pen.commands, 'ink', stroke=2 if index else 0)
        if index:
            for contour in contours:
                for k, ((px, py), kind) in enumerate(contour):
                    cx, cy = x + px * scale, baseline - py * scale
                    if kind is None:
                        for neighbor in (contour[k - 1], contour[(k + 1) % len(contour)]):
                            (nx, ny), neighbor_kind = neighbor
                            if neighbor_kind:
                                sheet.line(cx, cy, x + nx * scale, baseline - ny * scale, 'secondary')
                        sheet.oval(cx - 4, cy - 4, 8, 8, 'accent')
                    else:
                        sheet.rect(cx - 4, cy - 4, 8, 8, 'accent')
        sheet.label(label, start, footer, drop=unit if size == 1024 else 2 * unit)
    sheet.rule(footer)
