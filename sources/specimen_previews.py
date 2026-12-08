"""Expose versioned specimen previews at the established local and packaged URLs."""
import filecmp
import json
from pathlib import Path
import shutil
import tomllib
import sys
from unittest.mock import patch


def copy(source, target):
    target.parent.mkdir(parents=True, exist_ok=True)
    if not target.is_file() or not filecmp.cmp(source, target, shallow=False):
        shutil.copy2(source, target)


def main():
    media = Path('documentation/media')
    output = Path('output')
    formats = tomllib.loads((media/'editions.toml').read_text())
    for folder, kind in [('images','image'), ('videos','video'), ('carousels','carousel')]:
        for source in sorted((media/folder).glob('*.rs')):
            name = source.stem
            info = {'canvases': ['square', 'grid-view']} if kind == 'image' else formats[name]
            for canvas in info['canvases']:
                stem = f'{name}_{canvas}'
                if kind == 'image':
                    stem = name if canvas == 'square' else f'{name}-grid'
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
                              alt=info.get('alt',''), files=files)
                (target/f'virtua-grotesk_{name}_{canvas}.json').write_text(json.dumps(record,indent=2)+'\n')
    for film in (media/'x/animations').glob('*.mp4'):
        copy(film,output/'x'/film.name)
    copy(media/'x/001-007-preview.mp4',output/'media/001-007-preview.mp4')


def review(command, args):
    # fgtools discovers Python layouts for its print books. The review page
    # also needs the metadata of our Rust layouts, without importing them.
    from fgtools import media, review_index, site
    standard_brand = media.load_brand
    standard_canvases = media.canvases

    def catalog(layout):
        brand = standard_brand(layout)
        folder = layout.root / 'documentation/media'
        editions = tomllib.loads((folder / 'editions.toml').read_text())
        for group, kind in media.FOLDERS.items():
            for source in (folder / group).glob('*.rs'):
                name = source.stem
                origin = 'override' if name in brand['format'] else 'family'
                info = {'canvases': ['square', 'grid-view']} if group == 'images' else editions[name]
                brand['format'][name] = dict(info, folder=group, kind=kind,
                                             script=source, own=True, origin=origin)
        return brand

    def canvases():
        sizes = standard_canvases()
        return {**sizes, 'grid-view': sizes['square']}

    with patch.object(media, 'load_brand', catalog), patch.object(media, 'canvases', canvases):
        return {'index': review_index, 'site': site}[command].main(args)


if __name__ == '__main__':
    if sys.argv[1:]:
        raise SystemExit(review(sys.argv[1], sys.argv[2:]))
    main()
