# Setup: see documentation/media/README.md (Python, DesignBot and FFmpeg).
# From the repo root: python documentation/media/render.py videos/001 landscape
"""001. A weight specimen with a fixed baseline and a calibrated weight scale."""
from math import cos, pi


def draw(sheet, job):
    font = job.type
    left = sheet.x(0)
    right = sheet.x(sheet.cols)
    middle = (left + right) / 2
    center_y = sheet.y(sheet.rows * .47)
    rail = sheet.y(sheet.rows - 1)
    size = round(min(sheet.measure * 1.12, (rail - sheet.y(1)) * .98) / 8) * 8
    baseline = center_y + size * font.cap / 2
    for frame in range(180):
        half, tick = divmod(frame, 90)
        t = min(1, max(0, (tick - 18) / 58))
        phase = (1 - cos(pi * t)) / 2
        if half:
            phase = 1 - phase
        weight = round(font.low + phase * (font.high - font.low))
        sheet.page(1 / 30)
        sheet.label(job.family, 0, 0, color='ink')
        sheet.label('001', sheet.cols, 0, flush='right')
        _, lo, hi = font.measure('G', weight, size=size)
        path = font.text_path('G', middle - size * (lo + hi) / 2,
                              baseline, size, font.axes(weight, size), ())
        sheet.path(path, 'ink')
        sheet.line(left, rail, right, rail, 'secondary')
        for i in range(9):
            x = left + (right - left) * i / 8
            sheet.line(x, rail, x, rail + (14 if i % 4 == 0 else 7), 'secondary')
        marker = left + phase * (right - left)
        sheet.rect(marker - 3, rail - 15, 6, 30, 'accent')
        sheet.label('wght', 0, sheet.rows - 1, drop=24)
        sheet.label(str(weight), sheet.cols, sheet.rows - 1, flush='right', drop=24, color='ink')
