"use client";

import Link from "next/link";
import { FormEvent, ReactNode, useEffect, useMemo, useState } from "react";
import {
  ApiError,
  apiUrl,
  createCrawlBatch,
  createSeller,
  getActiveCrawlBatch,
  getCrawlBatch,
  getLatestCrawlBatch,
  listJobs,
  listSellerImages,
  listSellers,
  retryFailedCrawlBatch,
  triggerCrawl,
} from "@/lib/api";
import { classifyJob } from "@/lib/status";
import { PLATFORM_SUPPORT, REGISTERABLE_PLATFORMS } from "@/lib/platforms";
import type { CollectedImageOut, CrawlBatchItemOut, CrawlBatchOut, CrawlJobSummary, SellerOut } from "@/lib/types";
import { Button } from "@/components/ui/Button";
import { Input } from "@/components/ui/Input";
import { Select } from "@/components/ui/Select";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { Table, TableBody, TableCell, TableHead, TableHeaderCell, TableRow } from "@/components/ui/Table";
import { Thumbnail } from "@/components/ui/ImageViewer";
import { EmptyState } from "@/components/ui/EmptyState";
import { TableSkeleton } from "@/components/ui/LoadingState";
import { Modal } from "@/components/ui/Modal";
import { ImportTargetsPanel } from "./ImportTargetsPanel";
import { BatchProgressPanel } from "./BatchProgressPanel";

interface Row {
  seller: SellerOut;
  latestJob: CrawlJobSummary | null;
  thumbnail: string | null;
}

