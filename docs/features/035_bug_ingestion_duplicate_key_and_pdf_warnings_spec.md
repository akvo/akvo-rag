# Bugfix: `UniqueViolationError` on `uq_vkb_doc_kb_file_name` & PDF Ingestion Warnings

> **Source Bug Note**: `agent_docs/bugs/ingestion_duplicate_key_and_pdf_warnings.md`

## 1. Requirements Discovery (5W1H)

- **Who**: Knowledge Base editors uploading or re-uploading documents (including batch uploads and legacy KB re-ingestion).
- **What**: Eliminate `UniqueViolationError` crashes on `vkb_documents` (`uq_vkb_doc_kb_file_name`) during concurrent/duplicate document ingestion, and install `fonttools` to resolve CFF Type1 PDF font parsing warnings.
- **Where**:
  - `/vector-kb-mcp/ingestion/processor.py` (`_resolve_document`)
  - `/vector-kb-mcp/requirements.txt`
- **When**: During document ingestion in `mcp-vector-kb-ingestion`, especially when a filename already exists in the same KB or two uploads of the same file race concurrently.
- **Why**: `_resolve_document` attempted an `INSERT INTO vkb_documents` instead of reusing/updating an existing `(knowledge_base_id, file_name)` row, raising `asyncpg.exceptions.UniqueViolationError` and failing ingestion. Additionally, missing `fonttools` produces noisy warnings on CFF Type1 PDFs.
- **How**: Make `_resolve_document` idempotent/race-safe using PostgreSQL `INSERT ... ON CONFLICT (knowledge_base_id, file_name) DO UPDATE` (or `IntegrityError` fallback re-select) and add `fonttools` to `vector-kb-mcp/requirements.txt`.

---

## 2. Overview

During K8s ingestion testing (KB `740`, `doc_20_Regional-Investment-Plan_final-version_compressed.pdf`), `_step_init_db` → `_resolve_document` failed with:
```text
sqlalchemy.exc.IntegrityError: (asyncpg.exceptions.UniqueViolationError)
duplicate key value violates unique constraint "uq_vkb_doc_kb_file_name"
DETAIL: Key (knowledge_base_id, file_name)=(740, doc_20_Regional-Investment-Plan_final-version_compressed.pdf) already exists.
```
Additionally, `pypdf` logged `fontTools is required to fully parse the encoding of a CFF Type1 font` on KB `617` and KB `634`.

---

## 3. Architecture Overview

1. **Ingestion Worker** pops a task and enters `_step_init_db` → `_resolve_document`.
2. **Idempotent Upsert**: `_resolve_document` checks for an existing `(knowledge_base_id, file_name)` record; if a concurrent task inserts it between `SELECT` and `FLUSH`, catch `IntegrityError` in a nested savepoint (`begin_nested()`) or use `pg_insert(...).on_conflict_do_update(...)` to cleanly reuse and update the existing `Document` row (`file_path`, `file_size`, `content_type`, `status`).
3. **PDF Font Parsing**: `fonttools` is available in the `vector-kb-mcp` container image for CFF Type1 font decoding.

---

## 4. Microservice Implementation

### 4.1 Race-Safe `_resolve_document`
**File**: `/vector-kb-mcp/ingestion/processor.py`
- Update `_resolve_document` to handle concurrent `uq_vkb_doc_kb_file_name` conflicts atomically (via `session.begin_nested()` + `IntegrityError` re-fetch or PostgreSQL `on_conflict_do_update`), updating `file_path`, `file_size`, and `status` on the existing row.

### 4.2 Add `fonttools` Dependency
**File**: `/vector-kb-mcp/requirements.txt`
- Add `fonttools>=4.50.0` so `pypdf` can parse CFF Type1 embedded fonts without warnings.

---

## 5. Acceptance Criteria

### 5.1 User Acceptance Criteria (UAC)
- [ ] Re-uploading a document with the same filename into the same Knowledge Base (or uploading duplicates concurrently) succeeds without failing ingestion; the existing document record is overwritten and re-indexed.
- [ ] Document status transitions cleanly to `completed` with updated content and chunk counts.

### 5.2 Technical Acceptance Criteria (TAC)
- [ ] `_resolve_document()` in `vector-kb-mcp/ingestion/processor.py` handles `uq_vkb_doc_kb_file_name` conflicts atomically (via `begin_nested()` + `IntegrityError` re-fetch or PostgreSQL `on_conflict_do_update`), updating `file_path`, `file_size`, `content_type`, and `status="PROCESSING"` on the existing row.
- [ ] Re-indexing an overwritten document deletes/replaces its prior `vkb_document_chunks` rows and ChromaDB vectors (zero duplicate chunks).
- [ ] Zero `UniqueViolationError` tracebacks occur in `mcp-vector-kb-ingestion` logs when two tasks race for the same `(knowledge_base_id, file_name)`.
- [ ] `fonttools>=4.50.0` is declared in `vector-kb-mcp/requirements.txt` and CFF Type1 PDFs ingest without `fontTools is required` warnings.
- [ ] Automated unit test covering duplicate/concurrent `_resolve_document` resolution passes in `vector-kb-mcp/tests`.

---

## 6. Verification & Testing

### 5.1 Automated Tests
- **Vector KB MCP**: `cd vector-kb-mcp && ./test-unit.sh` (add unit test simulating duplicate `(knowledge_base_id, file_name)` ingestion / concurrent conflict in `_resolve_document`).

### 5.2 Manual Verification Steps
1. Re-upload an already-existing filename (and trigger two simultaneous uploads of the same filename) to a Knowledge Base.
2. Confirm `mcp-vector-kb-ingestion` logs zero `UniqueViolationError` tracebacks and both tasks complete cleanly.
3. Re-ingest a CFF Type1 PDF and confirm the `fontTools is required` warning is gone.

---

## 6. Epic & Vibe Coding Estimation ⏱️

- Confidence Level: **High**
- Dependencies: None

| Task ID | Component & Description | Vibe Coding (Dev) | Automated Testing | QA & Review | Total Est. Time | Priority |
| :--- | :--- | :---: | :---: | :---: | :---: | :--- |
| **T-001** | Make `_resolve_document` race-safe on `uq_vkb_doc_kb_file_name` | 30m | 25m | 15m | **70m (1.17h)** | Must Have |
| **T-002** | Add `fonttools` to `vector-kb-mcp/requirements.txt` | 5m | 10m | 5m | **20m (0.33h)** | Should Have |
| **Total** | | **35m** | **35m** | **20m** | **90m (1.50h)** | |
