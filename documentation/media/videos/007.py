# Setup: see documentation/media/README.md (Python, DesignBot and FFmpeg).
# From the repo root: python documentation/media/render.py videos/007 landscape
"""007. An indexed type wheel and its enlarged readout.

The eight stops come from the family's display glyphs. Each turn spends
sixteen frames at rest and sixteen moving to the next detent.
"""

from math import cos, pi, sin, tau

STOPS = 8
FRAMES_PER_STOP = 32
HOLD = 16


def place(path, x, y, angle=0):
    """Move an outline centered at the origin into a station on the wheel."""
    c, s = cos(angle), sin(angle)
    result = []
    for command, *coords in path:
        points = iter(coords)
        out = [command]
        for px, py in zip(points, points):
            out.extend((x + px * c - py * s, y + px * s + py * c))
        result.append(tuple(out))
    return result


def centered(font, text, size, weight):
    path = font.text_path(text, 0, 0, size, font.axes(weight, size), ())
    xs = [x for command in path for x in command[1::2]]
    ys = [y for command in path for y in command[2::2]]
    if not xs:
        return [], 0, 0
    width, height = max(xs) - min(xs), max(ys) - min(ys)
    return place(path, -(min(xs) + max(xs)) / 2, -(min(ys) + max(ys)) / 2), width, height


def draw(sheet, job):
    font = job.type
    weight = max(font.low, min(600, font.high))
    candidates = dict.fromkeys([*job.glyphs, *'528&aeG', *job.family])
    glyphs = [g for g in candidates if len(g) == 1 and not g.isspace()
              and g not in font.avoid and font.covers(g) and min(centered(font, g, 64, weight)[1:]) > 0]
    if not glyphs:
        return 'no display glyphs for the wheel'
    glyphs = [glyphs[i % len(glyphs)] for i in range(STOPS)]

    w, h = sheet.grid['width'], sheet.grid['height']
    wide = w > h
    if wide:
        split = round(w * .54 / 8) * 8
        cx, cy, radius = split / 2, h / 2, min(split * .46, h * .43)
        readout = (split + 64, sheet.y(0), sheet.x(sheet.cols), sheet.y(sheet.rows))
        pointer = 0
    else:
        split = round(h * .44 / 8) * 8
        cx, cy = w / 2, (h + split) / 2
        radius = min(w * .46, (h - split) * .45)
        readout = (sheet.x(0), sheet.y(0), sheet.x(sheet.cols), split - 32)
        pointer = -pi / 2

    left, top, right, bottom = readout
    label_size = sheet.grid['label_size']
    name, name_width, _ = centered(font, job.family, label_size, weight) if font.covers(job.family) else ([], 0, 0)
    labels, small, large = {}, {}, {}
    # Reserve the top line for the font name and the Unicode of the actual stop.
    label_y = top + label_size / 2
    hi, lo = top + 48, bottom
    sample_size = 512
    strikes = {g: font.text_path(g, 0, 0, sample_size, font.axes(weight, sample_size), ())
               for g in glyphs}
    x_bounds = {}
    min_y, max_y = float('inf'), -float('inf')
    for glyph, strike in strikes.items():
        xs = [x for cmd in strike for x in cmd[1::2]]
        ys = [y for cmd in strike for y in cmd[2::2]]
        x_bounds[glyph] = (min(xs), max(xs))
        min_y, max_y = min(min_y, min(ys)), max(max_y, max(ys))
    # The readout is a fixed lens. An x-height, cap or descender keeps its
    # real relationship to a single baseline across every change of letter.
    zoom = min((right - left) / max(r - l for l, r in x_bounds.values()),
               (lo - hi) / (max_y - min_y)) * .91
    baseline = (hi + lo - (max_y + min_y) * zoom) / 2
    for glyph, strike in strikes.items():
        for size in (128, 64, 32):
            path, width, height = centered(font, glyph, size, weight)
            if max(width, height) <= radius * .35:
                break
        small[glyph] = path
        shift = (left + right - sum(x_bounds[glyph]) * zoom) / 2
        large[glyph] = [(cmd, *(value * zoom + (baseline if i % 2 else shift)
                                for i, value in enumerate(coords))) for cmd, *coords in strike]
        code = f'U+{ord(glyph):04X}'
        if font.covers(code):
            path, label_width, _ = centered(font, code, label_size, weight)
            if label_width + name_width + 24 <= right - left:
                labels[glyph] = place(path, right - label_width / 2, label_y)

    for frame in range(STOPS * FRAMES_PER_STOP):
        stop, tick = divmod(frame, FRAMES_PER_STOP)
        t = max(0, (tick - HOLD) / (FRAMES_PER_STOP - HOLD - 1))
        progress = t ** 3 * (10 + t * (-15 + 6 * t))
        current = glyphs[(stop + int(progress >= .5)) % STOPS]
        rotation = -(stop + progress) * tau / STOPS
        sheet.page(1 / 30)
        sheet.rect(0, 0, w, h, 'ink')
        if wide:
            sheet.rect(split, 0, w - split, h, 'accent')
        else:
            sheet.rect(0, 0, w, split, 'accent')
        sheet.oval(cx - radius, cy - radius, 2 * radius, 2 * radius, 'ground')
        for i in range(STOPS * 8):
            theta = pointer + rotation + tau * i / (STOPS * 8)
            c, s = cos(theta), sin(theta)
            inner = radius * (.86 if i % 8 == 0 else .928)
            sheet.line(cx + inner * c, cy + inner * s,
                       cx + radius * .966 * c, cy + radius * .966 * s, 'ink', 2)
        for i, glyph in enumerate(glyphs):
            angle = rotation + i * tau / STOPS
            theta = pointer + angle
            sheet.path(place(small[glyph], cx + radius * .70 * cos(theta),
                             cy + radius * .70 * sin(theta), angle), 'ink')
        # Fixed needle and central bearing. The entire printed scale turns below them.
        needle = [('M', -radius * .18, -4), ('L', radius * .46, -4),
                  ('L', radius * .55, 0), ('L', radius * .46, 4),
                  ('L', -radius * .18, 4), ('Z',)]
        sheet.path(place(needle, cx, cy, pointer), 'accent')
        sheet.oval(cx - 12, cy - 12, 24, 24, 'accent')
        sheet.oval(cx - 4, cy - 4, 8, 8, 'ground')
        if name and name_width <= right - left:
            sheet.path(place(name, left + name_width / 2, label_y), 'ground')
        if current in labels:
            sheet.path(labels[current], 'ground')
        sheet.path(large[current], 'ground')
