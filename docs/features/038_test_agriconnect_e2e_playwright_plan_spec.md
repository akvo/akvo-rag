# AgriConnect E2E Playwright & WhatsApp QA Plan - Implementation Plan

> **Template Adaptation & Path Standard**:
> - Adapted for an E2E QA & Playwright automation initiative (no backend DB models, migrations, or Next.js UI components are modified).
> - All paths are relative to the repository root (`/e2e/...`, `/docs/qa/...`).

## Overview

Provide a repeatable, parameterized Playwright E2E test suite for **AgriConnect** that runs locally against any target environment (Test Site or Local) via CLI URL parameter or `.env.e2e`, automatically captures screenshots for QA evidence, and pairs with a structured **Manual WhatsApp Chatbot Test Plan** so the full end-to-end flow can be verified and shared with the team.

### 5W1H Summary
- **Who**: QA / Developer executing E2E verification on AgriConnect.
- **What**: Parameterized Playwright E2E suite (Web Portal: Auth, Knowledge Base CRUD, Document Upload & Ingestion Status, Negative Validation, Cleanup) + Manual WhatsApp Chatbot QA Checklist + Shareable Test Plan template.
- **Where**: `/e2e/` (isolated Playwright workspace), `/docs/qa/test-plan-agriconnect-e2e.md` (shareable Test Plan), `.gitignore` (ignore `.env.e2e`, `test-results/`, `playwright-report/`).
- **When**: Run on-demand before/after deployments to Test Site (`https://agriconnect2.akvotest.org`) or Local (`http://localhost:3000`).
- **Why**: Enables fast, reproducible E2E verification with automatic visual evidence (screenshots) without hardcoding URLs or credentials, while keeping WhatsApp chatbot testing practical via manual verification.
- **How**: Config loads `.env.e2e` first, allows override via `--url` CLI flag or `AGRICONNECT_BASE_URL` env var, executes key user journeys, saves screenshots, and cleans up `[E2E-PW-*]` test data.

---

## Architecture Overview

1. **Configuration Resolution**: `run-e2e.sh --url <URL>` (or `AGRICONNECT_BASE_URL=<URL>`) overrides `.env.e2e`, which overrides the default fallback (`https://agriconnect2.akvotest.org`).
2. **Playwright Execution**: Launches Chromium headless/headed against `baseURL`, signs in using credentials from `.env.e2e`, creates an isolated `[E2E-PW-<timestamp>]` Knowledge Base, uploads a valid PDF and an invalid file, polls until ingestion reaches `Completed`, captures screenshots at every key milestone, and deletes the test KB in `afterAll`.
3. **Manual WhatsApp Chatbot Verification**: Tester sends real messages from WhatsApp to the AgriConnect bot targeting the tested KB and records screenshots + Pass/Fail into the Test Plan.
4. **Reporting**: Playwright outputs `playwright-report/` + `e2e/screenshots/*.png`, combined into `/docs/qa/test-plan-agriconnect-e2e.md` for sharing.

```mermaid
sequenceDiagram
    participant Tester
    participant Runner as run-e2e.sh / Playwright
    participant Env as .env.e2e / --url
    participant Web as AgriConnect Test Site
    participant WA as AgriConnect WhatsApp Bot

    Tester->>Runner: ./run-e2e.sh --url https://agriconnect2.akvotest.org
    Runner->>Env: Load .env.e2e & apply URL override
    Runner->>Web: 1. Login & verify dashboard (screenshot)
    Runner->>Web: 2. Create KB [E2E-PW-ts] (screenshot)
    Runner->>Web: 3. Upload valid PDF & wait Completed (screenshot)
    Runner->>Web: 4. Upload invalid file & assert rejection (screenshot)
    Runner->>Web: 5. Cleanup test KB (afterAll)
    Runner-->>Tester: HTML Report + Screenshots
    Tester->>WA: 6. Manual WhatsApp query & follow-up (screenshot)
    Tester->>Tester: 7. Compile & share Test Plan
```

---

## 1. E2E Suite & Configuration Design

