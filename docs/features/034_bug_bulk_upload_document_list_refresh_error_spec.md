# Bugfix: Bulk Upload Partial-Failure Isolation & Document List Refresh Stability (>10 Files)

## 1. Requirements Discovery (5W1H)

- **Who**: Knowledge Base administrators and editors uploading batches of >10 documents in Akvo RAG Studio.
- **What**:
  1. Prevent `"An error occurred"` failures when refreshing or auto-polling the Knowledge Base document list during/after >10-file uploads.
  2. Isolate per-file validation failures (corrupt files, mismatched magic-byte headers, unsupported formats, empty or oversized files) during multi-file uploads so valid files still upload and failed files report per-file errors.
  3. Chunk multi-file uploads in the frontend (3–5 files per `POST`) to avoid Nginx/Ingress `413` body-size limits and timeouts on >10-file batches.
- **Where**:
  - `/backend/app/services/document_upload_service.py`
  - `/backend/mcp_clients/kb_mcp_endpoint_service.py`
  - `/backend/app/api/api_v1/knowledge_base.py`
  - `/vector-kb-mcp/ingestion/worker.py` & `/vector-kb-mcp/core/config.py`
  - `/frontend/src/components/knowledge-base/document-upload-steps.tsx`
  - `/frontend/src/components/knowledge-base/document-list.tsx`
- **When**: During multi-file document uploads (>1 file, especially >10 files) and subsequent `DocumentList` refresh/polling (`GET /api/knowledge-base/{kb_id}`).
- **Why**:
  1. `process_and_enqueue_upload()` validates all files upfront and aborts the entire batch if a single file raises `HTTPException` (e.g., corrupt header).
  2. Sending >10 files in a single `FormData` request risks hitting Nginx/Ingress body-size or timeout limits.
  3. `KnowledgeBaseMCPEndpointService()` leaks a new `MCPQueueDispatcher` Redis pool (`max_connections=20`) on every request, `IngestionWorker` spawns unbounded concurrent tasks without a semaphore, and `get_knowledge_base()` does not handle `MCPTimeoutError` / `MCPToolExecutionError` / `None`, returning raw HTTP 500s that the UI renders as `"An error occurred"`.
- **How**: Catch per-file `HTTPException` in multi-file `process_and_enqueue_upload()` to return partial-success results, chunk frontend uploads into batches of 3–5 files, reuse a singleton `MCPQueueDispatcher`, add explicit `504`/`502`/`404` handling in FastAPI, bound `IngestionWorker` concurrency with `asyncio.Semaphore`, and guard `DocumentList` polling with `isFetchingRef`.

---

## 2. Overview

When uploading multiple documents (especially >10 files), two failure modes occur:
1. **All-or-nothing batch rejection**: If one file in a multi-file upload is corrupt or fails magic-byte header validation, `validate_and_prepare_file()` raises `HTTPException(400)`, aborting the entire batch before any valid file is uploaded.
2. **Refresh `"An error occurred"` under load**: While >10 files are queued/ingesting, `DocumentList` polls `GET /api/knowledge-base/{kb_id}` every 3.5s. Per-request Redis connection pool leaks, unbounded `IngestionWorker` concurrency, overlapping polls, and unhandled RPC errors cause `500 Internal Server Error` responses mapped to `"An error occurred"` in `frontend/src/lib/api.ts`.

---

## 3. Architecture Overview

```mermaid
sequenceDiagram
    participant UI as Upload & DocumentList (Frontend)
    participant API as FastAPI (/api/knowledge-base)
    participant MinIO as MinIO S3
    participant Disp as Singleton MCPQueueDispatcher
    participant Query as mcp-vector-kb-query
    participant Ingest as mcp-vector-kb-ingestion

    loop Chunks of 3-5 files
        UI->>API: POST /documents/upload (chunk)
        loop Each file in chunk
            API->>API: validate_and_prepare_file()
            alt Valid file
                API->>MinIO: Stream object
                API->>Ingest: LPUSH document_ingestion
                Note over API: Append {status: "uploaded", ...}
            else Corrupt / Invalid header / Oversized
                Note over API: Append {file_name, status: "error", error: detail}
            end
        end
        API-->>UI: 202 Accepted (per-file statuses)
    end

    Note over Ingest: Bounded by asyncio.Semaphore(MAX_CONCURRENT_INGESTIONS)
    UI->>UI: Check isFetchingRef before polling (3.5s)
    UI->>API: GET /api/knowledge-base/{kb_id}
    API->>Disp: Reuse shared Redis pool
    Disp->>Query: RPC get_knowledge_base
    alt Success
        Query-->>Disp: KB + documents
        API-->>UI: 200 OK
    else Timeout / Remote Error / Not Found
        API-->>UI: 504 / 502 / 404 JSON {detail}
    end
```

