import re
from pathlib import Path

mods = set()
for p in Path('frontend/src').rglob('*.ts*'):
    txt = p.read_text(encoding='utf-8', errors='replace')
    for m in re.finditer(r'from\s+["\']([^./][^"\']*)["\']', txt):
        mods.add(m.group(1).split('/')[0])
    for m in re.finditer(r'import\s+["\']([^./][^"\']*)["\']', txt):
        mods.add(m.group(1).split('/')[0])

print('\n'.join(sorted(mods)))
