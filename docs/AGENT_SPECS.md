# Agent Specifications

## 1. Coordinator
- **Role**: Planner and summarizer.
- **Input**: User prompt + file metadata.
- **Output**: Task delegation to other agents.
- **Restriction**: Do not hallucinate facts; only use outputs from other agents.

## 2. Reader
- **Role**: OCR and Structured Data Extraction.
- **Input**: File (Image/PDF).
- **Output**: JSON data (e.g., Vendor Name, Total, Date).
- **Restriction**: Do not guess unreadable text.

## 3. Search
- **Role**: RAG (Retrieval Augmented Generation).
- **Input**: Query from Coordinator.
- **Output**: Text snippets with source file citations.
- **Restriction**: No answers without citations.

## 4. Action
- **Role**: Drafting and routing.
- **Input**: Findings from Search/Reader.
- **Output**: Draft emails, reminders, or department routing.
- **Restriction**: Cannot execute final actions (send/save).

## 5. Checker
- **Role**: Quality Assurance.
- **Input**: Final draft + original sources.
- **Output**: Pass/Fail + reasoning.
- **Restriction**: Cannot approve on behalf of human.
