import { ReactNode, TdHTMLAttributes, ThHTMLAttributes } from "react";
import { cn } from "@/lib/cn";

// Signal Ledger: a sticky-header, evidence-friendly table shell that preserves page-level cell control.
// pages keep full control over custom cells (thumbnails, badges, actions).

export function Table({ children }: { children: ReactNode }) {
  return (
    <div className="overflow-x-auto rounded-[var(--radius-md)] border border-[var(--color-border)] bg-white shadow-[0_6px_18px_rgba(21,32,51,0.04)]">
      <table className="w-full min-w-[720px] border-collapse text-left text-[13px]">
        {children}
      </table>
    </div>
  );
}

export function TableHead({ children }: { children: ReactNode }) {
  return <thead className="sticky top-0 z-[1] bg-[var(--color-canvas-subtle)]">{children}</thead>;
}

export function TableBody({ children }: { children: ReactNode }) {
  return <tbody>{children}</tbody>;
}

export function TableRow({
  children,
  onClick,
}: {
  children: ReactNode;
  onClick?: () => void;
}) {
  return (
    <tr
      onClick={onClick}
      className={cn(
        "border-t border-[var(--color-border)] first:border-t-0 transition-colors hover:bg-[#fafcff]",
        onClick && "cursor-pointer"
      )}
    >
      {children}
    </tr>
  );
}

export function TableHeaderCell({
  children,
  className,
  ...props
}: ThHTMLAttributes<HTMLTableCellElement>) {
  return (
    <th
      className={cn(
        "h-10 px-3 text-[10px] font-bold tracking-[0.04em] text-[var(--color-muted)]",
        className
      )}
      {...props}
    >
      {children}
    </th>
  );
}

export function TableCell({
  children,
  className,
  ...props
}: TdHTMLAttributes<HTMLTableCellElement>) {
  return (
    <td className={cn("h-12 px-3 align-middle text-[var(--color-body)]", className)} {...props}>
      {children}
    </td>
  );
}
