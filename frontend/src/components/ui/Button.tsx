"use client";

import { ButtonHTMLAttributes, forwardRef } from "react";
import { cn } from "@/lib/cn";

// Signal Ledger: compact, clear controls with cobalt reserved for the primary operation.
export type ButtonVariant = "primary" | "outline" | "ghost" | "danger-outline";

interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: ButtonVariant;
  loading?: boolean;
}

const VARIANT_CLASSES: Record<ButtonVariant, string> = {
  primary:
    "bg-[var(--color-cta-bg)] text-[var(--color-cta-fg)] border border-transparent shadow-[0_3px_8px_rgba(33,93,217,0.16)] hover:opacity-90 active:scale-[0.98]",
  outline:
    "bg-white text-[var(--color-foreground)] border border-[var(--color-border)] hover:bg-[var(--color-surface)] active:scale-[0.98]",
  ghost:
    "bg-transparent text-[var(--color-body)] border border-transparent hover:bg-[var(--color-surface)]",
  "danger-outline":
    "bg-transparent text-[var(--color-danger)] border border-[var(--color-danger)] hover:bg-[var(--color-danger-bg)]",
};

export const Button = forwardRef<HTMLButtonElement, ButtonProps>(
  ({ variant = "outline", loading, disabled, className, children, ...props }, ref) => {
    const isGhost = variant === "ghost";
    return (
      <button
        ref={ref}
        disabled={disabled || loading}
        className={cn(
          "relative inline-flex items-center justify-center gap-1.5 rounded-[var(--radius-md)] px-3.5 text-[14px] font-medium transition-[opacity,background-color] duration-[120ms] ease-out disabled:cursor-not-allowed disabled:opacity-40",
          isGhost ? "h-8" : "h-9",
          VARIANT_CLASSES[variant],
          className
        )}
        {...props}
      >
        {/* Loading keeps the button's width fixed (DESIGN.md §4 Button state
            contract) by hiding the label with visibility, not by removing it
            from layout. */}
        <span className={loading ? "invisible" : "inline-flex items-center gap-1.5"}>
          {children}
        </span>
        {loading && (
          <span
            aria-hidden
            className="absolute h-3.5 w-3.5 animate-spin rounded-full border-2 border-current border-t-transparent"
          />
        )}
        {loading && <span className="sr-only">처리 중</span>}
      </button>
    );
  }
);
Button.displayName = "Button";
