import asyncio
import json
import logging
import os
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from typing import Optional, Dict, Any
from contextlib import asynccontextmanager

import psycopg2
from psycopg2.extras import RealDictCursor
import redis
from fastapi import FastAPI
# from pydantic import BaseModel  # Not used
from tenacity import (
    retry,
    stop_after_attempt,
    wait_exponential,
    retry_if_exception_type,
)

# Configure structured JSON logging
logging.basicConfig(
    level=logging.INFO,
    format='%(message)s',
    handlers=[logging.StreamHandler()],
)

logger = logging.getLogger(__name__)

# Configuration
DATABASE_URL = os.getenv('DATABASE_URL', 'postgresql://basys:basys_password@localhost:5432/basys_db')
REDIS_URL = os.getenv('REDIS_URL', 'redis://localhost:6379')
WORKER_CONCURRENCY = int(os.getenv('WORKER_CONCURRENCY', '3'))
EXTRACTION_RATE_LIMIT_RPS = int(os.getenv('EXTRACTION_RATE_LIMIT_RPS', '2'))
QUEUE_NAME = 'document_uploaded_queue'

# Rate limiting state
_last_extraction_time = 0
_extraction_lock = asyncio.Lock()
_extraction_count = 0
_extraction_window_start = time.time()

# Database connection pool
_db_pool = None
_redis_client = None
_worker_semaphore = None
_executor = ThreadPoolExecutor(max_workers=1)


class LogContext:
    """Context manager for structured logging"""
    def __init__(self, **kwargs):
        self.context = kwargs
    
    def log(self, level: str, message: str, **extra):
        log_data = {
            'timestamp': datetime.utcnow().isoformat(),
            'level': level,
            'message': message,
            **self.context,
            **extra,
        }
        logger.info(json.dumps(log_data))


def get_db_connection():
    """Get database connection from pool"""
    return psycopg2.connect(DATABASE_URL)


