---
omd: 0.1
brand: 이미지 도용 모니터링 시스템
bootstrapped_from: toss
bootstrapped_at: 2026-08-05
---

<!-- omd:unresolved: color -->
<!-- 이 프로젝트는 사용자가 명시적으로 요청한 흑백 중심 팔레트를 사용합니다.
     이는 omd:init의 표준 delta_set (hue/saturation/lightness shift)보다 훨씬
     큰 변형입니다 — Toss의 블루 중심 액션 컬러 자체를 유지하지 않고 흑색으로
     치환했습니다. 유지한 것: 타이포그래피 스케일 구조, spacing 스케일 성격,
     버튼/인풋/배지의 state 계약(loading/disabled/pressed/focus/error),
     "명확한 다음 행동" voice 원칙. 버리지 않은 이유: 이 서비스는 소비자 대상
     금융 제품이 아니라 내부 운영자가 하루 종일 표와 이미지를 스캔하는 B2B
     도구이므로, Toss의 신뢰감 있는 블루보다 "판단을 방해하지 않는 무채색 +
     상태에만 쓰는 제한된 색"이 실제 업무에 더 맞다고 판단했습니다. -->

# Design System — 이미지 도용 모니터링 시스템

Base reference: **Toss (TDS Mobile + toss.im)**, hybrid variation. Toss의 타이포/스페이싱/상태 계약 철학은 보존하고, 색은 사용자 지정에 따라 흑백 중심으로 전면 재설계했습니다. Toss 화면을 그대로 복제하지 않습니다.

**Taste dial (design-taste-frontend, tasteskill):**
```
DESIGN_VARIANCE: 4   (1=완전대칭 ~ 10=예술적 혼돈 — 업무 도구이므로 낮게)
MOTION_INTENSITY: 2  (1=정적 ~ 10=시네마틱 — 기능적 인터랙션만)
VISUAL_DENSITY: 7    (1=갤러리형 여백 ~ 10=콕핏형 조밀 — 표/이미지 비교가 핵심 업무)
```
tasteskill 자체는 "not dashboards, not data tables"라고 명시하지만, dial 메커니즘과 anti-slop 원칙(불필요한 그라데이션/글래스모피즘/과도한 카드화 금지)은 그대로 적용했습니다. 프리셋상 "trust-first / regulated" (3-4 / 2-3 / 4-5)에 가장 가깝고, DENSITY만 업무 특성상 위로 올렸습니다.

## 0. Brand Personality (브랜드 성격)

이 서비스는 "쇼핑몰 이미지 도용을 감시하는 조용한 관제 도구"입니다. 화려하게 설득할 필요가 없는 내부 운영자용 도구이므로, 브랜드 성격은 **차분함 · 정확함 · 즉답 가능함**입니다.

- **차분함**: 색으로 주의를 끌지 않는다. 강조는 흑백 대비와 타이포그래피 위계로만 한다.
- **정확함**: 상태는 항상 근거(status_reason)와 함께 보여준다. "실패"라고만 말하지 않고 왜 실패했는지 바로 옆에 둔다.
- **즉답 가능함**: Toss의 "Easy to answer" 원칙을 내부 도구 맥락으로 옮긴다 — 운영자가 이 화면을 보고 3초 안에 "지금 뭘 해야 하는가"를 알 수 있어야 한다.

## 1. Visual Theme & Atmosphere

무채색 캔버스 위에 하나의 강조(검정 CTA)만 두는 화면. 카드로 모든 것을 감싸지 않고, 표와 여백 자체로 구획을 나눈다. Toss의 "state가 명확한 컴포넌트" 철학은 유지하되, TDS Mobile의 큰 터치 버튼 대신 데스크톱 밀도에 맞는 컴팩트한 컨트롤을 쓴다.

