# Split AgriConnect Deployment Workflow - Implementation Plan

## 1. Requirements Discovery (5W1H)

- **Who**: DevOps / Release Engineers & Akvo RAG maintainers.
- **What**: Decouple `agriconnect-rag` Kubernetes rollouts from automatic pushes to `main` / `initial-deployment` by moving `rollout-agriconnect-rag` into a manually triggered workflow (`workflow_dispatch`).
- **Where**: `/.github/workflows/deploy.yml` (modify) and `/.github/workflows/deploy-agriconnect.yml` (create).
- **When**: Immediately, prior to rolling out the upcoming major update to `akvo-rag`.
- **Why**: To allow deploying and stabilizing major updates on `akvo-rag-namespace` first, and only promoting to `agriconnect-rag-namespace` once `akvo-rag` is verified stable.
- **How**: Remove `rollout-agriconnect-rag` from `deploy.yml` so `push` events only roll out `akvo-rag-namespace`. Create `deploy-agriconnect.yml` with `workflow_dispatch` (manual trigger) that builds/pushes the 6 service images and rolls them out to `agriconnect-rag-namespace`.

---

## 2. Overview

Currently, `/.github/workflows/deploy.yml` triggers on every push to `main` and `initial-deployment`, builds and pushes 6 Docker images (`nginx`, `frontend`, `backend`, `celery-worker`, `celery-beat`, `script`), and deploys them in parallel to both `akvo-rag-namespace` and `agriconnect-rag-namespace`.

This change isolates the two deployments so:
1. Automatic pushes to `main` / `initial-deployment` only deploy to `akvo-rag-namespace`.
2. `agriconnect-rag-namespace` is deployed only when an engineer explicitly triggers `deploy-agriconnect.yml` via GitHub Actions (`workflow_dispatch`) after `akvo-rag` is confirmed stable.

---

## 3. Architecture Overview

1. **Automated `akvo-rag` Rollout**: Push to `main` or `initial-deployment` → `deploy.yml` runs `build-push` → `rollout-main-akvo-rag` updates `akvo-rag-namespace`.
2. **Manual `agriconnect-rag` Promotion**: Engineer verifies `akvo-rag` stability → triggers `deploy-agriconnect.yml` via GitHub Actions UI (`workflow_dispatch`, selecting `main` or a stable tag/branch) → `build-push` builds/pushes images for that ref → `rollout-agriconnect-rag` updates `agriconnect-rag-namespace`.

```mermaid
sequenceDiagram
    actor Dev as Developer / Release Eng
    participant GH as GitHub Actions
    participant Reg as Container Registry
    participant AkvoNS as k8s: akvo-rag-namespace
    participant AgriNS as k8s: agriconnect-rag-namespace

    Dev->>GH: git push origin main
    GH->>GH: Run deploy.yml (group: test)
    GH->>Reg: build-push (6 images)
    GH->>AkvoNS: rollout-main-akvo-rag
    Note over AgriNS: Untouched during main push

    Dev->>Dev: Verify akvo-rag stability
    Dev->>GH: Trigger deploy-agriconnect.yml (workflow_dispatch)
    GH->>GH: Run deploy-agriconnect.yml (group: test-agriconnect)
    GH->>Reg: build-push (6 images)
    GH->>AgriNS: rollout-agriconnect-rag
```

---

## 4. CI/CD Workflow Implementation

### 4.1 Update Main Deployment Workflow
**File**: `/.github/workflows/deploy.yml`

- Keep `on.push.branches` (`main`, `initial-deployment`) and `concurrency` (`group: test`, `cancel-in-progress: false`).
- Keep `build-push` job (lines 14–126) and `rollout-main-akvo-rag` job (lines 128–205).
- Remove `rollout-agriconnect-rag` job (lines 207–284).

### 4.2 Create AgriConnect Manual Deployment Workflow
**File**: `/.github/workflows/deploy-agriconnect.yml`

- **Name**: `Deploy AgriConnect to Test Cluster`
- **Trigger**:
  ```yaml
  on:
    workflow_dispatch:
  ```
- **Concurrency**:
  ```yaml
  concurrency:
    group: test-agriconnect
    cancel-in-progress: false
  ```
- **Jobs**:
  1. `build-push`: Identical 6-service Docker build & push steps (`nginx`, `frontend`, `backend`, `celery-worker`, `celery-beat`, `script`) with `app-name: "akvo-rag"`, `cluster-name: "test"`, and `environment: Test`.
  2. `rollout-agriconnect-rag` (`needs: build-push`, `environment: Test`): Runs `akvo/composite-actions/.github/actions/k8s-rollout@0.0.9` for all 6 deployments targeting `namespace-name: "agriconnect-rag-namespace"`.
- **Security & Blast-Radius Notes**:
  - Keeping `workflow_dispatch` only prevents accidental `agriconnect-rag` rollouts from pushes or PR merges.
  - Optional future hardening: bind `deploy-agriconnect.yml` to a dedicated GitHub `environment` (e.g., `Test-Agriconnect`) with required reviewers.

---

## 5. Verification & Testing

### 5.1 Automated Checks
- Validate YAML syntax and GitHub Actions schema for both workflow files (e.g., `python3 -c "import yaml; ..."` or `actionlint` if available).
- Verify `deploy.yml` has no remaining references to `agriconnect-rag-namespace` or `rollout-agriconnect-rag`.

### 5.2 Manual Verification Steps
1. Push/merge to `main` and confirm in GitHub Actions that `Deploy to Test Cluster` runs only `build-push` and `rollout-main-akvo-rag`.
2. Confirm `Deploy AgriConnect to Test Cluster` appears in the GitHub Actions workflow list with a **Run workflow** button and does **not** auto-trigger on push.
3. Once `akvo-rag` is verified stable, trigger `Deploy AgriConnect to Test Cluster` via GitHub Actions (**Run workflow** on `main`) or from the terminal with `./deploy-agriconnect.sh` (which runs `gh workflow run deploy-agriconnect.yml --ref main`), and confirm `rollout-agriconnect-rag` completes cleanly on `agriconnect-rag-namespace`.

---

## 6. Vibe Coding Estimation ⏱️

- Confidence Level: **High**
- Dependencies: None

| Task ID | Component & Description | Vibe Coding (Dev) | Automated Testing | QA & Review | Total Est. Time | Priority |
| :--- | :--- | :---: | :---: | :---: | :---: | :--- |
| **T-001** | Remove `rollout-agriconnect-rag` from `/.github/workflows/deploy.yml` | 5m | 5m | 5m | **15m (0.25h)** | Must Have |
| **T-002** | Create `/.github/workflows/deploy-agriconnect.yml` with `workflow_dispatch` | 10m | 5m | 10m | **25m (0.42h)** | Must Have |
| **T-003** | Validate workflow YAML syntax and review diff | 5m | 5m | 5m | **15m (0.25h)** | Must Have |
| **Total** | | **20m** | **15m** | **20m** | **55m (0.92h)** | |
