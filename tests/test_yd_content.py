"""Protect the YD feed contract and verify that public pages get new content."""
import json
from pathlib import Path
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlsplit

import build
from yd_content import NoRedirect, YDContentError, fetch_content, normalize_feed


URL = 'https://yd.example.com/api/site_content.php'
KEY = 'fixture-publication-key-not-a-real-secret'
OUTPUT = Path(__file__).resolve().parents[1] / '.test-output' / 'yd-content-render'


def feed():
    return {
        'ok': True,
        'banners': [{
            'title': 'New banner',
            'image_url': 'uploads/banner-ko.jpg',
            'image_url_vn': '/uploads/banner-vi.jpg',
        }],
        'new_products': [{
            'name_kr': '새 상품',
            'name_vn': 'Sản phẩm mới',
            'category_vn': 'Thực phẩm',
            'price': 16900.0,
            'image_url': 'https://cdn.example.com/product.jpg?api_key=private',
            'barcode': 'private-product-barcode',
        }],
        'notices': [{
            'title': 'New notice',
            'body': '<p>Read <b>this</b></p><script>never publish raw script</script>',
            'body_vn': 'Thông báo mới',
            'published_at': '2026-12-30 11:37:00',
            'link_url': 'https://shop.example.com/public',
        }],
        'reviews': [{'author': 'unrequested-data'}],
        'source_errors': {'franchise_stores': 'unrelated upstream issue'},
    }


