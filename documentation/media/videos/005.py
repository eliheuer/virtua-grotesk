# Setup: see documentation/media/README.md (Python, DesignBot and FFmpeg).
# From the repo root: python documentation/media/render.py videos/005 landscape
"""005. Stacked impressions of one letter rock from one side of the paper to the other.

The top impression is the actual font outline. SHEETS controls the number of
exposed edges, THROW their reach in modules. Color comes from the family.
"""
import math

FRAMES = 128
SHEETS = 12
THROW = 1.5
PREFERRED = "&agG"


def place(path, dx, dy):
    return [(op, *(v + (dy if i % 2 else dx) for i, v in enumerate(coords)))
            for op, *coords in path]


def draw(sheet, job):
    font = job.type
    choices = [*job.glyphs, *job.family]
    candidates = [g for g in PREFERRED if g in choices] + choices
    weight = min(max(500, font.low), font.high)
    wide = sheet.grid['width'] > sheet.grid['height']
    module = sheet.grid['module']
    width, height = sheet.grid['width'], sheet.grid['height']
    tall = height > 1.5 * width
    face_width = sheet.measure * (.60 if wide else .98)
    face_height = (sheet.rows - (1 if wide or tall else 3)) * module
    for char in candidates:
        if not char.strip() or not font.covers(char) or any(c in font.avoid for c in char):
            continue
        for size in sorted(sheet.grid['sizes'], reverse=True):
            path = font.text_path(char, 0, 0, size, font.axes(weight, size), ())
            xs = [x for _, *coords in path for x in coords[::2]]
            ys = [y for _, *coords in path for y in coords[1::2]]
            if not xs or not ys:
                continue
            if max(xs) - min(xs) <= face_width and max(ys) - min(ys) <= face_height:
                break
        else:
            continue
        break
    else:
        return 'no drawable specimen character'

    cx = sheet.x(round(sheet.cols * (.69 if wide else .50)))
    cy = sheet.y(round(sheet.rows * (.50 if wide else .40)))
    path = place(path, cx - (min(xs) + max(xs)) / 2, cy - (min(ys) + max(ys)) / 2)
    lines = [word for word in job.family.split() if font.covers(word)]
    if tall and font.covers(job.family):
        lines = [job.family]
    title_width = sheet.measure * (.37 if wide else 1)
    title_size = next((s for s in (128, 64, 32)
                       if all((font.measure(w, weight, size=s)[2] - font.measure(w, weight, size=s)[1]) * s
                              <= title_width for w in lines)), None)
    # Two rooted plates: the standing title and the rocking sculptural face.
    # Longer names can occupy one line at a smaller size.
    if title_size and len(lines) > 3:
        lines = [job.family] if font.covers(job.family) else []
        title_size = next((s for s in (64, 32) if font.measure(job.family, weight, size=s)[0] * s
                           <= title_width), None)
    for frame in range(FRAMES):
        phase = frame / FRAMES
        angle = 2 * math.pi * phase
        dx = THROW * module * math.cos(angle)
        dy = THROW * module * .65 * math.sin(angle)
        sheet.page(1 / 30)
        sheet.rect(0, 0, width, height, 'ink')
        for layer in range(SHEETS, -1, -1):
            z = layer / SHEETS - .5
            plate = place(path, dx * z, dy * z)
            sheet.path(plate, 'ground' if layer else 'accent')
            sheet.path(plate, 'ink' if layer else 'ground', stroke=2)
        if title_size and lines:
            for i, line in enumerate(lines):
                row = sheet.rows - (len(lines) - i) * title_size / module
                sheet.text(line, 0, row, title_size, weight, 'ground', optical=True)
        sheet.label('005', 0, 0, color='ground', drop=0)
