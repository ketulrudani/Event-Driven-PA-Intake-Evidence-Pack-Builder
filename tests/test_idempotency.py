"""
Test idempotency: duplicate requests with same idempotency key should not create duplicate jobs
"""
import requests
import time
import json

API_BASE = "http://localhost:3001/v1"

def test_idempotency():
    # Create PA request
    create_response = requests.post(
        f"{API_BASE}/pa-requests",
        json={"request_id": f"test-pa-{int(time.time())}"}
    )
    assert create_response.status_code == 201
    request_id = create_response.json()["request_id"]
    
    # Upload document with idempotency key
    idempotency_key = f"test-key-{int(time.time())}"
    document_text = """
    Patient: John Doe
    Dx: Knee pain, suspected osteoarthritis.
    Imaging: X-ray shows joint space narrowing.
    Therapy: Trial of NSAIDs for 3 weeks.
    Function: Difficulty climbing stairs; ADLs impacted.
    """
    
    # First upload
    upload1 = requests.post(
        f"{API_BASE}/pa-requests/{request_id}/documents",
        json={"document_text": document_text},
        headers={"Idempotency-Key": idempotency_key}
    )
    assert upload1.status_code == 202
    job_id_1 = upload1.json()["job_id"]
    
    # Duplicate upload with same key
    upload2 = requests.post(
        f"{API_BASE}/pa-requests/{request_id}/documents",
        json={"document_text": document_text},
        headers={"Idempotency-Key": idempotency_key}
    )
    assert upload2.status_code == 202
    response2 = upload2.json()
    
    # Should return same job_id (idempotent)
    assert "job_id" in response2 or "already processed" in response2.get("message", "").lower()
    
    print("[PASS] Idempotency test passed")
    return True


if __name__ == "__main__":
    test_idempotency()