class YDContentTests(unittest.TestCase):
    def test_public_feed_is_rendered_in_all_languages(self):
        content = normalize_feed(feed(), URL)
        self.assertEqual(content['new_products'][0]['price'], 16900)
        self.assertNotIn('image', content['new_products'][0])
        self.assertEqual(set(content), {'banners', 'new_products', 'promotions'})
        build.build(output=OUTPUT, synced_content=content)

        for lang in ('ko', 'vi', 'en'):
            page = (OUTPUT / lang / 'index.html').read_text(encoding='utf-8')
            banner = 'banner-vi.jpg' if lang == 'vi' else 'banner-ko.jpg'
            self.assertIn('https://yd.example.com/uploads/' + banner, page)
            self.assertIn('Sản phẩm mới' if lang == 'vi' else '새 상품', page)
            self.assertIn('Thông báo mới' if lang == 'vi' else 'Read this', page)
            self.assertIn('2026-12-30', page)
            self.assertIn('id="inquiryForm"', page)
            for private in ('api_key=private', 'private-product-barcode', 'unrequested-data', 'never publish raw script'):
                self.assertNotIn(private, page)

    def test_failed_or_missing_selected_source_stops_refresh(self):
        sources = feed()
        sources['source_errors']['promotions'] = 'contains private upstream diagnostics'
        with self.assertRaisesRegex(YDContentError, r'^YD could not refresh: promotions$'):
            normalize_feed(sources, URL)

        sources = feed()
        del sources['new_products']
        with self.assertRaisesRegex(YDContentError, 'invalid new_products'):
            normalize_feed(sources, URL)

        sources = feed()
        sources['notices'] = []
        sources['promotions'] = [{'title': 'An old promotion'}]
        self.assertEqual(normalize_feed(sources, URL)['promotions'], [])

    @patch('yd_content.request_json')
    def test_public_routes_use_store_new_flags_and_deduplicate_products(self, request):
        def listing(rows, pages=1):
            return {'list': rows, 'pageInfo': {'totalPage': pages}}

        new_item = {
            'productNo': 12, 'productCategoryNo': 222, 'nameKr': 'New item', 'nameVn': 'Mặt hàng mới',
            'isShow': True, 'isNew': True, 'regDate': '2026-12-30T09:30:00',
            'price': 19900, 'discountPrice': 16900, 'file': {'storedFileName': 'product.png'},
        }

        def response(url):
            parsed = urlsplit(url)
            args = parse_qs(parsed.query)
            self.assertEqual(parsed.hostname, 'server.youthmarketvn.com')
            if parsed.path == '/admin/banner':
                return listing([
                    {'isActive': True, 'titleKr': 'Homepage banner', 'fileKr': {'storedFileName': 'public.png'}},
                    {'isActive': False, 'titleKr': 'Hidden banner', 'fileKr': {'storedFileName': 'hidden.png'}},
                ])
            if parsed.path == '/admin/notice':
                return listing([{'isShow': True, 'titleKr': 'A real notice', 'contentKr': 'Public message'}])
            if parsed.path == '/admin/promo':
                return listing([
                    {'isActive': True, 'isShow': True, 'storeNo': 3, 'contentKr': 'Published store promo'},
                    {'isActive': True, 'isShow': True, 'storeNo': 42, 'contentKr': 'Other store promo'},
                    {'isActive': True, 'isShow': False, 'storeNo': 1, 'contentKr': 'Private draft'},
                ])
            if parsed.path in ('/api/store/1', '/api/store/3'):
                number = int(parsed.path.rsplit('/', 1)[1])
                return {
                    'storeNo': number, 'isShow': True, 'isActive': True, 'isWork': number == 1,
                    'nameKr': '스카이가든점' if number == 1 else '안푸점',
                    'nameVn': 'Sky Garden' if number == 1 else 'An Phu',
                    'nameEn': 'Sky Garden' if number == 1 else 'An Phu',
                    'address': '94 Le Van Thiem' if number == 1 else '13 Duong so 14',
                    'phone': '84+0123456789',
                    'businessSchedule': [{'day': 'WEEK', 'open': '07:00:00', 'close': '23:40:00'}],
                    'files': [{'storedFileName': f'store-{number}.jpg'}],
                }
            if parsed.path == '/api/store/1/product-categories':
                return [
                    {'productCategoryNo': 111, 'categoryKr': 'Groceries', 'isActive': True},
                    {'productCategoryNo': 222, 'categoryKr': 'Snacks', 'isActive': True},
                    {'productCategoryNo': 333, 'categoryKr': 'Hidden', 'isActive': False},
                ]
            if parsed.path == '/api/store/1/111':
                if args['page'] == ['1']:
                    return listing([
                        new_item,
                        {'nameKr': 'Ordinary product', 'isNew': False},
                        {'nameKr': 'Hidden product', 'isNew': True, 'isShow': False},
                    ], pages=2)
                return listing([
                    {'productNo': 11, 'nameKr': 'Earlier new item', 'isNew': True, 'regDate': '2026-12-29T10:00:00'},
                ], pages=2)
            self.assertEqual(parsed.path, '/api/store/1/222')
            return listing([
                new_item,
                {'productNo': 13, 'nameKr': 'Newest item', 'isNew': True, 'regDate': '2026-12-30T10:00:00'},
            ])

        request.side_effect = response
        filtered = fetch_content()
        self.assertEqual([item['alt'] for item in filtered['banners']], ['Homepage banner'])
        self.assertTrue(filtered['banners'][0]['image'].endswith('/origin/public.png'))
        self.assertEqual([item['title'] for item in filtered['promotions']], ['A real notice', 'Published store promo'])
        products = filtered['new_products']
        self.assertEqual([item['name'] if isinstance(item['name'], str) else item['name']['ko'] for item in products],
                         ['Newest item', 'New item', 'Earlier new item'])
        self.assertEqual(products[1]['name']['vi'], 'Mặt hàng mới')
        self.assertEqual(products[1]['category'], 'Snacks')
        self.assertEqual(products[1]['price'], 16900)
        self.assertEqual([store['name']['ko'] for store in filtered['stores']], ['스카이가든점', '안푸점'])
        self.assertEqual(filtered['stores'][1]['name']['en'], 'An Phu')
        self.assertEqual(filtered['stores'][1]['address'], '13 Duong so 14')
        self.assertEqual(filtered['stores'][1]['hours'], '07:00 - 23:40')
        self.assertEqual(filtered['stores'][1]['phone'], '0123456789')
        self.assertTrue(filtered['stores'][1]['image'].endswith('/origin/store-3.jpg'))
        build.build(output=OUTPUT, synced_content=filtered)
        english = (OUTPUT / 'en/index.html').read_text(encoding='utf-8')
        self.assertIn('data-name="An Phu"', english)
        self.assertIn('data-address="13 Duong so 14"', english)
        self.assertIn('data-embed="https://www.google.com/maps?q=13+Duong+so+14', english)
        self.assertEqual(request.call_count, 9)

    @patch('yd_content.build_opener')
    def test_fetch_sends_header_only_to_configured_https_url(self, opener_factory):
        opener = opener_factory.return_value
        opener.open.return_value.__enter__.return_value.read.return_value = json.dumps(feed()).encode()
        fetch_content(URL, KEY)
        self.assertIsInstance(opener_factory.call_args.args[0], NoRedirect)
        request = opener.open.call_args.args[0]
        self.assertEqual(request.full_url, URL)
        self.assertEqual(request.get_method(), 'GET')
        self.assertEqual(dict((k.lower(), v) for k, v in request.header_items())['x-api-key'], KEY)

        opener.open.side_effect = HTTPError(URL, 302, 'redirect', {}, None)
        with self.assertRaisesRegex(YDContentError, r'^YD content request failed \(HTTP 302\)\.$'):
            fetch_content(URL, KEY)
        self.assertIsNone(NoRedirect().redirect_request(None, None, 302, 'redirect', {}, 'https://other.example/'))
        with self.assertRaises(YDContentError):
            fetch_content('http://yd.example.com/api/site_content.php', KEY)


if __name__ == '__main__':
    unittest.main()

