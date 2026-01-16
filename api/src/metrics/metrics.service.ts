import { Injectable, Inject } from '@nestjs/common';
import { Pool } from 'pg';

@Injectable()
export class MetricsService {
  constructor(@Inject('DATABASE_POOL') private pool: Pool) {}

  async getMetrics() {
    const client = await this.pool.connect();
    try {
      // Get job counts
      const jobStats = await client.query(
        `SELECT 
          COUNT(*) FILTER (WHERE status = 'COMPLETED') as jobs_processed,
          COUNT(*) FILTER (WHERE status = 'FAILED') as failures,
          COUNT(*) FILTER (WHERE attempt_count > 1) as retries
         FROM core.job_queue`,
      );

      // Get DLQ count
      const dlqCount = await client.query(
        'SELECT COUNT(*) as dlq_count FROM core.dlq',
      );

      // Get latency histogram (coarse buckets)
      const latencyStats = await client.query(
        `SELECT 
          COUNT(*) FILTER (WHERE (processing_metadata->>'latency_ms')::numeric < 1000) as latency_0_1s,
          COUNT(*) FILTER (WHERE (processing_metadata->>'latency_ms')::numeric >= 1000 
            AND (processing_metadata->>'latency_ms')::numeric < 5000) as latency_1_5s,
          COUNT(*) FILTER (WHERE (processing_metadata->>'latency_ms')::numeric >= 5000) as latency_5s_plus
         FROM core.evidence_packs`,
      );

      return {
        jobs_processed: parseInt(jobStats.rows[0].jobs_processed || '0'),
        failures: parseInt(jobStats.rows[0].failures || '0'),
        retries: parseInt(jobStats.rows[0].retries || '0'),
        dlq_count: parseInt(dlqCount.rows[0].dlq_count || '0'),
        latency_histogram: {
          '0-1s': parseInt(latencyStats.rows[0].latency_0_1s || '0'),
          '1-5s': parseInt(latencyStats.rows[0].latency_1_5s || '0'),
          '5s+': parseInt(latencyStats.rows[0].latency_5s_plus || '0'),
        },
      };
    } finally {
      client.release();
    }
  }
}
