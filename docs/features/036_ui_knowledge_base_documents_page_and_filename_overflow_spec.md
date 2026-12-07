# Enhancement & Bugfix: Knowledge Base Documents Page UX & Long Filename Truncation

> **Source Bug Note**: `agent_docs/bugs/ui_long_filename_overflow.md`

## 1. Requirements Discovery (5W1H)

- **Who**: Knowledge Base administrators and editors managing documents inside `/dashboard/knowledge/[id]` and the Upload queue.
- **What**:
  1. Replace the generic `"Knowledge Base"` page heading on `/dashboard/knowledge/[id]` with the actual Knowledge Base `name` (`<h1>`), `description` subtitle, breadcrumb (`Knowledge Bases / {KB Name}`), and document summary stats.
  2. Modernize the `DocumentList` view with a toolbar (filename search, status filter, manual Refresh button), bordered table card, and client-side pagination.
  3. Prevent long continuous filenames without spaces (e.g., `chili_crop_innovation_Exploring_enclosed_growing_d.pdf`, `doc_20_Regional-Investment-Plan_final-version_compressed.pdf`) from overflowing or stretching UI containers in both the Upload queue and Document List.
- **Where**:
  - `/frontend/src/app/dashboard/knowledge/[id]/page.tsx`
  - `/frontend/src/components/knowledge-base/document-list.tsx`
  - `/frontend/src/components/knowledge-base/document-upload-steps.tsx`
  - `/frontend/src/lib/utils.ts` (optional middle-truncation helper)
- **When**: Whenever a user opens a Knowledge Base detail page (`/dashboard/knowledge/[id]`) or queues/views documents with long filenames.
- **Why**:
  1. `/dashboard/knowledge/[id]` currently shows a generic `"Knowledge Base"` heading regardless of which KB is open and renders a bare unpaginated `<Table>` without search, status filtering, or manual refresh.
  2. Long continuous filenames without whitespace cannot wrap at word boundaries, breaking table/card layouts and pushing action buttons out of alignment.
- **How**: Reuse the single `GET /api/knowledge-base/${knowledgeBaseId}` response (via `onKbLoaded` callback) to populate the KB title, description, and summary stats; modernize `DocumentList` with toolbar + bordered card + pagination; and constrain flex/grid filename cells with `min-w-0` + `truncate` (preserving `.ext`) + hover tooltips (`title`).

---

## 2. Overview

`GET /api/knowledge-base/{kb_id}` already returns the Knowledge Base `name`, `description`, and `documents` array. By passing KB metadata up to `KnowledgeBasePage`, modernizing `DocumentList` with search/filter/refresh/pagination, and applying `min-w-0` + single-line truncation with full-name hover tooltips across both `DocumentList` and `DocumentUploadSteps`, users get clear KB context and a responsive layout across desktop and mobile viewports.

---

## 3. Architecture Overview

1. `KnowledgeBasePage` renders `Breadcrumb` (`Knowledge Bases / ...`), `<h1>` (skeleton while loading, then `kb.name`), `description`, summary stats, and `Add Document` trigger.
2. `DocumentList` fetches `GET /api/knowledge-base/${knowledgeBaseId}` once on mount (and on manual Refresh or 3.5s active-processing poll with `isFetchingRef` guard) and invokes `onKbLoaded({ name, description })` to update the page header with zero duplicate API calls.
3. Client-side filtering (filename substring + status pill) and pagination (`15` items/page) operate on the fetched `documents` list.
4. Filename cells in both `DocumentList` and `DocumentUploadSteps` use `min-w-0 flex-1` + `truncate` (preserving `.ext`) with `title={fileName}` hover tooltips.

---

## 4. Frontend Implementation

### 4.1 Dynamic KB Header & Breadcrumb
**File**: `/frontend/src/app/dashboard/knowledge/[id]/page.tsx`
- Add breadcrumb: `Knowledge Bases` (link to `/dashboard/knowledge`) `/` `{kbName || "Knowledge Base"}`.
- Render `kb.name` as `<h1>` (with skeleton placeholder while loading) and `kb.description` as muted subtitle.
- Display compact summary pills (`Total`, `Completed`, `Processing`, `Failed`).

### 4.2 Modernized `DocumentList` View & Filename Truncation
**Files**:
- `/frontend/src/components/knowledge-base/document-list.tsx`
- `/frontend/src/components/knowledge-base/document-upload-steps.tsx`
- `/frontend/src/lib/utils.ts` (optional `formatDisplayFilename(name, maxLength)` preserving `.ext`)
- Add toolbar above the table:
  - Search input (`Search documents by filename...`)
  - Status filter pills/select (`All`, `Completed`, `Processing`, `Failed`)
  - Manual **Refresh** button (with spinning `RefreshCw` icon while refreshing)
- Wrap `<Table>` in a bordered rounded card (`rounded-lg border bg-card`) with a `"No matching documents"` + `"Clear filters"` empty state.
- Add client-side pagination controls (`Previous` / `Next` + `"Showing X–Y of Z"`).
- Ensure filename wrapper elements in both `DocumentList` and `DocumentUploadSteps` have `min-w-0 flex-1` and `truncate` (preserving `.ext`), plus `title={filename}` tooltips.

