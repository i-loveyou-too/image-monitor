import unittest

from adapters.auction_cdp import parse_auction_product, resolve_auction_url
from adapters.gmarket_cdp import parse_gmarket_product, resolve_gmarket_url


class AuctionGmarketCdpParserTest(unittest.TestCase):
    def test_auction_resolves_gate_url_and_parses_fixture(self):
        self.assertEqual(
            resolve_auction_url("https://link.auction.co.kr/...?item-no=B509999878"),
            "https://itempage3.auction.co.kr/DetailView.aspx?itemno=B509999878",
        )
        parsed = parse_auction_product(
            {
                "final_url": "https://itempage3.auction.co.kr/DetailView.aspx?itemno=B509999878",
                "product_name": "Auction sample product",
                "seller_name": "auction seller",
                "price_text": "12,900원",
                "category": "생활 > 주방",
                "og_image": "https://pics.auction.co.kr/itemimage/main.jpg",
                "images": [{"src": "https://pics.auction.co.kr/itemimage/detail.jpg", "width": 800, "height": 1200}],
                "json_ld": [],
            }
        )
        self.assertEqual(parsed["product_id"], "B509999878")
        self.assertEqual(parsed["product_name"], "Auction sample product")
        self.assertEqual(parsed["seller_name"], "auction seller")
        self.assertEqual(parsed["price"], 12900)
        self.assertEqual(parsed["category"], "생활 > 주방")
        self.assertGreaterEqual(len(parsed["images"]), 2)

    def test_gmarket_resolves_gate_url_and_parses_fixture(self):
        self.assertEqual(
            resolve_gmarket_url("https://link.gmarket.co.kr/Gate/Some?item-no=4742636434&lcd=100000"),
            "https://item.gmarket.co.kr/Item?goodscode=4742636434&lcd=100000",
        )
        parsed = parse_gmarket_product(
            {
                "final_url": "https://item.gmarket.co.kr/Item?goodscode=4742636434",
                "product_name": "Gmarket sample product",
                "seller_name": "gmarket seller",
                "price_text": "25,500원",
                "category": "디지털 > PC",
                "og_image": "https://gdimg.gmarket.co.kr/4742636434/still/600",
                "images": [{"src": "https://gdimg.gmarket.co.kr/4742636434/detail.jpg", "width": 800, "height": 1200}],
                "json_ld": [],
            }
        )
        self.assertEqual(parsed["product_id"], "4742636434")
        self.assertEqual(parsed["product_name"], "Gmarket sample product")
        self.assertEqual(parsed["seller_name"], "gmarket seller")
        self.assertEqual(parsed["price"], 25500)
        self.assertEqual(parsed["category"], "디지털 > PC")
        self.assertGreaterEqual(len(parsed["images"]), 2)


if __name__ == "__main__":
    unittest.main()
