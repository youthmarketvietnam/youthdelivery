"""Read the public homepage fields from the authenticated YD content feed."""

from concurrent.futures import ThreadPoolExecutor
from datetime import date
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from html.parser import HTMLParser
from http.client import HTTPException
import json
import re
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qsl, quote, unquote, urlencode, urljoin, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener


MAX_RESPONSE_BYTES = 2 * 1024 * 1024
YD_ORIGIN = 'https://server.youthmarketvn.com'
IMAGE_ORIGIN = 'https://union-global.s3.ap-east-1.amazonaws.com/origin/'
SHOP_ORIGIN = 'https://user.youthmarketvn.com'
MAIN_STORE = 1
NEW_PRODUCT_LIMIT = 30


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


def normalize_promotion(row, base_url):
    title = notice_text(first_text(row, ('title', 'subject', 'name')))
    title_vi = notice_text(first_text(row, ('title_vn',)))
    title_en = notice_text(first_text(row, ('title_en',)))
    body = notice_text(first_text(row, ('body', 'content', 'message')))
    body_vi = notice_text(first_text(row, ('body_vn', 'content_vn', 'message_vn')))
    body_en = notice_text(first_text(row, ('body_en', 'content_en', 'message_en')))
    name = translated(title or (body or body_vi or body_en)[:72], title_vi, title_en)
    if not name:
        raise YDContentError('YD returned a promotion without a title or body.')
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


def banner_for_main_store(row):
    store_no = row.get('store_no', row.get('storeNo'))
    if store_no not in (None, '') and str(store_no) != str(MAIN_STORE):
        return False
    link = first_text(row, ('link_url', 'linkUrl', 'url', 'target_url'))
    parsed = urlsplit(public_url(link, SHOP_ORIGIN))
    if parsed.hostname == urlsplit(SHOP_ORIGIN).hostname:
        shop = re.match(r'^/shop/(\d+)(?:/|$)', unquote(parsed.path))
        if shop:
            return shop.group(1) == str(MAIN_STORE)
    return str(store_no) == str(MAIN_STORE)


def promotion_for_main_store(row):
    return str(row.get('store_no', row.get('storeNo'))) == str(MAIN_STORE)


def normalize_feed(payload, base_url):
    if not isinstance(payload, dict) or payload.get('ok') is not True:
        raise YDContentError('YD did not return a successful content response.')
    source_errors = payload.get('source_errors', {})
    if not isinstance(source_errors, dict):
        raise YDContentError('YD returned an invalid source status.')

    normalizers = {
        'banners': normalize_banner,
        'new_products': normalize_product,
        'promotions': normalize_promotion,
    }
    failed = normalizers.keys() & source_errors.keys()
    if failed:
        raise YDContentError('YD could not refresh: ' + ', '.join(sorted(failed)))

    image_and_link_base = urljoin(base_url, '/')
    result = {}
    for field, normalize in normalizers.items():
        rows = payload.get(field)
        if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
            raise YDContentError(f'YD returned an invalid {field} list.')
        rows = [row for row in rows if is_published(row)]
        if field == 'banners':
            rows = [row for row in rows if banner_for_main_store(row)][:10]
        if field == 'promotions':
            rows = [row for row in rows if promotion_for_main_store(row)]
        result[field] = [normalize(row, image_and_link_base) for row in rows]
    return result


def request_json(url, api_key=None):
    headers = {'Accept': 'application/json'}
    if api_key:
        headers['X-API-Key'] = api_key
    request = Request(url, headers=headers)
    try:
        with build_opener(NoRedirect()).open(request, timeout=20) as response:
            raw = response.read(MAX_RESPONSE_BYTES + 1)
    except HTTPError as error:
        error.close()
        raise YDContentError(f'YD content request failed (HTTP {error.code}).') from None
    except (URLError, OSError, HTTPException):
        raise YDContentError('Could not connect to the YD content API over HTTPS.') from None

    if len(raw) > MAX_RESPONSE_BYTES:
        raise YDContentError('YD content response exceeded the maximum size.')
    if api_key and len(api_key) >= 12 and api_key.encode('ascii') in raw:
        raise YDContentError('YD returned the API credential in its response.')
    try:
        return json.loads(raw)
    except (UnicodeError, ValueError):
        raise YDContentError('YD returned a response that was not JSON.') from None


def fetch_content(api_url=None, api_key=None):
    if not api_url and not api_key:
        return fetch_public_content()
    if not api_url or not api_key:
        raise YDContentError('Set both YD_CONTENT_API_URL and the YD_CONTENT_API_KEY secret, or leave both unset.')
    endpoint = https_address(api_url)
    if not endpoint or endpoint.fragment:
        raise YDContentError('YD_CONTENT_API_URL must be an HTTPS content API URL.')
    if any(ord(char) < 32 or ord(char) > 126 for char in api_key):
        raise YDContentError('YD_CONTENT_API_KEY must be a single-line API key.')
    content = normalize_feed(request_json(api_url, api_key), api_url)
    content['stores'] = fetch_public_stores()
    return content


