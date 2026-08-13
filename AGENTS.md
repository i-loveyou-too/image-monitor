# Image Monitor — Agent Instructions

## Project Purpose

This repository is an automated e-commerce product image monitoring system.

The system imports product information from spreadsheets or the database, visits product/detail pages, collects product images, stores evidence and metadata, and reports whether image collection succeeded or was blocked.

The main goal is reliable, repeatable, automated image collection with clear evidence of what happened.

Do not optimize merely for making a scraper appear successful. Correctly reporting `blocked`, `no_images`, or `failed` is preferable to returning incorrect images.

---

## Tech Stack

Primary stack:

* Python 3.11
* FastAPI
* SQLAlchemy
* Playwright
* Chromium
* PostgreSQL or the project's configured database
* Frontend technologies should be determined from the existing repository before making changes.

Browser automation should use the project's existing Playwright architecture unless explicitly instructed otherwise.

Do not introduce Selenium, Puppeteer, a new browser framework, or paid scraping APIs unless explicitly requested.

---

## Core Architecture Principles

The project supports multiple commerce platforms through platform-specific adapters.

Examples may include:

* Gmarket
* Auction
* 11st
* Smartstore
* Naver Shopping
* GS SHOP
* CJ OnStyle
* Coupang

Do not force every platform through one generic scraping implementation when platform-specific behavior is required.

Prefer:

1. shared infrastructure for browser/session/storage/status handling
2. platform-specific adapters for selectors, navigation, image extraction, and blocking detection

When adding a new platform, inspect existing adapters before introducing a new architecture.

---

## Current Platform Reality

Some commerce platforms may intentionally block automated browser access.

Known outcomes can include:

* normal success
* authentication redirect
* CAPTCHA
* Cloudflare challenge
* HTTP 403
* rate limiting
* anti-bot pages
* no valid product images

These are legitimate states.

Do NOT:

* disguise a blocked page as `success`
* save CAPTCHA/challenge/logo/navigation images as product images
* remove block detection merely to increase success counts
* endlessly retry a blocked platform
* introduce aggressive anti-bot bypass behavior without explicit instruction

Prefer deterministic detection and clear status reporting.

---

## Collection Status

Preserve the project's existing status model.

Expected states may include:

* `pending`
* `running`
* `success`
* `no_images`
* `blocked`
* `failed`

Do not rename or remove existing states without checking every backend, database, API, and frontend consumer.

`blocked` must remain distinguishable from ordinary execution failure.

---

## Browser Automation Rules

Browser automation should be as automatic as reasonably possible.

When a browser window must be opened:

* complete the collection flow automatically
* close pages/contexts/browsers after processing
* clean up resources even when exceptions occur
* avoid leaving Chromium processes running
* avoid requiring staff to manually click browser controls unless explicitly requested

Prefer `try/finally` or equivalent cleanup guarantees.

Do not change headless/headful behavior globally unless the task requires it.

When debugging platform-specific issues, it is acceptable to temporarily use visible browser mode, but do not make debugging settings the production default without explicit instruction.

---

## Product Image Rules

The system exists to collect actual product/detail images.

Avoid collecting:

* site logos
* header images
* navigation icons
* advertisements
* recommendation widgets
* footer images
* tracking pixels
* CAPTCHA assets
* Cloudflare assets
* unrelated thumbnails

Preserve image display order whenever it can be determined.

Do not silently deduplicate images if doing so destroys meaningful display ordering.

---

## Evidence and Auditability

Collection results should remain auditable.

Preserve or improve evidence such as:

* `page_full.png`
* final page URL
* collection timestamp
* started_at
* finished_at
* display order
* SHA-256
* perceptual hash (pHash)
* metadata JSON
* collection status
* error/block reason

Do not remove evidence-generation behavior merely to simplify the scraper.

If a collection fails or is blocked, retain enough evidence to diagnose why.

---

## File Storage

Existing storage conventions should be preserved.

Expected structure resembles:

`storage/{platform}_{category}_{seller}_{product}/{collection_timestamp}/`

Human-readable folder names are desirable, while stable internal identifiers may still be used when needed.

Before changing storage naming:

1. inspect existing references
2. check database paths
3. check frontend/API consumers
4. preserve compatibility with previously collected data

Do not delete historical collection files unless explicitly requested.

---

## Spreadsheet / Import Rules

Imported spreadsheet data may contain fields such as:

* Platform
* Category
* SellerName
* ProductName
* Price
* ProductUrl
* ImageUrl
* Detection

Do not assume spreadsheet fields are perfectly accurate.

