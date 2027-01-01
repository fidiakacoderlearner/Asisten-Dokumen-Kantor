from uuid import uuid4

from app.agents.coordinator import Coordinator
from app.schemas.contracts import (
    ActionOutputPayload,
    CheckerOutputPayload,
    InvoiceFields,
    ReaderOutputPayload,
    SearchOutputPayload,
    SearchResult,
)
from app.schemas.envelope import Envelope, ErrorEnvelope, ErrorPayload, Metadata


def success_env(agent, payload):
    return Envelope(
        agent=agent,
        task_id=uuid4(),
        status="success",
        payload=payload,
        metadata=Metadata(step=1),
    )


def error_env(agent, msg):
    return ErrorEnvelope(
        agent=agent,
        task_id=uuid4(),
        status="error",
        payload=ErrorPayload(error_code="INTERNAL_ERROR", error=msg, retryable=False),
        metadata=Metadata(step=1),
    )


def make_action(draft_id=None, requires_confirmation=True):
    return lambda tid, req: success_env(
        "action",
        ActionOutputPayload(
            draft_id=draft_id or str(uuid4()),
            draft_type="email",
            department="finance",
            recipient="a@b.com",
            preview="P",
            content="C",
            status="pending",
            requires_confirmation=requires_confirmation,
        ),
    )


def make_reader(total):
    return lambda tid, did: success_env(
        "reader",
        ReaderOutputPayload(
            document_id=did,
            document_type="invoice",
            fields=InvoiceFields(total=total),
            confidence=1.0,
        ),
    )


def make_search(limit, doc_id=None, extra_results=None):
    def _search(q, did):
        results = []
        if limit is not None:
            results.append(
                SearchResult(
                    document_id=doc_id or did,
                    file="c.pdf",
                    page=1,
                    snippet="lim",
                    extracted_limit_idr=limit,
                )
            )
        if extra_results:
            results.extend(extra_results)
        return success_env("search", SearchOutputPayload(results=results))

    return _search


def make_checker(verified=True):
    return lambda tid, req: success_env(
        "checker",
        CheckerOutputPayload(
            verified=verified,
            citation_ok=True,
            math_ok=True,
            approval_required=True,
            reasoning="ok",
        ),
    )


# 1. Exceeds contract with exact amounts + approval
def test_exceeds_contract_exact_amounts():
    doc_id = str(uuid4())
    coord = Coordinator(
        make_reader(18500000),
        make_search(17000000),
        make_action(),
        make_checker(True),
    )
    res = coord.run("t1", "msg", [doc_id])
    assert (
        res.answer
        == "Belum bisa. Nilai invoice Rp 1.500.000 di atas kontrak. "
        "Nilai invoice Rp 18.500.000, kontrak Rp 17.000.000. "
        "Persetujuan manajer keuangan diperlukan."
    )

# 2. Within contract
def test_within_contract():
    doc_id = str(uuid4())
    coord = Coordinator(
        make_reader(5000000),
        make_search(17000000),
        make_action(),
        make_checker(True),
    )
    res = coord.run("t1", "msg", [doc_id])
    assert "masih dalam batas kontrak" in res.answer
    assert "Belum bisa." not in res.answer


# 3. Conflicting limits keep all sources + exact message + both amounts
def test_conflicting_limits_keep_all_sources():
    doc_id = str(uuid4())
    extra = [
        SearchResult(
            document_id=doc_id,
            file="b.pdf",
            page=2,
            snippet="lim2",
            extracted_limit_idr=20000000,
        )
    ]
    coord = Coordinator(
        make_reader(1000),
        make_search(10000000, extra_results=extra),
        None,
        None,
    )
    res = coord.run("t1", "msg", [doc_id])
    assert len(res.sources) == 2
    assert (
        res.answer
        == "Ditemukan limit kontrak berbeda: Rp 10.000.000 dan Rp 20.000.000. Mohon tentukan mana yang benar."
    )
    assert res.drafts == []


# 4. requires_confirmation=False is an error
def test_requires_confirmation_false():
    doc_id = str(uuid4())
    coord = Coordinator(
        make_reader(1000),
        make_search(2000),
        make_action(requires_confirmation=False),
        make_checker(True),
    )
    res = coord.run("t1", "msg", [doc_id])
    assert res.drafts == []
    assert res.answer == "Terjadi kesalahan pada agen."


# 5. Invalid document_id UUID
def test_invalid_document_id():
    coord = Coordinator(None, None, None, None)
    res = coord.run("t1", "msg", ["not-a-uuid"])
    assert res.answer == "Terjadi kesalahan pada agen."


# 5b. Invalid second document_id UUID
def test_invalid_second_document_id():
    valid = str(uuid4())
    coord = Coordinator(None, None, None, None)
    res = coord.run("t1", "msg", [valid, "not-a-uuid"])
    assert res.answer == "Terjadi kesalahan pada agen."