def is_published(row):
    truthy = {'1', 'true', 'y', 'yes', 'on'}
    return (
        all(key not in row or str(row[key]).strip().lower() in truthy
            for key in ('isActive', 'active', 'isShow'))
        and not any(str(row.get(key)).strip().lower() in truthy
                    for key in ('isDeleted', 'isDelete', 'deleted'))
    )


def file_image(file):
    if not isinstance(file, dict):
        return ''
    direct = first_text(file, ('url', 'fileUrl', 'imageUrl', 'imgUrl', 'thumbUrl', 'thumbnailUrl'))
    if direct:
        return direct
    name = first_text(file, ('storedFileName',))
    if not name or name.startswith(('https://', '//')):
        return name
    if name.startswith('http://') or {'..', '.'} & set(unquote(name).split('/')):
        return ''
    return IMAGE_ORIGIN + quote(name.lstrip('/'), safe='/%-._~')


def product_price(row):
    def number(keys):
        for key in keys:
            try:
                value = Decimal(str(row.get(key)))
                if value.is_finite() and 0 < value < 10**12:
                    return value
            except (InvalidOperation, ValueError):
                continue
        return None

    original = number(('price', 'originalPrice', 'regularPrice', 'originPrice', 'normalPrice', 'consumerPrice'))
    sale = number(('discountPrice', 'discountedPrice', 'salePrice', 'sellingPrice', 'salesPrice', 'finalPrice', 'orderPrice'))
    discount = number(('discountRate', 'discountPercent', 'discountPercentage'))
    if sale is None and original is not None and discount is not None:
        rate = discount / 100 if discount > 1 else discount
        if 0 < rate < 1:
            sale = original * (1 - rate)
    return format(sale if sale is not None else original, 'f') if sale is not None or original is not None else None


def get_listing(path, **params):
    url = YD_ORIGIN + path + '?' + urlencode(params)
    response = request_json(url)
    if not isinstance(response, dict) or not isinstance(response.get('list'), list):
        raise YDContentError(f'YD returned an invalid list for {path}.')
    rows = response['list']
    if any(not isinstance(row, dict) for row in rows):
        raise YDContentError(f'YD returned an invalid record for {path}.')
    paging = response.get('pageInfo', {})
    total = paging.get('totalPage', 1) if isinstance(paging, dict) else 1
    if type(total) is not int or total < 0:
        raise YDContentError(f'YD returned invalid pagination for {path}.')
    return rows, total


def active_product_categories():
    data = request_json(f'{YD_ORIGIN}/api/store/{MAIN_STORE}/product-categories')
    if not isinstance(data, list) or any(not isinstance(row, dict) for row in data):
        raise YDContentError('YD returned an invalid store category list.')
    categories = {}
    for row in data:
        if not is_published(row):
            continue
        category_no = row.get('productCategoryNo')
        if type(category_no) is not int or category_no <= 0:
            raise YDContentError('YD returned an invalid public product category.')
        categories[category_no] = row
    return categories


def fetch_category_new_products(category_no):
    path = f'/api/store/{MAIN_STORE}/{category_no}'
    products = []
    page = 1
    total_pages = 1
    while page <= total_pages:
        rows, total_pages = get_listing(path, limit=100, page=page, searchText='')
        if total_pages > 20:
            raise YDContentError('YD returned too many pages to verify its new products.')
        for row in rows:
            if row.get('isNew') is True and is_published(row):
                if type(row.get('productNo')) is not int or row['productNo'] <= 0:
                    raise YDContentError('YD returned a new product without a product number.')
                products.append((row, category_no))
        page += 1
    return products


def adapt_public_product(row, category):
    image = first_text(row, ('imageUrl', 'imgUrl', 'thumbUrl', 'thumbnailUrl')) or file_image(row.get('file'))
    if not image and isinstance(row.get('files'), list):
        image = next((image for file in row['files'] if (image := file_image(file))), '')
    return {
        'name_kr': first_text(row, ('nameKr', 'productName', 'name', 'title')),
        'name_vn': first_text(row, ('nameVn',)),
        'name_en': first_text(row, ('nameEn',)),
        'category_kr': first_text(category, ('categoryKr', 'name')),
        'category_vn': first_text(category, ('categoryVn',)),
        'category_en': first_text(category, ('categoryEn',)),
        'price': product_price(row),
        'image_url': image,
    }


def fetch_public_products():
    categories = active_product_categories()
    with ThreadPoolExecutor(max_workers=4) as pool:
        matches = [pair for group in pool.map(fetch_category_new_products, categories) for pair in group]
    matches.sort(
        key=lambda pair: (first_text(pair[0], ('regDate',)), pair[0]['productNo']),
        reverse=True,
    )
    products = {}
    for row, category_no in matches:
        product_no = row['productNo']
        if product_no in products:
            continue
        category = categories.get(row.get('productCategoryNo'), categories[category_no])
        products[product_no] = adapt_public_product(row, category)
        if len(products) == NEW_PRODUCT_LIMIT:
            break
    return list(products.values())


