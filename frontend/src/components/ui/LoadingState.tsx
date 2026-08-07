// DESIGN.md §4 Loading State — table skeleton rows and a generic block
// skeleton. Shimmer is subtle and slow per MOTION_INTENSITY=2 (§15).

export function TableSkeleton({ rows = 5, cols = 6 }: { rows?: number; cols?: number }) {
  return (
    <div className="overflow-hidden rounded-[var(--radius-md)] border border-[var(--color-border)]">
      {Array.from({ length: rows }).map((_, r) => (
        <div
          key={r}
          className="flex h-10 items-center gap-4 border-t border-[var(--color-border)] px-3 first:border-t-0"
        >
          {Array.from({ length: cols }).map((_, c) => (
            <span
              key={c}
              className="h-3 flex-1 rounded-[var(--radius-sm)] bg-[var(--color-surface)]"
              style={{ animation: "skeleton-shimmer 1.4s ease-in-out infinite" }}
            />
          ))}
        </div>
      ))}
    </div>
  );
}

export function BlockSkeleton({ className }: { className?: string }) {
  return (
    <div
      className={"rounded-[var(--radius-md)] bg-[var(--color-surface)] " + (className ?? "h-40 w-full")}
      style={{ animation: "skeleton-shimmer 1.4s ease-in-out infinite" }}
    />
  );
}
