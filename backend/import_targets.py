from __future__ import annotations

import csv
import io
from dataclasses import dataclass
from urllib.parse import urlsplit, urlunsplit

from openpyxl import load_workbook
from sqlalchemy.orm import Session

import models
import schemas
from adapters.registry import identify_adapter_for_url


COLUMN_ALIASES = {
    "platform": "platform",
    "sellername": "seller_name",
    "sellername": "seller_name",
    "seller_name": "seller_name",
    "productname": "product_name",
    "product_name": "product_name",
    "producturl": "product_url",
    "product_url": "product_url",
    "url": "product_url",
    "imageurl": "image_url",
    "image_url": "image_url",
    "detection": "detection",
    "price": "price",
}


@dataclass
class ParsedRow:
    row_number: int
    values: dict[str, str | None]


def parse_upload_file(filename: str, content: bytes) -> list[ParsedRow]:
    lower = filename.lower()
    if lower.endswith(".csv"):
        return _parse_csv(content)
    if lower.endswith(".xlsx"):
        return _parse_xlsx(content)
    raise ValueError("지원하지 않는 파일 형식입니다. CSV 또는 XLSX 파일을 업로드해주세요.")


def build_preview(db: Session, filename: str, content: bytes) -> schemas.ImportPreviewOut:
    parsed_rows = parse_upload_file(filename, content)
    existing_urls = _existing_url_set(db)
    seen_urls: set[str] = set()
    preview_rows = [
        _preview_row(row, existing_urls=existing_urls, seen_urls=seen_urls)
        for row in parsed_rows
    ]
    new_count = sum(1 for row in preview_rows if row.status == "new")
    duplicate_count = sum(1 for row in preview_rows if row.status == "duplicate")
    invalid_count = sum(1 for row in preview_rows if row.status == "invalid")
    return schemas.ImportPreviewOut(
        original_filename=filename,
        summary=schemas.ImportPreviewSummary(
            total_rows=len(preview_rows),
            new_rows=new_count,
            duplicate_rows=duplicate_count,
            invalid_rows=invalid_count,
        ),
        rows=preview_rows,
    )


def confirm_import(
    db: Session,
    payload: schemas.ImportConfirmIn,
    seller_to_out,
) -> schemas.ImportConfirmOut:
    existing_urls = _existing_url_set(db)
    seen_urls: set[str] = set()
    rows = [
        _revalidate_confirm_row(row, existing_urls=existing_urls, seen_urls=seen_urls)
        for row in payload.rows
    ]
    valid_rows = [row for row in rows if row.status == "new"]
    duplicate_rows = [row for row in rows if row.status == "duplicate"]
    invalid_rows = [row for row in rows if row.status == "invalid"]

    batch = models.UploadBatch(
        original_filename=payload.original_filename,
        total_rows=len(rows),
        valid_rows=len(valid_rows),
        duplicate_rows=len(duplicate_rows),
        invalid_rows=len(invalid_rows),
    )
    db.add(batch)
    db.flush()

    sellers: list[models.Seller] = []
    for row in valid_rows:
        seller = models.Seller(
            upload_batch_id=batch.id,
            platform=row.platform or "unknown",
            seller_name=row.seller_name,
            product_url=row.product_url or "",
            source_platform_name=row.source_platform_name,
            source_seller_name=row.seller_name,
            source_product_name=row.product_name,
            source_image_url=row.image_url,
            source_detection=row.detection,
            source_price=row.price,
            status="pending",
        )
        db.add(seller)
        sellers.append(seller)

    db.commit()
    for seller in sellers:
        db.refresh(seller)

    return schemas.ImportConfirmOut(
        batch_id=batch.id,
        inserted_rows=len(sellers),
        duplicate_rows=len(duplicate_rows),
        invalid_rows=len(invalid_rows),
        sellers=[seller_to_out(seller) for seller in sellers],
    )


def normalize_product_url(value: str | None) -> str | None:
    if not value:
        return None
    value = value.strip()
    if not value:
        return None
    try:
        parts = urlsplit(value)
    except ValueError:
        return None
    if parts.scheme.lower() not in {"http", "https"} or not parts.netloc:
        return None
    netloc = parts.netloc.lower()
    path = parts.path.rstrip("/") or parts.path
    return urlunsplit((parts.scheme.lower(), netloc, path, parts.query, ""))


