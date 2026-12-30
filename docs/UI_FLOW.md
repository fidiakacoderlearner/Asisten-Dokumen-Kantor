# UI Flow & Specifications

## Target Users
Non-technical office staff (administrative team). Language: Indonesian.

## Three Main Views
1. **Halaman Unggah (Upload View)**
   - Drag-and-drop or file picker for PDFs, scans, and photos.
   - Immediate feedback on file status (processing, success, error).
   - Category tag selection (Surat, Invoice, Kontrak, Kebijakan).

2. **Halaman Chat & Sumber (Chat View)**
   - Conversational interface in Indonesian.
   - Response display with expandable **Sumber (Sources)** cards showing exact snippets and file links.
   - Visual distinction between direct answers and agent actions.

3. **Halaman Konfirmasi (Confirmation View)**
   - Dedicated review screen or modal for draft actions (e.g., vendor emails, task assignments).
   - Clear diff/preview of what will be sent or saved.
   - Prominent **"Setujui & Kirim" (Approve & Send)** and **"Tolak" (Reject)** buttons.
   - Explicit warning banner: *"Tidak ada tindakan final yang dilakukan tanpa persetujuan Anda."*

## States & Responsiveness
- **Loading**: Skeleton loaders or descriptive spinners ("Membaca dokumen...", "Mencari aturan...").
- **Error**: Clear messages with retry actions (handling rate limits gracefully).
- **Empty**: Helpful starter prompts.
- **Responsiveness**: Desktop-first layout, fully readable on tablet/mobile screens.
