# AgriConnect Playwright E2E Tests

Dockerized and local Playwright E2E suite for verifying **AgriConnect** against the Test Site (`https://agriconnect2.akvotest.org`) or a local instance, with automatic screenshot capture and single-file **PDF report** generation (`reports/agriconnect-e2e-report.pdf`).

For the full QA checklist (including manual **WhatsApp Chatbot** testing), see [`../docs/qa/test-plan-agriconnect-e2e.md`](../docs/qa/test-plan-agriconnect-e2e.md).

---

## 1. Setup Credentials (`.env.e2e`)

Copy the example file and fill in your test account credentials:

```bash
cp env.e2e.example .env.e2e
```

> [!CAUTION]
> **Never commit `.env.e2e` or generated artifacts**. Both `/.gitignore` and `/.dockerignore` block `.env.e2e`, `screenshots/`, `reports/`, `playwright-report/`, and `.auth/` so credentials and test-site screenshots are never committed to Git or baked into Docker images.

---

## 2. Running the Tests

### Option A: Dockerized (Recommended — no local browser install needed)

```bash
# Run using AGRICONNECT_BASE_URL from .env.e2e
./run-e2e.sh --docker

# Override target URL via CLI parameter
./run-e2e.sh --docker --url https://agriconnect2.akvotest.org

# Dry-run (validates docker-compose config & prints command without hitting the site)
./run-e2e.sh --docker --dry-run --url https://agriconnect2.akvotest.org
```

### Option B: Local Node.js

```bash
# First-time setup
npm install
npx playwright install chromium

# Run using .env.e2e
./run-e2e.sh

# Override target URL via CLI parameter
./run-e2e.sh --url https://agriconnect2.akvotest.org

# Run headed (watch browser UI)
./run-e2e.sh --url https://agriconnect2.akvotest.org -- --headed

# Dry-run (validates config & lists tests without launching browser)
./run-e2e.sh --dry-run --url https://agriconnect2.akvotest.org
```

---

## 3. Dry-Run Mode (`--dry-run`)

Use `--dry-run` before running against a shared test site to verify your configuration without launching a browser or sending network requests:

```bash
# Local dry-run
./run-e2e.sh --dry-run --url https://agriconnect2.akvotest.org

# Docker dry-run (also validates docker-compose.e2e.yml)
./run-e2e.sh --docker --dry-run --url https://agriconnect2.akvotest.org
```

What `--dry-run` checks:
- Whether `.env.e2e` is detected (without printing secrets).
- Resolved `AGRICONNECT_BASE_URL` target.
- `docker-compose.e2e.yml` validity (when `--docker` is used).
- Lists Playwright tests via `npx playwright test --list` (if `node_modules` is installed locally).

---

## 4. URL & Environment Precedence

1. `--url <URL>` CLI flag (highest priority)
2. `AGRICONNECT_BASE_URL` environment variable
3. `.env.e2e` file
4. Default fallback: `https://agriconnect2.akvotest.org`

---

## 5. Viewing Screenshots, PDF & HTML Report

All outputs are written to the host (even when running in Docker via volume mounts):

- **PDF Report (1-file summary + embedded screenshots)**: `e2e/reports/agriconnect-e2e-report.pdf`
  - Auto-generated after every `./run-e2e.sh` run (Docker or local).
  - Open on macOS: `open reports/agriconnect-e2e-report.pdf`
  - Regenerate manually: `npm run report:pdf` (local) or `docker compose -f docker-compose.e2e.yml run --rm agriconnect-e2e npm run report:pdf` (Docker)
- **Screenshots**: `e2e/screenshots/` (`00-landing.png` through `06-cleanup-done.png`)
- **HTML Report**:
  ```bash
  npx playwright show-report
  ```

---

## 6. Key Test Cases Covered

| ID | Scenario |
|---|---|
| `E2E-WEB-00` | Target URL reachability & landing/login page render |
| `E2E-WEB-01` | Login to AgriConnect portal |
| `E2E-WEB-02` | Navigate to Knowledge Base & create `[E2E-PW-<timestamp>]` KB |
| `E2E-WEB-03` | Upload valid PDF (`sample-agronomy.pdf`) & wait for `Completed` / `Indexed` |
| `E2E-WEB-04` | Upload corrupt PDF (`invalid-corrupt.pdf`) & assert rejection error |
| `E2E-WEB-05` | Chat Playground RAG query using uploaded `sample-agronomy.pdf` |
| `E2E-WEB-06` | Cleanup `[E2E-PW-<timestamp>]` KB from test environment |
