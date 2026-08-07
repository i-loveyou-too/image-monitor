"use client";

import { useState } from "react";
import { Modal } from "./Modal";

// DESIGN.md §4 Image Gallery. The backend now returns browser-readable API
// URLs for saved evidence files; local filesystem paths are never rendered.

function isHttpUrl(value: string): boolean {
  return /^https?:\/\//i.test(value);
}

interface ThumbnailProps {
  src: string | null;
  alt: string;
  size?: number;
}

export function Thumbnail({ src, alt, size = 48 }: ThumbnailProps) {
  const [errored, setErrored] = useState(false);
  const boxStyle = { width: size, height: size };

  if (!src || !isHttpUrl(src) || errored) {
    return (
      <div
        style={boxStyle}
        className="flex shrink-0 items-center justify-center rounded-[var(--radius-sm)] border border-[var(--color-border)] bg-[var(--color-surface)]"
        title={src ?? "이미지 없음"}
      >
        <svg viewBox="0 0 24 24" className="h-4 w-4 text-[var(--color-muted)]" aria-hidden>
          <rect x="3" y="4" width="18" height="16" rx="1.5" fill="none" stroke="currentColor" strokeWidth="1.3" />
          <circle cx="8.5" cy="9.5" r="1.4" fill="currentColor" />
          <path d="M4 17l5-5 4 4 3-3 4 4" fill="none" stroke="currentColor" strokeWidth="1.3" />
        </svg>
      </div>
    );
  }

  // The crawler can return arbitrary third-party CDN hosts and backend evidence
  // routes, so next/image's domain allowlist can't be known ahead of time.
  return (
    // eslint-disable-next-line @next/next/no-img-element
    <img
      src={src}
      alt={alt}
      style={boxStyle}
      onError={() => setErrored(true)}
      className="shrink-0 rounded-[var(--radius-sm)] border border-[var(--color-border)] object-cover"
    />
  );
}

interface GalleryImage {
  id: string;
  url: string;
  role: string | null;
  width: number | null;
  height: number | null;
  displayOrder: number | null;
}

export function ImageGallery({ images, emptyLabel }: { images: GalleryImage[]; emptyLabel: string }) {
  const [preview, setPreview] = useState<GalleryImage | null>(null);

  if (images.length === 0) {
    return <p className="text-[13px] text-[var(--color-muted)]">{emptyLabel}</p>;
  }

  return (
    <>
      {/* 세로로 긴 상세 이미지를 강제로 자르지 않기 위해 가로 그리드 대신
          세로 스크롤 리스트로 표시 (DESIGN.md §4 Image Gallery). */}
      <div className="flex flex-col gap-4">
        {images.map((img) => (
          <button
            key={img.id}
            onClick={() => setPreview(img)}
            className="flex flex-col items-start gap-1.5 rounded-[var(--radius-md)] border border-[var(--color-border)] p-2 text-left hover:bg-[var(--color-surface)]"
          >
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img
              src={img.url}
              alt={`${img.role ?? "이미지"} #${img.displayOrder ?? ""}`}
              className="max-h-[520px] w-full rounded-[var(--radius-sm)] object-contain"
              loading="lazy"
            />
            <div className="flex w-full flex-wrap items-center justify-between gap-2">
              <span className="font-mono text-[12px] leading-4 text-[var(--color-muted)]">
                {img.role ?? "unknown"} · {img.width ?? "?"}×{img.height ?? "?"} · #{img.displayOrder ?? "-"}
              </span>
              <span className="flex items-center gap-2 text-[12px]">
                <a
                  href={img.url}
                  target="_blank"
                  rel="noreferrer"
                  onClick={(e) => e.stopPropagation()}
                  className="text-[var(--color-info)] hover:underline"
                >
                  원본 보기
                </a>
                <a
                  href={img.url}
                  download
                  onClick={(e) => e.stopPropagation()}
                  className="text-[var(--color-info)] hover:underline"
                >
                  다운로드
                </a>
              </span>
            </div>
          </button>
        ))}
      </div>
      <Modal open={!!preview} onClose={() => setPreview(null)} title="원본 이미지">
        {preview && (
          // eslint-disable-next-line @next/next/no-img-element
          <img src={preview.url} alt="" className="max-h-[80vh] w-full object-contain" />
        )}
      </Modal>
    </>
  );
}

export function EvidenceFilePreview({ label, url }: { label: string; url: string | null }) {
  const [errored, setErrored] = useState(false);

  if (!url || errored) {
    return <p className="text-[13px] text-[var(--color-muted)]">{label} 없음</p>;
  }

  return (
    <div className="flex flex-col gap-2 rounded-[var(--radius-md)] border border-[var(--color-border)] p-2">
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img
        src={url}
        alt={label}
        onError={() => setErrored(true)}
        className="max-h-[520px] w-full rounded-[var(--radius-sm)] object-contain"
      />
      <div className="flex items-center justify-end gap-3 text-[12px]">
        <a href={url} target="_blank" rel="noreferrer" className="text-[var(--color-info)] hover:underline">
          원본 보기
        </a>
        <a href={url} download className="text-[var(--color-info)] hover:underline">
          다운로드
        </a>
      </div>
    </div>
  );
}