export default function ProductsPage() {
  const [rows, setRows] = useState<Row[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [search, setSearch] = useState("");
  const [platformFilter, setPlatformFilter] = useState("all");
  const [statusFilter, setStatusFilter] = useState("all");
  const [registerOpen, setRegisterOpen] = useState(false);
  const [crawlingIds, setCrawlingIds] = useState<Set<string>>(new Set());
  const [selectedIds, setSelectedIds] = useState<Set<string>>(new Set());
  const [batch, setBatch] = useState<CrawlBatchOut | null>(null);
  const [batchLoading, setBatchLoading] = useState(false);

  async function load() {
    setError(null);
    try {
      const [sellers, jobs] = await Promise.all([listSellers(), listJobs()]);
      const latestBySeller = new Map<string, CrawlJobSummary>();
      for (const job of jobs) {
        const existing = latestBySeller.get(job.seller_id);
        if (!existing || (job.started_at ?? "") > (existing.started_at ?? "")) {
          latestBySeller.set(job.seller_id, job);
        }
      }
      const withThumbnails = await Promise.all(
        sellers.map(async (seller) => {
          let thumbnail: string | null = null;
          try {
            const images: CollectedImageOut[] = await listSellerImages(seller.id);
            const image = images.find((i) => i.image_role === "main") ?? images[0];
            thumbnail = apiUrl(image?.image_url) ?? image?.source_image_url ?? null;
          } catch {
            thumbnail = null;
          }
          return { seller, latestJob: latestBySeller.get(seller.id) ?? null, thumbnail };
        })
      );
      setRows(withThumbnails);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "상품 목록을 불러오지 못했어요");
    }
  }

  useEffect(() => {
    // `load` is async and only sets state after its awaits resolve, and is
    // intentionally reused by the register/crawl handlers below - the
    // compiler's static check can't see that.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    load();
  }, []);

  useEffect(() => {
    let cancelled = false;
    async function restoreActiveBatch() {
      try {
        const active = await getActiveCrawlBatch();
        const restored = active ?? (await getLatestCrawlBatch());
        if (!cancelled && restored) setBatch(restored);
      } catch {
        // The products list remains usable even if batch state cannot be restored.
      }
    }
    restoreActiveBatch();
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    if (!batch) return;
    const terminal = isTerminalBatch(batch.status);
    if (terminal) return;
    const interval = window.setInterval(async () => {
      try {
        const latest = await getCrawlBatch(batch.id);
        setBatch(latest);
        await load();
      } catch {
        // Keep the last visible batch state; the next poll may recover.
      }
    }, 2000);
    return () => window.clearInterval(interval);
  }, [batch]);

  const filtered = useMemo(() => {
    if (!rows) return null;
    const q = search.trim().toLowerCase();
    return rows.filter(({ seller, latestJob }) => {
      if (platformFilter !== "all" && seller.platform !== platformFilter) return false;
      if (statusFilter !== "all") {
        const info = classifyJob(latestJob?.status, latestJob?.status_reason);
        if (info.status !== statusFilter) return false;
      }
      if (q) {
        const haystack = [
          seller.display_product_name,
          seller.display_seller_name,
          seller.product_url,
          seller.platform,
        ]
          .filter(Boolean)
          .join(" ")
          .toLowerCase();
        if (!haystack.includes(q)) return false;
      }
      return true;
    });
  }, [rows, search, platformFilter, statusFilter]);

  const visibleSelectedCount = useMemo(() => {
    if (!filtered) return 0;
    return filtered.filter(({ seller }) => selectedIds.has(seller.id)).length;
  }, [filtered, selectedIds]);

  async function handleCrawl(sellerId: string) {
    setCrawlingIds((prev) => new Set(prev).add(sellerId));
    try {
      await triggerCrawl(sellerId);
      await load();
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "수집 실행에 실패했어요");
    } finally {
      setCrawlingIds((prev) => {
        const next = new Set(prev);
        next.delete(sellerId);
        return next;
      });
    }
  }

  async function handleCreateBatch() {
    const targetIds = filtered
      ? filtered.map(({ seller }) => seller.id).filter((id) => selectedIds.has(id))
      : [...selectedIds];
    if (targetIds.length === 0) return;
    setBatchLoading(true);
    setError(null);
    try {
      const nextBatch = await createCrawlBatch(targetIds);
      setBatch(nextBatch);
      setSelectedIds(new Set());
      await load();
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "선택 항목 수집을 시작하지 못했어요");
    } finally {
      setBatchLoading(false);
    }
  }

  async function handleRetryFailed() {
    if (!batch) return;
    setBatchLoading(true);
    setError(null);
    try {
      const nextBatch = await retryFailedCrawlBatch(batch.id);
      setBatch(nextBatch);
      await load();
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "실패 항목을 다시 수집하지 못했어요");
    } finally {
      setBatchLoading(false);
    }
  }

  const batchItemByTargetId = useMemo(() => {
    const map = new Map<string, CrawlBatchItemOut>();
    for (const item of batch?.items ?? []) {
      map.set(item.target_id, item);
    }
    return map;
  }, [batch]);

  return (
    <div className="flex flex-col gap-4">
      <div className="flex items-center justify-between">
        <h1 className="text-[22px] font-semibold text-[var(--color-foreground)]">상품 링크 목록</h1>
        <Button variant="primary" onClick={() => setRegisterOpen(true)}>
          URL 등록
        </Button>
      </div>

      <ImportTargetsPanel onImported={load} />

      {batch && (
        <BatchProgressPanel batch={batch} loading={batchLoading} onRetryFailed={handleRetryFailed} />
      )}

      <div className="flex flex-wrap items-center gap-2">
        <Input
          placeholder="상품명, 판매자, URL 검색"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          className="w-64"
        />
        <Select value={platformFilter} onChange={(e) => setPlatformFilter(e.target.value)}>
          <option value="all">전체 플랫폼</option>
          {PLATFORM_SUPPORT.map((p) => (
            <option key={p.id} value={p.id}>
              {p.label}
            </option>
          ))}
        </Select>
        <Select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
          <option value="all">전체 상태</option>
          <option value="waiting">대기</option>
          <option value="success">수집 완료</option>
          <option value="partial">일부 성공</option>
          <option value="login_required">로그인 필요</option>
          <option value="blocked">접근 차단</option>
          <option value="failed">실패</option>
        </Select>
      </div>

      {error && (
        <p className="rounded-[var(--radius-md)] border border-[var(--color-danger)] bg-[var(--color-danger-bg)] px-3 py-2 text-[13px] text-[var(--color-danger)]">
          {error}
        </p>
      )}

      {filtered && filtered.length > 0 && (
        <div className="flex flex-wrap items-center justify-between gap-2 text-[13px] text-[var(--color-muted)]">
          <span>
            {visibleSelectedCount > 0 ? `${visibleSelectedCount}개 선택됨` : "선택한 항목 없음"}
          </span>
          <div className="flex items-center gap-2">
            <Button
              variant="primary"
              onClick={handleCreateBatch}
              loading={batchLoading}
              disabled={visibleSelectedCount === 0 || (batch ? !isTerminalBatch(batch.status) : false)}
            >
              선택 항목 수집
            </Button>
            <Button
              variant="ghost"
              onClick={() => setSelectedIds(new Set(filtered.map(({ seller }) => seller.id)))}
            >
              현재 목록 전체 선택
            </Button>
            <Button variant="ghost" onClick={() => setSelectedIds(new Set())} disabled={visibleSelectedCount === 0}>
              전체 선택 해제
            </Button>
          </div>
        </div>
      )}

      {!filtered ? (
        <TableSkeleton rows={6} cols={8} />
      ) : filtered.length === 0 ? (
        <EmptyState
          title={rows && rows.length > 0 ? "조건에 맞는 상품이 없어요" : "등록된 상품 링크가 없어요"}
          description="첫 상품 URL을 등록하면 자동 수집을 시작할 수 있어요."
          action={
            <Button variant="primary" onClick={() => setRegisterOpen(true)}>
              URL 등록
            </Button>
          }
        />
      ) : (
        <Table>
          <TableHead>
            <tr>
              <TableHeaderCell className="w-10">
                <input
                  type="checkbox"
                  aria-label="현재 목록 전체 선택"
                  checked={filtered.length > 0 && visibleSelectedCount === filtered.length}
                  ref={(input) => {
                    if (input) input.indeterminate = visibleSelectedCount > 0 && visibleSelectedCount < filtered.length;
                  }}
                  onChange={(event) => {
                    setSelectedIds(
                      event.target.checked
                        ? new Set(filtered.map(({ seller }) => seller.id))
                        : new Set()
                    );
                  }}
                />
              </TableHeaderCell>
              <TableHeaderCell>대표 이미지</TableHeaderCell>
              <TableHeaderCell>플랫폼</TableHeaderCell>
              <TableHeaderCell>상품명</TableHeaderCell>
              <TableHeaderCell>판매자명</TableHeaderCell>
              <TableHeaderCell>URL</TableHeaderCell>
              <TableHeaderCell>마지막 수집</TableHeaderCell>
              <TableHeaderCell>상태</TableHeaderCell>
              <TableHeaderCell>대표/상세</TableHeaderCell>
              <TableHeaderCell>수집 실행</TableHeaderCell>
            </tr>
          </TableHead>
          <TableBody>
            {filtered.map(({ seller, latestJob, thumbnail }) => {
              const info = classifyJob(latestJob?.status, latestJob?.status_reason);
              const batchItem = batchItemByTargetId.get(seller.id);
              const isCrawling = crawlingIds.has(seller.id);
              const selected = selectedIds.has(seller.id);
              return (
                <TableRow
                  key={seller.id}
                  className={
                    batchItem?.status === "running" || selected ? "bg-[var(--color-surface)]" : undefined
                  }
                >
                  <TableCell>
                    <input
                      type="checkbox"
                      aria-label={`${seller.display_product_name ?? seller.product_url} 선택`}
                      checked={selected}
                      onChange={(event) => {
                        setSelectedIds((prev) => {
                          const next = new Set(prev);
                          if (event.target.checked) next.add(seller.id);
                          else next.delete(seller.id);
                          return next;
                        });
                      }}
                    />
                  </TableCell>
                  <TableCell>
                    <Link href={`/products/detail?id=${encodeURIComponent(seller.id)}`}>
                      <Thumbnail src={thumbnail} alt={seller.display_product_name ?? seller.id} />
                    </Link>
                  </TableCell>
                  <TableCell>{seller.display_platform ?? seller.platform}</TableCell>
                  <TableCell className="max-w-[220px]">
                    <Link
                      href={`/products/detail?id=${encodeURIComponent(seller.id)}`}
                      className="block truncate font-medium text-[var(--color-foreground)] hover:underline"
                      title={seller.display_product_name ?? undefined}
                    >
                      {seller.display_product_name ?? "-"}
                    </Link>
                  </TableCell>
                  <TableCell>{seller.display_seller_name ?? "-"}</TableCell>
                  <TableCell className="max-w-[200px]">
                    <a
                      href={seller.product_url}
                      target="_blank"
                      rel="noreferrer"
                      className="block truncate text-[var(--color-info)] hover:underline"
                      title={seller.product_url}
                    >
                      {seller.product_url}
                    </a>
                  </TableCell>
                  <TableCell className="whitespace-nowrap text-[13px]">
                    {formatDate(latestJob?.started_at ?? null)}
                  </TableCell>
                  <TableCell className="whitespace-nowrap">
                    {batchItem ? (
                      <BatchItemBadge item={batchItem} />
                    ) : (
                      <StatusBadge status={info.status} label={info.label} reasonLabel={info.reasonLabel} compact />
                    )}
                  </TableCell>
                  <TableCell className="whitespace-nowrap text-[13px]">
                    {latestJob ? `${latestJob.main_image_count} / ${latestJob.detail_image_count}` : "- / -"}
                  </TableCell>
                  <TableCell>
                    <Button
                      variant="outline"
                      loading={isCrawling}
                      onClick={() => handleCrawl(seller.id)}
                    >
                      수집 실행
                    </Button>
                  </TableCell>
                </TableRow>
              );
            })}
          </TableBody>
        </Table>
      )}

      {registerOpen && (
        <RegisterModal
          onClose={() => setRegisterOpen(false)}
          onRegistered={() => {
            setRegisterOpen(false);
            load();
          }}
        />
      )}
    </div>
  );
}

