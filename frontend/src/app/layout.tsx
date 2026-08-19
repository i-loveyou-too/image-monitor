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
      <body className="min-h-full">
        <div className="signal-shell">
          <aside className="signal-rail">
            <Link href="/" className="signal-brand" aria-label="Image Monitor 홈">
              <span className="brand-glyph" aria-hidden><i /></span>
              <span><strong>Image Monitor</strong><small>Signal Ledger</small></span>
            </Link>
            <p className="rail-label">OPERATIONS</p>
            <nav className="signal-nav" aria-label="주요 메뉴">
              <Link href="/"><i className="nav-symbol" aria-hidden>□</i><span>대시보드</span></Link>
              <Link href="/products"><i className="nav-symbol link" aria-hidden>↗</i><span>상품 링크</span></Link>
            </nav>
            <div className="rail-grow" />
            <div className="storage-note"><i /><span>증거 보관 모드</span></div>
            <div className="rail-user"><b>IM</b><span><strong>운영 워크스페이스</strong><small>이미지 모니터링</small></span></div>
          </aside>
          <div className="signal-workspace">
            <header className="signal-topbar"><span className="topbar-context"><i />이미지 수집 운영</span><span className="topbar-search">⌕&nbsp; 빠른 검색 <kbd>⌘ K</kbd></span></header>
            <main className="signal-main">{children}</main>
          </div>
        </div>
      </body>
    </html>
  );
}
