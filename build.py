"""Build the Youth Market promotional site using Python's standard library."""
import argparse
from hashlib import sha256
from html import escape
import json
import os
from pathlib import Path
import re
import shutil
from string import Template
from urllib.parse import quote, unquote, urlencode, urlsplit

ROOT = Path(__file__).resolve().parent
LANGUAGES = ('ko', 'vi', 'en')


def https_url(value):
    """Reject ambiguous, credential-bearing and executable URLs."""
    if not isinstance(value, str) or not value or any(c.isspace() or ord(c) < 32 for c in value) or '\\' in value:
        raise ValueError('Expected an unambiguous HTTPS URL')
    parsed = urlsplit(value)
    if parsed.scheme != 'https' or not parsed.hostname or parsed.username or parsed.password or parsed.port not in (None, 443):
        raise ValueError('Expected HTTPS without credentials or a nonstandard port')
    if any(part in ('.', '..') for part in unquote(parsed.path).split('/')):
        raise ValueError('URL path traversal is not allowed')
    return value


def google_form_url(value):
    if value == '':
        return ''
    parsed = urlsplit(https_url(value))
    valid = (parsed.hostname == 'forms.gle' and parsed.path.strip('/')) or (parsed.hostname == 'docs.google.com' and parsed.path.startswith('/forms/') and parsed.path[len('/forms/'):].strip('/'))
    if not valid:
        raise ValueError('contact_form_url must be an HTTPS forms.gle or docs.google.com/forms URL')
    return value


def google_form_embed_url(value):
    parsed = urlsplit(value)
    if parsed.hostname == 'docs.google.com' and re.fullmatch(r'/forms/d/(?:e/)?[A-Za-z0-9_-]+/viewform', parsed.path):
        return f'https://docs.google.com{parsed.path}?embedded=true'
    return ''


def localized(value, lang):
    return value[lang] if isinstance(value, dict) else value


def media_url(value, prefix, source):
    if not value:
        return ''
    if value.startswith('https:'):
        return https_url(value)
    parsed = urlsplit(value)
    path = Path(unquote(parsed.path))
    if parsed.scheme or parsed.netloc or parsed.query or parsed.fragment or path.is_absolute() or '\\' in value or '..' in path.parts:
        raise ValueError('Image paths must be project-relative or HTTPS')
    candidate = (source / path).resolve()
    if not candidate.is_relative_to(source.resolve()) or not candidate.is_file() or candidate.suffix.lower() not in ('.png', '.jpg', '.jpeg', '.webp', '.gif'):
        raise ValueError(f'Image file is missing or unsupported: {value}')
    return prefix + quote(path.as_posix(), safe='/')


