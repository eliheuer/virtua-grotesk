# Setup: see documentation/media/README.md (Python, DesignBot and FFmpeg).
# From the repo root: python documentation/media/render.py videos/002 landscape
"""002. A three-band broadside: four ideas move between scripts.

Change PLATES to edit all the copy. Each row is a separately shaped word.
Latin-only families use the three English parts of the same composition.
"""


# Latin, Arabic and Hebrew settings of each concept; two Latin companion words.
PLATES = (
    ('Form', 'شكل', 'צורה', 'Contour', 'Shape'),
    ('Line', 'خط', 'קו', 'Stroke', 'Trace'),
    ('Space', 'فراغ', 'חלל', 'Counter', 'Interval'),
    ('Rhythm', 'إيقاع', 'קצב', 'Tempo', 'Repeat'),
)


def ease(value):
    value = min(1, max(0, value))
    return value ** 3 * (value * (value * 6 - 15) + 10)


def draw(sheet, job):
    font = job.type
    weight = max(font.low, min(650, font.high))
    width, height = sheet.grid['width'], sheet.grid['height']
    left, right = sheet.x(0), sheet.x(sheet.cols)
    live_top, live_bottom = sheet.y(0), sheet.y(sheet.rows)
    band = (live_bottom - live_top) / 3
    papers, inks = ('ink', 'accent', 'ground'), ('ground', 'ground', 'ink')
    words = []
    copy = job.format.get('plates', PLATES)
    if not isinstance(copy, (list, tuple)) or not copy or any(
            not isinstance(plate, (list, tuple)) or len(plate) != 5 or
            not all(isinstance(word, str) and word.strip() for word in plate) for plate in copy):
        raise ValueError('002: each plate needs Latin, Arabic, Hebrew and two fallback words')
    for latin, arabic, hebrew, second, third in copy:
        runs = []
        for row, (word, fallback) in enumerate(((latin, latin), (arabic, second), (hebrew, third))):
            # Keep an authentic script where available. Limited / early builds
            # use a covered brand word or glyph when an English phrase is absent.
            candidates = dict.fromkeys((word, fallback, *job.words.get('Latin', []), *job.glyphs))
            for text in candidates:
                if font.covers(text) and not font.avoid.intersection(text):
                    break
            else:
                return 'the font has no broadside text'
            runs.append(text)
        words.append(runs)

    # Set the whole edition on one body. Long words, dots and descenders
    # participate in the fit once, before the first frame.
    for size in range(512, 23, -8):
        settings = {}
        for text in dict.fromkeys(text for plate in words for text in plate):
            commands = font.text_path(text, 0, 0, size, font.axes(weight, size), ())
            xs = [x for cmd in commands for x in cmd[1::2]]
            ys = [y for cmd in commands for y in cmd[2::2]]
            if not xs or max(xs)-min(xs) > sheet.measure or max(ys)-min(ys) > band * .82:
                break
            settings[text] = commands, min(xs), max(xs), min(ys), max(ys)
        else:
            break
    else:
        return 'the broadside text exceeds the safe area'

    plates = []
    for words_on_plate in words:
        runs = []
        for row, text in enumerate(words_on_plate):
            commands, xmin, xmax, ymin, ymax = settings[text]
            rtl = font.right_to_left(text)
            x = right - xmax if rtl else left - xmin
            y = live_top + band * (row + .5) - (ymin + ymax) / 2
            positioned = [(op, *(n + (y if i % 2 else x) for i, n in enumerate(coords)))
                          for op, *coords in commands]
            runs.append((positioned, rtl))
        plates.append(runs)

    # Let paper run all the way to the physical edges of the screen. Only
    # the words obey the live area so the vertical edition survives app chrome.
    cuts = (0, live_top + band, live_top + band * 2, height)
    for frame in range(len(plates) * 64):
        sheet.page(1 / 30)
        plate, tick = divmod(frame, 64)
        for row in range(3):
            sheet.rect(0, cuts[row], width, cuts[row + 1] - cuts[row], papers[row])
            current, rtl = plates[plate][row]
            upcoming, _ = plates[(plate + 1) % len(plates)][row]
            phase = ease((tick - 24 - row * 4) / 28)
            # A printing carriage passes the page in its reading direction.
            # The middle carriage counters the others in the Latin edition.
            direction = 1 if rtl or row == 1 else -1
            for commands, shift in ((current, direction * width * phase),
                                    (upcoming, direction * width * (phase - 1))):
                if abs(shift) >= width:
                    continue
                translated = [(op, *(n if i % 2 else n + shift for i, n in enumerate(coords)))
                              for op, *coords in commands]
                sheet.path(translated, inks[row])
