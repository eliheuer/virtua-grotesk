# Setup: see documentation/media/README.md (Python, DesignBot and FFmpeg).
# From the repo root: python documentation/media/render.py videos/type-reel landscape
"""A looping type specimen: contour, character matrix, script samples and signature."""


def draw(sheet, job):
    font = job.type
    letters = list(dict.fromkeys(g for g in [*job.glyphs, *job.family] if g.strip() and font.covers(g)))
    if not letters:
        return 'no display glyphs available'
    ink = (font.low + font.high) / 2
    module = sheet.grid['module']
    width = sheet.measure
    height = (sheet.rows - 2) * module

    def setting(text, box_width, box_height):
        for size in (1024, 512, 256, 128, 64, 32):
            advance, left, right = font.measure(text, ink, size=size)
            if (right - left) * size <= box_width and size <= box_height:
                return size
        return None

    def outline(text, size, cx, cy, color='ink', stroke=0):
        axes = font.axes(ink, size)
        _, left, right = font.measure(text, ink, size=size)
        x = cx - (left + right) * size / 2
        sheet.path(font.text_path(text, x, cy + font.cap * size / 2, size, axes, ()), color, stroke)

    samples = []
    for words in job.words.values():
        word = next((w for w in words if len(w) > 1 and font.covers(w) and setting(w, width, height)), None)
        if word:
            samples.append(word)
    samples = samples or letters
    cx, cy = sheet.x(sheet.cols / 2), sheet.y(sheet.rows / 2)
    for frame in range(256):
        sheet.page(1 / 30)
        sheet.header(job.family, job.url)
        if frame < 64:
            glyph = letters[(frame // 16) % len(letters)]
            size = setting(glyph, width * .85, height)
            if size:
                outline(glyph, size, cx, cy, 'accent', 2)
                if frame % 16 >= 5:
                    outline(glyph, size, cx, cy)
        elif frame < 128:
            columns = 6 if sheet.cols >= 20 else 3
            rows = 3
            tick = (frame - 64) // 4
            for i in range(rows * columns):
                glyph = letters[i % len(letters)]
                size = setting(glyph, width / columns * .85, height / rows)
                if size:
                    x = sheet.x((i % columns + .5) * sheet.cols / columns)
                    y = sheet.y(1 + (i // columns + .5) * (sheet.rows - 2) / rows)
                    active = i == tick % (columns * rows)
                    outline(glyph, size, x, y, 'accent' if active else 'ink', 0 if active else 2)
        elif frame < 208:
            beat = min(2, (frame - 128) // 24)
            word = samples[beat % len(samples)]
            size = setting(word, width * .94, height) or setting(word, width, height)
            if size:
                slide = max(0, 8 - (frame - 128 - beat * 24))
                outline(word, size, cx, cy + slide * 3)
        else:
            lines = job.family.split() or letters[:1]
            if not all(font.covers(line) for line in lines):
                lines = samples[:1]
            sizes = [setting(line, width, height / len(lines)) for line in lines]
            if all(sizes):
                size = min(sizes)
                for i, line in enumerate(lines):
                    outline(line, size, cx, cy + (i - (len(lines) - 1) / 2) * size)
        sheet.rect(sheet.x(0), sheet.y(sheet.rows), width * (frame + 1) / 256, 2, 'accent')
