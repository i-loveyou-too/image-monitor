"use client";

import Link from "next/link";
import { useEffect, useMemo, useState } from "react";
import { ApiError, apiUrl, listJobs, listSellerImages, listSellers } from "@/lib/api";
import { classifyJob, DisplayStatus } from "@/lib/status";
import { PLATFORM_SUPPORT, SUPPORT_LEVEL_STYLE } from "@/lib/platforms";
import type { SupportLevel } from "@/lib/platforms";
import type { CrawlJobSummary, SellerOut } from "@/lib/types";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { EmptyState } from "@/components/ui/EmptyState";
import { BlockSkeleton, TableSkeleton } from "@/components/ui/LoadingState";
import { Thumbnail } from "@/components/ui/ImageViewer";
import { Button } from "@/components/ui/Button";

interface RecentImage {
  sellerId: string;
  productName: string;
  imageUrl: string | null;
}

const SUMMARY_ORDER: { status: DisplayStatus; label: string }[] = [
  { status: "success", label: "수집 완료" },
  { status: "partial", label: "일부 성공" },
  { status: "login_required", label: "로그인 필요" },
  { status: "blocked", label: "접근 차단" },
  { status: "failed", label: "실패" },
];

export default function DashboardPage() {
  const [sellers, setSellers] = useState<SellerOut[] | null>(null);
  const [jobs, setJobs] = useState<CrawlJobSummary[] | null>(null);
  const [recentImages, setRecentImages] = useState<RecentImage[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    async function load() {
      try {
        const [sellersRes, jobsRes] = await Promise.all([listSellers(), listJobs()]);
        if (cancelled) return;
        setSellers(sellersRes);
        setJobs(jobsRes);

        const sellerById = new Map(sellersRes.map((s) => [s.id, s]));
        const recentSuccess = jobsRes.filter((j) => j.status === "success").slice(0, 8);
        const images = await Promise.all(
          recentSuccess.map(async (job) => {
            const seller = sellerById.get(job.seller_id);
            try {
              const imgs = await listSellerImages(job.seller_id);
              const main = imgs.find((i) => i.image_role === "main") ?? imgs[0];
              return {
                sellerId: job.seller_id,
                productName: seller?.display_product_name ?? seller?.product_url ?? job.seller_id,
                imageUrl: apiUrl(main?.image_url) ?? main?.source_image_url ?? null,
              } satisfies RecentImage;
            } catch {
              return {
                sellerId: job.seller_id,
                productName: seller?.display_product_name ?? job.seller_id,
                imageUrl: null,
              } satisfies RecentImage;
            }
          })
        );
        if (!cancelled) setRecentImages(images);
      } catch (e) {
        if (!cancelled) setError(e instanceof ApiError ? e.message : "데이터를 불러오지 못했어요");
      }
    }
    load();
    return () => {
      cancelled = true;
    };
  }, []);

  const summary = useMemo(() => {
    if (!sellers || !jobs) return null;
    const latestJobBySeller = new Map<string, CrawlJobSummary>();
    for (const job of jobs) {
      const existing = latestJobBySeller.get(job.seller_id);
      if (!existing || (job.started_at ?? "") > (existing.started_at ?? "")) {
        latestJobBySeller.set(job.seller_id, job);
      }
    }
    const counts: Record<DisplayStatus, number> = {
      waiting: 0,
      success: 0,
      partial: 0,
      login_required: 0,
      blocked: 0,
      failed: 0,
    };
    for (const seller of sellers) {
      const job = latestJobBySeller.get(seller.id);
      const info = classifyJob(job?.status, job?.status_reason);
      counts[info.status] += 1;
    }
    return { total: sellers.length, counts };
  }, [sellers, jobs]);

  if (error) {
    return (
      <EmptyState
        tone="error"
        title="대시보드를 불러오지 못했어요"
        description={error}
        action={
          <Button variant="outline" onClick={() => window.location.reload()}>
            다시 시도
          </Button>
        }
      />
    );
  }

  return (
    <div className="flex flex-col gap-8">
      <section>
        <h1 className="mb-4 text-[22px] font-semibold text-[var(--color-foreground)]">대시보드</h1>
        {summary ? (
          <div className="grid grid-cols-2 gap-3 md:grid-cols-3 lg:grid-cols-6">
            <SummaryCard label="전체 등록 상품" value={summary.total} />
            {SUMMARY_ORDER.map(({ status, label }) => (
              <SummaryCard key={status} label={label} value={summary.counts[status]} />
            ))}
          </div>
        ) : (
          <div className="grid grid-cols-2 gap-3 md:grid-cols-3 lg:grid-cols-6">
            {Array.from({ length: 6 }).map((_, i) => (
              <BlockSkeleton key={i} className="h-20 w-full" />
            ))}
          </div>
        )}
      </section>

      <section>
        <h2 className="mb-3 text-[17px] font-semibold text-[var(--color-foreground)]">최근 수집 작업</h2>
        {jobs ? (
          jobs.length === 0 ? (
            <EmptyState
              title="아직 수집 작업이 없어요"
              description="상품 링크를 등록하고 수집을 실행하면 여기에 이력이 쌓여요."
              action={
                <Link href="/products">
                  <Button variant="primary">상품 링크 목록으로 이동</Button>
                </Link>
              }
            />
          ) : (
            <ul className="flex flex-col divide-y divide-[var(--color-border)] rounded-[var(--radius-md)] border border-[var(--color-border)]">
              {jobs.slice(0, 8).map((job) => {
                const info = classifyJob(job.status, job.status_reason);
                return (
                  <li key={job.id}>
                    <Link
                      href={`/products/detail?id=${encodeURIComponent(job.seller_id)}`}
                      className="flex items-center justify-between gap-3 px-3 py-2.5 hover:bg-[var(--color-surface)]"
                    >
                      <span className="min-w-0 flex-1 truncate text-[14px] text-[var(--color-body)]">
                        {job.final_page_url ?? job.seller_id}
                      </span>
                      <span className="shrink-0 text-[12px] text-[var(--color-muted)]">
                        {formatDate(job.started_at)}
                      </span>
                      <StatusBadge status={info.status} label={info.label} reasonLabel={info.reasonLabel} />
                    </Link>
                  </li>
                );
              })}
            </ul>
          )
        ) : (
          <TableSkeleton rows={5} cols={4} />
        )}
      </section>

      <section>
        <h2 className="mb-3 text-[17px] font-semibold text-[var(--color-foreground)]">지원 마켓</h2>
        <div className="grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-4">
          {PLATFORM_SUPPORT.map((p) => (
            <div
              key={p.id}
              className="flex min-h-[86px] flex-col gap-2 rounded-[var(--radius-md)] border border-[var(--color-border)] px-3 py-2.5"
            >
              <div className="flex min-w-0 items-start justify-between gap-2">
                <span className="min-w-0 text-[14px] font-medium leading-5 text-[var(--color-foreground)]">
                  {p.label}
                </span>
                <SupportBadge level={p.level} label={p.statusLabel} />
              </div>
              <div className="flex flex-wrap items-center gap-x-2 gap-y-1 text-[12px] leading-5 text-[var(--color-muted)]">
                <span>{p.note}</span>
                {p.method && <span className="text-[var(--color-body)]">{p.method}</span>}
              </div>
            </div>
          ))}
        </div>
        <p className="mt-2 text-[12px] text-[var(--color-muted)]">
          이 지원 현황은 backend/adapters/registry.py와 현재 연결된 어댑터 기준으로 정리한 정적 정보예요.
        </p>
      </section>

      <section>
        <h2 className="mb-3 text-[17px] font-semibold text-[var(--color-foreground)]">최근 수집 상품 이미지</h2>
        {recentImages ? (
          recentImages.length === 0 ? (
            <p className="text-[13px] text-[var(--color-muted)]">아직 성공적으로 수집된 이미지가 없어요.</p>
          ) : (
            <div className="grid grid-cols-4 gap-3 sm:grid-cols-6 lg:grid-cols-8">
              {recentImages.map((img) => (
                <Link
                  key={img.sellerId}
                  href={`/products/detail?id=${encodeURIComponent(img.sellerId)}`}
                  className="flex flex-col items-center gap-1.5"
                >
                  <Thumbnail src={img.imageUrl} alt={img.productName} size={72} />
                  <span className="w-full truncate text-center text-[11px] text-[var(--color-muted)]">
                    {img.productName}
                  </span>
                </Link>
              ))}
            </div>
          )
        ) : (
          <div className="grid grid-cols-4 gap-3 sm:grid-cols-6 lg:grid-cols-8">
            {Array.from({ length: 8 }).map((_, i) => (
              <BlockSkeleton key={i} className="h-[72px] w-[72px]" />
            ))}
          </div>
        )}
      </section>
    </div>
  );
}

function SummaryCard({ label, value }: { label: string; value: number }) {
  return (
    <div className="flex flex-col gap-1 rounded-[var(--radius-md)] border border-[var(--color-border)] px-4 py-3">
      <span className="text-[12px] text-[var(--color-muted)]">{label}</span>
      <span className="text-[22px] font-semibold text-[var(--color-foreground)]">{value}</span>
    </div>
  );
}

function SupportBadge({ level, label }: { level: SupportLevel; label: string }) {
  const style = SUPPORT_LEVEL_STYLE[level];
  return (
    <span
      className="inline-flex h-6 shrink-0 items-center gap-1.5 whitespace-nowrap rounded-[var(--radius-sm)] px-2 text-[12px] font-medium"
      style={{ backgroundColor: style.bg, color: style.fg }}
    >
      <span className="h-1.5 w-1.5 rounded-full" style={{ backgroundColor: style.dot }} aria-hidden />
      {label}
    </span>
  );
}

function formatDate(value: string | null): string {
  if (!value) return "-";
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return value;
  return d.toLocaleString("ko-KR", { month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit" });
}