# 6. Invalid source document_id UUID
def test_invalid_source_document_id():
    doc_id = str(uuid4())
    coord = Coordinator(
        make_reader(1000),
        lambda q, did: success_env(
            "search",
            SearchOutputPayload(
                results=[
                    SearchResult(
                        document_id="not-a-uuid",
                        file="c.pdf",
                        page=1,
                        snippet="s",
                        extracted_limit_idr=2000,
                    )
                ]
            ),
        ),
        None,
        None,
    )
    res = coord.run("t1", "msg", [doc_id])
    assert res.answer == "Terjadi kesalahan pada agen."


# 7. Exceptions do not leak to user
def test_reader_exception_hidden():
    doc_id = str(uuid4())

    def boom(tid, did):
        raise RuntimeError("secret internal detail")

    coord = Coordinator(boom, None, None, None)
    res = coord.run("t1", "msg", [doc_id])
    assert "secret" not in res.answer
    assert res.answer == "Terjadi kesalahan pada agen."


# 8. Agent error envelope hidden from user
def test_agent_error_envelope_hidden():
    doc_id = str(uuid4())
    coord = Coordinator(lambda tid, did: error_env("reader", "RAW_ERROR_TEXT"), None, None, None)
    res = coord.run("t1", "msg", [doc_id])
    assert "RAW_ERROR_TEXT" not in res.answer
    assert res.answer == "Terjadi kesalahan pada agen."


# 9. Step limit after final synthesis counts
def test_step_limit_returns_final_payload():
    doc_id = str(uuid4())
    coord = Coordinator(
        make_reader(1000),
        make_search(2000),
        make_action(),
        make_checker(True),
    )
    # Initial step count 10 -> immediately hits limit
    res = coord.run("t1", "msg", [doc_id], initial_step_count=10)
    assert hasattr(res, "answer")
    assert "AGENT_STEP_LIMIT" in res.answer


def test_step_limit_at_9_allows_one_more_step():
    doc_id = str(uuid4())
    coord = Coordinator(
        make_reader(1000),
        make_search(2000),
        make_action(),
        make_checker(True),
    )
    # initial 9 -> reader runs (count becomes 10), router then sees 10 -> step limit
    res = coord.run("t1", "msg", [doc_id], initial_step_count=9)
    assert hasattr(res, "answer")
    assert "AGENT_STEP_LIMIT" in res.answer


# 10. Missing contract limit
def test_missing_contract_limit():
    doc_id = str(uuid4())
    coord = Coordinator(
        make_reader(1000),
        lambda q, did: success_env(
            "search",
            SearchOutputPayload(
                results=[
                    SearchResult(
                        document_id=did,
                        file="c.pdf",
                        page=1,
                        snippet="s",
                        extracted_limit_idr=None,
                    )
                ]
            ),
        ),
        None,
        None,
    )
    res = coord.run("t1", "msg", [doc_id])
    assert "contract limit" in res.answer
    assert res.drafts == []


# 11. Missing invoice total
def test_missing_invoice_total():
    doc_id = str(uuid4())
    coord = Coordinator(make_reader(None), make_search(2000), None, None)
    res = coord.run("t1", "msg", [doc_id])
    assert "invoice total" in res.answer


# 12. Empty search -> Saya tidak tahu
def test_empty_search():
    doc_id = str(uuid4())
    coord = Coordinator(make_reader(1000), make_search(None), None, None)
    res = coord.run("t1", "msg", [doc_id])
    assert res.answer == "Saya tidak tahu"
    assert res.sources == []
    assert res.drafts == []


# 13. Action error
def test_action_error():
    doc_id = str(uuid4())
    coord = Coordinator(
        make_reader(1000),
        make_search(2000),
        lambda tid, req: error_env("action", "boom"),
        make_checker(True),
    )
    res = coord.run("t1", "msg", [doc_id])
    assert res.drafts == []
    assert "kesalahan" in res.answer.lower()


# 14. Checker rejects -> drafts empty
def test_checker_rejects():
    doc_id = str(uuid4())
    coord = Coordinator(make_reader(1000), make_search(2000), make_action(), make_checker(False))
    res = coord.run("t1", "msg", [doc_id])
    assert res.answer == "Draf tidak dapat diverifikasi."
    assert res.drafts == []


# 15. Invalid draft_id
def test_invalid_draft_id():
    doc_id = str(uuid4())
    coord = Coordinator(
        make_reader(1000),
        make_search(2000),
        make_action(draft_id="not-a-uuid"),
        make_checker(True),
    )
    res = coord.run("t1", "msg", [doc_id])
    assert res.drafts == []
    assert "kesalahan" in res.answer.lower()


# 16. Empty document_ids
def test_empty_document_ids():
    coord = Coordinator(None, None, None, None)
    res = coord.run("t1", "msg", [])
    assert res.answer == "Dokumen diperlukan."
