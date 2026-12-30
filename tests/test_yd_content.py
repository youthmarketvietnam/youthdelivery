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
            'link_url': 'https://user.youthmarketvn.com/shop/1/product',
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
        'notices': [{'title': 'General announcement only', 'store_no': 1}],
        'promotions': [{
            'store_no': 1,
            'title': 'New promotion',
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
            for private in ('api_key=private', 'private-product-barcode', 'unrequested-data',
                            'never publish raw script', 'General announcement only'):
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
        sources['promotions'] = [{'title': 'Unassigned promotion'}, {'title': 'An Phu promotion', 'store_no': 3}]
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
                    {'isActive': True, 'titleKr': 'Homepage banner', 'url': '/shop/1/product',
                     'fileKr': {'storedFileName': 'public.png'}},
                    {'isActive': True, 'titleKr': 'An Phu banner', 'url': '/shop/3/product',
                     'fileKr': {'storedFileName': 'other.png'}},
                    {'isActive': True, 'titleKr': 'General banner', 'url': '/main',
                     'fileKr': {'storedFileName': 'general.png'}},
                    {'isActive': False, 'titleKr': 'Hidden banner', 'url': '/shop/1/product',
                     'fileKr': {'storedFileName': 'hidden.png'}},
                ])
            if parsed.path == '/admin/promo':
                return listing([
                    {'isActive': True, 'isShow': True, 'storeNo': 1, 'contentKr': 'Sky Garden promo'},
                    {'isActive': True, 'isShow': True, 'storeNo': 3, 'contentKr': 'An Phu promo'},
                    {'isActive': True, 'isShow': True, 'storeNo': 42, 'contentKr': 'Other store promo'},
                    {'isActive': True, 'isShow': False, 'storeNo': 1, 'contentKr': 'Private draft'},
                ])
            if parsed.path == '/admin/store':
                self.assertEqual(args['searchText'], ['청년'])
                if args['page'] == ['1']:
                    return listing([
                        {'storeNo': 1, 'nameKr': '청년마켓 스카이가든점', 'isShow': True, 'hasOffline': True},
                        {'storeNo': 3, 'nameKr': '청년마켓 안푸점', 'isShow': True, 'hasOffline': True},
                        {'storeNo': 42, 'nameKr': '다른 매장', 'isShow': True, 'hasOffline': True},
                        {'storeNo': 797, 'nameKr': '청년마켓 테스트점', 'isShow': True, 'hasOffline': True},
                        {'storeNo': 877, 'nameKr': '청년마켓 기프트샵', 'isShow': True, 'hasOffline': False},
                        {'storeNo': 4, 'nameKr': '청년마켓 달랏점', 'isShow': False, 'hasOffline': True},
                    ], pages=2)
                return listing([
                    {'storeNo': 869, 'nameKr': '청년마켓 공항점', 'isShow': True, 'hasOffline': True},
                    {'storeNo': 3, 'nameKr': '청년마켓 안푸점', 'isShow': True, 'hasOffline': True},
                ], pages=2)
            if parsed.path in ('/api/store/1', '/api/store/3', '/api/store/869'):
                number = int(parsed.path.rsplit('/', 1)[1])
                name_ko, name, address = {
                    1: ('청년마켓 스카이가든점', 'Sky Garden', '94 Le Van Thiem'),
                    3: ('청년마켓 안푸점', 'An Phu', '13 Duong so 14'),
                    869: ('청년마켓 공항점', 'Airport', '77 Le Trong Tan'),
                }[number]
                return {
                    'storeNo': number, 'isShow': True, 'isActive': True, 'hasOffline': True, 'isWork': number == 1,
                    'nameKr': name_ko, 'nameVn': name, 'nameEn': name,
                    'address': address,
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
        self.assertEqual(filtered['banners'][0]['link'], 'https://user.youthmarketvn.com/shop/1/product')
        self.assertEqual([item['title'] for item in filtered['promotions']], ['Sky Garden promo'])
        self.assertEqual(filtered['promotions'][0]['link'], 'https://user.youthmarketvn.com/shop/1/product')
        products = filtered['new_products']
        self.assertEqual([item['name'] if isinstance(item['name'], str) else item['name']['ko'] for item in products],
                         ['Newest item', 'New item', 'Earlier new item'])
        self.assertEqual(products[1]['name']['vi'], 'Mặt hàng mới')
        self.assertEqual(products[1]['category'], 'Snacks')
        self.assertEqual(products[1]['price'], 16900)
        self.assertEqual([store['name']['ko'] for store in filtered['stores']],
                         ['청년마켓 스카이가든점', '청년마켓 안푸점', '청년마켓 공항점'])
        self.assertEqual(filtered['stores'][0]['name']['en'], 'Sky Garden')
        self.assertEqual(filtered['stores'][0]['address'], '94 Le Van Thiem')
        self.assertEqual(filtered['stores'][0]['hours'], '07:00 - 23:40')
        self.assertEqual(filtered['stores'][0]['phone'], '0123456789')
        self.assertTrue(filtered['stores'][0]['image'].endswith('/origin/store-1.jpg'))
        build.build(output=OUTPUT, synced_content=filtered)
        english = (OUTPUT / 'en/index.html').read_text(encoding='utf-8')
        korean = (OUTPUT / 'ko/index.html').read_text(encoding='utf-8')
        self.assertIn('data-name="Sky Garden"', english)
        self.assertIn('data-name="An Phu"', english)
        self.assertIn('data-name="Airport"', english)
        self.assertIn('data-address="94 Le Van Thiem"', english)
        self.assertIn('data-embed="https://www.google.com/maps?q=94+Le+Van+Thiem', english)
        self.assertIn('data-embed="https://www.google.com/maps?q=13+Duong+so+14', english)
        self.assertIn('href="#notice">프로모션</a>', korean)
        self.assertNotIn('공지·프로모션', korean)
        self.assertEqual(request.call_count, 11)

    @patch('yd_content.fetch_public_stores', return_value=[])
    @patch('yd_content.build_opener')
    def test_fetch_sends_header_only_to_configured_https_url(self, opener_factory, fetch_stores):
        opener = opener_factory.return_value
        opener.open.return_value.__enter__.return_value.read.return_value = json.dumps(feed()).encode()
        fetch_content(URL, KEY)
        self.assertIsInstance(opener_factory.call_args.args[0], NoRedirect)
        request = opener.open.call_args.args[0]
        self.assertEqual(request.full_url, URL)
        self.assertEqual(request.get_method(), 'GET')
        fetch_stores.assert_called_once_with()
        self.assertEqual(dict((k.lower(), v) for k, v in request.header_items())['x-api-key'], KEY)

        opener.open.side_effect = HTTPError(URL, 302, 'redirect', {}, None)
        with self.assertRaisesRegex(YDContentError, r'^YD content request failed \(HTTP 302\)\.$'):
            fetch_content(URL, KEY)
        self.assertIsNone(NoRedirect().redirect_request(None, None, 302, 'redirect', {}, 'https://other.example/'))
        with self.assertRaises(YDContentError):
            fetch_content('http://yd.example.com/api/site_content.php', KEY)


if __name__ == '__main__':
    unittest.main()

