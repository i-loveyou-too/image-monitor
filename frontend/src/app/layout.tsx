import type { Metadata } from "next";
import Link from "next/link";
import "./globals.css";

export const metadata: Metadata = {
  title: "이미지 도용 모니터링",
  description: "쇼핑몰 상품 이미지 도용 모니터링 운영 도구",
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html lang="ko" className="h-full antialiased">
      <body className="min-h-full flex flex-col">
        <header className="border-b border-[var(--color-border)]">
          <nav className="mx-auto flex h-14 max-w-[1280px] items-center gap-6 px-6">
            <Link href="/" className="text-[15px] font-semibold text-[var(--color-foreground)]">
              이미지 도용 모니터링
            </Link>
            <Link href="/" className="text-[14px] text-[var(--color-body)] hover:text-[var(--color-foreground)]">
              대시보드
            </Link>
            <Link
              href="/products"
              className="text-[14px] text-[var(--color-body)] hover:text-[var(--color-foreground)]"
            >
              상품 링크 목록
            </Link>
          </nav>
        </header>
        <main className="mx-auto w-full max-w-[1280px] flex-1 px-6 py-6">{children}</main>
      </body>
    </html>
  );
}
