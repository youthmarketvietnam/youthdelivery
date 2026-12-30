"""Verify generated files over read-only loopback HTTP; write evidence only."""
from collections import Counter
from functools import partial
import hashlib
from html.parser import HTMLParser
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import threading
from urllib.parse import urljoin, urlsplit
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / 'dist'
PREFIX = '/youthmarket-promo-pages/'


class Handler(SimpleHTTPRequestHandler):
    def translate_path(self, path):
        if path.startswith(PREFIX):
            path = '/' + path[len(PREFIX):]
        return super().translate_path(path)

    def log_message(self, *_args):
        pass


class Links(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.links = []
        self.feed(html)

    def handle_starttag(self, _tag, attrs):
        for key, value in attrs:
            if key in ('href', 'src') and value and not urlsplit(value).scheme and not value.startswith('//'):
                self.links.append(value)


def verify():
    assert (DIST / 'index.html').is_file(), 'Build dist first'
    files = sorted(p for p in DIST.rglob('*') if p.is_file())
    forbidden = [str(p.relative_to(DIST)) for p in files if p.suffix.lower() not in ('.html', '.css', '.js', '.png', '.jpg', '.jpeg', '.webp', '.gif', '.txt', '.xml') and p.name != '.nojekyll']
    assert not forbidden, forbidden
    assert not (DIST / 'CNAME').exists()
    results = []
    server = ThreadingHTTPServer(('127.0.0.1', 0), partial(Handler, directory=str(DIST)))
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        base = 'http://127.0.0.1:' + str(server.server_port)
        for mount in ('/', PREFIX):
            for page in ('', 'ko/', 'vi/', 'en/'):
                url = base + mount + page
                with urlopen(url, timeout=10) as response:
                    assert response.status == 200
                    assert 'text/html' in response.headers['Content-Type']
                    html = response.read().decode('utf-8')
                checked = set()
                for href in Links(html).links:
                    target = urljoin(url, href).split('#', 1)[0]
                    if target in checked:
                        continue
                    with urlopen(target, timeout=10) as response:
                        assert response.status == 200, target
                    checked.add(target)
                results.append({'mount': mount, 'page': page or 'index', 'status': 200, 'checked_local_targets': len(checked)})
    finally:
        server.shutdown()
        thread.join()
        server.server_close()
    inventory = {'index_exists': True, 'files': len(files), 'by_suffix': dict(Counter(p.suffix or p.name for p in files)), 'php_env_config_backup_files': forbidden, 'cname': False, 'http_checks': results, 'sha256': {p.relative_to(DIST).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in files}}
    (ROOT / 'evidence/artifact-inventory.json').write_text(json.dumps(inventory, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
    print(json.dumps({key: value for key, value in inventory.items() if key != 'sha256'}, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    verify()