---

## 4. Backend & Microservice Implementation

### 4.1 Partial-Success Multi-File Validation
**File**: `/backend/app/services/document_upload_service.py`
- In `process_and_enqueue_upload()`:
  - When `single_mode=True`, preserve existing `HTTPException` behavior for backward compatibility.
  - When `single_mode=False` (multi-file upload), wrap `validate_and_prepare_file(f)` (and per-file MinIO/enqueue errors) in `try/except HTTPException` so invalid/corrupt files produce `{ "file_name": raw_name, "status": "error", "error": exc.detail }` while valid files proceed to MinIO and Redis `document_ingestion`.

### 4.2 Singleton `MCPQueueDispatcher`
**File**: `/backend/mcp_clients/kb_mcp_endpoint_service.py`
- Share a module-level / app-lifespan `MCPQueueDispatcher` instance when `dispatcher` is not explicitly injected, preventing per-request Redis pool leaks.

### 4.3 Explicit RPC Error Handling
**File**: `/backend/app/api/api_v1/knowledge_base.py`
- Catch `MCPTimeoutError` → `504 Gateway Timeout` with JSON `detail`.
- Catch `MCPToolExecutionError` → `502 Bad Gateway` with JSON `detail`.
- Guard `result is None` in `get_knowledge_base()` → `404 Not Found` before setting `result["is_superuser"] = True`.

### 4.4 Bounded Ingestion Concurrency
**Files**: `/vector-kb-mcp/core/config.py`, `/vector-kb-mcp/ingestion/worker.py`
- Add `MAX_CONCURRENT_INGESTIONS: int = Field(default=3)` to `Settings`.
- Wrap `self._process_message(raw_payload)` in `asyncio.Semaphore(self.settings.MAX_CONCURRENT_INGESTIONS)` inside `IngestionWorker`.

---

## 5. Frontend Implementation

### 5.1 Chunked Upload & Per-File Error Reporting
**File**: `/frontend/src/components/knowledge-base/document-upload-steps.tsx`
- Split `pendingFiles` into chunks of **3–5 files** per `POST /api/knowledge-base/${knowledgeBaseId}/documents/upload` request.
- Map `status === "error"` items in the response to `status: "error"` with `error: uploadResult.error` on each matching file card, while advancing `uploaded` files normally.
- Exclude `status === "error"` files from Step 2 (Preview) and Step 3 (Process) payloads, keeping them visibly badged in the list so the user can remove or replace them.
- Show a summary toast indicating both counts when mixed results occur (e.g., `"10 uploaded, 2 failed validation"`).

### 5.2 In-Flight Polling Guard
**File**: `/frontend/src/components/knowledge-base/document-list.tsx`
- Add an `isFetchingRef` guard in `fetchDocuments()` so auto-polling (`setInterval(..., 3500)`) skips ticks while a previous refresh request is still in flight.

---

## 6. Acceptance Criteria

### 6.1 User Acceptance Criteria (UAC)
- [ ] Uploading >10 valid documents (e.g., 12–15 files) succeeds without triggering `"An error occurred"` during upload or while refreshing/auto-polling the Document List.
- [ ] Uploading a mixed batch containing both valid files and corrupt/header-mismatched files (e.g., a `.txt` renamed to `.pdf`) uploads all valid files cleanly, marks only the invalid files with a red error badge and reason, and displays a clear summary toast (`"X uploaded, Y failed"`).
- [ ] Clicking **Refresh** manually while >10 documents are actively processing updates the list cleanly with no error banner.

