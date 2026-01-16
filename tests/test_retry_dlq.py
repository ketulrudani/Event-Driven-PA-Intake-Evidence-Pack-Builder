"""
Test retry → DLQ: Job that fails after max retries should end up in DLQ
"""
import requests
import time
import subprocess
import json

API_BASE = "http://localhost:3001/v1"

def check_dlq_via_docker(job_id):
    """Check DLQ using docker exec"""
    try:
        result = subprocess.run(
            [
                "docker", "compose", "exec", "-T", "postgres",
                "psql", "-U", "basys", "-d", "basys_db",
                "-t", "-c", f"SELECT COUNT(*) FROM core.dlq WHERE job_id = '{job_id}';"
            ],
            capture_output=True,
            text=True,
            timeout=10
        )
        if result.returncode == 0:
            count = result.stdout.strip()
            return int(count) if count.isdigit() else 0
    except Exception as e:
        print(f"Error checking DLQ: {e}")
    return 0

def test_retry_to_dlq():
    # Create PA request
    create_response = requests.post(
        f"{API_BASE}/pa-requests",
        json={"request_id": f"test-dlq-{int(time.time())}"}
    )
    assert create_response.status_code == 201
    request_id = create_response.json()["request_id"]
    
    # Upload a document that will trigger retries
    # We'll use a document that causes extraction to fail
    document_text = "Invalid document format that will cause extraction failures"
    
    upload_response = requests.post(
        f"{API_BASE}/pa-requests/{request_id}/documents",
        json={"document_text": document_text}
    )
    assert upload_response.status_code == 202
    job_id = upload_response.json()["job_id"]
    
    # Wait for processing (with retries) and eventual DLQ
    max_wait = 60  # seconds
    wait_time = 0
    check_interval = 2
    
    while wait_time < max_wait:
        time.sleep(check_interval)
        wait_time += check_interval
        
        # Check DLQ via docker exec
        dlq_count = check_dlq_via_docker(job_id)
        
        if dlq_count > 0:
            print("[PASS] Job successfully moved to DLQ after retries")
            return True
    
    print("[FAIL] Job did not reach DLQ within timeout")
    return False


if __name__ == "__main__":
    test_retry_to_dlq()
