"""Portable, offline acceptance tests. All temporary output stays in this project."""
import importlib.util
import json
from pathlib import Path
import shutil
import unittest

from html.parser import HTMLParser
from urllib.parse import unquote, urljoin, urlsplit

ROOT = Path(__file__).resolve().parents[1]


class Document(HTMLParser):
    def __init__(self, html):
        super().__init__()
        self.elements = []
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        self.elements.append((tag, dict(attrs)))


class StaticSiteTests(unittest.TestCase):
    def setUp(self):
        self.out = ROOT / '.test-output' / self._testMethodName
        if self.out.exists():
            shutil.rmtree(self.out)

    def builder(self):
        path = ROOT / 'build.py'
        self.assertTrue(path.is_file(), 'A self-contained stdlib static builder is required')
        spec = importlib.util.spec_from_file_location('site_builder', path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    def build(self, **kwargs):
        self.builder().build(output=self.out, **kwargs)
        return (self.out / 'index.html').read_text(encoding='utf-8')

    def test_korean_entry_is_real_static_html(self):
        html = self.build()
        self.assertIn('<html lang="ko">', html)
        self.assertIn('호치민 한인마트 청년마켓', html)
        self.assertNotIn('<?php', html)
        self.assertTrue((self.out / 'ko/index.html').is_file())

    def test_original_design_translations_and_images_are_preserved(self):
        self.build()
        headings = {'ko': '호치민 한인마트 청년마켓', 'vi': 'Siêu thị Hàn Quốc tại Quận 7, TP.HCM', 'en': 'Korean Mart in Ho Chi Minh City'}
        for lang, heading in headings.items():
            html = (self.out / lang / 'index.html').read_text(encoding='utf-8')
            self.assertIn(f'<html lang="{lang}">', html)
            self.assertIn(heading, html)
            locale_path = ROOT / 'source/locales' / (lang + '.json')
            self.assertTrue(locale_path.is_file(), 'Original translation source is missing')
            locale = json.loads(locale_path.read_text(encoding='utf-8'))
            for key in ('lead', 'about_title', 'about_body', 'about_point_1', 'products_subtitle', 'footer_todo'):
                self.assertIn(locale[key], html)
            for section in ('home', 'hot-items', 'stores', 'notice', 'partner'):
                self.assertIn(f'id="{section}"', html)
        css = (self.out / 'assets/original.css').read_text(encoding='utf-8')
        self.assertIn('--brand: #24a9e1', css)
        self.assertIn('padding: 76px 0 48px', css)
        import hashlib
        manifest = json.loads((ROOT / 'evidence/source-assets.json').read_text(encoding='utf-8'))
        self.assertEqual(len(manifest['images']), 22)
        for name, checksum in manifest['images'].items():
            self.assertEqual(hashlib.sha256((self.out / 'uploads' / name).read_bytes()).hexdigest(), checksum)

    def test_banner_slideshow_controls_only_appear_for_multiple_images(self):
        image = 'uploads/banners/1775113195.jpg'
        banner = {'image': image, 'alt': 'Banner image'}
        for count in (0, 1, 2):
            with self.subTest(count=count):
                page = self.build(synced_content={'banners': [banner] * count})
                elements = Document(page).elements
                controls = {attrs['id']: attrs for _, attrs in elements if attrs.get('id', '').startswith('banner')}
                self.assertEqual('bannerControls' in controls, count > 1)
                self.assertEqual('bannerSlides' in controls, count > 0)
                if count > 1:
                    self.assertIn('hidden', controls['bannerControls'])
                    self.assertEqual(controls['bannerNext']['aria-controls'], 'bannerSlides')
                    images = [attrs for tag, attrs in elements if tag == 'img' and attrs.get('src') == image]
                    self.assertNotIn('loading', images[0])
                    self.assertEqual(images[1]['loading'], 'lazy')

    def test_relative_links_work_at_root_and_project_path_without_javascript(self):
        self.build()
        for mount in ('/', '/youthmarket-promo-pages/'):
            for page in ('index.html', 'ko/index.html', 'vi/index.html', 'en/index.html'):
                html = (self.out / page).read_text(encoding='utf-8')
                doc = Document(html)
                switches = [a for tag, a in doc.elements if tag == 'a' and 'lang-link' in a.get('class', '')]
                self.assertEqual({a.get('hreflang') for a in switches}, {'ko', 'vi', 'en'})
                ids = {a['id'] for _, a in doc.elements if 'id' in a}
                for _, attrs in doc.elements:
                    for key in ('src', 'href'):
                        href = attrs.get(key)
                        if not href or urlsplit(href).scheme or href.startswith('//'):
                            continue
                        self.assertFalse(href.startswith('/'), href)
                        resolved = urlsplit(urljoin('https://preview.invalid' + mount + page, href))
                        self.assertTrue(resolved.path.startswith(mount), (mount, href))
                        target = self.out / unquote(resolved.path[len(mount):])
                        if target.is_dir():
                            target = target / 'index.html'
                        self.assertTrue(target.is_file(), (page, href))
                        if href.startswith('#'):
                            self.assertIn(resolved.fragment, ids)
                self.assertNotIn('class="collapse navbar-collapse"', html)
                self.assertIn('<h1', html)

    def test_unprovided_dynamic_data_has_honest_empty_states(self):
        self.build()
        content_path = ROOT / 'source/content.json'
        self.assertTrue(content_path.is_file(), 'Operators need an editable static content file')
        content = json.loads(content_path.read_text(encoding='utf-8'))
        for field in ('banners', 'new_products', 'promotions', 'reviews'):
            self.assertEqual(content[field], [])
        for lang in ('ko', 'vi', 'en'):
            html = (self.out / lang / 'index.html').read_text(encoding='utf-8')
            t = json.loads((ROOT / 'source/locales' / (lang + '.json')).read_text(encoding='utf-8'))
            for key in ('banner_empty', 'products_empty', 'notice_empty', 'reviews_empty'):
                self.assertIn(t[key], html)
            self.assertNotIn('API responded successfully', html)
            self.assertNotIn('new_products 데이터', html)
            self.assertNotIn('0 VND', html)
            self.assertNotIn('review-stars', html)
            self.assertNotIn('fetch(', html)
    def fixture_source(self):
        source = ROOT / '.test-output' / (self._testMethodName + '-source')
        if source.exists():
            shutil.rmtree(source)
        shutil.copytree(ROOT / 'source', source)
        return source

    def change_json(self, source, filename, change):
        path = source / filename
        data = json.loads(path.read_text(encoding='utf-8'))
        change(data)
        path.write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')

    def test_inquiry_is_disabled_until_valid_google_form_is_configured(self):
        source = self.fixture_source()
        self.change_json(source, 'settings.json', lambda d: d.update(contact_form_url=''))
        html = self.build(source=source)
        self.assertTrue(any(tag == 'button' and a.get('id') == 'inquiryButton' and 'disabled' in a for tag, a in Document(html).elements), 'No destination must mean disabled, not fake submission')
        pending = {'ko': '문의 양식 준비 중입니다.', 'en': 'The inquiry form is being prepared.', 'vi': 'Biểu mẫu liên hệ đang được chuẩn bị.'}
        for lang, message in pending.items():
            text = (self.out / lang / 'index.html').read_text(encoding='utf-8')
            self.assertIn(message, text)
            self.assertNotIn('<form', text)
            self.assertNotIn('<textarea', text)
            self.assertNotIn('type="submit"', text)
        for url in ('https://forms.gle/ApprovedForm', 'https://docs.google.com/forms/d/e/ApprovedForm/viewform?usp=sharing'):
            self.change_json(source, 'settings.json', lambda d: d.update(contact_form_url=url))
            text = self.build(source=source)
            elements = Document(text).elements
            link = next(a for tag, a in elements if a.get('id') == 'inquiryButton')
            self.assertEqual(link['href'], url)
            self.assertEqual(link['target'], '_blank')
            self.assertIn('noopener', link['rel'])
            frames = [a for tag, a in elements if tag == 'iframe' and a.get('id') == 'inquiryForm']
            if url.startswith('https://docs.google.com'):
                self.assertEqual(len(frames), 1)
                self.assertEqual(frames[0]['src'], 'https://docs.google.com/forms/d/e/ApprovedForm/viewform?embedded=true')
                self.assertTrue(frames[0]['title'])
            else:
                self.assertEqual(frames, [])
        for url in ('http://forms.gle/a', 'javascript:alert(1)', 'https://forms.gle.evil.invalid/a', 'https://docs.google.com/document/d/a', 'https://user@forms.gle/a', '//forms.gle/a', 'https://forms.gle/', 'https://forms.gle:444/a', 'https://docs.google.com/forms/../document/a', 'https://forms.gle/a\n'):
            with self.subTest(url=url):
                self.change_json(source, 'settings.json', lambda d: d.update(contact_form_url=url))
                with self.assertRaises(ValueError):
                    self.build(source=source)

    def test_app_link_uses_only_supplied_destination_and_matching_local_qr(self):
        html = self.build()
        anchors = [a for tag, a in Document(html).elements if tag == 'a']
        app = [a for a in anchors if a.get('id') == 'appLink']
        self.assertEqual(len(app), 1, 'The original app URL needs a usable link')
        self.assertEqual(app[0]['href'], 'https://youthmarket.vn')
        self.assertTrue((self.out / 'assets/app-qr.png').read_bytes().startswith(b'\x89PNG\r\n\x1a\n'))
        qr = next(a for tag, a in Document(html).elements if a.get('id') == 'appQr')
        self.assertEqual(qr['src'], 'assets/app-qr.png')
        self.assertFalse(any(a.get('id') in ('appStoreLink', 'playStoreLink') for a in anchors))
        source = self.fixture_source()
        self.change_json(source, 'settings.json', lambda d: d.update(app_url='https://example.org/confirmed-app'))
        text = self.build(source=source)
        self.assertNotIn('id="appQr"', text, 'Do not keep showing a QR for a different target')
        self.assertIn('https://example.org/confirmed-app', text)
        self.change_json(source, 'settings.json', lambda d: d.update(app_url='javascript:alert(1)'))
        with self.assertRaises(ValueError):
            self.build(source=source)

    def test_source_branch_uses_address_search_not_guessed_coordinates(self):
        html = self.build()
        doc = Document(html)
        frames = [a for tag, a in doc.elements if tag == 'iframe' and a.get('id') == 'main_map']
        self.assertEqual(len(frames), 1, 'An address-based map must replace the old default coordinates')
        from urllib.parse import parse_qs
        query = parse_qs(urlsplit(frames[0]['src']).query)['q'][0]
        self.assertIn('Sky Garden, Phu My Hung, District 7', query)
        self.assertNotIn('10.7626', html)
        self.assertNotIn('106.6602', html)
        for supplied in ('청년마켓 7군 스카이가든점', '0332210975', '7:00 - 24:00'):
            self.assertIn(supplied, html)
        cards = [a for tag, a in doc.elements if tag == 'a' and 'store-card' in a.get('class', '')]
        self.assertEqual(len(cards), 1)
        self.assertTrue(cards[0]['href'].startswith('https://www.google.com/maps/search/'))
        self.assertIn('data-embed', cards[0])
        self.assertTrue(any(a.get('id') == 'storeSearch' and a.get('type') == 'search' for _, a in doc.elements))
        self.assertIn('주소 검색 결과입니다.', html)
        store_list = next(a for tag, a in doc.elements if a.get('id') == 'storeList')
        self.assertEqual(store_list['role'], 'region')
        self.assertEqual(store_list['tabindex'], '0')
        self.assertEqual(store_list['aria-label'], '청년마켓 지점')
        source = self.fixture_source()
        self.change_json(source, 'content.json', lambda d: d.update(stores=[]))
        text = self.build(source=source)
        self.assertIn('표시할 지점이 없습니다.', text)
        self.assertNotIn('id="main_map"', text)

    def test_operator_json_is_rendered_and_escaped_without_invented_defaults(self):
        source = self.fixture_source()
        injected = '<script>alert("test")</script> & <b>안내</b>'
        def fill(data):
            data['banners'] = [{'image': 'uploads/banners/1775113195.jpg', 'alt': injected, 'link': 'https://example.org/?a=1&b=2'}]
            data['new_products'] = [{'name': {'ko': injected, 'vi': 'Nội dung kiểm thử', 'en': 'Test fixture'}, 'image': 'uploads/products/prod_1767408849.jpg'}]
            data['promotions'] = [{'title': injected, 'body': injected, 'date': '2026-12-30', 'link': 'https://example.org/?a=1&b=2'}]
            data['reviews'] = [{'author': injected, 'body': injected}]
        self.change_json(source, 'content.json', fill)
        html = self.build(source=source)
        from html import escape
        self.assertIn(escape(injected, quote=True), html, 'JSON text should render as text, not disappear')
        self.assertNotIn('<script>alert', html)
        self.assertNotIn('0 VND', html)
        self.assertNotIn('★★★★★', html, 'No default rating is evidence of a customer rating')
        self.assertIn('Nội dung kiểm thử', (self.out / 'vi/index.html').read_text(encoding='utf-8'))
        self.assertIn('Test fixture', (self.out / 'en/index.html').read_text(encoding='utf-8'))
        self.change_json(source, 'content.json', lambda d: d['new_products'][0].update(price=12345))
        self.change_json(source, 'content.json', lambda d: d['reviews'][0].update(rating=3))
        text = self.build(source=source)
        self.assertIn('12,345 VND', text)
        self.assertIn('★★★', text)
        self.change_json(source, 'content.json', lambda d: d['promotions'][0].update(link='javascript:alert(1)'))
        with self.assertRaises(ValueError):
            self.build(source=source)

    def test_content_schema_rejects_malformed_records_and_unsafe_media(self):
        builder = self.builder()
        self.assertTrue(hasattr(builder, 'validate_content'), 'Content must be validated before rendering')
        source = self.fixture_source()
        original = json.loads((source / 'content.json').read_text(encoding='utf-8'))
        import copy
        invalid = [
            {'new_products': {}},
            {'new_products': [{'name': 'schema fixture', 'price': -1}]},
            {'new_products': [{'name': 'schema fixture', 'price': True}]},
            {'new_products': [{'name': {'ko': '번역 누락'}}]},
            {'new_products': [{'name': 'schema fixture', 'image': '../settings.json'}]},
            {'new_products': [{'name': 'schema fixture', 'image': 'uploads/missing.png'}]},
            {'new_products': [{'name': 'schema fixture', 'image': '/uploads/main.png'}]},
            {'new_products': [{'name': 'schema fixture', 'image': 'data:image/svg+xml,script'}]},
            {'promotions': [{'body': 'missing title'}]},
            {'promotions': [{'title': 'schema fixture', 'date': 'not-a-date'}]},
            {'reviews': [{'author': 'schema fixture', 'body': 'text', 'rating': 6}]},
            {'banners': [{'image': 'uploads/main.png'}]},
            {'stores': [{'name': 'missing address'}]},
            {'unrecognized_secret_field': 'not a public field'}
        ]
        for change in invalid:
            with self.subTest(change=change):
                data = copy.deepcopy(original)
                data.update(change)
                (source / 'content.json').write_text(json.dumps(data, ensure_ascii=False), encoding='utf-8')
                with self.assertRaises(ValueError):
                    self.build(source=source)
        schema = json.loads((ROOT / 'source/content.schema.json').read_text(encoding='utf-8'))
        self.assertFalse(schema['additionalProperties'])
        (source / 'content.json').unlink()
        with self.assertRaisesRegex(ValueError, 'content.json'):
            self.build(source=source)

    def test_dist_is_allowlisted_clean_and_offline(self):
        source = self.fixture_source()
        for name in ('config.php', '.env', 'site.js.bak', 'server.php.old'):
            (source / 'assets' / name).write_text('NEVER_PUBLISH_THIS_SENTINEL', encoding='utf-8')
        (source / 'uploads/private.php').write_text('NEVER_PUBLISH_THIS_SENTINEL', encoding='utf-8')
        self.out.mkdir(parents=True)
        (self.out / 'old.php').write_text('stale', encoding='utf-8')
        from unittest.mock import patch
        with patch('socket.socket', side_effect=AssertionError('No network is allowed during the build')):
            self.build(source=source)
        forbidden = []
        for path in self.out.rglob('*'):
            if path.is_file():
                if path.suffix.lower() not in ('.html', '.css', '.js', '.png', '.jpg', '.jpeg', '.webp', '.gif', '.txt', '.xml') and path.name != '.nojekyll':
                    forbidden.append(path.name)
                self.assertNotIn(b'NEVER_PUBLISH_THIS_SENTINEL', path.read_bytes())
                if path.suffix in ('.html', '.css', '.js', '.txt', '.xml'):
                    text = path.read_text(encoding='utf-8')
                    for token in ('<?php', 'X-API-Key', 'external_api_key', 'admin.youthdelivery.info', 'save_inquiry.php', 'config.php'):
                        self.assertNotIn(token, text)
        self.assertEqual(forbidden, [])
        self.assertFalse((self.out / 'CNAME').exists())
        original = (self.out / 'index.html').read_bytes()
        (source / 'content.json').write_text('{bad json', encoding='utf-8')
        with self.assertRaises(ValueError):
            self.build(source=source)
        self.assertEqual((self.out / 'index.html').read_bytes(), original)
        for unsafe in (ROOT, ROOT / 'source', ROOT.parent / 'must-not-write'):
            with self.subTest(unsafe=unsafe):
                with self.assertRaises(ValueError):
                    self.builder().build(output=unsafe)

    def test_seo_preview_does_not_guess_a_deployment_domain(self):
        html = self.build()
        doc = Document(html)
        self.assertTrue(any(tag == 'meta' and a.get('name') == 'robots' and 'noindex' in a.get('content', '') for tag, a in doc.elements), 'Preview must not advertise a guessed canonical domain')
        self.assertFalse(any(tag == 'link' and a.get('rel') == 'canonical' for tag, a in doc.elements))
        self.assertFalse(any(a.get('property') == 'og:url' for _, a in doc.elements))
        self.assertIn('Disallow: /', (self.out / 'robots.txt').read_text(encoding='utf-8'))
        import xml.etree.ElementTree as ET
        sitemap = ET.parse(self.out / 'sitemap.xml')
        self.assertEqual(len(sitemap.getroot()), 0)
        import re
        schema = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', html, re.S).group(1))
        self.assertEqual(schema['@type'], 'GroceryStore')
        self.assertEqual(schema['telephone'], '0332210975')
        self.assertIn('Sky Garden', schema['address']['streetAddress'])
        self.assertNotIn('geo', schema)
        self.assertNotIn('url', schema)
        self.assertNotIn('TODO', html)

    def test_deployed_seo_uses_complete_base_url_for_root_and_project(self):
        self.assertIn('site_url', __import__('inspect').signature(self.builder().build).parameters, 'A complete deployment base URL must be configurable')
        import re
        import xml.etree.ElementTree as ET
        for base in ('https://example.org', 'https://octocat.github.io/youthmarket-promo-pages'):
            self.build(site_url=base + '/')
            for lang in ('ko', 'vi', 'en'):
                html = (self.out / lang / 'index.html').read_text(encoding='utf-8')
                doc = Document(html)
                canonical = next(a['href'] for tag, a in doc.elements if tag == 'link' and a.get('rel') == 'canonical')
                self.assertEqual(canonical, f'{base}/{lang}/')
                self.assertEqual(next(a['content'] for _, a in doc.elements if a.get('property') == 'og:url'), canonical)
                self.assertEqual(next(a['content'] for _, a in doc.elements if a.get('property') == 'og:image'), base + '/uploads/main.png')
                alternates = {a['hreflang']: a['href'] for tag, a in doc.elements if tag == 'link' and a.get('rel') == 'alternate'}
                self.assertEqual(alternates, {code: f'{base}/{code}/' for code in ('ko', 'vi', 'en')} | {'x-default': base + '/ko/'})
                schema = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', html, re.S).group(1))
                self.assertEqual(schema['url'], canonical)
                self.assertEqual(schema['inLanguage'], lang)
            locations = {x.text for x in ET.parse(self.out / 'sitemap.xml').findall('.//{http://www.sitemaps.org/schemas/sitemap/0.9}loc')}
            self.assertEqual(locations, {base + '/' + code + '/' for code in ('ko', 'vi', 'en')})
            self.assertIn('Sitemap: ' + base + '/sitemap.xml', (self.out / 'robots.txt').read_text(encoding='utf-8'))
        for invalid in ('http://example.org', 'https://example.org/path?query=1', 'https://example.org/#hash', 'https://example.org/a/../b'):
            with self.assertRaises(ValueError):
                self.build(site_url=invalid)

    def test_progressive_enhancement_events_run_without_javascript_errors(self):
        html = self.build()
        scripts = [a for tag, a in Document(html).elements if tag == 'script' and a.get('src')]
        self.assertTrue(any(urlsplit(a.get('src', '')).path == 'assets/site.js' and 'defer' in a for a in scripts), 'Interactive enhancement needs a local deferred script')
        self.assertTrue((self.out / 'assets/site.css').is_file())
        self.assertIn('[hidden]', (self.out / 'assets/site.css').read_text(encoding='utf-8'))
        import subprocess
        node = Path('C:/Program Files/nodejs/node.exe')
        node = str(node) if node.is_file() else shutil.which('node')
        if not node:
            self.skipTest('Node unavailable: DOM event harness is optional; stdlib build does not need it')
        result = subprocess.run([node, '--test', str(ROOT / 'tests/site-interactions.test.cjs')], cwd=ROOT, capture_output=True, text=True, encoding='utf-8')
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_pages_workflow_only_publishes_dist_and_readme_explains_missing_inputs(self):
        workflow = ROOT / '.github/workflows/pages.yml'
        self.assertTrue(workflow.is_file(), 'A local Pages workflow is required')
        text = workflow.read_text(encoding='utf-8')
        for value in ('actions/checkout@v4', 'actions/configure-pages@v5', 'actions/upload-pages-artifact@v3', 'actions/deploy-pages@v5', 'steps.pages.outputs.base_url', 'path: dist', 'python3 -m unittest discover -s tests -v', 'python3 build.py --site-url', 'cancel-in-progress: false', 'steps.deployment.outputs.page_url'):
            self.assertIn(value, text)
        self.assertNotIn('path: .\n', text)
        readme = (ROOT / 'README.md').read_text(encoding='utf-8')
        for value in ('python3 build.py', 'http.server', 'content.json', 'contact_form_url', '--site-url', 'GitHub Pages', '준비 중', '인증', 'QR'):
            self.assertIn(value, readme)


if __name__ == '__main__':
    unittest.main()
