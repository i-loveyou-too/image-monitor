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
  source_price: number | null;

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