**Key Characteristics:**
- 배경은 흰색(`#ffffff`) 또는 아주 옅은 회색(`#fafafb`)
- 본문은 검정에 가까운 회색(`#191f28` — Toss foreground 값을 그대로 계승)
- 주요 CTA만 검정 배경 + 흰색 글자. 그 외 액션은 아웃라인 또는 텍스트 버튼
- 성공/경고/실패는 최소 채도의 세 가지 색으로만 한정
- 그라데이션, 네온, 글래스모피즘, 과도한 카드 중첩 금지

## 2. Color Palette & Roles

| Token | Value | 근거 |
|---|---:|---|
| `color.canvas` | `#ffffff` | Toss canvas 그대로 계승 |
| `color.canvas-subtle` | `#fafafb` | 표/사이드바 등 미세 구획용, Toss surface(`#f2f4f6`)보다 옅게 조정 (카드로 감싸지 않는 대신 배경차만 사용하기 위해) |
| `color.surface` | `#f2f4f6` | Toss surface 그대로. hover/선택 행 배경 |
| `color.foreground` | `#191f28` | Toss foreground 그대로. 본문 최상위 텍스트 |
| `color.body` | `#4e5968` | Toss body 그대로. 일반 본문 |
| `color.muted` | `#8b95a1` | Toss muted 그대로. 보조 텍스트, placeholder, 타임스탬프 |
| `color.border` | `#e5e8eb` | Toss border 그대로. 표 구분선, 인풋 테두리 |
| `color.cta-bg` | `#111318` | 순검정 대신 아주 살짝 부드러운 검정 (Toss foreground보다 한 단계 진하게) — 주요 CTA 전용 |
| `color.cta-fg` | `#ffffff` | CTA 위 텍스트 |
| `color.success` | `#0a8f5b` | 저채도 그린. "수집 완료"에만 사용 |
| `color.success-bg` | `#eaf7f1` | success 배지 배경 |
| `color.warning` | `#a15c00` | 저채도 앰버. "일부 성공"에만 사용 |
| `color.warning-bg` | `#fbf1e2` | warning 배지 배경 |
| `color.danger` | `#e42939` | Toss danger 그대로. "실패/차단"에만 사용 |
| `color.danger-bg` | `#fdecee` | danger 배지 배경 |
| `color.info` | `#3182f6` | Toss primary를 그대로 가져오되 **액션이 아닌 "정보/로그인 필요" 배지 전용**으로만 격하 사용 |
| `color.info-bg` | `#e8f3ff` | Toss weak-background 그대로 |

**규칙**: `cta-bg`(검정)는 페이지당 주요 액션 1개(수집 실행, URL 등록, 다시 수집)에만. 나머지 버튼은 outline 또는 ghost. 색은 상태 배지 밖에서 절대 장식 목적으로 쓰지 않는다.

## 3. Typography Rules

Toss Product Sans는 라이선스 재배포 근거가 없으므로(레퍼런스 §3 "Unresolved" 참조), 웹 시스템 폰트 스택으로 대체하고 **크기/굵기/줄높이 비율은 Toss 수치를 그대로 계승**한다.

- **Family**: `Pretendard, -apple-system, BlinkMacSystemFont, "Apple SD Gothic Neo", "Segoe UI", sans-serif` (한국어 UI에서 Toss Product Sans와 형태적으로 가장 가까운 오픈 대체 폰트)
- **Monospace**: `"JetBrains Mono", ui-monospace, monospace` — SHA-256/pHash 같은 해시값 표기 전용 (Toss 레퍼런스에 없는 신규 필요라 별도 명시)

| Role | Size | Weight | Line Height | 근거 |
|---|---:|---:|---:|---|
| H1 | 28px | 700 | 38px | Toss H2(30/600/45)를 데스크톱 밀도에 맞게 한 단 축소 |
| H2 | 22px | 600 | 30px | Toss H3(24/600/36) 계승, 줄높이만 압축 |
| H3 | 17px | 600 | 24px | Toss H4(22/600/33) 계승, 표/카드 제목용으로 축소 |
| Body | 15px | 400 | 22px | Toss Body(16/400/24)를 데스크톱 표 밀도에 맞게 1px 축소 |
| Body Small | 13px | 400 | 18px | Toss Body Small(14/400/21) 계승 |
| Caption | 12px | 400 | 16px | 신규 — 타임스탬프, 파일 경로, 이미지 메타(WxH) 전용 |

