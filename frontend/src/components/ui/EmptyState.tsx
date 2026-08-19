// Signal Ledger: absent or unavailable data is recorded as an operational condition, not a generic blank card.
interface EmptyStateProps {
  title: string;
  description?: string;
  action?: ReactNode;
  tone?: "neutral" | "error";
}

export function EmptyState({ title, description, action, tone = "neutral" }: EmptyStateProps) {
  const isError = tone === "error";
  return (
    <div className={`relative flex min-h-[186px] overflow-hidden rounded-[var(--radius-md)] border bg-white shadow-[0_7px_20px_rgba(21,32,51,0.04)] ${isError ? "border-[#e5c9ce]" : "border-[var(--color-border)]"}`}>
      <div className="flex w-[9px] shrink-0 flex-col justify-around border-r border-[var(--color-border)] bg-[var(--color-canvas-subtle)] px-[3px] py-5" aria-hidden>
        <i className={`block h-[17px] w-[3px] rounded-full ${isError ? "bg-[var(--color-danger)]" : "bg-[#c6d2e7]"}`} />
        <i className="block h-[17px] w-[3px] rounded-full bg-[#c6d2e7]" />
        <i className="block h-[17px] w-[3px] rounded-full bg-[#c6d2e7]" />
      </div>
      <div className="flex min-w-0 flex-1 flex-col justify-center px-6 py-5">
        <div className="flex items-start gap-3">
          <span className={`grid h-9 w-9 shrink-0 place-items-center rounded-[5px] border ${isError ? "border-[#f0d1d5] bg-[#fff9fa] text-[var(--color-danger)]" : "border-[#d8e0eb] bg-[#f8faff] text-[var(--color-info)]"}`} aria-hidden>
            <svg viewBox="0 0 24 24" className="h-5 w-5" fill="none" stroke="currentColor" strokeWidth="1.8"><rect x="4" y="5" width="16" height="14" rx="1" /><path d="m5 16 4-4 3 3 3-4 4 5" /><circle cx="9" cy="9" r="1" fill="currentColor" /></svg>
          </span>
          <div className="min-w-0"><p className="mb-1 font-mono text-[10px] font-semibold tracking-[0.08em] text-[var(--color-muted)]">{isError ? "INCIDENT / DATA-UNAVAILABLE" : "RECORD / NO-ENTRIES"}</p><h3 className="text-[15px] font-semibold tracking-[-0.025em] text-[var(--color-foreground)]">{title}</h3></div>
          {action && <div className="ml-auto shrink-0">{action}</div>}
        </div>
        {description && <p className="my-3 max-w-[610px] text-[13px] leading-6 text-[var(--color-body)]">{description}</p>}
        <div className="grid grid-cols-3 border-y border-[var(--color-border)] text-left max-sm:grid-cols-1">
          <span className="flex min-h-11 flex-col justify-center gap-0.5 border-r border-[var(--color-border)] py-1.5 pr-3 font-mono text-[10px] max-sm:border-r-0 max-sm:border-b"><b className="font-semibold text-[var(--color-muted)]">상태</b><em className="not-italic text-[var(--color-body)]">{isError ? "확인 필요" : "기록 없음"}</em></span>
          <span className="flex min-h-11 flex-col justify-center gap-0.5 border-r border-[var(--color-border)] px-3 py-1.5 font-mono text-[10px] max-sm:border-r-0 max-sm:border-b"><b className="font-semibold text-[var(--color-muted)]">기록 ID</b><em className="not-italic text-[var(--color-body)]">IM-{isError ? "A01" : "E01"}</em></span>
          <span className="flex min-h-11 flex-col justify-center gap-0.5 py-1.5 pl-3 font-mono text-[10px] max-sm:pl-0"><b className="font-semibold text-[var(--color-muted)]">다음 단계</b><em className="not-italic text-[var(--color-body)]">{isError ? "연결 다시 시도" : "상품 URL 등록"}</em></span>
        </div>
      </div>
      <span className="absolute bottom-5 right-5 grid h-12 w-12 place-items-center border border-[#d4dce8] font-mono text-[9px] font-semibold tracking-[0.12em] text-[#7790ba] -rotate-6" aria-hidden>SCAN<i className="absolute right-2 top-2 h-1 w-1 rounded-full bg-[var(--color-info)]" /></span>
    </div>
  );
}
