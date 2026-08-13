import type {
  CollectedImageOut,
  CrawlJobOut,
  CrawlJobSummary,
  CrawlBatchOut,
  ImportConfirmOut,
  ImportPreviewOut,
  ImportPreviewRow,
  SellerCreate,
  SellerOut,
} from "./types";

// NEXT_PUBLIC_API_BASE must point at the FastAPI backend (see backend/main.py).
// No default is hardcoded here beyond localhost:8000 (the port documented in
// the backend README) so a misconfigured env is obvious rather than silently
// hitting the wrong host in production.
const API_BASE = process.env.NEXT_PUBLIC_API_BASE ?? "http://localhost:8000";

export function apiUrl(path: string | null | undefined): string | null {
  if (!path) return null;
  if (/^https?:\/\//i.test(path)) return path;
  return `${API_BASE}${path}`;
}

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: { "Content-Type": "application/json", ...init?.headers },
    cache: "no-store",
  });
  if (!res.ok) {
    const body = await res.text().catch(() => "");
    throw new ApiError(res.status, body || res.statusText);
  }
  return res.json() as Promise<T>;
}

// --- /sellers ---------------------------------------------------------

export function listSellers(): Promise<SellerOut[]> {
  return request<SellerOut[]>("/sellers");
}

export function getSeller(id: string): Promise<SellerOut> {
  return request<SellerOut>(`/sellers/${id}`);
}

export function createSeller(payload: SellerCreate): Promise<SellerOut> {
  return request<SellerOut>("/sellers", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function deleteSeller(id: string): Promise<{ ok: boolean }> {
  return request<{ ok: boolean }>(`/sellers/${id}`, { method: "DELETE" });
}

export function triggerCrawl(id: string): Promise<CrawlJobOut> {
  return request<CrawlJobOut>(`/sellers/${id}/crawl`, { method: "POST" });
}

export function listSellerImages(id: string): Promise<CollectedImageOut[]> {
  return request<CollectedImageOut[]>(`/sellers/${id}/images`);
}

export function listSellerJobs(id: string): Promise<CrawlJobSummary[]> {
  return request<CrawlJobSummary[]>(`/sellers/${id}/jobs`);
}

// --- /jobs --------------------------------------------------------------

export function listJobs(): Promise<CrawlJobSummary[]> {
  return request<CrawlJobSummary[]>("/jobs");
}

export function getJobMetadata(id: string): Promise<Record<string, unknown>> {
  return request<Record<string, unknown>>(`/jobs/${id}/metadata`);
}

// --- /crawl-batches -----------------------------------------------------

export function createCrawlBatch(targetIds: string[]): Promise<CrawlBatchOut> {
  return request<CrawlBatchOut>("/crawl-batches", {
    method: "POST",
    body: JSON.stringify({ target_ids: targetIds }),
  });
}

export function getActiveCrawlBatch(): Promise<CrawlBatchOut | null> {
  return request<CrawlBatchOut | null>("/crawl-batches/active");
}

export function getLatestCrawlBatch(): Promise<CrawlBatchOut | null> {
  return request<CrawlBatchOut | null>("/crawl-batches/latest");
}

export function getCrawlBatch(id: string): Promise<CrawlBatchOut> {
  return request<CrawlBatchOut>(`/crawl-batches/${id}`);
}

export function retryFailedCrawlBatch(id: string): Promise<CrawlBatchOut> {
  return request<CrawlBatchOut>(`/crawl-batches/${id}/retry-failed`, { method: "POST" });
}

// --- /imports -----------------------------------------------------------

export async function previewImport(file: File): Promise<ImportPreviewOut> {
  const form = new FormData();
  form.append("file", file);
  const res = await fetch(`${API_BASE}/imports/preview`, {
    method: "POST",
    body: form,
    cache: "no-store",
  });
  if (!res.ok) {
    const body = await res.text().catch(() => "");
    throw new ApiError(res.status, body || res.statusText);
  }
  return res.json() as Promise<ImportPreviewOut>;
}

export function confirmImport(originalFilename: string, rows: ImportPreviewRow[]): Promise<ImportConfirmOut> {
  return request<ImportConfirmOut>("/imports/confirm", {
    method: "POST",
    body: JSON.stringify({ original_filename: originalFilename, rows }),
  });
}
