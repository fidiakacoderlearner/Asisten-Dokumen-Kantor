# UI Flow & Specifications

## Target Users
Non-technical office staff (administrative team). Language: Indonesian, plain wording, no technical jargon. Roles: `admin`, `finance_manager`, `employee` (Decision in `docs/DECISIONS.md`).

## Login (Decision)
- Simple login screen with plain Indonesian prompt for username and password.
- No registration view; use seeded demo accounts.
- Role determines viewable documents and accessible actions per the permission matrix.

## Permission-Based UI
- **Upload View:** Only visible to `admin`.
- **Chat View:** All roles can chat, but search results are filtered by role (e.g., `employee` only sees Policy results).
- **Confirmation View/Modal:**
  - `admin` sees and confirms regular drafts (reply, task, reminder, routing).
  - `finance_manager` sees and approves payment drafts above IDR 10,000,000.
- **Logs:** Only visible to `admin`.

## Three Main Views (per user requirement)
1. **Halaman Unggah (Upload View)**
   - Drag-and-drop or file picker for PDFs, scans, and phone photos (`POST /upload`).
   - Category (`letter`, `invoice`, `contract`, `policy`, optional `minutes`) and language (`id`, `en`) selection (**Proposal**).
   - Clear status feedback (`queued`, `processing`, `parsed`, `error`) via `GET /documents/{document_id}`.

2. **Halaman Chat & Sumber (Chat View)**
   - Conversational interface in Indonesian (`POST /chat`).
   - Expandable **Sumber (Sources)** cards showing `file`, `page`, and `snippet`.
   - Links/badges to open pending drafts when actions are proposed.

3. **Halaman Konfirmasi (Confirmation View)**
   - Dedicated review view/modal for pending `drafts` (`email`, `reminder`, `task`, `routing` to `finance`, `hr`, `legal`, `general`).
   - Preview of `draft_type`, `department`, `recipient`, and full `content`.
   - Prominent **"Setujui & Kirim"** (`approve`) and **"Tolak"** (`reject`) buttons (`POST /confirm/{draft_id}`).
   - Explicit banner: *"Tidak ada tindakan final yang dilakukan tanpa persetujuan Anda."*

## States & Responsiveness
- **Loading:** Plain Indonesian labels (Proposal: *"Membaca dokumen..."*, *"Mencari aturan..."*).
- **Error:** Plain Indonesian messages with retry button for `retryable: true` errors (`RATE_LIMITED`, transient `PROVIDER_ERROR`); max 3 retries with backoff.
- **Empty:** Helpful starter prompts in Indonesian (**Proposal**).
- **Responsiveness:** Desktop-first layout, readable on mobile screens.
