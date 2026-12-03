# Setup: see documentation/media/README.md (Python, DesignBot and FFmpeg).
# From the repo root: python documentation/media/render.py videos/006 landscape
"""006. A flatbed plotter follows the actual counters, then floods them with ink.

PREFERRED selects the subject; TRACE and FILL set the two beats in frames.
The visible nib, its rails and the revealed stroke all use one distance along
the outline. Disconnected contours are stroked independently.
"""
import bisect
import math

from fontTools.misc.bezierTools import splitCubicAtT

FRAMES = 128
TRACE = (24, 88)
FILL = (88, 112)
PREFERRED = "RgG"


def ease(frame, start, end):
    u = min(1, max(0, (frame - start) / (end - start)))
    return u * u * (3 - 2 * u)


def tracer(path):
    """Index a pen route by length. Retain the original cubic for rendering."""
    route = []
    total = 0
    for command in path:
        op, *args = command
        if op == 'M':
            start = previous = tuple(args)
            continue
        end = start if op == 'Z' else tuple(args[-2:])
        if op == 'C':
            a, b = tuple(args[:2]), tuple(args[2:4])
            distances = [0.]
            last = previous
            for step in range(1, 17):
                t = step / 16
                s = 1 - t
                pt = tuple(s**3 * p + 3*s*s*t*q + 3*s*t*t*r + t**3 * e
                           for p, q, r, e in zip(previous, a, b, end))
                distances.append(distances[-1] + math.dist(last, pt))
                last = pt
        else:
            distances = [0., math.dist(previous, end)]
        if distances[-1] > 0:
            route.append((total, previous, ('L', *end) if op == 'Z' else command, distances))
            total += distances[-1]
        previous = end
    return route, total


def visible_stroke(route, length):
    drawing = []
    head = None
    for start, p0, command, arc in route:
        if head != p0:
            drawing.append(('M', *p0))
        distance = max(0., length - start)
        if distance >= arc[-1]:
            drawing.append(command)
            head = command[-2:]
            continue
        k = max(1, bisect.bisect_left(arc, distance))
        fraction = (distance - arc[k-1]) / (arc[k] - arc[k-1])
        t = (k - 1 + fraction) / (len(arc) - 1)
        if command[0] == 'C':
            cubic = (p0, command[1:3], command[3:5], command[5:7])
            first = splitCubicAtT(*cubic, t)[0]
            head = tuple(first[-1])
            drawing.append(('C', *first[1], *first[2], *head))
        else:
            head = tuple(x + t*(y-x) for x, y in zip(p0, command[-2:]))
            drawing.append(('L', *head))
        break
    return drawing, head


def draw(sheet, job):
    font = job.type
    width, height = sheet.grid['width'], sheet.grid['height']
    module, unit = sheet.grid['module'], sheet.grid['unit']
    weight = min(max(500, font.low), font.high)
    wide = width > height
    choices = [*job.glyphs, *job.family]
    for char in [g for g in PREFERRED if g in choices] + choices:
        if not char.strip() or not font.covers(char) or any(c in font.avoid for c in char):
            continue
        for size in sorted(sheet.grid['sizes'], reverse=True):
            path = font.text_path(char, 0, 0, size, font.axes(weight, size), ())
            xs = [x for _, *coords in path for x in coords[::2]]
            ys = [y for _, *coords in path for y in coords[1::2]]
            if xs and ys and max(xs) > min(xs) and max(ys) > min(ys) and (
                max(xs) - min(xs) <= sheet.measure and max(ys) - min(ys) <= (sheet.rows - 1) * module
            ):
                break
        else:
            continue
        break
    else:
        return 'no drawable specimen character'

    cx = sheet.x(round(sheet.cols * (.58 if wide else .5)))
    cy = sheet.y(round(sheet.rows / 2))
    x = cx - (min(xs) + max(xs)) / 2
    y = cy - (min(ys) + max(ys)) / 2
    path = font.text_path(char, x, y, size, font.axes(weight, size), ())
    route, length = tracer(path)
    if not length:
        return 'the character has an empty outline'
    left, right, top, bottom = x + min(xs), x + max(xs), y + min(ys), y + max(ys)
    # Rails are deliberately subdued. The single bright nib carries the eye.
    base, ink = sheet.colors['ground'], sheet.colors['ink']
    sheet.colors['rail'] = tuple(round(a + .29*(b-a)) for a, b in zip(base, ink))
    for frame in range(FRAMES):
        sheet.page(1 / 30)
        sheet.rect(0, 0, width, height, 'ground')
        fill = 1 - ease(frame, 0, 24) + ease(frame, *FILL)
        fraction = ease(frame, *TRACE)
        if fill > 0:
            sheet.path(path, 'ink')
            if fill < 1:
                cut = top + fill * (bottom - top)
                sheet.rect(left - 1, cut, right - left + 2, bottom - cut + 1, 'ground')
        sheet.path(path, 'rail', 3)
        if TRACE[0] <= frame <= TRACE[1]:
            stroke, (px, py) = visible_stroke(route, fraction * length)
            sheet.line(0, py, width, py, 'rail', 2)
            sheet.line(px, 0, px, height, 'rail', 2)
            sheet.path(stroke, 'accent', 6)
            sheet.oval(px - unit, py - unit, 2 * unit, 2 * unit, 'ink')
        elif fill < 1:
            if frame > TRACE[1]:
                sheet.colors['drying'] = tuple(round(a + fill*(b-a)) for a, b in zip(sheet.colors['accent'], ink))
                sheet.path(path, 'drying', 6 - 4*fill)
            py = top + fill * (bottom - top)
            sheet.line(left - 2 * unit, py, right + 2 * unit, py, 'accent', 2)
        # Small L-shaped registration marks put the extreme points in context.
        for px, sx in [(left - 2*unit, 1), (right + 2*unit, -1)]:
            for py, sy in [(top - 2*unit, 1), (bottom + 2*unit, -1)]:
                sheet.line(px, py, px + sx*unit, py, 'secondary', 2)
                sheet.line(px, py, px, py + sy*unit, 'secondary', 2)
        sheet.label('006', 0, 0, drop=0)
        if font.covers(job.family) and font.measure(job.family, size=32)[0] * 32 <= sheet.measure:
            sheet.text(job.family, 0, sheet.rows - .5, 32, color='ink', optical=True)
