"""End-to-end test (stubs only) for foundation."""

import pytest
from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)

def test_chat_stub_flow():
    """
    Test POST /api/v1/chat returns a structure matching specs.
    Uses stubs, no live DB or LLM.
    """
    payload = {
        "message": "Bisa dibayar?",
        "document_ids": ["00000000-0000-0000-0000-000000000001"]
    }
    response = client.post("/api/v1/chat", json=payload)
    
    assert response.status_code == 200
    data = response.json()
    
    # Check shape
    assert "thread_id" in data
    assert "message_id" in data
    assert "answer" in data
    assert "sources" in data
    assert "drafts" in data
    
    # Check STUB markers
    assert "STUB:" in data["answer"]
    assert len(data["sources"]) > 0
    assert "STUB:" in data["sources"][0]["snippet"]
    
    # Check draft shape (includes department from decision)
    assert len(data["drafts"]) > 0
    draft = data["drafts"][0]
    assert draft["department"] == "finance"
    assert "STUB:" in draft["content"]
    assert draft["status"] == "pending"
    assert draft["requires_confirmation"] is True

def test_health():
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"
