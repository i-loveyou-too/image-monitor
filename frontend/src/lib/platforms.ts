// No backend endpoint reports adapter/platform support status (this is a
// reported gap - see the frontend README "부족한 API"). This list is derived
// by reading backend/adapters/registry.py directly, in the same order the
// adapters are registered, and must be re-synced by hand if that file
// changes. Support labels reflect what this session's own live testing
// against each platform actually confirmed - not aspirational status.

export type SupportLevel = "stable" | "unstable" | "blocked";

export interface PlatformSupport {
  id: string;
  label: string;
  level: SupportLevel;
  note: string;
}

export const PLATFORM_SUPPORT: PlatformSupport[] = [
  { id: "11st", label: "11번가", level: "stable", note: "전용 어댑터" },
  { id: "gsshop", label: "GS SHOP", level: "stable", note: "전용 어댑터" },
  { id: "cjonstyle", label: "CJ온스타일", level: "stable", note: "전용 어댑터" },
  { id: "auction", label: "옥션", level: "stable", note: "전용 어댑터 (Selenium)" },
  { id: "smartstore", label: "네이버 스마트스토어", level: "blocked", note: "세션 필요로 보류 중" },
  { id: "coupang", label: "쿠팡", level: "unstable", note: "Akamai WAF, 1건 성공 후 재현 불안정" },
  { id: "ssg", label: "SSG / 이마트몰", level: "unstable", note: "headless 차단, headed 폴백 불안정" },
  { id: "hnsmall", label: "홈앤쇼핑", level: "stable", note: "전용 어댑터" },
  { id: "croket", label: "크로켓", level: "stable", note: "전용 어댑터" },
  { id: "cokington", label: "코킹턴", level: "stable", note: "전용 어댑터" },
  { id: "shoppingntmall", label: "쇼핑엔티", level: "stable", note: "전용 어댑터" },
  { id: "lfmall", label: "LF몰", level: "stable", note: "전용 어댑터" },
  { id: "generic", label: "기타 (범용 어댑터)", level: "unstable", note: "사이트별 검증 없음" },
];
