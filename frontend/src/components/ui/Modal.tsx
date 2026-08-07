"use client";

import { ReactNode, useEffect, useRef } from "react";
import { createPortal } from "react-dom";

// DESIGN.md §4 Modal / Drawer. `side` picks between the centered modal
// (short forms, e.g. URL 등록) and the right-side drawer (previewing a
// product's detail without leaving the list).
interface ModalProps {
  open: boolean;
  onClose: () => void;
  title: string;
  children: ReactNode;
  side?: "center" | "right";
}

export function Modal({ open, onClose, title, children, side = "center" }: ModalProps) {
  const panelRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    document.addEventListener("keydown", onKeyDown);
    panelRef.current?.focus();
    return () => document.removeEventListener("keydown", onKeyDown);
  }, [open, onClose]);

  if (!open) return null;

  const panel =
    side === "center" ? (
      <div className="flex min-h-full items-center justify-center p-6">
        <div
          ref={panelRef}
          tabIndex={-1}
          role="dialog"
          aria-modal="true"
          aria-label={title}
          className="w-full max-w-[480px] rounded-[var(--radius-lg)] border border-[var(--color-border)] bg-[var(--color-canvas)] shadow-[var(--shadow-overlay)] outline-none animate-[modal-fade_150ms_ease-out]"
        >
          <ModalHeader title={title} onClose={onClose} />
          <div className="p-5">{children}</div>
        </div>
      </div>
    ) : (
      <div className="flex min-h-full justify-end">
        <div
          ref={panelRef}
          tabIndex={-1}
          role="dialog"
          aria-modal="true"
          aria-label={title}
          className="h-full w-full max-w-[480px] border-l border-[var(--color-border)] bg-[var(--color-canvas)] shadow-[var(--shadow-overlay)] outline-none animate-[drawer-slide_200ms_ease-out] overflow-y-auto"
        >
          <ModalHeader title={title} onClose={onClose} />
          <div className="p-5">{children}</div>
        </div>
      </div>
    );

  return createPortal(
    <div className="fixed inset-0 z-50 overflow-y-auto">
      <div
        className="fixed inset-0 bg-[rgba(17,19,24,0.4)]"
        onClick={onClose}
        aria-hidden
      />
      <div className="relative">{panel}</div>
    </div>,
    document.body
  );
}

function ModalHeader({ title, onClose }: { title: string; onClose: () => void }) {
  return (
    <div className="flex items-center justify-between border-b border-[var(--color-border)] px-5 py-3.5">
      <h2 className="text-[17px] font-semibold text-[var(--color-foreground)]">{title}</h2>
      <button
        onClick={onClose}
        aria-label="닫기"
        className="flex h-7 w-7 items-center justify-center rounded-[var(--radius-sm)] text-[var(--color-muted)] hover:bg-[var(--color-surface)]"
      >
        <svg viewBox="0 0 20 20" className="h-4 w-4" aria-hidden>
          <path
            d="M5 5l10 10M15 5L5 15"
            stroke="currentColor"
            strokeWidth="1.5"
            strokeLinecap="round"
          />
        </svg>
      </button>
    </div>
  );
}