def render_stores(stores, lang, t, ui, prefix, source):
    if not stores:
        return '<div class="empty-panel rounded-3">' + escape(t['stores_empty']) + '</div>', ''
    cards = []
    for index, store in enumerate(stores):
        name = localized(store['name'], lang)
        address = localized(store['address'], lang)
        query = urlencode({'q': address})
        embed = 'https://www.google.com/maps?' + query + '&z=16&output=embed'
        search = 'https://www.google.com/maps/search/?' + urlencode({'api': '1', 'query': address})
        image = media_url(store.get('image') or 'uploads/store-default.png', prefix, source)
        meta = ''.join(f'<p class="store-meta"><strong>{escape(t[label])}</strong><span>{escape(localized(store.get(key, ""), lang) or t["store_info_pending"])}</span></p>' for key, label in (('address', 'footer_address_label'), ('phone', 'footer_phone_label'), ('hours', 'footer_hours_label')))
        cards.append(f'<a class="store-card d-block text-decoration-none text-reset{" active" if index == 0 else ""}" href="{escape(search, quote=True)}" target="_blank" rel="noopener noreferrer" data-name="{escape(name, quote=True)}" data-address="{escape(address, quote=True)}" data-embed="{escape(embed, quote=True)}" aria-current="{"true" if index == 0 else "false"}"><div class="d-flex gap-3 align-items-center"><img src="{escape(image, quote=True)}" class="store-img" alt="{escape(name, quote=True)}" loading="lazy"><div class="store-info"><h3 class="h6 fw-bold mb-1">{escape(name)}</h3>{meta}<span class="small text-primary">{escape(ui["map_search"])}</span></div></div></a>')
    first = stores[0]
    initial_map = 'https://www.google.com/maps?' + urlencode({'q': localized(first['address'], lang)}) + '&z=16&output=embed'
    markup = f'<div class="row g-4"><div class="col-lg-5"><div id="storeSearchControl" class="mb-3" hidden><label for="storeSearch" class="form-label">{escape(t["store_search"])}</label><input type="search" id="storeSearch" class="form-control" placeholder="{escape(t["store_search"], quote=True)}"></div><div class="store-container" id="storeList" tabindex="0" role="region" aria-label="{escape(t["stores_title"], quote=True)}">{"".join(cards)}</div><p id="storeNoResults" role="status" hidden>{escape(ui["no_results"])}</p></div><div class="col-lg-7 store-map-column"><iframe id="main_map" class="map-frame" title="{escape(t["stores_title"], quote=True)}" loading="lazy" referrerpolicy="no-referrer-when-downgrade" src="{escape(initial_map, quote=True)}"></iframe><p class="small text-muted mt-2">{escape(ui["map_note"])}</p><a id="mapSearchLink" href="{escape('https://www.google.com/maps/search/?' + urlencode({'api': '1', 'query': localized(first['address'], lang)}), quote=True)}" target="_blank" rel="noopener noreferrer">{escape(ui["map_search"])}</a></div></div>'
    footer = ''.join(f'<div class="footer-info-row"><strong>{escape(t[label])}</strong><span>{escape(localized(first.get(key, ""), lang) or t["store_info_pending"])}</span></div>' for key, label in (('address', 'footer_address_label'), ('phone', 'footer_phone_label'), ('hours', 'footer_hours_label')))
    return markup, footer


def render_collection(kind, rows, lang, t, prefix, source):
    empty_keys = {'banners': 'banner_empty', 'new_products': 'products_empty', 'promotions': 'notice_empty', 'reviews': 'reviews_empty'}
    if not rows:
        return '<div class="empty-panel rounded-3">' + escape(t[empty_keys[kind]]) + '</div>'
    result = []
    items = rows[:5] if kind in ('promotions', 'reviews') else rows
    for index, row in enumerate(items):
        def text(key, default=''):
            return escape(localized(row.get(key, default), lang), quote=True)
        if kind == 'banners':
            image = media_url(localized(row['image'], lang), prefix, source)
            loading = ' loading="lazy"' if index else ''
            item = f'<img src="{escape(image, quote=True)}" alt="{text("alt")}"{loading}>'
            if row.get('link'):
                item = f'<a href="{escape(https_url(row["link"]), quote=True)}" target="_blank" rel="noopener noreferrer">{item}</a>'
            result.append(f'<div class="carousel-item">{item}</div>')
        elif kind == 'new_products':
            image = media_url(row.get('image', ''), prefix, source)
            item = f'<img src="{escape(image, quote=True)}" class="product-img" alt="{text("name")}" loading="lazy">' if image else ''
            price = f'<p class="text-primary fw-bold mb-0">{row["price"]:,.0f} VND</p>' if 'price' in row else ''
            result.append(f'<article class="product-card">{item}<div class="p-3 text-center"><small class="text-muted d-block mb-1">{text("category")}</small><h3 class="h6 fw-bold mb-2">{text("name")}</h3>{price}</div></article>')
        elif kind == 'promotions':
            title = text('title')
            if row.get('link'):
                title = f'<a href="{escape(https_url(row["link"]), quote=True)}" target="_blank" rel="noopener noreferrer" class="text-reset text-decoration-none">{title}</a>'
            date = f'<time class="notice-date" datetime="{text("date")}">{text("date")}</time>' if row.get('date') else ''
            result.append(f'<article class="notice-item"><div class="d-flex flex-column flex-sm-row justify-content-between gap-2"><h3 class="h6 fw-bold mb-0">{title}</h3>{date}</div><p class="text-muted small mb-0 mt-2">{text("body")}</p></article>')
        else:
            stars = f'<div class="review-stars mb-1">{"★" * row["rating"]}</div>' if 'rating' in row else ''
            result.append(f'<article class="notice-item">{stars}<p class="text-muted small mb-2">{text("body")}</p><h3 class="h6 fw-bold mb-0">{text("author")}</h3></article>')
    if kind == 'banners':
        return '<div class="banner-gallery" id="bannerSlides">' + ''.join(result) + '</div>'
    css = 'products-grid' if kind == 'new_products' else ''
    return f'<div class="{css}">' + ''.join(result) + '</div>'