def _parse_csv(content: bytes) -> list[ParsedRow]:
    text = content.decode("utf-8-sig")
    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        return []
    return [
        ParsedRow(row_number=index, values=_canonicalize_row(row))
        for index, row in enumerate(reader, start=2)
        if any((value or "").strip() for value in row.values())
    ]


def _parse_xlsx(content: bytes) -> list[ParsedRow]:
    workbook = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    sheet = workbook.active
    rows = sheet.iter_rows(values_only=True)
    headers = next(rows, None)
    if not headers:
        return []
    header_names = [str(header).strip() if header is not None else "" for header in headers]
    parsed: list[ParsedRow] = []
    for index, row in enumerate(rows, start=2):
        raw = {
            header: _cell_to_string(value)
            for header, value in zip(header_names, row)
            if header
        }
        if any((value or "").strip() for value in raw.values()):
            parsed.append(ParsedRow(row_number=index, values=_canonicalize_row(raw)))
    workbook.close()
    return parsed


def _canonicalize_row(row: dict[str, object]) -> dict[str, str | None]:
    result: dict[str, str | None] = {}
    for key, value in row.items():
        canonical = COLUMN_ALIASES.get(_normalize_header(key))
        if canonical:
            result[canonical] = _cell_to_string(value)
    return result


def _normalize_header(value: object) -> str:
    return "".join(ch for ch in str(value or "").lower() if ch.isalnum() or ch == "_")


def _cell_to_string(value: object) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _preview_row(
    row: ParsedRow,
    *,
    existing_urls: set[str],
    seen_urls: set[str],
) -> schemas.ImportPreviewRow:
    values = row.values
    original_url = values.get("product_url")
    normalized_url = normalize_product_url(original_url)
    if not original_url:
        return _invalid_row(row, "URL 없음", "product_url_required")
    if not normalized_url:
        return _invalid_row(row, "잘못된 URL", "invalid_product_url")

    adapter_info = identify_adapter_for_url(normalized_url)
    if adapter_info is None:
        return _invalid_row(row, "지원하지 않는 URL", "unsupported_url", product_url=normalized_url)

    if normalized_url in existing_urls or normalized_url in seen_urls:
        seen_urls.add(normalized_url)
        return _row_from_values(
            row,
            status="duplicate",
            status_label="이미 등록됨",
            platform=adapter_info["platform"],
            product_url=normalized_url,
            reason="duplicate_product_url",
        )

    seen_urls.add(normalized_url)
    return _row_from_values(
        row,
        status="new",
        status_label="신규",
        platform=adapter_info["platform"],
        product_url=normalized_url,
        reason=None,
    )


def _revalidate_confirm_row(
    row: schemas.ImportPreviewRow,
    *,
    existing_urls: set[str],
    seen_urls: set[str],
) -> schemas.ImportPreviewRow:
    parsed = ParsedRow(
        row_number=row.row_number,
        values={
            "platform": row.source_platform_name,
            "seller_name": row.seller_name,
            "product_name": row.product_name,
            "product_url": row.product_url,
            "image_url": row.image_url,
            "detection": row.detection,
            "price": str(row.price) if row.price is not None else None,
        },
    )
    return _preview_row(parsed, existing_urls=existing_urls, seen_urls=seen_urls)


def _invalid_row(
    row: ParsedRow,
    status_label: str,
    reason: str,
    *,
    product_url: str | None = None,
) -> schemas.ImportPreviewRow:
    return _row_from_values(
        row,
        status="invalid",
        status_label=status_label,
        platform=None,
        product_url=product_url or row.values.get("product_url"),
        reason=reason,
    )


def _row_from_values(
    row: ParsedRow,
    *,
    status: str,
    status_label: str,
    platform: str | None,
    product_url: str | None,
    reason: str | None,
) -> schemas.ImportPreviewRow:
    values = row.values
    return schemas.ImportPreviewRow(
        row_number=row.row_number,
        status=status,
        status_label=status_label,
        platform=platform,
        seller_name=values.get("seller_name"),
        product_name=values.get("product_name"),
        product_url=product_url,
        image_url=values.get("image_url"),
        detection=values.get("detection"),
        price=_parse_price(values.get("price")),
        source_platform_name=values.get("platform"),
        reason=reason,
    )


def _parse_price(value: str | None) -> int | None:
    if not value:
        return None
    digits = "".join(ch for ch in value if ch.isdigit())
    return int(digits) if digits else None


def _existing_url_set(db: Session) -> set[str]:
    rows = db.query(models.Seller.product_url).all()
    return {
        normalized
        for (url,) in rows
        if (normalized := normalize_product_url(url))
    }