### 6.2 Technical Acceptance Criteria (TAC)
- [ ] `KnowledgeBaseMCPEndpointService` reuses a shared/singleton `MCPQueueDispatcher` (zero per-request Redis connection pool leaks across repeated `GET /api/knowledge-base/{kb_id}` polls).
- [ ] `GET /api/knowledge-base/{kb_id}` and `GET /api/knowledge-base` explicitly catch `MCPTimeoutError` (`504`), `MCPToolExecutionError` (`502`), and `None` (`404`) and return structured JSON `{ "detail": "..." }`.
- [ ] `IngestionWorker` bounds concurrent document tasks via `asyncio.Semaphore(settings.MAX_CONCURRENT_INGESTIONS)` (default `3`).
- [ ] `process_and_enqueue_upload(..., single_mode=False)` catches per-file `HTTPException` in `validate_and_prepare_file()` and returns per-file `{ "file_name", "status": "error", "error" }` items while `single_mode=True` preserves `HTTPException`.
- [ ] `DocumentUploadSteps` chunks pending files into batches of `3–5` files per `POST` and `DocumentList` prevents overlapping polls via `isFetchingRef`.
- [ ] All unit tests in `backend/tests/unit` and `vector-kb-mcp/tests` pass, and `frontend` passes `pnpm lint` & `pnpm build`.

---

## 7. Verification & Testing

### 6.1 Automated Tests
- **Backend**: `cd backend && ./test-unit.sh`
  - Unit test: mixed batch with valid PDF + corrupt-header PDF returns `uploaded` for valid and `error` for corrupt without failing the batch (`single_mode=False`), while `single_mode=True` still raises `HTTPException`.
  - Unit tests for `get_knowledge_base` `504`/`502`/`404` handling and singleton `MCPQueueDispatcher`.
- **Vector KB MCP**: `cd vector-kb-mcp && ./test-unit.sh`
  - Unit test verifying `IngestionWorker` respects `MAX_CONCURRENT_INGESTIONS` semaphore.
- **Frontend**: `cd frontend && pnpm lint && pnpm build`.

### 6.2 Manual Verification Steps
1. Upload 12+ files including 1 corrupt/mismatched-header PDF (e.g., renamed `.txt` to `.pdf`).
2. Confirm valid files upload across chunked requests, the corrupt file displays its per-file error badge without blocking the rest, and the summary toast reflects uploaded vs failed counts.
3. Observe `DocumentList` auto-polling and click **Refresh** repeatedly while ingestion is active; confirm zero `"An error occurred"` errors.

---

## 7. Epic & Vibe Coding Estimation ⏱️

- Confidence Level: **High**
- Dependencies: None

| Task ID | Component & Description | Vibe Coding (Dev) | Automated Testing | QA & Review | Total Est. Time | Priority |
| :--- | :--- | :---: | :---: | :---: | :---: | :--- |
| **T-001** | Reuse singleton `MCPQueueDispatcher` in `kb_mcp_endpoint_service.py` | 20m | 20m | 10m | **50m (0.83h)** | Must Have |
| **T-002** | Add `504`/`502`/`404` error handling in `knowledge_base.py` | 25m | 25m | 15m | **65m (1.08h)** | Must Have |
| **T-003** | Add `MAX_CONCURRENT_INGESTIONS` semaphore to `IngestionWorker` | 25m | 25m | 15m | **65m (1.08h)** | Must Have |
| **T-004** | Add `isFetchingRef` in-flight guard in `document-list.tsx` | 15m | 15m | 10m | **40m (0.67h)** | Must Have |
| **T-005** | Isolate per-file validation errors in `process_and_enqueue_upload()` | 30m | 30m | 15m | **75m (1.25h)** | Must Have |
| **T-006** | Chunk uploads (3–5 files/POST) & render per-file errors in `document-upload-steps.tsx` | 35m | 20m | 15m | **70m (1.17h)** | Must Have |
| **Total** | | **150m** | **135m** | **80m** | **365m (6.08h)** | |
