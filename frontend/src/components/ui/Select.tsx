"use client";

import { SelectHTMLAttributes, forwardRef } from "react";
import { cn } from "@/lib/cn";

// DESIGN.md §4 Input / Select — same shell as Input plus a chevron.
type SelectProps = SelectHTMLAttributes<HTMLSelectElement>;

export const Select = forwardRef<HTMLSelectElement, SelectProps>(
  ({ className, children, ...props }, ref) => {
    return (
      <div className="relative inline-block">
        <select
          ref={ref}
          className={cn(
            "h-9 appearance-none rounded-[var(--radius-sm)] border border-[var(--color-border)] bg-[var(--color-canvas)] pl-3 pr-8 text-[15px] text-[var(--color-foreground)] transition-colors duration-[120ms] ease-out focus:border-[var(--color-foreground)]",
            "disabled:bg-[var(--color-surface)] disabled:text-[var(--color-muted)] disabled:cursor-not-allowed",
            className
          )}
          {...props}
        >
          {children}
        </select>
        <svg
          aria-hidden
          viewBox="0 0 20 20"
          className="pointer-events-none absolute right-2.5 top-1/2 h-4 w-4 -translate-y-1/2 text-[var(--color-muted)]"
        >
          <path
            d="M5.5 7.5L10 12l4.5-4.5"
            fill="none"
            stroke="currentColor"
            strokeWidth="1.5"
            strokeLinecap="round"
            strokeLinejoin="round"
          />
        </svg>
      </div>
    );
  }
);
Select.displayName = "Select";
