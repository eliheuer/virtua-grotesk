# Setup: see documentation/media/README.md (Python, DesignBot and FFmpeg).
# From the repo root: python documentation/media/render.py images/nameplate square
"""Virtua Grotesk’s family name in the three scripts used in its X specimen."""

NAMES = (
    ('Latin', 'Virtua Grotesk'),
    ('Arabic', 'فيرتوا غروتيسك'),
    ('Hebrew', 'וירטואה גרוטסק'),
)


def draw(sheet, job):
    font = job.type
    if not all(font.covers(name) for _, name in NAMES):
        return 'the font cannot set all three family names'

    size = 128
    narrow = sheet.measure < max(font.measure(name, 400, size=size)[0] * size for _, name in NAMES)
    sheet.page()
    for index, (script, name) in enumerate(NAMES):
        row = index * sheet.rows // len(NAMES)
        end = (index + 1) * sheet.rows // len(NAMES)
        rtl = font.right_to_left(name)
        col, flush = (sheet.cols, 'right') if rtl else (0, 'left')
        sheet.rule(row)
        if narrow:
            # The Story safe area has room for one word across. Put its script
            # label at the opposite edge to leave both lines clear of the rules.
            sheet.label(script, 0 if rtl else sheet.cols, row,
                        flush='left' if rtl else 'right')
            if index == 0:
                sheet.label(f'Regular  /  {sheet.size(size)}', sheet.cols, row,
                            flush='right', drop=48)
            first, second = name.split()
            second_top = 128 if end - row == 4 else 176
            for text, drop in ((first, 16), (second, second_top)):
                sheet.text(text, col, row, size, 400, optical=True,
                           flush=flush, drop=drop, outline=True)
        else:
            sheet.label(script, 0, row)
            if index == 0:
                sheet.label(f'Regular  /  {sheet.size(size)}', sheet.cols, row, flush='right')
            top = row + (end - row - 1) // 2
            sheet.text(name, col, top, size, 400, optical=True, flush=flush, outline=True)
