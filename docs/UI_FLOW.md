# UI Flow & Specifications

## Target Users
Non-technical office staff (administrative team). Language: Indonesian, plain wording, no technical jargon.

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
   - Dedicated review view/modal for pending `drafts` (`email`, `reminder`, `task`, `routing`).
   - Preview of `draft_type`, `department`, `recipient`, and full `content`.
   - Prominent **"Setujui & Kirim"** (`approve`) and **"Tolak"** (`reject`) buttons (`POST /confirm/{draft_id}`).
   - Explicit banner: *"Tidak ada tindakan final yang dilakukan tanpa persetujuan Anda."*

## States & Responsiveness
- **Loading:** Plain Indonesian labels (Proposal: *"Membaca dokumen..."*, *"Mencari aturan..."*).
- **Error:** Plain Indonesian messages with retry button for `retryable: true` errors (e.g., Gemini rate limit).
- **Empty:** Helpful starter prompts in Indonesian (**Proposal**).
- **Responsiveness:** Desktop-first layout, readable on mobile screens.
