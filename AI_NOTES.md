# AI Development Notes

## Tools Used

- **Cursor** (Primary): Used for code generation, refactoring, and architecture design
- **Claude (via Cursor)**: Used for complex logic implementation and error handling patterns

## Most Important Prompts

### 1. Initial Architecture Design
**Prompt:** "Design a NestJS API service and FastAPI worker service for an event-driven PA intake system with PostgreSQL, Redis queue, PHI separation, retries, DLQ, and structured logging."

**Why it mattered:** Established the overall system architecture and service boundaries upfront, ensuring clear separation between API and worker concerns.

**What was accepted:** 
- Separate schemas for PHI (`core` vs `phi`)
- Redis LIST for queue (simple, sufficient for MVP)
- NestJS for API, FastAPI for worker

**What was rejected:**
- Initial suggestion to use a single service - rejected to demonstrate microservices architecture
- Suggestion to use LocalStack - rejected in favor of Redis for simplicity

### 2. Idempotency Implementation
**Prompt:** "Implement idempotency handling for document uploads using Idempotency-Key header. Must prevent duplicate job creation and handle concurrent requests."

**Why it mattered:** Critical requirement for at-least-once delivery semantics. Needed to ensure duplicate events don't create duplicate evidence packs.

**What was accepted:**
- SHA-256 hash of idempotency key stored in database
- 24-hour expiration window
- Database-level uniqueness constraint

**What was rejected:**
- Initial suggestion to use Redis for idempotency - rejected because we need persistence across restarts
- Suggestion to use request body hash - rejected in favor of explicit header for better control

### 3. Retry and DLQ Logic
**Prompt:** "Implement retry logic with exponential backoff (3 attempts) and Dead Letter Queue. Handle both retryable and non-retryable errors. Include backpressure control."

**Why it mattered:** Core reliability requirement. Needed to distinguish between transient failures (retry) and permanent failures (DLQ).

**What was accepted:**
- Exponential backoff: 2^attempt seconds
- Separate RetryableError and NonRetryableError classes
- DLQ table in database for failed jobs
- Worker semaphore for concurrency control

**What was rejected:**
- Initial suggestion for fixed retry interval - rejected in favor of exponential backoff
- Suggestion to use Redis for DLQ - rejected in favor of PostgreSQL for queryability and persistence

### 4. Evidence Extraction with Guardrails
**Prompt:** "Implement evidence extraction from clinical notes with traceability (line numbers/offsets). Include guardrails: JSON schema validation, retry on invalid output, confidence scoring."

**Why it mattered:** Basys cares about correctness and auditability. Need to trace back to source document.

**What was accepted:**
- Line number tracking for each extracted field
- Missing info list for validation
- Retry on insufficient evidence (guardrail)

**What was rejected:**
- Initial LLM-based extraction suggestion - rejected in favor of deterministic parsing for MVP (faster, more predictable)
- Suggestion to use character offsets only - kept both line numbers and offsets for better traceability

### 5. Structured Logging and Observability
**Prompt:** "Implement structured JSON logging with request_id, job_id, trace_id, stage, attempt. Never log document text (PHI). Add metrics endpoint with job counts, failures, retries, latency histogram."

**Why it mattered:** Required for debugging production issues and compliance (no PHI in logs).

**What was accepted:**
- JSON-structured logs with consistent fields
- LogContext class for worker logging
- Metrics endpoint with database-backed aggregation
- PHI-safe logging (document text never logged)

**What was rejected:**
- Initial suggestion to log document length - kept but only in metadata, not in logs
- Suggestion to use external logging service - kept simple with JSON stdout for MVP

## AI Suggestions Corrected

### Example 1: Security - PHI in Logs
**AI Suggestion:** "Log the document text for debugging purposes in the extraction stage."

**Correction:** Removed all document text logging. Instead, only log:
- Document length (metadata)
- Request ID, Job ID, Trace ID
- Stage, attempt count
- Error messages (without PHI)

**Why:** HIPAA compliance requires no PHI in logs. Document text is PHI and must never appear in logs, even for debugging.

### Example 2: Reliability - Race Condition in Idempotency
**AI Suggestion:** "Check idempotency key existence, then insert if not exists."

**Correction:** Used database-level uniqueness constraint with `ON CONFLICT` handling. Also added transaction wrapping to prevent race conditions.

**Why:** The initial suggestion had a race condition window between check and insert. Database constraints ensure atomicity.

### Example 3: Type Safety - Optional Fields
**AI Suggestion:** "Make all DTO fields optional for flexibility."

**Correction:** Used `@IsNotEmpty()` and `@IsString()` validators on required fields. Made only truly optional fields optional (e.g., `metadata`).

**Why:** Type safety and validation prevent invalid requests from reaching business logic. Better error messages for API consumers.

### Example 4: Performance - Database Connections
**AI Suggestion:** "Create a new database connection for each query."

**Correction:** Used connection pooling in NestJS (pg Pool) and proper connection management in FastAPI (get_db_connection with proper cleanup).

**Why:** Creating new connections for each query is inefficient and can exhaust database connections under load. Connection pooling is essential.

### Example 5: Error Handling - Generic Exception Catching
**AI Suggestion:** "Catch all exceptions and log them, then continue processing."

**Correction:** Implemented specific exception types (RetryableError, NonRetryableError) and appropriate handling for each. Generic exceptions go to DLQ.

**Why:** Not all errors should be retried. Some indicate permanent failures (e.g., invalid request_id) that should fail fast. Generic catching masks real issues.

## Development Workflow

1. **Architecture First**: Used AI to design overall system architecture before coding
2. **Incremental Implementation**: Built API service first, then worker service
3. **Testing as We Go**: Created test files alongside implementation
4. **Documentation Last**: Wrote README and AI_NOTES after implementation

## Key Learnings

1. **AI is great for boilerplate** but requires careful review for:
   - Security implications (PHI handling)
   - Race conditions (idempotency)
   - Error handling (retryable vs non-retryable)

2. **Always validate AI suggestions against requirements**:
   - Compliance requirements (HIPAA, SOC 2)
   - Reliability requirements (at-least-once delivery)
   - Performance requirements (connection pooling)

3. **Use AI for structure, review for correctness**:
   - AI generated good code structure
   - Manual review caught security and reliability issues

## Time Spent

- Architecture design: ~30 minutes
- API service implementation: ~2 hours
- Worker service implementation: ~2 hours
- Testing and debugging: ~1 hour
- Documentation: ~30 minutes
- **Total: ~6 hours**