#### Wireframe
```text
+-------------------------------------------------------------------------+
| Knowledge Bases / AgriConnect Field Guides                              |
| AgriConnect Field Guides                               [+ Add Document] |
| Agronomic manuals and best-practice PDFs                                |
| [Total: 24]  [Completed: 20]  [Processing: 3]  [Failed: 1]              |
+-------------------------------------------------------------------------+
| [ Search filename...        ]  [All | Completed | Processing | Failed]  |
|                                                            [↻ Refresh]  |
+-------------------------------------------------------------------------+
| Name                              | Size    | Created    | Status | Act |
|-----------------------------------|---------|------------|--------|-----|
| [PDF] doc_20_Regional-Inv...pdf   | 2.12 MB | 5 mins ago | Done   | 👁 🗑 |
| [PDF] soil_health_guide.pdf       | 1.45 MB | 2 mins ago | Proc.. | 👁 🗑 |
+-------------------------------------------------------------------------+
| Showing 1–15 of 24                                   [Previous] [Next]  |
+-------------------------------------------------------------------------+
```

---

## 5. Acceptance Criteria

### 5.1 User Acceptance Criteria (UAC)
- [ ] Opening `/dashboard/knowledge/{id}` displays the actual Knowledge Base `name` as the page heading (`<h1>`) and its `description` below, plus a clickable breadcrumb back to `/dashboard/knowledge`.
- [ ] Summary badges show accurate counts for Total, Completed, Processing, and Failed documents.
- [ ] Users can search documents by filename, filter by status (`All`, `Completed`, `Processing`, `Failed`), manually click **Refresh**, and paginate through large document lists.
- [ ] When search/filter yields no matches, a clear `"No matching documents"` empty state with a `"Clear filters"` button is shown (distinct from `"No documents yet"`).
- [ ] Long continuous filenames without spaces (e.g., `doc_20_Regional-Investment-Plan_final-version_compressed.pdf`) display cleanly on a single line with ellipsis (`...`) while preserving `.ext` in both the Upload queue and Document List, with full filename visible on hover (`title`) and aligned action buttons at `1280px` and `375px` viewports.

### 5.2 Technical Acceptance Criteria (TAC)
- [ ] `KnowledgeBasePage` and `DocumentList` share data from a single `GET /api/knowledge-base/{kb_id}` request (zero duplicate initial API calls).
- [ ] `<h1>` renders a loading skeleton while `kbName` is fetching and falls back gracefully to `"Knowledge Base #id"` if `name` is missing.
- [ ] Manual **Refresh** respects the `isFetchingRef` in-flight guard and disables/spins while fetching.
- [ ] Flex/grid filename containers in `document-upload-steps.tsx` and `document-list.tsx` include `min-w-0` and `truncate` (preserving `.ext`) with `title={filename}`, achieving zero horizontal overflow (`scrollWidth <= clientWidth`) at `375px` and `1280px`.
- [ ] `frontend` passes `pnpm lint` and `pnpm build` with zero TypeScript or ESLint errors.

---

## 6. Verification & Testing

### 6.1 Automated Tests
- **Frontend**: `cd frontend && pnpm lint && pnpm build` (and unit test for `formatDisplayFilename` if added).

### 6.2 Manual Verification Steps
1. Navigate to `/dashboard/knowledge/{id}` for a Knowledge Base with >15 documents including `doc_20_Regional-Investment-Plan_final-version_compressed.pdf`.
2. Verify the breadcrumb, KB `name` `<h1>`, `description`, and summary counts render accurately.
3. Test filename search, status filter pills, manual **Refresh**, and pagination (`Next` / `Previous`).
4. Inspect both Upload queue and Document List at `1280px` and `375px` viewports; confirm zero horizontal overflow and full filename tooltip on hover.

---

## 7. Epic & Vibe Coding Estimation ⏱️

- Confidence Level: **High**
- Dependencies: Coordinates cleanly with `034` (`isFetchingRef` guard)

| Task ID | Component & Description | Vibe Coding (Dev) | Automated Testing | QA & Review | Total Est. Time | Priority |
| :--- | :--- | :---: | :---: | :---: | :---: | :--- |
| **T-001** | Add breadcrumb, dynamic KB title, description & summary stats in `knowledge/[id]/page.tsx` | 30m | 15m | 15m | **60m (1.00h)** | Should Have |
| **T-002** | Add search, status filter, manual Refresh & bordered card layout in `document-list.tsx` | 45m | 20m | 15m | **80m (1.33h)** | Should Have |
| **T-003** | Add client-side pagination & filtered empty state in `document-list.tsx` | 25m | 15m | 10m | **50m (0.83h)** | Should Have |
| **T-004** | Constrain `min-w-0` + `truncate` + tooltip in `document-upload-steps.tsx` | 20m | 10m | 10m | **40m (0.67h)** | Should Have |
| **T-005** | Constrain `min-w-0` + `truncate` + tooltip in `document-list.tsx` | 20m | 10m | 10m | **40m (0.67h)** | Should Have |
| **Total** | | **140m** | **70m** | **60m** | **270m (4.50h)** | |