// Mounted only while the modal is open (see call site below), so its form
// fields start fresh on every open without needing a reset effect.
function RegisterModal({
  onClose,
  onRegistered,
}: {
  onClose: () => void;
  onRegistered: () => void;
}) {
  const [platform, setPlatform] = useState("");
  const [productUrl, setProductUrl] = useState("");
  const [sellerName, setSellerName] = useState("");
  const [memo, setMemo] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    if (!platform || !productUrl.trim()) {
      setFormError("플랫폼과 상품 URL은 필수예요.");
      return;
    }
    setSubmitting(true);
    setFormError(null);
    try {
      await createSeller({
        platform,
        product_url: productUrl.trim(),
        seller_name: sellerName.trim() || null,
        memo: memo.trim() || null,
      });
      onRegistered();
    } catch (e) {
      setFormError(e instanceof ApiError ? e.message : "등록에 실패했어요");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <Modal open onClose={onClose} title="상품 URL 등록">
      <form onSubmit={handleSubmit} className="flex flex-col gap-3">
        <Field label="플랫폼">
          <Select value={platform} onChange={(e) => setPlatform(e.target.value)} className="w-full">
            <option value="" disabled>
              플랫폼 선택
            </option>
            {REGISTERABLE_PLATFORMS.map((p) => (
              <option key={p.id} value={p.id}>
                {p.label}
              </option>
            ))}
          </Select>
        </Field>
        <Field label="상품 URL">
          <Input
            value={productUrl}
            onChange={(e) => setProductUrl(e.target.value)}
            placeholder="https://..."
          />
        </Field>
        <Field label="판매자명 (선택)">
          <Input value={sellerName} onChange={(e) => setSellerName(e.target.value)} />
        </Field>
        <Field label="메모 (선택)">
          <Input value={memo} onChange={(e) => setMemo(e.target.value)} />
        </Field>
        {formError && <p className="text-[13px] text-[var(--color-danger)]">{formError}</p>}
        <div className="mt-2 flex justify-end gap-2">
          <Button type="button" variant="ghost" onClick={onClose}>
            취소
          </Button>
          <Button type="submit" variant="primary" loading={submitting}>
            등록
          </Button>
        </div>
      </form>
    </Modal>
  );
}