## 4. Component Stylings

### Button
Toss TDS Button의 state 계약(loading/disabled/pressed/keyboard focus)을 그대로 유지하고, 색과 크기만 데스크톱 업무 도구에 맞게 조정.

| Variant | 배경 | 텍스트 | 테두리 | Radius | Height | 용도 |
|---|---|---|---|---|---|---|
| Primary | `cta-bg` #111318 | `cta-fg` #fff | none | 8px | 36px | 페이지당 1개의 주요 액션 |
| Outline | transparent | `foreground` | 1px `border` | 8px | 36px | 보조 액션 (다시 수집, 필터 적용) |
| Ghost | transparent | `body` | none | 8px | 32px | 표 행 내부 액션 (검색 초기화 등) |
| Danger-outline | transparent | `danger` | 1px `danger` | 8px | 36px | 삭제류 (드물게) |

State: `hover`(배경 8% 어둡게/밝게), `pressed`(4% 추가), `disabled`(0.4 opacity, cursor not-allowed), `loading`(텍스트 대신 스피너, 너비 고정 유지 — Toss 원칙 "loading 중 너비 유지" 그대로 계승), `focus-visible`(2px `info` 컬러 outline, 컬러 배지와 별개로 접근성 목적의 유일한 파란색 사용처).

### Input / Select (Toss Text Field 계승)
Toss의 box/line/big/hero 4종 대신, 데스크톱 폼에 필요한 **box 1종**만 채택 (모바일 hero/big은 이 화면비에 불필요).

- 기본: 1px `border`, radius 8px, height 36px, padding 0 12px, `body` 텍스트
- Focus: 테두리 `foreground`로 전환 + 2px `info` outline (색 사용 예외: 접근성 focus ring)
- Error: 테두리 `danger`, 하단에 12px `danger` 헬프 텍스트 (Toss "error" state 계승)
- Disabled: `surface` 배경, `muted` 텍스트
- Select는 Input과 동일 셸 + 우측 chevron, native `<select>` 접근성 유지

### Table (신규 — Toss 레퍼런스에 없음, 이 문서에서 최초 정의)
Toss는 모바일 제품이라 표가 없다. 이 섹션은 Toss 토큰(색/보더/spacing/타이포)만 그대로 가져와 이 프로젝트에서 처음 정의한다.

- Header row: `canvas-subtle` 배경, `muted` 12px 대문자 없는 라벨, 하단 1px `border`
- Body row: 40px height(밀도 우선), hover 시 `surface` 배경, 행 사이 1px `border`(zebra 줄무늬 없음 — 색 최소화 원칙)
- Cell padding: 8px 12px (spacing.md/sm 조합)
- 정렬 가능한 컬럼: 헤더에 caret 아이콘, 활성 정렬은 `foreground`, 비활성은 `muted`
- 긴 텍스트: 상품명 등은 1줄 말줄임 + title 속성으로 전체 노출 (표 자체를 무너뜨리지 않기 위함)

### StatusBadge (Toss Badge 계승 + 이 프로젝트의 6개 상태로 확정)
Toss Badge의 "fill or weak, semantic color, 설명용이지 액션 아님" 계약을 그대로 따르되, weak(옅은 배경 + 진한 텍스트)만 채택 — fill은 채도가 너무 강해 무채색 방향과 충돌.

| 상태 | 배경 | 텍스트 | 의미 |
|---|---|---|---|
| 대기 | `surface` #f2f4f6 | `muted` | 아직 수집 실행 전 |
| 수집 완료 | `success-bg` | `success` | 이미지 저장 성공 |
| 일부 성공 | `warning-bg` | `warning` | 이미지 일부만 유효 (no_images 등) |
| 로그인 필요 | `info-bg` | `info` | 로그인/세션 필요로 판단됨 |
| 접근 차단 | `danger-bg` | `danger` | WAF/차단 페이지 감지 |
| 실패 | `danger-bg` | `danger` (아이콘으로 차단과 구분) | 크롤 예외 발생 |

