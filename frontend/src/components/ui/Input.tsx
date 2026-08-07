"use client";

import { InputHTMLAttributes, forwardRef } from "react";
import { cn } from "@/lib/cn";

// DESIGN.md §4 Input / Select — box variant only.
interface InputProps extends InputHTMLAttributes<HTMLInputElement> {
  error?: string | null;
}

export const Input = forwardRef<HTMLInputElement, InputProps>(
  ({ error, className, ...props }, ref) => {
    return (
      <div className="flex flex-col gap-1">
        <input
          ref={ref}
          className={cn(
            "h-9 rounded-[var(--radius-sm)] border px-3 text-[15px] text-[var(--color-foreground)] placeholder:text-[var(--color-muted)] transition-colors duration-[120ms] ease-out",
            "disabled:bg-[var(--color-surface)] disabled:text-[var(--color-muted)] disabled:cursor-not-allowed",
            error
              ? "border-[var(--color-danger)]"
              : "border-[var(--color-border)] focus:border-[var(--color-foreground)]",
            className
          )}
          aria-invalid={!!error}
          {...props}
        />
        {error && <p className="text-[12px] leading-4 text-[var(--color-danger)]">{error}</p>}
      </div>
    );
  }
);
Input.displayName = "Input";
