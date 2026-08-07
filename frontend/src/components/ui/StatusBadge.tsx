import { DisplayStatus, STATUS_BADGE_STYLE } from "@/lib/status";

// DESIGN.md §4 StatusBadge — weak style only, descriptive not interactive.
interface StatusBadgeProps {
  status: DisplayStatus;
  label: string;
  reasonLabel?: string | null;
  // Table cells are width-constrained (DESIGN.md §4 Table) - compact hides
  // the inline reason text and relies on the badge's title tooltip instead,
  // so the badge itself never wraps across lines.
  compact?: boolean;
}

export function StatusBadge({ status, label, reasonLabel, compact }: StatusBadgeProps) {
  const style = STATUS_BADGE_STYLE[status];
  return (
    <span className="inline-flex items-center gap-1.5 whitespace-nowrap">
      <span
        className="inline-flex h-6 items-center whitespace-nowrap rounded-[var(--radius-sm)] px-2 text-[12px] font-medium"
        style={{ backgroundColor: style.bg, color: style.fg }}
        title={reasonLabel ?? undefined}
      >
        {label}
      </span>
      {reasonLabel && !compact && (
        <span className="hidden whitespace-nowrap text-[12px] text-[var(--color-muted)] md:inline">
          {reasonLabel}
        </span>
      )}
    </span>
  );
}