function Field({ label, children }: { label: string; children: ReactNode }) {
  return (
    <label className="flex flex-col gap-1">
      <span className="text-[13px] font-medium text-[var(--color-body)]">{label}</span>
      {children}
    </label>
  );
}

function BatchItemBadge({ item }: { item: CrawlBatchItemOut }) {
  const style =
    item.status === "success"
      ? { bg: "var(--color-success-bg)", fg: "var(--color-success)" }
      : item.status === "failed"
      ? { bg: "var(--color-danger-bg)", fg: "var(--color-danger)" }
      : item.status === "running"
      ? { bg: "var(--color-info-bg)", fg: "var(--color-info)" }
      : { bg: "var(--color-surface)", fg: "var(--color-muted)" };
  return (
    <span
      className="inline-flex h-6 items-center whitespace-nowrap rounded-[var(--radius-sm)] px-2 text-[12px] font-medium"
      style={{ backgroundColor: style.bg, color: style.fg }}
      title={item.reason_label ?? item.status_reason ?? undefined}
    >
      {item.status_label}
    </span>
  );
}

function isTerminalBatch(status: CrawlBatchOut["status"]) {
  return status === "completed" || status === "completed_with_errors" || status === "failed";
}

function formatDate(value: string | null): string {
  if (!value) return "-";
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return value;
  return d.toLocaleString("ko-KR", { month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit" });
}
