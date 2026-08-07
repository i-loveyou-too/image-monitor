import { ReactNode } from "react";

// DESIGN.md §4 Empty State — icon + title + description + one action, no
// decorative illustration/color.
interface EmptyStateProps {
  title: string;
  description?: string;
  action?: ReactNode;
  tone?: "neutral" | "error";
}

export function EmptyState({ title, description, action, tone = "neutral" }: EmptyStateProps) {
  return (
    <div className="flex flex-col items-center gap-3 rounded-[var(--radius-md)] border border-[var(--color-border)] px-6 py-14 text-center">
      <svg
        aria-hidden
        viewBox="0 0 40 40"
        className={
          "h-9 w-9 " +
          (tone === "error" ? "text-[var(--color-danger)]" : "text-[var(--color-muted)]")
        }
      >
        <rect
          x="6"
          y="10"
          width="28"
          height="22"
          rx="2"
          fill="none"
          stroke="currentColor"
          strokeWidth="1.5"
        />
        <path d="M6 26l8-8 6 6 8-10 6 6" fill="none" stroke="currentColor" strokeWidth="1.5" />
        <circle cx="14" cy="16" r="2" fill="currentColor" />
      </svg>
      <h3 className="text-[17px] font-semibold text-[var(--color-foreground)]">{title}</h3>
      {description && (
        <p className="max-w-[360px] text-[14px] text-[var(--color-body)]">{description}</p>
      )}
      {action}
    </div>
  );
}
