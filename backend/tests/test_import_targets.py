import io
import sys
import unittest
from pathlib import Path

from openpyxl import Workbook
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import models
import schemas
from database import Base
from import_targets import build_preview, confirm_import


def seller_to_out(seller: models.Seller) -> schemas.SellerOut:
    return schemas.SellerOut.model_validate(seller)


class ImportTargetsTest(unittest.TestCase):
    def setUp(self):
        engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
        Base.metadata.create_all(bind=engine)
        self.Session = sessionmaker(bind=engine)

    def test_csv_parsing_aliases_and_preview_statuses(self):
        db = self.Session()
        db.add(models.Seller(platform="smartstore", product_url="https://smartstore.naver.com/store/products/1"))
        db.commit()

        csv_bytes = (
            "Seller Name,Product Name,URL,Image URL,Detection,Price\n"
            "기존판매자,기존상품,https://smartstore.naver.com/store/products/1,https://img/1.jpg,match,\"12,000\"\n"
            "옥션판매자,옥션상품,https://itempage3.auction.co.kr/DetailView.aspx?itemno=B509999878,https://img/2.jpg,new,10000\n"
            "없는URL,상품,,https://img/3.jpg,new,3000\n"
            "외부,상품,https://example.com/product/1,https://img/4.jpg,new,4000\n"
            "깨짐,상품,not-a-url,https://img/5.jpg,new,5000\n"
        ).encode("utf-8-sig")

        preview = build_preview(db, "targets.csv", csv_bytes)

        self.assertEqual(preview.summary.total_rows, 5)
        self.assertEqual(preview.summary.new_rows, 1)
        self.assertEqual(preview.summary.duplicate_rows, 1)
        self.assertEqual(preview.summary.invalid_rows, 3)
        self.assertEqual(preview.rows[0].status_label, "이미 등록됨")
        self.assertEqual(preview.rows[1].platform, "auction")
        self.assertEqual(preview.rows[2].status_label, "URL 없음")
        self.assertEqual(preview.rows[3].status_label, "지원하지 않는 URL")
        self.assertEqual(preview.rows[4].status_label, "잘못된 URL")

    def test_xlsx_parsing_aliases_db_import_and_duplicate_reupload(self):
        db = self.Session()
        workbook = Workbook()
        sheet = workbook.active
        sheet.append(["Platform", "seller_name", "Product URL", "ProductName", "ImageUrl", "Detection", "Price"])
        sheet.append([
            "csv값무시",
            "스마트판매자",
            "https://smartstore.naver.com/store/products/2",
            "스마트상품",
            "https://img/2.jpg",
            "match",
            "19,900",
        ])
        sheet.append([
            "csv값무시",
            "지마켓판매자",
            "https://item.gmarket.co.kr/Item?goodscode=4742636434",
            "지마켓상품",
            "https://img/3.jpg",
            "match",
            25000,
        ])
        buffer = io.BytesIO()
        workbook.save(buffer)

        preview = build_preview(db, "targets.xlsx", buffer.getvalue())
        self.assertEqual(preview.summary.new_rows, 2)
        self.assertEqual(preview.rows[0].platform, "smartstore")
        self.assertEqual(preview.rows[1].platform, "gmarket")

        result = confirm_import(
            db,
            schemas.ImportConfirmIn(original_filename=preview.original_filename, rows=preview.rows),
            seller_to_out,
        )
        self.assertEqual(result.inserted_rows, 2)
        self.assertEqual(db.query(models.UploadBatch).count(), 1)
        self.assertEqual(db.query(models.Seller).count(), 2)

        seller = db.query(models.Seller).filter(models.Seller.platform == "smartstore").first()
        self.assertEqual(seller.source_product_name, "스마트상품")
        self.assertEqual(seller.source_image_url, "https://img/2.jpg")
        self.assertEqual(seller.source_detection, "match")
        self.assertEqual(seller.source_price, 19900)

        duplicate_preview = build_preview(db, "targets.xlsx", buffer.getvalue())
        self.assertEqual(duplicate_preview.summary.new_rows, 0)
        self.assertEqual(duplicate_preview.summary.duplicate_rows, 2)


if __name__ == "__main__":
    unittest.main()
