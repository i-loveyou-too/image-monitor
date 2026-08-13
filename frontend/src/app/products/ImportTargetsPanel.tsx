"use client";

import { DragEvent, useRef, useState } from "react";
import { confirmImport, previewImport } from "@/lib/api";
import type { ImportPreviewOut, ImportPreviewRow } from "@/lib/types";
import { Button } from "@/components/ui/Button";
import { Table, TableBody, TableCell, TableHead, TableHeaderCell, TableRow } from "@/components/ui/Table";

const PREVIEW_LIMIT = 120;

interface ImportTargetsPanelProps {
  onImported: () => void;
}

export function ImportTargetsPanel({ onImported }: ImportTargetsPanelProps) {
  const inputRef = useRef<HTMLInputElement | null>(null);
  const [preview, setPreview] = useState<ImportPreviewOut | null>(null);
  const [dragActive, setDragActive] = useState(false);
  const [loading, setLoading] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [resultMessage, setResultMessage] = useState<string | null>(null);

  async function handleFile(file: File | null | undefined) {
    if (!file) return;
    setLoading(true);
    setError(null);
    setResultMessage(null);
    try {
      const nextPreview = await previewImport(file);
      setPreview(nextPreview);
    } catch (e) {
      setPreview(null);
      setError(e instanceof Error ? e.message : "파일을 읽지 못했어요");
    } finally {
      setLoading(false);
      if (inputRef.current) inputRef.current.value = "";
    }
  }

  function handleDrop(event: DragEvent<HTMLDivElement>) {
    event.preventDefault();
    setDragActive(false);
    handleFile(event.dataTransfer.files[0]);
  }

  async function handleConfirm() {
    if (!preview || preview.summary.new_rows === 0) return;
    setConfirming(true);
    setError(null);
    setResultMessage(null);
    try {
      const result = await confirmImport(preview.original_filename, preview.rows);
      setResultMessage(`신규 ${result.inserted_rows}개를 목록에 추가했어요.`);
      setPreview(null);
      onImported();
    } catch (e) {
      setError(e instanceof Error ? e.message : "목록에 추가하지 못했어요");
    } finally {
      setConfirming(false);
    }
  }

  const visibleRows = preview?.rows.slice(0, PREVIEW_LIMIT) ?? [];
  const hiddenCount = preview ? Math.max(0, preview.rows.length - PREVIEW_LIMIT) : 0;

  return (
    <section className="flex flex-col gap-3">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h2 className="text-[17px] font-semibold text-[var(--color-foreground)]">수집 대상 가져오기</h2>
          <p className="mt-1 text-[13px] text-[var(--color-muted)]">
            CSV 또는 Excel 파일을 미리보기한 뒤 신규 URL만 목록에 추가합니다.
          </p>
        </div>
        {preview && (
          <Button
            variant="primary"
            onClick={handleConfirm}
            loading={confirming}
            disabled={preview.summary.new_rows === 0}
          >
            목록에 추가
          </Button>
        )}
      </div>

      <div
        onDragOver={(event) => {
          event.preventDefault();
          setDragActive(true);
        }}
        onDragLeave={() => setDragActive(false)}
        onDrop={handleDrop}
        className={[
          "flex min-h-[112px] cursor-pointer flex-col justify-center rounded-[var(--radius-md)] border border-dashed px-4 py-4 transition-colors duration-[120ms] ease-out",
          dragActive
            ? "border-[var(--color-foreground)] bg-[var(--color-surface)]"
            : "border-[var(--color-border)] bg-[var(--color-canvas)] hover:bg-[var(--color-canvas-subtle)]",
        ].join(" ")}
        onClick={() => inputRef.current?.click()}
        role="button"
        tabIndex={0}
        onKeyDown={(event) => {
          if (event.key === "Enter" || event.key === " ") inputRef.current?.click();
        }}
      >
        <input
          ref={inputRef}
          type="file"
          accept=".csv,.xlsx"
          className="hidden"
          onChange={(event) => handleFile(event.target.files?.[0])}
        />
        <div className="flex flex-col gap-1">
          <span className="text-[14px] font-medium text-[var(--color-foreground)]">
            CSV / Excel 파일을 끌어놓거나 클릭해서 선택
          </span>
          <span className="text-[12px] text-[var(--color-muted)]">.csv · .xlsx</span>
          {loading && <span className="mt-1 text-[12px] text-[var(--color-body)]">파일을 분석하는 중입니다.</span>}
        </div>
      </div>

      {error && (
        <p className="rounded-[var(--radius-md)] border border-[var(--color-danger)] bg-[var(--color-danger-bg)] px-3 py-2 text-[13px] text-[var(--color-danger)]">
          {error}
        </p>
      )}
      {resultMessage && (
        <p className="rounded-[var(--radius-md)] border border-[var(--color-border)] bg-[var(--color-success-bg)] px-3 py-2 text-[13px] text-[var(--color-success)]">
          {resultMessage}
        </p>
      )}

      {preview && (
        <div className="flex flex-col gap-3">
          <div className="flex flex-wrap items-center gap-2 text-[13px]">
            <span className="font-medium text-[var(--color-foreground)]">{preview.original_filename}</span>
            <SummaryPill label="총" value={preview.summary.total_rows} />
            <SummaryPill label="신규" value={preview.summary.new_rows} />
            <SummaryPill label="중복" value={preview.summary.duplicate_rows} />
            <SummaryPill label="오류" value={preview.summary.invalid_rows} />
          </div>

          <Table>
            <TableHead>
              <tr>
                <TableHeaderCell>상태</TableHeaderCell>
                <TableHeaderCell>플랫폼</TableHeaderCell>
                <TableHeaderCell>판매자</TableHeaderCell>
                <TableHeaderCell>상품명</TableHeaderCell>
                <TableHeaderCell>상품 URL</TableHeaderCell>
              </tr>
            </TableHead>
            <TableBody>
              {visibleRows.map((row) => (
                <TableRow key={`${row.row_number}-${row.product_url ?? row.reason}`}>
                  <TableCell className="whitespace-nowrap">
                    <ImportStatusBadge row={row} />
                  </TableCell>
                  <TableCell className="whitespace-nowrap">{row.platform ?? "-"}</TableCell>
                  <TableCell className="max-w-[160px] truncate" title={row.seller_name ?? undefined}>
                    {row.seller_name ?? "-"}
                  </TableCell>
                  <TableCell className="max-w-[220px] truncate" title={row.product_name ?? undefined}>
                    {row.product_name ?? "-"}
                  </TableCell>
                  <TableCell className="max-w-[360px]">
                    {row.product_url ? (
                      <a
                        href={row.product_url}
                        target="_blank"
                        rel="noreferrer"
                        className="block truncate text-[var(--color-info)] hover:underline"
                        title={row.product_url}
                      >
                        {row.product_url}
                      </a>
                    ) : (
                      "-"
                    )}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
          {hiddenCount > 0 && (
            <p className="text-[12px] text-[var(--color-muted)]">
              미리보기는 성능을 위해 {PREVIEW_LIMIT}개까지만 표시합니다. 나머지 {hiddenCount}개도 저장 판정에 포함됩니다.
            </p>
          )}
        </div>
      )}
    </section>
  );
}

function SummaryPill({ label, value }: { label: string; value: number }) {
  return (
    <span className="inline-flex h-6 items-center gap-1 rounded-[var(--radius-sm)] bg-[var(--color-surface)] px-2 text-[12px] text-[var(--color-body)]">
      <span className="text-[var(--color-muted)]">{label}</span>
      <span className="font-medium tabular-nums text-[var(--color-foreground)]">{value}</span>
    </span>
  );
}

function ImportStatusBadge({ row }: { row: ImportPreviewRow }) {
  const style =
    row.status === "new"
      ? { bg: "var(--color-success-bg)", fg: "var(--color-success)" }
      : row.status === "duplicate"
      ? { bg: "var(--color-surface)", fg: "var(--color-muted)" }
      : { bg: "var(--color-danger-bg)", fg: "var(--color-danger)" };
  return (
    <span
      className="inline-flex h-6 items-center whitespace-nowrap rounded-[var(--radius-sm)] px-2 text-[12px] font-medium"
      style={{ backgroundColor: style.bg, color: style.fg }}
      title={row.reason ?? undefined}
    >
      {row.status_label}
    </span>
  );
}