def render_banner_controls(count, labels):
    previous = escape(labels['previous'], quote=True)
    following = escape(labels['next'], quote=True)
    play = escape(labels['play'], quote=True)
    pause = escape(labels['pause'], quote=True)
    return (
        '<div class="banner-controls" id="bannerControls" hidden>'
        f'<button class="banner-control" id="bannerPrevious" type="button" aria-controls="bannerSlides" '
        f'aria-label="{previous}"><span aria-hidden="true">‹</span></button>'
        '<div class="banner-toolbar">'
        f'<span class="banner-position" id="bannerPosition" aria-atomic="true">1 / {count}</span>'
        f'<button class="banner-control" id="bannerPlayback" type="button" aria-controls="bannerSlides" '
        f'aria-label="{play}" data-play-label="{play}" data-pause-label="{pause}">'
        '<span aria-hidden="true">▶</span></button></div>'
        f'<button class="banner-control" id="bannerNext" type="button" aria-controls="bannerSlides" '
        f'aria-label="{following}"><span aria-hidden="true">›</span></button></div>'
    )


def read_json(path):
    try:
        return json.loads(path.read_text(encoding='utf-8'))
    except (OSError, ValueError) as error:
        raise ValueError(f'Cannot read {path.name}: {error}') from error


def validate_schema(value, rule, schema, path='content'):
    """Validate only the JSON Schema keywords used by our local schema; no network."""
    if '$ref' in rule:
        key = rule['$ref'].removeprefix('#/$defs/')
        return validate_schema(value, schema['$defs'][key], schema, path)
    if 'oneOf' in rule:
        valid = 0
        for choice in rule['oneOf']:
            try:
                validate_schema(value, choice, schema, path)
                valid += 1
            except ValueError:
                pass
        if valid != 1:
            raise ValueError(f'{path}: use nonempty text or a complete ko/vi/en translation object')
        return
    expected = rule['type']
    matches = {'object': isinstance(value, dict), 'array': isinstance(value, list), 'string': isinstance(value, str), 'integer': type(value) is int}
    if not matches[expected]:
        raise ValueError(f'{path}: expected {expected}')
    if expected == 'object':
        properties = rule['properties']
        if set(rule.get('required', [])) - set(value):
            raise ValueError(f'{path}: missing required fields')
        if not rule.get('additionalProperties', True) and set(value) - set(properties):
            raise ValueError(f'{path}: unknown fields are not public content')
        for key, item in value.items():
            validate_schema(item, properties[key], schema, path + '.' + key)
    elif expected == 'array':
        for index, item in enumerate(value):
            validate_schema(item, rule['items'], schema, f'{path}[{index}]')
    elif expected == 'string':
        if len(value.strip()) < rule.get('minLength', 0):
            raise ValueError(f'{path}: text is empty')
        if rule.get('format') == 'date':
            from datetime import date
            try:
                if date.fromisoformat(value).isoformat() != value:
                    raise ValueError('Use YYYY-MM-DD')
            except ValueError as error:
                raise ValueError(f'{path}: expected YYYY-MM-DD') from error
    elif value < rule.get('minimum', value) or value > rule.get('maximum', value):
        raise ValueError(f'{path}: integer is out of range')


