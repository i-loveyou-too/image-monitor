// Mirrors backend/schemas.py exactly. Do not add fields the API doesn't return.

export interface SellerCreate {
  platform: string;
  product_url: string;
  seller_name?: string | null;
  memo?: string | null;
}

export interface SellerOut {
  id: string;
  platform: string;
  product_url: string;
  seller_name: string | null;
  status: string;
  memo: string | null;
  created_at: string;

  source_platform_name: string | null;
  source_category: string | null;
  source_seller_name: string | null;
  source_product_name: string | null;
  source_image_url: string | null;
  source_detection: string | null;
  source_price: number | null;
  upload_batch_id: string | null;
  updated_at: string | null;

  scraped_platform: string | null;
  scraped_category: string | null;
  scraped_seller_name: string | null;
  seller_name_source: string | null;
  scraped_product_name: string | null;
  scraped_price: number | null;
  scraped_at: string | null;

  display_platform: string | null;
  display_category: string | null;
  display_seller_name: string | null;
  display_product_name: string | null;
  display_price: number | null;
}

export interface CrawlJobOut {
  id: string;
  seller_id: string;
  status: string;
  started_at: string | null;
  finished_at: string | null;
  error_message: string | null;
  final_page_url: string | null;
  screenshot_path: string | null;
  status_reason: string | null;
  page_full_url: string | null;
  detail_merged_url: string | null;
  metadata_url: string | null;
}

export interface CrawlJobSummary {
  id: string;
  seller_id: string;
  status: string;
  status_reason: string | null;
  started_at: string | null;
  finished_at: string | null;
  final_page_url: string | null;
  screenshot_path: string | null;
  page_full_url: string | null;
  detail_merged_url: string | null;
  metadata_url: string | null;
  collected_image_count: number;
  main_image_count: number;
  detail_image_count: number;
}

export interface CollectedImageOut {
  id: string;
  source_image_url: string;
  storage_path: string | null;
  image_url: string | null;
  image_hash: string | null;
  sha256_hash: string | null;
  image_role: string | null;
  width: number | null;
  height: number | null;
  display_order: number | null;
  collected_at: string;
}

export interface ImportPreviewRow {
  row_number: number;
  status: "new" | "duplicate" | "invalid";
  status_label: string;
  platform: string | null;
  seller_name: string | null;
  product_name: string | null;
  product_url: string | null;
  image_url: string | null;
  detection: string | null;
  price: number | null;
  source_platform_name: string | null;
  reason: string | null;
}

export interface ImportPreviewSummary {
  total_rows: number;
  new_rows: number;
  duplicate_rows: number;
  invalid_rows: number;
}

export interface ImportPreviewOut {
  original_filename: string;
  summary: ImportPreviewSummary;
  rows: ImportPreviewRow[];
}

export interface ImportConfirmOut {
  batch_id: string;
  inserted_rows: number;
  duplicate_rows: number;
  invalid_rows: number;
  sellers: SellerOut[];
}

export interface CrawlBatchTargetOut {
  id: string;
  platform: string;
  product_url: string;
  seller_name: string | null;
  display_platform: string | null;
  display_seller_name: string | null;
  display_product_name: string | null;
}

export interface CrawlBatchItemOut {
  id: string;
  batch_id: string;
  target_id: string;
  order_index: number;
  status: "pending" | "running" | "success" | "failed";
  status_reason: string | null;
  status_label: string;
  reason_label: string | null;
  crawl_job_id: string | null;
  started_at: string | null;
  finished_at: string | null;
  target: CrawlBatchTargetOut | null;
}

export interface CrawlBatchOut {
  id: string;
  status: "queued" | "running" | "completed" | "completed_with_errors" | "failed";
  status_label: string;
  total_count: number;
  success_count: number;
  failed_count: number;
  pending_count: number;
  running_count: number;
  completed_count: number;
  progress_percent: number;
  started_at: string | null;
  finished_at: string | null;
  created_at: string;
  current_item: CrawlBatchItemOut | null;
  items: CrawlBatchItemOut[];
}