### 1.1 Environment, URL Parameterization & Dockerization
**Files**:
- `[CREATE]` `/e2e/.dockerignore` (excludes `.env.e2e`, `.env.*`, `node_modules/`, `screenshots/`, `playwright-report/`, `test-results/`, `.auth/`)
- `[CREATE]` `/e2e/Dockerfile` (base `mcr.microsoft.com/playwright:v1.50.0-noble` matching pinned `@playwright/test` `1.50.0`)
- `[CREATE]` `/e2e/docker-compose.e2e.yml` (mounts `./screenshots`, `./playwright-report`, `./test-results`; sets `ipc: host` and `extra_hosts: ["host.docker.internal:host-gateway"]`)
- `[CREATE]` `/e2e/env.e2e.example` (placeholder values only, zero real credentials)
- `[CREATE]` `/e2e/playwright.config.ts` (loads `.env.e2e` via `dotenv` with `override: false`, `screenshot: 'on'`, `trace: 'retain-on-failure'`)
- `[CREATE]` `/e2e/run-e2e.sh` (supports `--url <URL>`, `--docker`, and `--dry-run` flags; auto-generates PDF report after test run)
- `[CREATE]` `/e2e/scripts/generate-pdf-report.js` (generates single-file A4 PDF report `/e2e/reports/agriconnect-e2e-report.pdf` with embedded screenshots)
- `[CREATE]` `/e2e/README.md` (usage guide for Docker, Local, `--dry-run`, and PDF/HTML reports)
- `[MODIFY]` `/.gitignore` (ensure `e2e/screenshots/`, `e2e/.auth/`, and `e2e/reports/` are ignored; `.env.*`, `test-results/`, `playwright-report/` are already ignored)
- `[MODIFY]` `/README.md` (add AgriConnect E2E Tests summary and `agriconnect-rag` promotion/deployment steps)

**Precedence Rules** (highest to lowest):
1. CLI argument via wrapper: `./run-e2e.sh --url https://agriconnect2.akvotest.org`
2. Inline environment variable: `AGRICONNECT_BASE_URL=https://... npx playwright test`
3. `.env.e2e` file: `AGRICONNECT_BASE_URL=https://agriconnect2.akvotest.org`
4. Default fallback in `playwright.config.ts`: `https://agriconnect2.akvotest.org`

**`.env.e2e.example` Variables**:
```env
AGRICONNECT_BASE_URL=https://agriconnect2.akvotest.org
AGRICONNECT_TEST_EMAIL=your-test-user@example.com
AGRICONNECT_TEST_PASSWORD=your-test-password
AKVO_RAG_BASE_URL=https://agriconnect-rag.akvotest.org
```

**Playwright Config Highlights**:
- `use.baseURL`: resolved from `process.env.AGRICONNECT_BASE_URL`
- `use.screenshot`: `'on'` (plus explicit `page.screenshot(...)` at key checkpoints into `/e2e/screenshots/`)
- `use.trace`: `'retain-on-failure'`
- `timeout`: `60_000` (accommodates async document ingestion polling)

---

### 1.2 Automated Key Test Cases (Playwright Web Portal)
**Files**:
- `[CREATE]` `/e2e/package.json` (`@playwright/test`, `dotenv`)
- `[CREATE]` `/e2e/tests/agriconnect-e2e.spec.ts`
- `[CREATE]` `/e2e/fixtures/sample-agronomy.pdf` (minimal valid `%PDF-1.4` test document)
- `[CREATE]` `/e2e/fixtures/invalid-corrupt.pdf` (invalid magic bytes for negative test)

| Test ID | Scenario | Assertions | Screenshot Captured |
|---|---|---|---|
| **E2E-WEB-00** | Reachability & Landing | Target URL returns HTTP `< 400` and renders login/landing page | `00-landing.png` |
| **E2E-WEB-01** | Login to AgriConnect Test Site | Redirects to authenticated dashboard; no console/5xx errors | `01-login-success.png` |
| **E2E-WEB-02** | Knowledge Base List & Creation | Creates `[E2E-PW-<ts>]` KB with Active status; KB appears in list | `02-kb-created.png` |
| **E2E-WEB-03** | Valid PDF Upload & Ingestion | Uploads `sample-agronomy.pdf`; polls `Refresh` until status `Completed` / `Indexed` | `03-upload-completed.png` |
| **E2E-WEB-04** | Negative Upload Validation | Uploads `invalid-corrupt.pdf`; UI/API rejects with validation error | `04-upload-rejected.png` |
| **E2E-WEB-05** | Chat Playground RAG Query | Sends agronomy question on `/playground`; assistant bubble renders non-empty AI reply | `05-playground-chat.png` |
| **E2E-WEB-06** | Test Data Cleanup (`+ afterAll`) | Deletes `[E2E-PW-<ts>]` KB (with `[E2E-PW-` prefix guard) so shared test site stays clean | `06-cleanup-done.png` |

---

### 1.3 Manual Key Test Cases (WhatsApp Chatbot) & Shareable Test Plan
**File**: `[CREATE]` `/docs/qa/test-plan-agriconnect-e2e.md`