def validate_content(content, source):
    schema = read_json(source / 'content.schema.json')
    validate_schema(content, schema, schema)
    for rows in content.values():
        for row in rows:
            if 'image' in row:
                for lang in LANGUAGES:
                    media_url(localized(row['image'], lang), '', source)
            if 'link' in row:
                https_url(row['link'])
    return content


def seo_tags(site_url, lang, prefix, t, stores):
    canonical = f'{site_url}/{lang}/' if site_url else ''
    tags = [f'<meta name="robots" content="{"index, follow, max-image-preview:large" if site_url else "noindex, nofollow"}">']
    if canonical:
        tags.append(f'<link rel="canonical" href="{escape(canonical, quote=True)}">')
    for code in (*LANGUAGES, 'x-default'):
        target = 'ko' if code == 'x-default' else code
        href = f'{site_url}/{target}/' if site_url else f'{prefix}{target}/index.html'
        tags.append(f'<link rel="alternate" hreflang="{code}" href="{escape(href, quote=True)}">')
    og = {'type': 'website', 'locale': {'ko': 'ko_KR', 'vi': 'vi_VN', 'en': 'en_US'}[lang], 'site_name': 'Youth Market / 청년마켓', 'title': t['title'], 'description': t['description']}
    if site_url:
        og.update(url=canonical, image=site_url + '/uploads/main.png')
    tags.extend(f'<meta property="og:{key}" content="{escape(value, quote=True)}">' for key, value in og.items())
    tags.append('<meta name="twitter:card" content="summary_large_image">')
    for key in ('title', 'description', 'image'):
        if key in og:
            tags.append(f'<meta name="twitter:{key}" content="{escape(og[key], quote=True)}">')
    schema = {'@context': 'https://schema.org', '@type': 'GroceryStore', 'name': 'Youth Market / 청년마켓', 'description': t['description'], 'inLanguage': lang}
    if stores:
        store = stores[0]
        schema['name'] = localized(store['name'], lang)
        schema['address'] = {'@type': 'PostalAddress', 'streetAddress': localized(store['address'], lang), 'addressCountry': 'VN'}
        if store.get('phone'):
            schema['telephone'] = localized(store['phone'], lang)
    if site_url:
        schema.update(url=canonical, image=site_url + '/uploads/main.png', mainEntityOfPage=canonical)
    serialized = json.dumps(schema, ensure_ascii=False).replace('<', '\\u003c').replace('>', '\\u003e').replace('&', '\\u0026')
    tags.append('<script type="application/ld+json">' + serialized + '</script>')
    return '\n    '.join(tags)


def discovery_files(site_url):
    import xml.etree.ElementTree as ET
    namespace = 'http://www.sitemaps.org/schemas/sitemap/0.9'
    alternate_ns = 'http://www.w3.org/1999/xhtml'
    ET.register_namespace('', namespace)
    ET.register_namespace('xhtml', alternate_ns)
    root = ET.Element('{' + namespace + '}urlset')
    if site_url:
        for lang in LANGUAGES:
            item = ET.SubElement(root, '{' + namespace + '}url')
            ET.SubElement(item, '{' + namespace + '}loc').text = f'{site_url}/{lang}/'
            for code in (*LANGUAGES, 'x-default'):
                target = 'ko' if code == 'x-default' else code
                ET.SubElement(item, '{' + alternate_ns + '}link', rel='alternate', hreflang=code, href=f'{site_url}/{target}/')
    xml = ET.tostring(root, encoding='utf-8', xml_declaration=True) + b'\n'
    robots = f'User-agent: *\nAllow: /\nSitemap: {site_url}/sitemap.xml\n' if site_url else 'User-agent: *\nDisallow: /\n'
    return {'sitemap.xml': xml, 'robots.txt': robots.encode('utf-8')}