def get_redis_client():
    """Get Redis client"""
    return redis.from_url(REDIS_URL, decode_responses=True)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Lifespan context manager for startup/shutdown"""
    global _db_pool, _redis_client, _worker_semaphore
    
    # Initialize
    _redis_client = get_redis_client()
    _worker_semaphore = asyncio.Semaphore(WORKER_CONCURRENCY)
    
    # Start worker task
    worker_task = asyncio.create_task(worker_loop())
    
    yield
    
    # Cleanup
    worker_task.cancel()
    try:
        await worker_task
    except asyncio.CancelledError:
        pass
    if _redis_client:
        _redis_client.close()


app = FastAPI(lifespan=lifespan)


@app.get("/health")
async def health():
    return {"status": "ok", "timestamp": datetime.utcnow().isoformat()}


async def worker_loop():
    """Main worker loop that consumes events from Redis queue"""
    log_ctx = LogContext(service='worker', component='worker_loop')
    log_ctx.log('INFO', 'Worker loop started')
    
    while True:
        try:
            # Run blocking Redis call in thread pool to avoid blocking event loop
            loop = asyncio.get_event_loop()
            message = await loop.run_in_executor(
                _executor,
                lambda: _redis_client.brpop(QUEUE_NAME, timeout=5)
            )
            
            if message:
                _, message_data = message
                event = json.loads(message_data)
                
                # Process with semaphore for concurrency control
                async with _worker_semaphore:
                    asyncio.create_task(process_document_event(event))
        except Exception as e:
            log_ctx.log('ERROR', f'Error in worker loop: {str(e)}', error=str(e))
            await asyncio.sleep(1)


async def process_document_event(event: Dict[str, Any]):
    """Process a document upload event through the workflow"""
    job_id = event['payload']['job_id']
    request_id = event['payload']['request_id']
    trace_id = event['payload'].get('trace_id', str(uuid.uuid4()))
    
    log_ctx = LogContext(
        service='worker',
        job_id=job_id,
        request_id=request_id,
        trace_id=trace_id,
    )
    
    start_time = time.time()
    log_ctx.log('INFO', 'Processing document event', stage='start')
    
    try:
        # Check idempotency: if evidence pack already exists for this request, skip processing
        conn = get_db_connection()
        try:
            with conn.cursor() as cur:
                cur.execute(
                    'SELECT id FROM core.evidence_packs WHERE request_id = %s LIMIT 1',
                    (request_id,)
                )
                if cur.fetchone():
                    log_ctx.log('INFO', 'Evidence pack already exists, skipping (idempotent)', stage='idempotency')
                    update_job_status(job_id, 'COMPLETED', log_ctx, 'Already processed (idempotent)')
                    return
        finally:
            conn.close()
        
        # Update job status
        update_job_status(job_id, 'PROCESSING', log_ctx)
        
        # Step A: OCR (mocked)
        ocr_result = await ocr_stage(request_id, log_ctx)
        
        # Step B: Evidence extraction
        evidence = await extraction_stage(ocr_result, log_ctx)
        
        # Step C: Policy evaluation
        decision = await policy_evaluation_stage(evidence, log_ctx)
        
        # Step D: Create evidence pack (with idempotency check)
        await create_evidence_pack(
            request_id, evidence, decision, trace_id, start_time, log_ctx, job_id
        )
        
        # Mark job as completed
        update_job_status(job_id, 'COMPLETED', log_ctx)
        log_ctx.log('INFO', 'Document processing completed', stage='complete')
        
    except RetryableError as e:
        await handle_retryable_error(job_id, request_id, trace_id, e, log_ctx)
    except NonRetryableError as e:
        await handle_non_retryable_error(job_id, request_id, trace_id, e, log_ctx)
    except Exception as e:
        log_ctx.log('ERROR', f'Unexpected error: {str(e)}', error=str(e), stage='unknown')
        await handle_non_retryable_error(job_id, request_id, trace_id, e, log_ctx)


class RetryableError(Exception):
    """Error that can be retried"""
    pass


class NonRetryableError(Exception):
    """Error that should not be retried"""
    pass


async def ocr_stage(request_id: str, log_ctx: LogContext) -> str:
    """Step A: OCR stage (mocked - treats input as OCR output)"""
    log_ctx.log('INFO', 'Starting OCR stage', stage='ocr', attempt=1)
    
    conn = get_db_connection()
    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(
                'SELECT document_text FROM phi.documents WHERE request_id = %s',
                (request_id,)
            )
            result = cur.fetchone()
            if not result:
                raise NonRetryableError(f'Document not found for request {request_id}')
            
            document_text = result['document_text']
            
            # Simulate OCR processing with timeout handling
            # In real implementation, this would call an OCR service
            await asyncio.sleep(0.1)  # Simulate processing time
            
            log_ctx.log('INFO', 'OCR stage completed', stage='ocr')
            return document_text
    finally:
        conn.close()


async def extraction_stage(ocr_text: str, log_ctx: LogContext) -> Dict[str, Any]:
    """Step B: Evidence extraction with rate limiting and guardrails"""
    log_ctx.log('INFO', 'Starting extraction stage', stage='extraction', attempt=1)
    
    # Rate limiting
    await enforce_rate_limit(log_ctx)
    
    # Extract evidence with retries and validation
    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=1, min=2, max=10),
        retry=retry_if_exception_type(RetryableError),
    )
    async def extract_with_retry():
        return await extract_evidence(ocr_text, log_ctx)
    
    try:
        evidence = await extract_with_retry()
        log_ctx.log('INFO', 'Extraction stage completed', stage='extraction')
        return evidence
    except Exception as e:
        log_ctx.log('ERROR', f'Extraction failed after retries: {str(e)}', 
                   stage='extraction', error=str(e))
        raise


async def enforce_rate_limit(log_ctx: LogContext):
    """Enforce rate limit on extraction service"""
    global _last_extraction_time, _extraction_count, _extraction_window_start
    
    async with _extraction_lock:
        current_time = time.time()
        
        # Reset window if needed (1 second window)
        if current_time - _extraction_window_start >= 1.0:
            _extraction_count = 0
            _extraction_window_start = current_time
        
        # Check if we're at rate limit
        if _extraction_count >= EXTRACTION_RATE_LIMIT_RPS:
            wait_time = 1.0 - (current_time - _extraction_window_start)
            if wait_time > 0:
                log_ctx.log('WARN', f'Rate limit hit, waiting {wait_time:.2f}s', 
                           stage='extraction')
                await asyncio.sleep(wait_time)
                _extraction_count = 0
                _extraction_window_start = time.time()
        
        _extraction_count += 1


async def extract_evidence(text: str, log_ctx: LogContext) -> Dict[str, Any]:
    """Extract evidence fields from clinical note with traceability"""
    # Simulate occasional failures for retry testing
    import random
    if random.random() < 0.1:  # 10% failure rate for testing
        raise RetryableError('Simulated extraction service failure')
    
    # Extract evidence using deterministic parsing
    # In production, this could use LLM with JSON schema validation
    evidence = {
        'diagnosis': None,
        'conservative_therapy': {'attempted': False, 'details': []},
        'imaging_evidence': {'present': False, 'details': ''},
        'functional_limitation': {'present': False, 'details': ''},
        'missing_info': [],
    }
    
    sources = {}  # Track character offsets/line numbers
    
    lines = text.split('\n')
    for line_num, line in enumerate(lines, 1):
        line_lower = line.lower()
        
        # Extract diagnosis
        if 'dx:' in line_lower or 'diagnosis:' in line_lower:
            if 'osteoarthritis' in line_lower:
                evidence['diagnosis'] = 'osteoarthritis'
                sources['diagnosis'] = {'line': line_num, 'offset': line.find('osteoarthritis')}
        
        # Extract imaging evidence
        if 'imaging:' in line_lower or 'x-ray' in line_lower or 'mri' in line_lower:
            evidence['imaging_evidence']['present'] = True
            evidence['imaging_evidence']['details'] = line.strip()
            sources['imaging'] = {'line': line_num}
        
        # Extract conservative therapy
        if 'therapy:' in line_lower or 'nsaid' in line_lower or 'physical therapy' in line_lower:
            evidence['conservative_therapy']['attempted'] = True
            if 'nsaid' in line_lower:
                evidence['conservative_therapy']['details'].append('NSAIDs')
            if 'physical therapy' in line_lower or 'pt' in line_lower:
                evidence['conservative_therapy']['details'].append('Physical Therapy')
            sources['conservative_therapy'] = {'line': line_num}
        
        # Extract functional limitation
        if 'function:' in line_lower or 'adl' in line_lower or 'difficulty' in line_lower:
            if 'adl' in line_lower or 'activities of daily living' in line_lower:
                evidence['functional_limitation']['present'] = True
                evidence['functional_limitation']['details'] = line.strip()
                sources['functional_limitation'] = {'line': line_num}
    
    # Validate extracted evidence (guardrail)
    if not evidence['diagnosis']:
        evidence['missing_info'].append('diagnosis')
    if not evidence['imaging_evidence']['present']:
        evidence['missing_info'].append('imaging_evidence')
    if not evidence['conservative_therapy']['attempted']:
        evidence['missing_info'].append('conservative_therapy')
    if not evidence['functional_limitation']['present']:
        evidence['missing_info'].append('functional_limitation')
    
    # Check if extraction is valid (guardrail)
    if not evidence['diagnosis'] and not evidence['imaging_evidence']['present']:
        raise RetryableError('Insufficient evidence extracted - retrying')
    
    return {
        'evidence': evidence,
        'sources': sources,
    }


async def policy_evaluation_stage(extraction_result: Dict[str, Any], log_ctx: LogContext) -> Dict[str, Any]:
    """Step C: Policy evaluation for TKA"""
    log_ctx.log('INFO', 'Starting policy evaluation', stage='policy')
    
    evidence = extraction_result['evidence']
    
    # Policy: TKA requirements
    requirements = {
        'diagnosis_osteoarthritis': evidence['diagnosis'] == 'osteoarthritis',
        'imaging_evidence': evidence['imaging_evidence']['present'],
        'conservative_therapy': evidence['conservative_therapy']['attempted'],
        'functional_limitation': evidence['functional_limitation']['present'],
    }
    
    all_met = all(requirements.values())
    
    if all_met:
        decision = 'APPROVE'
        explanation = 'All policy requirements met: diagnosis confirmed, imaging evidence present, conservative therapy attempted, and functional limitation documented.'
    else:
        decision = 'NEEDS_MORE_INFO'
        missing = [k for k, v in requirements.items() if not v]
        explanation = f'Missing required information: {", ".join(missing)}. Additional documentation required.'
    
    log_ctx.log('INFO', f'Policy evaluation completed: {decision}', stage='policy', decision=decision)
    
    return {
        'decision': decision,
        'explanation': explanation,
        'requirements_met': requirements,
        'missing_requirements': [k for k, v in requirements.items() if not v],
    }


async def create_evidence_pack(
    request_id: str,
    extraction_result: Dict[str, Any],
    decision_result: Dict[str, Any],
    trace_id: str,
    start_time: float,
    log_ctx: LogContext,
    job_id: Optional[str] = None,
):
    """Step D: Create and persist evidence pack (idempotent)"""
    log_ctx.log('INFO', 'Creating evidence pack', stage='evidence_pack')
    
    latency_ms = int((time.time() - start_time) * 1000)
    
    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            # Get attempt count from job if available
            attempt_count = 1
            if job_id:
                cur.execute(
                    'SELECT attempt_count FROM core.job_queue WHERE job_id = %s',
                    (job_id,)
                )
                job = cur.fetchone()
                if job:
                    attempt_count = job[0] or 1
            
            # Insert evidence pack (idempotent - ON CONFLICT would be handled by unique constraint if we had one)
            # For now, check if exists first
            cur.execute(
                'SELECT id FROM core.evidence_packs WHERE request_id = %s LIMIT 1',
                (request_id,)
            )
            if cur.fetchone():
                log_ctx.log('INFO', 'Evidence pack already exists, skipping insert', stage='evidence_pack')
                return
            
            cur.execute(
                """INSERT INTO core.evidence_packs 
                   (request_id, decision, explanation, extracted_evidence, sources, 
                    processing_metadata, trace_id, attempt_count)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s)""",
                (
                    request_id,
                    decision_result['decision'],
                    decision_result['explanation'],
                    json.dumps(extraction_result['evidence']),
                    json.dumps(extraction_result['sources']),
                    json.dumps({
                        'latency_ms': latency_ms,
                        'trace_id': trace_id,
                        'processed_at': datetime.utcnow().isoformat(),
                    }),
                    trace_id,
                    attempt_count,
                ),
            )
            
            # Update PA request status
            cur.execute(
                """UPDATE core.pa_requests 
                   SET status = %s, updated_at = NOW()
                   WHERE request_id = %s""",
                (decision_result['decision'], request_id),
            )
            
            # Audit event
            cur.execute(
                """INSERT INTO core.audit_events (request_id, actor, action, metadata)
                   VALUES (%s, %s, %s, %s)""",
                (
                    request_id,
                    'worker',
                    'EVIDENCE_PACK_CREATED',
                    json.dumps({
                        'decision': decision_result['decision'],
                        'trace_id': trace_id,
                    }),
                ),
            )
            
            conn.commit()
            log_ctx.log('INFO', 'Evidence pack created', stage='evidence_pack')
    finally:
        conn.close()


def update_job_status(job_id: str, status: str, log_ctx: LogContext, error_message: Optional[str] = None):
    """Update job status in database"""
    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            cur.execute(
                """UPDATE core.job_queue 
                   SET status = %s, updated_at = NOW(), error_message = %s
                   WHERE job_id = %s""",
                (status, error_message, job_id),
            )
            conn.commit()
    finally:
        conn.close()


async def handle_retryable_error(
    job_id: str,
    request_id: str,
    trace_id: str,
    error: Exception,
    log_ctx: LogContext,
):
    """Handle retryable errors with exponential backoff"""
    conn = get_db_connection()
    try:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            # Get current attempt count
            cur.execute(
                'SELECT attempt_count, max_attempts FROM core.job_queue WHERE job_id = %s',
                (job_id,),
            )
            job = cur.fetchone()
            
            if not job:
                log_ctx.log('ERROR', 'Job not found for retry', job_id=job_id)
                return
            
            attempt_count = job['attempt_count'] + 1
            max_attempts = job['max_attempts']
            
            if attempt_count < max_attempts:
                # Calculate backoff (exponential: 2^attempt seconds)
                backoff_seconds = 2 ** attempt_count
                next_retry_at = datetime.utcnow() + timedelta(seconds=backoff_seconds)
                
                # Update job
                cur.execute(
                    """UPDATE core.job_queue 
                       SET status = 'PENDING', attempt_count = %s, 
                           next_retry_at = %s, error_message = %s, updated_at = NOW()
                       WHERE job_id = %s""",
                    (attempt_count, next_retry_at, str(error), job_id),
                )
                
                # Re-queue the event (run in executor to avoid blocking)
                event = {
                    'type': 'DocumentUploaded',
                    'payload': {
                        'job_id': job_id,
                        'request_id': request_id,
                        'trace_id': trace_id,
                    },
                }
                loop = asyncio.get_event_loop()
                await loop.run_in_executor(
                    _executor,
                    lambda: _redis_client.lpush(QUEUE_NAME, json.dumps(event))
                )
                
                log_ctx.log(
                    'WARN',
                    f'Retryable error, scheduling retry {attempt_count}/{max_attempts}',
                    stage='retry',
                    attempt=attempt_count,
                    backoff_seconds=backoff_seconds,
                    error=str(error),
                )
                conn.commit()
            else:
                # Max attempts reached - send to DLQ
                await send_to_dlq(job_id, request_id, trace_id, error, log_ctx)
    finally:
        conn.close()


async def handle_non_retryable_error(
    job_id: str,
    request_id: str,
    trace_id: str,
    error: Exception,
    log_ctx: LogContext,
):
    """Handle non-retryable errors - send directly to DLQ"""
    log_ctx.log('ERROR', f'Non-retryable error: {str(error)}', error=str(error))
    update_job_status(job_id, 'FAILED', log_ctx, str(error))
    await send_to_dlq(job_id, request_id, trace_id, error, log_ctx)


async def send_to_dlq(
    job_id: str,
    request_id: str,
    trace_id: str,
    error: Exception,
    log_ctx: LogContext,
):
    """Send failed job to Dead Letter Queue"""
    conn = get_db_connection()
    try:
        with conn.cursor() as cur:
            # Get job payload
            cur.execute(
                'SELECT payload FROM core.job_queue WHERE job_id = %s',
                (job_id,),
            )
            job = cur.fetchone()
            payload = job[0] if job else {}
            
            # Insert into DLQ
            cur.execute(
                """INSERT INTO core.dlq (job_id, request_id, job_type, payload, error_message, trace_id)
                   VALUES (%s, %s, %s, %s, %s, %s)""",
                (job_id, request_id, 'DOCUMENT_UPLOADED', json.dumps(payload), str(error), trace_id),
            )
            
            # Update job status
            cur.execute(
                "UPDATE core.job_queue SET status = 'FAILED' WHERE job_id = %s",
                (job_id,),
            )
            
            # Audit event
            cur.execute(
                """INSERT INTO core.audit_events (request_id, actor, action, metadata)
                   VALUES (%s, %s, %s, %s)""",
                (
                    request_id,
                    'worker',
                    'JOB_FAILED_DLQ',
                    json.dumps({
                        'job_id': job_id,
                        'error': str(error),
                        'trace_id': trace_id,
                    }),
                ),
            )
            
            conn.commit()
            log_ctx.log('ERROR', 'Job sent to DLQ', stage='dlq', error=str(error))
    finally:
        conn.close()
