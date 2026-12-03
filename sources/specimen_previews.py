"""Expose versioned specimen previews at the established local and packaged URLs."""
import filecmp
import json
from pathlib import Path
import shutil
import tomllib


def copy(source, target):
    target.parent.mkdir(parents=True, exist_ok=True)
    if not target.is_file() or not filecmp.cmp(source, target, shallow=False):
        shutil.copy2(source, target)


def main():
    media = Path('documentation/media')
    output = Path('output')
    formats = tomllib.loads((media/'formats.toml').read_text())
    for folder, kind in [('images','image'), ('videos','video'), ('carousels','carousel')]:
        for source in sorted((media/folder).glob('*.py')):
            name = source.stem
            for canvas in formats[name]['canvases']:
                stem = f'{name}_{canvas}'
                assets = sorted(p for p in source.parent.glob(stem + '*')
                                if p.suffix in {'.png','.mp4','.pdf'} and
                                (p.stem == stem or p.stem.removeprefix(stem+'_').isdigit()))
                if not assets:
                    continue
                target = output/'media'/folder/name
                files = []
                for asset in assets:
                    dest = target/('virtua-grotesk_'+asset.name)
                    copy(asset,dest)
                    files.append(dest.name)
                record = dict(format=name, kind=kind, canvas=canvas, family='Virtua Grotesk',
                              alt=formats[name].get('alt',''), files=files)
                (target/f'virtua-grotesk_{stem}.json').write_text(json.dumps(record,indent=2)+'\n')
    for film in (media/'x/animations').glob('*.mp4'):
        copy(film,output/'x'/film.name)
    copy(media/'x/001-007-preview.mp4',output/'media/001-007-preview.mp4')


if __name__ == '__main__':
    main()
