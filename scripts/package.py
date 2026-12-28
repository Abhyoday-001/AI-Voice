"""Create a reviewable source/demo archive without credentials or runtime databases."""
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED
root=Path(__file__).resolve().parents[1]
output=root.parent/'shramii-voice-agent-deliverables.zip'
excluded={'.git','.venv','.pytest_cache','__pycache__','runtime','private-notes'}
with ZipFile(output,'w',ZIP_DEFLATED) as z:
    for p in sorted(root.rglob('*')):
        rel=p.relative_to(root)
        if not p.is_file() or any(x in excluded or x.endswith('.egg-info') for x in rel.parts):continue
        if str(rel).startswith('artifacts/final-') and p.suffix == '.txt': continue
        if str(rel) in {'demo/contact-sheet.jpg','demo/video-sample.png'}: continue
        if (p.name.startswith('.env') and p.name != '.env.example') or p.name.startswith('.keys-') or rel.parts[:2]==('demo','frames') or str(rel) in {'docs/assignment-requirements.txt','artifacts/langsmith-traces.json','artifacts/final-successful-and-failed-remote-traces.txt'}:continue
        z.write(p,Path(root.name)/rel)
with ZipFile(output) as z:
    assert z.testzip() is None
    assert not any('/.env'==name[-5:] or '/runtime/' in name or '/.venv/' in name for name in z.namelist())
    print(f'{output}\n{len(z.namelist())} files / {output.stat().st_size:,} bytes; archive CRC checks passed')
