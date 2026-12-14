# AgriConnect E2E Test Plan & Execution Summary

> Share this document with the team after completing both the **Dockerized Playwright Web E2E** run and the **Manual WhatsApp Chatbot E2E** checks.

---

## 1. Test Run Metadata
- **Target Environment**: `https://agriconnect2.akvotest.org` *(or override URL used)*
- **RAG Backend**: `https://agriconnect-rag.akvotest.org`
- **Date**: `<YYYY-MM-DD>`
- **Tester**: `<Your Name>`
- **Branch / Build**: `feature/190-agriconnect-e2e-playwright`

---

## 2. How to Run (Playwright Web E2E)

```bash
# 1. Setup local env file (never committed to git)
cp e2e/env.e2e.example e2e/.env.e2e
# Edit e2e/.env.e2e with valid test credentials

# 2. Run in Docker against .env.e2e target
cd e2e && ./run-e2e.sh --docker

# 2b. Dry-run (validate config & list tests without hitting target site)
cd e2e && ./run-e2e.sh --docker --dry-run --url https://agriconnect2.akvotest.org

# 3. Or override target URL via CLI parameter
cd e2e && ./run-e2e.sh --docker --url https://agriconnect2.akvotest.org

# 4. Inspect PDF report, screenshots & HTML report on host
open e2e/reports/agriconnect-e2e-report.pdf
open e2e/screenshots/
cd e2e && npx playwright show-report
```

---

## 3. Key Test Cases — Web Portal (Automated via Playwright)

| Test ID | Area | Scenario | Expected Result | Status | Evidence |
|---|---|---|---|---|---|
| **E2E-WEB-00** | Reachability | Open target `baseURL` | HTTP `< 400`, login/landing page renders | `Pending` | `e2e/screenshots/00-landing.png` |
| **E2E-WEB-01** | Authentication | Sign in with test credentials from `.env.e2e` | Redirects to authenticated dashboard | `Pending` | `e2e/screenshots/01-login-success.png` |
| **E2E-WEB-02** | Knowledge Base | Create active KB `[E2E-PW-<ts>]` | KB created & visible in KB list | `Pending` | `e2e/screenshots/02-kb-created.png` |
| **E2E-WEB-03** | Document Ingestion | Upload valid `sample-agronomy.pdf` | Status transitions `Processing` ➔ `Completed` | `Pending` | `e2e/screenshots/03-upload-completed.png` |
| **E2E-WEB-04** | Negative Upload | Upload corrupt `invalid-corrupt.pdf` | Rejected with validation error message | `Pending` | `e2e/screenshots/04-upload-rejected.png` |
| **E2E-WEB-05** | Chat Playground | Ask domain question linked to `[E2E-PW-<ts>]` KB | AI responds with relevant agronomy answer from `sample-agronomy.pdf` | `Pending` | `e2e/screenshots/05-playground-chat.png` |
| **E2E-WEB-06** | Cleanup | Delete `[E2E-PW-<ts>]` KB | KB removed from test environment | `Pending` | `e2e/screenshots/06-cleanup-done.png` |

---

## 4. Key Test Cases — Chatbot via WhatsApp (Manual)

| Test ID | Area | Scenario | Expected Result | Status | Evidence |
|---|---|---|---|---|---|
| **E2E-WA-01** | Domain RAG Query | Send agronomy question matching KB content: *"How do I control false codling moth in my avocado orchard?"* | Bot replies accurately using KB knowledge within expected latency | `Pending` | `<Attach WhatsApp screenshot>` |
| **E2E-WA-02** | Multi-turn Follow-up | Send follow-up question in the same WhatsApp thread: *"How often should I monitor or replace the traps for that pest?"* | Bot maintains conversation context and answers coherently | `Pending` | `<Attach WhatsApp screenshot>` |
| **E2E-WA-03** | Out-of-Scope / Fallback | Ask question unrelated to KB content: *"What is the weather forecast and Bitcoin price in Tokyo today?"* | Bot responds gracefully without hallucination or crash | `Pending` | `<Attach WhatsApp screenshot>` |

---

## 5. Issues / Observations
- [ ] `<None / List any bugs, latency issues, or selector adjustments needed>`