Badge는 항상 상태 텍스트 + 필요 시 status_reason을 여는 tooltip을 함께 둔다 (Toss "descriptive, not interactive" 계약 유지 — 배지 자체 클릭 불가, 옆의 별도 텍스트/버튼이 액션을 담당).

### Modal / Drawer (신규)
Toss 레퍼런스에 모달이 없으므로 이 프로젝트 색·spacing·radius 토큰으로 신규 정의.

- Modal: 화면 중앙, max-width 480px, `canvas` 배경, radius 12px, `border` 1px, 그림자는 §6 기준 최소 사용. URL 등록 폼 등 짧은 입력에 사용
- Drawer: 화면 우측에서 슬라이드, width 480px(desktop), 상세 정보를 표 위에서 바로 확인할 때 페이지 이동 없이 사용 (예: 상품 수집 상세를 목록에서 미리보기)
- 둘 다 배경 스크림은 `rgba(17,19,24,0.4)` (cta-bg의 40% — 새 색 도입 대신 기존 토큰 재사용)
- 닫기: ESC, 스크림 클릭, 우상단 X 버튼. 포커스는 열릴 때 첫 인터랙션 요소로, 닫히면 트리거로 복귀 (키보드 트랩 필수)

### Empty State (신규)
- 아이콘(선 굵기 1.5px 흑백 라인 아이콘) + H3 제목 + Body 설명 + Primary 버튼 1개
- 예: "등록된 상품 링크가 없어요" + "첫 상품 URL을 등록하면 자동 수집을 시작할 수 있어요" + [URL 등록] 버튼
- 장식적 일러스트/컬러 사용 금지 — 다른 화면과 동일한 흑백 언어 유지

### Loading State (신규)
- 표: 스켈레톤 행 (실제 행 height와 동일한 회색 바, `surface` 배경에 미세한 shimmer만 — Toss 원칙상 MOTION_INTENSITY=2이므로 shimmer는 은은하게, 1.2s 이상 주기)
- 버튼: 내부 스피너로 대체, 너비 고정 (Toss loading 계약 계승)
- 이미지: 회색 placeholder box, 로드 완료 시 즉시 전환(fade 없음 — motion 최소 원칙)

### Error State (신규)
- 인라인 오류(폼 필드): §Input Error 참조
- 페이지 레벨 오류(API 실패): Empty State와 동일 레이아웃이나 아이콘/제목만 danger 톤 텍스트로, 배경색은 바꾸지 않음(과잉 경고 금지) + "다시 시도" 버튼
- 크롤 실패(status=failed/blocked): 카드가 아니라 표 안 배지 + 옆에 status_reason 텍스트로 축약 노출, 상세 페이지에서 전체 노출

### Image Gallery (신규)
- 대표 이미지 1장은 크게(정사각 비율 유지, object-fit: contain — 실제 상품 이미지 비율 왜곡 금지)
- 상세 이미지는 세로로 긴 경우가 많으므로(원본이 세로 스캔 이미지) **가로 그리드로 자르지 않고 세로 스크롤 리스트**로 원본 비율 그대로 노출 — "긴 상세 이미지를 강제로 잘라내지 말 것" 요구사항 반영
- 각 이미지 하단에 caption(역할: 대표/상세, WxH, display_order) — Caption 타이포 토큰 사용
- `detail_merged.png`는 별도 탭/섹션으로, 개별 상세 이미지 리스트와 구분

## 5. Layout Principles

### Spacing System
Toss 클러스터(4/6/8/16/24/32)를 그대로 계승하고, 표 밀도를 위해 4px 하나만 추가.
`spacing: { xxs: 2, xs: 4, sm: 6, md: 8, lg: 16, xl: 24, xxl: 32 }`

