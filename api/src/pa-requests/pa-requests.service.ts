import { Injectable, NotFoundException, ConflictException } from '@nestjs/common';
import { Inject } from '@nestjs/common';
import { Pool } from 'pg';
import { QueueService } from '../queue/queue.service';
import { AuditService } from '../audit/audit.service';
import { v4 as uuidv4 } from 'uuid';
import * as crypto from 'crypto';

@Injectable()
export class PaRequestsService {
  constructor(
    @Inject('DATABASE_POOL') private pool: Pool,
    private queueService: QueueService,
    private auditService: AuditService,
  ) {}

  async createPaRequest(dto: { request_id?: string; metadata?: any }) {
    const requestId = dto.request_id || `pa-${uuidv4()}`;
    const actorId = 'api-key-default'; // In production, extract from auth token

    const client = await this.pool.connect();
    try {
      await client.query('BEGIN');

      const result = await client.query(
        `INSERT INTO core.pa_requests (request_id, status, actor_id, metadata)
         VALUES ($1, $2, $3, $4)
         ON CONFLICT (request_id) DO NOTHING
         RETURNING request_id, status, created_at`,
        [requestId, 'PENDING', actorId, JSON.stringify(dto.metadata || {})],
      );

      if (result.rows.length === 0) {
        throw new ConflictException(`Request ${requestId} already exists`);
      }

      await this.auditService.logEvent({
        request_id: requestId,
        actor: actorId,
        action: 'PA_REQUEST_CREATED',
        metadata: { request_id: requestId },
      });

      await client.query('COMMIT');

      return {
        request_id: requestId,
        status: 'PENDING',
        created_at: result.rows[0].created_at,
      };
    } catch (error) {
      await client.query('ROLLBACK');
      throw error;
    } finally {
      client.release();
    }
  }

  async uploadDocument(
    requestId: string,
    documentText: string,
    idempotencyKey?: string,
  ) {
    const actorId = 'api-key-default';
    const traceId = uuidv4();

    const client = await this.pool.connect();
    try {
      await client.query('BEGIN');

      // Check if request exists
      const requestCheck = await client.query(
        'SELECT request_id FROM core.pa_requests WHERE request_id = $1',
        [requestId],
      );

      if (requestCheck.rows.length === 0) {
        throw new NotFoundException(`PA request ${requestId} not found`);
      }

      // Handle idempotency
      if (idempotencyKey) {
        const keyHash = crypto
          .createHash('sha256')
          .update(`${idempotencyKey}:${requestId}`)
          .digest('hex');

        const existing = await client.query(
          `SELECT request_id FROM core.idempotency_keys 
           WHERE key_hash = $1 AND request_id = $2 AND expires_at > NOW()`,
          [keyHash, requestId],
        );

        if (existing.rows.length > 0) {
          // Get the actual job_id for this request
          const jobResult = await client.query(
            `SELECT job_id FROM core.job_queue 
             WHERE request_id = $1 
             ORDER BY created_at DESC 
             LIMIT 1`,
            [requestId],
          );
          
          await client.query('COMMIT');
          return {
            message: 'Document upload already processed (idempotent)',
            request_id: requestId,
            job_id: jobResult.rows.length > 0 ? jobResult.rows[0].job_id : null,
          };
        }

        // Store idempotency key (expires in 24 hours)
        await client.query(
          `INSERT INTO core.idempotency_keys (key_hash, request_id, expires_at)
           VALUES ($1, $2, NOW() + INTERVAL '24 hours')`,
          [keyHash, requestId],
        );
      }

      // Store document in PHI schema
      await client.query(
        `INSERT INTO phi.documents (request_id, document_text, actor_id)
         VALUES ($1, $2, $3)`,
        [requestId, documentText, actorId],
      );

      // Create job
      const jobId = `job-${uuidv4()}`;
      await client.query(
        `INSERT INTO core.job_queue (job_id, request_id, job_type, status, payload, trace_id)
         VALUES ($1, $2, $3, $4, $5, $6)`,
        [
          jobId,
          requestId,
          'DOCUMENT_UPLOADED',
          'PENDING',
          JSON.stringify({ document_text_length: documentText.length }),
          traceId,
        ],
      );

      // Publish event to queue
      await this.queueService.publishEvent('DocumentUploaded', {
        job_id: jobId,
        request_id: requestId,
        trace_id: traceId,
      });

      await this.auditService.logEvent({
        request_id: requestId,
        actor: actorId,
        action: 'DOCUMENT_UPLOADED',
        metadata: { job_id: jobId, trace_id: traceId },
      });

      await client.query('COMMIT');

      return {
        message: 'Document uploaded and queued for processing',
        request_id: requestId,
        job_id: jobId,
        trace_id: traceId,
      };
    } catch (error) {
      await client.query('ROLLBACK');
      throw error;
    } finally {
      client.release();
    }
  }

  async getPaRequest(requestId: string) {
    const client = await this.pool.connect();
    try {
      const requestResult = await client.query(
        `SELECT request_id, status, created_at, updated_at, metadata
         FROM core.pa_requests
         WHERE request_id = $1`,
        [requestId],
      );

      if (requestResult.rows.length === 0) {
        throw new NotFoundException(`PA request ${requestId} not found`);
      }

      const request = requestResult.rows[0];

      // Get latest evidence pack if available
      const evidenceResult = await client.query(
        `SELECT decision, explanation, extracted_evidence, sources, 
                processing_metadata, created_at, trace_id
         FROM core.evidence_packs
         WHERE request_id = $1
         ORDER BY created_at DESC
         LIMIT 1`,
        [requestId],
      );

      const response: any = {
        request_id: request.request_id,
        status: request.status,
        created_at: request.created_at,
        updated_at: request.updated_at,
        metadata: request.metadata,
      };

      if (evidenceResult.rows.length > 0) {
        response.evidence_pack = {
          decision: evidenceResult.rows[0].decision,
          explanation: evidenceResult.rows[0].explanation,
          extracted_evidence: evidenceResult.rows[0].extracted_evidence,
          sources: evidenceResult.rows[0].sources,
          processing_metadata: evidenceResult.rows[0].processing_metadata,
          created_at: evidenceResult.rows[0].created_at,
          trace_id: evidenceResult.rows[0].trace_id,
        };
      }

      return response;
    } finally {
      client.release();
    }
  }
}
