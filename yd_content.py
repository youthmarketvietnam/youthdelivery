"""Read the public homepage fields from the authenticated YD content feed."""

from datetime import date
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from html.parser import HTMLParser
from http.client import HTTPException
import json
import re
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qsl, urljoin, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener


MAX_RESPONSE_BYTES = 2 * 1024 * 1024
FEED_FIELDS = ('banners', 'new_products', 'notices')


class YDContentError(ValueError):
    """A feed failure that can be reported without printing secrets or payloads."""


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, request, fp, code, msg, headers, newurl):
        return None


def https_address(value):
    if not isinstance(value, str) or '\\' in value or any(char.isspace() for char in value):
        return None
    try:
        parsed = urlsplit(value)
        if (parsed.scheme == 'https' and parsed.hostname and not parsed.username
                and not parsed.password and parsed.port in (None, 443)):
            return parsed
    except ValueError:
        pass
    return None


def public_url(value, base_url):
    if not value or value.startswith('#'):
        return ''
    try:
        absolute = urljoin(base_url, value)
    except ValueError:
        return ''
    parsed = https_address(absolute)
    if not parsed:
        return ''
    credential_parameter = re.compile(
        r'(?:^|[-_])(?:token|signature|secret|credential|password|api[-_]?key|access[-_]?key)(?:$|[-_])',
        re.IGNORECASE,
    )
    if any(credential_parameter.search(key) for key, _ in parse_qsl(parsed.query, keep_blank_values=True)):
        return ''
    return absolute


def first_text(row, keys):
    for key in keys:
        value = row.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return ''


def translated(default, vi='', en=''):
    default = default or vi or en
    if not default or not (vi or en):
        return default
    return {'ko': default, 'vi': vi or default, 'en': en or default}


class NoticeText(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []
        self.hidden = 0

    def handle_starttag(self, tag, attrs):
        if tag in ('script', 'style'):
            self.hidden += 1
        elif not self.hidden and tag in ('br', 'p', 'div', 'li'):
            self.parts.append(' ')

    def handle_endtag(self, tag):
        if tag in ('script', 'style') and self.hidden:
            self.hidden -= 1
        elif not self.hidden and tag in ('p', 'div', 'li'):
            self.parts.append(' ')

    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(data)


def notice_text(value):
    parser = NoticeText()
    parser.feed(value)
    parser.close()
    return ' '.join(''.join(parser.parts).split())


def normalize_banner(row, base_url):
    image = public_url(first_text(row, ('image_url', 'img_url', 'image')), base_url)
    image_vi = public_url(first_text(row, ('image_url_vn',)), base_url)
    if not (image or image_vi):
        raise YDContentError('YD returned a banner without a public HTTPS image.')
    title = first_text(row, ('title', 'subtitle'))
    alt = title or {'ko': '청년마켓 배너', 'vi': 'Banner Youth Market', 'en': 'Youth Market banner'}
    result = {'image': translated(image, image_vi), 'alt': alt}
    link = public_url(first_text(row, ('link_url', 'url', 'target_url')), base_url)
    if link:
        result['link'] = link
    return result


def normalize_product(row, base_url):
    name = translated(
        first_text(row, ('name_kr', 'name', 'product_name', 'title')),
        first_text(row, ('name_vn',)),
        first_text(row, ('name_en',)),
    )
    if not name:
        raise YDContentError('YD returned a new product without a display name.')
    result = {'name': name}
    category = translated(
        first_text(row, ('category_kr', 'category', 'category_name')),
        first_text(row, ('category_vn',)),
        first_text(row, ('category_en',)),
    )
    if category:
        result['category'] = category
    image = public_url(first_text(row, ('image_url', 'img_url', 'image', 'thumbnail')), base_url)
    if image:
        result['image'] = image
    value = row.get('price', row.get('sale_price'))
    if value is not None and type(value) in (int, float, str):
        try:
            price = Decimal(str(value))
            if price.is_finite() and 0 <= price < 10**12:
                result['price'] = int(price.to_integral_value(rounding=ROUND_HALF_UP))
        except (InvalidOperation, ValueError):
            pass
    return result


def normalize_notice(row, base_url):
    title = notice_text(first_text(row, ('title', 'subject', 'name')))
    title_vi = notice_text(first_text(row, ('title_vn',)))
    title_en = notice_text(first_text(row, ('title_en',)))
    body = notice_text(first_text(row, ('body', 'content', 'message')))
    body_vi = notice_text(first_text(row, ('body_vn', 'content_vn', 'message_vn')))
    body_en = notice_text(first_text(row, ('body_en', 'content_en', 'message_en')))
    name = translated(title or (body or body_vi or body_en)[:72], title_vi, title_en)
    if not name:
        raise YDContentError('YD returned a notice without a title or body.')
    result = {'title': name}
    if body or body_vi or body_en:
        result['body'] = translated(body, body_vi, body_en)
    link = public_url(first_text(row, ('link_url', 'url', 'target_url')), base_url)
    if link:
        result['link'] = link
    published = first_text(row, ('published_at', 'reg_date', 'created_at', 'date'))
    if published:
        try:
            result['date'] = date.fromisoformat(published[:10]).isoformat()
        except ValueError:
            pass
    return result


def normalize_feed(payload, base_url):
    if not isinstance(payload, dict) or payload.get('ok') is not True:
        raise YDContentError('YD did not return a successful content response.')
    source_errors = payload.get('source_errors', {})
    if not isinstance(source_errors, dict):
        raise YDContentError('YD returned an invalid source status.')
    failed = (set(FEED_FIELDS) | {'promotions'}) & source_errors.keys()
    if failed:
        raise YDContentError('YD could not refresh: ' + ', '.join(sorted(failed)))

    image_and_link_base = urljoin(base_url, '/')
    normalizers = {
        'banners': normalize_banner,
        'new_products': normalize_product,
        'notices': normalize_notice,
    }
    result = {}
    for field, normalize in normalizers.items():
        rows = payload.get(field, payload.get('promotions') if field == 'notices' else None)
        if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
            raise YDContentError(f'YD returned an invalid {field} list.')
        result['promotions' if field == 'notices' else field] = [normalize(row, image_and_link_base) for row in rows]
    return result


def fetch_content(api_url, api_key):
    if not api_url or not api_key:
        raise YDContentError('Set YD_CONTENT_API_URL and the YD_CONTENT_API_KEY secret in GitHub Actions.')
    endpoint = https_address(api_url)
    if not endpoint or endpoint.fragment:
        raise YDContentError('YD_CONTENT_API_URL must be an HTTPS content API URL.')
    if any(ord(char) < 32 or ord(char) > 126 for char in api_key):
        raise YDContentError('YD_CONTENT_API_KEY must be a single-line API key.')

    request = Request(api_url, headers={'Accept': 'application/json', 'X-API-Key': api_key})
    try:
        with build_opener(NoRedirect()).open(request, timeout=20) as response:
            raw = response.read(MAX_RESPONSE_BYTES + 1)
    except HTTPError as error:
        raise YDContentError(f'YD content request failed (HTTP {error.code}).') from None
    except (URLError, OSError, HTTPException):
        raise YDContentError('Could not connect to the YD content API over HTTPS.') from None

    if len(raw) > MAX_RESPONSE_BYTES:
        raise YDContentError('YD content response exceeded the maximum size.')
    if len(api_key) >= 12 and api_key.encode('ascii') in raw:
        raise YDContentError('YD returned the API credential in its response.')
    try:
        payload = json.loads(raw)
    except (UnicodeError, ValueError):
        raise YDContentError('YD returned a response that was not JSON.') from None
    return normalize_feed(payload, api_url)