Documents the shareable Test Plan format combining:
- **Section A**: Environment & Test Run Metadata (Target URL, Date, Tester, Branch/Build)
- **Section B**: Automated Playwright Web E2E Results (linked to screenshots)
- **Section C**: Manual WhatsApp Chatbot E2E Checklist:
  - `E2E-WA-01`: Ask domain question matching uploaded/existing KB content ➔ accurate answer + expected language/tone
  - `E2E-WA-02`: Follow-up / contextual question in same WhatsApp thread ➔ coherent multi-turn response
  - `E2E-WA-03`: Out-of-scope question ➔ graceful fallback without hallucination or crash
- **Section D**: Issues / Findings log

---

## 2. Verification & Testing

### 2.1 Automated Tests (Playwright — Local & Docker)
```bash
# --- Dockerized Execution (Recommended, zero host browser setup) ---
# 1. Copy env template and fill in test credentials (never committed)
cp e2e/env.e2e.example e2e/.env.e2e

# 2. Run in Docker using .env.e2e
cd e2e && ./run-e2e.sh --docker

# 3. Run in Docker with explicit URL parameter override
cd e2e && ./run-e2e.sh --docker --url https://agriconnect2.akvotest.org

# --- Local Execution ---
cd e2e && npm install && npx playwright install chromium
cd e2e && ./run-e2e.sh --url https://agriconnect2.akvotest.org

# --- View HTML report & screenshots (generated on host via volume mount) ---
cd e2e && npx playwright show-report
```

### 2.2 Manual Verification Steps
1. Execute the WhatsApp Chatbot key tests (`E2E-WA-01` to `E2E-WA-03`) on a real WhatsApp client.
2. Fill in Pass/Fail statuses and attach screenshots in `/docs/qa/test-plan-agriconnect-e2e.md`.
3. Share the completed Test Plan with the team.

---

## 3. Epic & Vibe Coding Estimation ⏱️

- **Confidence Level**: High (requires confirming exact DOM selectors on the AgriConnect Test Site during implementation)
- **Dependencies**: Valid test user credentials for the AgriConnect Test Site

| Task ID | Component & Description | Vibe Coding (Dev) | Automated Testing | QA & Review | Total Est. Time | Priority |
| :--- | :--- | :---: | :---: | :---: | :---: | :--- |
| **TASK-E2E-01** | Setup `/e2e` workspace, `Dockerfile`, `.dockerignore`, `docker-compose.e2e.yml`, `env.e2e.example`, `playwright.config.ts`, `run-e2e.sh`, `.gitignore` | 30m | 15m | 15m | **60m (1.0h)** | P0 |
| **TASK-E2E-02** | Create PDF fixtures & implement `agriconnect-e2e.spec.ts` (Auth, KB, Upload, Negative, Cleanup + Screenshots) | 45m | 30m | 15m | **90m (1.5h)** | P0 |
| **TASK-E2E-03** | Create shareable Test Plan template `/docs/qa/test-plan-agriconnect-e2e.md` (Web + WhatsApp) | 15m | - | 10m | **25m** | P1 |
| **Total** | | **1h 30m** | **45m** | **40m** | **2h 55m** | |

---

## 4. Technical Audit (Phase 1 Research)
- **Host Tooling**: Verified `node v20.20.1`, `npm 10.8.2`, `npx 10.8.2` (`pnpm` is not installed globally on host, so `/e2e/` will use `npm`).
- **Dockerized Playwright Pattern**:
  - Use `mcr.microsoft.com/playwright:v1.50.0-noble` and pin `@playwright/test` to exact `1.50.0` in `/e2e/package.json` so browser binaries inside the image match the runner.
  - Set `ipc: host` in `docker-compose.e2e.yml` to prevent Chromium `/dev/shm` out-of-memory crashes, and `extra_hosts: ["host.docker.internal:host-gateway"]` so local targets are also reachable from inside the container.
  - Mount `./screenshots`, `./playwright-report`, and `./test-results` as host volumes so artifacts survive `--rm` container exit.
- **Secret Leak Prevention**:
  - `/.gitignore` already ignores `.env.*`, `test-results/`, and `playwright-report/`.
  - `/e2e/.dockerignore` explicitly excludes `.env.e2e` and `.env.*` so credentials are **never baked into the Docker image**—they are injected at runtime via `--env-file .env.e2e` / `-e`.
  - Template file will be named `/e2e/env.e2e.example` (no leading dot) so `.env.*` continues to block `.env.e2e` unconditionally.
  - `/.gitignore` will additionally ignore `e2e/screenshots/` and `e2e/.auth/` so captured UI screenshots and auth session states are never committed.
- **URL Override Precedence**: `dotenv.config({ path: '.env.e2e', override: false })` ensures `--url` / `AGRICONNECT_BASE_URL` passed via CLI or Docker `-e` always takes precedence over `.env.e2e`.
