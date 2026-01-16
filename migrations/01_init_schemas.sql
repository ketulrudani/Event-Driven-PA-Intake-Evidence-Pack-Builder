-- Create separate schemas for PHI separation
CREATE SCHEMA IF NOT EXISTS core;
CREATE SCHEMA IF NOT EXISTS phi;

-- Core schema: Non-PHI metadata
CREATE TABLE IF NOT EXISTS core.pa_requests (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    request_id VARCHAR(255) UNIQUE NOT NULL,
    status VARCHAR(50) NOT NULL DEFAULT 'PENDING',
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    actor_id VARCHAR(255),
    metadata JSONB
);

CREATE TABLE IF NOT EXISTS core.evidence_packs (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    request_id VARCHAR(255) NOT NULL REFERENCES core.pa_requests(request_id),
    decision VARCHAR(50) NOT NULL,
    explanation TEXT,
    extracted_evidence JSONB NOT NULL,
    sources JSONB,
    processing_metadata JSONB,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    trace_id VARCHAR(255),
    attempt_count INTEGER DEFAULT 1
);

CREATE TABLE IF NOT EXISTS core.audit_events (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    request_id VARCHAR(255),
    actor VARCHAR(255) NOT NULL,
    action VARCHAR(255) NOT NULL,
    timestamp TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    metadata JSONB
);

CREATE INDEX IF NOT EXISTS idx_audit_request_id ON core.audit_events(request_id);
CREATE INDEX IF NOT EXISTS idx_audit_timestamp ON core.audit_events(timestamp);

CREATE TABLE IF NOT EXISTS core.job_queue (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    job_id VARCHAR(255) UNIQUE NOT NULL,
    request_id VARCHAR(255) NOT NULL,
    job_type VARCHAR(100) NOT NULL,
    status VARCHAR(50) NOT NULL DEFAULT 'PENDING',
    payload JSONB NOT NULL,
    attempt_count INTEGER DEFAULT 0,
    max_attempts INTEGER DEFAULT 3,
    next_retry_at TIMESTAMP WITH TIME ZONE,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    error_message TEXT,
    trace_id VARCHAR(255)
);

CREATE INDEX IF NOT EXISTS idx_job_queue_status ON core.job_queue(status);
CREATE INDEX IF NOT EXISTS idx_job_queue_next_retry ON core.job_queue(next_retry_at);

CREATE TABLE IF NOT EXISTS core.dlq (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    job_id VARCHAR(255) NOT NULL,
    request_id VARCHAR(255) NOT NULL,
    job_type VARCHAR(100) NOT NULL,
    payload JSONB NOT NULL,
    error_message TEXT,
    failed_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    trace_id VARCHAR(255)
);

CREATE TABLE IF NOT EXISTS core.idempotency_keys (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    key_hash VARCHAR(255) UNIQUE NOT NULL,
    request_id VARCHAR(255) NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    expires_at TIMESTAMP WITH TIME ZONE
);

CREATE INDEX IF NOT EXISTS idx_idempotency_key_hash ON core.idempotency_keys(key_hash);
CREATE INDEX IF NOT EXISTS idx_idempotency_expires ON core.idempotency_keys(expires_at);

-- PHI schema: Protected Health Information
CREATE TABLE IF NOT EXISTS phi.documents (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    request_id VARCHAR(255) NOT NULL,
    document_text TEXT NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    actor_id VARCHAR(255)
);

CREATE INDEX IF NOT EXISTS idx_phi_documents_request_id ON phi.documents(request_id);

-- Metrics table
CREATE TABLE IF NOT EXISTS core.metrics (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    metric_name VARCHAR(255) NOT NULL,
    metric_value NUMERIC NOT NULL,
    labels JSONB,
    timestamp TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX IF NOT EXISTS idx_metrics_name_time ON core.metrics(metric_name, timestamp);
