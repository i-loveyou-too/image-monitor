"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useEffect, useState } from "react";
import { ApiError, apiUrl, getJobMetadata, getSeller, listSellerImages, listSellerJobs, triggerCrawl } from "@/lib/api";
import { classifyJob } from "@/lib/status";
import type { CollectedImageOut, CrawlJobSummary, SellerOut } from "@/lib/types";
import { Button } from "@/components/ui/Button";
import { StatusBadge } from "@/components/ui/StatusBadge";
import { EmptyState } from "@/components/ui/EmptyState";
import { BlockSkeleton } from "@/components/ui/LoadingState";
import { EvidenceFilePreview, ImageGallery } from "@/components/ui/ImageViewer";

export default function ProductDetailPage() {
  const searchParams = useSearchParams();
  const sellerId = searchParams.get("id") ?? "";

  const [seller, setSeller] = useState<SellerOut | null>(null);
  const [jobs, setJobs] = useState<CrawlJobSummary[] | null>(null);
  const [images, setImages] = useState<CollectedImageOut[] | null>(null);
  const [metadata, setMetadata] = useState<Record<string, unknown> | null>(null);
  const [metadataError, setMetadataError] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [crawling, setCrawling] = useState(false);

  async function load() {
    setError(null);
    try {
      const [sellerRes, jobsRes, imagesRes] = await Promise.all([
        getSeller(sellerId),
        listSellerJobs(sellerId),
        listSellerImages(sellerId),
      ]);
      setSeller(sellerRes);
      setJobs(jobsRes);
      setImages(imagesRes);
      setMetadata(null);
      setMetadataError(null);
      const latest = jobsRes[0] ?? null;
      if (latest?.metadata_url) {
        try {
          setMetadata(await getJobMetadata(latest.id));
        } catch (e) {
          setMetadataError(e instanceof ApiError ? e.message : "metadata.json을 불러오지 못했어요");
        }
      }
    } catch (e) {
      if (e instanceof ApiError && e.status === 404) {
        setError("해당 상품을 찾을 수 없어요");
      } else {
        setError(e instanceof ApiError ? e.message : "상품 정보를 불러오지 못했어요");
      }
    }
  }

  useEffect(() => {
    // `load` is async and only sets state after its awaits resolve, and is
    // intentionally reused by the "다시 수집" button - the compiler's static
    // check can't see that, hence the two disables below.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    if (sellerId) load();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [sellerId]);

  async function handleRecrawl() {
    setCrawling(true);
    try {
      await triggerCrawl(sellerId);
      await load();
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "다시 수집에 실패했어요");
    } finally {
      setCrawling(false);
    }
  }

  if (error) {
    return (
      <EmptyState
        tone="error"
        title="상품 정보를 불러오지 못했어요"
        description={error}
        action={
          <Link href="/products">
            <Button variant="outline">목록으로 돌아가기</Button>
          </Link>
        }
      />
    );
  }

  if (!sellerId) {
    return (
      <EmptyState
        title="상품 ID가 없어요"
        description="상품 링크 목록에서 상세 화면으로 이동해주세요."
        action={
          <Link href="/products">
            <Button variant="outline">목록으로 돌아가기</Button>
          </Link>
        }
      />
    );
  }

  if (!seller || !jobs || !images) {
    return (
      <div className="flex flex-col gap-4">
        <BlockSkeleton className="h-8 w-64" />
        <BlockSkeleton className="h-40 w-full" />
        <BlockSkeleton className="h-64 w-full" />
      </div>
    );
  }

  const latestJob = jobs[0] ?? null;
  const info = classifyJob(latestJob?.status, latestJob?.status_reason);
  const mainImages = images.filter((i) => i.image_role === "main");
  const detailImages = images.filter((i) => i.image_role === "detail");
  const otherImages = images.filter((i) => i.image_role !== "main" && i.image_role !== "detail");
  const pageFullUrl = apiUrl(latestJob?.page_full_url);
  const detailMergedUrl = apiUrl(latestJob?.detail_merged_url);
  const metadataUrl = apiUrl(latestJob?.metadata_url);

  return (
    <div className="signal-page flex flex-col gap-8">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex flex-col gap-1">
          <Link href="/products" className="text-[13px] text-[var(--color-muted)] hover:underline">
            ← 상품 링크 목록
          </Link>
          <p className="font-mono text-[10px] font-semibold tracking-[0.09em] text-[var(--color-muted)]">CASE FILE / {seller.display_platform ?? seller.platform}</p>
          <h1 className="text-[25px] font-semibold tracking-[-0.045em] text-[var(--color-foreground)]">
            {seller.display_product_name ?? "상품명 미확인"}
          </h1>
          <div className="flex items-center gap-2">
            <StatusBadge status={info.status} label={info.label} reasonLabel={info.reasonLabel} />
            {latestJob?.status_reason && (
              <span className="text-[12px] text-[var(--color-muted)]">({latestJob.status_reason})</span>
            )}
          </div>
        </div>
        <Button variant="primary" loading={crawling} onClick={handleRecrawl}>
          다시 수집
        </Button>
      </div>

      <section className="detail-fields grid grid-cols-2 gap-x-8 gap-y-3 rounded-[var(--radius-md)] border border-[var(--color-border)] p-5 sm:grid-cols-4">
        <Field label="판매자" value={seller.display_seller_name ?? "-"} />
        <Field
          label="가격"
          value={seller.display_price != null ? `${seller.display_price.toLocaleString("ko-KR")}원` : "-"}
        />
        <Field label="카테고리" value={seller.display_category ?? "-"} />
        <Field label="플랫폼" value={seller.display_platform ?? seller.platform} />
        <Field label="수집 시작" value={formatDate(latestJob?.started_at ?? null)} />
        <Field label="수집 종료" value={formatDate(latestJob?.finished_at ?? null)} />
        <div className="col-span-2 flex flex-col gap-1 sm:col-span-4">
          <span className="text-[12px] text-[var(--color-muted)]">Product URL</span>
          <a
            href={seller.product_url}
            target="_blank"
            rel="noreferrer"
            className="truncate text-[14px] text-[var(--color-info)] hover:underline"
          >
            {seller.product_url}
          </a>
        </div>
        {latestJob?.final_page_url && (
          <div className="col-span-2 flex flex-col gap-1 sm:col-span-4">
            <span className="text-[12px] text-[var(--color-muted)]">최종 도달 URL (final_page_url)</span>
            <a
              href={latestJob.final_page_url}
              target="_blank"
              rel="noreferrer"
              className="truncate text-[14px] text-[var(--color-info)] hover:underline"
            >
              {latestJob.final_page_url}
            </a>
          </div>
        )}
      </section>

      <section>
        <h2 className="mb-3 text-[17px] font-semibold text-[var(--color-foreground)]">증거 자료</h2>
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <div className="flex flex-col gap-2">
            <h3 className="text-[13px] font-medium text-[var(--color-body)]">page_full.png (전체 페이지 캡처)</h3>
            <EvidenceFilePreview label="page_full.png" url={pageFullUrl} />
          </div>
          <div className="flex flex-col gap-2">
            <h3 className="text-[13px] font-medium text-[var(--color-body)]">detail_merged.png</h3>
            <EvidenceFilePreview label="detail_merged.png" url={detailMergedUrl} />
          </div>
        </div>
      </section>

      <section>
        <div className="mb-3 flex items-center justify-between gap-3">
          <h2 className="text-[17px] font-semibold text-[var(--color-foreground)]">metadata.json</h2>
          {metadataUrl && (
            <div className="flex items-center gap-3 text-[12px]">
              <a href={metadataUrl} target="_blank" rel="noreferrer" className="text-[var(--color-info)] hover:underline">
                원본 보기
              </a>
              <a href={metadataUrl} download className="text-[var(--color-info)] hover:underline">
                다운로드
              </a>
            </div>
          )}
        </div>
        {!metadataUrl ? (
          <p className="text-[13px] text-[var(--color-muted)]">metadata.json 없음</p>
        ) : metadata ? (
          <pre className="max-h-[420px] overflow-auto rounded-[var(--radius-md)] border border-[var(--color-border)] bg-[var(--color-canvas-subtle)] p-4 font-mono text-[12px] leading-5 text-[var(--color-body)]">
            {JSON.stringify(metadata, null, 2)}
          </pre>
        ) : metadataError ? (
          <p className="text-[13px] text-[var(--color-muted)]">{metadataError}</p>
        ) : (
          <BlockSkeleton className="h-32 w-full" />
        )}
      </section>

      <section>
        <h2 className="mb-3 text-[17px] font-semibold text-[var(--color-foreground)]">
          대표 이미지 ({mainImages.length})
        </h2>
        <ImageGallery images={toGalleryImages(mainImages)} emptyLabel="수집된 대표 이미지가 없어요" />
      </section>

      <section>
        <h2 className="mb-3 text-[17px] font-semibold text-[var(--color-foreground)]">
          상세 이미지 ({detailImages.length})
        </h2>
        <ImageGallery images={toGalleryImages(detailImages)} emptyLabel="수집된 상세 이미지가 없어요" />
      </section>

      {otherImages.length > 0 && (
        <section>
          <h2 className="mb-3 text-[17px] font-semibold text-[var(--color-foreground)]">
            기타 이미지 ({otherImages.length})
          </h2>
          <ImageGallery images={toGalleryImages(otherImages)} emptyLabel="" />
        </section>
      )}

      <section>
        <h2 className="mb-3 text-[17px] font-semibold text-[var(--color-foreground)]">이미지 메타데이터</h2>
        {images.length === 0 ? (
          <p className="text-[13px] text-[var(--color-muted)]">수집된 이미지가 없어요.</p>
        ) : (
          <div className="overflow-x-auto rounded-[var(--radius-md)] border border-[var(--color-border)]">
            <table className="w-full min-w-[820px] border-collapse text-left text-[13px]">
              <thead className="bg-[var(--color-canvas-subtle)]">
                <tr>
                  {["역할", "순서", "크기", "Source URL", "SHA-256", "pHash"].map((h) => (
                    <th key={h} className="h-9 px-3 text-[12px] font-medium text-[var(--color-muted)]">
                      {h}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {images.map((img) => (
                  <tr key={img.id} className="border-t border-[var(--color-border)]">
                    <td className="h-10 px-3">{img.image_role ?? "-"}</td>
                    <td className="h-10 px-3">{img.display_order ?? "-"}</td>
                    <td className="h-10 px-3 whitespace-nowrap">
                      {img.width ?? "?"}×{img.height ?? "?"}
                    </td>
                    <td className="h-10 max-w-[260px] truncate px-3">
                      <a
                        href={img.source_image_url}
                        target="_blank"
                        rel="noreferrer"
                        className="text-[var(--color-info)] hover:underline"
                        title={img.source_image_url}
                      >
                        {img.source_image_url}
                      </a>
                    </td>
                    <td className="h-10 px-3 font-mono text-[12px] text-[var(--color-muted)]">
                      {img.sha256_hash ? `${img.sha256_hash.slice(0, 16)}…` : "-"}
                    </td>
                    <td className="h-10 px-3 font-mono text-[12px] text-[var(--color-muted)]">
                      {img.image_hash ?? "-"}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}

function toGalleryImages(images: CollectedImageOut[]) {
  return images
    .map((img) => {
      const url = apiUrl(img.image_url) ?? img.source_image_url;
      return {
        id: img.id,
        url,
        role: img.image_role,
        width: img.width,
        height: img.height,
        displayOrder: img.display_order,
      };
    })
    .filter((img) => !!img.url);
}

function Field({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex flex-col gap-1">
      <span className="text-[12px] text-[var(--color-muted)]">{label}</span>
      <span className="text-[14px] text-[var(--color-foreground)]">{value}</span>
    </div>
  );
}

function formatDate(value: string | null): string {
  if (!value) return "-";
  const d = new Date(value);
  if (Number.isNaN(d.getTime())) return value;
  return d.toLocaleString("ko-KR", {
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  });
}
