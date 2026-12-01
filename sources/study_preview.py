"""Assemble the seven finished landscape studies into the short review cut."""
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import tomllib


def main():
    config = tomllib.loads(Path('documentation/media/brand.toml').read_text())
    film = config['review']['animations']['study-preview']
    clips = [Path(name) for name in film['inputs'] if name.endswith('.mp4')]
    edits = [(0, 3.8), (0, 3.8), (.55, 2.25), (.15, 2.85), (.15, 2.9), (.75, 3.25), (.15, 3.5)]
    output = Path('output') / next(iter(film['editions']))
    missing = [str(path) for path in clips if not path.is_file()]
    if missing:
        raise SystemExit('Render the missing landscape studies first:\n' + '\n'.join(missing))
    label_font = next(Path(name) for name in film['inputs'] if name.endswith('.ttf'))
    if not label_font.is_file():
        raise SystemExit(f'Render {label_font} first for the study numbers.')
    encode = ['ffmpeg', '-nostdin', '-loglevel', 'error', '-y']
    with TemporaryDirectory(dir=output.parent) as folder:
        work = Path(folder)
        (work / 'label.ttf').symlink_to(label_font.resolve())
        parts = []
        for i, (clip, (start, duration)) in enumerate(zip(clips, edits, strict=True), 1):
            part = f'{i:03d}.mp4'
            vf = (f'scale=960:540:flags=lanczos,pad=960:576:0:0:color=0x121212,'
                  f'drawtext=fontfile=label.ttf:text={i:03d}:fontsize=21:fontcolor=white:x=16:y=546')
            subprocess.run([*encode, '-ss', str(start), '-i', str(clip.resolve()), '-t', str(duration),
                            '-vf', vf, '-an', '-c:v', 'libx264', '-crf', '19', '-pix_fmt', 'yuv420p', part],
                           cwd=work, check=True)
            parts.append(f"file '{part}'\n")
        (work / 'list.txt').write_text(''.join(parts))
        subprocess.run([*encode, '-f', 'concat', '-i', 'list.txt', '-c', 'copy', '-movflags',
                        '+faststart', 'preview.mp4'], cwd=work, check=True)
        (work / 'preview.mp4').replace(output)


if __name__ == '__main__':
    main()