def build(output=ROOT / 'dist', source=ROOT / 'source', site_url='', synced_content=None):
    if site_url:
        https_url(site_url)
        if urlsplit(site_url).query or urlsplit(site_url).fragment:
            raise ValueError('site_url must be a base URL without query or fragment')
        site_url = site_url.rstrip('/')
    output, source = Path(output).resolve(), Path(source).resolve()
    allowed_output = output == ROOT / 'dist' or output.is_relative_to(ROOT / '.test-output')
    if not allowed_output or output == ROOT / '.test-output' or source.is_relative_to(output) or output.is_relative_to(source):
        raise ValueError('Output must be dist or a child of .test-output, never source or repository roots')
    if not source.is_relative_to(ROOT):
        raise ValueError('Source must be self-contained within this project')
    template = Template((source / 'template.html').read_text(encoding='utf-8'))
    content = read_json(source / 'content.json')
    if synced_content is not None:
        content.update(synced_content)
    validate_content(content, source)
    settings = read_json(source / 'settings.json')
    ui_copy = read_json(source / 'ui.json')
    contact_url = google_form_url(settings['contact_form_url'])
    contact_embed = google_form_embed_url(contact_url)
    app_url = https_url(settings['app_url']) if settings['app_url'] else ''
    qr_target = https_url(settings['qr_target_url']) if settings['qr_target_url'] else ''
    for key in ('app_store_url', 'play_store_url'):
        if settings[key]:
            https_url(settings[key])
    asset_names = ('original.css', 'app-qr.png', 'site.css', 'site.js')
    files = {f'assets/{name}': (source / 'assets' / name).read_bytes() for name in asset_names if (source / 'assets' / name).is_file() and not (source / 'assets' / name).is_symlink()}
    ui_revision = sha256(files.get('assets/site.css', b'') + files.get('assets/site.js', b'')).hexdigest()[:12]
    pages = {}
    for page, lang, prefix in [('index.html', 'ko', '')] + [(f'{lang}/index.html', lang, '../') for lang in LANGUAGES]:
        t = json.loads((source / 'locales' / f'{lang}.json').read_text(encoding='utf-8'))
        ui = ui_copy[lang]
        if synced_content is not None and 'stores' in synced_content:
            branch_hours = {localized(store.get('hours', ''), lang) for store in content['stores']}
            t['about_stat_2_value'] = (
                next(iter(branch_hours)) if len(branch_hours) == 1 and '' not in branch_hours
                else ui['branch_hours']
            )
        values = {key: escape(value, quote=True) for key, value in t.items()}
        values.update(prefix=prefix, seo='', extra_head='', app_link='', language_switch='', banners='', products='', stores='', promotions='', reviews='', inquiry='', footer='', scripts='')
        values['seo'] = seo_tags(site_url, lang, prefix, t, content['stores'])
        values['language_switch'] = '<div class="language-switch" aria-label="Language">' + ''.join(
            f'<a class="lang-link{" active" if code == lang else ""}" href="{prefix}{code}/index.html" hreflang="{code}" lang="{code}"' + (' aria-current="page"' if code == lang else '') + f'>{code.upper()}</a>'
            for code in LANGUAGES
        ) + '</div>'
        for slot, kind in (('banners', 'banners'), ('products', 'new_products'), ('promotions', 'promotions'), ('reviews', 'reviews')):
            values[slot] = render_collection(kind, content[kind], lang, t, prefix, source)
        banner_labels = ui['banner_controls']
        values['banner_label'] = escape(banner_labels['region'], quote=True)
        if len(content['banners']) > 1:
            values['banners'] += render_banner_controls(len(content['banners']), banner_labels)
        values['menu'] = escape(ui['menu'], quote=True)
        values['extra_head'] = f'<link rel="stylesheet" href="{prefix}assets/site.css?v={ui_revision}">'
        values['scripts'] = f'<script src="{prefix}assets/site.js?v={ui_revision}" defer></script>'
        values['stores'], values['footer'] = render_stores(content['stores'], lang, t, ui, prefix, source)
        if app_url:
            qr_image = f'<img id="appQr" src="{prefix}assets/app-qr.png" width="96" height="96" alt="Youth Delivery QR">' if qr_target == app_url else ''
            values['app_link'] = f'<a id="appLink" class="qr-box text-decoration-none text-reset" href="{escape(app_url, quote=True)}" target="_blank" rel="noopener noreferrer">{qr_image}<span class="ms-3 text-start"><strong class="d-block mb-1">{escape(t["download"])}</strong><small class="text-muted">{escape(t["download_hint"])}</small></span></a><p class="small text-muted mt-3">{escape(ui["app_note"])}</p>'
        for key, link_id, label in (('app_store_url', 'appStoreLink', 'App Store'), ('play_store_url', 'playStoreLink', 'Google Play')):
            if settings[key]:
                values['app_link'] += f'<a id="{link_id}" class="btn btn-youth me-2 mt-2" href="{escape(settings[key], quote=True)}" target="_blank" rel="noopener noreferrer">{label}</a>'
        if contact_url:
            contact_link = escape(contact_url, quote=True)
            if contact_embed:
                form_title = escape(t["submit"], quote=True)
                values['inquiry'] = (
                    f'<p>{escape(ui["contact_external"])}</p>'
                    f'<iframe id="inquiryForm" class="inquiry-frame" title="{form_title}" '
                    f'src="{escape(contact_embed, quote=True)}" loading="lazy"></iframe>'
                    f'<a id="inquiryButton" class="btn btn-outline-secondary mt-3" href="{contact_link}" '
                    f'target="_blank" rel="noopener noreferrer">{escape(ui["contact_open"])}</a>'
                )
            else:
                values['inquiry'] = f'<p>{escape(ui["contact_external"])}</p><a id="inquiryButton" class="btn btn-youth w-100 py-3 fs-5" href="{contact_link}" target="_blank" rel="noopener noreferrer">{escape(t["submit"])}</a>'
        else:
            values['inquiry'] = f'<p id="inquiryStatus" role="status">{escape(ui["contact_pending"])}</p><button id="inquiryButton" type="button" class="btn btn-youth w-100 py-3 fs-5" disabled aria-describedby="inquiryStatus">{escape(t["submit"])}</button>'
        pages[page] = template.substitute(values)
    files.update(discovery_files(site_url))
    for image in (source / 'uploads').rglob('*'):
        if image.is_file() and not image.is_symlink() and image.suffix.lower() in ('.png', '.jpg', '.jpeg', '.webp', '.gif'):
            if not image.resolve().is_relative_to(source):
                raise ValueError('Symlinks outside source are not allowed')
            files[image.relative_to(source).as_posix()] = image.read_bytes()
    # Validate and render everything before touching the last good output.
    if output.exists():
        shutil.rmtree(output)
    output.mkdir(parents=True)
    for page, html in pages.items():
        target = output / page
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(html, encoding='utf-8')
    for name, data in files.items():
        target = output / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
    (output / '.nojekyll').write_text('', encoding='utf-8')
    return output


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=ROOT / 'dist')
    parser.add_argument('--site-url', default='', help='Complete HTTPS deployment URL, including the GitHub project path')
    parser.add_argument('--sync-yd', action='store_true', help='Fetch the public YD content before building')
    args = parser.parse_args()
    synced_content = None
    if args.sync_yd:
        from yd_content import YDContentError, fetch_content

        try:
            synced_content = fetch_content(os.environ.get('YD_CONTENT_API_URL'), os.environ.get('YD_CONTENT_API_KEY'))
        except YDContentError as error:
            parser.exit(1, f'{error}\n')
        print(
            f'YD content: {len(synced_content["banners"])} banners, '
            f'{len(synced_content["new_products"])} new products, '
            f'{len(synced_content["promotions"])} promotions, '
            f'{len(synced_content.get("stores", []))} stores from YD.'
        )
    result = build(args.output, site_url=args.site_url, synced_content=synced_content)
    print(f'Built static site: {result}')