For example, `SellerName` may need to be extracted from the actual commerce page.

Do not overwrite source data without understanding whether the project treats the spreadsheet as immutable input or editable state.

---

## Platform Adapter Changes

When fixing a scraper for a particular platform:

1. identify the affected adapter
2. reproduce or inspect the failure
3. determine whether the page is:

   * normally rendered
   * redirected
   * blocked
   * rate limited
   * login gated
4. modify only the smallest relevant scope
5. preserve behavior for other platforms
6. verify browser cleanup
7. verify output status and evidence

Avoid modifying shared scraping infrastructure when the bug is isolated to one platform.

---

## Debugging Rules

Before editing:

1. inspect the relevant code
2. trace the current execution path
3. identify the root cause
4. inspect related callers

Do not immediately rewrite modules because a single collection failed.

Prefer targeted fixes over broad refactoring.

When fixing a bug, explain internally whether it is:

* selector failure
* navigation failure
* anti-bot blocking
* authentication issue
* network issue
* parsing issue
* storage issue
* database/API issue
* frontend presentation issue

Do not hide exceptions with broad `except Exception: pass`.

Errors should contain enough context for later debugging while avoiding secrets.

---

## Safety Around Anti-Bot Systems

Do not implement stealth, CAPTCHA solving, fingerprint spoofing, residential proxies, credential harvesting, or other anti-bot circumvention unless the user explicitly requests a compliant approach and the change is appropriate.

Default behavior for anti-bot challenges is:

1. detect
2. capture evidence
3. mark `blocked`
4. stop or use the project's existing retry policy

A blocked result is not automatically a scraper bug.

---

## Environment Rules

Never commit:

* `.env`
* passwords
* API keys
* cookies containing authenticated sessions
* private tokens
* database credentials
* private certificates

Use the existing environment configuration pattern.

Do not replace a working `.env` file or invent production credentials.

If an environment variable is missing, report the missing variable clearly.

---

## Python Environment

Target Python version is Python 3.11 unless repository configuration says otherwise.

Before installing dependencies, determine whether an existing virtual environment should be used.

Preferred setup is conceptually:

```bash
python3.11 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r backend/requirements.txt
python -m playwright install chromium
```

Do not assume the global Python installation contains project dependencies.

Do not downgrade project code to support Python 3.9 unless explicitly requested.

---

## Backend

For FastAPI backend changes:

* preserve existing route compatibility
* inspect request/response models before changing schemas
* avoid introducing breaking API changes
* preserve database compatibility
* verify startup imports
* keep scraping operations from blocking unrelated API operations where the current architecture supports asynchronous/background execution

Do not replace the existing architecture simply because another architecture would be cleaner.

---

## Frontend

When modifying the UI:

* preserve existing functionality
* accurately distinguish `success`, `blocked`, `failed`, and `no_images`
* do not make blocked collections look successful
* keep diagnostics understandable
* avoid unnecessary redesign when the task concerns scraping behavior

Do not modify unrelated screens during a platform adapter task.

---

## Testing and Verification

After making changes, run the smallest relevant checks first.

For Python changes, at minimum check for:

* import errors
* syntax errors
* application startup problems

Use existing tests when present.

When an adapter is changed, prefer testing that adapter rather than triggering all platforms unnecessarily.

Do not declare a platform fixed solely because the program exited without an exception.

A successful verification should examine:

* resulting status
* final URL
* collected image count
* evidence screenshot when relevant
* metadata
* browser cleanup

---

## Git Rules

Before committing:

* inspect `git status`
* inspect `git diff`
* do not commit `.env`
* do not commit backup environment files
* do not accidentally commit local virtual environments
* do not commit temporary Chromium/debug files unless intentionally part of evidence storage

Keep commits focused.

Do not delete unrelated user changes.

Do not reset, discard, or overwrite existing uncommitted work without explicit permission.

---

## Scope Control

This is especially important.

When asked to fix one platform, do not redesign the entire scraper.

When asked to modify the frontend, do not rewrite backend collection logic unless necessary.

When asked to fix browser cleanup, do not change image extraction rules unnecessarily.

When asked to add a platform adapter, preserve all currently working adapters.

Always prefer the smallest safe change that solves the requested problem.

---

## Completion Standard

Before saying a task is complete:

1. review the actual changed files
2. confirm the requested behavior was implemented
3. run relevant checks where possible
4. report anything that could not be verified
5. distinguish code completion from real-world platform accessibility

Never claim that an anti-bot-protected marketplace is working unless it has actually been verified.