def adapt_promotion(row):
    return {
        'store_no': row.get('storeNo'),
        'title': first_text(row, ('titleKr', 'title', 'subject', 'name')),
        'title_vn': first_text(row, ('titleVn',)),
        'title_en': first_text(row, ('titleEn',)),
        'body': first_text(row, ('contentKr', 'body', 'content')),
        'body_vn': first_text(row, ('contentVn',)),
        'body_en': first_text(row, ('contentEn',)),
        'published_at': first_text(row, ('regDate', 'createdAt', 'publishedAt', 'startDate')),
        'link_url': f'{SHOP_ORIGIN}/shop/{MAIN_STORE}/product',
    }



def public_store_hours(row):
    schedule = row.get('businessSchedule') or row.get('businessDays')
    if not isinstance(schedule, list) or not schedule:
        return ''
    intervals = set()
    for day in schedule:
        if not isinstance(day, dict) or day.get('isClosed') is True:
            return ''
        opening = first_text(day, ('open',))[:5]
        closing = first_text(day, ('close',))[:5]
        if not re.fullmatch(r'(?:[01]\d|2[0-3]):[0-5]\d', opening):
            return ''
        if not re.fullmatch(r'(?:(?:[01]\d|2[0-3]):[0-5]\d|24:00)', closing):
            return ''
        intervals.add(f'{opening} - {closing}')
    return intervals.pop() if len(intervals) == 1 else ''


def is_public_youth_market_branch(row):
    names = [first_text(row, (key,)) for key in ('nameKr', 'nameVn', 'nameEn')]
    brand = re.compile(r'^\W*(?:청년\s*마켓|youth\s*market)', re.IGNORECASE)
    test_name = re.compile(r'테스트|\btest\b|thử nghiệm', re.IGNORECASE)
    return (
        row.get('isShow') is True
        and row.get('hasOffline') is True
        and is_published(row)
        and any(brand.match(name) for name in names)
        and not any(test_name.search(name) for name in names)
    )


def listed_branch_numbers():
    numbers = set()
    page = 1
    last_page = 1
    while page <= last_page:
        rows, last_page = get_listing('/admin/store', searchText='청년', limit=50, page=page)
        if last_page > 20:
            raise YDContentError('YD returned too many pages to verify its public branch list.')
        for row in rows:
            if is_public_youth_market_branch(row):
                store_no = row.get('storeNo')
                if type(store_no) is not int or store_no <= 0:
                    raise YDContentError('YD returned a public Youth Market branch without a store number.')
                numbers.add(store_no)
        page += 1
    return sorted(numbers)


def fetch_public_stores():
    stores = []
    for store_no in listed_branch_numbers():
        row = request_json(f'{YD_ORIGIN}/api/store/{store_no}')
        if not isinstance(row, dict) or row.get('storeNo') != store_no:
            raise YDContentError(f'YD returned invalid details for store {store_no}.')
        if not is_public_youth_market_branch(row):
            continue
        name = translated(first_text(row, ('nameKr',)), first_text(row, ('nameVn',)), first_text(row, ('nameEn',)))
        address = first_text(row, ('address', 'addressDetail'))
        if not (name and address):
            raise YDContentError(f'YD did not provide a public name and address for store {store_no}.')
        store = {'name': name, 'address': address}
        phone = first_text(row, ('phone',))
        if phone:
            local_phone = re.fullmatch(r'84\+(0[0-9]{9})', phone)
            store['phone'] = local_phone.group(1) if local_phone else phone
        hours = public_store_hours(row)
        if hours:
            store['hours'] = hours
        files = row.get('files')
        if isinstance(files, list):
            image = next((url for file in files if (url := public_url(file_image(file), YD_ORIGIN))), '')
            if image:
                store['image'] = image
        stores.append(store)
    return stores


def homepage_listing(path, keep, count, **params):
    selected = []
    page = 1
    total = 1
    while page <= min(total, 20) and len(selected) < count:
        rows, total = get_listing(path, limit=50, page=page, **params)
        selected.extend(row for row in rows if is_published(row) and keep(row))
        page += 1
    return selected[:count]


def fetch_public_content():
    raw_banners = homepage_listing('/admin/banner', banner_for_main_store, 10)
    raw_promotions = homepage_listing('/admin/promo', promotion_for_main_store, 5,
                                      startDate='', endDate='', searchText='')
    banners = [
        {
            'store_no': row.get('storeNo'),
            'title': first_text(row, ('titleKr', 'titleVn', 'title')),
            'image_url': file_image(row.get('fileKr')) or file_image(row.get('file')),
            'image_url_vn': file_image(row.get('fileVn')),
            'link_url': public_url(first_text(row, ('linkUrl', 'url', 'targetUrl')), SHOP_ORIGIN),
        }
        for row in raw_banners
    ]
    content = normalize_feed(
        {
            'ok': True,
            'banners': banners,
            'new_products': fetch_public_products(),
            'promotions': [adapt_promotion(row) for row in raw_promotions],
        },
        YD_ORIGIN,
    )
    content['stores'] = fetch_public_stores()
    return content
