# Image Monitor — Claude Code Instructions

This repository is the Image Monitor project.

Before making changes, read `AGENTS.md` in the repository root and follow it as the primary project guidance.

## Working Style

Do not immediately modify files after receiving a bug report.

First:

1. inspect the relevant files
2. trace the current code path
3. determine the likely root cause
4. identify the smallest safe change

Then implement the fix.

Avoid broad rewrites unless explicitly requested.

---

## Critical Rules

* Preserve currently working platform adapters.
* Do not change unrelated platforms while fixing one marketplace.
* Do not convert `blocked` results into `failed` or `success`.
* Do not treat CAPTCHA, Cloudflare, 403, login redirects, or rate limiting as ordinary selector bugs.
* Do not remove evidence collection.
* Do not change database schemas unless necessary.
* Do not change API contracts without checking frontend consumers.
* Do not commit secrets or `.env` files.
* Do not discard existing uncommitted user changes.

---

## Browser Automation

The project uses Playwright.

Prefer the existing Playwright infrastructure.

When browser windows or contexts are created, ensure they are closed after processing even when errors occur.

Do not leave debug browsers running after a collection finishes.

Do not introduce Selenium or another browser automation framework without explicit instruction.

---

## Adapter Work

For marketplace-specific tasks, locate the corresponding adapter first.

Before changing selectors, determine whether the failure is actually caused by:

* page structure
* navigation
* redirects
* login requirements
* Cloudflare
* CAPTCHA
* HTTP blocking
* rate limiting

Only modify shared infrastructure if the issue genuinely belongs there.

---

## Verification

Do not say "fixed" merely because code was edited.

Where possible, verify:

* application imports/startup
* affected adapter execution
* resulting collection status
* output image count
* final page URL
* evidence
* browser cleanup

If real-world verification cannot be performed, say that the implementation was changed but live platform behavior remains unverified.

---

## Scope

Make the smallest change needed for the user's request.

Do not refactor unrelated code.
Do not redesign unrelated UI.
Do not delete existing functionality.

If existing code and these instructions conflict, inspect the repository carefully and preserve existing production behavior unless the user explicitly requests a migration.
