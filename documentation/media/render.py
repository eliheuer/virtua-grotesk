"""Render one local design, or all local designs, using DesignBot on PATH."""
import argparse
import runpy
import subprocess
import tempfile
import tomllib
from pathlib import Path
from types import SimpleNamespace

from fontTools.ttLib import TTFont
from fontTools.ufoLib import UFOReader
from fontTools.pens.recordingPen import RecordingPointPen
import layout

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
KINDS = ('images', 'carousels', 'videos')


def config(name):
    return tomllib.loads((HERE / name).read_text())


def outline_reader():
    glyphs = UFOReader(ROOT / 'sources/VirtuaGrotesk-Regular.ufo').getGlyphSet()
    names = {value: name for name, values in glyphs.getUnicodes().items() for value in values}

    def outline(char):
        name = names.get(ord(char))
        if not name:
            return None
        pen = RecordingPointPen()
        glyphs[name].drawPoints(pen)
        contours = []
        for op, args, _ in pen.value:
            if op == 'beginPath':
                contours.append([])
            elif op == 'addPoint':
                contours[-1].append((args[0], args[1]))
        return {'name': name, 'contours': contours}
    return outline


def make_job(path):
    brand = config('brand.toml')
    text = brand['text']
    with TTFont(path) as vf:
        family = vf['name'].getBestFamilyName()
        axis = next(a for a in vf['fvar'].axes if a.axisTag == 'wght')
        upm = vf['head'].unitsPerEm
        font = layout.Type(path, family, axis.minValue, axis.maxValue, upm,
                           vf['OS/2'].sCapHeight / upm, vf['OS/2'].sxHeight / upm,
                           vf['hhea'].descent / upm)
        facts = dict(version=f"{vf['head'].fontRevision:.3f}", glyphs=len(vf.getGlyphOrder()),
                     characters=len(font.characters), scripts=['Latin', 'Arabic', 'Hebrew'],
                     instances=sorted({i.coordinates['wght'] for i in vf['fvar'].instances}))
    font.avoid = set(''.join(text['avoid']))
    words = config('words.toml')
    words['Latin'] = text['words'] + words['Latin']
    return SimpleNamespace(type=font, brand=brand, family=family, facts=facts, words=words,
                           glyphs=text['glyphs'], designer=text['designer'], url=text['url'],
                           description=brand['text']['description'], outline=outline_reader())


def render(source, canvas, definition, job):
    job.format = definition
    colors = {k: tuple(bytes.fromhex(v.lstrip('#'))) for k,v in job.brand['colors'].items()}
    sheet = layout.Sheet(layout.lattice(config('canvases.toml')['canvas'][canvas], {}),
                         job.type, colors, source.stem)
    reason = runpy.run_path(str(source))['draw'](sheet, job)
    sheet.check()
    if reason or sheet.faults:
        raise SystemExit(reason or '\n'.join(sheet.faults))
    suffixes = {'images':['png'], 'carousels':['png','pdf'], 'videos':['mp4']}
    with tempfile.TemporaryDirectory(dir=source.parent, prefix=".render-") as folder:
        temp = Path(folder)
        for ext in suffixes[source.parent.name]:
            target = temp / f'{source.stem}_{canvas}.{ext}'
            plot = temp / 'drawing.plot'
            layout.plot([sheet], target, plot)
            subprocess.run(['designbot', HERE/'plotter.rs','--output',target,'--',f'plot={plot}'], check=True)
            if ext == 'mp4':
                encoded = temp/'sound.mp4'
                subprocess.run(['ffmpeg','-loglevel','error','-i',target,'-f','lavfi','-i',
                                'anullsrc=r=48000:cl=stereo','-shortest','-c:v','copy','-c:a','aac',
                                '-movflags','+faststart',encoded],check=True)
                encoded.replace(target)
        products = sorted(temp.glob(f'{source.stem}_{canvas}*'))
        if not products:
            raise SystemExit(f'No output for {source.stem} {canvas}')
        for product in products:
            product.replace(source.parent/product.name)
        if source.parent.name == 'carousels':
            names = {p.name for p in products}
            for old in source.parent.glob(f'{source.stem}_{canvas}_[0-9][0-9][0-9][0-9].png'):
                if old.name not in names:
                    old.unlink()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('design', nargs='*', help='e.g. videos/002, 002, or images')
    parser.add_argument('--canvas')
    parser.add_argument('--font', type=Path, default=HERE/'VirtuaGrotesk.ttf')
    args = parser.parse_args()
    names = args.design[:]
    if names and names[-1] in config('canvases.toml')['canvas'] and not args.canvas:
        args.canvas = names.pop()
    sources = [p for kind in KINDS for p in sorted((HERE/kind).glob('*.py'))]
    choices = lambda p: {p.stem,p.parent.name,f'{p.parent.name}/{p.stem}'}
    unknown = set(names) - set.union(*(choices(p) for p in sources))
    if unknown:
        parser.error(f'Unknown design: {sorted(unknown)}')
    jobs = [(p,c,d) for p in sources if not names or choices(p).intersection(names)
            for d in [config('formats.toml')[p.stem]] for c in d['canvases']
            if not args.canvas or c == args.canvas]
    if not jobs:
        parser.error('No matching canvas')
    job = make_job(args.font.resolve())
    for source, canvas, definition in jobs:
        render(source,canvas,definition,job)
