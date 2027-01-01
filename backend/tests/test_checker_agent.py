from uuid import uuid4
from app.agents.checker import create_checker_agent, CheckerContext
from app.agents.coordinator import Coordinator
from app.schemas.contracts import (
    CheckerRequestPayload,
    DraftRef,
    SourceRef,
    CodeCalculations,
    ActionOutputPayload,
    ReaderOutputPayload,
    InvoiceFields,
    SearchOutputPayload,
    SearchResult
)
from app.schemas.envelope import Envelope, Metadata

# Fixed test data shared by unit and integration tests
DOC_ID = "11111111-1111-1111-1111-111111111111"
PAGE_TEXTS = {
    DOC_ID: {
        1: "Kontrak ini memiliki limit sebesar Rp 17.000.000 untuk pengadaan jasa.",
        2: "Vendor: PT Maju Jaya."
    }
}

def make_payload(draft_content="Total tagihan Rp 18.500.000"):
    return CheckerRequestPayload(
        draft=DraftRef(draft_id=str(uuid4()), draft_type="email", content=draft_content),
        sources=[SourceRef(document_id=DOC_ID, file="doc.pdf", page=1, snippet="limit sebesar Rp 17.000.000")],
        code_calculations=CodeCalculations(
            invoice_total=18_500_000,
            contract_limit=17_000_000,
            difference=1_500_000,
            exceeds_contract=True,
            approval_threshold=10_000_000,
            approval_required=True
        )
    )

def test_checker_agent_valid():
    def provider(tid, req):
        return CheckerContext(
            page_texts=PAGE_TEXTS,
            payment_total=18_500_000,
            amount_for_limit=18_500_000,
            contract_limit=17_000_000
        )
    
    agent = create_checker_agent(provider)
    res = agent(uuid4(), make_payload("Total tagihan Rp 18.500.000"))
    
    assert res.status == "success"
    assert res.payload.verified is True
    assert res.payload.citation_ok is True
    assert res.payload.math_ok is True

def test_checker_agent_invented_amount():
    def provider(tid, req):
        return CheckerContext(
            page_texts=PAGE_TEXTS,
            payment_total=18_500_000,
            amount_for_limit=18_500_000,
            contract_limit=17_000_000
        )
    
    agent = create_checker_agent(provider)
    res = agent(uuid4(), make_payload("Total Rp 99.000.000"))
    
    assert res.status == "success"
    assert res.payload.verified is False
    assert "tidak terverifikasi" in res.payload.reasoning

def test_checker_agent_citation_failure():
    # Keep fixed PAGE_TEXTS; send a fabricated snippet not on the cited page
    def provider(tid, req):
        return CheckerContext(
            page_texts=PAGE_TEXTS,
            payment_total=18_500_000,
            amount_for_limit=18_500_000,
            contract_limit=17_000_000
        )
    
    agent = create_checker_agent(provider)
    payload = make_payload()
    # Replace source with fabricated snippet not in PAGE_TEXTS
    payload.sources = [SourceRef(document_id=DOC_ID, file="doc.pdf", page=1, snippet="snippet palsu tidak ada")]
    res = agent(uuid4(), payload)
    
    assert res.status == "success"
    assert res.payload.citation_ok is False
    assert res.payload.verified is False

def test_checker_agent_provider_raises(caplog):
    def provider(tid, req):
        raise RuntimeError("boom")
    
    agent = create_checker_agent(provider)
    res = agent(uuid4(), make_payload())
    
    assert res.status == "error"
    assert res.payload.error_code == "INTERNAL_ERROR"
    assert "Checker failed." in res.payload.error
    assert "boom" not in res.payload.error
    assert "boom" not in caplog.text

def test_checker_agent_provider_returns_none():
    def provider(tid, req):
        return None
    
    agent = create_checker_agent(provider)
    res = agent(uuid4(), make_payload())
    
    assert res.status == "error"
    assert res.payload.error_code == "INTERNAL_ERROR"
    assert "Checker failed." in res.payload.error

# --- Coordinator Integration Tests ---

def success_env(agent, payload):
    return Envelope(
        agent=agent,
        task_id=uuid4(),
        status="success",
        payload=payload,
        metadata=Metadata(step=1),
    )

def test_coordinator_integration_accepted():
    def reader_fn(tid, did):
        return success_env("reader", ReaderOutputPayload(
            document_id=did, document_type="invoice", confidence=1.0,
            fields=InvoiceFields(total=18_500_000)
        ))
    
    def search_fn(q, did):
        return success_env("search", SearchOutputPayload(results=[
            SearchResult(document_id=did, file="doc.pdf", page=1, snippet="limit sebesar Rp 17.000.000", extracted_limit_idr=17_000_000)
        ]))
    
    def action_fn(tid, req):
        return success_env("action", ActionOutputPayload(
            draft_id=str(uuid4()), draft_type="email", department="finance", recipient="f@ex.com",
            preview="P", content="Total tagihan Rp 18.500.000, limit Rp 17.000.000.",
            status="pending", requires_confirmation=True
        ))

    def provider(tid, req):
        return CheckerContext(
            page_texts=PAGE_TEXTS,
            payment_total=18_500_000,
            amount_for_limit=18_500_000,
            contract_limit=17_000_000
        )
    
    checker_agent = create_checker_agent(provider)
    coord = Coordinator(reader_fn, search_fn, action_fn, checker_agent)
    
    res = coord.run("t1", "msg", [DOC_ID])
    
    assert len(res.drafts) == 1
    assert (
        res.answer
        == "Belum bisa. Nilai invoice Rp 1.500.000 di atas kontrak. "
        "Nilai invoice Rp 18.500.000, kontrak Rp 17.000.000. "
        "Persetujuan manajer keuangan diperlukan."
    )

def test_coordinator_integration_rejected_invented_amount():
    def reader_fn(tid, did):
        return success_env("reader", ReaderOutputPayload(
            document_id=did, document_type="invoice", confidence=1.0,
            fields=InvoiceFields(total=18_500_000)
        ))
    
    def search_fn(q, did):
        return success_env("search", SearchOutputPayload(results=[
            SearchResult(document_id=did, file="doc.pdf", page=1, snippet="limit sebesar Rp 17.000.000", extracted_limit_idr=17_000_000)
        ]))
    
    def action_fn(tid, req):
        return success_env("action", ActionOutputPayload(
            draft_id=str(uuid4()), draft_type="email", department="finance", recipient="f@ex.com",
            preview="P", content="Total Rp 99.000.000",
            status="pending", requires_confirmation=True
        ))

    def provider(tid, req):
        return CheckerContext(
            page_texts=PAGE_TEXTS,
            payment_total=18_500_000,
            amount_for_limit=18_500_000,
            contract_limit=17_000_000
        )
    
    checker_agent = create_checker_agent(provider)
    coord = Coordinator(reader_fn, search_fn, action_fn, checker_agent)
    
    res = coord.run("t1", "msg", [DOC_ID])
    
    assert res.drafts == []
    assert res.answer == "Draf tidak dapat diverifikasi."
