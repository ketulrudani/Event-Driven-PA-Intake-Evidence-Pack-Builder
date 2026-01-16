import { Module } from '@nestjs/common';
import { ConfigModule } from '@nestjs/config';
import { PaRequestsModule } from './pa-requests/pa-requests.module';
import { AuditModule } from './audit/audit.module';
import { DatabaseModule } from './database/database.module';
import { QueueModule } from './queue/queue.module';
import { MetricsModule } from './metrics/metrics.module';

@Module({
  imports: [
    ConfigModule.forRoot({
      isGlobal: true,
    }),
    DatabaseModule,
    QueueModule,
    PaRequestsModule,
    AuditModule,
    MetricsModule,
  ],
})
export class AppModule {}
