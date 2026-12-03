# Setup: see documentation/media/README.md (Python, DesignBot and FFmpeg).
# From the repo root: python documentation/media/render.py videos/003 landscape
"""003. Case pairs exchange places in eight horizontal strips."""

import pathops

from layout import OutlinePen


STRIPS = 8
HOLD = 32
BEAT = 64
FPS = 30


def sliced(path, left, right, top, bottom):
    shape = pathops.Path()
    operations = {'M': shape.moveTo, 'L': shape.lineTo, 'C': shape.cubicTo, 'Z': shape.close}
    for verb, *coords in path:
        operations[verb](*coords)
    bands = []
    for i in range(STRIPS):
        y0 = top + (bottom - top) * i / STRIPS
        y1 = top + (bottom - top) * (i + 1) / STRIPS
        mask = pathops.Path()
        mask.moveTo(left, y0)
        mask.lineTo(right, y0)
        mask.lineTo(right, y1)
        mask.lineTo(left, y1)
        mask.close()
        band = pathops.op(shape, mask, pathops.PathOp.INTERSECTION)
        pen = OutlinePen(None, 1, 0, 0)
        band.draw(pen)
        # The pen goes from font to screen coordinates; the mask is already in screen coordinates.
        bands.append([(verb, *(v if j % 2 == 0 else -v for j, v in enumerate(coords)))
                      for verb, *coords in pen.commands])
    return bands


def draw(sheet, job):
    font = job.type
    initials = [word[0] for word in job.family.split()] + list(job.glyphs)
    pairs = []
    for initial in initials:
        first, second = initial.upper(), initial.lower()
        pair = (first, second) if first != second and font.covers(first + second) else (initial,)
        if pair not in pairs and all(font.covers(s) and not font.avoid.intersection(s) for s in pair):
            pairs.append(pair)
        if len(pairs) == 2:
            break
    if not pairs:
        return 'no display glyphs available'
    pairs = (pairs * 2)[:2]
    wide = sheet.grid['width'] > sheet.grid['height']
    weight = font.high
    margin = sheet.grid['module']
    cx = sheet.x(sheet.cols / 2)
    top, bottom = sheet.y(.5), sheet.y(sheet.rows - .5)
    width = sheet.measure
    arrangements = pairs
    for size in sorted(sheet.grid['sizes'], reverse=True):
        designs = []
        for lines in arrangements:
            paths = [font.text_path(line, 0, 0, size, font.axes(weight, size), ()) for line in lines]
            cell_width = width / len(lines) if wide else width
            line_height = bottom - top if wide else (bottom - top) / len(lines)
            combined = []
            for row, path in enumerate(paths):
                xs = [x for _, *coords in path for x in coords[::2]]
                ys = [y for _, *coords in path for y in coords[1::2]]
                if not xs or max(xs) - min(xs) > cell_width - margin / 8 or max(ys) - min(ys) > line_height - margin / 8:
                    break
                x = sheet.x(0) + (row + .5) * cell_width if wide else cx
                y = (top + bottom) / 2 if wide else top + (row + .5) * line_height
                dx, dy = x - (min(xs) + max(xs)) / 2, y - (min(ys) + max(ys)) / 2
                combined.extend((verb, *(v + (dx, dy)[j % 2] for j, v in enumerate(coords)))
                                for verb, *coords in path)
            else:
                designs.append(combined)
        if len(designs) == 2:
            break
    else:
        return 'no setting fits the canvas'

    left, right = sheet.x(0) - 1, sheet.x(sheet.cols) + 1
    # Clip at the shared ink bounds so even narrow lowercase designs receive several strips.
    ys = [v for path in designs for _, *coords in path for v in coords[1::2]]
    bands = [sliced(path, left, right, min(ys) - 1, max(ys) + 1) for path in designs]
    colors = ['ink', 'accent']
    for frame in range(2 * BEAT):
        sheet.page(1 / FPS)
        sheet.rect(0, 0, sheet.grid['width'], sheet.grid['height'], 'ground')
        sheet.label(job.family, 0, 0, 'ink')
        sheet.label('003', sheet.cols, 0, 'ink', flush='right')
        sheet.rule(sheet.rows, color='secondary')
        sheet.label(f'{size} px / {weight:g}', 0, sheet.rows - .5, 'ink', drop=0)
        current, beat = divmod(frame, BEAT)
        if beat < HOLD:
            sheet.path(designs[current], colors[current])
            continue
        direction = 1 if current == 0 else -1
        for i in range(STRIPS):
            delay = 2 * (i if current == 0 else STRIPS - 1 - i)
            t = min(1, max(0, (beat - HOLD - delay) / (BEAT - HOLD - 2 * (STRIPS - 1) - 1)))
            t = t ** 3 * (10 - 15 * t + 6 * t * t)
            for index, offset in ((current, -t), (1 - current, 1 - t)):
                if abs(offset) == 1 or not bands[index][i]:
                    continue
                dx = direction * sheet.grid['width'] * offset
                shifted = [(verb, *(v + dx if j % 2 == 0 else v for j, v in enumerate(coords)))
                           for verb, *coords in bands[index][i]]
                sheet.path(shifted, colors[index])