### Grid & Container
- 데스크톱 우선 (내부 운영 도구, 태블릿 이상을 1차 타겟), 최대 컨텐츠 너비 1280px, 좌우 24px 여백
- 표는 컨테이너 폭을 넘지 않되, 컬럼이 많으면 표 자체만 가로 스크롤 (페이지 전체 스크롤과 분리)

### Border Radius Scale
"과도하게 둥근 카드 금지" 방향에 따라 Toss 버튼 radius(8~16px)보다 전반적으로 낮춤.
`radius: { sm: 6, md: 8, lg: 12 }` — sm=배지/인풋, md=버튼/모달, lg=사용 자제(대형 컨테이너 전용, 이 시스템에서는 모달 정도만)

## 6. Depth & Elevation

Toss는 공식 그림자 토큰을 승인하지 않음(레퍼런스 §6) — 이 프로젝트도 동일 원칙 계승하되, 모달/드로어처럼 실제로 위에 뜨는 레이어에는 최소한의 구분이 필요하므로 신규 최소 토큰 1개만 추가:
`shadow.overlay: 0 8px 24px rgba(17,19,24,0.12)` — 모달/드로어/드롭다운 전용. 그 외 모든 곳(표 행, 버튼, 배지)은 flat, 그림자 없음. border 1px가 기본 구분 수단.

## 7. Do's and Don'ts

### Do
- 표와 여백만으로 정보를 구획한다
- 상태는 항상 배지 + status_reason 텍스트를 함께 보여준다 (배지만 단독으로 두지 않음)
- 주요 액션은 페이지당 1개의 검정 버튼으로 한정한다
- 로딩/포커스/호버 등 기능적 인터랙션만 움직인다
- 원본 이미지 비율을 왜곡하지 않는다

### Don't
- 보라/파랑 그라데이션, 네온, 글래스모피즘 금지
- 모든 섹션을 카드로 감싸지 않는다
- 강한 그림자, 큰 radius 금지 (§6, §5 참조)
- 기능과 무관한 장식성 모션 금지 (MOTION_INTENSITY=2)
- Toss 화면을 그대로 복제하지 않는다 — 색은 이미 전면 재정의됨

## 8. Responsive Behavior

- **Desktop (≥1024px)**: 기준 레이아웃. 표는 전체 컬럼 노출
- **Tablet (768–1023px)**: 표 컬럼 우선순위제 — 썸네일/상품명/상태/수집실행만 고정 노출, 나머지는 행 확장(expand)으로 이동
- **Mobile (<768px)**: 표는 카드형 리스트로 전환하되 **핵심 정보(썸네일, 상품명, 상태, 마지막 수집시각)는 항상 보임** — "모바일에서도 핵심 정보가 사라지지 않아야 한다" 요구사항 반영. 상세 페이지의 이미지 갤러리는 모바일에서도 세로 스크롤 그대로 유지

## 9. Agent Prompt Guide

- "Primary 버튼은 `#111318` 배경, 흰 텍스트, 8px radius, 36px height, loading 중 폭 고정."
- "StatusBadge는 weak 스타일만 사용 — fill(진한 배경) 금지. 6개 상태 색은 §4 표를 벗어나지 않는다."
- "표 안에서 배지 옆에는 항상 status_reason을 축약해 같이 보여준다."
- "이미지 갤러리는 가로 그리드로 세로 이미지를 자르지 않는다 — 세로 스크롤 리스트."
- "새 컴포넌트가 필요하면 §4에 없는 것은 확장으로 표시하고, Toss 검증 컴포넌트인 것처럼 제시하지 않는다."

## 10. Voice & Tone

Toss의 "Easy to answer / Value first, cost later"를 내부 운영 도구 맥락으로 옮긴다: 사용자가 아니라 **운영자**가 청중이다. 화면은 운영자가 "지금 이 상품, 수집됐나? 안 됐으면 왜?"라는 질문에 3초 안에 답해야 한다.

