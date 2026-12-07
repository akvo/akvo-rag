# Enhancement: Raise Document Upload File Size Limit from 25MB to 50MB

> **Source Bug Note**: `agent_docs/bugs/upload_file_size_limit_25mb.md`

## 1. Requirements Discovery (5W1H)

- **Who**: Knowledge Base administrators migrating or uploading large legacy PDFs (e.g., `Avocado_Growing_in_Kenya_by_Jurgen_Griesbach.pdf`, 36.5 MB).
- **What**: Increase the maximum per-file upload size limit from `25MB` to `50MB` consistently across Frontend validation, Backend upload service, Nginx, and Kubernetes Ingress.
- **Where**:
  - `/backend/app/services/document_upload_service.py` (`MAX_FILE_SIZE`)
  - `/frontend/src/components/knowledge-base/document-upload-steps.tsx` (client-side size check & UI copy)
  - `/nginx/` configuration & `akvo-config` K8s Ingress (`proxy-body-size`)
- **When**: During legacy KB document re-upload and future large-PDF ingestion.
- **Why**: Large agricultural/technical manuals (~35 MB) are currently rejected with `File '...' exceeds limit of 25MB (size: 36543226 bytes)`.
- **How**: Update `MAX_FILE_SIZE` to `50 * 1024 * 1024` in backend, align frontend validation & helper text, and verify Nginx/Ingress `client_max_body_size` / `proxy-body-size` allows >=50MB (or higher for multi-file batches).

---

## 2. Overview

Legacy Knowledge Base re-uploads include PDFs around 35 MB (`Avocado_Growing_in_Kenya_by_Jurgen_Griesbach.pdf` at `36,543,226` bytes). Increasing the ceiling to `50MB` across all layers (Frontend, Nginx/Ingress, Backend) unblocks these documents while keeping an explicit safety cap against oversized uploads.

---

## 3. Architecture & Layer Alignment

1. **Frontend (`document-upload-steps.tsx`)**: Validates individual file size <= `50MB` and displays `"Max 50MB per file"`.
2. **Nginx / K8s Ingress**: Ensure `client_max_body_size` / `nginx.ingress.kubernetes.io/proxy-body-size` is at least `100m` (to accommodate batch uploads of multiple files in one `FormData` request).
3. **Backend (`document_upload_service.py`)**: Raise `MAX_FILE_SIZE = 50 * 1024 * 1024` (`52,428,800` bytes).

---

## 4. Implementation Touchpoints

### 4.1 Backend Upload Service
**File**: `/backend/app/services/document_upload_service.py`
- Update `MAX_FILE_SIZE = 50 * 1024 * 1024` (from `25 * 1024 * 1024`).

### 4.2 Frontend Upload Component
**File**: `/frontend/src/components/knowledge-base/document-upload-steps.tsx`
- Update any client-side `25MB` validation constant and UI label text to `50MB`.

### 4.3 Nginx & K8s Ingress (`akvo-config`)
**Files**: `/nginx/nginx.conf` (or site config) and `akvo-config` Ingress annotation
- Verify `client_max_body_size` and `proxy-body-size` are `>= 100m` so 50MB single files and multi-file batches are not rejected with `413 Request Entity Too Large`.

---

## 5. Acceptance Criteria

### 5.1 User Acceptance Criteria (UAC)
- [ ] Users can upload PDF/DOCX/TXT/MD files up to **50MB** per file (e.g., `Avocado_Growing_in_Kenya_by_Jurgen_Griesbach.pdf`, ~34.85 MB) without encountering a `25MB` or `413` error.
- [ ] Files larger than `50MB` are rejected with a clear message (`"exceeds limit of 50MB"`), and the Upload UI helper text accurately states the `50MB` per-file limit.

### 5.2 Technical Acceptance Criteria (TAC)
- [ ] `MAX_FILE_SIZE` in `backend/app/services/document_upload_service.py` is set to `50 * 1024 * 1024` (`52,428,800` bytes), and error detail references `50MB`.
- [ ] Frontend client-side validation and UI copy in `document-upload-steps.tsx` match the `50MB` per-file limit.
- [ ] `nginx/nginx.conf` (`client_max_body_size 100M`) and `akvo-config` K8s Ingress (`nginx.ingress.kubernetes.io/proxy-body-size: "100m"`) allow `>= 100MB` request bodies to support chunked multi-file batches.
- [ ] Backend unit tests verify boundary conditions (50MB accepted, >50MB returns `413`), and `frontend` passes `pnpm lint` & `pnpm build`.

---

## 6. Verification & Testing

### 5.1 Automated Tests
- **Backend**: `cd backend && ./test-unit.sh` (update/add upload size limit unit test for 50MB boundary: 49MB passes, 51MB returns `400`/`413`).
- **Frontend**: `cd frontend && pnpm lint && pnpm build`.

### 5.2 Manual Verification Steps
1. Upload `Avocado_Growing_in_Kenya_by_Jurgen_Griesbach.pdf` (~34.85 MB) via the Web UI.
2. Confirm upload succeeds (`202 Accepted`) and `mcp-vector-kb-ingestion` indexes the file without `413` or `25MB` errors.

---

## 6. Epic & Vibe Coding Estimation ⏱️

- Confidence Level: **High**
- Dependencies: `akvo-config` Ingress `proxy-body-size` check

| Task ID | Component & Description | Vibe Coding (Dev) | Automated Testing | QA & Review | Total Est. Time | Priority |
| :--- | :--- | :---: | :---: | :---: | :---: | :--- |
| **T-001** | Update `MAX_FILE_SIZE` to `50MB` in `document_upload_service.py` | 10m | 15m | 10m | **35m (0.58h)** | Should Have |
| **T-002** | Update frontend size check & UI copy in `document-upload-steps.tsx` | 10m | 10m | 10m | **30m (0.50h)** | Should Have |
| **T-003** | Verify/update Nginx `client_max_body_size` & K8s Ingress `proxy-body-size` | 15m | 10m | 10m | **35m (0.58h)** | Should Have |
| **Total** | | **35m** | **35m** | **30m** | **100m (1.67h)** | |
