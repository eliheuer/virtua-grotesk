# Setup: see documentation/media/README.md (Python, DesignBot and FFmpeg).
# From the repo root: python documentation/media/render.py videos/004 landscape
"""004. A mechanical counter with a ten-position register."""

from itertools import accumulate


# The extra eight frames on zero and five give each half-turn a downbeat.
DWELLS = (32, 24, 24, 24, 24) * 2
TRAVEL = 16
FPS = 30


def draw(sheet, job):
    font = job.type
    sets = ('0123456789', '٠١٢٣٤٥٦٧٨٩', '۰۱۲۳۴۵۶۷۸۹', '०१२३४५६७८९')
    digits = next((string for string in sets if font.covers(string)), None)
    if not digits:
        return 'the counter needs a complete set of ten figures'
    weight = font.high
    width, height = sheet.grid['width'], sheet.grid['height']
    wide = width > height
    unit = sheet.grid['module']
    x0, x1 = sheet.x(0), sheet.x(sheet.cols)
    y0, y1 = sheet.y(0), sheet.y(sheet.rows)
    if wide:
        edge = sheet.x(round(sheet.cols * .57))
        hero = (x0, y0 + unit / 2, edge - unit / 2, y1 - unit / 2)
        register = (edge + unit / 2, y0 + 2 * unit, x1, y1 - unit)
        label_x = edge + unit / 2
        columns, rows = 2, 5
    else:
        edge = sheet.y(round(sheet.rows * .73))
        hero = (x0, y0 + unit / 2, x1, edge)
        register = (x0, edge + unit / 2, x1, y1 - unit / 2)
        label_x = x0
        columns, rows = 5, 2

    hx0, hy0, hx1, hy1 = hero
    rx0, ry0, rx1, ry1 = register
    cell_w, cell_h = (rx1 - rx0) / columns, (ry1 - ry0) / rows
    # Run around the perimeter so that the step from nine to zero is one mechanical click.
    if wide:
        cells = [(0, i) for i in range(5)] + [(1, i) for i in reversed(range(5))]
    else:
        cells = [(i, 0) for i in range(5)] + [(i, 1) for i in reversed(range(5))]

    def strikes(w, h):
        for size in sorted(sheet.grid['sizes'], reverse=True):
            shapes = {}
            for digit in digits:
                path = font.text_path(digit, 0, 0, size, font.axes(weight, size), ('tnum',))
                xs = [x for _, *coords in path for x in coords[::2]]
                ys = [y for _, *coords in path for y in coords[1::2]]
                if not xs or max(xs) - min(xs) > w or max(ys) - min(ys) > h:
                    break
                shapes[digit] = (path, (min(xs) + max(xs)) / 2)
            else:
                return size, shapes
        return None

    large = strikes(hx1 - hx0, hy1 - hy0)
    small = strikes(cell_w * .8, cell_h * .75)
    if not large or not small:
        return 'no figures fit the counter'

    def print_figure(setting, digit, cx, cy, color):
        size, shapes = setting
        path, cx_ink = shapes[digit]
        dx, dy = cx - cx_ink, cy + size * font.cap / 2
        sheet.path([(verb, *(v + (dx, dy)[j % 2] for j, v in enumerate(coords)))
                    for verb, *coords in path], color)

    # At rest the adjacent strike sits just beyond the aperture.
    ink_radius = max(abs(y + large[0] * font.cap / 2)
                     for path, _ in large[1].values() for _, *coords in path for y in coords[1::2])
    distance = (hy1 - hy0) / 2 + ink_radius + 1
    stops = list(accumulate(DWELLS))
    for frame in range(stops[-1]):
        sheet.page(1 / FPS)
        sheet.rect(0, 0, width, height, 'ink')
        pos = next(i for i, stop in enumerate(stops) if frame < stop)
        nxt = (pos + 1) % 10
        t = max(0, min(1, (frame - (stops[pos] - TRAVEL)) / (TRAVEL - 1)))
        travel = t * t * t * (10 + t * (-15 + 6 * t))
        cx, cy = (hx0 + hx1) / 2, (hy0 + hy1) / 2
        if t < 1:
            print_figure(large, digits[pos], cx, cy - distance * travel, 'ground')
        if t > 0:
            print_figure(large, digits[nxt], cx, cy + distance * (1 - travel), 'ground')

        # The two fixed tack bars conceal the turning drum at the chamber edges.
        sheet.rect(0, 0, width, hy0, 'ink')
        sheet.rect(0, hy1, width, height - hy1, 'ink')
        if wide:
            sheet.rect(edge, 0, width - edge, height, 'ground')
        else:
            sheet.rect(0, edge, width, height - edge, 'ground')
        column, row = cells[pos]
        next_column, next_row = cells[nxt]
        px = rx0 + (column + (next_column - column) * travel) * cell_w
        py = ry0 + (row + (next_row - row) * travel) * cell_h
        sheet.rect(px, py, cell_w, cell_h, 'accent')
        for i, (column, row) in enumerate(cells):
            x, y = rx0 + (column + .5) * cell_w, ry0 + (row + .5) * cell_h
            color = 'ground' if px <= x < px + cell_w and py <= y < py + cell_h else 'ink'
            print_figure(small, digits[i], x, y, color)
        sheet.label(job.family, 0, 0, 'ground', drop=0)
        footer = f'{large[0]} / {small[0]} px   {weight:g}'
        caption_row = 0 if wide else sheet.rows - .375
        sheet.label(footer, (label_x - x0) / unit, caption_row, 'ink', drop=0)
        sheet.label('004', sheet.cols, caption_row, 'ink', flush='right', drop=0)
