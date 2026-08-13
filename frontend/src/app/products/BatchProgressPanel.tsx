"use client";

import type { CrawlBatchOut } from "@/lib/types";
import { Button } from "@/components/ui/Button";
import { Table, TableBody, TableCell, TableHead, TableHeaderCell, TableRow } from "@/components/ui/Table";

interface BatchProgressPanelProps {
  batch: CrawlBatchOut;
  loading?: boolean;
  onRetryFailed: () => void;
}

export function BatchProgressPanel({ batch, loading, onRetryFailed }: BatchProgressPanelProps) {
  const terminal = ["completed", "completed_with_errors", "failed"].includes(batch.status);
  const current = batch.current_item;
  const failedItems = batch.items.filter((item) => item.status === "failed");
  const elapsed = formatElapsed(batch.started_at, batch.finished_at);

  return (
    <section className="flex flex-col gap-3 rounded-[var(--radius-md)] border border-[var(--color-border)] px-4 py-3">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <div className="flex items-center gap-2">
            <h2 className="text-[17px] font-semibold text-[var(--color-foreground)]">
              {terminal ? "수집 결과" : "상품 수집 중"}
            </h2>
            <span className="inline-flex h-6 items-center rounded-[var(--radius-sm)] bg-[var(--color-surface)] px-2 text-[12px] font-medium text-[var(--color-body)]">
              {batch.status_label}
            </span>
          </div>
          <p className="mt-1 text-[13px] text-[var(--color-muted)]">
            {batch.completed_count} / {batch.total_count} · {batch.progress_percent}%
            {elapsed ? ` · ${elapsed}` : ""}
          </p>
        </div>
        {failedItems.length > 0 && terminal && (
          <Button variant="outline" onClick={onRetryFailed} loading={loading}>
            실패 항목만 다시 수집
          </Button>
        )}
      </div>

      <div className="h-2 overflow-hidden rounded-full bg-[var(--color-surface)]">
        <div
          className="h-full bg-[var(--color-foreground)] transition-[width] duration-[120ms] ease-out"
          style={{ width: `${batch.progress_percent}%` }}
        />
      </div>

      <div className="grid gap-2 text-[13px] sm:grid-cols-4">
        <Metric label="완료" value={batch.success_count} />
        <Metric label="실패" value={batch.failed_count} />
        <Metric label="진행 중" value={batch.running_count} />
        <Metric label="대기" value={batch.pending_count} />
      </div>

      {!terminal && current && (
        <div className="rounded-[var(--radius-md)] bg-[var(--color-canvas-subtle)] px-3 py-2">
          <p className="text-[12px] text-[var(--color-muted)]">
            현재 {current.order_index}번째 / {batch.total_count}개
          </p>
          <div className="mt-1 flex flex-wrap items-center gap-x-2 gap-y-1 text-[13px]">
            <span className="font-medium text-[var(--color-foreground)]">
              {current.target?.display_platform ?? current.target?.platform ?? "-"}
            </span>
            <span className="text-[var(--color-body)]">{current.target?.display_seller_name ?? "-"}</span>
            <span className="max-w-[360px] truncate text-[var(--color-body)]">
              {current.target?.display_product_name ?? current.target?.product_url ?? "-"}
            </span>
          </div>
          {current.target?.product_url && (
            <a
              href={current.target.product_url}
              target="_blank"
              rel="noreferrer"
              className="mt-1 block truncate text-[12px] text-[var(--color-info)] hover:underline"
            >
              {current.target.product_url}
            </a>
          )}
        </div>
      )}

      {terminal && failedItems.length > 0 && (
        <div className="flex flex-col gap-2">
          <h3 className="text-[14px] font-medium text-[var(--color-foreground)]">실패 항목</h3>
          <Table>
            <TableHead>
              <tr>
                <TableHeaderCell>플랫폼</TableHeaderCell>
                <TableHeaderCell>판매자</TableHeaderCell>
                <TableHeaderCell>상품명</TableHeaderCell>
                <TableHeaderCell>실패 이유</TableHeaderCell>
              </tr>
            </TableHead>
            <TableBody>
              {failedItems.map((item) => (
                <TableRow key={item.id}>
                  <TableCell>{item.target?.display_platform ?? item.target?.platform ?? "-"}</TableCell>
                  <TableCell className="max-w-[160px] truncate">{item.target?.display_seller_name ?? "-"}</TableCell>
                  <TableCell className="max-w-[260px] truncate">
                    {item.target?.display_product_name ?? item.target?.product_url ?? "-"}
                  </TableCell>
                  <TableCell>{item.reason_label ?? "수집 실패"}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      )}
    </section>
  );
}

function Metric({ label, value }: { label: string; value: number }) {
  return (
    <div className="rounded-[var(--radius-sm)] bg-[var(--color-canvas-subtle)] px-3 py-2">
      <span className="text-[12px] text-[var(--color-muted)]">{label}</span>
      <span className="ml-2 font-medium tabular-nums text-[var(--color-foreground)]">{value}</span>
    </div>
  );
}

function formatElapsed(start: string | null, end: string | null): string | null {
  if (!start) return null;
  const startMs = new Date(start).getTime();
  const endMs = end ? new Date(end).getTime() : Date.now();
  if (Number.isNaN(startMs) || Number.isNaN(endMs) || endMs < startMs) return null;
  const seconds = Math.floor((endMs - startMs) / 1000);
  const minutes = Math.floor(seconds / 60);
  const rest = seconds % 60;
  return minutes > 0 ? `소요시간 ${minutes}분 ${rest}초` : `소요시간 ${rest}초`;
}
