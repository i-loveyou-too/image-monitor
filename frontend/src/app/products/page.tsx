"use client";

import Link from "next/link";
import { FormEvent, ReactNode, useEffect, useMemo, useState } from "react";
import {
  ApiError,
  apiUrl,
  createSeller,
  listJobs,
  listSellerImages,
  listSellers,
  triggerCrawl,
} from "@/lib/api";
import { classifyJob } from "@/lib/status";
import { PLATFORM_SUPPORT } from "@/lib/platforms";
import type { CollectedImageOut, CrawlJobSummary, SellerOut } from "@/lib/types";
import { Button } from "@/components/ui/Button";
import { Input } from "@/components/ui/Input";
import { Select } from "@/components/ui/Select";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { Table, TableBody, TableCell, TableHead, TableHeaderCell, TableRow } from "@/components/ui/Table";
import { Thumbnail } from "@/components/ui/ImageViewer";
import { EmptyState } from "@/components/ui/EmptyState";
import { TableSkeleton } from "@/components/ui/LoadingState";
import { Modal } from "@/components/ui/Modal";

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

  return (
    <div className="signal-page flex flex-col gap-4">
      <div className="flex items-center justify-between gap-3">
        <div><p className="mb-1 font-mono text-[10px] font-semibold tracking-[0.09em] text-[var(--color-muted)]">MONITORING / INVENTORY</p><h1 className="text-[25px] font-semibold text-[var(--color-foreground)]">상품 링크</h1><p className="mt-1 text-[13px] text-[var(--color-body)]">상품별 수집 현황을 확인하고 필요할 때 다시 수집을 실행합니다.</p></div>
        <Button variant="primary" onClick={() => setRegisterOpen(true)}>
          URL 등록
        </Button>
      </div>

      <div className="signal-toolbar flex flex-wrap items-center gap-2">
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
        <p className="signal-alert rounded-[var(--radius-md)] border border-[var(--color-danger)] bg-[var(--color-danger-bg)] px-3 py-2 text-[13px] text-[var(--color-danger)]">
          {error}
        </p>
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
              const isCrawling = crawlingIds.has(seller.id);
              return (
                <TableRow key={seller.id}>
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
                    <StatusBadge status={info.status} label={info.label} reasonLabel={info.reasonLabel} compact />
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
            {PLATFORM_SUPPORT.map((p) => (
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

function formatDate(value: string | null): string {
  if (!value) return "-";
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return value;
  return d.toLocaleString("ko-KR", { month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit" });
}
