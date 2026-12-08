"""Apply the project layout rules, including the versioned specimen collection."""
from pathlib import Path
from fgtools import check_repository as checks

root = Path(__file__).resolve().parents[1]
files = checks.tracked(root)
# A local design may have several canvas sizes and numbered carousel pages.
def paired_asset(name):
    path = Path(name)
    if not name.startswith('documentation/media/'):
        return False
    if path.parent.name in {'images', 'videos', 'carousels'}:
        design = path.stem.split('_')[0]
        return path.suffix in {'.png', '.pdf', '.mp4'} and (root/path.with_name(design+'.rs')).is_file()
    if path.parent.name == 'animations' and path.suffix == '.mp4':
        return (root/path.with_name(path.stem.split('-grid')[0].split('-crt')[0]+'.rs')).is_file()
    return name == 'documentation/media/x/001-007-preview.mp4'

checks.OPTIONAL.extend(['EVALS.md', '.agents/skills/*/SKILL.md'])
checks.OPTIONAL.extend('documentation/media/'+name for name in (
    'README.md','editions.toml','Cargo.toml','Cargo.lock','specimens.rs','sheet.rs','stills.rs','VirtuaGrotesk.ttf','LICENSE','words.toml',
    'assets/*','images/*.rs','videos/*.rs','carousels/*.rs','canvases.toml','proof_fonts/*','x/study_preview.py'))
problems = checks.layout_problems(root,[f for f in files if not paired_asset(f)])
problems += checks.reference_problems(root, files) + checks.contents_problems(root, files)
for problem in problems:
    print(problem)
raise SystemExit(bool(problems))
