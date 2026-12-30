"""One-time read-only migration; build.py never calls this tool.
Only literal translations, CSS and allowlisted image bytes are imported.
Usage: python3 tools/import_design.py ORIGINAL_DIRECTORY [ORIGINAL_QR_PNG]
"""
import hashlib
import json
from pathlib import Path
import re
import shutil
import sys

root = Path(__file__).resolve().parents[1]
original = Path(sys.argv[1])
php = (original / 'home_page.php').read_text(encoding='utf-8-sig')
source = root / 'source'
(source / 'locales').mkdir(parents=True, exist_ok=True)
(source / 'assets').mkdir(exist_ok=True)
copy_literal = php.split('$copy = [', 1)[1].split('\n];', 1)[0]
for lang in ('ko', 'vi', 'en'):
    block = re.search(r"    '" + lang + r"' => \[(.*?)\n    \]", copy_literal, re.S).group(1)
    translations = dict(re.findall(r"        '([^']+)' => '([^']*)',", block))
    assert len(translations) == 54, (lang, len(translations))
    (source / 'locales' / (lang + '.json')).write_text(json.dumps(translations, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
css = re.search(r'<style>\s*\n(.*?)\n    </style>', php, re.S).group(1)
(source / 'assets/original.css').write_text(css + '\n', encoding='utf-8')
images = {}
for image in sorted((original / 'uploads').rglob('*')):
    if image.is_file() and image.suffix.lower() in ('.png', '.jpg', '.jpeg', '.webp', '.gif'):
        relative = image.relative_to(original / 'uploads')
        target = source / 'uploads' / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(image, target)
        images[relative.as_posix()] = hashlib.sha256(image.read_bytes()).hexdigest()
if len(sys.argv) > 2:
    qr = Path(sys.argv[2]).read_bytes()
    assert qr.startswith(b'\x89PNG\r\n\x1a\n')
    (source / 'assets/app-qr.png').write_bytes(qr)
manifest = {'home_page_sha256': hashlib.sha256(php.encode()).hexdigest(), 'translation_keys_per_language': 54, 'images': images, 'notes': 'Literal source copy and CSS preserved. Image filenames alone do not establish product/store metadata. No PHP copied.'}
(root / 'evidence/source-assets.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
print('Imported 3 literal locale dictionaries, original CSS,', len(images), 'images. No PHP or API configuration copied.')
