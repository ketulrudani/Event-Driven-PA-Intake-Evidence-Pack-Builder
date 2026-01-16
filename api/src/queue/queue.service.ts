import { Injectable, OnModuleInit, OnModuleDestroy } from '@nestjs/common';
import Redis from 'ioredis';

@Injectable()
export class QueueService implements OnModuleInit, OnModuleDestroy {
  private redis: Redis;
  private readonly QUEUE_NAME = 'document_uploaded_queue';

  constructor() {
    this.redis = new Redis(process.env.REDIS_URL || 'redis://localhost:6379');
  }

  async onModuleInit() {
    // Connection handled by constructor
  }

  async onModuleDestroy() {
    await this.redis.quit();
  }

  async publishEvent(eventType: string, payload: any): Promise<void> {
    const message = JSON.stringify({
      type: eventType,
      payload,
      timestamp: new Date().toISOString(),
    });
    
    await this.redis.lpush(this.QUEUE_NAME, message);
  }

  async getQueueLength(): Promise<number> {
    return await this.redis.llen(this.QUEUE_NAME);
  }
}
