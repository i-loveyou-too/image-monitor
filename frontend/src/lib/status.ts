// Maps backend CrawlJob.status + status_reason (backend/crawler.py,
// backend/crawl_detection.py, backend/adapters/*.py) onto the 6 states this
// UI shows (DESIGN.md §4 StatusBadge). The backend has no single enum for
// this - status is a free-form string and status_reason is adapter-specific
// free text - so this mapping is necessarily heuristic and kept in one place
// so it doesn't drift page to page.

export type DisplayStatus =
  | "waiting"
  | "success"
  | "partial"
  | "login_required"
  | "blocked"
  | "failed";

export interface StatusInfo {
  status: DisplayStatus;
  label: string;
  reasonLabel: string | null;
}

const LOGIN_REASON_TOKENS = ["login", "로그인", "naver_login", "nidlogin"];

export function classifyJob(
  jobStatus: string | null | undefined,
  statusReason: string | null | undefined
): StatusInfo {
  const reason = statusReason ?? null;
  const reasonLower = (reason ?? "").toLowerCase();

  if (!jobStatus) {
    return { status: "waiting", label: "대기", reasonLabel: null };
  }
  if (jobStatus === "running" || jobStatus === "pending") {
    return { status: "waiting", label: "대기", reasonLabel: humanizeReason(reason) };
  }
  if (jobStatus === "success") {
    return { status: "success", label: "수집 완료", reasonLabel: humanizeReason(reason) };
  }
  if (jobStatus === "no_images") {
    return { status: "partial", label: "일부 성공", reasonLabel: humanizeReason(reason) };
  }
  if (jobStatus === "blocked") {
    const isLogin = LOGIN_REASON_TOKENS.some((t) => reasonLower.includes(t));
    return isLogin
      ? { status: "login_required", label: "로그인 필요", reasonLabel: humanizeReason(reason) }
      : { status: "blocked", label: "접근 차단", reasonLabel: humanizeReason(reason) };
  }
  if (jobStatus === "failed") {
    return { status: "failed", label: "실패", reasonLabel: humanizeReason(reason) };
  }
  return { status: "waiting", label: jobStatus, reasonLabel: humanizeReason(reason) };
}

// Turns machine-readable status_reason values (e.g.
// "naver_login_or_captcha", "saved_valid_images:7") into a short human
// sentence, per DESIGN.md §10 ("실패" 대신 이해 가능한 문장으로).
const REASON_LABELS: Record<string, string> = {
  redirected_to_naver_login: "네이버 로그인 페이지로 이동됨",
  naver_login_or_captcha: "로그인 또는 캡차 화면으로 이동됨",
  naver_search_entry_redirected_to_login: "네이버 검색 경유 진입에도 로그인 화면으로 이동됨",
  gmarket_gate_page: "지마켓 인증 게이트 페이지",
  cloudflare_challenge_not_resolved: "Cloudflare 차단 화면이 풀리지 않음",
  product_dom_not_found: "상품 페이지 요소를 찾지 못함",
  coupang_waf_access_denied: "쿠팡 방화벽(WAF)에 의해 접근 거부됨",
  ssg_waf_blocked: "SSG 방화벽(WAF)에 의해 접근 거부됨",
  not_a_product_page: "상품 페이지가 아닌 것으로 판단됨",
  no_valid_product_images_detected: "유효한 상품 이미지를 찾지 못함",
  crawl_exception: "수집 중 예외 발생",
};

export function humanizeReason(reason: string | null): string | null {
  if (!reason) return null;
  if (REASON_LABELS[reason]) return REASON_LABELS[reason];
  if (reason.startsWith("saved_valid_images:")) {
    const count = reason.split(":")[1];
    return `이미지 ${count}개 저장됨`;
  }
  if (reason.startsWith("blocked_page_detected:")) {
    const token = reason.split(":")[1];
    return `차단 페이지 감지됨 (감지어: ${token})`;
  }
  if (reason.startsWith("http_status:")) {
    return `HTTP 상태 코드 ${reason.split(":")[1]}`;
  }
  return reason;
}

export const STATUS_BADGE_STYLE: Record<
  DisplayStatus,
  { bg: string; fg: string }
> = {
  waiting: { bg: "var(--color-surface)", fg: "var(--color-muted)" },
  success: { bg: "var(--color-success-bg)", fg: "var(--color-success)" },
  partial: { bg: "var(--color-warning-bg)", fg: "var(--color-warning)" },
  login_required: { bg: "var(--color-info-bg)", fg: "var(--color-info)" },
  blocked: { bg: "var(--color-danger-bg)", fg: "var(--color-danger)" },
  failed: { bg: "var(--color-danger-bg)", fg: "var(--color-danger)" },
};
