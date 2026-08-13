import unittest

from adapters.smartstore_cdp import parse_preloaded_state, parse_product_detail


class SmartstoreCdpParserTest(unittest.TestCase):
    def test_parse_preloaded_state_extracts_slug_product_and_channel(self):
        parsed = parse_preloaded_state(
            {
                "found": True,
                "store_slug": "japandragon",
                "brand_url": "japandragon",
                "channel_name": "일본 정품 재팬드래곤",
                "channel_no": 102683258,
                "product_id": 12310985938,
                "sync_nv_mid": 89855496655,
                "server_location_path": "/japandragon/products/12310985938",
                "product_name": "아디다스 삼바 OG 블랙 화이트 B75806 B75807",
                "sale_price": "129000",
                "images": ["https://example.test/main.jpg"],
            }
        )

        self.assertTrue(parsed["found"])
        self.assertEqual(parsed["store_slug"], "japandragon")
        self.assertEqual(parsed["brand_url"], "japandragon")
        self.assertEqual(parsed["channel_name"], "일본 정품 재팬드래곤")
        self.assertEqual(parsed["channel_no"], 102683258)
        self.assertEqual(parsed["product_id"], "12310985938")
        self.assertEqual(parsed["sync_nv_mid"], "89855496655")
        self.assertEqual(parsed["server_location_path"], "/japandragon/products/12310985938")
        self.assertEqual(parsed["sale_price"], 129000)

    def test_parse_product_detail_uses_preloaded_then_dom_fallbacks(self):
        preloaded = {
            "found": True,
            "store_slug": "japandragon",
            "brand_url": "japandragon",
            "channel_name": "일본 정품 재팬드래곤",
            "channel_no": 102683258,
            "product_id": "12310985938",
            "sync_nv_mid": "89855496655",
            "server_location_path": "/japandragon/products/12310985938",
            "product_name": None,
            "sale_price": None,
            "category": None,
            "images": [],
        }
        dom = {
            "og_title": "아디다스 삼바 OG 블랙 화이트 B75806 B75807 : 일본 정품 재팬드래곤",
            "og_image": "https://example.test/og.jpg",
            "price_text": "129,000원",
            "category": "패션잡화 > 신발",
            "images": [{"src": "https://example.test/detail.jpg"}],
        }

        parsed = parse_product_detail(
            preloaded,
            dom,
            {},
            "https://smartstore.naver.com/japandragon/products/12310985938",
            "fallback title",
        )

        self.assertEqual(parsed["product_id"], "12310985938")
        self.assertEqual(parsed["sync_nv_mid"], "89855496655")
        self.assertEqual(parsed["store_slug"], "japandragon")
        self.assertEqual(parsed["channel_no"], 102683258)
        self.assertEqual(parsed["product_name"], "아디다스 삼바 OG 블랙 화이트 B75806 B75807")
        self.assertEqual(parsed["price"], 129000)
        self.assertEqual(parsed["category"], "패션잡화 > 신발")
        self.assertEqual(parsed["images"][0], ("https://example.test/og.jpg", "main"))


if __name__ == "__main__":
    unittest.main()
