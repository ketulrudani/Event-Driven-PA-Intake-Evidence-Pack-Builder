import { Injectable, Inject } from '@nestjs/common';
import { Pool } from 'pg';

@Injectable()
export class AuditService {
  constructor(@Inject('DATABASE_POOL') private pool: Pool) {}

  async logEvent(event: {
    request_id?: string;
    actor: string;
    action: string;
    metadata?: any;
  }) {
    const client = await this.pool.connect();
    try {
      await client.query(
        `INSERT INTO core.audit_events (request_id, actor, action, metadata)
         VALUES ($1, $2, $3, $4)`,
        [
          event.request_id || null,
          event.actor,
          event.action,
          JSON.stringify(event.metadata || {}),
        ],
      );
    } finally {
      client.release();
    }
  }

  async getAuditLog(requestId?: string) {
    const client = await this.pool.connect();
    try {
      let query = `SELECT id, request_id, actor, action, timestamp, metadata
                   FROM core.audit_events`;
      const params: any[] = [];

      if (requestId) {
        query += ' WHERE request_id = $1';
        params.push(requestId);
      }

      query += ' ORDER BY timestamp DESC LIMIT 100';

      const result = await client.query(query, params);
      return result.rows.map((row: any) => ({
        id: row.id,
        request_id: row.request_id,
        actor: row.actor,
        action: row.action,
        timestamp: row.timestamp,
        metadata: row.metadata,
      }));
    } finally {
      client.release();
    }
  }
}
