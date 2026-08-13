// The backend currently has no endpoint that reports adapter support status.
// Keep this frontend display in sync with backend/adapters/registry.py.

export type SupportLevel = "available" | "in_progress" | "unsupported";

export interface PlatformSupport {
  id: string;
  label: string;
  level: SupportLevel;
  statusLabel: string;
  note: string;
  method?: string;
}

export const SUPPORT_LEVEL_STYLE: Record<SupportLevel, { bg: string; fg: string; dot: string }> = {
  available: {
    bg: "var(--color-success-bg)",
    fg: "var(--color-success)",
    dot: "var(--color-success)",
  },
  in_progress: {
    bg: "var(--color-warning-bg)",
    fg: "var(--color-warning)",
    dot: "var(--color-warning)",
  },
  unsupported: {
    bg: "var(--color-surface)",
    fg: "var(--color-muted)",
    dot: "var(--color-muted)",
  },
};

export const PLATFORM_SUPPORT: PlatformSupport[] = [
  {
    id: "smartstore",
    label: "네이버 스마트스토어",
    level: "available",
    statusLabel: "사용 가능",
    note: "상품 수집 가능",
    method: "Direct CDP",
  },
  {
    id: "auction",
    label: "옥션",
    level: "available",
    statusLabel: "사용 가능",
    note: "상품 수집 가능",
    method: "Direct CDP",
  },
  {
    id: "gmarket",
    label: "G마켓",
    level: "available",
    statusLabel: "사용 가능",
    note: "상품 수집 가능",
    method: "Direct CDP",
  },
  {
    id: "11st",
    label: "11번가",
    level: "available",
    statusLabel: "사용 가능",
    note: "전용 어댑터 등록됨",
  },
  {
    id: "gsshop",
    label: "GS SHOP",
    level: "available",
    statusLabel: "사용 가능",
    note: "전용 어댑터 등록됨",
  },
  {
    id: "cjonstyle",
    label: "CJ온스타일",
    level: "available",
    statusLabel: "사용 가능",
    note: "전용 어댑터 등록됨",
  },
  {
    id: "ssg",
    label: "SSG / 이마트몰",
    level: "available",
    statusLabel: "사용 가능",
    note: "전용 어댑터 등록됨",
  },
  {
    id: "hnsmall",
    label: "홈앤쇼핑",
    level: "available",
    statusLabel: "사용 가능",
    note: "전용 어댑터 등록됨",
  },
  {
    id: "croket",
    label: "크로켓",
    level: "available",
    statusLabel: "사용 가능",
    note: "전용 어댑터 등록됨",
  },
  {
    id: "cokington",
    label: "코킹턴",
    level: "available",
    statusLabel: "사용 가능",
    note: "전용 어댑터 등록됨",
  },
  {
    id: "shoppingntmall",
    label: "쇼핑엔티",
    level: "available",
    statusLabel: "사용 가능",
    note: "전용 어댑터 등록됨",
  },
  {
    id: "lfmall",
    label: "LF몰",
    level: "available",
    statusLabel: "사용 가능",
    note: "전용 어댑터 등록됨",
  },
  {
    id: "naver_shopping",
    label: "네이버 쇼핑",
    level: "in_progress",
    statusLabel: "개발 중",
    note: "카탈로그/경유 페이지 확인용",
  },
  {
    id: "generic",
    label: "기타 URL",
    level: "in_progress",
    statusLabel: "개발 중",
    note: "사이트별 결과 확인 필요",
  },
  {
    id: "coupang",
    label: "쿠팡",
    level: "unsupported",
    statusLabel: "미지원",
    note: "현재 등록된 어댑터 없음",
  },
];

export const REGISTERABLE_PLATFORMS = PLATFORM_SUPPORT.filter((platform) => platform.level !== "unsupported");
