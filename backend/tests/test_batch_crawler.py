import sys
import unittest
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import models
from batch_crawler import _run_batch, create_crawl_batch
from database import Base


class BatchCrawlerTest(unittest.TestCase):
    def setUp(self):
        engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
        Base.metadata.create_all(bind=engine)
        self.Session = sessionmaker(bind=engine)

    def test_sequential_worker_continues_after_failure(self):
        db = self.Session()
        sellers = [
            models.Seller(platform="smartstore", product_url="https://smartstore.naver.com/a/products/1"),
            models.Seller(platform="auction", product_url="https://itempage3.auction.co.kr/DetailView.aspx?itemno=A"),
            models.Seller(platform="gmarket", product_url="https://item.gmarket.co.kr/Item?goodscode=1"),
        ]
        db.add_all(sellers)
        db.commit()
        for seller in sellers:
            db.refresh(seller)

        batch = create_crawl_batch(db, [seller.id for seller in sellers])
        order: list[str] = []
        max_running = 0

        def fake_run_crawl(session, seller):
            nonlocal max_running
            running = (
                session.query(models.CrawlBatchItem)
                .filter(models.CrawlBatchItem.batch_id == batch.id)
                .filter(models.CrawlBatchItem.status == "running")
                .count()
            )
            max_running = max(max_running, running)
            order.append(seller.platform)
            job = models.CrawlJob(seller_id=seller.id, status="success", status_reason="saved_valid_images:1")
            if seller.platform == "auction":
                job.status = "failed"
                job.status_reason = "crawl_exception"
            session.add(job)
            session.commit()
            session.refresh(job)
            return job

        _run_batch(db, batch.id, fake_run_crawl)
        db.refresh(batch)
        items = (
            db.query(models.CrawlBatchItem)
            .filter(models.CrawlBatchItem.batch_id == batch.id)
            .order_by(models.CrawlBatchItem.order_index)
            .all()
        )

        self.assertEqual(order, ["smartstore", "auction", "gmarket"])
        self.assertEqual([item.status for item in items], ["success", "failed", "success"])
        self.assertEqual(batch.success_count, 2)
        self.assertEqual(batch.failed_count, 1)
        self.assertEqual(batch.status, "completed_with_errors")
        self.assertLessEqual(max_running, 1)

    def test_active_batch_blocks_second_batch(self):
        db = self.Session()
        seller = models.Seller(platform="smartstore", product_url="https://smartstore.naver.com/a/products/1")
        db.add(seller)
        db.commit()
        db.refresh(seller)

        create_crawl_batch(db, [seller.id])
        with self.assertRaises(RuntimeError):
            create_crawl_batch(db, [seller.id])


if __name__ == "__main__":
    unittest.main()