- 상태는 명사가 아니라 이해 가능한 문장으로: "실패" 대신 "차단 페이지 감지됨 (WAF)"처럼 status_reason을 사람이 읽는 문장으로 보조한다
- 빈 화면/에러도 다음 행동을 항상 명시한다 (Toss "Value first, cost later" → 여기서는 "원인 먼저, 다음 행동 그다음")
- 불필요한 격려/이모지/느낌표 금지 — 업무 도구는 감정을 연기하지 않는다
- 약어는 최초 등장 시 풀어쓴다 (예: "WAF(방화벽 차단)")

## 11. Brand Narrative

이 시스템은 쇼핑몰 리셀러들의 상품 이미지가 서로 도용되고 있는지를 추적하기 위해 만들어졌습니다. 여러 플랫폼(11번가, GS SHOP, CJ온스타일, 옥션, 스마트스토어, 쿠팡 및 다수의 소규모 쇼핑몰)에 흩어진 동일 상품의 판매 링크를 등록하면, 시스템이 자동으로 각 페이지를 방문해 대표/상세 이미지를 수집하고 해시(SHA-256, pHash)를 남깁니다. 브랜드가 지향하는 것은 화려한 소비자 제품이 아니라, **운영자가 매일 반복하는 확인 작업을 대신 해주는 조용한 도구**입니다.

## 12. Principles

1. 색은 상태를 설명할 때만 쓴다 — 장식이 아니다.
2. 실패는 항상 이유와 함께 보여준다 (status_reason 없는 실패 표시는 없다).
3. 표와 이미지를 나란히 빠르게 비교할 수 있는 밀도를 우선한다.
4. 모션은 기능(로딩/포커스/호버)에만 쓴다.
5. 원본 증거(이미지, 스크린샷)는 절대 잘리거나 왜곡되지 않는다.

## 13. Personas

- **모니터링 운영자**: 하루에 수십~수백 개의 등록 상품을 훑으며 "새로 차단된 곳이 있는지", "재시도가 필요한 곳이 있는지"를 표에서 빠르게 스캔한다. 표의 정보 밀도와 상태 배지의 즉시성이 가장 중요하다.
- **증거 검토자**: 특정 상품 하나를 깊이 파고들어 대표/상세 이미지, 스크린샷, 해시값을 다른 판매자의 것과 비교한다. 이미지 원본 비율 보존과 SHA-256/pHash 노출이 가장 중요하다.
- **신규 등록자**: 새 URL을 등록하고 바로 수집을 실행해 결과를 확인한다. 등록 폼의 단순함과 즉각적인 상태 피드백이 가장 중요하다.

## 14. States

| Component | State 계약 |
|---|---|
| Button | hover, pressed, disabled, loading(폭 고정), keyboard focus |
| Input / Select | default, focus, error(헬프 텍스트 동반), disabled |
| StatusBadge | 대기 / 수집 완료 / 일부 성공 / 로그인 필요 / 접근 차단 / 실패 (§4 색 고정) |
| Table row | default, hover, (선택 시) selected |
| Modal / Drawer | opening, open, closing (motion 최소), focus-trapped |
| Empty State | 목록 없음 전용, 항상 액션 1개 동반 |
| Loading State | 표 skeleton, 버튼 spinner, 이미지 placeholder |
| Error State | 인라인(필드) / 페이지 레벨, 항상 재시도 또는 다음 행동 동반 |
| Image Gallery | loading placeholder → loaded, 클릭 시 원본 크기 보기(모달) |

## 15. Motion & Easing

MOTION_INTENSITY=2 — 정적에 가깝게. 유일하게 허용되는 모션은 기능적 인터랙션:

- Hover/focus 전환: 120ms `ease-out`
- Drawer 슬라이드: 200ms `ease-out` (그 이상 지속시간 금지 — 업무 도구에서 대기시간으로 느껴짐)
- Modal: fade 150ms만, scale 트랜지션 없음(과한 모션 금지)
- Loading skeleton shimmer: 1.4s 이상 주기, 은은하게
- 그 외 스크롤 reveal, 진입 애니메이션, 패럴랙스 등 장식성 모션은 전부 금지
